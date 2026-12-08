"""Routes de connexion : GitHub, second facteur TOTP, déconnexion (`spec` § 2.10).

Parcours : `GET /auth/connexion` → GitHub → `GET /auth/rappel` (liste blanche vérifiée) →
`POST /auth/second-facteur` (code TOTP ; à la première connexion, `POST
/auth/second-facteur/inscription` fournit le secret à enregistrer) → session courte.
Chaque étape, réussie ou refusée, est consignée dans le journal d'audit.
"""

import time
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import RedirectResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from cadence.api.contexte import (
    DUREE_ETAPE_SECOND_FACTEUR,
    ETAPE_CONNECTE,
    ETAPE_SECOND_FACTEUR,
    ConnecteDep,
    Contexte,
    CtxDep,
    auditer,
    auditer_seul,
)
from cadence.api.identite import IdentiteRefusee
from cadence.persistance.modeles import Audit, Utilisateur

ESSAIS_SECOND_FACTEUR_MAX = 5
"""Codes faux acceptés par compte sur `FENETRE_ESSAIS` avant refus systématique."""
FENETRE_ESSAIS = timedelta(minutes=15)
ACTION_SECOND_FACTEUR = "auth.second_facteur"

routeur = APIRouter(prefix="/auth", tags=["authentification"])


class EtatConnexion(BaseModel):
    etape: Literal["anonyme", "second_facteur", "connecte"]
    login: str | None = None
    second_facteur_configure: bool | None = None
    expire_le: datetime | None = None


class Inscription2FA(BaseModel):
    uri: str = Field(description="URI otpauth:// à scanner dans une application TOTP.")
    secret: str = Field(description="Même secret, à saisir à la main si besoin.")


class Code2FA(BaseModel):
    code: Annotated[str, Field(min_length=6, max_length=8, description="Code à 6 chiffres.")]


class Moi(BaseModel):
    login: str
    role: str
    categories: list[str]


def _url_tableau(ctx: Contexte, chemin: str) -> str:
    return ctx.configuration.dashboard_url.rstrip("/") + chemin


async def _utilisateur(ctx: Contexte, login: str) -> Utilisateur | None:
    async with ctx.fabrique() as bd:
        return await bd.scalar(
            select(Utilisateur).where(
                Utilisateur.organisation_id == ctx.organisation_id,
                Utilisateur.login == login,
                Utilisateur.actif.is_(True),
            )
        )


def _login_en_attente(request: Request) -> str:
    """Login d'une session à l'étape du second facteur, non expirée ; sinon 401."""
    donnees = request.session
    expire = donnees.get("expire")
    if (
        donnees.get("etape") != ETAPE_SECOND_FACTEUR
        or not isinstance(donnees.get("login"), str)
        or not isinstance(expire, int | float)
        or expire <= time.time()
    ):
        request.session.clear()
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, "Connexion GitHub requise avant le second facteur."
        )
    login: str = donnees["login"]
    return login


@routeur.get("/connexion", summary="Démarrer la connexion par GitHub")
async def connexion(request: Request, ctx: CtxDep) -> Response:
    request.session.clear()
    return await ctx.identite.rediriger(request, str(request.url_for("rappel")))


@routeur.get("/rappel", name="rappel", summary="Retour de GitHub", include_in_schema=False)
async def rappel(request: Request, ctx: CtxDep) -> RedirectResponse:
    try:
        login = await ctx.identite.login(request)
    except IdentiteRefusee as refus:
        request.session.clear()
        await auditer_seul(
            ctx, "inconnu", "auth.connexion", resultat="REFUSEE", donnees={"motif": str(refus)}
        )
        return RedirectResponse(_url_tableau(ctx, "/connexion?erreur=github"), 303)
    request.session.clear()
    if await _utilisateur(ctx, login) is None:
        await auditer_seul(
            ctx,
            login,
            "auth.connexion",
            resultat="REFUSEE",
            donnees={"motif": "compte hors liste blanche"},
        )
        return RedirectResponse(_url_tableau(ctx, "/connexion?erreur=non-autorise"), 303)
    request.session.update(
        {
            "login": login,
            "etape": ETAPE_SECOND_FACTEUR,
            "expire": int(time.time()) + DUREE_ETAPE_SECOND_FACTEUR,
        }
    )
    await auditer_seul(ctx, login, "auth.connexion")
    return RedirectResponse(_url_tableau(ctx, "/connexion/second-facteur"), 303)


@routeur.get("/etat", summary="État de la connexion en cours")
async def etat(request: Request, ctx: CtxDep) -> EtatConnexion:
    donnees = request.session
    expire = donnees.get("expire")
    login = donnees.get("login")
    if (
        donnees.get("etape") not in (ETAPE_SECOND_FACTEUR, ETAPE_CONNECTE)
        or not isinstance(login, str)
        or not isinstance(expire, int | float)
        or expire <= time.time()
    ):
        return EtatConnexion(etape="anonyme")
    utilisateur = await _utilisateur(ctx, login)
    if utilisateur is None:
        request.session.clear()
        return EtatConnexion(etape="anonyme")
    return EtatConnexion(
        etape=donnees["etape"],
        login=login,
        second_facteur_configure=utilisateur.totp_chiffre is not None,
        expire_le=datetime.fromtimestamp(expire, UTC),
    )


@routeur.post(
    "/second-facteur/inscription",
    summary="Créer le secret du second facteur (première connexion)",
)
async def inscription(request: Request, ctx: CtxDep) -> Inscription2FA:
    login = _login_en_attente(request)
    utilisateur = await _utilisateur(ctx, login)
    if utilisateur is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Compte non autorisé.")
    if utilisateur.totp_chiffre is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Un second facteur est déjà enregistré ; un administrateur peut le réinitialiser.",
        )
    secret = ctx.coffre.nouveau_secret()
    request.session["totp_en_attente"] = ctx.coffre.chiffrer(secret)
    return Inscription2FA(uri=ctx.coffre.uri(secret, login), secret=secret)


@routeur.post("/second-facteur", summary="Valider le code du second facteur")
async def second_facteur(request: Request, corps: Code2FA, ctx: CtxDep) -> EtatConnexion:
    login = _login_en_attente(request)
    async with ctx.fabrique() as bd, bd.begin():
        echecs = await bd.scalar(
            select(func.count()).where(
                Audit.organisation_id == ctx.organisation_id,
                Audit.login == login,
                Audit.action == ACTION_SECOND_FACTEUR,
                Audit.resultat == "REFUSEE",
                Audit.cree_le > func.now() - FENETRE_ESSAIS,
            )
        )
        if (echecs or 0) >= ESSAIS_SECOND_FACTEUR_MAX:
            request.session.clear()
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "Trop de codes faux : réessayez dans quinze minutes.",
            )
        utilisateur = await bd.scalar(
            select(Utilisateur)
            .where(
                Utilisateur.organisation_id == ctx.organisation_id,
                Utilisateur.login == login,
                Utilisateur.actif.is_(True),
            )
            .with_for_update()
        )
        if utilisateur is None:
            request.session.clear()
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Compte non autorisé.")
        en_attente = request.session.get("totp_en_attente")
        chiffre = utilisateur.totp_chiffre or (en_attente if isinstance(en_attente, str) else None)
        secret = ctx.coffre.dechiffrer(chiffre) if chiffre else None
        if secret is None or not ctx.coffre.verifier(secret, corps.code):
            await auditer(bd, ctx.organisation_id, login, ACTION_SECOND_FACTEUR, resultat="REFUSEE")
            echec = True
        else:
            maintenant = datetime.now(UTC)
            if utilisateur.totp_chiffre is None:
                utilisateur.totp_chiffre = chiffre
                utilisateur.totp_active_le = maintenant
            utilisateur.derniere_connexion = maintenant
            await auditer(bd, ctx.organisation_id, login, ACTION_SECOND_FACTEUR)
            echec = False
    if echec:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Code incorrect ou expiré.")
    duree = ctx.configuration.api_duree_session_minutes * 60
    request.session.clear()
    expire = int(time.time()) + duree
    request.session.update({"login": login, "etape": ETAPE_CONNECTE, "expire": expire})
    return EtatConnexion(
        etape="connecte",
        login=login,
        second_facteur_configure=True,
        expire_le=datetime.fromtimestamp(expire, UTC),
    )


@routeur.post("/deconnexion", status_code=204, summary="Se déconnecter")
async def deconnexion(request: Request, ctx: CtxDep) -> Response:
    login = request.session.get("login")
    request.session.clear()
    if isinstance(login, str):
        await auditer_seul(ctx, login, "auth.deconnexion")
    return Response(status_code=204)


@routeur.get("/moi", summary="Utilisateur connecté")
async def moi(connecte: ConnecteDep) -> Moi:
    return Moi(login=connecte.login, role=connecte.role, categories=list(connecte.categories))
