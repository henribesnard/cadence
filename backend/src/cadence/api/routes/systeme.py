"""Routes publiques : santé, webhooks GitHub (session 14), métriques Prometheus (session 25)."""

import secrets
from datetime import UTC, datetime
from functools import cache
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST

from cadence.api.contexte import CtxDep
from cadence.api.metriques import exposition, lire_instantane
from cadence.api.schemas import Sante
from cadence.domaine.budgets import GrilleTarifaire
from cadence.persistance.grille_tarifaire import charger_grille

routeur = APIRouter(tags=["système"])

TAILLE_MAX_WEBHOOK = 25 * 1024 * 1024
"""Taille maximale d'une livraison GitHub (25 Mo selon la documentation GitHub)."""


async def _lire_borne(request: Request, limite: int) -> bytes | None:
    """Corps de la requête, ou `None` s'il dépasse `limite` octets.

    `Content-Length` est contrôlé avant toute lecture ; sans lui (envoi par morceaux), la
    lecture s'arrête dès que la limite est dépassée : la mémoire reste bornée.
    """
    annonce = request.headers.get("content-length")
    if annonce is not None and (not annonce.isdigit() or int(annonce) > limite):
        return None
    morceaux: list[bytes] = []
    taille = 0
    async for morceau in request.stream():
        taille += len(morceau)
        if taille > limite:
            return None
        morceaux.append(morceau)
    return b"".join(morceaux)


@routeur.get("/sante", summary="Le service répond")
async def sante() -> Sante:
    return Sante(statut="ok")


@routeur.post(
    "/webhooks/github",
    summary="Réception des webhooks GitHub (signature HMAC vérifiée)",
    responses={202: {"description": "Prise en charge"}, 401: {"description": "Signature"}},
)
async def webhook_github(request: Request, ctx: CtxDep) -> JSONResponse:
    """Authentifiée par la signature `X-Hub-Signature-256`, pas par une session : la
    vérification et le traitement idempotent sont ceux de la session 14."""
    corps = await _lire_borne(request, TAILLE_MAX_WEBHOOK)
    if corps is None:
        return JSONResponse({"message": "livraison trop volumineuse"}, status_code=413)
    accuse = await ctx.pilote.recevoir_livraison(dict(request.headers), corps)
    return JSONResponse({"message": accuse.message}, status_code=accuse.code)


@cache
def grille_tarifaire(chemin: Path) -> GrilleTarifaire:
    return charger_grille(chemin)


@routeur.get(
    "/metrics",
    summary="Métriques Prometheus (jeton `CADENCE_METRIQUES_JETON`)",
    responses={200: {"content": {"text/plain": {}}}, 401: {"description": "Jeton"}},
)
async def metriques(request: Request, ctx: CtxDep) -> Response:
    """Authentifiée par un jeton porteur, pas par une session : c'est Prometheus qui collecte.
    Sans jeton configuré, la route n'existe pas (404)."""
    jeton = ctx.configuration.metriques_jeton
    if jeton is None:
        return JSONResponse({"detail": "Métriques non activées."}, status_code=404)
    attendu = f"Bearer {jeton.get_secret_value()}".encode()
    recu = request.headers.get("authorization", "").encode()
    if not secrets.compare_digest(recu, attendu):
        return JSONResponse(
            {"detail": "Jeton des métriques absent ou invalide."},
            status_code=401,
            headers={"WWW-Authenticate": "Bearer"},
        )
    instantane = await lire_instantane(
        ctx.fabrique,
        ctx.organisation_id,
        datetime.now(UTC),
        grille_tarifaire(ctx.configuration.grille_tarifaire),
        ctx.valeurs_secretes,
    )
    return Response(exposition(instantane), media_type=CONTENT_TYPE_LATEST)
