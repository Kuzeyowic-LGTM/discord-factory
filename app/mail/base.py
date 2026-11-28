from __future__ import annotations

from typing import Awaitable, Callable, Protocol

from app.models import Mailbox, Message


class MailProvider(Protocol):
    name: str

    async def create(self) -> Mailbox: ...
    async def poll(
        self,
        box: Mailbox,
        *,
        timeout: float,
        matcher: Callable[[Message], bool],
    ) -> Message | None: ...
    async def close(self, box: Mailbox) -> None: ...


MessageMatcher = Callable[[Message], bool]
MaybeAwait = Awaitable[None]