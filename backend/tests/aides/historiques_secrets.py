"""Cherche des valeurs secrètes dans les historiques de Temporal, tels que « Suivi technique » les
montre (ADR 0034) : entrées et résultats d'étapes, signaux, erreurs, en clair ou encodés."""

import base64
import json
from collections.abc import Iterable

from temporalio.client import Client, WorkflowHandle

LONGUEUR_MIN = 8
"""En dessous (le mot de passe de la base de développement), une valeur se confond avec un mot."""


def _formes(valeur: str) -> set[bytes]:
    """La valeur brute, échappée dans du JSON, et en base64 selon les trois alignements."""
    brute = valeur.encode()
    formes = {brute, *(json.dumps(valeur, ensure_ascii=a)[1:-1].encode() for a in (True, False))}
    for decalage in range(3):
        code = base64.b64encode(b"\0" * decalage + brute)
        debut = (decalage * 8 + 5) // 6  # caractères mêlés aux octets qui précèdent…
        fin = (decalage + len(brute)) * 8 // 6  # … et à ceux qui suivent
        formes.add(code[debut:fin])
    return formes


async def secrets_dans_l_historique(
    handle: WorkflowHandle[object, object], valeurs: Iterable[str]
) -> list[str]:
    """`<workflow> : <type d'événement>` pour chaque valeur trouvée ; jamais la valeur."""
    formes = set[bytes]().union(*(_formes(v) for v in valeurs if len(v) >= LONGUEUR_MIN))
    assert formes, "aucune valeur à chercher : l'essai ne prouverait rien"
    return [
        f"{handle.id} : {evenement.WhichOneof('attributes')}"
        async for evenement in handle.fetch_history_events()
        if any(forme in evenement.SerializeToString() for forme in formes)
    ]


async def secrets_de_la_file(client: Client, file: str, valeurs: Iterable[str]) -> list[str]:
    """Toutes les exécutions d'une file de tâches, renouvellements compris."""
    cherchees = tuple(valeurs)
    trouves, lues = [], 0
    async for execution in client.list_workflows(f"TaskQueue = '{file}'"):
        handle = client.get_workflow_handle(execution.id, run_id=execution.run_id)
        trouves += await secrets_dans_l_historique(handle, cherchees)
        lues += 1
    assert lues, "aucun historique lu : l'essai ne prouverait rien"
    return trouves
