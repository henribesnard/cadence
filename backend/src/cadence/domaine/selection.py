"""Sélection automatique du modèle d'une passe (`spec/SPECIFICATION.md` § 3.5, 3.9, RG-02).

Code pur, sans entrée-sortie. Un LLM estime la complexité d'une session ; **c'est ce code
qui choisit** (principe 3), avec une justification enregistrée et affichée.

- **Niveau mesuré** (1 à 3, par rôle) : calculé à partir des résultats d'un modèle sur les
  sessions de référence (session 18) et de ses résultats réels (validation en première
  recette, échecs techniques, respect du format du compte rendu). Un modèle jamais évalué
  est au niveau 1 : il n'obtient que des sessions de complexité 1.
- **Complexité effective** : celle du plan, rehaussée d'un cran par recette refusée et par
  série de deux échecs techniques (montée en gamme), plafonnée à 3.
- **Règle de choix** : candidats = modèles non exclus, du bon rôle, de niveau ≥ complexité,
  au contexte suffisant, rattachés à un accès déclaré dont le quota n'est pas épuisé et dont
  les enveloppes laissent passer la passe (RG-07) ; pour la recette, un modèle qui n'a ni
  développé ni corrigé la session (RG-02), de niveau au moins égal, et d'un autre
  fournisseur si possible. Parmi eux : le plus bas **coût attendu par session validée**
  (coût estimé de la passe ÷ taux de validation). La planification prend le meilleur
  niveau disponible.
- **Aucun candidat** : la session est bloquée, avec une escalade qui explique pourquoi et
  propose des options (relever un budget, ajouter une clé, accepter un niveau inférieur…).

Les montants restent des `Decimal`. Les coûts estimés viennent de `domaine.budgets.estimer`
(session 08) ; les enveloppes et les quotas épuisés, de `domaine.budgets.enveloppes` et
`quota_epuise` et seuils d'arrêt (sessions 08, 20 et 30).
"""

from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum

from cadence.domaine.budgets import (
    Acces,
    CoutPasse,
    Enveloppe,
    Estimation,
    GrilleTarifaire,
    TypeAcces,
    acces_du_modele,
    enveloppe_bloquante,
    estimer,
    montant_fr,
    pourcentage_fr,
    quota_epuise,
)
from cadence.domaine.escalades import (
    OPTION_LAISSER_BLOQUEE,
    OPTIONS_MAX,
    option_retenue,
)
from cadence.domaine.etats.modele import (
    ECHECS_TECHNIQUES_AVANT_CHANGEMENT_AGENT,
    CategorieEscalade,
    TypePasse,
)

NIVEAU_MIN = 1
NIVEAU_MAX = 3
COMPLEXITE_MIN = 1
COMPLEXITE_MAX = 3

TAUX_VALIDATION_DEFAUT = Decimal("0.5")
"""Taux de validation d'un modèle sans résultat réel ni évaluation : hypothèse prudente,
la même pour tous, qui ne favorise aucun modèle inconnu (réglage documenté, ADR 0018)."""
TAUX_VALIDATION_PLANCHER = Decimal("0.05")
"""Un taux nul rendrait le coût attendu infini : on le borne, le modèle est classé dernier."""

ADAPTATEURS_SANS_ACCES: frozenset[str] = frozenset({"simule", "humain"})
"""Adaptateurs qui ne consomment aucun accès : agents simulés des tests et reprise humaine."""
ADAPTATEURS_AVEC_OUTILS: frozenset[str] = frozenset({"moteur_neutre"})
TYPES_ACCES_ADAPTATEUR: Mapping[str, TypeAcces] = {
    "moteur_neutre": TypeAcces.CLE_API,
    "vibe": TypeAcces.ABONNEMENT,
    "claude_code": TypeAcces.ABONNEMENT,
}
"""Type d'accès que consomme chaque adaptateur (`spec` § 3.5) : le moteur neutre passe par
une clé d'API de la passerelle, une CLI officielle par son abonnement."""


def type_acces_de(adaptateur: str) -> TypeAcces | None:
    """Type d'accès consommé par un adaptateur ; `None` s'il n'en consomme pas (simulé,
    humain) ou s'il est inconnu."""
    return TYPES_ACCES_ADAPTATEUR.get(adaptateur)


"""Adaptateurs qui font travailler le modèle par appels d'outils (OpenHands, session 19)."""


class Role(StrEnum):
    """Rôle pour lequel un niveau est mesuré (`spec` § 3.5)."""

    DEVELOPPEMENT = "DEVELOPPEMENT"
    """Développement, correction et mise à jour : écrire du code."""
    RECETTE = "RECETTE"
    PLANIFICATION = "PLANIFICATION"


def role_de(type_passe: TypePasse) -> Role:
    if type_passe is TypePasse.PLANIFICATION:
        return Role.PLANIFICATION
    if type_passe in (TypePasse.RECETTE, TypePasse.RECETTE_FINALE):
        return Role.RECETTE
    return Role.DEVELOPPEMENT


# --- Catalogue ------------------------------------------------------------------------


@dataclass(frozen=True)
class ModeleCatalogue:
    """Une entrée du catalogue des modèles disponibles (`spec` § 3.5, table `agent`).

    `nom` est l'identifiant du modèle tel que le connaissent les accès (`acces.modeles`), la
    grille tarifaire et le journal des passes.
    """

    nom: str
    adaptateur: str
    fournisseur: str
    roles: frozenset[Role] = frozenset(Role)
    """Rôles que l'adaptateur sait tenir (ex. Vibe : développement et recette)."""
    niveaux: Mapping[Role, int] = field(default_factory=dict)
    """Niveau mesuré par rôle ; absent = jamais évalué = niveau 1."""
    taux_validation: Decimal | None = None
    """Taux de validation en première recette mesuré ; `None` si inconnu."""
    contexte_max: int | None = None
    """Fenêtre de contexte en jetons ; `None` si le fournisseur ne la donne pas."""
    appel_outils: bool = True
    exclu: bool = False
    evalue: bool = True
    """`False` : aucun résultat de session de référence ; son niveau 1 est un défaut, pas une
    mesure (l'escalade « aucun modèle » le dit)."""
    retire_le: date | None = None
    """Retiré par son fournisseur (session 32) : il ne répondrait plus, ou un autre modèle
    répondrait à sa place. Ce n'est pas un choix du porteur (`exclu`)."""
    sans_tarif: bool = False
    """La passerelle sert ce modèle et sa grille n'en a pas le tarif : elle le refuse."""
    hors_passerelle: bool = False
    """La passerelle dit elle-même qu'elle ne sert pas ce modèle : sa configuration n'a pas été
    refaite depuis l'ajout. Toute passe échouerait (session 32)."""
    a_l_essai: bool = False
    """Ajouté par le porteur, jamais évalué et sans session validée (session 32) : il n'a pas
    fait ses preuves. Il ne passe après aucun modèle éprouvé que pour une session simple."""
    apres_accord_projet: bool = False
    """À l'essai, et ajouté après « niveau inférieur pour tout le projet » : le porteur ne
    pensait pas à lui, cet accord ne le couvre pas."""
    type_acces: TypeAcces | None = None
    """Type de l'accès qui sert cette entrée (table `agent`) ; à défaut, celui que consomme
    son adaptateur (`type_acces_de`). Avec le nom du modèle, il désigne un accès unique."""
    autres_noms: frozenset[str] = frozenset()
    """Autres noms que son fournisseur déclare pour ce même modèle (ADR 0031)."""

    def a_travaille(self, developpeurs: Collection[str]) -> str | None:
        """Nom sous lequel ce modèle, et non ce seul nom, a développé (RG-02)."""
        if self.nom in developpeurs:
            return self.nom
        return min(self.autres_noms.intersection(developpeurs), default=None)

    @property
    def type_acces_retenu(self) -> TypeAcces | None:
        return self.type_acces or type_acces_de(self.adaptateur)

    def niveau(self, role: Role) -> int:
        return max(NIVEAU_MIN, min(NIVEAU_MAX, int(self.niveaux.get(role, NIVEAU_MIN))))

    @property
    def taux_retenu(self) -> Decimal:
        taux = TAUX_VALIDATION_DEFAUT if self.taux_validation is None else self.taux_validation
        return max(taux, TAUX_VALIDATION_PLANCHER)


# --- Niveau mesuré ----------------------------------------------------------------------


@dataclass(frozen=True)
class ResultatReference:
    """Résultat d'un modèle sur une session de référence (évaluation, session 18)."""

    code: str
    role: Role
    complexite: int
    reussie: bool
    format_respecte: bool = True
    """Compte rendu présent et valide (sans relance)."""
    echec_technique: bool = False


@dataclass(frozen=True)
class ResultatsReels:
    """Résultats réels d'un modèle sur les projets, pour un rôle (mise à jour continue).

    Développement : `premieres_recettes` = sessions dont la première recette a jugé son
    travail, `validees` = celles validées du premier coup. Recette : recettes rendues
    (`premieres_recettes`) et non invalidées (`validees`, verdict cohérent et périmètre
    respecté).
    """

    passes: int = 0
    echecs_techniques: int = 0
    comptes_rendus_invalides: int = 0
    premieres_recettes: int = 0
    validees: int = 0


MIN_PASSES_REELLES = 5
"""En deçà, les résultats réels ne suffisent pas à juger un modèle : l'évaluation prime."""
SEUIL_ECHECS_TECHNIQUES = Decimal("0.3")
"""Au-delà de cette part d'échecs techniques (ou de comptes rendus invalides), le modèle
perd un niveau : il se perd en route ou ne suit pas le format."""
SEUIL_VALIDATION_BAS = Decimal("0.4")
"""Taux de validation en première recette sous lequel le modèle perd un niveau."""
SEUIL_VALIDATION_HAUT = Decimal("0.8")
"""Taux au-dessus duquel le modèle gagne un niveau (jamais au-delà de ce que l'évaluation
a montré + 1, ni de 3)."""


def niveau_evalue(resultats: Iterable[ResultatReference], role: Role) -> int:
    """Niveau d'un rôle d'après l'évaluation : la plus haute complexité dont **toutes** les
    sessions de référence (et celles de complexité inférieure) sont réussies, format compris.

    Aucune référence évaluée pour ce rôle : niveau 1 (modèle jamais évalué).
    """
    du_role = [r for r in resultats if r.role is role]
    niveau = NIVEAU_MIN
    for complexite in range(COMPLEXITE_MIN, COMPLEXITE_MAX + 1):
        jusque_la = [r for r in du_role if r.complexite <= complexite]
        a_ce_niveau = [r for r in du_role if r.complexite == complexite]
        if not a_ce_niveau:
            break
        if not all(r.reussie and r.format_respecte and not r.echec_technique for r in jusque_la):
            break
        niveau = complexite
    return niveau


def taux_validation(reels: ResultatsReels) -> Decimal | None:
    if reels.premieres_recettes <= 0:
        return None
    return Decimal(reels.validees) / Decimal(reels.premieres_recettes)


def niveau_mesure(resultats: Iterable[ResultatReference], reels: ResultatsReels, role: Role) -> int:
    """Niveau d'un rôle : évaluation, puis correction d'un cran par les résultats réels.

    Avec au moins `MIN_PASSES_REELLES` passes réelles : un niveau de moins si les échecs
    techniques ou les comptes rendus invalides dépassent `SEUIL_ECHECS_TECHNIQUES`, ou si
    le taux de validation est sous `SEUIL_VALIDATION_BAS` ; un niveau de plus s'il dépasse
    `SEUIL_VALIDATION_HAUT` sans ces défauts. Toujours entre 1 et 3.

    En **recette**, les résultats réels ne font jamais monter le niveau : on sait seulement
    qu'un verdict a été rendu, pas qu'il était juste. Un recetteur qui validerait tout
    monterait comme un bon (défaut D-P5-4, ADR 0018 § 12). Il ne monte que par l'évaluation.
    """
    base = niveau_evalue(resultats, role)
    if reels.passes < MIN_PASSES_REELLES:
        return base
    passes = Decimal(reels.passes)
    defauts = Decimal(reels.echecs_techniques + reels.comptes_rendus_invalides) / passes
    taux = taux_validation(reels)
    if defauts > SEUIL_ECHECS_TECHNIQUES or (taux is not None and taux < SEUIL_VALIDATION_BAS):
        return max(NIVEAU_MIN, base - 1)
    if role is not Role.RECETTE and taux is not None and taux >= SEUIL_VALIDATION_HAUT:
        return min(NIVEAU_MAX, base + 1)
    return base


def complexite_effective(complexite: int, recettes_refusees: int, echecs_consecutifs: int) -> int:
    """Complexité du plan rehaussée d'un cran par recette refusée et par série de deux
    échecs techniques consécutifs (`spec` § 3.5, point 3), plafonnée à 3."""
    hausse = max(0, recettes_refusees) + max(0, echecs_consecutifs) // (
        ECHECS_TECHNIQUES_AVANT_CHANGEMENT_AGENT
    )
    return max(COMPLEXITE_MIN, min(COMPLEXITE_MAX, complexite + hausse))


# --- Règle de choix ---------------------------------------------------------------------


class MotifEcart(StrEnum):
    """Pourquoi un modèle du catalogue n'est pas candidat."""

    EXCLU = "EXCLU"
    RETIRE = "RETIRE"
    """Retiré par son fournisseur (session 32)."""
    SANS_TARIF = "SANS_TARIF"
    HORS_PASSERELLE = "HORS_PASSERELLE"
    """La passerelle des clés d'API ne le sert pas encore (session 32)."""
    A_L_ESSAI = "A_L_ESSAI"
    """Ajouté et pas encore éprouvé : réservé aux sessions simples (session 32)."""
    NON_IMPOSE = "NON_IMPOSE"
    ROLE = "ROLE"
    NIVEAU = "NIVEAU"
    CONTEXTE = "CONTEXTE"
    OUTILS = "OUTILS"
    SANS_ACCES = "SANS_ACCES"
    QUOTA_EPUISE = "QUOTA_EPUISE"
    BUDGET = "BUDGET"
    A_DEVELOPPE = "A_DEVELOPPE"
    NIVEAU_DEVELOPPEUR = "NIVEAU_DEVELOPPEUR"
    MEME_FOURNISSEUR = "MEME_FOURNISSEUR"
    CHANGEMENT_AGENT = "CHANGEMENT_AGENT"
    MOINS_BON_NIVEAU = "MOINS_BON_NIVEAU"
    PLUS_CHER = "PLUS_CHER"
    MOINS_FIABLE = "MOINS_FIABLE"
    """Passe pas plus chère, mais taux de validation plus faible : c'est lui, et non le prix,
    qui relève le coût attendu (D-P3-2 pour le développement)."""
    EGALITE = "EGALITE"
    """Même niveau et même coût attendu que le retenu : départagé par l'ordre du nom du
    modèle, puis de l'adaptateur (règle déterministe, D-P3-2), et non « plus cher »."""


MEME_MODELE = "même modèle que"
"""Début du détail d'un écart RG-02 constaté sous un autre nom."""
MOTIFS_BUDGET = frozenset({MotifEcart.QUOTA_EPUISE, MotifEcart.BUDGET})


@dataclass(frozen=True)
class Ecart:
    modele: str
    motif: MotifEcart
    detail: str
    adaptateur: str = ""
    """Adaptateur de l'entrée écartée : un même modèle peut être servi par deux adaptateurs
    (clé d'API et abonnement), donc par deux accès."""


@dataclass(frozen=True)
class DemandeChoix:
    """Ce que la règle doit savoir de la passe à lancer."""

    role: Role
    complexite: int = COMPLEXITE_MIN
    """Complexité de la session (1 à 3), estimée par le planificateur."""
    type_passe: TypePasse | None = None
    """`None` pour la planification (pas de passe de session)."""
    recettes_refusees: int = 0
    echecs_consecutifs: int = 0
    exclus: frozenset[str] = frozenset()
    """Modèles exclus par le porteur (en plus de ceux marqués `exclu` au catalogue)."""
    impose: str | None = None
    """Modèle imposé par le porteur pour la session."""
    developpeurs: frozenset[str] = frozenset()
    """Modèles qui ont développé ou corrigé la session (RG-02)."""
    memes_modeles: frozenset[str] = frozenset()
    """Autres noms de ces modèles, relevés quand chacun a travaillé : un nom « …-latest » a pu
    passer depuis à une autre version."""
    precedent: str | None = None
    """Modèle de la passe précédente de même type."""
    changer: bool = False
    """RG-06 : deux échecs techniques consécutifs, changer de modèle."""
    contexte_requis: int | None = None
    """Taille de contexte nécessaire en jetons, si connue."""
    outils_requis: bool = False
    """L'adaptateur exige l'appel d'outils (moteur neutre)."""
    niveau_inferieur_accepte: bool = False
    """Le porteur a accepté, pour cette session, un modèle de niveau inférieur à la complexité
    (option de l'escalade « aucun modèle », `spec` § 3.5, point 5). Lève les seules conditions
    de niveau ; exclusions, RG-02, RG-06, accès et budget restent."""
    niveau_inferieur_projet: bool = False
    """Même acceptation, donnée par le porteur pour tout le projet et révocable (D-P5-4)."""
    finale: bool = False
    """Vérification finale du produit entier : une recette, mais jamais un travail simple."""
    essai_accepte: bool = False
    """Le porteur confie ce travail à un modèle pas encore éprouvé, faute d'un autre."""

    @property
    def ont_developpe(self) -> frozenset[str]:
        return self.developpeurs | self.memes_modeles

    @property
    def niveau_libre(self) -> bool:
        return self.niveau_inferieur_accepte or self.niveau_inferieur_projet

    @property
    def engage_le_projet(self) -> bool:
        """Planification et vérification finale : une erreur y coûte plus qu'une session."""
        return self.role is Role.PLANIFICATION or self.finale

    def niveau_libre_pour(self, modele: ModeleCatalogue) -> bool:
        return self.niveau_inferieur_accepte or (
            self.niveau_inferieur_projet and not modele.apres_accord_projet
        )


@dataclass(frozen=True)
class Candidat:
    modele: str
    adaptateur: str
    fournisseur: str
    acces: str | None
    niveau: int
    estimation: Estimation
    taux_validation: Decimal
    """Taux retenu pour le calcul (mesuré, sinon `TAUX_VALIDATION_DEFAUT`)."""
    taux_mesure: bool
    autres_noms: frozenset[str] = frozenset()

    @property
    def cout_attendu_eur(self) -> Decimal:
        """Coût attendu par session validée : coût estimé de la passe ÷ taux de validation."""
        return self.estimation.montant_eur / self.taux_validation


@dataclass(frozen=True)
class Choix:
    """Modèle retenu pour la passe, avec tout ce qui justifie le choix (`spec` § 3.5, 6)."""

    demande: DemandeChoix
    complexite: int
    """Complexité effective (après montée en gamme)."""
    retenu: Candidat
    candidats: tuple[Candidat, ...]
    ecartes: tuple[Ecart, ...]
    justification: str
    niveau_developpeur: int = NIVEAU_MIN
    """Niveau du développeur, exigé d'un recetteur (`spec` § 3.5, point 4)."""


@dataclass(frozen=True)
class AucunCandidat:
    """Aucun modèle ne convient : la session est bloquée et une escalade est levée."""

    demande: DemandeChoix
    complexite: int
    ecartes: tuple[Ecart, ...]
    raison: str
    inferieurs: tuple[str, ...] = ()
    """Modèles qui conviendraient à un niveau inférieur (option « accepter un niveau
    inférieur »)."""
    a_l_essai: tuple[str, ...] = ()
    """Seuls modèles qui conviendraient, mais pas encore éprouvés : le porteur décide."""

    @property
    def budget(self) -> bool:
        """Au moins un modèle n'est écarté que faute de budget ou de quota."""
        return any(e.motif in MOTIFS_BUDGET for e in self.ecartes)


ResultatChoix = Choix | AucunCandidat


@dataclass(frozen=True)
class ContexteBudget:
    """Ce que le budget dit des accès à l'instant du choix (session 08, 20)."""

    acces: tuple[Acces, ...] = ()
    enveloppes: tuple[Enveloppe, ...] = ()
    historique: tuple[CoutPasse, ...] = ()
    grille: GrilleTarifaire | None = None


def _estimation(
    modele: str, type_passe: TypePasse, budget: ContexteBudget, type_acces: TypeAcces | None
) -> Estimation:
    """Coût estimé d'une passe du modèle.

    Une passe sur abonnement n'est pas facturée : son coût enregistré, 0 €, n'est pas une
    mesure. Le compter ferait passer pour « plus chers » les modèles d'abonnement qui n'ont
    pas encore servi (défaut D-P3-2 constaté en développement) ; on garde la grille.
    """
    grille = budget.grille
    historique = budget.historique
    if type_acces is TypeAcces.ABONNEMENT:
        historique = tuple(c for c in historique if c.cout_eur > 0)
    return estimer(
        type_passe,
        modele,
        historique,
        grille.defaut_du_modele(modele) if grille is not None else None,
        grille.cout_defaut_passe_eur if grille is not None else Decimal(0),
    )


def _detail_budget(bloquante: Enveloppe, estime: Decimal) -> str:
    detail = (
        f"{bloquante.libelle} : passe estimée à {montant_fr(estime)}, "
        f"consommé {montant_fr(bloquante.consomme, bloquante.unite)} sur "
        f"{montant_fr(bloquante.limite, bloquante.unite)}"
    )
    if bloquante.plafond != bloquante.limite:
        detail += f", arrêt réglé à {pourcentage_fr(bloquante.arret)}"
    return detail


def choisir_modele(
    demande: DemandeChoix, catalogue: Sequence[ModeleCatalogue], budget: ContexteBudget
) -> ResultatChoix:
    """Choisit le modèle d'une passe, de façon déterministe (ordre du catalogue indifférent)."""
    complexite = (
        complexite_effective(
            demande.complexite, demande.recettes_refusees, demande.echecs_consecutifs
        )
        if demande.role is not Role.PLANIFICATION
        else demande.complexite
    )
    type_passe = demande.type_passe or TypePasse.DEVELOPPEMENT
    ecartes: list[Ecart] = []
    candidats: list[Candidat] = []
    inferieurs: list[str] = []
    recette = demande.role is Role.RECETTE
    niveau_dev = max(
        (m.niveau(Role.DEVELOPPEMENT) for m in catalogue if m.nom in demande.developpeurs),
        default=NIVEAU_MIN,
    )
    # Le modèle imposé ne vaut pas pour la recette s'il a touché à la session (RG-02 prime).
    impose = demande.impose
    # Même sous un autre nom : on compare le modèle, pas le nom.
    if recette and any(m.nom == impose and m.a_travaille(demande.ont_developpe) for m in catalogue):
        impose = None
    for modele in sorted(catalogue, key=lambda m: (m.nom, m.adaptateur)):
        nom = modele.nom

        def ecart(motif: MotifEcart, detail: str, m: ModeleCatalogue = modele) -> Ecart:
            return Ecart(m.nom, motif, detail, m.adaptateur)

        if modele.exclu or nom in demande.exclus:
            ecartes.append(ecart(MotifEcart.EXCLU, "exclu par le porteur"))
            continue
        if impose is not None and nom != impose:
            ecartes.append(ecart(MotifEcart.NON_IMPOSE, f"le porteur impose « {impose} »"))
            continue
        if demande.role not in modele.roles:
            ecartes.append(ecart(MotifEcart.ROLE, f"adaptateur {modele.adaptateur} sans ce rôle"))
            continue
        if recette and (connu := modele.a_travaille(demande.ont_developpe)) is not None:
            detail = "a développé ou corrigé la session (RG-02)"
            if connu != nom:
                detail = f"{MEME_MODELE} « {connu} », qui {detail}"
            ecartes.append(ecart(MotifEcart.A_DEVELOPPE, detail))
            continue
        if demande.changer and nom == demande.precedent:
            ecartes.append(
                ecart(MotifEcart.CHANGEMENT_AGENT, "deux échecs techniques consécutifs (RG-06)")
            )
            continue
        if demande.contexte_requis is not None and (
            modele.contexte_max is None or modele.contexte_max < demande.contexte_requis
        ):
            ecartes.append(
                ecart(
                    MotifEcart.CONTEXTE,
                    f"contexte {modele.contexte_max or 'inconnu'} "
                    f"< {demande.contexte_requis} jetons",
                )
            )
            continue
        outils = demande.outils_requis or modele.adaptateur in ADAPTATEURS_AVEC_OUTILS
        if outils and not modele.appel_outils:
            ecartes.append(ecart(MotifEcart.OUTILS, "pas d'appel d'outils"))
            continue
        sans_acces = modele.adaptateur in ADAPTATEURS_SANS_ACCES
        acces = acces_du_modele(
            nom,
            budget.acces,
            modele.type_acces_retenu,
            # Le même nom déclaré chez un autre fournisseur n'est pas ce modèle.
            "" if sans_acces else modele.fournisseur,
        )
        if acces is None and not sans_acces:
            ecartes.append(
                ecart(
                    MotifEcart.SANS_ACCES,
                    "rattaché à aucun accès déclaré du projet : budget et quota invérifiables",
                )
            )
            continue
        if modele.retire_le is not None:
            ecartes.append(
                ecart(
                    MotifEcart.RETIRE,
                    f"retiré par son fournisseur, constaté le {modele.retire_le:%d/%m/%Y}",
                )
            )
            continue
        if modele.sans_tarif:
            ecartes.append(
                ecart(
                    MotifEcart.SANS_TARIF,
                    "sans tarif confirmé : Cadence ne peut pas compter ce qu'il coûte",
                )
            )
            continue
        nom_acces = acces.nom if acces is not None else None
        if modele.hors_passerelle:
            ecartes.append(
                ecart(
                    MotifEcart.HORS_PASSERELLE,
                    f"pas encore en service pour l'accès « {nom_acces} »",
                )
            )
            continue
        if nom_acces is not None and quota_epuise(budget.enveloppes, nom_acces, nom):
            ecartes.append(
                ecart(MotifEcart.QUOTA_EPUISE, f"quota de l'accès « {nom_acces} » épuisé")
            )
            continue
        estimation = _estimation(nom, type_passe, budget, modele.type_acces_retenu)
        bloquante = enveloppe_bloquante(budget.enveloppes, nom_acces, estimation.montant_eur, nom)
        if bloquante is not None:
            ecartes.append(
                ecart(
                    MotifEcart.BUDGET,
                    _detail_budget(bloquante, estimation.montant_eur),
                )
            )
            continue
        niveau = modele.niveau(demande.role)
        controler_niveau = impose is None and not demande.niveau_libre_pour(modele)
        if controler_niveau and niveau < complexite:
            inferieurs.append(nom)
            ecartes.append(ecart(MotifEcart.NIVEAU, f"niveau {niveau} < complexité {complexite}"))
            continue
        if recette and controler_niveau and niveau < niveau_dev:
            inferieurs.append(nom)
            ecartes.append(
                ecart(
                    MotifEcart.NIVEAU_DEVELOPPEUR,
                    f"niveau de recette {niveau} < niveau du développeur ({niveau_dev})",
                )
            )
            continue
        candidats.append(
            Candidat(
                modele=nom,
                adaptateur=modele.adaptateur,
                fournisseur=modele.fournisseur,
                acces=nom_acces,
                niveau=niveau,
                estimation=estimation,
                taux_validation=modele.taux_retenu,
                taux_mesure=modele.taux_validation is not None,
                autres_noms=modele.autres_noms,
            )
        )
    exige = max(complexite, niveau_dev) if recette else complexite
    essais: tuple[str, ...] = ()
    if impose is None:
        candidats, reserves = _reserver_aux_eprouves(candidats, catalogue, demande, exige)
        ecartes += reserves
        if not candidats:
            essais = tuple(sorted({e.modele for e in reserves}))
    if recette and candidats:
        fournisseurs_dev = {m.fournisseur for m in catalogue if m.nom in demande.developpeurs}
        autres = [c for c in candidats if c.fournisseur not in fournisseurs_dev]
        if autres and len(autres) < len(candidats):
            for c in candidats:
                if c not in autres:
                    ecartes.append(
                        Ecart(
                            c.modele,
                            MotifEcart.MEME_FOURNISSEUR,
                            f"même fournisseur ({c.fournisseur}) que le développement, "
                            "un autre est disponible (RG-02)",
                            c.adaptateur,
                        )
                    )
            candidats = autres
    if not candidats:
        return AucunCandidat(
            demande,
            complexite,
            tuple(ecartes),
            _raison(ecartes, demande, complexite, catalogue),
            tuple(sorted(set(inferieurs))),
            essais,
        )
    meilleur_d_abord = demande.niveau_libre and any(c.niveau < exige for c in candidats)
    if demande.role is Role.PLANIFICATION or meilleur_d_abord:
        ordonnes = sorted(
            candidats, key=lambda c: (-c.niveau, c.cout_attendu_eur, c.modele, c.adaptateur)
        )
        meilleur = ordonnes[0].niveau
        retenus = [c for c in ordonnes if c.niveau == meilleur]
        for c in ordonnes:
            if c.niveau < meilleur:
                ecartes.append(
                    Ecart(
                        c.modele,
                        MotifEcart.MOINS_BON_NIVEAU,
                        f"niveau {c.niveau} < {meilleur}",
                        c.adaptateur,
                    )
                )
        ordonnes = retenus
    else:
        ordonnes = sorted(
            candidats, key=lambda c: (c.cout_attendu_eur, -c.niveau, c.modele, c.adaptateur)
        )
    retenu = ordonnes[0]
    for c in ordonnes[1:]:
        if (c.cout_attendu_eur, c.niveau) == (retenu.cout_attendu_eur, retenu.niveau):
            ecartes.append(
                Ecart(
                    c.modele,
                    MotifEcart.EGALITE,
                    f"même niveau ({c.niveau}) et même coût attendu "
                    f"({montant_fr(c.cout_attendu_eur)} par session validée) que "
                    f"{retenu.modele}, premier dans l'ordre alphabétique",
                    c.adaptateur,
                )
            )
            continue
        if c.cout_attendu_eur == retenu.cout_attendu_eur:
            # Même coût, niveau plus faible (l'ordre met le meilleur niveau d'abord) : pas
            # « plus cher » (réserve R3 de la recette n° 2 de #35).
            ecartes.append(
                Ecart(
                    c.modele,
                    MotifEcart.MOINS_BON_NIVEAU,
                    f"même coût attendu ({montant_fr(c.cout_attendu_eur)} par session "
                    f"validée), niveau {c.niveau} < {retenu.niveau}",
                    c.adaptateur,
                )
            )
            continue
        if c.estimation.montant_eur <= retenu.estimation.montant_eur:
            ecartes.append(
                Ecart(
                    c.modele,
                    MotifEcart.MOINS_FIABLE,
                    f"passe estimée à {montant_fr(c.estimation.montant_eur)}, pas plus chère, "
                    f"mais taux de validation {_taux_fr(c)} contre {_taux_fr(retenu)}",
                    c.adaptateur,
                )
            )
            continue
        ecartes.append(
            Ecart(
                c.modele,
                MotifEcart.PLUS_CHER,
                f"coût attendu {montant_fr(c.cout_attendu_eur)} par session validée",
                c.adaptateur,
            )
        )
    choix = Choix(demande, complexite, retenu, tuple(candidats), tuple(ecartes), "", niveau_dev)
    return replace(choix, justification=justifier(choix))


def _reserver_aux_eprouves(
    candidats: list[Candidat],
    catalogue: Sequence[ModeleCatalogue],
    demande: DemandeChoix,
    exige: int,
) -> tuple[list[Candidat], list[Ecart]]:
    """Écarte les modèles à l'essai de tout travail qui n'est pas simple : planification,
    vérification finale, session au-dessus de leur niveau acceptée par le porteur. Un modèle
    éprouvé passe avant eux ; sans lui, planification et vérification finale attendent l'accord
    du porteur (session 32)."""
    essai = {(m.nom, m.adaptateur) for m in catalogue if m.a_l_essai}

    def reserve(c: Candidat) -> bool:
        delicat = demande.engage_le_projet or c.niveau < exige
        return delicat and (c.modele, c.adaptateur) in essai

    a_ecarter = [c for c in candidats if reserve(c)]
    seuls = len(a_ecarter) == len(candidats)
    if not a_ecarter or (seuls and (demande.essai_accepte or not demande.engage_le_projet)):
        return candidats, []
    detail = "ajouté depuis peu, pas encore éprouvé : réservé aux sessions simples"
    return [c for c in candidats if not reserve(c)], [
        Ecart(c.modele, MotifEcart.A_L_ESSAI, detail, c.adaptateur) for c in a_ecarter
    ]


def _raison(
    ecartes: Sequence[Ecart],
    demande: DemandeChoix,
    complexite: int,
    catalogue: Sequence[ModeleCatalogue] = (),
) -> str:
    motifs = {e.motif for e in ecartes}
    if not ecartes:
        return "le catalogue des modèles est vide : aucun accès n'a été déclaré"
    morceaux: list[str] = []
    if motifs & MOTIFS_BUDGET:
        morceaux.append("budget ou quota épuisé sur les accès des modèles qui conviendraient")
    if motifs & {MotifEcart.NIVEAU, MotifEcart.NIVEAU_DEVELOPPEUR}:
        attendu = (
            f"complexité {complexite}"
            if MotifEcart.NIVEAU in motifs
            else "la recette exige au moins le niveau du développeur"
        )
        morceaux.append(
            f"aucun modèle de niveau suffisant ({attendu})"
            + _cause_du_niveau(ecartes, demande, complexite, catalogue)
        )
    if MotifEcart.CHANGEMENT_AGENT in motifs:
        morceaux.append(f"« {demande.precedent} » est écarté après deux échecs consécutifs (RG-06)")
    if MotifEcart.A_DEVELOPPE in motifs and demande.role is Role.RECETTE:
        morceaux.append(
            "aucun modèle distinct de ceux qui ont développé la session pour la recette (RG-02)"
        )
    if MotifEcart.RETIRE in motifs:
        retires = sorted({e.modele for e in ecartes if e.motif is MotifEcart.RETIRE})
        morceaux.append(
            f"{', '.join(f'« {m} »' for m in retires)} : retiré par son fournisseur"
            if len(retires) == 1
            else f"retirés par leur fournisseur : {', '.join(f'« {m} »' for m in retires)}"
        )
    if MotifEcart.SANS_TARIF in motifs:
        morceaux.append("des modèles n'ont pas de tarif confirmé")
    if MotifEcart.HORS_PASSERELLE in motifs:
        attendus = sorted({e.modele for e in ecartes if e.motif is MotifEcart.HORS_PASSERELLE})
        morceaux.append(
            "pas encore en service (voir leur accès dans les Réglages) : "
            f"{', '.join(f'« {m} »' for m in attendus)}"
        )
    if MotifEcart.A_L_ESSAI in motifs:
        nouveaux = sorted({e.modele for e in ecartes if e.motif is MotifEcart.A_L_ESSAI})
        morceaux.append(
            f"pas encore éprouvé, donc réservé aux sessions simples : "
            f"{', '.join(f'« {m} »' for m in nouveaux)}"
        )
    if MotifEcart.SANS_ACCES in motifs:
        morceaux.append("des modèles du catalogue ne sont rattachés à aucun accès déclaré")
    if MotifEcart.NON_IMPOSE in motifs:
        morceaux.append(f"le modèle imposé « {demande.impose} » ne convient pas")
    if not morceaux:
        morceaux.append("tous les modèles sont exclus ou inadaptés")
    return " ; ".join(morceaux)


def _cause_du_niveau(
    ecartes: Sequence[Ecart],
    demande: DemandeChoix,
    complexite: int,
    catalogue: Sequence[ModeleCatalogue],
) -> str:
    """Pourquoi le niveau manque : complexité relevée, modèles jamais évalués (D-P4-4)."""
    causes: list[str] = []
    if complexite > demande.complexite:
        origines = []
        if demande.recettes_refusees:
            origines.append(f"{demande.recettes_refusees} recette(s) refusée(s)")
        if demande.echecs_consecutifs:
            origines.append(f"{demande.echecs_consecutifs} échecs consécutifs")
        causes.append(
            f"complexité relevée de {demande.complexite} à {complexite} "
            f"après {' et '.join(origines)}"
        )
    trop_bas = {
        (e.modele, e.adaptateur)
        for e in ecartes
        if e.motif in (MotifEcart.NIVEAU, MotifEcart.NIVEAU_DEVELOPPEUR)
    }
    jamais = sorted(
        {m.nom for m in catalogue if not m.evalue and (m.nom, m.adaptateur) in trop_bas}
    )
    if jamais:
        causes.append(f"niveau 1 par défaut, jamais évalué, pour {', '.join(jamais)}")
    return f" : {' ; '.join(causes)}" if causes else ""


# --- Textes (justification, escalade) ---------------------------------------------------

OPTION_NIVEAU_INFERIEUR = "Accepter un modèle de niveau inférieur pour cette session"
"""Début de l'option de l'escalade ; il identifie aussi la décision consignée du porteur."""

OPTION_NIVEAU_PROJET = "Accepter un modèle de niveau inférieur pour tout le projet"
"""Même acceptation pour toutes les sessions du projet, révocable dans Réglages (D-P5-4)."""


def niveau_inferieur_accepte(decision: str) -> bool:
    """La décision consignée retient « niveau inférieur pour cette session »."""
    return option_retenue(decision, OPTION_NIVEAU_INFERIEUR)


def niveau_projet_accepte(decision: str) -> bool:
    """La décision consignée retient « niveau inférieur pour tout le projet »."""
    return option_retenue(decision, OPTION_NIVEAU_PROJET)


LIBELLES_ROLE = {
    Role.DEVELOPPEMENT: "développement",
    Role.RECETTE: "recette",
    Role.PLANIFICATION: "planification",
}


def _taux_fr(c: Candidat) -> str:
    texte = pourcentage_fr((c.taux_validation * 100).quantize(Decimal("0.1"), ROUND_HALF_UP))
    return texte if c.taux_mesure else f"{texte} (par défaut, pas encore mesuré)"


def _libelles(ecartes: Sequence[Ecart], candidats: Sequence[Candidat]) -> Callable[[Ecart], str]:
    """Nom affiché d'une entrée écartée : l'adaptateur n'est précisé que si le même modèle
    est servi par plusieurs adaptateurs (deux entrées, deux accès)."""
    adaptateurs: dict[str, set[str]] = {}
    for modele, adaptateur in [(e.modele, e.adaptateur) for e in ecartes] + [
        (c.modele, c.adaptateur) for c in candidats
    ]:
        adaptateurs.setdefault(modele, set()).add(adaptateur)

    def libelle(e: Ecart) -> str:
        if e.adaptateur and len(adaptateurs.get(e.modele, ())) > 1:
            return f"{e.modele} par {e.adaptateur}"
        return e.modele

    return libelle


def justifier(choix: Choix) -> str:
    """Justification en français clair, lisible par le porteur (fiche de session)."""
    d, r = choix.demande, choix.retenu
    lignes = [f"Modèle retenu : {r.modele} ({r.fournisseur}, adaptateur {r.adaptateur})."]
    if d.impose is not None and r.modele == d.impose:
        lignes.append("Imposé par le porteur pour cette session.")
    egaux = sum(1 for e in choix.ecartes if e.motif is MotifEcart.EGALITE)
    if d.role is Role.PLANIFICATION:
        lignes.append(
            f"Planification : meilleur niveau disponible ({r.niveau}), puis coût attendu le "
            f"plus bas ({montant_fr(r.cout_attendu_eur)} par session validée)."
        )
    else:
        hausse = choix.complexite - d.complexite
        complexite = f"Complexité {choix.complexite}"
        if hausse > 0:
            complexite += f" (plan : {d.complexite}, rehaussée après échec ou recette refusée)"
        portee = "cette session" if d.niveau_inferieur_accepte else "tout le projet"
        if d.niveau_libre and r.niveau < choix.complexite:
            lignes.append(
                f"Niveau inférieur à la complexité, accepté par le porteur pour {portee}."
            )
        elif d.niveau_libre and d.role is Role.RECETTE and r.niveau < choix.niveau_developpeur:
            lignes.append(
                f"Niveau inférieur à celui du développeur ({choix.niveau_developpeur}), "
                f"accepté par le porteur pour {portee}."
            )
        lignes.append(f"{complexite} ; niveau du modèle en {LIBELLES_ROLE[d.role]} : {r.niveau}.")
        lignes.append(
            f"Coût attendu par session validée : {montant_fr(r.cout_attendu_eur)} "
            f"(passe estimée à {montant_fr(r.estimation.montant_eur)}, "
            f"taux de validation {_taux_fr(r)}) ; "
            + (
                "seul candidat."
                if len(choix.candidats) == 1
                else f"le plus bas des {len(choix.candidats)} candidats"
                + (", à égalité avec d'autres." if egaux else ".")
            )
        )
    if d.role is Role.RECETTE and d.developpeurs:
        lignes.append(
            "Distinct des modèles qui ont développé la session : "
            f"{', '.join(sorted(d.developpeurs))} (RG-02)."
        )
    if r.acces is not None:
        lignes.append(f"Accès consommé : {r.acces}.")
    noms = _libelles(choix.ecartes, choix.candidats)
    if egaux:
        lignes.append(
            "Même niveau et même coût attendu pour "
            + ", ".join(noms(e) for e in choix.ecartes if e.motif is MotifEcart.EGALITE)
            + f" : {r.modele} est retenu, premier dans l'ordre alphabétique."
        )
    plus_chers = [e for e in choix.ecartes if e.motif is MotifEcart.PLUS_CHER]
    if plus_chers:
        lignes.append(
            "Plus chers : " + " ; ".join(f"{noms(e)} ({e.detail})" for e in plus_chers) + "."
        )
    ecartes = [
        e for e in choix.ecartes if e.motif not in (MotifEcart.PLUS_CHER, MotifEcart.EGALITE)
    ]
    if ecartes:
        lignes.append("Écartés : " + " ; ".join(f"{noms(e)} ({e.detail})" for e in ecartes) + ".")
    return "\n".join(lignes)


@dataclass(frozen=True)
class TexteAucunCandidat:
    categorie: CategorieEscalade
    question: str
    contexte: str
    options: tuple[str, ...]
    recommandation: str


def _minuscule(texte: str) -> str:
    return texte[:1].lower() + texte[1:]


def _reunir(remedes: list[str], places: int) -> list[str]:
    """Remèdes en trop réunis dans la dernière option disponible."""
    if len(remedes) <= places:
        return remedes
    reunis = " ; ou ".join([remedes[places - 1], *(_minuscule(r) for r in remedes[places:])])
    return [*remedes[: places - 1], reunis]


TRAVAUX_DU_PROJET = {
    Role.DEVELOPPEMENT: "le développement",
    Role.RECETTE: "la vérification finale",
    Role.PLANIFICATION: "la planification",
}
"""Travaux sans session."""

OPTION_ESSAI = "Confier ce travail à un modèle pas encore éprouvé"
"""Planification ou vérification finale : seul un modèle à l'essai est disponible (session 32)."""
OPTION_REMEDE = "Une fois fait, relancer"
"""Début de l'option qui réunit les remèdes d'une planification ou d'une vérification finale."""


def essai_accepte(decision: str) -> bool:
    """La décision consignée confie ce travail à un modèle à l'essai."""
    return option_retenue(decision, OPTION_ESSAI)


def _remedes_de_la_passerelle(motifs: Collection[MotifEcart]) -> list[str]:
    remedes = []
    if MotifEcart.HORS_PASSERELLE in motifs:
        remedes.append("Mettre en service l'accès concerné, dans les Réglages")
    if MotifEcart.SANS_TARIF in motifs:
        remedes.append("Confirmer le tarif manquant, dans les Réglages")
    return remedes


def options_du_projet(resultat: AucunCandidat) -> tuple[str, ...]:
    """Remèdes à proposer quand la planification ou la vérification finale n'a pas de modèle, en
    plus des options propres à chacune (deux) : deux au plus."""
    motifs = {e.motif for e in resultat.ecartes}
    remedes = ["Relever le budget"] if resultat.budget else []
    remedes += _remedes_de_la_passerelle(motifs)
    remedes.append("Ajouter un autre modèle à un accès")
    if MotifEcart.EXCLU in motifs:
        remedes.append("Réintégrer un modèle exclu")
    options = [f"{OPTION_REMEDE} : {' ; ou '.join(_minuscule(r) for r in remedes)}"]
    if resultat.a_l_essai:
        options.append(f"{OPTION_ESSAI} : {', '.join(resultat.a_l_essai)}")
    return tuple(options)


def texte_aucun_candidat(resultat: AucunCandidat, session: str) -> TexteAucunCandidat:
    """Escalade « aucun candidat » (`spec` § 3.5, point 5) : pourquoi, et quoi faire."""
    d = resultat.demande
    role = LIBELLES_ROLE[d.role]
    cible = f"la passe de {role} de la session {session}" if session else TRAVAUX_DU_PROJET[d.role]
    question = f"Aucun modèle disponible pour {cible} : que faire ?"
    noms = _libelles(resultat.ecartes, ())
    details = "\n".join(f"- {noms(e)} : {e.detail}" for e in resultat.ecartes)
    contexte = f"Raison : {resultat.raison}.\nComplexité retenue : {resultat.complexite}.\n" + (
        f"Modèles écartés :\n{details}" if details else "Le catalogue est vide."
    )
    contexte += (
        "\nUne option « …, puis reprendre » se fait d'abord (écran Réglages) ; répondre relance "
        "la session aussitôt. Une session laissée bloquée se reprend depuis sa fiche."
    )
    motifs = {e.motif for e in resultat.ecartes}
    remedes: list[str] = []
    if resultat.budget:
        remedes.append("Relever le budget ou attendre la reprise de l'accès épuisé")
    remedes += _remedes_de_la_passerelle(motifs)
    remedes.append("Ajouter une clé d'API ou un abonnement (autre fournisseur de préférence)")
    if MotifEcart.RETIRE in motifs:
        remedes.append("Ajouter un autre modèle à un accès existant")
    if MotifEcart.EXCLU in motifs:
        remedes.append("Réintégrer un modèle exclu")
    if MotifEcart.SANS_ACCES in motifs:
        remedes.append("Rattacher les modèles du catalogue à un accès déclaré")
    niveaux: list[str] = []
    if resultat.inferieurs:
        noms_inferieurs = ", ".join(sorted(resultat.inferieurs))
        niveaux = [
            f"{OPTION_NIVEAU_INFERIEUR} : {noms_inferieurs}",
            f"{OPTION_NIVEAU_PROJET} : révocable dans Réglages",
        ]
    # Quatre options au plus (`spec` § 2.6) : les remèdes en trop sont réunis, pour que
    # « Laisser la session bloquée » ne soit jamais la réponse coupée.
    places = OPTIONS_MAX - len(niveaux) - 1
    remedes = _reunir(remedes, places)
    options = [f"{r}, puis reprendre" for r in remedes] + niveaux + [OPTION_LAISSER_BLOQUEE]
    categorie = CategorieEscalade.BUDGET if resultat.budget else CategorieEscalade.TECHNIQUE
    recommandation = options[0]
    return TexteAucunCandidat(categorie, question, contexte, tuple(options), recommandation)
