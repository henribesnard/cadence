"""Essai d'envoi d'un courriel (session 36) : la cause est dite, le jeton jamais."""

import asyncio
import smtplib
import ssl

import pytest

from cadence.config import charger_configuration
from cadence.notifications import essai
from cadence.notifications.courriel import Courriel

JETON = "jeton-qui-ne-doit-pas-paraitre"
REGLAGES = {
    "CADENCE_DATABASE_URL": "postgresql+asyncpg://c:c@localhost/c",
    "CADENCE_TEMPORAL_ADDRESS": "localhost:7233",
    "CADENCE_SMTP_HOST": "relais.example.org",
    "CADENCE_SMTP_PORT": "465",
    "CADENCE_SMTP_SECURITY": "tls",
    "CADENCE_SMTP_USERNAME": "compte",
    "CADENCE_SMTP_PASSWORD": JETON,
    "CADENCE_EMAIL_FROM": "cadence@cadence.example.org",
    "CADENCE_EMAIL_TO": "porteur@example.org",
}


class Canal:
    actif = True

    def __init__(self, refus: Exception | None = None) -> None:
        self.refus, self.envoyes = refus, list[Courriel]()

    async def envoyer(self, courriel: Courriel) -> None:
        if self.refus:
            raise self.refus
        self.envoyes.append(courriel)


def _essayer(canal: Canal | None, **surcharges: str) -> str | None:
    return asyncio.run(essai.essayer(charger_configuration(REGLAGES | surcharges), canal))


def test_un_message_au_seul_porteur() -> None:
    canal = Canal()
    assert _essayer(canal) is None
    [courriel] = canal.envoyes
    assert courriel.destinataires == ("porteur@example.org",)


def test_tls_implicite_et_identifiants_transmis(monkeypatch: pytest.MonkeyPatch) -> None:
    """Port 465 : chiffré dès la connexion, sans STARTTLS."""
    vus: list[object] = []

    class Relais:
        def __init__(self, hote: str, port: int, **options: object) -> None:
            vus.append((hote, port, "context" in options))

        def __enter__(self) -> "Relais":
            return self

        def __exit__(self, *_: object) -> None: ...

        def login(self, compte: str, jeton: str) -> None:
            vus.append((compte, jeton == JETON))

        def send_message(self, message: object) -> None:
            vus.append("envoyé")

    monkeypatch.setattr(smtplib, "SMTP_SSL", Relais)
    assert _essayer(None) is None
    assert vus == [("relais.example.org", 465, True), ("compte", True), "envoyé"]


@pytest.mark.parametrize(
    ("refus", "variable"),
    [
        (smtplib.SMTPAuthenticationError(535, JETON.encode()), "CADENCE_SMTP_PASSWORD"),
        (smtplib.SMTPSenderRefused(550, JETON.encode(), "x"), "CADENCE_EMAIL_FROM"),
        (smtplib.SMTPRecipientsRefused({"x": (550, JETON.encode())}), "CADENCE_EMAIL_TO"),
        (smtplib.SMTPDataError(554, JETON.encode()), "code 554"),
        (ssl.SSLError(JETON), "CADENCE_SMTP_SECURITY"),
        (smtplib.SMTPServerDisconnected(JETON), "CADENCE_SMTP_PORT"),
        (TimeoutError(JETON), "CADENCE_SMTP_HOST"),
    ],
)
def test_un_refus_nomme_le_reglage_sans_montrer_le_jeton(refus: Exception, variable: str) -> None:
    dit = _essayer(Canal(refus))
    assert dit is not None and variable in dit
    assert JETON not in dit


def test_sans_reglage_le_dit() -> None:
    assert "CADENCE_EMAIL_TO" in str(_essayer(None, CADENCE_EMAIL_TO=""))


def test_code_de_sortie(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for nom, valeur in REGLAGES.items():
        monkeypatch.setenv(nom, valeur)
    for refus, code in ((None, 0), (TimeoutError(), 1)):
        monkeypatch.setattr(essai, "NotifieurSmtp", lambda _, r=refus: Canal(r))
        assert essai.main() == code
    sorties = capsys.readouterr()
    assert "COURRIEL ENVOYÉ" in sorties.out and "NON ENVOYÉ" in sorties.err
