"""Webhooks GitHub : vérification HMAC, lecture d'une livraison et traduction en intentions.

Ce module est **pur** (aucune entrée-sortie) : il vérifie la signature et dit ce qu'une
livraison veut dire pour Cadence. L'effet (signal Temporal, réponse à une escalade) est
produit par `pilotage.github`, dans un workflow dont l'identifiant est celui de la livraison
(`X-GitHub-Delivery`) : c'est ce qui la rend idempotente.

Signature : `X-Hub-Signature-256` = `sha256=` + HMAC-SHA256 hexadécimal du corps brut avec le
secret du webhook, comparé en temps constant (`hmac.compare_digest`), selon la documentation
GitHub « Validating webhook deliveries ».
"""

import hashlib
import hmac
import json
import re
import uuid
from dataclasses import dataclass, field
from typing import Any

from cadence.domaine.planification import version_de_branche
from cadence.github.commandes import MARQUEUR_ESCALADE, CommandeChoix, lire_commande_choix

EVENEMENTS_SUIVIS = frozenset(
    {
        "pull_request",
        "pull_request_review",
        "issue_comment",
        "check_suite",
        "check_run",
        "workflow_run",
        "push",
        "issues",
    }
)
"""Événements auxquels les Apps sont abonnées (`spec` § 3.6) ; les autres sont ignorés."""

PREFIXE_SIGNATURE = "sha256="
MOTIF_BRANCHE_SESSION = re.compile(r"^session/(?P<numero>[0-9]{2,3}[a-z]?)-[a-z0-9-]+$")
MOTIF_DELIVERY = re.compile(r"^[0-9A-Za-z-]{1,64}$")


class LivraisonRefusee(ValueError):
    """Livraison rejetée avant tout traitement (signature, en-têtes ou corps invalides).

    `code` est le code HTTP à rendre à GitHub.
    """

    def __init__(self, message: str, code: int = 400) -> None:
        super().__init__(message)
        self.code = code


def signer(secret: str, corps: bytes) -> str:
    """Signature attendue de `corps` (format de l'en-tête `X-Hub-Signature-256`)."""
    return PREFIXE_SIGNATURE + hmac.new(secret.encode(), corps, hashlib.sha256).hexdigest()


def verifier_signature(secret: str, corps: bytes, entete: str | None) -> bool:
    """Vrai si `entete` est la signature HMAC-SHA256 de `corps` (comparaison à temps constant)."""
    if not secret or not entete or not entete.startswith(PREFIXE_SIGNATURE):
        return False
    return hmac.compare_digest(signer(secret, corps), entete)


@dataclass(frozen=True)
class Livraison:
    """Une livraison de webhook vérifiée."""

    identifiant: str
    evenement: str
    action: str | None
    depot: str | None
    charge: dict[str, Any] = field(repr=False)


def lire_livraison(secret: str, entetes: dict[str, str], corps: bytes) -> Livraison:
    """Vérifie et lit une livraison ; lève `LivraisonRefusee` sinon.

    `entetes` : en-têtes HTTP (noms insensibles à la casse).
    """
    bas = {k.lower(): v for k, v in entetes.items()}
    if not verifier_signature(secret, corps, bas.get("x-hub-signature-256")):
        raise LivraisonRefusee("signature invalide", code=401)
    identifiant = bas.get("x-github-delivery", "")
    if not MOTIF_DELIVERY.match(identifiant):
        raise LivraisonRefusee("en-tête X-GitHub-Delivery absent ou invalide")
    evenement = bas.get("x-github-event", "")
    if not evenement:
        raise LivraisonRefusee("en-tête X-GitHub-Event absent")
    try:
        charge = json.loads(corps)
    except ValueError:
        raise LivraisonRefusee("corps JSON invalide") from None
    if not isinstance(charge, dict):
        raise LivraisonRefusee("corps JSON invalide")
    depot = (
        charge.get("repository", {}).get("full_name")
        if isinstance(charge.get("repository"), dict)
        else None
    )
    action = charge.get("action")
    return Livraison(
        identifiant,
        evenement,
        action if isinstance(action, str) else None,
        depot if isinstance(depot, str) else None,
        charge,
    )


# --- Intentions ----------------------------------------------------------------------------


@dataclass(frozen=True)
class EtatDepotChange:
    """Une PR, un commit ou la CI d'une branche de session a changé : revérifier."""

    depot: str
    session_numero: str
    branche: str


@dataclass(frozen=True)
class ReponseParIssue:
    """Commande `/choix` déposée sur une issue d'escalade."""

    depot: str
    projet_id: uuid.UUID
    escalade_id: uuid.UUID
    issue_numero: int
    auteur: str
    commande: CommandeChoix


@dataclass(frozen=True)
class ApprobationParRevue:
    """Revue « Approve » déposée sur la PR `[PLAN]` (branche `plan/vN`) : session 22."""

    depot: str
    branche: str
    pr_numero: int
    auteur: str


@dataclass(frozen=True)
class PousseeBrancheParDefaut:
    """Poussée sur la branche par défaut (session 23) : la spécification a peut-être changé.

    `chemins` : fichiers ajoutés, modifiés ou supprimés par les commits de la poussée ;
    `chemins_connus` est faux si la charge ne les donne pas (le traitement compare alors le
    dossier de la spécification avant et après la poussée)."""

    depot: str
    branche: str
    avant: str
    apres: str
    chemins: tuple[str, ...] = ()
    chemins_connus: bool = True


@dataclass(frozen=True)
class Ignoree:
    motif: str


Intention = (
    EtatDepotChange | ReponseParIssue | ApprobationParRevue | PousseeBrancheParDefaut | Ignoree
)

BRANCHE_PAR_DEFAUT = "main"
"""Branche par défaut si la charge ne donne pas `repository.default_branch`."""


MESSAGE_RETRAIT = "[RETOURS] Retrait :"
"""Début du message du commit qui retire de la spécification des retours abandonnés."""


def numero_de_branche(branche: str | None) -> str | None:
    if not branche:
        return None
    correspondance = MOTIF_BRANCHE_SESSION.match(branche)
    return correspondance.group("numero") if correspondance else None


def _branches(livraison: Livraison) -> list[str]:
    """Branches concernées par une livraison de PR, de commit ou de CI."""
    c = livraison.charge
    match livraison.evenement:
        case "pull_request" | "pull_request_review":
            return [str(c.get("pull_request", {}).get("head", {}).get("ref", ""))]
        case "push":
            ref = str(c.get("ref", ""))
            return [ref.removeprefix("refs/heads/")] if ref.startswith("refs/heads/") else []
        case "check_suite" | "check_run":
            objet = c.get(livraison.evenement, {})
            if livraison.evenement == "check_run":
                objet = objet.get("check_suite", {})
            branches = [str(objet.get("head_branch") or "")]
            branches += [
                str(p.get("head", {}).get("ref", "")) for p in objet.get("pull_requests", [])
            ]
            return branches
        case "workflow_run":
            return [str(c.get("workflow_run", {}).get("head_branch") or "")]
    return []


def traduire(livraison: Livraison, login_orchestrateur: str) -> Intention:
    """Ce que la livraison veut dire pour Cadence (pur, déterministe).

    - PR, revue, poussée et CI d'une branche `session/*` : `EtatDepotChange` (la session
      revérifie ses faits ; le webhook ne transporte aucune décision) ;
    - revue « Approve » d'une PR `[PLAN]` (branche `plan/vN`) : `ApprobationParRevue` ;
    - poussée sur la branche par défaut : `PousseeBrancheParDefaut` (le traitement regarde si
      la spécification a changé, session 23) ;
    - commentaire `/choix X` sur une issue d'escalade **ouverte par l'App Orchestrateur** :
      `ReponseParIssue` (la liste blanche des auteurs est appliquée au traitement) ;
    - tout le reste : `Ignoree`, avec le motif.
    """
    if livraison.depot is None:
        return Ignoree("livraison sans dépôt")
    if livraison.evenement not in EVENEMENTS_SUIVIS:
        return Ignoree(f"événement non suivi : {livraison.evenement}")
    if livraison.evenement == "issue_comment":
        return _commentaire(livraison, login_orchestrateur)
    if livraison.evenement == "issues":
        return Ignoree("issue : sans effet (les réponses arrivent par commentaire)")
    if livraison.evenement == "pull_request_review":
        revue = _revue_de_plan(livraison)
        if revue is not None:
            return revue
    if livraison.evenement == "push":
        poussee = _poussee_branche_par_defaut(livraison)
        if poussee is not None:
            return poussee
    for branche in _branches(livraison):
        numero = numero_de_branche(branche)
        if numero is not None:
            return EtatDepotChange(livraison.depot, numero, branche)
    return Ignoree("aucune branche de session concernée")


def _revue_de_plan(livraison: Livraison) -> Intention | None:
    """Revue d'une PR `[PLAN]` (branche `plan/vN`) ; `None` pour une autre branche.

    Seule une revue soumise à l'état « approved » vaut approbation ; la liste blanche des
    auteurs est appliquée au traitement, comme pour `/choix`.
    """
    c = livraison.charge
    pr = c.get("pull_request", {})
    branche = str(pr.get("head", {}).get("ref", ""))
    if version_de_branche(branche) is None:
        return None
    revue = c.get("review", {})
    if livraison.action != "submitted" or str(revue.get("state", "")).lower() != "approved":
        return Ignoree("revue de plan sans approbation")
    assert livraison.depot is not None  # noqa: S101 (vérifié par `traduire`)
    return ApprobationParRevue(
        depot=livraison.depot,
        branche=branche,
        pr_numero=int(pr.get("number", 0)),
        auteur=str(revue.get("user", {}).get("login", "")),
    )


def _poussee_branche_par_defaut(livraison: Livraison) -> Intention | None:
    """Poussée sur la branche par défaut (session 23) ; `None` pour une autre branche.

    Champs lus (documentation GitHub, événement `push`) : `ref`, `before`, `after`,
    `deleted`, `commits`. Les listes `added`, `modified`, `removed` de chaque commit et
    `repository.default_branch` ne figurent pas dans la description de l'événement `push` :
    lues si présentes, sinon les chemins sont déclarés inconnus et la branche par défaut est
    `main` (non vérifié contre GitHub réel, H01).
    """
    c = livraison.charge
    depot = c.get("repository", {}) if isinstance(c.get("repository"), dict) else {}
    defaut = str(depot.get("default_branch") or BRANCHE_PAR_DEFAUT)
    if str(c.get("ref", "")) != f"refs/heads/{defaut}":
        return None
    if c.get("deleted") is True:
        return Ignoree("suppression de la branche par défaut")
    chemins: set[str] = set()
    connus = True
    commits = c.get("commits")
    if isinstance(commits, list) and commits:
        commits = [
            commit
            for commit in commits
            if not str(commit.get("message") or "").startswith(MESSAGE_RETRAIT)
        ]
        if not commits:
            return Ignoree("retours retirés par Cadence : rien à planifier")
    if not isinstance(commits, list) or not commits:
        connus = False
    else:
        for commit in commits:
            listes = [commit.get(cle) for cle in ("added", "modified", "removed")]
            if not all(isinstance(liste, list) for liste in listes):
                connus = False
                break
            chemins.update(str(chemin) for liste in listes for chemin in liste)
    avant, apres = str(c.get("before") or ""), str(c.get("after") or "")
    if not connus and not (avant and apres):
        return Ignoree("poussée sans liste de fichiers ni commits lisibles")
    assert livraison.depot is not None  # noqa: S101 (vérifié par `traduire`)
    return PousseeBrancheParDefaut(
        depot=livraison.depot,
        branche=defaut,
        avant=avant,
        apres=apres,
        chemins=tuple(sorted(chemins)) if connus else (),
        chemins_connus=connus,
    )


def _commentaire(livraison: Livraison, login_orchestrateur: str) -> Intention:
    c = livraison.charge
    if livraison.action != "created":
        return Ignoree(f"commentaire {livraison.action} : seuls les nouveaux comptent")
    issue = c.get("issue", {})
    if issue.get("pull_request") is not None:
        return Ignoree("commentaire de PR : données, pas commande")
    if issue.get("user", {}).get("login") != login_orchestrateur:
        return Ignoree("issue non ouverte par l'Orchestrateur")
    marque = MARQUEUR_ESCALADE.search(str(issue.get("body") or ""))
    if marque is None:
        return Ignoree("issue sans marqueur d'escalade")
    commande = lire_commande_choix(str(c.get("comment", {}).get("body") or ""))
    if commande is None:
        return Ignoree("commentaire sans commande /choix")
    assert livraison.depot is not None  # noqa: S101 (vérifié par `traduire`)
    return ReponseParIssue(
        depot=livraison.depot,
        projet_id=uuid.UUID(marque.group("projet")),
        escalade_id=uuid.UUID(marque.group("escalade")),
        issue_numero=int(issue.get("number", 0)),
        auteur=str(c.get("comment", {}).get("user", {}).get("login", "")),
        commande=commande,
    )
