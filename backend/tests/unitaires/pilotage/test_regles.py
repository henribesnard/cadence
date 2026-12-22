"""Règles pures du pilotage : identifiants, branche, choix d'agent, traduction des faits."""

import uuid
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from enum import StrEnum

import pytest

from cadence.adaptateurs.interface import (
    BesoinHumain,
    CompteRendu,
    EssaiHorsChecklist,
    ResultatPasse,
)
from cadence.controles.modele import BilanControles, NomControle, ResultatControle
from cadence.domaine.etats.evenements import (
    DelaiDepasse,
    PasseEchouee,
    PasseTerminee,
    VerdictRendu,
)
from cadence.domaine.etats.modele import EtatCompteRendu, TypePasse, Verdict
from cadence.github.faux_depot import FaitsPasse
from cadence.pilotage.regles import (
    MOTIF_COMPTE_RENDU_ABSENT,
    MOTIF_RECETTE_SANS_ESSAIS,
    MOTIF_RECETTE_SANS_RAPPORT,
    MOTIF_RECETTE_SANS_VERDICT,
    branche_de_session,
    choisir_agent,
    en_json,
    est_rapport_de_recette,
    evenement_de_fin,
    fichier_de_session,
    id_passe,
    id_projet,
    id_session,
    motifs_de_rejet,
    risques_declares,
    risques_non_eprouves,
)
from cadence.pilotage.types import Issue, IssuePasse

PROJET = uuid.UUID("01890000-0000-7000-8000-000000000001")
D, R, C, M = (
    TypePasse.DEVELOPPEMENT,
    TypePasse.RECETTE,
    TypePasse.CORRECTION,
    TypePasse.MISE_A_JOUR,
)


def test_identifiants_deterministes() -> None:
    assert id_projet(PROJET) == f"projet-{PROJET}"
    assert id_session(PROJET, "15b") == f"session-{PROJET}-15b"
    assert id_passe(PROJET, "03", 2) == f"passe-{PROJET}-03-2"


@pytest.mark.parametrize(
    ("numero", "nom", "attendu"),
    [
        (
            "06",
            "Workflows de pilotage et agent simulé",
            "session/06-workflows-de-pilotage-et-agent-simule",
        ),
        ("01", "Socle", "session/01-socle"),
        ("02", "Écrans : vue d'ensemble", "session/02-ecrans-vue-d-ensemble"),
        ("03", "!!!", "session/03"),
        ("04", "a" * 60, "session/04-" + "a" * 40),
    ],
)
def test_branche_de_session(numero: str, nom: str, attendu: str) -> None:
    assert branche_de_session(numero, nom) == attendu


def test_branche_tronquee_sans_tiret_final() -> None:
    assert branche_de_session("05", "mot " * 20).endswith("mot")


class TestChoisirAgent:
    def test_developpement_premier_agent(self) -> None:
        assert choisir_agent(D, ()) == "simule-dev-a"
        assert choisir_agent(C, {"simule-dev-a"}) == "simule-dev-a"
        assert choisir_agent(M, (), precedent="simule-dev-b") == "simule-dev-a"

    def test_developpement_changement_agent(self) -> None:
        assert choisir_agent(D, (), "simule-dev-a", changer=True) == "simule-dev-b"
        assert choisir_agent(D, (), "simule-dev-b", changer=True) == "simule-dev-a"
        # Précédent inconnu : premier développeur.
        assert choisir_agent(D, (), "autre", changer=True) == "simule-dev-a"
        assert choisir_agent(D, (), None, changer=True) == "simule-dev-a"

    def test_sans_developpeur(self) -> None:
        assert choisir_agent(D, (), developpeurs=()) is None

    def test_recette_rg02(self) -> None:
        assert choisir_agent(R, {"simule-dev-a"}) == "simule-recette-a"
        assert choisir_agent(R, {"simule-recette-a"}) == "simule-recette-b"
        assert choisir_agent(R, (), "simule-recette-a", changer=True) == "simule-recette-b"
        assert choisir_agent(R, (), "simule-recette-a", changer=False) == "simule-recette-a"

    def test_recette_sans_candidat(self) -> None:
        assert choisir_agent(R, {"x"}, recetteurs=("x",)) is None


def _faits(**valeurs: object) -> FaitsPasse:
    base: dict[str, object] = {
        "pr_presente": True,
        "pr_numero": 4,
        "ci_verte": True,
        "rapport_present": True,
        "fichiers_branche": ("rapports/01-x.md", "rapports/01-x.recette.md", "src/a.py"),
        "fichiers_passe": ("src/a.py",),
        "nb_tests_avant": 3,
        "nb_tests_apres": 4,
        "non_verifies_pr": ("v1",),
    }
    return FaitsPasse(**{**base, **valeurs})  # type: ignore[arg-type]


def _issue(compte_rendu: CompteRendu | None, faits: FaitsPasse | None = None) -> IssuePasse:
    return IssuePasse(Issue.TERMINEE, ResultatPasse(compte_rendu), faits or _faits())


class TestEvenementDeFin:
    def test_delai(self) -> None:
        assert evenement_de_fin(IssuePasse(Issue.DELAI), "01", D, "a", ()) == DelaiDepasse()

    def test_echec_avec_motif(self) -> None:
        issue = IssuePasse(Issue.ECHEC, motif="plantage")
        assert evenement_de_fin(issue, "01", D, "a", ()) == PasseEchouee("plantage")

    def test_echec_motif_du_resultat(self) -> None:
        issue = IssuePasse(Issue.ECHEC, ResultatPasse(None, motif_echec="oom"))
        assert evenement_de_fin(issue, "01", D, "a", ()) == PasseEchouee("oom")

    def test_compte_rendu_absent(self) -> None:
        issue = IssuePasse(Issue.TERMINEE, ResultatPasse(None))
        assert evenement_de_fin(issue, "01", D, "a", ()) == PasseEchouee(MOTIF_COMPTE_RENDU_ABSENT)
        sans_resultat = IssuePasse(Issue.TERMINEE)
        assert evenement_de_fin(sans_resultat, "01", D, "a", ()) == PasseEchouee(
            MOTIF_COMPTE_RENDU_ABSENT
        )

    def test_faits_absents(self) -> None:
        issue = IssuePasse(Issue.TERMINEE, ResultatPasse(CompteRendu(D, EtatCompteRendu.TERMINEE)))
        assert evenement_de_fin(issue, "01", D, "a", ()) == PasseEchouee(MOTIF_COMPTE_RENDU_ABSENT)

    def test_recette_sans_verdict(self) -> None:
        issue = _issue(CompteRendu(R, EtatCompteRendu.TERMINEE))
        assert evenement_de_fin(issue, "01", R, "r", ()) == PasseEchouee(MOTIF_RECETTE_SANS_VERDICT)

    def test_recette(self) -> None:
        issue = _issue(
            CompteRendu(
                R, EtatCompteRendu.TERMINEE, verdict=Verdict.REFUSEE, criteres_bloquants_en_echec=2
            ),
            _faits(fichiers_passe=("rapports/01-x.recette.md",)),
        )
        assert evenement_de_fin(issue, "01", R, "r", ["d"]) == VerdictRendu(
            valeur=Verdict.REFUSEE,
            criteres_bloquants_en_echec=2,
            agent_recette="r",
            agents_ayant_touche=frozenset({"d"}),
            fichiers_modifies=("rapports/01-x.recette.md",),
        )

    def test_developpement_sans_rapport_de_recette(self) -> None:
        issue = _issue(CompteRendu(D, EtatCompteRendu.TERMINEE, non_verifie=("v1",)))
        assert evenement_de_fin(issue, "01", D, "d", ()) == PasseTerminee(
            compte_rendu=EtatCompteRendu.TERMINEE,
            pr_presente=True,
            ci_verte=True,
            rapport_present=True,
            fichiers_modifies=("rapports/01-x.md", "src/a.py"),
            nb_tests_avant=3,
            nb_tests_apres=4,
            non_verifies_compte_rendu=("v1",),
            non_verifies_pr=("v1",),
            code_modifie_hors_resolution=True,
        )

    def test_controles_apres_passe_reportes_dans_l_evenement(self) -> None:
        """Session 16 : contrôles en échec et alerte Sécurité passent à la machine à états."""
        bilan = BilanControles(
            (
                ResultatControle(NomControle.PERIMETRE, True, "ok"),
                ResultatControle(NomControle.SECRETS, False, "1 secret", alerte_securite=True),
            )
        )
        issue = replace(_issue(CompteRendu(D, EtatCompteRendu.TERMINEE)), controles=bilan)
        evenement = evenement_de_fin(issue, "01", D, "d", ())
        assert isinstance(evenement, PasseTerminee)
        assert evenement.controles_en_echec == ("secrets",)
        assert evenement.alerte_securite == "Aucun secret dans le diff : 1 secret"
        sans = evenement_de_fin(_issue(CompteRendu(D, EtatCompteRendu.TERMINEE)), "01", D, "d", ())
        assert isinstance(sans, PasseTerminee)
        assert sans.controles_en_echec == () and sans.alerte_securite is None

    def test_mise_a_jour_sans_code(self) -> None:
        issue = _issue(CompteRendu(M, EtatCompteRendu.TERMINEE), _faits(fichiers_passe=()))
        evenement = evenement_de_fin(issue, "01", M, "d", ())
        assert isinstance(evenement, PasseTerminee)
        assert not evenement.code_modifie_hors_resolution


def test_est_rapport_de_recette() -> None:
    assert est_rapport_de_recette("rapports/01-x.recette.md", "01")
    assert not est_rapport_de_recette("rapports/01-x.md", "01")
    assert not est_rapport_de_recette("rapports/02-x.recette.md", "01")


class Couleur(StrEnum):
    ROUGE = "ROUGE"


@dataclass(frozen=True)
class Exemple:
    nom: str
    couleur: Couleur


def test_en_json() -> None:
    valeur = {
        "dataclass": Exemple("a", Couleur.ROUGE),
        "ensemble": frozenset({"b", "a"}),
        "n-uplet": (1, Decimal("1.50"), None, True, 2.5),
        "date": datetime(2026, 12, 7, tzinfo=UTC),
        "duree": timedelta(minutes=1),
        "uuid": PROJET,
    }
    assert en_json(valeur) == {
        "dataclass": {"type": "Exemple", "nom": "a", "couleur": "ROUGE"},
        "ensemble": ["a", "b"],
        "n-uplet": [1, "1.50", None, True, 2.5],
        "date": "2026-12-07T00:00:00+00:00",
        "duree": 60.0,
        "uuid": str(PROJET),
    }


class TestRecetteVerifiee:
    """Gardes qui supposaient une recette parfaite (passe 4 du pilote réel)."""

    BLOQUEE = CompteRendu(
        R, EtatCompteRendu.BLOQUEE, besoins_humains=(BesoinHumain("SECRET_OU_ACCES", "Clé ?"),)
    )
    VALIDEE = CompteRendu(
        R,
        EtatCompteRendu.TERMINEE,
        verdict=Verdict.VALIDEE,
        essais=(EssaiHorsChecklist("fichier vide", "refusé"),),
    )
    FAITS = _faits(fichiers_passe=("rapports/01-x.recette.md",))

    def test_recette_bloquee_transmet_son_besoin(self) -> None:
        evenement = evenement_de_fin(_issue(self.BLOQUEE), "01", R, "r", ())
        assert isinstance(evenement, PasseTerminee)
        assert evenement.compte_rendu is EtatCompteRendu.BLOQUEE
        assert motifs_de_rejet(evenement, "01") == ()

    def test_verdict_sans_rapport_pousse(self) -> None:
        issue = _issue(self.VALIDEE, _faits(fichiers_passe=()))
        evenement = evenement_de_fin(issue, "01", R, "r", ())
        assert evenement == PasseEchouee(MOTIF_RECETTE_SANS_RAPPORT)
        assert motifs_de_rejet(evenement, "01") == (MOTIF_RECETTE_SANS_RAPPORT,)

    def test_verdict_favorable_sans_essai_hors_checklist_a_refaire(self) -> None:
        """R3 de la recette S-26 : cinq recettes au vert, deux pertes de données manquées."""
        for valeur in (Verdict.VALIDEE, Verdict.VALIDEE_AVEC_RESERVES):
            sans = replace(self.VALIDEE, verdict=valeur, essais=())
            evenement = evenement_de_fin(_issue(sans, self.FAITS), "01", R, "r", ())
            assert evenement == PasseEchouee(MOTIF_RECETTE_SANS_ESSAIS)
            assert motifs_de_rejet(evenement, "01") == (MOTIF_RECETTE_SANS_ESSAIS,)
        # Recette partie avant la règle : son prompt ne la disait pas.
        ancien = evenement_de_fin(_issue(sans, self.FAITS), "01", R, "r", (), essais_exiges=False)
        assert isinstance(ancien, VerdictRendu)

    def test_refus_sans_essai_reste_un_refus(self) -> None:
        refus = replace(
            self.VALIDEE, verdict=Verdict.REFUSEE, criteres_bloquants_en_echec=1, essais=()
        )
        assert isinstance(
            evenement_de_fin(_issue(refus, self.FAITS), "01", R, "r", ()), VerdictRendu
        )

    def test_texte_d_un_essai_jamais_compare(self) -> None:
        """Piège de D-P4-2 : formuler autrement, ou sans code de risque, ne rejette rien."""
        libre = replace(
            self.VALIDEE, essais=(EssaiHorsChecklist("J'ai tout débranché", "Ça tient"),)
        )
        assert isinstance(
            evenement_de_fin(_issue(libre, self.FAITS), "01", R, "r", ()), VerdictRendu
        )
        assert risques_non_eprouves(("coupure", "accents"), libre) == ("coupure", "accents")
        code = replace(self.VALIDEE, essais=(EssaiHorsChecklist("x", "y", "n2"),))
        assert risques_non_eprouves(("coupure", "accents"), code) == ("coupure",)

    def test_risques_declares_cumules_jusqu_a_un_nouveau_developpement(self) -> None:
        dev = CompteRendu(D, EtatCompteRendu.TERMINEE, risques=("r1",), non_verifie=("v1", "r1"))
        assert risques_declares(("ancien",), dev) == ("r1", "v1")
        correction = CompteRendu(
            TypePasse.CORRECTION, EtatCompteRendu.TERMINEE, risques=("r2", "v1")
        )
        assert risques_declares(("r1", "v1"), correction) == ("r1", "v1", "r2")

    def test_ancien_historique_inchange(self) -> None:
        bloquee = evenement_de_fin(_issue(self.BLOQUEE), "01", R, "r", (), recette_verifiee=False)
        assert bloquee == PasseEchouee(MOTIF_RECETTE_SANS_VERDICT)
        issue = _issue(self.VALIDEE, _faits(fichiers_passe=()))
        sans = evenement_de_fin(issue, "01", R, "r", (), recette_verifiee=False)
        assert isinstance(sans, VerdictRendu)


def test_nombre_de_tests_des_controles_dans_l_evenement() -> None:
    """D-P4-7 : les faits de GitHub ne comptent pas les tests ; le contrôle RG-08, si."""
    bilan = BilanControles((), nb_tests_avant=0, nb_tests_apres=13)
    faits = _faits(nb_tests_avant=0, nb_tests_apres=0)
    issue = replace(_issue(CompteRendu(D, EtatCompteRendu.TERMINEE), faits), controles=bilan)
    evenement = evenement_de_fin(issue, "01", D, "d", ())
    assert isinstance(evenement, PasseTerminee)
    assert (evenement.nb_tests_avant, evenement.nb_tests_apres) == (0, 13)


def test_motifs_de_rejet_par_evenement() -> None:
    ok = evenement_de_fin(_issue(CompteRendu(D, EtatCompteRendu.TERMINEE)), "01", D, "d", ())
    assert motifs_de_rejet(ok, "01") == ()
    issue = _issue(CompteRendu(D, EtatCompteRendu.TERMINEE, non_verifie=("v2",)))
    [motif] = motifs_de_rejet(evenement_de_fin(issue, "01", D, "d", ()), "01")
    assert motif.startswith("RG-10") and motif.endswith("v2")
    assert motifs_de_rejet(DelaiDepasse(), "01") == ("RG-06 : durée maximale de la passe dépassée",)


def test_fichier_de_session_du_plan() -> None:
    """D-P4-5 : le fichier du plan, pas un nom dérivé du titre."""
    chemins = (
        "sessions/01-socle.recette.md",
        "sessions/01-socle.md",
        "sessions/011-autre.md",
        "sessions/02-notes.md",
        "docs/01-socle.md",
    )
    assert fichier_de_session(chemins, "01") == "sessions/01-socle.md"
    assert fichier_de_session(chemins, "03") is None
