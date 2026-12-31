"""Faits lus sur le dépôt et erreurs communes au faux dépôt et au client GitHub.

Les workflows de pilotage décident à partir de ces faits (`spec` § 2.5, 3.4) ; ils ne savent
pas s'ils viennent du faux dépôt en mémoire (simulation) ou de GitHub (`DepotGitHub`).
"""

from dataclasses import dataclass
from datetime import datetime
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


class EtatAcces(StrEnum):
    """Une GitHub App atteint-elle le dépôt (RP-1) ?"""

    ACCESSIBLE = "ACCESSIBLE"
    REFUSE = "REFUSE"
    PANNE = "PANNE"
    """GitHub ne répond pas : on ne sait pas, ce n'est pas un accès manquant."""


class EtatVersion(StrEnum):
    """Ce que Cadence a trouvé sur `main` (session 38)."""

    LUE = "LUE"
    DEPOT_VIDE = "DEPOT_VIDE"
    """Aucun commit sur `main`."""
    DOSSIER_ABSENT = "DOSSIER_ABSENT"
    REFUSE = "REFUSE"
    """GitHub répond, mais n'autorise pas la lecture."""
    PANNE = "PANNE"


class EtatControles(StrEnum):
    """Les contrôles automatiques du dépôt sont-ils prêts pour Cadence ?"""

    PRETS = "PRETS"
    EN_COURS = "EN_COURS"
    SANS_RESULTATS = "SANS_RESULTATS"
    """Ils existent, mais n'ont jamais publié les résultats de tests attendus."""
    ABSENTS = "ABSENTS"
    INCONNUS = "INCONNUS"


@dataclass(frozen=True)
class VersionMain:
    """Dernier commit de `main`, montré au porteur avant qu'il le déclare."""

    etat: EtatVersion
    commit_sha: str | None = None
    date: datetime | None = None
    message: str = ""
    """Première ligne du message de commit."""
    controles: EtatControles = EtatControles.INCONNUS


@dataclass(frozen=True)
class AccesApp:
    app: str
    """« Orchestrateur » ou « Agents »."""
    etat: EtatAcces
    cause: str = ""
    action: str = ""
    """Ce que le porteur doit faire sur GitHub ; vide si rien."""


class EtatProtection(StrEnum):
    """Protection du dépôt, telle que relue sur GitHub (RP-3)."""

    PROTEGEE = "PROTEGEE"
    INCOMPLETE = "INCOMPLETE"
    """Règles posées, mais l'effet relu n'est pas celui attendu (règle désactivée, règle du
    porteur qui bloque Cadence)."""
    REFUSEE = "REFUSEE"
    """GitHub refuse les règles : droit manquant ou offre insuffisante."""
    NON_VERIFIEE = "NON_VERIFIEE"
    """GitHub n'a pas répondu : l'état réel est inconnu."""


@dataclass(frozen=True)
class ProtectionDepot:
    """Résultat d'une mise en protection : jamais supposé, toujours relu."""

    etat: EtatProtection
    message: str
    action: str | None = None
    """Ce que le porteur doit faire, en français ; `None` si rien."""
    points: tuple[str, ...] = ()
    """Écarts constatés, un par ligne."""
    creees: tuple[str, ...] = ()
    """Règles créées cette fois-ci."""
    checks: tuple[str, ...] = ()
    """Checks de CI réellement observés, rendus obligatoires."""

    @property
    def protegee(self) -> bool:
        return self.etat is EtatProtection.PROTEGEE


class FichierExistant(ValueError):
    """Le fichier existe déjà sur `main` avec un autre contenu."""


class PrRefusee(RuntimeError):
    """Le dépôt refuse définitivement l'ouverture d'une pull request (droits de l'App)."""


class TagRefuse(RuntimeError):
    """GitHub refuse définitivement la création du tag ; rien n'a été posé."""


MOTIF_PROJET_ARRETE = "projet_arrete"
"""Fusion retenue par Cadence : le projet est en pause ou en arrêt d'urgence."""


class FusionRefusee(RuntimeError):
    """La fusion n'a pas eu lieu ; rien n'a été fusionné.

    `motif` : `tete_modifiee` (un commit est arrivé après la vérification, HTTP 409),
    `non_fusionnable` (conflit, checks obligatoires, HTTP 405), `pr_absente` ou `projet_arrete`.
    """

    def __init__(self, motif: str, detail: str = "") -> None:
        super().__init__(f"fusion refusée ({motif}) {detail}".strip())
        self.motif = motif
        self.detail = detail
