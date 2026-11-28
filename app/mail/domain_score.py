from __future__ import annotations

import asyncio
import time

import dns.asyncresolver
import dns.exception
import dns.resolver

from app.config import EmailCfg

DBL_ZONE = "dbl.spamhaus.org"


class DomainScorer:
    """Kayit oncesi domain itibar kapisi. Ag hatasinda muhafazakar davranir."""

    def __init__(self, cfg: EmailCfg) -> None:
        self._cfg = cfg
        self._resolver = dns.asyncresolver.Resolver()
        self._resolver.timeout = 3.0
        self._resolver.lifetime = 5.0

    async def _mx_hosts(self, domain: str) -> list[str]:
        try:
            answer = await self._resolver.resolve(domain, "MX")
        except (dns.exception.DNSException, OSError):
            return []
        hosts: list[str] = []
        for rr in answer:
            target = getattr(rr, "exchange", None)
            if target is not None:
                hosts.append(str(target).rstrip("."))
        return hosts

    async def _has_ptr(self, host: str) -> bool:
        try:
            answer = await self._resolver.resolve(host, "A")
        except (dns.exception.DNSException, OSError):
            return False
        for rr in answer:
            ip = str(rr)
            try:
                rev = await self._resolver.resolve_address(ip)
            except (dns.exception.DNSException, OSError):
                continue
            if any(host.endswith(str(r.target).rstrip(".")) for r in rev):
                return True
        return False

    async def _dbl_hit(self, domain: str) -> bool:
        if not self._cfg.dbl_check:
            return False
        try:
            await self._resolver.resolve(f"{domain}.{DBL_ZONE}", "A")
        except (dns.exception.DNSException, OSError):
            return False
        return True

    def _tld(self, domain: str) -> str:
        return domain.rsplit(".", 1)[-1].lower()

    async def score(self, domain: str) -> tuple[bool, list[str]]:
        domain = domain.lower()
        reasons: list[str] = []

        if domain in self._cfg.domain_denylist:
            return False, ["denylist"]
        if self._cfg.domain_allowlist and domain not in self._cfg.domain_allowlist:
            return False, ["allowlist disi"]
        if self._tld(domain) in self._cfg.bad_tlds:
            reasons.append(f"supheli tld: {self._tld(domain)}")

        if not self._cfg.domain_scoring:
            return not reasons, reasons

        mx = await self._mx_hosts(domain)
        if not mx:
            return False, ["mx yok"]
        if await self._dbl_hit(domain):
            return False, ["spamhaus dbl"]
        if not await self._has_ptr(mx[0]):
            reasons.append("fcrds yok")
        return not reasons, reasons

    async def score_many(self, domains: list[str]) -> list[tuple[str, bool, list[str]]]:
        results = await asyncio.gather(*(self.score(d) for d in domains))
        return [(d, ok, r) for d, (ok, r) in zip(domains, results, strict=True)]

    async def soa_age_days(self, domain: str) -> int | None:
        """whois ile domain yasi; basarisizsa None."""
        def _lookup() -> int | None:
            try:
                import whois  # type: ignore[import-untyped]

                rec = whois.whois(domain)
                created = rec.creation_date
                if isinstance(created, list):
                    created = created[0]
                if created is None:
                    return None
                return int((time.time() - created.timestamp()) / 86400)
            except Exception:
                return None

        return await asyncio.to_thread(_lookup)