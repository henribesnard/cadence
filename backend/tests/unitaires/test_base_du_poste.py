"""Base de Cadence lue dans son adresse, pour la sauvegarde du poste (lot 5, RL-36)."""

import pytest

from cadence import base_du_poste
from cadence.base_du_poste import BaseInconnue, base_et_acces

PILOTE = "postgresql+asyncpg"


@pytest.mark.parametrize(
    ("suite", "base", "compte"),
    [
        ("//porteur@127.0.0.1:5432/pilote", "pilote", "porteur"),
        ("//porteur@127.0.0.1/mes%20projets%2F2026", "mes projets/2026", "porteur"),
        ("//moi%40ici@127.0.0.1/pilote?ssl=disable", "pilote", "moi@ici"),
        ("//porteur@/pilote?host=127.0.0.1&prepared_statement_cache_size=0", "pilote", "porteur"),
        ("//porteur@127.0.0.1/?database=pilote", "pilote", "porteur"),
    ],
)
def test_base_et_compte_comme_sqlalchemy(suite: str, base: str, compte: str) -> None:
    lue, lu, acces = base_et_acces(f"{PILOTE}:{suite}")
    assert (lue, lu) == (base, compte)
    assert "prepared_statement_cache_size" not in acces


@pytest.mark.parametrize(
    "adresse",
    [
        "",
        "   ",
        "pas-une-adresse",
        "inconnu://porteur@127.0.0.1/pilote",
        f"{PILOTE}://porteur@127.0.0.1:port/pilote",
        f"{PILOTE}://porteur@127.0.0.1/",
        f"{PILOTE}://127.0.0.1/pilote",
        f"{PILOTE}://porteur@127.0.0.1/pilote%0Aautre",
        f"{PILOTE}://porteur@127.0.0.1/litellm",
        f"{PILOTE}://porteur@127.0.0.1/postgres",
    ],
)
def test_adresse_inutilisable_refusee_sans_la_montrer(
    adresse: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(BaseInconnue):
        base_et_acces(adresse)
    monkeypatch.setenv("CADENCE_DATABASE_URL", adresse)
    assert base_du_poste.main() == 1
    sortie = capsys.readouterr()
    assert sortie.out == "" and sortie.err.strip()
    assert "127.0.0.1" not in sortie.err and "porteur" not in sortie.err
