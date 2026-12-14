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

import base64
import json
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any
from urllib.parse import urlsplit

from pydantic import SecretStr

from cadence.adaptateurs.compte_rendu import (
    Accepte,
    Relancer,
    TypePasseCompteRendu,
    decider,
    vers_interface,
)
from cadence.adaptateurs.interface import (
    Capacites,
    EtatPasse,
    OrdreDePasse,
    PoigneePasse,
    ResultatPasse,
)
from cadence.bac_a_sable.proxy.regles import RequeteRefusee
from cadence.bac_a_sable.runner import (
    EtatExecution,
    Limites,
    OrdreExecution,
    OrdreInvalide,
    ResultatExecution,
    Runner,
    SecretInjecte,
)
from cadence.domaine.etats.modele import TypePasse
from cadence.passerelle.regles import cle_de_passe
from cadence.prompts.gabarits import ContexteRappel, Gabarit, rendre

NOM = "moteur_neutre"

COMMANDE = ("cadence-passe-openhands",)
"""Point d'entrée de l'image de passe (`infra/images/passe-openhands`)."""

PREFIXE_MODELE = "litellm_proxy/"
"""Préfixe LiteLLM d'un modèle servi par un proxy LiteLLM (documentation d'OpenHands,
« LiteLLM Proxy »)."""

DEBUT_AGENT = "cadence:debut-agent"
FIN_AGENT = "cadence:fin-agent"

TAILLE_PROMPT_MAX = 100_000
"""Octets d'ordre de passe au plus : l'ordre passe par une variable d'environnement, et
Linux limite chacune à 128 Kio (`MAX_ARG_STRLEN`)."""

MARGE_ARRET = timedelta(minutes=10)
"""Le conteneur s'arrête de lui-même à la durée maximale de la passe plus cette marge :
c'est `PasseWorkflow` qui applique RG-06 ; ce plafond n'est qu'un filet."""

LIGNES_JOURNAL_MAX = 40
LONGUEUR_LIGNE_MAX = 300

_TYPES_COMPTE_RENDU: dict[TypePasse, TypePasseCompteRendu] = {
    TypePasse.DEVELOPPEMENT: "developpement",
    TypePasse.RECETTE: "recette",
    TypePasse.CORRECTION: "correction",
    TypePasse.MISE_A_JOUR: "mise_a_jour",
}


# --- Accès au dépôt -------------------------------------------------------------------------


@dataclass(frozen=True)
class AccesDepot:
    """Comment le conteneur joint le dépôt : adresse de clonage et en-têtes posés par le
    proxy (aucun identifiant dans l'adresse ni dans le conteneur)."""

    url: str
    secrets: tuple[SecretInjecte, ...] = ()


FournisseurAccesDepot = Callable[[str], Awaitable[AccesDepot]]
"""Donne l'accès au dépôt d'une passe (nom `owner/repo`)."""


def entete_git_basic(jeton: str) -> SecretStr:
    """En-tête `Authorization` d'un jeton d'installation GitHub pour git en HTTPS.

    GitHub accepte le jeton d'installation comme mot de passe de l'utilisateur
    `x-access-token` (documentation GitHub, « Authenticating as a GitHub App installation »).
    """
    paire = base64.b64encode(f"x-access-token:{jeton}".encode()).decode()
    return SecretStr(f"Basic {paire}")


def acces_github(
    jeton: Callable[[str], Awaitable[tuple[str, Any]]],
    domaine: str = "github.com",
    domaine_api: str = "api.github.com",
) -> FournisseurAccesDepot:
    """Accès GitHub : jeton d'installation de l'App « Agents » limité au dépôt (session 14).

    Le jeton est posé par le proxy sur `github.com` (git) et `api.github.com` (commentaire
    du compte rendu sur la PR).
    """

    async def fournir(depot: str) -> AccesDepot:
        valeur, _ = await jeton(depot)
        return AccesDepot(
            url=f"https://{domaine}/{depot}.git",
            secrets=(
                SecretInjecte(domaine, "Authorization", entete_git_basic(valeur)),
                SecretInjecte(domaine_api, "Authorization", SecretStr(f"Bearer {valeur}")),
            ),
        )

    return fournir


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


def domaine_de(url: str) -> str:
    hote = urlsplit(url).hostname
    if not hote:
        raise OrdreInvalide(f"adresse sans domaine : {url!r}")
    return hote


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
    if len(prompt.encode()) > TAILLE_PROMPT_MAX:
        raise OrdreInvalide(f"ordre de passe trop long (plus de {TAILLE_PROMPT_MAX} octets)")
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
    variables = {
        "CADENCE_PROMPT": prompt,
        "CADENCE_DEPOT_URL": acces.url,
        "CADENCE_BRANCHE": ordre.branche,
        "CADENCE_DUREE_MAX_S": str(int(ordre.duree_max.total_seconds())),
        "CADENCE_GIT_AUTEUR": parametres.auteur_git,
        "CADENCE_TENTATIVE": str(tentative),
        "LLM_MODEL": PREFIXE_MODELE + ordre.modele_passerelle,
        "LLM_BASE_URL": parametres.url_passerelle,
    }
    if ordre.commit_depart:
        variables["CADENCE_COMMIT_DEPART"] = ordre.commit_depart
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


def prompt_de_relance(ordre: OrdreDePasse, erreurs: tuple[Any, ...]) -> str:
    """Ordre de la relance : l'ordre initial suivi du rappel du format (gabarit S-18).

    La relance tourne dans un nouveau conteneur (nouvelle conversation) : l'agent retrouve
    son travail sur la branche, déjà poussé.
    """
    rappel = rendre(
        Gabarit.RAPPEL_COMPTE_RENDU,
        ContexteRappel.depuis_erreurs(_TYPES_COMPTE_RENDU[ordre.type_passe], erreurs),
    )
    return f"{rappel.texte}\n\n---\n\n# Ordre initial de la passe\n\n{ordre.prompt}"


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
    source `agent` (texte dans `llm_message.content`). Les autres lignes (journaux, bannière)
    sont ignorées.
    """
    fins: list[str] = []
    messages: list[str] = []
    code: int | None = None
    nb = 0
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
    sorties = tuple(t for t in (*reversed(fins), *reversed(messages)) if t)
    return SortieAgent(code, sorties, nb)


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
        *(_refus(r) for r in execution.requetes_refusees),
    ]
    fin = [
        ligne[:LONGUEUR_LIGNE_MAX]
        for ligne in execution.journaux.splitlines()
        if ligne.strip() and not ligne.startswith("{")
    ][-LIGNES_JOURNAL_MAX:]
    return (*lignes, *fin)


def _refus(refus: RequeteRefusee) -> str:
    return f"proxy : refusé {refus.methode} {refus.hote}:{refus.port} ({refus.raison})"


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
    return ResultatPasse(None, journaux=journaux, motif_echec=motif)


# --- Adaptateur ---------------------------------------------------------------------------


@dataclass
class _Passe:
    ordre: OrdreDePasse | None
    """`None` pour une passe retrouvée après un redémarrage du worker : pas de relance."""
    tentative: int = 0
    resultat: ResultatPasse | None = None
    relance: str | None = None
    """Ordre de la relance décidée mais pas encore lancée (plafond de passes atteint)."""


class AdaptateurMoteurNeutre:
    """Implémente `AdaptateurAgent` avec OpenHands dans le bac à sable (session 15).

    L'état de la passe est d'abord celui du conteneur (étiquettes Docker, donc survit à un
    redémarrage du worker) ; la mémoire de l'adaptateur ne garde que l'ordre, le numéro de
    tentative et le résultat final (après suppression du conteneur).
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
        self.runner = runner
        self.parametres = parametres
        self.acces_depot = acces_depot
        self._passes: dict[uuid.UUID, _Passe] = {}

    @staticmethod
    def _poignee(passe_id: uuid.UUID) -> PoigneePasse:
        return PoigneePasse(NOM, str(passe_id))

    @staticmethod
    def _id(poignee: PoigneePasse) -> uuid.UUID:
        return uuid.UUID(poignee.reference)

    async def _lancer(self, passe: _Passe, prompt: str) -> None:
        assert passe.ordre is not None  # noqa: S101 (jamais relancée sans son ordre)
        acces = await self.acces_depot(passe.ordre.depot)
        execution = construire_execution(
            passe.ordre, self.parametres, acces, prompt, passe.tentative
        )
        await self.runner.demarrer(execution)

    async def demarrer(self, ordre: OrdreDePasse) -> PoigneePasse:
        """Lance le conteneur de la passe ; idempotent par `passe_id` (mémoire et conteneur).

        `CapaciteAtteinte` et les erreurs Docker remontent : l'activité est relancée par
        Temporal. Un ordre inexécutable donne une passe en échec technique, sans conteneur.
        """
        passe = self._passes.get(ordre.passe_id)
        if passe is None:
            passe = self._passes[ordre.passe_id] = _Passe(ordre)
            try:
                await self._lancer(passe, ordre.prompt)
            except OrdreInvalide as erreur:
                passe.resultat = ResultatPasse(None, motif_echec=str(erreur))
            except BaseException:
                del self._passes[ordre.passe_id]
                raise
        return self._poignee(ordre.passe_id)

    async def etat(self, poignee: PoigneePasse) -> EtatPasse:
        resultat = await self._observer(self._id(poignee))
        if resultat is None:
            return EtatPasse.EN_COURS
        return EtatPasse.ECHEC if resultat.compte_rendu is None else EtatPasse.TERMINEE

    async def resultat(self, poignee: PoigneePasse) -> ResultatPasse:
        resultat = await self._observer(self._id(poignee))
        if resultat is None:
            return ResultatPasse(None, motif_echec="passe encore en cours")
        return resultat

    async def annuler(self, poignee: PoigneePasse) -> None:
        """Arrête et supprime le conteneur, son réseau et sa configuration de proxy."""
        passe_id = self._id(poignee)
        await self.runner.supprimer(passe_id)
        passe = self._passes.setdefault(passe_id, _Passe(None))
        passe.relance = None
        if passe.resultat is None:
            passe.resultat = ResultatPasse(None, motif_echec="passe annulée par l'Orchestrateur")

    async def _observer(self, passe_id: uuid.UUID) -> ResultatPasse | None:
        """Résultat final de la passe, ou `None` si elle est en cours (relance comprise)."""
        passe = self._passes.get(passe_id)
        if passe is not None and passe.resultat is not None:
            return passe.resultat
        if passe is not None and passe.relance is not None:
            # Relance décidée, pas encore lancée : `CapaciteAtteinte` remonte et Temporal
            # relance l'observation ; `runner.demarrer` est idempotent.
            await self._lancer(passe, passe.relance)
            passe.relance = None
            return None
        etat = await self.runner.etat(passe_id)
        if etat is EtatExecution.EN_COURS:
            return None
        if passe is None:  # Worker redémarré : on ne sait plus relancer la passe.
            passe = self._passes[passe_id] = _Passe(None, tentative=1)
        if etat is EtatExecution.ABSENTE:
            passe.resultat = ResultatPasse(
                None, motif_echec="conteneur de la passe introuvable (supprimé ou perdu)"
            )
            return passe.resultat
        execution = await self.runner.resultat(passe_id)
        type_attendu = passe.ordre.type_passe if passe.ordre is not None else None
        issue = conclure(type_attendu, execution, passe.tentative)
        await self.runner.supprimer(passe_id)
        if isinstance(issue, Relancer) and passe.ordre is not None:
            passe.tentative += 1
            try:
                passe.relance = prompt_de_relance(passe.ordre, issue.erreurs)
                await self._lancer(passe, passe.relance)
            except OrdreInvalide as erreur:
                passe.relance = None
                passe.resultat = ResultatPasse(None, motif_echec=str(erreur))
                return passe.resultat
            passe.relance = None
            return None
        if isinstance(issue, Relancer):
            issue = ResultatPasse(None, motif_echec="compte rendu absent ou invalide")
        passe.resultat = issue
        return issue
