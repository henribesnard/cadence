"""Passerelle LLM réelle : LiteLLM (image officielle du compose) et faux fournisseur.

Critères d'acceptation de `sessions/17-passerelle-llm.md`, contre la vraie passerelle :

- une clé virtuelle dépassant son budget est refusée par la passerelle ;
- la clé virtuelle est révoquée en fin de passe, y compris en cas d'échec, et ne sert plus ;
- les coûts remontés correspondent aux jetons du faux fournisseur et à la grille.

Banc : un réseau Docker propre au module, un PostgreSQL jetable (base de LiteLLM), le faux
fournisseur compatible OpenAI (`aides/faux_fournisseur_llm.py`, lancé dans l'image LiteLLM)
et LiteLLM, configuré par `generer_configuration` (même code que `cadence-passerelle`).
Aucune vraie clé, aucun accès réseau sortant : le jalon H03 n'est pas levé.
"""

import asyncio
import json
import secrets
import time
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any, cast

import docker
import httpx
import pytest
import yaml
from docker.models.containers import Container
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio.testing import WorkflowEnvironment

from aides.faux_fournisseur_llm import jetons_entree
from aides.passerelle import SEL_ESSAI, AgentConsommateur, AppelRefuse
from aides.pilotage import Banc, SessionJouet, creer_projet, evenements, passes
from cadence.adaptateurs.interface import OrdreDePasse
from cadence.adaptateurs.simule import Comportement, Scenario
from cadence.domaine.budgets import GrilleTarifaire, TarifModele
from cadence.domaine.etats.modele import Etat, TypePasse
from cadence.passerelle.client import ClientPasserelle, ErreurPasserelle
from cadence.passerelle.inference import AppelOutil, ClientInference, Texte, Usage
from cadence.passerelle.regles import (
    AccesCleApi,
    RouteFournisseur,
    alias_cle,
    cle_de_passe,
    cout_mesure,
    empreinte,
    generer_configuration,
    mesure_complete,
    modele_passerelle,
    variable_cle,
)
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import Acces
from cadence.pilotage.activites_passerelle import ActivitesPasserelle, ClePasseRefusee
from cadence.pilotage.types import DemandeClePasse

D = Decimal
COMPOSE = Path(__file__).resolve().parents[4] / "infra" / "docker-compose.dev.yml"
FAUX = Path(__file__).resolve().parents[2] / "aides" / "faux_fournisseur_llm.py"
ACCES = "faux-acces"
MODELES = ("simule-dev-a", "simule-dev-b", "simule-recette-a", "simule-recette-b", "faux-modele")
TARIF = TarifModele("faux", entree_eur_par_million=D(100), sortie_eur_par_million=D(400))
GRILLE = GrilleTarifaire(date(2026, 12, 8), D("0.10"), {m: TARIF for m in MODELES})
CLE_FOURNISSEUR = "cle-du-faux-fournisseur"  # valeur factice, propre au faux fournisseur
DELAI_DEMARRAGE = 240.0
DELAI_MAX = 120.0


def image_passerelle() -> str:
    """Image de LiteLLM lue dans le compose : les tests et le compose ne divergent jamais."""
    compose: dict[str, Any] = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))
    return str(compose["services"]["passerelle-llm"]["image"])


@dataclass(frozen=True)
class Litellm:
    url: str
    cle_maitre: str
    faux: Container

    def client(self) -> ClientPasserelle:
        return ClientPasserelle(self.url, self.cle_maitre)

    def requetes_fournisseur(self) -> list[dict[str, Any]]:
        sortie = self.faux.exec_run(
            [
                "python",
                "-c",
                "import urllib.request;"
                "print(urllib.request.urlopen('http://127.0.0.1:8000/requetes').read().decode())",
            ]
        )
        resultat: list[dict[str, Any]] = json.loads(cast(bytes, sortie.output))
        return resultat


def _attendre_postgres(conteneur: Container) -> None:
    fin = time.monotonic() + 60
    while time.monotonic() < fin:
        if conteneur.exec_run(["pg_isready", "-U", "postgres"]).exit_code == 0:
            return
        time.sleep(0.5)
    raise TimeoutError("PostgreSQL de la passerelle non prêt")


def _attendre_litellm(url: str, conteneur: Container) -> None:
    fin = time.monotonic() + DELAI_DEMARRAGE
    while time.monotonic() < fin:
        try:
            if httpx.get(f"{url}/health/readiness", timeout=2).status_code == 200:
                return
        except httpx.HTTPError:
            pass
        conteneur.reload()
        if conteneur.status == "exited":
            break
        time.sleep(1)
    journal = conteneur.logs(tail=40).decode(errors="replace")
    raise TimeoutError(f"LiteLLM non prêt :\n{journal}")


@pytest.fixture(scope="module")
def litellm(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Litellm]:
    client = docker.from_env()
    suffixe = uuid.uuid4().hex[:8]
    nom_reseau = f"cadence-essai-passerelle-{suffixe}"
    reseau = client.networks.create(nom_reseau)
    conteneurs: list[Container] = []
    dossier = tmp_path_factory.mktemp("passerelle")
    nom_faux = f"cadence-essai-passerelle-faux-{suffixe}"
    configuration = generer_configuration(
        [AccesCleApi(ACCES, "faux", MODELES)],
        GRILLE,
        {"faux": RouteFournisseur("openai", f"http://{nom_faux}:8000/v1")},
    )
    # Écriture en base toutes les secondes : la mesure de fin de passe arrive vite.
    configuration["general_settings"]["proxy_batch_write_at"] = 1
    fichier = dossier / "litellm.yaml"
    fichier.write_text(yaml.safe_dump(configuration), encoding="utf-8")
    fichier.chmod(0o644)
    mot_de_passe = secrets.token_urlsafe(16)
    cle_maitre = f"sk-essai-{secrets.token_urlsafe(24)}"
    image = image_passerelle()
    try:
        base = client.containers.run(
            "postgres:16.16",
            name=f"cadence-essai-passerelle-pg-{suffixe}",
            network=nom_reseau,
            environment={"POSTGRES_PASSWORD": mot_de_passe, "POSTGRES_DB": "litellm"},
            detach=True,
        )
        conteneurs.append(base)
        faux = client.containers.run(
            image,
            entrypoint=["python", "/faux/faux_fournisseur_llm.py", "8000"],
            name=nom_faux,
            network=nom_reseau,
            volumes={str(FAUX): {"bind": "/faux/faux_fournisseur_llm.py", "mode": "ro"}},
            detach=True,
        )
        conteneurs.append(faux)
        _attendre_postgres(base)
        passerelle = client.containers.run(
            image,
            command=["--config", "/app/config.yaml", "--port", "4000"],
            name=f"cadence-essai-passerelle-llm-{suffixe}",
            network=nom_reseau,
            environment={
                "LITELLM_MASTER_KEY": cle_maitre,
                "DATABASE_URL": (f"postgresql://postgres:{mot_de_passe}@{base.name}:5432/litellm"),
                "LITELLM_LOCAL_MODEL_COST_MAP": "True",
                variable_cle(ACCES): CLE_FOURNISSEUR,
            },
            volumes={str(fichier): {"bind": "/app/config.yaml", "mode": "ro"}},
            detach=True,
        )
        conteneurs.append(passerelle)
        # Aucun port publié : l'hôte joint le conteneur sur le réseau du banc.
        passerelle.reload()
        adresse = passerelle.attrs["NetworkSettings"]["Networks"][nom_reseau]["IPAddress"]
        url = f"http://{adresse}:4000"
        _attendre_litellm(url, passerelle)
        yield Litellm(url, cle_maitre, faux)
    finally:
        for conteneur in reversed(conteneurs):
            conteneur.remove(force=True)
        reseau.remove()


async def appeler(url: str, cle: str, modele: str, texte: str, sortie: int) -> httpx.Response:
    """Un appel de modèle, comme le fera l'agent, avec la clé virtuelle de sa passe."""
    async with httpx.AsyncClient(base_url=url, timeout=30) as client:
        return await client.post(
            "/v1/chat/completions",
            headers={"Authorization": f"Bearer {cle}"},
            json={
                "model": modele,
                "messages": [{"role": "user", "content": texte}],
                "max_tokens": sortie,
            },
        )


async def creer(litellm: Litellm, budget: Decimal | None) -> tuple[str, str]:
    passe_id = uuid.uuid4()
    cle = cle_de_passe(SEL_ESSAI, passe_id)
    alias = alias_cle(passe_id)
    await litellm.client().creer_cle(
        cle, alias, modele_passerelle(ACCES, "faux-modele"), budget, "3600s", {"essai": "oui"}
    )
    return cle, alias


async def test_cle_depassant_son_budget_refusee_par_la_passerelle(litellm: Litellm) -> None:
    # Un appel (5 mots, 3 jetons de sortie) coûte 0,0017 € ; budget de 0,002 €.
    cle, _ = await creer(litellm, D("0.002"))
    modele = modele_passerelle(ACCES, "faux-modele")
    statuts: list[int] = []
    corps: list[dict[str, Any]] = []
    for _ in range(15):
        reponse = await appeler(litellm.url, cle, modele, "un deux trois quatre cinq", 3)
        statuts.append(reponse.status_code)
        corps.append(reponse.json())
        if statuts[-3:] == [422, 422, 422]:
            break
        await asyncio.sleep(0.3)
    assert statuts[-3:] == [422, 422, 422], statuts
    assert corps[-1]["error"]["type"] == "budget_exceeded"
    # Au plus deux appels acceptés : le second part encore sous le budget (0,0017 < 0,002).
    assert 1 <= statuts.count(200) <= 2, statuts
    etat = await litellm.client().etat_cle(empreinte(cle))
    assert etat is not None and etat.depense_courante >= D("0.002")


async def test_cle_revoquee_refusee_et_revocation_idempotente(litellm: Litellm) -> None:
    cle, alias = await creer(litellm, None)
    modele = modele_passerelle(ACCES, "faux-modele")
    assert (await appeler(litellm.url, cle, modele, "bonjour", 2)).status_code == 200
    client = litellm.client()
    trace = empreinte(cle)
    assert await client.bloquer_cle(trace) is True
    refus = await appeler(litellm.url, cle, modele, "bonjour", 2)
    assert refus.status_code == 401
    assert "blocked" in refus.json()["error"]["message"]
    # Révocation idempotente ; la clé révoquée garde son compteur temps réel.
    assert await client.bloquer_cle(trace) is True
    etat = await client.etat_cle(trace)
    assert etat is not None and etat.statut == "revoked"
    assert etat.depense_temps_reel is not None and etat.depense_temps_reel > 0
    # Suppression, idempotente elle aussi ; la dépense en base reste lisible.
    assert await client.supprimer_cle(alias) is True
    assert await client.supprimer_cle(alias) is False
    assert await client.bloquer_cle(trace) is False
    etat = await client.etat_cle(trace)
    assert etat is not None and etat.statut == "deleted"
    assert (await appeler(litellm.url, cle, modele, "bonjour", 2)).status_code == 401
    # Une clé inconnue n'existe pas pour la passerelle.
    assert await client.etat_cle(empreinte("sk-cadence-inconnue-0000000000")) is None


async def test_dialogue_flux_outil_et_budget_a_travers_la_passerelle(litellm: Litellm) -> None:
    """Session 33 : le client du dialogue contre le vrai LiteLLM, avec un modèle simulé."""
    cle, alias = await creer(litellm, D("0.01"))
    modele = modele_passerelle(ACCES, "faux-modele")
    inference = ClientInference(litellm.url)
    messages = [{"role": "user", "content": "un deux trois"}]
    outil = {
        "type": "function",
        "function": {"name": "afficher_reponse", "parameters": {"type": "object"}},
    }

    recus = [f async for f in inference.repondre(cle, modele, messages, [outil], jetons_max=4)]
    [appel] = [f for f in recus if isinstance(f, AppelOutil)]
    assert (appel.nom, json.loads(appel.arguments)) == (
        "afficher_reponse",
        {"question": "AVANCEMENT"},
    )
    assert Usage(3, 4) in recus

    recus = [f async for f in inference.repondre(cle, modele, messages, jetons_max=4)]
    textes = [f.texte for f in recus if isinstance(f, Texte)]
    assert len(textes) > 1 and "".join(textes).split() == ["ok"] * 4
    assert Usage(3, 4) in recus

    # Le budget de la clé tient même si le code du dialogue se trompait, puis elle ne sert plus.
    async with asyncio.timeout(30):
        while True:
            try:
                async for _ in inference.repondre(cle, modele, messages, jetons_max=30):
                    pass
            except ErreurPasserelle:
                break
            await asyncio.sleep(0.3)
    assert await litellm.client().supprimer_cle(alias) is True
    with pytest.raises(ErreurPasserelle):
        async for _ in inference.repondre(cle, modele, messages, jetons_max=1):
            pass


async def test_couts_remontes_egaux_aux_jetons_du_fournisseur_et_a_la_grille(
    litellm: Litellm,
) -> None:
    cle, _ = await creer(litellm, D(1))
    modele = modele_passerelle(ACCES, "faux-modele")
    textes = [("un deux trois", 4), ("quatre cinq six sept huit neuf", 10), ("dix", 1)]
    for texte, sortie in textes:
        reponse = await appeler(litellm.url, cle, modele, texte, sortie)
        assert reponse.status_code == 200
    client = litellm.client()
    await client.bloquer_cle(empreinte(cle))
    maintenant = datetime.now(UTC)
    etat = await client.etat_cle(empreinte(cle))
    assert etat is not None
    # Le compteur temps réel a déjà les trois appels ; le journal les rattrape par lots.
    assert etat.depense_temps_reel is not None and etat.depense_temps_reel > 0
    async with asyncio.timeout(30):
        while True:
            appels = await client.appels(
                empreinte(cle), maintenant - timedelta(days=1), maintenant + timedelta(days=1)
            )
            if mesure_complete(appels, etat.depense_courante):
                break
            await asyncio.sleep(0.5)
    assert len(appels) == 3
    mesure = cout_mesure(appels, "faux-modele", GRILLE)
    entree = sum(jetons_entree([{"content": t}]) for t, _ in textes)
    sortie = sum(s for _, s in textes)
    assert (mesure.jetons_entree, mesure.jetons_sortie, mesure.nb_appels) == (entree, sortie, 3)
    # 10 jetons à 100 €/M + 15 jetons à 400 €/M = 0,001 + 0,006 = 0,007 €, exactement.
    assert mesure.cout_eur == D("0.007000")
    # LiteLLM, réglé sur la même grille (en flottants), compte la même dépense.
    assert abs(etat.depense_courante - mesure.cout_eur) < D("1e-9")
    # Le fournisseur n'a vu que sa propre clé, jamais la clé virtuelle de la passe.
    vues = {r["authorization"] for r in litellm.requetes_fournisseur()}
    assert vues == {f"Bearer {CLE_FOURNISSEUR}"}


async def test_passe_reelle_cle_revoquee_meme_en_echec_et_cout_en_base(
    litellm: Litellm,
    env: WorkflowEnvironment,
    fabrique: async_sessionmaker[AsyncSession],
) -> None:
    projet_id, organisation = await creer_projet(
        fabrique, [SessionJouet("01", "Socle", fichiers=("src/a/**",))]
    )
    async with fabrique() as bd, bd.begin():
        bd.add(
            Acces(
                id=uuid7(),
                organisation_id=organisation,
                projet_id=projet_id,
                nom=ACCES,
                fournisseur="faux",
                type_acces="cle_api",
                modeles=list(MODELES),
            )
        )
    activites = ActivitesPasserelle(fabrique, GRILLE, litellm.client(), SEL_ESSAI)
    banc = Banc(
        env.client,
        fabrique,
        Scenario({("01", TypePasse.DEVELOPPEMENT, 1): Comportement.ECHEC_TECHNIQUE}),
        grille=GRILLE,
        passerelle=activites,
    )

    async def faire_appel(cle: str, ordre: OrdreDePasse) -> None:
        reponse = await appeler(
            litellm.url, cle, modele_passerelle(ACCES, ordre.modele or ""), "un deux", 5
        )
        if reponse.status_code != 200:
            raise AppelRefuse(reponse.status_code, reponse.text)

    agent = AgentConsommateur(banc.adaptateur, faire_appel)
    banc.agent = agent
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)

    assert bilan.etats == {"01": Etat.FUSIONNEE}
    assert agent.refus == []
    lignes = [p for _, p in await passes(fabrique, projet_id)]
    assert [p.type for p in lignes] == ["DEVELOPPEMENT", "DEVELOPPEMENT", "RECETTE"]
    assert lignes[0].etat == "ECHEC"
    # Chaque passe : 2 jetons d'entrée (100 €/M) et 5 de sortie (400 €/M) = 0,0022 €.
    for passe in lignes:
        assert (passe.jetons_entree, passe.jetons_sortie) == (2, 5)
        assert passe.cout_eur == D("0.0022")
    # Toutes les clés sont révoquées, y compris celle de la passe en échec : refusées.
    for passe in lignes:
        refus = await appeler(
            litellm.url, cle_de_passe(SEL_ESSAI, passe.id), modele_passerelle(ACCES, "x"), "a", 1
        )
        assert refus.status_code == 401
    revoquees = [e for _, e in await evenements(fabrique, projet_id)]
    assert [e.type for e in revoquees].count("passerelle.cle_revoquee") == 3
    # Essai négatif : réouvrir la clé d'une passe finie est refusé, elle ne renaît pas.
    with pytest.raises(ClePasseRefusee, match="déjà deleted"):
        await activites.ouvrir_cle_passe(
            DemandeClePasse(
                passe_id=lignes[0].id,
                projet_id=projet_id,
                organisation_id=organisation,
                session_numero="01",
                modele="simule-dev-a",
                budget_eur=None,
                duree_max=timedelta(hours=1),
                instant=datetime.now(UTC),
                evenement_id=uuid7(),
            )
        )


async def test_modeles_servis_lus_aupres_de_la_vraie_passerelle(litellm: Litellm) -> None:
    """S-32, D1 : exactement les noms de la configuration chargée ; un modèle ajouté sans mise à
    jour n'y figure pas, et la passerelle refuse bien tout appel vers lui."""
    client = litellm.client()
    assert await client.modeles_servis() == {modele_passerelle(ACCES, m) for m in MODELES}
    absent = modele_passerelle(ACCES, "modele-ajoute-depuis")
    cle = cle_de_passe(SEL_ESSAI, uuid.uuid4())
    await client.creer_cle(cle, f"essai-{uuid.uuid4().hex}", absent, D(1), "3600s", {})
    reponse = await appeler(litellm.url, cle, absent, "bonjour", 5)
    assert reponse.status_code == 400 and "Invalid model name" in reponse.text
