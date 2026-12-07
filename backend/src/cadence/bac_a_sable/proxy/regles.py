"""Règles du proxy de sortie : configuration d'une passe, filtrage et injection d'en-têtes.

Ce module est **pur et limité à la bibliothèque standard** : il est importé à la fois par
le runner (qui écrit la configuration d'une passe) et par l'addon mitmproxy qui tourne
dans le conteneur du proxy (`addon.py`, monté en lecture seule à côté de ce fichier).
Toutes les décisions du proxy (domaine autorisé ou non, en-têtes à injecter) sont ici,
testées unitairement ; l'addon ne fait que les appliquer.

Format d'un motif de domaine :

- nom d'hôte exact : `api.mistral.ai` (ne couvre pas `x.api.mistral.ai`) ;
- joker de sous-domaine : `*.githubusercontent.com` (couvre `raw.githubusercontent.com`
  mais pas `githubusercontent.com` ni `evilgithubusercontent.com`).

Une adresse IP n'est jamais un motif valide : une passe ne joint que des noms.
"""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import re
import socket
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime

PORTS_AUTORISES: frozenset[int] = frozenset({80, 443})
"""Ports joignables par une passe (HTTP et HTTPS)."""

_ETIQUETTE = re.compile(r"^(?!-)[a-z0-9-]{1,63}(?<!-)$")
_ENTETE = re.compile(r"^[A-Za-z0-9!#$%&'*+.^_`|~-]+$")
_ENTETES_INTERDITS = frozenset({"host", "content-length", "transfer-encoding", "connection"})


class ConfigurationProxyInvalide(ValueError):
    """Configuration de passe refusée (motif, en-tête ou jeton invalide)."""


def normaliser_hote(hote: str) -> str:
    """Met un nom d'hôte sous forme canonique : minuscules, sans point final, sans crochets."""
    return hote.strip().strip("[]").rstrip(".").lower()


def est_adresse_ip(hote: str) -> bool:
    """Vrai si `hote` est une adresse IPv4 ou IPv6 littérale (y compris formes abrégées)."""
    candidat = normaliser_hote(hote)
    try:
        ipaddress.ip_address(candidat)
    except ValueError:
        pass
    else:
        return True
    # Formes que les résolveurs acceptent comme IPv4 sans que `ip_address` les reconnaisse :
    # entier (2130706433), hexadécimal (0x7f.0.0.1), octal (0177.0.0.1), forme courte (127.1).
    try:
        socket.inet_aton(candidat)
    except OSError:
        return False
    return True


def _nom_valide(nom: str) -> bool:
    etiquettes = nom.split(".")
    return (
        len(nom) <= 253
        and len(etiquettes) >= 2
        and all(_ETIQUETTE.match(e) for e in etiquettes)
        and not etiquettes[-1].isdigit()
    )


def valider_motif(motif: str) -> str:
    """Valide un motif de domaine et le rend normalisé, ou lève `ConfigurationProxyInvalide`."""
    normal = normaliser_hote(motif)
    nom = normal.removeprefix("*.")
    if est_adresse_ip(nom) or not _nom_valide(nom) or "*" in nom:
        raise ConfigurationProxyInvalide(f"motif de domaine invalide : {motif!r}")
    return normal


def hote_autorise(hote: str, motifs: tuple[str, ...]) -> bool:
    """Vrai si `hote` (nom, jamais une IP) correspond à l'un des motifs."""
    nom = normaliser_hote(hote)
    if not nom or est_adresse_ip(nom) or not _nom_valide(nom):
        return False
    for motif in motifs:
        if motif.startswith("*."):
            if nom.endswith(motif[1:]):
                return True
        elif nom == motif:
            return True
    return False


def empreinte_jeton(jeton: str) -> str:
    """Empreinte SHA-256 (hexadécimale) d'un jeton de passe : seule l'empreinte est stockée."""
    return hashlib.sha256(jeton.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class InjectionEntete:
    """En-tête posé par le proxy sur les requêtes d'une passe vers un domaine.

    `valeur` est le secret (en-tête complet, par exemple `Bearer …`) : elle n'existe que
    dans le fichier de configuration lu par le proxy, jamais dans le conteneur de passe.
    """

    domaine: str
    entete: str
    valeur: str = field(repr=False)


@dataclass(frozen=True)
class ConfigurationPasse:
    """Ce que le proxy sait d'une passe : son jeton, ses domaines et ses injections."""

    passe_id: uuid.UUID
    empreinte_jeton: str
    domaines: tuple[str, ...]
    injections: tuple[InjectionEntete, ...] = ()

    def __post_init__(self) -> None:
        if not re.fullmatch(r"[0-9a-f]{64}", self.empreinte_jeton):
            raise ConfigurationProxyInvalide("empreinte de jeton invalide")
        domaines = tuple(valider_motif(m) for m in self.domaines)
        object.__setattr__(self, "domaines", domaines)
        vus: set[tuple[str, str]] = set()
        normalisees = []
        for injection in self.injections:
            domaine = normaliser_hote(injection.domaine)
            if not hote_autorise(domaine, domaines) or domaine.startswith("*."):
                raise ConfigurationProxyInvalide(
                    f"injection vers un domaine non autorisé pour la passe : {injection.domaine!r}"
                )
            entete = injection.entete.strip()
            if not _ENTETE.match(entete) or entete.lower() in _ENTETES_INTERDITS:
                raise ConfigurationProxyInvalide(f"nom d'en-tête invalide : {injection.entete!r}")
            if "\r" in injection.valeur or "\n" in injection.valeur:
                raise ConfigurationProxyInvalide(f"valeur d'en-tête invalide pour {entete!r}")
            cle = (domaine, entete.lower())
            if cle in vus:
                raise ConfigurationProxyInvalide(
                    f"en-tête {entete!r} injecté deux fois vers {domaine!r}"
                )
            vus.add(cle)
            normalisees.append(InjectionEntete(domaine, entete, injection.valeur))
        object.__setattr__(self, "injections", tuple(normalisees))

    def verifier_jeton(self, jeton: str) -> bool:
        """Compare le jeton présenté à l'empreinte, en temps constant."""
        return hmac.compare_digest(empreinte_jeton(jeton), self.empreinte_jeton)

    def injections_pour(self, hote: str) -> tuple[InjectionEntete, ...]:
        """En-têtes à poser sur une requête vers `hote` (correspondance exacte)."""
        nom = normaliser_hote(hote)
        return tuple(i for i in self.injections if i.domaine == nom)

    def vers_json(self) -> str:
        return json.dumps(
            {
                "passe_id": str(self.passe_id),
                "empreinte_jeton": self.empreinte_jeton,
                "domaines": list(self.domaines),
                "injections": [
                    {"domaine": i.domaine, "entete": i.entete, "valeur": i.valeur}
                    for i in self.injections
                ],
            }
        )

    @classmethod
    def depuis_json(cls, texte: str) -> ConfigurationPasse:
        try:
            donnees = json.loads(texte)
            return cls(
                passe_id=uuid.UUID(donnees["passe_id"]),
                empreinte_jeton=donnees["empreinte_jeton"],
                domaines=tuple(donnees["domaines"]),
                injections=tuple(
                    InjectionEntete(i["domaine"], i["entete"], i["valeur"])
                    for i in donnees.get("injections", [])
                ),
            )
        except (KeyError, TypeError, ValueError) as erreur:
            if isinstance(erreur, ConfigurationProxyInvalide):
                raise
            raise ConfigurationProxyInvalide("configuration de passe illisible") from None


def identifiant_passe(texte: str) -> uuid.UUID | None:
    """Lit un identifiant de passe (nom d'utilisateur du proxy) ; `None` s'il est invalide.

    Seule une forme UUID canonique est acceptée : l'identifiant sert à construire le nom
    du fichier de configuration, aucun chemin ne doit pouvoir s'y glisser.
    """
    try:
        valeur = uuid.UUID(texte)
    except ValueError:
        return None
    return valeur if str(valeur) == texte else None


@dataclass(frozen=True)
class Decision:
    """Décision du proxy sur une connexion ou une requête."""

    autorisee: bool
    raison: str = ""


AUTORISEE = Decision(True)


def _hote_sans_port(autorite: str) -> str:
    """Hôte d'une autorité `hote[:port]` ou `[ipv6][:port]`, normalisé."""
    autorite = autorite.strip()
    if autorite.startswith("["):
        return normaliser_hote(autorite.split("]", 1)[0])
    return normaliser_hote(autorite.rsplit(":", 1)[0] if ":" in autorite else autorite)


def decider(
    configuration: ConfigurationPasse | None,
    hote: str,
    port: int,
    hote_entete: str | None = None,
    *,
    en_clair: bool,
) -> Decision:
    """Décide si une passe peut joindre `hote:port`.

    `hote_entete` est l'hôte annoncé par la requête elle-même (en-tête `Host` ou
    `:authority`) : s'il diffère de la destination réelle, la requête est refusée
    (contournement par en-tête `Host`).

    `en_clair` : la requête circule sans TLS entre le conteneur et le proxy, donc aussi
    vers le serveur. Une requête en clair vers un domaine porteur d'un secret pour la
    passe est refusée : un secret ne quitte jamais le proxy en clair (recette n° 1, R1).
    Pour l'ouverture d'un tunnel (`CONNECT`), qui ne porte aucun en-tête injecté,
    `en_clair=False`.
    """
    if configuration is None:
        return Decision(False, "passe inconnue, terminée ou jeton invalide")
    if est_adresse_ip(hote):
        return Decision(False, "adresse IP directe interdite")
    if port not in PORTS_AUTORISES:
        return Decision(False, f"port {port} interdit")
    if not hote_autorise(hote, configuration.domaines):
        return Decision(False, "domaine non autorisé pour la passe")
    if hote_entete is not None and _hote_sans_port(hote_entete) != normaliser_hote(hote):
        return Decision(False, "en-tête Host différent de la destination")
    if en_clair and configuration.injections_pour(hote):
        return Decision(False, "requête en clair vers un domaine porteur de secret")
    return AUTORISEE


@dataclass(frozen=True)
class RequeteRefusee:
    """Ligne du journal des requêtes refusées (une ligne JSON par refus)."""

    horodatage: datetime
    passe_id: uuid.UUID | None
    methode: str
    hote: str
    port: int
    raison: str

    def vers_json(self) -> str:
        return json.dumps(
            {
                "horodatage": self.horodatage.isoformat(),
                "passe_id": str(self.passe_id) if self.passe_id else None,
                "methode": self.methode,
                "hote": self.hote,
                "port": self.port,
                "raison": self.raison,
            },
            ensure_ascii=False,
        )

    @classmethod
    def depuis_json(cls, ligne: str) -> RequeteRefusee:
        donnees = json.loads(ligne)
        return cls(
            horodatage=datetime.fromisoformat(donnees["horodatage"]).astimezone(UTC),
            passe_id=uuid.UUID(donnees["passe_id"]) if donnees["passe_id"] else None,
            methode=donnees["methode"],
            hote=donnees["hote"],
            port=int(donnees["port"]),
            raison=donnees["raison"],
        )
