"""Budgets, coûts et seuils (session 08) : règles pures de `cadence.domaine.budgets`."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from hypothesis import given
from hypothesis import strategies as st

from cadence.domaine.budgets import (
    Acces,
    BudgetInvalide,
    CoutPasse,
    Depense,
    Enveloppe,
    Fenetre,
    GrilleTarifaire,
    LimiteQuota,
    Perimetre,
    PlafondsProjet,
    TarifModele,
    TypeAcces,
    acces_du_modele,
    cout_jetons,
    debut_fenetre,
    enveloppe_bloquante,
    enveloppe_la_plus_serree,
    enveloppes,
    estimer_cout,
    plafond_passe_depasse,
    reserver,
    seuils_franchis,
    texte_escalade,
    variation_seuils,
    verifier_plafonds,
)
from cadence.domaine.etats.modele import Etat, Session, TypePasse
from cadence.domaine.etats.table import type_prochaine_passe
from cadence.domaine.ordonnancement import ContexteProjet, SessionPlan, ordonnancer

D = Decimal
PARIS = ZoneInfo("Europe/Paris")
MAINTENANT = datetime(2026, 12, 15, 12, tzinfo=UTC)
CLE = Acces(
    "mistral-studio",
    TypeAcces.CLE_API,
    "mistral",
    frozenset({"dev-a"}),
    plafond_mensuel_eur=D(20),
)
VIBE = Acces(
    "vibe",
    TypeAcces.ABONNEMENT,
    "mistral",
    frozenset({"recette-a"}),
    quotas=(LimiteQuota("requetes", D(10)), LimiteQuota("requetes", D(3), Fenetre.HEURE, 5)),
)


def depense(jours: float, montant: str, acces: str | None = None, quantite: int = 0) -> Depense:
    return Depense(
        MAINTENANT - timedelta(days=jours),
        D(montant),
        acces,
        D(quantite) if quantite else None,
        "requetes" if quantite else None,
    )


# --- Réglages ------------------------------------------------------------------------


def test_plafonds_par_defaut_valides() -> None:
    verifier_plafonds(PlafondsProjet(acces=(CLE, VIBE)))
    assert PlafondsProjet().seuils == (D(80), D(100))


@pytest.mark.parametrize(
    ("plafonds", "message"),
    [
        (PlafondsProjet(total_eur=D(-1)), "négatif"),
        (PlafondsProjet(seuils=()), "Au moins un seuil"),
        (PlafondsProjet(seuils=(D(0),)), "entre 0 et 100"),
        (PlafondsProjet(seuils=(D(120),)), "entre 0 et 100"),
        (PlafondsProjet(seuils=(D(80), D(80))), "distincts"),
        (PlafondsProjet(acces=(CLE, CLE)), "même nom"),
        (
            PlafondsProjet(acces=(CLE, Acces("bis", TypeAcces.CLE_API, modeles=CLE.modeles))),
            "rattaché à deux accès",
        ),
        (PlafondsProjet(acces=(Acces(" ", TypeAcces.CLE_API),)), "porter un nom"),
        (
            PlafondsProjet(acces=(Acces("k", TypeAcces.CLE_API, quotas=VIBE.quotas),)),
            "pas en quota",
        ),
        (
            PlafondsProjet(acces=(Acces("k", TypeAcces.CLE_API, plafond_mensuel_eur=D(-1)),)),
            "négatif",
        ),
        (
            PlafondsProjet(acces=(Acces("v", TypeAcces.ABONNEMENT, plafond_mensuel_eur=D(1)),)),
            "pas un montant en euros",
        ),
        (
            PlafondsProjet(
                acces=(Acces("v", TypeAcces.ABONNEMENT, quotas=(LimiteQuota("r", D(-1)),)),)
            ),
            "Quota invalide",
        ),
        (
            PlafondsProjet(
                acces=(
                    Acces(
                        "v",
                        TypeAcces.ABONNEMENT,
                        quotas=(LimiteQuota("r", D(1)), LimiteQuota("r", D(2))),
                    ),
                )
            ),
            "deux fois le même quota",
        ),
    ],
)
def test_reglages_incoherents_refuses(plafonds: PlafondsProjet, message: str) -> None:
    with pytest.raises(BudgetInvalide, match=message):
        verifier_plafonds(plafonds)


def test_acces_du_modele() -> None:
    assert acces_du_modele("dev-a", (CLE, VIBE)) is CLE
    assert acces_du_modele("recette-a", (CLE, VIBE)) is VIBE
    assert acces_du_modele("inconnu", (CLE, VIBE)) is None
    assert acces_du_modele(None, (CLE, VIBE)) is None


# --- Fenêtres et enveloppes ----------------------------------------------------------


def test_debut_fenetre() -> None:
    assert debut_fenetre(Fenetre.HEURE, 5, MAINTENANT, PARIS) == MAINTENANT - timedelta(hours=5)
    assert debut_fenetre(Fenetre.SEMAINE, 1, MAINTENANT, PARIS) == MAINTENANT - timedelta(days=7)
    # Mois civil dans le fuseau du porteur : le 1er décembre à 0 h à Paris = 23 h UTC la veille.
    assert debut_fenetre(Fenetre.MOIS, 1, MAINTENANT, PARIS) == datetime(
        2026, 11, 30, 23, tzinfo=UTC
    )


def test_enveloppes_euros_et_quotas_coexistent() -> None:
    plafonds = PlafondsProjet(total_eur=D(100), mensuel_eur=D(30), acces=(CLE, VIBE))
    depenses = [
        depense(40, "50"),  # mois précédent : compte au total seulement
        depense(2, "15", "mistral-studio"),
        depense(1, "0", "vibe", quantite=4),
        depense(0.1, "0", "vibe", quantite=2),  # dans les 5 dernières heures
        depense(20, "0", "vibe", quantite=9),  # novembre : hors du mois
    ]
    liste = {e.cle: e for e in enveloppes(plafonds, depenses, MAINTENANT, PARIS)}
    assert {k: (e.consomme, e.limite) for k, e in liste.items()} == {
        "PROJET_TOTAL/projet/EUR/total": (D(65), D(100)),
        "PROJET_MENSUEL/projet/EUR/2026-12": (D(15), D(30)),
        "ACCES_MENSUEL/mistral-studio/EUR/2026-12": (D(15), D(20)),
        "QUOTA/vibe/requetes/2026-12": (D(6), D(10)),
        "QUOTA/vibe/requetes/5HEURE/glissante": (D(2), D(3)),
    }
    assert liste["PROJET_MENSUEL/projet/EUR/2026-12"].taux == D(50)


def test_libelles() -> None:
    plafonds = PlafondsProjet(total_eur=D(1), mensuel_eur=D(1), acces=(CLE, VIBE))
    libelles = [e.libelle for e in enveloppes(plafonds, [], MAINTENANT, PARIS)]
    assert libelles == [
        "plafond total du projet",
        "plafond mensuel du projet (2026-12)",
        "plafond mensuel de l'accès « mistral-studio » (2026-12)",
        "quota « requetes » de l'abonnement « vibe » (2026-12)",
        "quota « requetes » de l'abonnement « vibe » (5 h glissante(s))",
    ]
    semaine = Enveloppe(Perimetre.QUOTA, D(1), D(0), "glissante", "r", "v", Fenetre.SEMAINE, 2)
    assert semaine.libelle.endswith("(2 semaine(s) glissante(s))")


def test_plafond_nul_atteint_d_emblee() -> None:
    nul = Enveloppe(Perimetre.PROJET_TOTAL, D(0), D(0), "total")
    assert nul.taux == D(100)
    assert nul.atteinte


# --- RG-07 et 100 % ---------------------------------------------------------------------


def env(limite: str, consomme: str, acces: str | None = None, unite: str = "EUR") -> Enveloppe:
    perimetre = Perimetre.PROJET_TOTAL if acces is None else Perimetre.ACCES_MENSUEL
    return Enveloppe(perimetre, D(limite), D(consomme), "total", unite, acces)


def test_a_100_pourcent_aucune_passe_meme_gratuite() -> None:
    plein = env("10", "10")
    assert enveloppe_bloquante([plein], None, D(0)) is plein
    assert enveloppe_bloquante([env("10", "9.99")], None, D(0)) is None


def test_rg07_cout_engage_plus_estime() -> None:
    assert enveloppe_bloquante([env("10", "6")], None, D(4)) is None
    assert enveloppe_bloquante([env("10", "6")], None, D("4.01")) is not None


def test_perimetre_concerne_seulement() -> None:
    """Un accès épuisé ne bloque que les passes qui le consomment."""
    epuise = env("5", "5", acces="mistral-studio")
    assert enveloppe_bloquante([epuise], "mistral-studio", D(0)) is epuise
    assert enveloppe_bloquante([epuise], "vibe", D(1)) is None
    assert enveloppe_bloquante([epuise], None, D(1)) is None


def test_quota_bloque_a_100_pourcent_sans_estimation_en_euros() -> None:
    quota = env("3", "2", acces="vibe", unite="requetes")
    assert enveloppe_bloquante([quota], "vibe", D(1000)) is None
    assert enveloppe_bloquante([env("3", "3", "vibe", "requetes")], "vibe", D(0)) is not None


def test_reserver_n_engage_que_les_euros_concernes() -> None:
    liste = (env("10", "1"), env("10", "1", "a"), env("10", "1", "b"), env("3", "1", "a", "r"))
    apres = reserver(liste, "a", D(2))
    assert [e.consomme for e in apres] == [D(3), D(3), D(1), D(1)]


def test_enveloppe_la_plus_serree() -> None:
    projet, acces = env("100", "10"), env("20", "15", "a")
    assert enveloppe_la_plus_serree([projet, acces], "a") is acces
    assert enveloppe_la_plus_serree([projet, acces], "b") is projet
    assert enveloppe_la_plus_serree([env("3", "1", "a", "r")], "a") is None


def test_plafond_de_passe() -> None:
    assert plafond_passe_depasse(D("2.01"), D(2))
    assert not plafond_passe_depasse(D(2), D(2))
    assert not plafond_passe_depasse(D(1000), None)


# --- Seuils -----------------------------------------------------------------------------


def test_seuils_franchis_et_une_seule_alerte() -> None:
    liste = [env("100", "85"), env("10", "10", "a")]
    franchis = seuils_franchis(liste, (D(100), D(80)))
    assert [f.cle for f in franchis] == [
        "PROJET_TOTAL/projet/EUR/total@80",
        "ACCES_MENSUEL/a/EUR/total@80",
        "ACCES_MENSUEL/a/EUR/total@100",
    ]
    premiere = variation_seuils(franchis, ())
    assert len(premiere.nouveaux) == 3
    # Tour suivant (autre passe terminée) : rien de nouveau, pas de doublon.
    seconde = variation_seuils(franchis, [f.cle for f in premiere.nouveaux])
    assert seconde.nouveaux == ()
    assert seconde.retablis == ()


def test_seuil_retabli_puis_franchi_de_nouveau() -> None:
    """Limite relevée : le seuil est rétabli, et pourra être signalé de nouveau."""
    signales = ["PROJET_TOTAL/projet/EUR/total@80"]
    apres_relevement = variation_seuils(seuils_franchis([env("200", "85")], [D(80)]), signales)
    assert apres_relevement.retablis == ("PROJET_TOTAL/projet/EUR/total@80",)
    assert variation_seuils(seuils_franchis([env("100", "85")], [D(80)]), ()).nouveaux


def test_nouveau_mois_nouvelles_cles() -> None:
    plafonds = PlafondsProjet(mensuel_eur=D(10))
    decembre = enveloppes(plafonds, [depense(1, "9")], MAINTENANT, PARIS)
    janvier = enveloppes(
        plafonds,
        [Depense(MAINTENANT + timedelta(days=20), D(9))],
        MAINTENANT + timedelta(days=20),
        PARIS,
    )
    assert decembre[0].cle != janvier[0].cle


@given(st.lists(st.decimals(0, 50, places=2), max_size=8))
def test_chaque_seuil_signale_au_plus_une_fois(montants: list[Decimal]) -> None:
    """Propriété : quelle que soit la suite des dépenses, une clé n'est signalée qu'une fois."""
    signales: list[str] = []
    consomme = D(0)
    for montant in montants:
        consomme += montant
        franchis = seuils_franchis([env("100", str(consomme))], (D(80), D(100)))
        variation = variation_seuils(franchis, signales)
        signales.extend(f.cle for f in variation.nouveaux)
    assert len(signales) == len(set(signales))


# --- Estimation et grille -------------------------------------------------------------


def test_estimation_mediane_du_meme_type_et_modele() -> None:
    historique = [
        CoutPasse(TypePasse.DEVELOPPEMENT, "dev-a", D("1.00")),
        CoutPasse(TypePasse.DEVELOPPEMENT, "dev-a", D("3.00")),
        CoutPasse(TypePasse.DEVELOPPEMENT, "dev-a", D("2.00")),
        CoutPasse(TypePasse.DEVELOPPEMENT, "dev-a", D("10.00")),
        CoutPasse(TypePasse.RECETTE, "dev-a", D("50")),
        CoutPasse(TypePasse.DEVELOPPEMENT, "dev-b", D("50")),
    ]
    estime = estimer_cout(TypePasse.DEVELOPPEMENT, "dev-a", historique, D(9), D(9))
    assert estime == D("2.50")
    assert isinstance(estime, Decimal)


def test_estimation_par_defaut_du_modele_puis_global() -> None:
    assert estimer_cout(TypePasse.RECETTE, "x", [], D("0.40"), D(1)) == D("0.40")
    assert estimer_cout(TypePasse.RECETTE, "x", [], None, D(1)) == D(1)


def test_grille_et_cout_en_jetons() -> None:
    tarif = TarifModele("f", D(2), D(6), D("0.5"))
    grille = GrilleTarifaire(date(2026, 12, 7), D(1), {"m": tarif})
    assert grille.defaut_du_modele("m") == D("0.5")
    assert grille.defaut_du_modele("inconnu") is None
    assert grille.defaut_du_modele(None) is None
    assert cout_jetons(tarif, 500_000, 100_000) == D("1.6")
    assert cout_jetons(TarifModele("f"), 1, 1) is None


# --- Escalade Budget --------------------------------------------------------------------


def test_texte_escalade_100_pourcent_d_un_acces() -> None:
    plafonds = PlafondsProjet(acces=(CLE, VIBE))
    liste = enveloppes(plafonds, [depense(1, "20", "mistral-studio")], MAINTENANT, PARIS)
    franchi = seuils_franchis(liste, (D(100),))[0]
    texte = texte_escalade(franchi, liste, plafonds.acces, MAINTENANT, PARIS)
    assert texte.question == (
        "100 % du plafond mensuel de l'accès « mistral-studio » (2026-12) atteint : que faire ?"
    )
    assert "20.00 € sur 20.00 €" in texte.contexte
    assert "l'accès « mistral-studio »" in texte.bloque
    assert texte.options == (
        "Relever la limite (20.00 € aujourd'hui)",
        "Attendre la période suivante (le 01/01/2027)",
        "Basculer sur un autre accès (vibe)",
        "Ne rien changer : les lancements restent suspendus sur ce périmètre",
    )
    assert texte.recommandation == texte.options[1]


def test_texte_escalade_80_pourcent_du_total() -> None:
    liste = enveloppes(PlafondsProjet(total_eur=D(10)), [depense(1, "8")], MAINTENANT, PARIS)
    franchi = seuils_franchis(liste, (D(80),))[0]
    texte = texte_escalade(franchi, liste, (), MAINTENANT, PARIS)
    assert texte.options == (
        "Relever la limite (10.00 € aujourd'hui)",
        "Ne rien changer pour l'instant",
    )
    assert texte.recommandation == "Ne rien changer pour l'instant"
    assert "Rien n'est bloqué" in texte.bloque


def test_texte_escalade_quota_glissant() -> None:
    plafonds = PlafondsProjet(acces=(CLE, VIBE))
    liste = enveloppes(plafonds, [depense(0.1, "0", "vibe", 3)], MAINTENANT, PARIS)
    franchi = next(f for f in seuils_franchis(liste, (D(100),)) if f.enveloppe.nb == 5)
    texte = texte_escalade(franchi, liste, plafonds.acces, MAINTENANT, PARIS)
    assert "3.00 requetes sur 3.00 requetes" in texte.contexte
    assert "Attendre que la fenêtre glissante libère du quota" in texte.options
    assert "Basculer sur un autre accès (mistral-studio)" in texte.options


# --- Prochaine passe et ordonnancement ------------------------------------------------


@pytest.mark.parametrize(
    ("session", "attendu"),
    [
        (Session("1", Etat.PLANIFIEE), None),
        (Session("1", Etat.PRETE), TypePasse.DEVELOPPEMENT),
        (Session("1", Etat.EN_RECETTE), TypePasse.RECETTE),
        (Session("1", Etat.A_CORRIGER), TypePasse.CORRECTION),
        (
            Session("1", Etat.EN_DEVELOPPEMENT, derniere_passe=TypePasse.MISE_A_JOUR),
            TypePasse.MISE_A_JOUR,
        ),
        (
            Session("1", Etat.EN_RECETTE, echecs_consecutifs=1, derniere_passe=TypePasse.RECETTE),
            TypePasse.RECETTE,
        ),
        (Session("1", Etat.EN_DEVELOPPEMENT, passe_en_cours=TypePasse.DEVELOPPEMENT), None),
    ],
)
def test_type_prochaine_passe(session: Session, attendu: TypePasse | None) -> None:
    assert type_prochaine_passe(session) is attendu


def contexte(*liste: Enveloppe) -> ContexteProjet:
    return ContexteProjet(
        budget_eur=None,
        cout_engage_eur=D(0),
        interrupteur_arret=False,
        ci_main_verte=True,
        enveloppes=tuple(liste),
    )


def test_ordonnancement_quota_et_euros_dans_le_meme_projet() -> None:
    """Quota d'abonnement épuisé : seules ses passes attendent ; la clé d'API continue."""
    sessions = [
        SessionPlan("1", Etat.EN_RECETTE, acces="vibe", cout_estime_passe_eur=D(0)),
        SessionPlan("2", Etat.PRETE, acces="mistral-studio", cout_estime_passe_eur=D(4)),
        SessionPlan("3", Etat.PRETE, acces="mistral-studio", cout_estime_passe_eur=D(4)),
    ]
    decision = ordonnancer(
        sessions,
        contexte(
            env("10", "1"),
            env("10", "3", "mistral-studio"),
            env("5", "5", "vibe", "requetes"),
        ),
    )
    # 3 + 4 = 7 ≤ 10, puis 7 + 4 = 11 > 10 : la session 3 attend ; la recette (quota) aussi.
    assert decision.lancements == ("2",)
    assert decision.budget_insuffisant == ("1", "3")


def test_ordonnancement_plafond_projet_atteint_rien_ne_part() -> None:
    sessions = [SessionPlan(n, Etat.PRETE, acces=a) for n, a in (("1", None), ("2", "vibe"))]
    decision = ordonnancer(sessions, contexte(env("10", "10")))
    assert decision.lancements == ()
    assert decision.budget_insuffisant == ("1", "2")
