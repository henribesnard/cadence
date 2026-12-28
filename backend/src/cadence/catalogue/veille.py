"""Ce qui a changé dans la liste d'un fournisseur depuis la dernière lecture (session 32).

Code pur. L'état d'une liste (`EtatListe`) est rangé tel quel en base (`liste_modeles.modeles`) ;
`comparer` rend le nouvel état et les changements à annoncer. Rien n'est ajouté ni utilisé ici :
une annonce propose, le porteur décide (ADR 0028).

Un modèle absent n'est pas aussitôt tenu pour retiré : une réponse peut être incomplète sans le
dire. Un nom « …-latest » qui passe d'une version à la suivante n'est pas un retrait : tant qu'un
nom utilisé est publié, sous son entrée ou comme alias d'une autre, il n'est pas menacé.
Sinon, il faut une seconde lecture, au moins `DELAI_CONFIRMATION` après la première, et
`DELAI_CHUTE` si une grande part de la liste a disparu d'un coup. Seule exception : la date de
retrait annoncée par le fournisseur est passée.
"""

from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from enum import StrEnum
from typing import Any

from cadence.catalogue.sources import ModeleDecouvert, Prix

DELAI_CONFIRMATION = timedelta(hours=20)
"""Un peu moins d'un jour : deux vérifications quotidiennes suffisent, deux clics rapprochés sur
« Vérifier maintenant » non."""
DELAI_CHUTE = timedelta(hours=68)
PART_CHUTE = Decimal("0.2")
"""Au-delà de cette part de la liste (et de `NOMBRE_CHUTE` modèles), la disparition est suspecte."""
NOMBRE_CHUTE = 2


class Nature(StrEnum):
    NOUVEAU = "NOUVEAU"
    OBSOLETE = "OBSOLETE"
    RETIRE = "RETIRE"
    PLUS_ANNONCE = "PLUS_ANNONCE"
    """Abonnement : la CLI officielle ne l'annonce plus. Il peut encore répondre."""
    PRIX = "PRIX"


NATURES_MENACE = frozenset({Nature.OBSOLETE, Nature.RETIRE, Nature.PLUS_ANNONCE})
"""Un modèle utilisé va disparaître, ou a disparu : seul cas d'un courriel immédiat."""


@dataclass(frozen=True)
class ModeleSuivi:
    """Dernier état connu d'un modèle chez son fournisseur."""

    modele: str
    nom: str | None = None
    contexte_max: int | None = None
    appel_outils: bool = True
    outils_inconnus: bool = False
    proposable: bool = True
    obsolete: bool = False
    retrait_le: date | None = None
    remplacant: str | None = None
    prix: Prix | None = None
    prix_connu: Prix | None = None
    """Dernier prix publié : une réponse sans prix ne fait pas oublier le précédent."""
    alias: tuple[str, ...] = ()
    absent_depuis: datetime | None = None
    retire_le: datetime | None = None

    @property
    def noms(self) -> tuple[str, ...]:
        return (self.modele, *self.alias)

    @property
    def present(self) -> bool:
        return self.retire_le is None and self.absent_depuis is None

    def en_json(self) -> dict[str, Any]:
        """Seules les valeurs utiles : l'absence d'une clé vaut le défaut."""
        valeurs: dict[str, Any] = {
            "nom": self.nom,
            "contexte_max": self.contexte_max,
            "appel_outils": self.appel_outils,
            "outils_inconnus": self.outils_inconnus or None,
            "proposable": self.proposable,
            "obsolete": self.obsolete or None,
            "retrait_le": self.retrait_le.isoformat() if self.retrait_le else None,
            "remplacant": self.remplacant,
            "prix": prix_en_json(self.prix),
            "prix_connu": prix_en_json(self.prix_connu),
            "alias": list(self.alias) or None,
            "absent_depuis": self.absent_depuis.isoformat() if self.absent_depuis else None,
            "retire_le": self.retire_le.isoformat() if self.retire_le else None,
        }
        return {k: v for k, v in valeurs.items() if v is not None}

    @classmethod
    def du_json(cls, modele: str, v: Mapping[str, Any]) -> "ModeleSuivi":
        def instant(cle: str) -> datetime | None:
            return datetime.fromisoformat(v[cle]) if v.get(cle) else None

        return cls(
            modele=modele,
            nom=v.get("nom"),
            contexte_max=v.get("contexte_max"),
            appel_outils=bool(v.get("appel_outils", True)),
            outils_inconnus=bool(v.get("outils_inconnus")),
            proposable=bool(v.get("proposable", True)),
            obsolete=bool(v.get("obsolete", False)),
            retrait_le=date.fromisoformat(v["retrait_le"]) if v.get("retrait_le") else None,
            remplacant=v.get("remplacant"),
            prix=prix_du_json(v.get("prix")),
            prix_connu=prix_du_json(v.get("prix_connu")),
            alias=tuple(v.get("alias", ())),
            absent_depuis=instant("absent_depuis"),
            retire_le=instant("retire_le"),
        )


def _nombre(valeur: Decimal) -> str:
    """Écriture unique d'un prix, sans exposant ni zéros de fin."""
    texte = f"{valeur:f}"
    return texte.rstrip("0").rstrip(".") if "." in texte else texte


def prix_en_json(prix: Prix | None) -> dict[str, str] | None:
    if prix is None:
        return None
    return {"entree": _nombre(prix.entree), "sortie": _nombre(prix.sortie)}


def prix_du_json(valeurs: Mapping[str, str] | None) -> Prix | None:
    if valeurs is None:
        return None
    return Prix(Decimal(valeurs["entree"]), Decimal(valeurs["sortie"]))


EtatListe = Mapping[str, ModeleSuivi]


def etat_du_json(valeurs: Mapping[str, Any]) -> dict[str, ModeleSuivi]:
    return {nom: ModeleSuivi.du_json(nom, v) for nom, v in valeurs.items()}


def etat_en_json(etat: EtatListe) -> dict[str, Any]:
    return {nom: etat[nom].en_json() for nom in sorted(etat)}


def trouver(etat: EtatListe, nom: str) -> ModeleSuivi | None:
    """Entrée de ce nom, ou dont c'est un alias ; un alias que deux entrées portent désigne celle
    qui est encore publiée."""
    porteurs = [m for m in etat.values() if nom in m.alias]
    return etat.get(nom) or next((m for m in porteurs if m.present), next(iter(porteurs), None))


def nom_ecarte(m: ModeleSuivi | None, ecartes: Collection[str]) -> str | None:
    """Autre nom de cette entrée que le porteur a exclu : c'est le même modèle."""
    return next((n for n in m.noms if n in ecartes), None) if m is not None else None


def _sans_les_noms_servis(m: ModeleSuivi, publies: EtatListe) -> ModeleSuivi:
    """Un modèle absent ou retiré perd les alias passés à un autre : ces noms répondent encore."""
    perdus = tuple(a for a in m.alias if (p := trouver(publies, a)) is None or not p.present)
    return m if perdus == m.alias else replace(m, alias=perdus)


@dataclass(frozen=True)
class Changement:
    nature: Nature
    modele: str
    donnees: Mapping[str, Any]
    """Ce que l'annonce affiche : nom, date de retrait, remplaçant, prix avant et après."""


@dataclass(frozen=True)
class Comparaison:
    etat: dict[str, ModeleSuivi]
    changements: tuple[Changement, ...]


def _donnees(m: ModeleSuivi, **autres: Any) -> dict[str, Any]:
    valeurs = {
        "nom": m.nom,
        "retrait_le": m.retrait_le.isoformat() if m.retrait_le else None,
        "remplacant": m.remplacant,
        "alias": list(m.alias) or None,
        **autres,
    }
    return {k: v for k, v in valeurs.items() if v is not None}


def _suivi(lu: ModeleDecouvert, avant: ModeleSuivi | None, instant: datetime) -> ModeleSuivi:
    retire = lu.retrait_ferme and lu.retrait_le is not None and lu.retrait_le <= instant.date()
    deja = avant.retire_le if avant is not None else None
    return ModeleSuivi(
        modele=lu.modele,
        nom=lu.nom,
        contexte_max=lu.contexte_max,
        appel_outils=lu.appel_outils,
        outils_inconnus=lu.outils_inconnus,
        proposable=lu.proposable,
        obsolete=lu.deprecie,
        retrait_le=lu.retrait_le,
        remplacant=lu.remplacant,
        prix=lu.prix,
        prix_connu=lu.prix or (avant.prix_connu if avant is not None else None),
        alias=tuple(sorted(lu.alias)),
        retire_le=(deja or instant) if retire else None,
    )


def _changements_d_un_present(
    m: ModeleSuivi, avant: ModeleSuivi | None, premiere: bool
) -> Iterable[Changement]:
    if m.retire_le is not None:
        if avant is None or avant.retire_le is None:
            yield Changement(Nature.RETIRE, m.modele, _donnees(m))
        return
    nouveau = (avant is None and not premiere) or (
        avant is not None and avant.retire_le is not None
    )
    if nouveau:
        prix = prix_en_json(m.prix)
        revenu = True if avant is not None else None
        yield Changement(Nature.NOUVEAU, m.modele, _donnees(m, prix=prix, revenu=revenu))
        return
    if m.obsolete and (avant is None or not avant.obsolete or avant.retrait_le != m.retrait_le):
        yield Changement(Nature.OBSOLETE, m.modele, _donnees(m))
    if avant is not None and m.prix and avant.prix_connu and m.prix != avant.prix_connu:
        yield Changement(
            Nature.PRIX,
            m.modele,
            _donnees(m, avant=prix_en_json(avant.prix_connu), apres=prix_en_json(m.prix)),
        )


def comparer(
    avant: EtatListe | None,
    lus: Collection[ModeleDecouvert],
    instant: datetime,
    *,
    declares: Collection[str] = (),
    au_catalogue: Collection[str] = (),
    complete: bool = True,
    abonnement: bool = False,
) -> Comparaison:
    """Nouvel état de la liste et changements à annoncer, dans un ordre fixe.

    `avant` est `None` à la première lecture : elle sert de point de départ, seul ce qui touche
    un modèle déclaré est annoncé. `au_catalogue` : modèles déjà servis par ce fournisseur, donc
    suivis même s'ils manquent dès la première lecture. `complete` est faux si une partie des
    accès n'a pas répondu : aucune absence n'en est alors déduite. Sont annoncés les modèles
    déclarés et ceux qui pourraient l'être (`proposable`).
    """
    instant = instant.astimezone(UTC)
    connus = dict(avant or {})
    premiere = avant is None
    etat: dict[str, ModeleSuivi] = {}
    changements: list[Changement] = []
    declares = frozenset(declares)
    for lu in lus:
        if lu.modele not in etat:
            etat[lu.modele] = _suivi(lu, connus.get(lu.modele), instant)
    publies = dict(etat)
    for nom, m in publies.items():
        suivi = etat[nom] = m if m.present else _sans_les_noms_servis(m, publies)
        ancien = connus.get(nom)
        declare = not declares.isdisjoint(suivi.noms)
        if declare or (suivi.proposable and not premiere):
            changements.extend(_changements_d_un_present(suivi, ancien, premiere))
    for nom in au_catalogue:
        # Un nom devenu l'alias d'un modèle déjà suivi est ce modèle : une seule annonce (V4).
        if trouver(connus, nom) is None and trouver(etat, nom) is None:
            connus[nom] = ModeleSuivi(nom, proposable=False)
    # Un nom qui n'est plus publié que comme alias répond encore : ni absent, ni retiré.
    absents = [
        _sans_les_noms_servis(m, publies)
        for nom, m in connus.items()
        if nom not in etat and ((p := trouver(publies, nom)) is None or not p.present)
    ]
    vivants = [m for m in connus.values() if m.retire_le is None]
    disparus = [m for m in absents if m.retire_le is None]
    chute = len(disparus) > NOMBRE_CHUTE and len(disparus) > PART_CHUTE * len(vivants)
    delai = DELAI_CHUTE if chute else DELAI_CONFIRMATION
    for m in absents:
        if m.retire_le is not None or not complete:
            etat[m.modele] = m
            continue
        prevu = m.retrait_le is not None and m.retrait_le <= instant.date()
        confirme = m.absent_depuis is not None and instant - m.absent_depuis >= delai
        if not (confirme or (prevu and not chute)):
            etat[m.modele] = replace(m, absent_depuis=m.absent_depuis or instant)
            continue
        retire = etat[m.modele] = replace(m, absent_depuis=None, retire_le=instant)
        if m.proposable or not declares.isdisjoint(m.noms):
            nature = Nature.PLUS_ANNONCE if abonnement else Nature.RETIRE
            changements.append(Changement(nature, m.modele, _donnees(retire)))
    changements.sort(key=lambda c: (c.modele, c.nature))
    return Comparaison(etat, tuple(changements))
