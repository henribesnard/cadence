"""Adaptateur `moteur_neutre` : OpenHands sans interface dans un conteneur de passe (§ 3.5).

Le moteur d'agent par défaut de Cadence. Une passe est un conteneur éphémère du bac à sable
(runner de la session 15) qui exécute l'image `infra/images/passe-openhands` :

    openhands --headless --json --override-with-envs -f <ordre de la passe>

(options vérifiées dans la documentation officielle et le code d'OpenHands CLI 1.16.0,
`docs/adr/0016-moteur-neutre-openhands.md`).

- **Modèle** : OpenHands appelle la passerelle LLM (session 17) avec le modèle
  `litellm_proxy/<accès>/<modèle>` ; la clé virtuelle de la passe, recalculée ici depuis le
  sel (`cle_de_passe`), n'entre jamais dans le conteneur : il reçoit une valeur factice dans
  `LLM_API_KEY` et le proxy de sortie pose le vrai en-tête `Authorization` vers le seul
  domaine de la passerelle.
- **Dépôt** : le conteneur clone le dépôt et pousse sur la branche de la session ; le jeton
  du dépôt est aussi posé par le proxy (`AccesDepot`).
- **Résultat** : la sortie JSON d'OpenHands (un événement par ligne) est relue à la fin ; le
  compte rendu structuré est cherché dans le message de fin de l'agent (outil `finish`),
  puis dans ses derniers messages (`compte_rendu.decider`, session 18). Absent ou invalide :
  une seule relance, dans un nouveau conteneur, avec le rappel du format ; puis l'échec
  technique.
- **Coût** : mesuré par la passerelle (clé virtuelle de la passe) et relu par
  `PasseWorkflow` (session 17) ; l'adaptateur n'en estime aucun.
- **Annulation** : `annuler` supprime conteneur, réseau et configuration du proxy (la clé
  n'est plus injectée) ; la clé virtuelle est révoquée par `PasseWorkflow`.

Ce module ne contient aucune attente ni relance : le suivi est fait par l'activité
`suivre_passe` et ses minuteries Temporal, la reprise par les relances de Temporal
(`CapaciteAtteinte` du runner comprise).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit

from pydantic import SecretStr

from cadence.adaptateurs.compte_rendu import Accepte, Relancer, decider, vers_interface
from cadence.adaptateurs.conteneur import (
    LIGNES_JOURNAL_MAX,
    LONGUEUR_LIGNE_MAX,
    MARGE_ARRET,
    TAILLE_PROMPT_MAX,
    AccesDepot,
    AdaptateurConteneur,
    FournisseurAccesDepot,
    acces_github,
    domaine_de,
    entete_git_basic,
    fin_des_journaux,
    prompt_de_relance,
    refus,
    variables_depot,
    verifier_prompt,
)
from cadence.adaptateurs.interface import Capacites, OrdreDePasse, ResultatPasse
from cadence.bac_a_sable.runner import (
    Limites,
    OrdreExecution,
    OrdreInvalide,
    ResultatExecution,
    Runner,
    SecretInjecte,
)
from cadence.domaine.etats.modele import TypePasse
from cadence.domaine.masquage import couper
from cadence.passerelle.regles import cle_de_passe

__all__ = [
    "LIGNES_JOURNAL_MAX",
    "LONGUEUR_LIGNE_MAX",
    "MARGE_ARRET",
    "TAILLE_PROMPT_MAX",
    "AccesDepot",
    "AdaptateurMoteurNeutre",
    "FournisseurAccesDepot",
    "ParametresMoteurNeutre",
    "acces_github",
    "conclure",
    "construire_execution",
    "domaine_de",
    "domaine_passerelle",
    "entete_git_basic",
    "lire_sortie",
    "prompt_de_relance",
]

NOM = "moteur_neutre"

COMMANDE = ("cadence-passe-openhands",)
"""Point d'entrée de l'image de passe (`infra/images/passe-openhands`)."""

PREFIXE_MODELE = "litellm_proxy/"
"""Préfixe LiteLLM d'un modèle servi par un proxy LiteLLM (documentation d'OpenHands,
« LiteLLM Proxy »)."""

DEBUT_AGENT = "cadence:debut-agent"
FIN_AGENT = "cadence:fin-agent"

# --- Paramètres et construction de l'ordre d'exécution (code pur) ---------------------------


@dataclass(frozen=True)
class ParametresMoteurNeutre:
    """Réglages de l'adaptateur (variables `CADENCE_MOTEUR_NEUTRE_*` du worker)."""

    image: str
    url_passerelle: str
    """Adresse HTTPS de la passerelle LLM vue depuis les conteneurs de passe (port 443)."""
    sel_cles: SecretStr
    """Sel des clés virtuelles de passe (`CADENCE_PASSERELLE_SEL_CLES`, session 17)."""
    auteur_git: str = "Agent Cadence <agent@cadence.invalid>"
    limites: Limites = field(default_factory=Limites)
    """Quotas du conteneur ; sa durée est remplacée par celle de la passe (plus la marge)."""

    def __post_init__(self) -> None:
        domaine_passerelle(self.url_passerelle)


def domaine_passerelle(url: str) -> str:
    """Domaine de la passerelle ; refuse une adresse que le proxy ne laisserait pas passer
    avec la clé : HTTPS seulement (aucun secret en clair, ADR 0009), port 443, pas d'IP."""
    morceaux = urlsplit(url)
    if morceaux.scheme != "https" or not morceaux.hostname:
        raise ValueError(f"adresse de la passerelle non HTTPS : {url!r}")
    if morceaux.port not in (None, 443) or morceaux.username or morceaux.password:
        raise ValueError("adresse de la passerelle : port 443 et aucun identifiant")
    return morceaux.hostname


def construire_execution(
    ordre: OrdreDePasse,
    parametres: ParametresMoteurNeutre,
    acces: AccesDepot,
    prompt: str,
    tentative: int = 0,
) -> OrdreExecution:
    """Ordre d'exécution du runner pour une passe OpenHands (aucune entrée-sortie).

    Lève `OrdreInvalide` (passe en échec technique, sans conteneur) si l'ordre ne peut pas
    être exécuté : pas de clé de passerelle pour le modèle, ordre trop long.
    """
    if not ordre.modele_passerelle:
        raise OrdreInvalide(
            "aucune clé de passerelle pour cette passe : le modèle "
            f"{ordre.modele or '(aucun)'} ne relève d'aucun accès cle_api du projet"
        )
    verifier_prompt(prompt)
    hote_passerelle = domaine_passerelle(parametres.url_passerelle)
    cle = cle_de_passe(parametres.sel_cles.get_secret_value(), ordre.passe_id)
    secrets = (
        SecretInjecte(
            hote_passerelle, "Authorization", SecretStr(f"Bearer {cle}"), variable="LLM_API_KEY"
        ),
        *acces.secrets,
    )
    domaines = tuple(
        dict.fromkeys(
            (
                *ordre.domaines_reseau,
                hote_passerelle,
                domaine_de(acces.url),
                *(s.domaine for s in acces.secrets),
            )
        )
    )
    duree = ordre.duree_max + MARGE_ARRET
    variables = variables_depot(ordre, acces, parametres.auteur_git, prompt, tentative)
    variables["LLM_MODEL"] = PREFIXE_MODELE + ordre.modele_passerelle
    variables["LLM_BASE_URL"] = parametres.url_passerelle
    limites = parametres.limites
    return OrdreExecution(
        passe_id=ordre.passe_id,
        image=parametres.image,
        commande=COMMANDE,
        domaines=domaines,
        secrets=secrets,
        variables=variables,
        limites=Limites(
            cpus=limites.cpus,
            memoire_mo=limites.memoire_mo,
            disque_mo=limites.disque_mo,
            processus_max=limites.processus_max,
            duree=duree,
        ),
    )


# --- Lecture de la sortie d'OpenHands (code pur) --------------------------------------------


@dataclass(frozen=True)
class SortieAgent:
    """Ce que l'adaptateur retient de la sortie d'une exécution."""

    code_agent: int | None
    """Code de sortie d'OpenHands (ligne `cadence:fin-agent`), `None` s'il n'a pas fini."""
    sorties: tuple[str, ...]
    """Textes où chercher le compte rendu, du plus fiable au moins fiable : messages de
    fin (outil `finish`), puis messages de l'agent, du plus récent au plus ancien."""
    nb_evenements: int = 0
    erreur: str | None = None
    """Dernière erreur annoncée par OpenHands. Il peut alors finir sans message, code 0."""


def _texte(contenu: Any) -> str:
    if isinstance(contenu, str):
        return contenu
    if isinstance(contenu, list):
        return "".join(
            str(p.get("text", ""))
            for p in contenu
            if isinstance(p, dict) and p.get("type") == "text"
        )
    return ""


def lire_sortie(journaux: str) -> SortieAgent:
    """Relit la sortie JSON d'OpenHands (`--json` : un événement par ligne).

    Formats constatés avec OpenHands CLI 1.16.0 (SDK 1.21.0) : `ActionEvent` dont
    `action.kind` vaut `FinishAction` (message dans `action.message`), `MessageEvent` de
    source `agent` (texte dans `llm_message.content`). D'après le code de
    cette version, `ConversationErrorEvent` (`code`, `detail`) dit l'erreur qui a arrêté
    l'agent. Les autres lignes (journaux, bannière) sont ignorées.
    """
    fins: list[str] = []
    messages: list[str] = []
    code: int | None = None
    nb = 0
    erreur: str | None = None
    for ligne in journaux.splitlines():
        ligne = ligne.strip()
        if ligne.startswith(FIN_AGENT):
            try:
                code = int(ligne.removeprefix(FIN_AGENT).strip())
            except ValueError:
                code = None
            continue
        if not ligne.startswith("{"):
            continue
        try:
            evenement = json.loads(ligne)
        except json.JSONDecodeError:
            continue
        if not isinstance(evenement, dict):
            continue
        nb += 1
        action = evenement.get("action")
        if (
            evenement.get("kind") == "ActionEvent"
            and isinstance(action, dict)
            and action.get("kind") == "FinishAction"
        ):
            fins.append(str(action.get("message", "")))
        elif evenement.get("kind") == "MessageEvent" and evenement.get("source") == "agent":
            message = evenement.get("llm_message") or {}
            messages.append(_texte(message.get("content")))
        elif evenement.get("kind") == "ConversationErrorEvent":
            brut = f"{evenement.get('code', '')} : {evenement.get('detail', '')}"
            erreur = couper(" ".join(brut.split()), LONGUEUR_LIGNE_MAX)
    sorties = tuple(t for t in (*reversed(fins), *reversed(messages)) if t)
    return SortieAgent(code, sorties, nb, erreur)


def resume_journaux(
    execution: ResultatExecution, sortie: SortieAgent, tentative: int
) -> tuple[str, ...]:
    """Journaux rendus dans `ResultatPasse` : courts (ils vont dans l'historique Temporal).

    Le conteneur ne voit jamais de vraie valeur de secret (valeurs factices, en-têtes posés
    par le proxy) : ses journaux n'en contiennent pas.
    """
    lignes = [
        f"moteur_neutre : tentative {tentative + 1}, code conteneur {execution.code_sortie}, "
        f"code agent {sortie.code_agent}, {sortie.nb_evenements} événements"
        + (", délai dépassé" if execution.delai_depasse else "")
        + (", mémoire dépassée" if execution.memoire_depassee else ""),
        *([f"OpenHands : {sortie.erreur}"] if sortie.erreur else []),
        *(refus(r) for r in execution.requetes_refusees),
    ]
    fin = fin_des_journaux(execution, lambda ligne: ligne.startswith("{"))
    return (*lignes, *fin)


def conclure(
    ordre_type: TypePasse | None,
    execution: ResultatExecution,
    tentative: int,
) -> ResultatPasse | Relancer:
    """Issue d'une exécution terminée : résultat de la passe, ou relance (une seule)."""
    sortie = lire_sortie(execution.journaux)
    journaux = resume_journaux(execution, sortie, tentative)
    decision = decider(sortie.sorties, relances_faites=tentative)
    if isinstance(decision, Accepte):
        try:
            compte_rendu = vers_interface(decision.compte_rendu)
        except ValueError as erreur:
            return ResultatPasse(None, journaux=journaux, motif_echec=str(erreur))
        if ordre_type is not None and compte_rendu.type_passe is not ordre_type:
            motif = (
                f"compte rendu d'une passe {compte_rendu.type_passe.value}, "
                f"attendu {ordre_type.value}"
            )
            return ResultatPasse(None, journaux=journaux, motif_echec=motif)
        return ResultatPasse(compte_rendu, journaux=journaux)
    if isinstance(decision, Relancer):
        return decision
    motif = decision.motif
    if sortie.code_agent not in (0, None) or execution.code_sortie not in (0, None):
        motif = (
            f"OpenHands en échec (code {sortie.code_agent}, conteneur "
            f"{execution.code_sortie}) ; {motif}"
        )
    if sortie.erreur:
        motif = f"{motif} ; erreur de l'agent : {sortie.erreur}"
    return ResultatPasse(None, journaux=journaux, motif_echec=motif)


# --- Adaptateur ---------------------------------------------------------------------------


class AdaptateurMoteurNeutre(AdaptateurConteneur):
    """Implémente `AdaptateurAgent` avec OpenHands dans le bac à sable (session 15).

    Cycle de vie (lancement idempotent, observation, relance unique, annulation) : socle
    commun `AdaptateurConteneur`.
    """

    nom = NOM
    capacites = Capacites(
        roles=frozenset(TypePasse),
        langages=frozenset({"python", "javascript", "typescript"}),
        execution_locale=True,
        mesure_cout=True,
    )

    def __init__(
        self,
        runner: Runner,
        parametres: ParametresMoteurNeutre,
        acces_depot: FournisseurAccesDepot,
    ) -> None:
        super().__init__(runner, acces_depot)
        self.parametres = parametres

    def construire(
        self, ordre: OrdreDePasse, acces: AccesDepot, prompt: str, tentative: int
    ) -> OrdreExecution:
        return construire_execution(ordre, self.parametres, acces, prompt, tentative)

    def conclure(
        self, type_attendu: TypePasse | None, execution: ResultatExecution, tentative: int
    ) -> ResultatPasse | Relancer:
        return conclure(type_attendu, execution, tentative)
