"""Webhooks : signature HMAC, lecture des livraisons, traduction et commande `/choix`."""

import hashlib
import hmac
import json
import uuid
from typing import Any

import pytest

from cadence.github.commandes import (
    CommandeChoix,
    auteur_autorise,
    lire_commande_choix,
    marque_escalade,
)
from cadence.github.webhooks import (
    MESSAGE_RETRAIT,
    ApprobationParRevue,
    EtatDepotChange,
    Ignoree,
    Livraison,
    LivraisonRefusee,
    PousseeBrancheParDefaut,
    ReponseParIssue,
    lire_livraison,
    numero_de_branche,
    signer,
    traduire,
    verifier_signature,
)

SECRET = "secret-de-test"  # noqa: S105 (valeur factice)
ORCH = "cadence-orchestrateur[bot]"
DEPOT = {"full_name": "exemple/jouet"}


def entetes(corps: bytes, evenement: str = "push", delivery: str = "d-1") -> dict[str, str]:
    return {
        "X-Hub-Signature-256": signer(SECRET, corps),
        "X-GitHub-Event": evenement,
        "X-GitHub-Delivery": delivery,
    }


def test_signature_conforme_a_la_documentation() -> None:
    corps = b'{"zen": "Keep it logically awesome."}'
    attendu = "sha256=" + hmac.new(SECRET.encode(), corps, hashlib.sha256).hexdigest()
    assert signer(SECRET, corps) == attendu
    assert verifier_signature(SECRET, corps, attendu)


@pytest.mark.parametrize(
    "entete",
    [None, "", "sha1=abc", "sha256=" + "0" * 64, "sha256="],
)
def test_signature_invalide_rejetee(entete: str | None) -> None:
    assert not verifier_signature(SECRET, b"{}", entete)


def test_signature_d_un_corps_modifie_rejetee() -> None:
    signature = signer(SECRET, b'{"a": 1}')
    assert not verifier_signature(SECRET, b'{"a": 2}', signature)
    assert not verifier_signature("autre", b'{"a": 1}', signature)
    assert not verifier_signature("", b'{"a": 1}', signer("", b'{"a": 1}'))


def test_lire_livraison() -> None:
    corps = json.dumps({"ref": "refs/heads/main", "repository": DEPOT}).encode()
    livraison = lire_livraison(SECRET, {k.lower(): v for k, v in entetes(corps).items()}, corps)
    assert livraison == Livraison("d-1", "push", None, "exemple/jouet", json.loads(corps))


def test_livraison_refusee() -> None:
    corps = b"{}"
    with pytest.raises(LivraisonRefusee) as refus:
        lire_livraison(SECRET, {**entetes(corps), "X-Hub-Signature-256": "sha256=00"}, corps)
    assert refus.value.code == 401
    for entete, valeur in (
        ("X-GitHub-Delivery", ""),
        ("X-GitHub-Delivery", "a/b"),
        ("X-GitHub-Event", ""),
    ):
        with pytest.raises(LivraisonRefusee) as refus:
            lire_livraison(SECRET, {**entetes(corps), entete: valeur}, corps)
        assert refus.value.code == 400
    for mauvais in (b"pas du json", b"[1, 2]"):
        with pytest.raises(LivraisonRefusee):
            lire_livraison(SECRET, entetes(mauvais), mauvais)


def livraison(evenement: str, charge: dict[str, Any], action: str | None = None) -> Livraison:
    return Livraison("d", evenement, action, "exemple/jouet", {**charge, "repository": DEPOT})


@pytest.mark.parametrize(
    ("evenement", "charge"),
    [
        ("push", {"ref": "refs/heads/session/03-module"}),
        ("pull_request", {"pull_request": {"head": {"ref": "session/03-module"}}}),
        ("pull_request_review", {"pull_request": {"head": {"ref": "session/03-module"}}}),
        ("check_suite", {"check_suite": {"head_branch": "session/03-module"}}),
        (
            "check_run",
            {
                "check_run": {
                    "check_suite": {
                        "head_branch": None,
                        "pull_requests": [{"head": {"ref": "session/03-module"}}],
                    }
                }
            },
        ),
        ("workflow_run", {"workflow_run": {"head_branch": "session/03-module"}}),
    ],
)
def test_changements_de_depot_vers_la_session(evenement: str, charge: dict[str, Any]) -> None:
    assert traduire(livraison(evenement, charge), ORCH) == EtatDepotChange(
        "exemple/jouet", "03", "session/03-module"
    )


@pytest.mark.parametrize(
    ("liv", "motif"),
    [
        (Livraison("d", "push", None, None, {}), "sans dépôt"),
        (livraison("star", {}), "non suivi"),
        (livraison("push", {"ref": "refs/heads/dev"}), "aucune branche"),
        (livraison("push", {"ref": "refs/tags/v1"}), "aucune branche"),
        (livraison("issues", {}, "opened"), "issue"),
        (livraison("workflow_run", {"workflow_run": {"head_branch": "session/x"}}), "aucune"),
    ],
)
def test_livraisons_ignorees(liv: Livraison, motif: str) -> None:
    resultat = traduire(liv, ORCH)
    assert isinstance(resultat, Ignoree) and motif in resultat.motif


def test_numero_de_branche() -> None:
    assert numero_de_branche("session/14-integration-github") == "14"
    assert numero_de_branche("session/07b-escalades-v2") == "07b"
    for autre in (None, "", "main", "session/", "session/1-x", "feature/03-x", "session/03-X"):
        assert numero_de_branche(autre) is None


PROJET, ESCALADE = uuid.uuid4(), uuid.uuid4()


def commentaire(
    corps: str,
    *,
    auteur_issue: str = ORCH,
    marque: bool = True,
    action: str = "created",
    pr: bool = False,
) -> Livraison:
    issue: dict[str, Any] = {
        "number": 7,
        "user": {"login": auteur_issue},
        "body": "Question\n" + (marque_escalade(PROJET, ESCALADE) if marque else ""),
    }
    if pr:
        issue["pull_request"] = {"url": "x"}
    return livraison(
        "issue_comment",
        {"issue": issue, "comment": {"body": corps, "user": {"login": "porteur"}}},
        action,
    )


def test_commande_choix_sur_issue_d_escalade() -> None:
    assert traduire(commentaire("/choix b Allons-y"), ORCH) == ReponseParIssue(
        "exemple/jouet", PROJET, ESCALADE, 7, "porteur", CommandeChoix("B", "Allons-y")
    )


@pytest.mark.parametrize(
    ("liv", "motif"),
    [
        (commentaire("/choix A", action="edited"), "edited"),
        (commentaire("/choix A", pr=True), "PR"),
        (commentaire("/choix A", auteur_issue="intrus"), "non ouverte par l'Orchestrateur"),
        (commentaire("/choix A", marque=False), "marqueur"),
        (commentaire("Je réfléchis"), "sans commande"),
    ],
)
def test_commentaires_sans_effet(liv: Livraison, motif: str) -> None:
    resultat = traduire(liv, ORCH)
    assert isinstance(resultat, Ignoree) and motif in resultat.motif


@pytest.mark.parametrize(
    ("texte", "attendu"),
    [
        ("/choix A", CommandeChoix("A", None)),
        ("/choix   d   ", CommandeChoix("D", None)),
        ("Merci.\n/choix C parce que\nc'est mieux", CommandeChoix("C", "parce que\nc'est mieux")),
        ("/choix E", None),
        ("/choix", None),
        ("texte /choix A", None),
        ("/choixA", None),
        ("/choix AB", None),
    ],
)
def test_lire_commande_choix(texte: str, attendu: CommandeChoix | None) -> None:
    assert lire_commande_choix(texte) == attendu


def test_liste_blanche() -> None:
    assert auteur_autorise("Porteur", ["porteur", "autre"])
    assert auteur_autorise("porteur", [" Porteur "])
    assert not auteur_autorise("intrus", ["porteur"])
    assert not auteur_autorise("", ["", "porteur"])
    assert not auteur_autorise("porteur", [])


def test_revue_de_plan() -> None:
    def revue(etat: str, action: str = "submitted", branche: str = "plan/v2") -> Livraison:
        charge = {
            "review": {"state": etat, "user": {"login": "porteur"}},
            "pull_request": {"number": 12, "head": {"ref": branche}},
        }
        return livraison("pull_request_review", charge, action)

    assert traduire(revue("APPROVED"), "orch") == ApprobationParRevue(
        "exemple/jouet", "plan/v2", 12, "porteur"
    )
    assert traduire(revue("changes_requested"), "orch") == Ignoree("revue de plan sans approbation")
    assert traduire(revue("approved", "dismissed"), "orch") == Ignoree(
        "revue de plan sans approbation"
    )
    # Une autre branche n'est pas une PR de plan : règle des sessions (ici ignorée).
    assert isinstance(traduire(revue("approved", branche="plan/x"), "orch"), Ignoree)


def test_poussee_sur_la_branche_par_defaut() -> None:
    """Session 23 : une poussée sur la branche par défaut porte ses chemins modifiés."""
    charge = {
        "ref": "refs/heads/main",
        "before": "a" * 40,
        "after": "b" * 40,
        "commits": [
            {"added": ["spec/b.md"], "modified": ["README.md"], "removed": []},
            {"added": [], "modified": ["spec/a.md"], "removed": ["spec/c.md"]},
        ],
    }
    assert traduire(livraison("push", charge), ORCH) == PousseeBrancheParDefaut(
        "exemple/jouet",
        "main",
        "a" * 40,
        "b" * 40,
        ("README.md", "spec/a.md", "spec/b.md", "spec/c.md"),
    )
    # Branche par défaut lue dans la charge si elle y est.
    autre = {**charge, "ref": "refs/heads/trunk"}
    liv = Livraison(
        "d", "push", None, "exemple/jouet", {**autre, "repository": {"default_branch": "trunk"}}
    )
    resultat = traduire(liv, ORCH)
    assert isinstance(resultat, PousseeBrancheParDefaut) and resultat.branche == "trunk"
    # Listes de fichiers absentes : chemins inconnus (le traitement compare la spécification).
    sans_listes = traduire(livraison("push", {**charge, "commits": [{"id": "x"}]}), ORCH)
    assert sans_listes == PousseeBrancheParDefaut(
        "exemple/jouet", "main", "a" * 40, "b" * 40, (), chemins_connus=False
    )
    vide = traduire(livraison("push", {**charge, "commits": []}), ORCH)
    assert isinstance(vide, PousseeBrancheParDefaut) and not vide.chemins_connus
    supprimee = traduire(livraison("push", {**charge, "deleted": True}), ORCH)
    assert isinstance(supprimee, Ignoree) and "suppression" in supprimee.motif
    illisible = traduire(livraison("push", {"ref": "refs/heads/main"}), ORCH)
    assert isinstance(illisible, Ignoree) and "sans liste de fichiers" in illisible.motif


def test_retrait_des_retours_ne_replanifie_pas() -> None:
    """R2 (S-29) : le commit de Cadence qui retire des retours abandonnés ne compte pas."""

    def commit(message: str, chemin: str) -> dict[str, Any]:
        return {"message": message, "added": [], "modified": [chemin], "removed": []}

    retrait = commit(f"{MESSAGE_RETRAIT} spec/retours-01.md", "spec/retours-01.md")
    charge = {"ref": "refs/heads/main", "before": "a" * 40, "after": "b" * 40}
    assert isinstance(traduire(livraison("push", {**charge, "commits": [retrait]}), ORCH), Ignoree)
    melange = [retrait, commit("Nouvelle exigence", "spec/a.md")]
    lue = traduire(livraison("push", {**charge, "commits": melange}), ORCH)
    assert isinstance(lue, PousseeBrancheParDefaut) and lue.chemins == ("spec/a.md",)
