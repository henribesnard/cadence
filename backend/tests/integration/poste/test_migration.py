"""Transfert d'un poste vers un serveur, côté poste (session 36, ADR 0032) : un seul Cadence
actif, et le retour possible tant que le serveur n'a rien fait."""

import base64
import re
import stat
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from cadence.api import application
from cadence.config import Configuration, charger_configuration
from cadence.pilotage import worker
from cadence.poste_migre import PosteMigre, refuser_si_migre
from integration.poste.test_sauvegarde import SCRIPT, Poste

BASE = "cadence_pilote"
SERVEUR = "https://cadence.example.org"


@pytest.fixture
def poste(tmp_path: Path) -> Iterator[Poste]:
    poste = Poste(tmp_path / "copies", "migration")
    cle = rsa.generate_private_key(public_exponent=65537, key_size=2048).private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.TraditionalOpenSSL,
        serialization.NoEncryption(),
    )
    temporal = poste.environnement["CADENCE_DEV_TEMPORAL_PORT"]
    poste.environnement |= {
        "CADENCE_TEMPORAL_ADDRESS": f"127.0.0.1:{temporal}",
        "CADENCE_TEMPORAL_TASK_QUEUE": "file-du-poste",
        "CADENCE_COFFRE_CLE": Fernet.generate_key().decode(),
        "CADENCE_API_CLE_SESSION": Fernet.generate_key().decode(),
        "CADENCE_API_CLE_CHIFFREMENT": Fernet.generate_key().decode(),
        "CADENCE_GITHUB_OAUTH_CLIENT_ID": "essai",
        "CADENCE_GITHUB_OAUTH_CLIENT_SECRET": Fernet.generate_key().decode(),
        "CADENCE_GITHUB_ORCH_APP_ID": "1",
        "CADENCE_GITHUB_ORCH_INSTALLATION_ID": "1",
        "CADENCE_GITHUB_ORCH_LOGIN": "essai[bot]",
        "CADENCE_GITHUB_ORCH_PRIVATE_KEY": base64.b64encode(cle).decode(),
    }
    poste.utiliser(BASE)
    try:
        poste.compose("up", "--detach", "--wait", "postgres", "temporal")
        poste.sql(f"CREATE DATABASE {BASE}")
        poste.sql(
            "CREATE TABLE passe (etat text); INSERT INTO passe VALUES ('EN_COURS'), ('TERMINEE')",
            BASE,
        )
        yield poste
    finally:
        poste.compose("down", "--volumes")


def bases(poste: Poste) -> set[str]:
    lues = set(poste.sql("SELECT datname FROM pg_database WHERE NOT datistemplate").split())
    return {b for b in lues if b.startswith(BASE)}


async def test_transfert_refuse_puis_fait_puis_annule(poste: Poste) -> None:
    configuration: Configuration = charger_configuration(poste.environnement)

    # Une passe en cours finirait ici pendant que le serveur la refait.
    dit = poste.lancer(SCRIPT, "migrer", SERVEUR, reussie=False)
    assert "Du travail est en cours" in dit and bases(poste) == {BASE}
    dit = poste.lancer(SCRIPT, "migrer", "http://cadence.example.org", reussie=False)
    assert "sous la forme https://" in dit
    poste.sql("UPDATE passe SET etat = 'TERMINEE'", BASE)

    dit = poste.lancer(SCRIPT, "migrer", SERVEUR)
    assert "CE POSTE NE PILOTE PLUS RIEN" in dit
    [dossier] = poste.sauvegardes.iterdir()
    assert stat.S_IMODE(dossier.stat().st_mode) == 0o700
    assert {f.name for f in dossier.iterdir()} == {
        *("postgres.dump", "temporal.tar", "comptes.txt", "configuration.env", "migration.env"),
    }
    exporte = (dossier / "configuration.env").read_text()
    for nom in ("CADENCE_COFFRE_CLE", "CADENCE_API_CLE_CHIFFREMENT"):
        assert poste.environnement[nom] in exporte and poste.environnement[nom] not in dit
    assert bases(poste) == {f"{BASE}_migre"}

    # Rien ne redémarre ici, et chacun dit pourquoi.
    with pytest.raises(PosteMigre, match=f"transféré vers {SERVEUR} le .* Rien n'est démarré ici"):
        await refuser_si_migre(configuration)
    for geste in ("sauvegarder", "controler"):
        assert SERVEUR in poste.lancer(SCRIPT, geste, reussie=False)
    assert SERVEUR in poste.lancer(SCRIPT, "restaurer", str(dossier), reussie=False)
    assert SERVEUR in poste.lancer(SCRIPT, "migrer", SERVEUR, reussie=False)

    # Le retour demande le code que le serveur donne en s'arrêtant.
    assert "cadence abandonner" in poste.lancer(SCRIPT, "revenir", reussie=False)
    poste.environnement["CODE"] = "faux"
    assert "pas celui de ce transfert" in poste.lancer(SCRIPT, "revenir", reussie=False)
    trouve = re.search(r"^CODE=(\w+)$", (dossier / "migration.env").read_text(), re.M)
    assert trouve and trouve[1] not in dit
    poste.environnement["CODE"] = trouve[1]
    assert "pilote de nouveau vos projets" in poste.lancer(SCRIPT, "revenir")
    assert bases(poste) == {BASE} and poste.sql("SELECT count(*) FROM passe", BASE) == "2"
    await refuser_si_migre(configuration)
    assert "rien à reprendre" in poste.lancer(SCRIPT, "revenir", reussie=False)


async def test_postgresql_injoignable_l_erreur_habituelle_parle(poste: Poste) -> None:
    poste.compose("stop", "postgres")
    await refuser_si_migre(charger_configuration(poste.environnement))


@pytest.mark.parametrize("entree", [worker.main, application.main])
def test_worker_et_api_s_arretent_avec_l_explication(
    entree: Callable[[], int], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    async def transfere(_: Configuration) -> None:
        raise PosteMigre("Ce poste a été transféré.")

    monkeypatch.setattr(worker, "refuser_si_migre", transfere)
    monkeypatch.setattr(application, "refuser_si_migre", transfere)
    monkeypatch.setattr(application, "_application_du_service", lambda _: None)
    monkeypatch.setattr(application, "options_serveur", lambda *_: None)
    monkeypatch.setattr(worker, "exiger_le_sel", lambda _: None)
    adresse = "postgresql+asyncpg://cadence:cadence@127.0.0.1:1/cadence"
    monkeypatch.setenv("CADENCE_DATABASE_URL", adresse)
    monkeypatch.setenv("CADENCE_TEMPORAL_ADDRESS", "127.0.0.1:1")
    assert entree() == 2
    assert "Ce poste a été transféré." in capsys.readouterr().err
