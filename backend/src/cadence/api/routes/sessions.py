"""Sessions, passes et jalons : fiches de lecture, abandon d'une session, levée d'un jalon."""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from cadence.api.attente import attentes_des_sessions
from cadence.api.contexte import AdminDep, BdDep, ConnecteDep, CtxDep
from cadence.api.documents import documents_de_session
from cadence.api.journal import masquer_modele
from cadence.api.passes import passes_lues
from cadence.api.pilote import prevenir
from cadence.api.routes.projets import consigner, projet_ou_404
from cadence.api.schemas import (
    ActionTransmise,
    ChoixModeleLu,
    JalonLeve,
    JalonLu,
    PasseDetail,
    PasseLue,
    SessionDetail,
    SessionLue,
)
from cadence.domaine.etats.modele import Etat
from cadence.domaine.etats.table import TRANSITION_LAISSEE_BLOQUEE
from cadence.persistance.modeles import Evenement, Jalon, Passe, Projet, Session
from cadence.persistance.repositories import PasseRepository, SessionRepository

routeur = APIRouter(tags=["sessions"])

EVENEMENTS_CHOIX = ("modele.choisi", "modele.aucun_candidat")


def choix_lu(evenement: Evenement) -> ChoixModeleLu | None:
    """Choix journalisé par `SessionWorkflow` ; `None` si ses données sont illisibles."""
    donnees = dict(evenement.donnees or {})
    try:
        return ChoixModeleLu.model_validate(
            {
                "horodatage": evenement.cree_le,
                "numero_passe": donnees.get("numero_passe"),
                "type_passe": donnees.get("type_passe"),
                "modele": donnees.get("modele"),
                "adaptateur": donnees.get("adaptateur"),
                "acces": donnees.get("acces"),
                "complexite": donnees.get("complexite", 1),
                "justification": donnees.get("justification", ""),
                "candidats": donnees.get("candidats", []),
                "ecartes": donnees.get("ecartes", []),
                "en_attente_budget": donnees.get("en_attente_budget", False),
            }
        )
    except ValueError:
        return None


ETATS_FINAUX = ("FUSIONNEE", "ABANDONNEE")


async def laissee_bloquee(bd: AsyncSession, session: Session) -> bool:
    """Le porteur a répondu « Laisser la session bloquée » : c'est la dernière transition."""
    if session.etat != Etat.BLOQUEE.value:
        return False
    derniere = await bd.scalar(
        select(Evenement.donnees)
        .where(
            Evenement.organisation_id == session.organisation_id,
            Evenement.session_id == session.id,
            Evenement.type == "session.transition",
        )
        .order_by(Evenement.xact.desc(), Evenement.rang.desc())
        .limit(1)
    )
    return (derniere or {}).get("transition") == TRANSITION_LAISSEE_BLOQUEE


@routeur.get("/sessions/{session_id}", summary="Fiche d'une session : passes, verdicts, jalons")
async def obtenir(session_id: uuid.UUID, bd: BdDep, ctx: CtxDep, _: ConnecteDep) -> SessionDetail:
    org = ctx.organisation_id
    depot = SessionRepository(bd, org)
    session = await depot.obtenir(session_id)
    if session is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Session introuvable.")
    passes = await PasseRepository(bd, org).lister(session_id)
    lues = [
        masquer_modele(lue, ctx.valeurs_secretes)
        for lue in await passes_lues(bd, org, passes, PasseLue)
    ]
    dernier_choix = await bd.scalar(
        select(Evenement)
        .where(
            Evenement.organisation_id == org,
            Evenement.session_id == session_id,
            Evenement.type.in_(EVENEMENTS_CHOIX),
        )
        .order_by(Evenement.xact.desc(), Evenement.rang.desc())
        .limit(1)
    )
    choix = choix_lu(dernier_choix) if dernier_choix is not None else None
    documents, commit_fusion = await documents_de_session(bd, session, passes)
    projet = await bd.get_one(Projet, session.projet_id)
    attente = (await attentes_des_sessions(bd, ctx, projet)).get(session.numero)
    return SessionDetail(
        documents=documents,
        commit_fusion=commit_fusion,
        laissee_bloquee=await laissee_bloquee(bd, session),
        choix_modele=masquer_modele(choix, ctx.valeurs_secretes) if choix is not None else None,
        **SessionLue.model_validate(session).model_copy(update={"attente": attente}).model_dump(),
        projet_id=session.projet_id,
        fichiers_declares=list(session.fichiers_declares),
        environnement=session.environnement,
        dependances=[s.numero for s in await depot.dependances(session_id)],
        jalons=[JalonLu.model_validate(j) for j in await depot.jalons(session_id)],
        passes=lues,
    )


@routeur.get("/passes/{passe_id}", summary="Détail d'une passe : compte rendu, prompt, coût")
async def obtenir_passe(passe_id: uuid.UUID, bd: BdDep, ctx: CtxDep, _: ConnecteDep) -> PasseDetail:
    depot = PasseRepository(bd, ctx.organisation_id)
    passe: Passe | None = await depot.obtenir(passe_id)
    if passe is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Passe introuvable.")
    [detail] = await passes_lues(bd, ctx.organisation_id, [passe], PasseDetail)
    return masquer_modele(detail, ctx.valeurs_secretes)


@routeur.post("/sessions/{session_id}/abandonner", summary="Abandonner une session")
async def abandonner(
    session_id: uuid.UUID, bd: BdDep, ctx: CtxDep, admin: AdminDep
) -> ActionTransmise:
    """Transmis au `SessionWorkflow` (signal `abandon`) : la transition est faite par le domaine
    (passe en cours arrêtée, session `ABANDONNEE`)."""
    session: Session | None = await SessionRepository(bd, ctx.organisation_id).obtenir(session_id)
    if session is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Session introuvable.")
    if session.etat in ETATS_FINAUX:
        raise HTTPException(status.HTTP_409_CONFLICT, "Cette session est déjà terminée.")
    await consigner(
        bd,
        ctx,
        admin,
        "session.abandon_demande",
        session.projet_id,
        {"session": session.numero},
        cible=session.numero,
        session_id=session.id,
    )
    await bd.commit()
    transmis, joignable = await prevenir(
        ctx.pilote.signaler_session(session.projet_id, session.numero, "abandon", admin.acteur)
    )
    return ActionTransmise(signal_transmis=transmis, moteur_joignable=joignable)


@routeur.post("/sessions/{session_id}/reprendre", summary="Reprendre une session laissée bloquée")
async def reprendre(
    session_id: uuid.UUID, bd: BdDep, ctx: CtxDep, admin: AdminDep
) -> ActionTransmise:
    """Session dont l'escalade a reçu la réponse « Laisser la session bloquée » : elle reprend
    là où elle attendait (signal `reprise`). Bloquée par une escalade encore ouverte, elle
    attend sa réponse : 409."""
    session: Session | None = await SessionRepository(bd, ctx.organisation_id).obtenir(session_id)
    if session is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Session introuvable.")
    if not await laissee_bloquee(bd, session):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Cette session n'a pas été laissée bloquée : si elle est bloquée, répondez à son "
            "escalade.",
        )
    await consigner(
        bd,
        ctx,
        admin,
        "session.reprise_demandee",
        session.projet_id,
        {"session": session.numero},
        cible=session.numero,
        session_id=session.id,
    )
    await bd.commit()
    transmis, joignable = await prevenir(
        ctx.pilote.signaler_session(session.projet_id, session.numero, "reprise", admin.acteur)
    )
    return ActionTransmise(signal_transmis=transmis, moteur_joignable=joignable)


@routeur.post("/jalons/{jalon_id}/lever", summary="Lever un jalon humain")
async def lever(jalon_id: uuid.UUID, bd: BdDep, ctx: CtxDep, admin: AdminDep) -> JalonLeve:
    """Enregistre la levée, puis prévient le pilotage. La rejouer est sans effet sur le jalon
    et prévient de nouveau le pilotage. Un signal perdu n'est pas grave : le pilotage relit les
    jalons à son tour de garde."""
    jalon = await bd.scalar(
        select(Jalon)
        .where(Jalon.organisation_id == ctx.organisation_id, Jalon.id == jalon_id)
        .with_for_update()
    )
    if jalon is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Jalon introuvable.")
    if jalon.etat != "LEVE":
        jalon.etat = "LEVE"
        jalon.leve_par = admin.login
        jalon.leve_le = datetime.now(UTC)
        await bd.flush()
        await consigner(
            bd, ctx, admin, "jalon.leve", jalon.projet_id, {"jalon": jalon.code}, cible=jalon.code
        )
    lu = JalonLu.model_validate(jalon)
    projet_id = jalon.projet_id
    await bd.commit()  # avant le signal : le pilotage relit la base
    _, joignable = await prevenir(ctx.pilote.signaler_projet(projet_id, "jalons_changes"))
    projet = await projet_ou_404(bd, ctx, projet_id)
    return JalonLeve(
        **lu.model_dump(),
        moteur_joignable=joignable,
        pause=projet.pause,
        arret_urgence=projet.arret_urgence,
    )
