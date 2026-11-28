from __future__ import annotations

import json
from pathlib import Path

from app.config import AppConfig
from app.storage import Storage


def mask(token: str) -> str:
    if len(token) < 16:
        return token
    return f"{token[:8]}…{token[-4:]}"


async def write(store: Storage, cfg: AppConfig) -> tuple[Path, Path]:
    rows = await store.summary()
    payload = []
    for row in rows:
        account = await store.get_account(row["id"])
        if account is None:
            continue
        payload.append(
            {
                "id": account.id,
                "status": account.status.value,
                "username": account.username,
                "email": account.email,
                "discord_id": account.discord_id,
                "reason": account.reason,
                "token": mask(account.token) if cfg.output.mask_tokens else account.token,
                "totp": bool(account.totp_secret),
                "updated_at": account.updated_at.isoformat() if account.updated_at else None,
            }
        )
    json_path = Path(cfg.output.json_path)
    txt_path = Path(cfg.output.txt_path)
    json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    lines = [
        f"{p['status']:<20} {p['username']:<24} {p['email']:<32} {p['reason']}" for p in payload
    ]
    txt_path.write_text("\n".join(lines), encoding="utf-8")
    return json_path, txt_path