"""Ce que les projets font d'une même clé de l'organisation (session 38, ADR 0033)."""

import uuid
from collections.abc import Collection
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from cadence.persistance.modeles import Acces, Projet

ACTIF = Acces.retire_le.is_(None)
"""Accès dont le projet se sert encore ; un accès retiré ne reste que pour ses dépenses."""


@dataclass(frozen=True)
class ProjetDeLaCle:
    """Un projet qui se sert de cette clé."""

    projet: Projet
    acces: Acces


async def projets_de(
    bd: AsyncSession, organisation_id: uuid.UUID, cles: Collection[uuid.UUID]
) -> dict[uuid.UUID, list[ProjetDeLaCle]]:
    """Projets qui se servent de chaque clé, archivés compris, par nom."""
    trouves: dict[uuid.UUID, list[ProjetDeLaCle]] = {}
    lignes = await bd.execute(
        select(Acces, Projet)
        .join(Projet, Projet.id == Acces.projet_id)
        .where(Acces.organisation_id == organisation_id, Acces.cle_id.in_(cles), ACTIF)
        .order_by(Projet.nom, Projet.id)
    )
    for acces, projet in lignes.tuples():
        trouves.setdefault(acces.cle_id, []).append(ProjetDeLaCle(projet, acces))
    return trouves


async def modeles_de(
    bd: AsyncSession, cle_id: uuid.UUID, sauf: uuid.UUID | None = None
) -> list[str]:
    """Modèles que cette clé sert, tous projets réunis ; `sauf` : un accès à ne pas compter."""
    requete = select(Acces.modeles).where(Acces.cle_id == cle_id, ACTIF)
    if sauf is not None:
        requete = requete.where(Acces.id != sauf)
    listes = await bd.scalars(requete)
    return sorted({m for modeles in listes for m in modeles})
