"""Lignes ajoutées d'un diff unifié (champ `patch` de `GET /pulls/{n}/files`).

La recherche de secrets porte sur ce que la passe **ajoute** (`spec` § 3.5) : les lignes
`+` du patch, placées à leur numéro de ligne dans la version de la PR pour que gitleaks
indique la bonne ligne. Le patch de GitHub ne contient que des blocs `@@ -a,b +c,d @@` ;
quelques lignes suffisent à le lire (ADR 0013).
"""

import re

_BLOC = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")


def lignes_ajoutees(patch: str) -> tuple[tuple[int, str], ...]:
    """(numéro de ligne dans la nouvelle version, texte) de chaque ligne ajoutée."""
    ajoutees: list[tuple[int, str]] = []
    ligne = 0
    for brute in patch.splitlines():
        bloc = _BLOC.match(brute)
        if bloc:
            ligne = int(bloc.group(1))
        elif brute.startswith("+"):
            ajoutees.append((ligne, brute[1:]))
            ligne += 1
        elif brute.startswith(("-", "\\")):
            continue  # ligne supprimée, ou « \ No newline at end of file »
        else:
            ligne += 1
    return tuple(ajoutees)


def lignes_du_contenu(contenu: str) -> tuple[tuple[int, str], ...]:
    """Toutes les lignes d'un fichier, numérotées : un fichier sans patch est lu en entier."""
    return tuple(enumerate(contenu.splitlines(), start=1))


def texte_positionne(lignes: tuple[tuple[int, str], ...]) -> str:
    """Texte où chaque ligne ajoutée est à son numéro ; les autres lignes sont vides."""
    if not lignes:
        return ""
    par_numero = dict(lignes)
    dernier = max(par_numero)
    return "\n".join(par_numero.get(n, "") for n in range(1, dernier + 1)) + "\n"
