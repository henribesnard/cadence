"""Ce que l'interface dit des notifications (DP-9, DP-11) : constaté, jamais promis."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cadence.persistance.modeles import AbonnementNotif, Escalade, Evenement, Projet, Utilisateur

Fabrique = async_sessionmaker[AsyncSession]


@pytest.fixture
async def projet_id(fabrique: Fabrique, organisation: uuid.UUID) -> uuid.UUID:
    async with fabrique() as bd, bd.begin():
        projet = Projet(organisation_id=organisation, nom="Carnet", depot="exemple/carnet")
        bd.add(projet)
        await bd.flush()
        return projet.id


async def ouvrir(
    fabrique: Fabrique, projet_id: uuid.UUID, envoi: str, categorie: str = "CHOIX_TECHNIQUE",
    age: timedelta = timedelta(0),
) -> uuid.UUID:  # fmt: skip
    async with fabrique() as bd, bd.begin():
        projet = await bd.get_one(Projet, projet_id)
        escalade = Escalade(
            organisation_id=projet.organisation_id,
            projet_id=projet_id,
            categorie=categorie,
            question="Que décider ?",
            options=["Un", "Deux"],
            cree_le=datetime.now(UTC) - age,
        )
        bd.add(escalade)
        await bd.flush()
        identifiant = escalade.id
    await consigner(
        fabrique, projet_id, "escalade.creee", {"escalade": str(identifiant), "envoi": envoi}
    )
    return identifiant


async def consigner(
    fabrique: Fabrique, projet_id: uuid.UUID, type_evenement: str, donnees: dict[str, Any]
) -> None:
    async with fabrique() as bd, bd.begin():
        projet = await bd.get_one(Projet, projet_id)
        bd.add(
            Evenement(
                organisation_id=projet.organisation_id,
                projet_id=projet_id,
                type=type_evenement,
                acteur="orchestrateur",
                donnees=donnees,
            )
        )


async def test_annonce_d_une_escalade(
    admin: httpx.AsyncClient, fabrique: Fabrique, organisation: uuid.UUID, projet_id: uuid.UUID
) -> None:
    urgente = await ouvrir(fabrique, projet_id, "IMMEDIAT")

    async def lue(escalade: uuid.UUID) -> dict[str, Any]:
        fiche = (await admin.get(f"/escalades/{escalade}")).json()
        liste = (await admin.get("/escalades", params={"projet_id": str(projet_id)})).json()
        assert fiche in liste
        annonce: dict[str, Any] = fiche["notification"]
        return annonce

    # Aucun serveur SMTP dans la configuration de test : rien n'est promis.
    assert (await lue(urgente))["etat"] == "NON_CONFIGUREE"

    echec = {
        "canal": "COURRIEL",
        "escalades": [str(urgente)],
        "motif": "échec de l'envoi (OSError)",
        "horodatage": "2026-12-23T10:00:00+00:00",
    }
    await consigner(fabrique, projet_id, "notification.echouee", echec)
    annonce = await lue(urgente)
    assert (annonce["etat"], annonce["immediate"]) == ("ECHOUEE", True)
    assert annonce["envois"][0]["motif"] == "échec de l'envoi (OSError)"

    # Temporal relance l'envoi : le dernier constat du canal compte.
    envoyee = {**echec, "motif": None, "horodatage": "2026-12-23T10:01:00+00:00"}
    await consigner(fabrique, projet_id, "notification.envoyee", envoyee)
    annonce = await lue(urgente)
    assert annonce["etat"] == "ENVOYEE"
    assert [(e["canal"], e["le"]) for e in annonce["envois"]] == [
        ("COURRIEL", "2026-12-23T10:01:00Z")
    ]

    # Le canal est prouvé : une autre escalade est en cours d'envoi, prévue, ou oubliée.
    assert (await lue(await ouvrir(fabrique, projet_id, "IMMEDIAT")))["etat"] == "EN_COURS"
    prevue = await lue(await ouvrir(fabrique, projet_id, "RECAPITULATIF"))
    assert prevue["etat"] == "PREVUE" and prevue["prevue_le"] is not None
    ancienne = await ouvrir(fabrique, projet_id, "RECAPITULATIF", age=timedelta(days=3))
    assert (await lue(ancienne))["etat"] == "AUCUNE"


async def test_canaux_du_projet(
    admin: httpx.AsyncClient,
    fabrique: Fabrique,
    organisation: uuid.UUID,
    projet_id: uuid.UUID,
) -> None:
    chemin = f"/projets/{projet_id}/notifications"
    lu = (await admin.get(chemin)).json()
    assert lu["canaux"] == [{"canal": "COURRIEL", "etat": "NON_CONFIGURE"}]
    assert len(lu["categories_sans_canal"]) == 10

    async with fabrique() as bd, bd.begin():
        connecte = (
            await bd.scalars(
                select(Utilisateur.id).where(Utilisateur.organisation_id == organisation)
            )
        ).first()
        assert connecte is not None
        bd.add(
            AbonnementNotif(
                organisation_id=organisation,
                utilisateur_id=connecte,
                categorie="SECURITE",
                canal="ISSUE_GITHUB",
                cible="",
            )
        )
    await consigner(fabrique, projet_id, "notification.echouee", {"canal": "COURRIEL"})
    lu = (await admin.get(chemin)).json()
    assert lu["canaux"] == [
        {"canal": "COURRIEL", "etat": "EN_ECHEC"},
        {"canal": "ISSUE_GITHUB", "etat": "PRET"},
    ]
    assert len(lu["categories_sans_canal"]) == 9 and "Sécurité" not in lu["categories_sans_canal"]
    assert (await admin.get(f"/projets/{uuid.uuid4()}/notifications")).status_code == 404
