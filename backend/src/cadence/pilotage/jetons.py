"""Jeton d'abonnement d'une passe, d'un essai ou d'une lecture de modèles (session 38, ADR 0033).

Un abonnement enregistré avant la session 38 garde le jeton installé sur le serveur
(`cle_acces.jeton_serveur`). Dès que le porteur en saisit un dans l'interface, c'est celui du coffre
qui sert, pour tous les projets qui se servent de cet abonnement.

La valeur va du coffre au proxy de la passe sans quitter le worker : ni l'historique de Temporal, ni
les journaux ne la voient."""

import uuid

from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cadence.adaptateurs.cli_abonnement import JetonAbonnement
from cadence.adaptateurs.interface import OrdreDePasse
from cadence.bac_a_sable.runner import OrdreInvalide
from cadence.catalogue.construction import ADAPTATEURS_ABONNEMENT
from cadence.persistance.cles import ACTIF
from cadence.persistance.coffre import Coffre, CoffreIndisponible
from cadence.persistance.modeles import Acces, CleAcces, Passe, Plan, Session


class JetonsDuCoffre:
    """`None` partout où le jeton du serveur doit servir."""

    def __init__(self, fabrique: async_sessionmaker[AsyncSession], coffre: Coffre | None) -> None:
        self.fabrique = fabrique
        self.coffre = coffre

    async def de_la_passe(self, adaptateur: str, ordre: OrdreDePasse) -> JetonAbonnement | None:
        """`OrdreInvalide` si l'abonnement a été révoqué ou retiré : la passe ne part pas."""
        async with self.fabrique() as bd:
            passe = await bd.get(Passe, ordre.passe_id)
            if passe is None:
                return None
            projet = (
                select(Session.projet_id).where(Session.id == passe.session_id)
                if passe.session_id is not None
                else select(Plan.projet_id).where(Plan.id == passe.plan_id)
            ).scalar_subquery()
            cle = await bd.scalar(
                select(CleAcces)
                .join(Acces, Acces.cle_id == CleAcces.id)
                .where(
                    Acces.organisation_id == passe.organisation_id,
                    Acces.projet_id == projet,
                    Acces.type_acces == "abonnement",
                    Acces.modeles.any_() == (ordre.modele or ordre.agent),
                    # Retiré du projet pendant la passe : elle finit avec lui, relance comprise.
                    ACTIF if passe.debut is None else ACTIF | (Acces.retire_le >= passe.debut),
                )
                .order_by(Acces.retire_le.desc().nulls_last())
                .limit(1)
            )
            if cle is None:
                raise OrdreInvalide(
                    "ce projet n'a plus d'abonnement pour ce modèle : choisissez un accès dans "
                    "Réglages"
                )
            return await self.de_la_cle(bd, adaptateur, cle)

    async def de_la_cle(
        self, bd: AsyncSession, adaptateur: str, cle: CleAcces
    ) -> JetonAbonnement | None:
        if cle.retrait_le is not None:
            raise OrdreInvalide(f"l'abonnement « {cle.nom} » a été révoqué dans Réglages")
        if cle.jeton_serveur or cle.secret_ref_id is None or self.coffre is None:
            return None
        try:
            valeur = await self.coffre.lire(bd, cle.organisation_id, cle.secret_ref_id)
        except CoffreIndisponible:
            raise OrdreInvalide(
                f"le jeton de l'abonnement « {cle.nom} » est illisible sur ce serveur : "
                "enregistrez-le de nouveau dans Réglages"
            ) from None
        if valeur is None:
            raise OrdreInvalide(f"l'abonnement « {cle.nom} » n'a plus de jeton : ajoutez-en un")
        return JetonAbonnement(adaptateur, SecretStr(valeur.strip()))

    async def du_fournisseur(
        self, bd: AsyncSession, organisation_id: uuid.UUID, fournisseur: str
    ) -> JetonAbonnement | None:
        """Pour lire les modèles que l'outil annonce : n'importe quel abonnement en service."""
        cle = await bd.scalar(
            select(CleAcces)
            .join(Acces, Acces.cle_id == CleAcces.id)
            .where(
                CleAcces.organisation_id == organisation_id,
                CleAcces.fournisseur == fournisseur,
                CleAcces.type_acces == "abonnement",
                CleAcces.retrait_le.is_(None),
                ACTIF,
            )
            .order_by(CleAcces.jeton_serveur.desc(), CleAcces.id)
            .limit(1)
        )
        if cle is None:
            return None
        return await self.de_la_cle(bd, ADAPTATEURS_ABONNEMENT[fournisseur], cle)
