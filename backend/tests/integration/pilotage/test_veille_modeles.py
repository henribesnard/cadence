"""Veille des modèles (session 32) : workflow, activités et courriels, en base réelle et en
temps simulé, avec de faux fournisseurs (`httpx.MockTransport`) et de fausses CLI."""

import asyncio
import time
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from cryptography.fernet import Fernet
from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio.client import Client, WorkflowHandle
from temporalio.testing import WorkflowEnvironment

from aides.pilotage import REGLAGES_ESSAI, Banc, creer_projet, evenements
from cadence.adaptateurs.cli_abonnement import AdaptateurCliAbonnement
from cadence.api.pilote import EtatEssai, PiloteTemporal
from cadence.catalogue.sources import URL_MISTRAL, URL_OPENROUTER
from cadence.persistance.coffre import Coffre
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import (
    Acces,
    Agent,
    AnnonceModele,
    ListeModeles,
    Projet,
    SecretRef,
)
from cadence.pilotage.activites_veille import ActivitesVeille
from cadence.pilotage.escalade import RecapitulatifWorkflow
from cadence.pilotage.regles import id_recapitulatif, id_veille
from cadence.pilotage.types import EntreeRecapitulatif, EntreeVeille
from cadence.pilotage.veille_modeles import VeilleModelesWorkflow, planifier_veille
from unitaires.adaptateurs.test_annonces import VIBE, adaptateur, journaux

Fabrique = async_sessionmaker[AsyncSession]
CLE = "valeur-de-test-du-fournisseur"
AUTRE_CLE = "seconde-valeur-de-test"


def routeur(*modeles: str, **par_modele: dict[str, Any]) -> dict[str, Any]:
    data = [
        {
            "id": f"ed/{nom}",
            "name": f"Modèle {nom.upper()}",
            "context_length": 200000,
            "supported_parameters": ["tools"],
            "pricing": {"prompt": "0.000001", "completion": "0.000002"},
            **par_modele.get(nom, {}),
        }
        for nom in modeles
    ]
    return {"data": data, "total_count": len(data), "links": {"next": None}}


def studio(*modeles: str, **par_modele: dict[str, Any]) -> dict[str, Any]:
    capacites = {"completion_chat": True, "function_calling": True}
    return {
        "data": [{"id": n, "capabilities": capacites, **par_modele.get(n, {})} for n in modeles]
    }


@dataclass
class Fournisseurs:
    """Réponses des fournisseurs, changées par le test ; garde les clés reçues."""

    reponses: dict[str, Any] = field(default_factory=dict)
    par_cle: dict[str, Any] = field(default_factory=dict)
    appels: list[tuple[str, str | None]] = field(default_factory=list)

    def __call__(self, requete: httpx.Request) -> httpx.Response:
        cle = requete.headers.get("authorization")
        self.appels.append((str(requete.url), cle))
        reponse = self.par_cle.get(cle or "", self.reponses[str(requete.url)])
        if isinstance(reponse, type) and issubclass(reponse, Exception):
            raise reponse("panne simulée")
        if isinstance(reponse, httpx.Response):
            return httpx.Response(reponse.status_code, content=reponse.content)
        return httpx.Response(200, json=reponse)


@dataclass
class Monde:
    env: WorkflowEnvironment
    fabrique: Fabrique
    fournisseurs: Fournisseurs
    banc: Banc
    coffre: Coffre
    projet: uuid.UUID
    organisation: uuid.UUID
    tours: int = 0

    async def acces(self, nom: str, fournisseur: str, modeles: list[str], **v: Any) -> uuid.UUID:
        """Accès du projet ; `cle` est rangée au coffre comme par l'écran."""
        cle = v.pop("cle", None)
        projet = v.pop("projet", self.projet)
        identifiant = uuid7()
        async with self.fabrique() as bd, bd.begin():
            if cle is not None:
                ref = SecretRef(
                    organisation_id=self.organisation,
                    projet_id=projet,
                    nom=f"acces/{nom}",
                    coffre_chemin="x",
                )
                bd.add(ref)
                await bd.flush()
                await self.coffre.ranger(bd, self.organisation, ref.id, cle)
                v["secret_ref_id"] = ref.id
            bd.add(
                Acces(
                    id=identifiant,
                    organisation_id=self.organisation,
                    projet_id=projet,
                    nom=nom,
                    fournisseur=fournisseur,
                    modeles=modeles,
                    **{"type_acces": "cle_api", **v},
                )
            )
        return identifiant

    async def agent(self, fournisseur: str, modele: str, **valeurs: Any) -> None:
        async with self.fabrique() as bd, bd.begin():
            bd.add(
                Agent(
                    organisation_id=self.organisation,
                    fournisseur=fournisseur,
                    modele=modele,
                    **{"adaptateur": "moteur_neutre", "type_acces": "cle_api", **valeurs},
                )
            )

    async def verifier(self, sauter: bool = False) -> WorkflowHandle[Any, Any]:
        """Une vérification complète, comme celle du jour. `sauter` : l'horloge simulée saute les
        attentes entre deux tentatives."""
        self.tours += 1
        handle = await self.banc.client.start_workflow(
            VeilleModelesWorkflow.run,
            EntreeVeille(self.organisation),
            id=f"veille-{self.organisation}-{self.tours}",
            task_queue=self.banc.file,
        )
        await (asyncio.wait_for(handle.result(), 60) if sauter else self.banc.fin(handle))
        return handle

    async def demain(self) -> None:
        await self.env.sleep(timedelta(days=1))

    async def liste(self, fournisseur: str) -> ListeModeles:
        async with self.fabrique() as bd:
            return (
                await bd.scalars(
                    select(ListeModeles).where(
                        ListeModeles.organisation_id == self.organisation,
                        ListeModeles.fournisseur == fournisseur,
                    )
                )
            ).one()

    async def annonces(self) -> list[tuple[str, str]]:
        async with self.fabrique() as bd:
            lignes = await bd.scalars(
                select(AnnonceModele)
                .where(AnnonceModele.organisation_id == self.organisation)
                .order_by(AnnonceModele.id)
            )
            return [(a.nature, a.modele) for a in lignes]

    async def agents(self) -> list[Agent]:
        async with self.fabrique() as bd:
            return list(
                await bd.scalars(select(Agent).filter_by(organisation_id=self.organisation))
            )

    @property
    def courriels(self) -> list[Any]:
        return list(self.banc.notifieur.courriels)


@pytest.fixture
async def monde(env: WorkflowEnvironment, fabrique: Fabrique) -> Monde:
    coffre = Coffre(Fernet.generate_key().decode())
    fournisseurs = Fournisseurs({URL_MISTRAL: studio("m1"), URL_OPENROUTER: routeur("a", "b")})
    projet, organisation = await creer_projet(fabrique, [])
    veille = ActivitesVeille(
        fabrique, {}, coffre, environ={}, transport=httpx.MockTransport(fournisseurs)
    )
    banc = Banc(env.client, fabrique, veille=veille)
    return Monde(env, fabrique, fournisseurs, banc, coffre, projet, organisation)


async def test_nouveau_modele_annonce_une_fois_au_recapitulatif(monde: Monde) -> None:
    """Critère 1 : à l'écran tout de suite, au récapitulatif du jour, jamais en urgence."""
    await monde.acces("routeur", "openrouter", ["ed/a"])
    async with monde.banc.worker():
        recapitulatif = await monde.banc.client.start_workflow(
            RecapitulatifWorkflow.run,
            EntreeRecapitulatif(monde.projet, monde.organisation, REGLAGES_ESSAI),
            id=id_recapitulatif(monde.projet),
            task_queue=monde.banc.file,
        )
        await monde.verifier()
        assert await monde.annonces() == []
        await monde.demain()
        assert monde.courriels == []  # aucun changement : aucun récapitulatif

        monde.fournisseurs.reponses[URL_OPENROUTER] = routeur("a", "b", "c")
        await monde.verifier()
        assert await monde.annonces() == [("NOUVEAU", "ed/c")]
        assert monde.courriels == []
        await monde.demain()
        [courriel] = monde.courriels
        assert courriel.sujet.endswith("1 changement chez vos fournisseurs de modèles")
        assert "Modèle C (ed/c) : nouveau chez OpenRouter" in courriel.corps
        assert "http://tableau.exemple.test/agents" in courriel.corps

        await monde.verifier()
        await monde.demain()
        assert len(monde.courriels) == 1
        assert await monde.annonces() == [("NOUVEAU", "ed/c")]
        await monde.banc.annuler(recapitulatif)
    async with monde.fabrique() as bd:
        # Rien n'est utilisé sans l'accord du porteur.
        assert (
            list(await bd.scalars(select(Agent).filter_by(organisation_id=monde.organisation)))
            == []
        )
        acces = (await bd.scalars(select(Acces).filter_by(projet_id=monde.projet))).one()
        assert acces.modeles == ["ed/a"]


async def test_deux_projets_un_seul_recapitulatif_porte_l_annonce(monde: Monde) -> None:
    second = uuid7()
    async with monde.fabrique() as bd, bd.begin():
        bd.add(Projet(id=second, organisation_id=monde.organisation, nom="Autre", depot="e/autre"))
    await monde.acces("routeur", "openrouter", ["ed/a"])
    await monde.acces("routeur", "openrouter", ["ed/a"], projet=second)
    async with monde.banc.worker():
        recapitulatifs = [
            await monde.banc.client.start_workflow(
                RecapitulatifWorkflow.run,
                EntreeRecapitulatif(projet, monde.organisation, REGLAGES_ESSAI),
                id=id_recapitulatif(projet),
                task_queue=monde.banc.file,
            )
            for projet in (monde.projet, second)
        ]
        await monde.verifier()
        monde.fournisseurs.reponses[URL_OPENROUTER] = routeur("a", "b", "c")
        await monde.verifier()
        await monde.demain()
        assert len(monde.courriels) == 1
        for r in recapitulatifs:
            await monde.banc.annuler(r)


async def test_sans_changement_aucune_ecriture_inutile(monde: Monde) -> None:
    """Critère 2 : seules les dates de la vérification changent."""
    await monde.acces("routeur", "openrouter", ["ed/a"])
    await monde.agent("openrouter", "ed/a")

    async def versions() -> tuple[Any, ...]:
        async with monde.fabrique() as bd:
            agent = await bd.scalar(
                text("SELECT xmin::text FROM agent WHERE organisation_id = :o"),
                {"o": monde.organisation},
            )
            return (
                agent,
                await monde.annonces(),
                len(await evenements(monde.fabrique, monde.projet)),
            )

    async with monde.banc.worker():
        await monde.verifier()
        avant, liste = await versions(), await monde.liste("openrouter")
        await monde.demain()
        await monde.verifier()
    apres = await monde.liste("openrouter")
    assert await versions() == avant
    assert apres.modeles == liste.modeles
    assert apres.verifiee_le > liste.verifiee_le


PANNES: dict[str, tuple[Any, str]] = {
    "vide": ({"data": []}, "ILLISIBLE"),
    "tronquee": ({**routeur("b"), "total_count": 9}, "ILLISIBLE"),
    "illisible": (httpx.Response(200, content=b"<html>"), "ILLISIBLE"),
    "autre_forme": ({"objet": 1}, "ILLISIBLE"),
    "401": (httpx.Response(401), "CLE_REFUSEE"),
    "403": (httpx.Response(403), "CLE_REFUSEE"),
    "429": (httpx.Response(429), "INJOIGNABLE"),
    "500": (httpx.Response(500), "INJOIGNABLE"),
    "delai": (httpx.ReadTimeout, "INJOIGNABLE"),
    "reseau": (httpx.ConnectError, "INJOIGNABLE"),
}


@pytest.mark.parametrize("cas", PANNES)
async def test_panne_d_un_fournisseur_sans_effet_sur_le_reste(monde: Monde, cas: str) -> None:
    """Critère 3 : aucun modèle retiré à tort, l'autre fournisseur est lu quand même."""
    reponse, etat = PANNES[cas]
    await monde.acces("routeur", "openrouter", ["ed/a"], cle=AUTRE_CLE)
    await monde.acces("studio", "mistral", ["m1"], cle=CLE)
    await monde.agent("openrouter", "ed/a")
    async with monde.banc.worker():
        await monde.verifier()
        avant = await monde.liste("openrouter")
        monde.fournisseurs.reponses[URL_OPENROUTER] = reponse
        monde.fournisseurs.reponses[URL_MISTRAL] = studio("m1", "m2")
        for _ in range(4):
            await monde.demain()
            handle = await monde.verifier(sauter=True)
    lue = await monde.liste("openrouter")
    assert (lue.etat, lue.modeles, lue.lue_le) == (etat, avant.modeles, avant.lue_le)
    assert lue.message
    assert await monde.annonces() == [("NOUVEAU", "m2")]
    async with monde.fabrique() as bd:
        agent = (
            await bd.scalars(select(Agent).filter_by(organisation_id=monde.organisation))
        ).one()
        assert agent.retire_le is None
    # Critère 4 : ni l'histoire Temporal, ni la base n'ont la clé en clair.
    histoire = (await handle.fetch_history()).to_json()
    for valeur in (CLE, AUTRE_CLE):
        assert valeur not in histoire
        assert valeur not in repr((lue.message, lue.modeles))
    assert (URL_MISTRAL, f"Bearer {CLE}") in monde.fournisseurs.appels
    assert monde.courriels == []


async def test_cle_absente_dite_sans_appel(monde: Monde) -> None:
    await monde.acces("studio", "mistral", ["m1"])
    await monde.acces("maison", "inconnu", ["x"])
    async with monde.banc.worker():
        await monde.verifier()
    assert (await monde.liste("mistral")).etat == "SANS_CLE"
    assert (await monde.liste("inconnu")).etat == "NON_PRISE_EN_CHARGE"
    assert monde.fournisseurs.appels == []


@pytest.mark.parametrize("coffre", [None, "autre"])
async def test_coffre_illisible_par_le_worker_dit_la_variable(
    monde: Monde, coffre: str | None, caplog: pytest.LogCaptureFixture
) -> None:
    """D6 : la clé est enregistrée ; la ressaisir ne servirait à rien."""
    await monde.acces("studio", "mistral", ["m1"], cle=CLE)
    monde.banc.veille = ActivitesVeille(
        monde.fabrique,
        {},
        Coffre(Fernet.generate_key().decode()) if coffre else None,
        environ={},
        transport=httpx.MockTransport(monde.fournisseurs),
    )
    async with monde.banc.worker():
        await monde.verifier()
    lue = await monde.liste("mistral")
    assert lue.etat == "COFFRE_ILLISIBLE" and lue.message is not None
    assert "le worker ne peut pas lire le coffre" in lue.message
    assert "CADENCE_COFFRE_CLE" in lue.message and "enregistrez" not in lue.message
    assert monde.fournisseurs.appels == []
    assert CLE not in caplog.text


async def test_reponse_au_compte_gouttes_arretee_au_delai_et_notee(
    monde: Monde, monkeypatch: pytest.MonkeyPatch
) -> None:
    """D7 : chaque morceau arrive à temps, la réponse jamais. Deux clés : un seul délai."""
    monkeypatch.setattr("cadence.catalogue.commande.DELAI_S", 0.3)
    morceaux = 0

    class SansFin(httpx.AsyncByteStream):
        async def __aiter__(self) -> AsyncIterator[bytes]:
            nonlocal morceaux
            while True:
                morceaux += 1
                yield b" "
                await asyncio.sleep(0.02)

    async def repondre(requete: httpx.Request) -> httpx.Response:
        if str(requete.url) == URL_MISTRAL:
            return httpx.Response(200, stream=SansFin())
        return httpx.Response(200, json=routeur("a"))

    second = uuid7()
    async with monde.fabrique() as bd, bd.begin():
        bd.add(Projet(id=second, organisation_id=monde.organisation, nom="Autre", depot="e/autre"))
    await monde.acces("studio", "mistral", ["m1"], cle=CLE)
    await monde.acces("studio", "mistral", ["m1"], cle=AUTRE_CLE, projet=second)
    await monde.acces("routeur", "openrouter", ["ed/a"])
    monde.banc.veille = ActivitesVeille(
        monde.fabrique, {}, monde.coffre, environ={}, transport=httpx.MockTransport(repondre)
    )
    debut = time.monotonic()
    async with monde.banc.worker():
        await monde.verifier(sauter=True)
    assert time.monotonic() - debut < 10
    assert morceaux > 0
    assert (await monde.liste("mistral")).etat == "INJOIGNABLE"
    assert (await monde.liste("openrouter")).etat == "LUE"


async def test_deux_cles_dont_une_refusee_aucun_retrait_deduit(monde: Monde) -> None:
    """Un modèle que seule la clé en panne voit (affiné) n'est pas « retiré »."""
    second = uuid7()
    async with monde.fabrique() as bd, bd.begin():
        bd.add(Projet(id=second, organisation_id=monde.organisation, nom="Autre", depot="e/autre"))
    await monde.acces("studio", "mistral", ["m1"], cle=CLE)
    await monde.acces("studio", "mistral", ["affine"], cle=AUTRE_CLE, projet=second)
    monde.fournisseurs.par_cle[f"Bearer {AUTRE_CLE}"] = studio("m1", "affine")
    async with monde.banc.worker():
        await monde.verifier()
        assert set((await monde.liste("mistral")).modeles) == {"m1", "affine"}
        monde.fournisseurs.par_cle[f"Bearer {AUTRE_CLE}"] = httpx.Response(401)
        for _ in range(3):
            await monde.demain()
            await monde.verifier()
    lue = await monde.liste("mistral")
    assert lue.etat == "INCOMPLETE"
    assert "absent_depuis" not in lue.modeles["affine"]
    assert await monde.annonces() == []


async def _courriel_parti(monde: Monde, veille: WorkflowHandle[Any, Any], nombre: int) -> None:
    """Attend la fin du courriel immédiat que cette vérification a détaché, horloge arrêtée."""
    enfant = f"{veille.id}-{veille.result_run_id}-{monde.organisation}"
    await monde.banc.fin(monde.banc.client.get_workflow_handle(enfant))
    assert len(monde.courriels) == nombre


async def test_modele_utilise_qui_va_disparaitre_un_courriel_immediat(monde: Monde) -> None:
    """Une annonce, un courriel : il n'est pas répété au récapitulatif. Un modèle non utilisé
    n'en provoque aucun."""
    await monde.acces("studio", "mistral", ["m1"], cle=CLE)
    await monde.agent("mistral", "m1")
    fin = (datetime.now(UTC) + timedelta(days=2)).date()
    async with monde.banc.worker():
        monde.fournisseurs.reponses[URL_MISTRAL] = studio("m1", "m2")
        await monde.verifier()
        annonce = {"deprecation": f"{fin}T00:00:00Z", "deprecation_replacement_model": "m3"}
        monde.fournisseurs.reponses[URL_MISTRAL] = studio("m1", "m2", m1=annonce, m2=annonce)
        veille = await monde.verifier()
        await _courriel_parti(monde, veille, 1)
        [courriel] = monde.courriels
        assert "un modèle que vous utilisez va disparaître" in courriel.sujet
        assert f"m1 : retrait annoncé le {fin:%d/%m/%Y} chez Mistral" in courriel.corps
        assert "remplaçant indiqué : m3" in courriel.corps
        assert "« Projet jouet »" in courriel.corps
        assert "m2" not in courriel.corps
        await monde.verifier()

        # Le jour venu : retiré, dit une fois, et plus jamais choisi. (La date change plutôt que
        # l'horloge : après un workflow détaché, le serveur de test ne saute plus le temps.)
        passee = {"deprecation": "2026-12-01T00:00:00Z"}
        monde.fournisseurs.reponses[URL_MISTRAL] = studio("m1", "m2", m1=passee, m2=annonce)
        veille = await monde.verifier()
        await _courriel_parti(monde, veille, 2)
        assert "retiré par Mistral" in monde.courriels[1].corps
    async with monde.fabrique() as bd:
        agent = (
            await bd.scalars(select(Agent).filter_by(organisation_id=monde.organisation))
        ).one()
        assert agent.retire_le is not None and agent.exclu is False
    types = [e.type for _, e in await evenements(monde.fabrique, monde.projet)]
    assert types.count("modele.obsolete") == types.count("modele.retire") == 1
    assert types.count("notification.envoyee") == 2


async def test_modele_exclu_ou_projet_archive_ni_courriel_ni_reintegration(monde: Monde) -> None:
    await monde.acces("studio", "mistral", ["m1", "m2", "m3"], cle=CLE)
    await monde.agent("mistral", "m1", exclu=True)
    monde.fournisseurs.reponses[URL_MISTRAL] = studio("m1", "m2", "m3")
    async with monde.banc.worker():
        await monde.verifier()
        monde.fournisseurs.reponses[URL_MISTRAL] = studio("m2", "m3")
        await monde.demain()
        await monde.verifier()
        await monde.demain()
        await monde.verifier()
        assert await monde.annonces() == []
        async with monde.fabrique() as bd, bd.begin():
            agent = (
                await bd.scalars(select(Agent).filter_by(organisation_id=monde.organisation))
            ).one()
            assert agent.exclu is True and agent.retire_le is not None
            await bd.execute(
                update(Projet).where(Projet.id == monde.projet).values(archive_le=datetime.now(UTC))
            )
        appels = len(monde.fournisseurs.appels)
        await monde.verifier()
        assert len(monde.fournisseurs.appels) == appels
    assert monde.courriels == []


async def test_nom_stable_qui_change_de_version_ni_annonce_ni_courriel(monde: Monde) -> None:
    """D3 a et c, jusqu'au catalogue : ce que le projet utilise répond toujours."""
    await monde.acces("studio", "mistral", ["grand-latest", "moyen"], cle=CLE)
    for modele in ("grand-latest", "moyen"):
        await monde.agent("mistral", modele)
    alias = {"grand-1": {"aliases": ["grand-latest"]}}
    monde.fournisseurs.reponses[URL_MISTRAL] = studio("grand-1", "moyen", "x", **alias)
    async with monde.banc.worker():
        await monde.verifier()
        monde.fournisseurs.reponses[URL_MISTRAL] = studio(
            "grand-2",
            "moyen-2512",
            "x",
            **{"grand-2": {"aliases": ["grand-latest"]}, "moyen-2512": {"aliases": ["moyen"]}},
        )
        for _ in range(4):
            await monde.demain()
            await monde.verifier()
    assert all(a.retire_le is None for a in await monde.agents())
    assert monde.courriels == []
    async with monde.fabrique() as bd:
        lignes = await bd.scalars(
            select(AnnonceModele).filter_by(organisation_id=monde.organisation)
        )
        annonces = {(a.nature, a.modele): a.donnees.get("utilise", False) for a in lignes}
    assert annonces == {
        ("NOUVEAU", "grand-2"): True,
        ("NOUVEAU", "moyen-2512"): True,
        ("RETIRE", "grand-1"): False,  # vraiment parti, mais personne ne s'en sert
    }


async def test_modele_exclu_jamais_annonce_sous_un_autre_nom(monde: Monde) -> None:
    """D5."""
    await monde.acces("studio", "mistral", ["m1"], cle=CLE)
    await monde.agent("mistral", "grand-latest", exclu=True)
    async with monde.banc.worker():
        await monde.verifier()
        monde.fournisseurs.reponses[URL_MISTRAL] = studio(
            "m1", "grand-2", "libre", **{"grand-2": {"aliases": ["grand-latest"]}}
        )
        await monde.demain()
        await monde.verifier()
    assert await monde.annonces() == [("NOUVEAU", "libre")]


async def test_serveur_de_courriel_en_panne_ne_retient_pas_la_verification(monde: Monde) -> None:
    await monde.acces("studio", "mistral", ["m1"], cle=CLE)
    notifieur = monde.banc.notifieur
    envoyer = notifieur.envoyer
    pannes = 2

    async def en_panne(courriel: Any) -> None:
        nonlocal pannes
        if pannes:
            pannes -= 1
            raise OSError("serveur de courriel injoignable")
        await envoyer(courriel)

    notifieur.envoyer = en_panne
    monde.fournisseurs.reponses[URL_MISTRAL] = studio("m1", m1={"deprecation": "2099-01-01"})
    async with monde.banc.worker():
        veille = await monde.verifier()
        assert (await monde.liste("mistral")).etat == "LUE"
        await _courriel_parti(monde, veille, 1)


async def test_abonnement_lu_par_sa_cli_officielle(monde: Monde) -> None:
    """Sans image, sans CLI ou sans réponse : dit, et rien n'est retiré."""
    cli, runner = adaptateur("vibe", journaux(VIBE))
    muet = "cadence:debut-agent\ncadence:fin-agent 1\n"
    runner.sorties = [journaux(VIBE), *[muet] * 9]
    monde.banc.veille = ActivitesVeille(monde.fabrique, {"vibe": cli}, environ={})
    await monde.acces("vibe", "mistral", ["vibe-latest"], type_acces="abonnement")
    await monde.acces("claude", "anthropic", ["sonnet"], type_acces="abonnement")
    await monde.agent("mistral", "vibe-latest", adaptateur="vibe", type_acces="abonnement")
    async with monde.banc.worker():
        await monde.verifier()
        lue = await monde.liste("mistral")
        assert (lue.etat, set(lue.modeles)) == ("LUE", {"vibe-1", "vibe-2"})
        sans = await monde.liste("anthropic")
        assert sans.etat == "NON_PRISE_EN_CHARGE" and "pas configurée" in (sans.message or "")
        for _ in range(3):
            await monde.demain()
            await monde.verifier(sauter=True)
    apres = await monde.liste("mistral")
    assert (apres.etat, apres.modeles) == ("INJOIGNABLE", lue.modeles)
    assert await monde.annonces() == []
    assert isinstance(cli, AdaptateurCliAbonnement)


async def test_planification_quotidienne_creee_une_fois(client: Client) -> None:
    identifiant = f"essai-veille-{uuid.uuid4()}"
    assert await planifier_veille(client, identifiant, identifiant) is True
    planification = client.get_schedule_handle(identifiant)
    try:
        assert await planifier_veille(client, identifiant, identifiant) is False
        description = await planification.describe()
        assert description.schedule.spec.intervals[0].every == timedelta(days=1)
    finally:
        await planification.delete()


async def test_verifier_maintenant_depuis_l_api(monde: Monde) -> None:
    """Le bouton démarre le même workflow que la planification, une fois à la fois."""
    await monde.acces("routeur", "openrouter", ["ed/a"])
    pilote = PiloteTemporal(monde.banc.client, monde.banc.file, None)
    assert await pilote.etat_veille(monde.organisation) is EtatEssai.AUCUN
    assert await pilote.demarrer_veille(monde.organisation)
    assert not await pilote.demarrer_veille(monde.organisation)
    assert await pilote.etat_veille(monde.organisation) is EtatEssai.EN_COURS
    async with monde.banc.worker():
        handle = monde.banc.client.get_workflow_handle(id_veille(monde.organisation))
        await monde.banc.fin(handle)
    assert await pilote.etat_veille(monde.organisation) is EtatEssai.TERMINE
    assert (await monde.liste("openrouter")).etat == "LUE"
    assert await pilote.demarrer_veille(monde.organisation)  # une nouvelle, plus tard
