"""Escalades : file à traiter, fiche et réponse du porteur (`spec` § 2.6, 2.7)."""

import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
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
from cadence.api.routes.projets import (
    annoncer_reglages,
    consigner_accepte,
    projet_ou_404,
)
from cadence.api.schemas import (
    CategorieEscalade,
    DecisionLue,
    EscaladeLue,
    EtatEscalade,
    ReponseEscaladeEntree,
)
from cadence.domaine.cloture import Choix, lettre_de, validation_commentee
from cadence.persistance.modeles import Decision, Escalade, Projet
from cadence.pilotage.escalade import ReponseRefusee
from cadence.pilotage.limites import LimiteEnBase
from cadence.pilotage.types import ReponseEscalade

routeur = APIRouter(tags=["escalades"])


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
    relevement = await relevement_demande(bd, ctx, connecte, escalade, corps)
    try:
        decision = await ctx.pilote.repondre_escalade(
            escalade.projet_id,
            escalade_id,
            ReponseEscalade(
                choix=corps.choix,
                commentaire=corps.commentaire,
                auteur=connecte.acteur,
                relevement=relevement,
            ),
        )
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
            await annoncer_reglages(ctx, await projet_ou_404(bd, ctx, projet_id))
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
