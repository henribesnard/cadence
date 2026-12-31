"""Interface du dépôt vue par les activités de pilotage.

Deux implémentations : `faux_depot.DepotSimule` (simulation, en mémoire) et
`client.DepotGitHub` (GitHub réel, deux GitHub Apps). Les workflows n'en voient aucune : ils
appellent des activités qui reçoivent l'une ou l'autre à la création du worker.
"""

import uuid
from collections.abc import Callable, Sequence
from typing import Protocol

from cadence.controles.modele import DonneesControles
from cadence.github.faits import FaitsFusion, FaitsPasse, LectureCI, ProtectionDepot, VersionMain


class Depot(Protocol):
    async def preparer_branche(self, branche: str) -> str:
        """Crée la branche de session depuis `main` (idempotent) ; renvoie son commit de départ."""
        ...

    async def tete(self, branche: str) -> str | None:
        """Tête de la branche, `None` si elle n'existe pas."""
        ...

    async def faits_passe(
        self, branche: str, numero: str, passe_id: uuid.UUID, tete_avant: str | None = None
    ) -> FaitsPasse: ...

    async def fichiers_modifies(self, branche: str, depuis: str) -> tuple[str, ...]:
        """Fichiers changés sur la branche depuis ce commit. Si l'écart n'est plus lisible
        (branche réécrite), tous ceux de la branche : dans le doute, rien n'est oublié."""
        ...

    async def faits_fusion(self, branche: str, numero: str) -> FaitsFusion: ...

    async def donnees_controles(self, branche: str, numero: str) -> DonneesControles:
        """Diff de la PR, artefacts JUnit, manifestes et rapport : de quoi faire les contrôles
        après passe (`spec` § 3.5)."""
        ...

    async def passer_pr_prete(self, branche: str) -> None: ...

    async def ouvrir_pr(self, branche: str, titre: str, corps: str) -> int:
        """Numéro de la PR ouverte de la branche, créée en brouillon s'il n'y en a pas (DP-6).

        Idempotent. Lève `PrRefusee` si le dépôt refuse définitivement."""
        ...

    async def fusionner(self, branche: str, sha: str | None, titre: str) -> str:
        """Fusion par squash avec la tête vérifiée ; lève `FusionRefusee` sans rien fusionner."""
        ...

    async def ci_branche(self, branche: str) -> LectureCI:
        """CI de la tête de la branche, runs encore en cours compris."""
        ...

    async def ci_main(self) -> LectureCI:
        """CI de `main` : verte, rouge, en cours ou absente (RG-12)."""
        ...

    async def tete_main(self) -> str:
        """Commit en tête de `main`."""
        ...

    async def version_main(self, chemin: str, artefact: str) -> VersionMain:
        """Dernier commit de `main`, si `chemin` y est, et l'état des contrôles automatiques :
        `artefact` est le nom des résultats de tests que Cadence attend (session 38)."""
        ...

    async def ci_commit(self, sha: str) -> LectureCI:
        """CI d'un commit de `main`, lue comme celle de `main` : un commit de suivi sans CI
        renvoie à son parent (session 29)."""
        ...

    async def tags(self) -> dict[str, str]:
        """Tags du dépôt et commit de chacun (tag annoté déréférencé)."""
        ...

    async def creer_tag(self, nom: str, sha: str) -> str:
        """Pose un tag léger s'il n'existe pas ; rend le commit que porte réellement le tag.

        Un tag existant n'est jamais déplacé ni supprimé : l'appelant compare le commit rendu.
        Lève `TagRefuse` si le dépôt refuse définitivement."""
        ...

    async def publier_non_verifies(
        self, branche: str, passe_id: uuid.UUID, elements: tuple[str, ...]
    ) -> tuple[str, ...]:
        """Publie dans la PR la liste « non vérifié » du compte rendu d'une passe (RG-10).

        Idempotent (une seule publication par passe). Rend les éléments **relus dans la PR** :
        ceux qui manquent n'ont pas pu être publiés."""
        ...

    async def lister_dossier_main(self, dossier: str) -> tuple[str, ...]:
        """Chemins des fichiers d'un dossier de `main`, non récursif ; vide s'il est absent."""
        ...

    async def lire_dossier_main(self, dossier: str) -> dict[str, str]:
        """Fichiers d'un dossier de `main` (chemin → contenu), non récursif."""
        ...

    async def lire_dossier(self, ref: str, dossier: str) -> dict[str, str]:
        """Fichiers d'un dossier à une référence (branche ou empreinte de commit), chemin →
        contenu, non récursif ; vide si la référence ou le dossier n'existe pas
        (planificateur, session 22)."""
        ...

    async def lire_fichiers(self, chemins: Sequence[str], ref: str | None = None) -> dict[str, str]:
        """Contenu de ces fichiers à une référence (sinon `main`), sans ceux qui manquent."""
        ...

    async def ecrire_sur_main(self, chemin: str, contenu: str, message: str) -> str:
        """Commit direct de l'Orchestrateur sur `main` ; idempotent ; renvoie l'empreinte."""
        ...

    async def modifier_sur_main(
        self, chemin: str, transformer: Callable[[str | None], str], message: str
    ) -> str | None:
        """Lit, transforme et réécrit un fichier de `main` ; `None` s'il est inchangé."""
        ...

    async def ouvrir_issue_escalade(
        self, projet_id: uuid.UUID, escalade_id: uuid.UUID, titre: str, corps: str
    ) -> int:
        """Issue liée à une escalade (canal « issue GitHub », session 25) ; son numéro."""
        ...

    async def proteger(self) -> ProtectionDepot:
        """Protège `main` et les branches du projet, puis relit l'effet (RP-3). Idempotent :
        crée les règles absentes, n'en modifie aucune."""
        ...
