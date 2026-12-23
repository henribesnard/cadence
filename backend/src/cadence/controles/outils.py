"""Appel des outils officiels des contrôles : gitleaks et osv-scanner (`spec` § 3.5, 3.7).

Rien n'est réimplémenté : la détection des secrets est celle de **gitleaks** (règles par
défaut), celle des dépendances et de leurs vulnérabilités celle d'**osv-scanner** (base
OSV). Chaque outil tourne dans un processus séparé, sur une copie temporaire des seuls
fichiers à analyser, avec un délai maximal.

Le contenu analysé vient de la PR, donc de l'agent : il ne doit pas pouvoir désactiver le
contrôle. Pour gitleaks, la configuration est imposée (`--config`, qui l'emporte sur un
`.gitleaks.toml` déposé dans la PR), aucun fichier `.gitleaksignore` n'est lu et les
commentaires `gitleaks:allow` sont ignorés. La valeur trouvée n'est lue que dans le rapport
temporaire, déposé à côté des lignes analysées et effacé avec elles, pour en calculer une
empreinte à clé : seuls la règle, le fichier, la ligne et cette empreinte sortent d'ici.
Versions et options vérifiées : ADR 0013.
"""

import asyncio
import contextlib
import json
import os
import posixpath
import re
import signal
import tempfile
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Any

from cadence.controles.diff import texte_positionne
from cadence.controles.modele import (
    AnalyseDependances,
    Fuite,
    Manifeste,
    Paquet,
    Vulnerabilite,
    empreinte_a_cle,
)
from cadence.domaine.alertes import SEPARATEUR

CODE_FUITES = 3
"""Code de sortie demandé à gitleaks quand il trouve un secret (ses erreurs rendent 1)."""

OSV_VULNERABILITES = 1
OSV_AUCUN_PAQUET = 128
"""Codes de sortie d'osv-scanner : 1 vulnérabilités trouvées, 128 aucun paquet trouvé."""


class OutilEnErreur(RuntimeError):
    """L'outil n'a pas pu rendre de résultat (absent, délai dépassé, code inattendu)."""


@dataclass(frozen=True)
class Outils:
    """Chemins des exécutables et délai maximal de chaque analyse."""

    gitleaks: str = "gitleaks"
    osv_scanner: str = "osv-scanner"
    delai_s: float = 300.0


def chemin_sur(chemin: str) -> str:
    """Chemin relatif sans `..` ni racine : sûr à recréer sous un dossier temporaire."""
    normal = posixpath.normpath(chemin)
    if normal.startswith(("/", "../")) or normal in {"..", "."} or "\x00" in normal:
        raise OutilEnErreur(f"chemin de fichier refusé : {chemin!r}")
    return normal


async def _executer(arguments: Sequence[str], dossier: Path, delai_s: float) -> tuple[int, bytes]:
    """Lance l'outil ; rend (code de sortie, sortie standard). Erreur standard écartée."""
    environnement = {"PATH": os.environ.get("PATH", ""), "HOME": str(dossier)}
    try:
        processus = await asyncio.create_subprocess_exec(
            *arguments,
            cwd=dossier,
            env=environnement,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError as erreur:
        raise OutilEnErreur(f"{posixpath.basename(arguments[0])} introuvable : {erreur}") from None
    try:
        sortie, _ = await asyncio.wait_for(processus.communicate(), delai_s)
    except TimeoutError:
        raise OutilEnErreur(f"{posixpath.basename(arguments[0])} : délai dépassé") from None
    finally:
        # Délai dépassé ou activité annulée : l'outil ne finit pas seul. Tout le groupe de
        # processus : un sous-processus de l'outil ne survit pas.
        if processus.returncode is None:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(processus.pid, signal.SIGKILL)
            await processus.wait()
    return processus.returncode or 0, sortie


def _ecrire(racine: Path, chemin: str, contenu: str) -> Path:
    cible = racine / chemin_sur(chemin)
    cible.parent.mkdir(parents=True, exist_ok=True)
    cible.write_text(contenu, encoding="utf-8")
    return cible


# --- gitleaks ----------------------------------------------------------------------------


async def rechercher_secrets(
    fichiers: Sequence[tuple[str, tuple[tuple[int, str], ...]]], outils: Outils, cle: bytes = b""
) -> tuple[Fuite, ...]:
    """Secrets dans les lignes données ((chemin, lignes numérotées) par fichier).

    `cle` : clé des empreintes ; sans elle, les fuites n'en portent pas.
    """
    a_lire = [(c, lignes) for c, lignes in fichiers if lignes]
    if not a_lire:
        return ()
    with tempfile.TemporaryDirectory(prefix="cadence-secrets-") as temporaire:
        dossier = Path(temporaire)
        arbre, vide = dossier / "arbre", dossier / "vide"
        arbre.mkdir()
        vide.mkdir()
        for chemin, lignes in a_lire:
            _ecrire(arbre, chemin, texte_positionne(lignes))
        rapport = dossier / "rapport.json"
        with resources.as_file(resources.files("cadence.controles") / "gitleaks.toml") as config:
            code, _ = await _executer(
                [
                    outils.gitleaks,
                    "dir",
                    str(arbre),
                    "--config",
                    str(config),
                    "--gitleaks-ignore-path",
                    str(vide),
                    "--ignore-gitleaks-allow",
                    "--no-banner",
                    "--no-color",
                    "--log-level",
                    "error",
                    "--exit-code",
                    str(CODE_FUITES),
                    "--report-format",
                    "json",
                    "--report-path",
                    str(rapport),
                ],
                dossier,
                outils.delai_s,
            )
        if code == 0:
            return ()
        if code != CODE_FUITES:
            raise OutilEnErreur(f"gitleaks a échoué (code {code})")
        return fuites_du_rapport(
            json.loads(rapport.read_text(encoding="utf-8")),
            arbre,
            {chemin_sur(chemin): dict(lignes) for chemin, lignes in a_lire},
            cle,
        )


def valeur_comparable(valeur: str) -> str:
    """La valeur trouvée, sans ce que sa présentation y ajoute : blancs et `\\n` écrits.

    Une clé privée tient sur plusieurs lignes : gitleaks rend aussi l'indentation d'un bloc
    YAML, les fins de ligne, ou les échappements d'une chaîne JSON ou d'un `.env`.
    """
    return re.sub(r"\\+[rnt]?|\s+", "", valeur)


def fuites_du_rapport(
    rapport: list[dict[str, Any]],
    arbre: Path,
    lignes: Mapping[str, Mapping[int, str]] | None = None,
    cle: bytes = b"",
) -> tuple[Fuite, ...]:
    """Fuites du rapport JSON de gitleaks, chemins rendus relatifs au dépôt.

    Avec `cle`, chaque fuite porte une empreinte en deux parties : la **valeur** trouvée par
    gitleaks, puis **où** elle est (fichier, règle, texte des lignes et rang parmi les copies
    identiques du fichier). Le numéro de ligne n'y entre pas : une alerte déplacée dans son
    fichier reste la même, un texte modifié ou une copie de plus en font une autre.
    Les deux parties sont des HMAC : ni la valeur ni la ligne ne se retrouvent par essais.
    """
    trouvees = {
        (
            os.path.relpath(str(entree.get("File", "")), arbre).replace(os.sep, "/"),
            int(entree.get("StartLine", 0)),
            str(entree.get("RuleID", "?")),
            int(entree.get("EndLine", entree.get("StartLine", 0))),
            str(entree.get("Secret", "")),
        )
        for entree in rapport
    }
    fuites: list[Fuite] = []
    copies: Counter[str] = Counter()
    for fichier, debut, regle, fin, valeur in sorted(trouvees):
        connues = (lignes or {}).get(fichier, {})
        textes = [connues[n] for n in range(debut, max(debut, fin) + 1) if n in connues]
        empreinte = ""
        if cle and textes and valeur:
            objet = empreinte_a_cle(cle, valeur_comparable(valeur))
            lieu = empreinte_a_cle(cle, objet, fichier, regle, *textes)
            empreinte = f"{objet}{SEPARATEUR}{empreinte_a_cle(cle, lieu, str(copies[lieu]))}"
            copies[lieu] += 1
        fuites.append(Fuite(regle, fichier, debut, empreinte))
    return tuple(fuites)


# --- osv-scanner ------------------------------------------------------------------------------


def lire_osv(resultat: dict[str, Any]) -> tuple[frozenset[Paquet], tuple[Vulnerabilite, ...]]:
    """Paquets et vulnérabilités de la sortie JSON d'osv-scanner (`--all-packages`)."""
    paquets: set[Paquet] = set()
    vulnerabilites: set[Vulnerabilite] = set()
    for source in resultat.get("results") or []:
        for entree in source.get("packages") or []:
            brut = entree.get("package") or {}
            paquet = Paquet(
                str(brut.get("ecosystem", "")),
                str(brut.get("name", "")),
                str(brut.get("version", "")),
            )
            paquets.add(paquet)
            for groupe in entree.get("groups") or []:
                ids = sorted(str(i) for i in groupe.get("ids") or [])
                severite = str(groupe.get("max_severity") or "")
                vulnerabilites.add(
                    Vulnerabilite(
                        paquet,
                        ids[0] if ids else "?",
                        float(severite) if severite else None,
                    )
                )
    ordre = sorted(vulnerabilites, key=lambda v: (v.paquet, v.identifiant))
    return frozenset(paquets), tuple(ordre)


async def _scanner(
    manifestes: Sequence[tuple[str, str]], outils: Outils
) -> tuple[frozenset[Paquet], tuple[Vulnerabilite, ...]]:
    if not manifestes:
        return frozenset(), ()
    with tempfile.TemporaryDirectory(prefix="cadence-dependances-") as temporaire:
        dossier = Path(temporaire)
        chemins = [_ecrire(dossier / "arbre", c, contenu) for c, contenu in manifestes]
        code, sortie = await _executer(
            [
                outils.osv_scanner,
                "scan",
                "source",
                "--format",
                "json",
                "--all-packages",
                # « : » devant le chemin : analyseur déduit du nom de fichier (documentation).
                *[f"--lockfile=:{c}" for c in chemins],
            ],
            dossier,
            outils.delai_s,
        )
    if code == OSV_AUCUN_PAQUET:
        return frozenset(), ()
    if code not in (0, OSV_VULNERABILITES):
        raise OutilEnErreur(f"osv-scanner a échoué (code {code})")
    try:
        return lire_osv(json.loads(sortie))
    except (ValueError, TypeError) as erreur:
        raise OutilEnErreur(f"sortie d'osv-scanner illisible : {erreur}") from None


async def analyser_dependances(
    manifestes: Sequence[Manifeste], outils: Outils
) -> AnalyseDependances:
    """Paquets avant et après, et vulnérabilités connues des paquets après."""
    avant, _ = await _scanner([(m.chemin, m.avant) for m in manifestes if m.avant], outils)
    apres, vulnerabilites = await _scanner(
        [(m.chemin, m.apres) for m in manifestes if m.apres], outils
    )
    return AnalyseDependances(avant, apres, vulnerabilites)
