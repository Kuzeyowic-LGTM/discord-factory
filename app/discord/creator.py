from __future__ import annotations

import asyncio
import secrets
import string
from typing import Any

from playwright.async_api import Page

from app.browser.session import human_fill, wait_for_response
from app.captcha.base import SolverContext
from app.captcha.dispatcher import CaptchaDispatcher
from app.config import AppConfig
from app.discord.http import DiscordHTTP
from app.discord.preflight import location_metadata
from app.errors import CaptchaFailed
from app.models import CaptchaChallenge, Profile

SELECTORS = {
    "email": 'input[name="email"]',
    "display": 'input[name="global_name"]',
    "username": 'input[name="username"]',
    "password": 'input[name="password"]',
    "dob": 'input[name="date_of_birth"]',
}


def make_password(length: int) -> str:
    alphabet = string.ascii_letters + string.digits + "!@#$%^&*"
    return "".join(secrets.choice(alphabet) for _ in range(length))


async def fill_form(
    page: Page,
    cfg: AppConfig,
    *,
    email: str,
    display_name: str,
    username: str,
    password: str,
    birth_date: str,
) -> None:
    await page.goto(cfg.discord.register_url, wait_until="domcontentloaded")
    await page.wait_for_selector(SELECTORS["email"], timeout=30000)
    await human_fill(page, SELECTORS["email"], email, cfg)
    await human_fill(page, SELECTORS["display"], display_name, cfg)
    await human_fill(page, SELECTORS["username"], username, cfg)
    await human_fill(page, SELECTORS["password"], password, cfg)
    await human_fill(page, SELECTORS["dob"], birth_date, cfg)


async def _submit(page: Page) -> Any:
    button = page.locator('button[type="submit"]').first
    return await wait_for_response(page, "/auth/register", lambda: button.click())


async def _await_register(page: Page, timeout_ms: int = 45000) -> Any:
    return await page.wait_for_response(
        lambda r: "/auth/register" in r.url and r.request.method == "POST",
        timeout=timeout_ms,
    )


async def register(
    page: Page,
    cfg: AppConfig,
    http: DiscordHTTP,
    dispatcher: CaptchaDispatcher,
    profile: Profile,
    *,
    email: str,
    display_name: str,
    username: str,
    password: str,
    birth_date: str,
    proxy_url: str | None,
) -> tuple[str, bool, dict[str, Any]]:
    """Kayit akisi. Donus: (token, show_verification_form, ham govde)."""
    await fill_form(
        page,
        cfg,
        email=email,
        display_name=display_name,
        username=username,
        password=password,
        birth_date=birth_date,
    )

    attempts = 0
    while True:
        response = await _submit(page)
        body: dict[str, Any] = {}
        try:
            body = await response.json()
        except Exception:
            body = {}

        if response.status == 200 and body.get("token"):
            return str(body["token"]), bool(body.get("show_verification_form", False)), body

        challenge = CaptchaChallenge.from_error_body(body)
        if challenge is None:
            raise CaptchaFailed(f"beklenmeyen kayit yaniti {response.status}: {body}")

        attempts += 1
        if attempts > len(cfg.captcha.order) + 2:
            raise CaptchaFailed("captcha dongusu")

        ctx = SolverContext(
            challenge=challenge,
            profile=profile,
            proxy_url=proxy_url,
            config=cfg,
            page=page,
        )
        try:
            await dispatcher.run(ctx)
        except CaptchaFailed:
            raise
        await asyncio.sleep(1)