"""Règle de choix du modèle (`spec` § 3.5, session 21).

Critères d'acceptation : complexité, exclusion, modèle imposé, budget épuisé, recette
différente du développement, aucun candidat ; un modèle jamais évalué n'obtient que des
sessions de complexité 1.
"""

from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest

from cadence.domaine.budgets import (
    Acces,
    CoutPasse,
    GrilleTarifaire,
    PlafondsProjet,
    SignalementQuota,
    TarifModele,
    TypeAcces,
    enveloppes,
)
from cadence.domaine.escalades import OPTION_LAISSER_BLOQUEE
from cadence.domaine.etats.modele import CategorieEscalade, TypePasse
from cadence.domaine.selection import (
    OPTION_NIVEAU_INFERIEUR,
    OPTION_NIVEAU_PROJET,
    AucunCandidat,
    Choix,
    ContexteBudget,
    DemandeChoix,
    ModeleCatalogue,
    MotifEcart,
    ResultatReference,
    ResultatsReels,
    Role,
    choisir_modele,
    complexite_effective,
    niveau_evalue,
    niveau_inferieur_accepte,
    niveau_mesure,
    niveau_projet_accepte,
    role_de,
    texte_aucun_candidat,
)

MAINTENANT = datetime(2026, 12, 14, 12, tzinfo=UTC)
PARIS = ZoneInfo("Europe/Paris")
GRILLE = GrilleTarifaire(
    date=date(2026, 12, 14),
    cout_defaut_passe_eur=Decimal("1.00"),
    modeles={
        "fort": TarifModele("fournisseur-a", cout_defaut_passe_eur=Decimal("2.00")),
        "moyen": TarifModele("fournisseur-a", cout_defaut_passe_eur=Decimal("0.50")),
        "autre": TarifModele("fournisseur-b", cout_defaut_passe_eur=Decimal("1.00")),
    },
)
TOUS = {Role.DEVELOPPEMENT: 3, Role.RECETTE: 3, Role.PLANIFICATION: 3}


def modele(
    nom: str, fournisseur: str = "fournisseur-a", niveau: int | None = 3, **kw: object
) -> ModeleCatalogue:
    niveaux = {r: niveau for r in Role} if niveau is not None else {}
    return ModeleCatalogue(
        nom=nom,
        adaptateur="moteur_neutre",
        fournisseur=fournisseur,
        niveaux=niveaux,
        **kw,  # type: ignore[arg-type]
    )


ACCES = (
    Acces(
        "cle-a",
        TypeAcces.CLE_API,
        "fournisseur-a",
        frozenset({"fort", "moyen", "nouveau"}),
        plafond_mensuel_eur=Decimal("100"),
    ),
    Acces(
        "cle-b",
        TypeAcces.CLE_API,
        "fournisseur-b",
        frozenset({"autre"}),
        plafond_mensuel_eur=Decimal("100"),
    ),
)


def budget(
    acces: tuple[Acces, ...] = ACCES, signalements: tuple[SignalementQuota, ...] = (), **kw: object
) -> ContexteBudget:
    plafonds = PlafondsProjet(acces=acces, **kw)  # type: ignore[arg-type]
    liste = enveloppes(plafonds, (), MAINTENANT, PARIS, signalements)
    return ContexteBudget(acces=acces, enveloppes=liste, grille=GRILLE)


CATALOGUE = (
    modele("fort"),
    modele("moyen", niveau=2),
    modele("autre", fournisseur="fournisseur-b"),
)


def choisir(
    demande: DemandeChoix,
    catalogue: tuple[ModeleCatalogue, ...] = CATALOGUE,
    contexte: ContexteBudget | None = None,
) -> Choix | AucunCandidat:
    return choisir_modele(demande, catalogue, contexte or budget())


def dev(complexite: int = 1, **kw: object) -> DemandeChoix:
    return DemandeChoix(Role.DEVELOPPEMENT, complexite, TypePasse.DEVELOPPEMENT, **kw)  # type: ignore[arg-type]


def ecart(resultat: Choix | AucunCandidat, nom: str) -> MotifEcart | None:
    return next((e.motif for e in resultat.ecartes if e.modele == nom), None)


# --- Complexité ---------------------------------------------------------------------


def test_complexite_1_prend_le_cout_attendu_le_plus_bas() -> None:
    choix = choisir(dev(1))
    assert isinstance(choix, Choix)
    assert choix.retenu.modele == "moyen"  # 0,50 € ÷ 0,5 = 1 € par session validée
    assert ecart(choix, "fort") is MotifEcart.PLUS_CHER


def test_complexite_3_ecarte_les_modeles_de_niveau_inferieur() -> None:
    choix = choisir(dev(3))
    assert isinstance(choix, Choix)
    assert choix.retenu.modele == "autre"
    assert ecart(choix, "moyen") is MotifEcart.NIVEAU


def test_le_taux_de_validation_entre_dans_le_cout_attendu() -> None:
    catalogue = (
        modele("fort", taux_validation=Decimal("1")),  # 2,00 € ÷ 1 = 2 €
        modele("moyen", niveau=2, taux_validation=Decimal("0.2")),  # 0,50 ÷ 0,2 = 2,50 €
        modele("autre", fournisseur="fournisseur-b", exclu=True),
    )
    choix = choisir(dev(2), catalogue)
    assert isinstance(choix, Choix)
    assert choix.retenu.modele == "fort"
    assert choix.retenu.cout_attendu_eur == Decimal("2")


def test_la_mediane_des_passes_du_projet_prime_sur_la_grille() -> None:
    contexte = budget()
    contexte = ContexteBudget(
        contexte.acces,
        contexte.enveloppes,
        tuple(CoutPasse(TypePasse.DEVELOPPEMENT, "fort", Decimal("0.10")) for _ in range(3)),
        GRILLE,
    )
    choix = choisir(dev(1), contexte=contexte)
    assert isinstance(choix, Choix)
    assert choix.retenu.modele == "fort"


def test_complexite_rehaussee_apres_recette_refusee_ou_deux_echecs() -> None:
    assert complexite_effective(1, 0, 0) == 1
    assert complexite_effective(1, 1, 0) == 2
    assert complexite_effective(1, 0, 1) == 1
    assert complexite_effective(1, 0, 2) == 2
    assert complexite_effective(2, 1, 2) == 3
    assert complexite_effective(3, 2, 2) == 3
    choix = choisir(dev(2, recettes_refusees=1))
    assert isinstance(choix, Choix)
    assert choix.complexite == 3
    assert choix.retenu.modele == "autre"  # montée en gamme : « moyen » (niveau 2) écarté
    assert "rehaussée" in choix.justification


def test_changer_d_agent_apres_deux_echecs_ecarte_le_precedent() -> None:
    choix = choisir(dev(1, precedent="moyen", changer=True, echecs_consecutifs=2))
    assert isinstance(choix, Choix)
    assert choix.retenu.modele != "moyen"
    assert ecart(choix, "moyen") is MotifEcart.CHANGEMENT_AGENT


# --- Modèle jamais évalué -------------------------------------------------------------


@pytest.mark.parametrize("complexite", [2, 3])
def test_un_modele_jamais_evalue_n_obtient_que_la_complexite_1(complexite: int) -> None:
    catalogue = (modele("nouveau", niveau=None),)
    assert isinstance(choisir(dev(1), catalogue), Choix)
    resultat = choisir(dev(complexite), catalogue)
    assert isinstance(resultat, AucunCandidat)
    assert ecart(resultat, "nouveau") is MotifEcart.NIVEAU
    assert resultat.inferieurs == ("nouveau",)


def test_niveau_evalue_sur_les_sessions_de_reference() -> None:
    def r(code: str, c: int, ok: bool = True, fmt: bool = True) -> ResultatReference:
        return ResultatReference(code, Role.DEVELOPPEMENT, c, ok, fmt)

    assert niveau_evalue([], Role.DEVELOPPEMENT) == 1
    assert niveau_evalue([r("R01", 1), r("R02", 2)], Role.DEVELOPPEMENT) == 2
    assert niveau_evalue([r("R01", 1), r("R02", 2), r("R03", 3)], Role.DEVELOPPEMENT) == 3
    assert niveau_evalue([r("R01", 1), r("R02", 2, ok=False), r("R03", 3)], Role.DEVELOPPEMENT) == 1
    assert niveau_evalue([r("R01", 1), r("R02", 2, fmt=False)], Role.DEVELOPPEMENT) == 1
    # Un rôle sans référence évaluée reste au niveau 1.
    assert niveau_evalue([r("R01", 1), r("R02", 2)], Role.RECETTE) == 1


def test_niveau_mis_a_jour_par_les_resultats_reels() -> None:
    refs = [ResultatReference(c, Role.DEVELOPPEMENT, n, True) for c, n in (("R01", 1), ("R02", 2))]
    assert (
        niveau_mesure(refs, ResultatsReels(passes=3, premieres_recettes=3), Role.DEVELOPPEMENT) == 2
    )
    bon = ResultatsReels(passes=10, premieres_recettes=10, validees=9)
    assert niveau_mesure(refs, bon, Role.DEVELOPPEMENT) == 3
    mauvais = ResultatsReels(passes=10, premieres_recettes=10, validees=2)
    assert niveau_mesure(refs, mauvais, Role.DEVELOPPEMENT) == 1
    format_ko = ResultatsReels(
        passes=10, comptes_rendus_invalides=4, premieres_recettes=5, validees=5
    )
    assert niveau_mesure(refs, format_ko, Role.DEVELOPPEMENT) == 1


# --- Exclusion et modèle imposé -------------------------------------------------------


def test_un_modele_exclu_n_est_jamais_choisi() -> None:
    choix = choisir(dev(1, exclus=frozenset({"moyen"})))
    assert isinstance(choix, Choix)
    assert choix.retenu.modele != "moyen"
    assert ecart(choix, "moyen") is MotifEcart.EXCLU
    catalogue = (modele("moyen", niveau=2, exclu=True), *CATALOGUE[::2])
    assert ecart(choisir(dev(1), catalogue), "moyen") is MotifEcart.EXCLU


def test_un_modele_retire_n_est_jamais_choisi_et_le_dit() -> None:
    """Session 32 : retiré par son fournisseur, même imposé ; l'escalade l'explique."""
    retire = modele("moyen", niveau=2, retire_le=date(2026, 12, 10))
    choix = choisir(dev(1), (retire, *CATALOGUE[::2]))
    assert isinstance(choix, Choix) and choix.retenu.modele != "moyen"
    assert ecart(choix, "moyen") is MotifEcart.RETIRE
    for demande in (dev(1), dev(1, impose="moyen")):
        aucun = choisir(demande, (retire,))
        assert isinstance(aucun, AucunCandidat)
        assert "« moyen » : retiré par son fournisseur" in aucun.raison
        texte = texte_aucun_candidat(aucun, "03")
        assert "retiré par son fournisseur, constaté le 10/12/2026" in texte.contexte
        assert "Ajouter un autre modèle à un accès existant, puis reprendre" in texte.options
    # L'exclusion du porteur prime : elle reste même si le modèle est retiré.
    les_deux = modele("moyen", exclu=True, retire_le=date(2026, 12, 10))
    assert ecart(choisir(dev(1), (les_deux,)), "moyen") is MotifEcart.EXCLU


def test_sans_tarif_la_passerelle_ne_peut_pas_servir_le_modele() -> None:
    aucun = choisir(dev(1), (modele("nouveau", niveau=None, sans_tarif=True),))
    assert isinstance(aucun, AucunCandidat)
    assert ecart(aucun, "nouveau") is MotifEcart.SANS_TARIF
    assert "tarif" in aucun.raison


def test_modele_ajoute_au_niveau_1_seulement_la_complexite_1() -> None:
    nouveau = modele("nouveau", niveau=None)
    seul = choisir(dev(1), (nouveau,))
    assert isinstance(seul, Choix) and seul.retenu.modele == "nouveau"
    for complexite in (2, 3):
        assert ecart(choisir(dev(complexite), (nouveau, *CATALOGUE)), "nouveau") is (
            MotifEcart.NIVEAU
        )


def test_le_modele_impose_est_retenu_meme_sous_la_complexite() -> None:
    choix = choisir(dev(3, impose="moyen"))
    assert isinstance(choix, Choix)
    assert choix.retenu.modele == "moyen"
    assert ecart(choix, "fort") is MotifEcart.NON_IMPOSE
    assert "Imposé par le porteur" in choix.justification


def test_le_modele_impose_exclu_donne_aucun_candidat() -> None:
    resultat = choisir(dev(1, impose="moyen", exclus=frozenset({"moyen"})))
    assert isinstance(resultat, AucunCandidat)
    assert "imposé" in resultat.raison


def test_le_modele_impose_ne_recette_pas_ce_qu_il_a_developpe() -> None:
    demande = DemandeChoix(
        Role.RECETTE, 1, TypePasse.RECETTE, impose="moyen", developpeurs=frozenset({"moyen"})
    )
    choix = choisir(demande)
    assert isinstance(choix, Choix)
    assert choix.retenu.modele != "moyen"


# --- Budget épuisé (R2 de la recette S-20) --------------------------------------------


def test_quota_epuise_ecarte_les_modeles_de_l_acces() -> None:
    signal = SignalementQuota("cle-a", MAINTENANT)
    choix = choisir(dev(1), contexte=budget(signalements=(signal,)))
    assert isinstance(choix, Choix)
    assert choix.retenu.modele == "autre"
    assert ecart(choix, "moyen") is MotifEcart.QUOTA_EPUISE
    assert ecart(choix, "fort") is MotifEcart.QUOTA_EPUISE


def test_plafond_atteint_ecarte_l_acces_rg07() -> None:
    acces = (
        Acces(
            "cle-a",
            TypeAcces.CLE_API,
            "fournisseur-a",
            frozenset({"fort", "moyen"}),
            plafond_mensuel_eur=Decimal("0.40"),
        ),
        ACCES[1],
    )
    choix = choisir(dev(1), contexte=budget(acces))
    assert isinstance(choix, Choix)
    assert choix.retenu.modele == "autre"
    assert ecart(choix, "moyen") is MotifEcart.BUDGET


def test_budget_du_projet_epuise_donne_aucun_candidat_budget() -> None:
    resultat = choisir(dev(1), contexte=budget(total_eur=Decimal("0.10")))
    assert isinstance(resultat, AucunCandidat)
    assert resultat.budget
    texte = texte_aucun_candidat(resultat, "07")
    assert texte.categorie is CategorieEscalade.BUDGET
    assert texte.options[0].startswith("Relever le budget")


def test_modele_sans_acces_declare_n_est_jamais_choisi() -> None:
    """R2 (S-20) : un quota épuisé ne bloquerait rien pour un modèle hors de tout accès."""
    catalogue = (*CATALOGUE, modele("orphelin"))
    contexte = budget()
    orphelin_seul = choisir(dev(1), (modele("orphelin"),), contexte)
    assert isinstance(orphelin_seul, AucunCandidat)
    assert ecart(orphelin_seul, "orphelin") is MotifEcart.SANS_ACCES
    assert any("Rattacher" in o for o in texte_aucun_candidat(orphelin_seul, "07").options)
    choix = choisir(dev(1), catalogue, contexte)
    assert isinstance(choix, Choix)
    assert ecart(choix, "orphelin") is MotifEcart.SANS_ACCES


def test_les_agents_simules_ne_demandent_pas_d_acces() -> None:
    simule = ModeleCatalogue("simule-dev-a", "simule", "simule", niveaux=TOUS)
    choix = choisir(dev(1), (simule,), ContexteBudget(grille=GRILLE))
    assert isinstance(choix, Choix)
    assert choix.retenu.acces is None


# --- Recette différente du développement (RG-02) --------------------------------------


def recette(*developpeurs: str, complexite: int = 1) -> DemandeChoix:
    return DemandeChoix(
        Role.RECETTE, complexite, TypePasse.RECETTE, developpeurs=frozenset(developpeurs)
    )


def test_la_recette_prend_un_autre_modele_et_un_autre_fournisseur_si_possible() -> None:
    choix = choisir(recette("moyen"))
    assert isinstance(choix, Choix)
    assert choix.retenu.modele == "autre"
    assert ecart(choix, "moyen") is MotifEcart.A_DEVELOPPE
    assert ecart(choix, "fort") is MotifEcart.MEME_FOURNISSEUR
    assert "RG-02" in choix.justification


def test_la_recette_accepte_le_meme_fournisseur_a_defaut() -> None:
    catalogue = CATALOGUE[:2]
    choix = choisir(recette("moyen"), catalogue)
    assert isinstance(choix, Choix)
    assert choix.retenu.modele == "fort"


def test_la_recette_est_de_niveau_au_moins_egal_au_developpeur() -> None:
    catalogue = (modele("fort"), modele("moyen", niveau=2))
    resultat = choisir(recette("fort"), catalogue)
    assert isinstance(resultat, AucunCandidat)
    assert ecart(resultat, "moyen") is MotifEcart.NIVEAU_DEVELOPPEUR


def test_un_seul_modele_disponible_pour_la_recette_escalade() -> None:
    """Essai négatif de la recette : un seul fournisseur, une recette → escalade."""
    resultat = choisir(recette("fort"), (modele("fort"),))
    assert isinstance(resultat, AucunCandidat)
    assert "RG-02" in resultat.raison
    texte = texte_aucun_candidat(resultat, "07")
    assert texte.categorie is CategorieEscalade.TECHNIQUE
    assert any("Ajouter une clé" in o for o in texte.options)


def test_la_recette_ecarte_le_meme_modele_sous_un_autre_nom() -> None:
    """L6-1 : « moyen » et « fort » désignent le même modèle réel ; « autre » reste permis."""
    memes = (
        modele("moyen", autres_noms=frozenset({"fort", "moyen-latest"})),
        modele("fort", autres_noms=frozenset({"moyen", "moyen-latest"})),
    )
    choix = choisir(recette("moyen"), (*memes, CATALOGUE[2]))
    assert isinstance(choix, Choix) and choix.retenu.modele == "autre"
    detail = next(e.detail for e in choix.ecartes if e.modele == "fort")
    assert ecart(choix, "fort") is MotifEcart.A_DEVELOPPE
    assert detail == "même modèle que « moyen », qui a développé ou corrigé la session (RG-02)"

    seuls = choisir(recette("moyen"), memes)
    assert isinstance(seuls, AucunCandidat) and "RG-02" in seuls.raison
    # Le nom qui a développé n'est plus au catalogue : son modèle reste reconnu.
    assert isinstance(choisir(recette("moyen-latest"), memes), AucunCandidat)


def test_autre_nom_impose_ne_vaut_pas_pour_la_recette() -> None:
    catalogue = (
        modele("moyen"),
        modele("fort", autres_noms=frozenset({"moyen"})),
        CATALOGUE[2],
    )
    demande = replace(recette("moyen"), impose="fort")
    choix = choisir(demande, catalogue)
    assert isinstance(choix, Choix) and choix.retenu.modele == "autre"


def test_nom_passe_a_une_autre_version_depuis_le_developpement() -> None:
    """« moyen » désignait « fort » au développement ; il ne le déclare plus aujourd'hui."""
    demande = replace(recette("moyen"), memes_modeles=frozenset({"fort"}))
    choix = choisir(demande)
    assert isinstance(choix, Choix) and choix.retenu.modele == "autre"
    assert ecart(choix, "fort") is MotifEcart.A_DEVELOPPE


# --- Aucun candidat, planification, déterminisme --------------------------------------


def test_catalogue_vide() -> None:
    resultat = choisir(dev(1), ())
    assert isinstance(resultat, AucunCandidat)
    assert "vide" in resultat.raison
    assert "Le catalogue est vide" in texte_aucun_candidat(resultat, "01").contexte


def test_aucun_modele_assez_fort_propose_un_niveau_inferieur() -> None:
    resultat = choisir(dev(3), (modele("moyen", niveau=2),))
    assert isinstance(resultat, AucunCandidat)
    options = texte_aucun_candidat(resultat, "07").options
    assert any("niveau inférieur" in o and "moyen" in o for o in options)


def test_la_planification_prend_le_meilleur_niveau() -> None:
    demande = DemandeChoix(Role.PLANIFICATION, 1)
    choix = choisir(demande)
    assert isinstance(choix, Choix)
    assert choix.retenu.niveau == 3
    assert ecart(choix, "moyen") is MotifEcart.MOINS_BON_NIVEAU
    assert "meilleur niveau" in choix.justification


def test_contexte_et_outils_requis() -> None:
    catalogue = (
        modele("moyen", niveau=2, contexte_max=8000),
        modele("fort", contexte_max=200000, appel_outils=False),
        modele("autre", fournisseur="fournisseur-b", contexte_max=200000),
    )
    choix = choisir(dev(1, contexte_requis=100000, outils_requis=True), catalogue)
    assert isinstance(choix, Choix)
    assert choix.retenu.modele == "autre"
    assert ecart(choix, "moyen") is MotifEcart.CONTEXTE
    assert ecart(choix, "fort") is MotifEcart.OUTILS


def test_le_choix_ne_depend_pas_de_l_ordre_du_catalogue() -> None:
    a = choisir(dev(1), CATALOGUE)
    b = choisir(dev(1), tuple(reversed(CATALOGUE)))
    assert isinstance(a, Choix) and isinstance(b, Choix)
    assert a == b


def test_role_de() -> None:
    assert role_de(TypePasse.RECETTE) is Role.RECETTE
    assert role_de(TypePasse.CORRECTION) is Role.DEVELOPPEMENT
    assert role_de(TypePasse.MISE_A_JOUR) is Role.DEVELOPPEMENT


def test_justification_lisible() -> None:
    choix = choisir(dev(1))
    assert isinstance(choix, Choix)
    texte = choix.justification
    assert texte.startswith("Modèle retenu : moyen")
    assert "Coût attendu par session validée" in texte
    assert "pas encore mesuré" in texte
    assert "Accès consommé : cle-a." in texte


# --- Même modèle servi par deux accès (D1 de la recette n° 1) ---------------------------

STUDIO = Acces(
    "studio",
    TypeAcces.CLE_API,
    "mistral",
    frozenset({"devstral"}),
    plafond_mensuel_eur=Decimal(100),
)
VIBE = Acces("vibe-abo", TypeAcces.ABONNEMENT, "mistral", frozenset({"devstral"}))
DEUX_ENTREES = (
    ModeleCatalogue("devstral", "vibe", "mistral", niveaux=TOUS),
    ModeleCatalogue("devstral", "moteur_neutre", "mistral", niveaux=TOUS),
)


@pytest.mark.parametrize("ordre", [(STUDIO, VIBE), (VIBE, STUDIO)])
def test_meme_modele_sur_deux_acces_quota_epuise_bascule_sur_l_autre(
    ordre: tuple[Acces, Acces],
) -> None:
    """L'accès épuisé est celui du couple (accès, modèle), quel que soit l'ordre des accès."""
    contexte = budget(ordre, (SignalementQuota("vibe-abo", MAINTENANT),))
    for catalogue in (DEUX_ENTREES, tuple(reversed(DEUX_ENTREES))):
        choix = choisir(dev(1), catalogue, contexte)
        assert isinstance(choix, Choix)
        assert (choix.retenu.adaptateur, choix.retenu.acces) == ("moteur_neutre", "studio")
        [ecarte] = [e for e in choix.ecartes if e.adaptateur == "vibe"]
        assert ecarte.motif is MotifEcart.QUOTA_EPUISE
        assert "devstral par vibe (quota de l'accès « vibe-abo » épuisé)" in choix.justification


@pytest.mark.parametrize("ordre", [(STUDIO, VIBE), (VIBE, STUDIO)])
def test_meme_modele_sur_deux_acces_chaque_entree_garde_son_acces(
    ordre: tuple[Acces, Acces],
) -> None:
    choix = choisir(dev(1), DEUX_ENTREES, budget(ordre))
    assert isinstance(choix, Choix)
    assert {(c.adaptateur, c.acces) for c in choix.candidats} == {
        ("moteur_neutre", "studio"),
        ("vibe", "vibe-abo"),
    }


def test_meme_modele_sur_deux_acces_tous_deux_epuises() -> None:
    signaux = (SignalementQuota("vibe-abo", MAINTENANT),)
    acces = (
        Acces(
            "studio",
            TypeAcces.CLE_API,
            "mistral",
            frozenset({"devstral"}),
            plafond_mensuel_eur=Decimal(0),
        ),
        VIBE,
    )
    resultat = choisir(dev(1), DEUX_ENTREES, budget(acces, signaux))
    assert isinstance(resultat, AucunCandidat)
    assert resultat.budget
    assert {(e.adaptateur, e.motif) for e in resultat.ecartes} == {
        ("vibe", MotifEcart.QUOTA_EPUISE),
        ("moteur_neutre", MotifEcart.BUDGET),
    }
    assert "- devstral par vibe :" in texte_aucun_candidat(resultat, "07").contexte


def test_type_d_acces_du_catalogue_prime_sur_l_adaptateur() -> None:
    entree = ModeleCatalogue(
        "devstral", "autre", "mistral", niveaux=TOUS, type_acces=TypeAcces.CLE_API
    )
    assert entree.type_acces_retenu is TypeAcces.CLE_API
    assert ModeleCatalogue("x", "vibe", "mistral").type_acces_retenu is TypeAcces.ABONNEMENT
    assert ModeleCatalogue("x", "simule", "simule").type_acces_retenu is None
    choix = choisir(dev(1), (entree,), budget((STUDIO, VIBE)))
    assert isinstance(choix, Choix) and choix.retenu.acces == "studio"


def test_justification_seul_candidat() -> None:
    """R-2 de la recette n° 1 : « seul candidat », pas « le plus bas des 1 candidat(s) »."""
    choix = choisir(dev(3, exclus=frozenset({"fort"})))
    assert isinstance(choix, Choix)
    assert "seul candidat." in choix.justification
    assert "candidat(s)" not in choix.justification
    plusieurs = choisir(dev(1))
    assert isinstance(plusieurs, Choix)
    assert f"le plus bas des {len(plusieurs.candidats)} candidats." in plusieurs.justification


def test_egalite_de_niveau_et_de_cout_n_est_pas_plus_cher() -> None:
    """D-P3-2 : modèles jamais évalués, même niveau et même coût attendu. Le départage est
    l'ordre alphabétique : il est dit comme tel, et non présenté comme un écart de coût ;
    la justification cite tous les ex æquo."""
    grille = GrilleTarifaire(date=date(2026, 12, 14), cout_defaut_passe_eur=Decimal("1.00"))
    acces = (
        Acces(
            "cle",
            TypeAcces.CLE_API,
            "fournisseur-a",
            frozenset({"zeta", "alpha", "mu"}),
            plafond_mensuel_eur=Decimal("100"),
        ),
    )
    catalogue = tuple(modele(nom, niveau=None) for nom in ("zeta", "alpha", "mu"))
    contexte = ContexteBudget(
        acces=acces,
        enveloppes=enveloppes(PlafondsProjet(acces=acces), (), MAINTENANT, PARIS),
        grille=grille,
    )
    choix = choisir(dev(1), catalogue, contexte)
    assert isinstance(choix, Choix)
    assert choix.retenu.modele == "alpha"
    assert ecart(choix, "zeta") is MotifEcart.EGALITE
    assert ecart(choix, "mu") is MotifEcart.EGALITE
    assert not any(e.motif is MotifEcart.PLUS_CHER for e in choix.ecartes)
    assert "à égalité avec d'autres." in choix.justification
    assert (
        "Même niveau et même coût attendu pour mu, zeta : alpha est retenu, premier dans l'ordre "
        "alphabétique." in choix.justification
    )


def test_meme_cout_niveau_plus_faible_n_est_pas_plus_cher() -> None:
    """R3 (recette n° 2 de #35) : à coût attendu égal, le niveau le plus fort est retenu ;
    l'autre est écarté pour son niveau, et non présenté sous « Plus chers »."""
    grille = GrilleTarifaire(date=date(2026, 12, 14), cout_defaut_passe_eur=Decimal("1.00"))
    acces = (
        Acces(
            "cle",
            TypeAcces.CLE_API,
            "fournisseur-a",
            frozenset({"fort", "faible"}),
            plafond_mensuel_eur=Decimal("100"),
        ),
    )
    catalogue = (modele("faible", niveau=2), modele("fort", niveau=3))
    contexte = ContexteBudget(
        acces=acces,
        enveloppes=enveloppes(PlafondsProjet(acces=acces), (), MAINTENANT, PARIS),
        grille=grille,
    )
    choix = choisir(dev(1), catalogue, contexte)
    assert isinstance(choix, Choix)
    [faible] = [c for c in choix.candidats if c.modele == "faible"]
    assert faible.cout_attendu_eur == choix.retenu.cout_attendu_eur
    assert choix.retenu.modele == "fort"
    assert ecart(choix, "faible") is MotifEcart.MOINS_BON_NIVEAU
    assert "Plus chers" not in choix.justification
    assert "Écartés : faible (même coût attendu (" in choix.justification
    assert "niveau 2 < 3)." in choix.justification


def test_planification_egalite_citee_dans_la_justification() -> None:
    demande = DemandeChoix(Role.PLANIFICATION, 1, TypePasse.PLANIFICATION)
    catalogue = (modele("plan-b"), modele("plan-a"))
    acces = (
        Acces(
            "cle",
            TypeAcces.CLE_API,
            "fournisseur-a",
            frozenset({"plan-a", "plan-b"}),
            plafond_mensuel_eur=Decimal("100"),
        ),
    )
    choix = choisir(demande, catalogue, budget(acces))
    assert isinstance(choix, Choix)
    assert choix.retenu.modele == "plan-a"
    assert ecart(choix, "plan-b") is MotifEcart.EGALITE
    assert (
        "Même niveau et même coût attendu pour plan-b : plan-a est retenu, premier dans l'ordre "
        "alphabétique." in choix.justification
    )


# --- Passe 4 du pilote réel : catalogue jamais évalué (D-P4-4) et abonnements (D-P3-2) ------

JAMAIS_EVALUES = (
    modele("fort", niveau=None, evalue=False),
    modele("moyen", niveau=None, evalue=False),
    modele("autre", fournisseur="fournisseur-b", niveau=None, evalue=False),
)


def test_catalogue_jamais_evalue_dit_la_vraie_cause() -> None:
    resultat = choisir(dev(1, echecs_consecutifs=2, changer=True, precedent="fort"), JAMAIS_EVALUES)
    assert isinstance(resultat, AucunCandidat)
    texte = texte_aucun_candidat(resultat, "01")
    assert "complexité relevée de 1 à 2 après 2 échecs consécutifs" in texte.contexte
    assert "jamais évalué" in texte.contexte
    assert any(o.startswith(OPTION_NIVEAU_INFERIEUR) for o in texte.options)


def test_niveau_inferieur_accepte_leve_les_seules_conditions_de_niveau() -> None:
    demande = dev(
        2, echecs_consecutifs=2, changer=True, precedent="fort", niveau_inferieur_accepte=True
    )
    choix = choisir(demande, JAMAIS_EVALUES)
    assert isinstance(choix, Choix)
    assert ecart(choix, "fort") is MotifEcart.CHANGEMENT_AGENT  # RG-06 reste entière
    assert "accepté par le porteur pour cette session" in choix.justification


def test_niveau_inferieur_accepte_prend_le_meilleur_niveau_disponible() -> None:
    catalogue = (modele("moyen", niveau=1), modele("fort", niveau=2))
    choix = choisir(dev(3, niveau_inferieur_accepte=True), catalogue)
    assert isinstance(choix, Choix)
    assert choix.retenu.modele == "fort"
    assert ecart(choix, "moyen") is MotifEcart.MOINS_BON_NIVEAU


def test_niveau_inferieur_accepte_ne_leve_ni_rg02_ni_l_exclusion() -> None:
    demande = DemandeChoix(
        Role.RECETTE,
        1,
        TypePasse.RECETTE,
        developpeurs=frozenset({"fort"}),
        exclus=frozenset({"moyen", "autre"}),
        niveau_inferieur_accepte=True,
    )
    assert isinstance(choisir(demande), AucunCandidat)


def test_recette_d_un_niveau_inferieur_au_developpeur() -> None:
    catalogue = (modele("fort", niveau=2), modele("autre", "fournisseur-b", niveau=1))
    refus = choisir(recette("fort"), catalogue)
    assert isinstance(refus, AucunCandidat)
    assert "au moins le niveau du développeur" in refus.raison
    accepte = DemandeChoix(
        Role.RECETTE,
        1,
        TypePasse.RECETTE,
        developpeurs=frozenset({"fort"}),
        niveau_inferieur_accepte=True,
    )
    choix = choisir(accepte, catalogue)
    assert isinstance(choix, Choix) and choix.retenu.modele == "autre"


@pytest.mark.parametrize(
    ("decision", "attendu"),
    [
        (f"Option B : {OPTION_NIVEAU_INFERIEUR} : moyen, autre", True),
        (f"Option A : {OPTION_NIVEAU_INFERIEUR} : moyen\n\nVas-y.", True),
        ("Option C : Laisser la session bloquée", False),
        (f"Option C : Laisser bloquée ({OPTION_NIVEAU_INFERIEUR})", False),
        (OPTION_NIVEAU_INFERIEUR, False),
        ("", False),
    ],
)
def test_option_niveau_inferieur_reconnue(decision: str, attendu: bool) -> None:
    assert niveau_inferieur_accepte(decision) is attendu


@pytest.mark.parametrize("type_passe", [TypePasse.DEVELOPPEMENT, TypePasse.RECETTE])
def test_une_passe_sur_abonnement_a_zero_euro_ne_rend_pas_les_autres_plus_chers(
    type_passe: TypePasse,
) -> None:
    """D-P3-2 en développement et en recette : après une première passe à 0 € sur abonnement,
    les autres abonnements, jamais utilisés, restent à égalité et non « plus chers »."""
    noms = ("abo-a", "abo-b", "abo-c")
    acces = tuple(Acces(f"acces-{n}", TypeAcces.ABONNEMENT, n, frozenset({n})) for n in noms)
    catalogue = tuple(ModeleCatalogue(n, "claude_code", n) for n in noms)
    contexte = ContexteBudget(
        acces=acces,
        enveloppes=enveloppes(PlafondsProjet(acces=acces), (), MAINTENANT, PARIS),
        grille=GRILLE,
        historique=(CoutPasse(type_passe, "abo-b", Decimal(0)),),
    )
    role = Role.RECETTE if type_passe is TypePasse.RECETTE else Role.DEVELOPPEMENT
    choix = choisir(DemandeChoix(role, 1, type_passe), catalogue, contexte)
    assert isinstance(choix, Choix)
    assert choix.retenu.modele == "abo-a"
    assert {e.motif for e in choix.ecartes} == {MotifEcart.EGALITE}
    assert "Plus chers" not in choix.justification


# --- Décision pour tout le projet (D-P5-4), options qui font ce qu'elles disent (D-P5-1) ---


def test_accord_du_projet_leve_les_memes_conditions_que_celui_de_la_session() -> None:
    faibles = (modele("fort", niveau=1), modele("autre", "fournisseur-b", niveau=1))
    refus = choisir(dev(2), faibles)
    assert isinstance(refus, AucunCandidat)  # aucun abaissement sans accord
    session = choisir(dev(2, niveau_inferieur_accepte=True), faibles)
    projet = choisir(dev(2, niveau_inferieur_projet=True), faibles)
    assert isinstance(session, Choix) and isinstance(projet, Choix)
    assert projet.retenu.modele == session.retenu.modele
    assert "accepté par le porteur pour cette session" in session.justification
    assert "accepté par le porteur pour tout le projet" in projet.justification
    # RG-02 reste entière : un recetteur ne recette pas ce qu'il a développé.
    recetteur = DemandeChoix(
        role=Role.RECETTE,
        complexite=2,
        type_passe=TypePasse.RECETTE,
        developpeurs=frozenset({"fort", "autre"}),
        niveau_inferieur_projet=True,
    )
    assert isinstance(choisir(recetteur, faibles), AucunCandidat)


def test_accord_du_projet_inutile_ne_change_ni_le_choix_ni_le_texte() -> None:
    sans, avec = choisir(dev(2)), choisir(dev(2, niveau_inferieur_projet=True))
    assert isinstance(sans, Choix) and isinstance(avec, Choix)
    assert avec.retenu == sans.retenu and avec.justification == sans.justification


def test_les_validations_ne_font_pas_monter_un_recetteur() -> None:
    """Cinq « validée » ne prouvent pas qu'un recetteur est bon (D-P5-4)."""
    reels = ResultatsReels(passes=20, premieres_recettes=20, validees=20)
    assert niveau_mesure((), reels, Role.RECETTE) == 1
    assert niveau_mesure((), reels, Role.DEVELOPPEMENT) == 2


def test_escalade_garde_ses_options_de_decision_avec_tous_les_remedes() -> None:
    """Budget, exclusion et accès manquant à la fois : quatre options au plus, « laisser »
    jamais coupée, et chaque remède dit qu'il se fait avant la reprise."""
    resultat = choisir(
        dev(2),
        (
            modele("moyen", niveau=1),
            modele("fort", exclu=True),
            modele("orphelin"),
            modele("autre", "fournisseur-b"),
        ),
        budget(signalements=(SignalementQuota("cle-b", MAINTENANT),)),
    )
    assert isinstance(resultat, AucunCandidat)
    options = texte_aucun_candidat(resultat, "05").options
    assert len(options) == 4
    assert options[1].startswith(OPTION_NIVEAU_INFERIEUR)
    assert options[2].startswith(OPTION_NIVEAU_PROJET)
    assert options[3] == OPTION_LAISSER_BLOQUEE
    for remede in ("Relever le budget", "clé d'API", "modèle exclu", "accès déclaré"):
        assert remede in options[0]
    assert options[0].endswith(", puis reprendre")


@pytest.mark.parametrize(
    ("decision", "projet", "session"),
    [
        (f"Option C : {OPTION_NIVEAU_PROJET} : révocable dans Réglages", True, False),
        (f"Option B : {OPTION_NIVEAU_INFERIEUR} : fort", False, True),
        (f"Option A : Autre — {OPTION_NIVEAU_PROJET}", False, False),
        (OPTION_NIVEAU_PROJET, False, False),
    ],
)
def test_portee_de_l_accord_lue_dans_la_seule_option(
    decision: str, projet: bool, session: bool
) -> None:
    assert niveau_projet_accepte(decision) is projet
    assert niveau_inferieur_accepte(decision) is session


def test_un_taux_de_validation_plus_faible_n_est_pas_un_prix_plus_eleve() -> None:
    """D-P3-2 en développement (20:29 du pilote) : après une première session validée, seul le
    taux change ; les autres modèles ne sont pas « plus chers »."""
    acces = tuple(Acces(f"acces-{n}", TypeAcces.ABONNEMENT, n, frozenset({n})) for n in "ab")
    catalogue = (
        ModeleCatalogue("a", "claude_code", "a"),
        ModeleCatalogue("b", "claude_code", "b", taux_validation=Decimal(1)),
    )
    contexte = ContexteBudget(
        acces=acces,
        enveloppes=enveloppes(PlafondsProjet(acces=acces), (), MAINTENANT, PARIS),
        grille=GRILLE,
    )
    choix = choisir(
        DemandeChoix(Role.DEVELOPPEMENT, 1, TypePasse.DEVELOPPEMENT), catalogue, contexte
    )
    assert isinstance(choix, Choix) and choix.retenu.modele == "b"
    assert ecart(choix, "a") is MotifEcart.MOINS_FIABLE
    assert "Plus chers" not in choix.justification
    assert "(par défaut, pas encore mesuré) contre" in choix.justification
