"""Pourquoi une session attend, dit partout de la même façon (RP-44, RP-46, RP-48)."""

import uuid
from typing import Any

import httpx
import pytest
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cadence.persistance.modeles import (
    Dependance,
    Escalade,
    Evenement,
    Jalon,
    Passe,
    Plan,
    Projet,
    Session,
    SessionJalon,
)

Fabrique = async_sessionmaker[AsyncSession]
API = ["docs/API.md"]


@pytest.fixture
async def projet(fabrique: Fabrique, organisation: uuid.UUID) -> uuid.UUID:
    """La situation du 2026-12-26 : 12 et 14 au travail, 16 prête sur les mêmes fichiers."""
    async with fabrique() as bd, bd.begin():
        projet = Projet(organisation_id=organisation, nom="Essai", depot="exemple/essai")
        bd.add(projet)
        await bd.flush()
        bd.add(Plan(organisation_id=organisation, projet_id=projet.id, version=1, etat="APPROUVE"))
        sessions = {
            numero: Session(
                organisation_id=organisation,
                projet_id=projet.id,
                numero=numero,
                nom=f"Session {numero}",
                etat=etat,
                fichiers_declares=fichiers,
            )
            for numero, etat, fichiers in (
                ("12", "EN_RECETTE", ["backend/tarifs.py"]),
                ("14", "EN_DEVELOPPEMENT", API),
                ("15", "BLOQUEE", API),
                ("16", "PRETE", API),
                ("17", "PLANIFIEE", []),
                ("18", "PLANIFIEE", []),
                ("19", "A_FUSIONNER", ["web/page.tsx"]),
                ("20", "PRETE", ["web/autre.tsx"]),
            )
        }
        bd.add_all(sessions.values())
        await bd.flush()
        jalon = Jalon(
            organisation_id=organisation, projet_id=projet.id, code="J1", libelle="Ouvrir un compte"
        )
        bd.add(jalon)
        await bd.flush()
        bd.add_all(
            [
                Passe(
                    organisation_id=organisation,
                    session_id=sessions["12"].id,
                    numero=2,
                    type="RECETTE",
                    etat="EN_COURS",
                ),
                Passe(
                    organisation_id=organisation,
                    session_id=sessions["14"].id,
                    numero=1,
                    type="DEVELOPPEMENT",
                    etat="EN_COURS",
                ),
                Dependance(
                    organisation_id=organisation,
                    session_id=sessions["17"].id,
                    depend_de_session_id=sessions["16"].id,
                ),
                SessionJalon(
                    organisation_id=organisation,
                    session_id=sessions["18"].id,
                    jalon_id=jalon.id,
                ),
                # Le porteur a élargi le périmètre de la 12 : elle touche aussi la documentation.
                Evenement(
                    organisation_id=organisation,
                    projet_id=projet.id,
                    session_id=sessions["12"].id,
                    type="session.perimetre_elargi",
                    acteur="porteur",
                    donnees={"fichiers": API},
                ),
                Escalade(
                    organisation_id=organisation,
                    projet_id=projet.id,
                    session_id=sessions["15"].id,
                    categorie="TECHNIQUE",
                    question="Que faire ?",
                ),
            ]
        )
        return projet.id


async def attentes(admin: httpx.AsyncClient, projet: uuid.UUID) -> dict[str, str]:
    lues = (await admin.get(f"/projets/{projet}/sessions")).json()
    return {s["numero"]: s["attente"]["raison"] for s in lues if s["attente"]}


async def changer(fabrique: Fabrique, projet: uuid.UUID, **champs: Any) -> None:
    async with fabrique() as bd, bd.begin():
        await bd.execute(update(Projet).where(Projet.id == projet).values(**champs))


MEMES_FICHIERS = "Attend la fin des sessions 12 et 14, qui modifient les mêmes fichiers."


async def test_chaque_session_dit_ce_qu_elle_attend(
    admin: httpx.AsyncClient, projet: uuid.UUID, fabrique: Fabrique
) -> None:
    lues = await attentes(admin, projet)
    assert lues == {
        "15": "Attend votre réponse. Ensuite, elle attendra la fin des sessions 12 et 14, qui "
        "modifient les mêmes fichiers.",
        "16": MEMES_FICHIERS,
        "17": "Attend la fusion de la session 16.",
        "18": "Attend une action de votre part : J1, Ouvrir un compte.",
    }
    # La fiche et l'assistant disent la même chose.
    [seize] = [
        s for s in (await admin.get(f"/projets/{projet}/sessions")).json() if s["numero"] == "16"
    ]
    fiche = (await admin.get(f"/sessions/{seize['id']}")).json()
    assert fiche["attente"] == {
        "cause": "FICHIERS",
        "raison": MEMES_FICHIERS,
        "sessions": ["12", "14"],
    }
    reponse = await admin.post(
        f"/projets/{projet}/assistant/messages",
        json={"texte": "Où en est le projet ?", "frequente": "AVANCEMENT"},
    )
    assert MEMES_FICHIERS in reponse.text

    # Les deux finies, le motif disparaît.
    async with fabrique() as bd, bd.begin():
        await bd.execute(
            update(Session)
            .where(Session.projet_id == projet, Session.numero.in_(["12", "14"]))
            .values(etat="FUSIONNEE")
        )
    lues = await attentes(admin, projet)
    assert "16" not in lues
    assert lues["15"] == "Attend votre réponse."


async def test_pause_retient_aussi_la_fusion(
    admin: httpx.AsyncClient, projet: uuid.UUID, fabrique: Fabrique
) -> None:
    await changer(fabrique, projet, pause=True)
    lues = await attentes(admin, projet)
    assert lues["19"] == "La fusion se fera à la reprise du projet."
    assert lues["16"] == "Le projet est en pause : elle continuera à sa reprise."
    assert not {"12", "14"} & set(lues)  # leurs passes se terminent
    await changer(fabrique, projet, pause=False)
    assert "19" not in await attentes(admin, projet)


async def test_creneau_puis_limite(
    admin: httpx.AsyncClient, projet: uuid.UUID, organisation: uuid.UUID, fabrique: Fabrique
) -> None:
    await changer(fabrique, projet, parallelisme_max=2)
    assert (await attentes(admin, projet))["20"] == (
        "Attend qu'une passe se termine : 2 passes tournent déjà, le maximum choisi dans Réglages."
    )
    await changer(fabrique, projet, parallelisme_max=3)
    async with fabrique() as bd, bd.begin():
        bd.add(
            Evenement(
                organisation_id=organisation,
                projet_id=projet,
                type="budget.lancements_refuses",
                acteur="orchestrateur",
                donnees={"sessions": ["20"]},
            )
        )
    assert (await attentes(admin, projet))["20"].startswith("Attend un accès aux modèles")
