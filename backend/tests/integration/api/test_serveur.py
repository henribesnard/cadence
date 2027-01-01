"""Écran « Serveur » par l'API : qui peut demander quoi, et ce que devient la demande (ADR 0035)."""

import asyncio
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path

import httpx
import pyotp
import pytest
from cryptography.fernet import Fernet
from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from aides.api import (
    CLE_SESSION,
    FauxPilote,
    application_de_test,
    client_http,
    configuration_api,
    connecter,
)
from cadence.api import serveur
from cadence.gestion_serveur import Demande, cle_des_demandes, lire_demande
from cadence.persistance.coffre import Coffre
from cadence.persistance.modeles import Audit, Projet, SecretRef, SecretValeur
from integration.api.conftest import autoriser

ETAT = """releve_le=1900000000
version=aaaaaaaaaaaa
version_du=1899990000
disponible=bbbbbbbbbbbb
disponible_le=1899999000
situation=actif
service=api 1
service=worker 0
disque_total=1000
disque_libre=400
memoire_totale=2000
memoire_disponible=900
sauvegarde_reglee=1
cle_gardee=0
sauvegarde_reussie=1899990000
sauvegarde_echec=0
restauration_reussie=0
restauration_echec=1
precedente=cccccccccccc
precedente_copie=1899980000
redemarrage_attendu=0
operation_coupee=
"""


Lecture = Callable[[], Awaitable[list[tuple[str, str, str | None]]]]


@dataclass
class FauxServeur:
    """Le socket que tient systemd, et ce qu'il répond."""

    dossier: Path
    reponse: bytes = b"OUI\n"
    recues: list[Demande] = field(default_factory=list)

    async def servir(self, lecteur: asyncio.StreamReader, ecrivain: asyncio.StreamWriter) -> None:
        ligne = await lecteur.read()
        self.recues.append(lire_demande(ligne, cle_des_demandes(CLE_SESSION), time.time()))
        ecrivain.write(self.reponse)
        await ecrivain.drain()
        ecrivain.close()


@pytest.fixture
async def machine(tmp_path: Path) -> AsyncIterator[FauxServeur]:
    faux = FauxServeur(tmp_path)
    (tmp_path / "etat").write_text(ETAT, encoding="utf-8")
    ecoute = await asyncio.start_unix_server(faux.servir, tmp_path / "demande.sock")
    yield faux
    ecoute.close()


@pytest.fixture
def application(
    environnement: dict[str, str],
    organisation: uuid.UUID,
    fabrique: async_sessionmaker[AsyncSession],
    machine: FauxServeur,
) -> FastAPI:
    config = configuration_api(
        environnement, organisation, CADENCE_GESTION_SERVEUR=str(machine.dossier)
    )
    return application_de_test(config, fabrique, FauxPilote())


@dataclass
class Porteur:
    client: httpx.AsyncClient
    secret: str

    def code(self, decalage: int = 30) -> str:
        return pyotp.TOTP(self.secret).at(time.time() + decalage)

    async def agir(self, action: str, code: str | None = None) -> httpx.Response:
        return await self.client.post("/serveur/actions", json={"action": action, "code": code})


@pytest.fixture
async def porteur(
    application: FastAPI, fabrique: async_sessionmaker[AsyncSession], organisation: uuid.UUID
) -> AsyncIterator[Porteur]:
    await autoriser(fabrique, organisation, "porteur")
    async with client_http(application) as client:
        yield Porteur(client, await connecter(client, "porteur"))


@pytest.fixture
def audits(fabrique: async_sessionmaker[AsyncSession], organisation: uuid.UUID) -> Lecture:
    async def lire() -> list[tuple[str, str, str | None]]:
        async with fabrique() as bd:
            lus = await bd.scalars(
                select(Audit)
                .where(Audit.organisation_id == organisation, Audit.action.like("serveur.%"))
                .order_by(Audit.cree_le)
            )
            return [(a.login, a.action, a.resultat) for a in lus]

    return lire


async def test_l_etat_du_serveur_se_lit(porteur: Porteur, machine: FauxServeur) -> None:
    lu = (await porteur.client.get("/serveur")).json()
    assert lu["gere"] and lu["version"] == "aaaaaaaaaaaa" and lu["disponible"] == "bbbbbbbbbbbb"
    assert lu["services"] == [
        {"nom": "api", "en_marche": True},
        {"nom": "worker", "en_marche": False},
    ]
    assert lu["sauvegarde"]["reglee"] and not lu["sauvegarde"]["cle_gardee"]
    assert lu["sauvegarde"]["restauration_reussie_le"] is None
    assert lu["action"] is None and lu["historique"] == [] and lu["operation_coupee"] is None

    (machine.dossier / "action").write_text(
        "id=1\naction=mettre-a-jour\nacteur=porteur\ndebut=1900000000\netape=Copie\ndetail=\n"
        "resultat=en-cours\n",
        encoding="utf-8",
    )
    (machine.dossier / "historique").write_text(
        "a\tsauvegarder\tx (SSH)\t1\t2\treussie\tFaite.\nligne abîmée\n"
        "b\trevenir\tporteur\tx\t4\tinterrompue\tCoupée.\n",
        encoding="utf-8",
    )
    lu = (await porteur.client.get("/serveur")).json()
    assert lu["action"]["resultat"] == "en-cours" and lu["action"]["etape"] == "Copie"
    assert [(a["id"], a["resultat"]) for a in lu["historique"]] == [
        ("b", "interrompue"),
        ("a", "reussie"),
    ]
    # Une seule action à la fois : refusée avant même de déranger le serveur, code compris.
    refus = await porteur.agir("mettre-a-jour", porteur.code())
    assert refus.status_code == 409 and "en cours" in refus.json()["detail"]
    assert machine.recues == []


async def test_fichiers_absents_ou_abimes(porteur: Porteur, machine: FauxServeur) -> None:
    (machine.dossier / "etat").write_bytes(b"\xff\xfe=\x00\nversion\ndisque_total=-3\n" * 50)
    lu = await porteur.client.get("/serveur")
    assert lu.status_code == 200 and lu.json()["version"] is None
    (machine.dossier / "etat").unlink()
    assert (await porteur.client.get("/serveur")).json()["gere"] is True


async def test_entretien_sans_code_et_consigne(
    porteur: Porteur, machine: FauxServeur, audits: Lecture
) -> None:
    for action in ("sauvegarder", "essayer-restauration", "essayer-courriel"):
        recue = await porteur.agir(action)
        assert recue.status_code == 202, recue.text
        assert machine.recues[-1].action == action and machine.recues[-1].compte == "porteur"
        assert machine.recues[-1].identifiant == recue.json()["id"]
    assert await audits() == [
        ("porteur", f"serveur.{a}", "ACCEPTEE")
        for a in ("sauvegarder", "essayer-restauration", "essayer-courriel")
    ]


@pytest.mark.parametrize("action", ["mettre-a-jour", "revenir", "reprendre", "annuler"])
async def test_changer_de_version_demande_un_code_neuf(
    porteur: Porteur, machine: FauxServeur, action: str
) -> None:
    for code in (None, "000000", porteur.code(0)):  # le dernier a servi à se connecter
        refus = await porteur.agir(action, code)
        assert refus.status_code == 403, refus.text
    assert machine.recues == []
    bon = porteur.code()
    assert (await porteur.agir(action, bon)).status_code == 202
    assert (await porteur.agir(action, bon)).status_code == 403
    assert [d.action for d in machine.recues] == [action]
    # La session reste ouverte après un code faux.
    assert (await porteur.client.get("/serveur")).status_code == 200


async def test_trop_de_codes_faux(porteur: Porteur, machine: FauxServeur) -> None:
    codes = [(await porteur.agir("annuler", "000000")).status_code for _ in range(6)]
    assert codes[0] == 403 and codes[-1] == 429
    assert (await porteur.agir("annuler", porteur.code())).status_code == 429
    assert machine.recues == []


async def test_revenir_sans_version_d_avant(porteur: Porteur, machine: FauxServeur) -> None:
    (machine.dossier / "etat").write_text("version=a\n", encoding="utf-8")
    assert (await porteur.agir("revenir", porteur.code())).status_code == 409
    assert machine.recues == []


async def test_hors_de_la_liste(porteur: Porteur, machine: FauxServeur) -> None:
    for action in ("journaux-api", "restaurer", "sauvegarder\n", "", "--aide"):
        assert (await porteur.agir(action)).status_code == 422
    for service in ("outils", "..%2f.env", "api;id"):
        assert (await porteur.client.get(f"/serveur/journaux/{service}")).status_code in (404, 422)
    assert machine.recues == []


async def test_seul_un_administrateur_connecte(
    application: FastAPI,
    machine: FauxServeur,
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
    porteur: Porteur,
) -> None:
    await autoriser(fabrique, organisation, "relectrice", "RELECTEUR")
    async with client_http(application) as relectrice, client_http(application) as personne:
        secret = await connecter(relectrice, "relectrice")
        for client, attendu in ((relectrice, 403), (personne, 401)):
            code = pyotp.TOTP(secret).at(time.time() + 30)
            for action in ("mettre-a-jour", "sauvegarder"):
                corps = {"action": action, "code": code}
                assert (await client.post("/serveur/actions", json=corps)).status_code == attendu
            for chemin in ("/serveur", "/serveur/mesures", "/serveur/journaux/api"):
                assert (await client.get(chemin)).status_code == attendu
    ailleurs = await porteur.client.post(
        "/serveur/actions",
        json={"action": "sauvegarder"},
        headers={"origin": "https://ailleurs.example.net"},
    )
    assert ailleurs.status_code == 403 and machine.recues == []


async def test_refus_et_silence_du_serveur_sont_dits(
    porteur: Porteur, machine: FauxServeur, audits: Lecture, monkeypatch: pytest.MonkeyPatch
) -> None:
    machine.reponse = b"NON\ntrop de demandes depuis une heure : r\xc3\xa9essayez plus tard\n"
    refus = await porteur.agir("sauvegarder")
    assert refus.status_code == 409
    assert refus.json()["detail"].startswith("Trop de demandes depuis une heure")
    for muette in (b"", b"n'importe quoi\n"):
        machine.reponse = muette
        assert (await porteur.agir("sauvegarder")).status_code == 503
    (machine.dossier / "demande.sock").unlink()
    monkeypatch.setattr(serveur, "ATTENTE_S", 1)
    assert "n'a pas répondu" in (await porteur.agir("sauvegarder")).json()["detail"]
    assert await audits() == [("porteur", "serveur.sauvegarder", "REFUSEE")] * 4


async def test_journaux_sans_la_cle_enregistree_dans_reglages(
    porteur: Porteur,
    machine: FauxServeur,
    application: FastAPI,
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
) -> None:
    """Cette clé n'est que dans la base : le serveur ne sait pas la masquer, l'API si."""
    cle = "cle-saisie-dans-reglages"
    coffre = application.state.contexte.coffre_secrets
    assert isinstance(coffre, Coffre)
    perdue = Fernet(Fernet.generate_key()).encrypt(b"autre").decode()
    async with fabrique() as bd, bd.begin():
        projet = Projet(organisation_id=organisation, nom="Essai", depot="a/b")
        bd.add(projet)
        await bd.flush()
        for nom, chiffree in (("ESSAI", coffre.chiffrer(cle)), ("PERDUE", perdue)):
            reference = SecretRef(
                organisation_id=organisation, projet_id=projet.id, nom=nom, coffre_chemin=nom
            )
            bd.add(reference)
            await bd.flush()
            bd.add(
                SecretValeur(
                    organisation_id=organisation,
                    secret_ref_id=reference.id,
                    valeur_chiffree=chiffree,
                )
            )
    machine.reponse = f"OUI\nligne utile\nclé {cle}\n".encode()
    lu = await porteur.client.get("/serveur/journaux/worker")
    assert lu.status_code == 200 and cle not in lu.text and "ligne utile" in lu.json()["texte"]
    assert machine.recues[-1].action == "journaux-worker"


async def test_mesures_indisponibles(porteur: Porteur, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("cadence.api.routes.serveur.PROMETHEUS", "http://127.0.0.1:9")
    assert (await porteur.client.get("/serveur/mesures")).status_code == 503


async def test_sur_un_poste_il_n_y_a_rien_a_gerer(
    environnement: dict[str, str],
    organisation: uuid.UUID,
    fabrique: async_sessionmaker[AsyncSession],
) -> None:
    await autoriser(fabrique, organisation, "porteur")
    application = application_de_test(configuration_api(environnement, organisation), fabrique)
    async with client_http(application) as client:
        await connecter(client, "porteur")
        lu = (await client.get("/serveur")).json()
        assert lu["gere"] is False and lu["version"] is None
        for chemin in ("/serveur/mesures", "/serveur/journaux/api"):
            assert (await client.get(chemin)).status_code == 404
        refus = await client.post("/serveur/actions", json={"action": "sauvegarder"})
        assert refus.status_code == 404
