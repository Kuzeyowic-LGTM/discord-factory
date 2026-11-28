from __future__ import annotations

import asyncio

from app.models import SolveResult, SolveStatus, CaptchaLayer
from app.captcha.base import SolverContext

HCAPTCHA_IFRAME = 'iframe[src*="hcaptcha.com"]'


class BypassSolver:
    """Gorunmez captcha'nin kendi kendine gecmesini bekler."""

    layer = CaptchaLayer.BYPASS.value

    async def applicable(self, ctx: SolverContext) -> bool:
        return ctx.page is not None

    async def _present(self, ctx: SolverContext) -> bool:
        page = ctx.page
        assert page is not None
        return await page.locator(HCAPTCHA_IFRAME).count() > 0  # type: ignore[attr-defined]

    async def solve(self, ctx: SolverContext) -> SolveResult:
        page = ctx.page
        assert page is not None
        if not await self._present(ctx):
            return SolveResult(SolveStatus.NOT_NEEDED, CaptchaLayer.BYPASS, "iframe yok")
        wait = ctx.config.captcha.invisible_wait_sec
        deadline = asyncio.get_running_loop().time() + wait
        while asyncio.get_running_loop().time() < deadline:
            if not await self._present(ctx):
                return SolveResult(SolveStatus.OK, CaptchaLayer.BYPASS, "kendiliginden gecti")
            await asyncio.sleep(1)
        return SolveResult(SolveStatus.FAILED, CaptchaLayer.BYPASS, "gorunmez gecmedi")