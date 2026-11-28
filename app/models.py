from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Literal


class AccountStatus(StrEnum):
    PENDING = "pending"
    PROXY_ASSIGNED = "proxy_assigned"
    MAIL_CREATED = "mail_created"
    NAME_RESERVED = "name_reserved"
    FORM_FILLED = "form_filled"
    CAPTCHA_PENDING = "captcha_pending"
    REGISTERED = "registered"
    VERIFICATION_PENDING = "verification_pending"
    VERIFIED = "verified"
    TOKEN_CAPTURED = "token_captured"
    WARMING = "warming"
    WARMUP_DONE = "warmup_done"
    JOINED_TARGET = "joined_target"
    PENDING_APPROVAL = "pending_approval"
    NEEDS_PHONE = "needs_phone"
    QUARANTINED = "quarantined"
    ACCOUNT_DISABLED = "account_disabled"
    CAPTCHA_FAILED = "captcha_failed"
    MAIL_TIMEOUT = "mail_timeout"
    UNVERIFIED = "unverified"
    EMAIL_DOMAIN_REJECTED = "email_domain_rejected"
    RATE_LIMITED = "rate_limited"
    PROXY_DEAD = "proxy_dead"
    JOIN_FAILED = "join_failed"
    ABANDONED = "abandoned"


TERMINAL: frozenset[AccountStatus] = frozenset(
    {
        AccountStatus.JOINED_TARGET,
        AccountStatus.PENDING_APPROVAL,
        AccountStatus.NEEDS_PHONE,
        AccountStatus.QUARANTINED,
        AccountStatus.ACCOUNT_DISABLED,
        AccountStatus.CAPTCHA_FAILED,
        AccountStatus.MAIL_TIMEOUT,
        AccountStatus.UNVERIFIED,
        AccountStatus.EMAIL_DOMAIN_REJECTED,
        AccountStatus.PROXY_DEAD,
        AccountStatus.JOIN_FAILED,
        AccountStatus.ABANDONED,
    }
)

ALLOWED: dict[AccountStatus, frozenset[AccountStatus]] = {
    AccountStatus.PENDING: frozenset(
        {
            AccountStatus.PROXY_ASSIGNED,
            AccountStatus.EMAIL_DOMAIN_REJECTED,
            AccountStatus.PROXY_DEAD,
            AccountStatus.ABANDONED,
        }
    ),
    AccountStatus.PROXY_ASSIGNED: frozenset(
        {
            AccountStatus.MAIL_CREATED,
            AccountStatus.EMAIL_DOMAIN_REJECTED,
            AccountStatus.PROXY_DEAD,
            AccountStatus.ABANDONED,
        }
    ),
    AccountStatus.MAIL_CREATED: frozenset(
        {AccountStatus.NAME_RESERVED, AccountStatus.MAIL_TIMEOUT, AccountStatus.ABANDONED}
    ),
    AccountStatus.NAME_RESERVED: frozenset(
        {AccountStatus.FORM_FILLED, AccountStatus.ABANDONED}
    ),
    AccountStatus.FORM_FILLED: frozenset(
        {AccountStatus.CAPTCHA_PENDING, AccountStatus.EMAIL_DOMAIN_REJECTED, AccountStatus.ABANDONED}
    ),
    AccountStatus.CAPTCHA_PENDING: frozenset(
        {AccountStatus.REGISTERED, AccountStatus.CAPTCHA_FAILED, AccountStatus.RATE_LIMITED}
    ),
    AccountStatus.REGISTERED: frozenset(
        {AccountStatus.VERIFICATION_PENDING, AccountStatus.RATE_LIMITED, AccountStatus.ABANDONED}
    ),
    AccountStatus.VERIFICATION_PENDING: frozenset(
        {AccountStatus.VERIFIED, AccountStatus.MAIL_TIMEOUT, AccountStatus.UNVERIFIED}
    ),
    AccountStatus.VERIFIED: frozenset(
        {AccountStatus.TOKEN_CAPTURED, AccountStatus.ACCOUNT_DISABLED, AccountStatus.ABANDONED}
    ),
    AccountStatus.TOKEN_CAPTURED: frozenset(
        {AccountStatus.WARMING, AccountStatus.QUARANTINED, AccountStatus.ACCOUNT_DISABLED}
    ),
    AccountStatus.WARMING: frozenset(
        {
            AccountStatus.WARMUP_DONE,
            AccountStatus.RATE_LIMITED,
            AccountStatus.NEEDS_PHONE,
            AccountStatus.QUARANTINED,
            AccountStatus.ABANDONED,
        }
    ),
    AccountStatus.WARMUP_DONE: frozenset(
        {
            AccountStatus.JOINED_TARGET,
            AccountStatus.PENDING_APPROVAL,
            AccountStatus.JOIN_FAILED,
            AccountStatus.NEEDS_PHONE,
            AccountStatus.RATE_LIMITED,
        }
    ),
    AccountStatus.RATE_LIMITED: frozenset(
        {
            AccountStatus.WARMING,
            AccountStatus.WARMUP_DONE,
            AccountStatus.CAPTCHA_PENDING,
            AccountStatus.REGISTERED,
            AccountStatus.ABANDONED,
        }
    ),
}


class CaptchaLayer(StrEnum):
    BYPASS = "bypass"
    ACCESSIBILITY = "accessibility"
    LOCAL_VISION = "local_vision"
    PAID_API = "paid_api"


class CaptchaService(StrEnum):
    HCAPTCHA = "hcaptcha"
    RECAPTCHA = "recaptcha"
    RECAPTCHA_ENTERPRISE = "recaptcha_enterprise"


class SolveStatus(StrEnum):
    OK = "ok"
    NOT_NEEDED = "not_needed"
    FAILED = "failed"


class InviteKind(StrEnum):
    WARMUP = "warmup"
    TARGET = "target"


@dataclass(slots=True, frozen=True)
class Mailbox:
    address: str
    provider: str
    handle: str
    domain: str
    created_at: datetime


@dataclass(slots=True, frozen=True)
class Message:
    subject: str
    sender: str
    text: str
    html: str


@dataclass(slots=True, frozen=True)
class NameCandidate:
    raw: str
    slug: str


@dataclass(slots=True, frozen=True)
class CaptchaChallenge:
    service: CaptchaService
    sitekey: str
    session_id: str | None = None
    rqdata: str | None = None
    rqtoken: str | None = None
    invisible: bool = False

    @property
    def is_enterprise(self) -> bool:
        return self.service is CaptchaService.RECAPTCHA_ENTERPRISE or self.rqdata is not None

    def headers(self, token: str) -> dict[str, str]:
        out = {"X-Captcha-Key": token}
        if self.session_id:
            out["X-Captcha-Session-Id"] = self.session_id
        if self.rqtoken:
            out["X-Captcha-Rqtoken"] = self.rqtoken
        return out

    @classmethod
    def from_error_body(cls, body: dict[str, object]) -> CaptchaChallenge | None:
        """400 govdesinden challenge uretir; captcha yoksa None."""
        if "captcha_service" not in body and "captcha_sitekey" not in body:
            return None
        service_raw = str(body.get("captcha_service", "hcaptcha"))
        try:
            service = CaptchaService(service_raw)
        except ValueError:
            service = CaptchaService.HCAPTCHA
        sitekey = body.get("captcha_sitekey")
        if not isinstance(sitekey, str) or not sitekey:
            return None
        session_id = body.get("captcha_session_id")
        rqdata = body.get("captcha_rqdata")
        rqtoken = body.get("captcha_rqtoken")
        return cls(
            service=service,
            sitekey=sitekey,
            session_id=session_id if isinstance(session_id, str) else None,
            rqdata=rqdata if isinstance(rqdata, str) else None,
            rqtoken=rqtoken if isinstance(rqtoken, str) else None,
            invisible=bool(body.get("should_serve_invisible", False)),
        )


@dataclass(slots=True, frozen=True)
class SolveResult:
    status: SolveStatus
    layer: CaptchaLayer
    reason: str = ""
    token: str | None = None
    cells: list[int] | None = None


@dataclass(slots=True, frozen=True)
class JoinResult:
    ok: bool
    reason: str = ""
    pending: bool = False
    show_verification_form: bool = False
    guild_id: str | None = None


@dataclass(slots=True, frozen=True)
class InviteInfo:
    code: str
    valid: bool
    guild_id: str | None = None
    guild_name: str | None = None
    verification_level: int = 0
    member_count: int = 0
    requires_phone: bool = False
    join_requests: bool = False


@dataclass(slots=True)
class Profile:
    account_id: str
    user_agent: str
    sec_ch_ua: dict[str, str]
    viewport: tuple[int, int]
    fingerprint: str = ""
    installation_id: str = ""
    super_properties: str = ""
    super_properties_at: datetime | None = None
    locale: str = "tr-TR"
    timezone: str = "Europe/Istanbul"
    user_data_dir: str = ""


@dataclass(slots=True)
class Account:
    id: str
    status: AccountStatus
    email: str = ""
    mail_provider: str = ""
    mail_handle: str = ""
    display_name: str = ""
    username: str = ""
    password: str = ""
    token: str = ""
    discord_id: str = ""
    proxy_url: str | None = None
    fingerprint: str = ""
    reason: str = ""
    step_attempts: dict[str, int] = field(default_factory=dict)
    totp_secret: str = ""
    created_at: datetime | None = None
    updated_at: datetime | None = None


LiteralLayer = Literal["bypass", "accessibility", "local_vision", "paid_api"]