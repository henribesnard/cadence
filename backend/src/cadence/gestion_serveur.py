"""Gestion du serveur depuis le navigateur : ce que l'API peut demander, et rien d'autre (ADR 0035).

L'API n'a aucun droit sur le serveur. Elle écrit **une ligne** dans un socket que tient systemd ;
le serveur la fait lire ici, dans un conteneur sans réseau, avant d'agir :

    cadence1 <action> <identifiant> <horodatage> <compte GitHub> <signature>

L'action vient d'une liste fermée : ni commande, ni option, ni chemin, ni version, ni adresse. La
signature prouve que la demande vient de l'API (le worker et les autres conteneurs n'ont pas sa
clé) ; l'identifiant et l'horodatage empêchent de la rejouer ; le rythme est borné.

Appelé par `infra/serveur/cadence.sh` (`_recevoir`) :

- `recevoir <dossier>` : lit la demande sur l'entrée, écrit `ACCEPTEE`, l'action, l'identifiant et
  le compte, ou `REFUSEE` et la raison, séparés par des tabulations ;
- `masquer <racine>` : lit des journaux sur l'entrée, les rend bornés et sans valeur de secret.
"""

import base64
import fcntl
import hashlib
import hmac
import json
import os
import re
import sys
import time
from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO
from urllib.parse import quote, quote_plus, urlsplit

from cadence.domaine.masquage import LONGUEUR_MIN_VALEUR, MASQUE, masquer

ACTIONS = (
    "mettre-a-jour",
    "revenir",
    "reprendre",
    "annuler",
    "sauvegarder",
    "essayer-restauration",
    "essayer-courriel",
)
SERVICES = (
    "api",
    "worker",
    "web",
    "caddy",
    "postgres",
    "temporal",
    "temporal-ui",
    "passerelle-llm",
    "passerelle-tls",
    "prometheus",
    "alertmanager",
    "node-exporter",
)
LIRE = "journaux-"
DEMANDES = frozenset((*ACTIONS, *(f"{LIRE}{s}" for s in SERVICES)))

TAILLE_MAX = 512
VALIDITE_S = 60
FENETRE_S = 3600
ACTIONS_PAR_HEURE = 12
LECTURES_PAR_HEURE = 240
REFUS_GARDES = 200

LIGNES_MAX = 300
LIGNE_MAX = 2_000
JOURNAUX_MAX = 200_000
"""Caractères rendus au plus : les dernières lignes."""

_FORME = re.compile(
    rb"cadence1 ([a-z-]{1,40}) ([0-9a-f]{32}) ([0-9]{10}) ([A-Za-z0-9-]{1,39}) ([0-9a-f]{64})\n"
)


class DemandeRefusee(Exception):
    """Le message, en clair et sans rien reprendre de la demande, dit pourquoi."""


@dataclass(frozen=True)
class Demande:
    action: str
    identifiant: str
    horodatage: int
    compte: str


def cle_des_demandes(cle_de_session: str) -> bytes:
    """Clé déduite de celle des sessions, que seule l'API reçoit : aucun secret de plus."""
    return hmac.new(cle_de_session.encode(), b"cadence : gestion du serveur", "sha256").digest()


def _corps(demande: Demande) -> bytes:
    return (
        f"cadence1 {demande.action} {demande.identifiant} {demande.horodatage} {demande.compte}"
    ).encode()


def ecrire_demande(demande: Demande, cle: bytes) -> bytes:
    corps = _corps(demande)
    return corps + b" " + hmac.new(cle, corps, hashlib.sha256).hexdigest().encode() + b"\n"


def lire_demande(recu: bytes, cle: bytes, maintenant: float) -> Demande:
    """Forme, signature, âge, liste. Rien n'est cru ni répété avant la signature."""
    trouve = _FORME.fullmatch(recu) if len(recu) <= TAILLE_MAX else None
    if trouve is None:
        raise DemandeRefusee("demande illisible")
    action, identifiant, horodatage, compte, signature = (m.decode() for m in trouve.groups())
    demande = Demande(action, identifiant, int(horodatage), compte)
    attendue = hmac.new(cle, _corps(demande), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(attendue, signature):
        raise DemandeRefusee("demande qui ne vient pas de Cadence")
    if abs(maintenant - demande.horodatage) > VALIDITE_S:
        raise DemandeRefusee("demande trop ancienne")
    if demande.action not in DEMANDES:
        raise DemandeRefusee("action inconnue")
    return demande


def _limiter(passees: Iterable[tuple[int, str, str]], demande: Demande) -> None:
    lecture = demande.action.startswith(LIRE)
    semblables = 0
    for _, action, identifiant in passees:
        if identifiant == demande.identifiant:
            raise DemandeRefusee("demande déjà reçue")
        semblables += action.startswith(LIRE) == lecture
    if semblables >= (LECTURES_PAR_HEURE if lecture else ACTIONS_PAR_HEURE):
        raise DemandeRefusee("trop de demandes depuis une heure : réessayez plus tard")


def _relire(chemin: Path, depuis: float) -> list[tuple[int, str, str]]:
    lues = []
    for ligne in chemin.read_text("utf-8").splitlines() if chemin.exists() else []:
        quand, action, identifiant = ligne.split("\t")
        if int(quand) >= depuis:
            lues.append((int(quand), action, identifiant))
    return lues


def _remplacer(chemin: Path, lignes: Iterable[str]) -> None:
    provisoire = chemin.with_name(f".{chemin.name}.nouveau")
    with provisoire.open("w", encoding="utf-8") as fichier:
        fichier.writelines(f"{ligne}\n" for ligne in lignes)
        fichier.flush()
        os.fsync(fichier.fileno())
    provisoire.replace(chemin)


def recevoir(recu: bytes, dossier: Path, maintenant: float) -> Demande:
    """Accepte une demande et la retient, ou lève `DemandeRefusee`, consignée elle aussi."""
    acceptees, refus = dossier / "acceptees", dossier / "refusees"
    with (dossier / ".demandes").open("w") as verrou:
        fcntl.flock(verrou, fcntl.LOCK_EX)
        try:
            cle = bytes.fromhex((dossier / "cle").read_text("ascii"))
            demande = lire_demande(recu, cle, maintenant)
            passees = _relire(acceptees, maintenant - FENETRE_S)
            _limiter(passees, demande)
        except DemandeRefusee as raison:
            anciens = refus.read_text("utf-8").splitlines() if refus.exists() else []
            _remplacer(refus, [*anciens, f"{int(maintenant)}\t{raison}"][-REFUS_GARDES:])
            raise
        passees.append((int(maintenant), demande.action, demande.identifiant))
        _remplacer(acceptees, ("\t".join(map(str, p)) for p in passees))
    return demande


# --- Journaux ---------------------------------------------------------------------------------

_NOM_SECRET = re.compile(
    r"CLE|KEY|SECRET|TOKEN|JETON|PASSWORD|MOT_DE_PASSE|PASSPHRASE|SEL_|CREDENTIAL", re.I
)
_PARAMETRE = re.compile(
    r"(?P<debut>[?&;](?:code|state|token|access_token|refresh_token|key|api_key|apikey|sig|"
    r"signature|secret|password|session)=)[^&\s\"'<>]+",
    re.I,
)
_COOKIE = re.compile(r"(?P<debut>\b(?:set-)?cookie[\"']?\s*[:=]\s*)[^\r\n]+", re.I)
_AUTRES_JETONS = re.compile(
    r"\b(?:(?:sk|rk|pk)_(?:live|test)_[A-Za-z0-9]{10,}|whsec_[A-Za-z0-9+/=]{16,}"
    r"|glpat-[A-Za-z0-9_\-]{16,}|hf_[A-Za-z0-9]{20,}|npm_[A-Za-z0-9]{20,}|pypi-[A-Za-z0-9_\-]{20,}"
    r"|xapp-[A-Za-z0-9\-]{10,}|ya29\.[A-Za-z0-9_\-]{20,}|GOCSPX-[A-Za-z0-9_\-]{16,}"
    r"|SG\.[A-Za-z0-9_\-]{16,}\.[A-Za-z0-9_\-]{16,}|ASIA[0-9A-Z]{16}|eyJ[A-Za-z0-9_\-.=]{30,}"
    r"|AGE-SECRET-KEY-[A-Z0-9]{20,}|gAAAAA[A-Za-z0-9_\-=]{40,})"
)
_BLOC = re.compile(r"(?<![A-Za-z0-9+/=])[A-Za-z0-9+/]{64,}={0,2}(?![A-Za-z0-9+/=])")
"""Ligne d'une clé privée dont le début est hors de ce qui est lu, ou clé longue sans préfixe.
Une empreinte SHA-256 (64 chiffres hexadécimaux) est gardée : elle dit quelle image tourne."""
_EMPREINTE = re.compile(r"[0-9a-f]{64}")


def valeurs_des_reglages(textes: Iterable[str]) -> set[str]:
    """Valeurs secrètes de fichiers `NOM=valeur`, et les formes sous lesquelles elles sortent."""
    valeurs: set[str] = set()
    for texte in textes:
        for ligne in texte.splitlines():
            nom, egal, valeur = ligne.partition("=")
            valeur = valeur.strip()
            if not egal or nom.lstrip().startswith("#") or len(valeur) < LONGUEUR_MIN_VALEUR:
                continue
            if "://" in valeur:
                try:
                    mot = urlsplit(valeur).password
                except ValueError:
                    mot = None
                if mot is not None:
                    valeurs |= {valeur, mot}
                elif "NOTIF" in nom or "SURVEILLANCE" in nom:  # l'adresse vaut mot de passe
                    valeurs.add(valeur)
            elif _NOM_SECRET.search(nom):
                valeurs.add(valeur)
    return valeurs | {forme for v in valeurs for forme in _formes(v)}


def _formes(valeur: str) -> set[str]:
    formes = {quote(valeur, safe=""), quote_plus(valeur), json.dumps(valeur)[1:-1]}
    formes.add(base64.b64encode(valeur.encode()).decode())
    try:
        clair = base64.b64decode(valeur, validate=True).decode()
    except ValueError:
        clair = valeur
    if "-----BEGIN" in clair:  # clé privée : chaque ligne, telle qu'un journal la couperait
        formes |= {
            ligne
            for brute in clair.replace("\\n", "\n").splitlines()
            if len(ligne := brute.strip()) >= 16 and not ligne.startswith("-----")
        }
    return formes


_SUITE_SANS_FIN = re.compile(r"\S{500,}")
LIGNE_LUE_MAX = 8_000


def _raccourcir(texte: str) -> str:
    """Rend le masquage court, quoi qu'un service ait écrit : chercher des formes de secret dans une
    suite de milliers de caractères sans espace prend un temps qui croît avec son carré.

    Rien n'est laissé à moitié : une suite démesurée disparaît entière, et une ligne démesurée est
    coupée entre deux mots."""
    return "\n".join(
        ligne if len(ligne) <= LIGNE_LUE_MAX else f"{ligne[:LIGNE_LUE_MAX].rsplit(maxsplit=1)[0]} …"
        for ligne in _SUITE_SANS_FIN.sub(MASQUE, texte).splitlines()
    )


def masquer_journaux(texte: str, valeurs: Iterable[str]) -> str:
    """Journaux d'un service sans valeur de secret : celles du serveur, puis les formes connues."""
    for valeur in sorted(valeurs, key=len, reverse=True):
        if len(valeur) >= LONGUEUR_MIN_VALEUR:
            texte = texte.replace(valeur, MASQUE)
    texte = masquer(_raccourcir(texte))
    texte = _AUTRES_JETONS.sub(MASQUE, texte)
    texte = _PARAMETRE.sub(lambda m: f"{m['debut']}{MASQUE}", texte)
    texte = _COOKIE.sub(lambda m: f"{m['debut']}{MASQUE}", texte)
    return _BLOC.sub(lambda m: m[0] if _EMPREINTE.fullmatch(m[0]) else MASQUE, texte)


def borner(texte: str) -> str:
    """Les dernières lignes, chacune coupée : à faire une fois le texte masqué."""
    gardees: deque[str] = deque()
    taille = 0
    for ligne in reversed(texte.splitlines()[-LIGNES_MAX:]):
        propre = "".join(c if c.isprintable() or c == "\t" else " " for c in ligne)
        propre = propre if len(propre) <= LIGNE_MAX else f"{propre[:LIGNE_MAX]}…"
        taille += len(propre) + 1
        if taille > JOURNAUX_MAX:
            break
        gardees.appendleft(propre)
    return "\n".join(gardees)


def _reglages(racine: Path) -> Iterable[str]:
    fichiers = [racine / ".env", *sorted((racine / "secrets").rglob("*"))]
    for fichier in fichiers:
        if fichier.is_file():
            texte = fichier.read_text("utf-8", errors="replace")
            # Un fichier d'une seule valeur (`mot-de-passe`, `cle`) n'a pas de nom de variable.
            yield texte if "=" in texte else f"SECRET={texte.strip()}"


def main(arguments: list[str] | None = None, entree: BinaryIO | None = None) -> int:
    commande, chemin = sys.argv[1:] if arguments is None else arguments
    entree = entree or sys.stdin.buffer
    if commande == "recevoir":
        try:
            demande = recevoir(entree.read(TAILLE_MAX + 1), Path(chemin), time.time())
        except DemandeRefusee as refus:
            print("REFUSEE", refus, sep="\t")
            return 0
        print("ACCEPTEE", demande.action, demande.identifiant, demande.compte, sep="\t")
        return 0
    if commande == "masquer":
        texte = entree.read().decode("utf-8", errors="replace")
        print(borner(masquer_journaux(texte, valeurs_des_reglages(_reglages(Path(chemin))))))
        return 0
    print("commande inconnue", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
