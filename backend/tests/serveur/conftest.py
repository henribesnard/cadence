"""Un site neuf par fichier d'essais."""

from collections.abc import Iterator

import pytest

from serveur.banc import Site, ouvrir_site


@pytest.fixture(scope="module")
def site(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Site]:
    yield from ouvrir_site(tmp_path_factory.mktemp("serveur"))
