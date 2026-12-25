"""Un projet archivé se lit et se restaure ; rien d'autre ne le modifie (RP-2, ADR 0026)."""

import uuid
from typing import Any

from fastapi import HTTPException, Request, status
from sqlalchemy import select

from cadence.api.contexte import BdDep, ConnecteDep, CtxDep
from cadence.persistance.modeles import Escalade, Jalon, Projet, Session

LECTURES = frozenset({"GET", "HEAD", "OPTIONS"})
PERMISES = frozenset(
    {
        ("POST", "/projets/{projet_id}/restauration"),
        # Interroger Cadence ou effacer sa conversation ne modifie pas le projet (session 33).
        ("POST", "/projets/{projet_id}/assistant/messages"),
        ("DELETE", "/projets/{projet_id}/assistant"),
    }
)
CIBLES: dict[str, Any] = {"session_id": Session, "jalon_id": Jalon, "escalade_id": Escalade}


async def refuser_projet_archive(requete: Request, bd: BdDep, ctx: CtxDep, _: ConnecteDep) -> None:
    """Dépendance de toutes les routes d'un projet : 409 à toute écriture s'il est archivé."""
    route = requete.scope.get("route")
    if requete.method in LECTURES or (requete.method, getattr(route, "path", "")) in PERMISES:
        return
    projet_id = await _projet_vise(requete.path_params, bd)
    if projet_id is None:
        return
    nom = await bd.scalar(
        select(Projet.nom).where(
            Projet.organisation_id == ctx.organisation_id,
            Projet.id == projet_id,
            Projet.archive_le.is_not(None),
        )
    )
    if nom is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Le projet « {nom} » est archivé : restaurez-le pour le modifier. Rien n'a été fait.",
        )


async def _projet_vise(parametres: dict[str, Any], bd: BdDep) -> uuid.UUID | None:
    try:
        if "projet_id" in parametres:
            return uuid.UUID(str(parametres["projet_id"]))
        for nom, modele in CIBLES.items():
            if nom in parametres:
                trouve: uuid.UUID | None = await bd.scalar(
                    select(modele.projet_id).where(modele.id == uuid.UUID(str(parametres[nom])))
                )
                return trouve
    except ValueError:
        pass  # identifiant mal formé : la route le refuse elle-même (422)
    return None
