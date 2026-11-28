from __future__ import annotations

import asyncio
import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Iterable

from app.crypto import Vault
from app.errors import IllegalTransition
from app.models import Account, AccountStatus, InviteKind
from app.state import assert_transition

SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (
    id TEXT PRIMARY KEY,
    status TEXT NOT NULL,
    email TEXT NOT NULL DEFAULT '',
    mail_provider TEXT NOT NULL DEFAULT '',
    mail_handle TEXT NOT NULL DEFAULT '',
    display_name TEXT NOT NULL DEFAULT '',
    username TEXT NOT NULL DEFAULT '',
    password_enc TEXT NOT NULL DEFAULT '',
    token_enc TEXT NOT NULL DEFAULT '',
    totp_secret_enc TEXT NOT NULL DEFAULT '',
    discord_id TEXT NOT NULL DEFAULT '',
    proxy_url TEXT,
    fingerprint TEXT NOT NULL DEFAULT '',
    reason TEXT NOT NULL DEFAULT '',
    step_attempts TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id TEXT,
    ts TEXT NOT NULL,
    level TEXT NOT NULL,
    step TEXT NOT NULL,
    code TEXT NOT NULL,
    message TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS domains (
    domain TEXT PRIMARY KEY,
    ok INTEGER NOT NULL DEFAULT 0,
    fail INTEGER NOT NULL DEFAULT 0,
    blocked INTEGER NOT NULL DEFAULT 0,
    checked_at TEXT
);
CREATE TABLE IF NOT EXISTS proxies (
    url TEXT PRIMARY KEY,
    fail_count INTEGER NOT NULL DEFAULT 0,
    cooldown_until TEXT,
    last_ok TEXT
);
CREATE TABLE IF NOT EXISTS invites (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id TEXT NOT NULL,
    code TEXT NOT NULL,
    kind TEXT NOT NULL,
    result TEXT NOT NULL,
    retry_after REAL,
    ts TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now(UTC).isoformat()


class Storage:
    def __init__(self, path: Path, vault: Vault) -> None:
        self._path = path
        self._vault = vault
        self._lock = asyncio.Lock()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._path, timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    def init_sync(self) -> None:
        with self._connect() as conn:
            conn.executescript(SCHEMA)

    async def init(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(self.init_sync)

    # --- hesap ---
    def _insert_sync(self, account_id: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO accounts (id, status, created_at, updated_at)"
                " VALUES (?, ?, ?, ?)",
                (account_id, AccountStatus.PENDING.value, _now(), _now()),
            )

    async def create_account(self, account_id: str) -> None:
        await asyncio.to_thread(self._insert_sync, account_id)

    def _row_sync(self, account_id: str) -> sqlite3.Row | None:
        with self._connect() as conn:
            cur = conn.execute("SELECT * FROM accounts WHERE id = ?", (account_id,))
            return cur.fetchone()

    def _to_account(self, row: sqlite3.Row) -> Account:
        return Account(
            id=row["id"],
            status=AccountStatus(row["status"]),
            email=row["email"],
            mail_provider=row["mail_provider"],
            mail_handle=row["mail_handle"],
            display_name=row["display_name"],
            username=row["username"],
            password=self._vault.open_optional(row["password_enc"]) or "",
            token=self._vault.open_optional(row["token_enc"]) or "",
            totp_secret=self._vault.open_optional(row["totp_secret_enc"]) or "",
            discord_id=row["discord_id"],
            proxy_url=row["proxy_url"],
            fingerprint=row["fingerprint"],
            reason=row["reason"],
            step_attempts=json.loads(row["step_attempts"]),
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )

    async def get_account(self, account_id: str) -> Account | None:
        row = await asyncio.to_thread(self._row_sync, account_id)
        return None if row is None else self._to_account(row)

    def _all_sync(self) -> list[sqlite3.Row]:
        with self._connect() as conn:
            return list(conn.execute("SELECT * FROM accounts ORDER BY created_at"))

    async def all_accounts(self) -> list[Account]:
        return [self._to_account(r) for r in await asyncio.to_thread(self._all_sync)]

    def _update_sync(self, account_id: str, fields: dict[str, Any]) -> None:
        cols = ", ".join(f"{k} = ?" for k in fields)
        with self._connect() as conn:
            conn.execute(
                f"UPDATE accounts SET {cols}, updated_at = ? WHERE id = ?",
                (*fields.values(), _now(), account_id),
            )

    async def update(self, account_id: str, **fields: Any) -> None:
        if "password" in fields:
            fields["password_enc"] = self._vault.seal_optional(fields.pop("password"))
        if "token" in fields:
            fields["token_enc"] = self._vault.seal_optional(fields.pop("token"))
        if "totp_secret" in fields:
            fields["totp_secret_enc"] = self._vault.seal_optional(fields.pop("totp_secret"))
        if not fields:
            return
        await asyncio.to_thread(self._update_sync, account_id, fields)

    async def transition(
        self, account_id: str, target: AccountStatus, reason: str = ""
    ) -> None:
        async with self._lock:
            account = await self.get_account(account_id)
            if account is None:
                raise IllegalTransition(f"{account_id} yok")
            assert_transition(account.status, target)
            await self.update(account_id, status=target.value, reason=reason)

    def _bump_sync(self, account_id: str, step: str) -> int:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT step_attempts FROM accounts WHERE id = ?", (account_id,)
            ).fetchone()
            attempts: dict[str, int] = json.loads(row["step_attempts"]) if row else {}
            attempts[step] = attempts.get(step, 0) + 1
            conn.execute(
                "UPDATE accounts SET step_attempts = ? WHERE id = ?",
                (json.dumps(attempts), account_id),
            )
            return attempts[step]

    async def bump_attempt(self, account_id: str, step: str) -> int:
        return await asyncio.to_thread(self._bump_sync, account_id, step)

    # --- event ---
    def _event_sync(
        self, account_id: str | None, level: str, step: str, code: str, message: str
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO events (account_id, ts, level, step, code, message)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (account_id, _now(), level, step, code, message[:2000]),
            )

    async def event(
        self,
        account_id: str | None,
        level: str,
        step: str,
        code: str,
        message: str = "",
    ) -> None:
        await asyncio.to_thread(self._event_sync, account_id, level, step, code, message)

    def _events_sync(self, account_id: str) -> list[sqlite3.Row]:
        with self._connect() as conn:
            return list(
                conn.execute(
                    "SELECT * FROM events WHERE account_id = ? ORDER BY id", (account_id,)
                )
            )

    async def events(self, account_id: str) -> list[dict[str, Any]]:
        rows = await asyncio.to_thread(self._events_sync, account_id)
        return [dict(r) for r in rows]

    # --- domain ---
    def _domain_sync(self, domain: str, ok: bool) -> None:
        col = "ok" if ok else "fail"
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO domains (domain, checked_at) VALUES (?, ?)"
                " ON CONFLICT(domain) DO UPDATE SET"
                f" {col} = {col} + 1, checked_at = excluded.checked_at",
                (domain, _now()),
            )

    async def record_domain(self, domain: str, ok: bool) -> None:
        await asyncio.to_thread(self._domain_sync, domain, ok)

    def _blocked_sync(self) -> set[str]:
        with self._connect() as conn:
            return {
                r["domain"] for r in conn.execute("SELECT domain FROM domains WHERE blocked = 1")
            }

    async def blocked_domains(self) -> set[str]:
        return await asyncio.to_thread(self._blocked_sync)

    def _block_sync(self, domain: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO domains (domain, blocked, checked_at) VALUES (?, 1, ?)"
                " ON CONFLICT(domain) DO UPDATE SET blocked = 1",
                (domain, _now()),
            )

    async def block_domain(self, domain: str) -> None:
        await asyncio.to_thread(self._block_sync, domain)

    # --- invite ---
    def _invite_sync(
        self, account_id: str, code: str, kind: InviteKind, result: str, retry_after: float | None
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO invites (account_id, code, kind, result, retry_after, ts)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (account_id, code, kind.value, result, retry_after, _now()),
            )

    async def record_invite(
        self,
        account_id: str,
        code: str,
        kind: InviteKind,
        result: str,
        retry_after: float | None = None,
    ) -> None:
        await asyncio.to_thread(
            self._invite_sync, account_id, code, kind, result, retry_after
        )

    def _summary_sync(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, status, username, email, discord_id, reason, updated_at"
                " FROM accounts ORDER BY created_at"
            )
            return [dict(r) for r in rows]

    async def summary(self) -> list[dict[str, Any]]:
        return await asyncio.to_thread(self._summary_sync)


def iter_pending(accounts: Iterable[Account]) -> list[Account]:
    from app.models import TERMINAL

    return [a for a in accounts if a.status not in TERMINAL]