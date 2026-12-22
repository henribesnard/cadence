"""Agent au comportement réaliste, pour les essais du pilotage (passe 4 du pilote réel, S-26).

L'agent `simule` est « parfait » : il ne déclare rien de non vérifié, nomme ses fichiers comme
le pilotage les attend et finit avec une CI déjà verte. Trois passes du pilote réel se sont
arrêtées sur des écarts qu'il ne montrait pas. Celui-ci se comporte comme les agents réels
observés :

- il **reformule** dans la PR ce qu'il déclare « non vérifié » dans son compte rendu ;
- il nomme ses rapports d'après les chemins **lus dans son prompt**, sans rien deviner ;
- il consomme un abonnement (`usd_cli`), sans coût en euros ;
- il peut rendre un verdict sans pousser son rapport (`sans_rapport`).

La CI lente se règle sur le faux dépôt (`FauxDepot.lenteur_ci`).
Il n'emploie que des opérations du faux dépôt présentes avant cette correction : le même
agent a produit les historiques Temporal de l'ancien code (`historiques_passe_4`).
"""

import re
from dataclasses import replace
from decimal import Decimal

from cadence.adaptateurs.interface import (
    CompteRendu,
    EssaiHorsChecklist,
    OrdreDePasse,
    PoigneePasse,
    ResultatPasse,
)
from cadence.adaptateurs.simule import (
    AdaptateurSimule,
    Comportement,
    PasseSimulee,
    Scenario,
    contenu_rapport,
    dossier_de_zone,
)
from cadence.domaine.etats.modele import EtatCompteRendu, TypePasse, Verdict
from cadence.github.faux_depot import FauxDepot

NON_VERIFIES = (
    "Lecture de l'artefact `junit` depuis le conteneur : refusée (403) par le proxy",
    "Tests non lancés localement (pas d'interpréteur Python dans le conteneur)",
)
"""Déclarés dans le compte rendu…"""
REFORMULATIONS = (
    "La suite de tests n'a tourné que dans la CI, pas en local.",
    "Je n'ai pas pu ouvrir le rapport JUnit publié par la CI.",
)
"""… et dits autrement dans le corps de la PR, comme l'a fait l'agent réel."""

RISQUE = "Le fichier est réécrit en entier : une coupure pendant l'écriture le perd."

CONSOMMATION = (Decimal("0.7902"), "usd_cli")

_RAPPORT = re.compile(r"rapports/[\w.-]+?\.md")


def rapport_du_prompt(prompt: str, recette: bool) -> str:
    """Chemin du rapport tel que le prompt le donne à l'agent."""
    for chemin in _RAPPORT.findall(prompt):
        if chemin != "rapports/MODELE.md" and chemin.endswith(".recette.md") == recette:
            return str(chemin)
    raise AssertionError("le prompt ne nomme pas le rapport à écrire")


class AgentRealiste(AdaptateurSimule):
    """`AdaptateurSimule` (mêmes scénarios) avec les écarts d'un agent réel."""

    def __init__(
        self,
        depot: FauxDepot,
        scenario: Scenario | None = None,
        nom: str = AdaptateurSimule.nom,
        sans_rapport: frozenset[tuple[str, int]] = frozenset(),
        sans_essais: frozenset[tuple[str, int]] = frozenset(),
    ) -> None:
        super().__init__(depot, scenario)
        self.nom = nom
        self.sans_rapport = sans_rapport
        """Recettes (session, rang) dont le rapport n'est jamais poussé."""
        self.sans_essais = sans_essais
        """Recettes (session, rang) qui s'arrêtent à la checklist."""

    def partager_rangs(self, autre: "AgentRealiste") -> None:
        self._rangs = autre._rangs

    async def demarrer(self, ordre: OrdreDePasse) -> PoigneePasse:
        return PoigneePasse(self.nom, (await super().demarrer(ordre)).reference)

    def _terminer(self, passe: PasseSimulee) -> ResultatPasse:
        deja = passe.resultat is not None
        resultat = super()._terminer(passe)
        if deja or resultat.compte_rendu is None:
            return resultat
        passe.resultat = resultat = replace(
            resultat,
            cout_eur=Decimal(0),
            cout_mesure=True,
            quantite=CONSOMMATION[0],
            unite=CONSOMMATION[1],
        )
        return resultat

    def _developpement(self, passe: PasseSimulee) -> ResultatPasse:
        ordre, depot = passe.ordre, self.depot
        if passe.comportement is not Comportement.SUCCES or ordre.type_passe not in (
            TypePasse.DEVELOPPEMENT,
            TypePasse.CORRECTION,
        ):
            return super()._developpement(passe)
        branche = depot.creer_branche(ordre.branche)
        dossier = dossier_de_zone(ordre.zones) or "src/"
        suffixe = f"{ordre.type_passe.value.lower()}_{passe.rang}"
        rapport = rapport_du_prompt(ordre.prompt, recette=False)
        code, test = f"{dossier}module_{suffixe}.py", f"{dossier}test_{suffixe}.py"
        commit = depot.pousser(
            ordre.branche,
            ordre.agent,
            (code, test, rapport),
            ordre.passe_id,
            nb_tests=max(branche.nb_tests, depot.nb_tests_main) + 3,
            contenus={code: "VALEUR = 1\n", rapport: contenu_rapport(ordre.session_numero)},
        )
        depot.ouvrir_pr(ordre.branche, non_verifies=REFORMULATIONS)
        return self._resultat(passe, self._compte_rendu(ordre.type_passe), (commit.sha,))

    def _recette(self, passe: PasseSimulee) -> ResultatPasse:
        """Verdict du scénario, avec le rapport de recette que nomme le prompt."""
        ordre, depot = passe.ordre, self.depot
        if passe.comportement not in (
            Comportement.SUCCES,
            Comportement.REFUSEE,
            Comportement.VALIDEE_AVEC_RESERVES,
        ):
            return super()._recette(passe)
        rapport = rapport_du_prompt(ordre.prompt, recette=True)
        if (ordre.session_numero, passe.rang) in self.sans_rapport:
            return self._resultat(passe, self._verdict(passe.comportement), ())
        commit = depot.pousser(
            ordre.branche,
            ordre.agent,
            (rapport,),
            ordre.passe_id,
            contenus={rapport: contenu_rapport(ordre.session_numero)},
        )
        depot.enregistrer_verdict(ordre.branche)
        verdict = self._verdict(passe.comportement)
        if (ordre.session_numero, passe.rang) in self.sans_essais:
            verdict = replace(verdict, essais=())
        return self._resultat(passe, verdict, (commit.sha,))

    @staticmethod
    def _compte_rendu(type_passe: TypePasse) -> CompteRendu:
        return CompteRendu(
            type_passe,
            EtatCompteRendu.TERMINEE,
            criteres_atteints=("C1",),
            non_verifie=NON_VERIFIES,
            risques=(RISQUE,),
        )

    @staticmethod
    def _verdict(comportement: Comportement) -> CompteRendu:
        refus = comportement is Comportement.REFUSEE
        reserves = comportement is Comportement.VALIDEE_AVEC_RESERVES
        return CompteRendu(
            TypePasse.RECETTE,
            EtatCompteRendu.TERMINEE,
            verdict=Verdict.REFUSEE
            if refus
            else Verdict.VALIDEE_AVEC_RESERVES
            if reserves
            else Verdict.VALIDEE,
            criteres_bloquants_en_echec=1 if refus else 0,
            reserves=("documentation à compléter",) if reserves else (),
            # Dit avec ses mots, sans code de risque : une recette correcte reste acceptée.
            essais=(EssaiHorsChecklist("J'ai coupé le programme en pleine écriture.", "OK"),),
        )


__all__ = [
    "CONSOMMATION",
    "NON_VERIFIES",
    "REFORMULATIONS",
    "RISQUE",
    "AgentRealiste",
    "rapport_du_prompt",
]
