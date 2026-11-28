from __future__ import annotations

import asyncio
import random
import string

import httpx

from app.errors import MailError
from app.models import Mailbox, Message
from datetime import UTC, datetime


class OneSecMailProvider:
    name = "one_sec_mail"
    BASE = "https://www.1secmail.com/api/v1/"

    def __init__(self, client: httpx.AsyncClient) -> None:
        self._client = client

    async def create(self) -> Mailbox:
        r = await self._client.get(f"{self.BASE}?action=getDomainList")
        r.raise_for_status()
        domains = r.json()
        if not domains:
            raise MailError("1secmail domain yok")
        domain = random.choice(domains)
        local = "".join(random.choice(string.ascii_lowercase + string.digits) for _ in range(12))
        return Mailbox(
            address=f"{local}@{domain}",
            provider=self.name,
            handle=f"{local}:{domain}",
            domain=domain,
            created_at=datetime.now(UTC),
        )

    async def poll(self, box: Mailbox, *, timeout: float, matcher) -> Message | None:
        login, domain = box.handle.split(":", 1)
        deadline = asyncio.get_running_loop().time() + timeout
        while asyncio.get_running_loop().time() < deadline:
            r = await self._client.get(
                f"{self.BASE}?action=getMessages&login={login}&domain={domain}"
            )
            if r.status_code == 200:
                for item in r.json():
                    msg = await self._fetch(login, domain, item["id"])
                    if msg is not None and matcher(msg):
                        return msg
            await asyncio.sleep(10)
        return None

    async def _fetch(self, login: str, domain: str, message_id: int) -> Message | None:
        r = await self._client.get(
            f"{self.BASE}?action=readMessage&login={login}&domain={domain}&id={message_id}"
        )
        if r.status_code != 200:
            return None
        data = r.json()
        return Message(
            subject=data.get("subject", ""),
            sender=data.get("from", ""),
            text=data.get("textBody", "") or "",
            html=data.get("body", "") or "",
        )

    async def close(self, box: Mailbox) -> None:
        return None