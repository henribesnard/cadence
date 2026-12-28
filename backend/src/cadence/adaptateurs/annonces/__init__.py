"""Programmes exécutés **dans le conteneur** d'une CLI officielle pour lire les modèles qu'elle
annonce (session 32, ADR 0028).

Ils ne sont pas importés par Cadence : leur texte est passé à `python3 -c`, présent dans les
images de passe. Une image déjà construite sert donc sans être reconstruite. Bibliothèque
standard seulement. Aucun n'envoie de message à un modèle.
"""

from importlib.resources import files


def programme(nom: str) -> str:
    """Texte du programme `nom` (`claude_code`, `vibe`)."""
    return files(__name__).joinpath(f"{nom}.py").read_text(encoding="utf-8")
