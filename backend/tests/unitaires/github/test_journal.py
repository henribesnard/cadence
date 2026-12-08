"""Journal du dépôt produit : insertion idempotente des lignes et clé du verrou."""

import uuid

from cadence.domaine.plan.roadmap import LigneJournal, lire_roadmap
from cadence.github.journal import cle_verrou, consigner_ligne, message_commit

ROADMAP = """# Feuille de route

## Journal des passes

### S-01 — Socle

| Passe | Date et heure | Type | Agent / env. | Commits / PR | Résultat | Récapitulatif | Rapport |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-12-07 05:28 | Développement | a | #1 | terminée | ok | r |

### S-02 — Base

| Passe | Date et heure | Type | Agent / env. | Commits / PR | Résultat | Récapitulatif | Rapport |
| --- | --- | --- | --- | --- | --- | --- | --- |
"""


def ligne(session: str, passe: str, resultat: str, recap: str = "") -> LigneJournal:
    return LigneJournal(
        session, (passe, "2026-12-08 10:00", "Développement", "a", "b", resultat, recap, "r")
    )


def test_ligne_ajoutee_a_la_fin_de_sa_section() -> None:
    texte = consigner_ligne(ROADMAP, ligne("01", "2", "en cours"))
    lignes = texte.splitlines()
    i = lignes.index("| 2 | 2026-12-08 10:00 | Développement | a | b | en cours |  | r |")
    assert lignes[i - 1].startswith("| 1 | 2026-12-07")
    assert lignes[i + 2] == "### S-02 — Base"
    journal = lire_roadmap(texte).journal
    assert [(lg.session, lg.cellules[0]) for lg in journal] == [("01", "1"), ("01", "2")]


def test_ligne_completee_et_ecriture_idempotente() -> None:
    en_cours = consigner_ligne(ROADMAP, ligne("02", "1", "en cours"))
    assert consigner_ligne(en_cours, ligne("02", "1", "en cours")) == en_cours
    terminee = consigner_ligne(en_cours, ligne("02", "1", "terminée", "fini"))
    assert "en cours" not in terminee
    assert terminee.count("| 1 | 2026-12-08 10:00 |") == 1
    assert "| terminée | fini |" in terminee


def test_section_et_journal_crees_si_absents() -> None:
    texte = consigner_ligne(ROADMAP, ligne("14", "1", "en cours"), "GitHub")
    assert "### S-14 — GitHub" in texte
    assert lire_roadmap(texte).journal[-1].session == "14"
    nouveau = consigner_ligne(None, ligne("01", "1", "en cours"))
    assert nouveau.startswith("\n## Journal des passes\n\n### S-01\n")
    assert consigner_ligne("# Titre", ligne("01", "1", "x")).count("## Journal des passes") == 1


def test_message_et_cle_du_verrou() -> None:
    assert message_commit("14", ligne("14", "1", "en cours").cellules) == (
        "[ROADMAP] S-14 passe 1 : en cours"
    )
    assert message_commit("14", ()) == "[ROADMAP] S-14 passe ?"
    projet = uuid.uuid4()
    assert cle_verrou(projet) == cle_verrou(projet)
    assert -(2**63) <= cle_verrou(projet) < 2**63
    assert cle_verrou(projet) != cle_verrou(uuid.uuid4())
