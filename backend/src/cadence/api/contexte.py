"""Contexte de l'API et dépendances FastAPI : base, utilisateur connecté, rôles, audit.

Session de l'interface (`spec` § 2.10, authentification forte) : un cookie signé
(`SessionMiddleware` de Starlette, itsdangerous) porte le login, l'étape de connexion et
l'heure d'expiration. Une requête n'est acceptée que si :

1. la connexion GitHub **et** le second facteur ont réussi (`etape == "connecte"`) ;
2. la session n'a pas expiré (durée courte, `CADENCE_API_DUREE_SESSION_MINUTES`) ;
3. le compte est toujours dans la liste blanche (`utilisateur.actif`), relu à chaque requête :
   retirer un compte coupe ses sessions ouvertes.
"""

import time
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cadence.api.identite import Coffre2FA, FournisseurIdentite
from cadence.api.pilote import Pilote
from cadence.config import Configuration
from cadence.persistance.modeles import Audit, Utilisateur

ETAPE_SECOND_FACTEUR = "second_facteur"
ETAPE_CONNECTE = "connecte"
DUREE_ETAPE_SECOND_FACTEUR = 5 * 60
"""Secondes laissées pour saisir le code après la connexion GitHub."""


@dataclass
class Contexte:
    configuration: Configuration
    organisation_id: uuid.UUID
    fabrique: async_sessionmaker[AsyncSession]
    pilote: Pilote
    identite: FournisseurIdentite
    coffre: Coffre2FA

    @property
    def valeurs_secretes(self) -> tuple[str, ...]:
        return self.configuration.valeurs_secretes()


@dataclass(frozen=True)
class Connecte:
    """Utilisateur authentifié (GitHub + second facteur), relu en base."""

    id: uuid.UUID
    login: str
    role: str
    categories: tuple[str, ...]

    @property
    def est_admin(self) -> bool:
        return self.role == "ADMIN"

    @property
    def acteur(self) -> str:
        """Acteur des événements et des décisions : `humain:<login>`."""
        return f"humain:{self.login}"


def contexte(request: Request) -> Contexte:
    ctx: Contexte = request.app.state.contexte
    return ctx


CtxDep = Annotated[Contexte, Depends(contexte)]


async def base(ctx: CtxDep) -> AsyncIterator[AsyncSession]:
    """Session ORM d'une requête, validée **avant** l'envoi de la réponse si tout a réussi.

    Une route peut valider plus tôt (`await bd.commit()`) pour consigner l'action avant de
    la transmettre au pilotage (RG-11) ; une erreur annule ce qui n'est pas encore validé.
    """
    async with ctx.fabrique() as bd:
        yield bd
        await bd.commit()


BdDep = Annotated[AsyncSession, Depends(base, scope="function")]

NON_AUTHENTIFIE = HTTPException(
    status.HTTP_401_UNAUTHORIZED, "Authentification requise : connectez-vous."
)


def session_valide(donnees: dict[str, Any], maintenant: float | None = None) -> str | None:
    """Login d'une session connectée et non expirée, sinon `None`."""
    maintenant = time.time() if maintenant is None else maintenant
    login = donnees.get("login")
    expire = donnees.get("expire")
    if (
        donnees.get("etape") != ETAPE_CONNECTE
        or not isinstance(login, str)
        or not isinstance(expire, int | float)
        or expire <= maintenant
    ):
        return None
    return login


async def utilisateur_connecte(request: Request, ctx: CtxDep) -> Connecte:
    login = session_valide(dict(request.session))
    if login is None:
        # Pas d'effacement : une connexion en cours (étape du second facteur) reste valable.
        raise NON_AUTHENTIFIE
    async with ctx.fabrique() as bd:
        utilisateur = await bd.scalar(
            select(Utilisateur).where(
                Utilisateur.organisation_id == ctx.organisation_id,
                Utilisateur.login == login,
                Utilisateur.actif.is_(True),
            )
        )
    if utilisateur is None:
        request.session.clear()
        raise NON_AUTHENTIFIE
    return Connecte(
        utilisateur.id, utilisateur.login, utilisateur.role, tuple(utilisateur.categories)
    )


ConnecteDep = Annotated[Connecte, Depends(utilisateur_connecte)]


def action_de(request: Request) -> str:
    """Nom d'action d'audit d'une requête : méthode et chemin gabarit (sans identifiant)."""
    route = request.scope.get("route")
    chemin = getattr(route, "path", request.url.path)
    return f"{request.method} {chemin}"


async def administrateur(request: Request, connecte: ConnecteDep, ctx: CtxDep) -> Connecte:
    if not connecte.est_admin:
        await auditer_seul(
            ctx,
            connecte.login,
            action_de(request),
            resultat="REFUSEE",
            donnees={"motif": "rôle insuffisant"},
        )
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Action réservée aux administrateurs du projet."
        )
    return connecte


AdminDep = Annotated[Connecte, Depends(administrateur)]


async def auditer(
    bd: AsyncSession,
    organisation_id: uuid.UUID,
    login: str,
    action: str,
    *,
    resultat: str = "ACCEPTEE",
    projet_id: uuid.UUID | None = None,
    cible: str | None = None,
    donnees: dict[str, Any] | None = None,
) -> None:
    """Ajoute une ligne au journal d'audit (dans la transaction de l'action)."""
    bd.add(
        Audit(
            organisation_id=organisation_id,
            login=login,
            action=action,
            resultat=resultat,
            projet_id=projet_id,
            cible=cible,
            donnees=donnees or {},
        )
    )
    await bd.flush()


async def auditer_seul(ctx: Contexte, login: str, action: str, **options: Any) -> None:
    """Audit dans sa propre transaction (refus : l'action elle-même n'a pas lieu)."""
    async with ctx.fabrique() as bd, bd.begin():
        await auditer(bd, ctx.organisation_id, login, action, **options)
