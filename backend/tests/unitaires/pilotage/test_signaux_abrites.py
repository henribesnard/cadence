"""Aucun signal d'un workflow à un autre ne peut l'arrêter (recette du lot 3, D1, même famille).

Le destinataire peut se terminer pendant l'envoi : Temporal lève alors une `FailureError`, qui
ferait échouer le workflow émetteur si personne ne la traite."""

import ast
from pathlib import Path

from cadence import pilotage

SANS_ABRI = {
    ("session.py", "_notifier"),
    ("session.py", "_partager_niveau_projet"),
    ("github.py", "_signaler"),
}
"""Session vers son projet : celui-ci survit toujours à ses sessions. `github.py` : une activité,
qui traite l'absence du destinataire par le code du client."""


def _signaux(chemin: Path) -> list[tuple[str, bool]]:
    trouves: list[tuple[str, bool]] = []

    def parcourir(noeud: ast.AST, fonction: str, abrite: bool) -> None:
        if isinstance(noeud, ast.AsyncFunctionDef | ast.FunctionDef):
            fonction, abrite = noeud.name, False
        if isinstance(noeud, ast.With) and "FailureError" in ast.dump(noeud.items[0]):
            abrite = True
        if isinstance(noeud, ast.Try):
            traite = any("FailureError" in ast.dump(h) for h in noeud.handlers)
            for etape in noeud.body:
                parcourir(etape, fonction, abrite or traite)
            for suite in (*noeud.handlers, *noeud.orelse, *noeud.finalbody):
                parcourir(suite, fonction, abrite)
            return
        if (
            isinstance(noeud, ast.Await)
            and isinstance(noeud.value, ast.Call)
            and isinstance(noeud.value.func, ast.Attribute)
            and noeud.value.func.attr == "signal"
        ):
            trouves.append((fonction, abrite))
        for enfant in ast.iter_child_nodes(noeud):
            parcourir(enfant, fonction, abrite)

    parcourir(ast.parse(chemin.read_text(encoding="utf-8")), "", False)
    return trouves


def test_chaque_signal_entre_workflows_est_abrite() -> None:
    dossier = Path(pilotage.__file__).parent
    fautifs = {
        (chemin.name, fonction)
        for chemin in dossier.glob("*.py")
        if "@workflow.defn" in chemin.read_text(encoding="utf-8")
        for fonction, abrite in _signaux(chemin)
        if not abrite
    }
    assert fautifs <= SANS_ABRI, fautifs - SANS_ABRI
    assert fautifs  # la recherche voit bien les signaux
