"""Modèles annoncés par les CLI officielles (session 32), sans Docker.

Les réponses reprennent les formes constatées avec Claude Code 2.1.346 et Vibe 3.2.3 (ADR 0028).
"""

import base64
import json
import uuid
from typing import Any, cast

import pytest
from pydantic import SecretStr

from aides.faux_runner import FauxRunner
from cadence.adaptateurs.annonces import programme
from cadence.adaptateurs.claude_code import AdaptateurClaudeCode, modeles_claude
from cadence.adaptateurs.cli_abonnement import (
    AdaptateurCliAbonnement,
    AnnonceImpossible,
    JetonAbonnement,
    ParametresCli,
)
from cadence.adaptateurs.vibe import AdaptateurVibe, modeles_vibe
from cadence.bac_a_sable.runner import OrdreExecution, ResultatExecution, Runner
from cadence.catalogue.sources import ListeInvalide

VALEUR = "valeur-de-test"
CLAUDE = [
    {"value": "default", "resolvedModel": "claude-b", "displayName": "Default"},
    {"value": "sonnet", "resolvedModel": "claude-a", "displayName": "Modèle A"},
    {"value": "claude-b", "resolvedModel": "claude-b", "displayName": "Modèle B"},
]
VIBE = {
    "options": [{"value": "vibe-1", "name": "Vibe 1"}, {"value": "vibe-2", "name": "Vibe 2"}],
    "catalogue": [
        {
            "id": "vibe-1",
            "aliases": ["vibe-latest"],
            "max_context_length": 262144,
            "capabilities": {"function_calling": True},
        },
        {"id": "hors-forfait"},
    ],
}


class RunnerDirect(FauxRunner):
    """Le conteneur finit aussitôt, avec les journaux fixés par le test."""

    async def executer(self, ordre: OrdreExecution) -> ResultatExecution:
        await self.demarrer(ordre)
        return await self.resultat(ordre.passe_id)


def journaux(sortie: Any) -> str:
    code = base64.b64encode(json.dumps(sortie).encode()).decode()
    return f"cadence:debut-agent\ncadence:fin-agent 0\ncadence:sortie {code}\n"


def adaptateur(nom: str, journal: str) -> tuple[AdaptateurCliAbonnement, RunnerDirect]:
    runner = RunnerDirect([journal])
    classe = AdaptateurVibe if nom == "vibe" else AdaptateurClaudeCode

    async def acces(*_: Any) -> Any:
        raise AssertionError("aucun dépôt n'est ouvert pour lire des modèles")

    return (
        classe(
            cast(Runner, runner),
            ParametresCli(image=f"cadence-passe-{nom}:essai"),
            JetonAbonnement(nom, SecretStr(VALEUR)),
            acces,
        ),
        runner,
    )


def test_claude_un_modele_par_nom_complet() -> None:
    lus = modeles_claude(json.dumps(CLAUDE).encode())
    assert [(x.modele, x.nom, x.alias) for x in lus] == [
        ("claude-a", "Modèle A", ("sonnet",)),
        ("claude-b", "Modèle B", ()),
    ]
    assert all(x.prix is None for x in lus)


def test_vibe_seulement_les_choix_du_forfait() -> None:
    lus = modeles_vibe(json.dumps(VIBE).encode())
    assert [(x.modele, x.contexte_max, x.alias) for x in lus] == [
        ("vibe-1", 262144, ("vibe-latest",)),
        ("vibe-2", None, ()),
    ]


@pytest.mark.parametrize("octets", [b"{", b'{"a": 1}', b'["x"]', b"null"])
def test_forme_inconnue_refusee(octets: bytes) -> None:
    for lire in (modeles_claude, modeles_vibe):
        with pytest.raises(ListeInvalide):
            lire(octets)


@pytest.mark.parametrize(("nom", "sortie"), [("vibe", VIBE), ("claude_code", CLAUDE)])
async def test_lecture_dans_l_image_existante_sans_message(nom: str, sortie: Any) -> None:
    cli, runner = adaptateur(nom, journaux(sortie))
    assert len(await cli.modeles_annonces(uuid.uuid4())) == 2
    (ordre,) = runner.lances
    assert ordre.image == f"cadence-passe-{nom}:essai"
    assert ordre.commande == ("python3", "-c", programme(nom))
    assert VALEUR not in repr(ordre.commande) + repr(ordre.variables)


async def test_sans_sortie_ou_liste_vide_aucun_modele_invente() -> None:
    muette, _ = adaptateur("vibe", "cadence:debut-agent\ncadence:fin-agent 1\n")
    with pytest.raises(AnnonceImpossible):
        await muette.modeles_annonces(uuid.uuid4())
    vide, _ = adaptateur("claude_code", journaux([]))
    with pytest.raises(ListeInvalide):
        await vide.modeles_annonces(uuid.uuid4())


def test_programmes_sans_dependance_et_valides() -> None:
    for nom in ("vibe", "claude_code"):
        texte = programme(nom)
        compile(texte, nom, "exec")
        assert "import cadence" not in texte and "from cadence" not in texte
