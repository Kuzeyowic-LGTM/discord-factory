from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from app.config import AppConfig
from app.models import CaptchaChallenge, Profile, SolveResult


@dataclass(slots=True)
class SolverContext:
    challenge: CaptchaChallenge
    profile: Profile
    proxy_url: str | None
    config: AppConfig
    page: object | None = None       # playwright Page
    frame: object | None = None      # hcaptcha iframe
    http_post: object | None = None  # Callable[[str, dict], Awaitable[...]]


class CaptchaSolver(Protocol):
    layer: str

    async def applicable(self, ctx: SolverContext) -> bool: ...
    async def solve(self, ctx: SolverContext) -> SolveResult: ...