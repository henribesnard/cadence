"""Activité `choisir_modele` : catalogue, budget et règle de sélection (session 21).

Lit en base ce que la règle pure `domaine.selection.choisir_modele` doit connaître : le
catalogue des modèles de l'organisation (table `agent`), la complexité et le modèle imposé
de la session, et l'état du budget du projet (plafonds, dépenses, coûts des passes, quotas
épuisés), lu par `ActivitesBudget.lire` (session 08). La décision est du code pur ; ce
module ne fait que l'alimenter. Le résultat est consigné dans l'historique de Temporal.

Quand **tous** les candidats ne sont écartés que par le budget ou un quota, la règle est
rejouée sans cette contrainte : la session garde un modèle prévu et c'est la garde RG-07 du
projet, avec son escalade Budget (session 08), qui retient la passe jusqu'au retour du
budget. On évite ainsi deux escalades pour la même cause, et la reprise reste automatique.
Hors session (planification, vérification finale), le workflow attend lui-même la reprise
dite par `ChoixModele.attente` (`attente_acces`).
"""

import uuid
from collections.abc import Container, Sequence
from dataclasses import replace
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio import activity

from cadence.catalogue.construction import modele_d_un_autre_editeur
from cadence.catalogue.equivalences import noms_du_modele
from cadence.catalogue.evaluation import evaluation_du_json
from cadence.catalogue.listes import equivalences_de
from cadence.catalogue.niveaux import actualiser_niveaux
from cadence.domaine.budgets import Acces as AccesBudget
from cadence.domaine.budgets import (
    Enveloppe,
    GrilleTarifaire,
    TypeAcces,
    blocage,
    enveloppes,
    enveloppes_bloquantes,
    premier_libere,
    texte_blocage,
)
from cadence.domaine.etats.modele import TypePasse
from cadence.domaine.selection import (
    AucunCandidat,
    Choix,
    ContexteBudget,
    DemandeChoix,
    ModeleCatalogue,
    Role,
    choisir_modele,
    options_du_projet,
    role_de,
    texte_aucun_candidat,
)
from cadence.passerelle.client import Passerelle, lire_servis
from cadence.persistance.cles import ACTIF
from cadence.persistance.fournisseurs import grille_de, nom_servi
from cadence.persistance.modeles import Acces, Agent, Projet, Session
from cadence.pilotage.activites_budget import ActivitesBudget, DonneesBudget
from cadence.pilotage.commandes import empreinte_reglages, projet_archive, projet_arrete
from cadence.pilotage.regles import catalogue_simule
from cadence.pilotage.types import (
    ADAPTATEUR_SIMULE,
    AttenteAcces,
    ChoixModele,
    DemandeSelection,
    EcartModele,
)

ROLES_ADAPTATEUR: dict[str, frozenset[Role]] = {
    "moteur_neutre": frozenset(Role),
    "claude_code": frozenset(Role),
    "vibe": frozenset({Role.DEVELOPPEMENT, Role.RECETTE}),
}
"""Rôles visés par chaque adaptateur (`spec` § 3.5, tableau des adaptateurs)."""


def niveaux_du_json(valeurs: dict[str, Any]) -> dict[Role, int]:
    """`agent.niveau_par_role` ({"developpement": 2, ...}, casse indifférente) ; rôle ou
    valeur inconnus ignorés."""
    niveaux: dict[Role, int] = {}
    for cle, valeur in valeurs.items():
        role = str(cle).upper()
        if role in Role.__members__ and isinstance(valeur, int) and not isinstance(valeur, bool):
            niveaux[Role(role)] = valeur
    return niveaux


def entree_catalogue(agent: Agent, grille: GrilleTarifaire | None = None) -> ModeleCatalogue:
    """`grille` : tarifs que la passerelle applique, ou `None` sans passerelle."""
    return ModeleCatalogue(
        nom=agent.modele,
        adaptateur=agent.adaptateur,
        fournisseur=agent.fournisseur,
        # Adaptateur inconnu : aucun rôle (écarté pour son rôle), jamais tous (R3, #34).
        roles=ROLES_ADAPTATEUR.get(agent.adaptateur, frozenset()),
        niveaux=niveaux_du_json(dict(agent.niveau_par_role or {})),
        taux_validation=(
            Decimal(agent.taux_validation) if agent.taux_validation is not None else None
        ),
        contexte_max=agent.contexte_max,
        appel_outils=agent.appel_outils,
        exclu=agent.exclu,
        retire_le=agent.retire_le.date() if agent.retire_le is not None else None,
        sans_tarif=(
            grille is not None
            and agent.type_acces == "cle_api"
            and not grille.facturable(agent.fournisseur, agent.modele)
        ),
        evalue=bool(evaluation_du_json(agent.niveau_par_role)),
        type_acces=TypeAcces(agent.type_acces),
    )


def a_l_essai(agent: Agent) -> bool:
    """Ajouté par le porteur, jamais évalué et sans une seule session validée."""
    return (
        agent.ajoute_le is not None
        and not evaluation_du_json(agent.niveau_par_role)
        and not agent.taux_validation
    )


def attente_d_un_acces(
    choix: Choix, liste: Sequence[Enveloppe], fuseau: ZoneInfo
) -> AttenteAcces | None:
    """Quand le premier des candidats, tous arrêtés, pourra partir."""
    blocages = (
        blocage(liste, c.acces, c.estimation.montant_eur, c.modele) for c in choix.candidats
    )
    limites = {
        e.cle_sans_periode
        for c in choix.candidats
        for e in enveloppes_bloquantes(liste, c.acces, c.estimation.montant_eur, c.modele)
    }
    premier = premier_libere(b for b in blocages if b is not None)
    if premier is None:  # pragma: no cover (appelé quand tous sont arrêtés)
        return None
    return AttenteAcces(
        acces=premier.enveloppe.acces,
        motif=premier.enveloppe.libelle,
        texte=texte_blocage(premier, fuseau),
        reprise=premier.reprise,
        porteur=premier.porteur,
        limites=tuple(sorted(limites)),
    )


def resultat(
    choix: Choix | AucunCandidat, numero: str, attente: AttenteAcces | None = None
) -> ChoixModele:
    ecartes = tuple(EcartModele(e.modele, e.motif.value, e.detail) for e in choix.ecartes)
    if isinstance(choix, AucunCandidat):
        return ChoixModele(
            modele=None,
            complexite=choix.complexite,
            justification=f"Aucun modèle disponible : {choix.raison}.",
            ecartes=ecartes,
            escalade=texte_aucun_candidat(choix, numero),
            remedes=() if numero else options_du_projet(choix),
        )
    justification = choix.justification
    if attente is not None:
        justification += (
            "\nBudget ou quota insuffisant pour tous les candidats : la passe attend. "
            + attente.texte
        )
    return ChoixModele(
        modele=choix.retenu.modele,
        adaptateur=choix.retenu.adaptateur,
        acces=choix.retenu.acces,
        complexite=choix.complexite,
        justification=justification,
        candidats=tuple(c.modele for c in choix.candidats),
        ecartes=ecartes,
        en_attente_budget=attente is not None,
        attente=attente,
        autres_noms=tuple(sorted(choix.retenu.autres_noms)),
    )


class ActivitesSelection:
    def __init__(
        self,
        fabrique: async_sessionmaker[AsyncSession],
        grille: GrilleTarifaire,
        budget: ActivitesBudget,
        passerelle: bool = False,
        client: Passerelle | None = None,
    ) -> None:
        self.fabrique = fabrique
        self.grille = grille
        self.passerelle = passerelle
        self.client = client
        self._derniers_servis: Container[str] | None = None
        self.budget = budget
        budget.selection = self

    async def lire_servis(self, acces: Sequence[AccesBudget]) -> Container[str] | None:
        """Modèles que la passerelle sert, constatés auprès d'elle ; `None` : inconnu.

        Injoignable un instant, sa dernière réponse vaut encore ; sans réponse depuis le démarrage
        du worker, aucun modèle n'est écarté et `ouvrir_cle_passe` vérifie avant de lancer."""
        if self.client is None or all(a.type_acces is not TypeAcces.CLE_API for a in acces):
            return None
        servis = await lire_servis(self.client)
        if servis is not None:
            self._derniers_servis = servis
        return self._derniers_servis

    @staticmethod
    async def _en_attente_de_la_passerelle(
        bd: AsyncSession, demande: DemandeSelection, servis: Container[str] | None
    ) -> frozenset[str]:
        """Modèles des clés d'API du projet que la passerelle dit ne pas servir."""
        if servis is None:
            return frozenset()
        acces = await bd.scalars(
            select(Acces).where(
                Acces.organisation_id == demande.organisation_id,
                Acces.projet_id == demande.projet_id,
                Acces.type_acces == "cle_api",
                ACTIF,
            )
        )
        return frozenset(
            m
            for a in acces
            for m in a.modeles
            if (nom := nom_servi(a, m)) is None or nom not in servis
        )

    async def _catalogue_et_session(
        self, demande: DemandeSelection, servis: Container[str] | None
    ) -> tuple[tuple[ModeleCatalogue, ...], int, str | None, bool]:
        org = demande.organisation_id
        async with self.fabrique() as bd:
            # Relu à chaque choix : une révocation dans Réglages vaut dès la passe suivante.
            accepte_le = await bd.scalar(
                select(Projet.niveau_inferieur_accepte_le).where(
                    Projet.organisation_id == org, Projet.id == demande.projet_id
                )
            )
            niveau_projet = accepte_le is not None
            session = await bd.scalar(
                select(Session).where(
                    Session.organisation_id == org,
                    Session.projet_id == demande.projet_id,
                    Session.numero == demande.session_numero,
                )
            )
            complexite = session.complexite if session is not None else 1
            impose: str | None = None
            if session is not None and session.modele_impose is not None:
                agent = await bd.scalar(
                    select(Agent).where(
                        Agent.organisation_id == org, Agent.id == session.modele_impose
                    )
                )
                impose = agent.modele if agent is not None else None
            if demande.adaptateur_projet == ADAPTATEUR_SIMULE:
                return catalogue_simule(), complexite, impose, niveau_projet
            # Catalogue réel : une ligne `simule` (jeu de démonstration) n'en fait pas partie.
            # Elle échapperait au contrôle d'accès et de budget (`ADAPTATEURS_SANS_ACCES`) et
            # écrirait dans un faux dépôt (R1 de la recette #34). Les agents simulés ne
            # viennent que d'un choix explicite (`ADAPTATEUR_SIMULE`, ci-dessus).
            agents = await bd.scalars(
                select(Agent)
                .where(Agent.organisation_id == org, Agent.adaptateur != ADAPTATEUR_SIMULE)
                .order_by(Agent.modele)
            )
            grille = await grille_de(bd, org, self.grille) if self.passerelle else None
            attendus = await self._en_attente_de_la_passerelle(bd, demande, servis)
            listes = await equivalences_de(bd, org)
            catalogue = tuple(
                replace(
                    entree_catalogue(a, grille),
                    hors_passerelle=a.type_acces == "cle_api" and a.modele in attendus,
                    a_l_essai=a_l_essai(a),
                    autres_noms=noms_du_modele(
                        a.modele, (li for (f, _), li in listes.items() if f == a.fournisseur)
                    )
                    - {a.modele},
                    apres_accord_projet=(
                        a_l_essai(a)
                        and a.ajoute_le is not None
                        and accepte_le is not None
                        and a.ajoute_le > accepte_le
                    ),
                )
                for a in agents
                # Rattaché par erreur à un autre éditeur que le sien : jamais proposé.
                if not modele_d_un_autre_editeur(a.fournisseur, a.modele)
            )
            return catalogue, complexite, impose, niveau_projet

    @activity.defn(name="choisir_modele")
    async def choisir_modele(self, demande: DemandeSelection) -> ChoixModele:
        """Choix au lancement d'une passe : budget relu à l'instant du choix."""
        async with self.fabrique() as bd:  # avant la lecture : un changement ensuite se verra
            empreinte = await empreinte_reglages(bd, demande.projet_id)
        donnees = await self.budget.lire(
            demande.organisation_id, demande.projet_id, demande.instant
        )
        liste = enveloppes(
            donnees.plafonds,
            donnees.depenses,
            demande.instant,
            ZoneInfo(demande.fuseau),
            donnees.signalements,
            donnees.releves,
        )
        servis = await self.lire_servis(donnees.plafonds.acces)
        choix = await self.prevoir(demande, donnees, liste, servis)
        async with self.fabrique() as bd:
            return replace(
                choix,
                projet_arrete=await projet_arrete(bd, demande.projet_id),
                projet_archive=await projet_archive(bd, demande.projet_id),
                empreinte_reglages=empreinte if choix.attente is not None else "",
            )

    async def prevoir(
        self,
        demande: DemandeSelection,
        donnees: DonneesBudget,
        liste: Sequence[Enveloppe],
        servis: Container[str] | None = None,
    ) -> ChoixModele:
        """Choix d'après un état du budget déjà lu (aussi utilisé par `etat_budget` pour le
        modèle prévu de chaque session, sans seconde lecture du budget)."""
        catalogue, complexite, impose, niveau_projet = await self._catalogue_et_session(
            demande, servis
        )
        contexte_session = demande.contexte
        demande_choix = DemandeChoix(
            role=role_de(demande.type_passe),
            complexite=complexite,
            # La planification n'est pas une passe de session (`DemandeChoix.type_passe`).
            type_passe={
                TypePasse.PLANIFICATION: None,
                # Estimée comme une recette de session : même travail, mêmes modèles.
                TypePasse.RECETTE_FINALE: TypePasse.RECETTE,
            }.get(demande.type_passe, demande.type_passe),
            recettes_refusees=contexte_session.recettes_refusees,
            echecs_consecutifs=contexte_session.echecs_consecutifs,
            impose=impose,
            developpeurs=frozenset(contexte_session.developpeurs),
            memes_modeles=frozenset(contexte_session.memes_modeles),
            precedent=contexte_session.precedent,
            changer=contexte_session.changer,
            niveau_inferieur_accepte=contexte_session.niveau_inferieur_accepte,
            niveau_inferieur_projet=niveau_projet,
            finale=demande.type_passe is TypePasse.RECETTE_FINALE,
            essai_accepte=contexte_session.essai_accepte,
        )
        contexte = ContexteBudget(
            acces=donnees.plafonds.acces,
            enveloppes=tuple(liste),
            historique=tuple(donnees.historique),
            grille=self.grille,
        )
        choix = choisir_modele(demande_choix, catalogue, contexte)
        if isinstance(choix, AucunCandidat) and choix.budget:
            sans_budget = ContexteBudget(
                acces=contexte.acces, historique=contexte.historique, grille=self.grille
            )
            repli = choisir_modele(demande_choix, catalogue, sans_budget)
            if isinstance(repli, Choix):
                attente = attente_d_un_acces(repli, liste, ZoneInfo(demande.fuseau))
                return resultat(repli, demande.session_numero, attente)
        return resultat(choix, demande.session_numero)

    @activity.defn(name="actualiser_niveaux")
    async def actualiser_niveaux(self, organisation_id: uuid.UUID) -> int:
        """Mise à jour continue des niveaux par les résultats réels (après un verdict)."""
        async with self.fabrique() as bd, bd.begin():
            return await actualiser_niveaux(bd, organisation_id)

    def toutes(self) -> list[Any]:
        return [self.choisir_modele, self.actualiser_niveaux]


__all__ = ["ActivitesSelection", "entree_catalogue", "niveaux_du_json"]
