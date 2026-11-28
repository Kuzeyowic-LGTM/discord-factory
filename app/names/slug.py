from __future__ import annotations

import re
import unicodedata

from app.config import SlugCfg, NamesCfg

_EMOJI_RE = re.compile(
    "[" "\U0001F300-\U0001FAFF" "\U00002600-\U000027BF" "\U0001F000-\U0001F0FF" "]+",
    flags=re.UNICODE,
)
_ALLOWED_RE = re.compile(r"[^a-z0-9._]+")
_RESERVED = {"everyone", "here", "system message"}
_FORBIDDEN_SUBSTR = ("@", "#", ":", "```")


def slugify(raw: str, cfg: SlugCfg) -> str:
    value = raw.strip()
    if cfg.strip_emoji:
        value = _EMOJI_RE.sub("", value)
    value = unicodedata.normalize("NFKD", value)
    value = value.encode("ascii", "ignore").decode()
    if cfg.lowercase:
        value = value.lower()
    else:
        value = value.lower()
    value = re.sub(r"\s+", cfg.separator, value)
    value = _ALLOWED_RE.sub(cfg.separator, value)
    if cfg.collapse_repeats:
        value = re.sub(rf"{re.escape(cfg.separator)}{{2,}}", cfg.separator, value)
        value = re.sub(r"\.{2,}", ".", value)
    value = re.sub(r"_{2,}", "_", value)
    if cfg.trim_separators:
        value = value.strip("._")
    return value


def validate(slug: str, cfg: NamesCfg) -> tuple[bool, str]:
    lo, hi = cfg.length
    if not slug:
        return False, "bos"
    if not (lo <= len(slug) <= hi):
        return False, f"uzunluk {len(slug)}"
    if slug[0] in "._" or slug[-1] in "._":
        return False, "kenarda ayirici"
    if ".." in slug or "__" in slug:
        return False, "ardisik ayirici"
    if any(sub in slug for sub in _FORBIDDEN_SUBSTR):
        return False, "yasak alt dizi"
    if slug in _RESERVED:
        return False, "rezerve"
    for word in cfg.reserved_extra:
        if word in slug:
            return False, f"rezerve kelime: {word}"
    return True, ""


def with_suffix(slug: str, suffix: int, cfg: NamesCfg) -> str:
    lo, hi = cfg.length
    out = f"{slug}_{suffix}"
    if len(out) > hi:
        out = f"{slug[: hi - len(str(suffix)) - 1]}_{suffix}"
    return out