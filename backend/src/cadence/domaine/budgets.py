"""Budgets, coûts et seuils d'alerte (`spec/SPECIFICATION.md` § 2.6, 3.9, 4.4, RG-07).

Code pur, sans entrée-sortie. Il décide :

- quelles **enveloppes** s'appliquent à un projet (plafond total, plafond mensuel, plafond
  mensuel en euros d'un accès `cle_api`, limites par fenêtre et par modèle d'un accès) et ce
  qui y est consommé, à partir des dépenses enregistrées et des relevés du fournisseur ;
- quels accès sont **arrêtés** à leur seuil et quand ils **reprennent** (session 30) ;
- quels **seuils** (par défaut 80 % et 100 %) sont franchis, et lesquels le sont pour la
  première fois (une seule escalade par seuil franchi) ;
- si une passe peut **démarrer** (RG-07 et « à 100 %, aucune passe ne démarre sur le
  périmètre concerné ») et si une passe en cours a **dépassé son propre plafond** ;
- le **coût estimé** d'une passe avant son lancement (médiane des passes de même type et de
  même modèle, sinon valeur par défaut de la grille tarifaire) ;
- le texte et les options de l'**escalade Budget**.

Les montants sont des `Decimal`, jamais des flottants. Les tarifs ne sont jamais écrits
ici : ils viennent de la grille tarifaire datée (fichier de configuration, § 3.9).
"""

import statistics
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta, tzinfo
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum

from cadence.domaine.etats.modele import TypePasse
from cadence.domaine.fenetres import Fenetre as Fenetre
from cadence.domaine.fenetres import bornes, duree_glissante, liberation

CENT = Decimal(100)
SEUILS_DEFAUT: tuple[Decimal, ...] = (Decimal(80), Decimal(100))
"""`spec` § 4.4 : seuils d'alerte par défaut, en pourcentage du plafond."""
EUR = "EUR"
"""Unité des enveloppes en euros ; les quotas d'abonnement ont leur propre unité."""
UNITE_DOLLARS_CLI = "usd_cli"
"""Dollars indicatifs rapportés par une CLI officielle ; affichés « $ »."""
POURCENT = "%"
"""Unité des enveloppes d'un forfait suivi en pourcentage (session 30)."""


class BudgetInvalide(ValueError):
    """Réglage de budget incohérent ; le message, en français, dit pourquoi."""


class TypeAcces(StrEnum):
    """Deux types d'accès aux modèles (`spec` § 3.5)."""

    CLE_API = "cle_api"
    """Clé détenue par la passerelle, facturée à l'usage : budget en euros."""
    ABONNEMENT = "abonnement"
    """Jeton d'abonnement d'une CLI officielle : budget en quota."""


class ModeQuota(StrEnum):
    """Ce que compte une limite d'accès (session 30)."""

    QUANTITE = "QUANTITE"
    """Une quantité mesurée passe par passe (euros, jetons, `usd_cli`…) contre une limite."""
    FORFAIT = "FORFAIT"
    """Un pourcentage du forfait : publié par le fournisseur, sinon estimé sur l'allocation
    déclarée ou étalonnée par le porteur, sinon « non mesuré »."""


@dataclass(frozen=True)
class Etalon:
    """« À cet instant, mon fournisseur affichait `taux` % » : relevé fait par le porteur."""

    taux: Decimal
    instant: datetime


@dataclass(frozen=True)
class LimiteQuota:
    """Une limite d'un accès sur une fenêtre : quantité ou pourcentage du forfait."""

    unite: str
    """Unité rapportée par la CLI (ex. `requetes`, `usd_cli`) ou `EUR` pour une clé d'API.
    Vide pour un forfait sans allocation déclarée."""
    limite: Decimal | None
    """Quantité à ne pas dépasser ; pour un forfait, allocation déclarée (facultative)."""
    fenetre: Fenetre = Fenetre.MOIS
    nb: int = 1
    """Nombre d'unités de fenêtre (ex. 5 pour une limite sur 5 heures glissantes)."""
    mode: ModeQuota = ModeQuota.QUANTITE
    arret: Decimal = CENT
    """Seuil d'arrêt, en pourcentage de la limite : l'accès ne lance plus rien au-delà."""
    ancre: datetime | None = None
    """Un renouvellement connu (date et heure locales du porteur, sans fuseau) : la fenêtre
    repart de là. Absente : semaine glissante, mois civil."""
    modele: str | None = None
    """Limite propre à un modèle de l'accès ; `None` : tout l'accès."""
    etalon: Etalon | None = None


@dataclass(frozen=True)
class Acces:
    """Un accès aux modèles déclaré pour le projet (clé d'API ou abonnement)."""

    nom: str
    type_acces: TypeAcces
    fournisseur: str = ""
    modeles: frozenset[str] = frozenset()
    """Modèles (agents) dont les passes consomment cet accès."""
    plafond_mensuel_eur: Decimal | None = None
    """Accès `cle_api` seulement : plafond mensuel en euros (`spec` § 3.9, 4.4)."""
    quotas: tuple[LimiteQuota, ...] = ()
    """Limites par fenêtre et par modèle : en unité du forfait ou en pourcentage pour un
    abonnement, en euros pour une clé d'API (en plus du plafond mensuel)."""
    arret_pct: Decimal = CENT
    """Seuil d'arrêt du plafond mensuel d'une clé d'API, en pourcentage."""
    partagee: bool = False
    """D'autres projets se servent de la même clé : ses quotas comptent la somme (session 38)."""


@dataclass(frozen=True)
class PlafondsProjet:
    """Plafonds et seuils réglés par le porteur pour un projet (`spec` § 4.4).

    Un plafond absent (`None`) n'est pas appliqué.
    """

    total_eur: Decimal | None = None
    mensuel_eur: Decimal | None = None
    passe_eur: Decimal | None = None
    """Filet contre l'emballement : une passe qui le dépasse est arrêtée net."""
    seuils: tuple[Decimal, ...] = SEUILS_DEFAUT
    acces: tuple[Acces, ...] = ()


def verifier_plafonds(plafonds: PlafondsProjet) -> None:
    """Lève `BudgetInvalide` si un réglage est incohérent."""
    montants = (plafonds.total_eur, plafonds.mensuel_eur, plafonds.passe_eur)
    if any(m is not None and m < 0 for m in montants):
        raise BudgetInvalide("Un plafond ne peut pas être négatif.")
    if not plafonds.seuils:
        raise BudgetInvalide("Au moins un seuil d'alerte est nécessaire.")
    if any(not 0 < s <= CENT for s in plafonds.seuils):
        raise BudgetInvalide("Un seuil d'alerte est un pourcentage compris entre 0 et 100.")
    if len(set(plafonds.seuils)) != len(plafonds.seuils):
        raise BudgetInvalide("Les seuils d'alerte doivent être distincts.")
    noms = [a.nom for a in plafonds.acces]
    if len(set(noms)) != len(noms):
        raise BudgetInvalide("Deux accès portent le même nom.")
    # Un modèle se rattache à au plus un accès **par type** : une clé d'API (moteur neutre)
    # et un abonnement (CLI officielle) peuvent servir le même modèle (session 21), le couple
    # (modèle, type d'accès) désigne alors un seul accès.
    vus: dict[tuple[str, TypeAcces], str] = {}
    for acces in plafonds.acces:
        _verifier_acces(acces)
        for modele in sorted(acces.modeles):
            cle = (modele, acces.type_acces)
            if cle in vus:
                raise BudgetInvalide(
                    f"Le modèle « {modele} » est rattaché à deux accès de type "
                    f"{acces.type_acces.value} : « {vus[cle]} » et « {acces.nom} »."
                )
            vus[cle] = acces.nom


def verifier_saisie(plafonds: PlafondsProjet) -> None:
    """Contrôle d'une saisie du porteur (écran Réglages, session 13), plus strict que
    `verifier_plafonds` : en plus, un plafond ne dépasse pas celui qui le contient.

    Le plafond d'une passe ne dépasse ni le budget mensuel ni le budget total ; le budget
    mensuel ne dépasse pas le budget total. Un plafond absent n'est pas comparé. Les seuils
    d'alerte sont des pourcentages (au plus 100 %) : un seuil au-delà du plafond est refusé.
    """
    verifier_plafonds(plafonds)
    total, mensuel, passe = plafonds.total_eur, plafonds.mensuel_eur, plafonds.passe_eur

    def depasse(petit: Decimal | None, grand: Decimal | None) -> bool:
        return petit is not None and grand is not None and petit > grand

    if depasse(mensuel, total):
        raise BudgetInvalide("Le budget mensuel ne peut pas dépasser le budget total du projet.")
    if depasse(passe, mensuel):
        raise BudgetInvalide("Le plafond d'une passe ne peut pas dépasser le budget mensuel.")
    if depasse(passe, total):
        raise BudgetInvalide("Le plafond d'une passe ne peut pas dépasser le budget total.")


def _verifier_acces(acces: Acces) -> None:
    if not acces.nom.strip():
        raise BudgetInvalide("Un accès doit porter un nom.")
    if not 0 < acces.arret_pct <= CENT or any(not 0 < q.arret <= CENT for q in acces.quotas):
        raise BudgetInvalide(
            f"Le seuil d'arrêt de l'accès « {acces.nom} » est un pourcentage entre 1 et 100."
        )
    if acces.type_acces is TypeAcces.CLE_API:
        if any(q.unite != EUR or q.mode is not ModeQuota.QUANTITE for q in acces.quotas):
            raise BudgetInvalide(
                f"L'accès « {acces.nom} » est une clé d'API : son budget est en euros, "
                "pas en quota."
            )
        if acces.plafond_mensuel_eur is not None and acces.plafond_mensuel_eur < 0:
            raise BudgetInvalide(f"Le plafond de l'accès « {acces.nom} » est négatif.")
    elif acces.plafond_mensuel_eur is not None:
        raise BudgetInvalide(
            f"L'accès « {acces.nom} » est un abonnement : son budget est un quota, "
            "pas un montant en euros."
        )
    for quota in acces.quotas:
        forfait = quota.mode is ModeQuota.FORFAIT
        if (
            quota.nb < 1
            or (quota.limite is None and not forfait)
            or (quota.limite is not None and (quota.limite < 0 or not quota.unite.strip()))
        ):
            raise BudgetInvalide(f"Quota invalide pour l'accès « {acces.nom} ».")
    cles = [
        ("" if q.mode is ModeQuota.FORFAIT else q.unite, q.mode, q.fenetre, q.nb, q.modele)
        for q in acces.quotas
    ]
    if len(set(cles)) != len(cles):
        raise BudgetInvalide(f"L'accès « {acces.nom} » déclare deux fois le même quota.")


def verifier_acces_saisi(acces: Acces, maintenant: datetime) -> None:
    """Contrôle d'un accès saisi par le porteur, plus strict que `verifier_plafonds`.

    Il ne porte que sur l'accès modifié : un accès plus ancien, accepté avant ces règles, ne
    bloque pas l'enregistrement des autres réglages.
    """
    _verifier_acces(acces)
    for quota in acces.quotas:
        if quota.modele is not None and quota.modele not in acces.modeles:
            raise BudgetInvalide(
                f"Le modèle « {quota.modele} » n'est pas servi par l'accès « {acces.nom} »."
            )
        if acces.type_acces is TypeAcces.ABONNEMENT and quota.unite == EUR:
            raise BudgetInvalide(
                f"L'accès « {acces.nom} » est un abonnement : ses limites ne sont pas en euros."
            )
        if quota.limite is not None and quota.limite <= 0:
            raise BudgetInvalide("Une limite doit être supérieure à zéro.")
        if quota.ancre is not None and quota.fenetre is Fenetre.HEURE:
            raise BudgetInvalide(
                "Une fenêtre en heures est glissante : elle n'a pas de date de renouvellement."
            )
        if quota.fenetre is Fenetre.MOIS and quota.nb != 1:
            raise BudgetInvalide("Une fenêtre mensuelle couvre un seul mois.")
        if quota.etalon is not None:
            if quota.mode is not ModeQuota.FORFAIT:
                raise BudgetInvalide("Seule une limite en pourcentage s'étalonne.")
            if not 0 <= quota.etalon.taux <= CENT:
                raise BudgetInvalide("Le pourcentage affiché est compris entre 0 et 100.")
            if quota.etalon.instant > maintenant + timedelta(minutes=5):
                raise BudgetInvalide("Le pourcentage affiché ne peut pas être relevé plus tard.")


def acces_du_modele(
    modele: str | None,
    acces: Iterable[Acces],
    type_acces: TypeAcces | None = None,
    fournisseur: str = "",
) -> Acces | None:
    """Accès consommé par les passes d'un modèle, ou `None` s'il n'est rattaché à aucun.

    Avec `type_acces`, seul un accès de ce type convient : c'est le cas dès que le modèle
    est servi par un adaptateur connu (clé d'API pour le moteur neutre, abonnement pour une
    CLI officielle) ; le couple (modèle, type) désigne un accès unique (`verifier_plafonds`).
    Avec `fournisseur`, l'accès d'un autre fournisseur ne convient pas, même s'il déclare ce nom.
    """
    if modele is None:
        return None
    return next(
        (
            a
            for a in acces
            if modele in a.modeles
            and (type_acces is None or a.type_acces is type_acces)
            and (not fournisseur or a.fournisseur in ("", fournisseur))
        ),
        None,
    )


# --- Dépenses et fenêtres -------------------------------------------------------------


@dataclass(frozen=True)
class Depense:
    """Une ligne de la table `cout` (`spec` § 3.3), vue par le domaine."""

    instant: datetime
    montant_eur: Decimal
    acces: str | None = None
    quantite: Decimal | None = None
    """`None` : la passe a consommé l'accès sans rapporter de quantité (« non mesurée »)."""
    unite: str | None = None
    modele: str | None = None
    mesuree: bool = True
    """Montant en euros mesuré (sinon estimé)."""
    autre_projet: bool = False
    """Faite par un autre projet avec la même clé : ne compte que dans les limites de la clé."""


@dataclass(frozen=True)
class ReleveForfait:
    """Consommation d'un forfait **publiée par le fournisseur** à travers sa CLI officielle."""

    acces: str
    fenetre: Fenetre
    nb: int
    taux: Decimal
    """Pourcentage consommé (0 à 100, parfois plus)."""
    instant: datetime
    reinitialisation: datetime | None = None
    famille: str | None = None
    """Famille de modèles visée (ex. `opus`) ; `None` : tous les modèles de l'accès."""

    def vise(self, modele: str | None) -> bool:
        """Le relevé répond-il à une limite sur `modele` (`None` : tout l'accès) ?"""
        if modele is None or self.famille is None:
            return modele is None and self.famille is None
        return de_la_famille(modele, self.famille)


def de_la_famille(modele: str, famille: str) -> bool:
    return famille.lower() in modele.lower()


DELAI_REPRISE_QUOTA = timedelta(hours=1)
"""Quota épuisé sans date de reprise donnée par la CLI : l'accès est tenu pour épuisé
pendant ce délai, après quoi une passe peut repartir (et le signaler de nouveau)."""
REPRISE_MAX = timedelta(days=45)
"""Reprise annoncée au-delà : tenue pour illisible (un forfait se renouvelle chaque mois)."""
UNITE_QUOTA_EPUISE = "quota_epuise"


@dataclass(frozen=True)
class SignalementQuota:
    """Quota d'un accès par abonnement épuisé, constaté par la CLI d'une passe (§ 3.5).

    Vient de l'événement `acces.quota_epuise` du journal (clôture de la passe).
    """

    acces: str
    instant: datetime
    reprise: datetime | None = None
    message: str = ""
    modele: str | None = None
    """Modèle de la passe."""
    famille: str | None = None
    """Famille de modèles visée par la limite ; `None` : tout l'accès."""
    fenetre: Fenetre | None = None
    nb: int = 1
    forfait: bool = False
    """Forfait épuisé pour de bon : sans date annoncée, la fenêtre configurée sert de repli.
    `False` : simple limite de débit, ou signalement antérieur à la session 30."""

    @property
    def reprise_lisible(self) -> bool:
        return (
            self.reprise is not None and self.instant < self.reprise <= self.instant + REPRISE_MAX
        )

    @property
    def fin(self) -> datetime:
        """Fin de l'épuisement : reprise annoncée, sinon `DELAI_REPRISE_QUOTA` après."""
        if self.reprise is not None and self.reprise_lisible:
            return self.reprise
        return self.instant + DELAI_REPRISE_QUOTA

    def fin_reglee(self, quotas: Iterable[LimiteQuota], fuseau: tzinfo) -> datetime:
        """Heure du fournisseur d'abord ; à défaut, prochain renouvellement réglé par le
        porteur pour cette fenêtre (le plus proche) ; à défaut, `fin`."""
        if self.reprise_lisible or not self.forfait:
            return self.fin
        fins = [
            fin
            for q in quotas
            if (q.ancre is not None or q.mode is ModeQuota.FORFAIT)
            and self.fenetre in (None, q.fenetre)
            and (self.fenetre is not q.fenetre or self.nb == q.nb)
            and (fin := bornes(q.fenetre, q.nb, self.instant, fuseau, q.ancre).fin) is not None
        ]
        return min(fins, default=self.fin)


def debut_fenetre(
    fenetre: Fenetre,
    nb: int,
    maintenant: datetime,
    fuseau: tzinfo,
    ancre: datetime | None = None,
) -> datetime:
    """Début de la période en cours (inclus), dans le fuseau de `maintenant`."""
    return bornes(fenetre, nb, maintenant, fuseau, ancre).debut.astimezone(maintenant.tzinfo)


def debut_mois_suivant(maintenant: datetime, fuseau: tzinfo) -> date:
    local = maintenant.astimezone(fuseau)
    return date(local.year + local.month // 12, local.month % 12 + 1, 1)


def periode(fenetre: Fenetre | None, maintenant: datetime, fuseau: tzinfo) -> str:
    """Identifiant de la période : `total`, `AAAA-MM` (mois civil) ou `glissante`."""
    if fenetre is None:
        return "total"
    if fenetre is Fenetre.MOIS:
        return maintenant.astimezone(fuseau).strftime("%Y-%m")
    return "glissante"


# --- Enveloppes -----------------------------------------------------------------------


class Perimetre(StrEnum):
    """Ce que couvre une enveloppe (`spec` § 4.4)."""

    PROJET_TOTAL = "PROJET_TOTAL"
    PROJET_MENSUEL = "PROJET_MENSUEL"
    ACCES_MENSUEL = "ACCES_MENSUEL"
    QUOTA = "QUOTA"
    QUOTA_EPUISE = "QUOTA_EPUISE"
    """Quota d'un abonnement épuisé, signalé par sa CLI officielle (session 20)."""


class SourceMesure(StrEnum):
    """D'où vient la consommation d'une enveloppe : l'écran le dit toujours."""

    MESURE = "MESURE"
    """Somme de ce que les passes ont rapporté."""
    ESTIME = "ESTIME"
    """Calculée sur une allocation déclarée ou étalonnée, ou sur des coûts estimés."""
    PUBLIE = "PUBLIE"
    """Pourcentage publié par le fournisseur."""
    NON_MESURE = "NON_MESURE"
    """Rien ne permet de la connaître : jamais affichée comme 0."""


@dataclass(frozen=True)
class Enveloppe:
    """Un plafond appliqué, et ce qui y est déjà consommé sur sa période."""

    perimetre: Perimetre
    limite: Decimal
    consomme: Decimal
    periode: str
    unite: str = EUR
    acces: str | None = None
    """`None` : l'enveloppe couvre tout le projet ; sinon, les passes de cet accès."""
    fenetre: Fenetre | None = None
    nb: int = 1
    arret: Decimal = CENT
    """Seuil d'arrêt, en pourcentage de la limite."""
    source: SourceMesure = SourceMesure.MESURE
    non_mesurees: int = 0
    """Passes de la période dont la consommation n'est pas connue."""
    cible: str | None = None
    """Modèle ou famille de modèles visé, tel qu'affiché."""
    modeles: tuple[str, ...] | None = None
    """Modèles concernés ; `None` : tous ceux de l'accès."""
    reinitialisation: datetime | None = None
    """Fin de la période, ou libération d'une fenêtre glissante atteinte ; `None` : inconnue."""
    quantite: Decimal | None = None
    """Forfait : quantité mesurée par les passes sur la période, dans `unite_quantite`."""
    allocation: Decimal | None = None
    """Forfait : allocation déclarée ou étalonnée qui sert à l'estimation."""
    unite_quantite: str | None = None
    ancree: bool = False
    releve_le: datetime | None = None
    """Pourcentage publié : quand il a été lu."""
    unite_rapportee: str | None = None
    """Unité que la CLI rapporte, quand elle diffère de celle de la limite : la limite ne
    mesure alors rien."""
    partagee: bool = False
    """Limite d'une clé partagée : `consomme` est la somme de tous ses projets."""
    quantite_projet: Decimal | None = None
    """Clé partagée : ce que ce projet a mesuré, dans l'unité de la quantité."""

    @property
    def cle(self) -> str:
        """Identifiant stable de l'enveloppe sur sa période (dédoublonnage des escalades)."""
        parties = [self.perimetre.value, self.acces or "projet", self.unite]
        if self.cible is not None:
            parties.append(f"modele:{self.cible}")
        if self.fenetre is not None and self.fenetre is not Fenetre.MOIS:
            parties.append(f"{self.nb}{self.fenetre.value}")
        parties.append(self.periode)
        return "/".join(parties)

    @property
    def cle_sans_periode(self) -> str:
        """Identifiant de la limite elle-même : le même le mois suivant."""
        return self.cle.removesuffix(self.periode)

    @property
    def taux(self) -> Decimal:
        """Consommation en pourcentage du plafond ; un plafond nul est atteint d'emblée."""
        if self.limite <= 0:
            return CENT
        return self.consomme * CENT / self.limite

    @property
    def plafond(self) -> Decimal:
        """Ce qui ne doit pas être dépassé : la limite ramenée au seuil d'arrêt."""
        return self.limite * self.arret / CENT

    @property
    def atteinte(self) -> bool:
        """Seuil d'arrêt atteint : plus aucune passe ne démarre sur ce périmètre."""
        return self.consomme >= self.plafond

    def concerne(self, acces: str | None, modele: str | None = None) -> bool:
        if self.acces is not None and self.acces != acces:
            return False
        return self.modeles is None or modele in self.modeles

    @property
    def libelle(self) -> str:
        modele = f", modèle {self.cible}" if self.cible is not None else ""
        match self.perimetre:
            case Perimetre.PROJET_TOTAL:
                return "plafond total du projet"
            case Perimetre.PROJET_MENSUEL:
                return f"plafond mensuel du projet ({self.periode})"
            case Perimetre.ACCES_MENSUEL:
                return f"plafond mensuel de l'accès « {self.acces} » ({self.periode})"
            case Perimetre.QUOTA if self.unite == POURCENT:
                return f"forfait de l'abonnement « {self.acces} » ({_duree(self)}{modele})"
            case Perimetre.QUOTA if self.unite == EUR:
                return f"plafond de l'accès « {self.acces} » ({_duree(self)}{modele})"
            case Perimetre.QUOTA:
                unite = "en dollars" if self.unite == UNITE_DOLLARS_CLI else f"« {self.unite} »"
                return f"quota {unite} de l'abonnement « {self.acces} » ({_duree(self)}{modele})"
            case Perimetre.QUOTA_EPUISE:
                return (
                    f"quota de l'abonnement « {self.acces} » (épuisé, signalé par sa CLI{modele})"
                )


def _duree(enveloppe: Enveloppe) -> str:
    nb, s = enveloppe.nb, "s" if enveloppe.nb > 1 else ""
    match enveloppe.fenetre:
        case Fenetre.HEURE:
            return f"{nb} h glissante{s}"
        case Fenetre.SEMAINE if enveloppe.ancree:
            return f"{nb} semaine{s} depuis le {enveloppe.periode}"
        case Fenetre.SEMAINE:
            return f"{nb} semaine{s} glissante{s}"
        case _:
            return enveloppe.periode


def _somme(depenses: Iterable[Depense], depuis: datetime | None = None) -> Decimal:
    return sum(
        (d.montant_eur for d in depenses if depuis is None or d.instant >= depuis), Decimal(0)
    )


def _source_eur(depenses: Iterable[Depense], depuis: datetime | None = None) -> SourceMesure:
    """Un montant en euros est dit estimé dès qu'une de ses dépenses l'est."""
    estimee = any(
        not d.mesuree and d.montant_eur > 0 and (depuis is None or d.instant >= depuis)
        for d in depenses
    )
    return SourceMesure.ESTIME if estimee else SourceMesure.MESURE


def enveloppes(
    plafonds: PlafondsProjet,
    depenses: Sequence[Depense],
    maintenant: datetime,
    fuseau: tzinfo,
    signalements: Sequence[SignalementQuota] = (),
    releves: Sequence[ReleveForfait] = (),
) -> tuple[Enveloppe, ...]:
    """Toutes les enveloppes du projet, avec leur consommation à `maintenant`.

    Un quota épuisé signalé par une CLI et pas encore échu donne une enveloppe atteinte
    (`QUOTA_EPUISE`) sur son accès : aucune passe n'y démarre (RG-07), une escalade Budget
    est levée (une par signalement) et la sélection écarte l'accès (`quota_epuise`).
    """
    resultat: list[Enveloppe] = []
    # Une clé partagée apporte les dépenses des autres projets : elles ne comptent que dans ses
    # quotas, jamais dans les budgets de celui-ci.
    toutes, depenses = depenses, [d for d in depenses if not d.autre_projet]
    mois = bornes(Fenetre.MOIS, 1, maintenant, fuseau)
    id_mois = periode(Fenetre.MOIS, maintenant, fuseau)
    if plafonds.total_eur is not None:
        resultat.append(
            Enveloppe(
                Perimetre.PROJET_TOTAL,
                plafonds.total_eur,
                _somme(depenses),
                "total",
                source=_source_eur(depenses),
            )
        )
    if plafonds.mensuel_eur is not None:
        resultat.append(
            Enveloppe(
                Perimetre.PROJET_MENSUEL,
                plafonds.mensuel_eur,
                _somme(depenses, mois.debut),
                id_mois,
                fenetre=Fenetre.MOIS,
                source=_source_eur(depenses, mois.debut),
                reinitialisation=mois.fin,
            )
        )
    for acces in plafonds.acces:
        de_la_cle = [d for d in toutes if d.acces == acces.nom]
        siennes = [d for d in de_la_cle if not d.autre_projet]
        if acces.plafond_mensuel_eur is not None:
            resultat.append(
                Enveloppe(
                    Perimetre.ACCES_MENSUEL,
                    acces.plafond_mensuel_eur,
                    _somme(siennes, mois.debut),
                    id_mois,
                    acces=acces.nom,
                    fenetre=Fenetre.MOIS,
                    arret=acces.arret_pct,
                    source=_source_eur(siennes, mois.debut),
                    reinitialisation=mois.fin,
                )
            )
        siens = [r for r in releves if r.acces == acces.nom]
        for quota in acces.quotas:
            du_modele = [d for d in de_la_cle if quota.modele in (None, d.modele)]
            if quota.mode is ModeQuota.FORFAIT:
                env = _enveloppe_forfait(acces, quota, du_modele, siens, maintenant, fuseau)
            else:
                env = _enveloppe_quantite(acces, quota, du_modele, maintenant, fuseau)
            if acces.partagee:
                env = _avec_part_du_projet(env, acces, quota, du_modele, maintenant, fuseau)
            resultat.append(env)
        resultat.extend(_enveloppes_epuisees(acces, signalements, maintenant, fuseau))
    return tuple(resultat)


def _avec_part_du_projet(
    env: Enveloppe,
    acces: Acces,
    quota: LimiteQuota,
    depenses: Iterable[Depense],
    maintenant: datetime,
    fuseau: tzinfo,
) -> Enveloppe:
    """Ce que ce projet a consommé de la limite commune. Un pourcentage publié par le fournisseur ne
    dit pas à qui il revient : seule la quantité mesurée se répartit."""
    debut = bornes(quota.fenetre, quota.nb, maintenant, fuseau, quota.ancre).debut
    en_euros = acces.type_acces is TypeAcces.CLE_API
    unite = env.unite_quantite if quota.mode is ModeQuota.FORFAIT else quota.unite
    propres = [d for d in depenses if not d.autre_projet]
    mesures, _ = _mesures(propres, unite or "", debut, en_euros)
    return replace(env, partagee=True, quantite_projet=_total(mesures))


def _base_quota(
    acces: Acces, quota: LimiteQuota, maintenant: datetime, fuseau: tzinfo
) -> Enveloppe:
    """Enveloppe d'un quota, sans sa consommation."""
    ancree = quota.ancre is not None and quota.fenetre is not Fenetre.HEURE
    debut = bornes(quota.fenetre, quota.nb, maintenant, fuseau, quota.ancre).debut
    return Enveloppe(
        Perimetre.QUOTA,
        quota.limite if quota.limite is not None else Decimal(0),
        Decimal(0),
        debut.astimezone(fuseau).strftime("%Y-%m-%d")
        if ancree
        else periode(quota.fenetre, maintenant, fuseau),
        unite=quota.unite,
        acces=acces.nom,
        fenetre=quota.fenetre,
        nb=quota.nb,
        arret=quota.arret,
        cible=quota.modele,
        modeles=(quota.modele,) if quota.modele is not None else None,
        ancree=ancree,
    )


def _mesures(
    depenses: Iterable[Depense], unite: str, depuis: datetime, en_euros: bool
) -> tuple[list[tuple[datetime, Decimal]], int]:
    """Quantités de la période dans `unite`, et nombre de passes sans quantité connue."""
    mesures: list[tuple[datetime, Decimal]] = []
    inconnues = 0
    for d in depenses:
        if d.instant < depuis:
            continue
        if en_euros:
            mesures.append((d.instant, d.montant_eur))
        elif d.quantite is not None and d.unite == unite:
            mesures.append((d.instant, d.quantite))
        else:
            inconnues += 1
    return mesures, inconnues


def _total(mesures: Iterable[tuple[datetime, Decimal]]) -> Decimal:
    return sum((q for _, q in mesures), Decimal(0))


def _fin_ou_liberation(
    quota: LimiteQuota,
    fin: datetime | None,
    mesures: Sequence[tuple[datetime, Decimal]],
    plafond: Decimal,
) -> datetime | None:
    """Fin d'une fenêtre civile ou ancrée ; fenêtre glissante atteinte : sa libération."""
    duree = duree_glissante(quota.fenetre, quota.nb)
    if fin is not None or duree is None or _total(mesures) < plafond:
        return fin
    return liberation(mesures, plafond, duree)


def _enveloppe_quantite(
    acces: Acces,
    quota: LimiteQuota,
    depenses: Sequence[Depense],
    maintenant: datetime,
    fuseau: tzinfo,
) -> Enveloppe:
    base = _base_quota(acces, quota, maintenant, fuseau)
    fenetre = bornes(quota.fenetre, quota.nb, maintenant, fuseau, quota.ancre)
    en_euros = acces.type_acces is TypeAcces.CLE_API
    mesures, inconnues = _mesures(depenses, quota.unite, fenetre.debut, en_euros)
    consomme = _total(mesures)
    source = SourceMesure.NON_MESURE if inconnues and not mesures else SourceMesure.MESURE
    if en_euros:
        source = _source_eur(depenses, fenetre.debut)
    return replace(
        base,
        consomme=consomme,
        source=source,
        non_mesurees=inconnues,
        unite_rapportee=None if en_euros else _autre_unite(depenses, quota.unite),
        reinitialisation=_fin_ou_liberation(quota, fenetre.fin, mesures, base.plafond),
    )


def _enveloppe_forfait(
    acces: Acces,
    quota: LimiteQuota,
    depenses: Sequence[Depense],
    releves: Sequence[ReleveForfait],
    maintenant: datetime,
    fuseau: tzinfo,
) -> Enveloppe:
    """Pourcentage du forfait : publié, sinon estimé, sinon non mesuré (jamais inventé)."""
    fenetre = bornes(quota.fenetre, quota.nb, maintenant, fuseau, quota.ancre)
    unite = quota.unite or _derniere_unite(depenses)
    base = replace(
        _base_quota(acces, quota, maintenant, fuseau),
        limite=CENT,
        unite=POURCENT,
        unite_rapportee=_autre_unite(depenses, unite),
    )
    siens = [
        r
        for r in releves
        if (r.fenetre, r.nb) == (quota.fenetre, quota.nb)
        and r.vise(quota.modele)
        and r.instant <= maintenant
    ]
    dernier = max(siens, key=lambda r: (r.instant, r.taux), default=None)
    debut = fenetre.debut
    if dernier is not None:
        fin = dernier.reinitialisation
        if fin is not None and fin > maintenant:
            local = fin.astimezone(fuseau)
            mesures, inconnues = _mesures(depenses, unite, debut, False)
            return replace(
                base,
                consomme=dernier.taux,
                source=SourceMesure.PUBLIE,
                releve_le=dernier.instant,
                reinitialisation=fin,
                periode=base.periode
                if quota.fenetre is Fenetre.HEURE
                else f"jusqu'au {local.strftime('%Y-%m-%d')}",
                quantite=_total(mesures) if mesures else None,
                unite_quantite=unite or None,
            )
        if fin is None and dernier.instant >= debut:
            return replace(
                base,
                consomme=dernier.taux,
                source=SourceMesure.PUBLIE,
                releve_le=dernier.instant,
                reinitialisation=fenetre.fin,
            )
        # Relevé échu : le fournisseur a réinitialisé, on ne compte que ce qui suit.
        debut = max(debut, fin) if fin is not None else debut
    mesures, inconnues = _mesures(depenses, unite, debut, False)
    allocation = quota.limite or _allocation_etalonnee(quota, depenses, unite, fuseau)
    etalon = quota.etalon
    if etalon is not None and debut <= etalon.instant <= maintenant:
        apres = [m for m in mesures if m[0] > etalon.instant]
        parts = [(etalon.instant, etalon.taux)]
        inconnues = sum(
            1
            for d in depenses
            if d.instant > etalon.instant and (d.quantite is None or d.unite != unite)
        )
        if allocation is not None:
            parts += [(i, q * CENT / allocation) for i, q in apres]
        else:
            inconnues += len(apres)
    elif allocation is not None and (mesures or not inconnues):
        parts = [(i, q * CENT / allocation) for i, q in mesures]
    else:
        return replace(
            base,
            source=SourceMesure.NON_MESURE,
            non_mesurees=inconnues + len(mesures),
            reinitialisation=fenetre.fin,
            quantite=_total(mesures) if mesures else None,
            unite_quantite=unite or None,
        )
    return replace(
        base,
        consomme=_total(parts),
        source=SourceMesure.ESTIME,
        non_mesurees=inconnues,
        reinitialisation=_fin_ou_liberation(quota, fenetre.fin, parts, base.plafond),
        quantite=_total(mesures) if mesures else None,
        allocation=allocation,
        unite_quantite=unite or None,
    )


def _derniere_unite(depenses: Iterable[Depense]) -> str:
    """Unité rapportée par la dernière passe mesurée (une CLI n'en rapporte qu'une)."""
    mesurees = [d for d in depenses if d.quantite is not None and d.unite]
    derniere = max(mesurees, key=lambda d: d.instant, default=None)
    return (derniere.unite or "") if derniere is not None else ""


def _autre_unite(depenses: Iterable[Depense], unite: str) -> str | None:
    rapportee = _derniere_unite(depenses)
    return rapportee if unite and rapportee and rapportee != unite else None


def _allocation_etalonnee(
    quota: LimiteQuota, depenses: Iterable[Depense], unite: str, fuseau: tzinfo
) -> Decimal | None:
    """Allocation déduite du relevé du porteur : ce que Cadence avait mesuré à cet instant,
    rapporté au pourcentage affiché. `None` si rien n'avait été mesuré."""
    etalon = quota.etalon
    if etalon is None or etalon.taux <= 0:
        return None
    debut = bornes(quota.fenetre, quota.nb, etalon.instant, fuseau, quota.ancre).debut
    mesures, _ = _mesures((d for d in depenses if d.instant <= etalon.instant), unite, debut, False)
    consomme = _total(mesures)
    return consomme * CENT / etalon.taux if consomme > 0 else None


def _enveloppes_epuisees(
    acces: Acces,
    signalements: Iterable[SignalementQuota],
    maintenant: datetime,
    fuseau: tzinfo,
) -> list[Enveloppe]:
    """Une enveloppe atteinte par portée (tout l'accès, ou une famille de modèles)."""
    fins: dict[str | None, tuple[datetime, frozenset[str]]] = {}
    for sig in signalements:
        if sig.acces != acces.nom:
            continue
        fin = sig.fin_reglee(acces.quotas, fuseau)
        if fin <= maintenant:
            continue
        famille = sig.famille
        modeles = frozenset(
            m for m in acces.modeles if famille is not None and de_la_famille(m, famille)
        )
        if not modeles:
            # Famille inconnue de l'accès : par prudence, tout l'accès est tenu pour épuisé.
            famille = None
        connue = fins.get(famille)
        fins[famille] = (max(fin, connue[0]) if connue else fin, modeles)
    return [
        Enveloppe(
            Perimetre.QUOTA_EPUISE,
            Decimal(1),
            Decimal(1),
            f"jusqu'au {fin.astimezone(UTC).strftime('%Y-%m-%dT%H:%MZ')}",
            unite=UNITE_QUOTA_EPUISE,
            acces=acces.nom,
            source=SourceMesure.PUBLIE,
            cible=famille,
            modeles=tuple(sorted(modeles)) if famille is not None else None,
            reinitialisation=fin,
        )
        for famille, (fin, modeles) in sorted(fins.items(), key=lambda f: f[0] or "")
    ]


def acces_epuises(liste: Iterable[Enveloppe]) -> frozenset[str]:
    """Accès dont tout le quota est épuisé (signalé par une CLI)."""
    return frozenset(
        e.acces
        for e in liste
        if e.perimetre is Perimetre.QUOTA_EPUISE and e.acces is not None and e.modeles is None
    )


def quota_epuise(liste: Iterable[Enveloppe], acces: str | None, modele: str | None) -> bool:
    """Le couple (accès, modèle) est épuisé d'après sa CLI : à écarter par la sélection
    (bascule vers un autre accès, `spec` § 3.5, session 21)."""
    return any(e.perimetre is Perimetre.QUOTA_EPUISE and e.concerne(acces, modele) for e in liste)


# --- Arrêt et reprise d'un accès (session 30) ------------------------------------------


@dataclass(frozen=True)
class ArretAcces:
    """Un accès (ou un de ses modèles) qui ne lance plus rien, et quand il reprendra."""

    acces: str
    cible: str | None
    """Modèle ou famille de modèles ; `None` : tout l'accès."""
    enveloppe: Enveloppe
    """Limite atteinte qui se libère le plus tard : c'est elle qui fixe la reprise."""
    nb_limites: int = 1

    @property
    def reprise(self) -> datetime | None:
        return self.enveloppe.reinitialisation

    @property
    def cle(self) -> str:
        return self.acces if self.cible is None else f"{self.acces}/{self.cible}"


def arrets(liste: Iterable[Enveloppe]) -> tuple[ArretAcces, ...]:
    """Accès et modèles arrêtés. Plusieurs fenêtres atteintes : la reprise est la plus tardive
    (une reprise inconnue l'emporte, elle dépend du porteur)."""
    groupes: dict[tuple[str, str | None], list[Enveloppe]] = {}
    for e in liste:
        if e.acces is not None and e.atteinte:
            groupes.setdefault((e.acces, e.cible), []).append(e)

    def tardive(e: Enveloppe) -> tuple[bool, datetime]:
        return e.reinitialisation is None, e.reinitialisation or datetime.min.replace(tzinfo=UTC)

    return tuple(
        ArretAcces(acces, cible, max(groupe, key=tardive), len(groupe))
        for (acces, cible), groupe in sorted(
            groupes.items(), key=lambda g: (g[0][0], g[0][1] or "")
        )
    )


def prochaine_reprise(liste: Iterable[Enveloppe], maintenant: datetime) -> datetime | None:
    """Prochain instant où une limite atteinte se libère : l'ordonnancement s'y réveille."""
    return min(
        (
            e.reinitialisation
            for e in liste
            if e.atteinte and e.reinitialisation is not None and e.reinitialisation > maintenant
        ),
        default=None,
    )


def releves_sans_limite(
    plafonds: PlafondsProjet, releves: Iterable[ReleveForfait], maintenant: datetime
) -> tuple[ReleveForfait, ...]:
    """Derniers relevés publiés, encore valables, qu'aucune limite en pourcentage ne suit :
    pour information, ils n'arrêtent rien."""
    suivis = {
        (a.nom, q.fenetre, q.nb, q.modele)
        for a in plafonds.acces
        for q in a.quotas
        if q.mode is ModeQuota.FORFAIT
    }
    derniers: dict[tuple[str, Fenetre, int, str | None], ReleveForfait] = {}
    for r in sorted(releves, key=lambda r: (r.instant, r.taux)):
        derniers[(r.acces, r.fenetre, r.nb, r.famille)] = r
    return tuple(
        r
        for _, r in sorted(derniers.items(), key=lambda d: (*d[0][:3], d[0][3] or ""))
        if r.reinitialisation is not None
        and r.reinitialisation > maintenant
        and not any(
            (nom, fenetre, nb) == (r.acces, r.fenetre, r.nb) and r.vise(modele)
            for nom, fenetre, nb, modele in suivis
        )
    )


@dataclass(frozen=True)
class SuiviModele:
    """Consommation d'un modèle d'un accès sur une période, dans une unité."""

    modele: str | None
    appels: int
    montant_eur: Decimal
    quantite: Decimal | None
    """`None` : aucune consommation rapportée (non mesurée)."""
    unite: str | None
    non_mesures: int


def suivi_par_modele(
    depenses: Iterable[Depense], acces: str, depuis: datetime
) -> tuple[SuiviModele, ...]:
    """Suivi par modèle à l'intérieur d'un accès, avec ou sans limite réglée. Des unités
    différentes ne s'additionnent pas ; un appel sans quantité rejoint l'unité du modèle."""
    groupes: dict[tuple[str | None, str | None], list[Depense]] = {}
    unites: dict[str | None, str | None] = {}
    siennes = sorted(
        (d for d in depenses if d.acces == acces and d.instant >= depuis and not d.autre_projet),
        key=lambda d: d.instant,
    )
    for d in siennes:
        if d.quantite is not None and d.unite:
            unites[d.modele] = d.unite
    for d in siennes:
        unite = d.unite if d.quantite is not None else unites.get(d.modele)
        groupes.setdefault((d.modele, unite), []).append(d)
    return tuple(
        SuiviModele(
            modele,
            len(groupe),
            _somme(groupe),
            sum(mesurees, Decimal(0)) if mesurees else None,
            unite,
            len(groupe) - len(mesurees),
        )
        for (modele, unite), groupe in sorted(
            groupes.items(), key=lambda g: (g[0][0] or "~", g[0][1] or "")
        )
        for mesurees in ([d.quantite for d in groupe if d.quantite is not None],)
    )


# --- Lancement d'une passe (RG-07) ----------------------------------------------------


def enveloppe_bloquante(
    liste: Iterable[Enveloppe],
    acces: str | None,
    cout_estime_eur: Decimal,
    modele: str | None = None,
) -> Enveloppe | None:
    """Première enveloppe qui interdit de lancer la passe, ou `None` si elle peut partir.

    Une enveloppe concernée (projet, accès de la passe, ou son modèle) bloque quand son seuil
    d'arrêt est atteint ou, pour une enveloppe en euros, quand le coût engagé plus le coût
    estimé de la passe le dépasserait (RG-07). Les autres accès ne sont pas concernés.
    """
    return next(iter(enveloppes_bloquantes(liste, acces, cout_estime_eur, modele)), None)


def arrete_la_passe(e: Enveloppe, cout_estime_eur: Decimal) -> bool:
    """Cette enveloppe, si elle concerne la passe, interdit-elle de la lancer ?"""
    return e.atteinte or (e.unite == EUR and e.consomme + cout_estime_eur > e.plafond)


def enveloppes_bloquantes(
    liste: Iterable[Enveloppe], acces: str | None, cout_estime_eur: Decimal, modele: str | None
) -> list[Enveloppe]:
    """Toutes les enveloppes qui interdisent de lancer la passe (`enveloppe_bloquante`)."""
    return [e for e in liste if e.concerne(acces, modele) and arrete_la_passe(e, cout_estime_eur)]


@dataclass(frozen=True)
class Blocage:
    """Ce qui empêche une passe de partir, et quand elle le pourra."""

    acces: str | None
    enveloppe: Enveloppe
    """La limite qui se libère en dernier."""
    porteur: bool
    """Rien ne se libère seul : il faut relever une limite."""

    @property
    def reprise(self) -> datetime | None:
        """`None` : pas d'heure connue (`porteur`, ou marge d'une fenêtre glissante)."""
        return None if self.porteur else self.enveloppe.reinitialisation


def _se_libere_seule(e: Enveloppe, cout_estime_eur: Decimal) -> bool:
    if e.plafond <= 0 or (e.unite == EUR and cout_estime_eur > e.plafond):
        return False
    return e.fenetre is not None or e.reinitialisation is not None


def blocage(
    liste: Iterable[Enveloppe], acces: str | None, cout_estime_eur: Decimal, modele: str | None
) -> Blocage | None:
    """Toutes les limites atteintes doivent se libérer : la plus tardive donne la reprise."""
    bloquantes = enveloppes_bloquantes(liste, acces, cout_estime_eur, modele)
    if not bloquantes:
        return None

    def tardive(e: Enveloppe) -> tuple[bool, bool, datetime]:
        fin = e.reinitialisation
        return (
            not _se_libere_seule(e, cout_estime_eur),
            fin is None,
            fin or datetime.min.replace(tzinfo=UTC),
        )

    derniere = max(bloquantes, key=tardive)
    return Blocage(acces, derniere, not _se_libere_seule(derniere, cout_estime_eur))


def premier_libere(blocages: Iterable[Blocage]) -> Blocage | None:
    """Parmi les modèles possibles, celui dont l'accès reprend le plus tôt."""
    return min(
        blocages,
        key=lambda b: (
            b.porteur,
            b.reprise is None,
            b.reprise or datetime.max.replace(tzinfo=UTC),
            b.acces or "",
        ),
        default=None,
    )


def texte_blocage(b: Blocage, fuseau: tzinfo) -> str:
    """Phrase montrée au porteur : ce qui bloque et ce qui débloquera."""
    if b.porteur:
        suite = "Relevez la limite dans Réglages pour reprendre."
    elif b.reprise is None:
        suite = "Reprise automatique dès que la fenêtre glissante aura libéré assez de marge."
    else:
        local = b.reprise.astimezone(fuseau)
        suite = f"Reprise automatique le {local.strftime('%d/%m/%Y à %H:%M')}."
    libelle = b.enveloppe.libelle
    return f"Limite atteinte : {libelle}. {suite}"


def reserver(
    liste: Iterable[Enveloppe],
    acces: str | None,
    cout_estime_eur: Decimal,
    modele: str | None = None,
) -> tuple[Enveloppe, ...]:
    """Enveloppes après l'engagement du coût estimé d'une passe lancée dans le même tour."""
    return tuple(
        replace(e, consomme=e.consomme + cout_estime_eur)
        if e.concerne(acces, modele) and e.unite == EUR
        else e
        for e in liste
    )


def enveloppe_la_plus_serree(
    liste: Iterable[Enveloppe], acces: str | None, modele: str | None = None
) -> Enveloppe | None:
    """Enveloppe en euros concernée qui laisse la plus petite marge (pour la garde RG-07)."""
    candidates = [e for e in liste if e.concerne(acces, modele) and e.unite == EUR]
    return min(candidates, key=lambda e: (e.plafond - e.consomme, e.cle), default=None)


def plafond_passe_depasse(cout_eur: Decimal, plafond_eur: Decimal | None) -> bool:
    """La passe a dépensé plus que son propre plafond : elle est arrêtée net (§ 4.4)."""
    return plafond_eur is not None and cout_eur > plafond_eur


# --- Seuils d'alerte ------------------------------------------------------------------


@dataclass(frozen=True)
class SeuilFranchi:
    enveloppe: Enveloppe
    seuil: Decimal

    @property
    def cle(self) -> str:
        return f"{self.enveloppe.cle}@{self.seuil.normalize():f}"


def seuils_franchis(
    liste: Iterable[Enveloppe], seuils: Iterable[Decimal]
) -> tuple[SeuilFranchi, ...]:
    """Seuils atteints ou dépassés, pour chaque enveloppe.

    Un quota épuisé signalé par une CLI (`QUOTA_EPUISE`) n'a pas de progression : seul son
    plus haut seuil compte (une seule escalade par signalement). Un seuil d'arrêt réglé sous
    la limite est aussi un seuil d'alerte : un accès ne s'arrête jamais en silence.
    """
    ordonnes = sorted(set(seuils))

    def de_l_enveloppe(e: Enveloppe) -> list[Decimal]:
        if e.perimetre is Perimetre.QUOTA_EPUISE:
            return ordonnes[-1:]
        return sorted({*ordonnes, e.arret}) if e.arret < CENT else ordonnes

    return tuple(SeuilFranchi(e, s) for e in liste for s in de_l_enveloppe(e) if e.taux >= s)


@dataclass(frozen=True)
class VariationSeuils:
    nouveaux: tuple[SeuilFranchi, ...]
    """Franchis maintenant et pas encore signalés : une escalade chacun."""
    retablis: tuple[str, ...]
    """Clés signalées qui ne sont plus franchies (limite relevée, fenêtre glissée)."""


def variation_seuils(franchis: Iterable[SeuilFranchi], signales: Iterable[str]) -> VariationSeuils:
    """Compare les seuils franchis à ceux déjà signalés : jamais deux escalades pour un seuil.

    Un seuil rétabli (passé de nouveau sous la limite) pourra être signalé de nouveau s'il
    est franchi plus tard. Une nouvelle période (mois suivant) a de nouvelles clés.
    """
    deja = frozenset(signales)
    liste = tuple(franchis)
    courants = {f.cle for f in liste}
    nouveaux = tuple(f for f in liste if f.cle not in deja)
    return VariationSeuils(nouveaux, tuple(sorted(deja - courants)))


# --- Estimation avant lancement (§ 3.9) ------------------------------------------------


@dataclass(frozen=True)
class CoutPasse:
    """Coût d'une passe terminée du projet, pour l'estimation."""

    type_passe: TypePasse
    modele: str
    cout_eur: Decimal


class SourceEstimation(StrEnum):
    """D'où vient le coût estimé d'une passe (`spec` § 3.9)."""

    MEDIANE = "MEDIANE"
    """Médiane des passes de même type et de même modèle sur le projet."""
    DEFAUT_MODELE = "DEFAUT_MODELE"
    """Pas d'historique : valeur par défaut du modèle dans la grille tarifaire."""
    DEFAUT_GRILLE = "DEFAUT_GRILLE"
    """Ni historique ni valeur du modèle : estimation par défaut de la grille."""


@dataclass(frozen=True)
class Estimation:
    """Coût estimé de la prochaine passe d'une session, et ce qui l'a fixé."""

    type_passe: TypePasse
    modele: str | None
    montant_eur: Decimal
    source: SourceEstimation

    @property
    def par_defaut(self) -> bool:
        return self.source is not SourceEstimation.MEDIANE


def estimer(
    type_passe: TypePasse,
    modele: str | None,
    historique: Iterable[CoutPasse],
    defaut_modele: Decimal | None,
    defaut: Decimal,
) -> Estimation:
    """Médiane des passes de même type et de même modèle, sinon défaut du modèle, sinon défaut.

    Jamais 0 € par repli implicite : la source dit toujours d'où vient le montant.
    """
    semblables = [
        c.cout_eur for c in historique if c.type_passe is type_passe and c.modele == modele
    ]
    if semblables:
        mediane = Decimal(statistics.median(semblables))
        return Estimation(type_passe, modele, mediane, SourceEstimation.MEDIANE)
    if defaut_modele is not None:
        return Estimation(type_passe, modele, defaut_modele, SourceEstimation.DEFAUT_MODELE)
    return Estimation(type_passe, modele, defaut, SourceEstimation.DEFAUT_GRILLE)


def estimer_cout(
    type_passe: TypePasse,
    modele: str | None,
    historique: Iterable[CoutPasse],
    defaut_modele: Decimal | None,
    defaut: Decimal,
) -> Decimal:
    """Montant seul de `estimer`."""
    return estimer(type_passe, modele, historique, defaut_modele, defaut).montant_eur


# --- Grille tarifaire (§ 3.9) ---------------------------------------------------------

PREFIXE_SERVICE = "service-"
"""Début de l'identifiant d'un service ajouté par son adresse (session 34) : il ne se confond pas
avec un fournisseur du registre."""


@dataclass(frozen=True)
class TarifLong:
    """Tarif de tout appel qui lit plus de `seuil` jetons (session 34)."""

    seuil: int
    entree_eur_par_million: Decimal
    sortie_eur_par_million: Decimal


@dataclass(frozen=True)
class TarifModele:
    fournisseur: str
    entree_eur_par_million: Decimal | None = None
    sortie_eur_par_million: Decimal | None = None
    cout_defaut_passe_eur: Decimal | None = None
    long: TarifLong | None = None


@dataclass(frozen=True)
class GrilleTarifaire:
    """Grille datée, tenue à la main dans un fichier de configuration (jamais devinée), et
    tarifs confirmés par le porteur dans l'interface (session 34)."""

    date: date
    cout_defaut_passe_eur: Decimal
    """Estimation d'une passe d'un modèle sans historique ni valeur propre."""
    modeles: Mapping[str, TarifModele] = field(default_factory=dict)
    confirmes: Mapping[tuple[str, str], TarifModele] = field(default_factory=dict)
    """Tarifs confirmés par le porteur, par (fournisseur, modèle) : deux services peuvent donner
    des prix différents au même nom. Ils passent avant ceux du fichier."""

    def tarif(self, fournisseur: str, modele: str) -> TarifModele | None:
        """Tarif d'un modèle chez un fournisseur. Celui du fichier ne connaît que le nom du
        modèle : il ne vaut pas pour un service ajouté par son adresse, qui fixe ses prix."""
        confirme = self.confirmes.get((fournisseur, modele))
        if confirme is not None or fournisseur.startswith(PREFIXE_SERVICE):
            return confirme
        return self.modeles.get(modele)

    def facturable(self, fournisseur: str, modele: str) -> bool:
        tarif = self.tarif(fournisseur, modele)
        return tarif is not None and cout_jetons(tarif, 0, 0) is not None

    def defaut_du_modele(self, modele: str | None) -> Decimal | None:
        tarif = self.modeles.get(modele) if modele is not None else None
        return tarif.cout_defaut_passe_eur if tarif is not None else None


def cout_jetons(tarif: TarifModele, jetons_entree: int, jetons_sortie: int) -> Decimal | None:
    """Coût d'un appel mesuré en jetons, ou `None` si la grille n'a pas les tarifs du modèle."""
    if tarif.entree_eur_par_million is None or tarif.sortie_eur_par_million is None:
        return None
    entree, sortie = tarif.entree_eur_par_million, tarif.sortie_eur_par_million
    if tarif.long is not None and jetons_entree > tarif.long.seuil:
        entree, sortie = tarif.long.entree_eur_par_million, tarif.long.sortie_eur_par_million
    return (Decimal(jetons_entree) * entree + Decimal(jetons_sortie) * sortie) / Decimal(1_000_000)


# --- Escalade Budget (§ 2.6, 4.4) -----------------------------------------------------


@dataclass(frozen=True)
class TexteEscaladeBudget:
    question: str
    contexte: str
    bloque: str
    options: tuple[str, ...]
    recommandation: str


# --- Affichage en français (`docs/DESIGN.md`, principe 8) -----------------------------

ESPACE_INSECABLE = "\u00a0"
"""Avant l'unité (« 0,20 € »), comme `Intl.NumberFormat("fr-FR")` côté interface."""
ESPACE_FINE = "\u202f"
"""Séparateur des milliers et espace avant « % », comme `Intl.NumberFormat("fr-FR")`."""


def nombre_fr(valeur: Decimal, decimales: int) -> str:
    """Nombre arrondi au plus proche (0,005 → 0,01), virgule décimale, milliers séparés."""
    arrondi = valeur.quantize(Decimal(1).scaleb(-decimales), rounding=ROUND_HALF_UP)
    signe = "-" if arrondi < 0 else ""
    entier, _, fraction = f"{abs(arrondi):f}".partition(".")
    groupes: list[str] = []
    while len(entier) > 3:
        groupes.insert(0, entier[-3:])
        entier = entier[:-3]
    groupes.insert(0, entier)
    texte = ESPACE_FINE.join(groupes)
    return f"{signe}{texte},{fraction}" if fraction else f"{signe}{texte}"


SYMBOLES = {EUR: "€", UNITE_DOLLARS_CLI: "$"}


def montant_fr(valeur: Decimal, unite: str = EUR) -> str:
    """« 1 234,50 € », ou « 3,00 requetes » pour un quota."""
    if unite == POURCENT:
        return pourcentage_fr(valeur)
    return f"{nombre_fr(valeur, 2)}{ESPACE_INSECABLE}{SYMBOLES.get(unite, unite)}"


def pourcentage_fr(valeur: Decimal) -> str:
    """« 62,5 % », « 80 % » (décimale nulle omise)."""
    texte = nombre_fr(valeur, 1).removesuffix(",0")
    return f"{texte}{ESPACE_FINE}%"


def texte_escalade(
    franchi: SeuilFranchi,
    autres: Iterable[Enveloppe],
    acces: Iterable[Acces],
    maintenant: datetime,
    fuseau: tzinfo,
) -> TexteEscaladeBudget:
    """Question, contexte et options de l'escalade Budget d'un seuil franchi.

    Options (`spec` § 4.4) : relever la limite ; attendre la période suivante (enveloppe
    périodique) ; basculer sur un autre accès qui a encore du budget ; sinon ne rien changer.
    """
    env = franchi.enveloppe
    atteinte = env.atteinte
    seuil = pourcentage_fr(franchi.seuil)
    question = f"{seuil} du {env.libelle} atteint : que faire ?"
    contexte = (
        f"Consommé : {montant_fr(env.consomme, env.unite)} sur {montant_fr(env.limite, env.unite)} "
        f"({pourcentage_fr(env.taux)}).\n"
        f"Seuil d'alerte franchi : {seuil}."
    )
    if env.arret < CENT:
        contexte += f"\nSeuil d'arrêt : {pourcentage_fr(env.arret)}."
    if env.source is SourceMesure.ESTIME and env.unite == POURCENT:
        contexte += "\nPourcentage estimé à partir de l'allocation que vous avez déclarée."
    if env.perimetre is Perimetre.QUOTA_EPUISE:
        modele = f" (modèles {env.cible})" if env.cible is not None else ""
        question = f"Quota de l'abonnement « {env.acces} »{modele} épuisé : que faire ?"
        contexte = (
            "La CLI officielle de cet abonnement a signalé un quota épuisé pendant une passe.\n"
            f"L'accès est tenu pour épuisé {env.periode} (heure UTC)."
        )
    if env.acces is None:
        portee = "Aucune nouvelle passe ne démarre sur le projet"
    else:
        portee = f"Aucune nouvelle passe ne démarre sur l'accès « {env.acces} »"
        if env.cible is not None:
            portee += f" avec {env.cible}"
    bloque = (
        f"{portee} ; les passes en cours se terminent."
        if atteinte
        else "Rien n'est bloqué pour l'instant : les passes continuent jusqu'à "
        f"{pourcentage_fr(env.arret)}."
    )
    options = _options(env, atteinte, autres, acces, maintenant, fuseau)
    recommandation = options[1] if atteinte and len(options) > 2 else options[-1]
    return TexteEscaladeBudget(question, contexte, bloque, tuple(options), recommandation)


def _options(
    env: Enveloppe,
    atteinte: bool,
    autres: Iterable[Enveloppe],
    acces: Iterable[Acces],
    maintenant: datetime,
    fuseau: tzinfo,
) -> list[str]:
    """Options d'une escalade Budget (`spec` § 4.4)."""
    options = [f"Relever la limite ({montant_fr(env.limite, env.unite)} aujourd'hui)"]
    if env.unite == POURCENT:
        options = (
            [f"Relever le seuil d'arrêt ({pourcentage_fr(env.arret)} aujourd'hui)"]
            if env.arret < CENT and env.consomme < CENT
            else []
        )
    if env.perimetre is Perimetre.QUOTA_EPUISE:
        options = [f"Attendre la reprise de l'abonnement ({env.periode}, heure UTC)"]
    elif env.reinitialisation is not None and env.unite != EUR and atteinte:
        reprise = env.reinitialisation.astimezone(fuseau)
        options.append(
            f"Attendre la reprise automatique (le {reprise.strftime('%d/%m/%Y à %H:%M')})"
        )
    elif env.fenetre is Fenetre.MOIS and not env.ancree:
        suivant = debut_mois_suivant(maintenant, fuseau)
        options.append(f"Attendre la période suivante (le {suivant.strftime('%d/%m/%Y')})")
    elif env.fenetre is not None:
        options.append("Attendre que la fenêtre glissante libère du quota")
    bloquees = {e.acces for e in autres if e.acces is not None and e.atteinte and e.modeles is None}
    disponibles = sorted(
        a.nom for a in acces if a.nom != env.acces and a.nom not in bloquees and a.modeles
    )
    if env.acces is not None and disponibles:
        options.append(
            f"Basculer sur un autre accès ({', '.join(disponibles)}) : automatique dès qu'un de "
            "ses modèles convient"
        )
    options.append(
        "Ne rien changer : les lancements restent suspendus sur ce périmètre"
        if atteinte
        else "Ne rien changer pour l'instant"
    )
    return options


# --- Marge insuffisante (RG-07) ---------------------------------------------------------


@dataclass(frozen=True)
class BesoinPasse:
    """Prochaine passe d'une session : son accès et son coût estimé."""

    numero: str
    acces: str | None
    estime_eur: Decimal
    modele: str | None = None


@dataclass(frozen=True)
class MargeInsuffisante:
    """Plafond pas encore atteint, mais trop entamé pour la prochaine passe d'une session.

    Sans escalade, ces sessions attendraient en silence (`spec` § 4.4 : toute limite atteinte
    est remontée au porteur). Clé : celle de l'enveloppe, suffixée `@marge`.
    """

    enveloppe: Enveloppe
    numeros: tuple[str, ...]
    estime_max_eur: Decimal

    @property
    def cle(self) -> str:
        return f"{self.enveloppe.cle}@marge"


def marges_insuffisantes(
    liste: Sequence[Enveloppe], besoins: Iterable[BesoinPasse]
) -> tuple[MargeInsuffisante, ...]:
    """Enveloppes non atteintes qui, à elles seules, interdisent une passe (RG-07).

    Une enveloppe atteinte (100 %) a déjà son escalade de seuil : elle n'est pas reprise ici.
    """
    par_cle: dict[str, tuple[Enveloppe, list[BesoinPasse]]] = {}
    for besoin in besoins:
        env = enveloppe_bloquante(liste, besoin.acces, besoin.estime_eur, besoin.modele)
        if env is not None and not env.atteinte:
            par_cle.setdefault(env.cle, (env, []))[1].append(besoin)
    return tuple(
        MargeInsuffisante(
            env,
            tuple(sorted(b.numero for b in liste_besoins)),
            max(b.estime_eur for b in liste_besoins),
        )
        for env, liste_besoins in (par_cle[c] for c in sorted(par_cle))
    )


def texte_marge(
    marge: MargeInsuffisante,
    autres: Iterable[Enveloppe],
    acces: Iterable[Acces],
    maintenant: datetime,
    fuseau: tzinfo,
) -> TexteEscaladeBudget:
    """Escalade Budget d'une marge insuffisante : mêmes options qu'un seuil franchi."""
    env = marge.enveloppe
    restant = max(env.plafond - env.consomme, Decimal(0))
    sessions = ", ".join(marge.numeros)
    question = f"Marge du {env.libelle} insuffisante pour lancer une passe : que faire ?"
    contexte = (
        f"Il reste {montant_fr(restant)} sur {montant_fr(env.plafond)} "
        f"(consommé : {pourcentage_fr(env.taux)}).\n"
        f"Prochaine passe estimée jusqu'à {montant_fr(marge.estime_max_eur)} "
        f"(session(s) {sessions})."
    )
    bloque = f"Les sessions {sessions} attendent ; les autres continuent si leur marge suffit."
    options = _options(env, True, autres, acces, maintenant, fuseau)
    options[-1] = "Ne rien changer : ces sessions restent en attente"
    recommandation = options[0]
    return TexteEscaladeBudget(question, contexte, bloque, tuple(options), recommandation)
