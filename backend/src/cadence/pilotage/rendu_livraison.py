"""Rapport de livraison et guide de test en Markdown (session 29, ADR 0022). Fonctions pures.

Le contenu vient de la base (`ActivitesCloture`) ; ces fichiers sont ceux que le porteur
retrouve dans son dépôt, sous `livraisons/NN/`.
"""

from collections.abc import Mapping, Sequence
from dataclasses import replace
from decimal import Decimal
from typing import Any

from cadence.catalogue.annonces import nom_source
from cadence.domaine.cloture import DOSSIER_LIVRAISONS
from cadence.domaine.depenses import (
    Depense,
    additionner,
    consommation_fr,
    euros_fr,
    lire_consommations,
    texte_depense,
)

LIBELLE_VERDICT = {
    "VALIDEE": "validée",
    "VALIDEE_AVEC_RESERVES": "validée avec réserves",
    "REFUSEE": "refusée",
}
LIBELLE_ETAT = {"FUSIONNEE": "livrée", "ABANDONNEE": "abandonnée"}


def dossier_livraison(numero: int) -> str:
    return f"{DOSSIER_LIVRAISONS}/{numero:02d}"


def _cellule(texte: object) -> str:
    return str(texte).replace("|", "\\|").replace("\n", " ")


def _liste(elements: Sequence[Any], vide: str) -> list[str]:
    return [f"- {_cellule(e)}" for e in elements] or [vide]


def _ligne_version(declaree: Mapping[str, str] | None) -> list[str]:
    if declaree is None:
        return []
    version, fichier = declaree["version"], declaree["fichier"]
    return [f"| Version annoncée par le produit | {version} (`{fichier}`) |"]


def avec_depenses(rapport: Mapping[str, Any]) -> dict[str, Any]:
    """Le rapport avec chaque dépense en clair, même écrit par une version antérieure (RP-37).

    Il donnait les jetons sans dire s'ils venaient d'un forfait. Un fournisseur facturé en euros
    a servi par clé d'API : ses jetons sont dits à part, jamais attribués à un abonnement
    (RL-29)."""
    if "depense" in rapport:
        return dict(rapport)
    lues, factures = [], []
    for c in rapport["couts"]:
        euros = Decimal(str(c["cout_eur"]))
        toutes = lire_consommations(str(c["consommation"]))
        jetons = [t for t in toutes if euros > 0 and t.unite == "jetons"]
        lues.append(Depense(euros, tuple(t for t in toutes if t not in jetons)))
        factures.append("".join(f", {consommation_fr(t.quantite, t.unite)}" for t in jetons))
    total = additionner(lues)
    return {
        **rapport,
        "depense": texte_depense(replace(total, montant_eur=Decimal(str(rapport["cout_eur"])))),
        "sessions": [
            # Ce rapport ne disait pas ce que chaque session avait consommé des forfaits.
            {**s, "depense": _depense_ancienne(Decimal(str(s["cout_eur"])), total.abonnement)}
            for s in rapport["sessions"]
        ],
        "couts": [
            {**c, "depense": texte_depense(d) + jetons}
            for c, d, jetons in zip(rapport["couts"], lues, factures, strict=True)
        ],
    }


def _depense_ancienne(euros: Decimal, abonnement: bool) -> str:
    return "abonnement, non détaillé" if euros == 0 and abonnement else euros_fr(euros)


def rendre_rapport(numero: int, tag: str | None, rapport: Mapping[str, Any]) -> str:
    rapport = avec_depenses(rapport)
    recette = rapport["recette"]
    lignes = [
        f"# Rapport de livraison {numero}{f' — {tag}' if tag else ''}",
        "",
        "| Élément | Valeur |",
        "| --- | --- |",
        f"| Commit livré | `{rapport['commit']}` |",
        f"| Tag | {tag or 'pas encore posé'} |",
        *_ligne_version(rapport.get("version_declaree")),
        f"| Plan | version {rapport['plan_version']} |",
        f"| Spécification | {_cellule(rapport['specification'])} |",
        f"| Sessions | {rapport['livrees']} livrées, {rapport['abandonnees']} abandonnées |",
        f"| Dépense | {_cellule(rapport['depense'])} |",
        "",
        "## Vérification finale",
        "",
    ]
    if recette["motif_absence"]:
        lignes.append(f"Elle n'a pas abouti : {recette['motif_absence']}")
    else:
        lignes.append(
            f"Verdict : **{LIBELLE_VERDICT.get(recette['verdict'], recette['verdict'])}** "
            f"(modèle {recette['modele']})."
        )
        if not recette["independante"]:
            lignes += [
                "",
                "Aucun modèle étranger au développement n'était disponible : cette vérification "
                "a été faite par un modèle qui a aussi développé dans le projet.",
            ]
    lignes += ["", "## Fonctionnalités livrées", ""]
    for s in rapport["sessions"]:
        lignes.append(f"### {s['numero']} — {s['nom']} ({LIBELLE_ETAT.get(s['etat'], s['etat'])})")
        lignes.append("")
        lignes += _liste(s["criteres"], "Aucun critère d'acceptation lisible dans le plan.")
        lignes.append("")
    lignes += [
        "## Déroulement et coûts",
        "",
        "| Session | PR | Passes | Recettes refusées | Dépense |",
        "| --- | --- | --- | --- | --- |",
        *(
            f"| {s['numero']} | {'#' + str(s['pr']) if s['pr'] else '—'} | {s['passes']} "
            f"| {s['recettes_refusees']} | {_cellule(s['depense'])} |"
            for s in rapport["sessions"]
        ),
        "",
        "| Fournisseur | Dépense |",
        "| --- | --- |",
        *(
            f"| {_cellule(nom_source(c['fournisseur'], ''))} | {_cellule(c['depense'])} |"
            for c in rapport["couts"]
        ),
        "",
        "Un abonnement n'est pas facturé en euros : sa consommation est donnée à part.",
        "",
        "## Réserves ouvertes",
        "",
        *_liste(rapport["reserves"], "Aucune."),
        "",
        "## Non vérifié",
        "",
        *_liste(rapport["non_verifies"], "Rien à signaler."),
    ]
    return "\n".join(lignes) + "\n"


def rendre_guide(numero: int, tag: str | None, commit: str, guide: Sequence[Any]) -> str:
    lignes = [
        f"# Guide de test — livraison {numero}{f' ({tag})' if tag else ''}",
        "",
        f"Version à essayer : {f'tag `{tag}`, ' if tag else ''}commit `{commit[:7]}`.",
        "",
    ]
    for p in guide:
        sessions = ", ".join(p["sessions"])
        lignes += [f"## {p['code']} — {_cellule(p['fonctionnalite'])}", ""]
        if sessions:
            lignes += [f"Sessions : {sessions}", ""]
        if p["des_criteres"]:
            lignes += [
                "La vérification finale n'a pas décrit ce point : voici les critères "
                "d'acceptation du plan.",
                "",
            ]
        if p["preparation"]:
            lignes += [f"**Avant de commencer.** {p['preparation']}", ""]
        if p["actions"]:
            lignes += ["**À faire**", ""]
            lignes += [f"{i}. {_cellule(a)}" for i, a in enumerate(p["actions"], start=1)]
            lignes.append("")
        if p["commandes"]:
            cloture = "````" if any("```" in c for c in p["commandes"]) else "```"
            lignes += [f"{cloture}sh", *p["commandes"], cloture, ""]
        lignes += ["**À constater**", "", str(p["attendu"]), ""]
    return "\n".join(lignes).rstrip() + "\n"
