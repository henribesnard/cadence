"""Base commune des adaptateurs de CLI d'abonnement (`spec` § 3.5, session 20).

Un accès `abonnement` (Mistral Vibe, Claude Code) ne s'utilise **que** par la CLI officielle
de son éditeur, non modifiée, en mode non interactif, dans un conteneur de passe du bac à
sable (session 15). Cette base fournit :

- le **jeton d'abonnement** (`JetonAbonnement`), lié à un seul adaptateur : un adaptateur
  refuse tout jeton qui n'est pas le sien (`JetonHorsAdaptateur`) ; le jeton n'est posé que
  vers le domaine officiel de l'éditeur, fixé dans le code (`ProfilCli.domaine`) ;
- la **construction de l'ordre d'exécution** : la CLI reçoit une valeur factice dans sa
  variable d'authentification, le proxy de sortie pose la vraie valeur dans l'en-tête
  `Authorization` vers ce seul domaine (ADR 0009) : le conteneur ne voit jamais le jeton ;
- la **lecture de la sortie** : le point d'entrée de l'image encadre la CLI par des lignes
  `cadence:…` et recopie sa sortie structurée (JSON) en base64 sur une ligne, que
  l'adaptateur relit après la fin du conteneur ;
- la **conclusion** : compte rendu (session 18, relance unique), consommation du quota
  (`quantite`, `unite`), et **quota épuisé** (`QuotaEpuise`), signalé au budget et à la
  sélection par la clôture de la passe.

Cycle de vie (lancement idempotent, observation, relance, annulation) : `AdaptateurConteneur`.
"""

from __future__ import annotations

import base64
import binascii
import uuid
from abc import abstractmethod
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field, replace
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

from pydantic import SecretStr

from cadence.adaptateurs.annonces import programme
from cadence.adaptateurs.compte_rendu import Accepte, Relancer, decider, vers_interface
from cadence.adaptateurs.conteneur import (
    MARGE_ARRET,
    AccesDepot,
    AdaptateurConteneur,
    FournisseurAccesDepot,
    PasseSuivie,
    domaine_de,
    fin_des_journaux,
    refus,
    variables_depot,
    verifier_prompt,
)
from cadence.adaptateurs.interface import (
    IssueEssai,
    OrdreDePasse,
    QuotaEpuise,
    RelevePublie,
    ResultatEssai,
    ResultatPasse,
)
from cadence.bac_a_sable.runner import (
    Limites,
    OrdreExecution,
    ResultatExecution,
    Runner,
    SecretInjecte,
)
from cadence.catalogue.sources import ListeInvalide, ModeleDecouvert
from cadence.domaine.budgets import UNITE_DOLLARS_CLI
from cadence.domaine.etats.modele import TypePasse

DEBUT_AGENT = "cadence:debut-agent"
FIN_AGENT = "cadence:fin-agent"
SORTIE = "cadence:sortie"
"""Sortie standard de la CLI (JSON), en base64 sur une ligne."""
EXPORT = "cadence:export"
"""Fichier d'export de la CLI (JSON, Vibe : `export.json`), en base64 sur une ligne."""
MARQUEURS = (DEBUT_AGENT, FIN_AGENT, SORTIE, EXPORT)

UNITE_COUT_CLI = UNITE_DOLLARS_CLI
"""Unité de la consommation rapportée : coût indicatif en dollars que la CLI calcule
elle-même (`cost_usd` de Vibe, `total_cost_usd` de Claude Code). L'abonnement n'est pas
facturé à l'usage ; c'est la seule mesure que les deux CLI rendent (quota déclaré par le
porteur dans cette unité, `acces.quotas`)."""

UNITE_JETONS = "jetons"
"""Unité de repli quand la CLI ne connaît pas le prix du modèle : jetons lus et écrits."""

MARGE_EXPORT = timedelta(minutes=5)
"""La CLI reçoit une limite de temps plus courte que la passe de cette marge : elle s'arrête
et écrit sa sortie avant que `PasseWorkflow` n'annule la passe (RG-06)."""

DUREE_CLI_MIN = timedelta(minutes=1)


class JetonHorsAdaptateur(ValueError):
    """Un jeton d'abonnement est présenté à un autre adaptateur que le sien (§ 3.5)."""


@dataclass(frozen=True)
class JetonAbonnement:
    """Jeton d'abonnement du porteur, utilisable par un seul adaptateur de CLI officielle.

    `adaptateur` est fixé à la lecture de la configuration du worker ; aucun autre code ne
    peut l'employer : `AdaptateurCliAbonnement` vérifie qu'il lui est destiné, et la valeur
    n'est jamais lue ailleurs que dans la configuration du proxy de la passe.
    """

    adaptateur: str
    valeur: SecretStr = field(repr=False)

    def __post_init__(self) -> None:
        texte = self.valeur.get_secret_value()
        if not texte.strip() or any(c in texte for c in "\r\n"):
            raise ValueError("jeton d'abonnement vide ou invalide")


JetonDePasse = Callable[[str, OrdreDePasse], Awaitable[JetonAbonnement | None]]
"""Jeton de l'accès dont se sert une passe, pour cet adaptateur ; `None` : celui du serveur."""


@dataclass(frozen=True)
class ProfilCli:
    """Ce qui distingue une CLI officielle : fixé dans le code, jamais par configuration."""

    nom: str
    domaine: str
    """Domaine officiel de l'API de l'éditeur : seul domaine où le jeton est posé."""
    variable: str
    """Variable d'authentification lue par la CLI (reçoit une valeur factice)."""
    commande: tuple[str, ...]
    """Point d'entrée de l'image de passe."""
    prefixe: str = "Bearer "
    """Préfixe de l'en-tête `Authorization` (constaté pour les deux CLI : `Bearer`)."""
    domaines: tuple[str, ...] = ()
    """Autres domaines nécessaires à la CLI (sans secret)."""


@dataclass(frozen=True)
class ParametresCli:
    """Réglages d'un adaptateur de CLI (variables `CADENCE_<ADAPTATEUR>_*` du worker)."""

    image: str
    auteur_git: str = "Agent Cadence <agent@cadence.invalid>"
    tours_max: int | None = 150
    """Nombre maximal de tours de l'agent (`--max-turns` des deux CLI) ; `None` : aucun."""
    limites: Limites = field(default_factory=Limites)
    """Quotas du conteneur ; sa durée est remplacée par celle de la passe (plus la marge)."""

    def __post_init__(self) -> None:
        if not self.image.strip():
            raise ValueError("image de passe manquante")
        if self.tours_max is not None and self.tours_max < 1:
            raise ValueError("nombre de tours maximal invalide")


def duree_cli(duree_max: timedelta) -> int:
    """Limite de temps donnée à la CLI, en secondes : la passe moins `MARGE_EXPORT`."""
    return int(max(duree_max - MARGE_EXPORT, DUREE_CLI_MIN).total_seconds())


def secret_du_jeton(profil: ProfilCli, jeton: JetonAbonnement) -> SecretInjecte:
    """Jeton posé par le proxy vers le seul domaine officiel de l'éditeur ; le conteneur ne
    reçoit qu'une valeur factice."""
    if jeton.adaptateur != profil.nom:
        raise JetonHorsAdaptateur(
            f"jeton d'abonnement de « {jeton.adaptateur} » refusé par « {profil.nom} »"
        )
    return SecretInjecte(
        profil.domaine,
        "Authorization",
        SecretStr(profil.prefixe + jeton.valeur.get_secret_value()),
        variable=profil.variable,
    )


def construire_execution_cli(
    profil: ProfilCli,
    ordre: OrdreDePasse,
    parametres: ParametresCli,
    jeton: JetonAbonnement,
    acces: AccesDepot,
    prompt: str,
    tentative: int,
    variables_cli: Mapping[str, str],
) -> OrdreExecution:
    """Ordre d'exécution du runner pour une passe de CLI d'abonnement (code pur).

    Le jeton n'est posé que vers `profil.domaine` ; le conteneur ne reçoit dans
    `profil.variable` qu'une valeur factice (runner, session 15).
    """
    verifier_prompt(prompt)
    if any(s.domaine == profil.domaine for s in acces.secrets):
        raise JetonHorsAdaptateur("le domaine de l'abonnement ne peut pas recevoir d'autre secret")
    domaines = tuple(
        dict.fromkeys(
            (
                *ordre.domaines_reseau,
                profil.domaine,
                *profil.domaines,
                domaine_de(acces.url),
                *(s.domaine for s in acces.secrets),
            )
        )
    )
    variables = variables_depot(ordre, acces, parametres.auteur_git, prompt, tentative)
    variables["CADENCE_DUREE_CLI_S"] = str(duree_cli(ordre.duree_max))
    if parametres.tours_max is not None:
        variables["CADENCE_TOURS_MAX"] = str(parametres.tours_max)
    if ordre.modele:
        variables["CADENCE_MODELE"] = ordre.modele
    variables.update(variables_cli)
    limites = parametres.limites
    return OrdreExecution(
        passe_id=ordre.passe_id,
        image=parametres.image,
        commande=profil.commande,
        domaines=domaines,
        secrets=(secret_du_jeton(profil, jeton), *acces.secrets),
        variables=variables,
        limites=Limites(
            cpus=limites.cpus,
            memoire_mo=limites.memoire_mo,
            disque_mo=limites.disque_mo,
            processus_max=limites.processus_max,
            duree=ordre.duree_max + MARGE_ARRET,
        ),
    )


# --- Lecture de la sortie (code pur) --------------------------------------------------------


@dataclass(frozen=True)
class Marqueurs:
    """Lignes `cadence:…` relues dans la sortie du conteneur."""

    code_cli: int | None = None
    """Code de sortie de la CLI (ligne `cadence:fin-agent`), `None` si elle n'a pas fini."""
    sortie: bytes | None = None
    export: bytes | None = None
    demarree: bool = False
    """La CLI a été lancée (ligne `cadence:debut-agent`)."""


def _decoder(texte: str) -> bytes | None:
    try:
        return base64.b64decode(texte.strip(), validate=True)
    except (binascii.Error, ValueError):
        return None


def lire_marqueurs(journaux: str) -> Marqueurs:
    code: int | None = None
    sortie: bytes | None = None
    export: bytes | None = None
    demarree = False
    for ligne in journaux.splitlines():
        ligne = ligne.strip()
        if ligne.startswith(FIN_AGENT):
            try:
                code = int(ligne.removeprefix(FIN_AGENT).strip())
            except ValueError:
                code = None
        elif ligne.startswith(SORTIE + " "):
            sortie = _decoder(ligne.removeprefix(SORTIE))
        elif ligne.startswith(EXPORT + " "):
            export = _decoder(ligne.removeprefix(EXPORT))
        elif ligne == DEBUT_AGENT:
            demarree = True
    return Marqueurs(code, sortie, export, demarree)


def decimal_ou_none(valeur: Any) -> Decimal | None:
    """Nombre JSON (entier ou flottant) en `Decimal` exact de son écriture, sinon `None`."""
    if isinstance(valeur, bool) or not isinstance(valeur, int | float):
        return None
    try:
        nombre = Decimal(str(valeur))
    except InvalidOperation:  # pragma: no cover - str d'un nombre JSON toujours lisible
        return None
    return nombre if nombre.is_finite() and nombre >= 0 else None


@dataclass(frozen=True)
class SortieCli:
    """Ce que l'adaptateur retient de la sortie d'une CLI."""

    textes: tuple[str, ...] = ()
    """Où chercher le compte rendu, du plus fiable au moins fiable (dernier message)."""
    bilan: str = ""
    """Résumé d'une ligne pour les journaux (issue, tours, jetons…)."""
    echec: str | None = None
    """Échec rapporté par la CLI (erreur, limite atteinte), `None` si elle a fini."""
    quota: QuotaEpuise | None = None
    quantite: Decimal | None = None
    unite: str | None = None
    releves: tuple[RelevePublie, ...] = ()
    """Consommation du forfait publiée par la CLI."""
    cle_refusee: bool = False
    """La CLI rapporte que le fournisseur a refusé le jeton."""


def resume_journaux(
    nom: str, execution: ResultatExecution, marqueurs: Marqueurs, sortie: SortieCli, tentative: int
) -> tuple[str, ...]:
    """Journaux rendus dans `ResultatPasse` : courts (ils vont dans l'historique Temporal).

    Le conteneur ne voit jamais de vraie valeur de secret (valeur factice, en-tête posé par
    le proxy) : ses journaux n'en contiennent pas.
    """
    lignes = [
        f"{nom} : tentative {tentative + 1}, code conteneur {execution.code_sortie}, "
        f"code CLI {marqueurs.code_cli}"
        + (f", {sortie.bilan}" if sortie.bilan else "")
        + (", délai dépassé" if execution.delai_depasse else "")
        + (", mémoire dépassée" if execution.memoire_depassee else ""),
        *(refus(r) for r in execution.requetes_refusees),
    ]
    fin = fin_des_journaux(execution, lambda ligne: ligne.startswith(MARQUEURS))
    return (*lignes, *fin)


# --- Essai d'un accès (session 30) ----------------------------------------------------------

PROMPT_ESSAI = "Réponds seulement : OK"
DUREE_ESSAI = timedelta(minutes=2)
"""Limite de temps de la CLI pendant un essai ; le conteneur a une minute de plus."""


def construire_essai(
    profil: ProfilCli,
    essai_id: uuid.UUID,
    parametres: ParametresCli,
    jeton: JetonAbonnement,
    modele: str | None,
    variables_cli: Mapping[str, str],
) -> OrdreExecution:
    """Appel minimal de la CLI officielle : un tour, sans dépôt ni autre secret."""
    variables = {
        "CADENCE_ESSAI": "1",
        "CADENCE_PROMPT": PROMPT_ESSAI,
        "CADENCE_DUREE_CLI_S": str(int(DUREE_ESSAI.total_seconds())),
        "CADENCE_DUREE_MAX_S": str(int(DUREE_ESSAI.total_seconds()) + 30),
        "CADENCE_TOURS_MAX": "1",
        **({"CADENCE_MODELE": modele} if modele else {}),
        **variables_cli,
    }
    return OrdreExecution(
        passe_id=essai_id,
        image=parametres.image,
        commande=profil.commande,
        domaines=(profil.domaine, *profil.domaines),
        secrets=(secret_du_jeton(profil, jeton),),
        variables=variables,
        limites=replace(parametres.limites, duree=DUREE_ESSAI + timedelta(minutes=1)),
    )


def conclure_essai(
    execution: ResultatExecution, sortie: SortieCli, marqueurs: Marqueurs
) -> ResultatEssai:
    """Issue de l'essai, avec un message fixe en français (aucun texte du fournisseur)."""

    def issue(valeur: IssueEssai, message: str) -> ResultatEssai:
        return ResultatEssai(
            valeur,
            message,
            sortie.quantite,
            sortie.unite if sortie.quantite is not None else None,
            sortie.quota,
            sortie.releves,
        )

    if not marqueurs.demarree:
        return ResultatEssai(
            IssueEssai.NON_TESTABLE,
            "La CLI n'a pas démarré dans son image : reconstruisez l'image de passe "
            "(docs/DEVELOPPEMENT.md), puis réessayez.",
        )
    if sortie.cle_refusee:
        return issue(
            IssueEssai.INVALIDE,
            "Jeton refusé par le fournisseur : remplacez-le, puis testez de nouveau.",
        )
    if sortie.quota is not None:
        if sortie.quota.forfait:
            return issue(
                IssueEssai.QUOTA_EPUISE, "Clé acceptée, mais le quota de l'abonnement est épuisé."
            )
        return issue(
            IssueEssai.QUOTA_EPUISE,
            "Le fournisseur limite les appels pour l'instant (débit ou quota) : réessayez "
            "plus tard.",
        )
    if (sortie.echec is None and sortie.textes) or (sortie.quantite or 0) > 0:
        return issue(IssueEssai.VALIDE, "Clé acceptée : la CLI officielle a répondu.")
    delai = " dans le temps prévu" if execution.delai_depasse else ""
    return issue(
        IssueEssai.INJOIGNABLE,
        f"Le fournisseur n'a pas répondu{delai} : réessayez plus tard.",
    )


# --- Modèles annoncés par la CLI (session 32) ------------------------------------------------

DUREE_ANNONCE = timedelta(minutes=2)


class AnnonceImpossible(RuntimeError):
    """La CLI n'a pas donné sa liste de modèles ; message fixe, sans texte du fournisseur."""


def construire_annonce(
    profil: ProfilCli,
    annonce_id: uuid.UUID,
    parametres: ParametresCli,
    jeton: JetonAbonnement,
    variables_cli: Mapping[str, str],
) -> OrdreExecution:
    """Lecture des modèles que la CLI officielle annonce : aucun message n'est envoyé.

    Le programme est passé à l'interpréteur de l'image, déjà présent dans les images construites
    avant la session 32."""
    return OrdreExecution(
        passe_id=annonce_id,
        image=parametres.image,
        commande=("python3", "-c", programme(profil.nom)),
        domaines=(profil.domaine, *profil.domaines),
        secrets=(secret_du_jeton(profil, jeton),),
        variables=dict(variables_cli),
        limites=replace(parametres.limites, duree=DUREE_ANNONCE),
    )


def conclure_cli(
    nom: str,
    type_attendu: TypePasse | None,
    execution: ResultatExecution,
    tentative: int,
    sortie: SortieCli,
    marqueurs: Marqueurs,
) -> ResultatPasse | Relancer:
    """Issue d'une exécution de CLI terminée : résultat de la passe, ou relance (une seule).

    Un quota épuisé termine la passe en échec, sans relance (la relance consommerait un
    quota absent) : le budget et la sélection en sont informés par `quota_epuise`.
    """
    journaux = resume_journaux(nom, execution, marqueurs, sortie, tentative)

    def issue(compte_rendu: Any = None, motif: str | None = None) -> ResultatPasse:
        return ResultatPasse(
            compte_rendu,
            journaux=journaux,
            motif_echec=motif,
            quantite=sortie.quantite,
            unite=sortie.unite if sortie.quantite is not None else None,
            quota_epuise=sortie.quota,
            releves=sortie.releves,
        )

    if sortie.quota is not None:
        return issue(motif=f"quota de l'abonnement épuisé ({nom}) : {sortie.quota.message}")
    decision = decider(sortie.textes, relances_faites=tentative)
    if isinstance(decision, Accepte):
        try:
            compte_rendu = vers_interface(decision.compte_rendu)
        except ValueError as erreur:
            return issue(motif=str(erreur))
        if type_attendu is not None and compte_rendu.type_passe is not type_attendu:
            return issue(
                motif=(
                    f"compte rendu d'une passe {compte_rendu.type_passe.value}, "
                    f"attendu {type_attendu.value}"
                )
            )
        return issue(compte_rendu)
    if isinstance(decision, Relancer):
        if sortie.echec is None:
            return decision
        motif = "compte rendu absent"
    else:
        motif = decision.motif
    if sortie.echec is not None:
        motif = f"{nom} en échec : {sortie.echec} ; {motif}"
    elif marqueurs.code_cli not in (0, None) or execution.code_sortie not in (0, None):
        motif = (
            f"{nom} en échec (code {marqueurs.code_cli}, conteneur {execution.code_sortie}) ; "
            f"{motif}"
        )
    return issue(motif=motif)


# --- Adaptateur ---------------------------------------------------------------------------


class AdaptateurCliAbonnement(AdaptateurConteneur):
    """Adaptateur d'une CLI officielle d'abonnement dans le bac à sable.

    Une sous-classe donne son `profil`, ses variables propres (`variables_cli`) et la
    lecture de sa sortie (`lire`).
    """

    profil: ProfilCli

    def __init__(
        self,
        runner: Runner,
        parametres: ParametresCli,
        jeton: JetonAbonnement,
        acces_depot: FournisseurAccesDepot,
    ) -> None:
        if jeton.adaptateur != self.profil.nom:
            raise JetonHorsAdaptateur(
                f"jeton d'abonnement de « {jeton.adaptateur} » refusé par « {self.profil.nom} »"
            )
        super().__init__(runner, acces_depot)
        self.parametres = parametres
        self._jeton = jeton
        """Jeton installé sur le serveur."""
        self.jeton_de_la_passe: JetonDePasse | None = None
        """Jeton saisi dans l'interface pour l'accès de la passe ; `None` : celui du serveur
        (session 38)."""
        self._saisis: dict[uuid.UUID, JetonAbonnement] = {}

    async def _lancer(self, passe: PasseSuivie, prompt: str) -> None:
        assert passe.ordre is not None  # noqa: S101 (jamais relancée sans son ordre)
        saisi = (
            await self.jeton_de_la_passe(self.profil.nom, passe.ordre)
            if self.jeton_de_la_passe is not None
            else None
        )
        if saisi is not None:
            self._saisis[passe.ordre.passe_id] = saisi
        try:
            await super()._lancer(passe, prompt)
        finally:
            self._saisis.pop(passe.ordre.passe_id, None)

    def variables_cli(self, ordre: OrdreDePasse | None) -> Mapping[str, str]:
        """Variables propres à la CLI (aucune valeur de secret) ; sans ordre : un essai."""
        return {}

    @abstractmethod
    def lire(self, marqueurs: Marqueurs, execution: ResultatExecution) -> SortieCli:
        """Lit la sortie structurée de la CLI (code pur)."""

    async def essayer(
        self, essai_id: uuid.UUID, modele: str | None, jeton: JetonAbonnement | None = None
    ) -> ResultatEssai:
        """Essai volontaire de l'accès (DP-2) ; idempotent par `essai_id` tant que son
        conteneur existe."""
        execution = await self.runner.executer(
            construire_essai(
                self.profil,
                essai_id,
                self.parametres,
                jeton or self._jeton,
                modele,
                self.variables_cli(None),
            )
        )
        marqueurs = lire_marqueurs(execution.journaux)
        return conclure_essai(execution, self.lire(marqueurs, execution), marqueurs)

    @abstractmethod
    def lire_annonce(self, octets: bytes) -> tuple[ModeleDecouvert, ...]:
        """Modèles annoncés par la CLI (code pur) ; `ListeInvalide` si la forme a changé."""

    async def modeles_annonces(
        self, annonce_id: uuid.UUID, jeton: JetonAbonnement | None = None
    ) -> tuple[ModeleDecouvert, ...]:
        """Modèles que la CLI officielle propose à cet abonnement (session 32)."""
        execution = await self.runner.executer(
            construire_annonce(
                self.profil,
                annonce_id,
                self.parametres,
                jeton or self._jeton,
                self.variables_cli(None),
            )
        )
        sortie = lire_marqueurs(execution.journaux).sortie
        if sortie is None:
            raise AnnonceImpossible(
                "La CLI officielle n'a pas donné sa liste de modèles : abonnement injoignable, "
                "jeton refusé ou image de passe à reconstruire."
            )
        modeles = self.lire_annonce(sortie)
        if not modeles:
            raise ListeInvalide("la CLI officielle n'annonce aucun modèle")
        return modeles

    def construire(
        self, ordre: OrdreDePasse, acces: AccesDepot, prompt: str, tentative: int
    ) -> OrdreExecution:
        return construire_execution_cli(
            self.profil,
            ordre,
            self.parametres,
            self._saisis.get(ordre.passe_id, self._jeton),
            acces,
            prompt,
            tentative,
            self.variables_cli(ordre),
        )

    def conclure(
        self, type_attendu: TypePasse | None, execution: ResultatExecution, tentative: int
    ) -> ResultatPasse | Relancer:
        marqueurs = lire_marqueurs(execution.journaux)
        sortie = self.lire(marqueurs, execution)
        return conclure_cli(self.nom, type_attendu, execution, tentative, sortie, marqueurs)
