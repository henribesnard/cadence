"""`make passerelle-up` recrée la passerelle quand seul le contenu d'une extension montée change
(session 34) : vrais Makefile, compose et LiteLLM, sur une copie des fichiers."""

import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest

from integration.poste.test_sauvegarde import INFRA, Poste, _ports_libres

BACKEND = INFRA.parent / "backend"
SORTIE_SURE = "src/cadence/passerelle/sortie_sure.py"


class PosteCopie(Poste):
    def __init__(self, racine: Path) -> None:
        super().__init__(racine / "sauvegardes", "recreee")
        self.racine = racine
        shutil.copytree(INFRA, racine / "infra")
        (racine / "backend" / SORTIE_SURE).parent.mkdir(parents=True)
        for fichier in ("Makefile", SORTIE_SURE):
            shutil.copy(BACKEND / fichier, racine / "backend" / fichier)
        [port] = _ports_libres(1)
        self.environnement |= {
            "CADENCE_DEV_PASSERELLE_PORT": str(port),
            "CADENCE_PASSERELLE_CLE_MAITRE": "sk-essai-recreation",
        }

    def compose(self, *arguments: str) -> str:
        fichier = str(self.racine / "infra" / "docker-compose.dev.yml")
        return self.lancer("docker", "compose", "-f", fichier, *arguments)

    def passerelle_up(self) -> str:
        """Rend l'identifiant du conteneur ; le premier lancement télécharge l'image."""
        self.lancer("make", "-C", str(self.racine / "backend"), "passerelle-up", delai=600)
        return self.compose("--profile", "passerelle", "ps", "--quiet", "passerelle-llm").strip()

    def lue(self, fichier: str) -> str:
        return self.compose(
            *("--profile", "passerelle", "exec", "-T", "passerelle-llm", "cat", f"/app/{fichier}")
        )


@pytest.fixture
def poste(tmp_path: Path) -> Iterator[PosteCopie]:
    poste = PosteCopie(tmp_path)
    try:
        yield poste
    finally:
        # Volumes de ce projet d'essai seulement (`COMPOSE_PROJECT_NAME`).
        poste.compose("--profile", "passerelle", "down", "--volumes")


def test_passerelle_recreee_quand_une_extension_change(poste: PosteCopie) -> None:
    premier = poste.passerelle_up()
    assert premier and poste.passerelle_up() == premier  # rien n'a changé : rien n'est coupé
    for fichier in (
        poste.racine / "infra" / "passerelle" / "garde_sortie.py",
        poste.racine / "backend" / SORTIE_SURE,
    ):
        # Comme `git pull` : le fichier est remplacé, pas modifié sur place.
        neuf = fichier.with_suffix(".neuf")
        neuf.write_text(fichier.read_text(encoding="utf-8") + "\n# version suivante\n", "utf-8")
        neuf.replace(fichier)
        suivant = poste.passerelle_up()
        assert suivant != premier
        assert "# version suivante" in poste.lue(fichier.name)
        premier = suivant
