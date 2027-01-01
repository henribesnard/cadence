"""Routes de connexion : GitHub, second facteur TOTP, déconnexion (`spec` § 2.10).

Parcours : `GET /auth/connexion` → GitHub → `GET /auth/rappel` (liste blanche vérifiée) →
`POST /auth/second-facteur` (code TOTP ; à la première connexion, `POST
/auth/second-facteur/inscription` fournit le secret à enregistrer) → session courte.
Chaque étape, réussie ou refusée, est consignée dans le journal d'audit.

Correction n° 1 (recette n° 1) :

- le compte est rattaché à l'**identifiant numérique** GitHub dès la première connexion
  (le login peut changer ou être réattribué) ;
- le compteur des codes faux est lu **sous le verrou** de la ligne `utilisateur`
  (`SELECT … FOR UPDATE`) : des requêtes parallèles sont sérialisées et au plus cinq codes
  faux sont évalués par fenêtre de quinze minutes ;
- un code TOTP ne sert qu'une fois (dernier pas accepté mémorisé) ;
- la déconnexion incrémente la génération de session du compte : toute copie du cookie est
  révoquée côté serveur ;
- une connexion refusée ou abandonnée n'efface plus une session ouverte (un lien tiers vers
  `/auth/connexion` ou `/auth/rappel` ne déconnecte personne).
"""

import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from urllib.parse import urlencode, urlsplit

from fastapi import APIRouter, HTTPException, Query, Request, status
from fastapi.responses import RedirectResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from cadence.api.contexte import (
    DUREE_ETAPE_SECOND_FACTEUR,
    ETAPE_SECOND_FACTEUR,
    Connecte,
    ConnecteDep,
    Contexte,
    CtxDep,
    auditer,
    auditer_seul,
    fin_absolue,
    ouvrir_session,
    prolonger_session,
    verifier_session,
)
from cadence.api.identite import Identite, IdentiteRefusee
from cadence.api.schemas import CodeSaisi
from cadence.persistance.modeles import Audit, Utilisateur

ESSAIS_SECOND_FACTEUR_MAX = 5
"""Codes faux acceptés par compte sur `FENETRE_ESSAIS` avant refus systématique."""
FENETRE_ESSAIS = timedelta(minutes=15)
SUITE_MAX = 500
NOMS_DU_POSTE = frozenset({"localhost", "127.0.0.1"})
ACTION_SECOND_FACTEUR = "auth.second_facteur"
EN_TETE_ESSAIS_RESTANTS = "X-Cadence-Essais-Restants"
"""Codes faux encore admis dans la fenêtre, après un refus (lu par l'écran de connexion)."""


def _message_code_refuse(restants: int) -> str:
    if restants == 0:
        return "Code incorrect ou expiré. Plus aucun essai : réessayez dans quinze minutes."
    essais = "essai" if restants == 1 else "essais"
    return f"Code incorrect ou expiré. Il vous reste {restants} {essais} sur quinze minutes."


routeur = APIRouter(prefix="/auth", tags=["authentification"])


class EtatConnexion(BaseModel):
    etape: Literal["anonyme", "second_facteur", "connecte"]
    login: str | None = None
    second_facteur_configure: bool | None = None
    expire_le: datetime | None = None
    horloge: datetime | None = Field(
        default=None,
        description="Heure du serveur : l'interface en déduit le temps restant, même si "
        "l'horloge du poste est décalée.",
    )
    fin_max_le: datetime | None = Field(
        default=None,
        description="Fin de la session quelle que soit l'activité ; `null` si elle ne peut "
        "pas être prolongée.",
    )


class Inscription2FA(BaseModel):
    uri: str = Field(description="URI otpauth:// à scanner dans une application TOTP.")
    secret: str = Field(description="Même secret, à saisir à la main si besoin.")


class Code2FA(BaseModel):
    code: CodeSaisi


class Moi(BaseModel):
    login: str
    role: str
    categories: list[str]
    suivi_technique: str | None = Field(
        default=None,
        description="Chemin de l'interface de Temporal sur ce serveur ; `null` si elle n'est pas "
        "servie, ou si le compte n'est pas administrateur.",
    )


def _etat_connecte(request: Request, ctx: Contexte, login: str, expire: float) -> EtatConnexion:
    fin = fin_absolue(request.session, ctx.configuration)
    return EtatConnexion(
        etape="connecte",
        login=login,
        second_facteur_configure=True,
        expire_le=datetime.fromtimestamp(expire, UTC),
        horloge=datetime.now(UTC),
        fin_max_le=datetime.fromtimestamp(fin, UTC) if fin is not None else None,
    )


def url_tableau(ctx: Contexte, chemin: str, **recherche: str | None) -> str:
    parametres = urlencode({n: v for n, v in recherche.items() if v is not None})
    suite = f"?{parametres}" if parametres else ""
    return ctx.configuration.dashboard_url.rstrip("/") + chemin + suite


def ecran_demande(suite: str | None) -> str | None:
    """Écran à rouvrir après la connexion : un chemin de l'interface, jamais un autre site. Court :
    il attend le retour de GitHub dans le cookie de session."""
    if (
        suite is None
        or len(suite) > SUITE_MAX
        or not suite.startswith("/")
        or suite.startswith("//")
        or "\\" in suite
        or not suite.isprintable()
    ):
        return None
    return suite


def _adresse_reglee(request: Request, ctx: Contexte) -> str | None:
    """Le même départ, à l'adresse réglée, si ce poste est ouvert sous un autre de ses noms
    (`127.0.0.1` pour `localhost`, RP-9) : GitHub refuserait un retour qu'il ne connaît pas, et
    le cookie de session serait posé pour l'autre nom."""
    regle = urlsplit(ctx.configuration.dashboard_url)
    depart = request.url_for("connexion")
    if depart.hostname == regle.hostname or not {depart.hostname, regle.hostname} <= NOMS_DU_POSTE:
        return None
    # Autre port : l'API est appelée directement, son adresse de retour est réglée à part.
    if depart.port != regle.port:
        return None
    adresse = depart.replace(hostname=regle.hostname)
    suite = ecran_demande(request.query_params.get("suite"))
    return str(adresse.include_query_params(suite=suite) if suite else adresse)


async def _par_identite(bd: AsyncSession, ctx: Contexte, identite: Identite) -> Utilisateur | None:
    """Compte autorisé correspondant à l'identité GitHub, rattaché si c'est la première fois.

    Un compte déjà rattaché n'est retrouvé que par son identifiant numérique ; un compte pas
    encore rattaché l'est par son login (sans tenir compte de la casse, comme GitHub).
    """
    utilisateur = await bd.scalar(
        select(Utilisateur)
        .where(
            Utilisateur.organisation_id == ctx.organisation_id,
            Utilisateur.actif.is_(True),
            or_(
                Utilisateur.github_id == identite.github_id,
                (Utilisateur.github_id.is_(None))
                & (func.lower(Utilisateur.login) == identite.login.lower()),
            ),
        )
        .order_by(Utilisateur.github_id.is_(None))  # le rattachement existant d'abord
        .limit(1)
        .with_for_update()
    )
    if utilisateur is not None and utilisateur.github_id is None:
        utilisateur.github_id = identite.github_id
    return utilisateur


async def _par_id(ctx: Contexte, utilisateur_id: uuid.UUID) -> Utilisateur | None:
    async with ctx.fabrique() as bd:
        return await bd.scalar(
            select(Utilisateur).where(
                Utilisateur.organisation_id == ctx.organisation_id,
                Utilisateur.id == utilisateur_id,
                Utilisateur.actif.is_(True),
            )
        )


@dataclass(frozen=True)
class _EnAttente:
    utilisateur_id: uuid.UUID
    login: str
    expire: float


def lire_attente(donnees: dict[str, object]) -> _EnAttente | None:
    expire, login = donnees.get("expire"), donnees.get("login")
    try:
        utilisateur_id = uuid.UUID(str(donnees.get("uid")))
    except ValueError:
        return None
    if (
        donnees.get("etape") != ETAPE_SECOND_FACTEUR
        or not isinstance(login, str)
        or not isinstance(expire, int | float)
        or expire <= time.time()
    ):
        return None
    return _EnAttente(utilisateur_id, login, expire)


def _en_attente(request: Request) -> _EnAttente:
    """Session à l'étape du second facteur, non expirée ; sinon 401."""
    attente = lire_attente(dict(request.session))
    if attente is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, "Connexion GitHub requise avant le second facteur."
        )
    return attente


@routeur.get("/connexion", summary="Démarrer la connexion par GitHub")
async def connexion(
    request: Request,
    ctx: CtxDep,
    suite: Annotated[
        str | None, Query(description="Écran de l'interface à rouvrir une fois connecté")
    ] = None,
) -> Response:
    if (adresse := _adresse_reglee(request, ctx)) is not None:
        return RedirectResponse(adresse, 303)
    # La session en place n'est pas effacée : seul un rappel réussi la remplace.
    if ecran := ecran_demande(suite):
        request.session["suite"] = ecran
    else:
        request.session.pop("suite", None)
    return await ctx.identite.rediriger(request, str(request.url_for("rappel")))


@routeur.get("/rappel", name="rappel", summary="Retour de GitHub", include_in_schema=False)
async def rappel(request: Request, ctx: CtxDep) -> RedirectResponse:
    suite = request.session.pop("suite", None)
    try:
        identite = await ctx.identite.identite(request)
    except IdentiteRefusee as refus:
        await auditer_seul(
            ctx, "inconnu", "auth.connexion", resultat="REFUSEE", donnees={"motif": str(refus)}
        )
        return RedirectResponse(url_tableau(ctx, "/connexion", erreur=refus.code, suite=suite), 303)
    async with ctx.fabrique() as bd, bd.begin():
        utilisateur = await _par_identite(bd, ctx, identite)
        if utilisateur is None:
            await auditer(
                bd,
                ctx.organisation_id,
                identite.login,
                "auth.connexion",
                resultat="REFUSEE",
                donnees={"motif": "compte hors liste blanche", "github_id": identite.github_id},
            )
        else:
            await auditer(
                bd,
                ctx.organisation_id,
                utilisateur.login,
                "auth.connexion",
                donnees={"github_id": identite.github_id},
            )
    if utilisateur is None:
        return RedirectResponse(
            url_tableau(ctx, "/connexion", erreur="non-autorise", suite=suite), 303
        )
    request.session.clear()
    request.session.update(
        {
            "uid": str(utilisateur.id),
            "login": utilisateur.login,
            "etape": ETAPE_SECOND_FACTEUR,
            "expire": int(time.time()) + DUREE_ETAPE_SECOND_FACTEUR,
        }
    )
    return RedirectResponse(url_tableau(ctx, "/connexion/second-facteur", suite=suite), 303)


@routeur.get("/etat", summary="État de la connexion en cours")
async def etat(request: Request, ctx: CtxDep) -> EtatConnexion:
    donnees = dict(request.session)
    connecte = await verifier_session(ctx, donnees)
    if connecte is not None:
        return _etat_connecte(request, ctx, connecte.login, connecte.expire)
    attente = lire_attente(donnees)
    if attente is None:
        return EtatConnexion(etape="anonyme")
    utilisateur = await _par_id(ctx, attente.utilisateur_id)
    if utilisateur is None:
        return EtatConnexion(etape="anonyme")
    return EtatConnexion(
        etape="second_facteur",
        login=utilisateur.login,
        second_facteur_configure=utilisateur.totp_chiffre is not None,
        expire_le=datetime.fromtimestamp(attente.expire, UTC),
    )


@routeur.post(
    "/second-facteur/inscription",
    summary="Créer le secret du second facteur (première connexion)",
)
async def inscription(request: Request, ctx: CtxDep) -> Inscription2FA:
    attente = _en_attente(request)
    utilisateur = await _par_id(ctx, attente.utilisateur_id)
    if utilisateur is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Compte non autorisé.")
    if utilisateur.totp_chiffre is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Un second facteur est déjà enregistré ; un administrateur peut le réinitialiser.",
        )
    secret = ctx.coffre.nouveau_secret()
    request.session["totp_en_attente"] = ctx.coffre.chiffrer(secret)
    return Inscription2FA(uri=ctx.coffre.uri(secret, utilisateur.login), secret=secret)


async def evaluer_code(
    bd: AsyncSession,
    ctx: Contexte,
    utilisateur: Utilisateur,
    code: str,
    *,
    chiffre: str | None = None,
    pour: str | None = None,
) -> int | None:
    """Essaie un code sur un compte **verrouillé** par l'appelant et consigne l'essai : `None` s'il
    est bon, sinon le nombre d'essais restants. `chiffre` : secret pas encore enregistré. `pour` :
    action confirmée par ce code, hors connexion ; les essais comptent ensemble."""
    echecs = await bd.scalar(
        select(func.count()).where(
            Audit.organisation_id == ctx.organisation_id,
            Audit.login == utilisateur.login,
            Audit.action == ACTION_SECOND_FACTEUR,
            Audit.resultat == "REFUSEE",
            Audit.cree_le > func.now() - FENETRE_ESSAIS,
        )
    )
    if (echecs or 0) >= ESSAIS_SECOND_FACTEUR_MAX:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Trop de codes faux : réessayez dans quinze minutes.",
        )
    chiffre = utilisateur.totp_chiffre or chiffre
    secret = ctx.coffre.dechiffrer(chiffre) if chiffre else None
    pas = ctx.coffre.verifier(secret, code) if secret is not None else None
    rejoue = pas is not None and pas <= (utilisateur.totp_dernier_pas or -1)
    donnees = {"pour": pour} if pour is not None else {}
    if pas is None or rejoue:
        await auditer(
            bd,
            ctx.organisation_id,
            utilisateur.login,
            ACTION_SECOND_FACTEUR,
            resultat="REFUSEE",
            donnees=donnees | ({"motif": "code déjà utilisé"} if rejoue else {}),
        )
        return max(ESSAIS_SECOND_FACTEUR_MAX - (echecs or 0) - 1, 0)
    if utilisateur.totp_chiffre is None:
        utilisateur.totp_chiffre = chiffre
        utilisateur.totp_active_le = datetime.now(UTC)
    utilisateur.totp_dernier_pas = pas
    await auditer(
        bd, ctx.organisation_id, utilisateur.login, ACTION_SECOND_FACTEUR, donnees=donnees
    )
    return None


CODE_ABSENT = "Cette action demande le code à 6 chiffres de votre application."


async def confirmer_par_code(
    ctx: Contexte, connecte: Connecte, code: str | None, pour: str
) -> None:
    """Redemande le second facteur avant une action à effet, dans sa propre transaction : un code
    ne sert qu'une fois, même si l'action échoue ensuite. 403, jamais 401 : la session reste."""
    if code is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, CODE_ABSENT)
    async with ctx.fabrique() as bd, bd.begin():
        utilisateur = await bd.get(Utilisateur, connecte.id, with_for_update=True)
        if utilisateur is None or not utilisateur.actif or utilisateur.totp_chiffre is None:
            raise HTTPException(status.HTTP_403_FORBIDDEN, CODE_ABSENT)
        restants = await evaluer_code(bd, ctx, utilisateur, code, pour=pour)
    if restants is not None:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            _message_code_refuse(restants)
            + (" Un code qui a déjà servi est refusé : attendez le suivant." if restants else ""),
            headers={EN_TETE_ESSAIS_RESTANTS: str(restants)},
        )


@routeur.post("/second-facteur", summary="Valider le code du second facteur")
async def second_facteur(request: Request, corps: Code2FA, ctx: CtxDep) -> EtatConnexion:
    attente = _en_attente(request)
    async with ctx.fabrique() as bd, bd.begin():
        # Verrou d'abord : les essais d'un même compte sont évalués un par un, et chacun voit
        # les échecs consignés (validés) par les précédents.
        utilisateur = await bd.scalar(
            select(Utilisateur)
            .where(
                Utilisateur.organisation_id == ctx.organisation_id,
                Utilisateur.id == attente.utilisateur_id,
                Utilisateur.actif.is_(True),
            )
            .with_for_update()
        )
        if utilisateur is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Compte non autorisé.")
        en_attente = request.session.get("totp_en_attente")
        restants = await evaluer_code(
            bd,
            ctx,
            utilisateur,
            corps.code,
            chiffre=en_attente if isinstance(en_attente, str) else None,
        )
        if restants is None:
            utilisateur.derniere_connexion = datetime.now(UTC)
    if restants is not None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            _message_code_refuse(restants),
            headers={EN_TETE_ESSAIS_RESTANTS: str(restants)},
        )
    expire = ouvrir_session(request.session, utilisateur, ctx.configuration)
    return _etat_connecte(request, ctx, utilisateur.login, expire)


@routeur.post("/prolonger", summary="Prolonger la session de l'interface")
async def prolonger(request: Request, ctx: CtxDep, connecte: ConnecteDep) -> EtatConnexion:
    """Appelée par l'interface quand l'utilisateur agit (clic, frappe), jamais par ses
    rafraîchissements automatiques : un écran laissé ouvert expire. L'expiration est
    repoussée sans dépasser la durée maximale comptée depuis la connexion."""
    expire = prolonger_session(request.session, ctx.configuration)
    return _etat_connecte(request, ctx, connecte.login, expire)


@routeur.post("/deconnexion", status_code=204, summary="Se déconnecter")
async def deconnexion(request: Request, ctx: CtxDep) -> Response:
    """Révoque côté serveur toutes les sessions du compte (génération incrémentée), puis
    efface le cookie. Protégée contre la falsification de requête (`SameSite=Lax` et
    contrôle de l'origine des requêtes qui modifient)."""
    connecte = await verifier_session(ctx, dict(request.session))
    request.session.clear()
    if connecte is not None:
        async with ctx.fabrique() as bd, bd.begin():
            utilisateur = await bd.get(Utilisateur, connecte.id, with_for_update=True)
            if utilisateur is not None:
                utilisateur.generation_session += 1
            await auditer(bd, ctx.organisation_id, connecte.login, "auth.deconnexion")
    return Response(status_code=204)


@routeur.get("/moi", summary="Utilisateur connecté")
async def moi(connecte: ConnecteDep, ctx: CtxDep) -> Moi:
    return Moi(
        login=connecte.login,
        role=connecte.role,
        categories=list(connecte.categories),
        suivi_technique=ctx.configuration.suivi_technique if connecte.est_admin else None,
    )
