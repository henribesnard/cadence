"""Listes publiées par les fournisseurs (table `liste_modeles`) et noms qu'elles déclarent
équivalents (ADR 0031)."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from cadence.catalogue.equivalences import Equivalences
from cadence.catalogue.veille import etat_du_json
from cadence.persistance.modeles import ListeModeles


async def equivalences_de(
    bd: AsyncSession, organisation_id: uuid.UUID
) -> dict[tuple[str, str], Equivalences]:
    """Noms déclarés équivalents, par fournisseur et type d'accès : jamais de l'un à l'autre."""
    listes = await bd.scalars(
        select(ListeModeles).where(ListeModeles.organisation_id == organisation_id)
    )
    return {
        (li.fournisseur, li.type_acces): Equivalences.de_l_etat(etat_du_json(li.modeles))
        for li in listes
    }
