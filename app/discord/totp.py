from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time
from typing import Any

import httpx


def generate_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def code_for(secret: str, at: float | None = None) -> str:
    key = base64.b32decode(secret + "=" * (-len(secret) % 8))
    counter = int((at or time.time()) // 30)
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    binary = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return f"{binary % 1_000_000:06d}"


async def enable(client: httpx.AsyncClient, headers: dict[str, str], password: str) -> dict[str, Any]:
    secret = generate_secret()
    payload = {"password": password, "secret": secret, "code": code_for(secret)}
    r = await client.post(
        "https://discord.com/api/v9/users/@me/mfa/totp/enable",
        headers=headers,
        json=payload,
        timeout=30,
    )
    r.raise_for_status()
    data = r.json()
    data["secret"] = secret
    return data