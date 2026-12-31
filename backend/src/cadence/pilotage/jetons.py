"""Jeton d'abonnement d'une passe, d'un essai ou d'une lecture de modèles (session 38, ADR 0033).

Un abonnement enregistré avant la session 38 garde le jeton installé sur le serveur
(`cle_acces.jeton_serveur`). Dès que le porteur en saisit un dans l'interface, c'est celui du coffre
qui sert, pour tous les projets qui se servent de cet abonnement.

La valeur va du coffre au proxy de la passe sans quitter le worker : ni l'historique de Temporal, ni
les journaux ne la voient.

Un abonnement ne sert que dans l'outil de son éditeur : l'éditeur de l'abonnement est comparé à
l'adaptateur demandeur avant toute lecture du coffre, et le jeton porte l'adaptateur de son éditeur,
jamais celui de qui le demande."""

import uuid

from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cadence.adaptateurs.cli_abonnement import JetonAbonnement
from cadence.adaptateurs.interface import OrdreDePasse
from cadence.bac_a_sable.runner import OrdreInvalide
from cadence.catalogue.construction import (
    ADAPTATEURS_ABONNEMENT,
    modele_d_un_autre_editeur,
)
from cadence.persistance.cles import ACTIF
from cadence.persistance.coffre import Coffre, CoffreIndisponible
from cadence.persistance.modeles import Acces, CleAcces, Passe, Plan, Session


def _outil(cle: CleAcces) -> str | None:
    """Adaptateur de l'outil officiel de l'éditeur de cet abonnement."""
    return ADAPTATEURS_ABONNEMENT.get(cle.fournisseur)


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
            modele = ordre.modele or ordre.agent
            cles = await bd.scalars(
                select(CleAcces)
                .join(Acces, Acces.cle_id == CleAcces.id)
                .where(
                    Acces.organisation_id == passe.organisation_id,
                    Acces.projet_id == projet,
                    Acces.type_acces == "abonnement",
                    Acces.modeles.any_() == modele,
                    # Retiré du projet pendant la passe : elle finit avec lui, relance comprise.
                    ACTIF if passe.debut is None else ACTIF | (Acces.retire_le >= passe.debut),
                )
                .order_by(Acces.retire_le.desc().nulls_last(), CleAcces.id)
            )
            trouvees = list(cles)
            if not trouvees:
                raise OrdreInvalide(
                    "ce projet n'a plus d'abonnement pour ce modèle : choisissez un accès dans "
                    "Réglages"
                )
            cle = next((c for c in trouvees if _outil(c) == adaptateur), trouvees[0])
            return await self.de_la_cle(bd, adaptateur, cle, modele)

    async def de_la_cle(
        self, bd: AsyncSession, adaptateur: str, cle: CleAcces, modele: str | None = None
    ) -> JetonAbonnement | None:
        outil = _outil(cle)
        if outil is None or outil != adaptateur:
            raise OrdreInvalide(
                f"l'abonnement « {cle.nom} » ne s'utilise que dans l'outil officiel de son éditeur"
            )
        if modele is not None and modele_d_un_autre_editeur(cle.fournisseur, modele):
            raise OrdreInvalide(
                f"« {modele} » n'est pas un modèle de l'éditeur de l'abonnement « {cle.nom} » : "
                "retirez-le de cet accès dans Réglages"
            )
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
        if len(valeur.split()) != 1:
            raise OrdreInvalide(
                f"le jeton de l'abonnement « {cle.nom} » contient un espace ou un retour à la "
                "ligne : enregistrez-le de nouveau dans Réglages"
            )
        return JetonAbonnement(outil, SecretStr(valeur.strip()))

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
