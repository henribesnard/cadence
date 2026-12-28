"""Un libellé français par type d'événement (RP-41) : la liste de l'interface suit le code."""

import ast
import json
import re
from pathlib import Path

from cadence.catalogue.veille import Nature

RACINE = Path(__file__).parents[3]
SOURCES = RACINE / "backend" / "src" / "cadence"
LISTE = RACINE / "web" / "src" / "donnees" / "types-evenement.json"
FAMILLES = (
    "acces|agent|assistant|budget|cloture|decision|depot|escalade|fusion|jalon|limite|livraison|"
    "modele|niveau_inferieur|notification|passe|plan|planification|projet|protection|recette|"
    "reglages|retours|session|specification|suites|tag|transition"
)
TYPE = re.compile(rf"(?:humain\.)?((?:{FAMILLES})\.[a-z_]+)")


def types_du_code() -> set[str]:
    """Chaînes du code de la forme « famille.fait » ; « famille.id » désigne une colonne."""
    trouves = {
        m[1]
        for fichier in SOURCES.rglob("*.py")
        for noeud in ast.walk(ast.parse(fichier.read_text(encoding="utf-8")))
        if isinstance(noeud, ast.Constant)
        and isinstance(noeud.value, str)
        and (m := TYPE.fullmatch(noeud.value))
        and not m[1].endswith(".id")
    }
    # Seuls types composés : ceux de la veille des modèles.
    return trouves | {f"modele.{n.value.lower()}" for n in Nature}


def test_l_interface_connait_chaque_type_ecrit_au_journal() -> None:
    """Un nouveau type s'ajoute à la liste ; Vitest exige alors son libellé et sa famille."""
    liste = json.loads(LISTE.read_text(encoding="utf-8"))
    assert liste == sorted(types_du_code())
