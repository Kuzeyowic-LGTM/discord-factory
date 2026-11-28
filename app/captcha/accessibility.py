from __future__ import annotations

import asyncio

from app.models import CaptchaLayer, SolveResult, SolveStatus
from app.captcha.base import SolverContext

ACCESSIBILITY_URL = "https://www.hcaptcha.com/accessibility"
CHECKBOX = 'iframe[src*="hcaptcha.com"]'


class AccessibilitySolver:
    """hCaptcha accessibility cookie akisi; bütçe dolunca sessizce düşer."""

    layer = CaptchaLayer.ACCESSIBILITY.value

    async def applicable(self, ctx: SolverContext) -> bool:
        return ctx.page is not None

    async def solve(self, ctx: SolverContext) -> SolveResult:
        page = ctx.page
        assert page is not None
        budget = ctx.config.captcha.accessibility_budget_sec
        try:
            async with asyncio.timeout(budget):
                if await page.locator(CHECKBOX).count() == 0:  # type: ignore[attr-defined]
                    return SolveResult(SolveStatus.NOT_NEEDED, CaptchaLayer.ACCESSIBILITY, "iframe yok")
                frame = page.frame_locator(CHECKBOX).first  # type: ignore[attr-defined]
                checkbox = frame.locator("#checkbox")
                if await checkbox.count() == 0:
                    return SolveResult(SolveStatus.FAILED, CaptchaLayer.ACCESSIBILITY, "checkbox yok")
                await checkbox.click(timeout=8000)
                await asyncio.sleep(ctx.config.captcha.post_layer_verify_sec)
                if await page.locator(CHECKBOX).count() == 0:  # type: ignore[attr-defined]
                    return SolveResult(SolveStatus.OK, CaptchaLayer.ACCESSIBILITY, "cookie kabul")
                return SolveResult(SolveStatus.FAILED, CaptchaLayer.ACCESSIBILITY, "challenge acildi")
        except TimeoutError:
            return SolveResult(SolveStatus.FAILED, CaptchaLayer.ACCESSIBILITY, "butce asimi")