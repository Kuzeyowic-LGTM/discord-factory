from __future__ import annotations

from app.mail.extract import extract_link, is_verification
from app.models import Message


def _msg(text: str, html: str = "", sender: str = "noreply@discord.com") -> Message:
    return Message(subject="Verify Email", sender=sender, text=text, html=html)


def test_dogrulama_maili_taninir() -> None:
    assert is_verification(_msg("hi"))


def test_click_link_cikarilir() -> None:
    link = extract_link(_msg("https://click.discord.com/ls/click?upn=abc"))
    assert link is not None
    assert link.startswith("https://click.discord.com/ls/click")


def test_html_icinden_link() -> None:
    link = extract_link(_msg("", '<a href="https://click.discord.com/ls/click?x=1">v</a>'))
    assert link is not None


def test_duz_link_yedegi() -> None:
    link = extract_link(_msg("https://discord.com/verify?token=abc"))
    assert link is not None


def test_link_yoksa_none() -> None:
    assert extract_link(_msg("merhaba")) is None