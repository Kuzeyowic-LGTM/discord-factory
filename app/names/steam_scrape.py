from __future__ import annotations

import re

import httpx

from app.errors import NamePoolExhausted

_NAME_RE = re.compile(r'class="persona_name"[^>]*>\s*<span[^>]*>([^<]{2,40})</span>')


class SteamScrapeProvider:
    """HTML yedek; profil listelerinden isim cikarir."""

    URL = "https://steamcommunity.com/comment/Profile/render/{}/-1/"

    def __init__(self, client: httpx.AsyncClient) -> None:
        self._client = client

    async def sample(self, n: int) -> list[str]:
        ids = ["76561197960287930", "76561198006409530", "76561197960435530"]
        out: list[str] = []
        for sid in ids:
            r = await self._client.get(self.URL.format(sid))
            if r.status_code == 200:
                out.extend(m.group(1).strip() for m in _NAME_RE.finditer(r.text))
            if len(out) >= n:
                break
        if not out:
            raise NamePoolExhausted("steam scrape bos")
        return out