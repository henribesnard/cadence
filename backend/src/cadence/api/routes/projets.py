"""Projets : création, spécification, approbation du plan, pilotage global et réglages."""

import uuid
from collections.abc import Mapping
from datetime import UTC, datetime
from decimal import Decimal

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from cadence.api.contexte import AdminDep, BdDep, Connecte, ConnecteDep, Contexte, CtxDep, auditer
from cadence.api.pilote import ApprobationRefusee
from cadence.api.schemas import (
    AccesLu,
    AccesModification,
    EtatPilotage,
    JalonLu,
    PlanApprouve,
    PlanDetail,
    PlanificationDemarree,
    PlanLu,
    ProjetCreation,
    ProjetDetail,
    ProjetLu,
    Reglages,
    SecretLu,
    SessionLue,
    SpecificationDeclaration,
    SpecificationLue,
)
from cadence.domaine.plan import trouver_cycles
from cadence.persistance.modeles import (
    Acces,
    Cout,
    Dependance,
    Escalade,
    Jalon,
    Plan,
    Projet,
    SecretRef,
    Session,
    Specification,
)
from cadence.persistance.repositories import JournalRepository, ProjetRepository
from cadence.pilotage.types import DemandeApprobation, EntreePlanification, EntreeProjet

routeur = APIRouter(tags=["projets"])


async def projet_ou_404(bd: AsyncSession, ctx: Contexte, projet_id: uuid.UUID) -> Projet:
    projet = await ProjetRepository(bd, ctx.organisation_id).obtenir(projet_id)
    if projet is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Projet introuvable.")
    return projet


async def consigner(
    bd: AsyncSession,
    ctx: Contexte,
    connecte: Connecte,
    action: str,
    projet_id: uuid.UUID,
    donnees: Mapping[str, object] | None = None,
    cible: str | None = None,
    session_id: uuid.UUID | None = None,
) -> None:
    """Action humaine : ligne d'audit **et** événement du journal du projet (flux temps réel)."""
    contenu = {k: v for k, v in (donnees or {}).items()}
    await auditer(
        bd,
        ctx.organisation_id,
        connecte.login,
        action,
        projet_id=projet_id,
        cible=cible,
        donnees=contenu,
    )
    await JournalRepository(bd, ctx.organisation_id).ajouter(
        projet_id, f"humain.{action}", connecte.acteur, contenu, session_id=session_id
    )


async def _detail(bd: AsyncSession, ctx: Contexte, projet: Projet) -> ProjetDetail:
    org = ctx.organisation_id
    lignes = await bd.execute(
        select(Session.etat, func.count())
        .where(Session.organisation_id == org, Session.projet_id == projet.id)
        .group_by(Session.etat)
    )
    par_etat = {etat: nombre for etat, nombre in lignes}
    ouvertes = await bd.scalar(
        select(func.count()).where(
            Escalade.organisation_id == org,
            Escalade.projet_id == projet.id,
            Escalade.etat == "OUVERTE",
        )
    )
    cout = await bd.scalar(
        select(func.coalesce(func.sum(Cout.montant_eur), 0)).where(
            Cout.organisation_id == org, Cout.projet_id == projet.id
        )
    )
    return ProjetDetail(
        **ProjetLu.model_validate(projet).model_dump(),
        sessions_par_etat=par_etat,
        escalades_ouvertes=ouvertes or 0,
        cout_total_eur=Decimal(cout or 0),
    )


@routeur.get("/projets", summary="Projets de l'organisation")
async def lister(bd: BdDep, ctx: CtxDep, _: ConnecteDep) -> list[ProjetLu]:
    return [
        ProjetLu.model_validate(p) for p in await ProjetRepository(bd, ctx.organisation_id).lister()
    ]


@routeur.post("/projets", status_code=201, summary="Créer un projet")
async def creer(corps: ProjetCreation, bd: BdDep, ctx: CtxDep, admin: AdminDep) -> ProjetDetail:
    projet = await ProjetRepository(bd, ctx.organisation_id).ajouter(Projet(**corps.model_dump()))
    await consigner(
        bd, ctx, admin, "projet.cree", projet.id, {"nom": projet.nom, "depot": projet.depot}
    )
    return await _detail(bd, ctx, projet)


@routeur.get("/projets/{projet_id}", summary="Accueil d'un projet")
async def obtenir(projet_id: uuid.UUID, bd: BdDep, ctx: CtxDep, _: ConnecteDep) -> ProjetDetail:
    return await _detail(bd, ctx, await projet_ou_404(bd, ctx, projet_id))


@routeur.post(
    "/projets/{projet_id}/specification",
    status_code=201,
    summary="Déclarer une nouvelle version de la spécification",
)
async def declarer_specification(
    projet_id: uuid.UUID,
    corps: SpecificationDeclaration,
    bd: BdDep,
    ctx: CtxDep,
    admin: AdminDep,
) -> SpecificationLue:
    await projet_ou_404(bd, ctx, projet_id)
    depot = ProjetRepository(bd, ctx.organisation_id)
    derniere = await depot.derniere_specification(projet_id)
    specification = await depot.ajouter_specification(
        Specification(
            projet_id=projet_id,
            version=(derniere.version + 1) if derniere else 1,
            commit_sha=corps.commit_sha,
            chemin=corps.chemin,
        )
    )
    await consigner(
        bd,
        ctx,
        admin,
        "specification.declaree",
        projet_id,
        {"version": specification.version, "commit": specification.commit_sha},
    )
    return SpecificationLue.model_validate(specification)


async def _dernier_plan(bd: AsyncSession, ctx: Contexte, projet_id: uuid.UUID) -> Plan | None:
    plan: Plan | None = await bd.scalar(
        select(Plan)
        .where(Plan.organisation_id == ctx.organisation_id, Plan.projet_id == projet_id)
        .order_by(Plan.version.desc())
        .limit(1)
    )
    return plan


@routeur.post(
    "/projets/{projet_id}/planification",
    status_code=202,
    summary="Lancer la planification (critique puis plan) de la dernière spécification",
)
async def lancer_planification(
    projet_id: uuid.UUID, bd: BdDep, ctx: CtxDep, admin: AdminDep
) -> PlanificationDemarree:
    """Démarre l'agent planificateur (`spec` § 2.3, phases 2 à 4 ; session 22)."""
    projet = await projet_ou_404(bd, ctx, projet_id)
    if await ProjetRepository(bd, ctx.organisation_id).derniere_specification(projet_id) is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Déclarez d'abord la spécification du projet : la planification part d'elle.",
        )
    await consigner(bd, ctx, admin, "planification.lancee", projet_id)
    await bd.commit()
    demarree = await ctx.pilote.demarrer_planification(
        EntreePlanification(
            projet_id=projet.id,
            organisation_id=ctx.organisation_id,
            depot=projet.depot,
            projet_nom=projet.nom,
            parallelisme_max=projet.parallelisme_max,
            recettes_max=projet.recettes_max,
            plafond_passe_eur=projet.plafond_passe_eur,
        )
    )
    return PlanificationDemarree(demarree=demarree)


@routeur.get("/projets/{projet_id}/plan", summary="Plan courant, sa critique et son contrôle")
async def lire_plan(projet_id: uuid.UUID, bd: BdDep, ctx: CtxDep, _: ConnecteDep) -> PlanDetail:
    """Dernière version du plan (en préparation, proposée ou approuvée) avec sa critique,
    son résumé et les erreurs du dernier contrôle (session 22)."""
    await projet_ou_404(bd, ctx, projet_id)
    plan = await _dernier_plan(bd, ctx, projet_id)
    if plan is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Aucun plan pour ce projet.")
    specification = (
        await bd.get(Specification, plan.specification_id) if plan.specification_id else None
    )
    return PlanDetail(
        **PlanLu.model_validate(plan).model_dump(),
        branche=plan.branche,
        critique=plan.critique,
        resume=plan.resume,
        erreurs=plan.erreurs,
        specification_version=specification.version if specification else None,
    )


def _cycles_en_base(liens: list[tuple[str, str]], numeros: list[str]) -> list[tuple[str, ...]]:
    graphe: dict[str, list[str]] = {n: [] for n in numeros}
    for session, dependance in liens:
        graphe[session].append(dependance)
    return trouver_cycles(graphe)


@routeur.post("/projets/{projet_id}/plan/approuver", summary="Approuver le plan proposé")
async def approuver_plan(
    projet_id: uuid.UUID, bd: BdDep, ctx: CtxDep, admin: AdminDep
) -> PlanApprouve:
    """Approuve la dernière version proposée du plan (équivalent de l'approbation de la PR
    `[PLAN]`), puis démarre le pilotage du projet s'il ne tourne pas déjà.

    Si une planification tourne (session 22), c'est elle qui approuve : elle recontrôle le
    plan sur la tête de la PR (format, acyclicité, testabilité), fusionne la PR, importe le
    plan et démarre le pilotage. Sinon (plan importé à la main), l'approbation se fait ici,
    après le contrôle d'acyclicité des dépendances en base.
    """
    projet = await projet_ou_404(bd, ctx, projet_id)
    org = ctx.organisation_id
    try:
        resultat = await ctx.pilote.approuver_plan(
            projet_id, DemandeApprobation(admin.login, "interface")
        )
    except ApprobationRefusee as refus:
        raise HTTPException(status.HTTP_409_CONFLICT, str(refus)) from None
    if resultat is not None:
        await consigner(bd, ctx, admin, "plan.approuve", projet_id, {"version": resultat.version})
        await bd.commit()
        plan = await _dernier_plan(bd, ctx, projet_id)
        assert plan is not None  # noqa: S101 (approuvé par la planification)
        await bd.refresh(plan)
        return PlanApprouve(
            plan=PlanLu.model_validate(plan), pilotage_demarre=resultat.pilotage_demarre
        )
    plan = await bd.scalar(
        select(Plan)
        .where(Plan.organisation_id == org, Plan.projet_id == projet_id, Plan.etat == "PROPOSE")
        .order_by(Plan.version.desc())
        .limit(1)
        .with_for_update()
    )
    if plan is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Aucun plan proposé à approuver.")
    sessions = list(
        await bd.execute(
            select(Session.id, Session.numero).where(
                Session.organisation_id == org, Session.projet_id == projet_id
            )
        )
    )
    numeros = {identifiant: numero for identifiant, numero in sessions}
    liens = [
        (numeros[lien.session_id], numeros[lien.depend_de_session_id])
        for lien in await bd.scalars(
            select(Dependance).where(
                Dependance.organisation_id == org, Dependance.session_id.in_(numeros)
            )
        )
    ]
    cycles = _cycles_en_base(liens, sorted(numeros.values()))
    if cycles:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Plan refusé : cycle de dépendances "
            + " ; ".join(" → ".join(cycle) for cycle in cycles)
            + ".",
        )
    for ancien in await bd.scalars(
        select(Plan).where(
            Plan.organisation_id == org, Plan.projet_id == projet_id, Plan.etat == "APPROUVE"
        )
    ):
        ancien.etat = "REMPLACE"
    await bd.flush()
    plan.etat = "APPROUVE"
    plan.approuve_par = admin.login
    plan.approuve_le = datetime.now(UTC)
    await bd.flush()
    await consigner(bd, ctx, admin, "plan.approuve", projet_id, {"version": plan.version})
    await bd.commit()
    demarre = await ctx.pilote.demarrer_projet(
        EntreeProjet(
            projet_id=projet.id,
            organisation_id=org,
            depot=projet.depot,
            parallelisme_max=projet.parallelisme_max,
            recettes_max=projet.recettes_max,
        )
    )
    if demarre and projet.pause:
        await ctx.pilote.signaler_projet(projet.id, "interrupteur_arret", True)
    return PlanApprouve(plan=PlanLu.model_validate(plan), pilotage_demarre=demarre)


async def _interrupteur(
    projet_id: uuid.UUID, bd: AsyncSession, ctx: Contexte, admin: Connecte, action: str, actif: bool
) -> EtatPilotage:
    projet = await projet_ou_404(bd, ctx, projet_id)
    projet.pause = actif
    await consigner(bd, ctx, admin, action, projet_id, {"pause": actif})
    await bd.commit()
    transmis = await ctx.pilote.signaler_projet(projet_id, "interrupteur_arret", actif)
    return EtatPilotage(
        pause=actif, arret_urgence=action == "projet.arret_urgence", signal_transmis=transmis
    )


@routeur.post("/projets/{projet_id}/pause", summary="Mettre le projet en pause")
async def pause(projet_id: uuid.UUID, bd: BdDep, ctx: CtxDep, admin: AdminDep) -> EtatPilotage:
    """Aucune nouvelle passe ne démarre ; les passes en cours se terminent (`spec` § 2.7)."""
    return await _interrupteur(projet_id, bd, ctx, admin, "projet.pause", True)


@routeur.post("/projets/{projet_id}/reprendre", summary="Reprendre le projet")
async def reprendre(projet_id: uuid.UUID, bd: BdDep, ctx: CtxDep, admin: AdminDep) -> EtatPilotage:
    return await _interrupteur(projet_id, bd, ctx, admin, "projet.reprise", False)


@routeur.post("/projets/{projet_id}/arret-urgence", summary="Arrêt d'urgence du projet")
async def arret_urgence(
    projet_id: uuid.UUID, bd: BdDep, ctx: CtxDep, admin: AdminDep
) -> EtatPilotage:
    """Interrupteur d'arrêt (`spec` § 2.7) : plus aucun lancement jusqu'à la reprise.

    L'interruption des passes déjà en cours n'existe pas encore dans le domaine (ADR 0014,
    suite proposée) : elles se terminent ou atteignent leur durée maximale (RG-06).
    """
    return await _interrupteur(projet_id, bd, ctx, admin, "projet.arret_urgence", True)


@routeur.get("/projets/{projet_id}/reglages", summary="Réglages du projet")
async def lire_reglages(projet_id: uuid.UUID, bd: BdDep, ctx: CtxDep, _: ConnecteDep) -> Reglages:
    return Reglages.model_validate(await projet_ou_404(bd, ctx, projet_id), from_attributes=True)


@routeur.put("/projets/{projet_id}/reglages", summary="Modifier les réglages du projet")
async def modifier_reglages(
    projet_id: uuid.UUID, corps: Reglages, bd: BdDep, ctx: CtxDep, admin: AdminDep
) -> Reglages:
    projet = await projet_ou_404(bd, ctx, projet_id)
    avant = Reglages.model_validate(projet, from_attributes=True)
    for champ, valeur in corps.model_dump().items():
        setattr(projet, champ, valeur)
    await bd.flush()
    changes = {
        champ: {"avant": str(getattr(avant, champ)), "apres": str(valeur)}
        for champ, valeur in corps.model_dump().items()
        if getattr(avant, champ) != valeur
    }
    await consigner(bd, ctx, admin, "reglages.modifies", projet_id, changes)
    return corps


@routeur.get("/projets/{projet_id}/acces", summary="Accès aux modèles et leurs plafonds")
async def lister_acces(
    projet_id: uuid.UUID, bd: BdDep, ctx: CtxDep, _: ConnecteDep
) -> list[AccesLu]:
    await projet_ou_404(bd, ctx, projet_id)
    lignes = await bd.scalars(
        select(Acces)
        .where(Acces.organisation_id == ctx.organisation_id, Acces.projet_id == projet_id)
        .order_by(Acces.nom)
    )
    return [AccesLu.model_validate(a) for a in lignes]


@routeur.patch("/projets/{projet_id}/acces/{acces_id}", summary="Plafond mensuel d'un accès")
async def modifier_acces(
    projet_id: uuid.UUID,
    acces_id: uuid.UUID,
    corps: AccesModification,
    bd: BdDep,
    ctx: CtxDep,
    admin: AdminDep,
) -> AccesLu:
    await projet_ou_404(bd, ctx, projet_id)
    acces = await bd.scalar(
        select(Acces).where(
            Acces.organisation_id == ctx.organisation_id,
            Acces.projet_id == projet_id,
            Acces.id == acces_id,
        )
    )
    if acces is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Accès introuvable.")
    if acces.type_acces != "cle_api" and corps.plafond_mensuel_eur is not None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Un abonnement se règle en quotas, pas en euros.",
        )
    acces.plafond_mensuel_eur = corps.plafond_mensuel_eur
    await bd.flush()
    await bd.refresh(acces)
    await consigner(
        bd,
        ctx,
        admin,
        "acces.modifie",
        projet_id,
        {"acces": acces.nom, "plafond_mensuel_eur": str(corps.plafond_mensuel_eur)},
        cible=str(acces.id),
    )
    return AccesLu.model_validate(acces)


@routeur.get(
    "/projets/{projet_id}/secrets",
    summary="Références des secrets du projet (noms seulement, jamais de valeur)",
)
async def lister_secrets(
    projet_id: uuid.UUID, bd: BdDep, ctx: CtxDep, _: ConnecteDep
) -> list[SecretLu]:
    await projet_ou_404(bd, ctx, projet_id)
    lignes = await bd.scalars(
        select(SecretRef)
        .where(SecretRef.organisation_id == ctx.organisation_id, SecretRef.projet_id == projet_id)
        .order_by(SecretRef.nom)
    )
    return [SecretLu.model_validate(s) for s in lignes]


@routeur.get("/projets/{projet_id}/sessions", summary="Sessions du plan et leur état")
async def lister_sessions(
    projet_id: uuid.UUID, bd: BdDep, ctx: CtxDep, _: ConnecteDep, etat: str | None = None
) -> list[SessionLue]:
    await projet_ou_404(bd, ctx, projet_id)
    requete = select(Session).where(
        Session.organisation_id == ctx.organisation_id, Session.projet_id == projet_id
    )
    if etat is not None:
        requete = requete.where(Session.etat == etat)
    return [
        SessionLue.model_validate(s) for s in await bd.scalars(requete.order_by(Session.numero))
    ]


@routeur.get("/projets/{projet_id}/jalons", summary="Jalons humains du projet")
async def lister_jalons(
    projet_id: uuid.UUID, bd: BdDep, ctx: CtxDep, _: ConnecteDep
) -> list[JalonLu]:
    await projet_ou_404(bd, ctx, projet_id)
    lignes = await bd.scalars(
        select(Jalon)
        .where(Jalon.organisation_id == ctx.organisation_id, Jalon.projet_id == projet_id)
        .order_by(Jalon.code)
    )
    return [JalonLu.model_validate(j) for j in lignes]
