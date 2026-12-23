"""Ce que Cadence ne lit pas du forfait d'un abonnement, et pourquoi (session 30, D3).

Une note seulement quand le fournisseur montre un chiffre que Cadence ne relève pas : l'écran
ne doit jamais laisser croire que ce chiffre n'existe pas. Propre à chaque fournisseur, donc
rangé avec les adaptateurs (`spec` § 3.5).
"""

NOTES: dict[str, str] = {
    # `/usage` de la version épinglée interroge `console.mistral.ai` avec la clé ; Cadence ne
    # pose le jeton que vers `api.mistral.ai` (ADR 0011 § 10, ADR 0017 § 4).
    "mistral": (
        "Vibe affiche ce pourcentage avec sa commande /usage, mais Cadence ne le lit pas : "
        "votre clé serait envoyée à console.mistral.ai. Relevez-le vous-même dans Réglages "
        "(« Affiner »), ou déclarez votre forfait."
    ),
}


def note_forfait(fournisseur: str, type_acces: str) -> str | None:
    return NOTES.get(fournisseur) if type_acces == "abonnement" else None
