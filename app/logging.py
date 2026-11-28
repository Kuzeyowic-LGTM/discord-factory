from __future__ import annotations

import logging
import re
from typing import Any

import structlog

_TOKEN_RE = re.compile(r"[A-Za-z0-9_-]{24,28}\.[A-Za-z0-9_-]{6}\.[A-Za-z0-9_-]{27,40}")
_EMAIL_RE = re.compile(r"([a-zA-Z0-9._%+-]{1,2})[a-zA-Z0-9._%+-]*(@[^\s]+)")
_SENSITIVE = {"password", "token", "captcha_key", "authorization", "secret"}


def _redact(value: str) -> str:
    value = _TOKEN_RE.sub(lambda m: m.group(0)[:8] + "…" + m.group(0)[-4:], value)
    return _EMAIL_RE.sub(r"\1***\2", value)


def redaction_processor(
    _logger: Any, _method: str, event: dict[str, Any]
) -> dict[str, Any]:
    for key, val in list(event.items()):
        if isinstance(val, str):
            event[key] = "***" if key.lower() in _SENSITIVE else _redact(val)
        elif isinstance(val, dict):
            event[key] = {
                k: ("***" if k.lower() in _SENSITIVE else v) for k, v in val.items()
            }
    return event


def configure_logging(level: str = "INFO", json_lines: bool = True) -> None:
    logging.basicConfig(level=level, format="%(message)s")
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            redaction_processor,
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer()
            if json_lines
            else structlog.dev.ConsoleRenderer(colors=True),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(
            getattr(logging, level.upper(), logging.INFO)
        ),
        cache_logger_on_first_use=True,
    )