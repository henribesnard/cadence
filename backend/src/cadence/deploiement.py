"""Réglages d'un serveur : repris du poste, vérifiés, puis distribués service par service.

Appelé par `infra/serveur/cadence.sh` et, pour `exporter`, par `infra/sauvegarde.sh` sur le poste
(session 36, ADR 0032). Le fichier `/opt/cadence/.env` fait foi : une ligne `NOM=valeur` par
variable, valeur prise telle quelle, sans guillemets. Aucune valeur n'est jamais affichée ni passée
en argument : les messages ne citent que des noms.

- `exporter <dossier> <adresse>` : écrit la configuration réellement utilisée par ce poste, adaptée
  au serveur, avec les fichiers qu'elle désigne ;
- `initialiser <racine> <adresse>` : crée ou complète `.env`, secrets internes tirés au hasard ;
- `completer <racine>` : ajoute à `.env` les lignes de courriel qui manquent, vides ;
- `verifier <racine>` : dit en clair ce qui manque ou ne convient pas ;
- `distribuer <racine>` : écrit un fichier par service, avec les seuls secrets qui le concernent.
"""

import hmac
import os
import secrets
import shutil
import sys
import uuid
from collections.abc import Iterable, Mapping
from pathlib import Path
from urllib.parse import quote, urlsplit

import yaml
from cryptography.fernet import Fernet
from sqlalchemy import make_url

from cadence.base_du_poste import BaseInconnue, base_et_acces
from cadence.config import (
    VARIABLES_D_ABONNEMENT,
    ConfigurationInvalide,
    charger_configuration,
    cle_pem,
)
from cadence.gestion_serveur import cle_des_demandes

GRILLE = "grille-tarifaire.yaml"
PASSERELLE = "passerelle.yaml"
CLES_PASSERELLE = "passerelle-cles.env"
CONFIGURATION = "configuration.env"
REGLAGES_DU_SERVICE = "/etc/cadence"
PASSERELLE_SANS_MODELE = "model_list: []\n"
IMAGES_DE_PASSE = {
    "CADENCE_VIBE_IMAGE": "cadence-passe-vibe",
    "CADENCE_CLAUDE_CODE_IMAGE": "cadence-passe-claude-code",
    "CADENCE_MOTEUR_NEUTRE_IMAGE": "cadence-passe-openhands",
}
PASSERELLE_DES_PASSES = "passerelle.cadence.internal"

PROPRES_AU_POSTE = (
    "CADENCE_DEV_",
    "CADENCE_TEST_",
    "CADENCE_BAC_A_SABLE_",
    "CADENCE_METRIQUES_",
    "CADENCE_CONTROLES_GITLEAKS",
    "CADENCE_CONTROLES_OSV_SCANNER",
    "CADENCE_API_RACINE",
    "CADENCE_API_COOKIE_SECURISE",
    "CADENCE_PASSERELLE_CONFIG",
    "CADENCE_PASSERELLE_FICHIER_CLES",
    "CADENCE_PASSERELLE_EMPREINTE",
    "CADENCE_GRILLE_TARIFAIRE",
    "CADENCE_SAUVEGARDES",
    "CADENCE_TEMPORAL_ADDRESS",
    "CADENCE_AGENT_SIMULE",
)
"""Ports, chemins et adresses de la machine : le serveur a les siens."""
MEMOIRE_RESERVE_MO = 512

# Rôle et base PostgreSQL de la passerelle LLM (infra/passerelle/compte.sql).
COMPTE_PASSERELLE = "litellm"
"""Laissée libre par toute passe, même si elle prend sa limite : le serveur est partagé."""

RESERVEES_AU_WORKER = {
    "CADENCE_PASSERELLE_SEL_CLES",
    *VARIABLES_D_ABONNEMENT,
    "CADENCE_GITHUB_ORCH_PRIVATE_KEY",
    "CADENCE_GITHUB_AGENTS_PRIVATE_KEY",
    "CADENCE_SMTP_PASSWORD",
}
RESERVEES_A_L_API = {
    "CADENCE_API_CLE_SESSION",
    "CADENCE_API_CLE_CHIFFREMENT",
    "CADENCE_GITHUB_OAUTH_CLIENT_SECRET",
    "CADENCE_METRIQUES_JETON",
}
"""L'API est exposée à Internet, le worker non : aucun ne porte les secrets de l'autre."""

PORT_METRIQUES_WORKER = "9108"
DUREE_AVANT_ALERTE = "4h"

Valeurs = dict[str, str]


class DeploiementImpossible(Exception):
    """Le message, en clair et sans aucune valeur, dit quoi faire."""


# --- Fichiers -------------------------------------------------------------------------------


def lire(chemin: Path) -> Valeurs:
    """Lignes `NOM=valeur`. Une valeur entre guillemets est refusée : Docker la prendrait avec."""
    valeurs: Valeurs = {}
    for numero, ligne in enumerate(chemin.read_text(encoding="utf-8").splitlines(), 1):
        if not ligne.strip() or ligne.lstrip().startswith("#"):
            continue
        nom, egal, valeur = ligne.partition("=")
        if not egal or not nom.isidentifier():
            raise DeploiementImpossible(
                f"{chemin.name}, ligne {numero} : une ligne s'écrit NOM=valeur, sans « export » "
                "ni espace autour du signe égal."
            )
        if len(valeur) > 1 and valeur[0] == valeur[-1] and valeur[0] in "\"'":
            raise DeploiementImpossible(
                f"{chemin.name}, ligne {numero} : retirer les guillemets autour de la valeur "
                f"de {nom}."
            )
        valeurs[nom] = valeur.strip()
    return valeurs


def ecrire(chemin: Path, contenu: str, mode: int = 0o600) -> None:
    """Remplace le fichier d'un coup, jamais lisible par un autre compte entre-temps."""
    provisoire = chemin.with_name(f".{chemin.name}.nouveau")
    provisoire.unlink(missing_ok=True)
    descripteur = os.open(provisoire, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    with os.fdopen(descripteur, "w", encoding="utf-8") as fichier:
        os.fchmod(fichier.fileno(), mode)
        fichier.write(contenu)
        fichier.flush()
        os.fsync(fichier.fileno())
    provisoire.replace(chemin)


def lignes(valeurs: Mapping[str, str]) -> str:
    for nom, valeur in valeurs.items():
        if "\n" in valeur or "\r" in valeur:
            raise DeploiementImpossible(f"{nom} tient sur plusieurs lignes : une seule attendue.")
    return "".join(f"{nom}={valeur}\n" for nom, valeur in sorted(valeurs.items()))


# --- Du poste vers le serveur -----------------------------------------------------------------


def adresse_du_serveur(adresse: str) -> str:
    """`https://nom`, sans port ni chemin : c'est aussi l'adresse de retour chez GitHub."""
    morceaux = urlsplit(adresse.strip())
    hote = morceaux.hostname or ""
    if (
        morceaux.scheme != "https"
        or not hote
        or "." not in hote
        or morceaux.path not in ("", "/")
        or morceaux.query
        or morceaux.fragment
        or morceaux.username is not None
        or morceaux.netloc.lower() != hote
        or not all(c.isalnum() or c in ".-" for c in hote)
    ):
        raise DeploiementImpossible(
            "Adresse du serveur attendue sous la forme https://cadence.example.org, sans port "
            "ni chemin."
        )
    return f"https://{hote}"


def _locale(hote: str) -> bool:
    return hote in {"localhost", "::1"} or hote.startswith("127.")


def pour_le_serveur(
    environnement: Mapping[str, str], adresse: str, avec_grille: bool
) -> tuple[Valeurs, list[str]]:
    """Configuration du poste adaptée au serveur, et ce que le porteur doit savoir."""
    valeurs = {
        nom: valeur
        for nom, valeur in environnement.items()
        if (nom.startswith("CADENCE_") or nom.startswith("OTEL_"))
        and valeur.strip()
        and not nom.startswith(PROPRES_AU_POSTE)
    }
    dits: list[str] = []
    try:
        base, _, _ = base_et_acces(environnement.get("CADENCE_DATABASE_URL", ""))
    except BaseInconnue as erreur:
        raise DeploiementImpossible(str(erreur)) from None
    # Même nom de base que dans la copie ; compte et mot de passe propres au serveur.
    valeurs["CADENCE_DATABASE_URL"] = adresse_de_base(base)
    valeurs["CADENCE_DASHBOARD_URL"] = adresse
    for nom in ("CADENCE_GITHUB_ORCH_PRIVATE_KEY", "CADENCE_GITHUB_AGENTS_PRIVATE_KEY"):
        if nom in valeurs:
            valeurs[nom] = _cle_sur_une_ligne(nom, valeurs[nom])
    if avec_grille:
        valeurs["CADENCE_GRILLE_TARIFAIRE"] = f"{REGLAGES_DU_SERVICE}/{GRILLE}"
    if "CADENCE_PASSERELLE_CLE_MAITRE" in valeurs:
        valeurs["CADENCE_PASSERELLE_URL"] = "http://passerelle-llm:4000"
    for nom, image in IMAGES_DE_PASSE.items():
        if nom in valeurs:
            valeurs[nom] = image
    if "CADENCE_MOTEUR_NEUTRE_IMAGE" in valeurs:
        valeurs["CADENCE_MOTEUR_NEUTRE_URL_PASSERELLE"] = f"https://{PASSERELLE_DES_PASSES}"
    if _locale(valeurs.get("CADENCE_SMTP_HOST", "")):
        for nom in [n for n in valeurs if n.startswith("CADENCE_SMTP_")]:
            del valeurs[nom]
        if valeurs.get("CADENCE_EMAIL_TO", "").endswith("@exemple.test"):
            del valeurs["CADENCE_EMAIL_TO"]
        dits.append(
            "Les courriels de ce poste n'allaient que dans Mailpit : sur le serveur, compléter "
            "CADENCE_SMTP_HOST et CADENCE_EMAIL_TO, sinon aucune alerte n'arrivera."
        )
    if "CADENCE_COFFRE_CLE" not in valeurs:
        dits.append(
            "CADENCE_COFFRE_CLE n'est pas réglée sur ce poste : les clés enregistrées dans "
            "Réglages, s'il y en a, seront à ressaisir."
        )
    if "OTEL_EXPORTER_OTLP_ENDPOINT" in valeurs and _locale(
        urlsplit(valeurs["OTEL_EXPORTER_OTLP_ENDPOINT"]).hostname or ""
    ):
        del valeurs["OTEL_EXPORTER_OTLP_ENDPOINT"]
    return valeurs, dits


def _cle_sur_une_ligne(nom: str, valeur: str) -> str:
    """Clé PEM remise en base64 sur une ligne, forme acceptée par la configuration."""
    import base64

    try:
        return base64.b64encode(cle_pem(valeur).encode()).decode()
    except ValueError:
        raise DeploiementImpossible(f"{nom} : clé privée illisible sur ce poste.") from None


def adresse_de_base(base: str) -> str:
    mot = secrets.token_urlsafe(32)
    return f"postgresql+asyncpg://cadence:{mot}@postgres:5432/{quote(base, safe='')}"


def exporter(environnement: Mapping[str, str], dossier: Path, adresse: str, infra: Path) -> None:
    """Écrit dans `dossier` tout ce que la sauvegarde ne contient pas."""
    adresse = adresse_du_serveur(adresse)
    copies = (
        ("CADENCE_GRILLE_TARIFAIRE", GRILLE, Path.cwd()),
        # Relatif au dossier du compose, comme le lit Docker (docs/DEVELOPPEMENT.md).
        ("CADENCE_PASSERELLE_CONFIG", PASSERELLE, infra),
        ("CADENCE_PASSERELLE_FICHIER_CLES", CLES_PASSERELLE, infra),
    )
    presents = set()
    for variable, nom, racine in copies:
        chemin = environnement.get(variable, "").strip()
        if not chemin or chemin == "/dev/null":
            continue
        source = racine / Path(chemin).expanduser()
        if not source.is_file():
            raise DeploiementImpossible(f"{variable} désigne un fichier introuvable sur ce poste.")
        ecrire(dossier / nom, source.read_text(encoding="utf-8"))
        presents.add(nom)
    valeurs, dits = pour_le_serveur(environnement, adresse, GRILLE in presents)
    ecrire(dossier / CONFIGURATION, lignes(valeurs))
    print(f"Configuration : {len(valeurs)} variables copiées, valeurs non affichées.")
    for dit in dits:
        print(f"À savoir : {dit}")


# --- Sur le serveur ---------------------------------------------------------------------------


def _tirages() -> Mapping[str, str]:
    """Secrets internes, propres à cette installation : personne n'a à les choisir."""
    return {
        "CADENCE_ORGANISATION_ID": str(uuid.uuid4()),
        "CADENCE_API_CLE_SESSION": secrets.token_urlsafe(48),
        "CADENCE_API_CLE_CHIFFREMENT": Fernet.generate_key().decode(),
        "CADENCE_COFFRE_CLE": Fernet.generate_key().decode(),
        "CADENCE_METRIQUES_JETON": secrets.token_urlsafe(48),
    }


A_REMPLIR = (
    "CADENCE_GITHUB_OAUTH_CLIENT_ID",
    "CADENCE_GITHUB_OAUTH_CLIENT_SECRET",
    "CADENCE_GITHUB_ORCH_APP_ID",
    "CADENCE_GITHUB_ORCH_PRIVATE_KEY",
    "CADENCE_GITHUB_ORCH_INSTALLATION_ID",
    "CADENCE_GITHUB_ORCH_LOGIN",
    "CADENCE_GITHUB_AGENTS_APP_ID",
    "CADENCE_GITHUB_AGENTS_PRIVATE_KEY",
    "CADENCE_GITHUB_AGENTS_INSTALLATION_ID",
    "CADENCE_GITHUB_AGENTS_LOGIN",
    *VARIABLES_D_ABONNEMENT,
)

COURRIEL = {
    "CADENCE_SMTP_HOST": "serveur d'envoi de votre messagerie",
    "CADENCE_SMTP_PORT": "son port ; vide : 587",
    "CADENCE_SMTP_SECURITY": "starttls ou tls ; vide : starttls",
    "CADENCE_SMTP_USERNAME": "compte d'envoi",
    "CADENCE_SMTP_PASSWORD": "son mot de passe, ou un mot de passe d'application",
    "CADENCE_EMAIL_FROM": "adresse d'expédition, souvent celle du compte",
    "CADENCE_EMAIL_TO": "votre adresse, celle qui reçoit les alertes",
}
"""Lignes à remplir pour recevoir les alertes, et ce que chacune attend."""


def completer_courriel(chemin: Path) -> None:
    """Ajoute à la fin les lignes de courriel absentes, vides et expliquées (L6-7). Rien d'autre ne
    change : ni une valeur, ni une ligne que le porteur a mise en commentaire."""
    contenu = chemin.read_text(encoding="utf-8")
    connues = {
        ligne.lstrip("# \t").partition("=")[0].rstrip()
        for ligne in contenu.splitlines()
        if "=" in ligne
    }
    absentes = {nom: aide for nom, aide in COURRIEL.items() if nom not in connues}
    if not absentes:
        return
    if contenu and not contenu.endswith("\n"):
        contenu += "\n"
    contenu += "\n# Courriel : à remplir pour recevoir les alertes de Cadence.\n"
    contenu += "".join(f"# {aide}\n{nom}=\n" for nom, aide in absentes.items())
    ecrire(chemin, contenu)


def initialiser(racine: Path, adresse: str) -> None:
    """Crée `.env`, ou complète celui qui vient du poste. Ne remplace jamais une valeur présente :
    changer la clé du coffre rendrait illisibles les clés déjà enregistrées."""
    adresse = adresse_du_serveur(adresse)
    chemin = racine / ".env"
    migre = chemin.exists()
    valeurs = lire(chemin) if migre else dict.fromkeys(A_REMPLIR, "")
    if not migre:
        valeurs["CADENCE_PASSERELLE_CLE_MAITRE"] = f"sk-{secrets.token_urlsafe(32)}"
        valeurs["CADENCE_PASSERELLE_SEL_CLES"] = secrets.token_urlsafe(48)
        valeurs["CADENCE_PASSERELLE_URL"] = "http://passerelle-llm:4000"
        valeurs["CADENCE_MOTEUR_NEUTRE_URL_PASSERELLE"] = f"https://{PASSERELLE_DES_PASSES}"
        valeurs |= IMAGES_DE_PASSE
    if not valeurs.get("CADENCE_DATABASE_URL"):
        valeurs["CADENCE_DATABASE_URL"] = adresse_de_base("cadence")
    for nom, tirage in _tirages().items():
        # Sans la clé d'origine, une clé neuve ferait croire à un coffre en ordre : on le dit.
        if not valeurs.get(nom):
            valeurs[nom] = tirage
    valeurs["CADENCE_TEMPORAL_ADDRESS"] = "temporal:7233"
    valeurs["CADENCE_DASHBOARD_URL"] = adresse
    ecrire(chemin, lignes({n: v for n, v in valeurs.items() if v or n not in COURRIEL}))
    completer_courriel(chemin)


def verifier(valeurs: Mapping[str, str], adresse: str) -> tuple[list[str], list[str]]:
    """Ce qui empêche de démarrer, et ce qui mérite d'être su."""
    presentes = {n: v for n, v in valeurs.items() if v}
    bloquants: list[str] = []
    try:
        charger_configuration(presentes).exiger_api()
    except ConfigurationInvalide as erreur:
        bloquants += [ligne[2:] for ligne in str(erreur).splitlines() if ligne.startswith("- ")]
    if presentes.get("CADENCE_DASHBOARD_URL") != adresse:
        bloquants.append(f"CADENCE_DASHBOARD_URL : doit être l'adresse du serveur, {adresse}")
    avis: list[str] = []
    if presentes.get("CADENCE_API_COOKIE_SECURISE", "").lower() in {"false", "0", "no"}:
        bloquants.append("CADENCE_API_COOKIE_SECURISE : à retirer, le serveur est en HTTPS")
    if not presentes.get("CADENCE_SMTP_HOST") or not presentes.get("CADENCE_EMAIL_TO"):
        avis.append(
            "CADENCE_SMTP_HOST ou CADENCE_EMAIL_TO absente : aucune alerte ne vous parviendra"
        )
    if not all(
        presentes.get(f"CADENCE_GITHUB_ORCH_{n}")
        for n in ("APP_ID", "PRIVATE_KEY", "INSTALLATION_ID", "LOGIN")
    ):
        bloquants.append(
            "CADENCE_GITHUB_ORCH_* : l'App « Orchestrateur » est incomplète "
            "(docs/GITHUB-APPS.md) ; sans elle, Cadence travaillerait sur un faux dépôt"
        )
    agents = [f"CADENCE_GITHUB_AGENTS_{n}" for n in ("APP_ID", "PRIVATE_KEY", "INSTALLATION_ID")]
    if not all(presentes.get(nom) for nom in agents):
        avis.append("CADENCE_GITHUB_AGENTS_* incomplètes : aucune passe ne pourra partir")
    return bloquants, avis


def _alertmanager(valeurs: Mapping[str, str]) -> str:
    """Un seul destinataire : le porteur. Sans SMTP, les alertes restent dans Alertmanager."""
    courriel = bool(valeurs.get("CADENCE_SMTP_HOST") and valeurs.get("CADENCE_EMAIL_TO"))
    reglage: dict[str, object] = {
        "route": {
            "receiver": "porteur",
            "group_by": ["alertname"],
            "group_wait": "30s",
            "group_interval": "5m",
            "repeat_interval": DUREE_AVANT_ALERTE,
        },
        "receivers": [{"name": "porteur"}],
    }
    if courriel:
        port = valeurs.get("CADENCE_SMTP_PORT") or "587"
        securite = valeurs.get("CADENCE_SMTP_SECURITY") or "starttls"
        envoi: dict[str, object] = {
            "to": valeurs["CADENCE_EMAIL_TO"],
            "from": valeurs.get("CADENCE_EMAIL_FROM") or "cadence@localhost",
            "smarthost": f"{valeurs['CADENCE_SMTP_HOST']}:{port}",
            "require_tls": securite == "starttls",
            "send_resolved": True,
            "headers": {
                "Subject": '[Cadence] {{ if eq .Status "resolved" }}Rétabli : {{ end }}'
                "{{ .CommonAnnotations.resume }}"
            },
            "html": "",
            "text": "{{ range .Alerts }}{{ .Annotations.resume }}\n"
            "{{ .Annotations.description }}\n\n{{ end }}"
            "Que faire : docs/EXPLOITATION.md, « Alertes ».\n",
        }
        if securite == "tls":
            envoi["force_implicit_tls"] = True
        if valeurs.get("CADENCE_SMTP_USERNAME"):
            envoi["auth_username"] = valeurs["CADENCE_SMTP_USERNAME"]
            envoi["auth_password_file"] = "/etc/alertmanager/mot-de-passe"  # noqa: S105
        reglage["receivers"] = [{"name": "porteur", "email_configs": [envoi]}]
    return yaml.safe_dump(reglage, allow_unicode=True, sort_keys=False)


def _sans(valeurs: Mapping[str, str], noms: Iterable[str]) -> Valeurs:
    exclus = set(noms)
    return {n: v for n, v in valeurs.items() if v and n not in exclus}


def distribuer(
    racine: Path, etat: Path, groupe_passes: int, ip_passerelle: str, passes_max: int
) -> None:
    """Un fichier par service, dans `secrets/`, réécrits en entier à chaque fois.

    `passes_max` : passes simultanées que la mémoire de ce serveur permet. Une valeur écrite dans
    `.env` l'emporte ; le contrôle de la mémoire libre, lui, vaut toujours.
    """
    valeurs = lire(racine / ".env")
    passerelle = bool(valeurs.get("CADENCE_PASSERELLE_CLE_MAITRE"))
    cles = {n: v for n, v in valeurs.items() if n.startswith("CADENCE_PASSERELLE_CLE_")}
    cles.pop("CADENCE_PASSERELLE_CLE_MAITRE", None)
    dossier = racine / "secrets"
    for nom, mode in (("", 0o700), ("metriques", 0o755), ("alertes", 0o755)):
        (dossier / nom).mkdir(exist_ok=True)
        (dossier / nom).chmod(mode)

    # Adresse qui vaut mot de passe, pour `cadence surveiller` seul.
    communes = _sans(valeurs, {*cles, "CADENCE_SURVEILLANCE_URL"})
    ecrire(dossier / "api.env", lignes(_sans(communes, RESERVEES_AU_WORKER)))
    worker = {
        "CADENCE_BAC_A_SABLE_PASSES_SIMULTANEES_MAX": str(passes_max),
        "CADENCE_BAC_A_SABLE_MEMOIRE_RESERVE_MO": str(MEMOIRE_RESERVE_MO),
    }
    worker |= _sans(communes, RESERVEES_A_L_API) | {
        "CADENCE_METRIQUES_PORT": PORT_METRIQUES_WORKER,
        "CADENCE_METRIQUES_ADRESSE": "0.0.0.0",  # noqa: S104 (réseau interne de la pile)
        "CADENCE_BAC_A_SABLE_DOSSIER_ETAT": str(etat / "bac-a-sable"),
        "CADENCE_BAC_A_SABLE_GROUPE_PARTAGE": str(groupe_passes),
        "CADENCE_BAC_A_SABLE_UTILISATEUR_PROXY": "0:0",
    }
    if passerelle:
        worker["CADENCE_BAC_A_SABLE_CA_AMONT"] = str(etat / "autorites" / "ca-amont.pem")
        worker["CADENCE_BAC_A_SABLE_HOTES_INTERNES"] = f"{PASSERELLE_DES_PASSES}={ip_passerelle}"
    # Le worker lit la liste des modèles avec les clés des accès réglés par fichier (ADR 0028).
    worker |= _sans(cles, ())
    ecrire(dossier / "worker.env", lignes(worker))

    url = make_url(valeurs["CADENCE_DATABASE_URL"])
    compte, mot = str(url.username), str(url.password)
    ecrire(
        dossier / "postgres.env",
        lignes(
            {
                "POSTGRES_USER": compte,
                "POSTGRES_PASSWORD": mot,
                "POSTGRES_DB": str(url.database),
            }
        ),
    )
    ecrire(
        dossier / "passerelle.env",
        lignes(
            _sans(cles, ())
            | {
                "LITELLM_MASTER_KEY": valeurs.get("CADENCE_PASSERELLE_CLE_MAITRE", ""),
            }
        ),
    )
    # Le moteur de base de LiteLLM (Prisma) montre un instant ce mot de passe dans la liste des
    # programmes : il n'ouvre que la base de la passerelle, et ne dit rien de celui de Cadence.
    ecrire(
        dossier / "passerelle-base.env",
        lignes(
            {
                "BASE_UTILISATEUR": COMPTE_PASSERELLE,
                "BASE_MOT_DE_PASSE": hmac.new(
                    mot.encode(), COMPTE_PASSERELLE.encode(), "sha256"
                ).hexdigest(),
            }
        ),
    )
    # Lus par des comptes sans droit dans leurs conteneurs : le dossier parent, lui, est fermé.
    ecrire(dossier / "metriques" / "jeton", valeurs.get("CADENCE_METRIQUES_JETON", ""), 0o644)
    ecrire(dossier / "alertes" / "alertmanager.yml", _alertmanager(valeurs), 0o644)
    ecrire(dossier / "alertes" / "mot-de-passe", valeurs.get("CADENCE_SMTP_PASSWORD", ""), 0o644)
    # Clé qui reconnaît les demandes de l'écran « Serveur » : déduite, jamais choisie (ADR 0035).
    prive = racine / "gestion" / "prive"
    prive.mkdir(mode=0o700, parents=True, exist_ok=True)
    ecrire(prive / "cle", cle_des_demandes(valeurs.get("CADENCE_API_CLE_SESSION", "")).hex())
    if not (racine / "reglages" / PASSERELLE).exists():
        ecrire(racine / "reglages" / PASSERELLE, PASSERELLE_SANS_MODELE, 0o644)


def reprendre(dossier: Path, racine: Path) -> None:
    """Remet les réglages d'une copie (poste ou sauvegarde du serveur) à leur place."""
    source = dossier / CONFIGURATION
    if not source.is_file():
        raise DeploiementImpossible(
            f"{CONFIGURATION} manque dans la copie : elle ne vient ni de « make "
            "migrer-vers-serveur » ni d'une sauvegarde du serveur."
        )
    valeurs = lire(source)
    if (dossier / CLES_PASSERELLE).is_file():
        valeurs |= lire(dossier / CLES_PASSERELLE)
    actuel = racine / ".env"
    if actuel.exists():
        anciennes = lire(actuel)
        # Complété à la main depuis une première importation : gardé.
        valeurs |= {n: v for n, v in anciennes.items() if v and not valeurs.get(n)}
        # PostgreSQL garde le mot de passe donné à son premier démarrage : c'est lui qui vaut ici.
        ancienne = make_url(anciennes["CADENCE_DATABASE_URL"])
        base = make_url(valeurs["CADENCE_DATABASE_URL"]).database
        valeurs["CADENCE_DATABASE_URL"] = ancienne.set(database=base).render_as_string(
            hide_password=False
        )
    ecrire(actuel, lignes(valeurs))
    for nom in (GRILLE, PASSERELLE):
        if (dossier / nom).is_file():
            shutil.copyfile(dossier / nom, racine / "reglages" / nom)
            (racine / "reglages" / nom).chmod(0o644)


def main(arguments: list[str] | None = None) -> int:
    commande, *reste = sys.argv[1:] if arguments is None else arguments
    try:
        if commande == "exporter":
            exporter(os.environ, Path(reste[0]), reste[1], Path(reste[2]))
        elif commande == "adresse":
            print(adresse_du_serveur(reste[0]))
        elif commande == "initialiser":
            initialiser(Path(reste[0]), reste[1])
        elif commande == "completer":
            completer_courriel(Path(reste[0]) / ".env")
        elif commande == "reprendre":
            reprendre(Path(reste[0]), Path(reste[1]))
        elif commande == "distribuer":
            distribuer(Path(reste[0]), Path(reste[1]), int(reste[2]), reste[3], int(reste[4]))
        elif commande == "verifier":
            bloquants, avis = verifier(lire(Path(reste[0]) / ".env"), adresse_du_serveur(reste[1]))
            for dit in avis:
                print(f"À savoir : {dit}.")
            if bloquants:
                raise DeploiementImpossible(
                    "À corriger dans /opt/cadence/.env, puis relancer la même commande :\n"
                    + "\n".join(f"- {b}" for b in bloquants)
                )
        else:
            raise DeploiementImpossible(f"commande inconnue : {commande}")
    except DeploiementImpossible as erreur:
        print(erreur, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
