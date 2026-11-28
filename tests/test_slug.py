from __future__ import annotations

import pytest

from app.config import AppConfig
from app.names.slug import slugify, validate, with_suffix


def test_emoji_ve_bosluk_temizlenir(cfg: AppConfig) -> None:
    assert slugify("Dark 🔥 Knight", cfg.names.slug) == "dark_knight"


def test_gecersiz_karakterler_ayiriciya_doner(cfg: AppConfig) -> None:
    assert slugify("a!!b??c", cfg.names.slug) == "a_b_c"


def test_ardisik_ayirici_birlesir(cfg: AppConfig) -> None:
    assert slugify("a...b___c", cfg.names.slug) == "a.b_c"


def test_kenar_ayirici_kirpilir(cfg: AppConfig) -> None:
    assert slugify("__abc..", cfg.names.slug) == "abc"


@pytest.mark.parametrize("name", ["", "a", "abcdefghijklmnopqrstu", "abc..def", "a__b", "everyone"])
def test_gecersiz_adlar(cfg: AppConfig, name: str) -> None:
    ok, _ = validate(name, cfg.names)
    assert not ok


def test_gecerli_ad(cfg: AppConfig) -> None:
    ok, reason = validate("dark_knight", cfg.names)
    assert ok, reason


def test_sonek_uzunluk_sinirini_asmaz(cfg: AppConfig) -> None:
    out = with_suffix("a" * 20, 42, cfg.names)
    assert len(out) <= cfg.names.length[1]
    assert out.endswith("_42")


def test_sonek_araligi(cfg: AppConfig) -> None:
    out = with_suffix("abc", 10, cfg.names)
    assert out == "abc_10"