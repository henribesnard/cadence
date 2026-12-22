"""Connexion par GitHub (OAuth 2.0, Authlib) et second facteur TOTP (pyotp).

- `FournisseurIdentite` : redirige vers GitHub puis rend le login du compte authentifié.
  `FournisseurGitHub` le réalise avec le client Starlette d'Authlib (état `state` gardé dans la
  session signée, échange du code, lecture de `GET /user`). GitHub n'émet pas de jeton
  d'identité OIDC pour les applications OAuth : voir ADR 0014.
- Second facteur : secret TOTP (RFC 6238) généré par pyotp, chiffré par Fernet avant d'être
  écrit en base ; vérification avec une fenêtre d'un pas (± 30 s).
"""

import hmac
import time
from dataclasses import dataclass
from typing import Protocol

import pyotp
from authlib.integrations.base_client import MismatchingStateError
from authlib.integrations.starlette_client import OAuth, OAuthError
from cryptography.fernet import Fernet, InvalidToken
from starlette.requests import Request
from starlette.responses import Response

EMETTEUR_TOTP = "Cadence"
FENETRE_TOTP = 1
"""Pas de 30 s acceptés de part et d'autre de l'heure courante (dérive d'horloge)."""


@dataclass(frozen=True)
class Identite:
    """Compte GitHub authentifié : `github_id` est stable, `login` peut changer."""

    login: str
    github_id: int


class IdentiteRefusee(Exception):
    """Le fournisseur n'a pas authentifié l'utilisateur (refus, état invalide, erreur).

    `code` dit à l'écran de connexion quoi expliquer : `etat` (retour sans état OAuth valide :
    lien de retour rouvert, autre onglet, étape expirée), `refus` (autorisation refusée sur
    GitHub), `github` (tout autre échec).
    """

    def __init__(self, message: str, code: str = "github") -> None:
        super().__init__(message)
        self.code = code


class FournisseurIdentite(Protocol):
    async def rediriger(self, request: Request, url_rappel: str) -> Response:
        """Réponse de redirection vers la page de connexion du fournisseur."""
        ...

    async def identite(self, request: Request) -> Identite:
        """Au rappel : compte authentifié, ou `IdentiteRefusee`."""
        ...


class FournisseurGitHub:
    """Connexion par une application OAuth GitHub (portée minimale : aucune)."""

    def __init__(
        self,
        client_id: str,
        client_secret: str,
        url_site: str = "https://github.com",
        url_api: str = "https://api.github.com",
        client_kwargs: dict[str, object] | None = None,
    ) -> None:
        self.oauth = OAuth()
        self.oauth.register(
            name="github",
            client_id=client_id,
            client_secret=client_secret,
            authorize_url=f"{url_site.rstrip('/')}/login/oauth/authorize",
            access_token_url=f"{url_site.rstrip('/')}/login/oauth/access_token",
            api_base_url=f"{url_api.rstrip('/')}/",
            client_kwargs={"scope": "", **(client_kwargs or {})},
        )

    @property
    def _client(self):  # type: ignore[no-untyped-def]  # client Authlib non typé
        return self.oauth.create_client("github")

    async def rediriger(self, request: Request, url_rappel: str) -> Response:
        reponse: Response = await self._client.authorize_redirect(request, url_rappel)
        return reponse

    async def identite(self, request: Request) -> Identite:
        try:
            jeton = await self._client.authorize_access_token(request)
            reponse = await self._client.get("user", token=jeton)
        except MismatchingStateError:
            raise IdentiteRefusee(
                "état OAuth absent ou différent de celui de la session (mismatching_state)", "etat"
            ) from None
        except OAuthError as erreur:
            code = "refus" if erreur.error == "access_denied" else "github"
            raise IdentiteRefusee(f"connexion GitHub refusée ({erreur.error})", code) from None
        if reponse.status_code != 200:
            raise IdentiteRefusee("profil GitHub illisible")
        profil = reponse.json()
        login, github_id = profil.get("login"), profil.get("id")
        if not isinstance(login, str) or not login or type(github_id) is not int:
            raise IdentiteRefusee("profil GitHub sans login ni identifiant")
        return Identite(login, github_id)


class Coffre2FA:
    """Chiffrement des secrets TOTP par la clé `CADENCE_API_CLE_CHIFFREMENT` (Fernet)."""

    def __init__(self, cle: str) -> None:
        self._fernet = Fernet(cle)

    def nouveau_secret(self) -> str:
        return pyotp.random_base32()

    def chiffrer(self, secret: str) -> str:
        return self._fernet.encrypt(secret.encode()).decode()

    def dechiffrer(self, chiffre: str) -> str | None:
        try:
            return self._fernet.decrypt(chiffre.encode()).decode()
        except InvalidToken:
            return None

    @staticmethod
    def uri(secret: str, login: str) -> str:
        """URI `otpauth://` à scanner dans une application d'authentification."""
        return pyotp.TOTP(secret).provisioning_uri(name=login, issuer_name=EMETTEUR_TOTP)

    @staticmethod
    def verifier(secret: str, code: str, maintenant: float | None = None) -> int | None:
        """Pas TOTP (compteur de 30 s) auquel correspond `code`, ou `None`.

        Le pas sert à refuser un code déjà utilisé : l'appelant n'accepte qu'un pas
        strictement supérieur au dernier pas accepté (RFC 6238 § 5.2).
        """
        code = code.strip().replace(" ", "")
        if not (code.isdigit() and len(code) == 6):
            return None
        totp = pyotp.TOTP(secret)
        instant = time.time() if maintenant is None else maintenant
        for decalage in range(-FENETRE_TOTP, FENETRE_TOTP + 1):
            moment = instant + decalage * totp.interval
            if hmac.compare_digest(totp.at(moment), code):
                return totp.timecode(moment)
        return None
