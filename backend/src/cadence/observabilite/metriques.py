"""Métriques Prometheus du worker de pilotage (`spec` § 3.11).

Ce qui ne se lit qu'au fil de l'exécution est mesuré ici, dans le processus du worker
(bibliothèque officielle `prometheus_client`, registre par défaut), et servi sur
`CADENCE_METRIQUES_PORT` :

- battement de cœur de chaque passe suivie (`cadence_passe_dernier_battement_horodatage_secondes`),
  qui sert l'alerte « passe sans battement de cœur depuis 15 min » ;
- état de la CI de `main` de chaque dépôt (`cadence_ci_main_verte`), alerte « CI rouge » ;
- retard de traitement des webhooks GitHub (`cadence_webhook_retard_secondes`) ;
- notifications envoyées ou en échec par canal (`cadence_notifications_total`).

L'état durable (passes en cours, durées, coûts, escalades, budgets) est lu en base par
l'API à chaque collecte : `api.metriques`.
"""

import time
import uuid
from collections.abc import Callable

from prometheus_client import Counter, Gauge, Histogram, start_http_server

from cadence.adaptateurs.interface import PoigneePasse

horloge: Callable[[], float] = time.time
"""Horloge des battements (remplacée par les tests)."""

BATTEMENTS = Gauge(
    "cadence_passe_dernier_battement_horodatage_secondes",
    "Horodatage Unix du dernier battement de cœur observé d'une passe en cours.",
    ["adaptateur", "passe", "passe_id"],
)
OUBLI_SERIE_SECONDES = 24 * 3600
"""Une série sans battement depuis un jour est retirée (passe terminée de force, suivie par
un autre worker) : la mémoire reste bornée. L'alerte, elle, ne vaut que pour une passe
encore en cours en base (`cadence_passe_en_cours`, D3)."""
_series: dict[tuple[str, str], tuple[str, float]] = {}
"""(adaptateur, référence) → (passe_id, dernier battement) : de quoi retirer la série."""
CI_MAIN = Gauge(
    "cadence_ci_main_verte",
    "1 si la CI de la branche main du dépôt est verte à la dernière lecture, 0 sinon.",
    ["depot"],
)
RETARD_WEBHOOKS = Histogram(
    "cadence_webhook_retard_secondes",
    "Délai entre la réception d'un webhook GitHub par l'API et la fin de son traitement.",
    ["evenement"],
    buckets=(0.5, 1, 2, 5, 10, 30, 60, 120, 300, 600),
)
NOTIFICATIONS = Counter(
    "cadence_notifications",
    "Notifications traitées, par canal et résultat (envoyee, non_envoyee, echec).",
    ["canal", "resultat"],
)


def _retirer(cle: tuple[str, str]) -> None:
    passe_id, _ = _series.pop(cle)
    BATTEMENTS.remove(*cle, passe_id)


def battement(poignee: PoigneePasse, passe_id: uuid.UUID | None = None) -> None:
    instant = horloge()
    cle = (poignee.adaptateur, poignee.reference)
    identifiant = str(passe_id) if passe_id is not None else _series.get(cle, ("", 0.0))[0]
    if cle in _series and _series[cle][0] != identifiant:
        _retirer(cle)
    BATTEMENTS.labels(*cle, identifiant).set(instant)
    _series[cle] = (identifiant, instant)
    for ancienne in [c for c, (_, t) in _series.items() if instant - t > OUBLI_SERIE_SECONDES]:
        _retirer(ancienne)


def fin_de_suivi(poignee: PoigneePasse) -> None:
    """La passe n'est plus suivie (terminée, annulée) : sa série disparaît."""
    cle = (poignee.adaptateur, poignee.reference)
    if cle in _series:
        _retirer(cle)


def ci_main(depot: str, verte: bool) -> None:
    CI_MAIN.labels(depot).set(1 if verte else 0)


def retard_webhook(evenement: str, secondes: float) -> None:
    RETARD_WEBHOOKS.labels(evenement).observe(max(0.0, secondes))


def notification(canal: str, resultat: str) -> None:
    NOTIFICATIONS.labels(canal, resultat).inc()


def servir(port: int, adresse: str) -> None:
    """Expose `/metrics` du worker (serveur HTTP de `prometheus_client`)."""
    start_http_server(port, addr=adresse)
