"""Liste « non vérifié » d'une passe, publiée dans la PR par l'Orchestrateur (RG-10).

RG-10 (`spec` § 2.5) : tout élément « non vérifié » d'un compte rendu est listé dans la PR.
Demander à l'agent de recopier mot pour mot son compte rendu dans la PR ne tient pas (défaut
D-P4-2 du pilote réel) : il reformule. L'Orchestrateur publie donc lui-même la liste, dans un
commentaire marqué propre à la passe, puis **relit** la PR : ne compte comme listé que ce qui
s'y trouve vraiment. Aucun rapprochement approximatif de textes : un élément que la PR porte
déjà **à l'identique** n'est pas répété (défaut D-P5-3), un élément reformulé est publié.
"""

import re
import uuid

TITRE = "### Non vérifié (compte rendu de la passe)"
_PUCE = "- "


def marque_non_verifies(passe_id: uuid.UUID) -> str:
    return f"<!-- cadence:non-verifies:{passe_id} -->"


def texte_publiable(element: str) -> str:
    """L'élément sur une ligne, sans ouverture de commentaire HTML (qui le cacherait)."""
    return re.sub(r"\s+", " ", element).strip().replace("<!--", "&lt;!--")


def deja_listes(elements_du_corps: tuple[str, ...]) -> frozenset[str]:
    """Éléments de la section « Non vérifié » de la PR, mis sous la forme publiée ; la case à
    cocher d'une puce (`- [ ] …`) n'est pas du texte de l'élément."""
    return frozenset(
        texte_publiable(re.sub(r"^\[[ xX]\]\s+", "", element)) for element in elements_du_corps
    )


def rendre_commentaire(passe_id: uuid.UUID, textes: tuple[str, ...]) -> str:
    puces = "\n".join(f"{_PUCE}{t}" for t in textes)
    return (
        f"{marque_non_verifies(passe_id)}\n{TITRE}\n\n{puces}\n\n"
        "_Liste publiée par l'Orchestrateur, telle que l'agent l'a déclarée (RG-10)._"
    )


def lire_commentaire(corps: str) -> tuple[str, ...]:
    """Éléments d'un commentaire publié par `rendre_commentaire`."""
    return tuple(
        ligne.removeprefix(_PUCE).strip() for ligne in corps.splitlines() if ligne.startswith(_PUCE)
    )
