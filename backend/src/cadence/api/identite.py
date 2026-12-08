"""Connexion par GitHub (OAuth 2.0, Authlib) et second facteur TOTP (pyotp).

- `FournisseurIdentite` : redirige vers GitHub puis rend le login du compte authentifié.
  `FournisseurGitHub` le réalise avec le client Starlette d'Authlib (état `state` gardé dans la
  session signée, échange du code, lecture de `GET /user`). GitHub n'émet pas de jeton
  d'identité OIDC pour les applications OAuth : voir ADR 0014.
- Second facteur : secret TOTP (RFC 6238) généré par pyotp, chiffré par Fernet avant d'être
  écrit en base ; vérification avec une fenêtre d'un pas (± 30 s).
"""

from typing import Protocol

import pyotp
from authlib.integrations.starlette_client import OAuth, OAuthError
from cryptography.fernet import Fernet, InvalidToken
from starlette.requests import Request
from starlette.responses import Response

EMETTEUR_TOTP = "Cadence"
FENETRE_TOTP = 1
"""Pas de 30 s acceptés de part et d'autre de l'heure courante (dérive d'horloge)."""


class IdentiteRefusee(Exception):
    """Le fournisseur n'a pas authentifié l'utilisateur (refus, état invalide, erreur)."""


class FournisseurIdentite(Protocol):
    async def rediriger(self, request: Request, url_rappel: str) -> Response:
        """Réponse de redirection vers la page de connexion du fournisseur."""
        ...

    async def login(self, request: Request) -> str:
        """Au rappel : login du compte authentifié, ou `IdentiteRefusee`."""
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

    async def login(self, request: Request) -> str:
        try:
            jeton = await self._client.authorize_access_token(request)
            reponse = await self._client.get("user", token=jeton)
        except OAuthError as erreur:
            raise IdentiteRefusee(f"connexion GitHub refusée ({erreur.error})") from None
        if reponse.status_code != 200:
            raise IdentiteRefusee("profil GitHub illisible")
        login = reponse.json().get("login")
        if not isinstance(login, str) or not login:
            raise IdentiteRefusee("profil GitHub sans login")
        return login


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
    def verifier(secret: str, code: str) -> bool:
        code = code.strip().replace(" ", "")
        if not (code.isdigit() and len(code) == 6):
            return False
        return pyotp.TOTP(secret).verify(code, valid_window=FENETRE_TOTP)
