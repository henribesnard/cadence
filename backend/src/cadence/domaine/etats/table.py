"""Table déclarative des transitions de session et son interpréteur (`spec` § 2.2, 3.4).

Chaque ligne : `(état, événement, garde) → (état suivant, actions, effets)`. Les gardes
d'un même couple `(état, événement)` sont mutuellement exclusives : au plus une ligne
s'applique (vérifié par les tests). Un couple sans ligne applicable lève
`TransitionInterdite` : jamais de passage silencieux.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from enum import Enum, auto
from typing import Any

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
    EVENEMENTS_FIN_DE_PASSE,
    Abandon,
    AucunModele,
    BlocageDemande,
    ConditionsFusionEvaluees,
    CreneauLibre,
    DelaiDepasse,
    DependancesEvaluees,
    Evenement,
    PasseEchouee,
    PasseTerminee,
    ReponseHumaine,
    VerdictPerime,
    VerdictRendu,
)
from cadence.domaine.etats.gardes import (
    MotifInvalidation,
    conditions_fusion_reunies,
    dependances_satisfaites,
    lancement_autorise,
    motif_invalidation,
    verifications_passe_ok,
)
from cadence.domaine.etats.modele import (
    ECHECS_TECHNIQUES_AVANT_CHANGEMENT_AGENT,
    ECHECS_TECHNIQUES_AVANT_ESCALADE,
    CategorieEscalade,
    Etat,
    EtatCompteRendu,
    Session,
    TransitionInterdite,
    TypePasse,
    Verdict,
)

Garde = Callable[[Session, Any], bool]


class Effet(Enum):
    """Mise à jour des compteurs et mémoires de la session, appliquée après la transition."""

    INCREMENTER_ECHECS = auto()
    RAZ_ECHECS = auto()
    INCREMENTER_REFUS = auto()
    RAZ_REFUS = auto()
    MEMORISER_ETAT = auto()
    MEMORISER_A_CORRIGER = auto()
    OUBLIER_BLOCAGE = auto()
    PREPARER_MISE_A_JOUR = auto()


@dataclass(frozen=True)
class Transition:
    """Une ligne de la table."""

    nom: str
    source: Etat
    evenement: type
    garde: Garde
    cible: Etat
    actions: tuple[Action, ...] = ()
    effets: tuple[Effet, ...] = ()


@dataclass(frozen=True)
class Resultat:
    """Ce que rend `appliquer` : la session mise à jour, les actions à exécuter, la ligne."""

    session: Session
    actions: tuple[Action, ...]
    transition: str


# --- Gardes composées (session, événement) -----------------------------------------


def _toujours(_s: Session, _e: object) -> bool:
    return True


def _passe_en_cours(s: Session, _e: object) -> bool:
    return s.passe_en_cours is not None


def _aucune_passe(s: Session, _e: object) -> bool:
    return s.passe_en_cours is None


def _dependances_ok(_s: Session, e: DependancesEvaluees) -> bool:
    return dependances_satisfaites(e)


def _dependances_ko(_s: Session, e: DependancesEvaluees) -> bool:
    return not dependances_satisfaites(e)


def _lancement_ok(s: Session, e: CreneauLibre) -> bool:
    return s.passe_en_cours is None and lancement_autorise(e, s.reparation)


def _lancement_refuse(s: Session, e: CreneauLibre) -> bool:
    return s.passe_en_cours is None and not lancement_autorise(e, s.reparation)


def _relance(changer_agent: bool) -> Garde:
    def garde(s: Session, e: CreneauLibre) -> bool:
        if not _lancement_ok(s, e) or s.echecs_consecutifs == 0:
            return False
        return (s.echecs_consecutifs >= ECHECS_TECHNIQUES_AVANT_CHANGEMENT_AGENT) == changer_agent

    return garde


def _premiere_mise_a_jour(s: Session, e: CreneauLibre) -> bool:
    return (
        _lancement_ok(s, e)
        and s.echecs_consecutifs == 0
        and s.derniere_passe is TypePasse.MISE_A_JOUR
    )


def _premiere_recette(s: Session, e: CreneauLibre) -> bool:
    return _lancement_ok(s, e) and s.echecs_consecutifs == 0


def _correction_ok(s: Session, e: CreneauLibre) -> bool:
    return _lancement_ok(s, e) and not s.plafond_recettes_atteint


def _correction_plafond(s: Session, e: CreneauLibre) -> bool:
    return _lancement_ok(s, e) and s.plafond_recettes_atteint


def _alerte_securite(s: Session, e: PasseTerminee) -> bool:
    """Contrôle après passe : secret ou vulnérabilité critique, quel que soit le compte rendu."""
    return s.passe_en_cours is not None and e.alerte_securite is not None


def _agent_bloque(s: Session, e: PasseTerminee) -> bool:
    return (
        s.passe_en_cours is not None
        and e.alerte_securite is None
        and e.compte_rendu is EtatCompteRendu.BLOQUEE
    )


def _passe_reussie(s: Session, e: PasseTerminee) -> bool:
    return (
        s.passe_en_cours is not None
        and e.compte_rendu is EtatCompteRendu.TERMINEE
        and verifications_passe_ok(e, s.numero)
    )


def _passe_reussie_vers_recette(s: Session, e: PasseTerminee) -> bool:
    if not _passe_reussie(s, e):
        return False
    return s.passe_en_cours is not TypePasse.MISE_A_JOUR or e.code_modifie_hors_resolution


def _mise_a_jour_sans_code(s: Session, e: PasseTerminee) -> bool:
    return (
        _passe_reussie(s, e)
        and s.passe_en_cours is TypePasse.MISE_A_JOUR
        and not e.code_modifie_hors_resolution
    )


def _passe_non_conforme(s: Session, e: PasseTerminee) -> bool:
    return (
        s.passe_en_cours is not None
        and e.alerte_securite is None
        and e.compte_rendu is EtatCompteRendu.TERMINEE
        and not verifications_passe_ok(e, s.numero)
    )


def _echec_relancable(base: Garde) -> Garde:
    def garde(s: Session, e: object) -> bool:
        return base(s, e) and s.echecs_consecutifs + 1 < ECHECS_TECHNIQUES_AVANT_ESCALADE

    return garde


def _echec_a_escalader(base: Garde) -> Garde:
    def garde(s: Session, e: object) -> bool:
        return base(s, e) and s.echecs_consecutifs + 1 >= ECHECS_TECHNIQUES_AVANT_ESCALADE

    return garde


def _recette_invalide(motif: MotifInvalidation) -> Garde:
    def garde(s: Session, e: VerdictRendu) -> bool:
        return s.passe_en_cours is not None and motif_invalidation(e, s.numero) is motif

    return garde


def _verdict(valeur: Verdict) -> Garde:
    def garde(s: Session, e: VerdictRendu) -> bool:
        return (
            s.passe_en_cours is not None
            and motif_invalidation(e, s.numero) is None
            and e.valeur is valeur
        )

    return garde


def _refus_sous_plafond(s: Session, e: VerdictRendu) -> bool:
    """RG-05 : le refus n'atteint pas le plafond de recettes refusées."""
    return _verdict(Verdict.REFUSEE)(s, e) and s.nb_recettes_refusees + 1 < s.recettes_max


def _refus_au_plafond(s: Session, e: VerdictRendu) -> bool:
    """RG-05 : le refus atteint le plafond (3e par défaut) → escalade."""
    return _verdict(Verdict.REFUSEE)(s, e) and s.nb_recettes_refusees + 1 >= s.recettes_max


def _fusion_alerte_retablie(_s: Session, e: ConditionsFusionEvaluees) -> bool:
    """Le porteur est revenu sur un faux positif après le dernier contrôle : à corriger."""
    return bool(e.alertes_retablies)


def _fusion_conflit(_s: Session, e: ConditionsFusionEvaluees) -> bool:
    return e.conflit and not e.alertes_retablies


def _fusion_ok(_s: Session, e: ConditionsFusionEvaluees) -> bool:
    return conditions_fusion_reunies(e)


def _fusion_en_attente(_s: Session, e: ConditionsFusionEvaluees) -> bool:
    return not (e.conflit or e.alertes_retablies) and not conditions_fusion_reunies(e)


def _decision_non_consignee(_s: Session, e: ReponseHumaine) -> bool:
    return not e.decision_consignee


def _laissee_bloquee(_s: Session, e: ReponseHumaine) -> bool:
    return e.decision_consignee and e.laisser_bloquee


def _reprise(avant: Etat, plafond: bool | None = None, mise_a_jour: bool | None = None) -> Garde:
    def garde(s: Session, e: ReponseHumaine) -> bool:
        if not e.decision_consignee or e.laisser_bloquee or s.etat_avant_blocage is not avant:
            return False
        if mise_a_jour is not None and (s.derniere_passe is TypePasse.MISE_A_JOUR) != mise_a_jour:
            return False
        return plafond is None or s.plafond_recettes_atteint == plafond

    return garde


# --- Construction de la table -------------------------------------------------------

_ARRET = (ArreterPasse(),)
_ESCALADE_TECHNIQUE = CreerEscalade(
    CategorieEscalade.TECHNIQUE, "RG-06 : trois échecs techniques consécutifs"
)
_ESCALADE_PLAFOND = CreerEscalade(
    CategorieEscalade.PLAFOND_PASSES, "RG-05 : plafond de recettes refusées atteint"
)


def _nom(source: Etat, evenement: type, suffixe: str) -> str:
    return f"{source.value}/{evenement.__name__}/{suffixe}"


def _t(
    source: Etat,
    evenement: type,
    suffixe: str,
    garde: Garde,
    cible: Etat,
    actions: Sequence[Action] = (),
    effets: Sequence[Effet] = (),
) -> Transition:
    return Transition(
        _nom(source, evenement, suffixe),
        source,
        evenement,
        garde,
        cible,
        tuple(actions),
        tuple(effets),
    )


def _echecs(
    source: Etat, evenement: type, base: Garde, prefixe: Sequence[Action]
) -> list[Transition]:
    """RG-06 : un échec technique est relancé (deux fois au plus), le troisième escalade."""
    return [
        _t(
            source,
            evenement,
            "echec-relance",
            _echec_relancable(base),
            source,
            prefixe,
            (Effet.INCREMENTER_ECHECS,),
        ),
        _t(
            source,
            evenement,
            "echec-escalade",
            _echec_a_escalader(base),
            Etat.BLOQUEE,
            (*prefixe, _ESCALADE_TECHNIQUE),
            (Effet.INCREMENTER_ECHECS, Effet.MEMORISER_ETAT),
        ),
    ]


def _aucun_modele_ligne(source: Etat) -> Transition:
    """Aucun modèle pour la passe à lancer (session 21) : blocage et escalade dédiée."""
    return _t(
        source,
        AucunModele,
        "blocage",
        _aucune_passe,
        Etat.BLOQUEE,
        (EscaladerAucunModele(),),
        (Effet.MEMORISER_ETAT,),
    )


def _lancement_refuse_ligne(source: Etat) -> Transition:
    return _t(source, CreneauLibre, "lancement-refuse", _lancement_refuse, source)


def _sorties_communes(source: Etat, passe_possible: bool) -> list[Transition]:
    """Abandon et blocage, accessibles depuis tout état non final.

    Pas de `BlocageDemande` depuis `BLOQUEE` (choix délibéré) : la session attend déjà une
    réponse humaine et la table ne suit qu'une escalade à la fois. Empiler un second motif
    ferait reprendre la session à la première réponse, l'autre restant ouverte. L'événement
    lève donc `TransitionInterdite`, que le pilotage transforme en escalade technique
    (`spec` § 3.4) : le changement de spécification est rattaché par un humain à l'escalade
    en cours, jamais ignoré en silence.
    """
    escalade = CreerEscalade(CategorieEscalade.VALIDATION_PLAN, "changement de spécification")
    lignes: list[Transition] = []
    if passe_possible:
        lignes += [
            _t(source, Abandon, "passe-en-cours", _passe_en_cours, Etat.ABANDONNEE, _ARRET),
            _t(source, Abandon, "sans-passe", _aucune_passe, Etat.ABANDONNEE),
            _t(
                source,
                BlocageDemande,
                "passe-en-cours",
                _passe_en_cours,
                Etat.BLOQUEE,
                (*_ARRET, escalade),
                (Effet.MEMORISER_ETAT,),
            ),
            _t(
                source,
                BlocageDemande,
                "sans-passe",
                _aucune_passe,
                Etat.BLOQUEE,
                (escalade,),
                (Effet.MEMORISER_ETAT,),
            ),
        ]
    else:
        lignes.append(_t(source, Abandon, "abandon", _toujours, Etat.ABANDONNEE))
        if source is not Etat.BLOQUEE:
            lignes.append(
                _t(
                    source,
                    BlocageDemande,
                    "blocage",
                    _toujours,
                    Etat.BLOQUEE,
                    (escalade,),
                    (Effet.MEMORISER_ETAT,),
                )
            )
    return lignes


_SUFFIXE_LAISSEE = "laissee-bloquee"
TRANSITION_LAISSEE_BLOQUEE = _nom(Etat.BLOQUEE, ReponseHumaine, _SUFFIXE_LAISSEE)
"""Nom journalisé quand le porteur choisit de laisser une session bloquée (D-P5-1)."""

_REPRISE = (Effet.RAZ_ECHECS, Effet.OUBLIER_BLOCAGE)

_P, _PR, _DEV, _REC = Etat.PLANIFIEE, Etat.PRETE, Etat.EN_DEVELOPPEMENT, Etat.EN_RECETTE
_COR, _FUS, _BLO = Etat.A_CORRIGER, Etat.A_FUSIONNER, Etat.BLOQUEE

TABLE: tuple[Transition, ...] = (
    # PLANIFIEE — RG-01
    _t(_P, DependancesEvaluees, "satisfaites", _dependances_ok, _PR),
    _t(_P, DependancesEvaluees, "non-satisfaites", _dependances_ko, _P),
    *_sorties_communes(_P, passe_possible=False),
    # PRETE
    _t(
        _PR, CreneauLibre, "lancement", _lancement_ok, _DEV, (LancerPasse(TypePasse.DEVELOPPEMENT),)
    ),
    _lancement_refuse_ligne(_PR),
    _aucun_modele_ligne(_PR),
    *_sorties_communes(_PR, passe_possible=False),
    # EN_DEVELOPPEMENT — passe en cours
    _t(
        _DEV,
        PasseTerminee,
        "alerte-securite",
        _alerte_securite,
        _BLO,
        (EscaladerAlerteSecurite(),),
        (Effet.MEMORISER_ETAT,),
    ),
    _t(
        _DEV,
        PasseTerminee,
        "agent-bloque",
        _agent_bloque,
        _BLO,
        (EscaladerDemandeAgent(),),
        (Effet.MEMORISER_ETAT,),
    ),
    _t(
        _DEV,
        PasseTerminee,
        "vers-recette",
        _passe_reussie_vers_recette,
        _REC,
        (PasserPrPrete(),),
        (Effet.RAZ_ECHECS,),
    ),
    _t(
        _DEV,
        PasseTerminee,
        "mise-a-jour-sans-code",
        _mise_a_jour_sans_code,
        _FUS,
        (VerifierConditionsFusion(),),
        (Effet.RAZ_ECHECS,),
    ),
    *_echecs(_DEV, PasseTerminee, _passe_non_conforme, ()),
    *_echecs(_DEV, PasseEchouee, _passe_en_cours, ()),
    *_echecs(_DEV, DelaiDepasse, _passe_en_cours, _ARRET),
    # EN_DEVELOPPEMENT — en attente de (re)lancement
    _t(
        _DEV,
        CreneauLibre,
        "mise-a-jour",
        _premiere_mise_a_jour,
        _DEV,
        (LancerPasse(TypePasse.MISE_A_JOUR),),
    ),
    _t(_DEV, CreneauLibre, "relance", _relance(False), _DEV, (RelancerPasse(False),)),
    _t(_DEV, CreneauLibre, "relance-autre-agent", _relance(True), _DEV, (RelancerPasse(True),)),
    _lancement_refuse_ligne(_DEV),
    _aucun_modele_ligne(_DEV),
    *_sorties_communes(_DEV, passe_possible=True),
    # EN_RECETTE — passe de recette en cours
    _t(
        _REC,
        VerdictRendu,
        "invalide-rg02",
        _recette_invalide(MotifInvalidation.AGENT_NON_DISTINCT),
        _REC,
        (InvaliderRecette(MotifInvalidation.AGENT_NON_DISTINCT.value),),
    ),
    _t(
        _REC,
        VerdictRendu,
        "invalide-rg03",
        _recette_invalide(MotifInvalidation.COMMIT_HORS_RAPPORT),
        _REC,
        (InvaliderRecette(MotifInvalidation.COMMIT_HORS_RAPPORT.value),),
    ),
    _t(
        _REC,
        VerdictRendu,
        "invalide-incoherent",
        _recette_invalide(MotifInvalidation.VERDICT_INCOHERENT),
        _REC,
        (InvaliderRecette(MotifInvalidation.VERDICT_INCOHERENT.value),),
    ),
    _t(
        _REC,
        VerdictRendu,
        "validee",
        _verdict(Verdict.VALIDEE),
        _FUS,
        (VerifierConditionsFusion(),),
        (Effet.RAZ_ECHECS,),
    ),
    _t(
        _REC,
        VerdictRendu,
        "validee-avec-reserves",
        _verdict(Verdict.VALIDEE_AVEC_RESERVES),
        _FUS,
        (EnregistrerSuitesProposees(), VerifierConditionsFusion()),
        (Effet.RAZ_ECHECS,),
    ),
    _t(
        _REC,
        VerdictRendu,
        "refusee",
        _refus_sous_plafond,
        _COR,
        (),
        (Effet.RAZ_ECHECS, Effet.INCREMENTER_REFUS),
    ),
    _t(
        _REC,
        VerdictRendu,
        "refusee-plafond",
        _refus_au_plafond,
        _BLO,
        (_ESCALADE_PLAFOND,),
        (Effet.RAZ_ECHECS, Effet.INCREMENTER_REFUS, Effet.MEMORISER_A_CORRIGER),
    ),
    # Recette sans verdict parce que son agent a besoin du porteur : même escalade qu'en
    # développement (`spec` § 2.6), et non un échec technique qui taît la question.
    _t(
        _REC,
        PasseTerminee,
        "agent-bloque",
        _agent_bloque,
        _BLO,
        (EscaladerDemandeAgent(),),
        (Effet.MEMORISER_ETAT,),
    ),
    *_echecs(_REC, PasseEchouee, _passe_en_cours, ()),
    *_echecs(_REC, DelaiDepasse, _passe_en_cours, _ARRET),
    # EN_RECETTE — en attente de (re)lancement
    _t(_REC, CreneauLibre, "recette", _premiere_recette, _REC, (LancerPasse(TypePasse.RECETTE),)),
    _t(_REC, CreneauLibre, "relance", _relance(False), _REC, (RelancerPasse(False),)),
    _t(_REC, CreneauLibre, "relance-autre-agent", _relance(True), _REC, (RelancerPasse(True),)),
    _lancement_refuse_ligne(_REC),
    _aucun_modele_ligne(_REC),
    *_sorties_communes(_REC, passe_possible=True),
    # A_CORRIGER — RG-05
    _t(
        _COR, CreneauLibre, "correction", _correction_ok, _DEV, (LancerPasse(TypePasse.CORRECTION),)
    ),
    _t(
        _COR,
        CreneauLibre,
        "plafond",
        _correction_plafond,
        _BLO,
        (_ESCALADE_PLAFOND,),
        (Effet.MEMORISER_ETAT,),
    ),
    _lancement_refuse_ligne(_COR),
    _aucun_modele_ligne(_COR),
    *_sorties_communes(_COR, passe_possible=False),
    # A_FUSIONNER — RG-04
    _t(
        _FUS,
        ConditionsFusionEvaluees,
        "fusion",
        _fusion_ok,
        Etat.FUSIONNEE,
        (Fusionner(), RelacherDependantes()),
    ),
    _t(_FUS, ConditionsFusionEvaluees, "alerte-retablie", _fusion_alerte_retablie, _COR),
    _t(
        _FUS,
        ConditionsFusionEvaluees,
        "conflit",
        _fusion_conflit,
        _DEV,
        (),
        (Effet.PREPARER_MISE_A_JOUR,),
    ),
    _t(_FUS, ConditionsFusionEvaluees, "en-attente", _fusion_en_attente, _FUS),
    _t(_FUS, VerdictPerime, "nouvelle-recette", _toujours, _REC),
    *_sorties_communes(_FUS, passe_possible=False),
    # BLOQUEE — RG-11
    _t(
        _BLO,
        ReponseHumaine,
        "decision-a-consigner",
        _decision_non_consignee,
        _BLO,
        (ConsignerDecision(),),
    ),
    # Le porteur la laisse bloquée : l'état d'avant blocage est gardé pour une reprise ultérieure.
    _t(_BLO, ReponseHumaine, _SUFFIXE_LAISSEE, _laissee_bloquee, _BLO),
    _t(_BLO, ReponseHumaine, "reprise-planifiee", _reprise(_P), _P, (), _REPRISE),
    _t(_BLO, ReponseHumaine, "reprise-prete", _reprise(_PR), _PR, (), _REPRISE),
    _t(
        _BLO,
        ReponseHumaine,
        "reprise-developpement",
        _reprise(_DEV, mise_a_jour=False),
        _PR,
        (),
        _REPRISE,
    ),
    # Une passe de mise à jour interrompue reprend en mise à jour (créneau suivant).
    _t(
        _BLO,
        ReponseHumaine,
        "reprise-mise-a-jour",
        _reprise(_DEV, mise_a_jour=True),
        _DEV,
        (),
        _REPRISE,
    ),
    _t(_BLO, ReponseHumaine, "reprise-recette", _reprise(_REC), _REC, (), _REPRISE),
    _t(
        _BLO,
        ReponseHumaine,
        "reprise-correction",
        _reprise(_COR, plafond=False),
        _COR,
        (),
        _REPRISE,
    ),
    _t(
        _BLO,
        ReponseHumaine,
        "reprise-correction-plafond",
        _reprise(_COR, plafond=True),
        _COR,
        (),
        (*_REPRISE, Effet.RAZ_REFUS),
    ),
    _t(
        _BLO,
        ReponseHumaine,
        "reprise-fusion",
        _reprise(_FUS),
        _FUS,
        (VerifierConditionsFusion(),),
        _REPRISE,
    ),
    *_sorties_communes(_BLO, passe_possible=False),
)


# --- Interpréteur -------------------------------------------------------------------


def transitions_applicables(
    session: Session, evenement: Evenement, table: Sequence[Transition] = TABLE
) -> tuple[Transition, ...]:
    """Lignes dont l'état, le type d'événement et la garde correspondent."""
    return tuple(
        t
        for t in table
        if t.source is session.etat
        and type(evenement) is t.evenement
        and t.garde(session, evenement)
    )


def _appliquer_effets(session: Session, source: Etat, effets: Sequence[Effet]) -> Session:
    for effet in effets:
        match effet:
            case Effet.INCREMENTER_ECHECS:
                session = replace(session, echecs_consecutifs=session.echecs_consecutifs + 1)
            case Effet.RAZ_ECHECS:
                session = replace(session, echecs_consecutifs=0)
            case Effet.INCREMENTER_REFUS:
                session = replace(session, nb_recettes_refusees=session.nb_recettes_refusees + 1)
            case Effet.RAZ_REFUS:
                session = replace(session, nb_recettes_refusees=0)
            case Effet.MEMORISER_ETAT:
                session = replace(session, etat_avant_blocage=source)
            case Effet.MEMORISER_A_CORRIGER:
                session = replace(session, etat_avant_blocage=Etat.A_CORRIGER)
            case Effet.OUBLIER_BLOCAGE:
                session = replace(session, etat_avant_blocage=None)
            case Effet.PREPARER_MISE_A_JOUR:
                session = replace(session, derniere_passe=TypePasse.MISE_A_JOUR)
    return session


def _suivre_passes(session: Session, evenement: Evenement, actions: Sequence[Action]) -> Session:
    if isinstance(evenement, EVENEMENTS_FIN_DE_PASSE):
        session = replace(session, passe_en_cours=None)
    for action in actions:
        if isinstance(action, LancerPasse):
            session = replace(
                session, passe_en_cours=action.type_passe, derniere_passe=action.type_passe
            )
        elif isinstance(action, RelancerPasse):
            session = replace(session, passe_en_cours=session.derniere_passe)
    return session


def appliquer(
    session: Session, evenement: Evenement, table: Sequence[Transition] = TABLE
) -> Resultat:
    """Applique un événement à une session. Fonction pure.

    Lève `TransitionInterdite` si aucune ligne ne s'applique ou si plusieurs s'appliquent
    (table ambiguë) : la décision n'est jamais laissée au hasard de l'ordre des lignes.
    """
    applicables = transitions_applicables(session, evenement, table)
    nom_evenement = type(evenement).__name__
    if not applicables:
        raise TransitionInterdite(session.etat, nom_evenement)
    if len(applicables) > 1:
        noms = ", ".join(t.nom for t in applicables)
        raise TransitionInterdite(session.etat, nom_evenement, f"table ambiguë : {noms}")
    transition = applicables[0]
    suivante = _appliquer_effets(session, transition.source, transition.effets)
    suivante = _suivre_passes(suivante, evenement, transition.actions)
    suivante = replace(suivante, etat=transition.cible)
    return Resultat(suivante, transition.actions, transition.nom)


def besoin_de_passe(session: Session) -> bool:
    """La session attend un créneau pour lancer une passe (`spec` § 2.4, étape 3)."""
    return session.passe_en_cours is None and session.etat in ETATS_EN_ATTENTE_DE_PASSE


ETATS_EN_ATTENTE_DE_PASSE: frozenset[Etat] = frozenset(
    {Etat.PRETE, Etat.EN_DEVELOPPEMENT, Etat.EN_RECETTE, Etat.A_CORRIGER}
)
"""États où une session sans passe en cours attend un créneau (`CreneauLibre`)."""


def type_prochaine_passe(session: Session) -> TypePasse | None:
    """Type de la passe que lancerait un créneau libre (pour l'estimer avant lancement, § 3.9).

    `None` quand la session n'attend pas de passe. Une relance après échec reprend le type
    de la dernière passe ; sinon le type suit l'état (table ci-dessus).
    """
    if not besoin_de_passe(session):
        return None
    if session.echecs_consecutifs > 0 or session.etat is Etat.EN_DEVELOPPEMENT:
        return session.derniere_passe or TypePasse.DEVELOPPEMENT
    match session.etat:
        case Etat.EN_RECETTE:
            return TypePasse.RECETTE
        case Etat.A_CORRIGER:
            return TypePasse.CORRECTION
        case _:
            return TypePasse.DEVELOPPEMENT
