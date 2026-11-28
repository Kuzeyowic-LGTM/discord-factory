from __future__ import annotations

import httpx
import pytest

from app.discord.http import DiscordHTTP
from app.models import Profile


@pytest.mark.asyncio
async def test_429_retry_after_dogru_okunur(cfg) -> None:
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429, json={"retry_after": 0.01, "global": False})
        return httpx.Response(200, json={"ok": True})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        http = DiscordHTTP(cfg, client)
        profile = Profile(
            account_id="a1", user_agent="ua", sec_ch_ua={}, viewport=(1, 1), fingerprint="f"
        )
        response = await http.request("GET", "/users/@me", profile=profile, token="t")
        assert response.status_code == 200
        assert calls["n"] == 2