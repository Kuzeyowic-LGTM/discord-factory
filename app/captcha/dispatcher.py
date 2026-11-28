from __future__ import annotations

import asyncio

from app.captcha.base import CaptchaSolver, SolverContext
from app.errors import CaptchaFailed
from app.models import CaptchaLayer, SolveResult, SolveStatus


class CaptchaDispatcher:
    """Katmanlari sirayla dener; bütçe ve dogrulama merkezi."""

    def __init__(self, solvers: dict[str, CaptchaSolver]) -> None:
        self._solvers = solvers
        self._order = [s.layer for s in solvers.values()]

    def order(self) -> list[str]:
        return list(self._order)

    async def _still_present(self, ctx: SolverContext) -> bool:
        page = ctx.page
        if page is None:
            return False
        return await page.locator('iframe[src*="hcaptcha.com"]').count() > 0  # type: ignore[attr-defined]

    async def run(self, ctx: SolverContext) -> SolveResult:
        tried: list[str] = []
        for layer in ctx.config.captcha.order:
            solver = self._solvers.get(layer)
            if solver is None:
                continue
            if not await solver.applicable(ctx):
                continue
            tried.append(layer)
            try:
                async with asyncio.timeout(ctx.config.captcha.layer_timeout_sec):
                    result = await solver.solve(ctx)
            except TimeoutError:
                result = SolveResult(SolveStatus.FAILED, CaptchaLayer(layer), "katman zaman asimi")
            if result.status is SolveStatus.NOT_NEEDED:
                return result
            if result.status is SolveStatus.OK:
                await asyncio.sleep(ctx.config.captcha.post_layer_verify_sec)
                if not await self._still_present(ctx):
                    return result
                if layer == CaptchaLayer.LOCAL_VISION.value:
                    continue
            await asyncio.sleep(1)
        raise CaptchaFailed(f"tum katmanlar basarisiz: {','.join(tried)}")


def build_dispatcher(solvers: dict[str, CaptchaSolver]) -> CaptchaDispatcher:
    return CaptchaDispatcher(solvers)