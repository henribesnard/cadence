"""L'assistant se sert d'une clé ajoutée depuis l'interface, au tarif confirmé et sous son plafond
(session 34, livrable 7). Base réelle, passerelle et modèle simulés."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

import httpx
import pytest
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from aides.dialogue import Jeu
from aides.modele import FauxModele, outil, texte
from aides.passerelle import FaussePasserelle
from cadence.passerelle.regles import ROUTES_CONVERSATION, nom_gere
from cadence.persistance.modeles import Acces, Agent, CleAcces, ServiceCompatible, TarifModele
from integration.api.test_assistant import (
    application,
    config_api,
    demander,
    depenses,
    grille,
    jeu,
    modele,
    passerelle,
)

__all__ = ["application", "config_api", "grille", "jeu", "modele", "passerelle"]

Fabrique = async_sessionmaker[AsyncSession]
MODELE = "modele-ajoute"


@pytest.fixture
async def ajoute(fabrique: Fabrique, jeu: Jeu) -> uuid.UUID:
    """La clé du jeu devient un accès réglé par Cadence, avec un modèle hors de la grille."""
    async with fabrique() as bd, bd.begin():
        fournisseur = await bd.scalar(select(Acces.fournisseur).where(Acces.id == jeu.cle_api))
        cle = await bd.get_one(Acces, jeu.cle_api)
        cle.modeles, cle.service_revision, cle.service_faite = [MODELE], 1, 1
        await bd.flush()
        commun = {
            "organisation_id": jeu.organisation,
            "fournisseur": fournisseur,
            "modele": MODELE,
        }
        bd.add(
            Agent(
                **commun,
                type_acces="cle_api",
                adaptateur="moteur_neutre",
                appel_outils=True,
                ajoute_le=datetime.now(UTC),
            )
        )
        bd.add(
            TarifModele(
                **commun,
                devise="EUR",
                entree=Decimal(2),
                sortie=Decimal(6),
                entree_eur=Decimal(2),
                sortie_eur=Decimal(6),
                taux=Decimal(1),
                confirme_le=datetime.now(UTC),
                confirme_par="porteur",
            )
        )
    return jeu.cle_api


async def test_l_assistant_compte_au_tarif_confirme(
    admin: httpx.AsyncClient,
    jeu: Jeu,
    ajoute: uuid.UUID,
    modele: FauxModele,
    passerelle: FaussePasserelle,
    fabrique: Fabrique,
) -> None:
    passerelle.servis = {nom_gere(ajoute, MODELE)}
    modele.scenario = [
        outil("consulter", sections=["avancement"]),
        texte("Une session."),
    ]
    await demander(admin, jeu, "Raconte")
    [cle] = passerelle.cles.values()
    assert cle.modele == nom_gere(ajoute, MODELE) and cle.budget is not None
    [cout] = await depenses(fabrique, jeu)
    # Deux appels de 1 000 jetons lus et 100 écrits, à 2 € et 6 € par million, sur sa limite.
    assert (cout.montant_eur, cout.acces_id) == (Decimal("0.0052"), ajoute)
    # Le plafond de l'assistant l'arrête comme tout autre accès.
    await admin.put(f"{jeu.url}/plafond", json={"plafond_eur": "0"})
    libre = (await admin.get(jeu.url)).json()["texte_libre"]
    assert libre["disponible"] is False and "à 0 €" in libre["motif"]


async def test_service_par_adresse_jamais_interroge_sans_la_garde(
    admin: httpx.AsyncClient,
    jeu: Jeu,
    ajoute: uuid.UUID,
    modele: FauxModele,
    passerelle: FaussePasserelle,
    fabrique: Fabrique,
) -> None:
    async with fabrique() as bd, bd.begin():
        acces = await bd.get_one(Acces, ajoute)
        # Le fournisseur appartient à la clé ; ses accès suivent.
        ancien, acces.cle.fournisseur = acces.fournisseur, "service-essai"
        for table in (Agent, TarifModele):
            await bd.execute(
                update(table)
                .where(table.modele == MODELE, table.fournisseur == ancien)
                .values(fournisseur="service-essai")
            )
        bd.add(
            ServiceCompatible(
                organisation_id=acces.organisation_id,
                identifiant="service-essai",
                nom="Service",
                adresse="https://llm.exemple.fr/v1",
            )
        )
    passerelle.servis = {nom_gere(ajoute, MODELE)}
    passerelle.garde = False
    modele.scenario = [outil("consulter", sections=["avancement"]), texte("Une session.")]
    await demander(admin, jeu, "Raconte")
    assert passerelle.cles == {} and len(modele.scenario) == 2
    passerelle.garde = True
    await demander(admin, jeu, "Raconte")
    [cle] = passerelle.cles.values()
    assert cle.routes == ROUTES_CONVERSATION


async def test_pas_en_service_sans_tarif_ou_retire_l_assistant_ne_l_utilise_pas(
    admin: httpx.AsyncClient,
    jeu: Jeu,
    ajoute: uuid.UUID,
    passerelle: FaussePasserelle,
    fabrique: Fabrique,
) -> None:
    passerelle.servis = set()
    libre = (await admin.get(jeu.url)).json()["texte_libre"]
    assert not libre["disponible"] and "ne sert pas encore" in libre["motif"]

    passerelle.servis = {nom_gere(ajoute, MODELE)}
    assert (await admin.get(jeu.url)).json()["texte_libre"]["disponible"] is True
    async with fabrique() as bd, bd.begin():
        await bd.execute(
            update(CleAcces).where(CleAcces.id == ajoute).values(retrait_le=datetime.now(UTC))
        )
    assert (await admin.get(jeu.url)).json()["texte_libre"]["disponible"] is False
    async with fabrique() as bd, bd.begin():
        await bd.execute(update(CleAcces).where(CleAcces.id == ajoute).values(retrait_le=None))
        await bd.execute(delete(TarifModele))
    libre = (await admin.get(jeu.url)).json()["texte_libre"]
    assert libre["disponible"] is False and "Il manque le prix" in libre["motif"]


async def test_exclu_un_modele_ajoute_ne_repond_que_choisi(
    admin: httpx.AsyncClient,
    jeu: Jeu,
    ajoute: uuid.UUID,
    modele: FauxModele,
    passerelle: FaussePasserelle,
    fabrique: Fabrique,
) -> None:
    """Règle du lot 3, sur une clé ajoutée ici : exclu, il ne sert que si le porteur le choisit ;
    choisi puis retiré avec sa clé, personne ne le remplace."""
    passerelle.servis = {nom_gere(ajoute, MODELE)}
    async with fabrique() as bd, bd.begin():
        await bd.execute(update(Agent).where(Agent.modele == MODELE).values(exclu=True))
    lue = (await admin.get(jeu.url)).json()
    assert f"Vous avez exclu « {MODELE} »" in lue["texte_libre"]["motif"]
    assert lue["modeles_possibles"] == [MODELE] and passerelle.cles == {}

    assert (await admin.put(f"{jeu.url}/modele", json={"modele": MODELE})).status_code == 200
    modele.scenario = [outil("consulter", sections=["avancement"]), texte("Une session.")]
    await demander(admin, jeu, "Raconte")
    assert {c.modele for c in passerelle.cles.values()} == {nom_gere(ajoute, MODELE)}

    async with fabrique() as bd, bd.begin():
        await bd.execute(
            update(CleAcces).where(CleAcces.id == ajoute).values(retrait_le=datetime.now(UTC))
        )
    lue = (await admin.get(jeu.url)).json()
    assert lue["texte_libre"]["disponible"] is False and lue["modeles_possibles"] == []
