"""Routes de la livraison (session 29) : ce qu'elles acceptent, refusent et transmettent."""

import uuid
from typing import Any

import httpx
import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from aides.api import FauxPilote
from cadence.domaine.cloture import (
    OPTIONS_RECETTE_EN_ECHEC,
    OPTIONS_VALIDATION_LIVRAISON,
    options_tag,
    validation_commentee,
)
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import Cloture, Escalade, Evenement, Plan, Projet, Session
from cadence.pilotage.types import CATALOGUE_ORGANISATION
from integration.api.conftest import Connexion

Fabrique = async_sessionmaker[AsyncSession]
COMMIT = "a" * 40
GUIDE = [
    {
        "code": "T1",
        "fonctionnalite": "Exporter",
        "attendu": "le fichier existe",
        "sessions": ["01"],
        "preparation": None,
        "actions": [],
        "commandes": ["carnet exporter notes.json"],
        "des_criteres": False,
    }
]


@pytest.fixture
async def projet_id(fabrique: Fabrique, organisation: uuid.UUID) -> uuid.UUID:
    """Projet terminé avant cette version : sessions fusionnées, état `EXECUTION`."""
    async with fabrique() as bd, bd.begin():
        projet = Projet(
            id=uuid7(),
            organisation_id=organisation,
            nom="Carnet",
            depot=f"exemple/{uuid.uuid4().hex}",
            etat="EXECUTION",
        )
        bd.add(projet)
        await bd.flush()
        bd.add(
            Session(
                organisation_id=organisation,
                projet_id=projet.id,
                numero="01",
                nom="Socle",
                etat="FUSIONNEE",
            )
        )
        return projet.id


async def ouvrir(
    fabrique: Fabrique, projet_id: uuid.UUID, etat: str, options: tuple[str, ...]
) -> uuid.UUID:
    """Livraison ouverte avec sa question ; rend l'identifiant de l'escalade."""
    async with fabrique() as bd, bd.begin():
        projet = await bd.get_one(Projet, projet_id)
        org = projet.organisation_id
        plan = Plan(organisation_id=org, projet_id=projet_id, version=1, etat="APPROUVE")
        escalade = Escalade(
            organisation_id=org,
            projet_id=projet_id,
            categorie="LIVRAISON",
            question="Que décider ?",
            options=list(options),
        )
        bd.add_all([plan, escalade])
        await bd.flush()
        bd.add(
            Cloture(
                organisation_id=org,
                projet_id=projet_id,
                plan_id=plan.id,
                numero=1,
                etat=etat,
                commit_sha=COMMIT,
                tag_propose="v1.0.0",
                guide=GUIDE,
                escalade_id=escalade.id,
            )
        )
        return escalade.id


async def _types(fabrique: Fabrique, projet_id: uuid.UUID) -> list[str]:
    async with fabrique() as bd:
        return list(
            await bd.scalars(select(Evenement.type).where(Evenement.projet_id == projet_id))
        )


async def test_preparer_un_projet_termine(
    admin: httpx.AsyncClient, pilote: FauxPilote, fabrique: Fabrique, projet_id: uuid.UUID
) -> None:
    lue = (await admin.get(f"/projets/{projet_id}/cloture")).json()
    assert lue == {
        "ouvrable": True, "motif": None, "courante": None, "precedentes": [], "passes": []
    }  # fmt: skip
    # Moteur injoignable : refusée, et le journal ne la donne pas pour préparée.
    pilote.injoignable = True
    assert (await admin.post(f"/projets/{projet_id}/cloture")).status_code == 503
    assert "humain.livraison.preparee" not in await _types(fabrique, projet_id)
    pilote.injoignable = False
    pilote.appels.clear()
    reponse = await admin.post(f"/projets/{projet_id}/cloture")
    assert (reponse.status_code, reponse.json()) == (202, {"demarree": True})
    assert "humain.livraison.preparee" in await _types(fabrique, projet_id)
    [(_, entree)] = [a for a in pilote.appels if a[0] == "cloture"]
    assert (entree.projet_id, entree.adaptateur) == (projet_id, CATALOGUE_ORGANISATION)

    async with fabrique() as bd, bd.begin():
        await bd.execute(
            update(Session).where(Session.projet_id == projet_id).values(etat="BLOQUEE")
        )
    reponse = await admin.post(f"/projets/{projet_id}/cloture")
    assert reponse.status_code == 409 and "pas terminées" in reponse.json()["detail"]
    async with fabrique() as bd, bd.begin():
        await bd.execute(update(Projet).where(Projet.id == projet_id).values(etat="CLOTURE"))
    reponse = await admin.post(f"/projets/{projet_id}/cloture")
    assert reponse.status_code == 409 and "spécification" in reponse.json()["detail"]


async def test_essais_et_retours(
    admin: httpx.AsyncClient, fabrique: Fabrique, projet_id: uuid.UUID
) -> None:
    racine = f"/projets/{projet_id}/cloture"
    retour: dict[str, Any] = {"nature": "DEFAUT", "titre": "Export détruit", "point": "T1"}
    assert (await admin.post(f"{racine}/retours", json=retour)).status_code == 409
    await ouvrir(fabrique, projet_id, "EN_ESSAI", OPTIONS_VALIDATION_LIVRAISON)

    assert (
        await admin.put(f"{racine}/essais/T1", json={"resultat": "CONFORME"})
    ).status_code == 204
    assert (
        await admin.put(f"{racine}/essais/T9", json={"resultat": "CONFORME"})
    ).status_code == 404
    assert (await admin.put(f"{racine}/essais/T1", json={"resultat": "BIEN"})).status_code == 422

    cree = await admin.post(f"{racine}/retours", json=retour)
    assert cree.status_code == 201 and cree.json()["envoye_le"] is None
    for faux in ({"titre": "  "}, {"nature": "AUTRE"}, {"point": "T9"}):
        assert (await admin.post(f"{racine}/retours", json={**retour, **faux})).status_code == 422
    chemin = f"{racine}/retours/{cree.json()['id']}"
    modifie = await admin.put(chemin, json={**retour, "titre": "Export destructeur"})
    assert modifie.json()["titre"] == "Export destructeur"
    courante = (await admin.get(racine)).json()["courante"]
    assert courante["essais"] == {"T1": "CONFORME"}
    assert [r["titre"] for r in courante["retours"]] == ["Export destructeur"]
    assert (await admin.delete(chemin)).status_code == 204
    assert (await admin.delete(chemin)).status_code == 404


async def test_decision_transmise_a_la_question_ouverte(
    admin: httpx.AsyncClient, pilote: FauxPilote, fabrique: Fabrique, projet_id: uuid.UUID
) -> None:
    chemin = f"/projets/{projet_id}/cloture/decision"
    assert (await admin.post(chemin, json={"choix": "TAG"})).status_code == 409
    escalade = await ouvrir(fabrique, projet_id, "TAG_A_CHOISIR", options_tag("v1.0.0", COMMIT))

    def reponses() -> list[tuple[str | None, str | None]]:
        return [(a[3].choix, a[3].commentaire) for a in pilote.appels if a[0] == "reponse"]

    pilote.refus_tag = "La CI est rouge."
    refus = await admin.post(chemin, json={"choix": "TAG"})
    assert (refus.status_code, refus.json()["detail"]) == (409, "La CI est rouge.")
    pilote.refus_tag = None
    for corps in ({"choix": "VALIDER"}, {"choix": "RETOURS"}):
        assert (await admin.post(chemin, json=corps)).status_code == 409
    assert reponses() == []

    assert (await admin.post(chemin, json={"choix": "TAG"})).status_code == 200
    await admin.post(chemin, json={"choix": "TAG", "tag": " v2.0.0 "})
    await admin.post(chemin, json={"choix": "ACTUALISER"})
    assert reponses() == [("A", None), ("B", "v2.0.0"), ("D", None)]
    assert {a[2] for a in pilote.appels if a[0] == "reponse"} == {escalade}


async def test_droits_du_relecteur(
    connexion: Connexion, pilote: FauxPilote, fabrique: Fabrique, projet_id: uuid.UUID
) -> None:
    """Un relecteur lit la livraison ; il ne décide que si la catégorie lui est confiée."""
    await ouvrir(fabrique, projet_id, "EN_ESSAI", OPTIONS_VALIDATION_LIVRAISON)
    racine = f"/projets/{projet_id}/cloture"
    simple = await connexion("relecteur", "RELECTEUR", ())
    assert (await simple.get(racine)).status_code == 200
    assert (await simple.post(racine)).status_code == 403
    assert (
        await simple.put(f"{racine}/essais/T1", json={"resultat": "CONFORME"})
    ).status_code == 403
    assert (await simple.post(f"{racine}/decision", json={"choix": "VALIDER"})).status_code == 403
    assert not [a for a in pilote.appels if a[0] == "reponse"]
    delegue = await connexion("delegue", "RELECTEUR", ("LIVRAISON",))
    assert (await delegue.post(f"{racine}/decision", json={"choix": "VALIDER"})).status_code == 200


async def test_projet_d_une_autre_organisation(
    admin: httpx.AsyncClient, fabrique: Fabrique
) -> None:
    inconnu = f"/projets/{uuid.uuid4()}/cloture"
    assert (await admin.get(inconnu)).status_code == 404
    assert (await admin.post(inconnu)).status_code == 404
    async with fabrique() as bd:
        assert await bd.scalar(select(Cloture.id).where(Cloture.commit_sha == "z" * 40)) is None


async def test_projet_dit_ce_que_la_livraison_attend(
    admin: httpx.AsyncClient, fabrique: Fabrique, projet_id: uuid.UUID
) -> None:
    """D1, D4 : une réponse attendue et un refus se lisent sur le projet, hors de l'écran."""

    async def lu() -> tuple[bool, bool]:
        projet = (await admin.get(f"/projets/{projet_id}")).json()
        return projet["cloture_question"], projet["cloture_refusee"]

    assert await lu() == (False, False)
    await ouvrir(fabrique, projet_id, "RECETTE_FINALE", OPTIONS_RECETTE_EN_ECHEC)
    assert await lu() == (True, False)
    async with fabrique() as bd, bd.begin():
        await bd.execute(
            update(Cloture)
            .where(Cloture.projet_id == projet_id)
            .values(etat="TAG_A_CHOISIR", rapport={"recette": {"verdict": "REFUSEE"}})
        )
    assert await lu() == (True, True)


async def test_commentaire_joint_a_la_validation_explique_puis_oublie(
    admin: httpx.AsyncClient, fabrique: Fabrique, projet_id: uuid.UUID
) -> None:
    """R1 (S-29) : dit là où le porteur répond, visible sur le projet, et retiré avec sa cause."""
    escalade = await ouvrir(fabrique, projet_id, "EN_ESSAI", OPTIONS_VALIDATION_LIVRAISON)
    chemin = f"/escalades/{escalade}/reponse"
    seule = await admin.post(chemin, json={"choix": "A"})
    assert seule.json()["suite"] is None
    assert (await admin.post(chemin, json={"choix": "B", "commentaire": "Tri"})).json()[
        "suite"
    ] is None
    commentee = await admin.post(chemin, json={"choix": "A", "commentaire": "Merci"})
    suite = commentee.json()["suite"]
    assert suite == validation_commentee("Merci")

    # Ce que `ClotureWorkflow` enregistre alors.
    async with fabrique() as bd, bd.begin():
        cloture = (await bd.scalars(select(Cloture).where(Cloture.projet_id == projet_id))).one()
        cloture.message = suite
    assert (await admin.get(f"/projets/{projet_id}")).json()["cloture_message"] == suite
    racine = f"/projets/{projet_id}/cloture"
    retour = {"nature": "AMELIORATION", "titre": "Merci"}
    cree = (await admin.post(f"{racine}/retours", json=retour)).json()
    await admin.delete(f"{racine}/retours/{cree['id']}")
    assert (await admin.get(racine)).json()["courante"]["message"] is None
