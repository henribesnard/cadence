"""Cas d'essai du dialogue (session 33), partagé par les essais de l'API et de l'interface."""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cadence.persistance.modeles import (
    Acces,
    Agent,
    Cout,
    Escalade,
    Evenement,
    Passe,
    Plan,
    Projet,
    Session,
)

D = Decimal
Fabrique = async_sessionmaker[AsyncSession]


LIMITE_CLAUDE = "QUOTA/claude-abonnement/usd_cli/1SEMAINE/"
"""`Enveloppe.cle_sans_periode` de la limite du cas."""


@dataclass
class Jeu:
    """Le cas de la fiche : la session 11 attend `claude-abonnement`, à 26,04 $ sur 25 $."""

    organisation: uuid.UUID
    projet: uuid.UUID
    session: uuid.UUID
    claude: uuid.UUID
    cle_api: uuid.UUID
    agent: uuid.UUID
    reprise: datetime

    @property
    def url(self) -> str:
        return f"/projets/{self.projet}/assistant"


async def creer_jeu(
    fabrique: Fabrique,
    organisation: uuid.UUID,
    fournisseur: str = "essai",
    modeles: Sequence[str] = ("modele-cher", "modele-simple"),
) -> Jeu:
    reprise = datetime.now(UTC).replace(microsecond=0) + timedelta(days=3)
    async with fabrique() as bd, bd.begin():
        projet = Projet(
            organisation_id=organisation, nom="Jouet", depot="exemple/jouet", etat="EXECUTION"
        )
        bd.add(projet)
        await bd.flush()
        commun: dict[str, Any] = {"organisation_id": organisation, "projet_id": projet.id}
        plan = Plan(**commun, version=1, etat="APPROUVE")
        bd.add(plan)
        session = Session(**commun, numero="11", nom="Paiement", etat="EN_RECETTE")
        claude = Acces(
            **commun,
            nom="claude-abonnement",
            fournisseur="anthropic",
            type_acces="abonnement",
            modeles=["grand"],
            quotas=[{"unite": "usd_cli", "limite": "25", "fenetre": "SEMAINE", "nb": 1}],
        )
        cle_api = Acces(
            **commun,
            nom="essai-api",
            fournisseur=fournisseur,
            type_acces="cle_api",
            modeles=list(modeles),
            quotas=[],
        )
        agents = [
            Agent(
                organisation_id=organisation,
                adaptateur=adaptateur,
                fournisseur=editeur,
                modele=nom,
                type_acces=type_,
                appel_outils=True,
            )
            for adaptateur, editeur, nom, type_ in (
                ("claude_code", "anthropic", "grand", "abonnement"),
                *(("openhands", fournisseur, m, "cle_api") for m in modeles),
            )
        ]
        bd.add_all([session, claude, cle_api, *agents])
        await bd.flush()
        bd.add(
            Cout(
                **commun,
                acces_id=claude.id,
                fournisseur="anthropic",
                montant_eur=D(0),
                quantite=D("26.04"),
                unite="usd_cli",
                source="MESURE",
                modele="grand",
            )
        )
        bd.add(
            Evenement(
                **commun,
                acteur="orchestrateur",
                type="projet.en_attente",
                donnees={
                    "acces": ["claude-abonnement"],
                    "depuis": datetime.now(UTC).isoformat(),
                    "reprise": reprise.isoformat(),
                    "sessions": [
                        {
                            "numero": "11",
                            "type_passe": "RECETTE",
                            "raison": "Limite atteinte : claude-abonnement.",
                            "limites": [LIMITE_CLAUDE],
                        }
                    ],
                },
            )
        )
        return Jeu(
            organisation, projet.id, session.id, claude.id, cle_api.id, agents[0].id, reprise
        )


async def demarrer_passe(
    fabrique: Fabrique,
    jeu: Jeu,
    modele: str = "grand",
    acces: str | None = "claude-abonnement",
    session: uuid.UUID | None = None,
) -> None:
    """Une passe et le choix de modèle que le pilotage consigne à son lancement."""
    session = session or jeu.session
    async with fabrique() as bd, bd.begin():
        numero = await bd.scalar(
            select(func.count()).select_from(Passe).where(Passe.session_id == session)
        )
        bd.add(
            Evenement(
                organisation_id=jeu.organisation,
                projet_id=jeu.projet,
                session_id=session,
                acteur="orchestrateur",
                type="modele.choisi",
                donnees={"numero_passe": (numero or 0) + 1, "modele": modele, "acces": acces},
            )
        )
        bd.add(
            Passe(
                organisation_id=jeu.organisation,
                session_id=session,
                type="RECETTE",
                numero=(numero or 0) + 1,
                etat="TERMINEE",
                modele=modele,
                debut=datetime.now(UTC),
            )
        )


async def ouvrir_escalade(fabrique: Fabrique, jeu: Jeu, **valeurs: Any) -> uuid.UUID:
    base: dict[str, Any] = {
        "categorie": "DECISION_PRODUIT",
        "question": "Quelle devise afficher ?",
        "contexte": "La spécification ne le dit pas.",
        "options": ["Euro seulement", "Euro et dollar"],
        "recommandation": "A",
    }
    async with fabrique() as bd, bd.begin():
        escalade = Escalade(
            organisation_id=jeu.organisation,
            projet_id=jeu.projet,
            **{"session_id": jeu.session, **base, **valeurs},
        )
        bd.add(escalade)
        await bd.flush()
        return escalade.id
