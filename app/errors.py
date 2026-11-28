from __future__ import annotations


class FactoryError(Exception):
    """Tum uygulama hatalarinin tabani."""

    code: str = "factory_error"


class ConfigError(FactoryError):
    code = "config_error"


class IllegalTransition(FactoryError):
    code = "illegal_transition"


class MailError(FactoryError):
    code = "mail_error"


class DomainRejected(MailError):
    code = "email_domain_rejected"


class NamePoolExhausted(FactoryError):
    code = "name_pool_exhausted"


class CaptchaFailed(FactoryError):
    code = "captcha_failed"


class CaptchaInvalidResponse(CaptchaFailed):
    code = "captcha_invalid_response"


class ProxyExhausted(FactoryError):
    code = "proxy_dead"


class JoinFailed(FactoryError):
    code = "join_failed"


class RateLimited(FactoryError):
    code = "rate_limited"

    def __init__(self, retry_after: float, scope: str) -> None:
        super().__init__(f"rate limited for {retry_after}s ({scope})")
        self.retry_after = retry_after
        self.scope = scope


class VerificationTimeout(FactoryError):
    code = "mail_timeout"