from __future__ import annotations

import random
from collections import deque

from app.config import AppConfig
from app.errors import NamePoolExhausted
from app.names.base import NameProvider
from app.names.slug import slugify, validate
from app.models import NameCandidate


class NamePool:
    """Filtrelenmis, tekilleştirilmis aday havuzu."""

    def __init__(self, provider: NameProvider, cfg: AppConfig) -> None:
        self._provider = provider
        self._cfg = cfg
        self._queue: deque[NameCandidate] = deque()
        self._seen: set[str] = set()

    async def _refill(self) -> None:
        raw = await self._provider.sample(self._cfg.names.min_pool_size * 2)
        for item in raw:
            slug = slugify(item, self._cfg.names.slug)
            if slug in self._seen:
                continue
            ok, _ = validate(slug, self._cfg.names)
            if not ok:
                continue
            self._seen.add(slug)
            self._queue.append(NameCandidate(raw=item, slug=slug))

    async def take(self, n: int = 3) -> list[NameCandidate]:
        while len(self._queue) < n:
            before = len(self._queue)
            await self._refill()
            if len(self._queue) == before:
                raise NamePoolExhausted("aday havuzu tukendi")
        picked = [self._queue.popleft() for _ in range(n)]
        random.shuffle(picked)
        return picked

    def suffix_candidates(self, base: NameCandidate, count: int) -> list[str]:
        lo, hi = self._cfg.names.numeric_suffix_range
        out: list[str] = []
        used: set[int] = set()
        while len(out) < count:
            num = random.randint(lo, hi)
            if num in used:
                continue
            used.add(num)
            candidate = f"{base.slug}_{num}"
            ok, _ = validate(candidate, self._cfg.names)
            if ok:
                out.append(candidate)
        return out