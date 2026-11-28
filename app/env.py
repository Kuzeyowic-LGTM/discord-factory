from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv  # type: ignore[import-untyped]


def load_env(path: Path = Path(".env")) -> None:
    if path.exists():
        load_dotenv(path)


def require(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"{name} tanimli degil")
    return value


def optional(name: str) -> str | None:
    value = os.getenv(name, "").strip()
    return value or None