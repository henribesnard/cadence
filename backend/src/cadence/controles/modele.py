"""Données des contrôles après passe et leurs résultats structurés (`spec` § 3.5).

Les données (`DonneesControles`) sont lues sur le dépôt par `Depot.donnees_controles`
(GitHub ou faux dépôt) ; les résultats (`BilanControles`) sont rendus par
`regles.evaluer`, enregistrés dans le journal et affichés tels quels.
"""

import hashlib
import hmac
import json
from dataclasses import dataclass
from enum import StrEnum

from cadence.domaine.alertes import Alerte


class NomControle(StrEnum):
    """Les contrôles après passe, dans l'ordre d'affichage."""

    PERIMETRE = "perimetre"
    PLAN_ET_JOURNAL = "plan_et_journal"
    NOMBRE_DE_TESTS = "nombre_de_tests"
    SECRETS = "secrets"
    DEPENDANCES = "dependances"
    TAILLE_DU_DIFF = "taille_du_diff"
    RAPPORT = "rapport"

    @property
    def libelle(self) -> str:
        return LIBELLES[self]


LIBELLES: dict[NomControle, str] = {
    NomControle.PERIMETRE: "Fichiers dans les zones déclarées",
    NomControle.PLAN_ET_JOURNAL: "Plan et journal non modifiés (RG-09)",
    NomControle.NOMBRE_DE_TESTS: "Nombre de tests non décroissant (RG-08)",
    NomControle.SECRETS: "Aucun secret dans le diff",
    NomControle.DEPENDANCES: "Nouvelles dépendances vérifiées",
    NomControle.TAILLE_DU_DIFF: "Taille du diff sous le plafond",
    NomControle.RAPPORT: "Rapport présent et conforme au modèle",
}
"""Libellés français affichés pour chaque contrôle."""


# --- Données lues sur le dépôt ---------------------------------------------------------


@dataclass(frozen=True)
class FichierModifie:
    """Un fichier du diff de la PR (`GET /pulls/{n}/files`)."""

    chemin: str
    statut: str = "modified"
    """`added`, `modified`, `removed`, `renamed`… (vocabulaire de GitHub)."""
    ajouts: int = 0
    suppressions: int = 0
    ancien_chemin: str | None = None
    """Chemin avant un renommage : lui aussi est modifié par la PR."""
    lignes_ajoutees: tuple[tuple[int, str], ...] = ()
    """(numéro de ligne dans la version de la PR, texte) des lignes ajoutées."""


@dataclass(frozen=True)
class Manifeste:
    """Fichier de dépendances modifié par la PR, avant (base) et après (tête)."""

    chemin: str
    avant: str | None
    apres: str | None


@dataclass(frozen=True)
class ComptageTests:
    """Tests lus dans l'artefact JUnit de la CI (RG-08)."""

    executes: int
    """Cas de test exécutés : tous les `testcase` sauf ceux marqués `skipped`."""
    ignores: int = 0
    identifiants: frozenset[str] = frozenset()
    """`classe::nom` de chaque cas exécuté, pour nommer les tests disparus."""


@dataclass(frozen=True)
class DonneesControles:
    """Tout ce que les contrôles lisent sur le dépôt, pour une PR de session."""

    fichiers: tuple[FichierModifie, ...]
    tests_avant: ComptageTests | str
    """Tests de la base de la PR (artefact JUnit), ou le motif de leur absence."""
    tests_apres: ComptageTests | str
    """Tests de la tête de la PR (artefact JUnit), ou le motif de leur absence."""
    manifestes: tuple[Manifeste, ...] = ()
    rapport: tuple[str, str] | None = None
    """(chemin, contenu) du rapport `rapports/NN-….md` de la session à la tête de la PR."""
    autres_rapports: tuple[tuple[str, str], ...] = ()
    """Autres rapports `rapports/NN-….md` de la même session dans la PR (un agent réel peut en
    laisser un sous un ancien nom) : un seul conforme suffit."""
    modele_rapport: str | None = None
    """Contenu de `rapports/MODELE.md` sur `main` ; `None` : modèle de Cadence par défaut."""


# --- Résultats des outils -----------------------------------------------------------------


def empreinte_alerte(*parties: str) -> str:
    """Identité d'une alerte, pour reconnaître celle que le porteur a déjà écartée.

    Un condensat : il circule entre activités et workflows sans porter le texte signalé.
    """
    return hashlib.sha256(json.dumps(parties).encode()).hexdigest()


def empreinte_a_cle(cle: bytes, *parties: str) -> str:
    """Comme `empreinte_alerte`, pour un texte secret : HMAC-SHA256.

    Un simple condensat d'un secret court se retrouve en essayant les valeurs possibles ; sans
    la clé, qui n'est ni en base ni dans l'historique de Temporal, ces essais ne disent rien.
    """
    message = b"cadence-alerte-secret:" + json.dumps(parties).encode()
    return hmac.new(cle, message, hashlib.sha256).hexdigest()


@dataclass(frozen=True)
class Fuite:
    """Secret trouvé par gitleaks ; jamais sa valeur, seulement où et quoi."""

    regle: str
    fichier: str
    ligne: int
    empreinte: str = ""
    """Empreinte de la valeur, puis de sa place (`outils`) ; vide : jamais écartable."""


@dataclass(frozen=True, order=True)
class Paquet:
    ecosysteme: str
    nom: str
    version: str

    def __str__(self) -> str:
        return f"{self.ecosysteme} {self.nom} {self.version}"


@dataclass(frozen=True)
class Vulnerabilite:
    """Groupe de vulnérabilités d'osv-scanner (identifiants alias réunis)."""

    paquet: Paquet
    identifiant: str
    severite: float | None
    """Score CVSS le plus élevé du groupe (`max_severity`), `None` s'il est inconnu."""

    @property
    def empreinte(self) -> str:
        p = self.paquet
        return empreinte_alerte("osv", p.ecosysteme, p.nom, p.version, self.identifiant)


@dataclass(frozen=True)
class AnalyseDependances:
    """Paquets des manifestes avant et après, et vulnérabilités connues des paquets après."""

    paquets_avant: frozenset[Paquet]
    paquets_apres: frozenset[Paquet]
    vulnerabilites: tuple[Vulnerabilite, ...] = ()


# --- Résultats des contrôles --------------------------------------------------------------


@dataclass(frozen=True)
class ResultatControle:
    """Résultat d'un contrôle : réussi ou en échec, avec son motif et ses détails."""

    nom: NomControle
    reussi: bool
    motif: str
    details: tuple[str, ...] = ()
    alerte_securite: bool = False
    """Secret détecté ou vulnérabilité critique : escalade Sécurité immédiate (`spec` § 2.6)."""
    alertes: tuple[Alerte, ...] = ()
    """Alertes **nommées dans les détails** : seules celles-là peuvent être écartées."""
    ecartees: tuple[Alerte, ...] = ()
    """Alertes présentes, mais tues parce que le porteur les a déclarées fausses."""

    @property
    def phrase(self) -> str:
        """« Contrôle : motif (détails) », sans aucune valeur de secret."""
        details = f" ({', '.join(self.details)})" if self.details else ""
        return f"{self.nom.libelle} : {self.motif}{details}"


@dataclass(frozen=True)
class BilanControles:
    """Résultats de tous les contrôles d'une passe, dans l'ordre de `NomControle`."""

    resultats: tuple[ResultatControle, ...]
    nb_tests_avant: int | None = None
    """Tests comptés par le contrôle RG-08 ; `None` si l'artefact était illisible."""
    nb_tests_apres: int | None = None

    @property
    def motifs(self) -> tuple[str, ...]:
        """« Contrôle : motif (détails) » de chaque contrôle en échec."""
        return tuple(r.phrase for r in self.resultats if not r.reussi)

    @property
    def en_echec(self) -> tuple[str, ...]:
        """Noms des contrôles en échec."""
        return tuple(r.nom.value for r in self.resultats if not r.reussi)

    @property
    def reussi(self) -> bool:
        return not self.en_echec

    @property
    def alerte_securite(self) -> str | None:
        """Motif de l'escalade Sécurité, détails compris, `None` s'il n'y en a pas.

        Aucune valeur de secret : les détails ne portent que fichier, ligne et règle, ou
        paquet et identifiant de vulnérabilité.
        """
        alertes = [r.phrase for r in self.resultats if r.alerte_securite]
        return " ; ".join(alertes) if alertes else None

    @property
    def alertes(self) -> tuple[Alerte, ...]:
        """Alertes à soumettre au porteur (ADR 0013 § 8)."""
        return tuple(a for r in self.resultats if r.alerte_securite for a in r.alertes)

    @property
    def ecartees(self) -> tuple[Alerte, ...]:
        """Alertes encore présentes dans la PR, tues sur réponse du porteur."""
        return tuple(a for r in self.resultats for a in r.ecartees)

    def resultat(self, nom: NomControle) -> ResultatControle:
        return next(r for r in self.resultats if r.nom is nom)
