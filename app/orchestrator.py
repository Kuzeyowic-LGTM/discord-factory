from __future__ import annotations

import asyncio
import random
import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import httpx

from app.browser.identity import (
    browser_headers,
    context_properties,
    create_fingerprint,
    new_installation_id,
    super_properties,
    touch,
)
from app.browser.session import BrowserSession
from app.captcha.accessibility import AccessibilitySolver
from app.captcha.base import SolverContext
from app.captcha.bypass import BypassSolver
from app.captcha.dispatcher import build_dispatcher
from app.captcha.local_vision import LocalVisionSolver
from app.captcha.paid_api import PaidApiSolver
from app.config import AppConfig
from app.discord.creator import make_password, register
from app.discord.http import DiscordHTTP
from app.discord.joiner import join, preflight, warmup
from app.discord.preflight import account_gates, location_metadata
from app.discord.report import write as write_report
from app.discord.totp import enable as enable_totp
from app.discord.verifier import follow, wait_for_link
from app.errors import (
    CaptchaFailed,
    DomainRejected,
    FactoryError,
    JoinFailed,
    MailError,
    NamePoolExhausted,
    ProxyExhausted,
    RateLimited,
    VerificationTimeout,
)
from app.logging import configure_logging
from app.mail.base import MailProvider
from app.mail.domain_score import DomainScorer
from app.mail.extract import is_verification
from app.mail.factory import build_providers
from app.models import Account, AccountStatus, CaptchaChallenge, InviteKind, Profile
from app.names.factory import build_fallback, build_name_provider
from app.names.pool import NamePool
from app.proxy import ProxyPool, pick_warmup
from app.storage import Storage
from app.state import next_after_resume

import structlog

log = structlog.get_logger()

INVITE_CODE_RE = re.compile(r"(?:discord\.gg/|discord\.com/invite/)([A-Za-z0-9-]+)")


def invite_code(raw: str) -> str:
    match = INVITE_CODE_RE.search(raw)
    return match.group(1) if match else raw.strip()


@dataclass(slots=True)
class Deps:
    cfg: AppConfig
    store: Storage
    http: DiscordHTTP
    client: httpx.AsyncClient
    proxies: ProxyPool
    dispatcher: Any
    providers: list[MailProvider]
    names: NamePool


async def _http_captcha_token(
    deps: Deps, challenge: CaptchaChallenge, profile: Profile
) -> str | None:
    solver = PaidApiSolver(deps.client)
    ctx = SolverContext(
        challenge=challenge,
        profile=profile,
        proxy_url=None,
        config=deps.cfg,
    )
    if not await solver.applicable(ctx):
        return None
    result = await solver.solve(ctx)
    return result.token


class Orchestrator:
    def __init__(self, cfg: AppConfig, store: Storage, client: httpx.AsyncClient) -> None:
        self._cfg = cfg
        self._store = store
        self._client = client
        self._http = DiscordHTTP(cfg, client)
        self._http.attach_solver(lambda ch, pr: _http_captcha_token(self._deps, ch, pr))
        self._proxies = ProxyPool(cfg, store)
        self._scorer = DomainScorer(cfg.email)
        self._deps = Deps(
            cfg=cfg,
            store=store,
            http=self._http,
            client=client,
            proxies=self._proxies,
            dispatcher=build_dispatcher(
                {
                    "bypass": BypassSolver(),
                    "accessibility": AccessibilitySolver(),
                    "local_vision": LocalVisionSolver(client),
                    "paid_api": PaidApiSolver(client),
                }
            ),
            providers=build_providers(cfg, client),
            names=NamePool(build_name_provider(cfg, client), cfg),
        )
        self._fallback_names = build_fallback(cfg, client)

    # --- mail ---
    async def _mailbox(self, account: Account) -> tuple[MailProvider, Any]:
        last_error: Exception | None = None
        for provider in self._deps.providers:
            for _ in range(2):
                try:
                    box = await provider.create()
                except Exception as exc:
                    last_error = exc
                    await self._store.event(account.id, "warn", "mail", "create_failed", str(exc))
                    continue
                if box.domain in await self._store.blocked_domains():
                    await self._store.event(account.id, "info", "mail", "domain_blocked", box.domain)
                    continue
                ok, reasons = await self._scorer.score(box.domain)
                await self._store.record_domain(box.domain, ok)
                if not ok:
                    await self._store.event(
                        account.id, "info", "mail", "domain_rejected", f"{box.domain}: {reasons}"
                    )
                    if self._cfg.email.on_domain_rejected == "abort":
                        raise DomainRejected(box.domain)
                    continue
                await self._store.update(
                    account.id,
                    email=box.address,
                    mail_provider=provider.name,
                    mail_handle=box.handle,
                )
                return provider, box
        raise MailError(f"mail kurulamadi: {last_error}")

    # --- isim ---
    async def _reserve_name(self, account: Account, profile: Profile) -> tuple[str, str]:
        candidates = await self._deps.names.take(3)
        base = candidates[0]
        options = [base.slug, *self._deps.names.suffix_candidates(base, 3)]
        for option in options:
            response = await self._http.request(
                "POST",
                "/unique-username/username-attempt-unauthed",
                profile=profile,
                json_body={"username": option},
                retry_captcha=False,
            )
            if response.status_code != 200:
                continue
            if not response.json().get("taken", False):
                return base.raw, option
        raise NamePoolExhausted("tum adaylar alinmis")

    # --- tek hesap ---
    async def run_account(self, account_id: str) -> None:
        account = await self._store.get_account(account_id)
        if account is None:
            return
        profile = Profile(
            account_id=account_id,
            user_agent="",
            sec_ch_ua={},
            viewport=(1280, 800),
            locale=self._cfg.browser.locale,
            timezone=self._cfg.browser.timezone,
            user_data_dir=f"{self._cfg.browser.user_data_dir}/{account_id}",
        )
        proxy: str | None = None
        try:
            proxy = await self._proxies.acquire(account_id)
            await self._store.transition(account_id, AccountStatus.PROXY_ASSIGNED)

            provider, box = await self._mailbox(account)
            await self._store.transition(account_id, AccountStatus.MAIL_CREATED)

            session = BrowserSession(self._cfg, account_id, proxy)
            profile = session.profile
            profile.installation_id = new_installation_id()
            profile.super_properties = await super_properties(self._client, profile, self._cfg)

            async with session.open() as context:
                page = await context.new_page()
                await page.goto("https://discord.com/login", wait_until="domcontentloaded")
                cookies = await session.cookie_header(context)
                seed_headers = {**browser_headers(profile), "Cookie": cookies}
                profile.fingerprint = await create_fingerprint(
                    self._client, self._cfg, seed_headers
                )
                await self._store.update(account_id, fingerprint=profile.fingerprint)

                raw_name, username = await self._reserve_name(account, profile)
                await self._store.update(account_id, display_name=raw_name, username=username)
                await self._store.transition(account_id, AccountStatus.NAME_RESERVED)

                password = make_password(self._cfg.account.password_length)
                await self._store.update(account_id, password=password)
                await self._store.transition(account_id, AccountStatus.FORM_FILLED)
                await self._store.transition(account_id, AccountStatus.CAPTCHA_PENDING)

                token, show_form, _body = await register(
                    page,
                    self._cfg,
                    self._http,
                    self._deps.dispatcher,
                    profile,
                    email=account.email,
                    display_name=raw_name,
                    username=username,
                    password=password,
                    birth_date=self._cfg.account.birth_date,
                    proxy_url=proxy,
                )
                await self._store.update(account_id, token=token)
                await self._store.transition(account_id, AccountStatus.REGISTERED)
                await self._store.transition(account_id, AccountStatus.VERIFICATION_PENDING)

                link = await wait_for_link(provider, box, self._cfg)
                await follow(self._client, link)
                await self._store.transition(account_id, AccountStatus.VERIFIED)

                me = await self._http.get_me(profile, token)
                await self._store.update(account_id, discord_id=str(me.get("id", "")))
                await self._store.transition(account_id, AccountStatus.TOKEN_CAPTURED)

                quarantined, disabled, gates = account_gates(me)
                if disabled:
                    await self._store.transition(
                        account_id, AccountStatus.ACCOUNT_DISABLED, "suspicious"
                    )
                    return
                if quarantined:
                    await self._store.transition(account_id, AccountStatus.QUARANTINED)
                    return
                if gates:
                    await self._store.transition(account_id, AccountStatus.NEEDS_PHONE, ",".join(gates))
                    return

                if self._cfg.account.enable_totp:
                    headers = {**browser_headers(profile), "Authorization": token}
                    try:
                        data = await enable_totp(self._client, headers, password)
                        await self._store.update(
                            account_id, totp_secret=str(data.get("secret", ""))
                        )
                    except Exception as exc:
                        await self._store.event(account_id, "warn", "totp", "enable_failed", str(exc))

                await asyncio.sleep(random.uniform(*self._cfg.account.post_register_idle_sec))
                await self._store.transition(account_id, AccountStatus.WARMING)

                codes = pick_warmup(self._cfg)
                age = (
                    (datetime.now(UTC) - account.created_at).total_seconds()
                    if account.created_at
                    else 0
                )
                done, errors = await warmup(self._http, self._cfg, profile, token, codes, age)
                if done == 0:
                    await self._store.transition(account_id, AccountStatus.ABANDONED, "; ".join(errors))
                    return
                await self._store.transition(account_id, AccountStatus.WARMUP_DONE)

                await asyncio.sleep(random.uniform(*self._cfg.servers.delay_between_sec))
                target = invite_code(self._cfg.servers.target_invite)
                info = await preflight(self._http, self._cfg, profile, target)
                if not info.valid:
                    raise JoinFailed("hedef davet gecersiz")
                result = await join(self._http, self._cfg, profile, token, target, InviteKind.TARGET)
                if result.ok and result.pending:
                    await self._store.transition(account_id, AccountStatus.PENDING_APPROVAL)
                elif result.ok:
                    await self._store.transition(account_id, AccountStatus.JOINED_TARGET)
                else:
                    raise JoinFailed(result.reason)

        except ProxyExhausted as exc:
            await self._safe_transition(account_id, AccountStatus.PROXY_DEAD, str(exc))
        except DomainRejected as exc:
            await self._store.block_domain(str(exc))
            await self._safe_transition(account_id, AccountStatus.EMAIL_DOMAIN_REJECTED, str(exc))
        except CaptchaFailed as exc:
            await self._safe_transition(account_id, AccountStatus.CAPTCHA_FAILED, str(exc))
        except VerificationTimeout as exc:
            await self._safe_transition(account_id, AccountStatus.MAIL_TIMEOUT, str(exc))
        except NamePoolExhausted as exc:
            await self._safe_transition(account_id, AccountStatus.ABANDONED, str(exc))
        except RateLimited as exc:
            await self._safe_transition(account_id, AccountStatus.RATE_LIMITED, str(exc))
        except JoinFailed as exc:
            await self._safe_transition(account_id, AccountStatus.JOIN_FAILED, str(exc))
        except FactoryError as exc:
            await self._store.event(account_id, "error", "flow", exc.code, str(exc))
            await self._safe_transition(account_id, AccountStatus.ABANDONED, str(exc))
        except Exception as exc:  # noqa: BLE001
            await self._store.event(account_id, "error", "flow", "unexpected", repr(exc))
            await self._safe_transition(account_id, AccountStatus.ABANDONED, repr(exc))
        finally:
            if proxy:
                await self._proxies.release(proxy)
            await write_report(self._store, self._cfg)

    async def _safe_transition(
        self, account_id: str, status: AccountStatus, reason: str
    ) -> None:
        try:
            await self._store.transition(account_id, status, reason)
        except Exception:
            await self._store.update(account_id, status=status.value, reason=reason)

    # --- run ---
    async def run(self, count: int | None = None) -> list[str]:
        ids: list[str] = []
        for _ in range(count or self._cfg.account.count):
            account_id = uuid.uuid4().hex[:12]
            await self._store.create_account(account_id)
            ids.append(account_id)

        semaphore = asyncio.Semaphore(self._cfg.account.concurrency)

        async def worker(aid: str, index: int) -> None:
            async with semaphore:
                if index:
                    await asyncio.sleep(random.uniform(*self._cfg.account.pacing_sec) * index)
                await self.run_account(aid)

        await asyncio.gather(*(worker(aid, i) for i, aid in enumerate(ids)))
        return ids

    async def resume(self) -> list[str]:
        accounts = await self._store.all_accounts()
        todo = [
            a.id
            for a in accounts
            if a.status not in {AccountStatus.JOINED_TARGET, AccountStatus.PENDING_APPROVAL}
            and a.status.name in {"PENDING", "RATE_LIMITED", "PROXY_DEAD"}
        ]
        semaphore = asyncio.Semaphore(self._cfg.account.concurrency)

        async def worker(aid: str) -> None:
            async with semaphore:
                account = await self._store.get_account(aid)
                if account is not None:
                    await self._store.update(aid, status=next_after_resume(account.status).value)
                await self.run_account(aid)

        await asyncio.gather(*(worker(aid) for aid in todo))
        return todo


async def build_orchestrator(cfg: AppConfig, store: Storage, client: httpx.AsyncClient) -> Orchestrator:
    configure_logging("INFO" if not cfg.account.dry_run else "DEBUG")
    return Orchestrator(cfg, store, client)