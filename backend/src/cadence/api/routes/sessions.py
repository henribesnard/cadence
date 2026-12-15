"""Sessions, passes et jalons : fiches de lecture, abandon d'une session, levée d'un jalon."""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from cadence.api.contexte import AdminDep, BdDep, ConnecteDep, CtxDep
from cadence.api.journal import masquer_modele
from cadence.api.routes.projets import consigner
from cadence.api.schemas import (
    ActionTransmise,
    ChoixModeleLu,
    JalonLu,
    PasseDetail,
    PasseLue,
    SessionDetail,
    SessionLue,
    VerdictLu,
)
from cadence.persistance.modeles import Evenement, Jalon, Passe, Session, Verdict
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


@routeur.get("/sessions/{session_id}", summary="Fiche d'une session : passes, verdicts, jalons")
async def obtenir(session_id: uuid.UUID, bd: BdDep, ctx: CtxDep, _: ConnecteDep) -> SessionDetail:
    org = ctx.organisation_id
    depot = SessionRepository(bd, org)
    session = await depot.obtenir(session_id)
    if session is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Session introuvable.")
    passes = await PasseRepository(bd, org).lister(session_id)
    verdicts = {
        v.passe_id: v
        for v in await bd.scalars(
            select(Verdict).where(
                Verdict.organisation_id == org, Verdict.passe_id.in_([p.id for p in passes])
            )
        )
    }
    lues = []
    for p in sorted(passes, key=lambda p: p.numero):
        lue = PasseLue.model_validate(p)
        if p.id in verdicts:
            lue.verdict = VerdictLu.model_validate(verdicts[p.id])
        lues.append(masquer_modele(lue, ctx.valeurs_secretes))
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
    return SessionDetail(
        choix_modele=masquer_modele(choix, ctx.valeurs_secretes) if choix is not None else None,
        **SessionLue.model_validate(session).model_dump(),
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
    detail = PasseDetail.model_validate(passe)
    verdict = await depot.verdict(passe_id)
    if verdict is not None:
        detail.verdict = VerdictLu.model_validate(verdict)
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
    transmis = await ctx.pilote.signaler_session(
        session.projet_id, session.numero, "abandon", admin.acteur
    )
    return ActionTransmise(signal_transmis=transmis)


@routeur.post("/jalons/{jalon_id}/lever", summary="Lever un jalon humain")
async def lever(jalon_id: uuid.UUID, bd: BdDep, ctx: CtxDep, admin: AdminDep) -> JalonLu:
    jalon = await bd.scalar(
        select(Jalon)
        .where(Jalon.organisation_id == ctx.organisation_id, Jalon.id == jalon_id)
        .with_for_update()
    )
    if jalon is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Jalon introuvable.")
    if jalon.etat == "LEVE":
        raise HTTPException(status.HTTP_409_CONFLICT, "Ce jalon est déjà levé.")
    jalon.etat = "LEVE"
    jalon.leve_par = admin.login
    jalon.leve_le = datetime.now(UTC)
    await bd.flush()
    await consigner(
        bd, ctx, admin, "jalon.leve", jalon.projet_id, {"jalon": jalon.code}, cible=jalon.code
    )
    await bd.commit()
    await ctx.pilote.signaler_projet(jalon.projet_id, "jalons_changes")
    return JalonLu.model_validate(jalon)
