"""Faux dépôt Git/GitHub en mémoire : la source des faits en attendant la session 14.

Il tient ce que l'Orchestrateur lit sur GitHub pour décider (`spec` § 2.5, 3.4) : branches,
commits (auteur et fichiers), PR, état de la CI, nombre de tests, conflit avec `main`. Les
agents simulés y poussent leurs commits ; les activités de pilotage y lisent les faits.

Ce n'est **pas** un mécanisme de production : l'état vit dans la mémoire du processus du
worker et disparaît avec lui. La session 14 le remplace par le client GitHub App.

Chaque opération qui modifie le dépôt est idempotente quand une activité Temporal peut la
rejouer (création de branche, ouverture de PR, fusion) et reçoit un numéro de séquence
global croissant : l'ordre réel des opérations reste lisible dans `journal`.
"""

import hashlib
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime

from cadence.controles.diff import lignes_du_contenu
from cadence.controles.modele import ComptageTests, DonneesControles, FichierModifie
from cadence.github.faits import (
    EtatCI,
    EtatControles,
    EtatProtection,
    EtatVersion,
    FaitsFusion,
    FaitsPasse,
    FichierExistant,
    FusionRefusee,
    LectureCI,
    ProtectionDepot,
    PrRefusee,
    TagRefuse,
    VersionMain,
)

SUFFIXE_RAPPORT_RECETTE = ".recette.md"


def _est_rapport(chemin: str, numero: str, recette: bool) -> bool:
    prefixe = f"rapports/{numero}-"
    if not chemin.startswith(prefixe) or "/" in chemin[len(prefixe) :]:
        return False
    return chemin.endswith(".md") and chemin.endswith(SUFFIXE_RAPPORT_RECETTE) == recette


@dataclass(frozen=True)
class Commit:
    sha: str
    auteur: str
    fichiers: tuple[str, ...]
    passe_id: uuid.UUID | None
    sequence: int

    @property
    def touche_au_code(self) -> bool:
        """Le commit modifie autre chose qu'un rapport de recette.

        Un commit sans fichier (fusion de `main` sans résolution) ne touche pas au code.
        """
        return any(
            not (f.startswith("rapports/") and f.endswith(SUFFIXE_RAPPORT_RECETTE))
            for f in self.fichiers
        )


@dataclass
class Branche:
    nom: str
    base: str
    nb_tests: int
    commits: list[Commit] = field(default_factory=list)
    pr_numero: int | None = None
    pr_prete: bool = False
    ci_verte: bool = False
    lectures_ci: int = 0
    """Lectures pendant lesquelles la CI de la tête tourne encore (ni verte ni rouge)."""
    listes_publiees: dict[uuid.UUID, tuple[str, ...]] = field(default_factory=dict)
    """« Non vérifié » publiés dans la PR par l'Orchestrateur, par passe (RG-10)."""
    conflit: bool = False
    fusionnee: bool = False
    sha_fusion: str | None = None
    sequence_verdict: int | None = None
    non_verifies_pr: tuple[str, ...] = ()
    contenus: dict[str, str] = field(default_factory=dict)
    """Dernier contenu connu des fichiers poussés avec leur texte (contrôles après passe)."""
    supprimes: set[str] = field(default_factory=set)
    """Fichiers de `main` que la branche retire."""
    repare_main: bool = False
    """La branche porte le correctif d'une CI rouge sur `main` (session de réparation)."""

    @property
    def fichiers(self) -> tuple[str, ...]:
        """Fichiers modifiés par la branche (diff de la PR), sans doublon, triés."""
        return tuple(sorted({f for c in self.commits for f in c.fichiers}))

    @property
    def ci(self) -> LectureCI:
        if self.lectures_ci > 0:
            return LectureCI(EtatCI.EN_COURS, "encore en cours : tests")
        if self.ci_verte:
            return LectureCI(EtatCI.VERTE)
        if not self.commits:
            return LectureCI(EtatCI.ABSENTE, "aucun contrôle de CI sur le dernier commit")
        return LectureCI(EtatCI.ROUGE, "en échec : tests")


class BrancheInconnue(KeyError):
    """Opération sur une branche absente du faux dépôt."""


class FauxDepot:
    """Dépôt en mémoire : `main`, branches de session, PR et CI."""

    def __init__(self, nom: str = "exemple/projet-jouet", nb_tests_main: int = 10) -> None:
        self.nom = nom
        self.nb_tests_main = nb_tests_main
        self.ci_main_verte = True
        self.ci_main_en_cours = False
        self.lenteur_ci = 0
        """Nombre de lectures avant que la CI d'un commit poussé ne soit finie (CI lente)."""
        self.publication_refusee = False
        """GitHub refuse les commentaires de l'Orchestrateur (droits retirés, PR verrouillée)."""
        self.sha_main = self._sha("main", 0)
        self.branches: dict[str, Branche] = {}
        self.fichiers_main: dict[str, str] = {}
        """Contenu connu de `main` : fichiers des branches fusionnées et commits directs de
        l'Orchestrateur (décisions, journal)."""
        self.journal: list[tuple[int, str, str]] = []
        self.instantanes: dict[str, dict[str, str]] = {}
        """Contenu de `main` à chaque fusion (empreinte → fichiers), pour relire un commit."""
        self._sequence = 0
        self._prochaine_pr = 1
        self._commits_fichiers: dict[str, str] = {}
        self.tags: dict[str, str] = {}
        """Tags posés (nom → commit) ; jamais déplacés."""
        self.tag_refuse: str | None = None
        """Motif du refus opposé à toute création de tag (droits, règle du dépôt)."""
        self.pr_refusee: str | None = None
        """Motif du refus que GitHub oppose à l'ouverture d'une PR par l'Orchestrateur."""
        self.protection: ProtectionDepot | Exception = ProtectionDepot(
            EtatProtection.PROTEGEE, "`main` est protégée."
        )
        """Résultat de la mise en protection, réglé par les essais ; une erreur est levée."""
        self.mises_en_protection = 0
        self.issues: list[tuple[uuid.UUID, uuid.UUID, str, str]] = []
        """Issues d'escalade ouvertes (projet, escalade, titre, corps) ; numéro = rang + 1."""

    # --- Outils ---------------------------------------------------------------------

    @staticmethod
    def _sha(*parties: object) -> str:
        return hashlib.sha1(  # noqa: S324 (empreinte factice, pas de sécurité)
            "|".join(str(p) for p in parties).encode()
        ).hexdigest()

    def _suivant(self, type_operation: str, branche: str) -> int:
        self._sequence += 1
        self.journal.append((self._sequence, type_operation, branche))
        return self._sequence

    def branche(self, nom: str) -> Branche:
        try:
            return self.branches[nom]
        except KeyError:
            raise BrancheInconnue(nom) from None

    # --- Écritures (agents et Orchestrateur) ------------------------------------------

    def creer_branche(self, nom: str) -> Branche:
        """Crée la branche depuis `main` ; sans effet si elle existe déjà."""
        if nom not in self.branches:
            self.branches[nom] = Branche(nom, base=self.sha_main, nb_tests=self.nb_tests_main)
            self._suivant("branche", nom)
        return self.branches[nom]

    def pousser(
        self,
        nom: str,
        auteur: str,
        fichiers: tuple[str, ...],
        passe_id: uuid.UUID | None = None,
        nb_tests: int | None = None,
        ci_verte: bool = True,
        contenus: Mapping[str, str] | None = None,
        repare_main: bool = False,
        supprimes: tuple[str, ...] = (),
    ) -> Commit:
        """Ajoute un commit sur la branche ; la CI de la tête prend la valeur donnée.

        `contenus` : texte de certains des fichiers poussés (lu par les contrôles après passe).
        `supprimes` : fichiers retirés par le commit.
        `repare_main` : le commit corrige la panne de la CI de `main` (RG-12).
        """
        branche = self.creer_branche(nom)
        branche.repare_main = branche.repare_main or repare_main
        branche.contenus.update(contenus or {})
        branche.supprimes = (branche.supprimes - set(fichiers)) | set(supprimes)
        for chemin in supprimes:
            branche.contenus.pop(chemin, None)
        fichiers = tuple(dict.fromkeys((*fichiers, *supprimes)))
        sequence = self._suivant("commit", nom)
        commit = Commit(
            self._sha(nom, sequence, auteur, fichiers), auteur, fichiers, passe_id, sequence
        )
        branche.commits.append(commit)
        branche.ci_verte = ci_verte
        branche.lectures_ci = self.lenteur_ci
        if nb_tests is not None:
            branche.nb_tests = nb_tests
        return commit

    def ouvrir_pr(self, nom: str, non_verifies: tuple[str, ...] = ()) -> int:
        """Ouvre la PR brouillon de la branche (idempotent) ; renvoie son numéro."""
        branche = self.branche(nom)
        if branche.pr_numero is None:
            branche.pr_numero = self._prochaine_pr
            self._prochaine_pr += 1
            self._suivant("pr", nom)
        branche.non_verifies_pr = tuple(sorted({*branche.non_verifies_pr, *non_verifies}))
        return branche.pr_numero

    def passer_pr_prete(self, nom: str) -> None:
        self.branche(nom).pr_prete = True

    def enregistrer_verdict(self, nom: str) -> None:
        """La recette a déposé son verdict après son dernier commit."""
        self.branche(nom).sequence_verdict = self._suivant("verdict", nom)

    def marquer_conflit(self, nom: str, conflit: bool = True) -> None:
        self.branche(nom).conflit = conflit

    def tete(self, nom: str) -> str:
        """Empreinte de la tête de la branche (son point de départ si elle n'a aucun commit)."""
        branche = self.branche(nom)
        return branche.commits[-1].sha if branche.commits else branche.base

    def fusionner(self, nom: str, sha: str | None = None) -> str:
        """Fusion par squash dans `main` (idempotent) ; renvoie l'empreinte du commit.

        Comme GitHub (`spec` § 3.6) : si `sha` est donné et que la tête de la branche a changé
        depuis, la fusion est refusée (`FusionRefusee`) et rien n'est fusionné.
        """
        branche = self.branche(nom)
        if branche.sha_fusion is None and sha is not None and sha != self.tete(nom):
            raise FusionRefusee("tete_modifiee", f"tête attendue {sha[:7]}")
        if branche.sha_fusion is None:
            sequence = self._suivant("fusion", nom)
            branche.fusionnee = True
            branche.sha_fusion = self._sha("main", sequence, nom)
            self.sha_main = branche.sha_fusion
            # Squash : instantané du contenu fusionné, relisible à l'empreinte de la fusion.
            # Comme sur GitHub, `main` contient ensuite les fichiers de la branche.
            self.fichiers_main.update(branche.contenus)
            for chemin in branche.supprimes:
                self.fichiers_main.pop(chemin, None)
            self.instantanes[branche.sha_fusion] = dict(self.fichiers_main)
            self.nb_tests_main = max(self.nb_tests_main, branche.nb_tests)
            # RG-12 : seule la fusion d'un correctif à CI verte rend `main` verte ; une autre
            # fusion (PR `[PLAN]`, session ordinaire) laisse la panne en place.
            if branche.repare_main and branche.ci_verte:
                self.ci_main_verte = True
        return branche.sha_fusion

    def ecrire_sur_main(self, chemin: str, contenu: str) -> str:
        """Commit direct de l'Orchestrateur sur `main` (`spec` § 3.6) ; renvoie son empreinte.

        Idempotent : réécrire le même contenu ne crée pas de commit. Écraser un fichier
        existant avec un autre contenu est refusé (`FichierExistant`).
        """
        actuel = self.fichiers_main.get(chemin)
        if actuel is not None and actuel != contenu:
            raise FichierExistant(chemin)
        if actuel is None:
            sequence = self._suivant("commit-main", chemin)
            self.fichiers_main[chemin] = contenu
            self.sha_main = self._sha("main", sequence, chemin)
            self._commits_fichiers[chemin] = self.sha_main
        return self._commits_fichiers[chemin]

    def remplacer_sur_main(self, chemin: str, contenu: str) -> str:
        """Réécrit un fichier de `main` (journal) ; renvoie l'empreinte du commit."""
        sequence = self._suivant("commit-main", chemin)
        self.fichiers_main[chemin] = contenu
        self.sha_main = self._sha("main", sequence, chemin)
        self._commits_fichiers[chemin] = self.sha_main
        return self.sha_main

    # --- Lectures (faits) ---------------------------------------------------------------

    def lire_dossier(self, nom: str, dossier: str) -> dict[str, str]:
        """Fichiers d'un dossier tels qu'on les voit sur la branche `nom` : ceux de `main`,
        puis ceux poussés avec leur texte sur la branche ; non récursif. L'empreinte d'une
        fusion donne le contenu fusionné ; toute autre référence, les fichiers de `main`."""
        prefixe = dossier.rstrip("/") + "/"
        branche = self.branches.get(nom)
        if nom in self.instantanes:
            vus = self.instantanes[nom]
        else:
            vus = {**self.fichiers_main, **(branche.contenus if branche is not None else {})}
            for retire in branche.supprimes if branche is not None else ():
                vus.pop(retire, None)
        return {
            chemin: texte
            for chemin, texte in sorted(vus.items())
            if chemin.startswith(prefixe) and "/" not in chemin[len(prefixe) :]
        }

    def faits_passe(self, nom: str, numero: str, passe_id: uuid.UUID) -> FaitsPasse:
        branche = self.creer_branche(nom)
        fichiers_passe = sorted(
            {f for c in branche.commits if c.passe_id == passe_id for f in c.fichiers}
        )
        return FaitsPasse(
            pr_presente=branche.pr_numero is not None,
            pr_numero=branche.pr_numero,
            ci_verte=branche.ci.verte,
            detail_ci=branche.ci.detail,
            rapport_present=any(_est_rapport(f, numero, False) for f in branche.fichiers),
            fichiers_branche=branche.fichiers,
            fichiers_passe=tuple(fichiers_passe),
            nb_tests_avant=self.nb_tests_main,
            nb_tests_apres=branche.nb_tests,
            non_verifies_pr=branche.non_verifies_pr,
        )

    def fichiers_modifies(self, nom: str, depuis: str) -> tuple[str, ...]:
        commits = self.creer_branche(nom).commits
        rang = next((i for i, c in enumerate(commits) if c.sha == depuis), -1)
        return tuple(sorted({f for c in commits[rang + 1 :] for f in c.fichiers}))

    def donnees_controles(self, nom: str, numero: str) -> DonneesControles:
        """Données des contrôles : fichiers de la branche (lus en entier), nombre de tests."""
        branche = self.creer_branche(nom)
        fichiers = tuple(
            FichierModifie(
                chemin,
                "added",
                ajouts=len(lignes),
                lignes_ajoutees=lignes,
            )
            for chemin in branche.fichiers
            for lignes in [lignes_du_contenu(branche.contenus.get(chemin, ""))]
        )
        rapports = [f for f in branche.fichiers if _est_rapport(f, numero, False)]
        return DonneesControles(
            fichiers=fichiers,
            tests_avant=ComptageTests(self.nb_tests_main),
            tests_apres=(
                ComptageTests(branche.nb_tests)
                if branche.lectures_ci == 0
                else f"aucun artefact « junit » pour le commit {self.tete(nom)[:7]}"
            ),
            rapport=(rapports[0], branche.contenus.get(rapports[0], "")) if rapports else None,
            autres_rapports=tuple((r, branche.contenus.get(r, "")) for r in rapports[1:]),
            modele_rapport=self.fichiers_main.get("rapports/MODELE.md"),
        )

    def faits_fusion(self, nom: str, numero: str) -> FaitsFusion:
        branche = self.branche(nom)
        commits_de_code = [c.sequence for c in branche.commits if c.touche_au_code]
        dernier_code = max(commits_de_code, default=0)
        return FaitsFusion(
            ci_verte=branche.ci.verte,
            detail_ci=branche.ci.detail,
            verdict_sur_dernier_commit_de_code=(
                branche.sequence_verdict is not None and branche.sequence_verdict > dernier_code
            ),
            rapports_presents=any(_est_rapport(f, numero, False) for f in branche.fichiers)
            and any(_est_rapport(f, numero, True) for f in branche.fichiers),
            conflit=branche.conflit,
            sha_tete=self.tete(nom),
        )


class DepotSimule:
    """Le faux dépôt derrière l'interface asynchrone `Depot` des activités (simulation)."""

    def __init__(self, depot: FauxDepot) -> None:
        self.depot = depot

    async def proteger(self) -> ProtectionDepot:
        self.depot.mises_en_protection += 1
        if isinstance(self.depot.protection, Exception):
            raise self.depot.protection
        return self.depot.protection

    async def preparer_branche(self, branche: str) -> str:
        return self.depot.creer_branche(branche).base

    async def tete(self, branche: str) -> str | None:
        return self.depot.tete(branche) if branche in self.depot.branches else None

    async def faits_passe(
        self, branche: str, numero: str, passe_id: uuid.UUID, tete_avant: str | None = None
    ) -> FaitsPasse:
        # Le faux dépôt marque chaque commit de sa passe : `tete_avant` est inutile ici.
        return self.depot.faits_passe(branche, numero, passe_id)

    async def fichiers_modifies(self, branche: str, depuis: str) -> tuple[str, ...]:
        return self.depot.fichiers_modifies(branche, depuis)

    async def faits_fusion(self, branche: str, numero: str) -> FaitsFusion:
        faits = self.depot.faits_fusion(branche, numero)
        self._avancer_ci(branche)
        return faits

    def _avancer_ci(self, branche: str) -> None:
        cible = self.depot.branches.get(branche)
        if cible is not None and cible.lectures_ci > 0:
            cible.lectures_ci -= 1

    async def donnees_controles(self, branche: str, numero: str) -> DonneesControles:
        return self.depot.donnees_controles(branche, numero)

    async def passer_pr_prete(self, branche: str) -> None:
        self.depot.passer_pr_prete(branche)

    async def fusionner(self, branche: str, sha: str | None, titre: str) -> str:
        return self.depot.fusionner(branche, sha)

    async def ci_branche(self, branche: str) -> LectureCI:
        lecture = self.depot.creer_branche(branche).ci
        self._avancer_ci(branche)
        return lecture

    async def ci_main(self) -> LectureCI:
        if self.depot.ci_main_en_cours:
            return LectureCI(EtatCI.EN_COURS, "encore en cours : tests")
        if self.depot.ci_main_verte:
            return LectureCI(EtatCI.VERTE)
        return LectureCI(EtatCI.ROUGE, "en échec : tests")

    async def tete_main(self) -> str:
        return self.depot.sha_main

    async def version_main(self, chemin: str, artefact: str) -> VersionMain:
        prefixe = chemin.rstrip("/")
        present = any(c == prefixe or c.startswith(f"{prefixe}/") for c in self.depot.fichiers_main)
        return VersionMain(
            EtatVersion.LUE if present else EtatVersion.DOSSIER_ABSENT,
            self.depot.sha_main,
            datetime.now(UTC),
            "Version simulée",
            EtatControles.PRETS,
        )

    async def ci_commit(self, sha: str) -> LectureCI:
        return await self.ci_main()

    async def tags(self) -> dict[str, str]:
        return dict(self.depot.tags)

    async def creer_tag(self, nom: str, sha: str) -> str:
        if nom not in self.depot.tags:
            if self.depot.tag_refuse is not None:
                raise TagRefuse(self.depot.tag_refuse)
            self.depot.tags[nom] = sha
            self.depot._suivant("tag", nom)
        return self.depot.tags[nom]

    async def ouvrir_pr(self, branche: str, titre: str, corps: str) -> int:
        if self.depot.pr_refusee is not None:
            raise PrRefusee(self.depot.pr_refusee)
        self.depot.creer_branche(branche)
        return self.depot.ouvrir_pr(branche)

    async def publier_non_verifies(
        self, branche: str, passe_id: uuid.UUID, elements: tuple[str, ...]
    ) -> tuple[str, ...]:
        cible = self.depot.creer_branche(branche)
        if cible.pr_numero is None or self.depot.publication_refusee:
            return ()
        # Comme le client réel : ce que la PR liste déjà à l'identique n'est pas répété.
        a_publier = tuple(e for e in elements if e not in cible.non_verifies_pr)
        if a_publier:
            cible.listes_publiees[passe_id] = a_publier
        return elements

    async def lister_dossier_main(self, dossier: str) -> tuple[str, ...]:
        prefixe = dossier.rstrip("/") + "/"
        return tuple(
            sorted(
                c
                for c in self.depot.fichiers_main
                if c.startswith(prefixe) and "/" not in c[len(prefixe) :]
            )
        )

    async def lire_dossier_main(self, dossier: str) -> dict[str, str]:
        prefixe = dossier.rstrip("/") + "/"
        return {c: t for c, t in self.depot.fichiers_main.items() if c.startswith(prefixe)}

    async def lire_dossier(self, branche: str, dossier: str) -> dict[str, str]:
        return self.depot.lire_dossier(branche, dossier)

    async def lire_fichiers(self, chemins: Sequence[str], ref: str | None = None) -> dict[str, str]:
        vus = self.depot.instantanes.get(ref or "", self.depot.fichiers_main)
        return {c: vus[c] for c in chemins if c in vus}

    async def ecrire_sur_main(self, chemin: str, contenu: str, message: str) -> str:
        return self.depot.ecrire_sur_main(chemin, contenu)

    async def modifier_sur_main(
        self, chemin: str, transformer: Callable[[str | None], str], message: str
    ) -> str | None:
        avant = self.depot.fichiers_main.get(chemin)
        apres = transformer(avant)
        if apres == avant:
            return None
        return self.depot.remplacer_sur_main(chemin, apres)

    async def ouvrir_issue_escalade(
        self, projet_id: uuid.UUID, escalade_id: uuid.UUID, titre: str, corps: str
    ) -> int:
        for rang, (projet, escalade, _, _) in enumerate(self.depot.issues, start=1):
            if (projet, escalade) == (projet_id, escalade_id):
                return rang  # idempotent, comme `DepotGitHub` (une issue par escalade)
        self.depot.issues.append((projet_id, escalade_id, titre, corps))
        return len(self.depot.issues)


def depots_simules(depot: FauxDepot) -> Callable[[str], DepotSimule]:
    """Le même faux dépôt pour tous les projets (simulation, tests)."""
    simule = DepotSimule(depot)

    def depots(_nom: str) -> DepotSimule:
        return simule

    return depots


__all__ = [
    "SUFFIXE_RAPPORT_RECETTE",
    "BrancheInconnue",
    "Commit",
    "DepotSimule",
    "FaitsFusion",
    "FaitsPasse",
    "FauxDepot",
    "FichierExistant",
    "FusionRefusee",
    "depots_simules",
]
