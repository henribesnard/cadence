"""Fenêtres de comptage (session 30) : glissantes, civiles, ancrées, changement d'heure."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from hypothesis import given
from hypothesis import strategies as st

from cadence.domaine.fenetres import Bornes, Fenetre, bornes, liberation, minute_suivante

PARIS = ZoneInfo("Europe/Paris")
D = Decimal


def utc(*parties: int) -> datetime:
    return datetime(*parties, tzinfo=UTC)  # type: ignore[arg-type,misc]


def test_fenetres_glissantes_sans_fin() -> None:
    maintenant = utc(2026, 12, 23, 12)
    assert bornes(Fenetre.HEURE, 5, maintenant, PARIS) == Bornes(utc(2026, 12, 23, 7))
    assert bornes(Fenetre.SEMAINE, 2, maintenant, PARIS) == Bornes(utc(2026, 12, 9, 12))
    # Une fenêtre en heures est toujours glissante, même avec une ancre.
    assert bornes(Fenetre.HEURE, 5, maintenant, PARIS, datetime(2026, 12, 1)).fin is None


def test_mois_civil_au_fuseau_du_porteur() -> None:
    # 23 h 30 UTC le 31 : déjà janvier à Paris.
    assert bornes(Fenetre.MOIS, 1, utc(2026, 12, 31, 23, 30), PARIS) == Bornes(
        utc(2026, 12, 31, 23), utc(2027, 1, 31, 23)
    )


@pytest.mark.parametrize(
    ("maintenant", "debut", "fin"),
    [
        # Lundi 9 h à Paris : 8 h UTC en hiver.
        (utc(2026, 12, 21, 8), utc(2026, 12, 21, 8), utc(2026, 12, 28, 8)),
        (utc(2026, 12, 21, 7, 59), utc(2026, 12, 14, 8), utc(2026, 12, 21, 8)),
        # Passage à l'heure d'été (28 mars 2027) : la fin reste à 9 h locales, 7 h UTC.
        (utc(2027, 3, 25, 12), utc(2027, 3, 22, 8), utc(2027, 3, 29, 7)),
        # Retour à l'heure d'hiver (31 octobre 2027) : de 7 h à 8 h UTC.
        (utc(2027, 10, 31, 12), utc(2027, 10, 25, 7), utc(2027, 11, 1, 8)),
        # Avant l'ancre elle-même.
        (utc(2026, 12, 1, 12), utc(2026, 11, 30, 8), utc(2026, 12, 7, 8)),
    ],
)
def test_semaine_ancree_garde_son_heure_locale(
    maintenant: datetime, debut: datetime, fin: datetime
) -> None:
    ancre = datetime(2026, 12, 21, 9)
    assert bornes(Fenetre.SEMAINE, 1, maintenant, PARIS, ancre) == Bornes(debut, fin)


def test_mois_ancre_un_31_ne_derive_pas() -> None:
    ancre = datetime(2027, 1, 31, 10)
    fevrier = bornes(Fenetre.MOIS, 1, utc(2027, 3, 1), PARIS, ancre)
    assert fevrier == Bornes(utc(2027, 2, 28, 9), utc(2027, 3, 31, 8))
    avril = bornes(Fenetre.MOIS, 1, utc(2027, 4, 30, 12), PARIS, ancre)
    assert avril == Bornes(utc(2027, 4, 30, 8), utc(2027, 5, 31, 8))


def test_ancre_sur_une_heure_inexistante() -> None:
    # 2 h 30 n'existe pas le 28 mars 2027 à Paris : 3 h 30, soit 1 h 30 UTC.
    ancre = datetime(2027, 3, 21, 2, 30)
    assert bornes(Fenetre.SEMAINE, 1, utc(2027, 3, 28, 2), PARIS, ancre).debut == utc(
        2027, 3, 28, 1, 30
    )


@given(
    st.datetimes(datetime(2026, 1, 1), datetime(2028, 12, 31)),
    st.datetimes(datetime(2025, 1, 1), datetime(2029, 12, 31)),
    st.sampled_from([Fenetre.SEMAINE, Fenetre.MOIS]),
    st.integers(1, 4),
)
def test_une_fenetre_ancree_contient_toujours_l_instant(
    maintenant: datetime, ancre: datetime, fenetre: Fenetre, nb: int
) -> None:
    instant = maintenant.replace(tzinfo=UTC)
    periode = bornes(fenetre, nb, instant, PARIS, ancre)
    assert periode.fin is not None
    assert periode.debut <= instant < periode.fin
    # La période suivante commence exactement où celle-ci finit : ni trou ni recouvrement.
    assert bornes(fenetre, nb, periode.fin, PARIS, ancre).debut == periode.fin


def test_liberation_d_une_fenetre_glissante() -> None:
    debut = utc(2026, 12, 23, 8, 0)
    mesures = [(debut + timedelta(hours=h), D(q)) for h, q in ((2, 5), (0, 3), (1, 4))]
    cinq_heures = timedelta(hours=5)
    # 12 consommés, plafond 10 : la sortie des 3 premiers suffit, à 13 h passées.
    assert liberation(mesures, D(10), cinq_heures) == utc(2026, 12, 23, 13, 1)
    # Plafond 9 : 9 restants ne sont pas « sous » 9, il faut attendre la deuxième sortie.
    assert liberation(mesures, D(9), cinq_heures) == utc(2026, 12, 23, 14, 1)
    assert liberation(mesures, D(0), cinq_heures) is None
    assert liberation([], D(5), cinq_heures) is None


def test_minute_suivante_est_strictement_apres() -> None:
    assert minute_suivante(utc(2026, 1, 1, 8, 0)) == utc(2026, 1, 1, 8, 1)
    assert minute_suivante(utc(2026, 1, 1, 8, 0, 59)) == utc(2026, 1, 1, 8, 1)


@pytest.mark.parametrize("secondes", [0, 1, 13, 59])
def test_une_depense_compte_jusqu_a_l_heure_de_reprise_affichee(secondes: int) -> None:
    """Un tour de garde tombé entre la libération exacte et la minute affichée ne lance rien."""
    depense = datetime(2026, 12, 23, 13, 10, secondes, 658000, tzinfo=UTC)
    reprise = liberation([(depense, Decimal(1))], Decimal(1), timedelta(hours=5))
    assert reprise is not None

    def comptee(instant: datetime) -> bool:
        return depense >= bornes(Fenetre.HEURE, 5, instant, UTC).debut

    assert comptee(depense + timedelta(hours=5))
    assert comptee(reprise - timedelta(microseconds=1))
    assert not comptee(reprise)
