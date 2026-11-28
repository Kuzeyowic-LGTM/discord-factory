from __future__ import annotations

import asyncio

from app.config import AppConfig
from app.discord.http import DiscordHTTP
from app.discord.preflight import resolve_invite
from app.errors import CaptchaFailed, RateLimited
from app.models import InviteInfo, InviteKind, JoinResult, Profile


async def join(
    http: DiscordHTTP,
    cfg: AppConfig,
    profile: Profile,
    token: str,
    code: str,
    kind: InviteKind,
) -> JoinResult:
    response = await http.request(
        "POST", f"/invites/{code}", profile=profile, token=token, json_body={}
    )
    if response.status_code in (200, 204):
        payload = response.json() if response.content else {}
        return JoinResult(
            ok=True,
            pending=bool(payload.get("new_member") is False),
            show_verification_form=bool(payload.get("show_verification_form", False)),
            guild_id=payload.get("guild_id") or payload.get("guild", {}).get("id"),
        )
    if response.status_code == 429:
        body = response.json() if response.content else {}
        raise RateLimited(float(body.get("retry_after", 5)), "invite")
    body_text = response.text[:300]
    return JoinResult(ok=False, reason=f"{response.status_code}: {body_text}")


async def preflight(http: DiscordHTTP, cfg: AppConfig, profile: Profile, code: str) -> InviteInfo:
    if not cfg.discord.invite_preflight:
        return InviteInfo(code=code, valid=True)
    return await resolve_invite(http, profile, code)


async def warmup(
    http: DiscordHTTP,
    cfg: AppConfig,
    profile: Profile,
    token: str,
    codes: list[str],
    account_age_sec: float,
) -> tuple[int, list[str]]:
    done = 0
    errors: list[str] = []
    for code in codes:
        info = await preflight(http, cfg, profile, code)
        if not info.valid:
            errors.append(f"{code}: gecersiz davet")
            continue
        if (
            info.verification_level > cfg.discord.min_verification_level_for_new_account
            and account_age_sec < 86400
        ):
            errors.append(f"{code}: dogrulama seviyesi {info.verification_level}")
            continue
        try:
            result = await join(http, cfg, profile, token, code, InviteKind.WARMUP)
        except RateLimited as exc:
            await asyncio.sleep(exc.retry_after)
            result = await join(http, cfg, profile, token, code, InviteKind.WARMUP)
        except CaptchaFailed as exc:
            errors.append(f"{code}: captcha {exc}")
            continue
        if result.ok:
            done += 1
        else:
            errors.append(f"{code}: {result.reason}")
        await asyncio.sleep(2)
    return done, errors