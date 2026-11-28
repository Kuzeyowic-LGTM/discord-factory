from __future__ import annotations

import base64
import json
import re

import httpx

from app.captcha.base import SolverContext
from app.models import CaptchaLayer, SolveResult, SolveStatus

PROMPT = (
    "Bu bir hCaptcha grid gorseli. Prompt metni: {prompt}. "
    "Grid {rows}x{cols}. Hangi hucreler secilmeli? "
    "Sadece JSON dondur: {{\"cells\":[1,5]}}. Hucreler soldan saga, yukaridan asaga 1'den baslar."
)
_CELLS_RE = re.compile(r"\{[^{}]*\"cells\"\s*:\s*\[([0-9,\s]*)\][^{}]*\}")


class LocalVisionSolver:
    layer = CaptchaLayer.LOCAL_VISION.value

    def __init__(self, client: httpx.AsyncClient) -> None:
        self._client = client

    async def applicable(self, ctx: SolverContext) -> bool:
        return ctx.page is not None

    async def _grid_shape(self, page) -> tuple[int, int, int]:
        """DOM'dan satir/kolon/hucre sayisi; bilinmezse 3x3."""
        try:
            info = await page.evaluate(
                """() => {
                    const f = document.querySelector('iframe[src*="hcaptcha.com"]');
                    const d = f && f.contentDocument;
                    const cells = d ? d.querySelectorAll('.task-image, .image-panel, [role="checkbox"]') : [];
                    return {count: cells.length};
                }"""
            )
        except Exception:
            return 3, 3, 9
        count = int(info.get("count") or 9)
        if count in (4, 9, 16):
            side = int(count**0.5)
            return side, side, count
        return 3, 3, 9

    async def _ask(self, image_b64: str, prompt: str, rows: int, cols: int) -> list[int] | None:
        payload = {
            "model": self._client.__dict__.get("_vision_model", "qwen2.5-vl"),
            "prompt": PROMPT.format(prompt=prompt, rows=rows, cols=cols),
            "images": [image_b64],
            "stream": False,
            "format": "json",
        }
        r = await self._client.post("/api/generate", json=payload, timeout=60)
        if r.status_code != 200:
            return None
        text = r.json().get("response", "")
        match = _CELLS_RE.search(text)
        if not match:
            return None
        try:
            cells = [int(x) for x in match.group(1).split(",") if x.strip()]
        except ValueError:
            return None
        return [c for c in cells if 1 <= c <= rows * cols]

    async def solve(self, ctx: SolverContext) -> SolveResult:
        page = ctx.page
        assert page is not None
        frame_sel = 'iframe[src*="hcaptcha.com"]'
        frame = page.frame_locator(frame_sel).first  # type: ignore[attr-defined]
        prompt_el = frame.locator(".prompt-text, .challenge-prompt")
        prompt = await prompt_el.inner_text() if await prompt_el.count() else "gorseldeki hedefi sec"
        grid_sel = ".task-image, .image-panel, [role=\"checkbox\"]"
        element = frame.locator(".challenge-container, .task-grid, .image-grid").first
        if await element.count() == 0:
            return SolveResult(SolveStatus.FAILED, CaptchaLayer.LOCAL_VISION, "grid yok")
        shot = await element.screenshot()
        b64 = base64.b64encode(shot).decode()
        rows, cols, total = await self._grid_shape(page)
        cells = await self._ask(b64, prompt, rows, cols)
        if cells is None and ctx.config.captcha.ollama.retries > 0:
            cells = await self._ask(b64, prompt, rows, cols)
        if not cells:
            return SolveResult(SolveStatus.FAILED, CaptchaLayer.LOCAL_VISION, "parse edilemedi")
        boxes = frame.locator(grid_sel)
        for idx in cells:
            await boxes.nth(idx - 1).click(timeout=8000)
        verify = frame.locator(".button-submit, .submit, [type=\"submit\"]").first
        if await verify.count():
            await verify.click(timeout=8000)
        return SolveResult(SolveStatus.OK, CaptchaLayer.LOCAL_VISION, "hucreler tiklandi", cells=cells)