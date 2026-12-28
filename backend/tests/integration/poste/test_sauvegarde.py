"""Sauvegarde d'un poste (RL-19) : PostgreSQL et Temporal copiés et remis ensemble.

Le script tourne sur une infrastructure à part (autre nom de projet, autres ports) : celle des
autres essais, et celle du poste, ne sont jamais touchées.
"""

import os
import shutil
import socket
import subprocess
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from cadence.poste import PORTS

INFRA = Path(__file__).resolve().parents[4] / "infra"
COMPOSE = ("docker", "compose", "-f", str(INFRA / "docker-compose.dev.yml"))


def _ports_libres(nombre: int) -> list[int]:
    prises = [socket.socket() for _ in range(nombre)]
    try:
        for prise in prises:
            prise.bind(("127.0.0.1", 0))
        return [prise.getsockname()[1] for prise in prises]
    finally:
        for prise in prises:
            prise.close()


class Poste:
    def __init__(self, sauvegardes: Path, nom: str = "sauvegarde") -> None:
        postgres, temporal, interface = _ports_libres(3)
        self.sauvegardes = sauvegardes
        self.environnement = os.environ | {
            "COMPOSE_PROJECT_NAME": f"cadence-essai-{nom}-{os.getpid()}",
            "CADENCE_DEV_POSTGRES_PORT": str(postgres),
            "CADENCE_DEV_TEMPORAL_PORT": str(temporal),
            "CADENCE_DEV_TEMPORAL_UI_PORT": str(interface),
            "CADENCE_SAUVEGARDES": str(sauvegardes),
        }
        self.port = postgres
        self.utiliser("cadence")

    def utiliser(self, base: str, compte: str = "cadence:cadence", suite: str = "") -> None:
        """Base de `CADENCE_DATABASE_URL`, telle que `make` la transmet au script."""
        self.environnement["CADENCE_DATABASE_URL"] = (
            f"postgresql+asyncpg://{compte}@127.0.0.1:{self.port}/{base}{suite}"
        )

    def lancer(self, *commande: str, reussie: bool = True, delai: int = 120) -> str:
        fini = subprocess.run(
            commande, env=self.environnement, capture_output=True, text=True, timeout=delai
        )
        assert (fini.returncode == 0) is reussie, fini.stdout + fini.stderr
        return fini.stdout + fini.stderr

    def compose(self, *arguments: str) -> str:
        return self.lancer(*COMPOSE, *arguments)

    def sql(self, requete: str, base: str = "cadence") -> str:
        return self.compose(
            *("exec", "-T", "postgres", "psql", "-U", "cadence", "-d", base, "-tAc", requete)
        ).strip()

    def attendre(self) -> None:
        """Un volume neuf redémarre PostgreSQL une fois, après sa première réponse."""
        for _ in range(60):
            try:
                socket.create_connection(("127.0.0.1", self.port), timeout=1).close()
                self.sql("SELECT 1")
                return
            except (OSError, AssertionError):
                time.sleep(0.5)
        raise AssertionError("PostgreSQL ne répond pas")

    def bases(self) -> set[str]:
        return set(self.sql("SELECT datname FROM pg_database WHERE NOT datistemplate").split())

    def workflow(self, identifiant: str) -> None:
        self.compose(
            *("exec", "-T", "temporal", "temporal", "workflow", "start", "--type", "Essai"),
            *("--task-queue", "essai", "--workflow-id", identifiant),
        )

    def workflows(self) -> str:
        return self.compose("exec", "-T", "temporal", "temporal", "workflow", "list")

    def dossiers(self) -> list[Path]:
        return sorted(self.sauvegardes.iterdir())


@pytest.fixture
def poste(tmp_path: Path) -> Iterator[Poste]:
    poste = Poste(tmp_path / "sauvegardes")
    try:
        poste.compose("up", "--detach", "--wait", "postgres", "temporal")
        yield poste
    finally:
        # Volumes de ce projet d'essai seulement (`COMPOSE_PROJECT_NAME`).
        poste.compose("down", "--volumes")


SCRIPT = str(INFRA / "sauvegarde.sh")
ASSISTANT = (
    "CREATE ROLE cadence_assistant NOLOGIN; CREATE TABLE essai (texte text);"
    " GRANT SELECT ON essai TO cadence_assistant; INSERT INTO essai VALUES ('avant')"
)


@pytest.fixture
def machine_neuve(tmp_path: Path) -> Iterator[Poste]:
    """Une autre pile, volumes vides : ni rôle, ni base de la passerelle, ni migration."""
    neuve = Poste(tmp_path / "ailleurs", "neuve")
    try:
        yield neuve
    finally:
        neuve.compose("down", "--volumes")


def test_sauvegarder_puis_restaurer_les_deux_ensemble(poste: Poste) -> None:
    poste.sql("CREATE TABLE essai (texte text); INSERT INTO essai VALUES ('avant')")
    poste.workflow("avant-sauvegarde")
    dit = poste.lancer(SCRIPT, "sauvegarder")
    assert "Sauvegarde complète" in dit
    # R3 : la copie est sensible, et `.env` n'y est pas.
    assert "toutes les données" in dit and ".env" in dit and "CADENCE_COFFRE_CLE" in dit
    [sauvegarde] = poste.dossiers()
    assert sauvegarde.stat().st_mode & 0o077 == 0  # données du poste : le porteur seul
    assert {f.name for f in sauvegarde.iterdir()} == {"postgres.dump", "temporal.tar"}

    poste.sql("UPDATE essai SET texte = 'après'")
    poste.workflow("apres-sauvegarde")
    poste.lancer(SCRIPT, "restaurer", str(sauvegarde))
    assert poste.sql("SELECT texte FROM essai") == "avant"
    restaures = poste.workflows()
    assert "avant-sauvegarde" in restaures and "apres-sauvegarde" not in restaures
    # L'état d'avant la restauration a été gardé, au cas où.
    assert len(poste.dossiers()) == 2

    # Une moitié de sauvegarde n'est jamais restaurée.
    (sauvegarde / "temporal.tar").unlink()
    poste.sql("UPDATE essai SET texte = 'intact'")
    assert "Rien n'est restauré" in poste.lancer(
        SCRIPT, "restaurer", str(sauvegarde), reussie=False
    )
    assert poste.sql("SELECT texte FROM essai") == "intact"


def test_restaurer_sur_une_machine_neuve(poste: Poste, machine_neuve: Poste) -> None:
    """Recette du lot 3, D3 : rôle de l'assistant et base de la passerelle absents, tout doit
    pourtant revenir, en une commande."""
    poste.sql(ASSISTANT)
    poste.sql("CREATE DATABASE litellm")
    poste.sql("CREATE TABLE depense (eur int); INSERT INTO depense VALUES (7)", "litellm")
    poste.workflow("en-cours")
    poste.lancer(SCRIPT, "sauvegarder")
    [sauvegarde] = poste.dossiers()

    machine_neuve.lancer(SCRIPT, "restaurer", str(sauvegarde))
    assert machine_neuve.sql("SET ROLE cadence_assistant; SELECT texte FROM essai") == "SET\navant"
    assert machine_neuve.sql("SELECT eur FROM depense", "litellm") == "7"
    assert "en-cours" in machine_neuve.workflows()
    assert machine_neuve.bases() == {"cadence", "litellm", "postgres"}  # rien de provisoire


def _abimer(sauvegarde: Path, fichier: str) -> None:
    """Copie tronquée : son sommaire se lit, son contenu non."""
    chemin = sauvegarde / fichier
    contenu = chemin.read_bytes()
    chemin.write_bytes(contenu[: int(len(contenu) * 0.9)])


@pytest.mark.parametrize("abime", ["postgres.dump", "litellm.dump", "temporal.tar"])
def test_restauration_impossible_rien_ne_change(poste: Poste, abime: str) -> None:
    """D3 : jamais PostgreSQL d'un côté et Temporal de l'autre."""
    poste.sql(ASSISTANT)
    poste.sql("CREATE DATABASE litellm")
    poste.sql(
        "CREATE TABLE depense (eur int, note text);"
        " INSERT INTO depense SELECT n, md5(n::text) FROM generate_series(1, 5000) n",
        "litellm",
    )
    poste.sql("INSERT INTO essai SELECT md5(n::text) FROM generate_series(1, 5000) n")
    poste.workflow("avant-sauvegarde")
    poste.lancer(SCRIPT, "sauvegarder")
    [sauvegarde] = poste.dossiers()
    _abimer(sauvegarde, abime)

    poste.sql("TRUNCATE essai; INSERT INTO essai VALUES ('présent')")
    poste.sql("TRUNCATE depense", "litellm")
    poste.workflow("present")
    dit = poste.lancer(SCRIPT, "restaurer", str(sauvegarde), reussie=False)
    assert "Rien n'a changé" in dit or "Rien n'est restauré" in dit
    assert poste.sql("SELECT texte FROM essai") == "présent"
    assert poste.sql("SELECT count(*) FROM depense", "litellm") == "0"
    assert "present" in poste.workflows()
    assert poste.bases() == {"cadence", "litellm", "postgres"}


def _docker_qui(poste: Poste, dossier: Path, geste: str) -> None:
    """`docker` remplacé par un relais qui fait `geste` au moment de remplacer Temporal."""
    faux = dossier / "bin" / "docker"
    faux.parent.mkdir(exist_ok=True)
    faux.write_text(
        f'#!/bin/sh\ncase "$*" in *"mkdir .avant"*) {geste};; esac\n'
        f'exec {shutil.which("docker")} "$@"\n'
    )
    faux.chmod(0o755)
    poste.environnement["PATH"] = f"{faux.parent}:{os.environ['PATH']}"


def test_restauration_tuee_en_plein_echange_signalee_puis_reprise(
    poste: Poste, tmp_path: Path
) -> None:
    """Lot 4, A1 : tué net (`kill -9`), le script ne remet rien et ne dit rien. `make poste` le
    dit au démarrage, avec la commande à relancer."""
    poste.sql("CREATE TABLE essai (texte text); INSERT INTO essai VALUES ('avant')")
    poste.workflow("avant-sauvegarde")
    poste.lancer(SCRIPT, "sauvegarder")
    poste.lancer(SCRIPT, "controler")  # poste en ordre : rien à dire
    [sauvegarde] = poste.dossiers()
    poste.sql("UPDATE essai SET texte = 'présent'")
    poste.workflow("present")

    _docker_qui(poste, tmp_path, "kill -9 $PPID; exit 1")
    poste.lancer(SCRIPT, "restaurer", str(sauvegarde), reussie=False)
    assert poste.sql("SELECT texte FROM essai") == "avant"  # l'un sans l'autre
    poste.compose("up", "--detach", "--wait", "postgres", "temporal")  # ce que fait `make poste`
    dit = poste.lancer(SCRIPT, "controler", reussie=False)
    assert "coupée avant la fin" in dit
    assert f'make restaurer SAUVEGARDE="{sauvegarde}"' in dit

    # Une reprise qui échoue à son tour ne fait pas oublier que le poste est à moitié restauré.
    _docker_qui(poste, tmp_path, 'echo "panne simulée" >&2; exit 1')
    dit = poste.lancer(SCRIPT, "restaurer", str(sauvegarde), reussie=False)
    assert "panne simulée" in dit and "toujours pas finie" in dit
    assert "coupée avant la fin" in poste.lancer(SCRIPT, "controler", reussie=False)

    poste.environnement["PATH"] = os.environ["PATH"]
    poste.lancer(SCRIPT, "restaurer", str(sauvegarde))
    poste.lancer(SCRIPT, "controler")
    assert poste.sql("SELECT texte FROM essai") == "avant"
    restaures = poste.workflows()
    assert "avant-sauvegarde" in restaures and "present" not in restaures
    assert poste.bases() == {"cadence", "postgres"}


def test_panne_en_plein_echange_l_etat_d_avant_revient(poste: Poste, tmp_path: Path) -> None:
    """Les bases sont échangées, puis Docker lâche au moment de remplacer Temporal."""
    poste.sql("CREATE TABLE essai (texte text); INSERT INTO essai VALUES ('avant')")
    poste.lancer(SCRIPT, "sauvegarder")
    [sauvegarde] = poste.dossiers()
    poste.sql("UPDATE essai SET texte = 'présent'")
    poste.workflow("present")
    _docker_qui(poste, tmp_path, 'echo "panne simulée" >&2; exit 1')
    dit = poste.lancer(SCRIPT, "restaurer", str(sauvegarde), reussie=False)
    assert "panne simulée" in dit and "Rien n'a changé" in dit
    assert poste.sql("SELECT texte FROM essai") == "présent"
    assert "present" in poste.workflows()
    assert poste.bases() == {"cadence", "postgres"}


@contextmanager
def _connecte(poste: Poste, base: str = "cadence") -> Iterator[None]:
    """Un programme garde une connexion ouverte sur cette base, comme le fait le worker."""
    ouvert = subprocess.Popen(
        [*COMPOSE, "exec", "-T", "postgres", "psql", "-U", "cadence", "-d", base],
        env=poste.environnement,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    assert ouvert.stdin is not None and ouvert.stdout is not None
    try:
        ouvert.stdin.write("SELECT 'connecté';\n")
        ouvert.stdin.flush()
        while "connecté" not in ouvert.stdout.readline():
            pass
        yield
    finally:
        ouvert.stdin.close()
        ouvert.wait(timeout=30)


def test_refus_tant_que_cadence_tourne(poste: Poste) -> None:
    """Un worker en marche pendant l'échange écrirait dans l'ancien état."""
    poste.sql("CREATE TABLE essai (texte text)")
    with _connecte(poste):
        dit = poste.lancer(SCRIPT, "sauvegarder", reussie=False)
        assert "Cadence tourne encore" in dit


@pytest.mark.parametrize("geste", ["sauvegarder", "restaurer"])
def test_refus_quand_l_api_seule_vient_de_demarrer(poste: Poste, geste: str) -> None:
    """Sans demande reçue, l'API n'a encore ouvert aucune connexion à la base."""
    poste.sql("CREATE TABLE essai (texte text)")
    copie = []
    if geste == "restaurer":
        poste.lancer(SCRIPT, "sauvegarder")
        copie = [str(poste.dossiers()[0])]
    avant = len(poste.dossiers()) if poste.sauvegardes.exists() else 0
    with socket.create_server(("127.0.0.1", PORTS["l'API"])):
        dit = poste.lancer(SCRIPT, geste, *copie, reussie=False)
    assert "Cadence tourne encore : l'API (port 8000) répond" in dit
    assert (len(poste.dossiers()) if poste.sauvegardes.exists() else 0) == avant


# --- RL-36 : la base est celle de `CADENCE_DATABASE_URL`, pas celle du conteneur ----------------

PILOTE = "cadence_pilote"


def _conninfo(base: str) -> str:
    """`psql -d` prend un nom qui contient « = » pour une adresse de connexion."""
    return "dbname='" + base.replace("'", "\\'") + "'"


def _deux_bases(poste: Poste) -> None:
    """Le cas du pilote : la base par défaut existe, mais les projets sont ailleurs."""
    poste.sql(f"CREATE DATABASE {PILOTE}")
    for base, projets in (("cadence", 1), (PILOTE, 2)):
        poste.sql("CREATE TABLE projet (nom text)", base)
        for _ in range(projets):
            poste.sql("INSERT INTO projet VALUES (current_database())", base)


def test_base_au_nom_different_sauvegardee_puis_restauree(poste: Poste) -> None:
    _deux_bases(poste)
    poste.utiliser(PILOTE)
    poste.workflow("avant-sauvegarde")
    dit = poste.lancer(SCRIPT, "sauvegarder")
    assert f"« {PILOTE} », projets : 2" in dit
    # L'autre base n'y est pas : c'est dit, au cas où l'adresse serait la mauvaise.
    assert "contient aussi cadence, qui n'est pas dans cette copie" in dit
    [sauvegarde] = poste.dossiers()

    poste.sql("UPDATE projet SET nom = 'après'", PILOTE)
    poste.sql("UPDATE projet SET nom = 'intact'")
    poste.workflow("apres-sauvegarde")
    poste.lancer(SCRIPT, "restaurer", str(sauvegarde))
    assert poste.sql("SELECT DISTINCT nom FROM projet", PILOTE) == PILOTE
    assert poste.sql("SELECT nom FROM projet") == "intact"
    assert "apres-sauvegarde" not in poste.workflows()
    assert poste.bases() == {"cadence", PILOTE, "postgres"}


def test_copie_d_une_autre_base_jamais_restauree(poste: Poste) -> None:
    """Une ancienne version copiait la base par défaut et annonçait une copie complète."""
    _deux_bases(poste)
    poste.lancer(SCRIPT, "sauvegarder")
    [ancienne] = poste.dossiers()
    poste.utiliser(PILOTE)
    poste.workflow("present")
    dit = poste.lancer(SCRIPT, "restaurer", str(ancienne), reussie=False)
    assert f"contient la base « cadence », pas « {PILOTE} »" in dit and "Rien n'est restauré" in dit
    assert poste.sql("SELECT count(*) FROM projet", PILOTE) == "2"
    assert "present" in poste.workflows()
    assert poste.dossiers() == [ancienne]


@pytest.mark.parametrize("ouverte", [PILOTE, "cadence"])
def test_refus_quand_cadence_tourne_sur_l_une_ou_l_autre_base(poste: Poste, ouverte: str) -> None:
    """Sur la base par défaut aussi : Temporal, lui, est commun."""
    _deux_bases(poste)
    poste.lancer(SCRIPT, "sauvegarder")
    poste.utiliser(PILOTE)
    poste.lancer(SCRIPT, "sauvegarder")
    copies = poste.dossiers()
    with _connecte(poste, ouverte):
        for commande in (("sauvegarder",), ("restaurer", str(copies[-1]))):
            dit = poste.lancer(SCRIPT, *commande, reussie=False)
            assert "Cadence tourne encore" in dit and ouverte in dit
    assert poste.dossiers() == copies


def test_restauration_coupee_sur_cette_base_signalee_puis_reprise(
    poste: Poste, tmp_path: Path
) -> None:
    _deux_bases(poste)
    poste.utiliser(PILOTE)
    poste.lancer(SCRIPT, "sauvegarder")
    [sauvegarde] = poste.dossiers()
    poste.sql("UPDATE projet SET nom = 'après'", PILOTE)
    _docker_qui(poste, tmp_path, "kill -9 $PPID; exit 1")
    poste.lancer(SCRIPT, "restaurer", str(sauvegarde), reussie=False)
    poste.environnement["PATH"] = os.environ["PATH"]
    poste.compose("up", "--detach", "--wait", "postgres", "temporal")
    dit = poste.lancer(SCRIPT, "controler", reussie=False)
    assert f'make restaurer SAUVEGARDE="{sauvegarde}"' in dit
    poste.lancer(SCRIPT, "restaurer", str(sauvegarde))
    poste.lancer(SCRIPT, "controler")
    assert poste.sql("SELECT DISTINCT nom FROM projet", PILOTE) == PILOTE
    assert poste.bases() == {"cadence", PILOTE, "postgres"}


def test_restauration_coupee_par_une_ancienne_version(poste: Poste) -> None:
    """Elle portait sur la base par défaut, mais avait déjà pu remplacer Temporal."""
    _deux_bases(poste)
    poste.utiliser(PILOTE)
    poste.lancer(SCRIPT, "sauvegarder")
    [sauvegarde] = poste.dossiers()
    poste.sql("CREATE DATABASE cadence_avant")
    assert "ancienne version" in poste.lancer(SCRIPT, "controler", reussie=False)
    poste.lancer(SCRIPT, "restaurer", str(sauvegarde))
    poste.lancer(SCRIPT, "controler")
    assert poste.bases() == {"cadence", PILOTE, "postgres"}


def test_adresse_encodee_compte_a_part_et_machine_neuve(poste: Poste, machine_neuve: Poste) -> None:
    """Nom à encoder, paramètre après « ? », compte sans privilège ; puis une pile vide, où ni la
    base ni son contenu n'existent."""
    base, dans_l_adresse = (
        """Pilote d'été="1" 100%""",
        "Pilote%20d%27%C3%A9t%C3%A9%3D%221%22%20100%25",
    )
    for pile in (poste, machine_neuve):
        pile.compose("up", "--detach", "--wait", "postgres", "temporal")
        pile.attendre()
        pile.sql("CREATE ROLE \"chef@poste\" LOGIN PASSWORD 'a/b?c'", "postgres")
        pile.utiliser(dans_l_adresse, "chef%40poste:a%2Fb%3Fc", "?ssl=disable")
    poste.sql(f"""CREATE DATABASE "{base.replace('"', '""')}" OWNER "chef@poste\"""", "postgres")
    poste.sql(
        'SET ROLE "chef@poste"; CREATE TABLE projet (nom text);'
        " INSERT INTO projet VALUES ('avant')",
        _conninfo(base),
    )
    dit = poste.lancer(SCRIPT, "sauvegarder")
    assert f"« {base} », projets : 1" in dit
    assert "a/b?c" not in dit and "a%2Fb" not in dit
    [sauvegarde] = poste.dossiers()
    for pile in (poste, machine_neuve):
        pile.lancer(SCRIPT, "restaurer", str(sauvegarde))
        lu = pile.sql('SET ROLE "chef@poste"; SELECT nom FROM projet', _conninfo(base))
        assert lu == "SET\navant"
        assert "cadence_assistant" in pile.sql(
            "SELECT roleid::regrole FROM pg_auth_members WHERE member = '\"chef@poste\"'::regrole"
        )


def test_refus_clairs_sans_montrer_l_adresse(poste: Poste, machine_neuve: Poste) -> None:
    def refus(commande: str = "sauvegarder") -> str:
        dit = poste.lancer(SCRIPT, commande, reussie=False)
        assert "motdepasse" not in dit and "postgresql" not in dit
        return dit

    poste.utiliser("absente")
    assert "« absente » de CADENCE_DATABASE_URL n'existe pas" in refus()
    poste.utiliser("cadence", "cadence:motdepasse")
    assert "refuse le compte ou le mot de passe" in refus()
    poste.utiliser("litellm", "cadence:motdepasse")
    assert "réservée" in refus()
    poste.environnement["CADENCE_DATABASE_URL"] = ""
    assert "passer par make" in refus()
    # Un autre PostgreSQL, avec une base du même nom : rien n'est copié à sa place.
    machine_neuve.compose("up", "--detach", "--wait", "postgres")
    poste.environnement["CADENCE_DATABASE_URL"] = machine_neuve.environnement[
        "CADENCE_DATABASE_URL"
    ]
    assert "n'est pas dans le PostgreSQL du poste" in refus()
    poste.lancer(SCRIPT, "controler")
    assert not poste.sauvegardes.exists()
