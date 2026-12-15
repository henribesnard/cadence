"""Indicateurs d'un projet (`spec` § 3.9, 2.7) : code pur et testé (session 25).

- **Coût par session fusionnée** : coût de toutes les passes du projet (échecs et sessions
  abandonnées compris) divisé par le nombre de sessions fusionnées. C'est ce que coûte, en
  moyenne, une session livrée.
- **Taux de validation en première recette, par modèle** : pour chaque session dont la
  première recette a rendu un verdict, le modèle crédité est celui de la première passe de
  développement ; la session compte comme validée si ce premier verdict est `VALIDEE` ou
  `VALIDEE_AVEC_RESERVES` (même définition que `selection.ResultatsReels`, session 21).
- **Nombre moyen de passes par session** (sessions ayant au moins une passe).
"""

from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal

DEVELOPPEMENT = "DEVELOPPEMENT"
RECETTE = "RECETTE"
FUSIONNEE = "FUSIONNEE"
VERDICTS_VALIDES = frozenset({"VALIDEE", "VALIDEE_AVEC_RESERVES"})
SANS_MODELE = "non renseigné"


@dataclass(frozen=True)
class PasseVue:
    session: str
    numero: int
    type: str
    modele: str | None = None
    cout_eur: Decimal | None = None
    verdict: str | None = None


@dataclass(frozen=True)
class TauxModele:
    modele: str
    premieres_recettes: int
    validees: int

    @property
    def taux(self) -> Decimal:
        return Decimal(self.validees) / Decimal(self.premieres_recettes)


@dataclass(frozen=True)
class Indicateurs:
    sessions_fusionnees: int
    cout_total_eur: Decimal
    cout_par_session_fusionnee_eur: Decimal | None
    passes_par_session: Decimal | None
    par_modele: tuple[TauxModele, ...]


def calculer(passes: Iterable[PasseVue], etats_sessions: Mapping[str, str]) -> Indicateurs:
    par_session: dict[str, list[PasseVue]] = defaultdict(list)
    for passe in passes:
        par_session[passe.session].append(passe)
    cout_total = sum(
        (p.cout_eur for liste in par_session.values() for p in liste if p.cout_eur is not None),
        Decimal(0),
    )
    fusionnees = sum(1 for etat in etats_sessions.values() if etat == FUSIONNEE)
    comptes: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for liste in par_session.values():
        ordonnees = sorted(liste, key=lambda p: p.numero)
        developpement = next((p for p in ordonnees if p.type == DEVELOPPEMENT), None)
        recette = next((p for p in ordonnees if p.type == RECETTE and p.verdict), None)
        if developpement is None or recette is None:
            continue
        compte = comptes[developpement.modele or SANS_MODELE]
        compte[0] += 1
        compte[1] += recette.verdict in VERDICTS_VALIDES
    nb_passes = sum(len(liste) for liste in par_session.values())
    return Indicateurs(
        sessions_fusionnees=fusionnees,
        cout_total_eur=cout_total,
        cout_par_session_fusionnee_eur=(cout_total / fusionnees) if fusionnees else None,
        passes_par_session=(Decimal(nb_passes) / len(par_session)) if par_session else None,
        par_modele=tuple(
            TauxModele(modele, total, validees)
            for modele, (total, validees) in sorted(comptes.items())
        ),
    )
