"""Heure de reprise annoncée par une CLI officielle dans un message (session 30).

Code pur. Les formes lues sont celles que publient les documentations officielles, ou
constatées avec les versions épinglées (ADR 0011 § 10) :

- Claude Code : « resets 3:45pm », « resets Mon 12:00am », « resets 2am (UTC) »,
  « resets Dec 26, 11:26pm (UTC) » ;
- Vibe : « resets on 1 Jan 2027 » (jour seul), « It resets on 2027-01-01 ».

Sans fuseau écrit, l'heure est celle du conteneur de passe, réglé en UTC. Une forme inconnue,
une date impossible ou un fuseau inconnu rendent `None` : la règle réglée par le porteur
s'applique alors, jamais une erreur.
"""

import re
from datetime import UTC, date, datetime, time, timedelta, tzinfo
from zoneinfo import ZoneInfo

_MOIS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
_JOURS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
_NOM_MOIS = rf"(?P<mois>{'|'.join(_MOIS)})[a-z]*\.?"

_HEURE = (
    r"(?P<heure>\d{1,2})(?::(?P<minute>\d{2}))?\s*(?P<demi>am|pm)\b"
    r"(?:\s*\((?P<fuseau>[^)]{1,64})\))?"
)
_AVEC_HEURE = re.compile(
    rf"\bresets\s+(?:at\s+)?"
    rf"(?:(?P<semaine>{'|'.join(_JOURS)})[a-z]*,?\s+|"
    rf"{_NOM_MOIS}\s+(?P<jour>\d{{1,2}})(?:,\s*(?P<annee>\d{{4}}))?,?\s+(?:at\s+)?)?"
    rf"{_HEURE}",
    re.IGNORECASE,
)
_JOUR_SEUL = re.compile(
    rf"\bresets\s+on\s+(?:(?P<iso>\d{{4}}-\d{{2}}-\d{{2}})|"
    rf"(?P<jour>\d{{1,2}})\s+{_NOM_MOIS}\s+(?P<annee>\d{{4}}))",
    re.IGNORECASE,
)

MINUTE = timedelta(minutes=1)
"""L'heure affichée est tronquée à la minute : on attend la suivante, sinon la passe
relancée pourrait tomber sur les dernières secondes du quota épuisé."""


def _numero_mois(nom: str) -> int:
    return _MOIS.index(nom.lower()[:3]) + 1


def _utc(jour: date, heure: time, fuseau: tzinfo) -> datetime:
    """Heure locale → UTC, au plus tard : une heure double (retour à l'heure d'hiver) vaut la
    seconde, une heure inexistante (heure d'été) est avancée d'autant."""
    local = datetime.combine(jour, heure, fuseau)
    return max(local.replace(fold=f).astimezone(UTC) for f in (0, 1))


def reprise_annoncee(texte: str, instant: datetime) -> datetime | None:
    """Prochaine réinitialisation annoncée dans `texte`, lue à `instant` ; `None` si aucune
    n'est lisible, ou si elle est déjà passée."""
    try:
        return _lire(texte, instant.astimezone(UTC))
    except (ValueError, OverflowError, KeyError, OSError):
        # Date impossible (« Feb 30 »), heure hors bornes, fuseau inconnu.
        return None


def _lire(texte: str, instant: datetime) -> datetime | None:
    seul = _JOUR_SEUL.search(texte)
    if seul is not None:
        if seul["iso"]:
            jour = date.fromisoformat(seul["iso"])
        else:
            jour = date(int(seul["annee"]), _numero_mois(seul["mois"]), int(seul["jour"]))
        # Mistral : « les limites calendaires se réinitialisent à 00:00 UTC ».
        minuit = datetime.combine(jour, time(), UTC)
        return minuit if minuit > instant else None
    lu = _AVEC_HEURE.search(texte)
    if lu is None:
        return None
    heure_12 = int(lu["heure"])
    if not 1 <= heure_12 <= 12:
        return None
    heure = time(heure_12 % 12 + (12 if lu["demi"].lower() == "pm" else 0), int(lu["minute"] or 0))
    fuseau: tzinfo = ZoneInfo(lu["fuseau"]) if lu["fuseau"] else UTC
    aujourd_hui = instant.astimezone(fuseau).date()

    def a(jour: date) -> datetime:
        return _utc(jour, heure, fuseau) + MINUTE

    if lu["mois"]:
        mois, jour_mois = _numero_mois(lu["mois"]), int(lu["jour"])
        if lu["annee"]:
            candidats = [date(int(lu["annee"]), mois, jour_mois)]
        else:
            # Année non écrite : celle qui suit immédiatement (« Jan 2 » lu fin décembre).
            candidats = [
                date(annee, mois, jour_mois) for annee in (aujourd_hui.year, aujourd_hui.year + 1)
            ]
    elif lu["semaine"]:
        ecart = (_JOURS.index(lu["semaine"].lower()) - aujourd_hui.weekday()) % 7
        candidats = [aujourd_hui + timedelta(days=ecart + s) for s in (0, 7)]
    else:
        candidats = [aujourd_hui + timedelta(days=j) for j in (0, 1)]
    return next((r for j in candidats if (r := a(j)) > instant), None)
