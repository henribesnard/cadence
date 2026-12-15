"""Choix des canaux d'une notification (`spec` § 2.8) : code pur et testé.

Le porteur choisit ses canaux **par catégorie** (écran Réglages, table `abonnement_notif`).
Pour une notification qui touche certaines catégories :

- chaque canal auquel un abonnement de l'une de ces catégories est lié est retenu ;
- le courriel part aux adresses de ces abonnements ; les autres canaux partent vers la
  destination réglée au déploiement (un webhook Slack ou Teams, un sujet ntfy, le dépôt) ;
- sans aucun abonnement pour ces catégories, le courriel part au destinataire par défaut
  (`CADENCE_EMAIL_TO`), comme avant la session 25.
"""

from collections.abc import Iterable
from dataclasses import dataclass

COURRIEL = "COURRIEL"
MOBILE = "MOBILE"
WEBHOOK = "WEBHOOK"
ISSUE_GITHUB = "ISSUE_GITHUB"
CANAUX = (COURRIEL, MOBILE, WEBHOOK, ISSUE_GITHUB)

ORDRE_ENVOI = (MOBILE, WEBHOOK, ISSUE_GITHUB, COURRIEL)
"""Le courriel en dernier : un échec SMTP relancé par Temporal ne retarde pas les autres."""


@dataclass(frozen=True)
class Abonnement:
    categorie: str
    canal: str
    cible: str = ""


def canaux_retenus(
    abonnements: Iterable[Abonnement],
    categories: Iterable[str],
    destinataire_defaut: str | None,
) -> dict[str, tuple[str, ...]]:
    """Canaux à notifier, avec les adresses du courriel (vides pour les autres canaux)."""
    voulues = set(categories)
    retenus = [a for a in abonnements if a.categorie in voulues and a.canal in CANAUX]
    if not retenus:
        return {COURRIEL: (destinataire_defaut,) if destinataire_defaut else ()}
    cibles: dict[str, set[str]] = {}
    for abonnement in retenus:
        adresses = cibles.setdefault(abonnement.canal, set())
        if abonnement.canal == COURRIEL and abonnement.cible:
            adresses.add(abonnement.cible)
    return {canal: tuple(sorted(cibles[canal])) for canal in ORDRE_ENVOI if canal in cibles}
