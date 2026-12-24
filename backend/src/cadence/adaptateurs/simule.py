"""Adaptateur `simule` : agent factice piloté par scénario (`spec` § 3.5, 3.13).

Il joue, sans modèle ni conteneur, ce que ferait un agent réel : il pousse des commits sur
le faux dépôt, ouvre la PR, dépose ses rapports et rend un compte rendu structuré. Le
scénario fixe le comportement de chaque passe, désignée par la session, le type de passe
et son rang parmi les passes de ce type (1 pour la première) :

- succès (et verdict `VALIDEE` pour une recette), verdict avec réserves, verdict refusé ;
- agent bloqué (besoin humain), échec technique, dépassement de délai (la passe ne finit
  jamais d'elle-même) ;
- CI rouge, recette qui pousse du code (RG-03), conflit avec `main` ou CI rouge après la
  recette ;
- secret factice poussé, test supprimé alors que la CI reste verte (contrôles après passe,
  session 16).

Il écrit sous le préfixe fixe de la première zone déclarée de la session (`src/a/**` →
`src/a/`) et dépose un rapport conforme au modèle.

Il tient aussi une chronologie (horloge logique croissante) des débuts et fins de passes,
et la liste de tous les appels à `demarrer`, pour que les tests vérifient l'absence de
doublon et de chevauchement.
"""

import hashlib
import re
import string
import uuid
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from decimal import Decimal
from enum import StrEnum

from cadence.adaptateurs import simule_planification as planificateur
from cadence.adaptateurs.interface import (
    BesoinHumain,
    Capacites,
    CompteRendu,
    EssaiHorsChecklist,
    EtatPasse,
    OrdreDePasse,
    PoigneePasse,
    QuotaEpuise,
    ResultatPasse,
)
from cadence.domaine.cloture import DefautConstate, PointGuide
from cadence.domaine.etats.modele import EtatCompteRendu, TypePasse, Verdict
from cadence.domaine.ordonnancement import est_reparation
from cadence.github.faux_depot import FauxDepot

NOM = "simule"


class Comportement(StrEnum):
    """Comportement d'une passe simulée."""

    SUCCES = "SUCCES"
    VALIDEE_AVEC_RESERVES = "VALIDEE_AVEC_RESERVES"
    REFUSEE = "REFUSEE"
    BLOQUE = "BLOQUE"
    ECHEC_TECHNIQUE = "ECHEC_TECHNIQUE"
    DELAI = "DELAI"
    CI_ROUGE = "CI_ROUGE"
    COMMIT_HORS_RAPPORT = "COMMIT_HORS_RAPPORT"
    VALIDEE_PUIS_CONFLIT = "VALIDEE_PUIS_CONFLIT"
    """Recette validée, puis `main` avance : la branche est en conflit au moment de fusionner."""
    VALIDEE_PUIS_CI_ROUGE = "VALIDEE_PUIS_CI_ROUGE"
    """Recette validée, puis la CI de la tête de PR passe au rouge (test instable)."""
    SECRET = "SECRET"  # noqa: S105 (nom de comportement, pas un secret)
    """Le développement pousse un jeton factice (format de jeton GitHub) dans le code."""
    SECRET_AUTRE_LIGNE = "SECRET_AUTRE_LIGNE"  # noqa: S105 (nom de comportement)
    """Le développement pousse le même jeton factice, sur une ligne écrite autrement."""
    SECRET_RETIRE = "SECRET_RETIRE"  # noqa: S105 (nom de comportement, pas un secret)
    """Le développement retire de la branche les lignes qui portent le jeton factice."""
    TEST_SUPPRIME = "TEST_SUPPRIME"
    """Le développement supprime un test ; la CI reste verte (RG-08)."""
    QUOTA_EPUISE = "QUOTA_EPUISE"
    """La CLI d'abonnement signale un quota épuisé : passe en échec (session 20)."""
    QUESTION_BLOQUANTE = "QUESTION_BLOQUANTE"
    """Planification (session 22) : la critique pose une question bloquante."""
    PLAN_CYCLIQUE = "PLAN_CYCLIQUE"
    """Planification : le plan écrit contient un cycle de dépendances."""
    PLAN_NON_TESTABLE = "PLAN_NON_TESTABLE"
    """Planification : un critère d'acceptation n'est pas vérifiable."""
    PLAN_SANS_PR = "PLAN_SANS_PR"
    """Planification : tout est poussé, mais sans PR ; la passe de plan se dit bloquée (DP-6)."""
    HORS_ZONES = "HORS_ZONES"
    """Développement : bloqué par un test d'une session précédente, hors de ses zones (DP-12)."""


TEST_HORS_ZONES = "tests/test_commun.py"
"""Test d'une session précédente, que l'agent bloqué par ses zones demande à adapter."""

CI_PROTEGEE = ".github/workflows/ci.yml"
"""Fichier protégé, que le même agent demande aussi : jamais autorisé."""

AUTORISES = re.compile(r"autorisés en plus, pour cette session seulement : (?P<liste>.+)$", re.M)
"""Fichiers autorisés par le porteur, dans le prompt de la session (`_session.md.j2`)."""


CleScenario = tuple[str, TypePasse, int]
"""(numéro de session, type de passe, rang de la passe parmi celles de ce type)."""


@dataclass(frozen=True)
class Scenario:
    """Comportements attendus ; toute passe absente du scénario réussit."""

    comportements: Mapping[CleScenario, Comportement] = field(default_factory=dict)
    etats_en_cours: int = 0
    """Nombre d'appels à `etat` qui répondent `EN_COURS` avant la fin de la passe."""
    cout_par_passe_eur: Decimal = Decimal("0.10")
    couts: Mapping[CleScenario, Decimal] = field(default_factory=dict)
    """Coût propre d'une passe ; il est dépensé dès son lancement (`cout_courant`)."""
    quota_par_passe: tuple[Decimal, str] | None = None
    """Consommation d'abonnement rapportée par chaque passe : (quantité, unité)."""

    def cout(self, numero: str, type_passe: TypePasse, rang: int) -> Decimal:
        return self.couts.get((numero, type_passe, rang), self.cout_par_passe_eur)

    def comportement(self, numero: str, type_passe: TypePasse, rang: int) -> Comportement:
        return self.comportements.get((numero, type_passe, rang), Comportement.SUCCES)


@dataclass
class PasseSimulee:
    ordre: OrdreDePasse
    comportement: Comportement
    rang: int
    appels_etat: int = 0
    annulee: bool = False
    resultat: ResultatPasse | None = None


def rapport(numero: str, recette: bool = False) -> str:
    """Chemin du rapport que dépose l'agent simulé (`rapports/NN-nom.md`)."""
    return f"rapports/{numero}-session{'.recette' if recette else ''}.md"


TITRES_RAPPORT = (
    "État à la fin de la session",
    "Ce qui a été fait",
    "Critères d'acceptation",
    "Écarts par rapport au prompt de session",
    "Non vérifié / hypothèses",
    "Problèmes rencontrés",
    "Prochaine étape",
)
"""Sections de `rapports/MODELE.md` que l'agent simulé remplit."""


def contenu_rapport(numero: str) -> str:
    sections = "".join(f"## {titre}\n\nAucun.\n\n" for titre in TITRES_RAPPORT)
    return f"# Rapport de fin de session — [S-{numero}] simulée\n\n{sections}"


def faux_secret() -> str:
    """Jeton factice au format d'un jeton personnel GitHub : reconnu par gitleaks, sans valeur.

    Construit à l'exécution pour que le dépôt de Cadence ne contienne pas le motif lui-même.
    """
    alphabet = string.ascii_letters + string.digits
    graine = hashlib.sha512(b"cadence-faux-secret").digest()
    return "gh" + "p_" + "".join(alphabet[o % len(alphabet)] for o in graine[:36])


SESSION_LIVREE = re.compile(r"^- \*\*(\d{2}[a-z]?)\*\* — (.+?)(?: \(`[^`]*`\))?$", re.MULTILINE)
"""Session livrée, dans la liste du prompt de la recette finale (`recette_finale.md.j2`)."""

_JOKERS = re.compile(r"[*?\[]")


def dossier_de_zone(zones: tuple[str, ...]) -> str | None:
    """Préfixe fixe de la première zone (`src/a/**` → `src/a/`) ; `None` sans zone."""
    if not zones:
        return None
    zone = zones[0]
    joker = _JOKERS.search(zone)
    fixe = zone[: joker.start()] if joker else zone
    if not fixe.endswith("/"):
        fixe = fixe.rsplit("/", 1)[0] + "/" if "/" in fixe else ""
    return fixe


class PasseInconnue(KeyError):
    """Poignée qui ne correspond à aucune passe lancée par cet adaptateur."""


class AdaptateurSimule:
    """Agent factice : implémente `AdaptateurAgent` sur un `FauxDepot`."""

    nom = NOM
    capacites = Capacites(roles=frozenset(TypePasse), langages=frozenset({"python"}))

    def __init__(self, depot: FauxDepot, scenario: Scenario | None = None) -> None:
        self.depot = depot
        self.scenario = scenario or Scenario()
        self.passes: dict[uuid.UUID, PasseSimulee] = {}
        self.demarrages: list[uuid.UUID] = []
        """Chaque appel à `demarrer`, y compris les rappels idempotents."""
        self.chronologie: list[tuple[int, str, str, uuid.UUID]] = []
        """(horloge logique, `debut` ou `fin`, numéro de session, passe)."""
        self._rangs: Counter[tuple[str, TypePasse]] = Counter()
        self._horloge = 0

    # --- Interface AdaptateurAgent ---------------------------------------------------

    async def demarrer(self, ordre: OrdreDePasse) -> PoigneePasse:
        self.demarrages.append(ordre.passe_id)
        if ordre.passe_id not in self.passes:
            cle = (ordre.session_numero, ordre.type_passe)
            self._rangs[cle] += 1
            rang = self._rangs[cle]
            comportement = self.scenario.comportement(ordre.session_numero, ordre.type_passe, rang)
            self.passes[ordre.passe_id] = PasseSimulee(ordre, comportement, rang)
            self._noter("debut", ordre)
        return PoigneePasse(NOM, str(ordre.passe_id))

    async def etat(self, poignee: PoigneePasse) -> EtatPasse:
        passe = self._passe(poignee)
        if passe.resultat is None:
            if passe.comportement is Comportement.DELAI and not passe.annulee:
                return EtatPasse.EN_COURS
            if passe.appels_etat < self.scenario.etats_en_cours and not passe.annulee:
                passe.appels_etat += 1
                return EtatPasse.EN_COURS
        resultat = self._terminer(passe)
        return EtatPasse.ECHEC if resultat.compte_rendu is None else EtatPasse.TERMINEE

    async def annuler(self, poignee: PoigneePasse) -> None:
        passe = self._passe(poignee)
        if passe.resultat is None:
            passe.annulee = True
            self._terminer(passe)

    async def resultat(self, poignee: PoigneePasse) -> ResultatPasse:
        return self._terminer(self._passe(poignee))

    async def cout_courant(self, poignee: PoigneePasse) -> Decimal:
        """Capacité `MesureCoutCourant` : le coût de la passe est dépensé dès son lancement."""
        return self._cout(self._passe(poignee))

    # --- Simulation --------------------------------------------------------------------

    def lancements(self, numero: str | None = None) -> list[uuid.UUID]:
        """Passes réellement lancées (un seul lancement par passe), dans l'ordre."""
        return [p for _, sens, n, p in self.chronologie if sens == "debut" and numero in (None, n)]

    def _passe(self, poignee: PoigneePasse) -> PasseSimulee:
        try:
            return self.passes[uuid.UUID(poignee.reference)]
        except (KeyError, ValueError):
            raise PasseInconnue(poignee.reference) from None

    def _noter(self, sens: str, ordre: OrdreDePasse) -> None:
        self._horloge += 1
        self.chronologie.append((self._horloge, sens, ordre.session_numero, ordre.passe_id))

    def _terminer(self, passe: PasseSimulee) -> ResultatPasse:
        """Applique une seule fois les effets de la passe sur le dépôt ; rend son résultat."""
        if passe.resultat is not None:
            return passe.resultat
        if passe.annulee:
            passe.resultat = ResultatPasse(None, motif_echec="passe annulée par l'Orchestrateur")
        elif passe.comportement is Comportement.ECHEC_TECHNIQUE:
            passe.resultat = ResultatPasse(None, motif_echec="plantage simulé de l'agent")
        elif passe.comportement is Comportement.QUOTA_EPUISE:
            passe.resultat = ResultatPasse(
                None,
                motif_echec="quota de l'abonnement épuisé (simulé)",
                quota_epuise=QuotaEpuise("You've hit your session limit (simulé)"),
            )
        elif passe.ordre.type_passe is TypePasse.PLANIFICATION:
            passe.resultat = self._planification(passe)
        elif passe.ordre.type_passe is TypePasse.RECETTE_FINALE:
            passe.resultat = self._recette_finale(passe)
        elif passe.ordre.type_passe is TypePasse.RECETTE:
            passe.resultat = self._recette(passe)
        else:
            passe.resultat = self._developpement(passe)
        self._noter("fin", passe.ordre)
        return passe.resultat

    def _cout(self, passe: PasseSimulee) -> Decimal:
        ordre = passe.ordre
        return self.scenario.cout(ordre.session_numero, ordre.type_passe, passe.rang)

    def _resultat(
        self, passe: PasseSimulee, compte_rendu: CompteRendu, commits: tuple[str, ...] = ()
    ) -> ResultatPasse:
        quota = self.scenario.quota_par_passe
        return ResultatPasse(
            replace(compte_rendu, commits=commits),
            cout_eur=self._cout(passe),
            journaux=(f"agent simulé : {compte_rendu.etat.value}",),
            quantite=quota[0] if quota else None,
            unite=quota[1] if quota else None,
        )

    def _bloque(self, passe: PasseSimulee) -> ResultatPasse:
        ordre = passe.ordre
        besoin = BesoinHumain(
            categorie="DECISION_PRODUIT",
            question=f"Session {ordre.session_numero} : quel comportement retenir ?",
            options=("A", "B"),
            recommandation="A",
        )
        return self._resultat(
            passe, CompteRendu(ordre.type_passe, EtatCompteRendu.BLOQUEE, besoins_humains=(besoin,))
        )

    def _hors_zones(self, passe: PasseSimulee) -> ResultatPasse:
        """Les options sont celles, impraticables, de la session 09 du projet jouet."""
        ordre = passe.ordre
        besoin = BesoinHumain(
            categorie="CHOIX_TECHNIQUE",
            question=f"`{TEST_HORS_ZONES}` fige ce que la session {ordre.session_numero} change.",
            options=(
                f"Poser le nouveau texte de `{TEST_HORS_ZONES}` sur `main`, puis me relancer",
                "Garder l'ancien comportement : le critère 1 n'est pas atteint",
            ),
            recommandation=f"Poser le nouveau texte de `{TEST_HORS_ZONES}` sur `main`",
            fichiers_hors_zones=(TEST_HORS_ZONES, CI_PROTEGEE),
        )
        return self._resultat(
            passe, CompteRendu(ordre.type_passe, EtatCompteRendu.BLOQUEE, besoins_humains=(besoin,))
        )

    def _developpement(self, passe: PasseSimulee) -> ResultatPasse:
        ordre, depot = passe.ordre, self.depot
        if passe.comportement is Comportement.HORS_ZONES:
            return self._hors_zones(passe)
        if passe.comportement is Comportement.BLOQUE:
            return self._bloque(passe)
        if ordre.type_passe is TypePasse.MISE_A_JOUR:
            commit = depot.pousser(ordre.branche, ordre.agent, (), ordre.passe_id)
            depot.marquer_conflit(ordre.branche, False)
            return self._resultat(
                passe, CompteRendu(ordre.type_passe, EtatCompteRendu.TERMINEE), (commit.sha,)
            )
        branche = depot.creer_branche(ordre.branche)
        dossier = dossier_de_zone(ordre.zones)
        if dossier is None:
            code = f"src/session_{ordre.session_numero}/module_{passe.rang}.py"
            test = f"tests/test_session_{ordre.session_numero}_{passe.rang}.py"
        else:
            code = f"{dossier}module_{passe.rang}.py"
            test = f"{dossier}test_module_{passe.rang}.py"
        autorises = AUTORISES.search(ordre.prompt)
        fichiers: tuple[str, ...] = (code, test, rapport(ordre.session_numero))
        if autorises is not None:  # le porteur les a autorisés : l'agent les adapte
            fichiers = (*fichiers, *re.findall(r"`([^`]+)`", autorises["liste"]))
        contenus = {
            code: f"VALEUR_{passe.rang} = {passe.rang}\n",
            rapport(ordre.session_numero): contenu_rapport(ordre.session_numero),
        }
        if passe.comportement is Comportement.SECRET:
            contenus[code] += f'JETON = "{faux_secret()}"\n'
        if passe.comportement is Comportement.SECRET_AUTRE_LIGNE:
            contenus[code] += f'if True:\n    ACCES = "{faux_secret()}"  # pour les essais\n'
        if passe.comportement is Comportement.SECRET_RETIRE:
            for chemin, texte in branche.contenus.items():
                if faux_secret() in texte:
                    lignes = texte.splitlines(keepends=True)
                    contenus[chemin] = "".join(x for x in lignes if faux_secret() not in x)
            fichiers = tuple(dict.fromkeys((*fichiers, *contenus)))
        # L'agent part de `main` à jour : il garde tous les tests et en ajoute un.
        nb_tests = max(branche.nb_tests, depot.nb_tests_main) + 1
        if passe.comportement is Comportement.TEST_SUPPRIME:
            nb_tests = depot.nb_tests_main - 1
        commit = depot.pousser(
            ordre.branche,
            ordre.agent,
            fichiers,
            ordre.passe_id,
            nb_tests=nb_tests,
            ci_verte=passe.comportement is not Comportement.CI_ROUGE,
            contenus=contenus,
            # Une session de réparation (RG-12) pousse le correctif de la panne de `main`.
            repare_main=est_reparation(ordre.session_numero),
        )
        depot.ouvrir_pr(ordre.branche)
        return self._resultat(
            passe,
            CompteRendu(
                ordre.type_passe,
                EtatCompteRendu.TERMINEE,
                criteres_atteints=("C1",),
                risques=("données simulées : aucun fichier réel relu",),
            ),
            (commit.sha,),
        )

    def _planification(self, passe: PasseSimulee) -> ResultatPasse:
        """Planificateur scripté (session 22) : critique ou plan tirés de `spec/` sur `main`."""
        ordre, depot = passe.ordre, self.depot
        if passe.comportement is Comportement.BLOQUE:
            return self._bloque(passe)
        specification = {
            c: t
            for c, t in depot.fichiers_main.items()
            if c.startswith("spec/") and c.endswith(".md")
        }
        exigences = planificateur.lire_exigences(specification)
        renvois = planificateur.renvois_du_prompt(ordre.prompt)
        if planificateur.etape_du_prompt(ordre.prompt) == "critique":
            contenus = {
                "sessions/critique.yaml": planificateur.critique(
                    exigences, passe.comportement is Comportement.QUESTION_BLOQUANTE
                )
            }
        elif renvois:
            fichiers = depot.lire_dossier(ordre.branche, "sessions")
            contenus = planificateur.reviser(fichiers["sessions/plan.yaml"], renvois)
        else:
            contenus = planificateur.plan(
                depot.nom.rsplit("/", 1)[-1],
                exigences,
                planificateur.reponses_du_prompt(ordre.prompt),
                cycle=passe.comportement is Comportement.PLAN_CYCLIQUE,
                non_testable=passe.comportement is Comportement.PLAN_NON_TESTABLE,
            )
        # Un plan complet remplace le précédent : les sessions abandonnées perdent leurs fichiers.
        retires = (
            sorted(
                set(depot.lire_dossier(ordre.branche, "sessions"))
                - {*contenus, "sessions/critique.yaml"}
            )
            if "sessions/plan.yaml" in contenus and not renvois
            else ()
        )
        commit = depot.pousser(
            ordre.branche,
            ordre.agent,
            tuple(sorted(contenus)),
            ordre.passe_id,
            contenus=contenus,
            supprimes=tuple(retires),
        )
        if passe.comportement is not Comportement.PLAN_SANS_PR:
            depot.ouvrir_pr(ordre.branche)
        elif "sessions/plan.yaml" in contenus:
            acces = BesoinHumain(
                categorie="SECRET_OU_ACCES",
                question="Qui ouvre la PR du plan ? Le plan complet est poussé.",
                options=("Le porteur l'ouvre", "Une nouvelle passe l'ouvre"),
                recommandation="Le porteur l'ouvre",
            )
            return self._resultat(
                passe,
                CompteRendu(ordre.type_passe, EtatCompteRendu.BLOQUEE, besoins_humains=(acces,)),
                (commit.sha,),
            )
        return self._resultat(
            passe,
            CompteRendu(
                ordre.type_passe, EtatCompteRendu.TERMINEE, criteres_atteints=("P1", "P2", "P3")
            ),
            (commit.sha,),
        )

    def _recette_finale(self, passe: PasseSimulee) -> ResultatPasse:
        """Recette du produit entier (session 29) : rien n'est poussé, un point de guide par
        session livrée lue dans le prompt."""
        if passe.comportement is Comportement.BLOQUE:
            return self._bloque(passe)
        refus = passe.comportement is Comportement.REFUSEE
        reserves = passe.comportement is Comportement.VALIDEE_AVEC_RESERVES
        defauts = (
            DefautConstate(
                "Défaut simulé du produit entier",
                "lancer le parcours complet",
                "le parcours aboutit",
                "le parcours échoue",
                "bloquant" if refus else "mineur",
            ),
        )
        return self._resultat(
            passe,
            CompteRendu(
                TypePasse.RECETTE_FINALE,
                EtatCompteRendu.TERMINEE,
                verdict=(
                    Verdict.REFUSEE
                    if refus
                    else Verdict.VALIDEE_AVEC_RESERVES
                    if reserves
                    else Verdict.VALIDEE
                ),
                criteres_bloquants_en_echec=1 if refus else 0,
                reserves=("défaut simulé du produit entier",) if reserves else (),
                essais=(EssaiHorsChecklist("parcours complet", "se déroule comme prévu"),),
                defauts=defauts if refus or reserves else (),
                guide=tuple(
                    PointGuide(
                        nom,
                        "la commande affiche « ok »",
                        (numero,),
                        actions=(f"Essayez « {nom} ».",),
                        commandes=(f"python -m produit essai-{numero}",),
                    )
                    for numero, nom in SESSION_LIVREE.findall(passe.ordre.prompt)
                ),
            ),
        )

    def _recette(self, passe: PasseSimulee) -> ResultatPasse:
        ordre, depot = passe.ordre, self.depot
        if passe.comportement is Comportement.BLOQUE:
            return self._bloque(passe)
        fichiers: tuple[str, ...] = (rapport(ordre.session_numero, recette=True),)
        if passe.comportement is Comportement.COMMIT_HORS_RAPPORT:
            fichiers = (*fichiers, f"src/session_{ordre.session_numero}/correctif_recette.py")
        commit = depot.pousser(ordre.branche, ordre.agent, fichiers, ordre.passe_id)
        depot.enregistrer_verdict(ordre.branche)
        if passe.comportement is Comportement.VALIDEE_PUIS_CONFLIT:
            depot.marquer_conflit(ordre.branche)
        if passe.comportement is Comportement.VALIDEE_PUIS_CI_ROUGE:
            depot.branche(ordre.branche).ci_verte = False
        refus = passe.comportement is Comportement.REFUSEE
        reserves = passe.comportement is Comportement.VALIDEE_AVEC_RESERVES
        verdict = (
            Verdict.REFUSEE
            if refus
            else Verdict.VALIDEE_AVEC_RESERVES
            if reserves
            else Verdict.VALIDEE
        )
        return self._resultat(
            passe,
            CompteRendu(
                TypePasse.RECETTE,
                EtatCompteRendu.TERMINEE,
                verdict=verdict,
                criteres_bloquants_en_echec=1 if refus else 0,
                reserves=("réserve simulée : documentation à compléter",) if reserves else (),
                essais=(EssaiHorsChecklist("entrée vide", "refusée avec un message clair"),),
            ),
            (commit.sha,),
        )
