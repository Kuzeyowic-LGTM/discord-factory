from __future__ import annotations

import asyncio

import httpx

from app.config import AppConfig
from app.errors import VerificationTimeout
from app.mail.base import MailProvider
from app.mail.extract import extract_link, is_verification
from app.models import Mailbox


async def wait_for_link(provider: MailProvider, box: Mailbox, cfg: AppConfig) -> str:
    for attempt in range(cfg.email.resend_limit + 1):
        message = await provider.poll(
            box, timeout=cfg.email.poll_timeout_sec, matcher=is_verification
        )
        if message is not None:
            link = extract_link(message)
            if link:
                return link
        if attempt < cfg.email.resend_limit:
            await asyncio.sleep(60 * (attempt + 1))
    raise VerificationTimeout("dogrulama maili gelmedi")


async def follow(client: httpx.AsyncClient, link: str) -> int:
    """Yonlendirmeleri izler, tarayici acmaz."""
    response = await client.get(link, follow_redirects=True, timeout=30)
    return response.status_code