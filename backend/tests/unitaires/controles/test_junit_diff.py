"""Lecture de l'artefact JUnit et des lignes ajoutées d'un diff (session 16)."""

import io
import zipfile

import pytest

from cadence.controles.diff import lignes_ajoutees, lignes_du_contenu, texte_positionne
from cadence.controles.junit import JUnitInvalide, compter_archive, compter_xml

JUNIT = b"""<?xml version="1.0" encoding="utf-8"?>
<testsuites>
  <testsuite name="pytest" tests="4">
    <testcase classname="tests.test_a" name="test_un" time="0.1"/>
    <testcase classname="tests.test_a" name="test_deux"><failure message="non"/></testcase>
    <testcase classname="tests.test_a" name="test_trois"><skipped message="plus tard"/></testcase>
    <testcase file="tests/test_b.py" name="test_quatre"><error message="boum"/></testcase>
  </testsuite>
</testsuites>
"""


def archive(*fichiers: tuple[str, bytes]) -> bytes:
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w") as zip_:
        for nom, contenu in fichiers:
            zip_.writestr(nom, contenu)
    return tampon.getvalue()


def test_compter_xml_executes_ignores_et_identifiants() -> None:
    comptage = compter_xml(JUNIT)
    assert (comptage.executes, comptage.ignores) == (3, 1)
    assert comptage.identifiants == {
        "tests.test_a::test_un",
        "tests.test_a::test_deux",
        "tests/test_b.py::test_quatre",
    }


def test_compter_xml_testsuite_a_la_racine_et_sans_classe() -> None:
    comptage = compter_xml(b'<testsuite><testcase name="seul"/></testsuite>')
    assert comptage.executes == 1 and comptage.identifiants == {"seul"}


def test_compter_archive_additionne_les_rapports() -> None:
    zip_ = archive(
        ("backend.xml", JUNIT),
        ("web/junit.xml", b'<testsuite><testcase classname="w" name="t"/></testsuite>'),
        ("LISEZMOI.txt", b"ignore"),
    )
    comptage = compter_archive(zip_)
    assert comptage.executes == 4 and "w::t" in comptage.identifiants


@pytest.mark.parametrize(
    ("contenu", "message"),
    [
        (b"pas une archive", "archive JUnit illisible"),
        (archive(("a.txt", b"x")), "aucun rapport JUnit"),
        (archive(("a.xml", b"<testsuite>")), "XML JUnit invalide"),
    ],
)
def test_archive_invalide(contenu: bytes, message: str) -> None:
    with pytest.raises(JUnitInvalide, match=message):
        compter_archive(contenu)


def test_archive_trop_grosse_refusee_avant_lecture() -> None:
    with pytest.raises(JUnitInvalide, match="octets décompressés"):
        compter_archive(archive(("a.xml", JUNIT)), taille_max=10)


def test_xml_piege_refuse() -> None:
    """« Billion laughs » : expat ≥ 2.4.1 refuse l'amplification au lieu de l'exécuter."""
    entites = '<!ENTITY a0 "rire">' + "".join(
        f'<!ENTITY a{i} "{f"&a{i - 1};" * 10}">' for i in range(1, 10)
    )
    piege = f'<?xml version="1.0"?><!DOCTYPE t [{entites}]><testsuite name="&a9;"/>'.encode()
    with pytest.raises(JUnitInvalide):
        compter_xml(piege)


def test_entite_externe_non_resolue() -> None:
    externe = (
        b'<?xml version="1.0"?><!DOCTYPE t [<!ENTITY x SYSTEM "file:///etc/passwd">]>'
        b'<testsuite><testcase name="&x;"/></testsuite>'
    )
    with pytest.raises(JUnitInvalide):
        compter_xml(externe)


# --- Diff -----------------------------------------------------------------------------------

PATCH = """@@ -1,3 +1,4 @@
 ligne un
-ancienne
+nouvelle
+ajoutée
 ligne quatre
@@ -10,0 +11,2 @@
+fin a
+fin b
\\ No newline at end of file"""


def test_lignes_ajoutees_a_leur_numero() -> None:
    assert lignes_ajoutees(PATCH) == ((2, "nouvelle"), (3, "ajoutée"), (11, "fin a"), (12, "fin b"))


def test_texte_positionne() -> None:
    texte = texte_positionne(((2, "b"), (4, "d")))
    assert texte == "\nb\n\nd\n"
    assert texte_positionne(()) == ""


def test_lignes_du_contenu() -> None:
    assert lignes_du_contenu("a\nb\n") == ((1, "a"), (2, "b"))
