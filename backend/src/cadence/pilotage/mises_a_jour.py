"""Mise à jour d'un workflow à durée bornée : dire vite que le worker ne répond pas (RL-10).

Sans worker, Temporal garde la demande et l'applique à son retour : l'appelant doit alors dire
qu'elle est transmise et non confirmée, jamais qu'elle est perdue ni qu'elle est faite. Constaté
sur le serveur de développement : une demande abandonnée par le client reste appliquée."""

from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from temporalio.client import (
    WorkflowHandle,
    WorkflowUpdateRPCTimeoutOrCancelledError,
    WorkflowUpdateStage,
)


@dataclass(frozen=True)
class Delais:
    accord: timedelta = timedelta(seconds=10)
    """Un worker en marche accepte ou refuse en moins d'une seconde."""
    resultat: timedelta = timedelta(seconds=30)


class SansConfirmation(Exception):
    """Transmise à Temporal, pas encore confirmée. `acceptee` : enregistrée par le workflow."""

    def __init__(self, acceptee: bool) -> None:
        super().__init__("mise à jour non confirmée")
        self.acceptee = acceptee


async def mettre_a_jour(
    workflow: WorkflowHandle[Any, Any],
    nom: str,
    argument: Any,
    result_type: type | None,
    delais: Delais | None,
) -> Any:
    """`delais` absent : attend sans limite (appel fait par le worker lui-même)."""
    if delais is None:
        return await workflow.execute_update(nom, argument, result_type=result_type)
    try:
        demande = await workflow.start_update(
            nom,
            argument,
            wait_for_stage=WorkflowUpdateStage.ACCEPTED,
            result_type=result_type,
            rpc_timeout=delais.accord,
        )
    except WorkflowUpdateRPCTimeoutOrCancelledError:
        # Temporal répond-il ? S'il est en panne, son erreur remonte : rien n'est parti.
        await workflow.describe(rpc_timeout=timedelta(seconds=3))
        raise SansConfirmation(acceptee=False) from None
    try:
        return await demande.result(rpc_timeout=delais.resultat)
    except WorkflowUpdateRPCTimeoutOrCancelledError:
        raise SansConfirmation(acceptee=True) from None
