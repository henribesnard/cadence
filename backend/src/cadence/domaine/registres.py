"""Registres de paquets ouverts aux sessions d'un projet (session 38, `spec` § 3.6).

Le porteur choisit parmi des registres connus ; les autres domaines restent un réglage du serveur.
"""

from collections.abc import Collection

REGISTRES: dict[str, tuple[str, ...]] = {
    "pypi": ("pypi.org", "files.pythonhosted.org"),
    "npm": ("registry.npmjs.org",),
}


def domaines_ouverts(
    choisis: Collection[str] | None, du_serveur: tuple[str, ...]
) -> tuple[str, ...]:
    """Domaines joignables par une session. `choisis` nul : le réglage du serveur, tel quel. Un
    choix ne touche pas aux domaines propres au serveur (miroir interne, par exemple)."""
    if choisis is None:
        return du_serveur
    connus = {d for domaines in REGISTRES.values() for d in domaines}
    ouverts = [d for nom, domaines in REGISTRES.items() if nom in choisis for d in domaines]
    return tuple(dict.fromkeys((*ouverts, *(d for d in du_serveur if d not in connus))))


def registres_du_serveur(du_serveur: Collection[str]) -> list[str]:
    """Registres que le réglage du serveur ouvre en entier."""
    return [nom for nom, domaines in REGISTRES.items() if set(domaines) <= set(du_serveur)]
