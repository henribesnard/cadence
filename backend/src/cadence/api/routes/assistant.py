"""Dialogue avec Cadence : poser une question, confirmer une action (session 33, ADR 0027).

Poser une question ne change jamais le projet. Seule la confirmation agit : elle ne reçoit que
l'identifiant d'une action déjà préparée, jamais son contenu.
"""

import uuid
from collections.abc import AsyncIterator

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from cadence.api.assistant import conversation, reponses
from cadence.api.assistant.acces import (
    changer_modele,
    changer_plafond,
    choisir,
    depense_du_mois,
    lire_reglage,
    lire_situation,
    lister_choix,
    modeles_possibles,
    reserver,
    texte_libre,
)
from cadence.api.assistant.actions import SCHEMA, ActionPreparee, ActionRefusee, executer, preparer
from cadence.api.assistant.dialogue import PLACES, TROP_DE_QUESTIONS, Dialogue
from cadence.api.contexte import AdminDep, BdDep, Connecte, ConnecteDep, Contexte, CtxDep
from cadence.api.routes.projets import consigner, projet_ou_404
from cadence.api.schemas import (
    ActionLue,
    CarteAction,
    ConversationLue,
    FragmentReponse,
    ModeleAssistant,
    PlafondAssistant,
    QuestionPosee,
    ReponseAssistant,
    TexteLibre,
)
from cadence.domaine.assistant import (
    CONSERVATION,
    DecisionReservee,
    action_possible,
    decision_reservee,
    demande_aide,
    question_frequente,
    ressemble_a_une_cle,
)
from cadence.notifications.masquage import masquer
from cadence.persistance.modeles import EchangeAssistant, Escalade, Projet

routeur = APIRouter(tags=["assistant"])


class FluxNdjson(StreamingResponse):
    """Une ligne JSON (`FragmentReponse`) par fragment."""

    media_type = "application/x-ndjson"


QUESTION_MASQUEE = "[message non gardé : il semblait contenir une clé]"


@routeur.get("/projets/{projet_id}/assistant", summary="Conversation et disponibilité")
async def lire_conversation(
    projet_id: uuid.UUID, bd: BdDep, ctx: CtxDep, connecte: ConnecteDep
) -> ConversationLue:
    projet = await projet_ou_404(bd, ctx, projet_id)
    reglage, depense = await lire_reglage(ctx), await depense_du_mois(bd, ctx.organisation_id)
    situation = await lire_situation(bd, ctx, projet)
    choix = lister_choix(ctx, situation, reglage.modele)
    return ConversationLue(
        echanges=await conversation.lire(bd, ctx, connecte, projet),
        texte_libre=await texte_libre(bd, ctx, projet, reglage, depense, situation),
        modele_choisi=reglage.modele,
        modeles_possibles=await modeles_possibles(bd, ctx, projet),
        choix=choix.modeles,
        automatique=choix.automatique,
        plafond_eur=reglage.plafond,
        depense_eur=depense,
        conservation_jours=CONSERVATION.days,
    )


@routeur.delete(
    "/projets/{projet_id}/assistant", status_code=204, summary="Effacer la conversation"
)
async def effacer_conversation(
    projet_id: uuid.UUID, bd: BdDep, ctx: CtxDep, connecte: ConnecteDep
) -> None:
    """Efface ses propres échanges sur ce projet. Les actions confirmées restent au Journal."""
    await projet_ou_404(bd, ctx, projet_id)
    await conversation.effacer(ctx, connecte, projet_id)


@routeur.put("/projets/{projet_id}/assistant/plafond", summary="Plafond mensuel de l'assistant")
async def modifier_plafond(
    projet_id: uuid.UUID, corps: PlafondAssistant, bd: BdDep, ctx: CtxDep, admin: AdminDep
) -> PlafondAssistant:
    """Commun à tous les projets de l'organisation ; 0 € désactive le texte libre."""
    await projet_ou_404(bd, ctx, projet_id)
    avant = await changer_plafond(ctx, corps.plafond_eur)
    if avant != corps.plafond_eur:
        await consigner(
            bd,
            ctx,
            admin,
            "assistant.plafond",
            projet_id,
            {"avant": f"{avant:f}", "apres": f"{corps.plafond_eur:f}"},
        )
    return corps


@routeur.put("/projets/{projet_id}/assistant/modele", summary="Modèle de l'assistant")
async def modifier_modele(
    projet_id: uuid.UUID, corps: ModeleAssistant, bd: BdDep, ctx: CtxDep, admin: AdminDep
) -> ModeleAssistant:
    """Commun à tous les projets de l'organisation. Un modèle exclu pour les agents ne répond ici
    que si le porteur le choisit ; nul : le moins cher de ceux qui ne sont pas exclus."""
    projet = await projet_ou_404(bd, ctx, projet_id)
    if corps.modele is not None and corps.modele not in await modeles_possibles(bd, ctx, projet):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Aucune clé d'API de ce projet ne propose ce modèle à l'assistant.",
        )
    avant = await changer_modele(ctx, corps.modele)
    if avant != corps.modele:
        await consigner(
            bd,
            ctx,
            admin,
            "assistant.modele",
            projet_id,
            {"avant": avant, "apres": corps.modele},
        )
    return corps


async def _escalade_a_l_ecran(
    bd: AsyncSession, ctx: Contexte, projet: Projet, escalade_id: uuid.UUID | None
) -> Escalade | None:
    if escalade_id is None:
        return None
    escalade: Escalade | None = await bd.scalar(
        select(Escalade).where(
            Escalade.organisation_id == ctx.organisation_id,
            Escalade.projet_id == projet.id,
            Escalade.id == escalade_id,
        )
    )
    if escalade is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Escalade introuvable.")
    return escalade


async def _reponse_directe(
    bd: AsyncSession,
    ctx: Contexte,
    connecte: Connecte,
    projet: Projet,
    corps: QuestionPosee,
    escalade: Escalade | None,
) -> tuple[ReponseAssistant, ActionPreparee | None] | None:
    """Ce que le code répond seul, sans modèle et même quand tous les accès sont arrêtés."""
    if corps.action is not None:
        try:
            preparee = await preparer(bd, ctx, connecte, projet, corps.action)
        except ActionRefusee as refus:
            return reponses.refus_d_action(str(refus)), None
        return reponses.annonce(), preparee
    if (frequente := corps.frequente or question_frequente(corps.texte)) is not None:
        return await reponses.repondre(bd, ctx, projet, frequente), None
    if (decision := decision_reservee(corps.texte)) is not None:
        return reponses.refuser(decision), None
    if ressemble_a_une_cle(corps.texte):
        return reponses.cle_ecartee(), None
    if demande_aide(corps.texte) and escalade is None:
        ouvertes = await reponses.escalades_ouvertes(bd, projet)
        if len(ouvertes) != 1:
            return ReponseAssistant(
                provenance="CALCUL",
                titre="De quelle question parlez-vous ?"
                if ouvertes
                else "Aucune question n'attend votre réponse.",
                texte="Ouvrez-la, puis redemandez-moi." if ouvertes else None,
                bouton=reponses.ECRANS_RESERVES[DecisionReservee.REPONSE] if ouvertes else None,
                sources=[reponses.ESCALADES],
                lu_le=reponses.maintenant(),
            ), None
    return None


@routeur.post(
    "/projets/{projet_id}/assistant/messages",
    summary="Poser une question (réponse au fil de l'eau, une ligne JSON par fragment)",
    response_class=FluxNdjson,
    responses={
        200: {
            "model": FragmentReponse,
            "description": "Suite de fragments, un par ligne ; le dernier porte l'échange complet.",
        }
    },
)
async def poser_question(
    projet_id: uuid.UUID, corps: QuestionPosee, bd: BdDep, ctx: CtxDep, connecte: ConnecteDep
) -> FluxNdjson:
    projet = await projet_ou_404(bd, ctx, projet_id)
    escalade = await _escalade_a_l_ecran(bd, ctx, projet, corps.escalade_id)
    directe = await _reponse_directe(bd, ctx, connecte, projet, corps, escalade)
    secrete = ressemble_a_une_cle(corps.texte)
    question = QUESTION_MASQUEE if secrete else masquer(corps.texte.strip(), ctx.valeurs_secretes)
    echange = conversation.nouvel_echange(ctx, connecte, projet, question)
    if directe is None:
        aide = demande_aide(corps.texte)
        if aide and escalade is None:
            escalade = (await reponses.escalades_ouvertes(bd, projet))[0]
        if PLACES.locked():
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, TROP_DE_QUESTIONS)
        await PLACES.acquire()  # libre : n'attend jamais
        try:
            prepare = await _preparer_dialogue(
                bd, ctx, connecte, projet, echange, escalade, expliquer=aide
            )
        except BaseException:
            PLACES.release()
            raise
        if isinstance(prepare, Dialogue):
            flux = _flux(prepare.demarrer())  # la place est rendue avec la réponse
            await bd.close()  # le flux peut durer : il n'a pas besoin de cette connexion
            return flux
        PLACES.release()
        if aide and escalade is not None:
            directe = await reponses.choix_de_la_question(bd, ctx, escalade), None
        else:
            raise HTTPException(status.HTTP_409_CONFLICT, f"{prepare.titre}. {prepare.motif}")
    reponse, preparee = directe
    enregistre, action = await conversation.enregistrer(ctx, echange, reponse, preparee)
    lu = await conversation.echange_lu(bd, ctx, projet, enregistre, action)

    async def fin() -> AsyncIterator[FragmentReponse]:
        yield FragmentReponse(type="FIN", echange=lu)

    return _flux(fin())


async def _preparer_dialogue(
    bd: AsyncSession,
    ctx: Contexte,
    connecte: Connecte,
    projet: Projet,
    echange: EchangeAssistant,
    escalade: Escalade | None,
    *,
    expliquer: bool,
) -> Dialogue | TexteLibre:
    """Choisit le modèle et retient le coût maximal, ou dit pourquoi c'est impossible."""
    retenu = await choisir(bd, ctx, projet, (await lire_reglage(ctx)).modele)
    if isinstance(retenu, TexteLibre):
        return retenu
    if (refus := await reserver(bd, ctx, retenu, echange)) is not None:
        return refus
    precedents = [
        e
        for e in await conversation.lire(bd, ctx, connecte, projet)
        if e.id != echange.id and e.etat == "TERMINE" and action_possible(e.question)
    ][-3:]
    return Dialogue(
        ctx,
        connecte,
        projet,
        retenu,
        echange,
        escalade,
        expliquer=expliquer,
        precedents=tuple(precedents),
    )


def _flux(fragments: AsyncIterator[FragmentReponse]) -> FluxNdjson:
    async def lignes() -> AsyncIterator[str]:
        async for fragment in fragments:
            yield fragment.model_dump_json() + "\n"

    return FluxNdjson(
        lignes(),
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@routeur.post(
    "/projets/{projet_id}/assistant/actions/{action_id}/confirmation",
    summary="Confirmer une action préparée",
)
async def confirmer_action(
    projet_id: uuid.UUID, action_id: uuid.UUID, bd: BdDep, ctx: CtxDep, admin: AdminDep
) -> ActionLue:
    """Exécute l'action avec la session et les droits du porteur, une seule fois."""
    projet = await projet_ou_404(bd, ctx, projet_id)
    action = await conversation.prendre_action(ctx, admin, projet_id, action_id, "EN_COURS")
    try:
        resultat, arretees = await executer(
            bd,
            ctx,
            admin,
            projet,
            SCHEMA.validate_python(action.demande),
            CarteAction.model_validate(action.carte),
        )
    except ActionRefusee as refus:
        await bd.rollback()
        action = await conversation.clore_action(ctx, action, "REFUSEE", str(refus))
    except BaseException:
        # Moteur ou base injoignable : rien n'est acquis, le porteur peut confirmer de nouveau.
        await bd.rollback()
        await conversation.clore_action(ctx, action, "PROPOSEE")
        raise
    else:
        action = await conversation.clore_action(ctx, action, "FAITE", resultat, arretees)
    return await conversation.action_lue(bd, ctx, projet, action)


@routeur.post(
    "/projets/{projet_id}/assistant/actions/{action_id}/annulation",
    summary="Annuler une action préparée",
)
async def annuler_action(
    projet_id: uuid.UUID, action_id: uuid.UUID, bd: BdDep, ctx: CtxDep, connecte: ConnecteDep
) -> ActionLue:
    projet = await projet_ou_404(bd, ctx, projet_id)
    action = await conversation.prendre_action(ctx, connecte, projet_id, action_id, "ANNULEE")
    return await conversation.action_lue(bd, ctx, projet, action)
