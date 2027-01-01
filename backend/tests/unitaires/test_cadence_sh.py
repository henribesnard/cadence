"""Questions posées par `sudo cadence`, essayées sans serveur : fonction lue dans le script."""

import re
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[3] / "infra" / "serveur" / "cadence.sh"
CLE = "0123456789abcdefFIN42z"


@pytest.fixture
def reglages(tmp_path: Path) -> Path:
    (tmp_path / "cle").write_text(CLE, encoding="utf-8")
    return tmp_path


def _confirmer(reglages: Path, entree: str) -> subprocess.CompletedProcess[str]:
    trouvee = re.search(
        r"^confirmer_cle\(\) \{.*?^\}", SCRIPT.read_text(encoding="utf-8"), re.M | re.S
    )
    assert trouvee
    programme = f"""set -euo pipefail
sauvegarde_reglee() {{ true; }}
getent() {{ echo "x:x:0:0:x:{reglages}:/bin/sh"; }}
echec() {{ echo "ARRÊT : $1" >&2; exit 1; }}
reglages_restic="{reglages}"
{trouvee[0]}
confirmer_cle
"""
    return subprocess.run(
        ["/bin/bash", "-c", programme], input=entree, capture_output=True, text=True, timeout=20
    )


def test_reponse_vide_ou_incomplete_la_question_est_reposee(reglages: Path) -> None:
    rendu = _confirmer(reglages, f"\nN42z\n{CLE}\n  FIN42z \r\n")
    assert rendu.returncode == 0, rendu.stderr
    assert rendu.stdout.count("Il en faut 6") == 3
    assert (reglages / "cle-gardee").exists()
    # Les commandes à taper sur chaque système, jamais la clé.
    assert "PowerShell" in rendu.stdout and "macOS, Linux" in rendu.stdout
    assert "FIN42z" not in rendu.stdout + rendu.stderr


@pytest.mark.parametrize("entree", ["", "\n", "faux\n", "autre6\n"])
def test_sans_la_bonne_fin_rien_n_est_note(reglages: Path, entree: str) -> None:
    rendu = _confirmer(reglages, entree)
    assert rendu.returncode == 1
    assert "ARRÊT" in rendu.stderr
    assert not (reglages / "cle-gardee").exists()


def test_commande_donnee_rend_les_six_caracteres(reglages: Path) -> None:
    """Fichier enregistré sous Windows compris : fins de ligne CRLF."""
    fichier = reglages / "cadence-recuperation.env"
    commande = re.search(r"grep '\^CLE=' .*", SCRIPT.read_text(encoding="utf-8"))
    assert commande
    for fin in ("\n", "\r\n"):
        fichier.write_bytes(f"ADRESSE=x{fin}CLE={CLE}{fin}AUTRE=y{fin}".encode())
        rendu = subprocess.run(
            ["/bin/bash", "-c", commande[0]],
            cwd=reglages,
            capture_output=True,
            text=True,
            check=True,
        )
        assert rendu.stdout == "FIN42z\n"
