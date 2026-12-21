"""Journaux JSON structurés, corrélés et sans secret (`spec` § 3.11, 2.10).

Chaque ligne est un objet JSON (bibliothèque `python-json-logger`) qui porte, quand ils sont
connus, les identifiants de corrélation de la spécification : `projet_id`, `session`,
`passe_id`, `workflow_id`, plus `trace_id` et `span_id` de la trace OpenTelemetry en cours.

- Dans une activité Temporal, `workflow_id` et `activite` viennent de `activity.info()` ;
  `projet_id`, `session` et `passe_id` sont posés par `IntercepteurCorrelation` d'après
  l'entrée de l'activité (`pilotage.intercepteurs`).
- Dans un workflow, `workflow_id` vient de `workflow.info()`.
- Ailleurs (API), `correler(...)` les pose pour la durée d'un bloc.

**Masquage** : le formateur passe toutes les valeurs textuelles de la ligne (message,
arguments, trace d'exception, champs ajoutés) par `notifications.masquage.masquer`, avec les
valeurs secrètes de la configuration : un secret qui atteint un journal en sort masqué.
"""

import logging
import sys
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from typing import IO, Any

from opentelemetry import trace
from pythonjsonlogger.json import JsonFormatter
from temporalio import activity, workflow

from cadence.notifications.masquage import masquer

CHAMPS_CORRELATION = ("projet_id", "session", "passe_id", "workflow_id")
"""Identifiants de corrélation de la spécification (§ 3.11)."""

FORMAT = ("timestamp", "levelname", "name", "message")
RENOMMAGES = {"levelname": "niveau", "name": "journal"}
JOURNAUX_TIERS_BORNES = ("urllib3", "requests", "apprise", "httpx", "httpcore")
"""Bibliothèques HTTP qui écrivent l'adresse appelée en `DEBUG` : jamais sous `INFO` (D1).

Défense en profondeur : leurs lignes passent de toute façon par le masquage, qui connaît
aussi les morceaux secrets des adresses (`config.parties_secretes`)."""

_correlation: ContextVar[Mapping[str, str] | None] = ContextVar("cadence_correlation", default=None)


@contextmanager
def correler(**valeurs: object) -> Iterator[None]:
    """Ajoute des identifiants de corrélation aux journaux émis dans le bloc."""
    ajout = {cle: str(valeur) for cle, valeur in valeurs.items() if valeur is not None}
    jeton = _correlation.set({**(_correlation.get() or {}), **ajout})
    try:
        yield
    finally:
        _correlation.reset(jeton)


def correlation_courante() -> dict[str, str]:
    """Identifiants de corrélation du contexte courant (activité, workflow, trace, bloc)."""
    valeurs = dict(_correlation.get() or {})
    if activity.in_activity():
        info = activity.info()
        valeurs.setdefault("workflow_id", info.workflow_id or "")
        valeurs.setdefault("activite", info.activity_type)
    elif workflow.in_workflow():
        valeurs.setdefault("workflow_id", workflow.info().workflow_id)
    contexte = trace.get_current_span().get_span_context()
    if contexte.is_valid:
        valeurs["trace_id"] = format(contexte.trace_id, "032x")
        valeurs["span_id"] = format(contexte.span_id, "016x")
    return {cle: valeur for cle, valeur in valeurs.items() if valeur}


class FiltreCorrelation(logging.Filter):
    """Pose les identifiants de corrélation sur chaque enregistrement (sans les écraser)."""

    def filter(self, record: logging.LogRecord) -> bool:
        for cle, valeur in correlation_courante().items():
            if not hasattr(record, cle):
                setattr(record, cle, valeur)
        return True


def _masquer_valeur(valeur: Any, secrets: Sequence[str]) -> Any:
    if isinstance(valeur, str):
        return masquer(valeur, secrets)
    if isinstance(valeur, Mapping):
        return {cle: _masquer_valeur(v, secrets) for cle, v in valeur.items()}
    if isinstance(valeur, list | tuple):
        return [_masquer_valeur(v, secrets) for v in valeur]
    return valeur


class FormateurJson(JsonFormatter):
    """Une ligne JSON par enregistrement, toutes valeurs textuelles masquées."""

    def __init__(self, secrets: Sequence[str] = ()) -> None:
        super().__init__(
            list(FORMAT), rename_fields=RENOMMAGES, timestamp=True, json_ensure_ascii=False
        )
        self.secrets = tuple(secrets)

    def process_log_record(self, log_data: dict[str, Any]) -> dict[str, Any]:
        donnees: dict[str, Any] = _masquer_valeur(log_data, self.secrets)
        return donnees


def configurer_journaux(
    secrets: Sequence[str] = (), niveau: str = "INFO", flux: IO[str] | None = None
) -> logging.Handler:
    """Remplace les sorties du journal racine par une sortie JSON masquée et corrélée.

    Les journaux d'uvicorn et du SDK Temporal remontent au journal racine et suivent donc
    le même format. Rend le gestionnaire installé (utile aux tests).
    """
    gestionnaire = logging.StreamHandler(flux if flux is not None else sys.stderr)
    gestionnaire.setFormatter(FormateurJson(secrets))
    gestionnaire.addFilter(FiltreCorrelation())
    racine = logging.getLogger()
    for ancien in list(racine.handlers):
        racine.removeHandler(ancien)
    racine.addHandler(gestionnaire)
    racine.setLevel(niveau)
    for nom in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        journal = logging.getLogger(nom)
        journal.handlers.clear()
        journal.propagate = True
    plancher = max(logging.getLevelNamesMapping()[niveau], logging.INFO)
    for nom in JOURNAUX_TIERS_BORNES:
        logging.getLogger(nom).setLevel(plancher)
    return gestionnaire
