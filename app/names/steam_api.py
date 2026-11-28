from __future__ import annotations

import random
import os

import httpx

from app.errors import NamePoolExhausted


class SteamApiProvider:
    """Steam Web API; anahtar yoksa public arama ucunu kullanir."""

    SEARCH = "https://steamcommunity.com/actions/SearchApps/{}"
    SUMMARIES = "https://api.steampowered.com/ISteamUser/GetPlayerSummaries/v2/"

    def __init__(self, client: httpx.AsyncClient) -> None:
        self._client = client

    async def _search(self, term: str) -> list[str]:
        r = await self._client.get(self.SEARCH.format(term))
        if r.status_code != 200:
            return []
        try:
            data = r.json()
        except ValueError:
            return []
        return [str(item.get("name", "")) for item in data if item.get("name")]

    async def _random_ids(self, n: int) -> list[str]:
        key = os.getenv("STEAM_API_KEY", "")
        if not key:
            return []
        ids = [str(random.randint(76561197960265728, 76561202255233023)) for _ in range(n)]
        r = await self._client.get(
            self.SUMMARIES, params={"key": key, "steamids": ",".join(ids)}
        )
        if r.status_code != 200:
            return []
        players = r.json().get("response", {}).get("players", [])
        return [p.get("personaname", "") for p in players if p.get("personaname")]

    async def sample(self, n: int) -> list[str]:
        names: list[str] = []
        names.extend(await self._random_ids(n))
        if len(names) < n:
            seeds = ["a", "b", "c", "d", "e", "f", "g", "h", "m", "s", "t", "z"]
            random.shuffle(seeds)
            for seed in seeds:
                names.extend(await self._search(seed))
                if len(names) >= n * 3:
                    break
        if not names:
            raise NamePoolExhausted("steam api bos dondu")
        return names