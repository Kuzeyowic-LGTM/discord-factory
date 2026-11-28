from __future__ import annotations

import pytest

from app.errors import IllegalTransition
from app.models import AccountStatus
from app.state import assert_transition, next_after_resume


def test_izinli_gecis() -> None:
    assert_transition(AccountStatus.PENDING, AccountStatus.PROXY_ASSIGNED)


def test_izinsiz_gecis() -> None:
    with pytest.raises(IllegalTransition):
        assert_transition(AccountStatus.PENDING, AccountStatus.JOINED_TARGET)


def test_terminal_gecis_yok() -> None:
    with pytest.raises(IllegalTransition):
        assert_transition(AccountStatus.JOINED_TARGET, AccountStatus.PENDING)


def test_rate_limited_resume() -> None:
    assert next_after_resume(AccountStatus.RATE_LIMITED) is AccountStatus.CAPTCHA_PENDING