"""Taux de change de référence de la Banque centrale européenne (session 34).

API de données de la BCE, constatée le 2026-12-28 : `GET …/service/data/EXR/D.<devises>.EUR.SP00.A`
rend en CSV la dernière cotation (`CURRENCY`, `TIME_PERIOD`, `OBS_VALUE` : unités de la devise pour
1 euro), publiée chaque jour ouvré vers 16 h. Le taux est proposé à l'écran avec sa date ; le
porteur le confirme ou le corrige. Aucune donnée de Cadence ne part dans cette lecture.
"""

import csv
import io
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation

import httpx

DEVISES = ("USD", "CNY", "GBP")
URL = f"https://data-api.ecb.europa.eu/service/data/EXR/D.{'+'.join(DEVISES)}.EUR.SP00.A"
DELAI_S = 5.0


@dataclass(frozen=True)
class Taux:
    devise: str
    valeur: Decimal
    """Unités de `devise` pour 1 euro."""
    le: date


async def lire_taux(transport: httpx.AsyncBaseTransport | None = None) -> tuple[Taux, ...]:
    """Derniers taux publiés ; vide si la BCE ne répond pas ou répond autre chose : le porteur
    saisit alors le taux lui-même."""
    try:
        async with httpx.AsyncClient(transport=transport, timeout=DELAI_S) as client:
            reponse = await client.get(URL, params={"lastNObservations": 1, "format": "csvdata"})
        reponse.raise_for_status()
        lignes = csv.DictReader(io.StringIO(reponse.text))
        taux = [
            Taux(x["CURRENCY"], Decimal(x["OBS_VALUE"]), date.fromisoformat(x["TIME_PERIOD"]))
            for x in lignes
        ]
    except (httpx.HTTPError, KeyError, TypeError, ValueError, InvalidOperation):
        return ()
    return tuple(t for t in taux if t.devise in DEVISES and t.valeur.is_finite() and t.valeur > 0)
