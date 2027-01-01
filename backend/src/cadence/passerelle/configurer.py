"""`cadence-passerelle` : configuration de la passerelle LiteLLM depuis les accès `cle_api`.

    uv run cadence-passerelle configurer --sortie <fichier.yaml> [--route nom=prefixe[@url]]

Lit en base les accès de type `cle_api` de tous les projets et la grille tarifaire, écrit
le fichier de configuration de LiteLLM (`model_list`, tarifs en euros par jeton) et affiche
les **noms** des variables d'environnement qui doivent porter les clés d'API dans le
conteneur de la passerelle. Aucune clé n'est lue ni écrite : le fichier ne contient que des
références `os.environ/<NOM>`.

Les accès ajoutés ou pris en charge depuis l'interface (session 34) n'ont pas leur place dans ce
fichier : Cadence les règle elle-même dans la passerelle. Un accès dont le fournisseur est inconnu
est signalé et laissé de côté, jamais supprimé.

Un modèle sans tarif dans la grille ne peut pas être facturé : il est signalé et laissé de côté, les
autres sont configurés. S'il n'en reste aucun, rien n'est écrit.

`--route` ajoute ou remplace la route d'un fournisseur (ex. un serveur compatible OpenAI :
`--route faux=openai@http://faux-fournisseur:8000/v1`).
"""

import argparse
import asyncio
import sys
from collections.abc import Collection, Sequence
from dataclasses import replace
from pathlib import Path

import yaml
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from cadence.config import ConfigurationInvalide, charger_configuration
from cadence.domaine.budgets import GrilleTarifaire
from cadence.passerelle.regles import (
    ROUTES,
    AccesCleApi,
    ConfigurationPasserelleInvalide,
    RouteFournisseur,
    generer_configuration,
    sans_tarif,
    variables_requises,
)
from cadence.persistance.base_de_donnees import creer_moteur, fabrique_de_sessions
from cadence.persistance.cles import ACTIF
from cadence.persistance.grille_tarifaire import GrilleInvalide, charger_grille
from cadence.persistance.modeles import Acces, CleAcces

ENTETE = (
    "# Configuration de la passerelle LiteLLM, générée par `cadence-passerelle configurer`.\n"
    "# Ne pas modifier à la main : relancer la commande après un changement d'accès ou de\n"
    "# grille tarifaire. Aucune clé ici : seulement les noms des variables qui les portent.\n"
)


def lire_route(texte: str) -> tuple[str, RouteFournisseur]:
    """`nom=prefixe` ou `nom=prefixe@url` (ex. `faux=openai@http://faux:8000/v1`)."""
    nom, separateur, reste = texte.partition("=")
    prefixe, _, url = reste.partition("@")
    if not separateur or not nom or not prefixe:
        raise argparse.ArgumentTypeError(f"route invalide : {texte!r} (attendu nom=prefixe[@url])")
    return nom, RouteFournisseur(prefixe, url or None)


async def lire_acces(bd: AsyncSession) -> list[AccesCleApi]:
    """Accès `cle_api` réglés par fichier, de tous les projets ; un même accès dans plusieurs
    projets ne donne qu'une entrée par modèle dans la configuration. Un accès pris en charge
    par Cadence y reste tant que son premier réglage n'a pas réussi."""
    lignes = await bd.scalars(
        select(Acces)
        .join(CleAcces, CleAcces.id == Acces.cle_id)
        .where(Acces.type_acces == "cle_api", CleAcces.service_faite.is_(None), ACTIF)
    )
    return [AccesCleApi(a.cle.nom, a.fournisseur, tuple(a.modeles)) for a in lignes]


def ecrire_configuration(
    acces: Sequence[AccesCleApi],
    grille: GrilleTarifaire,
    sortie: Path,
    routes: dict[str, RouteFournisseur],
) -> tuple[str, ...]:
    """Écrit le fichier de configuration ; rend les noms des variables de clés requises."""
    configuration = generer_configuration(acces, grille, routes)
    sortie.write_text(
        ENTETE + yaml.safe_dump(configuration, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    return variables_requises(acces)


def ecarter(
    acces: Sequence[AccesCleApi], laisses: Collection[tuple[str, str]]
) -> list[AccesCleApi]:
    """Accès sans ces couples (accès, modèle) ; un accès qui n'a plus de modèle disparaît."""
    restes = [
        replace(a, modeles=tuple(m for m in a.modeles if (a.nom, m) not in laisses)) for a in acces
    ]
    return [a for a in restes if a.modeles]


async def _principal(arguments: Sequence[str] | None = None) -> int:
    analyseur = argparse.ArgumentParser(prog="cadence-passerelle", description=__doc__)
    commandes = analyseur.add_subparsers(dest="commande", required=True)
    configurer = commandes.add_parser("configurer", help="génère la configuration LiteLLM")
    configurer.add_argument("--sortie", type=Path, required=True)
    configurer.add_argument("--route", type=lire_route, action="append", default=[])
    options = analyseur.parse_args(arguments)
    try:
        configuration = charger_configuration()
        grille = charger_grille(configuration.grille_tarifaire)
    except (ConfigurationInvalide, GrilleInvalide) as erreur:
        print(erreur, file=sys.stderr)
        return 2
    moteur = creer_moteur(configuration)
    try:
        async with fabrique_de_sessions(moteur)() as bd:
            acces = await lire_acces(bd)
    finally:
        await moteur.dispose()
    routes = {**ROUTES, **dict(options.route)}
    inconnus = sorted({(a.nom, a.fournisseur) for a in acces if a.fournisseur not in routes})
    if inconnus:
        print("Laissés de côté, fournisseur inconnu de Cadence :", file=sys.stderr)
        for nom, fournisseur in inconnus:
            print(f"  accès {nom} (fournisseur {fournisseur})", file=sys.stderr)
        acces = [a for a in acces if a.fournisseur in routes]
    laisses = sans_tarif(acces, grille)
    # Aucun modèle facturable : la génération échoue et dit pourquoi, sans rien écrire.
    acces = ecarter(acces, laisses) or acces
    try:
        variables = ecrire_configuration(acces, grille, options.sortie, routes)
    except ConfigurationPasserelleInvalide as erreur:
        print(f"Configuration de la passerelle impossible : {erreur}", file=sys.stderr)
        return 1
    print(f"Configuration écrite : {options.sortie} ({len(acces)} accès cle_api).")
    if laisses:
        print(
            "Laissés de côté, faute de tarif dans la grille (ajoutez-le, puis relancez la "
            "commande) :",
            file=sys.stderr,
        )
        for nom, modele in laisses:
            print(f"  {modele} (accès {nom})", file=sys.stderr)
    if variables:
        print("Variables à fournir au conteneur de la passerelle (clés d'API) :")
        for nom in variables:
            print(f"  {nom}")
    return 0


def main() -> None:
    """Point d'entrée de `uv run cadence-passerelle`."""
    raise SystemExit(asyncio.run(_principal()))
