from __future__ import annotations

from cryptography.fernet import Fernet, InvalidToken


class Vault:
    """Sifre ve token'lari DB'de sifreli tutar."""

    def __init__(self, key: str) -> None:
        if not key:
            raise ValueError("STATE_KEY bos")
        self._fernet = Fernet(key.encode())

    def seal(self, value: str) -> str:
        return self._fernet.encrypt(value.encode()).decode()

    def open(self, value: str) -> str:
        try:
            return self._fernet.decrypt(value.encode()).decode()
        except InvalidToken as exc:  # pragma: no cover
            raise ValueError("cozulemeyen sifreli deger") from exc

    def seal_optional(self, value: str | None) -> str | None:
        return None if value is None else self.seal(value)

    def open_optional(self, value: str | None) -> str | None:
        return None if value is None else self.open(value)