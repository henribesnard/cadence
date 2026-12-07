"""Vocabulaire du plan : phases, jalons, sessions, critères (`docs/FORMAT-PLAN.md`)."""

import re
from dataclasses import dataclass, field
from enum import StrEnum

MOTIF_NUMERO = re.compile(r"^(\d{2})([a-z]?)$")
MOTIF_JALON = re.compile(r"^H\d{1,3}[a-z]?$")
MOTIF_PHASE = re.compile(r"^[0-9A-Z]{1,3}$")
MOTIF_FICHIER_SESSION = re.compile(r"^sessions/(\d{2}[a-z]?)-([a-z0-9]+(?:-[a-z0-9]+)*)\.md$")


class Environnement(StrEnum):
    """Environnements d'exécution d'une passe (`docs/ENVIRONNEMENTS.md`)."""

    CLOUD = "CLOUD"
    CLOUD_SECRETS = "CLOUD-SECRETS"
    POSTE = "POSTE"
    HOTE = "HÔTE"


def accorder(nombre: int, mot: str) -> str:
    """`1 jalon`, `0 jalon`, `5 jalons` : pluriel français régulier (en -s)."""
    return f"{nombre} {mot}{'s' if nombre > 1 else ''}"


def cle_numero(numero: str) -> tuple[int, str]:
    """Clé de tri d'un numéro de session : `03` < `15` < `15b` < `16`."""
    correspondance = MOTIF_NUMERO.match(numero)
    if correspondance is None:
        return (10**6, numero)
    return (int(correspondance.group(1)), correspondance.group(2))


@dataclass(frozen=True)
class Critere:
    """Critère d'acceptation numéroté (le numéro est explicite dans le fichier)."""

    numero: int
    texte: str


@dataclass(frozen=True)
class Phase:
    code: str
    titre: str
    objectif: str | None = None


@dataclass(frozen=True)
class JalonPlan:
    """Jalon humain déclaré par le plan (son état vit dans `ROADMAP.md` et en base)."""

    code: str
    objet: str


@dataclass(frozen=True)
class SessionPlan:
    """En-tête validé d'un fichier `sessions/NN-nom.md`."""

    numero: str
    nom: str
    titre: str
    phase: str
    chemin: str
    recette: str
    environnement: Environnement
    complexite: int
    fichiers_declares: tuple[str, ...]
    criteres: tuple[Critere, ...]
    depend_de: tuple[str, ...] = ()
    jalons: tuple[str, ...] = ()
    precision_environnement: str | None = None
    secrets: tuple[str, ...] = ()

    @property
    def libelle_environnement(self) -> str:
        if self.precision_environnement:
            return f"{self.environnement.value} ({self.precision_environnement})"
        return self.environnement.value


@dataclass(frozen=True)
class Plan:
    """Plan complet et valide : sessions triées par numéro."""

    projet: str
    phases: tuple[Phase, ...]
    jalons: tuple[JalonPlan, ...]
    sessions: tuple[SessionPlan, ...]
    suites: tuple[str, ...] = ()

    def session(self, numero: str) -> SessionPlan | None:
        return next((s for s in self.sessions if s.numero == numero), None)


@dataclass(frozen=True)
class ErreurPlan:
    """Erreur de format ou de cohérence, rattachée au fichier qui la porte."""

    fichier: str
    message: str

    def __str__(self) -> str:
        return f"{self.fichier} : {self.message}"


@dataclass
class PlanInvalide(Exception):
    """Le plan est refusé ; `erreurs` les liste toutes (pas seulement la première)."""

    erreurs: tuple[ErreurPlan, ...] = field(default_factory=tuple)

    def __str__(self) -> str:
        lignes = "\n".join(f"- {erreur}" for erreur in self.erreurs)
        return f"Plan refusé ({accorder(len(self.erreurs), 'erreur')}) :\n{lignes}"
