"""Adaptateur `moteur_neutre` sans Docker : règles pures et cycle de vie sur un faux runner.

Le fonctionnement réel (OpenHands dans le bac à sable, proxy, faux fournisseur) est vérifié
par `tests/integration/moteur_neutre`.
"""

import base64
import json
import uuid
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any, cast

import pytest
from pydantic import SecretStr

from cadence.adaptateurs.compte_rendu import ChampFautif, Relancer, en_bloc, valider
from cadence.adaptateurs.interface import EtatPasse, OrdreDePasse, PoigneePasse
from cadence.adaptateurs.moteur_neutre import (
    DEBUT_AGENT,
    FIN_AGENT,
    MARGE_ARRET,
    TAILLE_PROMPT_MAX,
    AccesDepot,
    AdaptateurMoteurNeutre,
    ParametresMoteurNeutre,
    acces_github,
    conclure,
    construire_execution,
    domaine_passerelle,
    entete_git_basic,
    lire_sortie,
    prompt_de_relance,
)
from cadence.bac_a_sable.proxy.regles import RequeteRefusee
from cadence.bac_a_sable.runner import (
    CapaciteAtteinte,
    EtatExecution,
    OrdreExecution,
    OrdreInvalide,
    ResultatExecution,
    Runner,
    SecretInjecte,
)
from cadence.config import charger_configuration
from cadence.domaine.etats.modele import EtatCompteRendu, TypePasse
from cadence.passerelle.regles import cle_de_passe
from cadence.pilotage import worker

SEL = "sel-factice-des-essais"
PARAMETRES = ParametresMoteurNeutre(
    image="cadence-passe-openhands:essai",
    url_passerelle="https://passerelle.exemple.test",
    sel_cles=SecretStr(SEL),
)
ACCES = AccesDepot(
    url="https://depot.exemple.test/exemple/projet.git",
    secrets=(SecretInjecte("depot.exemple.test", "Authorization", entete_git_basic("jeton")),),
)
COMPTE_RENDU = {
    "type_passe": "developpement",
    "etat": "terminée",
    "criteres": [{"code": "C1", "atteint": True, "preuve": "test_c1"}],
    "commits": ["abc1234"],
}
BLOC = en_bloc(valider(COMPTE_RENDU))


def ordre(**options: Any) -> OrdreDePasse:
    valeurs: dict[str, Any] = {
        "passe_id": uuid.uuid4(),
        "session_numero": "01",
        "type_passe": TypePasse.DEVELOPPEMENT,
        "agent": "moteur_neutre",
        "depot": "exemple/projet",
        "branche": "session/01-socle",
        "prompt": "Réalise la session 01.",
        "domaines_reseau": ("pypi.org",),
        "duree_max": timedelta(hours=1),
        "modele": "modele-a",
        "modele_passerelle": "studio/modele-a",
    }
    return OrdreDePasse(**(valeurs | options))


def evenement(**donnees: Any) -> str:
    return json.dumps(donnees)


def fin(message: str) -> str:
    return evenement(
        kind="ActionEvent",
        source="agent",
        tool_name="finish",
        action={"kind": "FinishAction", "message": message},
    )


def message_agent(texte: str) -> str:
    return evenement(
        kind="MessageEvent",
        source="agent",
        llm_message={"role": "assistant", "content": [{"type": "text", "text": texte}]},
    )


def journaux(*lignes: str, code: int = 0) -> str:
    return "\n".join(["bannière", DEBUT_AGENT, *lignes, f"{FIN_AGENT} {code}"])


def execution(texte: str, code: int | None = 0, refus: tuple[RequeteRefusee, ...] = ()) -> Any:
    return ResultatExecution(
        passe_id=uuid.uuid4(),
        code_sortie=code,
        delai_depasse=False,
        memoire_depassee=False,
        journaux=texte,
        requetes_refusees=refus,
    )


# --- Règles pures -------------------------------------------------------------------------


def test_ordre_d_execution_cle_posee_par_le_proxy_jamais_dans_le_conteneur() -> None:
    o = ordre()
    ex = construire_execution(o, PARAMETRES, ACCES, o.prompt)
    cle = cle_de_passe(SEL, o.passe_id)
    passerelle, depot = ex.secrets
    assert (passerelle.domaine, passerelle.entete) == ("passerelle.exemple.test", "Authorization")
    assert passerelle.valeur.get_secret_value() == f"Bearer {cle}"
    assert passerelle.variable == "LLM_API_KEY"  # valeur factice posée par le runner
    assert depot is ACCES.secrets[0]
    assert cle not in json.dumps(dict(ex.variables))
    assert SEL not in json.dumps(dict(ex.variables))
    assert ex.domaines == ("pypi.org", "passerelle.exemple.test", "depot.exemple.test")
    assert ex.commande == ("cadence-passe-openhands",)
    assert ex.image == PARAMETRES.image
    assert ex.variables["LLM_MODEL"] == "litellm_proxy/studio/modele-a"
    assert ex.variables["LLM_BASE_URL"] == "https://passerelle.exemple.test"
    assert ex.variables["CADENCE_PROMPT"] == o.prompt
    assert ex.variables["CADENCE_DUREE_MAX_S"] == "3600"
    assert ex.variables["CADENCE_TENTATIVE"] == "0"
    assert "CADENCE_COMMIT_DEPART" not in ex.variables
    assert ex.limites.duree == timedelta(hours=1) + MARGE_ARRET


def test_commit_de_depart_transmis() -> None:
    o = ordre(commit_depart="abc1234")
    ex = construire_execution(o, PARAMETRES, ACCES, o.prompt, tentative=1)
    assert ex.variables["CADENCE_COMMIT_DEPART"] == "abc1234"
    assert ex.variables["CADENCE_TENTATIVE"] == "1"


def test_sans_cle_de_passerelle_ordre_refuse() -> None:
    with pytest.raises(OrdreInvalide, match="aucune clé de passerelle"):
        construire_execution(ordre(modele_passerelle=None), PARAMETRES, ACCES, "x")


def test_ordre_trop_long_refuse() -> None:
    with pytest.raises(OrdreInvalide, match="trop long"):
        construire_execution(ordre(), PARAMETRES, ACCES, "é" * TAILLE_PROMPT_MAX)


@pytest.mark.parametrize(
    "url",
    [
        "http://passerelle.exemple.test",
        "https://passerelle.exemple.test:4000",
        "https://utilisateur:mdp@passerelle.exemple.test",
        "passerelle.exemple.test",
    ],
)
def test_adresse_de_passerelle_refusee(url: str) -> None:
    with pytest.raises(ValueError, match="passerelle"):
        domaine_passerelle(url)
    with pytest.raises(ValueError):
        ParametresMoteurNeutre(image="i", url_passerelle=url, sel_cles=SecretStr(SEL))


def test_adresse_de_passerelle_acceptee() -> None:
    assert domaine_passerelle("https://passerelle.exemple.test:443/v1") == "passerelle.exemple.test"


def test_entete_git_basic_jeton_d_installation() -> None:
    valeur = entete_git_basic("jeton-factice").get_secret_value()
    assert valeur.startswith("Basic ")
    assert base64.b64decode(valeur.removeprefix("Basic ")) == b"x-access-token:jeton-factice"


async def test_acces_github_jeton_pose_sur_git_et_api() -> None:
    demandes: list[str] = []

    async def jeton(depot: str) -> tuple[str, object]:
        demandes.append(depot)
        return "jeton-factice", None

    acces = await acces_github(jeton)("exemple/projet")
    assert demandes == ["exemple/projet"]
    assert acces.url == "https://github.com/exemple/projet.git"
    assert [(s.domaine, s.entete) for s in acces.secrets] == [
        ("github.com", "Authorization"),
        ("api.github.com", "Authorization"),
    ]
    assert acces.secrets[1].valeur.get_secret_value() == "Bearer jeton-factice"


def test_lire_sortie_message_de_fin_puis_messages_de_l_agent() -> None:
    sortie = lire_sortie(
        journaux(
            message_agent("premier"),
            "{ligne json invalide",
            "[1, 2]",
            fin("fin A"),
            message_agent("second"),
            fin("fin B"),
            code=3,
        )
    )
    assert sortie.code_agent == 3
    assert sortie.sorties == ("fin B", "fin A", "second", "premier")
    assert sortie.nb_evenements == 4


def test_lire_sortie_agent_interrompu() -> None:
    sortie = lire_sortie(f"{DEBUT_AGENT}\n{message_agent('texte')}\n{FIN_AGENT} ?")
    assert sortie.code_agent is None
    assert sortie.sorties == ("texte",)


def test_conclure_compte_rendu_valide() -> None:
    refus = RequeteRefusee(
        horodatage=None,  # type: ignore[arg-type]
        passe_id=uuid.uuid4(),
        methode="CONNECT",
        hote="pypi.org",
        port=443,
        raison="domaine non autorisé pour la passe",
    )
    resultat = conclure(
        TypePasse.DEVELOPPEMENT, execution(journaux(fin(f"Fini.\n{BLOC}")), refus=(refus,)), 0
    )
    assert not isinstance(resultat, Relancer)
    assert resultat.compte_rendu is not None
    assert resultat.compte_rendu.etat is EtatCompteRendu.TERMINEE
    assert resultat.compte_rendu.criteres_atteints == ("C1",)
    assert resultat.compte_rendu.commits == ("abc1234",)
    assert resultat.journaux[0].startswith("moteur_neutre : tentative 1, code conteneur 0")
    assert "proxy : refusé CONNECT pypi.org:443" in resultat.journaux[1]


def test_conclure_compte_rendu_absent_relance_puis_echec() -> None:
    sans_bloc = execution(journaux(fin("Fini.")))
    assert isinstance(conclure(TypePasse.DEVELOPPEMENT, sans_bloc, 0), Relancer)
    echec = conclure(TypePasse.DEVELOPPEMENT, sans_bloc, 1)
    assert not isinstance(echec, Relancer)
    assert echec.compte_rendu is None
    assert echec.motif_echec is not None and "après relance" in echec.motif_echec


def test_conclure_agent_en_echec_motif_explicite() -> None:
    echec = conclure(TypePasse.DEVELOPPEMENT, execution(journaux(code=1), code=1), 1)
    assert not isinstance(echec, Relancer)
    assert echec.motif_echec is not None and echec.motif_echec.startswith("OpenHands en échec")


def test_conclure_type_de_passe_inattendu() -> None:
    resultat = conclure(TypePasse.RECETTE, execution(journaux(fin(BLOC))), 0)
    assert not isinstance(resultat, Relancer)
    assert resultat.motif_echec == "compte rendu d'une passe DEVELOPPEMENT, attendu RECETTE"
    # Après un redémarrage du worker, le type attendu est inconnu : non vérifié.
    assert not isinstance(conclure(None, execution(journaux(fin(BLOC))), 1), Relancer)


def test_conclure_planification_hors_machine_a_etats() -> None:
    plan = dict(COMPTE_RENDU, type_passe="planification")
    resultat = conclure(None, execution(journaux(fin(en_bloc(valider(plan))))), 0)
    assert not isinstance(resultat, Relancer)
    assert resultat.compte_rendu is None and resultat.motif_echec is not None


def test_prompt_de_relance_rappel_puis_ordre_initial() -> None:
    o = ordre(type_passe=TypePasse.RECETTE)
    texte = prompt_de_relance(o, (ChampFautif("", "compte rendu absent"),))
    assert texte.startswith("# Compte rendu à reprendre")
    assert "compte rendu absent" in texte
    assert '"type_passe": "recette"' in texte
    assert texte.endswith(o.prompt)


# --- Cycle de vie sur un faux runner --------------------------------------------------------


@dataclass
class FauxRunner:
    """Runner en mémoire : un conteneur par passe, sortie fixée par le test."""

    sorties: list[str] = field(default_factory=list)
    """Journaux rendus par les exécutions successives (une par lancement)."""
    lances: list[OrdreExecution] = field(default_factory=list)
    actifs: dict[uuid.UUID, str] = field(default_factory=dict)
    """Passe → journaux de son conteneur (absent : supprimé)."""
    finis: set[uuid.UUID] = field(default_factory=set)
    capacite_atteinte: int = 0
    supprimes: list[uuid.UUID] = field(default_factory=list)

    async def demarrer(self, ex: OrdreExecution) -> str:
        if ex.passe_id in self.actifs:
            return "existant"
        if self.capacite_atteinte:
            self.capacite_atteinte -= 1
            raise CapaciteAtteinte("plein")
        self.lances.append(ex)
        self.actifs[ex.passe_id] = self.sorties[len(self.lances) - 1]
        return "nouveau"

    def finir(self, passe_id: uuid.UUID) -> None:
        self.finis.add(passe_id)

    async def etat(self, passe_id: uuid.UUID) -> EtatExecution:
        if passe_id not in self.actifs:
            return EtatExecution.ABSENTE
        return EtatExecution.TERMINEE if passe_id in self.finis else EtatExecution.EN_COURS

    async def resultat(self, passe_id: uuid.UUID) -> ResultatExecution:
        return cast(ResultatExecution, execution(self.actifs[passe_id]))

    async def supprimer(self, passe_id: uuid.UUID) -> None:
        self.actifs.pop(passe_id, None)
        self.finis.discard(passe_id)
        self.supprimes.append(passe_id)


def adaptateur(runner: FauxRunner) -> AdaptateurMoteurNeutre:
    async def acces(_: str) -> AccesDepot:
        return ACCES

    return AdaptateurMoteurNeutre(cast(Runner, runner), PARAMETRES, acces)


async def test_passe_terminee_conteneur_supprime_et_resultat_garde() -> None:
    runner = FauxRunner([journaux(fin(BLOC))])
    a = adaptateur(runner)
    o = ordre()
    poignee = await a.demarrer(o)
    assert poignee == PoigneePasse("moteur_neutre", str(o.passe_id))
    assert await a.demarrer(o) == poignee
    assert len(runner.lances) == 1
    assert await a.etat(poignee) is EtatPasse.EN_COURS
    assert (await a.resultat(poignee)).motif_echec == "passe encore en cours"
    runner.finir(o.passe_id)
    assert await a.etat(poignee) is EtatPasse.TERMINEE
    assert runner.supprimes == [o.passe_id]
    resultat = await a.resultat(poignee)
    assert resultat.compte_rendu is not None
    assert await a.resultat(poignee) is resultat  # idempotent, sans conteneur


async def test_relance_unique_dans_un_nouveau_conteneur() -> None:
    runner = FauxRunner([journaux(fin("Fini.")), journaux(fin(BLOC))])
    a = adaptateur(runner)
    o = ordre()
    poignee = await a.demarrer(o)
    runner.finir(o.passe_id)
    assert await a.etat(poignee) is EtatPasse.EN_COURS  # relance lancée
    assert len(runner.lances) == 2
    relance = runner.lances[1]
    assert relance.variables["CADENCE_TENTATIVE"] == "1"
    assert relance.variables["CADENCE_PROMPT"].startswith("# Compte rendu à reprendre")
    runner.finir(o.passe_id)
    assert await a.etat(poignee) is EtatPasse.TERMINEE


async def test_relance_retardee_par_le_plafond_de_passes() -> None:
    runner = FauxRunner([journaux(fin("Fini.")), journaux(fin(BLOC))])
    a = adaptateur(runner)
    o = ordre()
    poignee = await a.demarrer(o)
    runner.finir(o.passe_id)
    runner.capacite_atteinte = 1
    with pytest.raises(CapaciteAtteinte):  # Temporal relance l'observation
        await a.etat(poignee)
    assert await a.etat(poignee) is EtatPasse.EN_COURS
    assert len(runner.lances) == 2
    runner.finir(o.passe_id)
    assert await a.etat(poignee) is EtatPasse.TERMINEE


async def test_capacite_atteinte_au_lancement_remonte_puis_reprise() -> None:
    runner = FauxRunner([journaux(fin(BLOC))], capacite_atteinte=1)
    a = adaptateur(runner)
    o = ordre()
    with pytest.raises(CapaciteAtteinte):
        await a.demarrer(o)
    await a.demarrer(o)
    assert len(runner.lances) == 1


async def test_ordre_inexecutable_echec_sans_conteneur() -> None:
    runner = FauxRunner()
    a = adaptateur(runner)
    poignee = await a.demarrer(ordre(modele_passerelle=None))
    assert runner.lances == []
    assert await a.etat(poignee) is EtatPasse.ECHEC
    assert "aucune clé de passerelle" in ((await a.resultat(poignee)).motif_echec or "")


async def test_annulation_supprime_le_conteneur() -> None:
    runner = FauxRunner([journaux()])
    a = adaptateur(runner)
    o = ordre()
    poignee = await a.demarrer(o)
    await a.annuler(poignee)
    await a.annuler(poignee)
    assert o.passe_id not in runner.actifs
    assert await a.etat(poignee) is EtatPasse.ECHEC
    assert (await a.resultat(poignee)).motif_echec == "passe annulée par l'Orchestrateur"


async def test_reprise_apres_redemarrage_du_worker() -> None:
    runner = FauxRunner([journaux(fin("Fini.")), journaux(fin(BLOC))])
    o = ordre()
    poignee = await adaptateur(runner).demarrer(o)
    reprise = adaptateur(runner)  # nouvelle mémoire, même conteneur
    assert await reprise.etat(poignee) is EtatPasse.EN_COURS
    runner.finir(o.passe_id)
    # Sans l'ordre, pas de relance possible : échec technique.
    assert await reprise.etat(poignee) is EtatPasse.ECHEC
    assert len(runner.lances) == 1
    # Conteneur perdu : échec explicite.
    perdue = PoigneePasse("moteur_neutre", str(uuid.uuid4()))
    assert await adaptateur(runner).etat(perdue) is EtatPasse.ECHEC
    resultat = await adaptateur(runner).resultat(perdue)
    assert resultat.motif_echec is not None and "introuvable" in resultat.motif_echec


# --- Configuration et worker --------------------------------------------------------------

BASE = {
    "CADENCE_DATABASE_URL": "postgresql+asyncpg://u:mdp-factice@127.0.0.1:5432/base",
    "CADENCE_TEMPORAL_ADDRESS": "127.0.0.1:7233",
}
MOTEUR = {
    "CADENCE_PASSERELLE_URL": "http://passerelle-llm:4000",
    "CADENCE_PASSERELLE_CLE_MAITRE": "maitre-factice-0000",
    "CADENCE_PASSERELLE_SEL_CLES": SEL,
    "CADENCE_GITHUB_AGENTS_APP_ID": "12",
    "CADENCE_GITHUB_AGENTS_PRIVATE_KEY": "cle-privee-factice-agents",
    "CADENCE_GITHUB_AGENTS_INSTALLATION_ID": "34",
    "CADENCE_MOTEUR_NEUTRE_IMAGE": "cadence-passe-openhands:essai",
    "CADENCE_MOTEUR_NEUTRE_URL_PASSERELLE": "https://passerelle.exemple.test",
}


def test_moteur_neutre_inactif_par_defaut() -> None:
    assert not charger_configuration(BASE).moteur_neutre_actif


@pytest.mark.parametrize("absente", sorted(MOTEUR))
def test_moteur_neutre_inactif_s_il_manque_une_variable(absente: str) -> None:
    valeurs = {k: v for k, v in MOTEUR.items() if not k.startswith("CADENCE_PASSERELLE")}
    if absente.startswith("CADENCE_PASSERELLE"):
        configuration = charger_configuration({**BASE, **valeurs})
    else:
        partielle = {k: v for k, v in MOTEUR.items() if k != absente}
        configuration = charger_configuration({**BASE, **partielle})
    assert not configuration.moteur_neutre_actif


def test_worker_construit_le_moteur_neutre(monkeypatch: pytest.MonkeyPatch, tmp_path: Any) -> None:
    monkeypatch.setenv("CADENCE_BAC_A_SABLE_DOSSIER_ETAT", str(tmp_path))
    monkeypatch.setattr(worker, "Runner", lambda configuration: ("runner", configuration))
    configuration = charger_configuration({**BASE, **MOTEUR})
    assert configuration.moteur_neutre_actif
    assert "cle-privee-factice-agents" in configuration.valeurs_secretes()
    a = worker.adaptateur_moteur_neutre(configuration)
    assert a.nom == "moteur_neutre"
    assert a.parametres.image == "cadence-passe-openhands:essai"
    assert a.parametres.sel_cles.get_secret_value() == SEL
    assert a.runner[1].dossier_etat == tmp_path  # type: ignore[index]
