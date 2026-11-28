from __future__ import annotations

import asyncio
import random
import string
from typing import Any

import httpx

from app.errors import MailError
from app.models import Mailbox, Message


class MailTmProvider:
    """mail.tm REST istemcisi."""

    name = "mailtm"
    BASE = "https://api.mail.tm"

    def __init__(self, client: httpx.AsyncClient) -> None:
        self._client = client

    async def _domains(self) -> list[str]:
        r = await self._client.get(f"{self.BASE}/domains")
        r.raise_for_status()
        data = r.json()
        return [d["domain"] for d in data.get("hydra:member", []) if d.get("isActive")]

    def _password(self) -> str:
        alphabet = string.ascii_letters + string.digits + "!@#$%"
        return "".join(random.choice(alphabet) for _ in range(20))

    async def create(self) -> Mailbox:
        domains = await self._domains()
        if not domains:
            raise MailError("mail.tm domain listesi bos")
        domain = random.choice(domains)
        local = "".join(random.choice(string.ascii_lowercase + string.digits) for _ in range(12))
        address = f"{local}@{domain}"
        password = self._password()

        r = await self._client.post(
            f"{self.BASE}/accounts", json={"address": address, "password": password}
        )
        if r.status_code >= 400:
            raise MailError(f"mail.tm hesap: {r.status_code} {r.text[:200]}")

        r = await self._client.post(
            f"{self.BASE}/token", json={"address": address, "password": password}
        )
        if r.status_code >= 400:
            raise MailError(f"mail.tm token: {r.status_code}")
        token = r.json().get("token", "")
        box = Mailbox(
            address=address,
            provider=self.name,
            handle=token,
            domain=domain,
            created_at=Mailbox.__dataclass_fields__["created_at"].default
            if False
            else __import__("datetime").datetime.now(__import__("datetime").UTC),
        )
        return box

    def _headers(self, box: Mailbox) -> dict[str, str]:
        return {"Authorization": f"Bearer {box.handle}"}

    async def poll(
        self, box: Mailbox, *, timeout: float, matcher
    ) -> Message | None:
        deadline = asyncio.get_running_loop().time() + timeout
        while asyncio.get_running_loop().time() < deadline:
            r = await self._client.get(f"{self.BASE}/messages", headers=self._headers(box))
            if r.status_code == 200:
                for item in r.json().get("hydra:member", []):
                    msg = await self._fetch(box, item["id"])
                    if msg is not None and matcher(msg):
                        return msg
            await asyncio.sleep(10)
        return None

    async def _fetch(self, box: Mailbox, message_id: str) -> Message | None:
        r = await self._client.get(
            f"{self.BASE}/messages/{message_id}", headers=self._headers(box)
        )
        if r.status_code != 200:
            return None
        data: dict[str, Any] = r.json()
        return Message(
            subject=data.get("subject", ""),
            sender=str(data.get("from", {}).get("address", "")),
            text=data.get("text", "") or "",
            html="".join(data.get("html", []) or []),
        )

    async def close(self, box: Mailbox) -> None:
        await self._client.delete(f"{self.BASE}/accounts/{box.address}", headers=self._headers(box))