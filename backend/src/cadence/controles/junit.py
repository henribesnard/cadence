"""Lecture de l'artefact JUnit de la CI : nombre de tests exécutés (RG-08, `spec` § 3.5).

L'artefact est une archive zip (format des artefacts GitHub Actions) contenant un ou
plusieurs rapports JUnit XML. Chaque `testcase` compte pour un test ; un `testcase` qui
contient `skipped` est ignoré (désactivé), les autres ont été exécutés, réussis ou non.

Le XML est produit par la CI d'une branche que l'agent a pu modifier : il est lu comme une
donnée non fiable. `xml.etree.ElementTree` ne résout aucune entité externe, et l'expat
fourni avec Python 3.12 (≥ 2.4.1) n'est vulnérable ni au « billion laughs » ni à
l'explosion quadratique (documentation de Python, « XML vulnerabilities ») : la version
d'expat est vérifiée au chargement. La taille décompressée de l'archive est plafonnée.
"""

import io
import pyexpat
import zipfile
from collections.abc import Iterable
from xml.etree import ElementTree

from cadence.controles.modele import ComptageTests

TAILLE_MAX_DECOMPRESSEE = 64 * 1024 * 1024
"""Octets décompressés au plus par archive JUnit (garde contre une archive piégée)."""

EXPAT_MIN = (2, 4, 1)


class JUnitInvalide(ValueError):
    """Artefact JUnit illisible : archive corrompue, trop grosse ou XML invalide."""


def _verifier_expat() -> None:
    if pyexpat.version_info < EXPAT_MIN:  # pragma: no cover (expat de Python 3.12 ≥ 2.5)
        raise RuntimeError(f"expat {pyexpat.version_info} trop ancien pour lire du XML non fiable")


_verifier_expat()


def _identifiant(cas: ElementTree.Element) -> str:
    classe = cas.get("classname") or cas.get("file") or ""
    nom = cas.get("name") or ""
    return f"{classe}::{nom}" if classe else nom


def compter_xml(contenu: bytes) -> ComptageTests:
    """Tests d'un rapport JUnit XML (`testsuites` ou `testsuite` à la racine)."""
    try:
        racine = ElementTree.fromstring(contenu)  # noqa: S314 (voir la docstring du module)
    except ElementTree.ParseError as erreur:
        raise JUnitInvalide(f"XML JUnit invalide : {erreur}") from None
    executes, ignores = 0, 0
    identifiants: set[str] = set()
    for cas in racine.iter("testcase"):
        if cas.find("skipped") is not None:
            ignores += 1
            continue
        executes += 1
        identifiants.add(_identifiant(cas))
    return ComptageTests(executes, ignores, frozenset(identifiants))


def fusionner(comptages: Iterable[ComptageTests]) -> ComptageTests:
    executes, ignores = 0, 0
    identifiants: set[str] = set()
    for comptage in comptages:
        executes += comptage.executes
        ignores += comptage.ignores
        identifiants |= comptage.identifiants
    return ComptageTests(executes, ignores, frozenset(identifiants))


def compter_archive(archive: bytes, taille_max: int = TAILLE_MAX_DECOMPRESSEE) -> ComptageTests:
    """Tests de tous les fichiers `.xml` d'une archive d'artefact JUnit."""
    try:
        with zipfile.ZipFile(io.BytesIO(archive)) as zip_:
            membres = [m for m in zip_.infolist() if m.filename.endswith(".xml")]
            if not membres:
                raise JUnitInvalide("aucun rapport JUnit (.xml) dans l'artefact")
            if sum(m.file_size for m in membres) > taille_max:
                raise JUnitInvalide(f"artefact JUnit de plus de {taille_max} octets décompressés")
            return fusionner(compter_xml(zip_.read(m)) for m in membres)
    except zipfile.BadZipFile as erreur:
        raise JUnitInvalide(f"archive JUnit illisible : {erreur}") from None
