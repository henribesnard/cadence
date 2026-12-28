"""Taux de la Banque centrale européenne (session 34)."""

from datetime import date
from decimal import Decimal

import httpx
import pytest

from cadence.adaptateurs.taux_change import Taux, lire_taux

ENTETE = "KEY,CURRENCY,TIME_PERIOD,OBS_VALUE\n"


def _bce(corps: str, code: int = 200) -> httpx.MockTransport:
    return httpx.MockTransport(lambda _: httpx.Response(code, text=corps))


async def test_taux_lus() -> None:
    corps = (
        f"{ENTETE}a,USD,2026-12-24,1.1234\nb,CNY,2026-12-24,7.9\nc,SEK,2026-12-24,11\n"
        "d,GBP,2026-12-24,0\n"
    )
    assert await lire_taux(_bce(corps)) == (
        Taux("USD", Decimal("1.1234"), date(2026, 12, 24)),
        Taux("CNY", Decimal("7.9"), date(2026, 12, 24)),
    )


@pytest.mark.parametrize(
    ("corps", "code"),
    [("", 500), ("<html>", 200), (f"{ENTETE}a,USD,hier,1.1\n", 200), (f"{ENTETE}a,USD\n", 200)],
)
async def test_reponse_inutilisable_aucun_taux(corps: str, code: int) -> None:
    assert await lire_taux(_bce(corps, code)) == ()


async def test_bce_injoignable() -> None:
    def panne(_: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("panne")

    assert await lire_taux(httpx.MockTransport(panne)) == ()
