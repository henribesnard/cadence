"""Coffre des secrets saisis dans l'interface : chiffrement au repos (session 13, ADR 0018).

La valeur d'une clé d'API ou d'un jeton d'abonnement est chiffrée par `MultiFernet`
(bibliothèque `cryptography`, AES-128-CBC et HMAC-SHA256) avec la clé maître
`CADENCE_COFFRE_CLE`, qui vit hors de la base. La table `secret_valeur` ne contient donc que
des jetons chiffrés ; la référence (`secret_ref`) porte le nom, jamais la valeur.

Seuls deux usages déchiffrent : le test de validité d'un accès et, plus tard, la remise de la
clé à la passerelle ou au proxy (suite proposée). Aucune route de l'API ne rend une valeur.
"""

import uuid

from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from cadence.persistance.modeles import SecretValeur


class CoffreIndisponible(RuntimeError):
    """Clé maître absente ou ne déchiffrant pas une valeur rangée (rotation incomplète)."""


class Coffre:
    """Chiffre et range les valeurs secrètes d'une organisation."""

    def __init__(self, cles: str) -> None:
        self._fernet = MultiFernet([Fernet(c.strip()) for c in cles.split(",") if c.strip()])

    def chiffrer(self, valeur: str) -> str:
        return self._fernet.encrypt(valeur.encode()).decode()

    def dechiffrer(self, chiffre: str) -> str:
        try:
            return self._fernet.decrypt(chiffre.encode()).decode()
        except InvalidToken:
            raise CoffreIndisponible(
                "Le coffre ne peut pas déchiffrer ce secret : clé maître changée sans rotation."
            ) from None

    async def ranger(
        self, bd: AsyncSession, organisation_id: uuid.UUID, secret_ref_id: uuid.UUID, valeur: str
    ) -> None:
        """Enregistre (ou remplace) la valeur chiffrée d'une référence."""
        ligne = await bd.scalar(
            select(SecretValeur).where(
                SecretValeur.organisation_id == organisation_id,
                SecretValeur.secret_ref_id == secret_ref_id,
            )
        )
        if ligne is None:
            bd.add(
                SecretValeur(
                    organisation_id=organisation_id,
                    secret_ref_id=secret_ref_id,
                    valeur_chiffree=self.chiffrer(valeur),
                )
            )
        else:
            ligne.valeur_chiffree = self.chiffrer(valeur)
        await bd.flush()

    async def lire(
        self, bd: AsyncSession, organisation_id: uuid.UUID, secret_ref_id: uuid.UUID
    ) -> str | None:
        chiffre = await bd.scalar(
            select(SecretValeur.valeur_chiffree).where(
                SecretValeur.organisation_id == organisation_id,
                SecretValeur.secret_ref_id == secret_ref_id,
            )
        )
        return None if chiffre is None else self.dechiffrer(chiffre)

    @staticmethod
    async def contient(
        bd: AsyncSession, organisation_id: uuid.UUID, secret_ref_id: uuid.UUID
    ) -> bool:
        """Une valeur est rangée ; se sait sans la clé maître."""
        ligne = await bd.scalar(
            select(SecretValeur.id).where(
                SecretValeur.organisation_id == organisation_id,
                SecretValeur.secret_ref_id == secret_ref_id,
            )
        )
        return ligne is not None

    @staticmethod
    async def detruire(
        bd: AsyncSession, organisation_id: uuid.UUID, secret_ref_id: uuid.UUID
    ) -> bool:
        """Efface la valeur (révocation) ; `False` s'il n'y en avait pas."""
        resultat = await bd.execute(
            delete(SecretValeur).where(
                SecretValeur.organisation_id == organisation_id,
                SecretValeur.secret_ref_id == secret_ref_id,
            )
        )
        return bool(getattr(resultat, "rowcount", 0))
