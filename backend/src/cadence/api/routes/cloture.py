"""Livraison d'un projet : tag, guide de test, retours et validation (session 29, ADR 0022).

L'API enregistre ce que le porteur prépare (résultats d'essai, retours) et transmet ses
décisions à la question ouverte par `ClotureWorkflow` ; elle n'applique rien elle-même.
"""

import uuid

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from cadence.api.contexte import AdminDep, BdDep, ConnecteDep, Contexte, CtxDep
from cadence.api.journal import masquer_modele
from cadence.api.passes import passes_lues
from cadence.api.routes.escalades import repondre
from cadence.api.routes.projets import consigner, consigner_accepte, projet_ou_404
from cadence.api.schemas import (
    ClotureDemarree,
    ClotureLue,
    DecisionCloture,
    DecisionLue,
    EssaiEntree,
    LivraisonLue,
    LivraisonResumee,
    PasseLue,
    ReponseEscaladeEntree,
    RetourEntree,
    RetourLu,
)
from cadence.domaine.cloture import (
    ETATS_OUVERTS,
    MOTIF_AUCUN_RETOUR,
    VALIDATION_SUSPENDUE,
    Choix,
    EtatCloture,
    essai_propose,
    lettre_de,
    motif_non_ouvrable,
    refus_de_validation,
)
from cadence.domaine.etats.modele import Etat, TypePasse
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import Cloture, Escalade, Passe, Projet, Retour, Session
from cadence.pilotage.activites_cloture import retour_du_domaine
from cadence.pilotage.rendu_livraison import avec_depenses
from cadence.pilotage.types import CATALOGUE_ORGANISATION, DemandeLivraison, EntreeCloture
from cadence.pilotage.types import Reglages as ReglagesPilotage

routeur = APIRouter(tags=["livraison"])

MOTIF_DEJA_CLOTURE = (
    "Le projet est clôturé. Pour le faire évoluer, modifiez sa spécification : un nouveau plan "
    "vous sera proposé, puis une nouvelle livraison."
)
MOTIF_EN_PREPARATION = "Une livraison est déjà en préparation."
ETATS_EN_ATTENTE = (EtatCloture.TAG_A_CHOISIR.value, EtatCloture.EN_ESSAI.value)
"""Livraison qui attend le porteur : essais et retours modifiables."""


async def _clotures(bd: AsyncSession, ctx: Contexte, projet_id: uuid.UUID) -> list[Cloture]:
    """Livraisons du projet, la plus récente d'abord."""
    return list(
        await bd.scalars(
            select(Cloture)
            .where(Cloture.organisation_id == ctx.organisation_id, Cloture.projet_id == projet_id)
            .order_by(Cloture.numero.desc())
        )
    )


async def _motif(
    bd: AsyncSession, ctx: Contexte, projet: Projet, derniere: Cloture | None
) -> str | None:
    """Pourquoi la livraison ne peut pas être préparée maintenant ; `None` si elle le peut."""
    if projet.etat == "CLOTURE":
        return MOTIF_DEJA_CLOTURE
    if derniere is not None and derniere.etat in ETATS_OUVERTS:
        return MOTIF_EN_PREPARATION
    etats = await bd.scalars(
        select(Session.etat).where(
            Session.organisation_id == ctx.organisation_id, Session.projet_id == projet.id
        )
    )
    return motif_non_ouvrable([Etat(e) for e in etats])


async def _retours(bd: AsyncSession, cloture: Cloture) -> list[Retour]:
    return list(
        await bd.scalars(
            select(Retour)
            .where(
                Retour.organisation_id == cloture.organisation_id, Retour.cloture_id == cloture.id
            )
            .order_by(Retour.cree_le, Retour.id)
        )
    )


@routeur.get("/projets/{projet_id}/cloture", summary="Livraison du projet")
async def lire(projet_id: uuid.UUID, bd: BdDep, ctx: CtxDep, _: ConnecteDep) -> ClotureLue:
    projet = await projet_ou_404(bd, ctx, projet_id)
    clotures = await _clotures(bd, ctx, projet_id)
    courante = clotures[0] if clotures else None
    motif = await _motif(bd, ctx, projet, courante)
    livraison, passes = None, []
    if courante is not None:
        # Tant que l'escalade n'est pas écrite, aucune réponse n'est possible (RQ-5).
        question = (
            await bd.get(Escalade, courante.escalade_id)
            if courante.escalade_id is not None
            else None
        )
        livraison = LivraisonLue(
            **LivraisonResumee.model_validate(courante).model_dump(),
            tag_propose=courante.tag_propose,
            tag_pose_le=courante.tag_pose_le,
            tag_pose_par=courante.tag_pose_par,
            message=courante.message,
            escalade_id=question.id if question is not None else None,
            essai_propose=essai_propose(
                [str(o) for o in question.options] if question is not None else []
            ),
            valide_par=courante.valide_par,
            rapport=avec_depenses(courante.rapport)  # type: ignore[arg-type]  # validé par Pydantic
            if courante.rapport is not None
            else None,
            guide=courante.guide,
            essais=courante.essais,
            retours=[RetourLu.model_validate(r) for r in await _retours(bd, courante)],
        )
        passes = await passes_lues(
            bd,
            ctx.organisation_id,
            list(
                await bd.scalars(
                    select(Passe)
                    .where(
                        Passe.organisation_id == ctx.organisation_id,
                        Passe.plan_id == courante.plan_id,
                        Passe.type == TypePasse.RECETTE_FINALE.value,
                        Passe.cree_le >= courante.cree_le,
                    )
                    .order_by(Passe.numero)
                )
            ),
            PasseLue,
        )
    return masquer_modele(
        ClotureLue(
            ouvrable=motif is None,
            motif=motif,
            courante=livraison,
            precedentes=[LivraisonResumee.model_validate(c) for c in clotures[1:]],
            passes=passes,
        ),
        ctx.valeurs_secretes,
    )


@routeur.post(
    "/projets/{projet_id}/cloture", status_code=202, summary="Préparer la livraison du projet"
)
async def preparer(
    projet_id: uuid.UUID, bd: BdDep, ctx: CtxDep, admin: AdminDep
) -> ClotureDemarree:
    """Pour un projet dont le plan est exécuté : vérification finale, rapport et guide de test.
    Cadence le fait d'elle-même à la fin d'un plan ; cette route sert aux projets terminés
    avant cette version."""
    projet = await projet_ou_404(bd, ctx, projet_id)
    clotures = await _clotures(bd, ctx, projet_id)
    motif = await _motif(bd, ctx, projet, clotures[0] if clotures else None)
    if motif is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, motif)
    demande_id = uuid7()
    demarree = await ctx.pilote.demarrer_cloture(
        EntreeCloture(
            projet.id,
            ctx.organisation_id,
            projet.depot,
            CATALOGUE_ORGANISATION,
            ReglagesPilotage(heure_recapitulatif=projet.heure_recapitulatif),
            DemandeLivraison(demande_id, admin.acteur),
        )
    )
    # Une livraison déjà ouverte n'a pas lu cette demande : elle garde sa propre ligne.
    await consigner_accepte(
        bd, ctx, admin, "livraison.preparee", projet_id, evenement_id=demande_id
    )
    return ClotureDemarree(demarree=demarree)


async def _en_attente(bd: AsyncSession, ctx: Contexte, projet_id: uuid.UUID) -> Cloture:
    """Livraison ouverte aux essais et aux retours, verrouillée le temps de l'écriture."""
    await projet_ou_404(bd, ctx, projet_id)
    cloture = await bd.scalar(
        select(Cloture)
        .where(
            Cloture.organisation_id == ctx.organisation_id,
            Cloture.projet_id == projet_id,
            Cloture.etat.in_(ETATS_EN_ATTENTE),
        )
        .with_for_update()
    )
    if cloture is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Aucune livraison n'attend vos essais ni vos retours."
        )
    return cloture


@routeur.put(
    "/projets/{projet_id}/cloture/essais/{point}",
    status_code=204,
    summary="Résultat d'un point du guide de test",
)
async def noter_essai(
    projet_id: uuid.UUID, point: str, corps: EssaiEntree, bd: BdDep, ctx: CtxDep, admin: AdminDep
) -> None:
    cloture = await _en_attente(bd, ctx, projet_id)
    if point not in {p["code"] for p in cloture.guide}:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Point du guide de test introuvable.")
    brouillons = [r for r in await _retours(bd, cloture) if r.envoye_le is None]
    avant, cloture.essais = cloture.essais, {**cloture.essais, point: corps.resultat}
    _relire_message(cloture, avant, brouillons, brouillons)
    await consigner(
        bd,
        ctx,
        admin,
        "livraison.essai",
        projet_id,
        {"livraison": cloture.numero, "point": point, "resultat": corps.resultat},
    )


def _relire_message(
    cloture: Cloture, essais_avant: dict[str, str], avant: list[Retour], apres: list[Retour]
) -> None:
    """Un refus de valider dont la cause a disparu ne reste pas affiché (réserve R1, S-29).
    Tout autre message (tag refusé, plan non retenu…) est gardé."""
    message = cloture.message or ""
    refus = refus_de_validation(essais_avant, [retour_du_domaine(r) for r in avant])
    if message.startswith(VALIDATION_SUSPENDUE) or (refus is not None and message == refus):
        cloture.message = refus_de_validation(cloture.essais, [retour_du_domaine(r) for r in apres])


def _controler_point(cloture: Cloture, corps: RetourEntree) -> None:
    if corps.point is not None and corps.point not in {p["code"] for p in cloture.guide}:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Point du guide de test introuvable."
        )


@routeur.post(
    "/projets/{projet_id}/cloture/retours",
    status_code=201,
    summary="Ajouter un défaut ou une amélioration",
)
async def ajouter_retour(
    projet_id: uuid.UUID, corps: RetourEntree, bd: BdDep, ctx: CtxDep, admin: AdminDep
) -> RetourLu:
    """Brouillon : rien n'est transmis avant l'envoi des retours."""
    cloture = await _en_attente(bd, ctx, projet_id)
    _controler_point(cloture, corps)
    retour = Retour(
        organisation_id=ctx.organisation_id,
        projet_id=projet_id,
        cloture_id=cloture.id,
        origine="PORTEUR",
        auteur=admin.login,
        **corps.model_dump(),
    )
    bd.add(retour)
    await bd.flush()
    await consigner(
        bd,
        ctx,
        admin,
        "livraison.retour_ajoute",
        projet_id,
        {"livraison": cloture.numero, "nature": corps.nature, "titre": corps.titre},
    )
    return RetourLu.model_validate(retour)


async def _brouillon(bd: AsyncSession, cloture: Cloture, retour_id: uuid.UUID) -> Retour:
    retour = await bd.scalar(
        select(Retour).where(
            Retour.organisation_id == cloture.organisation_id,
            Retour.cloture_id == cloture.id,
            Retour.id == retour_id,
            Retour.envoye_le.is_(None),
        )
    )
    if retour is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Retour introuvable ou déjà envoyé.")
    return retour


@routeur.put("/projets/{projet_id}/cloture/retours/{retour_id}", summary="Modifier un retour")
async def modifier_retour(
    projet_id: uuid.UUID,
    retour_id: uuid.UUID,
    corps: RetourEntree,
    bd: BdDep,
    ctx: CtxDep,
    admin: AdminDep,
) -> RetourLu:
    cloture = await _en_attente(bd, ctx, projet_id)
    _controler_point(cloture, corps)
    retour = await _brouillon(bd, cloture, retour_id)
    for champ, valeur in corps.model_dump().items():
        setattr(retour, champ, valeur)
    await bd.flush()
    await consigner(bd, ctx, admin, "livraison.retour_modifie", projet_id, {"titre": corps.titre})
    return RetourLu.model_validate(retour)


@routeur.delete(
    "/projets/{projet_id}/cloture/retours/{retour_id}",
    status_code=204,
    summary="Supprimer un retour",
)
async def supprimer_retour(
    projet_id: uuid.UUID, retour_id: uuid.UUID, bd: BdDep, ctx: CtxDep, admin: AdminDep
) -> None:
    cloture = await _en_attente(bd, ctx, projet_id)
    retour = await _brouillon(bd, cloture, retour_id)
    await consigner(bd, ctx, admin, "livraison.retour_supprime", projet_id, {"titre": retour.titre})
    avant = [r for r in await _retours(bd, cloture) if r.envoye_le is None]
    await bd.delete(retour)
    _relire_message(cloture, cloture.essais, avant, [r for r in avant if r.id != retour_id])


@routeur.post(
    "/projets/{projet_id}/cloture/decision", summary="Décider : tag, retours ou validation"
)
async def decider(
    projet_id: uuid.UUID, corps: DecisionCloture, bd: BdDep, ctx: CtxDep, connecte: ConnecteDep
) -> DecisionLue:
    """Répond à la question ouverte de la livraison, comme le ferait l'écran Escalades (mêmes
    droits, même décision consignée). Ce qui serait refusé l'est tout de suite, avec la raison ;
    `ClotureWorkflow` recontrôle au moment d'agir."""
    await projet_ou_404(bd, ctx, projet_id)
    clotures = await _clotures(bd, ctx, projet_id)
    cloture = clotures[0] if clotures else None
    escalade = (
        await bd.get(Escalade, cloture.escalade_id)
        if cloture is not None and cloture.escalade_id is not None
        else None
    )
    if cloture is None or escalade is None or escalade.etat != "OUVERTE":
        raise HTTPException(
            status.HTTP_409_CONFLICT, "La livraison n'attend pas de décision pour le moment."
        )
    choix, commentaire = Choix(corps.choix), None
    refus: str | None = None
    if choix is Choix.TAG:
        nom = (corps.tag or cloture.tag_propose or "").strip()
        refus = await ctx.pilote.verifier_tag(projet_id, nom)
        if nom != cloture.tag_propose:
            choix, commentaire = Choix.AUTRE_TAG, nom
    elif choix in (Choix.VALIDER, Choix.RETOURS):
        brouillons = [r for r in await _retours(bd, cloture) if r.envoye_le is None]
        if choix is Choix.VALIDER:
            refus = refus_de_validation(cloture.essais, [retour_du_domaine(r) for r in brouillons])
        elif not brouillons:
            refus = MOTIF_AUCUN_RETOUR
    lettre = lettre_de([str(o) for o in escalade.options], choix)
    if refus is None and lettre is None:
        refus = "Ce choix n'est pas proposé à cette étape de la livraison."
    if refus is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, refus)
    reponse = ReponseEscaladeEntree.model_validate({"choix": lettre, "commentaire": commentaire})
    return await repondre(escalade.id, reponse, bd, ctx, connecte)
