from __future__ import annotations

import asyncio
import email
import imaplib
import os
import random
import re
import string
from datetime import UTC, datetime
from email.message import Message as PyMessage

from app.errors import MailError
from app.models import Mailbox, Message


class ImapCatchAllProvider:
    """Kendi catch-all domaininde klasor acan IMAP yedek saglayici."""

    name = "imap"

    def __init__(self, host: str, port: int, user: str, password_env: str, prefix: str, domain: str) -> None:
        self._host = host
        self._port = port
        self._user = user
        self._password_env = password_env
        self._prefix = prefix
        self._domain = domain

    def _password(self) -> str:
        value = os.getenv(self._password_env, "")
        if not value:
            raise MailError(f"{self._password_env} bos")
        return value

    async def create(self) -> Mailbox:
        if not self._domain:
            raise MailError("imap.domain tanimli degil")
        tag = "".join(random.choice(string.ascii_lowercase + string.digits) for _ in range(10))
        address = f"{self._prefix}{tag}@{self._domain}"
        folder = f"{self._prefix}{tag}"
        await asyncio.to_thread(self._ensure_folder, folder)
        return Mailbox(
            address=address,
            provider=self.name,
            handle=folder,
            domain=self._domain,
            created_at=datetime.now(UTC),
        )

    def _conn(self) -> imaplib.IMAP4_SSL:
        conn = imaplib.IMAP4_SSL(self._host, self._port)
        conn.login(self._user, self._password())
        return conn

    def _ensure_folder(self, folder: str) -> None:
        conn = self._conn()
        try:
            conn.create(folder)
        finally:
            conn.logout()

    def _search(self, folder: str) -> list[bytes]:
        conn = self._conn()
        try:
            conn.select(folder)
            typ, data = conn.search(None, "UNSEEN")
            if typ != "OK":
                return []
            return data[0].split() if data and data[0] else []
        finally:
            conn.logout()

    def _read(self, folder: str, uid: bytes) -> Message | None:
        conn = self._conn()
        try:
            conn.select(folder)
            typ, data = conn.fetch(uid, "(RFC822)")
            if typ != "OK" or not data:
                return None
            raw = next((part[1] for part in data if isinstance(part, tuple)), None)
            if raw is None:
                return None
            parsed = email.message_from_bytes(raw)
            return self._convert(parsed)
        finally:
            conn.logout()

    def _convert(self, parsed: PyMessage) -> Message:
        text = ""
        html = ""
        for part in parsed.walk():
            ctype = part.get_content_type()
            if ctype == "text/plain" and not text:
                text = self._payload(part)
            elif ctype == "text/html" and not html:
                html = self._payload(part)
        return Message(
            subject=str(parsed.get("Subject", "")),
            sender=str(parsed.get("From", "")),
            text=text,
            html=html,
        )

    @staticmethod
    def _payload(part: PyMessage) -> str:
        payload = part.get_payload(decode=True)
        if not isinstance(payload, bytes):
            return ""
        charset = part.get_content_charset() or "utf-8"
        return payload.decode(charset, errors="replace")

    async def poll(self, box: Mailbox, *, timeout: float, matcher) -> Message | None:
        deadline = asyncio.get_running_loop().time() + timeout
        while asyncio.get_running_loop().time() < deadline:
            uids = await asyncio.to_thread(self._search, box.handle)
            for uid in uids:
                msg = await asyncio.to_thread(self._read, box.handle, uid)
                if msg is not None and matcher(msg):
                    return msg
            await asyncio.sleep(10)
        return None

    async def close(self, box: Mailbox) -> None:
        return None


LINK_RE = re.compile(r"https://click\.discord\.com/[^\s\"'<>]+")