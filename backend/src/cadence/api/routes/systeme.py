"""Routes publiques : santé du service et réception des webhooks GitHub (session 14)."""

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from cadence.api.contexte import CtxDep
from cadence.api.schemas import Sante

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
