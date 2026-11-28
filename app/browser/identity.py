from __future__ import annotations

import base64
import json
import random
import time
from datetime import UTC, datetime

import httpx

from app.config import AppConfig
from app.models import Profile

_BUILD_TTL = 21600
_build_cache: dict[str, object] = {"value": 0, "at": 0.0}


def b64_json(payload: dict[str, object]) -> str:
    return base64.b64encode(json.dumps(payload, separators=(",", ":")).encode()).decode()


async def fetch_build_number(client: httpx.AsyncClient, cfg: AppConfig) -> int:
    now = time.time()
    cached = float(_build_cache["at"])
    if cached and now - cached < min(_BUILD_TTL, cfg.discord.super_properties_ttl_sec):
        return int(_build_cache["value"])
    build = 0
    try:
        r = await client.get("https://discord.com/app", timeout=20)
        import re

        match = re.search(r'"?BUILD_NUMBER"?\s*[:=]\s*"?(\d{4,7})', r.text)
        if match:
            build = int(match.group(1))
    except Exception:
        build = 0
    if build == 0:
        build = int(_build_cache["value"]) or 350000
    _build_cache["value"] = build
    _build_cache["at"] = now
    return build


async def super_properties(client: httpx.AsyncClient, profile: Profile, cfg: AppConfig) -> str:
    build = await fetch_build_number(client, cfg)
    payload = {
        "os": "Windows" if "Windows" in profile.user_agent else "Mac OS X",
        "browser": "Chrome",
        "device": "",
        "system_locale": profile.locale,
        "browser_user_agent": profile.user_agent,
        "browser_version": "131.0.0.0",
        "os_version": "10",
        "referrer": "",
        "referring_domain": "",
        "referrer_current": "",
        "referring_domain_current": "",
        "release_channel": "stable",
        "client_build_number": build,
        "client_event_source": None,
        "client_heartbeat_session_id": "",
    }
    return b64_json(payload)


async def create_fingerprint(client: httpx.AsyncClient, cfg: AppConfig, headers: dict[str, str]) -> str:
    r = await client.post(
        f"https://discord.com{cfg.discord.fingerprint_endpoint}", headers=headers, json={}
    )
    if r.status_code >= 400:
        raise RuntimeError(f"fingerprint alinamadi: {r.status_code}")
    return str(r.json().get("fingerprint", ""))


def new_installation_id() -> str:
    snowflake = random.randint(10**17, 10**18)
    return f"{snowflake}.{''.join(random.choice('abcdefghijklmnopqrstuvwxyz0123456789') for _ in range(27))}"


def context_properties(location: str) -> str:
    return b64_json({"location": location})


def browser_headers(profile: Profile) -> dict[str, str]:
    headers = {
        "X-Super-Properties": profile.super_properties,
        "X-Fingerprint": profile.fingerprint,
        "X-Debug-Options": "bugReporterEnabled",
        "X-Discord-Locale": profile.locale,
        "X-Discord-Timezone": profile.timezone,
        "Origin": "https://discord.com",
        "Referer": "https://discord.com/register",
        "User-Agent": profile.user_agent,
        "Accept-Language": f"{profile.locale},en-US;q=0.8",
        **profile.sec_ch_ua,
    }
    if profile.installation_id:
        headers["X-Installation-ID"] = profile.installation_id
    return headers


def touch(profile: Profile) -> None:
    profile.super_properties_at = datetime.now(UTC)