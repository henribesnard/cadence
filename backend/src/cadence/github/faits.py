"""Faits lus sur le dépôt et erreurs communes au faux dépôt et au client GitHub.

Les workflows de pilotage décident à partir de ces faits (`spec` § 2.5, 3.4) ; ils ne savent
pas s'ils viennent du faux dépôt en mémoire (simulation) ou de GitHub (`DepotGitHub`).
"""

from dataclasses import dataclass
from enum import StrEnum


class EtatCI(StrEnum):
    """État de la CI d'un commit. « En cours » n'est ni vert ni rouge (défaut D-P4-1)."""

    VERTE = "VERTE"
    ROUGE = "ROUGE"
    EN_COURS = "EN_COURS"
    ABSENTE = "ABSENTE"
    """Aucun contrôle ni run : dépôt sans CI, ou CI pas encore démarrée."""


@dataclass(frozen=True)
class LectureCI:
    """État de la CI et, si elle n'est pas verte, ce qui l'explique."""

    etat: EtatCI
    detail: str = ""

    @property
    def verte(self) -> bool:
        return self.etat is EtatCI.VERTE


@dataclass(frozen=True)
class FaitsPasse:
    """Faits lus sur le dépôt à la fin d'une passe (`spec` § 2.5)."""

    pr_presente: bool
    pr_numero: int | None
    ci_verte: bool
    rapport_present: bool
    fichiers_branche: tuple[str, ...]
    fichiers_passe: tuple[str, ...]
    nb_tests_avant: int
    nb_tests_apres: int
    non_verifies_pr: tuple[str, ...]
    detail_ci: str = ""
    """Pourquoi la CI n'est pas verte (jobs en échec, en cours, absente)."""


@dataclass(frozen=True)
class FaitsFusion:
    """Faits revérifiés juste avant la fusion (RG-04).

    `sha_tete` est la tête de la PR **vérifiée** : la fusion la transmet à GitHub (paramètre
    `sha`), qui refuse si un commit est arrivé depuis (`spec` § 3.6).
    """

    ci_verte: bool
    verdict_sur_dernier_commit_de_code: bool
    rapports_presents: bool
    conflit: bool
    sha_tete: str | None = None
    detail_ci: str = ""


class FichierExistant(ValueError):
    """Le fichier existe déjà sur `main` avec un autre contenu."""


class PrRefusee(RuntimeError):
    """Le dépôt refuse définitivement l'ouverture d'une pull request (droits de l'App)."""


class TagRefuse(RuntimeError):
    """GitHub refuse définitivement la création du tag ; rien n'a été posé."""


class FusionRefusee(RuntimeError):
    """GitHub a refusé la fusion ; rien n'a été fusionné.

    `motif` : `tete_modifiee` (un commit est arrivé après la vérification, HTTP 409),
    `non_fusionnable` (conflit, checks obligatoires, HTTP 405) ou `pr_absente`.
    """

    def __init__(self, motif: str, detail: str = "") -> None:
        super().__init__(f"fusion refusée ({motif}) {detail}".strip())
        self.motif = motif
        self.detail = detail
