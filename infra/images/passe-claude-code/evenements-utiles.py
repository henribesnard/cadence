"""Réduit la sortie `claude --output-format stream-json` à ce que lit l'adaptateur.

Usage : python evenements-utiles.py < flux > resultat.jsonl. Ne garde que l'objet `result`
et les évènements `rate_limit_event` (consommation du forfait publiée par la CLI), un par
ligne : le flux complet (messages, outils, fichiers lus) peut peser des dizaines de
mégaoctets et n'est jamais écrit sur le disque. Une ligne illisible est ignorée.
"""

import json
import sys

UTILES = ("result", "rate_limit_event")


def main() -> None:
    evenements = {}
    for ligne in sys.stdin.buffer:
        if not any(type_.encode() in ligne for type_ in UTILES):
            continue
        try:
            objet = json.loads(ligne)
        except ValueError:
            continue
        if not isinstance(objet, dict) or objet.get("type") not in UTILES:
            continue
        # Un évènement par fenêtre publiée : le dernier suffit.
        info = objet.get("rate_limit_info")
        fenetre = info.get("rateLimitType") if isinstance(info, dict) else None
        cle = (objet["type"], str(fenetre))
        evenements.pop(cle, None)
        evenements[cle] = json.dumps(objet, ensure_ascii=False)
    for ligne in evenements.values():
        print(ligne)


if __name__ == "__main__":
    main()
