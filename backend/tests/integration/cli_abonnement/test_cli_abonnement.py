"""Adaptateurs `vibe` et `claude_code` dans le vrai bac à sable, CLI simulées (session 20).

Critères de `sessions/20-adaptateurs-abonnement.md` :

- les deux adaptateurs passent les tests sur CLI simulées (succès, échec, quota épuisé,
  délai) ;
- le conteneur ne contient jamais la vraie valeur du jeton : il n'en voit qu'une valeur
  factice, le proxy pose la vraie vers le seul domaine officiel (vérifié par le faux
  serveur, l'environnement du conteneur et ses journaux).
"""

import asyncio
import uuid
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from typing import Any

import docker
import pytest
from pydantic import SecretStr

from aides.cli_abonnement import IMAGE_CLAUDE, IMAGE_VIBE, JETONS, BancCli
from cadence.adaptateurs.cli_abonnement import (
    UNITE_COUT_CLI,
    AdaptateurCliAbonnement,
    JetonAbonnement,
)
from cadence.adaptateurs.compte_rendu import en_bloc, valider
from cadence.adaptateurs.interface import EtatPasse, IssueEssai, OrdreDePasse, ResultatPasse
from cadence.domaine.etats.modele import EtatCompteRendu, TypePasse
from cadence.domaine.fenetres import Fenetre
from integration.moteur_neutre.conftest import client_docker  # noqa: F401

COMPTE_RENDU = {
    "type_passe": "developpement",
    "etat": "terminée",
    "criteres": [{"code": "C1", "atteint": True, "preuve": "test_c1"}],
    "commits": ["abc1234"],
}
BLOC = en_bloc(valider(COMPTE_RENDU))
DOMAINES = {"vibe": "api.mistral.ai", "claude_code": "api.anthropic.com"}


def ordre(depot: str, scenario: str, agent: str, duree: timedelta) -> OrdreDePasse:
    return OrdreDePasse(
        passe_id=uuid.uuid4(),
        session_numero="20",
        type_passe=TypePasse.DEVELOPPEMENT,
        agent=agent,
        depot=depot,
        branche="session/20-essai",
        prompt=f"SCENARIO: {scenario}\nRÉPONSE:\n{BLOC}",
        duree_max=duree,
    )


def adaptateur(banc: BancCli, agent: str, depot: str) -> AdaptateurCliAbonnement:
    return banc.vibe(depot) if agent == "vibe" else banc.claude(depot)


async def executer(
    banc: BancCli,
    agent: str,
    scenario: str,
    duree: timedelta = timedelta(hours=1),
    pendant: Any = None,
) -> tuple[ResultatPasse, EtatPasse, str]:
    depot = banc.nouveau_depot()
    a = adaptateur(banc, agent, depot)
    o = ordre(depot, scenario, agent, duree)
    poignee = await a.demarrer(o)
    vu = False
    async with asyncio.timeout(240):
        while (etat := await a.etat(poignee)) is EtatPasse.EN_COURS:
            if pendant is not None and not vu:
                vu = await pendant(banc, o.passe_id)
            await asyncio.sleep(0.5)
    if pendant is not None:
        assert vu, "conteneur jamais observé pendant la passe"
    resultat = await a.resultat(poignee)
    assert banc.runner()._conteneur(o.passe_id) is None  # supprimé à la fin
    return resultat, etat, depot


def jamais_le_vrai_jeton(resultat: ResultatPasse) -> None:
    texte = "\n".join(resultat.journaux) + (resultat.motif_echec or "")
    for valeur in JETONS.values():
        assert valeur not in texte


@pytest.mark.parametrize("agent", ["vibe", "claude_code"])
async def test_succes_compte_rendu_et_jeton_pose_par_le_proxy(
    banc_cli: BancCli, agent: str
) -> None:
    resultat, etat, depot = await executer(banc_cli, agent, "succes")
    assert etat is EtatPasse.TERMINEE, resultat.journaux
    assert resultat.compte_rendu is not None
    assert resultat.compte_rendu.etat is EtatCompteRendu.TERMINEE
    assert resultat.unite == UNITE_COUT_CLI
    assert resultat.quantite == (Decimal("0.0125") if agent == "vibe" else Decimal("0.42"))
    assert resultat.quota_epuise is None
    # Le commit de l'agent est poussé (jeton du dépôt posé par le proxy).
    assert "session/20-essai" in banc_cli.branches(depot)
    # Le simulateur n'a vu qu'une valeur factice ; le fournisseur a reçu le vrai jeton.
    assert any("factice" in ligne and "NON" not in ligne for ligne in resultat.journaux)
    if agent == "claude_code":
        assert any("clé d'API absente" in ligne for ligne in resultat.journaux)
    domaine = DOMAINES[agent]
    recues = [r for r in banc_cli.requetes() if r["hote"] == domaine]
    assert recues and all(r["authorization"] == f"Bearer {JETONS[domaine]}" for r in recues)
    jamais_le_vrai_jeton(resultat)


@pytest.mark.parametrize("agent", ["vibe", "claude_code"])
async def test_echec_de_la_cli(banc_cli: BancCli, agent: str) -> None:
    resultat, etat, _ = await executer(banc_cli, agent, "echec")
    assert etat is EtatPasse.ECHEC
    assert resultat.compte_rendu is None and resultat.quota_epuise is None
    attendu = "lancement refusé (usage_error)" if agent == "vibe" else "error_during_execution"
    assert resultat.motif_echec is not None and attendu in resultat.motif_echec
    jamais_le_vrai_jeton(resultat)


@pytest.mark.parametrize("agent", ["vibe", "claude_code"])
async def test_quota_epuise(banc_cli: BancCli, agent: str) -> None:
    resultat, etat, _ = await executer(banc_cli, agent, "quota")
    assert etat is EtatPasse.ECHEC
    assert resultat.quota_epuise is not None, resultat.journaux
    assert resultat.motif_echec is not None
    assert resultat.motif_echec.startswith(f"quota de l'abonnement épuisé ({agent})")
    jamais_le_vrai_jeton(resultat)


async def test_forfait_publie_lu_dans_le_flux(banc_cli: BancCli) -> None:
    """Session 30 : le filtre de l'image garde le taux et l'heure publiés par la CLI."""
    resultat, _, _ = await executer(banc_cli, "claude_code", "succes")
    (releve,) = resultat.releves
    assert (releve.fenetre, releve.nb, releve.taux) == (Fenetre.HEURE, 5, Decimal(80))
    assert releve.reinitialisation is not None
    resultat, _, _ = await executer(banc_cli, "claude_code", "quota")
    assert resultat.quota_epuise is not None and resultat.quota_epuise.forfait
    (epuise,) = resultat.releves
    assert epuise.taux == 100 and resultat.quota_epuise.reprise == epuise.reinitialisation


@pytest.mark.parametrize("agent", ["vibe", "claude_code"])
async def test_essai_d_un_acces(banc_cli: BancCli, agent: str) -> None:
    """DP-2 : un appel minimal, sans dépôt ; une clé refusée est distinguée d'une panne."""
    a = adaptateur(banc_cli, agent, "aucun-depot")
    essai_id = uuid.uuid4()
    essai = await a.essayer(essai_id, None)
    assert essai.issue is IssueEssai.VALIDE, essai
    assert essai.quantite == (Decimal(8542) if agent == "vibe" else Decimal("0.0245"))
    assert banc_cli.runner()._conteneur(essai_id) is None
    a._jeton = JetonAbonnement(agent, SecretStr("jeton-refuse-par-le-serveur"))
    refus = await a.essayer(uuid.uuid4(), None)
    assert refus.issue is IssueEssai.INVALIDE, refus
    assert "jeton-refuse" not in repr(refus)


@pytest.mark.parametrize(("agent", "image"), [("vibe", IMAGE_VIBE), ("claude_code", IMAGE_CLAUDE)])
async def test_modeles_annonces_par_la_vraie_cli_sans_message(
    banc_cli: BancCli, agent: str, image: str
) -> None:
    """Session 32 : la CLI officielle des images, non simulée, donne sa liste de modèles sans
    qu'aucun message ne parte au modèle ; le vrai jeton n'est posé que par le proxy."""
    a = adaptateur(banc_cli, agent, "aucun-depot")
    a.parametres = replace(a.parametres, image=image)
    avant = len(banc_cli.requetes())
    annonce_id = uuid.uuid4()
    modeles = await a.modeles_annonces(annonce_id)
    assert banc_cli.runner()._conteneur(annonce_id) is None
    if agent == "vibe":
        assert [(m.modele, m.nom, m.alias) for m in modeles] == [
            ("vibe-nouveau", "Vibe Nouveau", ("vn",))
        ]
    else:
        # Noms complets, jamais les raccourcis qui changent de modèle sans prévenir.
        assert modeles and all(m.modele.startswith("claude-") for m in modeles)
        assert {alias for m in modeles for alias in m.alias} >= {"haiku"}
    chemins = [r["chemin"] for r in banc_cli.requetes()[avant:]]
    assert not [c for c in chemins if c.split("?")[0].endswith(("/messages", "/completions"))]


async def _environnement_sans_le_jeton(banc: BancCli, passe_id: uuid.UUID) -> bool:
    """Pendant la passe : l'environnement du conteneur n'a que des valeurs factices."""
    conteneur = banc.runner()._conteneur(passe_id)
    if conteneur is None:
        return False
    environnement = conteneur.attrs["Config"]["Env"]
    for valeur in JETONS.values():
        assert not any(valeur in variable for variable in environnement)
    variables = dict(v.split("=", 1) for v in environnement)
    factices = [variables.get(n) for n in ("MISTRAL_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN")]
    assert any(f and f.startswith("cadence-factice-") for f in factices)
    assert "ANTHROPIC_API_KEY" not in variables
    return True


@pytest.mark.parametrize("agent", ["vibe", "claude_code"])
async def test_delai_et_conteneur_sans_le_vrai_jeton(banc_cli: BancCli, agent: str) -> None:
    """Limite de temps de la CLI : `--time-limit` pour Vibe, `timeout` du point d'entrée pour
    Claude Code (la passe la plus courte : une minute)."""
    resultat, etat, _ = await executer(
        banc_cli, agent, "delai", timedelta(seconds=90), _environnement_sans_le_jeton
    )
    assert etat is EtatPasse.ECHEC
    assert resultat.quota_epuise is None
    assert resultat.motif_echec is not None
    if agent == "vibe":
        assert "arrêt sur une limite (deadline)" in resultat.motif_echec
    else:
        assert "sortie JSON de Claude Code absente" in resultat.motif_echec
        assert "code CLI 124" in resultat.journaux[0]
    jamais_le_vrai_jeton(resultat)


@pytest.mark.parametrize("image", [IMAGE_CLAUDE, IMAGE_VIBE])
def test_image_d_agent_lance_un_projet_python(
    client_docker: docker.DockerClient,  # noqa: F811
    images_simulees: None,
    image: str,
) -> None:
    """D-P4-6, R4 de #39 : Python 3.12, uv et un environnement virtuel, avec les limites d'une passe
    (racine en lecture seule, utilisateur sans privilège, tmpfs)."""
    options = "rw,exec,nosuid,nodev,uid=1000,gid=1000"
    sortie = client_docker.containers.run(
        image,
        [
            "sh",
            "-ec",
            "python --version; uv --version; uv venv -q --python python3.12 /espace/.venv; "
            "/espace/.venv/bin/python -c 'import ssl, sqlite3; print(ssl.OPENSSL_VERSION)'",
        ],
        remove=True,
        read_only=True,
        network_disabled=True,
        user="1000:1000",
        cap_drop=["ALL"],
        tmpfs={"/espace": options, "/home/agent": options, "/tmp": options},  # noqa: S108
    ).decode()
    assert "Python 3.12" in sortie and "uv 0.13.13" in sortie and "OpenSSL" in sortie
