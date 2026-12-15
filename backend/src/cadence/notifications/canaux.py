"""Canaux de notification hors courriel (`spec` § 2.8), par la bibliothèque Apprise.

- « Slack ou Teams » (`WEBHOOK`) : webhook entrant Slack (`slack://…` ou l'adresse
  `https://hooks.slack.com/…`) ou flux Power Automate « Workflows » de Teams
  (`workflows://…` ou l'adresse `https://…/workflows/…`) ;
- « mobile » (`MOBILE`) : un sujet ntfy (`ntfy://…`, `ntfys://…`).

L'adresse, réglée au déploiement (`CADENCE_NOTIF_WEBHOOK_URL`, `CADENCE_NOTIF_MOBILE_URL`),
contient un jeton : elle n'est jamais journalisée ni renvoyée par l'API. Le type de service
est vérifié au démarrage : une adresse Apprise d'un autre service est refusée.

Le canal « issue GitHub » passe par l'App « Orchestrateur » (`Depot.ouvrir_issue_escalade`),
pas par Apprise.
"""

from dataclasses import dataclass
from typing import Protocol

import apprise
from pydantic import SecretStr

from cadence.domaine.notifications import MOBILE, WEBHOOK

SERVICES_ADMIS = {
    WEBHOOK: ("NotifySlack", "NotifyWorkflows"),
    MOBILE: ("NotifyNtfy",),
}
"""Classes de service Apprise admises par canal (Apprise 2.4.0)."""


class AdresseRefusee(ValueError):
    """Adresse Apprise illisible ou d'un service non admis pour ce canal."""


class EnvoiEchoue(RuntimeError):
    """Le service a refusé la notification ou n'a pas répondu."""


@dataclass(frozen=True)
class Message:
    titre: str
    corps: str
    urgent: bool = False


class Canal(Protocol):
    @property
    def actif(self) -> bool: ...

    async def envoyer(self, message: Message) -> None: ...


def verifier_adresse(canal: str, adresse: str) -> None:
    """Refuse une adresse illisible ou d'un service non admis (sans jamais la citer)."""
    service = apprise.Apprise.instantiate(adresse)
    if service is None:
        raise AdresseRefusee(f"adresse du canal {canal} illisible par Apprise")
    if type(service).__name__ not in SERVICES_ADMIS[canal]:
        raise AdresseRefusee(f"adresse du canal {canal} : service {service.service_name} non admis")


class CanalApprise:
    """Un canal Apprise ; inactif sans adresse."""

    def __init__(self, canal: str, adresse: SecretStr | None) -> None:
        self.canal = canal
        self._adresse = adresse
        if adresse is not None:
            verifier_adresse(canal, adresse.get_secret_value())

    @property
    def actif(self) -> bool:
        return self._adresse is not None

    async def envoyer(self, message: Message) -> None:
        if self._adresse is None:  # pragma: no cover (filtré par `actif`)
            return
        notifieur = apprise.Apprise()
        notifieur.add(self._adresse.get_secret_value())
        resultat = await notifieur.async_notify(
            body=message.corps,
            title=message.titre,
            notify_type=(apprise.NotifyType.WARNING if message.urgent else apprise.NotifyType.INFO),
            body_format=apprise.NotifyFormat.TEXT,
        )
        if not resultat:
            raise EnvoiEchoue(f"le canal {self.canal} a refusé la notification")
