"""Intercepteurs Temporal de l'observabilité (`spec` § 3.11).

- `TracingInterceptor` (SDK Temporal, `temporalio.contrib.opentelemetry`) : posé sur le
  client (`worker.connecter`), il trace les démarrages, signaux, workflows et activités et
  propage le contexte de trace dans les en-têtes Temporal. Les workers créés depuis ce
  client l'héritent.
- `IntercepteurCorrelation` (ci-dessous) : pendant une activité, pose sur les journaux les
  identifiants `projet_id`, `session` et `passe_id` lus dans son entrée.
"""

import dataclasses
import logging
from typing import Any

from temporalio.exceptions import ApplicationError, ApplicationErrorCategory
from temporalio.worker import (
    ActivityInboundInterceptor,
    ExecuteActivityInput,
    Interceptor,
)

from cadence.observabilite.journaux import correler

journal = logging.getLogger(__name__)

ATTRIBUTS = {"projet_id": "projet_id", "session_numero": "session", "passe_id": "passe_id"}
"""Attribut de l'entrée d'activité → champ de corrélation du journal."""


def identifiants(arguments: Any) -> dict[str, object]:
    """Identifiants de corrélation trouvés dans les arguments d'une activité.

    Cherche les attributs connus sur chaque argument puis, un niveau plus bas, sur ses
    champs de type dataclass (ex. `EntreePasse.ordre`, `NotificationEscalade.escalade`).
    """
    trouves: dict[str, object] = {}

    def lire(objet: Any) -> None:
        for attribut, champ in ATTRIBUTS.items():
            valeur = getattr(objet, attribut, None)
            if valeur is not None and champ not in trouves:
                trouves[champ] = valeur

    for argument in arguments:
        lire(argument)
        if dataclasses.is_dataclass(argument) and not isinstance(argument, type):
            for champ in dataclasses.fields(argument):
                valeur = getattr(argument, champ.name, None)
                if dataclasses.is_dataclass(valeur):
                    lire(valeur)
    return trouves


class _CorrelationActivite(ActivityInboundInterceptor):
    async def execute_activity(self, input: ExecuteActivityInput) -> Any:
        with correler(**identifiants(input.args)):
            try:
                return await self.next.execute_activity(input)
            except ApplicationError as erreur:
                # Veille en base sans rien de neuf (ADR 0025) : pas un échec, rien à signaler.
                if erreur.category is not ApplicationErrorCategory.BENIGN:
                    journal.warning("Activité en échec", exc_info=True)
                raise
            except Exception:
                # La ligne « Completing activity as failed » du SDK est écrite hors de ce
                # contexte (sans session, passe ni trace) : celle-ci porte la corrélation
                # complète (D5, recette n° 1 de S-25). Le masquage s'applique à l'exception.
                journal.warning("Activité en échec", exc_info=True)
                raise


class IntercepteurCorrelation(Interceptor):
    """Corrélation des journaux des activités (posé sur le worker)."""

    def intercept_activity(self, next: ActivityInboundInterceptor) -> ActivityInboundInterceptor:
        return _CorrelationActivite(next)
