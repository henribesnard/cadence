"""Envoi des courriels de notification (`spec` § 2.8) par SMTP.

L'envoi s'appuie sur la bibliothèque standard (`email.message.EmailMessage`, `smtplib`),
exécutée hors de la boucle asyncio (`asyncio.to_thread`). En développement, le serveur SMTP
est Mailpit (`infra/docker-compose.dev.yml`), qui capture tout sans rien distribuer.

Un courriel porte un `Message-ID` déterministe : si Temporal rejoue une activité d'envoi
interrompue après l'envoi, le second exemplaire a le même identifiant et les clients de
messagerie le reconnaissent comme un doublon.
"""

import asyncio
import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formatdate
from typing import Protocol

from cadence.config import Configuration

DELAI_SMTP_SECONDES = 30


@dataclass(frozen=True)
class Courriel:
    destinataires: tuple[str, ...]
    sujet: str
    corps: str
    identifiant: str
    """Partie gauche du `Message-ID`, stable pour un même envoi logique."""


class Notifieur(Protocol):
    """Canal courriel ; d'autres canaux (Slack, ntfy) arrivent avec la session 25."""

    @property
    def actif(self) -> bool: ...

    async def envoyer(self, courriel: Courriel) -> None: ...


class NotifieurSmtp:
    """Envoie par SMTP selon la configuration `CADENCE_SMTP_*` ; inactif sans serveur."""

    def __init__(self, configuration: Configuration) -> None:
        self.configuration = configuration

    @property
    def actif(self) -> bool:
        return self.configuration.smtp_host is not None

    def message(self, courriel: Courriel) -> EmailMessage:
        configuration = self.configuration
        message = EmailMessage()
        message["From"] = configuration.email_from
        message["To"] = ", ".join(courriel.destinataires)
        message["Subject"] = courriel.sujet
        message["Date"] = formatdate(localtime=False)
        domaine = configuration.email_from.rpartition("@")[2] or "cadence.invalid"
        message["Message-ID"] = f"<{courriel.identifiant}@{domaine}>"
        message.set_content(courriel.corps, charset="utf-8")
        message["Content-Language"] = "fr"  # après set_content, qui remplace les en-têtes Content-*
        return message

    def _envoyer(self, courriel: Courriel) -> None:
        configuration = self.configuration
        if configuration.smtp_host is None:  # pragma: no cover (filtré par `actif`)
            return
        message = self.message(courriel)
        contexte = ssl.create_default_context()
        classe = smtplib.SMTP_SSL if configuration.smtp_security == "tls" else smtplib.SMTP
        arguments = {"context": contexte} if configuration.smtp_security == "tls" else {}
        with classe(
            configuration.smtp_host,
            configuration.smtp_port,
            timeout=DELAI_SMTP_SECONDES,
            **arguments,  # type: ignore[arg-type]
        ) as smtp:
            if configuration.smtp_security == "starttls":
                smtp.starttls(context=contexte)
            if configuration.smtp_username and configuration.smtp_password is not None:
                smtp.login(
                    configuration.smtp_username, configuration.smtp_password.get_secret_value()
                )
            smtp.send_message(message)

    async def envoyer(self, courriel: Courriel) -> None:
        await asyncio.to_thread(self._envoyer, courriel)
