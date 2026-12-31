"""Registres de paquets d'un projet (session 38)."""

from cadence.domaine.registres import domaines_ouverts, registres_du_serveur

PYPI = ("pypi.org", "files.pythonhosted.org")


def test_domaines_ouverts() -> None:
    assert domaines_ouverts(None, (*PYPI, "miroir.test")) == (*PYPI, "miroir.test")
    assert domaines_ouverts(None, ()) == ()
    assert domaines_ouverts([], (*PYPI, "miroir.test")) == ("miroir.test",)
    assert domaines_ouverts(["npm"], PYPI) == ("registry.npmjs.org",)
    assert domaines_ouverts(["npm", "pypi"], ()) == (*PYPI, "registry.npmjs.org")


def test_registres_du_serveur() -> None:
    assert registres_du_serveur(PYPI) == ["pypi"]
    assert registres_du_serveur(("pypi.org",)) == []
    assert registres_du_serveur(("registry.npmjs.org", *PYPI)) == ["pypi", "npm"]
