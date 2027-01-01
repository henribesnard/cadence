"""Socle des adaptateurs qui lancent un agent dans un conteneur de passe (§ 3.5, 3.7).

Extrait de l'adaptateur `moteur_neutre` (session 19) pour être partagé avec les adaptateurs
de CLI d'abonnement (session 20, `cli_abonnement`) : même runner (session 15), même accès
au dépôt (jeton posé par le proxy), même compte rendu (session 18), même relance unique
avec le rappel du format, même idempotence imposée par Temporal.

Un adaptateur concret ne fournit que deux fonctions pures :

- `construire` : l'ordre d'exécution du runner (image, commande, domaines, secrets) ;
- `conclure` : l'issue d'une exécution terminée (résultat de la passe ou relance).

Ce module ne contient aucune attente ni relance : le suivi est fait par l'activité
`suivre_passe` et ses minuteries Temporal, la reprise par les relances de Temporal
(`CapaciteAtteinte` du runner comprise).
"""

from __future__ import annotations

import base64
import uuid
from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import timedelta
from typing import Any
from urllib.parse import urlsplit

from pydantic import SecretStr

from cadence.adaptateurs.compte_rendu import Relancer, TypePasseCompteRendu
from cadence.adaptateurs.interface import (
    AccesDepotRefuse,
    Capacites,
    EtatPasse,
    OrdreDePasse,
    PoigneePasse,
    ResultatPasse,
)
from cadence.bac_a_sable.proxy.regles import RequeteRefusee
from cadence.bac_a_sable.runner import (
    EtatExecution,
    OrdreExecution,
    OrdreInvalide,
    ResultatExecution,
    Runner,
    SecretInjecte,
)
from cadence.domaine.etats.modele import TypePasse
from cadence.domaine.masquage import couper
from cadence.prompts.gabarits import ContexteRappel, Gabarit, rendre

TAILLE_PROMPT_MAX = 100_000
"""Octets d'ordre de passe au plus : l'ordre passe par une variable d'environnement, et
Linux limite chacune à 128 Kio (`MAX_ARG_STRLEN`)."""

MARGE_ARRET = timedelta(minutes=10)
"""Le conteneur s'arrête de lui-même à la durée maximale de la passe plus cette marge :
c'est `PasseWorkflow` qui applique RG-06 ; ce plafond n'est qu'un filet."""

LIGNES_JOURNAL_MAX = 40
LONGUEUR_LIGNE_MAX = 300

TYPES_COMPTE_RENDU: dict[TypePasse, TypePasseCompteRendu] = {
    TypePasse.PLANIFICATION: "planification",
    TypePasse.DEVELOPPEMENT: "developpement",
    TypePasse.RECETTE: "recette",
    TypePasse.CORRECTION: "correction",
    TypePasse.MISE_A_JOUR: "mise_a_jour",
    TypePasse.RECETTE_FINALE: "recette_finale",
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


def domaine_de(url: str) -> str:
    hote = urlsplit(url).hostname
    if not hote:
        raise OrdreInvalide(f"adresse sans domaine : {url!r}")
    return hote


def verifier_prompt(prompt: str) -> None:
    """Refuse un ordre trop long pour une variable d'environnement (`OrdreInvalide`)."""
    if len(prompt.encode()) > TAILLE_PROMPT_MAX:
        raise OrdreInvalide(f"ordre de passe trop long (plus de {TAILLE_PROMPT_MAX} octets)")


def variables_depot(
    ordre: OrdreDePasse, acces: AccesDepot, auteur_git: str, prompt: str, tentative: int
) -> dict[str, str]:
    """Variables communes des points d'entrée de passe : ordre, dépôt, branche, auteur."""
    variables = {
        "CADENCE_PROMPT": prompt,
        "CADENCE_DEPOT_URL": acces.url,
        "CADENCE_BRANCHE": ordre.branche,
        "CADENCE_DUREE_MAX_S": str(int(ordre.duree_max.total_seconds())),
        "CADENCE_GIT_AUTEUR": auteur_git,
        "CADENCE_TENTATIVE": str(tentative),
    }
    if ordre.commit_depart:
        variables["CADENCE_COMMIT_DEPART"] = ordre.commit_depart
    return variables


def prompt_de_relance(ordre: OrdreDePasse, erreurs: tuple[Any, ...]) -> str:
    """Ordre de la relance : l'ordre initial suivi du rappel du format (gabarit S-18).

    La relance tourne dans un nouveau conteneur (nouvelle conversation) : l'agent retrouve
    son travail sur la branche, déjà poussé.
    """
    rappel = rendre(
        Gabarit.RAPPEL_COMPTE_RENDU,
        ContexteRappel.depuis_erreurs(TYPES_COMPTE_RENDU[ordre.type_passe], erreurs),
    )
    return f"{rappel.texte}\n\n---\n\n# Ordre initial de la passe\n\n{ordre.prompt}"


def refus(requete: RequeteRefusee) -> str:
    """Ligne de journal d'une requête refusée par le proxy."""
    return f"proxy : refusé {requete.methode} {requete.hote}:{requete.port} ({requete.raison})"


def fin_des_journaux(execution: ResultatExecution, ignorer: Callable[[str], bool]) -> list[str]:
    """Dernières lignes utiles de la sortie du conteneur, tronquées (historique Temporal)."""
    return [
        couper(ligne, LONGUEUR_LIGNE_MAX)
        for ligne in execution.journaux.splitlines()
        if ligne.strip() and not ignorer(ligne)
    ][-LIGNES_JOURNAL_MAX:]


# --- Adaptateur ---------------------------------------------------------------------------


@dataclass
class PasseSuivie:
    ordre: OrdreDePasse | None
    """`None` pour une passe retrouvée après un redémarrage du worker : pas de relance."""
    tentative: int = 0
    resultat: ResultatPasse | None = None
    relance: str | None = None
    """Ordre de la relance décidée mais pas encore lancée (plafond de passes atteint)."""


class AdaptateurConteneur(ABC):
    """Implémente `AdaptateurAgent` avec un agent lancé dans le bac à sable (session 15).

    L'état de la passe est d'abord celui du conteneur (étiquettes Docker, donc survit à un
    redémarrage du worker) ; la mémoire de l'adaptateur ne garde que l'ordre, le numéro de
    tentative et le résultat final (après suppression du conteneur).
    """

    nom: str
    capacites: Capacites

    def __init__(self, runner: Runner, acces_depot: FournisseurAccesDepot) -> None:
        self.runner = runner
        self.acces_depot = acces_depot
        self._passes: dict[uuid.UUID, PasseSuivie] = {}

    @abstractmethod
    def construire(
        self, ordre: OrdreDePasse, acces: AccesDepot, prompt: str, tentative: int
    ) -> OrdreExecution:
        """Ordre d'exécution du runner ; `OrdreInvalide` si la passe ne peut pas partir."""

    @abstractmethod
    def conclure(
        self, type_attendu: TypePasse | None, execution: ResultatExecution, tentative: int
    ) -> ResultatPasse | Relancer:
        """Issue d'une exécution terminée : résultat de la passe, ou relance (une seule)."""

    def _poignee(self, passe_id: uuid.UUID) -> PoigneePasse:
        return PoigneePasse(self.nom, str(passe_id))

    @staticmethod
    def _id(poignee: PoigneePasse) -> uuid.UUID:
        return uuid.UUID(poignee.reference)

    async def _lancer(self, passe: PasseSuivie, prompt: str) -> None:
        assert passe.ordre is not None  # noqa: S101 (jamais relancée sans son ordre)
        acces = await self.acces_depot(passe.ordre.depot)
        execution = self.construire(passe.ordre, acces, prompt, passe.tentative)
        await self.runner.demarrer(execution)

    async def demarrer(self, ordre: OrdreDePasse) -> PoigneePasse:
        """Lance le conteneur de la passe ; idempotent par `passe_id` (mémoire et conteneur).

        `CapaciteAtteinte` et les erreurs Docker remontent : l'activité est relancée par
        Temporal. Un ordre inexécutable, ou un dépôt refusé de façon permanente
        (`AccesDepotRefuse`, D-P3-3), donne une passe en échec technique, sans conteneur :
        le motif dit la cause et l'action du porteur.
        """
        passe = self._passes.get(ordre.passe_id)
        if passe is None:
            passe = self._passes[ordre.passe_id] = PasseSuivie(ordre)
            try:
                await self._lancer(passe, ordre.prompt)
            except (OrdreInvalide, AccesDepotRefuse) as erreur:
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
        passe = self._passes.setdefault(passe_id, PasseSuivie(None))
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
            passe = self._passes[passe_id] = PasseSuivie(None, tentative=1)
        if etat is EtatExecution.ABSENTE:
            passe.resultat = ResultatPasse(
                None, motif_echec="conteneur de la passe introuvable (supprimé ou perdu)"
            )
            return passe.resultat
        execution = await self.runner.resultat(passe_id)
        type_attendu = passe.ordre.type_passe if passe.ordre is not None else None
        issue = self.conclure(type_attendu, execution, passe.tentative)
        if isinstance(issue, Relancer) and passe.ordre is not None:
            # Écrite avant la suppression : une erreur ici laisse la passe observable.
            relance = prompt_de_relance(passe.ordre, issue.erreurs)
            await self.runner.supprimer(passe_id)
            passe.tentative += 1
            passe.relance = relance
            try:
                await self._lancer(passe, relance)
            except (OrdreInvalide, AccesDepotRefuse) as erreur:
                passe.relance = None
                passe.resultat = ResultatPasse(None, motif_echec=str(erreur))
                return passe.resultat
            passe.relance = None
            return None
        await self.runner.supprimer(passe_id)
        if isinstance(issue, Relancer):
            issue = ResultatPasse(None, motif_echec="compte rendu absent ou invalide")
        passe.resultat = issue
        return issue
