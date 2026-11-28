from __future__ import annotations

from app.errors import IllegalTransition
from app.models import ALLOWED, TERMINAL, AccountStatus


def assert_transition(current: AccountStatus, target: AccountStatus) -> None:
    if current is target:
        return
    if current in TERMINAL:
        raise IllegalTransition(f"{current} terminal, {target} hedeflenemez")
    allowed = ALLOWED.get(current, frozenset())
    if target not in allowed:
        raise IllegalTransition(f"{current} -> {target} izinli degil")


def next_after_resume(current: AccountStatus) -> AccountStatus:
    """Resume icin yeniden baslanacak adim."""
    mapping = {
        AccountStatus.RATE_LIMITED: AccountStatus.CAPTCHA_PENDING,
        AccountStatus.PROXY_DEAD: AccountStatus.PENDING,
    }
    return mapping.get(current, current)