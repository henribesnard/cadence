"""Chaque ligne de la table des transitions a son test nommé (critère : 100 % des transitions).

Le test `test_transition[<nom de la ligne>]` construit une session et un événement,
vérifie que c'est bien cette ligne qui s'applique, l'état suivant et les actions rendues.
`test_toutes_les_transitions_ont_un_cas` garantit qu'aucune ligne n'est oubliée.
"""

from collections.abc import Callable
from dataclasses import dataclass, field

import pytest

from aides.domaine import (
    creneau,
    en_developpement,
    en_recette,
    fin_passe,
    fusion,
    session,
    verdict,
)
from cadence.domaine.etats.actions import (
    Action,
    ArreterPasse,
    ConsignerDecision,
    CreerEscalade,
    EnregistrerSuitesProposees,
    EscaladerAlerteSecurite,
    EscaladerAucunModele,
    EscaladerDemandeAgent,
    Fusionner,
    InvaliderRecette,
    LancerPasse,
    PasserPrPrete,
    RelacherDependantes,
    RelancerPasse,
    VerifierConditionsFusion,
)
from cadence.domaine.etats.evenements import (
    Abandon,
    AucunModele,
    BlocageDemande,
    DelaiDepasse,
    DependancesEvaluees,
    Evenement,
    PasseEchouee,
    ReponseHumaine,
    VerdictPerime,
)
from cadence.domaine.etats.gardes import MotifInvalidation
from cadence.domaine.etats.modele import (
    CategorieEscalade,
    Etat,
    EtatCompteRendu,
    Session,
    TransitionInterdite,
    TypePasse,
    Verdict,
)
from cadence.domaine.etats.table import TABLE, TRANSITION_LAISSEE_BLOQUEE, appliquer

ESC_TECHNIQUE = CreerEscalade(
    CategorieEscalade.TECHNIQUE, "RG-06 : trois échecs techniques consécutifs"
)
ESC_PLAFOND = CreerEscalade(
    CategorieEscalade.PLAFOND_PASSES, "RG-05 : plafond de recettes refusées atteint"
)
ESC_PLAN = CreerEscalade(CategorieEscalade.VALIDATION_PLAN, "changement de spécification")

DEV, REC, COR, FUS = (
    Etat.EN_DEVELOPPEMENT,
    Etat.EN_RECETTE,
    Etat.A_CORRIGER,
    Etat.A_FUSIONNER,
)


@dataclass(frozen=True)
class Cas:
    nom: str
    depart: Session
    evenement: Evenement
    etat: Etat
    actions: tuple[Action, ...] = ()
    controle: Callable[[Session], bool] = field(default=lambda _s: True)


def _bloquee(avant: Etat, **champs: object) -> Session:
    return session(Etat.BLOQUEE, etat_avant_blocage=avant, **champs)


CAS: list[Cas] = [
    # --- PLANIFIEE (RG-01) ---
    Cas(
        "PLANIFIEE/DependancesEvaluees/satisfaites",
        session(Etat.PLANIFIEE),
        DependancesEvaluees((Etat.FUSIONNEE, Etat.FUSIONNEE), (True,)),
        Etat.PRETE,
    ),
    Cas(
        "PLANIFIEE/DependancesEvaluees/non-satisfaites",
        session(Etat.PLANIFIEE),
        DependancesEvaluees((Etat.FUSIONNEE, Etat.EN_RECETTE), (True,)),
        Etat.PLANIFIEE,
    ),
    Cas("PLANIFIEE/Abandon/abandon", session(Etat.PLANIFIEE), Abandon(), Etat.ABANDONNEE),
    Cas(
        "PLANIFIEE/BlocageDemande/blocage",
        session(Etat.PLANIFIEE),
        BlocageDemande("spec"),
        Etat.BLOQUEE,
        (ESC_PLAN,),
        lambda s: s.etat_avant_blocage is Etat.PLANIFIEE,
    ),
    # --- PRETE ---
    Cas(
        "PRETE/CreneauLibre/lancement",
        session(Etat.PRETE),
        creneau(),
        DEV,
        (LancerPasse(TypePasse.DEVELOPPEMENT),),
        lambda s: s.passe_en_cours is TypePasse.DEVELOPPEMENT,
    ),
    Cas(
        "PRETE/CreneauLibre/lancement-refuse",
        session(Etat.PRETE),
        creneau(budget="5"),
        Etat.PRETE,
    ),
    Cas("PRETE/Abandon/abandon", session(Etat.PRETE), Abandon(), Etat.ABANDONNEE),
    Cas(
        "PRETE/BlocageDemande/blocage",
        session(Etat.PRETE),
        BlocageDemande("spec"),
        Etat.BLOQUEE,
        (ESC_PLAN,),
    ),
    # --- EN_DEVELOPPEMENT, passe en cours ---
    Cas(
        "EN_DEVELOPPEMENT/PasseTerminee/alerte-securite",
        en_developpement(),
        fin_passe(alerte_securite="secret détecté", controles_en_echec=("secrets",)),
        Etat.BLOQUEE,
        (EscaladerAlerteSecurite(),),
        lambda s: s.etat_avant_blocage is DEV and s.passe_en_cours is None,
    ),
    Cas(
        "EN_DEVELOPPEMENT/PasseTerminee/agent-bloque",
        en_developpement(),
        fin_passe(compte_rendu=EtatCompteRendu.BLOQUEE),
        Etat.BLOQUEE,
        (EscaladerDemandeAgent(),),
        lambda s: s.etat_avant_blocage is DEV and s.passe_en_cours is None,
    ),
    Cas(
        "EN_DEVELOPPEMENT/PasseTerminee/vers-recette",
        en_developpement(echecs_consecutifs=1),
        fin_passe(),
        REC,
        (PasserPrPrete(),),
        lambda s: s.echecs_consecutifs == 0 and s.passe_en_cours is None,
    ),
    Cas(
        "EN_DEVELOPPEMENT/PasseTerminee/mise-a-jour-sans-code",
        en_developpement(TypePasse.MISE_A_JOUR),
        fin_passe(code_modifie_hors_resolution=False),
        FUS,
        (VerifierConditionsFusion(),),
    ),
    Cas(
        "EN_DEVELOPPEMENT/PasseTerminee/echec-relance",
        en_developpement(),
        fin_passe(ci_verte=False),
        DEV,
        (),
        lambda s: s.echecs_consecutifs == 1 and s.passe_en_cours is None,
    ),
    Cas(
        "EN_DEVELOPPEMENT/PasseTerminee/echec-escalade",
        en_developpement(echecs_consecutifs=2),
        fin_passe(rapport_present=False),
        Etat.BLOQUEE,
        (ESC_TECHNIQUE,),
        lambda s: s.echecs_consecutifs == 3 and s.etat_avant_blocage is DEV,
    ),
    Cas(
        "EN_DEVELOPPEMENT/PasseEchouee/echec-relance",
        en_developpement(),
        PasseEchouee("plantage"),
        DEV,
        (),
        lambda s: s.echecs_consecutifs == 1,
    ),
    Cas(
        "EN_DEVELOPPEMENT/PasseEchouee/echec-escalade",
        en_developpement(echecs_consecutifs=2),
        PasseEchouee("plantage"),
        Etat.BLOQUEE,
        (ESC_TECHNIQUE,),
    ),
    Cas(
        "EN_DEVELOPPEMENT/DelaiDepasse/echec-relance",
        en_developpement(echecs_consecutifs=1),
        DelaiDepasse(),
        DEV,
        (ArreterPasse(),),
        lambda s: s.echecs_consecutifs == 2,
    ),
    Cas(
        "EN_DEVELOPPEMENT/DelaiDepasse/echec-escalade",
        en_developpement(echecs_consecutifs=2),
        DelaiDepasse(),
        Etat.BLOQUEE,
        (ArreterPasse(), ESC_TECHNIQUE),
    ),
    # --- EN_DEVELOPPEMENT, en attente de lancement ---
    Cas(
        "EN_DEVELOPPEMENT/CreneauLibre/mise-a-jour",
        session(DEV, derniere_passe=TypePasse.MISE_A_JOUR),
        creneau(),
        DEV,
        (LancerPasse(TypePasse.MISE_A_JOUR),),
        lambda s: s.passe_en_cours is TypePasse.MISE_A_JOUR,
    ),
    Cas(
        "EN_DEVELOPPEMENT/CreneauLibre/relance",
        session(DEV, derniere_passe=TypePasse.CORRECTION, echecs_consecutifs=1),
        creneau(),
        DEV,
        (RelancerPasse(changer_agent=False),),
        lambda s: s.passe_en_cours is TypePasse.CORRECTION,
    ),
    Cas(
        "EN_DEVELOPPEMENT/CreneauLibre/relance-autre-agent",
        session(DEV, derniere_passe=TypePasse.DEVELOPPEMENT, echecs_consecutifs=2),
        creneau(),
        DEV,
        (RelancerPasse(changer_agent=True),),
    ),
    Cas(
        "EN_DEVELOPPEMENT/CreneauLibre/lancement-refuse",
        session(DEV, derniere_passe=TypePasse.DEVELOPPEMENT, echecs_consecutifs=1),
        creneau(arret=True),
        DEV,
    ),
    Cas(
        "EN_DEVELOPPEMENT/Abandon/passe-en-cours",
        en_developpement(),
        Abandon(),
        Etat.ABANDONNEE,
        (ArreterPasse(),),
    ),
    Cas(
        "EN_DEVELOPPEMENT/Abandon/sans-passe",
        session(DEV, echecs_consecutifs=1),
        Abandon(),
        Etat.ABANDONNEE,
    ),
    Cas(
        "EN_DEVELOPPEMENT/BlocageDemande/passe-en-cours",
        en_developpement(),
        BlocageDemande("spec"),
        Etat.BLOQUEE,
        (ArreterPasse(), ESC_PLAN),
    ),
    Cas(
        "EN_DEVELOPPEMENT/BlocageDemande/sans-passe",
        session(DEV, echecs_consecutifs=1),
        BlocageDemande("spec"),
        Etat.BLOQUEE,
        (ESC_PLAN,),
    ),
    # --- EN_RECETTE, recette en cours (RG-02, RG-03, RG-05) ---
    Cas(
        "EN_RECETTE/VerdictRendu/invalide-rg02",
        en_recette(),
        verdict(agent_recette="agent-dev"),
        REC,
        (InvaliderRecette(MotifInvalidation.AGENT_NON_DISTINCT.value),),
        lambda s: s.passe_en_cours is None,
    ),
    Cas(
        "EN_RECETTE/VerdictRendu/invalide-rg03",
        en_recette(),
        verdict(fichiers_modifies=("rapports/04-machine-etats.recette.md", "src/a.py")),
        REC,
        (InvaliderRecette(MotifInvalidation.COMMIT_HORS_RAPPORT.value),),
    ),
    Cas(
        "EN_RECETTE/VerdictRendu/invalide-incoherent",
        en_recette(),
        verdict(criteres_bloquants_en_echec=1),
        REC,
        (InvaliderRecette(MotifInvalidation.VERDICT_INCOHERENT.value),),
    ),
    Cas(
        "EN_RECETTE/VerdictRendu/validee",
        en_recette(),
        verdict(),
        FUS,
        (VerifierConditionsFusion(),),
    ),
    Cas(
        "EN_RECETTE/VerdictRendu/validee-avec-reserves",
        en_recette(),
        verdict(Verdict.VALIDEE_AVEC_RESERVES),
        FUS,
        (EnregistrerSuitesProposees(), VerifierConditionsFusion()),
    ),
    Cas(
        "EN_RECETTE/VerdictRendu/refusee",
        en_recette(nb_recettes_refusees=1),
        verdict(Verdict.REFUSEE, criteres_bloquants_en_echec=2),
        COR,
        (),
        lambda s: s.nb_recettes_refusees == 2,
    ),
    Cas(
        "EN_RECETTE/VerdictRendu/refusee-plafond",
        en_recette(nb_recettes_refusees=2),
        verdict(Verdict.REFUSEE),
        Etat.BLOQUEE,
        (ESC_PLAFOND,),
        lambda s: s.nb_recettes_refusees == 3 and s.etat_avant_blocage is COR,
    ),
    Cas(
        "EN_RECETTE/PasseEchouee/echec-relance",
        en_recette(),
        PasseEchouee("plantage"),
        REC,
        (),
        lambda s: s.echecs_consecutifs == 1,
    ),
    Cas(
        "EN_RECETTE/PasseEchouee/echec-escalade",
        en_recette(echecs_consecutifs=2),
        PasseEchouee("plantage"),
        Etat.BLOQUEE,
        (ESC_TECHNIQUE,),
        lambda s: s.etat_avant_blocage is REC,
    ),
    Cas(
        "EN_RECETTE/DelaiDepasse/echec-relance",
        en_recette(),
        DelaiDepasse(),
        REC,
        (ArreterPasse(),),
    ),
    Cas(
        "EN_RECETTE/DelaiDepasse/echec-escalade",
        en_recette(echecs_consecutifs=2),
        DelaiDepasse(),
        Etat.BLOQUEE,
        (ArreterPasse(), ESC_TECHNIQUE),
    ),
    # --- EN_RECETTE, en attente de lancement ---
    Cas(
        "EN_RECETTE/CreneauLibre/recette",
        session(REC, derniere_passe=TypePasse.DEVELOPPEMENT),
        creneau(),
        REC,
        (LancerPasse(TypePasse.RECETTE),),
        lambda s: s.passe_en_cours is TypePasse.RECETTE,
    ),
    Cas(
        "EN_RECETTE/CreneauLibre/relance",
        session(REC, derniere_passe=TypePasse.RECETTE, echecs_consecutifs=1),
        creneau(),
        REC,
        (RelancerPasse(changer_agent=False),),
    ),
    Cas(
        "EN_RECETTE/CreneauLibre/relance-autre-agent",
        session(REC, derniere_passe=TypePasse.RECETTE, echecs_consecutifs=2),
        creneau(),
        REC,
        (RelancerPasse(changer_agent=True),),
    ),
    Cas(
        "EN_RECETTE/CreneauLibre/lancement-refuse",
        session(REC),
        creneau(ci_main_verte=False),
        REC,
    ),
    Cas(
        "EN_RECETTE/Abandon/passe-en-cours",
        en_recette(),
        Abandon(),
        Etat.ABANDONNEE,
        (ArreterPasse(),),
    ),
    Cas("EN_RECETTE/Abandon/sans-passe", session(REC), Abandon(), Etat.ABANDONNEE),
    Cas(
        "EN_RECETTE/BlocageDemande/passe-en-cours",
        en_recette(),
        BlocageDemande("spec"),
        Etat.BLOQUEE,
        (ArreterPasse(), ESC_PLAN),
    ),
    Cas(
        "EN_RECETTE/BlocageDemande/sans-passe",
        session(REC),
        BlocageDemande("spec"),
        Etat.BLOQUEE,
        (ESC_PLAN,),
    ),
    Cas(
        "EN_RECETTE/PasseTerminee/agent-bloque",
        session(REC, passe_en_cours=TypePasse.RECETTE),
        fin_passe(compte_rendu=EtatCompteRendu.BLOQUEE, pr_presente=False),
        Etat.BLOQUEE,
        (EscaladerDemandeAgent(),),
        lambda s: s.etat_avant_blocage is REC and s.echecs_consecutifs == 0,
    ),
    # --- A_CORRIGER (RG-05) ---
    Cas(
        "A_CORRIGER/CreneauLibre/correction",
        session(COR, nb_recettes_refusees=2),
        creneau(),
        DEV,
        (LancerPasse(TypePasse.CORRECTION),),
        lambda s: s.passe_en_cours is TypePasse.CORRECTION,
    ),
    Cas(
        "A_CORRIGER/CreneauLibre/plafond",
        session(COR, nb_recettes_refusees=3, recettes_max=2),
        creneau(),
        Etat.BLOQUEE,
        (ESC_PLAFOND,),
        lambda s: s.etat_avant_blocage is COR,
    ),
    Cas(
        "A_CORRIGER/CreneauLibre/lancement-refuse",
        session(COR, nb_recettes_refusees=1),
        creneau(engage="95"),
        COR,
    ),
    Cas("A_CORRIGER/Abandon/abandon", session(COR), Abandon(), Etat.ABANDONNEE),
    Cas(
        "A_CORRIGER/BlocageDemande/blocage",
        session(COR),
        BlocageDemande("spec"),
        Etat.BLOQUEE,
        (ESC_PLAN,),
    ),
    # --- A_FUSIONNER (RG-04) ---
    Cas(
        "A_FUSIONNER/ConditionsFusionEvaluees/fusion",
        session(FUS),
        fusion(),
        Etat.FUSIONNEE,
        (Fusionner(), RelacherDependantes()),
    ),
    Cas(
        "A_FUSIONNER/ConditionsFusionEvaluees/conflit",
        session(FUS, derniere_passe=TypePasse.RECETTE),
        fusion(conflit=True),
        DEV,
        (),
        lambda s: s.derniere_passe is TypePasse.MISE_A_JOUR and s.passe_en_cours is None,
    ),
    Cas(
        "A_FUSIONNER/ConditionsFusionEvaluees/en-attente",
        session(FUS),
        fusion(ci_verte=False),
        FUS,
    ),
    Cas(
        "A_FUSIONNER/ConditionsFusionEvaluees/alerte-retablie",
        session(FUS, derniere_passe=TypePasse.RECETTE),
        # Avant le conflit : inutile de mettre à jour une PR à corriger.
        fusion(alertes_retablies=("a.py:2 (r)",), conflit=True),
        COR,
    ),
    Cas(
        "A_FUSIONNER/VerdictPerime/nouvelle-recette",
        session(FUS, derniere_passe=TypePasse.RECETTE),
        VerdictPerime(),
        REC,
        (),
        lambda s: s.passe_en_cours is None,
    ),
    Cas("A_FUSIONNER/Abandon/abandon", session(FUS), Abandon(), Etat.ABANDONNEE),
    Cas(
        "A_FUSIONNER/BlocageDemande/blocage",
        session(FUS),
        BlocageDemande("spec"),
        Etat.BLOQUEE,
        (ESC_PLAN,),
    ),
    # --- BLOQUEE (RG-11) ---
    Cas(
        "BLOQUEE/ReponseHumaine/decision-a-consigner",
        _bloquee(DEV),
        ReponseHumaine(decision_consignee=False),
        Etat.BLOQUEE,
        (ConsignerDecision(),),
        lambda s: s.etat_avant_blocage is DEV,
    ),
    Cas(
        "BLOQUEE/ReponseHumaine/laissee-bloquee",
        _bloquee(REC, echecs_consecutifs=3, nb_recettes_refusees=1),
        ReponseHumaine(True, laisser_bloquee=True),
        Etat.BLOQUEE,
        (),
        lambda s: (
            s.etat_avant_blocage is REC
            and s.echecs_consecutifs == 3
            and s.nb_recettes_refusees == 1
        ),
    ),
    Cas(
        "BLOQUEE/ReponseHumaine/reprise-planifiee",
        _bloquee(Etat.PLANIFIEE),
        ReponseHumaine(True),
        Etat.PLANIFIEE,
        (),
        lambda s: s.etat_avant_blocage is None,
    ),
    Cas(
        "BLOQUEE/ReponseHumaine/reprise-prete",
        _bloquee(Etat.PRETE),
        ReponseHumaine(True),
        Etat.PRETE,
    ),
    Cas(
        "BLOQUEE/ReponseHumaine/reprise-developpement",
        _bloquee(DEV, echecs_consecutifs=3, derniere_passe=TypePasse.CORRECTION),
        ReponseHumaine(True),
        Etat.PRETE,
        (),
        lambda s: s.echecs_consecutifs == 0,
    ),
    Cas(
        "BLOQUEE/ReponseHumaine/reprise-mise-a-jour",
        _bloquee(DEV, echecs_consecutifs=3, derniere_passe=TypePasse.MISE_A_JOUR),
        ReponseHumaine(True),
        DEV,
        (),
        lambda s: (
            s.echecs_consecutifs == 0
            and s.passe_en_cours is None
            and s.derniere_passe is TypePasse.MISE_A_JOUR
        ),
    ),
    Cas(
        "BLOQUEE/ReponseHumaine/reprise-recette",
        _bloquee(REC, echecs_consecutifs=3),
        ReponseHumaine(True),
        REC,
        (),
        lambda s: s.echecs_consecutifs == 0,
    ),
    Cas(
        "BLOQUEE/ReponseHumaine/reprise-correction",
        _bloquee(COR, nb_recettes_refusees=2),
        ReponseHumaine(True),
        COR,
        (),
        lambda s: s.nb_recettes_refusees == 2,
    ),
    Cas(
        "BLOQUEE/ReponseHumaine/reprise-correction-plafond",
        _bloquee(COR, nb_recettes_refusees=3),
        ReponseHumaine(True),
        COR,
        (),
        lambda s: s.nb_recettes_refusees == 0,
    ),
    Cas(
        "BLOQUEE/ReponseHumaine/reprise-fusion",
        _bloquee(FUS),
        ReponseHumaine(True),
        FUS,
        (VerifierConditionsFusion(),),
    ),
    Cas("BLOQUEE/Abandon/abandon", _bloquee(DEV), Abandon(), Etat.ABANDONNEE),
    # --- Aucun modèle disponible (session 21) : blocage et escalade dédiée ---
    *(
        Cas(
            f"{depart.etat.value}/AucunModele/blocage",
            depart,
            AucunModele("aucun candidat"),
            Etat.BLOQUEE,
            (EscaladerAucunModele(),),
            lambda s, avant=depart.etat: s.etat_avant_blocage is avant,  # type: ignore[misc]
        )
        for depart in (
            session(Etat.PRETE),
            session(DEV, derniere_passe=TypePasse.DEVELOPPEMENT, echecs_consecutifs=2),
            session(REC),
            session(COR, nb_recettes_refusees=1),
        )
    ),
]


@pytest.mark.parametrize("cas", CAS, ids=[c.nom for c in CAS])
def test_transition(cas: Cas) -> None:
    resultat = appliquer(cas.depart, cas.evenement)
    assert resultat.transition == cas.nom
    assert resultat.session.etat is cas.etat
    assert resultat.actions == cas.actions
    assert cas.controle(resultat.session)


def test_toutes_les_transitions_ont_un_cas() -> None:
    """Critère d'acceptation : 100 % des lignes de la table couvertes par un test nommé."""
    noms_table = [t.nom for t in TABLE]
    assert len(noms_table) == len(set(noms_table)), "noms de transitions en double"
    assert sorted(c.nom for c in CAS) == sorted(noms_table)


def test_aucune_transition_ne_part_d_un_etat_final() -> None:
    assert all(t.source not in (Etat.FUSIONNEE, Etat.ABANDONNEE) for t in TABLE)


def test_tout_etat_non_final_peut_etre_abandonne() -> None:
    """`spec` § 2.2 : ABANDONNEE est accessible depuis tout état non final."""
    sources = {t.source for t in TABLE if t.evenement is Abandon}
    assert sources == {e for e in Etat if e not in (Etat.FUSIONNEE, Etat.ABANDONNEE)}


def test_reprise_d_une_mise_a_jour_relance_une_mise_a_jour() -> None:
    """Réserve 4 de la recette n° 1 : après blocage, une mise à jour reprend en mise à jour."""
    bloquee = _bloquee(DEV, echecs_consecutifs=3, derniere_passe=TypePasse.MISE_A_JOUR)
    reprise = appliquer(bloquee, ReponseHumaine(True)).session
    assert appliquer(reprise, creneau()).actions == (LancerPasse(TypePasse.MISE_A_JOUR),)


@pytest.mark.parametrize("avant", [Etat.PLANIFIEE, Etat.PRETE, DEV, REC, COR, FUS])
def test_session_laissee_bloquee_puis_reprise(avant: Etat) -> None:
    """D-P5-1 : « Laisser la session bloquée » la laisse bloquée, sans rien perdre ; une
    reprise ultérieure la ramène là où une réponse ordinaire l'aurait menée."""
    bloquee = _bloquee(avant)
    laissee = appliquer(bloquee, ReponseHumaine(True, laisser_bloquee=True))
    assert laissee.session.etat is Etat.BLOQUEE and laissee.actions == ()
    assert laissee.transition == TRANSITION_LAISSEE_BLOQUEE
    assert (
        appliquer(laissee.session, ReponseHumaine(True)).session
        == appliquer(bloquee, ReponseHumaine(True)).session
    )


def test_blocage_d_une_session_deja_bloquee_est_interdit() -> None:
    """Choix délibéré : une seule escalade suivie à la fois ; le pilotage escalade l'erreur."""
    with pytest.raises(TransitionInterdite, match="BlocageDemande"):
        appliquer(_bloquee(DEV), BlocageDemande("spec"))


def test_aucun_modele_refuse_pendant_une_passe() -> None:
    """Le choix se fait avant le lancement : jamais pendant une passe en cours."""
    with pytest.raises(TransitionInterdite):
        appliquer(en_developpement(), AucunModele("aucun candidat"))


def test_reprise_apres_aucun_modele_relance_le_meme_type_de_passe() -> None:
    """Après la décision du porteur, la session reprend là où elle attendait son créneau."""
    for depart, attendu in (
        (session(Etat.PRETE), Etat.PRETE),
        (session(REC), REC),
        (session(COR, nb_recettes_refusees=1), COR),
    ):
        bloquee = appliquer(depart, AucunModele("aucun candidat")).session
        reprise = appliquer(bloquee, ReponseHumaine(decision_consignee=True)).session
        assert reprise.etat is attendu
