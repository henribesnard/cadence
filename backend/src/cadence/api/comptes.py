"""`cadence-utilisateur` : gérer la liste blanche hors de l'API (premier administrateur).

    uv run cadence-utilisateur ajouter <login-github> --role ADMIN
    uv run cadence-utilisateur retirer <login-github>
    uv run cadence-utilisateur lister

Chaque opération est consignée dans le journal d'audit (acteur `console`).
"""

import argparse
import asyncio
import sys

from sqlalchemy import select

from cadence.api.contexte import auditer
from cadence.config import ConfigurationInvalide, charger_configuration
from cadence.persistance.base_de_donnees import creer_moteur, fabrique_de_sessions
from cadence.persistance.modeles import ROLES_UTILISATEUR, Utilisateur

ACTEUR_CONSOLE = "console"


async def executer(argv: list[str]) -> str:
    analyseur = argparse.ArgumentParser(prog="cadence-utilisateur", description=__doc__)
    sous = analyseur.add_subparsers(dest="commande", required=True)
    ajout = sous.add_parser("ajouter", help="autoriser un compte GitHub")
    ajout.add_argument("login")
    ajout.add_argument("--role", choices=ROLES_UTILISATEUR, default="ADMIN")
    retrait = sous.add_parser("retirer", help="désactiver un compte (ses sessions sont coupées)")
    retrait.add_argument("login")
    sous.add_parser("lister", help="lister les comptes")
    arguments = analyseur.parse_args(argv)

    configuration = charger_configuration()
    if configuration.organisation_id is None:
        raise ConfigurationInvalide("CADENCE_ORGANISATION_ID : variable obligatoire absente")
    org = configuration.organisation_id
    moteur = creer_moteur(configuration)
    try:
        async with fabrique_de_sessions(moteur)() as bd, bd.begin():
            existant = None
            if arguments.commande != "lister":
                existant = await bd.scalar(
                    select(Utilisateur).where(
                        Utilisateur.organisation_id == org, Utilisateur.login == arguments.login
                    )
                )
            if arguments.commande == "ajouter":
                if existant is None:
                    bd.add(
                        Utilisateur(organisation_id=org, login=arguments.login, role=arguments.role)
                    )
                else:
                    existant.role, existant.actif = arguments.role, True
                await auditer(
                    bd,
                    org,
                    ACTEUR_CONSOLE,
                    "utilisateur.ajoute",
                    cible=arguments.login,
                    donnees={"role": arguments.role},
                )
                return f"Compte {arguments.login} autorisé ({arguments.role})."
            if arguments.commande == "retirer":
                if existant is None:
                    return f"Compte {arguments.login} inconnu."
                existant.actif = False
                await auditer(bd, org, ACTEUR_CONSOLE, "utilisateur.retire", cible=arguments.login)
                return f"Compte {arguments.login} retiré."
            comptes = await bd.scalars(
                select(Utilisateur)
                .where(Utilisateur.organisation_id == org)
                .order_by(Utilisateur.login)
            )
            return (
                "\n".join(
                    f"{u.login}\t{u.role}\t{'actif' if u.actif else 'retiré'}\t"
                    f"{'2FA' if u.totp_chiffre else 'sans 2FA'}"
                    for u in comptes
                )
                or "Aucun compte."
            )
    finally:
        await moteur.dispose()


def main() -> int:
    try:
        print(asyncio.run(executer(sys.argv[1:])))
    except ConfigurationInvalide as erreur:
        print(erreur, file=sys.stderr)
        return 2
    return 0
