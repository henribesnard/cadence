"""Lecture des dépenses en base pour `domaine.depenses` (Coûts, Vue d'ensemble, Agents,
rapport de livraison).

Chaque ligne `cout` compte une fois, avec sa famille. Une passe close sans ligne `cout` garde le
montant qu'elle porte elle-même, comme sur sa fiche.
"""

import uuid
from dataclasses import dataclass

from sqlalchemy import exists, func, literal, null, select
from sqlalchemy.ext.asyncio import AsyncSession

from cadence.domaine.budgets import TypeAcces
from cadence.domaine.depenses import Famille, LigneCout
from cadence.domaine.selection import type_acces_de
from cadence.persistance.modeles import Acces, Agent, Cout, Passe, Plan, Session

_FAMILLES = {
    "PLANIFICATION": Famille.PLANIFICATION,
    "RECETTE_FINALE": Famille.VERIFICATION_FINALE,
}


@dataclass(frozen=True)
class LigneLue:
    cout: LigneCout
    session_id: uuid.UUID | None
    agent_id: uuid.UUID | None
    fournisseur: str


def _famille(type_passe: str | None, assistant: bool) -> Famille:
    if type_passe is not None:
        return _FAMILLES.get(type_passe, Famille.SESSIONS)
    return Famille.ASSISTANT if assistant else Famille.ESSAIS_ACCES


def _abonnement(type_acces: str | None, adaptateur: str | None) -> bool:
    """Accès retiré depuis : l'adaptateur de la passe dit encore son type."""
    return (type_acces or type_acces_de(adaptateur or "")) == TypeAcces.ABONNEMENT


async def lire_lignes(
    bd: AsyncSession, organisation_id: uuid.UUID, projet_id: uuid.UUID | None = None
) -> list[LigneLue]:
    """Dépenses d'un projet, ou de toute l'organisation (`projet_id` absent)."""
    couts = (
        select(
            Passe.type,
            Cout.assistant,
            Cout.montant_eur,
            Cout.quantite,
            Cout.unite,
            Acces.type_acces,
            Agent.adaptateur,
            Passe.session_id,
            Passe.agent_id,
            Cout.fournisseur,
        )
        .select_from(Cout)
        .outerjoin(Passe, Passe.id == Cout.passe_id)
        .outerjoin(Acces, Acces.id == Cout.acces_id)
        .outerjoin(Agent, Agent.id == Passe.agent_id)
        .where(Cout.organisation_id == organisation_id)
    )
    seules = (
        select(
            Passe.type,
            literal(False),
            func.coalesce(Passe.cout_eur, 0),
            null(),
            null(),
            null(),
            Agent.adaptateur,
            Passe.session_id,
            Passe.agent_id,
            func.coalesce(Agent.fournisseur, "inconnu"),
        )
        .select_from(Passe)
        .outerjoin(Agent, Agent.id == Passe.agent_id)
        .outerjoin(Session, Session.id == Passe.session_id)
        .outerjoin(Plan, Plan.id == Passe.plan_id)
        .where(
            Passe.organisation_id == organisation_id,
            Passe.etat != "EN_COURS",
            ~exists().where(Cout.passe_id == Passe.id),
        )
    )
    if projet_id is not None:
        couts = couts.where(Cout.projet_id == projet_id)
        seules = seules.where((Session.projet_id == projet_id) | (Plan.projet_id == projet_id))
    lues = []
    for requete in (couts, seules):
        for (
            type_passe,
            assistant,
            montant,
            quantite,
            unite,
            type_acces,
            adaptateur,
            session_id,
            agent_id,
            fournisseur,
        ) in await bd.execute(requete):
            cout = LigneCout(
                _famille(type_passe, assistant),
                montant,
                quantite,
                unite,
                _abonnement(type_acces, adaptateur),
            )
            lues.append(LigneLue(cout, session_id, agent_id, fournisseur))
    return lues
