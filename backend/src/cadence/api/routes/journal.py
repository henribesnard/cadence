"""Journal du projet (filtrable, export CSV), flux SSE temps réel et journal d'audit."""

import asyncio
import contextlib
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import replace
from datetime import datetime
from typing import Annotated

import asyncpg
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from fastapi.responses import Response
from fastapi.sse import EventSourceResponse, ServerSentEvent
from sqlalchemy import select
from sqlalchemy.engine import make_url

from cadence.api import journal
from cadence.api.contexte import (
    AdminDep,
    BdDep,
    ConnecteDep,
    Contexte,
    CtxDep,
    verifier_session,
)
from cadence.api.journal import Curseur, CurseurInvalide, Filtres
from cadence.api.routes.projets import projet_ou_404
from cadence.api.schemas import AuditLu, PageJournal
from cadence.persistance.modeles import CANAL_EVENEMENTS, Audit

routeur = APIRouter(tags=["journal"])

LIMITE_EXPORT = 100_000
ATTENTE_MAX_FLUX = 2.0
"""Secondes entre deux relectures du flux sans notification (notification perdue) : la
notification `pg_notify` rend la diffusion immédiate dans le cas courant."""
ATTENTE_HORIZON = 0.1
"""Relecture quand un événement attend la fin d'une transaction plus ancienne : il arrivait
sinon au bout d'`ATTENTE_MAX_FLUX` (RL-5)."""
BATTEMENT_FLUX = 15.0
"""Sans rien à dire, le flux envoie `battement` à cet intervalle (secondes). Un relais qui garde
la connexion ouverte sans rien transmettre se voit ainsi à l'écran (RP-10)."""
LOT_FLUX = 200
FLUX_MAX_PAR_UTILISATEUR = 5
"""Flux ouverts en même temps par un compte (onglets du tableau de bord)."""
FLUX_MAX = 50
"""Flux ouverts en même temps par processus : chacun tient une connexion PostgreSQL."""


def _filtres(
    type: Annotated[
        list[str] | None,
        Query(description="Types d'événement ; un préfixe se termine par `*` (`session.*`)."),
    ] = None,
    session_id: uuid.UUID | None = None,
    acteur: str | None = None,
    depuis: datetime | None = None,
    jusqua: datetime | None = None,
) -> Filtres:
    return Filtres(tuple(type or ()), session_id, acteur, depuis, jusqua)


def _curseur(texte: str | None) -> Curseur | None:
    if texte is None or not texte.strip():
        return None
    try:
        return Curseur.lire(texte)
    except CurseurInvalide as erreur:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(erreur)) from None


@routeur.get("/projets/{projet_id}/journal", summary="Journal du projet, filtrable et paginé")
async def lire_journal(
    projet_id: uuid.UUID,
    bd: BdDep,
    ctx: CtxDep,
    _: ConnecteDep,
    type: Annotated[list[str] | None, Query()] = None,
    session_id: uuid.UUID | None = None,
    acteur: str | None = None,
    depuis: datetime | None = None,
    jusqua: datetime | None = None,
    apres: Annotated[str | None, Query(description="Curseur : événements après celui-ci.")] = None,
    limite: Annotated[int, Query(ge=1, le=1000)] = 200,
    sans_changement: Annotated[
        bool,
        Query(
            description="Garder les transitions qui laissent la session dans le même état. "
            "L'écran Journal les retire ; le total suit ce choix."
        ),
    ] = True,
) -> PageJournal:
    await projet_ou_404(bd, ctx, projet_id)
    evenements = await journal.lire(
        bd,
        ctx.organisation_id,
        projet_id,
        replace(
            _filtres(type, session_id, acteur, depuis, jusqua), sans_changement=sans_changement
        ),
        _curseur(apres),
        limite,
        ctx.valeurs_secretes,
    )
    suivant = evenements[-1].curseur if len(evenements) == limite else None
    total = await journal.compter(bd, ctx.organisation_id, projet_id, sans_changement)
    return PageJournal(evenements=evenements, suivant=suivant, total=total)


@routeur.get(
    "/projets/{projet_id}/journal.csv",
    summary="Export CSV du journal (mêmes filtres)",
    response_class=Response,
    responses={200: {"content": {"text/csv": {}}}},
)
async def exporter_journal(
    projet_id: uuid.UUID,
    bd: BdDep,
    ctx: CtxDep,
    _: ConnecteDep,
    type: Annotated[list[str] | None, Query()] = None,
    session_id: uuid.UUID | None = None,
    acteur: str | None = None,
    depuis: datetime | None = None,
    jusqua: datetime | None = None,
) -> Response:
    await projet_ou_404(bd, ctx, projet_id)
    evenements = await journal.lire(
        bd,
        ctx.organisation_id,
        projet_id,
        _filtres(type, session_id, acteur, depuis, jusqua),
        None,
        LIMITE_EXPORT,
        ctx.valeurs_secretes,
    )
    return Response(
        journal.en_csv(evenements),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="journal-{projet_id}.csv"'},
    )


def _dsn(ctx: Contexte) -> str:
    url = make_url(ctx.configuration.database_url.get_secret_value()).set(drivername="postgresql")
    return url.render_as_string(hide_password=False)


async def _flux(
    ctx: Contexte,
    projet_id: uuid.UUID,
    curseur: Curseur,
    filtres: Filtres,
    toujours_autorise: Callable[[], Awaitable[bool]],
) -> AsyncIterator[ServerSentEvent]:
    """Événements du projet après `curseur`, jusqu'à ce que l'autorisation tombe.

    `toujours_autorise` est réévaluée avant **chaque** lecture du journal (au plus toutes
    les `ATTENTE_MAX_FLUX` secondes) : session expirée, déconnexion ou compte retiré de la
    liste blanche ferment le flux sans rien envoyer de plus. Le navigateur se reconnecte
    alors et reçoit 401.
    """
    reveil = asyncio.Event()
    cible = str(projet_id)

    def notification(_c: object, _pid: int, _canal: str, charge: str) -> None:
        if charge == cible:
            reveil.set()

    horloge = asyncio.get_running_loop().time
    dernier_envoi = horloge()
    ecoute = await asyncpg.connect(_dsn(ctx))
    try:
        await ecoute.add_listener(CANAL_EVENEMENTS, notification)
        while True:
            reveil.clear()
            if not await toujours_autorise():
                return
            async with ctx.fabrique() as bd:
                # Avant la lecture : un événement libéré entre les deux est relu, jamais oublié.
                bientot = await journal.des_evenements_attendent(bd, ctx.organisation_id, projet_id)
                lot = await journal.lire(
                    bd,
                    ctx.organisation_id,
                    projet_id,
                    filtres,
                    curseur,
                    LOT_FLUX,
                    ctx.valeurs_secretes,
                )
            if lot:
                dernier_envoi = horloge()
            elif horloge() - dernier_envoi >= BATTEMENT_FLUX:
                dernier_envoi = horloge()
                yield ServerSentEvent(event="battement", data={})
            for evenement in lot:
                curseur = Curseur.lire(evenement.curseur)
                yield ServerSentEvent(
                    id=evenement.curseur,
                    event=evenement.type,
                    data=evenement.model_dump(mode="json"),
                )
            if len(lot) < LOT_FLUX:
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(
                        reveil.wait(), ATTENTE_HORIZON if bientot else ATTENTE_MAX_FLUX
                    )
    finally:
        await ecoute.close()


async def _place_de_flux(connecte: ConnecteDep, ctx: CtxDep) -> AsyncIterator[None]:
    """Réserve une place de flux jusqu'à la fin de la réponse (chaque flux tient une
    connexion PostgreSQL d'écoute) : au plus `FLUX_MAX_PAR_UTILISATEUR` par compte et
    `FLUX_MAX` par processus, sinon 429."""
    ouverts = ctx.flux_ouverts
    if ouverts.get(connecte.id, 0) >= FLUX_MAX_PAR_UTILISATEUR or sum(ouverts.values()) >= FLUX_MAX:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Trop de flux temps réel ouverts : fermez un onglet du tableau de bord.",
        )
    ouverts[connecte.id] = ouverts.get(connecte.id, 0) + 1
    try:
        yield
    finally:
        ouverts[connecte.id] -= 1
        if not ouverts[connecte.id]:
            del ouverts[connecte.id]


async def _depart_du_flux(
    projet_id: uuid.UUID,
    ctx: CtxDep,
    _: ConnecteDep,
    last_event_id: Annotated[
        str | None,
        Header(description="Reprise après coupure : curseur du dernier événement reçu."),
    ] = None,
    depuis: Annotated[
        str | None, Query(description="Curseur de départ (équivalent de Last-Event-ID).")
    ] = None,
) -> Curseur:
    """Vérifié avant d'ouvrir le flux : projet connu, curseur lisible (sinon 404 ou 422)."""
    curseur = _curseur(last_event_id) or _curseur(depuis)
    async with ctx.fabrique() as bd:
        await projet_ou_404(bd, ctx, projet_id)
        return curseur if curseur is not None else await journal.position_courante(bd)


@routeur.get(
    "/projets/{projet_id}/evenements",
    response_class=EventSourceResponse,
    summary="Flux temps réel des événements du projet (SSE)",
)
async def flux(
    projet_id: uuid.UUID,
    request: Request,
    ctx: CtxDep,
    curseur: Annotated[Curseur, Depends(_depart_du_flux)],
    _place: Annotated[None, Depends(_place_de_flux, scope="request")],
    type: Annotated[list[str] | None, Query()] = None,
    session_id: uuid.UUID | None = None,
) -> AsyncIterator[ServerSentEvent]:
    """Chaque événement du journal est envoyé avec `event` = son type, `id` = son curseur
    et `data` = `EvenementLu` en JSON. Sans curseur, le flux part de maintenant ; avec
    `Last-Event-ID` (envoyé par `EventSource` à la reconnexion), il reprend juste après,
    sans perte ni doublon."""
    filtres = Filtres(tuple(type or ()), session_id)
    donnees = dict(request.session)

    async def toujours_autorise() -> bool:
        return await verifier_session(ctx, donnees) is not None

    async for evenement in _flux(ctx, projet_id, curseur, filtres, toujours_autorise):
        if await request.is_disconnected():
            break
        yield evenement


@routeur.get("/audit", summary="Journal d'audit des actions humaines (administrateurs)")
async def lire_audit(
    bd: BdDep,
    ctx: CtxDep,
    _: AdminDep,
    login: str | None = None,
    action: str | None = None,
    resultat: str | None = None,
    projet_id: uuid.UUID | None = None,
    limite: Annotated[int, Query(ge=1, le=1000)] = 200,
) -> list[AuditLu]:
    requete = select(Audit).where(Audit.organisation_id == ctx.organisation_id)
    if login is not None:
        requete = requete.where(Audit.login == login)
    if action is not None:
        requete = requete.where(Audit.action == action)
    if resultat is not None:
        requete = requete.where(Audit.resultat == resultat)
    if projet_id is not None:
        requete = requete.where(Audit.projet_id == projet_id)
    lignes = await bd.scalars(requete.order_by(Audit.cree_le.desc(), Audit.id.desc()).limit(limite))
    return [AuditLu.model_validate(a) for a in lignes]
