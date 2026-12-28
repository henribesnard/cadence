"""Doubles de test de la passerelle LLM (session 17).

- `FaussePasserelle` : la passerelle en mémoire (même contrat que `ClientPasserelle`) ;
  budget, révocation et journal des appels comme LiteLLM, sans conteneur.
- `AgentConsommateur` : l'agent simulé, qui fait en plus des appels de modèle avec la clé
  virtuelle de sa passe, recalculée comme le fera l'adaptateur du moteur neutre (session
  19) : `cle_de_passe(sel, passe_id)`.
"""

import uuid
from collections.abc import Awaitable, Callable, Container, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal

from cadence.adaptateurs.interface import (
    EtatPasse,
    OrdreDePasse,
    PoigneePasse,
    ResultatPasse,
)
from cadence.adaptateurs.simule import AdaptateurSimule
from cadence.domaine.budgets import GrilleTarifaire, cout_jetons
from cadence.passerelle.client import (
    ErreurPasserelle,
    EtatCle,
    ModelePose,
    ModeleRegle,
    PasserelleIndisponible,
)
from cadence.passerelle.regles import ROUTES_CONVERSATION, Appel, cle_de_passe, empreinte

SEL_ESSAI = "sel-des-cles-de-passe-pour-les-essais"


class AppelRefuse(Exception):
    """La passerelle refuse l'appel : `statut` HTTP comme LiteLLM (401 révoquée, 422 budget)."""

    def __init__(self, statut: int, message: str) -> None:
        super().__init__(message)
        self.statut = statut


@dataclass
class _Cle:
    cle: str
    alias: str
    modele: str
    budget: Decimal | None
    metadonnees: Mapping[str, str]
    routes: tuple[str, ...]
    statut: str = "active"
    appels: list[Appel] = field(default_factory=list)

    @property
    def depense(self) -> Decimal:
        return sum((a.depense for a in self.appels), Decimal(0))


class _Tous:
    """Tout nom est servi."""

    def __contains__(self, _: object) -> bool:
        return True


@dataclass
class FaussePasserelle:
    """Passerelle en mémoire : clés, budgets, révocation et journal des appels."""

    grille: GrilleTarifaire
    cles: dict[str, _Cle] = field(default_factory=dict)
    """Par empreinte."""
    revocations: list[str] = field(default_factory=list)
    suppressions: list[str] = field(default_factory=list)
    refuser_creation: bool = False
    servis: Container[str] = field(default_factory=_Tous)
    """Modèles que sa configuration sert ; tous par défaut."""
    injoignable: bool = False
    poses: dict[str, ModeleRegle] = field(default_factory=dict)
    """Modèles réglés par Cadence (session 34), par identifiant."""
    operations: list[tuple[str, str]] = field(default_factory=list)
    refuses: set[str] = field(default_factory=set)
    """Modèles (`<préfixe>/<modèle>`) que la passerelle refuse d'ajouter."""
    garde: bool = True
    restrictions: int = 0
    journal_en_retard: int = 0
    """Nombre de lectures du journal qui omettent encore le dernier appel (écriture par lots)."""

    async def creer_cle(
        self,
        cle: str,
        alias: str,
        modele: str,
        budget_eur: Decimal | None,
        duree: str,
        metadonnees: Mapping[str, str],
        routes: Sequence[str] = ROUTES_CONVERSATION,
    ) -> None:
        if self.refuser_creation:
            raise ErreurPasserelle(f"création de la clé {alias} refusée (400) : essai")
        if any(c.alias == alias for c in self.cles.values()):
            raise ErreurPasserelle(f"création de la clé {alias} refusée (400) : alias pris")
        self.cles[empreinte(cle)] = _Cle(
            cle, alias, modele, budget_eur, dict(metadonnees), tuple(routes)
        )

    async def restreindre_cles(self) -> int:
        self._joindre()
        self.restrictions += 1
        return 0

    async def etat_cle(self, trace: str) -> EtatCle | None:
        cle = self.cles.get(trace)
        if cle is None:
            return None
        # Comme LiteLLM : la base est en retard, le compteur temps réel disparaît à la
        # suppression de la clé.
        return EtatCle(
            cle.statut,
            Decimal(0) if cle.statut != "deleted" else cle.depense,
            cle.budget,
            cle.depense if cle.statut != "deleted" else None,
        )

    async def bloquer_cle(self, trace: str) -> bool:
        cle = self.cles.get(trace)
        if cle is None or cle.statut == "deleted":
            return False
        if cle.statut == "active":
            cle.statut = "revoked"
            self.revocations.append(cle.alias)
        return True

    async def supprimer_cle(self, alias: str) -> bool:
        for cle in self.cles.values():
            if cle.alias == alias and cle.statut != "deleted":
                cle.statut = "deleted"
                self.suppressions.append(alias)
                return True
        return False

    async def appels(self, trace: str, debut: datetime, fin: datetime) -> list[Appel]:
        cle = self.cles.get(trace)
        if cle is None:
            return []
        if self.journal_en_retard > 0 and cle.appels:
            self.journal_en_retard -= 1
            return cle.appels[:-1]
        return list(cle.appels)

    async def modeles_servis(self) -> Container[str]:
        self._joindre()
        if self.poses and not isinstance(self.servis, _Tous):
            return {*self.servis, *(m.nom for m in self.poses.values())}  # type: ignore[misc]
        return self.servis

    def _joindre(self) -> None:
        if self.injoignable:
            raise PasserelleIndisponible("passerelle LLM injoignable (essai)")

    async def modeles_poses(self) -> list[ModelePose]:
        self._joindre()
        return [ModelePose(m.id, m.nom, m.acces_id) for m in self.poses.values()]

    async def poser_modele(self, modele: ModeleRegle) -> None:
        self._joindre()
        if modele.parametres["model"] in self.refuses:
            raise ErreurPasserelle("ajout du modèle refusé (400)")
        self.poses[modele.id] = modele
        self.operations.append(("poser", modele.id))

    async def oter_modele(self, identifiant: str) -> None:
        self._joindre()
        self.poses.pop(identifiant, None)
        self.operations.append(("oter", identifiant))

    async def garde_active(self) -> bool:
        self._joindre()
        return self.garde

    def appeler(self, valeur: str, jetons_entree: int, jetons_sortie: int) -> None:
        """Un appel de modèle fait par l'agent avec la clé `valeur`."""
        cle = self.cles.get(empreinte(valeur))
        if cle is None or cle.statut != "active":
            raise AppelRefuse(401, "clé inconnue ou révoquée")
        if cle.budget is not None and cle.depense >= cle.budget:
            raise AppelRefuse(422, "budget de la clé dépassé")
        # `<accès>/<modèle>` du fichier, ou `cadence/<accès>/<modèle>` réglé par Cadence.
        modele = cle.modele.split("/", 2 if cle.modele.startswith("cadence/") else 1)[-1]
        cout = cout_jetons(self.grille.modeles[modele], jetons_entree, jetons_sortie)
        assert cout is not None
        cle.appels.append(Appel(cle.modele, jetons_entree, jetons_sortie, cout))

    def alias_actifs(self) -> list[str]:
        return [c.alias for c in self.cles.values() if c.statut == "active"]


Appeler = Callable[[str, OrdreDePasse], Awaitable[None]]
"""Fait les appels de modèle d'une passe avec la valeur de sa clé virtuelle."""


class AgentConsommateur:
    """Agent simulé qui consomme des jetons par la passerelle au lancement de sa passe.

    Même nom que l'adaptateur simulé (`simule`) : il le remplace dans le banc d'essai.
    Les appels refusés par la passerelle sont gardés dans `refus` (statut HTTP).
    """

    nom = AdaptateurSimule.nom

    def __init__(self, simule: AdaptateurSimule, appeler: Appeler, sel: str = SEL_ESSAI) -> None:
        self.simule = simule
        self.capacites = simule.capacites
        self.appeler = appeler
        self.sel = sel
        self.cles_vues: dict[uuid.UUID, str] = {}
        self.refus: list[int] = []

    async def demarrer(self, ordre: OrdreDePasse) -> PoigneePasse:
        deja = ordre.passe_id in self.cles_vues
        poignee = await self.simule.demarrer(ordre)
        if not deja:
            cle = cle_de_passe(self.sel, ordre.passe_id)
            self.cles_vues[ordre.passe_id] = cle
            try:
                await self.appeler(cle, ordre)
            except AppelRefuse as refus:
                self.refus.append(refus.statut)
        return poignee

    async def etat(self, poignee: PoigneePasse) -> EtatPasse:
        return await self.simule.etat(poignee)

    async def annuler(self, poignee: PoigneePasse) -> None:
        await self.simule.annuler(poignee)

    async def resultat(self, poignee: PoigneePasse) -> ResultatPasse:
        return await self.simule.resultat(poignee)
