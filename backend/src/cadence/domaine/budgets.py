"""Budgets, coûts et seuils d'alerte (`spec/SPECIFICATION.md` § 2.6, 3.9, 4.4, RG-07).

Code pur, sans entrée-sortie. Il décide :

- quelles **enveloppes** s'appliquent à un projet (plafond total, plafond mensuel, plafond
  mensuel en euros d'un accès `cle_api`, quotas d'un accès `abonnement`) et ce qui y est
  consommé, à partir des dépenses enregistrées ;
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

CENT = Decimal(100)
SEUILS_DEFAUT: tuple[Decimal, ...] = (Decimal(80), Decimal(100))
"""`spec` § 4.4 : seuils d'alerte par défaut, en pourcentage du plafond."""
EUR = "EUR"
"""Unité des enveloppes en euros ; les quotas d'abonnement ont leur propre unité."""


class BudgetInvalide(ValueError):
    """Réglage de budget incohérent ; le message, en français, dit pourquoi."""


class TypeAcces(StrEnum):
    """Deux types d'accès aux modèles (`spec` § 3.5)."""

    CLE_API = "cle_api"
    """Clé détenue par la passerelle, facturée à l'usage : budget en euros."""
    ABONNEMENT = "abonnement"
    """Jeton d'abonnement d'une CLI officielle : budget en quota."""


class Fenetre(StrEnum):
    """Période sur laquelle une limite est comptée."""

    HEURE = "HEURE"
    """Glissante : les `nb` dernières heures."""
    SEMAINE = "SEMAINE"
    """Glissante : les `7 * nb` derniers jours."""
    MOIS = "MOIS"
    """Mois civil en cours, dans le fuseau du porteur."""


@dataclass(frozen=True)
class LimiteQuota:
    """Une limite d'un abonnement : allocation, requêtes, limite horaire ou hebdomadaire."""

    unite: str
    """Unité rapportée par la CLI (ex. `requetes`, `allocation_eur`)."""
    limite: Decimal
    fenetre: Fenetre = Fenetre.MOIS
    nb: int = 1
    """Nombre d'unités de fenêtre (ex. 5 pour une limite sur 5 heures glissantes)."""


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
    """Accès `abonnement` seulement : limites du forfait."""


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
    if acces.type_acces is TypeAcces.CLE_API:
        if acces.quotas:
            raise BudgetInvalide(
                f"L'accès « {acces.nom} » est une clé d'API : son budget est en euros, "
                "pas en quota."
            )
        if acces.plafond_mensuel_eur is not None and acces.plafond_mensuel_eur < 0:
            raise BudgetInvalide(f"Le plafond de l'accès « {acces.nom} » est négatif.")
        return
    if acces.plafond_mensuel_eur is not None:
        raise BudgetInvalide(
            f"L'accès « {acces.nom} » est un abonnement : son budget est un quota, "
            "pas un montant en euros."
        )
    for quota in acces.quotas:
        if not quota.unite.strip() or quota.limite < 0 or quota.nb < 1:
            raise BudgetInvalide(f"Quota invalide pour l'accès « {acces.nom} ».")
    cles = [(q.unite, q.fenetre, q.nb) for q in acces.quotas]
    if len(set(cles)) != len(cles):
        raise BudgetInvalide(f"L'accès « {acces.nom} » déclare deux fois le même quota.")


def acces_du_modele(
    modele: str | None, acces: Iterable[Acces], type_acces: TypeAcces | None = None
) -> Acces | None:
    """Accès consommé par les passes d'un modèle, ou `None` s'il n'est rattaché à aucun.

    Avec `type_acces`, seul un accès de ce type convient : c'est le cas dès que le modèle
    est servi par un adaptateur connu (clé d'API pour le moteur neutre, abonnement pour une
    CLI officielle) ; le couple (modèle, type) désigne un accès unique (`verifier_plafonds`).
    """
    if modele is None:
        return None
    return next(
        (
            a
            for a in acces
            if modele in a.modeles and (type_acces is None or a.type_acces is type_acces)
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
    unite: str | None = None


DELAI_REPRISE_QUOTA = timedelta(hours=1)
"""Quota épuisé sans date de reprise donnée par la CLI : l'accès est tenu pour épuisé
pendant ce délai, après quoi une passe peut repartir (et le signaler de nouveau)."""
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

    @property
    def fin(self) -> datetime:
        """Fin de l'épuisement : reprise annoncée, sinon `DELAI_REPRISE_QUOTA` après."""
        if self.reprise is not None and self.reprise > self.instant:
            return self.reprise
        return self.instant + DELAI_REPRISE_QUOTA


def debut_fenetre(fenetre: Fenetre, nb: int, maintenant: datetime, fuseau: tzinfo) -> datetime:
    """Début de la période en cours (inclus), dans le fuseau de `maintenant`."""
    if fenetre is Fenetre.HEURE:
        return maintenant - timedelta(hours=nb)
    if fenetre is Fenetre.SEMAINE:
        return maintenant - timedelta(days=7 * nb)
    local = maintenant.astimezone(fuseau)
    debut = datetime(local.year, local.month, 1, tzinfo=fuseau)
    return debut.astimezone(maintenant.tzinfo)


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

    @property
    def cle(self) -> str:
        """Identifiant stable de l'enveloppe sur sa période (dédoublonnage des escalades)."""
        parties = [self.perimetre.value, self.acces or "projet", self.unite]
        if self.fenetre is not None and self.fenetre is not Fenetre.MOIS:
            parties.append(f"{self.nb}{self.fenetre.value}")
        parties.append(self.periode)
        return "/".join(parties)

    @property
    def taux(self) -> Decimal:
        """Consommation en pourcentage du plafond ; un plafond nul est atteint d'emblée."""
        if self.limite <= 0:
            return CENT
        return self.consomme * CENT / self.limite

    @property
    def atteinte(self) -> bool:
        """100 % du plafond : plus aucune passe ne démarre sur ce périmètre."""
        return self.consomme >= self.limite

    def concerne(self, acces: str | None) -> bool:
        return self.acces is None or self.acces == acces

    @property
    def libelle(self) -> str:
        match self.perimetre:
            case Perimetre.PROJET_TOTAL:
                return "plafond total du projet"
            case Perimetre.PROJET_MENSUEL:
                return f"plafond mensuel du projet ({self.periode})"
            case Perimetre.ACCES_MENSUEL:
                return f"plafond mensuel de l'accès « {self.acces} » ({self.periode})"
            case Perimetre.QUOTA:
                return f"quota « {self.unite} » de l'abonnement « {self.acces} » ({_duree(self)})"
            case Perimetre.QUOTA_EPUISE:
                return f"quota de l'abonnement « {self.acces} » (épuisé, signalé par sa CLI)"


def _duree(enveloppe: Enveloppe) -> str:
    match enveloppe.fenetre:
        case Fenetre.HEURE:
            return f"{enveloppe.nb} h glissante(s)"
        case Fenetre.SEMAINE:
            return f"{enveloppe.nb} semaine(s) glissante(s)"
        case _:
            return enveloppe.periode


def _somme(depenses: Iterable[Depense], depuis: datetime | None = None) -> Decimal:
    return sum(
        (d.montant_eur for d in depenses if depuis is None or d.instant >= depuis), Decimal(0)
    )


def enveloppes(
    plafonds: PlafondsProjet,
    depenses: Sequence[Depense],
    maintenant: datetime,
    fuseau: tzinfo,
    signalements: Sequence[SignalementQuota] = (),
) -> tuple[Enveloppe, ...]:
    """Toutes les enveloppes du projet, avec leur consommation à `maintenant`.

    Un quota épuisé signalé par une CLI et pas encore échu donne une enveloppe atteinte
    (`QUOTA_EPUISE`) sur son accès : aucune passe n'y démarre (RG-07), une escalade Budget
    est levée (une par signalement) et la sélection écarte l'accès (`acces_epuises`).
    """
    resultat: list[Enveloppe] = []
    mois = debut_fenetre(Fenetre.MOIS, 1, maintenant, fuseau)
    id_mois = periode(Fenetre.MOIS, maintenant, fuseau)
    if plafonds.total_eur is not None:
        resultat.append(
            Enveloppe(Perimetre.PROJET_TOTAL, plafonds.total_eur, _somme(depenses), "total")
        )
    if plafonds.mensuel_eur is not None:
        resultat.append(
            Enveloppe(
                Perimetre.PROJET_MENSUEL,
                plafonds.mensuel_eur,
                _somme(depenses, mois),
                id_mois,
                fenetre=Fenetre.MOIS,
            )
        )
    for acces in plafonds.acces:
        siennes = [d for d in depenses if d.acces == acces.nom]
        if acces.plafond_mensuel_eur is not None:
            resultat.append(
                Enveloppe(
                    Perimetre.ACCES_MENSUEL,
                    acces.plafond_mensuel_eur,
                    _somme(siennes, mois),
                    id_mois,
                    acces=acces.nom,
                    fenetre=Fenetre.MOIS,
                )
            )
        for quota in acces.quotas:
            depuis = debut_fenetre(quota.fenetre, quota.nb, maintenant, fuseau)
            consomme = sum(
                (
                    d.quantite
                    for d in siennes
                    if d.unite == quota.unite and d.quantite is not None and d.instant >= depuis
                ),
                Decimal(0),
            )
            resultat.append(
                Enveloppe(
                    Perimetre.QUOTA,
                    quota.limite,
                    consomme,
                    periode(quota.fenetre, maintenant, fuseau),
                    unite=quota.unite,
                    acces=acces.nom,
                    fenetre=quota.fenetre,
                    nb=quota.nb,
                )
            )
        en_cours = [sig for sig in signalements if sig.acces == acces.nom and sig.fin > maintenant]
        if en_cours:
            fin = max(sig.fin for sig in en_cours)
            resultat.append(
                Enveloppe(
                    Perimetre.QUOTA_EPUISE,
                    Decimal(1),
                    Decimal(1),
                    f"jusqu'au {fin.astimezone(UTC).strftime('%Y-%m-%dT%H:%MZ')}",
                    unite=UNITE_QUOTA_EPUISE,
                    acces=acces.nom,
                )
            )
    return tuple(resultat)


def acces_epuises(liste: Iterable[Enveloppe]) -> frozenset[str]:
    """Accès dont le quota est épuisé (signalé par une CLI) : à écarter par la sélection
    (bascule vers un autre accès, `spec` § 3.5, session 21)."""
    return frozenset(
        e.acces for e in liste if e.perimetre is Perimetre.QUOTA_EPUISE and e.acces is not None
    )


# --- Lancement d'une passe (RG-07) ----------------------------------------------------


def enveloppe_bloquante(
    liste: Iterable[Enveloppe], acces: str | None, cout_estime_eur: Decimal
) -> Enveloppe | None:
    """Première enveloppe qui interdit de lancer la passe, ou `None` si elle peut partir.

    Une enveloppe concernée (projet, ou accès de la passe) bloque quand elle est atteinte
    (100 %) ou, pour une enveloppe en euros, quand le coût engagé plus le coût estimé de la
    passe la dépasserait (RG-07). Les autres accès ne sont pas concernés.
    """
    for enveloppe in liste:
        if not enveloppe.concerne(acces):
            continue
        if enveloppe.atteinte:
            return enveloppe
        if enveloppe.unite == EUR and enveloppe.consomme + cout_estime_eur > enveloppe.limite:
            return enveloppe
    return None


def reserver(
    liste: Iterable[Enveloppe], acces: str | None, cout_estime_eur: Decimal
) -> tuple[Enveloppe, ...]:
    """Enveloppes après l'engagement du coût estimé d'une passe lancée dans le même tour."""
    return tuple(
        replace(e, consomme=e.consomme + cout_estime_eur)
        if e.concerne(acces) and e.unite == EUR
        else e
        for e in liste
    )


def enveloppe_la_plus_serree(liste: Iterable[Enveloppe], acces: str | None) -> Enveloppe | None:
    """Enveloppe en euros concernée qui laisse la plus petite marge (pour la garde RG-07)."""
    candidates = [e for e in liste if e.concerne(acces) and e.unite == EUR]
    return min(candidates, key=lambda e: (e.limite - e.consomme, e.cle), default=None)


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
    plus haut seuil compte (une seule escalade par signalement).
    """
    ordonnes = sorted(set(seuils))
    return tuple(
        SeuilFranchi(e, s)
        for e in liste
        for s in (ordonnes[-1:] if e.perimetre is Perimetre.QUOTA_EPUISE else ordonnes)
        if e.taux >= s
    )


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


@dataclass(frozen=True)
class TarifModele:
    fournisseur: str
    entree_eur_par_million: Decimal | None = None
    sortie_eur_par_million: Decimal | None = None
    cout_defaut_passe_eur: Decimal | None = None


@dataclass(frozen=True)
class GrilleTarifaire:
    """Grille datée, tenue à la main dans un fichier de configuration (jamais devinée)."""

    date: date
    cout_defaut_passe_eur: Decimal
    """Estimation d'une passe d'un modèle sans historique ni valeur propre."""
    modeles: Mapping[str, TarifModele] = field(default_factory=dict)

    def defaut_du_modele(self, modele: str | None) -> Decimal | None:
        tarif = self.modeles.get(modele) if modele is not None else None
        return tarif.cout_defaut_passe_eur if tarif is not None else None


def cout_jetons(tarif: TarifModele, jetons_entree: int, jetons_sortie: int) -> Decimal | None:
    """Coût d'appels mesurés en jetons, ou `None` si la grille n'a pas les tarifs du modèle."""
    if tarif.entree_eur_par_million is None or tarif.sortie_eur_par_million is None:
        return None
    million = Decimal(1_000_000)
    return (
        Decimal(jetons_entree) * tarif.entree_eur_par_million
        + Decimal(jetons_sortie) * tarif.sortie_eur_par_million
    ) / million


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


def montant_fr(valeur: Decimal, unite: str = EUR) -> str:
    """« 1 234,50 € », ou « 3,00 requetes » pour un quota."""
    return f"{nombre_fr(valeur, 2)}{ESPACE_INSECABLE}{'€' if unite == EUR else unite}"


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
    atteinte = franchi.seuil >= CENT
    seuil = pourcentage_fr(franchi.seuil)
    question = f"{seuil} du {env.libelle} atteint : que faire ?"
    contexte = (
        f"Consommé : {montant_fr(env.consomme, env.unite)} sur {montant_fr(env.limite, env.unite)} "
        f"({pourcentage_fr(env.taux)}).\n"
        f"Seuil d'alerte franchi : {seuil}."
    )
    if env.perimetre is Perimetre.QUOTA_EPUISE:
        question = f"Quota de l'abonnement « {env.acces} » épuisé : que faire ?"
        contexte = (
            "La CLI officielle de cet abonnement a signalé un quota épuisé pendant une passe.\n"
            f"L'accès est tenu pour épuisé {env.periode} (heure UTC)."
        )
    if env.acces is None:
        portee = "Aucune nouvelle passe ne démarre sur le projet"
    else:
        portee = f"Aucune nouvelle passe ne démarre sur l'accès « {env.acces} »"
    bloque = (
        f"{portee} ; les passes en cours se terminent."
        if atteinte
        else "Rien n'est bloqué pour l'instant : les passes continuent jusqu'à 100 %."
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
    # La limite d'un quota d'abonnement ne se change pas dans l'interface : ne pas la proposer.
    options = (
        [f"Relever la limite dans Réglages ({montant_fr(env.limite)} aujourd'hui)"]
        if env.unite == EUR
        else []
    )
    if env.perimetre is Perimetre.QUOTA_EPUISE:
        options = [f"Attendre la reprise de l'abonnement ({env.periode}, heure UTC)"]
    elif env.fenetre is Fenetre.MOIS:
        suivant = debut_mois_suivant(maintenant, fuseau)
        options.append(f"Attendre la période suivante (le {suivant.strftime('%d/%m/%Y')})")
    elif env.fenetre is not None:
        options.append("Attendre que la fenêtre glissante libère du quota")
    bloquees = {e.acces for e in autres if e.acces is not None and e.atteinte}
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
        env = enveloppe_bloquante(liste, besoin.acces, besoin.estime_eur)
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
    restant = max(env.limite - env.consomme, Decimal(0))
    sessions = ", ".join(marge.numeros)
    question = f"Marge du {env.libelle} insuffisante pour lancer une passe : que faire ?"
    contexte = (
        f"Il reste {montant_fr(restant)} sur {montant_fr(env.limite)} "
        f"(consommé : {pourcentage_fr(env.taux)}).\n"
        f"Prochaine passe estimée jusqu'à {montant_fr(marge.estime_max_eur)} "
        f"(session(s) {sessions})."
    )
    bloque = f"Les sessions {sessions} attendent ; les autres continuent si leur marge suffit."
    options = _options(env, True, autres, acces, maintenant, fuseau)
    options[-1] = "Ne rien changer : ces sessions restent en attente"
    recommandation = options[0]
    return TexteEscaladeBudget(question, contexte, bloque, tuple(options), recommandation)
