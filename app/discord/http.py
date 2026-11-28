from __future__ import annotations

import asyncio
import random
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.browser.identity import browser_headers
from app.config import AppConfig
from app.errors import CaptchaFailed, RateLimited
from app.models import CaptchaChallenge, Profile


@dataclass(slots=True)
class Bucket:
    remaining: int = 1
    reset_at: float = 0.0
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


class DiscordHTTP:
    """Kova bazli rate limit + captcha retry sarmalayici."""

    def __init__(self, cfg: AppConfig, client: httpx.AsyncClient) -> None:
        self._cfg = cfg
        self._client = client
        self._buckets: dict[tuple[str, str], Bucket] = {}
        self._solver = None

    def attach_solver(self, solver: Any) -> None:
        self._solver = solver

    def _bucket(self, route: str, account_id: str) -> Bucket:
        key = (route, account_id)
        if key not in self._buckets:
            self._buckets[key] = Bucket()
        return self._buckets[key]

    async def _await_bucket(self, bucket: Bucket) -> None:
        async with bucket.lock:
            now = asyncio.get_running_loop().time()
            if bucket.remaining <= 0 and bucket.reset_at > now:
                await asyncio.sleep(bucket.reset_at - now)
            bucket.remaining = max(bucket.remaining, 1)

    def _absorb(self, bucket: Bucket, response: httpx.Response) -> None:
        if "x-ratelimit-remaining" in response.headers:
            bucket.remaining = int(response.headers["x-ratelimit-remaining"])
        reset = response.headers.get("x-ratelimit-reset-after")
        if reset:
            bucket.reset_at = asyncio.get_running_loop().time() + float(reset)

    async def request(
        self,
        method: str,
        path: str,
        *,
        profile: Profile,
        token: str | None = None,
        json_body: dict[str, Any] | None = None,
        params: dict[str, str] | None = None,
        retry_captcha: bool = True,
        max_attempts: int = 3,
    ) -> httpx.Response:
        route = path.split("?")[0]
        bucket = self._bucket(route, profile.account_id)
        url = f"https://discord.com/api/v{self._cfg.discord.api_version}{path}"
        headers = browser_headers(profile)
        if token:
            headers["Authorization"] = token
        headers["Content-Type"] = "application/json"

        for attempt in range(1, max_attempts + 1):
            await self._await_bucket(bucket)
            response = await self._client.request(
                method, url, headers=headers, json=json_body, params=params, timeout=30
            )
            self._absorb(bucket, response)

            if response.status_code == 429:
                payload = response.json() if response.content else {}
                retry_after = float(
                    payload.get("retry_after", response.headers.get("retry-after", 5))
                )
                scope = response.headers.get("x-ratelimit-scope", "user")
                if payload.get("global") or scope == "global":
                    await asyncio.sleep(retry_after + random.uniform(0.5, 2))
                else:
                    bucket.reset_at = asyncio.get_running_loop().time() + retry_after
                if attempt == max_attempts:
                    raise RateLimited(retry_after, scope)
                continue

            if response.status_code == 400 and retry_captcha and self._solver is not None:
                challenge = CaptchaChallenge.from_error_body(response.json())
                if challenge is not None:
                    token_value = await self._solver(challenge, profile)
                    if token_value is None:
                        raise CaptchaFailed("http captcha cozulemedi")
                    headers.update(challenge.headers(token_value))
                    continue

            return response

        return response

    async def get_me(self, profile: Profile, token: str) -> dict[str, Any]:
        response = await self.request("GET", "/users/@me", profile=profile, token=token)
        response.raise_for_status()
        return response.json()