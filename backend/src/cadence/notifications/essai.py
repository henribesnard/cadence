"""Essai d'envoi d'un courriel avec les réglages du serveur (`sudo cadence essayer-courriel`).

    python -m cadence.notifications.essai

Dit si le relais accepte le message, et sinon pourquoi, sans jamais montrer l'identifiant, le mot
de passe ni la réponse brute du relais, qui peut les répéter.
"""

import asyncio
import smtplib
import ssl
import sys
import uuid

from cadence.config import Configuration, charger_configuration
from cadence.notifications.courriel import Courriel, Notifieur, NotifieurSmtp


def cause(erreur: Exception) -> str:
    """Ce que le porteur peut corriger, réglage par réglage."""
    if isinstance(erreur, smtplib.SMTPAuthenticationError):
        return "identifiant ou jeton refusé (CADENCE_SMTP_USERNAME, CADENCE_SMTP_PASSWORD)"
    if isinstance(erreur, smtplib.SMTPSenderRefused):
        return "expéditeur refusé (CADENCE_EMAIL_FROM : domaine autorisé chez le relais ?)"
    if isinstance(erreur, smtplib.SMTPRecipientsRefused):
        return "destinataire refusé (CADENCE_EMAIL_TO : adresse autorisée chez le relais ?)"
    if isinstance(erreur, smtplib.SMTPResponseException):
        return f"message refusé par le relais (code {erreur.smtp_code})"
    if isinstance(erreur, ssl.SSLError):
        return (
            "chiffrement refusé (CADENCE_SMTP_SECURITY : « tls » pour le port 465, "
            "« starttls » pour le port 587)"
        )
    if isinstance(erreur, (OSError, smtplib.SMTPException)):
        return (
            "relais injoignable, ou connexion coupée (CADENCE_SMTP_HOST, CADENCE_SMTP_PORT, "
            "CADENCE_SMTP_SECURITY ; certains hébergeurs bloquent les ports de courriel)"
        )
    raise erreur


async def essayer(configuration: Configuration, notifieur: Notifieur | None = None) -> str | None:
    """Envoie un message au porteur ; rend la cause d'un refus, ou `None` s'il est accepté."""
    canal = notifieur or NotifieurSmtp(configuration)
    if not canal.actif or not configuration.email_to:
        return "CADENCE_SMTP_HOST ou CADENCE_EMAIL_TO absente"
    try:
        await canal.envoyer(
            Courriel(
                destinataires=(configuration.email_to,),
                sujet="[Cadence] Essai d'envoi",
                corps="Ce message confirme que ce serveur peut vous prévenir. Rien à faire.\n",
                identifiant=f"essai-{uuid.uuid4()}",
            )
        )
    except (OSError, smtplib.SMTPException) as erreur:
        return cause(erreur)
    return None


def main() -> int:
    refus = asyncio.run(essayer(charger_configuration()))
    if refus:
        print(f"COURRIEL NON ENVOYÉ : {refus}.", file=sys.stderr)
        return 1
    print("COURRIEL ENVOYÉ. Vérifier qu'il est arrivé, au besoin dans les indésirables.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
