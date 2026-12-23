"""Fenêtres de comptage des limites : glissantes, civiles ou ancrées (`spec` § 4.4, RG-07).

Code pur. Une fenêtre **glissante** (`HEURE`, `SEMAINE` sans ancre) n'a pas de fin : elle
libère du quota au fil des heures. Une fenêtre **civile** (`MOIS` sans ancre) ou **ancrée**
(date et heure de renouvellement choisies par le porteur) a un début et une fin.

L'ancre est une heure **locale** du porteur, sans fuseau : « le lundi à 9 h » reste 9 h
au passage à l'heure d'été. Les bornes rendues sont toujours en UTC : Python compare deux dates
du même fuseau sans tenir compte du changement d'heure.
"""

import calendar
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, tzinfo
from decimal import Decimal
from enum import StrEnum


class Fenetre(StrEnum):
    """Période sur laquelle une limite est comptée."""

    HEURE = "HEURE"
    """Glissante : les `nb` dernières heures."""
    SEMAINE = "SEMAINE"
    """Glissante : les `7 * nb` derniers jours ; ancrée : `nb` semaines depuis l'ancre."""
    MOIS = "MOIS"
    """Mois civil en cours, dans le fuseau du porteur ; ancrée : mois depuis l'ancre."""


@dataclass(frozen=True)
class Bornes:
    """Période en cours : début inclus, fin exclue (`None` : fenêtre glissante)."""

    debut: datetime
    fin: datetime | None = None


def duree_glissante(fenetre: Fenetre, nb: int) -> timedelta | None:
    """Durée d'une fenêtre glissante ; `None` pour un mois (jamais glissant)."""
    match fenetre:
        case Fenetre.HEURE:
            return timedelta(hours=nb)
        case Fenetre.SEMAINE:
            return timedelta(days=7 * nb)
        case Fenetre.MOIS:
            return None


def _plus_mois(depart: datetime, mois: int) -> datetime:
    """`depart` décalé de `mois`, borné au dernier jour (31 janvier → 28 février → 31 mars)."""
    rang = depart.year * 12 + depart.month - 1 + mois
    annee, mois_0 = divmod(rang, 12)
    jour = min(depart.day, calendar.monthrange(annee, mois_0 + 1)[1])
    return depart.replace(year=annee, month=mois_0 + 1, day=jour)


def _utc(local: datetime, fuseau: tzinfo) -> datetime:
    """Heure locale → UTC. Une heure qui n'existe pas (passage à l'heure d'été) est avancée
    d'autant ; une heure qui existe deux fois vaut la première."""
    return local.replace(tzinfo=fuseau, fold=0).astimezone(UTC)


def bornes(
    fenetre: Fenetre,
    nb: int,
    maintenant: datetime,
    fuseau: tzinfo,
    ancre: datetime | None = None,
) -> Bornes:
    """Période en cours à `maintenant`. `nb` ne compte pas pour un mois (toujours un seul)."""
    instant = maintenant.astimezone(UTC)
    glissante = duree_glissante(fenetre, nb)
    if glissante is not None and (ancre is None or fenetre is Fenetre.HEURE):
        # À la minute, comme `liberation` : une dépense compte jusqu'à l'heure de reprise
        # affichée, jamais quelques secondes de moins.
        return Bornes((instant - glissante).replace(second=0, microsecond=0))
    local = instant.astimezone(fuseau).replace(tzinfo=None)
    origine = ancre.replace(tzinfo=None) if ancre is not None else datetime(local.year, 1, 1)

    def debut(rang: int) -> datetime:
        if glissante is not None:
            return _utc(origine + rang * glissante, fuseau)
        return _utc(_plus_mois(origine, rang), fuseau)

    # Rang approché en heure locale, puis ajusté en UTC (changement d'heure, mois courts).
    rang = (
        (local - origine) // glissante
        if glissante is not None
        else (local.year - origine.year) * 12 + local.month - origine.month
    )
    while debut(rang) > instant:
        rang -= 1
    while debut(rang + 1) <= instant:
        rang += 1
    return Bornes(debut(rang), debut(rang + 1))


def minute_suivante(instant: datetime) -> datetime:
    """Première minute ronde strictement après `instant` : une reprise n'est jamais annoncée
    trop tôt."""
    return instant.replace(second=0, microsecond=0) + timedelta(minutes=1)


def liberation(
    mesures: Iterable[tuple[datetime, Decimal]], plafond: Decimal, duree: timedelta
) -> datetime | None:
    """Quand une fenêtre glissante repassera **sous** `plafond` si rien n'est consommé d'ici
    là ; `None` si elle n'y repassera jamais (plafond nul)."""
    if plafond <= 0:
        return None
    ordonnees = sorted(mesures)
    reste = sum((q for _, q in ordonnees), Decimal(0))
    for instant, quantite in ordonnees:
        reste -= quantite
        if reste < plafond:
            return minute_suivante(instant.astimezone(UTC) + duree)
    return None
