from __future__ import annotations

import asyncio
import random
from pathlib import Path
from typing import Any, AsyncIterator, Callable, Awaitable
from contextlib import asynccontextmanager

from playwright.async_api import BrowserContext, Page, async_playwright

from app.browser.stealth import INIT_SCRIPT, LAUNCH_ARGS, pick_ua, sec_ch_ua
from app.config import AppConfig
from app.models import Profile


class BrowserSession:
    def __init__(self, cfg: AppConfig, account_id: str, proxy_url: str | None) -> None:
        self._cfg = cfg
        self._account_id = account_id
        self._proxy = proxy_url
        self.profile = Profile(
            account_id=account_id,
            user_agent=pick_ua(),
            sec_ch_ua=sec_ch_ua(""),
            viewport=random.choice(cfg.browser.viewport),
            locale=cfg.browser.locale,
            timezone=cfg.browser.timezone,
            user_data_dir=str(Path(cfg.browser.user_data_dir) / account_id),
        )
        self.profile.sec_ch_ua = sec_ch_ua(self.profile.user_agent)

    @property
    def _proxy_cfg(self) -> dict[str, str] | None:
        if not self._proxy:
            return None
        # scheme://user:pass@host:port
        from urllib.parse import urlparse

        u = urlparse(self._proxy)
        cfg: dict[str, str] = {"server": f"{u.scheme}://{u.hostname}:{u.port}"}
        if u.username:
            cfg["username"] = u.username
        if u.password:
            cfg["password"] = u.password
        return cfg

    @asynccontextmanager
    async def open(self) -> AsyncIterator[BrowserContext]:
        Path(self.profile.user_data_dir).mkdir(parents=True, exist_ok=True)
        async with async_playwright() as pw:
            context = await pw.chromium.launch_persistent_context(
                self.profile.user_data_dir,
                headless=self._cfg.browser.headless,
                args=LAUNCH_ARGS,
                user_agent=self.profile.user_agent,
                locale=self.profile.locale,
                timezone_id=self.profile.timezone,
                viewport={"width": self.profile.viewport[0], "height": self.profile.viewport[1]},
                proxy=self._proxy_cfg,
                extra_http_headers={
                    "sec-ch-ua": self.profile.sec_ch_ua["sec-ch-ua"],
                    "sec-ch-ua-mobile": "?0",
                    "sec-ch-ua-platform": self.profile.sec_ch_ua["sec-ch-ua-platform"],
                },
                ignore_https_errors=True,
            )
            await context.add_init_script(INIT_SCRIPT)
            try:
                yield context
            finally:
                await context.close()

    async def cookie_header(self, context: BrowserContext) -> str:
        cookies = await context.cookies("https://discord.com")
        return "; ".join(f"{c['name']}={c['value']}" for c in cookies)

    async def jitter(self) -> None:
        lo, hi = self._cfg.browser.step_jitter_sec
        await asyncio.sleep(random.uniform(lo, hi))


async def human_fill(page: Page, selector: str, value: str, cfg: AppConfig) -> None:
    lo, hi = cfg.browser.delay_ms
    await page.locator(selector).click()
    for ch in value:
        await page.keyboard.type(ch, delay=random.randint(lo, hi))
    await asyncio.sleep(random.uniform(0.15, 0.4))


async def wait_for_response(
    page: Page,
    url_part: str,
    action: Callable[[], Awaitable[Any]],
    timeout_ms: int = 30000,
) -> Any:
    async with page.expect_response(
        lambda r: url_part in r.url and r.request.method == "POST", timeout=timeout_ms
    ) as info:
        await action()
    return await info.value