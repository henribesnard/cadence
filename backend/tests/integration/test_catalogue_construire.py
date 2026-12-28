"""`cadence-catalogue construire` : un modèle neuf passe par l'essai (réserve V1 de S-32)."""

import uuid
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from cadence.catalogue.commande import construire_organisation
from cadence.catalogue.construction import AccesDeclare, construire
from cadence.catalogue.sources import ModeleDecouvert
from cadence.persistance.modeles import Agent
from cadence.pilotage.activites_selection import a_l_essai

LISTE = {"mistral": [ModeleDecouvert("mistral", m, 1000, True) for m in ("ancien", "neuf", "vu")]}


async def _construire(
    bd: AsyncSession, organisation: uuid.UUID, *modeles: str
) -> tuple[int, list[str]]:
    plan = construire([AccesDeclare("cle", "mistral", "cle_api", modeles)], LISTE)
    return await construire_organisation(bd, organisation, plan)


async def test_modele_d_un_nouvel_acces_a_l_essai_si_un_autre_a_fait_ses_preuves(
    bd: AsyncSession, organisation: uuid.UUID
) -> None:
    # Premier catalogue : personne n'a fait ses preuves, chacun prend tous les rôles.
    assert await _construire(bd, organisation, "ancien", "vu") == (2, [])
    ancien = (
        await bd.scalars(
            select(Agent).where(Agent.organisation_id == organisation, Agent.modele == "ancien")
        )
    ).one()
    ancien.taux_validation = Decimal(1)
    await bd.flush()
    assert await _construire(bd, organisation, "ancien", "neuf", "vu") == (3, ["neuf"])
    # Relancée, la commande ne change plus rien.
    assert await _construire(bd, organisation, "ancien", "neuf", "vu") == (3, [])
    bd.expire_all()
    agents = await bd.scalars(select(Agent).where(Agent.organisation_id == organisation))
    assert {a.modele: a_l_essai(a) for a in agents} == {"ancien": False, "neuf": True, "vu": False}
