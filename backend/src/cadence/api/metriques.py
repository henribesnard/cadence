"""Métriques Prometheus de l'état durable, lues en base à chaque collecte (`spec` § 3.11).

`GET /metrics` (protégée par le jeton `CADENCE_METRIQUES_JETON`) rend, au format texte de
Prometheus (bibliothèque officielle `prometheus_client`, collecteur personnalisé) :

- `cadence_passes_en_cours{adaptateur}` : passes en cours ; `cadence_passe_en_cours{passe_id}`
  vaut 1 pour chacune (l'alerte de battement ne vaut que pour une passe encore en cours) ;
- `cadence_passes_terminees_total{adaptateur,etat}` : passes closes par état ; le taux
  d'échec technique par adaptateur est `etat="ECHEC"` rapporté au total (règle
  d'enregistrement `cadence:passes_echec_technique:taux1h`) ;
- `cadence_passe_duree_secondes{adaptateur,type}` et `cadence_passe_cout_eur{adaptateur,type}` :
  histogrammes des passes closes ;
- `cadence_escalades_ouvertes{categorie}` et
  `cadence_escalade_ouverte_age_max_secondes{categorie}` ;
- `cadence_budget_consomme_ratio{projet,perimetre,acces}` : consommation de chaque
  enveloppe de budget (1 = plafond atteint), calculée par le domaine (session 08).

Lire la base à chaque collecte rend les valeurs justes après un redémarrage et quel que soit
le nombre de processus de l'API ; les histogrammes recalculés sur toutes les passes closes
restent cumulatifs (les passes ne s'effacent pas).
"""

from collections import defaultdict
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from prometheus_client import CollectorRegistry, generate_latest
from prometheus_client.core import (
    CounterMetricFamily,
    GaugeMetricFamily,
    HistogramMetricFamily,
    Metric,
)
from prometheus_client.registry import Collector
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cadence.domaine.budgets import GrilleTarifaire, enveloppes
from cadence.persistance.modeles import Agent, Escalade, Passe, Projet
from cadence.pilotage.activites_budget import ActivitesBudget, BudgetIncoherent

SANS_ADAPTATEUR = "inconnu"
BORNES_DUREE = (60.0, 300.0, 900.0, 1800.0, 3600.0, 7200.0, 10800.0)
BORNES_COUT = (0.01, 0.1, 0.5, 1.0, 2.0, 5.0, 10.0, 20.0)
ETATS_PROJET_SUIVIS = ("ANALYSE", "PLANIFICATION", "EXECUTION", "RECETTE_FINALE", "EN_VALIDATION")
FUSEAU_BUDGET = "Europe/Paris"
"""Fuseau des périodes mensuelles des budgets (celui des réglages par défaut)."""


@dataclass(frozen=True)
class PasseClose:
    adaptateur: str
    type: str
    etat: str
    duree_s: float | None
    cout_eur: float | None


@dataclass(frozen=True)
class EnveloppeLue:
    projet: str
    perimetre: str
    acces: str
    ratio: float


@dataclass
class Instantane:
    """Ce que la base dit de l'état de Cadence à l'instant de la collecte."""

    en_cours: dict[str, int] = field(default_factory=dict)
    passes_en_cours: dict[str, str] = field(default_factory=dict)
    """Identifiant de chaque passe en cours → adaptateur (jointure de l'alerte de battement)."""
    closes: list[PasseClose] = field(default_factory=list)
    escalades: dict[str, tuple[int, float]] = field(default_factory=dict)
    """Catégorie → (nombre d'escalades ouvertes, âge de la plus ancienne en secondes)."""
    budgets: list[EnveloppeLue] = field(default_factory=list)


def _histogramme(
    nom: str, aide: str, valeurs: dict[tuple[str, str], list[float]], bornes: Sequence[float]
) -> HistogramMetricFamily:
    famille = HistogramMetricFamily(nom, aide, labels=["adaptateur", "type"])
    for (adaptateur, type_), serie in sorted(valeurs.items()):
        seaux = [(str(b), float(sum(1 for v in serie if v <= b))) for b in bornes]
        seaux.append(("+Inf", float(len(serie))))
        famille.add_metric([adaptateur, type_], seaux, sum_value=sum(serie))
    return famille


def familles(instantane: Instantane) -> Iterator[Metric]:
    """Familles de métriques Prometheus d'un instantané (code pur, testé)."""
    en_cours = GaugeMetricFamily(
        "cadence_passes_en_cours", "Passes en cours, par adaptateur.", labels=["adaptateur"]
    )
    for adaptateur, nombre in sorted(instantane.en_cours.items()):
        en_cours.add_metric([adaptateur], nombre)
    yield en_cours

    une_passe = GaugeMetricFamily(
        "cadence_passe_en_cours",
        "1 pour chaque passe en cours en base (l'alerte de battement ne vaut que pour elles).",
        labels=["passe_id", "adaptateur"],
    )
    for passe_id, adaptateur in sorted(instantane.passes_en_cours.items()):
        une_passe.add_metric([passe_id, adaptateur], 1)
    yield une_passe

    terminees = CounterMetricFamily(
        "cadence_passes_terminees",
        "Passes closes, par adaptateur et état (ECHEC : échec technique).",
        labels=["adaptateur", "etat"],
    )
    comptes: dict[tuple[str, str], int] = defaultdict(int)
    durees: dict[tuple[str, str], list[float]] = defaultdict(list)
    couts: dict[tuple[str, str], list[float]] = defaultdict(list)
    for passe in instantane.closes:
        comptes[(passe.adaptateur, passe.etat)] += 1
        if passe.duree_s is not None:
            durees[(passe.adaptateur, passe.type)].append(passe.duree_s)
        if passe.cout_eur is not None:
            couts[(passe.adaptateur, passe.type)].append(passe.cout_eur)
    for (adaptateur, etat), nombre in sorted(comptes.items()):
        terminees.add_metric([adaptateur, etat], nombre)
    yield terminees
    yield _histogramme(
        "cadence_passe_duree_secondes", "Durée des passes closes.", durees, BORNES_DUREE
    )
    yield _histogramme(
        "cadence_passe_cout_eur", "Coût des passes closes, en euros.", couts, BORNES_COUT
    )

    ouvertes = GaugeMetricFamily(
        "cadence_escalades_ouvertes", "Escalades ouvertes, par catégorie.", labels=["categorie"]
    )
    age = GaugeMetricFamily(
        "cadence_escalade_ouverte_age_max_secondes",
        "Âge de la plus ancienne escalade ouverte, par catégorie.",
        labels=["categorie"],
    )
    for categorie, (nombre, age_max) in sorted(instantane.escalades.items()):
        ouvertes.add_metric([categorie], nombre)
        age.add_metric([categorie], age_max)
    yield ouvertes
    yield age

    budget = GaugeMetricFamily(
        "cadence_budget_consomme_ratio",
        "Part consommée de chaque enveloppe de budget (1 : plafond atteint).",
        labels=["projet", "perimetre", "acces"],
    )
    for e in instantane.budgets:
        budget.add_metric([e.projet, e.perimetre, e.acces], e.ratio)
    yield budget


class _Collecteur(Collector):
    def __init__(self, instantane: Instantane) -> None:
        self.instantane = instantane

    def collect(self) -> Iterable[Metric]:
        return familles(self.instantane)


def exposition(instantane: Instantane) -> bytes:
    """Texte d'exposition Prometheus d'un instantané."""
    registre = CollectorRegistry(auto_describe=False)
    registre.register(_Collecteur(instantane))
    return generate_latest(registre)


def _secondes(debut: datetime | None, fin: datetime | None) -> float | None:
    if debut is None or fin is None:
        return None
    return (fin - debut).total_seconds()


def _ratio(limite: Decimal, consomme: Decimal) -> float:
    return 1.0 if limite <= 0 else float(consomme / limite)


async def lire_instantane(
    fabrique: async_sessionmaker[AsyncSession],
    organisation_id: object,
    maintenant: datetime,
    grille: GrilleTarifaire,
    secrets: Sequence[str] = (),
) -> Instantane:
    """Instantané de l'état de l'organisation, lu en base."""
    instantane = Instantane()
    async with fabrique() as bd:
        lignes = await bd.execute(
            select(
                Passe.id,
                Agent.adaptateur,
                Passe.type,
                Passe.etat,
                Passe.debut,
                Passe.fin,
                Passe.cout_eur,
            )
            .outerjoin(Agent, Agent.id == Passe.agent_id)
            .where(Passe.organisation_id == organisation_id)
        )
        en_cours: dict[str, int] = defaultdict(int)
        for passe_id, adaptateur, type_, etat, debut, fin, cout in lignes:
            nom = adaptateur or SANS_ADAPTATEUR
            if etat == "EN_COURS":
                en_cours[nom] += 1
                instantane.passes_en_cours[str(passe_id)] = nom
            else:
                instantane.closes.append(
                    PasseClose(
                        nom,
                        type_,
                        etat,
                        _secondes(debut, fin),
                        None if cout is None else float(cout),
                    )
                )
        instantane.en_cours = dict(en_cours)
        for categorie, nombre, plus_ancienne in await bd.execute(
            select(Escalade.categorie, func.count(), func.min(Escalade.cree_le))
            .where(
                Escalade.organisation_id == organisation_id,
                Escalade.etat == "OUVERTE",
                Escalade.projet_id.in_(select(Projet.id).where(Projet.archive_le.is_(None))),
            )
            .group_by(Escalade.categorie)
        ):
            instantane.escalades[categorie] = (
                int(nombre),
                max(0.0, (maintenant - plus_ancienne).total_seconds()),
            )
        projets = list(
            await bd.execute(
                select(Projet.id, Projet.nom).where(
                    Projet.organisation_id == organisation_id,
                    Projet.etat.in_(ETATS_PROJET_SUIVIS),
                    Projet.archive_le.is_(None),
                )
            )
        )
    budget = ActivitesBudget(fabrique, grille, secrets)
    for projet_id, nom in projets:
        try:
            donnees = await budget.lire(organisation_id, projet_id, maintenant)
        except BudgetIncoherent:
            continue
        for e in enveloppes(
            donnees.plafonds,
            donnees.depenses,
            maintenant,
            ZoneInfo(FUSEAU_BUDGET),
            donnees.signalements,
            donnees.releves,
        ):
            instantane.budgets.append(
                EnveloppeLue(
                    nom, e.perimetre.value, e.acces or "projet", _ratio(e.limite, e.consomme)
                )
            )
    return instantane


__all__ = ["Instantane", "exposition", "familles", "lire_instantane"]
