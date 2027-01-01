"""Escalades : file à traiter, fiche et réponse du porteur (`spec` § 2.6, 2.7)."""

import uuid
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import SQLAlchemyError

from cadence.api.contexte import BdDep, ConnecteDep, CtxDep, auditer_seul
from cadence.api.journal import masquer_modele
from cadence.api.limites import (
    limite_lue,
    limites_des_escalades,
    relevement_demande,
    suite_du_relevement,
)
from cadence.api.notifications import decrire_escalades
from cadence.api.pilote import (
    MESSAGE_ENREGISTREE,
    MESSAGE_ENVOI_INCERTAIN,
    PilotageInjoignable,
)
from cadence.api.routes.projets import (
    annoncer_aux_projets,
    consigner_accepte,
)
from cadence.api.schemas import (
    CategorieEscalade,
    DecisionLue,
    EscaladeLue,
    EtatEscalade,
    ReponseEscaladeEntree,
)
from cadence.domaine.cloture import Choix, lettre_de, validation_commentee
from cadence.domaine.escalades import EtatEscalade as Etat
from cadence.domaine.escalades import Reponse, ReponseInvalide, valider_reponse
from cadence.notifications.masquage import masquer
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import Decision, Escalade, Projet
from cadence.pilotage.escalade import ReponseRefusee
from cadence.pilotage.limites import LimiteEnBase
from cadence.pilotage.mises_a_jour import SansConfirmation
from cadence.pilotage.types import ReponseEscalade

routeur = APIRouter(tags=["escalades"])

MESSAGE_REPONSE_EN_COURS = (
    "Une autre réponse à cette question est en cours d'enregistrement : celle-ci n'est pas prise "
    "en compte. L'écran montrera dans un instant celle qui s'applique."
)
MESSAGE_DEJA_ENREGISTREE = (
    "Une réponse est déjà enregistrée : elle s'appliquera au retour de l'exécuteur de Cadence "
    "(worker). Celle-ci n'est pas prise en compte."
)


@routeur.get("/escalades", summary="File des escalades")
async def lister(
    bd: BdDep,
    ctx: CtxDep,
    _: ConnecteDep,
    etat: EtatEscalade | None = None,
    projet_id: uuid.UUID | None = None,
    categorie: CategorieEscalade | None = None,
) -> list[EscaladeLue]:
    requete = select(Escalade).where(Escalade.organisation_id == ctx.organisation_id)
    if etat is not None:
        requete = requete.where(Escalade.etat == etat)
    if projet_id is not None:
        requete = requete.where(Escalade.projet_id == projet_id)
    else:  # celles d'un projet archivé n'attendent personne (RP-2)
        actifs = select(Projet.id).where(Projet.archive_le.is_(None))
        requete = requete.where(Escalade.projet_id.in_(actifs))
    if categorie is not None:
        requete = requete.where(Escalade.categorie == categorie)
    lignes = list(await bd.scalars(requete.order_by(Escalade.cree_le.desc(), Escalade.id)))
    fichiers = await _fichiers_decision(bd, ctx, [e.id for e in lignes])
    limites = await limites_des_escalades(bd, ctx, lignes)
    lues = [_lue(e, fichiers.get(e.id), limites.get(e.id)) for e in lignes]
    await decrire_escalades(bd, ctx, lues)
    return [masquer_modele(e, ctx.valeurs_secretes) for e in lues]


async def _fichiers_decision(
    bd: BdDep, ctx: CtxDep, escalades: list[uuid.UUID]
) -> dict[uuid.UUID, str]:
    """Fichier de décision de chaque escalade répondue (historique des décisions)."""
    if not escalades:
        return {}
    lignes = await bd.execute(
        select(Decision.escalade_id, Decision.fichier_adr).where(
            Decision.organisation_id == ctx.organisation_id, Decision.escalade_id.in_(escalades)
        )
    )
    return {escalade: fichier for escalade, fichier in lignes.tuples()}


def _lue(escalade: Escalade, fichier: str | None, limite: LimiteEnBase | None) -> EscaladeLue:
    lue = EscaladeLue.model_validate(escalade)
    lue.decision_fichier = fichier
    lue.limite = limite_lue(limite) if limite is not None else None
    if escalade.etat != Etat.OUVERTE.value:
        lue.reponse_en_attente = None
    return lue


async def _escalade(bd: BdDep, ctx: CtxDep, escalade_id: uuid.UUID) -> Escalade:
    escalade = await bd.scalar(
        select(Escalade).where(
            Escalade.organisation_id == ctx.organisation_id, Escalade.id == escalade_id
        )
    )
    if escalade is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Escalade introuvable.")
    return escalade


@routeur.get("/escalades/{escalade_id}", summary="Fiche d'une escalade")
async def obtenir(escalade_id: uuid.UUID, bd: BdDep, ctx: CtxDep, _: ConnecteDep) -> EscaladeLue:
    escalade = await _escalade(bd, ctx, escalade_id)
    fichiers = await _fichiers_decision(bd, ctx, [escalade.id])
    limites = await limites_des_escalades(bd, ctx, [escalade])
    lue = _lue(escalade, fichiers.get(escalade.id), limites.get(escalade.id))
    await decrire_escalades(bd, ctx, [lue])
    return masquer_modele(lue, ctx.valeurs_secretes)


def _suite(options: list[Any], corps: ReponseEscaladeEntree) -> str | None:
    """Un commentaire joint à « Valider la livraison » suspend la validation : le dire là où
    le porteur répond (réserve R1 de la recette S-29)."""
    commentaire = (corps.commentaire or "").strip()
    if not commentaire or lettre_de([str(o) for o in options], Choix.VALIDER) != corps.choix:
        return None
    return validation_commentee(commentaire)


async def _reserver(bd: BdDep, escalade: Escalade) -> None:
    """Une réponse à la fois. Deux envois simultanés, worker arrêté, seraient tous deux gardés par
    Temporal, qui appliquerait l'un quand l'écran montre l'autre (recette du lot 3, D6). Le
    verrou tombe avec la transaction : soit rien n'est parti, soit la base dit ce qui attend."""
    cle = int.from_bytes(escalade.id.bytes[8:], "big", signed=True)
    if not await bd.scalar(select(func.pg_try_advisory_xact_lock(cle))):
        raise HTTPException(status.HTTP_409_CONFLICT, MESSAGE_REPONSE_EN_COURS)
    await bd.refresh(escalade)


async def _garder(
    bd: BdDep, ctx: CtxDep, connecte: ConnecteDep, escalade: Escalade, reponse: ReponseEscalade
) -> None:
    """Worker arrêté (RL-16, ADR 0029) : la réponse part en signal, que Temporal garde sur disque,
    puis la base retient qu'elle attend, pour que l'écran le montre. Dans cet ordre : rien n'est
    donné pour enregistré sans l'être."""
    try:
        valider_reponse(
            Etat(escalade.etat),
            [str(o) for o in escalade.options],
            Reponse(reponse.choix, reponse.commentaire),
        )
    except ReponseInvalide as refus:
        raise ReponseRefusee(str(refus)) from None
    identifiant = str(uuid7())
    try:
        recue = await ctx.pilote.transmettre_reponse(
            escalade.projet_id, escalade.id, replace(reponse, transmission_id=identifiant)
        )
    except PilotageInjoignable:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, MESSAGE_ENVOI_INCERTAIN) from None
    if not recue:
        raise ReponseRefusee(
            "Cette escalade n'attend plus de réponse : déjà répondue, annulée ou inconnue."
        )
    commentaire = reponse.commentaire
    garde = {
        "id": identifiant,
        "choix": reponse.choix,
        "commentaire": masquer(commentaire, ctx.valeurs_secretes) if commentaire else None,
        "auteur": reponse.auteur,
        "le": datetime.now(UTC).isoformat(),
        "ecartee": None,
    }
    projet_id, session_id, escalade_id = escalade.projet_id, escalade.session_id, escalade.id
    deja = Escalade.reponse_en_attente["id"].astext
    try:
        await bd.execute(  # sans effet si le worker, revenu à l'instant, l'a déjà traitée
            update(Escalade)
            .where(
                Escalade.id == escalade_id,
                Escalade.organisation_id == ctx.organisation_id,
                Escalade.etat == Etat.OUVERTE.value,
                or_(deja.is_(None), deja != identifiant),
            )
            .values(reponse_en_attente=garde)
            .execution_options(synchronize_session=False)
        )
    except (SQLAlchemyError, OSError):
        await bd.rollback()  # Temporal la garde : elle s'appliquera ; seul l'avis manquera
    await consigner_accepte(
        bd,
        ctx,
        connecte,
        "escalade.reponse_en_attente",
        projet_id,
        {"escalade": str(escalade_id), "choix": reponse.choix},
        cible=str(escalade_id),
        session_id=session_id,
    )


@routeur.post("/escalades/{escalade_id}/reponse", summary="Répondre à une escalade")
async def repondre(
    escalade_id: uuid.UUID,
    corps: ReponseEscaladeEntree,
    bd: BdDep,
    ctx: CtxDep,
    connecte: ConnecteDep,
) -> DecisionLue:
    """Transmet la réponse à l'`EscaladeWorkflow`, qui la consigne (fichier de décision,
    RG-11) avant de débloquer ce qui attendait. Un relecteur délégué ne répond qu'aux
    catégories qui lui sont confiées."""
    escalade = await _escalade(bd, ctx, escalade_id)
    if not connecte.est_admin and escalade.categorie not in connecte.categories:
        await auditer_seul(
            ctx,
            connecte.login,
            "escalade.reponse",
            resultat="REFUSEE",
            projet_id=escalade.projet_id,
            cible=str(escalade_id),
            donnees={"motif": "catégorie non déléguée"},
        )
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Cette catégorie d'escalade ne vous est pas confiée."
        )
    if corps.choix is None and not (corps.commentaire or "").strip():
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Choisissez une option ou écrivez une réponse."
        )
    await _reserver(bd, escalade)
    en_attente = escalade.reponse_en_attente
    if escalade.etat == Etat.OUVERTE.value and en_attente and not en_attente.get("ecartee"):
        raise HTTPException(status.HTTP_409_CONFLICT, MESSAGE_DEJA_ENREGISTREE)
    relevement = await relevement_demande(bd, ctx, connecte, escalade, corps)
    reponse = ReponseEscalade(
        choix=corps.choix,
        # Gardée par Temporal et écrite dans le dépôt : jamais avec une valeur secrète connue.
        commentaire=corps.commentaire and masquer(corps.commentaire, ctx.valeurs_secretes),
        auteur=connecte.acteur,
        relevement=relevement,
    )
    try:
        try:
            decision = await ctx.pilote.repondre_escalade(escalade.projet_id, escalade_id, reponse)
        except SansConfirmation as attente:
            if attente.acceptee:
                raise
            await _garder(bd, ctx, connecte, escalade, reponse)
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, MESSAGE_ENREGISTREE) from None
    except ReponseRefusee as refus:
        await auditer_seul(
            ctx,
            connecte.login,
            "escalade.reponse",
            resultat="REFUSEE",
            projet_id=escalade.projet_id,
            cible=str(escalade_id),
            donnees={"motif": str(refus)},
        )
        raise HTTPException(status.HTTP_409_CONFLICT, str(refus)) from None
    # Lus avant : une base coupée après l'accord de Temporal n'en fait pas une erreur (RL-12).
    suite = _suite(escalade.options, corps)
    projet_id, session_id = escalade.projet_id, escalade.session_id
    await consigner_accepte(
        bd,
        ctx,
        connecte,
        "escalade.reponse",
        projet_id,
        {"escalade": str(escalade_id), "decision": decision.fichier, "choix": corps.choix},
        cible=str(escalade_id),
        session_id=session_id,
    )
    if relevement is not None:
        try:
            await annoncer_aux_projets(bd, ctx, projet_id, relevement.acces)
            suite = await suite_du_relevement(bd, ctx, projet_id, relevement)
        except (SQLAlchemyError, OSError):
            suite = (
                "Votre réponse est enregistrée, mais la base ne répond plus : vérifiez la limite "
                "dans Réglages dans quelques minutes."
            )
    return DecisionLue(
        escalade_id=decision.escalade_id,
        fichier=decision.fichier,
        commit=decision.commit,
        auteur=decision.auteur,
        suite=suite,
    )
