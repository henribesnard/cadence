"""Lecture de la grille tarifaire datée (`spec/SPECIFICATION.md` § 3.9).

Le fichier YAML (`config/grille-tarifaire.yaml`, ou `CADENCE_GRILLE_TARIFAIRE`) est décodé
par `yaml.safe_load`, puis son schéma est vérifié par un modèle Pydantic strict. Les
montants sont lus en `Decimal` : un montant écrit comme un nombre flottant YAML est refusé,
pour ne jamais faire passer un tarif par un flottant.
"""

from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Any

import yaml
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, ValidationError

from cadence.domaine.budgets import GrilleTarifaire, TarifModele


class GrilleInvalide(ValueError):
    """Grille tarifaire illisible ou mal formée ; le message nomme le champ fautif."""


def _montant(valeur: Any) -> Any:
    if isinstance(valeur, float):
        raise ValueError('un montant s\'écrit entre guillemets (ex. "0.10"), jamais en flottant')
    return valeur


Montant = Annotated[Decimal, BeforeValidator(_montant), Field(ge=0)]


class _Tarif(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    fournisseur: Annotated[str, Field(min_length=1)]
    entree_eur_par_million: Montant | None = None
    sortie_eur_par_million: Montant | None = None
    cout_defaut_passe_eur: Montant | None = None


class _Grille(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    date: date
    cout_defaut_passe_eur: Montant
    modeles: dict[str, _Tarif] = Field(default_factory=dict)


def lire_grille(texte: str) -> GrilleTarifaire:
    """Décode et valide le texte YAML d'une grille tarifaire."""
    try:
        donnees = yaml.safe_load(texte)
    except yaml.YAMLError as erreur:
        raise GrilleInvalide(f"grille tarifaire : YAML illisible ({erreur})") from None
    try:
        grille = _Grille.model_validate(donnees)
    except ValidationError as erreur:
        details = "; ".join(
            f"{'.'.join(str(p) for p in e['loc']) or 'racine'} : {e['msg']}"
            for e in erreur.errors()
        )
        raise GrilleInvalide(f"grille tarifaire invalide : {details}") from None
    return GrilleTarifaire(
        date=grille.date,
        cout_defaut_passe_eur=grille.cout_defaut_passe_eur,
        modeles={
            nom: TarifModele(
                fournisseur=t.fournisseur,
                entree_eur_par_million=t.entree_eur_par_million,
                sortie_eur_par_million=t.sortie_eur_par_million,
                cout_defaut_passe_eur=t.cout_defaut_passe_eur,
            )
            for nom, t in grille.modeles.items()
        },
    )


def charger_grille(chemin: Path) -> GrilleTarifaire:
    """Lit la grille tarifaire depuis un fichier."""
    try:
        texte = chemin.read_text(encoding="utf-8")
    except OSError as erreur:
        raise GrilleInvalide(
            f"grille tarifaire introuvable : {chemin} ({erreur.strerror})"
        ) from None
    return lire_grille(texte)
