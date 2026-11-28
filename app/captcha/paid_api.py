from __future__ import annotations

import asyncio
import os

import httpx

from app.captcha.base import SolverContext
from app.models import CaptchaLayer, SolveResult, SolveStatus

CAPSOLVER_CREATE = "https://api.capsolver.com/createTask"
CAPSOLVER_RESULT = "https://api.capsolver.com/getTaskResult"
TASK_TYPE = "HCaptchaEnterpriseTaskProxyLess"


class PaidApiSolver:
    layer = CaptchaLayer.PAID_API.value

    def __init__(self, client: httpx.AsyncClient) -> None:
        self._client = client

    async def applicable(self, ctx: SolverContext) -> bool:
        return bool(os.getenv(ctx.config.captcha.paid_api.key_env, ""))

    def _task(self, ctx: SolverContext) -> dict[str, object]:
        task: dict[str, object] = {
            "type": TASK_TYPE,
            "websiteURL": "https://discord.com/register",
            "websiteKey": ctx.challenge.sitekey,
            "userAgent": ctx.profile.user_agent,
        }
        if ctx.challenge.rqdata:
            task["rqData"] = ctx.challenge.rqdata
        if ctx.challenge.session_id:
            task["captchaSessionId"] = ctx.challenge.session_id
        if ctx.proxy_url:
            task["proxy"] = ctx.proxy_url
        return task

    async def solve(self, ctx: SolverContext) -> SolveResult:
        key = os.getenv(ctx.config.captcha.paid_api.key_env, "")
        created = await self._client.post(
            CAPSOLVER_CREATE, json={"clientKey": key, "task": self._task(ctx)}, timeout=30
        )
        if created.status_code != 200:
            return SolveResult(SolveStatus.FAILED, CaptchaLayer.PAID_API, "createTask hatasi")
        body = created.json()
        if body.get("errorId", 0) != 0:
            return SolveResult(SolveStatus.FAILED, CaptchaLayer.PAID_API, str(body.get("errorCode")))
        task_id = body.get("taskId")
        if not task_id:
            return SolveResult(SolveStatus.FAILED, CaptchaLayer.PAID_API, "taskId yok")

        deadline = asyncio.get_running_loop().time() + ctx.config.captcha.layer_timeout_sec
        while asyncio.get_running_loop().time() < deadline:
            await asyncio.sleep(3)
            poll = await self._client.post(
                CAPSOLVER_RESULT, json={"clientKey": key, "taskId": task_id}, timeout=30
            )
            if poll.status_code != 200:
                continue
            data = poll.json()
            if data.get("status") == "ready":
                token = data.get("solution", {}).get("gRecaptchaResponse")
                if not token:
                    return SolveResult(SolveStatus.FAILED, CaptchaLayer.PAID_API, "token yok")
                await self._inject(ctx, token)
                return SolveResult(SolveStatus.OK, CaptchaLayer.PAID_API, "token enjekte", token=token)
        return SolveResult(SolveStatus.FAILED, CaptchaLayer.PAID_API, "zaman asimi")

    async def _inject(self, ctx: SolverContext, token: str) -> None:
        page = ctx.page
        if page is None:
            return
        await page.evaluate(  # type: ignore[attr-defined]
            """(t) => {
                const f = document.querySelector('iframe[src*="hcaptcha.com"]');
                const d = f && f.contentDocument;
                const ta = (d && d.querySelector('[name="h-captcha-response"], textarea'))
                    || document.querySelector('[name="h-captcha-response"], textarea');
                if (ta) { ta.value = t; ta.dispatchEvent(new Event('change', {bubbles: true})); }
            }""",
            token,
        )