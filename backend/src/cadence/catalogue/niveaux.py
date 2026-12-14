"""Lecture et écriture des niveaux du catalogue (table `agent`) ; session 21."""

import uuid
from collections.abc import Sequence
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from cadence.catalogue.evaluation import (
    PasseVue,
    calculer_niveaux,
    evaluation_du_json,
    resultats_reels,
)
from cadence.domaine.etats.modele import TypePasse
from cadence.domaine.selection import ResultatReference
from cadence.persistance.modeles import Agent, Passe, Verdict

PRECISION_TAUX = Decimal("0.0001")
"""Précision de la colonne `agent.taux_validation` (NUMERIC(5, 4))."""


async def lire_passes(bd: AsyncSession, organisation_id: uuid.UUID) -> list[PasseVue]:
    lignes = await bd.execute(
        select(
            Passe.session_id,
            Passe.numero,
            Passe.type,
            Passe.modele,
            Passe.etat,
            Passe.motif_echec,
            Verdict.valeur,
        )
        .outerjoin(Verdict, Verdict.passe_id == Passe.id)
        .where(Passe.organisation_id == organisation_id)
    )
    return [
        PasseVue(str(session), numero, TypePasse(type_), modele, etat, motif, verdict)
        for session, numero, type_, modele, etat, motif, verdict in lignes
    ]


async def actualiser_niveaux(bd: AsyncSession, organisation_id: uuid.UUID) -> int:
    """Recalcule niveaux et taux de validation de tout le catalogue de l'organisation."""
    reels = resultats_reels(await lire_passes(bd, organisation_id))
    agents = list(await bd.scalars(select(Agent).where(Agent.organisation_id == organisation_id)))
    for agent in agents:
        niveaux = calculer_niveaux(
            evaluation_du_json(agent.niveau_par_role), reels.get(agent.modele, {})
        )
        agent.niveau_par_role = niveaux.en_json()
        agent.taux_validation = (
            niveaux.taux_validation.quantize(PRECISION_TAUX)
            if niveaux.taux_validation is not None
            else None
        )
    await bd.flush()
    return len(agents)


async def enregistrer_evaluation(
    bd: AsyncSession,
    organisation_id: uuid.UUID,
    modele: str,
    resultats: Sequence[ResultatReference],
) -> int:
    """Range l'évaluation d'un modèle (toutes ses entrées) puis recalcule les niveaux."""
    agents = list(
        await bd.scalars(
            select(Agent).where(Agent.organisation_id == organisation_id, Agent.modele == modele)
        )
    )
    for agent in agents:
        agent.niveau_par_role = calculer_niveaux(resultats, {}).en_json()
    await bd.flush()
    await actualiser_niveaux(bd, organisation_id)
    return len(agents)
