"""Activités de l'essai d'un accès par abonnement (session 30, DP-2)."""

from collections.abc import Callable, Mapping
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio import activity

from cadence.adaptateurs.cli_abonnement import AdaptateurCliAbonnement
from cadence.adaptateurs.interface import AdaptateurAgent, IssueEssai, ResultatEssai
from cadence.persistance.modeles import Acces, Agent, Cout, Evenement
from cadence.pilotage.activites import DonneeIntrouvable, enregistrer_releves
from cadence.pilotage.activites_budget import EVENEMENT_QUOTA_EPUISE
from cadence.pilotage.types import ACTEUR_ORCHESTRATEUR, ClotureEssai, EntreeEssaiAcces, OrdreEssai

EVENEMENT_ACCES_TESTE = "acces.teste"
"""Même famille que `acces.cle_testee` (clé d'API) : verdict, jamais de valeur."""


class ActivitesEssai:
    def __init__(
        self,
        fabrique: async_sessionmaker[AsyncSession],
        adaptateurs: Mapping[str, AdaptateurAgent],
    ) -> None:
        self.fabrique = fabrique
        self.clis = {
            nom: a for nom, a in adaptateurs.items() if isinstance(a, AdaptateurCliAbonnement)
        }

    @staticmethod
    async def _acces(bd: AsyncSession, entree: EntreeEssaiAcces) -> Acces:
        acces = await bd.scalar(
            select(Acces).where(
                Acces.organisation_id == entree.organisation_id,
                Acces.projet_id == entree.projet_id,
                Acces.id == entree.acces_id,
            )
        )
        if acces is None:
            raise DonneeIntrouvable(f"accès {entree.acces_id} introuvable")
        return acces

    async def _cli(
        self, bd: AsyncSession, acces: Acces, arretes: tuple[str, ...]
    ) -> tuple[AdaptateurCliAbonnement | None, str | None]:
        """CLI officielle et modèle de l'accès, d'après le catalogue des agents : celle qui
        sert ses passes, jamais une correspondance écrite en dur."""
        lignes = await bd.execute(
            select(Agent.adaptateur, Agent.modele)
            .where(
                Agent.organisation_id == acces.organisation_id,
                Agent.type_acces == "abonnement",
                Agent.fournisseur == acces.fournisseur,
                Agent.modele.in_([m for m in acces.modeles if m not in arretes]),
            )
            .order_by(Agent.exclu, Agent.modele, Agent.adaptateur)
        )
        for nom, modele in lignes:
            if nom in self.clis:
                return self.clis[nom], modele
        return None, None

    @activity.defn(name="essayer_acces")
    async def essayer_acces(self, ordre: OrdreEssai) -> ResultatEssai:
        async with self.fabrique() as bd:
            acces = await self._acces(bd, ordre.entree)
            if acces.type_acces != "abonnement":
                raise DonneeIntrouvable("seul un accès par abonnement s'essaie par sa CLI")
            adaptateur, modele = await self._cli(bd, acces, ordre.entree.modeles_arretes)
        if adaptateur is None:
            return ResultatEssai(
                IssueEssai.NON_TESTABLE,
                "La CLI officielle de cet abonnement n'est pas configurée sur le worker, ou "
                "aucun modèle du catalogue ne lui est rattaché.",
            )
        return await adaptateur.essayer(ordre.essai_id, modele)

    @activity.defn(name="clore_essai_acces")
    async def clore_essai_acces(self, cloture: ClotureEssai) -> None:
        """Range le résultat (idempotent) : la consommation de l'essai compte comme celle
        d'une passe, dans les mêmes limites."""
        r = cloture.resultat
        async with self.fabrique() as bd, bd.begin():
            acces = await self._acces(bd, cloture.entree)
            _, modele = await self._cli(bd, acces, cloture.entree.modeles_arretes)
            acces.verification = r.issue.value
            acces.verification_detail = r.message
            acces.verifie_le = cloture.instant
            if r.issue is IssueEssai.VALIDE or r.quantite:
                await bd.execute(
                    insert(Cout)
                    .values(
                        id=cloture.cout_id,
                        organisation_id=acces.organisation_id,
                        projet_id=acces.projet_id,
                        passe_id=None,
                        acces_id=acces.id,
                        fournisseur=acces.fournisseur,
                        montant_eur=Decimal(0),
                        quantite=r.quantite,
                        unite=r.unite,
                        source="ESTIME" if r.quantite is None else "MESURE",
                        modele=modele,
                    )
                    .on_conflict_do_nothing(index_elements=[Cout.id])
                )
            await enregistrer_releves(
                bd, acces, r.releves, cloture.cout_id, cloture.instant, "essai"
            )
            evenements: list[tuple[Any, str, dict[str, Any]]] = [
                (
                    cloture.evenement_id,
                    EVENEMENT_ACCES_TESTE,
                    {
                        "acces": acces.nom,
                        "resultat": r.issue.value,
                        "quantite": f"{r.quantite:f}" if r.quantite is not None else None,
                        "unite": r.unite,
                    },
                )
            ]
            if r.quota is not None:
                q = r.quota
                evenements.append(
                    (
                        cloture.quota_evenement_id,
                        EVENEMENT_QUOTA_EPUISE,
                        {
                            "acces": acces.nom,
                            "message": q.message,
                            "horodatage": cloture.instant.isoformat(),
                            "reprise": q.reprise.isoformat() if q.reprise else None,
                            "modele": modele,
                            "famille": q.famille,
                            "fenetre": q.fenetre.value if q.fenetre else None,
                            "nb": q.nb,
                            "forfait": q.forfait,
                        },
                    )
                )
            for identifiant, type_, donnees in evenements:
                await bd.execute(
                    insert(Evenement)
                    .values(
                        id=identifiant,
                        organisation_id=acces.organisation_id,
                        projet_id=acces.projet_id,
                        type=type_,
                        acteur=ACTEUR_ORCHESTRATEUR,
                        donnees=donnees,
                    )
                    .on_conflict_do_nothing(index_elements=[Evenement.id])
                )

    def toutes(self) -> list[Callable[..., Any]]:
        return [self.essayer_acces, self.clore_essai_acces]
