"""Dernière version de `main` et contrôles automatiques du dépôt (session 38)."""

import httpx
import pytest
from githubkit.exception import RequestError

from cadence.github.client import DepotGitHub, creer_client
from cadence.github.faits import EtatControles, EtatVersion
from unitaires.github.test_client import Banc

CI = ".github/workflows/ci.yml"


async def test_commit_trouve_et_controles() -> None:
    banc = Banc()
    lire = banc.depot.version_main
    assert (await lire("spec/", "junit")).etat is EtatVersion.DOSSIER_ABSENT
    sha = banc.serveur.pousser("main", {"spec/README.md": "# Spec"}, "porteur")
    lue = await lire("spec/", "junit")
    assert (lue.etat, lue.commit_sha, lue.message) == (EtatVersion.LUE, sha, "commit main")
    assert lue.date is not None and lue.date.tzinfo is not None
    assert lue.controles is EtatControles.ABSENTS

    sha = banc.serveur.pousser("main", {CI: "on: push"}, "porteur")
    assert (await lire("spec/", "junit")).controles is EtatControles.SANS_RESULTATS
    banc.serveur.poser_run(sha, "CI")
    assert (await lire("spec/", "junit")).controles is EtatControles.EN_COURS
    banc.serveur.publier_artefact(sha, b"", nom="autre")
    assert (await lire("spec/", "junit")).controles is EtatControles.EN_COURS
    banc.serveur.publier_artefact(sha, b"")
    assert (await lire("spec/README.md", "junit")).controles is EtatControles.PRETS


async def test_depot_vide_refuse_ou_en_panne() -> None:
    banc = Banc()
    banc.serveur.vide = True
    assert (await banc.depot.version_main("spec/", "junit")).etat is EtatVersion.DEPOT_VIDE
    banc = Banc()
    banc.serveur.installations_sans_le_depot.add(banc.orch.installation_id)
    assert (await banc.depot.version_main("spec/", "junit")).etat is EtatVersion.REFUSE

    def coupure(_: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("coupure")

    client = creer_client(banc.orch, banc.serveur.depot, transport=httpx.MockTransport(coupure))
    depot = DepotGitHub(banc.serveur.depot, client, login_orchestrateur="o", login_agents="a")
    with pytest.raises(RequestError):
        await depot.version_main("spec/", "junit")
