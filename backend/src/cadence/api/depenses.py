"""Dépenses publiées par l'API : totaux du domaine et activité de chaque modèle."""

import uuid
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass

from cadence.api.schemas import ConsommationLue, DepenseLue
from cadence.domaine.depenses import Depense, depense
from cadence.persistance.depenses import LigneLue


def depense_lue(d: Depense) -> DepenseLue:
    return DepenseLue(
        montant_eur=d.montant_eur,
        consommations=[
            ConsommationLue(unite=c.unite, quantite=c.quantite) for c in d.consommations
        ],
        non_mesurees=d.non_mesurees,
    )


@dataclass(frozen=True)
class ActiviteAgent:
    """Ce qu'un modèle a fait, tous projets confondus (RP-26)."""

    passes: int = 0
    depense_par_session: Depense | None = None


def activite_par_agent(lignes: Iterable[LigneLue]) -> dict[uuid.UUID, ActiviteAgent]:
    par_agent: dict[uuid.UUID, list[LigneLue]] = defaultdict(list)
    for ligne in lignes:
        if ligne.agent_id is not None:
            par_agent[ligne.agent_id].append(ligne)
    activites = {}
    for agent_id, siennes in par_agent.items():
        en_session = [li for li in siennes if li.session_id is not None]
        sessions = {li.session_id for li in en_session}
        activites[agent_id] = ActiviteAgent(
            passes=len(siennes),
            depense_par_session=depense(li.cout for li in en_session).divisee(len(sessions))
            if sessions
            else None,
        )
    return activites
