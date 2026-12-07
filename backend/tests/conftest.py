"""Configuration commune des tests.

Profils Hypothesis (tests par propriétés) :

- `defaut` (chargé d'office) : 200 exemples par propriété, sans limite de durée par exemple ;
- `recette` : 2 000 exemples, à lancer avec `uv run pytest --hypothesis-profile=recette`.
"""

from hypothesis import settings

settings.register_profile("defaut", max_examples=200, deadline=None)
settings.register_profile("recette", max_examples=2000, deadline=None)
settings.load_profile("defaut")
