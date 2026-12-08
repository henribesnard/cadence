"""Enregistrement et affichage du résultat des contrôles après passe.

Le bilan est enregistré dans le journal (`evenement` de type `passe.controles`, en ajout
seul) sous la forme JSON de `en_donnees`, et relu par `depuis_donnees`. `en_markdown` le
présente en français (tableau de bord, issue ou commentaire GitHub). Aucune valeur de
secret n'y figure : gitleaks ne rend que la règle, le fichier et la ligne.
"""

from typing import Any

from cadence.controles.modele import BilanControles, NomControle, ResultatControle

TYPE_EVENEMENT = "passe.controles"


def en_donnees(bilan: BilanControles) -> dict[str, Any]:
    return {
        "reussi": bilan.reussi,
        "en_echec": list(bilan.en_echec),
        "alerte_securite": bilan.alerte_securite,
        "resultats": [
            {
                "nom": r.nom.value,
                "libelle": r.nom.libelle,
                "reussi": r.reussi,
                "motif": r.motif,
                "details": list(r.details),
                "alerte_securite": r.alerte_securite,
            }
            for r in bilan.resultats
        ],
    }


def depuis_donnees(donnees: dict[str, Any]) -> BilanControles:
    return BilanControles(
        tuple(
            ResultatControle(
                nom=NomControle(r["nom"]),
                reussi=bool(r["reussi"]),
                motif=str(r["motif"]),
                details=tuple(str(d) for d in r.get("details", ())),
                alerte_securite=bool(r.get("alerte_securite", False)),
            )
            for r in donnees["resultats"]
        )
    )


def _cellule(texte: str) -> str:
    return texte.replace("|", "\\|").replace("\n", " ")


def en_markdown(bilan: BilanControles) -> str:
    """Tableau des contrôles (réussi ou échec, motif), puis le détail des échecs."""
    reussis = sum(r.reussi for r in bilan.resultats)
    lignes = [
        "## Contrôles après passe",
        "",
        f"{reussis} contrôle(s) réussi(s) sur {len(bilan.resultats)}.",
    ]
    if bilan.alerte_securite:
        lignes += ["", f"**Alerte Sécurité** : {_cellule(bilan.alerte_securite)}"]
    lignes += ["", "| Contrôle | Résultat | Motif |", "| --- | --- | --- |"]
    for r in bilan.resultats:
        lignes.append(
            f"| {r.nom.libelle} | {'réussi' if r.reussi else 'échec'} | {_cellule(r.motif)} |"
        )
    for r in bilan.resultats:
        if not r.reussi and r.details:
            lignes += ["", f"### {r.nom.libelle}", ""]
            lignes += [f"- {_cellule(d)}" for d in r.details]
    return "\n".join(lignes) + "\n"
