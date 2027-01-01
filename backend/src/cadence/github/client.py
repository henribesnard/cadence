"""Client GitHub de Cadence : deux GitHub Apps, faits du dépôt, fusion et journal (`spec` § 3.6).

Toute la mécanique HTTP vient de **githubkit** (ADR 0012) : authentification d'App (JWT signé
RS256, puis jeton d'installation mis en cache et renouvelé une minute avant son expiration),
relances sur limite de débit et erreurs 5xx, pagination. Rien de cela n'est recodé ici ; ce
module ne fait que traduire les réponses de l'API REST en faits pour le pilotage.

Deux identités séparées (`IdentiteApp`) :

- **Orchestrateur** : lit tout, fusionne, écrit sur `main` (journal, décisions), pose les
  labels, commente, crée les rulesets (`protection`) ; c'est la seule App autorisée sur `main`.
- **Agents** : pousse sur les branches `session/*` et `plan/*`, ouvre les PR. Cadence ne
  l'utilise que pour fournir au runner un jeton d'installation limité au dépôt du projet
  (`jeton_installation`).

Le cache HTTP de githubkit est **désactivé** : une vérification avant fusion doit lire l'état
courant, jamais une réponse mise en cache.
"""

import base64
import re
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, cast
from urllib.parse import quote

import httpx
from githubkit import GitHub
from githubkit.auth import AppAuthStrategy
from githubkit.cache import MemCacheStrategy
from githubkit.exception import RequestError, RequestFailed

from cadence.adaptateurs.compte_rendu import CompteRenduAgent, CompteRenduInvalide, extraire
from cadence.adaptateurs.interface import AccesDepotRefuse
from cadence.controles.diff import lignes_ajoutees, lignes_du_contenu
from cadence.controles.junit import JUnitInvalide, compter_archive
from cadence.controles.modele import ComptageTests, DonneesControles, FichierModifie, Manifeste
from cadence.controles.regles import ARTEFACT_JUNIT_DEFAUT, est_manifeste
from cadence.domaine.etats.gardes import est_rapport_de
from cadence.github.commandes import marque_escalade
from cadence.github.faits import (
    AccesApp,
    EtatAcces,
    EtatCI,
    EtatControles,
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
from cadence.github.faux_depot import SUFFIXE_RAPPORT_RECETTE, _est_rapport
from cadence.github.non_verifies import (
    deja_listes,
    lire_commentaire,
    marque_non_verifies,
    rendre_commentaire,
)
from cadence.github.protection import (
    BRANCHES_TEMOINS,
    CONTRAINTES_CLASSIQUES,
    RulesetLu,
    bilan_de_protection,
    ecarts,
    protection_sans_acces,
    refus_de_protection,
    rulesets,
)

Json = dict[str, Any]

LABELS: dict[str, str] = {
    "session:en-cours": "1f6feb",
    "session:en-recette": "d4a72c",
    "session:a-corriger": "cf222e",
    "recette:validee": "1a7f37",
    "orchestrateur:escalade": "8250df",
}
"""Labels posés par l'Orchestrateur (`spec` § 3.6) et leur couleur."""

LABEL_ESCALADE = "orchestrateur:escalade"
ARTEFACT_JUNIT = ARTEFACT_JUNIT_DEFAUT
"""Nom de l'artefact de la CI qui contient les rapports JUnit (contrôle RG-08)."""
MODELE_RAPPORT = "rapports/MODELE.md"
CONCLUSIONS_VERTES = frozenset({"success", "neutral", "skipped"})
DELAI_DEMARRAGE_CI = timedelta(minutes=10)
"""Un commit de `main` plus récent, sans aucun contrôle, attend encore sa CI."""
COMMITS_MAIN_LUS = 10
"""Commits de `main` remontés au plus pour trouver celui dont la CI (ou l'artefact) fait foi."""
PR_LUES_POUR_LES_CHECKS = 5
"""PR fusionnées remontées au plus pour trouver les noms réels des checks de la CI."""
STATUTS_ECRITURE_REFUSEE = frozenset({403, 404, 410, 422})
"""Refus de GitHub à l'écriture d'un commentaire qu'une relance ne changera pas."""
_FICHIERS_DE_SUIVI = re.compile(r"^(ROADMAP\.md|(decisions|rapports|livraisons)/.+\.md)$")
"""Fichiers de suivi : leur changement ne modifie aucun test."""


@dataclass(frozen=True)
class IdentiteApp:
    """Une GitHub App installée sur le dépôt du projet.

    `login` est le compte « bot » de l'App (`<slug>[bot]`) : auteur de ses commits et
    commentaires, il sert à reconnaître ce que l'App a écrit elle-même.
    """

    app_id: int
    cle_privee: str
    installation_id: int
    login: str


def creer_client(
    identite: IdentiteApp,
    depot: str,
    *,
    base_url: str | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> GitHub[Any]:
    """Client githubkit authentifié comme installation de l'App, limité au dépôt `depot`."""
    _, nom = depot.split("/", 1)
    strategie = AppAuthStrategy(str(identite.app_id), identite.cle_privee).as_installation(
        identite.installation_id, repositories=[nom]
    )
    return GitHub(
        strategie,
        base_url=base_url,
        async_transport=transport,
        http_cache=False,
        # Un cache propre au client : JWT et jeton d'installation ne se partagent pas entre
        # clients (le cache par défaut de githubkit est global au processus).
        cache_strategy=MemCacheStrategy(),
        user_agent="cadence-orchestrateur",
    )


STATUTS_ACCES_PERMANENT = frozenset({401, 403, 404, 422})
"""Réponses de GitHub à la demande d'un jeton d'installation qui ne changeront pas sans une
action du porteur : clé ou identifiant de l'App invalide (401), installation introuvable
(404), dépôt hors de l'installation (422, constaté au pilote réel), installation suspendue
(403). Les autres erreurs (5xx, limite de débit, déjà relancées par githubkit) restent
passagères."""

APP_ORCHESTRATEUR = "Orchestrateur"
APP_AGENTS = "Agents"
_VARIABLES = {APP_ORCHESTRATEUR: "CADENCE_GITHUB_ORCH", APP_AGENTS: "CADENCE_GITHUB_AGENTS"}
HORS_INSTALLATION = 422


def cause_et_action(depot: str, statut: int, app: str) -> tuple[str, str]:
    """Pourquoi l'App n'atteint pas le dépôt, et ce que le porteur doit faire (sans secret)."""
    variables = _VARIABLES[app]
    if statut == HORS_INSTALLATION:
        return (
            f"le dépôt {depot} n'est pas dans l'installation de l'App « {app} »",
            f"ajoutez ce dépôt à l'installation de l'App « {app} » (GitHub, Settings > "
            "Applications > Installed GitHub Apps > Configure > Repository access)",
        )
    if statut == 404:
        return (
            f"l'installation de l'App « {app} » est introuvable",
            f"réinstallez l'App « {app} » sur le dépôt du projet et vérifiez "
            f"{variables}_INSTALLATION_ID",
        )
    if statut == 403:
        return (
            f"l'installation de l'App « {app} » est suspendue ou refusée",
            f"réactivez l'installation de l'App « {app} » (GitHub, Settings > Applications > "
            "Installed GitHub Apps > Configure)",
        )
    return (
        f"GitHub refuse l'authentification de l'App « {app} »",
        f"vérifiez l'identifiant et la clé privée de l'App « {app} » "
        f"({variables}_APP_ID, {variables}_PRIVATE_KEY)",
    )


def message_acces_refuse(depot: str, statut: int) -> str:
    """Motif d'échec de la passe : la cause, puis l'action du porteur (sans secret)."""
    cause, action = cause_et_action(depot, statut, APP_AGENTS)
    return (
        f"accès au dépôt refusé (GitHub {statut}) : {cause}. Action du porteur : {action}, "
        "puis relancez la passe."
    )


def _refus_d_acces(erreur: RequestFailed) -> int | None:
    """Statut du refus permanent d'un jeton d'installation ; `None` si l'erreur est passagère."""
    reponse = erreur.response
    limite = reponse.headers.get("x-ratelimit-remaining") == "0"
    if reponse.status_code not in STATUTS_ACCES_PERMANENT or limite:
        return None
    return None if "retry-after" in reponse.headers else reponse.status_code


async def _demander_jeton(
    identite: IdentiteApp,
    depot: str,
    base_url: str | None,
    transport: httpx.AsyncBaseTransport | None,
    *,
    relances: bool = True,
) -> Any:
    _, nom = depot.split("/", 1)
    app = GitHub(
        AppAuthStrategy(str(identite.app_id), identite.cle_privee),
        base_url=base_url,
        async_transport=transport,
        http_cache=False,
        cache_strategy=MemCacheStrategy(),
        auto_retry=relances,
    )
    reponse = await app.rest.apps.async_create_installation_access_token(
        identite.installation_id, data={"repositories": [nom]}
    )
    return reponse.parsed_data


async def jeton_installation(
    identite: IdentiteApp,
    depot: str,
    *,
    base_url: str | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> tuple[str, datetime]:
    """Jeton d'installation (une heure) limité au dépôt, pour le conteneur de passe.

    Le runner en demande un nouveau avant l'expiration (`spec` § 3.6) ; Cadence ne le garde
    pas et ne le journalise jamais.
    """
    try:
        donnees = await _demander_jeton(identite, depot, base_url, transport)
    except RequestFailed as erreur:
        statut = _refus_d_acces(erreur)
        if statut is None:
            raise  # 5xx, limite de débit : passager, Temporal relance l'activité
        raise AccesDepotRefuse(message_acces_refuse(depot, statut)) from None
    return donnees.token, datetime.fromisoformat(donnees.expires_at.replace("Z", "+00:00"))


async def verifier_app(
    identite: IdentiteApp,
    depot: str,
    app: str,
    *,
    base_url: str | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> AccesApp:
    """L'App atteint-elle vraiment le dépôt (RP-1) ? GitHub ne donne un jeton limité au dépôt
    que s'il est dans l'installation.

    La demande ne porte que le **nom** du dépôt : le propriétaire se vérifie dans la réponse,
    sinon un homonyme d'un autre compte passerait. Une panne n'est jamais un refus.
    """
    try:
        # Sans relance : le porteur attend devant l'écran, et relance lui-même.
        donnees = await _demander_jeton(identite, depot, base_url, transport, relances=False)
    except RequestFailed as erreur:
        statut = _refus_d_acces(erreur)
        if statut is None:
            return AccesApp(app, EtatAcces.PANNE, f"GitHub {erreur.response.status_code}")
    except RequestError as erreur:  # réseau, délai dépassé
        return AccesApp(app, EtatAcces.PANNE, type(erreur).__name__)
    else:
        accordes = {str(d.full_name).lower() for d in donnees.repositories or []}
        if depot.lower() in accordes:
            return AccesApp(app, EtatAcces.ACCESSIBLE)
        statut = HORS_INSTALLATION
    cause, action = cause_et_action(depot, statut, app)
    return AccesApp(app, EtatAcces.REFUSE, cause, action)


def ci_verte(check_runs: list[Json], statut_combine: Json) -> bool:
    """CI verte : au moins un contrôle, tous terminés et réussis (check runs et statuts).

    Sans aucun contrôle la CI n'est pas verte : un dépôt sans CI ne fusionne pas.
    """
    if not check_runs and not statut_combine.get("total_count"):
        return False
    checks_ok = all(
        c.get("status") == "completed" and c.get("conclusion") in CONCLUSIONS_VERTES
        for c in check_runs
    )
    statuts_ok = not statut_combine.get("total_count") or statut_combine.get("state") == "success"
    return checks_ok and statuts_ok


def lire_ci(check_runs: list[Json], statut_combine: Json, runs: list[Json]) -> LectureCI:
    """État de la CI d'un commit : verte, rouge, en cours ou absente.

    Rouge seulement si un contrôle **terminé** a échoué : une CI en cours, ou pas encore
    démarrée, n'est pas rouge (défaut D-P4-1). `runs` : runs GitHub Actions du commit, qui
    existent avant leurs check runs et couvrent un workflow refusé au démarrage.
    """
    nb_statuts = int(statut_combine.get("total_count") or 0)
    echecs = sorted(
        str(c.get("name", "contrôle"))
        for c in check_runs
        if c.get("status") == "completed" and c.get("conclusion") not in CONCLUSIONS_VERTES
    )
    if nb_statuts and statut_combine.get("state") in ("failure", "error"):
        echecs.append("statut de commit")
    if not check_runs:
        echecs.extend(
            str(r.get("name") or "workflow")
            for r in runs
            if r.get("status") == "completed" and r.get("conclusion") not in CONCLUSIONS_VERTES
        )
    if echecs:
        return LectureCI(EtatCI.ROUGE, f"en échec : {', '.join(echecs)}")
    attendus = sorted(
        {str(c.get("name", "contrôle")) for c in check_runs if c.get("status") != "completed"}
        | {
            str(r.get("name") or "workflow")
            for r in runs
            if r.get("status", "completed") != "completed"
        }
    )
    if nb_statuts and statut_combine.get("state") == "pending":
        attendus.append("statut de commit")
    if attendus:
        return LectureCI(EtatCI.EN_COURS, f"encore en cours : {', '.join(attendus)}")
    if ci_verte(check_runs, statut_combine):
        return LectureCI(EtatCI.VERTE)
    return LectureCI(EtatCI.ABSENTE, "aucun contrôle de CI sur le dernier commit")


def non_verifies_du_corps(corps: str | None) -> tuple[str, ...]:
    """Éléments listés sous un titre « Non vérifié » du corps de la PR (une puce par élément)."""
    if not corps:
        return ()
    elements: list[str] = []
    dans_section = False
    for ligne in corps.splitlines():
        if ligne.startswith("#"):
            dans_section = "non vérifi" in ligne.lower()
            continue
        if dans_section and re.match(r"^\s*[-*]\s+", ligne):
            elements.append(re.sub(r"^\s*[-*]\s+", "", ligne).strip())
    return tuple(sorted(set(elements)))


def verdict_sur_dernier_commit_de_code(
    commits: list[tuple[str, tuple[str, ...]]], numero: str
) -> bool:
    """Le dernier commit de la PR qui touche au code précède le rapport de recette.

    `commits` : (empreinte, fichiers) dans l'ordre de la PR. Le verdict est valide si, après
    le dernier commit de code, un commit ajoute `rapports/NN-*.recette.md` et que plus rien
    d'autre que ce rapport n'est poussé ensuite (RG-04).
    """
    dernier_code = -1
    for rang, (_, fichiers) in enumerate(commits):
        if any(
            not (f.startswith("rapports/") and f.endswith(SUFFIXE_RAPPORT_RECETTE))
            for f in fichiers
        ):
            dernier_code = rang
    return any(
        any(_est_rapport(f, numero, True) for f in fichiers)
        for _, fichiers in commits[dernier_code + 1 :]
    )


def _refus_definitif(erreur: RequestFailed) -> bool:
    """Refus permanent d'une écriture ; une limite de débit (aussi un 403) n'en est pas un."""
    reponse = erreur.response
    if reponse.status_code not in STATUTS_ECRITURE_REFUSEE:
        return False
    limite = reponse.headers.get("x-ratelimit-remaining") == "0"
    return not limite and "retry-after" not in reponse.headers


def _message_github(erreur: RequestFailed) -> str:
    try:
        return str(erreur.response.json().get("message", ""))
    except (ValueError, AttributeError):
        return ""


class DepotGitHub:
    """Le dépôt d'un projet sur GitHub, vu par l'Orchestrateur (implémente `Depot`)."""

    def __init__(
        self,
        depot: str,
        orchestrateur: GitHub[Any],
        *,
        login_orchestrateur: str,
        login_agents: str,
        branche_principale: str = "main",
        artefact_junit: str = ARTEFACT_JUNIT,
        app_orchestrateur_id: int | None = None,
        app_agents_id: int | None = None,
    ) -> None:
        self.depot = depot
        self.artefact_junit = artefact_junit
        self.proprietaire, self.nom = depot.split("/", 1)
        self.gh = orchestrateur
        self.login_orchestrateur = login_orchestrateur
        self.login_agents = login_agents
        self.principale = branche_principale
        self.app_orchestrateur_id = app_orchestrateur_id
        self.app_agents_id = app_agents_id

    # --- Outils ------------------------------------------------------------------------

    async def _requete(self, methode: str, chemin: str, **kwargs: Any) -> Any:
        reponse = await self.gh.arequest(
            methode, f"/repos/{self.proprietaire}/{self.nom}{chemin}", **kwargs
        )
        return reponse.json() if reponse.content else None

    async def _pages(self, chemin: str, params: dict[str, Any] | None = None) -> list[Json]:
        """Toutes les pages d'une liste (`per_page=100`) ; s'arrête sur une page incomplète."""
        elements: list[Json] = []
        page = 1
        while True:
            lot = await self._requete(
                "GET", chemin, params={**(params or {}), "per_page": 100, "page": page}
            )
            if isinstance(lot, dict):  # réponses enveloppées (check runs, actions)
                cle = next(
                    (c for c in ("check_runs", "workflow_runs", "artifacts") if c in lot),
                    "check_runs",
                )
                lot = lot.get(cle, [])
            elements.extend(cast(list[Json], lot))
            if len(lot) < 100:
                return elements
            page += 1

    @staticmethod
    def _absent(erreur: RequestFailed) -> bool:
        return erreur.response.status_code == 404

    async def _pr(self, branche: str, etat: str = "all") -> Json | None:
        """PR de la branche : l'ouverte si elle existe, sinon la plus récente."""
        prs = await self._pages("/pulls", {"head": f"{self.proprietaire}:{branche}", "state": etat})
        ouvertes = [p for p in prs if p.get("state") == "open"]
        if ouvertes:
            return ouvertes[0]
        return max(prs, key=lambda p: int(p["number"]), default=None)

    async def _fichiers_pr(self, numero: int) -> tuple[str, ...]:
        fichiers = await self._pages(f"/pulls/{numero}/files")
        return tuple(sorted({str(f["filename"]) for f in fichiers}))

    async def _comparer(self, base: str, tete: str) -> Json:
        return cast(Json, await self._requete("GET", f"/compare/{base}...{tete}"))

    async def _ci(self, sha: str) -> LectureCI:
        checks = await self._pages(f"/commits/{sha}/check-runs")
        statut = cast(Json, await self._requete("GET", f"/commits/{sha}/status"))
        runs = await self._pages("/actions/runs", {"head_sha": sha})
        return lire_ci(checks, statut, runs)

    async def _lire(self, chemin: str, ref: str | None = None) -> tuple[str, str] | None:
        """(contenu, empreinte du blob) d'un fichier, `None` s'il est absent."""
        try:
            donnees = await self._requete(
                "GET", f"/contents/{chemin}", params={"ref": ref or self.principale}
            )
        except RequestFailed as erreur:
            if self._absent(erreur):
                return None
            raise
        contenu = base64.b64decode(donnees["content"]).decode()
        return contenu, str(donnees["sha"])

    # --- Interface `Depot` --------------------------------------------------------------

    async def tete(self, branche: str) -> str | None:
        try:
            ref = await self._requete("GET", f"/git/ref/heads/{branche}")
        except RequestFailed as erreur:
            if self._absent(erreur):
                return None
            raise
        return str(ref["object"]["sha"])

    async def tete_main(self) -> str:
        ref = await self._requete("GET", f"/git/ref/heads/{self.principale}")
        return str(ref["object"]["sha"])

    async def version_main(self, chemin: str, artefact: str) -> VersionMain:
        lecture = f"/commits/{self.principale}"
        try:
            commit = cast(Json, await self._requete("GET", lecture))
        except RequestFailed as erreur:
            code = erreur.response.status_code
            # Dépôt sans commit : 409 ; sans branche `main` : 422 (codes documentés par GitHub).
            if code in (404, 409, 422) and erreur.response.url.path.endswith(lecture):
                return VersionMain(EtatVersion.DEPOT_VIDE)
            if _refus_d_acces(erreur) is None:
                raise
            return VersionMain(EtatVersion.REFUSE)
        except RequestError as erreur:
            # Jeton de l'App refusé : githubkit enveloppe le refus de sa propre demande.
            if not isinstance(erreur.exc, RequestFailed) or _refus_d_acces(erreur.exc) is None:
                raise
            return VersionMain(EtatVersion.REFUSE)
        sha = str(commit["sha"])
        try:
            await self._requete("GET", f"/contents/{quote(chemin.strip('/'))}", params={"ref": sha})
            etat = EtatVersion.LUE
        except RequestFailed as erreur:
            if not self._absent(erreur):
                raise
            etat = EtatVersion.DOSSIER_ABSENT
        return VersionMain(
            etat,
            sha,
            datetime.fromisoformat(commit["commit"]["committer"]["date"]),
            str(commit["commit"]["message"]).partition("\n")[0][:200],
            await self._controles_prets(sha, artefact),
        )

    async def _controles_prets(self, sha: str, artefact: str) -> EtatControles:
        """Rien d'ici n'empêche de lancer : ce qui ne se lit pas est dit « inconnu »."""
        try:
            fichiers = await self._requete(
                "GET", "/contents/.github/workflows", params={"ref": sha}
            )
        except RequestFailed as erreur:
            return EtatControles.ABSENTS if self._absent(erreur) else EtatControles.INCONNUS
        if not any(str(f.get("name", "")).endswith((".yml", ".yaml")) for f in fichiers):
            return EtatControles.ABSENTS
        try:
            publies = await self._requete(
                "GET", "/actions/artifacts", params={"name": artefact, "per_page": 1}
            )
            if int(publies["total_count"]) > 0:
                return EtatControles.PRETS
            runs = await self._pages("/actions/runs", {"head_sha": sha})
        except RequestFailed:
            return EtatControles.INCONNUS
        en_cours = any(r.get("status") != "completed" for r in runs)
        return EtatControles.EN_COURS if en_cours else EtatControles.SANS_RESULTATS

    async def preparer_branche(self, branche: str) -> str:
        if await self.tete(branche) is not None:
            comparaison = await self._comparer(self.principale, branche)
            return str(comparaison["merge_base_commit"]["sha"])
        base = await self.tete(self.principale)
        if base is None:
            raise RuntimeError(f"branche {self.principale} absente du dépôt {self.depot}")
        try:
            await self._requete(
                "POST", "/git/refs", json={"ref": f"refs/heads/{branche}", "sha": base}
            )
        except RequestFailed as erreur:  # créée entre-temps (activité rejouée) : même résultat
            if erreur.response.status_code != 422:
                raise
            return await self.preparer_branche(branche)
        return base

    async def faits_passe(
        self, branche: str, numero: str, passe_id: uuid.UUID, tete_avant: str | None = None
    ) -> FaitsPasse:
        """Faits de fin de passe.

        Le nombre de tests (artefact JUnit de la CI) est lu par les contrôles après passe
        (session 16) : il vaut 0 avant et après ici, ce qui ne bloque ni ne valide rien.
        """
        pr = await self._pr(branche, etat="open")
        tete = await self.tete(branche)
        if pr is not None:
            fichiers_branche = await self._fichiers_pr(int(pr["number"]))
        elif tete is not None:
            comparaison = await self._comparer(self.principale, branche)
            fichiers_branche = tuple(sorted({f["filename"] for f in comparaison.get("files", [])}))
        else:
            fichiers_branche = ()
        if tete_avant is not None and tete is not None:
            comparaison = await self._comparer(tete_avant, branche)
            fichiers_passe = tuple(sorted({f["filename"] for f in comparaison.get("files", [])}))
        else:
            fichiers_passe = fichiers_branche
        ci = await self.ci_branche(branche, tete)
        return FaitsPasse(
            pr_presente=pr is not None,
            pr_numero=int(pr["number"]) if pr else None,
            ci_verte=ci.verte,
            detail_ci=ci.detail,
            rapport_present=any(_est_rapport(f, numero, False) for f in fichiers_branche),
            fichiers_branche=fichiers_branche,
            fichiers_passe=fichiers_passe,
            nb_tests_avant=0,
            nb_tests_apres=0,
            non_verifies_pr=non_verifies_du_corps(pr.get("body") if pr else None),
        )

    async def fichiers_modifies(self, branche: str, depuis: str) -> tuple[str, ...]:
        try:
            comparaison = await self._comparer(depuis, branche)
        except RequestFailed as erreur:
            if not _refus_definitif(erreur):
                raise
            comparaison = await self._comparer(self.principale, branche)
        return tuple(sorted({f["filename"] for f in comparaison.get("files", [])}))

    async def faits_fusion(self, branche: str, numero: str) -> FaitsFusion:
        pr = await self._pr(branche, etat="open")
        if pr is None:
            return FaitsFusion(False, False, False, False, None)
        numero_pr = int(pr["number"])
        # La PR relue une par une : `mergeable` n'est calculé que sur la lecture unitaire.
        detail = cast(Json, await self._requete("GET", f"/pulls/{numero_pr}"))
        sha = str(detail["head"]["sha"])
        commits = await self._pages(f"/pulls/{numero_pr}/commits")
        avec_fichiers: list[tuple[str, tuple[str, ...]]] = []
        for commit in commits:
            complet = cast(Json, await self._requete("GET", f"/commits/{commit['sha']}"))
            avec_fichiers.append(
                (str(commit["sha"]), tuple(f["filename"] for f in complet.get("files", [])))
            )
        fichiers = await self._fichiers_pr(numero_pr)
        ci = await self._ci(sha)
        return FaitsFusion(
            ci_verte=ci.verte,
            detail_ci=ci.detail,
            verdict_sur_dernier_commit_de_code=verdict_sur_dernier_commit_de_code(
                avec_fichiers, numero
            ),
            rapports_presents=any(_est_rapport(f, numero, False) for f in fichiers)
            and any(_est_rapport(f, numero, True) for f in fichiers),
            # `mergeable` vaut null tant que GitHub calcule : pas de conflit affirmé, la
            # fusion échouera proprement (405) s'il y en a un.
            conflit=detail.get("mergeable") is False,
            sha_tete=sha,
        )

    # --- Contrôles après passe (session 16) -----------------------------------------------

    async def donnees_controles(self, branche: str, numero: str) -> DonneesControles:
        """Diff de la PR, tests (artefacts JUnit), manifestes et rapport (`spec` § 3.5).

        La base est le **point de divergence** de la branche avec `main` : les tests ajoutés
        sur `main` depuis ne sont pas imputés à la passe.
        """
        tete = await self.tete(branche)
        if tete is None:
            return DonneesControles((), "branche absente", "branche absente")
        comparaison = await self._comparer(self.principale, branche)
        base = str(comparaison["merge_base_commit"]["sha"])
        pr = await self._pr(branche, etat="open")
        bruts = (
            await self._pages(f"/pulls/{int(pr['number'])}/files")
            if pr is not None
            else list(comparaison.get("files", []))
        )
        fichiers: list[FichierModifie] = []
        manifestes: list[Manifeste] = []
        for brut in bruts:
            chemin = str(brut["filename"])
            ancien = brut.get("previous_filename")
            statut = str(brut.get("status", "modified"))
            fichiers.append(
                FichierModifie(
                    chemin=chemin,
                    statut=statut,
                    ajouts=int(brut.get("additions", 0)),
                    suppressions=int(brut.get("deletions", 0)),
                    ancien_chemin=str(ancien) if ancien else None,
                    lignes_ajoutees=await self._lignes_ajoutees(brut, tete),
                )
            )
            if est_manifeste(chemin):
                manifestes.append(
                    Manifeste(
                        chemin,
                        await self._texte(str(ancien or chemin), base)
                        if statut != "added"
                        else None,
                        await self._texte(chemin, tete) if statut != "removed" else None,
                    )
                )
        rapports = sorted(
            f.chemin
            for f in fichiers
            if f.statut != "removed" and est_rapport_de(f.chemin, numero, recette=False)
        )
        textes = [(chemin, await self._texte(chemin, tete) or "") for chemin in rapports]
        return DonneesControles(
            fichiers=tuple(fichiers),
            tests_avant=await self._tests_de_base(base),
            tests_apres=await self._tests(tete),
            manifestes=tuple(manifestes),
            rapport=textes[0] if textes else None,
            autres_rapports=tuple(textes[1:]),
            modele_rapport=await self._texte(MODELE_RAPPORT, self.principale),
        )

    async def _texte(self, chemin: str, ref: str) -> str | None:
        """Contenu texte d'un fichier à une référence ; `None` s'il est absent ou binaire."""
        try:
            lu = await self._lire(chemin, ref)
        except UnicodeDecodeError:
            return None
        return lu[0] if lu else None

    async def _lignes_ajoutees(self, brut: Json, tete: str) -> tuple[tuple[int, str], ...]:
        """Lignes ajoutées d'après le patch ; fichier entier si GitHub n'a pas rendu de patch
        (diff trop gros). Un fichier supprimé ou binaire n'ajoute rien."""
        if brut.get("patch") is not None:
            return lignes_ajoutees(str(brut["patch"]))
        if brut.get("status") == "removed":
            return ()
        contenu = await self._texte(str(brut["filename"]), tete)
        return lignes_du_contenu(contenu) if contenu is not None else ()

    async def _tests_de_base(self, base: str) -> ComptageTests | str:
        """Tests du point de divergence.

        Un commit de suivi de l'Orchestrateur (journal, décision) peut n'avoir aucun
        artefact : CI annulée par le commit suivant, ou filtrée par chemin. Il ne change
        aucun test : on lit alors son parent. Tout autre commit sans artefact est un échec.
        """
        lu = await self._tests(base)
        sha = base
        for _ in range(COMMITS_MAIN_LUS):
            if isinstance(lu, ComptageTests):
                return lu
            commit = cast(Json, await self._requete("GET", f"/commits/{sha}"))
            fichiers = [str(f["filename"]) for f in commit.get("files", [])]
            parents = commit.get("parents", [])
            if not fichiers or not parents:
                return lu
            if not all(_FICHIERS_DE_SUIVI.match(f) for f in fichiers):
                return lu
            sha = str(parents[0]["sha"])
            parent = await self._tests(sha)
            lu = parent if isinstance(parent, ComptageTests) else lu
        return lu

    async def _tests(self, sha: str) -> ComptageTests | str:
        """Tests de l'artefact JUnit du dernier run de CI du commit, ou le motif de l'absence."""
        runs = await self._pages("/actions/runs", {"head_sha": sha})
        for run in sorted(runs, key=lambda r: int(r["id"]), reverse=True):
            artefacts = await self._pages(
                f"/actions/runs/{int(run['id'])}/artifacts", {"name": self.artefact_junit}
            )
            for artefact in artefacts:
                if artefact.get("name") != self.artefact_junit or artefact.get("expired"):
                    continue
                reponse = await self.gh.arequest(
                    "GET",
                    f"/repos/{self.proprietaire}/{self.nom}"
                    f"/actions/artifacts/{int(artefact['id'])}/zip",
                )
                try:
                    return compter_archive(reponse.content)
                except JUnitInvalide as erreur:
                    return str(erreur)
        return f"aucun artefact « {self.artefact_junit} » pour le commit {sha[:7]}"

    async def ouvrir_pr(self, branche: str, titre: str, corps: str) -> int:
        """PR ouverte de la branche, ou nouvelle PR en brouillon : `POST …/pulls` refuse une
        seconde PR pour la même branche, la relecture couvre une activité rejouée."""
        pr = await self._pr(branche, etat="open")
        if pr is not None:
            return int(pr["number"])
        demande = {
            "title": titre,
            "head": branche,
            "base": self.principale,
            "body": corps,
            "draft": True,
        }
        try:
            return int((await self._requete("POST", "/pulls", json=demande))["number"])
        except RequestFailed as erreur:
            pr = await self._pr(branche, etat="open")
            if pr is not None:
                return int(pr["number"])
            if _refus_definitif(erreur):
                statut = erreur.response.status_code
                raise PrRefusee(
                    f"GitHub refuse l'ouverture de la pull request de {branche} "
                    f"(réponse {statut}). "
                    + (
                        "Ce n'est pas un problème de droits : la demande elle-même est refusée. "
                        f"Vérifiez que la branche existe et apporte au moins un commit absent de "
                        f"« {self.principale} »."
                        if statut == 422
                        else "Vérifiez que l'App « Orchestrateur » a la permission "
                        "« Pull requests : Read and write »."
                    )
                ) from None
            raise

    async def passer_pr_prete(self, branche: str) -> None:
        """Sort la PR du brouillon (GraphQL : l'API REST n'offre pas cette opération)."""
        pr = await self._pr(branche, etat="open")
        if pr is None or not pr.get("draft"):
            return
        await self.gh.async_graphql(
            "mutation($id: ID!) { markPullRequestReadyForReview(input: {pullRequestId: $id})"
            " { pullRequest { isDraft } } }",
            {"id": pr["node_id"]},
        )

    async def fusionner(self, branche: str, sha: str | None, titre: str) -> str:
        """Squash de la PR avec la tête vérifiée (`sha`) ; idempotent (PR déjà fusionnée)."""
        pr = await self._pr(branche)
        if pr is None:
            raise FusionRefusee("pr_absente", branche)
        numero = int(pr["number"])
        detail = cast(Json, await self._requete("GET", f"/pulls/{numero}"))
        if detail.get("merged"):
            return str(detail["merge_commit_sha"])
        corps: Json = {"merge_method": "squash", "commit_title": titre}
        if sha is not None:
            corps["sha"] = sha
        try:
            resultat = await self._requete("PUT", f"/pulls/{numero}/merge", json=corps)
        except RequestFailed as erreur:
            code = erreur.response.status_code
            if code == 409:
                raise FusionRefusee("tete_modifiee", f"PR #{numero}") from None
            if code == 405:
                raise FusionRefusee("non_fusionnable", f"PR #{numero}") from None
            raise
        return str(resultat["sha"])

    async def ci_branche(self, branche: str, tete: str | None = None) -> LectureCI:
        tete = tete or await self.tete(branche)
        if tete is None:
            return LectureCI(EtatCI.ABSENTE, "branche absente")
        return await self._ci(tete)

    async def ci_main(self) -> LectureCI:
        """CI du dernier commit de `main` qui en a une.

        Un commit récent sans aucun contrôle attend sa CI : on ne juge pas `main` sur son
        parent (il peut être le commit rouge qu'une réparation vient de corriger).
        """
        return await self.ci_commit(self.principale)

    async def ci_commit(self, sha: str) -> LectureCI:
        commits = await self._requete(
            "GET", "/commits", params={"sha": sha, "per_page": COMMITS_MAIN_LUS}
        )
        lecture = LectureCI(EtatCI.ABSENTE, "aucun contrôle de CI sur `main`")
        for commit in cast(list[Json], commits):
            ci = await self._ci(str(commit["sha"]))
            if ci.etat is not EtatCI.ABSENTE:
                return ci
            date = commit.get("commit", {}).get("committer", {}).get("date")
            if date is not None:
                age = datetime.now(UTC) - datetime.fromisoformat(str(date).replace("Z", "+00:00"))
                if age < DELAI_DEMARRAGE_CI:
                    return LectureCI(EtatCI.EN_COURS, "CI pas encore démarrée")
        return lecture

    # --- Tags (session 29) ----------------------------------------------------------------

    async def tags(self) -> dict[str, str]:
        # Cette liste donne le commit, tag annoté compris (`GET /repos/{owner}/{repo}/tags`).
        return {str(t["name"]): str(t["commit"]["sha"]) for t in await self._pages("/tags")}

    async def _commit_du_tag(self, nom: str) -> str | None:
        try:
            objet = (await self._requete("GET", f"/git/ref/tags/{nom}"))["object"]
        except RequestFailed as erreur:
            if self._absent(erreur):
                return None
            raise
        while objet["type"] == "tag":  # tag annoté : l'objet tag désigne le commit
            objet = (await self._requete("GET", f"/git/tags/{objet['sha']}"))["object"]
        return str(objet["sha"])

    async def creer_tag(self, nom: str, sha: str) -> str:
        """`POST /git/refs` crée ou refuse, il ne déplace rien ; aucune autre écriture ici."""
        existant = await self._commit_du_tag(nom)
        if existant is not None:
            return existant
        try:
            await self._requete("POST", "/git/refs", json={"ref": f"refs/tags/{nom}", "sha": sha})
        except RequestFailed as erreur:
            existant = await self._commit_du_tag(nom)  # posé entre-temps (activité rejouée)
            if existant is not None:
                return existant
            if _refus_definitif(erreur):
                statut = erreur.response.status_code
                raise TagRefuse(
                    f"GitHub refuse la création du tag {nom} (réponse {statut}). Vérifiez que "
                    "l'App « Orchestrateur » a la permission « Contents : Read and write » et "
                    "qu'aucune règle du dépôt n'interdit ce tag."
                ) from None
            raise
        return sha

    async def lister_dossier_main(self, dossier: str) -> tuple[str, ...]:
        try:
            entrees = await self._requete(
                "GET", f"/contents/{dossier.rstrip('/')}", params={"ref": self.principale}
            )
        except RequestFailed as erreur:
            if self._absent(erreur):
                return ()
            raise
        return tuple(
            sorted(str(e["path"]) for e in cast(list[Json], entrees) if e.get("type") == "file")
        )

    async def publier_non_verifies(
        self, branche: str, passe_id: uuid.UUID, elements: tuple[str, ...]
    ) -> tuple[str, ...]:
        """Commentaire marqué de l'Orchestrateur, créé ou remis à jour, puis relu (RG-10).

        Les éléments que l'agent a déjà listés à l'identique sous « Non vérifié » dans la PR
        n'y sont pas répétés (D-P5-3) ; s'ils y sont tous, aucun commentaire. Rend ce qui se
        lit vraiment dans la PR, corps et commentaire.

        Sans PR, ou si GitHub refuse définitivement l'écriture, rien n'est publié : seuls les
        éléments du corps sont rendus et la règle reste en échec pour les autres. Une erreur
        passagère remonte (Temporal relance l'activité).
        """
        pr = await self._pr(branche, etat="open")
        if pr is None:
            return ()
        numero, marque = int(pr["number"]), marque_non_verifies(passe_id)
        du_corps = deja_listes(non_verifies_du_corps(pr.get("body")))
        listes = tuple(e for e in elements if e in du_corps)
        existant = await self._commentaire_marque(numero, marque)
        # Ce qu'un commentaire publié (activité relancée) listait déjà y reste.
        deja = lire_commentaire(str(existant.get("body") or "")) if existant is not None else ()
        a_publier = tuple(e for e in elements if e not in du_corps or e in deja)
        if not a_publier:
            return listes
        corps = rendre_commentaire(passe_id, a_publier)
        try:
            if existant is None:
                await self.commenter(numero, corps)
            elif existant.get("body") != corps:
                await self._requete(
                    "PATCH", f"/issues/comments/{int(existant['id'])}", json={"body": corps}
                )
        except RequestFailed as erreur:
            if not _refus_definitif(erreur):
                raise
        relu = await self._commentaire_marque(numero, marque)
        publies = lire_commentaire(str(relu.get("body") or "")) if relu is not None else ()
        return tuple(dict.fromkeys((*listes, *publies)))

    async def _commentaire_marque(self, numero: int, marque: str) -> Json | None:
        """Commentaire de l'Orchestrateur qui commence par la marque ; `None` s'il n'existe pas."""
        for commentaire in await self._pages(f"/issues/{numero}/comments"):
            auteur = commentaire.get("user", {}).get("login")
            if auteur == self.login_orchestrateur and str(commentaire.get("body") or "").startswith(
                marque
            ):
                return commentaire
        return None

    async def lire_dossier_main(self, dossier: str) -> dict[str, str]:
        return await self.lire_dossier(self.principale, dossier)

    async def lire_dossier(self, ref: str, dossier: str) -> dict[str, str]:
        try:
            entrees = await self._requete(
                "GET", f"/contents/{dossier.rstrip('/')}", params={"ref": ref}
            )
        except RequestFailed as erreur:
            if self._absent(erreur):
                return {}
            raise
        fichiers: dict[str, str] = {}
        for entree in cast(list[Json], entrees):
            if entree.get("type") == "file":
                lu = await self._lire(str(entree["path"]), ref)
                if lu is not None:
                    fichiers[str(entree["path"])] = lu[0]
        return fichiers

    async def lire_fichiers(self, chemins: Sequence[str], ref: str | None = None) -> dict[str, str]:
        lus = {chemin: await self._lire(chemin, ref) for chemin in chemins}
        return {chemin: lu[0] for chemin, lu in lus.items() if lu is not None}

    async def _dernier_commit(self, chemin: str) -> str:
        commits = await self._requete(
            "GET", "/commits", params={"path": chemin, "sha": self.principale, "per_page": 1}
        )
        return str(commits[0]["sha"])

    async def _ecrire(self, chemin: str, contenu: str, message: str, blob: str | None) -> str:
        corps: Json = {
            "message": message,
            "content": base64.b64encode(contenu.encode()).decode(),
            "branch": self.principale,
        }
        if blob is not None:
            corps["sha"] = blob
        resultat = await self._requete("PUT", f"/contents/{chemin}", json=corps)
        return str(resultat["commit"]["sha"])

    async def ecrire_sur_main(self, chemin: str, contenu: str, message: str) -> str:
        actuel = await self._lire(chemin)
        if actuel is not None:
            if actuel[0] != contenu:
                raise FichierExistant(chemin)
            return await self._dernier_commit(chemin)
        return await self._ecrire(chemin, contenu, message, None)

    async def modifier_sur_main(
        self, chemin: str, transformer: Callable[[str | None], str], message: str
    ) -> str | None:
        """Lit, transforme et réécrit un fichier de `main` ; `None` s'il est inchangé.

        L'écriture transmet l'empreinte du blob lu : si le fichier a changé entre-temps,
        GitHub refuse (409) au lieu d'écraser. L'appelant sérialise les écritures d'un même
        projet par un verrou (`journal.VerrouProjet`) pour que ce refus n'arrive pas.
        """
        actuel = await self._lire(chemin)
        avant = actuel[0] if actuel else None
        apres = transformer(avant)
        if apres == avant:
            return None
        return await self._ecrire(chemin, apres, message, actuel[1] if actuel else None)

    # --- Labels, commentaires, issues ---------------------------------------------------

    async def creer_labels(self) -> None:
        """Crée les labels de l'Orchestrateur absents (idempotent)."""
        existants = {str(lbl["name"]) for lbl in await self._pages("/labels")}
        for nom, couleur in LABELS.items():
            if nom not in existants:
                await self._requete("POST", "/labels", json={"name": nom, "color": couleur})

    async def poser_label(self, numero: int, label: str) -> None:
        """Pose le label et retire les autres `session:*` (un seul état à la fois)."""
        actuels = await self._requete("GET", f"/issues/{numero}/labels")
        for lbl in cast(list[Json], actuels):
            nom = str(lbl["name"])
            if nom != label and nom.startswith("session:") and label.startswith("session:"):
                try:
                    await self._requete("DELETE", f"/issues/{numero}/labels/{nom}")
                except RequestFailed as erreur:
                    if not self._absent(erreur):
                        raise
        await self._requete("POST", f"/issues/{numero}/labels", json={"labels": [label]})

    async def commenter(self, numero: int, corps: str) -> None:
        await self._requete("POST", f"/issues/{numero}/comments", json={"body": corps})

    async def compte_rendu_pr(self, numero: int) -> CompteRenduAgent | None:
        """Dernier compte rendu valide déposé en commentaire de la PR par l'App Agents.

        Les commentaires d'autres auteurs sont des données non fiables : ignorés.
        """
        commentaires = await self._pages(f"/issues/{numero}/comments")
        for commentaire in reversed(commentaires):
            if commentaire.get("user", {}).get("login") != self.login_agents:
                continue
            try:
                return extraire(str(commentaire.get("body") or ""))
            except CompteRenduInvalide:
                continue
        return None

    async def ouvrir_issue_escalade(
        self, projet_id: uuid.UUID, escalade_id: uuid.UUID, titre: str, corps: str
    ) -> int:
        """Issue liée à une escalade ; le porteur y répond par `/choix X` (`spec` § 2.6).

        Idempotent (D2, recette n° 1 de S-25) : une issue déjà ouverte pour cette escalade
        (reconnue à sa marque) est rendue au lieu d'en créer une seconde, par exemple après
        une reprise de l'activité entre la création et l'écriture de son événement.
        """
        marque = marque_escalade(projet_id, escalade_id)
        for existante in await self._pages("/issues", {"labels": LABEL_ESCALADE, "state": "all"}):
            if marque in str(existante.get("body") or ""):
                return int(existante["number"])
        issue = await self._requete(
            "POST",
            "/issues",
            json={"title": titre, "body": f"{corps}\n\n{marque}", "labels": [LABEL_ESCALADE]},
        )
        return int(issue["number"])

    # --- Protection (rulesets) ------------------------------------------------------------

    async def creer_rulesets(self, app_orchestrateur_id: int, checks: list[str]) -> list[str]:
        """Crée les rulesets absents (idempotent par nom) ; renvoie les noms créés.

        Un ruleset du même nom n'est jamais modifié : le porteur a pu l'ajuster.
        """
        existants = await self._noms_rulesets()
        crees: list[str] = []
        for regle in rulesets(app_orchestrateur_id, checks):
            nom = str(regle["name"])
            if nom in existants:
                continue
            try:
                await self._requete("POST", "/rulesets", json=regle)
            except RequestFailed as erreur:
                # Créé entre-temps par un autre appel : le nom est unique sur le dépôt.
                if erreur.response.status_code != 422 or nom not in await self._noms_rulesets():
                    raise
                continue
            crees.append(nom)
        return crees

    async def _noms_rulesets(self) -> set[str]:
        lus = await self._pages("/rulesets", {"includes_parents": "false"})
        return {str(r["name"]) for r in lus}

    async def proteger(self) -> ProtectionDepot:
        if self.app_orchestrateur_id is None:
            raise RuntimeError("identifiant de l'App « Orchestrateur » inconnu")
        try:
            checks = await self._checks_observes()
            creees = await self.creer_rulesets(self.app_orchestrateur_id, list(checks))
            points = await self._ecarts_de_protection()
        except RequestFailed as erreur:
            if not _refus_definitif(erreur):
                raise  # panne ou limite de débit : Temporal relance
            return refus_de_protection(erreur.response.status_code, _message_github(erreur))
        except RequestError as erreur:
            # Jeton de l'App refusé : githubkit enveloppe le refus de sa propre demande.
            origine = erreur.exc
            statut = _refus_d_acces(origine) if isinstance(origine, RequestFailed) else None
            if statut is None:
                raise
            return protection_sans_acces(*cause_et_action(self.depot, statut, APP_ORCHESTRATEUR))
        return bilan_de_protection(points, tuple(creees), checks)

    async def _checks_observes(self) -> tuple[str, ...]:
        """Checks réussis de la dernière PR fusionnée qui en a : jamais un nom supposé."""
        prs = await self._requete(
            "GET",
            "/pulls",
            params={
                "state": "closed",
                "base": self.principale,
                "sort": "updated",
                "direction": "desc",
                "per_page": 20,
            },
        )
        fusionnees = [p for p in cast(list[Json], prs) if p.get("merged_at")]
        for pr in fusionnees[:PR_LUES_POUR_LES_CHECKS]:
            checks = await self._pages(f"/commits/{pr['head']['sha']}/check-runs")
            noms = {str(c["name"]) for c in checks if c.get("conclusion") == "success"}
            if noms:
                return tuple(sorted(noms))
        return ()

    async def _ecarts_de_protection(self) -> tuple[str, ...]:
        """Relit les règles **actives** de chaque sorte de branche et les compare à l'attendu."""
        details: dict[int, RulesetLu] = {}
        lues: dict[str, list[tuple[str, RulesetLu]]] = {}
        for branche in (self.principale, *BRANCHES_TEMOINS):
            regles = await self._pages(f"/rules/branches/{branche}")
            lues[branche] = []
            for regle in regles:
                id_ = int(regle["ruleset_id"])
                if id_ not in details:
                    details[id_] = await self._ruleset(id_, str(regle.get("ruleset_source", "")))
                lues[branche].append((str(regle["type"]), details[id_]))
        points = ecarts(lues, self.principale, self.app_orchestrateur_id, self.app_agents_id)
        if await self._protection_classique():
            points = (
                *points,
                f"une ancienne « branch protection rule » s'applique à « {self.principale} » : "
                "elle peut empêcher Cadence d'y écrire (Settings > Branches)",
            )
        return points

    async def _ruleset(self, id_: int, source: str) -> RulesetLu:
        """Nom et contournements d'un ruleset ; ceux d'une organisation peuvent être illisibles."""
        try:
            lu = cast(Json, await self._requete("GET", f"/rulesets/{id_}"))
        except RequestFailed as erreur:
            if not _refus_definitif(erreur):
                raise
            return RulesetLu(source or str(id_), None)
        acteurs = lu.get("bypass_actors")
        return RulesetLu(
            str(lu["name"]),
            frozenset(
                int(a["actor_id"])
                for a in acteurs
                if a.get("actor_type") == "Integration" and a.get("bypass_mode") != "pull_request"
            )
            if acteurs is not None
            else None,
        )

    async def _protection_classique(self) -> bool:
        try:
            lue = cast(Json, await self._requete("GET", f"/branches/{self.principale}/protection"))
        except RequestFailed as erreur:
            if not _refus_definitif(erreur):
                raise
            return False  # 404 : aucune
        return any(lue.get(c) is not None for c in CONTRAINTES_CLASSIQUES)

    # --- Réconciliation -----------------------------------------------------------------

    async def etats_pr_ouvertes(self) -> dict[str, str]:
        """Branche → empreinte de l'état (tête, brouillon, CI) de chaque PR ouverte `session/*`."""
        etats: dict[str, str] = {}
        for pr in await self._pages("/pulls", {"state": "open"}):
            branche = str(pr["head"]["ref"])
            if not branche.startswith("session/"):
                continue
            sha = str(pr["head"]["sha"])
            etats[branche] = f"{sha}:{pr.get('draft')}:{(await self._ci(sha)).verte}"
        return etats
