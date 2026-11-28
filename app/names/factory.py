from __future__ import annotations

import httpx

from app.config import AppConfig
from app.names.base import NameProvider
from app.names.steam_api import SteamApiProvider
from app.names.steam_scrape import SteamScrapeProvider


def build_name_provider(cfg: AppConfig, client: httpx.AsyncClient) -> NameProvider:
    return SteamApiProvider(client) if cfg.names.provider == "steam" else SteamApiProvider(client)


def build_fallback(cfg: AppConfig, client: httpx.AsyncClient) -> NameProvider:
    return SteamScrapeProvider(client)