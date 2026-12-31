"""Faux serveur GitHub pour les tests (session 14).

Il répond, dans le processus, aux routes de l'API REST et GraphQL qu'utilise `DepotGitHub`,
au travers d'un transport httpx (`httpx.MockTransport`) branché dans githubkit : le client,
l'authentification d'App, les relances et la pagination sont ceux de production.

Ce qu'il reproduit de GitHub, d'après sa documentation :

- **Authentification** : JWT d'App vérifié (RS256, clé publique de l'App, `iss`, `exp`) pour
  `POST /app/installations/{id}/access_tokens` ; jetons d'installation à durée de vie
  réglable (une heure par défaut), refusés en 401 une fois expirés ; portée limitée aux
  dépôts demandés ;
- **Fusion** : `PUT .../pulls/{n}/merge` avec `sha` → 409 si la tête a changé, 405 si la PR
  n'est pas fusionnable, squash sur `main` sinon ;
- **Contenus** : `PUT .../contents/{chemin}` → 409 si l'empreinte transmise n'est pas celle
  du blob courant (ou s'il manque l'empreinte d'un fichier existant) ;
- **Rulesets** : chaque règle active dont la condition couvre la branche s'applique à toute
  création, écriture ou suppression de cette branche, sauf pour les acteurs de sa liste de
  contournement (App, rôle « admin » du dépôt), en mode `always` ou `pull_request` ;
  `GET /rules/branches/{branche}` rend les règles actives, `GET /rulesets/{id}` le détail.
- **Diff et artefacts** (session 16) : fichiers de PR avec `additions`, `deletions` et
  `patch` (diff unifié), runs de CI par commit, artefacts, et téléchargement d'archive par
  redirection (302) vers un autre hôte, comme le stockage des artefacts de GitHub.

Chaque requête « cède la main » (`asyncio.sleep(0)`) : deux écritures concurrentes
s'entrelacent comme sur le vrai service.
"""

import asyncio
import base64
import difflib
import hashlib
import itertools
import json
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from cadence.github.client import IdentiteApp

Json = dict[str, Any]


def generer_cle() -> tuple[str, str]:
    """(clé privée PEM, clé publique PEM) RSA 2048 bits, pour une App de test."""
    cle = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    privee = cle.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()
    publique = (
        cle.public_key()
        .public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
        .decode()
    )
    return privee, publique


def empreinte_blob(contenu: str) -> str:
    donnees = contenu.encode()
    return hashlib.sha1(  # noqa: S324 (empreinte de blob Git, pas de sécurité)
        b"blob %d\0" % len(donnees) + donnees
    ).hexdigest()


@dataclass
class AppFausse:
    identite: IdentiteApp
    cle_publique: str
    permissions: dict[str, str]


@dataclass
class FauxCommit:
    sha: str
    parent: str | None
    fichiers: dict[str, str | None]
    """Fichiers modifiés par le commit (contenu, `None` : supprimé)."""
    auteur: str
    message: str
    date: datetime = datetime(2026, 1, 1, tzinfo=UTC)
    """Date du commit ; ancienne par défaut (une CI absente ne va plus démarrer)."""


@dataclass
class FaussePR:
    numero: int
    branche: str
    titre: str
    corps: str
    auteur: str
    brouillon: bool = True
    etat: str = "open"
    fusionnee: bool = False
    sha_fusion: str | None = None
    fusionnable: bool | None = True


@dataclass
class FausseIssue:
    numero: int
    titre: str
    corps: str
    auteur: str
    labels: list[str] = field(default_factory=list)
    commentaires: list[Json] = field(default_factory=list)


HOTE_STOCKAGE = "stockage.exemple.test"
"""Hôte vers lequel l'API redirige le téléchargement d'un artefact (autre origine)."""


class Refus(Exception):
    def __init__(self, code: int, message: str, entetes: dict[str, str] | None = None) -> None:
        super().__init__(message)
        self.entetes = entetes or {}
        self.code = code
        self.message = message


_URL_DU_DEPOT = [
    "html_url",
    "url",
    "archive_url",
    "assignees_url",
    "blobs_url",
    "branches_url",
    "collaborators_url",
    "comments_url",
    "commits_url",
    "compare_url",
    "contents_url",
    "contributors_url",
    "deployments_url",
    "downloads_url",
    "events_url",
    "forks_url",
    "git_commits_url",
    "git_refs_url",
    "git_tags_url",
    "git_url",
    "issue_comment_url",
    "issue_events_url",
    "issues_url",
    "keys_url",
    "labels_url",
    "languages_url",
    "merges_url",
    "milestones_url",
    "notifications_url",
    "pulls_url",
    "releases_url",
    "ssh_url",
    "stargazers_url",
    "statuses_url",
    "subscribers_url",
    "subscription_url",
    "tags_url",
    "teams_url",
    "trees_url",
    "clone_url",
    "hooks_url",
    "svn_url",
]


def depot_json(depot: str) -> Json:
    """Objet « repository » complet : `githubkit` valide la réponse au schéma officiel."""
    return {
        **dict.fromkeys(_URL_DU_DEPOT, f"https://api.github.com/repos/{depot}"),
        **dict.fromkeys(
            ("license", "owner", "description", "mirror_url", "homepage", "language"), None
        ),
        **dict.fromkeys(("pushed_at", "created_at", "updated_at"), "2026-12-01T00:00:00Z"),
        **dict.fromkeys(("forks", "forks_count", "stargazers_count", "watchers_count"), 0),
        **dict.fromkeys(("size", "open_issues_count", "open_issues", "watchers"), 0),
        **dict.fromkeys(("fork", "has_pages", "disabled"), False),
        "id": 1,
        "node_id": "R_1",
        "name": depot.split("/")[1],
        "full_name": depot,
        "default_branch": "main",
    }


class FauxGitHub:
    """État d'un dépôt GitHub en mémoire et routes de l'API."""

    def __init__(self, depot: str = "exemple/projet-jouet") -> None:
        self.depot = depot
        self.apps: dict[int, AppFausse] = {}
        self.jetons: dict[str, tuple[int, datetime, list[str]]] = {}
        self.duree_jeton = timedelta(hours=1)
        self.installations_sans_le_depot: set[int] = set()
        """Installations d'où le dépôt est absent : la demande de jeton reçoit 422, comme
        l'App « Agents » installée sur un autre dépôt (pilote réel, D-P3-3)."""
        self.jetons_emis: list[str] = []
        self.commits: dict[str, FauxCommit] = {}
        self.refs: dict[str, str] = {}
        self.tags: dict[str, str] = {}
        """Tags (nom → commit) ; un tag annoté passe par `tags_annotes`."""
        self.tags_annotes: dict[str, str] = {}
        """Tag annoté : nom → empreinte de l'objet tag."""
        self.refus_tag: tuple[int, dict[str, str]] | None = None
        """Code et en-têtes du refus opposé à la création d'un tag."""
        self.prs: dict[int, FaussePR] = {}
        self.issues: dict[int, FausseIssue] = {}
        self.labels: dict[str, str] = {}
        self.rulesets: list[Json] = []
        self.refus_rulesets: tuple[int, str] | None = None
        """Code et message du refus opposé à la création d'un ruleset (droit, offre GitHub)."""
        self.panne: int | None = None
        """Code d'erreur rendu à toute requête (GitHub en panne)."""
        self.admins: set[str] = {"porteur"}
        """Comptes qui ont le rôle « admin » sur le dépôt."""
        self.protection_classique: Json | None = None
        """« Branch protection rule » de `main`, l'ancien mécanisme de GitHub."""
        self.checks: dict[str, list[Json]] = {}
        self.statuts: dict[str, list[Json]] = {}
        self.requetes: list[tuple[str, str, str]] = []
        """(méthode, chemin, compte) de chaque requête authentifiée."""
        self.ecritures_main: list[tuple[str, str]] = []
        """(compte, opération) de chaque écriture sur `main`."""
        self.runs: dict[str, list[Json]] = {}
        """Runs de CI par commit (`head_sha`)."""
        self.artefacts: dict[int, list[Json]] = {}
        self.archives: dict[int, bytes] = {}
        self.vide = False
        """Dépôt créé sans aucun commit."""
        self.sans_patch: set[str] = set()
        """Fichiers dont GitHub ne rend pas le patch (diff trop gros)."""
        self.telechargements: list[httpx.Request] = []
        """Requêtes reçues par l'hôte de stockage des artefacts."""
        self.refus_commentaires: tuple[int, dict[str, str]] | None = None
        self.refus_pr: tuple[int, dict[str, str]] | None = None
        """Code et en-têtes du refus opposé à toute écriture de commentaire."""
        self._numeros = itertools.count(1)
        self._seq = itertools.count(1)
        self.refs["main"] = self._commit(None, {"README.md": "# Projet\n"}, "porteur", "init")

    # --- Préparation par les tests -----------------------------------------------------

    def ajouter_app(self, app_id: int, installation_id: int, slug: str) -> IdentiteApp:
        privee, publique = generer_cle()
        identite = IdentiteApp(app_id, privee, installation_id, f"{slug}[bot]")
        self.apps[installation_id] = AppFausse(identite, publique, {})
        return identite

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self._traiter)

    def _commit(
        self, parent: str | None, fichiers: dict[str, str | None], auteur: str, message: str
    ) -> str:
        sha = hashlib.sha1(  # noqa: S324
            f"{parent}|{next(self._seq)}|{sorted(fichiers.items())}|{auteur}".encode()
        ).hexdigest()
        self.commits[sha] = FauxCommit(sha, parent, fichiers, auteur, message)
        return sha

    def pousser(self, branche: str, fichiers: dict[str, str | None], auteur: str = "agents") -> str:
        """Commit sur une branche (créée depuis `main` si besoin) ; renvoie son empreinte."""
        parent = self.refs.get(branche, self.refs["main"])
        self.refs[branche] = self._commit(parent, fichiers, auteur, f"commit {branche}")
        return self.refs[branche]

    def ouvrir_pr(self, branche: str, corps: str = "", auteur: str = "agents[bot]") -> int:
        numero = next(self._numeros)
        self.prs[numero] = FaussePR(numero, branche, f"PR {branche}", corps, auteur)
        return numero

    def poser_check(self, sha: str, nom: str, conclusion: str | None = "success") -> None:
        statut = "completed" if conclusion else "in_progress"
        self.checks.setdefault(sha, []).append(
            {"name": nom, "status": statut, "conclusion": conclusion}
        )

    def poser_run(
        self, sha: str, nom: str, statut: str = "in_progress", conclusion: str | None = None
    ) -> None:
        """Run GitHub Actions du commit (il existe avant ses check runs)."""
        self.runs.setdefault(sha, []).append(
            {
                "id": next(self._seq),
                "head_sha": sha,
                "name": nom,
                "status": statut,
                "conclusion": conclusion,
            }
        )

    def publier_artefact(
        self, sha: str, archive: bytes, nom: str = "junit", expire: bool = False
    ) -> int:
        """Un run de CI sur le commit, avec un artefact ; renvoie l'identifiant du run."""
        run_id = next(self._seq)
        self.runs.setdefault(sha, []).append({"id": run_id, "head_sha": sha})
        artefact_id = next(self._seq)
        self.artefacts[run_id] = [{"id": artefact_id, "name": nom, "expired": expire}]
        self.archives[artefact_id] = archive
        return run_id

    def commenter(self, numero: int, auteur: str, corps: str) -> None:
        cible = self.issues.get(numero)
        commentaire = {"id": next(self._seq), "user": {"login": auteur}, "body": corps}
        if cible is None:
            self.issues[numero] = cible = FausseIssue(numero, "", "", auteur)
        cible.commentaires.append(commentaire)

    # --- Lecture de l'état ---------------------------------------------------------------

    def arbre(self, sha: str) -> dict[str, str]:
        chaine: list[FauxCommit] = []
        courant: str | None = sha
        while courant is not None:
            commit = self.commits[courant]
            chaine.append(commit)
            courant = commit.parent
        arbre: dict[str, str] = {}
        for commit in reversed(chaine):
            for chemin, contenu in commit.fichiers.items():
                if contenu is None:
                    arbre.pop(chemin, None)
                else:
                    arbre[chemin] = contenu
        return arbre

    def ancetres(self, sha: str) -> list[str]:
        """Le commit et ses ancêtres, du plus récent au plus ancien."""
        liste: list[str] = []
        courant: str | None = sha
        while courant is not None:
            liste.append(courant)
            courant = self.commits[courant].parent
        return liste

    def fichier_main(self, chemin: str) -> str | None:
        return self.arbre(self.refs["main"]).get(chemin)

    # --- Routage --------------------------------------------------------------------------

    async def _traiter(self, requete: httpx.Request) -> httpx.Response:
        await asyncio.sleep(0)
        if self.panne is not None:
            return httpx.Response(self.panne, json={"message": "Service Unavailable"})
        if requete.url.host == HOTE_STOCKAGE:
            self.telechargements.append(requete)
            artefact = int(requete.url.path.rsplit("/", 1)[-1])
            return httpx.Response(200, content=self.archives[artefact])
        zip_ = re.fullmatch(rf"/repos/{self.depot}/actions/artifacts/(\d+)/zip", requete.url.path)
        if zip_:
            try:
                self._compte(requete)
            except Refus as refus:
                return httpx.Response(refus.code, json={"message": refus.message})
            url = f"https://{HOTE_STOCKAGE}/artefacts/{zip_.group(1)}"
            return httpx.Response(302, headers={"Location": url})
        try:
            corps = json.loads(requete.content) if requete.content else None
            statut, reponse = await self._router(requete, corps)
        except Refus as refus:
            return httpx.Response(
                refus.code, json={"message": refus.message}, headers=refus.entetes
            )
        if statut == 204:
            return httpx.Response(204)
        return httpx.Response(statut, json=reponse)

    def _compte_jwt(self, requete: httpx.Request, installation_id: int) -> AppFausse:
        entete = requete.headers.get("authorization", "")
        if not entete.startswith("Bearer "):
            raise Refus(401, "JWT requis")
        app = self.apps.get(installation_id)
        if app is None:
            raise Refus(404, "installation inconnue")
        try:
            charge = jwt.decode(entete[7:], app.cle_publique, algorithms=["RS256"])
        except jwt.PyJWTError as erreur:
            raise Refus(401, f"JWT invalide : {erreur}") from None
        if str(charge.get("iss")) != str(app.identite.app_id):
            raise Refus(401, "émetteur du JWT inattendu")
        return app

    def _compte(self, requete: httpx.Request) -> str:
        entete = requete.headers.get("authorization", "")
        jeton = entete.removeprefix("token ").removeprefix("Bearer ")
        if jeton not in self.jetons:
            raise Refus(401, "Bad credentials")
        installation, expire, depots = self.jetons[jeton]
        if datetime.now(UTC) >= expire:
            raise Refus(401, "Bad credentials (jeton expiré)")
        if depots and self.depot.split("/", 1)[1] not in depots:
            raise Refus(404, "dépôt hors de la portée du jeton")
        return self.apps[installation].identite.login

    # --- Rulesets ---------------------------------------------------------------------

    @staticmethod
    def _couvre(motif: str, branche: str) -> bool:
        if motif == "~ALL":
            return True
        if motif == "~DEFAULT_BRANCH":
            return branche == "main"
        expression = re.escape(motif).replace(r"\*\*", ".*").replace(r"\*", "[^/]*")
        return re.fullmatch(expression, f"refs/heads/{branche}") is not None

    def rulesets_actifs(self, branche: str) -> list[Json]:
        actifs = []
        for regle in self.rulesets:
            ref = regle["conditions"]["ref_name"]
            if (
                regle["enforcement"] == "active"
                and any(self._couvre(m, branche) for m in ref["include"])
                and not any(self._couvre(m, branche) for m in ref["exclude"])
            ):
                actifs.append(regle)
        return actifs

    def _contourne(self, compte: str, regle: Json, par_pr: bool) -> bool:
        app_ids = {a.identite.app_id for a in self.apps.values() if a.identite.login == compte}
        for acteur in regle.get("bypass_actors", []):
            concerne = (
                acteur["actor_type"] == "Integration" and acteur["actor_id"] in app_ids
            ) or (
                acteur["actor_type"] == "RepositoryRole"
                and acteur["actor_id"] == 5
                and compte in self.admins
            )
            if concerne and (acteur["bypass_mode"] == "always" or par_pr):
                return True
        return False

    def refus_de_regle(
        self, compte: str, branche: str, operation: str = "update", par_pr: bool = False
    ) -> str | None:
        """Règle qui refuse l'opération (`creation`, `update`, `deletion`, `non_fast_forward`)
        de ce compte sur la branche, d'après la documentation des rulesets ; `None` : permise.
        `par_pr` : fusion d'une pull request, et non poussée directe."""
        for regle in self.rulesets_actifs(branche):
            if self._contourne(compte, regle, par_pr):
                continue
            types = {r["type"] for r in regle["rules"]}
            if operation in types:
                return f"{regle['name']} : {operation}"
            if operation == "update" and "pull_request" in types and not par_pr:
                return f"{regle['name']} : pull_request"
        return None

    def _exiger(
        self, compte: str, branche: str, operation: str = "update", par_pr: bool = False
    ) -> None:
        refus = self.refus_de_regle(compte, branche, operation, par_pr)
        if refus is not None:
            raise Refus(403, f"Repository rule violations found ({refus})")

    async def _router(self, requete: httpx.Request, corps: Any) -> tuple[int, Any]:
        chemin = requete.url.path
        methode = requete.method
        jeton = re.fullmatch(r"/app/installations/(\d+)/access_tokens", chemin)
        if jeton and methode == "POST":
            return self._emettre_jeton(requete, int(jeton.group(1)), corps or {})
        if chemin == "/graphql":
            compte = self._compte(requete)
            return self._graphql(corps, compte)
        prefixe = f"/repos/{self.depot}"
        if not chemin.startswith(prefixe):
            raise Refus(404, "Not Found")
        compte = self._compte(requete)
        self.requetes.append((methode, chemin, compte))
        reste = chemin[len(prefixe) :]
        params = dict(requete.url.params)
        for motif, methode_route, gestionnaire in self._routes():
            trouve = re.fullmatch(motif, reste)
            if trouve and methode == methode_route:
                return await gestionnaire(compte, corps, params, *trouve.groups())
        raise Refus(404, f"route non simulée : {methode} {reste}")

    def _routes(self) -> list[tuple[str, str, Callable[..., Awaitable[tuple[int, Any]]]]]:
        return [
            (r"/git/ref/heads/(.+)", "GET", self._get_ref),
            (r"/git/refs", "POST", self._post_ref),
            (r"/git/ref/tags/(.+)", "GET", self._get_tag),
            (r"/git/tags/(.+)", "GET", self._get_objet_tag),
            (r"/tags", "GET", self._list_tags),
            (r"/compare/([^.]+)\.\.\.(.+)", "GET", self._compare),
            (r"/pulls", "GET", self._list_prs),
            (r"/pulls", "POST", self._create_pr),
            (r"/pulls/(\d+)", "GET", self._get_pr),
            (r"/pulls/(\d+)/files", "GET", self._pr_files),
            (r"/pulls/(\d+)/commits", "GET", self._pr_commits),
            (r"/pulls/(\d+)/merge", "PUT", self._merge),
            (r"/commits", "GET", self._list_commits),
            (r"/commits/([^/]+)", "GET", self._get_commit),
            (r"/commits/([^/]+)/check-runs", "GET", self._check_runs),
            (r"/commits/([^/]+)/status", "GET", self._status),
            (r"/contents/(.+)", "GET", self._get_contents),
            (r"/contents/(.+)", "PUT", self._put_contents),
            (r"/labels", "GET", self._get_labels),
            (r"/labels", "POST", self._post_label),
            (r"/issues", "GET", self._list_issues),
            (r"/issues", "POST", self._post_issue),
            (r"/issues/(\d+)/labels", "GET", self._issue_labels),
            (r"/issues/(\d+)/labels", "POST", self._add_labels),
            (r"/issues/(\d+)/labels/(.+)", "DELETE", self._remove_label),
            (r"/issues/(\d+)/comments", "GET", self._list_comments),
            (r"/issues/(\d+)/comments", "POST", self._post_comment),
            (r"/issues/comments/(\d+)", "PATCH", self._patch_comment),
            (r"/rulesets", "GET", self._get_rulesets),
            (r"/rulesets", "POST", self._post_ruleset),
            (r"/rulesets/(\d+)", "GET", self._get_ruleset),
            (r"/rules/branches/(.+)", "GET", self._regles_de_branche),
            (r"/branches/([^/]+)/protection", "GET", self._protection_classique),
            (r"/actions/runs", "GET", self._list_runs),
            (r"/actions/runs/(\d+)/artifacts", "GET", self._list_artefacts),
            (r"/actions/artifacts", "GET", self._tous_les_artefacts),
        ]

    # --- Authentification -------------------------------------------------------------

    def _emettre_jeton(
        self, requete: httpx.Request, installation_id: int, corps: Json
    ) -> tuple[int, Any]:
        self._compte_jwt(requete, installation_id)
        if installation_id in self.installations_sans_le_depot:
            raise Refus(
                422,
                "There is at least one repository that does not exist or is not accessible "
                "to the parent installation.",
            )
        jeton = f"ghs_faux{next(self._seq):06d}"
        expire = datetime.now(UTC) + self.duree_jeton
        self.jetons[jeton] = (installation_id, expire, list(corps.get("repositories", [])))
        self.jetons_emis.append(jeton)
        return 201, {
            "token": jeton,
            "expires_at": expire.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "permissions": {},
            "repositories": [depot_json(self.depot)],
        }

    # --- Représentations -------------------------------------------------------------------

    def _pr_json(self, pr: FaussePR) -> Json:
        return {
            "number": pr.numero,
            "node_id": f"PR_{pr.numero}",
            "state": pr.etat,
            "draft": pr.brouillon,
            "title": pr.titre,
            "body": pr.corps,
            "user": {"login": pr.auteur},
            "head": {"ref": pr.branche, "sha": self.refs.get(pr.branche)},
            "base": {"ref": "main"},
            "merged": pr.fusionnee,
            "merged_at": "2026-01-02T00:00:00Z" if pr.fusionnee else None,
            "merge_commit_sha": pr.sha_fusion,
            "mergeable": pr.fusionnable,
        }

    def _commits_branche(self, branche: str) -> list[str]:
        """Commits de la branche absents de `main`, du plus ancien au plus récent."""
        dans_main = set(self.ancetres(self.refs["main"]))
        propres = [s for s in self.ancetres(self.refs[branche]) if s not in dans_main]
        return list(reversed(propres))

    def _fichiers(
        self, shas: list[str], base: str | None = None, tete: str | None = None
    ) -> list[Json]:
        """Fichiers touchés par les commits ; avec `base` et `tete`, statut et diff unifié."""
        noms = sorted({f for s in shas for f in self.commits[s].fichiers})
        if base is None or tete is None:
            return [{"filename": n, "status": "modified"} for n in noms]
        avant, apres = self.arbre(base), self.arbre(tete)
        fichiers: list[Json] = []
        for nom in noms:
            a, b = avant.get(nom), apres.get(nom)
            statut = "added" if a is None else "removed" if b is None else "modified"
            diff = list(
                difflib.unified_diff(
                    (a or "").splitlines(), (b or "").splitlines(), lineterm="", n=0
                )
            )[2:]
            entree: Json = {
                "filename": nom,
                "status": statut,
                "additions": sum(ligne.startswith("+") for ligne in diff),
                "deletions": sum(ligne.startswith("-") for ligne in diff),
            }
            if nom not in self.sans_patch:
                entree["patch"] = "\n".join(diff)
            fichiers.append(entree)
        return fichiers

    def base_commune(self, branche: str) -> str:
        dans_main = set(self.ancetres(self.refs["main"]))
        return next(s for s in self.ancetres(self.refs[branche]) if s in dans_main)

    @staticmethod
    def _page(elements: list[Any], params: dict[str, str]) -> list[Any]:
        taille = int(params.get("per_page", 30))
        page = int(params.get("page", 1))
        return elements[(page - 1) * taille : page * taille]

    # --- Routes ----------------------------------------------------------------------------

    async def _get_ref(self, _c: str, _b: Any, _p: Any, branche: str) -> tuple[int, Any]:
        if branche not in self.refs:
            raise Refus(404, "Not Found")
        return 200, {"ref": f"refs/heads/{branche}", "object": {"sha": self.refs[branche]}}

    async def _post_ref(self, compte: str, corps: Json, _p: Any) -> tuple[int, Any]:
        if str(corps["ref"]).startswith("refs/tags/"):
            return self._creer_tag(str(corps["ref"]).removeprefix("refs/tags/"), str(corps["sha"]))
        branche = str(corps["ref"]).removeprefix("refs/heads/")
        if branche in self.refs:
            raise Refus(422, "Reference already exists")
        self._exiger(compte, branche, "creation")
        self.refs[branche] = str(corps["sha"])
        return 201, {"ref": corps["ref"], "object": {"sha": corps["sha"]}}

    def _creer_tag(self, nom: str, sha: str) -> tuple[int, Any]:
        if self.refus_tag is not None:
            code, entetes = self.refus_tag
            raise Refus(code, "Resource not accessible by integration", entetes)
        if nom in self.tags:
            raise Refus(422, "Reference already exists")
        if sha not in self.commits:
            raise Refus(422, "Object does not exist")
        self.tags[nom] = sha
        return 201, {"ref": f"refs/tags/{nom}", "object": {"type": "commit", "sha": sha}}

    async def _get_tag(self, _c: str, _b: Any, _p: Any, nom: str) -> tuple[int, Any]:
        if nom not in self.tags:
            raise Refus(404, "Not Found")
        annote = self.tags_annotes.get(nom)
        objet = (
            {"type": "tag", "sha": annote}
            if annote is not None
            else {"type": "commit", "sha": self.tags[nom]}
        )
        return 200, {"ref": f"refs/tags/{nom}", "object": objet}

    async def _get_objet_tag(self, _c: str, _b: Any, _p: Any, sha: str) -> tuple[int, Any]:
        nom = next((n for n, s in self.tags_annotes.items() if s == sha), None)
        if nom is None:
            raise Refus(404, "Not Found")
        return 200, {"tag": nom, "sha": sha, "object": {"type": "commit", "sha": self.tags[nom]}}

    async def _list_tags(self, _c: str, _b: Any, params: dict[str, str]) -> tuple[int, Any]:
        return 200, self._page(
            [{"name": n, "commit": {"sha": s}} for n, s in self.tags.items()], params
        )

    async def _compare(self, _c: str, _b: Any, _p: Any, base: str, tete: str) -> tuple[int, Any]:
        sha_base = self.refs.get(base, base)
        sha_tete = self.refs.get(tete, tete)
        if sha_base not in self.commits or sha_tete not in self.commits:
            raise Refus(404, "Not Found")
        ancetres_base = self.ancetres(sha_base)
        commun = next(s for s in self.ancetres(sha_tete) if s in ancetres_base)
        propres = self.ancetres(sha_tete)
        propres = propres[: propres.index(commun)]
        return 200, {
            "merge_base_commit": {"sha": commun},
            "files": self._fichiers(propres, commun, sha_tete),
            "commits": [{"sha": s} for s in reversed(propres)],
        }

    async def _list_prs(self, _c: str, _b: Any, params: dict[str, str]) -> tuple[int, Any]:
        prs = list(self.prs.values())
        if "head" in params:
            branche = params["head"].split(":", 1)[1]
            prs = [p for p in prs if p.branche == branche]
        if params.get("state", "open") != "all":
            prs = [p for p in prs if p.etat == params.get("state", "open")]
        return 200, self._page([self._pr_json(p) for p in prs], params)

    async def _create_pr(self, compte: str, b: Any, _p: Any) -> tuple[int, Any]:
        if self.refus_pr is not None:
            return self.refus_pr
        if b["head"] not in self.refs or any(
            p.branche == b["head"] and p.etat == "open" for p in self.prs.values()
        ):
            return 422, {"message": "Validation Failed"}
        numero = self.ouvrir_pr(b["head"], b["body"], compte)
        self.prs[numero].titre, self.prs[numero].brouillon = b["title"], b["draft"]
        return 201, self._pr_json(self.prs[numero])

    def _pr(self, numero: str) -> FaussePR:
        pr = self.prs.get(int(numero))
        if pr is None:
            raise Refus(404, "Not Found")
        return pr

    async def _get_pr(self, _c: str, _b: Any, _p: Any, numero: str) -> tuple[int, Any]:
        return 200, self._pr_json(self._pr(numero))

    async def _pr_files(self, _c: str, _b: Any, params: Any, numero: str) -> tuple[int, Any]:
        pr = self._pr(numero)
        fichiers = self._fichiers(
            self._commits_branche(pr.branche), self.base_commune(pr.branche), self.refs[pr.branche]
        )
        return 200, self._page(fichiers, params)

    async def _pr_commits(self, _c: str, _b: Any, params: Any, numero: str) -> tuple[int, Any]:
        pr = self._pr(numero)
        return 200, self._page([{"sha": s} for s in self._commits_branche(pr.branche)], params)

    async def _merge(self, compte: str, corps: Json, _p: Any, numero: str) -> tuple[int, Any]:
        pr = self._pr(numero)
        self._exiger(compte, "main", par_pr=True)
        if pr.fusionnee or pr.etat != "open":
            raise Refus(405, "Pull Request is not mergeable")
        if corps.get("sha") and corps["sha"] != self.refs[pr.branche]:
            raise Refus(409, "Head branch was modified. Review and try the merge again.")
        if pr.fusionnable is False:
            raise Refus(405, "Pull Request is not mergeable")
        fichiers: dict[str, str | None] = {}
        arbre = self.arbre(self.refs[pr.branche])
        for sha in self._commits_branche(pr.branche):
            for chemin in self.commits[sha].fichiers:
                fichiers[chemin] = arbre.get(chemin)
        await asyncio.sleep(0)
        sha_fusion = self._commit(
            self.refs["main"], fichiers, compte, str(corps.get("commit_title", ""))
        )
        self.refs["main"] = sha_fusion
        pr.fusionnee, pr.etat, pr.sha_fusion = True, "closed", sha_fusion
        self.ecritures_main.append((compte, f"fusion #{pr.numero}"))
        return 200, {
            "sha": sha_fusion,
            "merged": True,
            "message": "Pull Request successfully merged",
        }

    async def _list_commits(self, _c: str, _b: Any, params: dict[str, str]) -> tuple[int, Any]:
        shas = self.ancetres(self.refs.get(params.get("sha", "main"), params.get("sha", "main")))
        if "path" in params:
            shas = [s for s in shas if params["path"] in self.commits[s].fichiers]
        return 200, self._page([self._commit_json(s) for s in shas], params)

    async def _get_commit(self, _c: str, _b: Any, _p: Any, sha: str) -> tuple[int, Any]:
        if self.vide:
            raise Refus(409, "Git Repository is empty.")
        sha = self.refs.get(sha, sha)
        if sha not in self.commits:
            raise Refus(404, "Not Found")
        return 200, {**self._commit_json(sha), "files": self._fichiers([sha])}

    def _commit_json(self, sha: str) -> Json:
        commit = self.commits[sha]
        return {
            "sha": sha,
            "commit": {
                "committer": {"date": commit.date.isoformat().replace("+00:00", "Z")},
                "message": commit.message,
            },
            "parents": [{"sha": commit.parent}] if commit.parent else [],
        }

    async def _check_runs(self, _c: str, _b: Any, params: Any, ref: str) -> tuple[int, Any]:
        runs = self.checks.get(self.refs.get(ref, ref), [])
        page = self._page(runs, params)
        return 200, {"total_count": len(runs), "check_runs": page}

    async def _status(self, _c: str, _b: Any, _p: Any, ref: str) -> tuple[int, Any]:
        statuts = self.statuts.get(self.refs.get(ref, ref), [])
        etat = "success" if all(s["state"] == "success" for s in statuts) else "failure"
        return 200, {"state": etat if statuts else "pending", "total_count": len(statuts)}

    async def _list_runs(self, _c: str, _b: Any, params: dict[str, str]) -> tuple[int, Any]:
        runs = self.runs.get(params.get("head_sha", ""), [])
        return 200, {"total_count": len(runs), "workflow_runs": self._page(runs, params)}

    async def _list_artefacts(self, _c: str, _b: Any, params: Any, run: str) -> tuple[int, Any]:
        artefacts = [
            a
            for a in self.artefacts.get(int(run), [])
            if a["name"] == params.get("name", a["name"])
        ]
        return 200, {"total_count": len(artefacts), "artifacts": self._page(artefacts, params)}

    async def _tous_les_artefacts(self, _c: str, _b: Any, params: Any) -> tuple[int, Any]:
        tous = [a for lot in self.artefacts.values() for a in lot if a["name"] == params["name"]]
        return 200, {"total_count": len(tous), "artifacts": self._page(tous, params)}

    async def _get_contents(self, _c: str, _b: Any, params: Any, chemin: str) -> tuple[int, Any]:
        ref = params.get("ref", "main")
        arbre = self.arbre(self.refs.get(ref, ref))
        if chemin in arbre:
            contenu = arbre[chemin]
            return 200, {
                "type": "file",
                "path": chemin,
                "sha": empreinte_blob(contenu),
                "content": base64.b64encode(contenu.encode()).decode(),
                "encoding": "base64",
            }
        dans = [c for c in arbre if c.startswith(chemin.rstrip("/") + "/")]
        if not dans:
            raise Refus(404, "Not Found")
        directs = sorted(c for c in dans if "/" not in c[len(chemin.rstrip("/")) + 1 :])
        return 200, [{"type": "file", "path": c, "name": c.rsplit("/", 1)[-1]} for c in directs]

    async def _put_contents(
        self, compte: str, corps: Json, _p: Any, chemin: str
    ) -> tuple[int, Any]:
        branche = str(corps.get("branch", "main"))
        self._exiger(compte, branche)
        arbre = self.arbre(self.refs[branche])
        tete_lue = self.refs[branche]
        actuel = arbre.get(chemin)
        if actuel is not None and corps.get("sha") != empreinte_blob(actuel):
            raise Refus(409, f"{chemin} does not match {corps.get('sha')}")
        if actuel is None and corps.get("sha"):
            raise Refus(409, f"{chemin} does not exist")
        await asyncio.sleep(0)
        if self.refs[branche] != tete_lue:
            raise Refus(409, f"is at {self.refs[branche]} but expected {tete_lue}")
        contenu = base64.b64decode(corps["content"]).decode()
        sha = self._commit(tete_lue, {chemin: contenu}, compte, str(corps["message"]))
        self.refs[branche] = sha
        if branche == "main":
            self.ecritures_main.append((compte, f"contenu {chemin}"))
        return (200 if actuel is not None else 201), {
            "content": {"path": chemin, "sha": empreinte_blob(contenu)},
            "commit": {"sha": sha},
        }

    async def _get_labels(self, _c: str, _b: Any, params: Any) -> tuple[int, Any]:
        return 200, self._page([{"name": n, "color": c} for n, c in self.labels.items()], params)

    async def _post_label(self, _c: str, corps: Json, _p: Any) -> tuple[int, Any]:
        if corps["name"] in self.labels:
            raise Refus(422, "already_exists")
        self.labels[corps["name"]] = corps["color"]
        return 201, corps

    def _issue(self, numero: str) -> FausseIssue:
        n = int(numero)
        if n not in self.issues:
            if n not in self.prs:
                raise Refus(404, "Not Found")
            self.issues[n] = FausseIssue(
                n, self.prs[n].titre, self.prs[n].corps, self.prs[n].auteur
            )
        return self.issues[n]

    async def _list_issues(self, _c: str, _b: Any, params: Any) -> tuple[int, Any]:
        """Issues (toutes, `state=all`), filtrées par label ; numéro, corps et labels."""
        label = params.get("labels")
        issues = [
            {"number": i.numero, "body": i.corps, "labels": [{"name": n} for n in i.labels]}
            for i in self.issues.values()
            if label is None or label in i.labels
        ]
        return 200, self._page(issues, params)

    async def _post_issue(self, compte: str, corps: Json, _p: Any) -> tuple[int, Any]:
        numero = next(self._numeros)
        self.issues[numero] = FausseIssue(
            numero, corps["title"], corps.get("body", ""), compte, list(corps.get("labels", []))
        )
        return 201, {"number": numero}

    async def _issue_labels(self, _c: str, _b: Any, _p: Any, numero: str) -> tuple[int, Any]:
        return 200, [{"name": n} for n in self._issue(numero).labels]

    async def _add_labels(self, _c: str, corps: Json, _p: Any, numero: str) -> tuple[int, Any]:
        issue = self._issue(numero)
        for label in corps["labels"]:
            if label not in issue.labels:
                issue.labels.append(label)
        return 200, [{"name": n} for n in issue.labels]

    async def _remove_label(
        self, _c: str, _b: Any, _p: Any, numero: str, label: str
    ) -> tuple[int, Any]:
        issue = self._issue(numero)
        if label not in issue.labels:
            raise Refus(404, "Label does not exist")
        issue.labels.remove(label)
        return 200, [{"name": n} for n in issue.labels]

    async def _list_comments(self, _c: str, _b: Any, params: Any, numero: str) -> tuple[int, Any]:
        return 200, self._page(self._issue(numero).commentaires, params)

    async def _post_comment(
        self, compte: str, corps: Json, _p: Any, numero: str
    ) -> tuple[int, Any]:
        self._verifier_commentaires()
        issue = self._issue(numero)
        commentaire = {"id": next(self._seq), "user": {"login": compte}, "body": corps["body"]}
        issue.commentaires.append(commentaire)
        return 201, commentaire

    def _verifier_commentaires(self) -> None:
        if self.refus_commentaires is not None:
            raise Refus(self.refus_commentaires[0], "Refus", self.refus_commentaires[1])

    async def _patch_comment(self, compte: str, corps: Json, _p: Any, id_: str) -> tuple[int, Any]:
        self._verifier_commentaires()
        for issue in self.issues.values():
            for commentaire in issue.commentaires:
                if commentaire["id"] == int(id_):
                    commentaire["body"] = corps["body"]
                    return 200, commentaire
        raise Refus(404, "Not Found")

    async def _get_rulesets(self, _c: str, _b: Any, params: Any) -> tuple[int, Any]:
        resumes = [
            {k: r[k] for k in ("id", "name", "target", "enforcement")} for r in self.rulesets
        ]
        return 200, self._page(resumes, params)

    async def _post_ruleset(self, _c: str, corps: Json, _p: Any) -> tuple[int, Any]:
        if self.refus_rulesets is not None:
            raise Refus(*self.refus_rulesets)
        if any(r["name"] == corps["name"] for r in self.rulesets):
            raise Refus(422, "Validation Failed: Name must be unique")
        return 201, self.poser_ruleset(corps)

    def poser_ruleset(self, corps: Json) -> Json:
        """Ruleset posé sur le dépôt, par l'API ou à la main par le porteur."""
        regle = {"target": "branch", "enforcement": "active", "bypass_actors": [], **corps}
        self.rulesets.append({**regle, "id": next(self._seq)})
        return self.rulesets[-1]

    async def _get_ruleset(self, _c: str, _b: Any, _p: Any, id_: str) -> tuple[int, Any]:
        for regle in self.rulesets:
            if regle["id"] == int(id_):
                return 200, regle
        raise Refus(404, "Not Found")

    async def _regles_de_branche(
        self, _c: str, _b: Any, params: Any, branche: str
    ) -> tuple[int, Any]:
        """Règles actives de la branche, qu'elle existe ou non."""
        regles = [
            {
                **regle,
                "ruleset_source_type": "Repository",
                "ruleset_source": self.depot,
                "ruleset_id": ruleset["id"],
            }
            for ruleset in self.rulesets_actifs(branche)
            for regle in ruleset["rules"]
        ]
        return 200, self._page(regles, params)

    async def _protection_classique(
        self, _c: str, _b: Any, _p: Any, _branche: str
    ) -> tuple[int, Any]:
        if self.protection_classique is None:
            raise Refus(404, "Branch not protected")
        return 200, self.protection_classique

    def _graphql(self, corps: Json, _compte: str) -> tuple[int, Any]:
        requete = str(corps.get("query", ""))
        if "markPullRequestReadyForReview" in requete:
            numero = int(str(corps["variables"]["id"]).removeprefix("PR_"))
            self.prs[numero].brouillon = False
            return 200, {
                "data": {"markPullRequestReadyForReview": {"pullRequest": {"isDraft": False}}}
            }
        raise Refus(400, "requête GraphQL non simulée")
