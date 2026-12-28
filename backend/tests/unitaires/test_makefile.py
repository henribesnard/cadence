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
