"""Phrase d'une annonce de modèle dans un courriel (session 32). Code pur."""

from collections.abc import Iterable, Mapping
from datetime import date
from decimal import Decimal
from typing import Any, Protocol

from cadence.catalogue.fournisseurs import PREFIXE_SERVICE, REGISTRE
from cadence.catalogue.veille import NATURES_MENACE, Nature
from cadence.domaine.budgets import ESPACE_INSECABLE, nombre_fr


class Annonce(Protocol):
    """Ce que le tri lit d'une ligne `annonce_modele`."""

    @property
    def nature(self) -> Any: ...

    @property
    def donnees(self) -> Any: ...


NOMS_FOURNISSEURS: Mapping[str, str] = {
    **{n: f.nom for n, f in REGISTRE.items()},
    "anthropic": "Anthropic",
}


def par_importance[A: "Annonce"](annonces: Iterable[A]) -> list[A]:
    """Les modèles que le porteur utilise d'abord, puis les menaces, puis le reste."""
    menaces = {n.value for n in NATURES_MENACE}
    return sorted(annonces, key=lambda a: (not a.donnees.get("utilise"), a.nature not in menaces))


def nom_source(fournisseur: str, type_acces: str) -> str:
    nom = NOMS_FOURNISSEURS.get(fournisseur, fournisseur.removeprefix(PREFIXE_SERVICE))
    return f"{nom} (abonnement)" if type_acces == "abonnement" else nom


def dollars(valeur: str) -> str:
    """Prix publié, au plus quatre décimales, sans arrondi à zéro d'un prix qui ne l'est pas."""
    montant = Decimal(valeur)
    decimales = 2 if montant == montant.quantize(Decimal("0.01")) else 4
    return f"{nombre_fr(montant, decimales)}{ESPACE_INSECABLE}$"


def _prix(valeurs: Mapping[str, str] | None) -> str:
    if not valeurs:
        return "prix inconnu"
    return f"{dollars(valeurs['entree'])} en entrée, {dollars(valeurs['sortie'])} en sortie"


def phrase(
    nature: str, modele: str, fournisseur: str, type_acces: str, donnees: Mapping[str, Any]
) -> str:
    """Une ligne en français clair ; un prix absent est dit inconnu, jamais nul."""
    source = nom_source(fournisseur, type_acces)
    nom = donnees.get("nom")
    qui = f"{nom} ({modele})" if nom and nom != modele else modele
    fin = ""
    if donnees.get("retrait_le"):
        fin = f" le {date.fromisoformat(donnees['retrait_le']):%d/%m/%Y}"
    remplacant = donnees.get("remplacant")
    suite = f" ; remplaçant indiqué : {remplacant}" if remplacant else ""
    match Nature(nature):
        case Nature.NOUVEAU:
            texte = "de nouveau proposé" if donnees.get("revenu") else "nouveau"
            prix = "" if type_acces == "abonnement" else f" ; {_prix(donnees.get('prix'))}"
            return f"{qui} : {texte} chez {source}{prix}"
        case Nature.OBSOLETE:
            quand = f"retrait annoncé{fin}" if fin else "annoncé obsolète, sans date de retrait"
            return f"{qui} : {quand} chez {source}{suite}"
        case Nature.RETIRE:
            return f"{qui} : retiré par {source}, Cadence ne le choisit plus{suite}"
        case Nature.PLUS_ANNONCE:
            return (
                f"{qui} : la CLI officielle de {source} ne l'annonce plus ; "
                "testez-le pour savoir s'il répond encore"
            )
        case Nature.PRIX:
            return (
                f"{qui} : prix modifié chez {source}, {_prix(donnees.get('avant'))} avant, "
                f"{_prix(donnees.get('apres'))} maintenant (par million de jetons)"
            )
