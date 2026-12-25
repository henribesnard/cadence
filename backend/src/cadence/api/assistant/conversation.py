"""Ce que Cadence garde du dialogue : 30 jours, effaçable, privé à chaque compte (ADR 0027)."""

import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from cadence.api.assistant.actions import SCHEMA, ActionPreparee, Arretees, suivre
from cadence.api.contexte import Connecte, Contexte
from cadence.api.schemas import ActionLue, CarteAction, EchangeLu, ReponseAssistant
from cadence.domaine.assistant import CONSERVATION, DUREE_MAX_REPONSE
from cadence.persistance.assistant import espace_assistant
from cadence.persistance.modeles import ActionAssistant, EchangeAssistant, Projet

ECHANGES_MAX = 50
INTERROMPUE = (
    "La confirmation a été interrompue : je ne sais pas si elle a pris effet. Vérifiez dans "
    "Réglages ou au Journal."
)


def _siens(connecte: Connecte, projet_id: uuid.UUID) -> tuple[Any, ...]:
    return (
        EchangeAssistant.projet_id == projet_id,
        EchangeAssistant.utilisateur_id == connecte.id,
    )


def perime() -> datetime:
    """Une réponse commencée avant cet instant n'est plus en train de s'écrire."""
    return datetime.now(UTC) - 2 * DUREE_MAX_REPONSE


async def lire(
    bd: AsyncSession, ctx: Contexte, connecte: Connecte, projet: Projet
) -> list[EchangeLu]:
    async with espace_assistant(ctx.fabrique, ctx.organisation_id) as espace:
        lignes = (
            await espace.execute(
                select(EchangeAssistant, ActionAssistant)
                .outerjoin(ActionAssistant, ActionAssistant.echange_id == EchangeAssistant.id)
                .where(
                    *_siens(connecte, projet.id),
                    EchangeAssistant.cree_le > datetime.now(UTC) - CONSERVATION,
                )
                .order_by(EchangeAssistant.cree_le.desc(), EchangeAssistant.id.desc())
                .limit(ECHANGES_MAX)
            )
        ).tuples()
    return [await echange_lu(bd, ctx, projet, e, a) for e, a in reversed(list(lignes))]


async def echange_lu(
    bd: AsyncSession,
    ctx: Contexte,
    projet: Projet,
    echange: EchangeAssistant,
    action: ActionAssistant | None,
) -> EchangeLu:
    etat = echange.etat
    if etat == "EN_COURS" and echange.cree_le < perime():
        etat = "ERREUR"
    return EchangeLu(
        id=echange.id,
        question=echange.question,
        etat=etat,  # type: ignore[arg-type]  # valeur contrainte par CHECK
        reponse=ReponseAssistant.model_validate(echange.reponse) if echange.reponse else None,
        action=await action_lue(bd, ctx, projet, action) if action is not None else None,
        cree_le=echange.cree_le,
    )


async def action_lue(
    bd: AsyncSession, ctx: Contexte, projet: Projet, action: ActionAssistant
) -> ActionLue:
    demande = SCHEMA.validate_python(action.demande)
    suivi = None
    if action.etat == "FAITE" and action.confirmee_le is not None:
        arretees = Arretees.model_validate(action.arretees) if action.arretees else None
        suivi = await suivre(bd, ctx, projet, demande, action.confirmee_le, arretees)
    etat, resultat = action.etat, action.resultat
    if etat == "EN_COURS" and action.confirmee_le is not None and action.confirmee_le < perime():
        etat, resultat = "REFUSEE", INTERROMPUE
    return ActionLue(
        id=action.id,
        type=demande.type,
        etat=etat,  # type: ignore[arg-type]  # valeur contrainte par CHECK
        carte=CarteAction.model_validate(action.carte),
        resultat=resultat,
        suivi=suivi,
    )


def nouvel_echange(
    ctx: Contexte, connecte: Connecte, projet: Projet, question: str
) -> EchangeAssistant:
    return EchangeAssistant(
        organisation_id=ctx.organisation_id,
        projet_id=projet.id,
        utilisateur_id=connecte.id,
        question=question,
    )


async def enregistrer(
    ctx: Contexte,
    echange: EchangeAssistant,
    reponse: ReponseAssistant | None,
    preparee: ActionPreparee | None = None,
    etat: str = "TERMINE",
) -> tuple[EchangeAssistant, ActionAssistant | None]:
    """Range la réponse, et l'action préparée s'il y en a une : proposée, sans aucun effet."""
    contenu = reponse.model_dump(mode="json") if reponse is not None else None
    async with espace_assistant(ctx.fabrique, ctx.organisation_id) as espace:
        connu = await espace.get(EchangeAssistant, echange.id) if echange.id is not None else None
        if connu is None:
            espace.add(echange)
            connu = echange
        connu.etat, connu.reponse = etat, contenu
        await espace.flush()
        action = None
        if preparee is not None:
            action = ActionAssistant(
                organisation_id=ctx.organisation_id,
                projet_id=connu.projet_id,
                echange_id=connu.id,
                demande=preparee.demande.model_dump(mode="json"),
                carte=preparee.carte.model_dump(mode="json"),
            )
            espace.add(action)
            await espace.flush()
            await espace.refresh(action)
        await espace.refresh(connu)
    return connu, action


async def effacer(ctx: Contexte, connecte: Connecte, projet_id: uuid.UUID) -> None:
    """Efface la conversation du porteur sur ce projet. Le Journal garde les actions faites."""
    async with espace_assistant(ctx.fabrique, ctx.organisation_id) as espace:
        siens = select(EchangeAssistant.id).where(*_siens(connecte, projet_id))
        en_cours = await espace.scalar(
            siens.where(EchangeAssistant.etat == "EN_COURS", EchangeAssistant.cree_le > perime())
        )
        if en_cours is not None:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "Une réponse est en train de s'écrire : arrêtez-la, puis effacez.",
            )
        await espace.execute(delete(ActionAssistant).where(ActionAssistant.echange_id.in_(siens)))
        await espace.execute(delete(EchangeAssistant).where(*_siens(connecte, projet_id)))


# --- Actions ----------------------------------------------------------------------------

DEJA = {
    "EN_COURS": "Cette action est déjà en train d'être appliquée.",
    "FAITE": "Cette action est déjà faite.",
    "REFUSEE": "Cette action a été refusée : redemandez-la.",
    "ANNULEE": "Cette action a été annulée : redemandez-la.",
}


async def prendre_action(
    ctx: Contexte, connecte: Connecte, projet_id: uuid.UUID, action_id: uuid.UUID, etat: str
) -> ActionAssistant:
    """Passe une action encore proposée à `etat`, une seule fois : le second clic et le second
    onglet sont refusés. Celle d'un autre compte, projet ou organisation est introuvable."""
    async with espace_assistant(ctx.fabrique, ctx.organisation_id) as espace:
        action = await espace.scalar(
            select(ActionAssistant)
            .join(EchangeAssistant, EchangeAssistant.id == ActionAssistant.echange_id)
            .where(
                ActionAssistant.id == action_id,
                *_siens(connecte, projet_id),
                EchangeAssistant.cree_le > datetime.now(UTC) - CONSERVATION,
            )
            .with_for_update(of=ActionAssistant)
        )
        if action is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Action introuvable.")
        if action.etat != "PROPOSEE":
            raise HTTPException(status.HTTP_409_CONFLICT, DEJA[action.etat])
        action.etat = etat
        if etat == "EN_COURS":
            action.confirmee_le = datetime.now(UTC)
        return action


async def clore_action(
    ctx: Contexte,
    action: ActionAssistant,
    etat: str,
    resultat: str | None = None,
    arretees: Arretees | None = None,
) -> ActionAssistant:
    liste = arretees.model_dump(mode="json") if arretees is not None else None
    async with espace_assistant(ctx.fabrique, ctx.organisation_id) as espace:
        connue = await espace.get(ActionAssistant, action.id)
        if connue is None:  # conversation effacée entre-temps : l'action, elle, est au Journal
            action.etat, action.resultat, action.arretees = etat, resultat, liste
            return action
        connue.etat, connue.resultat, connue.arretees = etat, resultat, liste
        if etat == "PROPOSEE":
            connue.confirmee_le = None
        return connue
