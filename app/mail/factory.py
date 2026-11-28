from __future__ import annotations

import httpx

from app.config import AppConfig
from app.errors import MailError
from app.mail.base import MailProvider
from app.mail.imap import ImapCatchAllProvider
from app.mail.mailtm import MailTmProvider
from app.mail.one_sec_mail import OneSecMailProvider


def build_providers(cfg: AppConfig, client: httpx.AsyncClient) -> list[MailProvider]:
    providers: list[MailProvider] = []
    for name in cfg.email.provider_order:
        if name == "mailtm":
            providers.append(MailTmProvider(client))
        elif name == "one_sec_mail":
            providers.append(OneSecMailProvider(client))
        elif name == "imap":
            imap = cfg.email.imap
            if imap.host and imap.user:
                providers.append(
                    ImapCatchAllProvider(
                        imap.host,
                        imap.port,
                        imap.user,
                        imap.password_env,
                        imap.catch_all_prefix,
                        imap.host.split(".")[-2] + "." + imap.host.split(".")[-1]
                        if imap.host.count(".") >= 1
                        else imap.host,
                    )
                )
    if not providers:
        raise MailError("kullanilabilir mail saglayici yok")
    return providers