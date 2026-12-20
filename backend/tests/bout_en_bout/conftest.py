"""Fixtures des scénarios de bout en bout (session 24) : base neuve migrée par module.

Exigent l'infrastructure de développement démarrée (`make infra-up` : PostgreSQL, Temporal,
Mailpit) et, pour le scénario qui passe par le runner et le proxy de sortie, un démon
Docker. Une infrastructure absente fait échouer les scénarios (jamais d'évitement).
"""

from collections.abc import Iterator

import pytest

from bout_en_bout.pile import base_neuve


@pytest.fixture(scope="module")
def url_base() -> Iterator[str]:
    with base_neuve() as url:
        yield url
