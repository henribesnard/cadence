"""Administration : catalogue des agents (exclusion) et comptes autorisés (liste blanche)."""

import uuid

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from cadence.api.contexte import AdminDep, BdDep, ConnecteDep, CtxDep, auditer
from cadence.api.schemas import (
    AgentLu,
    AgentModification,
    UtilisateurCreation,
    UtilisateurLu,
    UtilisateurModification,
)
from cadence.persistance.modeles import Agent, Session, Utilisateur
from cadence.persistance.repositories import AgentRepository

routeur = APIRouter(tags=["administration"])


def _utilisateur_lu(u: Utilisateur) -> UtilisateurLu:
    return UtilisateurLu(
        id=u.id,
        login=u.login,
        role=u.role,  # type: ignore[arg-type]  # valeur contrainte par CHECK
        actif=u.actif,
        categories=list(u.categories),
        second_facteur_configure=u.totp_chiffre is not None,
        derniere_connexion=u.derniere_connexion,
    )


@routeur.get("/agents", summary="Catalogue des agents (modèles) disponibles")
async def lister_agents(bd: BdDep, ctx: CtxDep, _: ConnecteDep) -> list[AgentLu]:
    agents = await AgentRepository(bd, ctx.organisation_id).lister(inclure_exclus=True)
    return [AgentLu.model_validate(a) for a in agents]


@routeur.patch("/agents/{agent_id}", summary="Exclure ou réintégrer un agent")
async def modifier_agent(
    agent_id: uuid.UUID, corps: AgentModification, bd: BdDep, ctx: CtxDep, admin: AdminDep
) -> AgentLu:
    agent: Agent | None = await AgentRepository(bd, ctx.organisation_id).obtenir(agent_id)
    if agent is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Agent introuvable.")
    if corps.exclu:
        imposee = await bd.scalar(
            select(Session.numero)
            .where(
                Session.organisation_id == ctx.organisation_id,
                Session.modele_impose == agent_id,
                Session.etat.not_in(("FUSIONNEE", "ABANDONNEE")),
            )
            .order_by(Session.numero)
            .limit(1)
        )
        if imposee is not None:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                f"Ce modèle est imposé à la session {imposee} : retirez-le d'abord.",
            )
    agent.exclu = corps.exclu
    await bd.flush()
    await auditer(
        bd,
        ctx.organisation_id,
        admin.login,
        "agent.modifie",
        cible=str(agent_id),
        donnees={"modele": agent.modele, "exclu": corps.exclu},
    )
    return AgentLu.model_validate(agent)


@routeur.get("/utilisateurs", summary="Comptes autorisés")
async def lister_utilisateurs(bd: BdDep, ctx: CtxDep, _: AdminDep) -> list[UtilisateurLu]:
    lignes = await bd.scalars(
        select(Utilisateur)
        .where(Utilisateur.organisation_id == ctx.organisation_id)
        .order_by(Utilisateur.login)
    )
    return [_utilisateur_lu(u) for u in lignes]


@routeur.post("/utilisateurs", status_code=201, summary="Autoriser un compte GitHub")
async def ajouter_utilisateur(
    corps: UtilisateurCreation, bd: BdDep, ctx: CtxDep, admin: AdminDep
) -> UtilisateurLu:
    utilisateur = Utilisateur(
        organisation_id=ctx.organisation_id,
        login=corps.login,
        role=corps.role,
        categories=list(corps.categories),
    )
    bd.add(utilisateur)
    try:
        await bd.flush()
    except IntegrityError:
        raise HTTPException(status.HTTP_409_CONFLICT, "Ce compte est déjà autorisé.") from None
    await bd.refresh(utilisateur)
    await auditer(
        bd,
        ctx.organisation_id,
        admin.login,
        "utilisateur.ajoute",
        cible=corps.login,
        donnees={"role": corps.role},
    )
    return _utilisateur_lu(utilisateur)


@routeur.patch("/utilisateurs/{utilisateur_id}", summary="Modifier ou retirer un compte")
async def modifier_utilisateur(
    utilisateur_id: uuid.UUID,
    corps: UtilisateurModification,
    bd: BdDep,
    ctx: CtxDep,
    admin: AdminDep,
) -> UtilisateurLu:
    utilisateur = await bd.scalar(
        select(Utilisateur).where(
            Utilisateur.organisation_id == ctx.organisation_id, Utilisateur.id == utilisateur_id
        )
    )
    if utilisateur is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Compte introuvable.")
    if utilisateur.login == admin.login and (corps.actif is False or corps.role == "RELECTEUR"):
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Vous ne pouvez pas retirer vos propres droits."
        )
    changes: dict[str, object] = {}
    if corps.role is not None:
        utilisateur.role = changes["role"] = corps.role
    if corps.actif is not None:
        utilisateur.actif = changes["actif"] = corps.actif
    if corps.categories is not None:
        utilisateur.categories = list(corps.categories)
        changes["categories"] = list(corps.categories)
    if corps.reinitialiser_second_facteur:
        utilisateur.totp_chiffre = None
        utilisateur.totp_active_le = None
        changes["second_facteur"] = "réinitialisé"
    await bd.flush()
    await auditer(
        bd,
        ctx.organisation_id,
        admin.login,
        "utilisateur.modifie",
        cible=utilisateur.login,
        donnees=changes,
    )
    return _utilisateur_lu(utilisateur)
