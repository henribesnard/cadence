"""Qui se sert d'un modèle : accès déclarés des projets non archivés (session 32)."""

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from cadence.persistance.cles import ACTIF
from cadence.persistance.fournisseurs import nom_servi
from cadence.persistance.modeles import Acces, Agent, CleAcces, Projet


@dataclass(frozen=True)
class Usage:
    """Un accès déclaré et ce qu'il permet."""

    projet_id: uuid.UUID
    projet: str
    acces_id: uuid.UUID
    acces: str
    fournisseur: str
    type_acces: str
    modeles: tuple[str, ...]
    secret_ref_id: uuid.UUID | None = None
    noms: Mapping[str, str | None] = field(default_factory=dict)
    """Nom de chaque modèle dans la passerelle ; `None` : clé retirée."""
    cle: str = ""
    """Nom de la clé : il reste le même dans tous les projets qui s'en servent."""


async def usages(
    bd: AsyncSession,
    organisation_id: uuid.UUID,
    fournisseur: str | None = None,
    type_acces: str | None = None,
) -> list[Usage]:
    """Accès des projets non archivés, dans un ordre fixe."""
    requete = (
        select(Acces, Projet.nom, CleAcces.nom)
        .join(Projet, Projet.id == Acces.projet_id)
        .join(CleAcces, CleAcces.id == Acces.cle_id)
        .where(Acces.organisation_id == organisation_id, Projet.archive_le.is_(None), ACTIF)
        .order_by(Projet.nom, Projet.id, Acces.nom)
    )
    if fournisseur is not None:
        requete = requete.where(Acces.fournisseur == fournisseur, Acces.type_acces == type_acces)
    return [
        Usage(
            a.projet_id,
            projet,
            a.id,
            a.nom,
            a.fournisseur,
            a.type_acces,
            tuple(a.modeles),
            a.secret_ref_id,
            {m: nom_servi(a, m) for m in a.modeles},
            cle,
        )
        for a, projet, cle in await bd.execute(requete)
    ]


async def exclus(
    bd: AsyncSession, organisation_id: uuid.UUID, fournisseur: str, type_acces: str
) -> frozenset[str]:
    """Modèles écartés par le porteur : ni proposés, ni objets d'un courriel."""
    return frozenset(
        await bd.scalars(
            select(Agent.modele).where(
                Agent.organisation_id == organisation_id,
                Agent.fournisseur == fournisseur,
                Agent.type_acces == type_acces,
                Agent.exclu.is_(True),
            )
        )
    )


def utilisateurs(liste: Sequence[Usage], noms: Sequence[str]) -> list[Usage]:
    """Accès de `liste` qui déclarent un de ces noms."""
    return [u for u in liste if not set(noms).isdisjoint(u.modeles)]
