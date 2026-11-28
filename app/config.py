from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class AccountCfg(Strict):
    count: int = Field(5, ge=1, le=500)
    password_length: int = Field(18, ge=12, le=72)
    birth_date: str = "1998-04-12"
    concurrency: int = Field(1, ge=1, le=10)
    dry_run: bool = False
    post_register_idle_sec: tuple[int, int] = (600, 1800)
    first_day_max_joins: int = Field(3, ge=1, le=10)
    enable_totp: bool = True
    pacing_sec: tuple[int, int] = (720, 900)

    @field_validator("post_register_idle_sec", "pacing_sec")
    @classmethod
    def ordered(cls, v: tuple[int, int]) -> tuple[int, int]:
        if v[0] > v[1]:
            raise ValueError("aralik sirasi bozuk")
        return v


class ImapCfg(Strict):
    host: str = ""
    port: int = 993
    user: str = ""
    password_env: str = "IMAP_PASSWORD"
    catch_all_prefix: str = "d"


class EmailCfg(Strict):
    provider_order: tuple[str, ...] = ("mailtm", "one_sec_mail", "imap")
    domain_allowlist: tuple[str, ...] = ()
    domain_denylist: tuple[str, ...] = ("mailinator.com", "guerrillamail.com")
    poll_interval_sec: int = Field(10, ge=2)
    poll_timeout_sec: int = Field(900, ge=60)
    min_inbox_lifetime_sec: int = Field(900, ge=60)
    resend_limit: int = Field(2, ge=0, le=5)
    domain_scoring: bool = True
    dbl_check: bool = True
    min_soa_age_days: int = Field(30, ge=0)
    bad_tlds: tuple[str, ...] = ("xyz", "top", "tk", "cf", "gq", "ml")
    on_domain_rejected: Literal["rotate_domain", "abort"] = "rotate_domain"
    imap: ImapCfg = ImapCfg()


class SlugCfg(Strict):
    lowercase: bool = True
    strip_emoji: bool = True
    separator: str = "_"
    collapse_repeats: bool = True
    trim_separators: bool = True


class NamesCfg(Strict):
    provider: Literal["steam"] = "steam"
    min_pool_size: int = Field(20, ge=5)
    slug: SlugCfg = SlugCfg()
    length: tuple[int, int] = (3, 20)
    numeric_suffix_range: tuple[int, int] = (10, 99)
    numeric_retry_limit: int = Field(10, ge=1, le=30)
    reserved_extra: tuple[str, ...] = ("everyone", "here", "system message", "discord")
    suggestions_rps: float = Field(0.5, gt=0)


class OllamaCfg(Strict):
    host: str = "http://127.0.0.1:11434"
    model: str = "qwen2.5-vl"
    retries: int = Field(1, ge=0, le=3)


class PaidApiCfg(Strict):
    provider: Literal["capsolver"] = "capsolver"
    key_env: str = "CAPSOLVER_KEY"


class CaptchaCfg(Strict):
    order: tuple[Literal["bypass", "accessibility", "local_vision", "paid_api"], ...] = (
        "bypass",
        "accessibility",
        "local_vision",
        "paid_api",
    )
    enterprise: bool = True
    token_ttl_sec: int = Field(110, ge=30, le=180)
    on_invalid_response: Literal["resolve_again", "fail"] = "resolve_again"
    layer_timeout_sec: int = Field(45, ge=10, le=180)
    accessibility_budget_sec: int = Field(20, ge=5, le=60)
    invisible_wait_sec: int = Field(8, ge=2, le=30)
    post_layer_verify_sec: int = Field(5, ge=1, le=20)
    grid_detect: Literal["dynamic"] = "dynamic"
    ollama: OllamaCfg = OllamaCfg()
    paid_api: PaidApiCfg = PaidApiCfg()


class ProxyCfg(Strict):
    required: bool = False
    list: tuple[str, ...] = ()
    format: str = "scheme://user:pass@host:port"
    health_check_url: str = "https://api.ipify.org"
    health_interval_sec: int = 120
    max_fail_count: int = 3
    cooldown_sec: int = 900
    max_concurrent_per_proxy: int = 1


class BrowserCfg(Strict):
    user_data_dir: str = "./profiles"
    headless: bool = False
    locale: str = "tr-TR"
    timezone: str = "Europe/Istanbul"
    viewport: tuple[tuple[int, int], ...] = ((1280, 800), (1366, 768), (1440, 900))
    delay_ms: tuple[int, int] = (30, 90)
    step_jitter_sec: tuple[int, int] = (1, 4)


class DiscordCfg(Strict):
    api_version: int = 9
    register_url: str = "https://discord.com/register"
    fingerprint_endpoint: str = "/api/v9/auth/fingerprint"
    location_metadata_first: bool = True
    super_properties_ttl_sec: int = 21600
    invite_preflight: bool = True
    min_verification_level_for_new_account: int = 2
    token_validate: bool = True


class ServersCfg(Strict):
    warmup_invites: tuple[str, ...] = ("discord-developers", "python", "javascript")
    warmup_count: tuple[int, int] = (2, 3)
    target_invite: str = ""
    delay_between_sec: tuple[int, int] = (20, 40)
    join_captcha_retry: int = Field(1, ge=0, le=3)


class OutputCfg(Strict):
    json_path: str = "hesaplar.json"
    txt_path: str = "hesaplar.txt"
    mask_tokens: bool = True


class AppConfig(Strict):
    account: AccountCfg = AccountCfg()
    email: EmailCfg = EmailCfg()
    names: NamesCfg = NamesCfg()
    captcha: CaptchaCfg = CaptchaCfg()
    proxy: ProxyCfg = ProxyCfg()
    browser: BrowserCfg = BrowserCfg()
    discord: DiscordCfg = DiscordCfg()
    servers: ServersCfg = ServersCfg()
    output: OutputCfg = OutputCfg()


def load_config(path: Path) -> AppConfig:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(raw, dict):
        raise ValueError("config kok nesnesi mapping olmali")
    return AppConfig.model_validate(raw)