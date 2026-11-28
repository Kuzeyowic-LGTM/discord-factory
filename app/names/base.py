from __future__ import annotations

from typing import Protocol


class NameProvider(Protocol):
    async def sample(self, n: int) -> list[str]: ...