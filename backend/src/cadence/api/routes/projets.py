"""Projets : création, spécification, approbation du plan, pilotage global et réglages."""

import contextlib
import logging
import uuid
from collections.abc import Collection, Mapping, Sequence
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from cadence.api.attente import attente_du_projet, attentes_des_sessions
from cadence.api.contexte import AdminDep, BdDep, Connecte, ConnecteDep, Contexte, CtxDep, auditer
from cadence.api.depenses import depense_lue
from cadence.api.etat_acces import avec_etats
from cadence.api.journal import masquer_modele
from cadence.api.modeles import changer_modeles
from cadence.api.notifications import notifications_du_projet
from cadence.api.partage import projets_partageant, rattacher
from cadence.api.passes import passes_lues
from cadence.api.pilote import (
    MESSAGE_APPROBATION_ENREGISTREE,
    MESSAGE_ENVOI_INCERTAIN,
    MESSAGE_PLANIFICATION_ARRETEE,
    ApprobationRefusee,
    PilotageInjoignable,
    prevenir,
)
from cadence.api.schemas import (
    AccesEnregistre,
    AccesLu,
    AccesModification,
    AccesReutilise,
    ApprobationEnAttente,
    AttentePlan,
    CheminDepot,
    EtatPilotage,
    IndicateursLus,
    JalonLu,
    NiveauInferieurAccepte,
    NotificationsProjet,
    PartDepense,
    PasseLue,
    PlanApprouve,
    PlanDetail,
    PlanificationDemarree,
    PlanLu,
    ProjetCreation,
    ProjetDetail,
    ProjetLu,
    ProjetServiLu,
    ProtectionLue,
    QuotaSaisi,
    Reglages,
    ReglagesEnregistres,
    ReglagesLus,
    SecretLu,
    ServiceLu,
    SessionLue,
    SpecificationDeclaration,
    SpecificationLue,
    TauxModeleLu,
    VerificationProtection,
    VersionMainLue,
)
from cadence.catalogue.annonces import nom_source
from cadence.catalogue.fournisseurs import FournisseurCle
from cadence.domaine.budgets import Acces as AccesDomaine
from cadence.domaine.budgets import (
    BudgetInvalide,
    PlafondsProjet,
    verifier_acces_saisi,
    verifier_saisie,
)
from cadence.domaine.cloture import plan_execute
from cadence.domaine.depenses import Depense, Famille, depense, par_famille
from cadence.domaine.etats.modele import Etat, TypePasse
from cadence.domaine.indicateurs import PasseVue, calculer
from cadence.domaine.plan import trouver_cycles
from cadence.domaine.registres import registres_du_serveur
from cadence.github.faits import AccesApp, EtatAcces
from cadence.persistance.cles import ACTIF, ProjetDeLaCle, modeles_de
from cadence.persistance.depenses import lire_lignes
from cadence.persistance.fournisseurs import demander_reglage, fournisseur_de
from cadence.persistance.modeles import (
    Acces,
    CleAcces,
    Cloture,
    Cout,
    Dependance,
    Escalade,
    Evenement,
    Jalon,
    Passe,
    Plan,
    Projet,
    SecretRef,
    SecretValeur,
    Session,
    Specification,
    Verdict,
)
from cadence.persistance.repositories import JournalRepository, ProjetRepository
from cadence.pilotage.activites_budget import acces_du_domaine
from cadence.pilotage.mises_a_jour import SansConfirmation
from cadence.pilotage.types import (
    CATALOGUE_ORGANISATION,
    EVENEMENT_NON_PROTEGE,
    EVENEMENT_PROTEGE,
    DemandeApprobation,
    EntreePlanification,
    EntreeProjet,
    EntreeProtection,
    RefProjet,
    ReglagesModifies,
)
from cadence.pilotage.types import Reglages as ReglagesPilotage

journal = logging.getLogger(__name__)
routeur = APIRouter(tags=["projets"])

APPROBATION_EN_ATTENTE = "plan.approbation_en_attente"
"""Action consignée : approbation gardée par Temporal, worker arrêté (RL-16)."""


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
    evenement_id: uuid.UUID | None = None,
) -> None:
    """Action humaine : ligne d'audit **et** événement du journal du projet (flux temps réel).

    Une demande que la base retient est consignée **avant** le signal, dans la transaction de son
    effet. Une demande que Temporal seul prend en charge l'est **après** son accord : refusée, elle
    ne laisse aucune trace qui la donnerait pour faite (ADR 0025)."""
    contenu = {k: v for k, v in (donnees or {}).items()}
    if connecte.par_assistant:
        contenu["prepare_par"] = "assistant"
    await auditer(
        bd,
        ctx.organisation_id,
        connecte.login,
        action,
        projet_id=projet_id,
        cible=cible,
        donnees=contenu,
    )
    if evenement_id is None:
        await JournalRepository(bd, ctx.organisation_id).ajouter(
            projet_id, f"humain.{action}", connecte.acteur, contenu, session_id=session_id
        )
        return
    # Le workflow l'écrit aussi, sous le même identifiant : une seule ligne au journal.
    await bd.execute(
        insert(Evenement)
        .values(
            id=evenement_id,
            organisation_id=ctx.organisation_id,
            projet_id=projet_id,
            type=f"humain.{action}",
            acteur=connecte.acteur,
            donnees=contenu,
        )
        .on_conflict_do_nothing(index_elements=[Evenement.id])
    )


async def consigner_accepte(
    bd: AsyncSession,
    ctx: Contexte,
    connecte: Connecte,
    action: str,
    projet_id: uuid.UUID,
    donnees: Mapping[str, object] | None = None,
    cible: str | None = None,
    session_id: uuid.UUID | None = None,
    evenement_id: uuid.UUID | None = None,
) -> None:
    """`consigner` pour une demande que Temporal vient d'accepter : elle **est** partie. Une base
    coupée à cet instant n'en fait pas une erreur à l'écran (RL-12)."""
    try:
        await consigner(
            bd, ctx, connecte, action, projet_id, donnees, cible, session_id, evenement_id
        )
        await bd.commit()
    except (SQLAlchemyError, OSError) as erreur:
        journal.warning(
            "Demande %s acceptée par Temporal mais non consignée : %s",
            action,
            type(erreur).__name__,
        )
        with contextlib.suppress(SQLAlchemyError, OSError):
            await bd.rollback()


async def projets_lus(bd: AsyncSession, ctx: Contexte, projets: list[Projet]) -> list[ProjetLu]:
    """Projets avec leur avancement : plan entièrement exécuté, dernière livraison."""
    org, ids = ctx.organisation_id, [p.id for p in projets]
    etats: dict[uuid.UUID, list[Etat]] = {}
    for projet_id, etat in await bd.execute(
        select(Session.projet_id, Session.etat)
        .where(Session.organisation_id == org, Session.projet_id.in_(ids))
        .distinct()
    ):
        etats.setdefault(projet_id, []).append(Etat(etat))
    clotures = {
        projet_id: {
            "cloture_etat": etat,
            # Seulement si l'escalade existe : on peut alors y répondre (RQ-5).
            "cloture_question": escalade_id is not None,
            "cloture_refusee": verdict == "REFUSEE",
            "cloture_message": message if escalade_id is not None else None,
        }
        for projet_id, etat, escalade_id, verdict, message in await bd.execute(
            select(
                Cloture.projet_id,
                Cloture.etat,
                Escalade.id,
                Cloture.rapport["recette"]["verdict"].as_string(),
                Cloture.message,
            )
            .outerjoin(Escalade, Escalade.id == Cloture.escalade_id)
            .where(Cloture.organisation_id == org, Cloture.projet_id.in_(ids))
            .order_by(Cloture.numero)
        )
    }
    return [
        ProjetLu.model_validate(p).model_copy(
            update={
                "plan_execute": plan_execute(etats.get(p.id, [])),
                **clotures.get(p.id, {}),
            }
        )
        for p in projets
    ]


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
    specification = await ProjetRepository(bd, org).derniere_specification(projet.id)
    return ProjetDetail(
        protection=await _protection(bd, projet),
        attente=await attente_du_projet(bd, ctx, projet),
        **(await projets_lus(bd, ctx, [projet]))[0].model_dump(),
        niveau_inferieur=(
            NiveauInferieurAccepte(
                le=projet.niveau_inferieur_accepte_le, par=projet.niveau_inferieur_accepte_par
            )
            if projet.niveau_inferieur_accepte_le is not None
            else None
        ),
        sessions_par_etat=par_etat,
        escalades_ouvertes=ouvertes or 0,
        cout_total_eur=Decimal(cout or 0),
        specification=(
            SpecificationLue.model_validate(specification) if specification is not None else None
        ),
        passes_en_cours=await _passes_du_plan_en_cours(bd, ctx, projet),
    )


async def _passes_du_plan_en_cours(
    bd: AsyncSession, ctx: Contexte, projet: Projet
) -> list[PasseLue]:
    """Planification et vérification finale : elles n'ont pas de session (RP-52)."""
    passes = await bd.scalars(
        select(Passe)
        .join(Plan, Plan.id == Passe.plan_id)
        .where(
            Passe.organisation_id == ctx.organisation_id,
            Plan.projet_id == projet.id,
            Passe.etat == "EN_COURS",
        )
    )
    return [
        masquer_modele(lue, ctx.valeurs_secretes)
        for lue in await passes_lues(bd, ctx.organisation_id, list(passes), PasseLue)
    ]


async def _protection(bd: AsyncSession, projet: Projet) -> ProtectionLue | None:
    dernier = await bd.scalar(
        select(Evenement)
        .where(
            Evenement.organisation_id == projet.organisation_id,
            Evenement.projet_id == projet.id,
            Evenement.type.in_((EVENEMENT_PROTEGE, EVENEMENT_NON_PROTEGE)),
        )
        .order_by(Evenement.cree_le.desc(), Evenement.id.desc())
        .limit(1)
    )
    if dernier is None:
        return None
    return ProtectionLue(**{**dernier.donnees, "verifiee_le": dernier.cree_le})


def _refus_des_apps(depot: str, acces: tuple[AccesApp, ...] | None) -> HTTPException | None:
    """Pourquoi le projet n'est pas créé, et quoi faire (RP-1). Une panne n'est jamais
    présentée comme un accès manquant."""
    if acces is None:
        return HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Le projet n'est pas créé : le worker ne répond pas, l'accès des GitHub Apps au "
            f"dépôt {depot} n'a pas pu être vérifié. Vérifiez que le worker tourne, puis "
            "réessayez.",
        )
    refusees = [a for a in acces if a.etat is EtatAcces.REFUSE]
    en_panne = [a for a in acces if a.etat is EtatAcces.PANNE]
    if refusees:
        lignes = [f"{a.cause}. À faire : {a.action}." for a in refusees]
        if en_panne:
            lignes.append(
                f"L'accès de l'App « {en_panne[0].app} » n'a pas pu être vérifié : GitHub ne "
                "répond pas."
            )
        return HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Le projet n'est pas créé.\n" + "\n".join(f"{x[0].upper()}{x[1:]}" for x in lignes),
        )
    if en_panne:
        return HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Le projet n'est pas créé : GitHub ne répond pas, l'accès des GitHub Apps au dépôt "
            f"{depot} n'a pas pu être vérifié. Rien n'indique qu'il manque : réessayez dans "
            "quelques minutes.",
        )
    return None


@routeur.get("/projets", summary="Projets de l'organisation")
async def lister(bd: BdDep, ctx: CtxDep, _: ConnecteDep) -> list[ProjetLu]:
    """Projets archivés compris (`archive_le`) : l'interface les range à part."""
    projets = await ProjetRepository(bd, ctx.organisation_id).lister()
    return await projets_lus(bd, ctx, list(projets))


@routeur.post("/projets", status_code=201, summary="Créer un projet")
async def creer(corps: ProjetCreation, bd: BdDep, ctx: CtxDep, admin: AdminDep) -> ProjetDetail:
    """Refusé (409) si le dépôt porte déjà un projet de l'organisation, casse ignorée : deux
    projets sur un même dépôt y écriraient les mêmes branches (`plan/v1`, `session/NN-…`).
    Refusé (422) si l'une des deux GitHub Apps n'atteint pas le dépôt ; 503 si GitHub ou le
    worker ne répond pas."""
    for deja in await bd.scalars(
        select(Projet).where(
            Projet.organisation_id == ctx.organisation_id,
            func.lower(Projet.depot) == corps.depot.lower(),
        )
    ):
        if deja.archive_le is None:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                f"Le dépôt {corps.depot} est déjà piloté par le projet « {deja.nom} » : "
                "un dépôt ne porte qu'un projet.",
            )
        if await _dernier_plan(bd, ctx, deja.id) is not None:
            # Ses branches et ses pull requests existent : un nouveau projet les réécrirait.
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                f"Le dépôt {corps.depot} porte le travail du projet archivé « {deja.nom} ». "
                "Restaurez ce projet au lieu d'en créer un autre.",
            )
    refus = _refus_des_apps(corps.depot, await ctx.pilote.acces_apps(corps.depot))
    if refus is not None:
        raise refus
    projet = await ProjetRepository(bd, ctx.organisation_id).ajouter(
        Projet(**corps.model_dump(exclude={"acces"}))
    )
    await consigner(
        bd, ctx, admin, "projet.cree", projet.id, {"nom": projet.nom, "depot": projet.depot}
    )
    # Tout ou rien : une clé refusée ne laisse pas un projet à moitié préparé.
    choisis = [await reutiliser(bd, ctx, admin, projet, choix) for choix in corps.acces]
    detail = await _detail(bd, ctx, projet)
    if choisis:
        await bd.commit()
        await prevenir(ctx.pilote.synchroniser_passerelle())
    return detail


@routeur.get("/projets/{projet_id}", summary="Accueil d'un projet")
async def obtenir(projet_id: uuid.UUID, bd: BdDep, ctx: CtxDep, _: ConnecteDep) -> ProjetDetail:
    return await _detail(bd, ctx, await projet_ou_404(bd, ctx, projet_id))


@routeur.post(
    "/projets/{projet_id}/protection",
    status_code=202,
    summary="Protéger la branche main du dépôt, ou vérifier sa protection",
)
async def verifier_protection(
    projet_id: uuid.UUID, bd: BdDep, ctx: CtxDep, admin: AdminDep
) -> VerificationProtection:
    """Crée les règles absentes sans modifier celles qui existent, puis relit GitHub. Le
    résultat arrive dans le journal et dans `protection` de l'accueil du projet."""
    projet = await projet_ou_404(bd, ctx, projet_id)
    demarree = await ctx.pilote.verifier_protection(
        EntreeProtection(projet.id, ctx.organisation_id, projet.depot)
    )
    await consigner_accepte(
        bd, ctx, admin, "protection.demandee", projet_id, {"depot": projet.depot}
    )
    return VerificationProtection(demarree=demarree)


@routeur.get(
    "/projets/{projet_id}/notifications", summary="Canaux qui préviennent le porteur, constatés"
)
async def lire_notifications_du_projet(
    projet_id: uuid.UUID, bd: BdDep, ctx: CtxDep, _: ConnecteDep
) -> NotificationsProjet:
    return await notifications_du_projet(bd, ctx, await projet_ou_404(bd, ctx, projet_id))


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


@routeur.get(
    "/projets/{projet_id}/specification/main",
    summary="Dernière version de main : le commit à déclarer, et l'état de la CI",
)
async def lire_version_main(
    projet_id: uuid.UUID, bd: BdDep, ctx: CtxDep, _: AdminDep, chemin: CheminDepot = "spec/"
) -> VersionMainLue:
    """Lecture seule : rien n'est déclaré. GitHub est interrogé par le worker, seul détenteur des
    clés des GitHub Apps."""
    projet = await projet_ou_404(bd, ctx, projet_id)
    depot = projet.depot
    await bd.commit()  # la lecture de GitHub peut durer : aucune transaction ouverte d'ici là
    lue = await ctx.pilote.version_main(depot, chemin)
    if lue is None:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Cadence n'a pas pu lire votre dépôt : le worker ne répond pas. Vérifiez qu'il tourne, "
            "puis réessayez.",
        )
    return VersionMainLue(
        etat=lue.etat.value,
        commit_sha=lue.commit_sha,
        date=lue.date,
        message=lue.message,
        controles=lue.controles.value,
        artefact=ctx.configuration.controles_artefact_junit,
    )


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
    demarree = await ctx.pilote.demarrer_planification(
        EntreePlanification(
            projet_id=projet.id,
            organisation_id=ctx.organisation_id,
            depot=projet.depot,
            projet_nom=projet.nom,
            # Agents du catalogue de l'organisation (ADR 0018), jamais les agents simulés.
            adaptateur=CATALOGUE_ORGANISATION,
            parallelisme_max=projet.parallelisme_max,
            recettes_max=projet.recettes_max,
            plafond_passe_eur=projet.plafond_passe_eur,
            # R2 (pilote réel) : transmise au pilotage que la planification démarrera.
            reglages=ReglagesPilotage(heure_recapitulatif=projet.heure_recapitulatif),
        )
    )
    await consigner_accepte(bd, ctx, admin, "planification.lancee", projet_id)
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
        differentiel=plan.differentiel,
        attente=await _attente(bd, plan),
        approbation_en_attente=await _approbation_en_attente(bd, plan),
        a_demarrer=plan.etat == "APPROUVE"
        and await _plan_jamais_demarre(bd, ctx, projet_id) is not None,
        passes=[
            masquer_modele(lue, ctx.valeurs_secretes)
            for lue in await passes_lues(
                bd,
                ctx.organisation_id,
                list(
                    await bd.scalars(
                        select(Passe).where(
                            Passe.organisation_id == ctx.organisation_id,
                            Passe.plan_id == plan.id,
                            # Les recettes finales du même plan sont à l'écran Livraison.
                            Passe.type == TypePasse.PLANIFICATION.value,
                        )
                    )
                ),
                PasseLue,
            )
        ],
    )


async def _attente(bd: AsyncSession, plan: Plan) -> AttentePlan | None:
    """Accès attendu par la planification de ce plan, d'après la fin de son journal."""
    if plan.etat != "EN_PREPARATION":
        return None
    dernier = await bd.scalar(
        select(Evenement)
        .where(
            Evenement.organisation_id == plan.organisation_id,
            Evenement.projet_id == plan.projet_id,
            Evenement.type.like("planification.%"),
        )
        .order_by(Evenement.cree_le.desc(), Evenement.id.desc())
        .limit(1)
    )
    if (
        dernier is None
        or dernier.type != "planification.en_attente_acces"
        or dernier.donnees.get("plan_version") != plan.version
    ):
        return None
    reprise = dernier.donnees.get("reprise")
    return AttentePlan(
        depuis=dernier.cree_le,
        message=dernier.donnees["message"],
        reprise=datetime.fromisoformat(reprise) if reprise else None,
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
    except SansConfirmation as attente:
        if attente.acceptee:
            raise
        await _garder_approbation(bd, ctx, admin, projet_id)
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, MESSAGE_APPROBATION_ENREGISTREE
        ) from None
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
        approuve = await _plan_jamais_demarre(bd, ctx, projet_id)
        if approuve is None:
            raise HTTPException(status.HTTP_409_CONFLICT, "Aucun plan proposé à approuver.")
        return await _demarrer_pilotage(bd, ctx, admin, projet, approuve)
    if plan.branche is not None:
        # Plan du planificateur, qui seul fusionne la PR et crée les sessions : l'approuver ici
        # terminerait aussitôt un projet sans session (recette du lot 3, D1).
        raise HTTPException(status.HTTP_410_GONE, MESSAGE_PLANIFICATION_ARRETEE)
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
    return await _demarrer_pilotage(bd, ctx, admin, projet, plan)


async def _garder_approbation(
    bd: AsyncSession, ctx: Contexte, admin: Connecte, projet_id: uuid.UUID
) -> None:
    """Worker arrêté (RL-16, ADR 0029) : l'approbation part en signal, que Temporal garde sur
    disque, puis le journal le dit. Sans danger deux fois : approuver est idempotent."""
    try:
        recue = await ctx.pilote.transmettre_approbation(
            projet_id, DemandeApprobation(admin.login, "interface")
        )
    except PilotageInjoignable:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, MESSAGE_ENVOI_INCERTAIN) from None
    plan = await _dernier_plan(bd, ctx, projet_id)
    if not recue:
        if plan is not None and plan.etat == "PROPOSE" and plan.branche is not None:
            raise HTTPException(status.HTTP_410_GONE, MESSAGE_PLANIFICATION_ARRETEE)
        raise HTTPException(status.HTTP_409_CONFLICT, "Aucun plan proposé à approuver.")
    connue = await _approbation_en_attente(bd, plan) if plan is not None else None
    if connue is None or connue.refus:
        await consigner_accepte(
            bd,
            ctx,
            admin,
            APPROBATION_EN_ATTENTE,
            projet_id,
            {"version": plan.version if plan is not None else None},
        )


async def _approbation_en_attente(bd: AsyncSession, plan: Plan) -> ApprobationEnAttente | None:
    """L'approbation enregistrée de ce plan encore proposé, et son refus éventuel."""
    if plan.etat != "PROPOSE":
        return None
    enregistree: Evenement | None = None
    refus: list[str] = []
    for evenement in await bd.scalars(
        select(Evenement)
        .where(
            Evenement.organisation_id == plan.organisation_id,
            Evenement.projet_id == plan.projet_id,
            Evenement.type.in_(
                (f"humain.{APPROBATION_EN_ATTENTE}", "plan.propose", "plan.approbation_refusee")
            ),
        )
        .order_by(Evenement.cree_le, Evenement.id)
    ):
        if evenement.type == "plan.propose":
            enregistree, refus = None, []
        elif evenement.type == "plan.approbation_refusee":
            refus = [str(e) for e in evenement.donnees.get("erreurs", ())]
        elif evenement.donnees.get("version") == plan.version:
            enregistree, refus = evenement, []
    if enregistree is None:
        return None
    return ApprobationEnAttente(le=enregistree.cree_le, par=enregistree.acteur, refus=refus)


async def _plan_jamais_demarre(
    bd: AsyncSession, ctx: Contexte, projet_id: uuid.UUID
) -> Plan | None:
    """Plan approuvé pendant une panne de Temporal : le pilotage n'a pas pu démarrer. Le journal
    porte l'approbation, jamais le démarrage."""
    types = set(
        await bd.scalars(
            select(Evenement.type)
            .where(
                Evenement.organisation_id == ctx.organisation_id,
                Evenement.projet_id == projet_id,
                Evenement.type.in_(
                    ("humain.plan.approuve", "humain.projet.demarrage", "projet.demarre")
                ),
            )
            .distinct()
        )
    )
    if types != {"humain.plan.approuve"}:
        return None
    plan: Plan | None = await bd.scalar(
        select(Plan)
        .where(
            Plan.organisation_id == ctx.organisation_id,
            Plan.projet_id == projet_id,
            Plan.etat == "APPROUVE",
        )
        .order_by(Plan.version.desc())
        .limit(1)
    )
    return plan


async def _demarrer_pilotage(
    bd: AsyncSession, ctx: Contexte, admin: Connecte, projet: Projet, plan: Plan
) -> PlanApprouve:
    lu, version = PlanLu.model_validate(plan), plan.version
    try:
        demarre = await ctx.pilote.demarrer_projet(
            EntreeProjet(
                projet_id=projet.id,
                organisation_id=ctx.organisation_id,
                depot=projet.depot,
                adaptateur=CATALOGUE_ORGANISATION,
                parallelisme_max=projet.parallelisme_max,
                recettes_max=projet.recettes_max,
                reglages=ReglagesPilotage(heure_recapitulatif=projet.heure_recapitulatif),
            )
        )
    except PilotageInjoignable:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Le plan est approuvé, mais le moteur de Cadence ne répond pas : le projet n'a pas "
            "démarré. Choisissez « Démarrer le projet » dans quelques minutes.",
        ) from None
    # Accepté : ne plus dire « le projet n'a pas démarré » avant même son premier événement (RL-13).
    await consigner_accepte(bd, ctx, admin, "projet.demarrage", projet.id, {"version": version})
    # Pause ou arrêt d'urgence déjà demandés : le pilotage les lit en base avant tout lancement.
    return PlanApprouve(plan=lu, pilotage_demarre=demarre)


async def _interrupteur(
    projet_id: uuid.UUID,
    bd: AsyncSession,
    ctx: Contexte,
    admin: Connecte,
    action: str,
    *,
    pause: bool,
    arret_urgence: bool,
) -> EtatPilotage:
    """Enregistre l'état puis le transmet au `ProjetWorkflow` (signal `interrupteur_arret`,
    actif en pause comme en arrêt d'urgence) : le tour suivant ne lance plus rien."""
    projet = await projet_ou_404(bd, ctx, projet_id)
    projet.pause = pause
    projet.arret_urgence = arret_urgence
    await consigner(
        bd, ctx, admin, action, projet_id, {"pause": pause, "arret_urgence": arret_urgence}
    )
    await bd.commit()
    transmis, joignable = await prevenir(
        ctx.pilote.signaler_projet(projet_id, "interrupteur_arret", pause or arret_urgence)
    )
    return EtatPilotage(
        pause=pause,
        arret_urgence=arret_urgence,
        signal_transmis=transmis,
        moteur_joignable=joignable,
    )


@routeur.post("/projets/{projet_id}/pause", summary="Mettre le projet en pause")
async def pause(projet_id: uuid.UUID, bd: BdDep, ctx: CtxDep, admin: AdminDep) -> EtatPilotage:
    """Aucune nouvelle passe ne démarre ; les passes en cours se terminent (`spec` § 2.7)."""
    projet = await projet_ou_404(bd, ctx, projet_id)
    return await _interrupteur(
        projet_id, bd, ctx, admin, "projet.pause", pause=True, arret_urgence=projet.arret_urgence
    )


@routeur.post("/projets/{projet_id}/reprendre", summary="Reprendre le projet")
async def reprendre(projet_id: uuid.UUID, bd: BdDep, ctx: CtxDep, admin: AdminDep) -> EtatPilotage:
    """Lève la pause **et** l'arrêt d'urgence : les lancements reprennent au tour suivant."""
    return await _interrupteur(
        projet_id, bd, ctx, admin, "projet.reprise", pause=False, arret_urgence=False
    )


@routeur.post("/projets/{projet_id}/arret-urgence", summary="Arrêt d'urgence du projet")
async def arret_urgence(
    projet_id: uuid.UUID, bd: BdDep, ctx: CtxDep, admin: AdminDep
) -> EtatPilotage:
    """Interrupteur d'arrêt (`spec` § 2.7) : plus aucun lancement jusqu'à la reprise.
    L'arrêt d'urgence met aussi le projet en pause ; seule la reprise lève les deux.

    L'interruption des passes déjà en cours n'existe pas encore dans le domaine (ADR 0014,
    suite proposée) : elles se terminent ou atteignent leur durée maximale (RG-06).
    """
    return await _interrupteur(
        projet_id, bd, ctx, admin, "projet.arret_urgence", pause=True, arret_urgence=True
    )


@routeur.post(
    "/projets/{projet_id}/archivage", summary="Archiver le projet (réversible, sans rien effacer)"
)
async def archiver(projet_id: uuid.UUID, bd: BdDep, ctx: CtxDep, admin: AdminDep) -> ProjetDetail:
    """Le projet quitte les listes ; ses passes en cours sont arrêtées proprement, plus rien n'y
    démarre et personne n'est prévenu. Rien n'est supprimé, ni ici ni sur GitHub (ADR 0026)."""
    projet = await projet_ou_404(bd, ctx, projet_id)
    projet.archive_le, projet.archive_par = datetime.now(UTC), admin.login
    await consigner(bd, ctx, admin, "projet.archivage", projet_id, {"nom": projet.nom})
    await bd.flush()
    # Avant de valider : si Temporal ne répond pas, rien n'est archivé (503). L'arrêt attend que
    # l'archivage soit lisible en base, et ne fait rien s'il ne l'est jamais.
    await ctx.pilote.arreter_travail(RefProjet(projet_id, ctx.organisation_id))
    await bd.commit()
    await prevenir(ctx.pilote.signaler_projet(projet_id, "interrupteur_arret", True))
    return await _detail(bd, ctx, projet)


@routeur.post("/projets/{projet_id}/restauration", summary="Restaurer un projet archivé")
async def restaurer(projet_id: uuid.UUID, bd: BdDep, ctx: CtxDep, admin: AdminDep) -> ProjetDetail:
    """Le projet reprend où il en était : questions, livraison et réserves comprises. Une pause
    posée avant l'archivage reste posée. Refusé (409) si un autre projet a pris son dépôt."""
    projet = await projet_ou_404(bd, ctx, projet_id)
    if projet.archive_le is None:
        return await _detail(bd, ctx, projet)
    autre = await bd.scalar(
        select(Projet.nom).where(
            Projet.organisation_id == ctx.organisation_id,
            Projet.id != projet_id,
            Projet.archive_le.is_(None),
            func.lower(Projet.depot) == projet.depot.lower(),
        )
    )
    if autre is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Le dépôt {projet.depot} est maintenant piloté par le projet « {autre} » : un dépôt "
            "ne porte qu'un projet. Archivez d'abord celui-ci.",
        )
    projet.archive_le = projet.archive_par = None
    await consigner(bd, ctx, admin, "projet.restauration", projet_id, {"nom": projet.nom})
    await bd.commit()
    # La base fait foi : un signal perdu ne fait que retarder la reprise (ADR 0025).
    arret = projet.pause or projet.arret_urgence
    await prevenir(ctx.pilote.signaler_projet(projet_id, "interrupteur_arret", arret))
    await prevenir(annoncer_reglages(ctx, projet))
    return await _detail(bd, ctx, projet)


async def plafonds_du_projet(
    bd: AsyncSession, ctx: Contexte, projet: Projet, reglages: Reglages | None = None
) -> PlafondsProjet:
    """Plafonds du projet tels qu'ils seraient avec `reglages` (sinon ceux en base)."""
    r = reglages or Reglages.model_validate(projet, from_attributes=True)
    lignes = await bd.scalars(
        select(Acces)
        .where(Acces.organisation_id == ctx.organisation_id, Acces.projet_id == projet.id, ACTIF)
        .order_by(Acces.nom)
    )
    return PlafondsProjet(
        total_eur=r.budget_total_eur,
        mensuel_eur=r.budget_mensuel_eur,
        passe_eur=r.plafond_passe_eur,
        seuils=tuple(r.seuils_alerte),
        acces=tuple(acces_du_domaine(a) for a in lignes),
    )


async def annoncer_reglages(ctx: Contexte, projet: Projet) -> bool:
    """Réglages **déjà validés en base** : le pilotage les relit aussitôt. Faux si le moteur est
    injoignable ; il les relira à son retour."""
    _, joignable = await prevenir(
        ctx.pilote.signaler_projet(
            projet.id,
            "reglages_modifies",
            ReglagesModifies(projet.parallelisme_max, projet.heure_recapitulatif),
        )
    )
    return joignable


async def annoncer_aux_projets(
    bd: AsyncSession, ctx: Contexte, projet_id: uuid.UUID, nom_acces: str | None
) -> bool:
    """Annonce une limite qui vient de changer : au projet, et à ceux qui partagent la clé."""
    joignable = await annoncer_reglages(ctx, await projet_ou_404(bd, ctx, projet_id))
    acces = (
        await bd.scalar(
            select(Acces).where(
                Acces.organisation_id == ctx.organisation_id,
                Acces.projet_id == projet_id,
                Acces.nom == nom_acces,
                ACTIF,
            )
        )
        if nom_acces is not None
        else None
    )
    if acces is not None:
        for p in await projets_partageant(bd, ctx.organisation_id, acces):
            if p.projet.id != projet_id:
                await annoncer_reglages(ctx, p.projet)
    return joignable


def controler_saisie(plafonds: PlafondsProjet) -> None:
    """Refus explicite (422, message en français) d'une saisie incohérente (domaine)."""
    try:
        verifier_saisie(plafonds)
    except BudgetInvalide as erreur:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(erreur)) from None


def avec_acces(plafonds: PlafondsProjet, acces: AccesDomaine) -> PlafondsProjet:
    """Plafonds où `acces` remplace (même nom) ou complète les accès existants."""
    autres = tuple(a for a in plafonds.acces if a.nom != acces.nom)
    return PlafondsProjet(
        total_eur=plafonds.total_eur,
        mensuel_eur=plafonds.mensuel_eur,
        passe_eur=plafonds.passe_eur,
        seuils=plafonds.seuils,
        acces=(*autres, acces),
    )


@routeur.delete(
    "/projets/{projet_id}/niveau-inferieur",
    status_code=204,
    summary="Révoquer le niveau de modèle inférieur accepté pour tout le projet",
)
async def revoquer_niveau_inferieur(
    projet_id: uuid.UUID, bd: BdDep, ctx: CtxDep, admin: AdminDep
) -> None:
    """Les niveaux exigés (`spec` § 3.5) valent de nouveau dès la prochaine passe ; une passe
    en cours se termine. Le choix du modèle relit ce réglage en base à chaque lancement."""
    projet = await projet_ou_404(bd, ctx, projet_id)
    if projet.niveau_inferieur_accepte_le is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Aucun niveau inférieur n'est accepté pour ce projet."
        )
    projet.niveau_inferieur_accepte_le = None
    projet.niveau_inferieur_accepte_par = None
    await consigner(bd, ctx, admin, "niveau_inferieur.revoque", projet_id)
    await bd.commit()
    # Moteur injoignable : rien à dire, le réglage est relu en base à chaque lancement.
    await annoncer_reglages(ctx, projet)


@routeur.get("/projets/{projet_id}/reglages", summary="Réglages du projet")
async def lire_reglages(
    projet_id: uuid.UUID, bd: BdDep, ctx: CtxDep, _: ConnecteDep
) -> ReglagesLus:
    lus = ReglagesLus.model_validate(await projet_ou_404(bd, ctx, projet_id), from_attributes=True)
    du_serveur = registres_du_serveur(ctx.configuration.domaines_paquets_autorises)
    return lus.model_copy(update={"registres_du_serveur": du_serveur})


@routeur.put("/projets/{projet_id}/reglages", summary="Modifier les réglages du projet")
async def modifier_reglages(
    projet_id: uuid.UUID, corps: Reglages, bd: BdDep, ctx: CtxDep, admin: AdminDep
) -> ReglagesEnregistres:
    """Budgets et seuils relus par l'ordonnancement dès le tour suivant, provoqué aussitôt
    (signal `reglages_modifies`) ; parallélisme et heure du récapitulatif transmis au
    pilotage. Les recettes maximales s'appliquent au prochain démarrage du pilotage."""
    projet = await projet_ou_404(bd, ctx, projet_id)
    controler_saisie(await plafonds_du_projet(bd, ctx, projet, corps))
    avant = Reglages.model_validate(projet, from_attributes=True)
    if "registres_paquets" not in corps.model_fields_set:
        # Écran d'avant la mise à jour, encore ouvert : il ne connaît pas ce réglage.
        corps = corps.model_copy(update={"registres_paquets": projet.registres_paquets})
    for champ, valeur in corps.model_dump().items():
        setattr(projet, champ, valeur)
    await bd.flush()
    changes = {
        champ: {"avant": str(getattr(avant, champ)), "apres": str(valeur)}
        for champ, valeur in corps.model_dump().items()
        if getattr(avant, champ) != valeur
    }
    await consigner(bd, ctx, admin, "reglages.modifies", projet_id, changes)
    await bd.commit()
    joignable = await annoncer_reglages(ctx, projet)
    return ReglagesEnregistres(**corps.model_dump(), moteur_joignable=joignable)


def quotas_en_base(quotas: list[QuotaSaisi]) -> list[dict[str, Any]]:
    """Limites telles que rangées : les champs facultatifs non réglés sont omis."""
    toujours = {"unite", "limite", "fenetre", "nb"}
    return [
        {k: v for k, v in q.model_dump(mode="json").items() if k in toujours or k in utiles}
        for q in quotas
        for utiles in (q.model_dump(exclude_defaults=True).keys(),)
    ]


def controler_acces(
    plafonds: PlafondsProjet, acces: Acces, modeles_de_la_cle: Collection[str] = ()
) -> None:
    """Refuse (422) un accès incohérent, seul ou avec les autres plafonds du projet."""
    domaine = acces_du_domaine(acces)
    try:
        verifier_acces_saisi(
            replace(domaine, modeles=domaine.modeles | set(modeles_de_la_cle)), datetime.now(UTC)
        )
    except BudgetInvalide as erreur:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(erreur)) from None
    controler_saisie(avec_acces(plafonds, domaine))


async def reutiliser(
    bd: AsyncSession, ctx: Contexte, admin: Connecte, projet: Projet, choix: AccesReutilise
) -> Acces:
    """Le projet se sert d'une clé déjà enregistrée ; sa limite mensuelle lui est propre."""
    try:
        acces = await rattacher(bd, ctx, projet, choix.cle_id, choix.plafond_mensuel_eur)
    except IntegrityError:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Les accès de ce projet viennent de changer : réessayez."
        ) from None
    controler_acces(await plafonds_du_projet(bd, ctx, projet), acces)
    await consigner(
        bd,
        ctx,
        admin,
        "acces.reutilise",
        projet.id,
        {
            "acces": acces.nom,
            "cle": acces.cle.nom,
            "modeles": acces.modeles,
            "plafond_mensuel_eur": str(acces.plafond_mensuel_eur)
            if acces.plafond_mensuel_eur is not None
            else None,
        },
        cible=str(acces.id),
    )
    return acces


def projets_servis(projets: Sequence[ProjetDeLaCle], sauf: uuid.UUID | None) -> list[ProjetServiLu]:
    return [
        ProjetServiLu(id=p.projet.id, nom=p.projet.nom, archive=p.projet.archive_le is not None)
        for p in projets
        if p.projet.id != sauf
    ]


async def acces_lu(bd: AsyncSession, ctx: Contexte, acces: Acces) -> AccesLu:
    """Un accès tel que publié : sa clé est-elle rangée au coffre ? (jamais sa valeur)."""
    enregistree = (
        acces.secret_ref_id is not None
        and (
            await bd.scalar(
                select(func.count()).where(
                    SecretValeur.organisation_id == ctx.organisation_id,
                    SecretValeur.secret_ref_id == acces.secret_ref_id,
                )
            )
            or 0
        )
        > 0
    )
    f = await fournisseur_de(bd, ctx.organisation_id, acces.fournisseur)
    return AccesLu.model_validate(acces).model_copy(
        update={
            "cle_enregistree": enregistree,
            "fournisseur_nom": f.nom if f is not None else nom_source(acces.fournisseur, ""),
            "service": _service_lu(acces, f) if acces.type_acces == "cle_api" else None,
            "jeton_serveur": acces.cle.jeton_serveur,
            "revoquee": acces.retrait_le is not None,
            "autres_projets": projets_servis(
                await projets_partageant(bd, ctx.organisation_id, acces), acces.projet_id
            ),
        }
    )


def _service_lu(acces: Acces, f: FournisseurCle | None) -> ServiceLu:
    """Où en est cette clé dans la passerelle."""
    adresse = f.api_base if f is not None and f.libre else None
    if f is None:
        return ServiceLu(etat="INCONNU", message="Cadence ne connaît pas ce fournisseur.")
    if acces.service_revision is None:
        return ServiceLu(etat="SERVEUR", adresse=adresse)
    if acces.retrait_le is not None:
        return ServiceLu(etat="RETIRE", adresse=adresse)
    if acces.service_erreur is not None:
        return ServiceLu(etat="ERREUR", message=acces.service_erreur, adresse=adresse)
    fait = acces.service_faite == acces.service_revision
    return ServiceLu(etat="PRET" if fait else "EN_COURS", adresse=adresse)


@routeur.get("/projets/{projet_id}/acces", summary="Accès aux modèles et leurs plafonds")
async def lister_acces(
    projet_id: uuid.UUID, bd: BdDep, ctx: CtxDep, _: ConnecteDep
) -> list[AccesLu]:
    await projet_ou_404(bd, ctx, projet_id)
    lignes = await bd.scalars(
        select(Acces)
        .where(Acces.organisation_id == ctx.organisation_id, Acces.projet_id == projet_id, ACTIF)
        .order_by(Acces.nom)
    )
    trouves = list(lignes)
    lus = [await acces_lu(bd, ctx, a) for a in trouves]
    return await avec_etats(bd, ctx, projet_id, trouves, lus)


@routeur.patch(
    "/projets/{projet_id}/acces/{acces_id}", summary="Limites, seuil d'arrêt et modèles d'un accès"
)
async def modifier_acces(
    projet_id: uuid.UUID,
    acces_id: uuid.UUID,
    corps: AccesModification,
    bd: BdDep,
    ctx: CtxDep,
    admin: AdminDep,
) -> AccesEnregistre:
    projet = await projet_ou_404(bd, ctx, projet_id)
    acces = await bd.scalar(
        select(Acces)
        .where(
            Acces.organisation_id == ctx.organisation_id,
            Acces.projet_id == projet_id,
            Acces.id == acces_id,
            ACTIF,
        )
        # Deux ajouts de modèles simultanés ne s'effacent pas l'un l'autre.
        .with_for_update()
    )
    if acces is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Accès introuvable.")
    if not corps.model_fields_set:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Aucun réglage à changer.")
    if acces.type_acces != "cle_api" and corps.plafond_mensuel_eur is not None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Un abonnement se règle en quotas, pas en euros.",
        )
    plafonds = await plafonds_du_projet(bd, ctx, projet)
    if "plafond_mensuel_eur" in corps.model_fields_set:
        acces.plafond_mensuel_eur = corps.plafond_mensuel_eur
    if "arret_pct" in corps.model_fields_set:
        acces.arret_pct = corps.arret_pct
    if "quotas" in corps.model_fields_set:
        acces.quotas = quotas_en_base(corps.quotas)
    if corps.modeles_ajoutes or corps.modeles_retires or corps.modeles_assistant_seulement:
        await changer_modeles(
            bd,
            ctx,
            acces,
            corps.modeles_ajoutes,
            corps.modeles_retires,
            corps.modeles_assistant_seulement,
        )
        demander_reglage(acces)
    # Les limites sont celles de la clé : un modèle que seul un autre projet sert peut en avoir une.
    with bd.no_autoflush:
        ailleurs = await modeles_de(bd, acces.cle_id, sauf=acces.id)
    controler_acces(plafonds, acces, ailleurs)
    await bd.flush()
    await bd.refresh(acces)
    await consigner(
        bd,
        ctx,
        admin,
        "acces.modifie",
        projet_id,
        {"acces": acces.nom, **corps.model_dump(mode="json", exclude_unset=True)},
        cible=str(acces.id),
    )
    autres = (
        [
            p
            for p in await projets_partageant(bd, ctx.organisation_id, acces)
            if p.projet.id != projet_id
        ]
        if "quotas" in corps.model_fields_set
        else []
    )
    for p in autres:
        await consigner(
            bd,
            ctx,
            admin,
            "acces.limites_de_la_cle",
            p.projet.id,
            {"acces": p.acces.nom, "quotas": corps.model_dump(mode="json")["quotas"]},
            cible=str(p.acces.id),
        )
    await bd.commit()
    joignable = await annoncer_reglages(ctx, projet)
    for p in autres:
        await annoncer_reglages(ctx, p.projet)
    if acces.service_revision is not None:
        await prevenir(ctx.pilote.synchroniser_passerelle())
    lu = await acces_lu(bd, ctx, acces)
    return AccesEnregistre(**lu.model_dump(), moteur_joignable=joignable)


@routeur.get(
    "/projets/{projet_id}/secrets",
    summary="Références des secrets du projet (noms seulement, jamais de valeur)",
)
async def lister_secrets(
    projet_id: uuid.UUID, bd: BdDep, ctx: CtxDep, _: ConnecteDep
) -> list[SecretLu]:
    await projet_ou_404(bd, ctx, projet_id)
    siennes = (
        select(CleAcces.secret_ref_id)
        .join(Acces, Acces.cle_id == CleAcces.id)
        .where(Acces.projet_id == projet_id, ACTIF)
    )
    d_un_acces = select(CleAcces.secret_ref_id).where(CleAcces.secret_ref_id.is_not(None))
    lignes = await bd.scalars(
        select(SecretRef)
        .where(
            SecretRef.organisation_id == ctx.organisation_id,
            # Une clé se range avec le projet où elle a été saisie, mais sert où on l'a choisie.
            SecretRef.id.in_(siennes)
            | ((SecretRef.projet_id == projet_id) & SecretRef.id.not_in(d_un_acces)),
        )
        .order_by(SecretRef.nom)
    )
    return [SecretLu.model_validate(s) for s in lignes]


@routeur.get("/projets/{projet_id}/sessions", summary="Sessions du plan et leur état")
async def lister_sessions(
    projet_id: uuid.UUID, bd: BdDep, ctx: CtxDep, _: ConnecteDep, etat: str | None = None
) -> list[SessionLue]:
    projet = await projet_ou_404(bd, ctx, projet_id)
    requete = select(Session).where(
        Session.organisation_id == ctx.organisation_id, Session.projet_id == projet_id
    )
    if etat is not None:
        requete = requete.where(Session.etat == etat)
    attentes = await attentes_des_sessions(bd, ctx, projet)
    return [
        SessionLue.model_validate(s).model_copy(update={"attente": attentes.get(s.numero)})
        for s in await bd.scalars(requete.order_by(Session.numero))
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


@routeur.get(
    "/projets/{projet_id}/indicateurs",
    summary="Indicateurs : coût par session fusionnée, validation en première recette",
)
async def indicateurs(
    projet_id: uuid.UUID, bd: BdDep, ctx: CtxDep, _: ConnecteDep
) -> IndicateursLus:
    """Calculés par le domaine (`domaine.indicateurs`) sur les passes du projet (session 25)."""
    await projet_ou_404(bd, ctx, projet_id)
    lignes = await bd.execute(
        select(
            Session.numero, Passe.numero, Passe.type, Passe.modele, Passe.cout_eur, Verdict.valeur
        )
        .join(Session, Session.id == Passe.session_id)
        .outerjoin(Verdict, Verdict.passe_id == Passe.id)
        .where(Passe.organisation_id == ctx.organisation_id, Session.projet_id == projet_id)
    )
    etats = await bd.execute(
        select(Session.numero, Session.etat).where(
            Session.organisation_id == ctx.organisation_id, Session.projet_id == projet_id
        )
    )
    resultat = calculer(
        (PasseVue(*ligne) for ligne in lignes), {numero: etat for numero, etat in etats}
    )
    couts = [li.cout for li in await lire_lignes(bd, ctx.organisation_id, projet_id)]
    parts = par_famille(couts)
    sessions = parts.get(Famille.SESSIONS, Depense())
    fusionnees = resultat.sessions_fusionnees
    return IndicateursLus(
        sessions_fusionnees=resultat.sessions_fusionnees,
        cout_total_eur=resultat.cout_total_eur,
        cout_par_session_fusionnee_eur=resultat.cout_par_session_fusionnee_eur,
        passes_par_session=resultat.passes_par_session,
        par_modele=[
            TauxModeleLu(
                modele=t.modele,
                premieres_recettes=t.premieres_recettes,
                validees=t.validees,
                taux=t.taux,
            )
            for t in resultat.par_modele
        ],
        depense=depense_lue(depense(couts)),
        depense_par_session_fusionnee=depense_lue(sessions.divisee(fusionnees))
        if fusionnees
        else None,
        repartition=[
            PartDepense(famille=f.value, depense=depense_lue(d)) for f, d in parts.items()
        ],
    )
