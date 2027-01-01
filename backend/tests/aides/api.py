"""Aides des tests de l'API : configuration, pilote en mémoire, identité factice, connexion.

- `FauxPilote` enregistre les signaux et réponses transmis (les tests de contrat vérifient
  ce que l'API demande au pilotage, pas le pilotage lui-même, testé par ailleurs) ;
- `FausseIdentite` remplace GitHub : `GET /auth/connexion?login=x` redirige vers
  `/auth/rappel?login=x`, qui authentifie `x` (`&id=n` fixe son identifiant numérique,
  `?refus=1` simule un refus de GitHub) ;
- `connecter` déroule le parcours complet : rappel, inscription TOTP, code.
"""

import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import httpx
import pyotp
from cryptography.fernet import Fernet
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from starlette.requests import Request
from starlette.responses import RedirectResponse, Response

from cadence.api.application import creer_application
from cadence.api.identite import Identite, IdentiteRefusee
from cadence.api.pilote import ApprobationRefusee, EtatEssai, PilotageInjoignable
from cadence.config import Configuration, charger_configuration
from cadence.github.faits import AccesApp, EtatControles, EtatVersion, VersionMain
from cadence.pilotage.escalade import ReponseRefusee
from cadence.pilotage.github import Accuse
from cadence.pilotage.mises_a_jour import SansConfirmation
from cadence.pilotage.types import (
    DecisionConsignee,
    DemandeApprobation,
    EntreeCloture,
    EntreeEssaiAcces,
    EntreePlanification,
    EntreeProjet,
    EntreeProtection,
    PlanApprouveResultat,
    RefProjet,
    ReponseEscalade,
)

CLE_CHIFFREMENT = Fernet.generate_key().decode()
CLE_SESSION = "cle-de-session-des-tests-" + "x" * 16
CLE_COFFRE = Fernet.generate_key().decode()


def configuration_api(
    environnement: dict[str, str], organisation_id: uuid.UUID, **valeurs: str
) -> Configuration:
    return charger_configuration(
        {
            **environnement,
            "CADENCE_ORGANISATION_ID": str(organisation_id),
            "CADENCE_API_CLE_SESSION": CLE_SESSION,
            "CADENCE_API_CLE_CHIFFREMENT": CLE_CHIFFREMENT,
            "CADENCE_COFFRE_CLE": CLE_COFFRE,
            "CADENCE_GITHUB_OAUTH_CLIENT_ID": "client-de-test",
            "CADENCE_GITHUB_OAUTH_CLIENT_SECRET": "secret-oauth-de-test-123456",
            "CADENCE_API_COOKIE_SECURISE": "false",
            "CADENCE_DASHBOARD_URL": "http://tableau.exemple.test",
            **valeurs,
        }
    )


@dataclass
class FauxPilote:
    appels: list[tuple[Any, ...]] = field(default_factory=list)
    en_cours: bool = True
    injoignable: bool = False
    """Temporal ne répond pas : toute demande lève `PilotageInjoignable`."""
    refus: str | None = None
    """Message de `ReponseRefusee` à lever à la prochaine réponse d'escalade."""

    sans_worker: bool = False
    """Temporal répond, le worker non : réponses et approbations restent sans confirmation."""

    def _appeler(self, *appel: Any) -> None:
        self.appels.append(appel)
        if self.injoignable:
            raise PilotageInjoignable

    async def joignable(self) -> bool:
        return not self.injoignable

    workflow: str | None = None
    """Workflow rendu pour « Suivi technique » ; `None` : Temporal n'en garde aucun."""

    async def workflow_a_suivre(
        self, projet_id: uuid.UUID, numero: str | None = None
    ) -> str | None:
        self._appeler("suivi", projet_id, numero)
        return self.workflow

    async def signaler_projet(self, projet_id: uuid.UUID, signal: str, *arguments: Any) -> bool:
        self._appeler("projet", projet_id, signal, *arguments)
        return self.en_cours

    async def signaler_session(
        self, projet_id: uuid.UUID, numero: str, signal: str, *arguments: Any
    ) -> bool:
        self._appeler("session", projet_id, numero, signal, *arguments)
        return self.en_cours

    async def repondre_escalade(
        self, projet_id: uuid.UUID, escalade_id: uuid.UUID, reponse: ReponseEscalade
    ) -> DecisionConsignee:
        self._appeler("reponse", projet_id, escalade_id, reponse)
        if self.sans_worker:
            raise SansConfirmation(acceptee=False)
        if self.refus is not None:
            raise ReponseRefusee(self.refus)
        return DecisionConsignee(
            escalade_id,
            "decisions/2026-12-08-essai.md",
            "c" * 40,
            reponse.choix or "",
            reponse.auteur,
        )

    async def transmettre_reponse(
        self, projet_id: uuid.UUID, escalade_id: uuid.UUID, reponse: ReponseEscalade
    ) -> bool:
        self._appeler("reponse_transmise", projet_id, escalade_id, reponse)
        return self.en_cours

    async def transmettre_approbation(
        self, projet_id: uuid.UUID, demande: DemandeApprobation
    ) -> bool:
        self._appeler("approbation_transmise", projet_id, demande)
        return self.en_cours

    async def arreter_travail(self, ref: RefProjet) -> None:
        self._appeler("archivage", ref)

    async def demarrer_projet(self, entree: EntreeProjet) -> bool:
        self._appeler("demarrage", entree)
        return True

    refus_tag: str | None = None
    """Motif de refus rendu par la prochaine vérification d'un nom de tag."""

    async def demarrer_cloture(self, entree: EntreeCloture) -> bool:
        self._appeler("cloture", entree)
        return True

    async def verifier_tag(self, projet_id: uuid.UUID, nom: str) -> str | None:
        self._appeler("verification_tag", projet_id, nom)
        return self.refus_tag

    async def recevoir_livraison(self, entetes: dict[str, str], corps: bytes) -> Accuse:
        self._appeler("livraison", entetes.get("x-github-delivery"), corps)
        return Accuse(202, "livraison prise en charge")

    essai: EtatEssai = EtatEssai.AUCUN
    """Où en est l'essai d'un accès par abonnement (session 30)."""

    async def demarrer_essai_acces(self, entree: EntreeEssaiAcces) -> bool:
        self._appeler("essai", entree)
        if self.essai is EtatEssai.EN_COURS:
            return False
        self.essai = EtatEssai.EN_COURS
        return True

    veille: EtatEssai = EtatEssai.AUCUN
    """Où en est la vérification des modèles demandée (session 32)."""

    async def demarrer_veille(self, organisation_id: uuid.UUID) -> bool:
        self._appeler("veille", organisation_id)
        if self.veille is EtatEssai.EN_COURS:
            return False
        self.veille = EtatEssai.EN_COURS
        return True

    async def synchroniser_passerelle(self) -> bool:
        self._appeler("synchro")
        return True

    async def etat_veille(self, organisation_id: uuid.UUID) -> EtatEssai:
        if self.injoignable:
            raise PilotageInjoignable
        return self.veille

    async def etat_essai_acces(self, acces_id: uuid.UUID) -> EtatEssai:
        if self.injoignable:
            raise PilotageInjoignable
        return self.essai

    acces: tuple[AccesApp, ...] | None = ()
    """Accès des Apps au dépôt demandé (RP-1) ; `None` : le worker ne répond pas."""

    async def acces_apps(self, depot: str) -> tuple[AccesApp, ...] | None:
        self._appeler("acces_apps", depot)
        return self.acces

    version: VersionMain | None = field(
        default_factory=lambda: VersionMain(
            EtatVersion.LUE,
            "a" * 40,
            datetime(2026, 12, 30, 9, tzinfo=UTC),
            "Spécification",
            EtatControles.PRETS,
        )
    )
    """`None` : le worker ne répond pas."""

    async def version_main(self, depot: str, chemin: str) -> VersionMain | None:
        self._appeler("version_main", depot, chemin)
        return self.version

    async def verifier_protection(self, entree: EntreeProtection) -> bool:
        self._appeler("protection", entree)
        return self.en_cours

    planification: PlanApprouveResultat | str | None = None
    """Réponse de la planification à `approuver_plan` : résultat, refus (texte) ou `None`
    (aucune planification en cours : approbation directe par l'API)."""

    async def demarrer_planification(self, entree: EntreePlanification) -> bool:
        self._appeler("planification", entree)
        return self.en_cours

    async def approuver_plan(
        self, projet_id: uuid.UUID, demande: DemandeApprobation
    ) -> PlanApprouveResultat | None:
        self._appeler("approbation", projet_id, demande)
        if self.sans_worker:
            raise SansConfirmation(acceptee=False)
        if isinstance(self.planification, str):
            raise ApprobationRefusee(self.planification)
        return self.planification


def identifiant_github(login: str) -> int:
    """Identifiant numérique factice et stable d'un login (essais)."""
    return int.from_bytes(login.lower().encode()[:6].ljust(6, b"_"), "big")


class FausseIdentite:
    async def rediriger(self, request: Request, url_rappel: str) -> Response:
        return RedirectResponse(f"{url_rappel}?{request.url.query}", 302)

    async def identite(self, request: Request) -> Identite:
        """`?login=x` (et `&id=n`, identifiant numérique ; par défaut dérivé du login)."""
        if refus := request.query_params.get("refus"):
            code = refus if refus in ("etat", "refus") else "github"
            raise IdentiteRefusee("connexion GitHub refusée (access_denied)", code)
        login = request.query_params["login"]
        github_id = int(request.query_params.get("id") or identifiant_github(login))
        return Identite(login, github_id)


def application_de_test(
    configuration: Configuration,
    fabrique: async_sessionmaker[AsyncSession],
    pilote: Any | None = None,
    verificateur: Any | None = None,
    passerelle: Any | None = None,
    inference: Any | None = None,
) -> FastAPI:
    return creer_application(
        configuration,
        pilote=pilote if pilote is not None else FauxPilote(),
        fabrique=fabrique,
        identite=FausseIdentite(),
        verificateur=verificateur,
        passerelle=passerelle,
        inference=inference,
    )


def client_http(application: FastAPI) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=application), base_url="http://api.exemple.test"
    )


async def connecter(client: httpx.AsyncClient, login: str, secret: str | None = None) -> str:
    """Connexion complète (GitHub factice + second facteur) ; rend le secret TOTP utilisé.

    Avec un secret déjà enregistré, le code est celui du pas suivant (accepté dans la
    fenêtre de ± 30 s) : le code courant a pu servir à la connexion précédente, et un code
    ne sert qu'une fois.
    """
    rappel = await client.get(f"/auth/rappel?login={login}")
    assert rappel.status_code == 303, rappel.text
    assert rappel.headers["location"].endswith("/connexion/second-facteur")
    decalage = 30 if secret is not None else 0
    if secret is None:
        inscription = await client.post("/auth/second-facteur/inscription")
        assert inscription.status_code == 200, inscription.text
        secret = inscription.json()["secret"]
    code = pyotp.TOTP(secret).at(time.time() + decalage)
    reponse = await client.post("/auth/second-facteur", json={"code": code})
    assert reponse.status_code == 200, reponse.text
    assert reponse.json()["etape"] == "connecte"
    return secret
