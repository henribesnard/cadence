"""La garde tourne dans l'image de LiteLLM, sans le code de Cadence : ce qu'elle en reprend."""

import ast
from pathlib import Path

from cadence.passerelle.regles import PREFIXE_ALIAS, PREFIXE_ALIAS_ASSISTANT

GARDE = Path(__file__).resolve().parents[4] / "infra" / "passerelle" / "garde_sortie.py"


def test_la_garde_reconnait_les_cles_de_cadence() -> None:
    affectations = {
        n.targets[0].id: n.value
        for n in ast.parse(GARDE.read_text(encoding="utf-8")).body
        if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)
    }
    reconnues = ast.literal_eval(affectations["CLES_DE_CADENCE"])
    assert reconnues == (PREFIXE_ALIAS, PREFIXE_ALIAS_ASSISTANT)
