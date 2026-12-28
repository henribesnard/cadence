"""Contexte de l'API et dépendances FastAPI : base, utilisateur connecté, rôles, audit.

Session de l'interface (`spec` § 2.10, authentification forte) : un cookie signé
(`SessionMiddleware` de Starlette, itsdangerous) porte le login, l'étape de connexion et
l'heure d'expiration. Une requête n'est acceptée que si :

1. la connexion GitHub **et** le second facteur ont réussi (`etape == "connecte"`) ;
2. la session n'a pas expiré : `CADENCE_API_DUREE_SESSION_MINUTES` sans activité, et au plus
   `CADENCE_API_DUREE_SESSION_MAX_MINUTES` depuis la connexion (ADR 0014 § 9) ;
3. le compte est toujours dans la liste blanche (`utilisateur.actif`), relu à chaque requête :
   retirer un compte coupe ses sessions ouvertes.
"""

import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field
from typing import Annotated, Any

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cadence.adaptateurs.taux_change import Taux, lire_taux
from cadence.adaptateurs.verification_acces import VerificateurAcces, VerificateurHttp
from cadence.api.identite import Coffre2FA, FournisseurIdentite
from cadence.api.pilote import Pilote
from cadence.config import Configuration
from cadence.passerelle.client import Passerelle
from cadence.passerelle.inference import Inference
from cadence.passerelle.servis import DerniersServis
from cadence.persistance.coffre import Coffre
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
    coffre_secrets: Coffre | None = None
    """Coffre des clés et jetons saisis (`CADENCE_COFFRE_CLE`) ; absent : saisie refusée."""
    verificateur: VerificateurAcces = field(default_factory=VerificateurHttp)
    """Test de validité des accès (adaptateur, seul à connaître les fournisseurs)."""
    taux: Callable[[], Awaitable[tuple[Taux, ...]]] = lire_taux
    """Taux de change proposés pour les tarifs publiés dans une autre devise (session 34)."""
    passerelle: Passerelle | None = None
    """Passerelle LLM (clés virtuelles) de l'assistant ; absente : pas de texte libre."""
    inference: Inference | None = None
    servis: DerniersServis = field(default_factory=DerniersServis)
    """Dernière liste des modèles servis : les écrans n'attendent pas une passerelle gelée."""
    flux_ouverts: dict[uuid.UUID, int] = field(default_factory=dict)
    """Flux SSE ouverts par compte dans ce processus (plafond, `routes.journal`)."""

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
    expire: float = 0.0
    """Fin de la session (horodatage Unix)."""
    par_assistant: bool = False
    """Action confirmée par lui dans le dialogue, préparée par l'assistant (session 33)."""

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

    Une route peut valider plus tôt (`await bd.commit()`) pour consigner l'action avant de la
    signaler au pilotage, qui relit la base (RG-11) ; une erreur annule ce qui n'est pas
    encore validé.
    """
    async with ctx.fabrique() as bd:
        yield bd
        await bd.commit()


BdDep = Annotated[AsyncSession, Depends(base, scope="function")]

NON_AUTHENTIFIE = HTTPException(
    status.HTTP_401_UNAUTHORIZED, "Authentification requise : connectez-vous."
)


@dataclass(frozen=True)
class SessionSignee:
    """Contenu d'une session connectée, lu dans le cookie signé."""

    utilisateur_id: uuid.UUID
    generation: int
    expire: float


def session_valide(
    donnees: dict[str, Any], maintenant: float | None = None
) -> SessionSignee | None:
    """Session connectée et non expirée, sinon `None` (la base n'est pas consultée ici)."""
    maintenant = time.time() if maintenant is None else maintenant
    expire = donnees.get("expire")
    generation = donnees.get("gen")
    try:
        utilisateur_id = uuid.UUID(str(donnees.get("uid")))
    except ValueError:
        return None
    if (
        donnees.get("etape") != ETAPE_CONNECTE
        or type(generation) is not int
        or not isinstance(expire, int | float)
        or expire <= maintenant
    ):
        return None
    return SessionSignee(utilisateur_id, generation, expire)


def _limite(configuration: Configuration, debut: int, maintenant: int) -> int:
    """Expiration d'une session active maintenant, bornée par sa durée maximale."""
    return min(
        maintenant + configuration.api_duree_session_minutes * 60,
        debut + configuration.api_duree_session_max_minutes * 60,
    )


def fin_absolue(donnees: dict[str, Any], configuration: Configuration) -> int | None:
    """Fin de la session quelle que soit l'activité ; `None` si elle ne se prolonge pas
    (cookie d'avant cette règle, sans heure de connexion)."""
    debut = donnees.get("debut")
    if type(debut) is not int:
        return None
    return debut + configuration.api_duree_session_max_minutes * 60


def prolonger_session(donnees: dict[str, Any], configuration: Configuration) -> int:
    """Repousse l'expiration d'une session **déjà vérifiée** ; rend la nouvelle.

    Écrire dans la session suffit : `SessionMiddleware` signe et renvoie alors le cookie.
    """
    expire, debut = int(donnees["expire"]), donnees.get("debut")
    if type(debut) is int:
        nouvelle = _limite(configuration, debut, int(time.time()))
        if nouvelle > expire:
            donnees["expire"] = expire = nouvelle
    return expire


def ouvrir_session(
    donnees: dict[str, Any], utilisateur: Utilisateur, configuration: Configuration
) -> int:
    """Remplace le contenu de la session par une session connectée ; rend son expiration."""
    debut = int(time.time())
    expire = _limite(configuration, debut, debut)
    donnees.clear()
    donnees.update(
        {
            "uid": str(utilisateur.id),
            "gen": utilisateur.generation_session,
            "etape": ETAPE_CONNECTE,
            "debut": debut,
            "expire": expire,
        }
    )
    return expire


async def verifier_session(ctx: Contexte, donnees: dict[str, Any]) -> Connecte | None:
    """Utilisateur d'une session encore valable, relu en base, sinon `None`.

    Valable = connectée, non expirée, compte autorisé (`actif`) et génération inchangée :
    une déconnexion ou un retrait révoque toutes les copies du cookie. Appelée à chaque
    requête et, pendant un flux SSE, avant chaque lecture du journal.
    """
    session = session_valide(donnees)
    if session is None:
        return None
    async with ctx.fabrique() as bd:
        utilisateur = await bd.scalar(
            select(Utilisateur).where(
                Utilisateur.organisation_id == ctx.organisation_id,
                Utilisateur.id == session.utilisateur_id,
                Utilisateur.actif.is_(True),
                Utilisateur.generation_session == session.generation,
            )
        )
    if utilisateur is None:
        return None
    return Connecte(
        utilisateur.id,
        utilisateur.login,
        utilisateur.role,
        tuple(utilisateur.categories),
        session.expire,
    )


async def utilisateur_connecte(request: Request, ctx: CtxDep) -> Connecte:
    connecte = await verifier_session(ctx, dict(request.session))
    if connecte is None:
        # Pas d'effacement : une connexion en cours (étape du second facteur) reste valable.
        raise NON_AUTHENTIFIE
    return connecte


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
