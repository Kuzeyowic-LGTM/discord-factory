from __future__ import annotations

import re

from app.models import Message

VERIFY_SENDER_RE = re.compile(r"(noreply|no-reply|verify)@discord\.com", re.I)
VERIFY_SUBJECT_RE = re.compile(r"(verify|dogrula|e-?posta|email)", re.I)
CLICK_RE = re.compile(r"https://click\.discord\.com/[^\s\"'<>\)]+")
PLAIN_FALLBACK_RE = re.compile(r"https://discord\.com/verify[^\s\"'<>\)]+")


def is_verification(msg: Message) -> bool:
    if VERIFY_SENDER_RE.search(msg.sender):
        return True
    return bool(VERIFY_SUBJECT_RE.search(msg.subject))


def extract_link(msg: Message) -> str | None:
    for blob in (msg.text, msg.html):
        match = CLICK_RE.search(blob)
        if match:
            return match.group(0).rstrip(".,;")
    for blob in (msg.text, msg.html):
        match = PLAIN_FALLBACK_RE.search(blob)
        if match:
            return match.group(0).rstrip(".,;")
    return None