from __future__ import annotations

from typing import Any

from app.discord.http import DiscordHTTP
from app.models import InviteInfo, Profile

QUARANTINED = 1 << 44
DISABLED_SUSPICIOUS = 1 << 35
REQUIRE_PHONE = {"REQUIRE_VERIFIED_PHONE", "REQUIRE_REVERIFIED_PHONE"}


def parse_invite(payload: dict[str, Any], code: str) -> InviteInfo:
    guild = payload.get("guild") or {}
    features = guild.get("features") or []
    return InviteInfo(
        code=code,
        valid=bool(guild.get("id")),
        guild_id=guild.get("id"),
        guild_name=guild.get("name"),
        verification_level=int(guild.get("verification_level", 0)),
        member_count=int(payload.get("approximate_member_count", 0)),
        join_requests="MEMBER_VERIFICATION_GATE_ENABLED" in features,
    )


async def resolve_invite(http: DiscordHTTP, profile: Profile, code: str) -> InviteInfo:
    response = await http.request(
        "GET",
        f"/invites/{code}",
        profile=profile,
        params={"with_counts": "true"},
        retry_captcha=False,
    )
    if response.status_code != 200:
        return InviteInfo(code=code, valid=False)
    return parse_invite(response.json(), code)


def account_gates(me: dict[str, Any]) -> tuple[bool, bool, list[str]]:
    flags = int(me.get("flags", 0))
    actions = [str(a) for a in me.get("required_actions", [])]
    quarantined = bool(flags & QUARANTINED)
    disabled = bool(flags & DISABLED_SUSPICIOUS)
    phone = any(a in REQUIRE_PHONE for a in actions)
    return quarantined, disabled, (["phone"] if phone else [])


async def location_metadata(http: DiscordHTTP, profile: Profile) -> dict[str, Any]:
    response = await http.request("GET", "/auth/location-metadata", profile=profile)
    if response.status_code != 200:
        return {"consent_required": True, "promotional_email_opt_in": {"required": False}}
    return response.json()