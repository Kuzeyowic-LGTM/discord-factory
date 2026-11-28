from __future__ import annotations

import pytest

from app.crypto import Vault
from app.models import AccountStatus
from app.storage import Storage


@pytest.fixture()
def vault() -> Vault:
    from cryptography.fernet import Fernet

    return Vault(Fernet.generate_key().decode())


@pytest.mark.asyncio
async def test_sifre_sifreli_saklanir(tmp_path, vault) -> None:
    store = Storage(tmp_path / "s.db", vault)
    await store.init()
    await store.create_account("a1")
    await store.update("a1", password="gizli")
    account = await store.get_account("a1")
    assert account is not None
    assert account.password == "gizli"
    import sqlite3

    with sqlite3.connect(tmp_path / "s.db") as conn:
        raw = conn.execute("SELECT password_enc FROM accounts").fetchone()[0]
    assert raw != "gizli"


@pytest.mark.asyncio
async def test_terminal_durum_kilitli(tmp_path, vault) -> None:
    store = Storage(tmp_path / "s.db", vault)
    await store.init()
    await store.create_account("a1")
    await store.update("a1", status=AccountStatus.JOINED_TARGET.value)
    with pytest.raises(Exception):
        await store.transition("a1", AccountStatus.PENDING)