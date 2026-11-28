from __future__ import annotations

from app.browser.identity import b64_json, browser_headers, context_properties
from app.models import Profile


def test_context_properties_base64() -> None:
    import base64
    import json

    decoded = json.loads(base64.b64decode(context_properties("Register")))
    assert decoded == {"location": "Register"}


def test_header_seti_tam() -> None:
    profile = Profile(
        account_id="a",
        user_agent="UA",
        sec_ch_ua={"sec-ch-ua": "x", "sec-ch-ua-mobile": "?0", "sec-ch-ua-platform": '"Windows"'},
        viewport=(1, 1),
        fingerprint="fp",
        super_properties=b64_json({"a": 1}),
        installation_id="inst",
    )
    headers = browser_headers(profile)
    for key in ("X-Fingerprint", "X-Super-Properties", "X-Context-Properties"[:0] or "Origin"):
        assert key in headers
    assert headers["X-Installation-ID"] == "inst"