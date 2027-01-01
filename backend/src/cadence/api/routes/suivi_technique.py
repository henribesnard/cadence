"""Suivi technique : l'interface officielle de Temporal derrière la connexion de Cadence (ADR 0034).

Cette interface n'a pas de mot de passe. Le reverse proxy demande donc l'accord de
`GET /auth/suivi-technique` avant **chaque** requête qu'il lui transmet (`forward_auth`,
`infra/serveur/caddy/cadence.routes`), et rend toute autre réponse que 2xx au navigateur. La
session n'est jamais prolongée ici : la page se rafraîchit seule, même sans personne devant.
"""

import uuid
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import RedirectResponse, Response

from cadence.api.contexte import (
    NON_AUTHENTIFIE,
    BdDep,
    Contexte,
    CtxDep,
    administrateur,
    verifier_session,
)
from cadence.api.pilote import PilotageInjoignable
from cadence.api.routes.authentification import ecran_demande, lire_attente, url_tableau
from cadence.api.routes.projets import projet_ou_404
from cadence.persistance.modeles import Session

routeur = APIRouter(tags=["suivi technique"])

NON_SERVI = HTTPException(
    status.HTTP_404_NOT_FOUND, "Le suivi technique n'est pas servi sur cette installation."
)


def _ouvre_une_page(request: Request) -> bool:
    """Le navigateur ouvre une page, par opposition aux lectures que fait une page ouverte."""
    mode = request.headers.get("sec-fetch-mode")
    if mode is not None:
        return mode == "navigate"
    return "text/html" in request.headers.get("accept", "")


async def _garder(request: Request, ctx: Contexte, suite: str) -> RedirectResponse | None:
    """`None` si un administrateur est connecté, second facteur compris. Sinon : la page de
    connexion, qui ramène ensuite à `suite`, si l'on ouvrait une page ; 401 ou 403 autrement."""
    donnees = dict(request.session)
    connecte = await verifier_session(ctx, donnees)
    if connecte is not None:
        await administrateur(request, connecte, ctx)
        return None
    if not _ouvre_une_page(request):
        raise NON_AUTHENTIFIE
    etape = "/connexion" if lire_attente(donnees) is None else "/connexion/second-facteur"
    return RedirectResponse(url_tableau(ctx, etape, suite=suite), 303)


@routeur.get(
    "/auth/suivi-technique",
    status_code=204,
    response_model=None,
    summary="Accord donné au reverse proxy pour l'interface de Temporal",
    responses={
        303: {"description": "Page demandée sans session : vers la connexion"},
        401: {"description": "Lecture demandée sans session valide"},
        403: {"description": "Compte sans le rôle administrateur"},
        503: {"description": "Page demandée alors que Temporal ne répond pas"},
    },
)
async def accord(request: Request, ctx: CtxDep) -> Response:
    racine = ctx.configuration.suivi_technique
    demandee = ecran_demande(request.headers.get("x-forwarded-uri")) or racine or "/"
    if (connexion := await _garder(request, ctx, demandee)) is not None:
        return connexion
    if racine is None:
        raise NON_SERVI
    # Sans Temporal, son interface n'affiche qu'une erreur en anglais : autant le dire ici.
    if _ouvre_une_page(request) and not await ctx.pilote.joignable():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Temporal ne répond pas.")
    return Response(status_code=204)


async def _ouvrir(
    request: Request, ctx: Contexte, bd: BdDep, projet_id: uuid.UUID, session_id: uuid.UUID | None
) -> Response:
    racine = ctx.configuration.suivi_technique
    if (connexion := await _garder(request, ctx, racine or "/")) is not None:
        return connexion
    if racine is None:
        raise NON_SERVI
    await projet_ou_404(bd, ctx, projet_id)
    numero = None
    if session_id is not None:
        session = await bd.get(Session, session_id)
        if session is None or session.projet_id != projet_id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Session inconnue.")
        numero = session.numero
    try:
        workflow = await ctx.pilote.workflow_a_suivre(projet_id, numero)
    except PilotageInjoignable:
        return RedirectResponse(racine, 303)  # cette page dira que Temporal ne répond pas
    liste = f"{racine}/namespaces/{quote(ctx.configuration.temporal_namespace, safe='')}/workflows"
    # Sans numéro d'exécution : l'interface ouvre la dernière, même après un renouvellement
    # d'historique (`continue_as_new`).
    return RedirectResponse(f"{liste}/{quote(workflow, safe='')}" if workflow else liste, 303)


@routeur.get(
    "/projets/{projet_id}/suivi-technique",
    response_model=None,
    status_code=303,
    summary="Ouvrir le workflow du projet dans l'interface de Temporal",
)
async def ouvrir_projet(request: Request, ctx: CtxDep, bd: BdDep, projet_id: uuid.UUID) -> Response:
    return await _ouvrir(request, ctx, bd, projet_id, None)


@routeur.get(
    "/projets/{projet_id}/sessions/{session_id}/suivi-technique",
    response_model=None,
    status_code=303,
    summary="Ouvrir le workflow d'une session dans l'interface de Temporal",
)
async def ouvrir_session(
    request: Request, ctx: CtxDep, bd: BdDep, projet_id: uuid.UUID, session_id: uuid.UUID
) -> Response:
    return await _ouvrir(request, ctx, bd, projet_id, session_id)
