from __future__ import annotations

import pytest

from app.config import AppConfig


@pytest.fixture()
def cfg() -> AppConfig:
    return AppConfig()