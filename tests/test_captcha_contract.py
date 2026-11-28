from __future__ import annotations

from app.models import CaptchaChallenge, CaptchaService


def test_captcha_yoksa_none() -> None:
    assert CaptchaChallenge.from_error_body({"email": ["bad"]}) is None


def test_enterprise_alanlari_okunur() -> None:
    body = {
        "captcha_key": ["captcha-required"],
        "captcha_sitekey": "key-1",
        "captcha_service": "hcaptcha",
        "captcha_session_id": "sess",
        "captcha_rqdata": "rq",
        "captcha_rqtoken": "rqt",
    }
    ch = CaptchaChallenge.from_error_body(body)
    assert ch is not None
    assert ch.sitekey == "key-1"
    assert ch.is_enterprise
    assert ch.headers("tok") == {
        "X-Captcha-Key": "tok",
        "X-Captcha-Session-Id": "sess",
        "X-Captcha-Rqtoken": "rqt",
    }


def test_sitekey_yoksa_none() -> None:
    assert CaptchaChallenge.from_error_body({"captcha_service": "hcaptcha"}) is None


def test_bilinmeyen_servis_hcaptcha_olur() -> None:
    ch = CaptchaChallenge.from_error_body(
        {"captcha_sitekey": "k", "captcha_service": "turnstile"}
    )
    assert ch is not None
    assert ch.service is CaptchaService.HCAPTCHA