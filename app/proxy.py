from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

import httpx

from app.config import AppConfig
from app.errors import ProxyExhausted
from app.storage import Storage


class ProxyPool:
    def __init__(self, cfg: AppConfig, store: Storage) -> None:
        self._cfg = cfg
        self._store = store
        self._leases: dict[str, str] = {}
        self._lock = asyncio.Lock()

    @property
    def enabled(self) -> bool:
        return bool(self._cfg.proxy.list)

    async def acquire(self, account_id: str) -> str | None:
        if not self.enabled:
            if self._cfg.proxy.required:
                raise ProxyExhausted("proxy listesi bos ama required=true")
            return None
        async with self._lock:
            for url in self._cfg.proxy.list:
                if url in self._leases:
                    continue
                self._leases[url] = account_id
                await self._store.update(account_id, proxy_url=url)
                return url
        if self._cfg.proxy.required:
            raise ProxyExhausted("uygun proxy yok")
        return None

    async def release(self, url: str | None) -> None:
        if url is None:
            return
        async with self._lock:
            self._leases.pop(url, None)

    async def healthy(self, url: str, client: httpx.AsyncClient) -> bool:
        try:
            r = await client.get(self._cfg.proxy.health_check_url, proxy=url, timeout=15)
            return r.status_code == 200
        except Exception:
            return False

    async def mark_failure(self, url: str) -> None:
        await asyncio.to_thread(self._mark_sync, url)

    def _mark_sync(self, url: str) -> None:
        import sqlite3

        with sqlite3.connect(self._store._path) as conn:  # noqa: SLF001
            conn.execute(
                "INSERT INTO proxies (url, fail_count, cooldown_until) VALUES (?, 1, ?)"
                " ON CONFLICT(url) DO UPDATE SET fail_count = fail_count + 1,"
                " cooldown_until = excluded.cooldown_until",
                (
                    url,
                    (
                        datetime.now(UTC)
                        + timedelta(seconds=self._cfg.proxy.cooldown_sec)
                    ).isoformat(),
                ),
            )


def pick_warmup(cfg: AppConfig) -> list[str]:
    import random

    lo, hi = cfg.servers.warmup_count
    count = min(random.randint(lo, hi), len(cfg.servers.warmup_invites))
    return random.sample(list(cfg.servers.warmup_invites), count)