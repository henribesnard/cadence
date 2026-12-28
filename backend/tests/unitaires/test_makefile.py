"""Valeurs de développement local du Makefile (défaut P2-7 du pilote réel)."""

import os
import re
import shutil
import socket
import subprocess
from pathlib import Path

import pytest
from sqlalchemy.engine import make_url

from cadence import poste

MAKEFILE = Path(__file__).resolve().parents[2] / "Makefile"


def _variables(dossier: Path, **surcharges: str) -> dict[str, str]:
    """Base de données des variables de `make` (`-p`, sans rien exécuter). Le Makefile est
    copié sous `dossier` : ni le `.env` du dépôt ni les CADENCE_* du shell ne s'appliquent."""
    if shutil.which("make") is None:
        pytest.fail("make introuvable sur le PATH", pytrace=False)
    environnement = {
        nom: valeur for nom, valeur in os.environ.items() if not nom.startswith("CADENCE_")
    }
    environnement.update(surcharges)
    copie = dossier / "backend" / "Makefile"
    copie.parent.mkdir()
    shutil.copy(MAKEFILE, copie)
    sortie = subprocess.run(
        ["make", "-pn", "infra-up"],  # noqa: S607
        cwd=copie.parent,
        env=environnement,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return dict(re.findall(r"^(CADENCE_\w+) :?= (.*)$", sortie, re.MULTILINE))


def test_valeurs_par_defaut_de_developpement(tmp_path: Path) -> None:
    variables = _variables(tmp_path)
    assert variables["CADENCE_DATABASE_URL"].endswith("@127.0.0.1:5432/cadence")
    assert variables["CADENCE_TEMPORAL_ADDRESS"] == "127.0.0.1:7233"


def test_ports_de_developpement_suivis_sans_reecrire_les_adresses(tmp_path: Path) -> None:
    variables = _variables(
        tmp_path,
        CADENCE_DEV_POSTGRES_PORT="5544",
        CADENCE_DEV_POSTGRES_DB="essai",
        CADENCE_DEV_TEMPORAL_PORT="7244",
    )
    assert variables["CADENCE_DATABASE_URL"].endswith("@127.0.0.1:5544/essai")
    assert variables["CADENCE_TEMPORAL_ADDRESS"] == "127.0.0.1:7244"


def test_adresse_explicite_l_emporte(tmp_path: Path) -> None:
    explicite = "postgresql+asyncpg://u:p@127.0.0.1:6000/b"
    variables = _variables(
        tmp_path, CADENCE_DATABASE_URL=explicite, CADENCE_DEV_POSTGRES_PORT="5544"
    )
    assert variables["CADENCE_DATABASE_URL"] == explicite


def test_mot_de_passe_encode_dans_l_adresse(tmp_path: Path) -> None:
    """R5 (recette n° 2 de #35) : les séparateurs d'URL du mot de passe sont encodés, et
    SQLAlchemy relit exactement le mot de passe d'origine."""
    brut = "a/b@c:d%e?f#g[h]"  # valeur fictive de test, pas un secret
    variables = _variables(tmp_path, CADENCE_DEV_POSTGRES_PASSWORD=brut)
    adresse = make_url(variables["CADENCE_DATABASE_URL"])
    assert adresse.password == brut
    assert adresse.host == "127.0.0.1" and adresse.port == 5432
    assert adresse.database == "cadence" and adresse.username == "cadence"


def test_poste_refuse_de_doubler_un_cadence_en_marche(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Recette du lot 3, D5 : contrôlé avant de démarrer quoi que ce soit."""
    commandes = subprocess.run(
        ["make", "-n", "poste"],  # noqa: S607
        cwd=MAKEFILE.parent,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    assert commandes[0].endswith("python -m cadence.poste")
    # Lot 4, A1 : une restauration coupée est vue avant de lancer l'API ou le worker.
    controle = commandes.index("../infra/sauvegarde.sh controler")
    assert "up --detach --wait" in commandes[controle - 1]
    assert controle < next(i for i, c in enumerate(commandes) if "-j3 api worker" in c)
    with socket.create_server(("127.0.0.1", 0)) as autre, socket.socket() as libre:
        libre.bind(("127.0.0.1", 0))
        ports = {"l'API": autre.getsockname()[1], "l'interface": libre.getsockname()[1]}
        monkeypatch.setattr(poste, "PORTS", ports)
        assert poste.main() == 1
        assert "tourne déjà" in capsys.readouterr().err
        monkeypatch.setattr(poste, "PORTS", {"l'interface": ports["l'interface"]})
        assert poste.main() == 0
        # `infra/sauvegarde.sh` ne demande que l'API.
        monkeypatch.setattr("sys.argv", ["poste", "--api"])
        monkeypatch.setattr(poste, "PORTS", ports)
        assert poste.main() == 0
        assert capsys.readouterr().out == f"l'API (port {ports["l'API"]})\n"
        monkeypatch.setattr(poste, "PORTS", {"l'API": ports["l'interface"]})
        assert poste.main() == 0
        assert capsys.readouterr().out == "\n"


def _lancement(dossier: Path, cible: str, *env: str) -> list[str]:
    """Ce que `api` et `interface` reçoivent vraiment, avec `uv`, `pnpm` et `docker` factices."""
    depot, outils, vu = dossier / "depot", dossier / "outils", dossier / "vu"
    for chemin in (depot / "backend", depot / "infra", depot / "web", outils):
        chemin.mkdir(parents=True)
    shutil.copy(MAKEFILE, depot / "backend" / "Makefile")
    (depot / ".env").write_text("\n".join(env) + "\n", encoding="utf-8")
    temoin = f'#!/bin/sh\necho "$* VITE=$VITE_API_URL RACINE=$CADENCE_API_RACINE" >> "{vu}"\n'
    for script in (outils / "uv", outils / "pnpm", outils / "docker"):
        script.write_text(temoin, encoding="utf-8")
        script.chmod(0o755)
    (depot / "infra" / "sauvegarde.sh").write_text("#!/bin/sh\n", encoding="utf-8")
    (depot / "infra" / "sauvegarde.sh").chmod(0o755)
    environnement = {
        n: v for n, v in os.environ.items() if not n.startswith(("CADENCE_", "VITE_", "MAKE"))
    }
    subprocess.run(
        ["make", cible],  # noqa: S607
        cwd=depot / "backend",
        env=environnement | {"PATH": f"{outils}:{os.environ['PATH']}"},
        check=True,
        capture_output=True,
    )
    return vu.read_text(encoding="utf-8").splitlines()


@pytest.mark.parametrize("env", ["", "CADENCE_API_RACINE=\nVITE_API_URL="])
def test_poste_relie_l_interface_a_l_api(tmp_path: Path, env: str) -> None:
    """RL-37 : sans réglage à la main, `make poste` n'ouvre jamais les données d'exemple."""
    vu = _lancement(tmp_path, "poste", env)
    assert "run cadence-api VITE=/api RACINE=/api" in vu
    assert "dev VITE=/api RACINE=/api" in vu


def test_interface_seule_reste_sur_les_maquettes(tmp_path: Path) -> None:
    assert _lancement(tmp_path, "interface") == ["dev VITE= RACINE="]
