"""Choix des canaux d'une notification (`spec` § 2.8) : code pur et testé.

Le porteur choisit ses canaux **par catégorie** (écran Réglages, table `abonnement_notif`).
Pour une notification qui touche certaines catégories :

- chaque canal auquel un abonnement de l'une de ces catégories est lié est retenu ;
- le courriel part aux adresses de ces abonnements ; les autres canaux partent vers la
  destination réglée au déploiement (un webhook Slack ou Teams, un sujet ntfy, le dépôt) ;
- sans aucun abonnement pour ces catégories, le courriel part au destinataire par défaut
  (`CADENCE_EMAIL_TO`), comme avant la session 25.
"""

from collections.abc import Collection, Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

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


# --- Ce que l'écran en dit (DP-9, DP-11) --------------------------------------------------------


class EtatCanal(StrEnum):
    """Un canal peut-il prévenir le porteur ?"""

    PRET = "PRET"
    EN_ECHEC = "EN_ECHEC"
    """Le dernier envoi a échoué."""
    NON_CONFIGURE = "NON_CONFIGURE"


class ResultatEnvoi(StrEnum):
    """Résultat d'un envoi, d'après son événement `notification.*`."""

    ENVOYEE = "ENVOYEE"
    ECHOUEE = "ECHOUEE"
    NON_ENVOYEE = "NON_ENVOYEE"


EVENEMENTS_ENVOI = {
    "notification.envoyee": ResultatEnvoi.ENVOYEE,
    "notification.echouee": ResultatEnvoi.ECHOUEE,
    "notification.non_envoyee": ResultatEnvoi.NON_ENVOYEE,
}


def etat_du_canal(configure: bool, dernier: ResultatEnvoi | None) -> EtatCanal:
    """Ce qui est constaté l'emporte sur ce qui est réglé : un envoi réussi prouve le canal, un
    envoi en échec le dément."""
    if dernier is ResultatEnvoi.ECHOUEE:
        return EtatCanal.EN_ECHEC
    if configure or dernier is ResultatEnvoi.ENVOYEE:
        return EtatCanal.PRET
    return EtatCanal.NON_CONFIGURE


class EtatAnnonce(StrEnum):
    """Où en est l'annonce d'une escalade au porteur."""

    ENVOYEE = "ENVOYEE"
    EN_COURS = "EN_COURS"
    PREVUE = "PREVUE"
    """Au prochain récapitulatif quotidien."""
    ECHOUEE = "ECHOUEE"
    NON_CONFIGUREE = "NON_CONFIGUREE"
    AUCUNE = "AUCUNE"
    """L'envoi aurait dû avoir lieu et rien n'est au journal."""


DELAI_ENVOI = timedelta(minutes=10)
"""Au-delà, un envoi attendu et absent du journal n'est plus dit « en cours »."""


def etat_de_l_annonce(
    resultats: Collection[ResultatEnvoi],
    canaux: Collection[EtatCanal],
    attendue_le: datetime,
    maintenant: datetime,
    immediate: bool,
) -> EtatAnnonce:
    """`resultats` : dernier envoi de chaque canal pour cette escalade ; `canaux` : état des
    canaux de sa catégorie ; `attendue_le` : création, ou premier récapitulatif qui suit."""
    if ResultatEnvoi.ENVOYEE in resultats:
        return EtatAnnonce.ENVOYEE
    if ResultatEnvoi.ECHOUEE in resultats:
        return EtatAnnonce.ECHOUEE
    if ResultatEnvoi.NON_ENVOYEE in resultats or all(c is EtatCanal.NON_CONFIGURE for c in canaux):
        return EtatAnnonce.NON_CONFIGUREE
    if maintenant > attendue_le + DELAI_ENVOI:
        return EtatAnnonce.AUCUNE
    return EtatAnnonce.EN_COURS if immediate else EtatAnnonce.PREVUE
