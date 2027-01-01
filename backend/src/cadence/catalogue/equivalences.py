"""Un modèle, plusieurs noms : seulement ceux que son fournisseur déclare équivalents (session 35).

Code pur. Une ressemblance de nom ne prouve rien : deux noms ne sont réunis que si une même entrée
de la liste publiée porte les deux, l'un comme identifiant ou comme alias de l'autre. Un nom déclaré
par deux entrées que rien d'autre ne relie (un « …-latest » en cours de bascule) est ambigu : il
reste seul, et ne les relie pas.

Une liste est celle d'un fournisseur **et** d'un type d'accès : les noms d'un abonnement et ceux
d'une clé d'API ne se rejoignent jamais.
"""

from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, field

from cadence.catalogue.sources import ModeleDecouvert
from cadence.catalogue.veille import EtatListe

FLOTTANT = "-latest"


@dataclass(frozen=True)
class Equivalences:
    """Noms équivalents d'une liste ; un nom inconnu n'équivaut qu'à lui-même."""

    _groupes: Mapping[str, frozenset[str]] = field(default_factory=dict)

    @classmethod
    def des_noms(cls, declares: Iterable[Collection[str]]) -> "Equivalences":
        """`declares` : pour chaque entrée publiée, son identifiant et ses alias."""
        voisins: dict[str, set[str]] = {}
        for noms in declares:
            for nom in noms:
                voisins.setdefault(nom, set()).update(noms)
        surs = {
            nom for nom, siens in voisins.items() if all(siens <= voisins[autre] for autre in siens)
        }
        return cls({nom: frozenset(voisins[nom] & surs) for nom in surs})

    @classmethod
    def de_l_etat(cls, etat: EtatListe) -> "Equivalences":
        """Un modèle retiré ne déclare plus rien : ses anciens noms ont pu passer à un autre."""
        return cls.des_noms(m.noms for m in etat.values() if m.retire_le is None)

    @classmethod
    def des_modeles(cls, lus: Iterable[ModeleDecouvert]) -> "Equivalences":
        return cls.des_noms((m.modele, *m.alias) for m in lus)

    def noms(self, nom: str) -> frozenset[str]:
        """Tous les noms de ce modèle, celui-ci compris."""
        return self._groupes.get(nom, frozenset({nom}))

    def autres(self, nom: str) -> list[str]:
        return sorted(self.noms(nom) - {nom})

    def parmi(self, nom: str, connus: Collection[str]) -> str | None:
        """Autre nom de ce modèle présent dans `connus`."""
        return next((n for n in self.autres(nom) if n in connus), None)

    def etendre(self, noms: Iterable[str]) -> frozenset[str]:
        return frozenset(n for nom in noms for n in self.noms(nom))


def noms_du_modele(nom: str, listes: Iterable[Equivalences]) -> frozenset[str]:
    """Noms du modèle réel, toutes listes d'un même fournisseur réunies (RG-02) : le modèle d'un
    abonnement et celui d'une clé d'API sont le même travailleur, même si leurs coûts se comptent à
    part."""
    listes = tuple(listes)
    noms = frozenset({nom})
    while (etendus := noms.union(*(li.etendre(noms) for li in listes))) != noms:
        noms = etendus
    return noms


def nom_principal(noms: Collection[str], servis: Collection[str] = ()) -> str:
    """Nom affiché pour un modèle : un nom déjà servi, puis un nom de version, le plus court."""
    return min(noms, key=lambda n: (n not in servis, n.endswith(FLOTTANT), len(n), n))
