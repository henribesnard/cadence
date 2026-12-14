"""Réduit la sortie `vibe --output json` (liste des messages) aux textes de l'assistant.

Usage : python textes-assistant.py <messages.json> ; écrit une liste JSON de textes, du plus
ancien au plus récent, limitée aux derniers (la sortie complète peut être longue : appels
d'outils, fichiers lus). Le compte rendu de la passe est dans le dernier message.
"""

import json
import sys

TEXTES_MAX = 10
LONGUEUR_MAX = 60_000


def main() -> None:
    try:
        with open(sys.argv[1], encoding="utf-8") as fichier:
            messages = json.load(fichier)
    except (OSError, ValueError):
        messages = []
    textes = []
    for message in messages if isinstance(messages, list) else []:
        if not isinstance(message, dict) or message.get("role") != "assistant":
            continue
        contenu = message.get("content")
        if isinstance(contenu, list):
            contenu = "".join(
                str(p.get("text", "")) for p in contenu if isinstance(p, dict) and p.get("type") == "text"
            )
        if isinstance(contenu, str) and contenu:
            textes.append(contenu[-LONGUEUR_MAX:])
    json.dump(textes[-TEXTES_MAX:], sys.stdout, ensure_ascii=False)


if __name__ == "__main__":
    main()
