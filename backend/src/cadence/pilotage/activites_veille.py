"""Activités de la veille des modèles (session 32, ADR 0028).

Lecture seule chez les fournisseurs, sans appel facturé : liste publiée par l'API (`cle_api`),
modèles annoncés par la CLI officielle (`abonnement`). La clé est lue ici, au dernier moment, et
ne sort que dans l'en-tête HTTP : ni entrée, ni résultat, ni erreur d'activité ne la portent.

L'état de la liste, les annonces et le retrait des modèles s'écrivent dans une seule
transaction : une activité rejouée retrouve l'état déjà à jour et n'annonce rien de plus.
"""

import asyncio
import logging
import os
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

import httpx
from docker.errors import DockerException
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio import activity
from temporalio.exceptions import ApplicationError

from cadence.adaptateurs.cli_abonnement import AdaptateurCliAbonnement, AnnonceImpossible
from cadence.adaptateurs.interface import AdaptateurAgent
from cadence.adaptateurs.verification_acces import client_vers
from cadence.bac_a_sable.runner import ErreurRunner, OrdreInvalide
from cadence.catalogue.commande import DELAI_S, telecharger
from cadence.catalogue.construction import ADAPTATEURS_ABONNEMENT
from cadence.catalogue.fournisseurs import FournisseurCle
from cadence.catalogue.sources import ListeInvalide, ModeleDecouvert, ReponseRefusee
from cadence.catalogue.usages import Usage, exclus, usages, utilisateurs
from cadence.catalogue.veille import (
    NATURES_MENACE,
    Changement,
    Nature,
    comparer,
    etat_du_json,
    etat_en_json,
    nom_ecarte,
    trouver,
)
from cadence.passerelle.regles import ConfigurationPasserelleInvalide, variable_cle
from cadence.persistance.cles import ACTIF
from cadence.persistance.coffre import Coffre, CoffreIndisponible
from cadence.persistance.fournisseurs import fournisseur_de
from cadence.persistance.modeles import Acces, Agent, AnnonceModele, Evenement, ListeModeles, Projet
from cadence.pilotage.jetons import JetonsDuCoffre
from cadence.pilotage.types import (
    ACTEUR_ORCHESTRATEUR,
    BilanVeille,
    EntreeVeille,
    OrdreVeille,
    SourceVeille,
)
from cadence.pilotage.veille_modeles import TENTATIVES

journal = logging.getLogger(__name__)

AGE_MAX_ANNONCE = timedelta(days=30)
"""Au-delà, une annonce jamais envoyée ne vaut plus un récapitulatif."""

MESSAGES = {
    "INCOMPLETE": "Une des clés de ce fournisseur n'a pas pu lire la liste : aucun retrait n'en "
    "est déduit.",
    "SANS_CLE": "Aucune clé lisible par Cadence : enregistrez-la dans l'accès, puis réessayez.",
    "COFFRE_ILLISIBLE": "La clé est bien enregistrée, mais le worker ne peut pas lire le coffre : "
    "donnez au worker la même valeur de CADENCE_COFFRE_CLE qu'à l'API, puis relancez-le.",
    "CLE_REFUSEE": "Le fournisseur refuse la clé : remplacez-la dans l'accès, puis réessayez.",
    "INJOIGNABLE": "Le fournisseur ne répond pas. Rien n'a changé dans vos modèles ; Cadence "
    "réessaiera demain.",
    "ILLISIBLE": "La liste reçue est vide, tronquée ou illisible. Elle est ignorée : rien n'a "
    "changé dans vos modèles.",
    "NON_PRISE_EN_CHARGE": "Cadence ne sait pas lire la liste des modèles de ce fournisseur.",
}
CLI_ABSENTE = (
    "La CLI officielle de cet abonnement n'est pas configurée sur le worker : "
    "sa liste est inconnue."
)


@dataclass(frozen=True)
class Lecture:
    """Ce qu'une vérification a pu lire : des modèles, sinon la raison."""

    etat: str
    modeles: tuple[ModeleDecouvert, ...] = ()
    message: str | None = None

    @property
    def reussie(self) -> bool:
        return self.etat in ("LUE", "INCOMPLETE")


def echec(etat: str, message: str | None = None) -> Lecture:
    return Lecture(etat, message=message or MESSAGES[etat])


class ActivitesVeille:
    def __init__(
        self,
        fabrique: async_sessionmaker[AsyncSession],
        adaptateurs: Mapping[str, AdaptateurAgent],
        coffre: Coffre | None = None,
        environ: Mapping[str, str] | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        jetons: JetonsDuCoffre | None = None,
    ) -> None:
        self.fabrique = fabrique
        self.jetons = jetons
        self.clis = {
            nom: a for nom, a in adaptateurs.items() if isinstance(a, AdaptateurCliAbonnement)
        }
        self.coffre = coffre
        self.environ = os.environ if environ is None else environ
        self.transport = transport

    @activity.defn(name="sources_a_verifier")
    async def sources_a_verifier(self, entree: EntreeVeille) -> list[SourceVeille]:
        """Fournisseurs des accès déclarés, projets archivés exclus."""
        requete = (
            select(Acces.organisation_id, Acces.fournisseur, Acces.type_acces)
            .join(Projet, Projet.id == Acces.projet_id)
            .where(Projet.archive_le.is_(None), ACTIF)
            .distinct()
            .order_by(Acces.organisation_id, Acces.fournisseur, Acces.type_acces)
        )
        if entree.organisation_id is not None:
            requete = requete.where(Acces.organisation_id == entree.organisation_id)
        async with self.fabrique() as bd:
            return [SourceVeille(*ligne) for ligne in (await bd.execute(requete)).tuples()]

    # --- Lecture chez le fournisseur -------------------------------------------------------

    async def _cle(
        self, bd: AsyncSession, organisation_id: uuid.UUID, u: Usage
    ) -> tuple[str | None, bool]:
        """Clé de l'accès : le coffre, sinon la variable de la passerelle si le worker l'a ; et
        vrai si le coffre a une clé que ce worker ne peut pas lire."""
        illisible = False
        if u.secret_ref_id is not None:
            try:
                if self.coffre is None:
                    illisible = await Coffre.contient(bd, organisation_id, u.secret_ref_id)
                elif cle := await self.coffre.lire(bd, organisation_id, u.secret_ref_id):
                    return cle, False
            except CoffreIndisponible:
                illisible = True
            if illisible:
                journal.warning("Coffre illisible : clé de l'accès %s ignorée", u.acces)
        try:
            cle = self.environ.get(variable_cle(u.cle or u.acces)) or None
        except ConfigurationPasserelleInvalide:
            cle = None
        return cle, illisible and cle is None

    async def _lire_api(self, fournisseur: FournisseurCle, cles: Sequence[str | None]) -> Lecture:
        """Réunion des listes de chaque clé : un modèle affiné n'est visible que de la sienne."""
        lus: dict[str, ModeleDecouvert] = {}
        echecs: list[str] = []

        async def une(cle: str | None) -> Sequence[ModeleDecouvert] | str:
            try:
                return await telecharger(fournisseur, cle, client) or "ILLISIBLE"
            except ReponseRefusee as erreur:
                refus = erreur.code in (httpx.codes.UNAUTHORIZED, httpx.codes.FORBIDDEN)
                return "CLE_REFUSEE" if refus else "INJOIGNABLE"
            except httpx.HTTPError:
                return "INJOIGNABLE"
            except ValueError:  # `ListeInvalide` comprise, et JSON illisible
                return "ILLISIBLE"

        # Ensemble : le délai d'une lecture vaut pour toutes, quel que soit le nombre de clés.
        async with client_vers(fournisseur.libre, DELAI_S, self.transport) as client:
            for lue in await asyncio.gather(*(une(cle) for cle in cles)):
                if isinstance(lue, str):
                    echecs.append(lue)
                    continue
                for modele in lue:
                    lus.setdefault(modele.modele, modele)
        if not lus:
            return echec("INJOIGNABLE" if "INJOIGNABLE" in echecs else echecs[0])
        etat = "INCOMPLETE" if echecs else "LUE"
        return Lecture(etat, tuple(lus.values()), MESSAGES.get(etat))

    async def _lire_cli(self, source: SourceVeille, lecture_id: uuid.UUID) -> Lecture:
        fournisseur = source.fournisseur
        nom = ADAPTATEURS_ABONNEMENT.get(fournisseur)
        if nom is None:
            return echec("NON_PRISE_EN_CHARGE")
        cli = self.clis.get(nom)
        if cli is None:
            return echec("NON_PRISE_EN_CHARGE", CLI_ABSENTE)
        try:
            jeton = None
            if self.jetons is not None:
                async with self.fabrique() as bd:
                    jeton = await self.jetons.du_fournisseur(
                        bd, source.organisation_id, fournisseur
                    )
            return Lecture("LUE", await cli.modeles_annonces(lecture_id, jeton))
        except OrdreInvalide as erreur:
            return echec("INJOIGNABLE", f"Liste non lue : {erreur}.")
        except ListeInvalide:
            return echec("ILLISIBLE")
        except AnnonceImpossible as erreur:
            return echec("INJOIGNABLE", str(erreur))
        except (ErreurRunner, DockerException) as erreur:
            journal.warning("Annonce de %s impossible : %s", nom, type(erreur).__name__)
            return echec(
                "INJOIGNABLE",
                "Le bac à sable n'a pas pu lancer la CLI officielle (occupé, ou image absente). "
                "Rien n'a changé dans vos modèles.",
            )

    async def _lire(self, ordre: OrdreVeille) -> Lecture:
        source = ordre.source
        if source.type_acces == "abonnement":
            return await self._lire_cli(source, ordre.lecture_id)
        async with self.fabrique() as bd:
            fournisseur = await fournisseur_de(bd, source.organisation_id, source.fournisseur)
            if fournisseur is None:
                return echec("NON_PRISE_EN_CHARGE")
            acces = await usages(bd, source.organisation_id, source.fournisseur, source.type_acces)
            reponses = [await self._cle(bd, source.organisation_id, u) for u in acces]
        lues = [cle for cle, _ in reponses]
        coffre_illisible = any(illisible for _, illisible in reponses)
        cles: list[str | None] = [*dict.fromkeys(c for c in lues if c)]
        if not cles:
            if not fournisseur.liste_sans_cle:
                return echec("COFFRE_ILLISIBLE" if coffre_illisible else "SANS_CLE")
            cles = [None]
        lecture = await self._lire_api(fournisseur, cles)
        if lecture.etat == "LUE" and None in lues and not fournisseur.liste_sans_cle:
            message = MESSAGES["COFFRE_ILLISIBLE" if coffre_illisible else "INCOMPLETE"]
            return Lecture("INCOMPLETE", lecture.modeles, message)
        return lecture

    # --- Écriture ---------------------------------------------------------------------------

    @activity.defn(name="verifier_modeles")
    async def verifier_modeles(self, ordre: OrdreVeille) -> BilanVeille:
        """Lit une liste, range ce qui a changé et l'annonce. Une panne passagère est relancée par
        Temporal ; à la dernière tentative, elle est notée et rien d'autre ne change."""
        lecture = await self._lire(ordre)
        if lecture.etat == "INJOIGNABLE" and activity.info().attempt < TENTATIVES:
            raise ApplicationError(
                f"liste de {ordre.source.fournisseur} non lue", type="ListeInjoignable"
            )
        async with self.fabrique() as bd, bd.begin():
            return await self._ranger(bd, ordre, lecture)

    async def _ranger(self, bd: AsyncSession, ordre: OrdreVeille, lecture: Lecture) -> BilanVeille:
        source, instant = ordre.source, ordre.instant
        cle = {
            "organisation_id": source.organisation_id,
            "fournisseur": source.fournisseur,
            "type_acces": source.type_acces,
        }
        await bd.execute(
            insert(ListeModeles)
            .values(**cle, etat=lecture.etat, verifiee_le=instant)
            .on_conflict_do_nothing(index_elements=list(cle))
        )
        # Verrou : une vérification demandée pendant celle du jour attend son tour.
        ligne = (await bd.scalars(select(ListeModeles).filter_by(**cle).with_for_update())).one()
        ligne.etat, ligne.message, ligne.verifiee_le = lecture.etat, lecture.message, instant
        if not lecture.reussie:
            return BilanVeille(lecture.etat)
        acces = await usages(bd, source.organisation_id, source.fournisseur, source.type_acces)
        ecartes = await exclus(bd, source.organisation_id, source.fournisseur, source.type_acces)
        agents = list(await bd.scalars(select(Agent).filter_by(**cle)))
        abonnement = source.type_acces == "abonnement"
        comparaison = comparer(
            etat_du_json(ligne.modeles) if ligne.lue_le is not None else None,
            lecture.modeles,
            instant,
            declares={m for u in acces for m in u.modeles},
            # Un abonnement sert des modèles que sa CLI n'annonce pas : leur absence ne dit rien.
            au_catalogue=() if abonnement else [a.modele for a in agents],
            complete=lecture.etat == "LUE",
            abonnement=abonnement,
        )
        ligne.lue_le = instant
        modeles = etat_en_json(comparaison.etat)
        if modeles != ligne.modeles:
            ligne.modeles = modeles
        if not abonnement:
            for agent in agents:
                suivi = trouver(comparaison.etat, agent.modele)
                retire_le = suivi.retire_le if suivi is not None else None
                if agent.retire_le != retire_le:
                    agent.retire_le = retire_le
        menace = False
        for c in comparaison.changements:
            suivi = comparaison.etat[c.modele]
            # Exclu par le porteur : plus rien à lui en dire, et pas proposé sous un autre nom.
            if c.modele in ecartes or (c.nature is Nature.NOUVEAU and nom_ecarte(suivi, ecartes)):
                continue
            noms = [n for n in suivi.noms if n not in ecartes]
            concernes = utilisateurs(acces, noms)
            menace |= self._annoncer(bd, source, instant, c, concernes)
        return BilanVeille(lecture.etat, len(comparaison.changements), menace)

    @staticmethod
    def _annoncer(
        bd: AsyncSession,
        source: SourceVeille,
        instant: datetime,
        c: Changement,
        concernes: Sequence[Usage],
    ) -> bool:
        """Range l'annonce, et le journal des projets qui utilisent le modèle ; vrai si un
        modèle utilisé est menacé."""
        menace = bool(concernes) and c.nature in NATURES_MENACE
        bd.add(
            AnnonceModele(
                organisation_id=source.organisation_id,
                fournisseur=source.fournisseur,
                type_acces=source.type_acces,
                modele=c.modele,
                nature=c.nature.value,
                donnees={**c.donnees, **({"utilise": True} if concernes else {})},
            )
        )
        for projet_id in dict.fromkeys(u.projet_id for u in concernes):
            bd.add(
                Evenement(
                    organisation_id=source.organisation_id,
                    projet_id=projet_id,
                    type=f"modele.{c.nature.value.lower()}",
                    acteur=ACTEUR_ORCHESTRATEUR,
                    donnees={
                        **c.donnees,
                        "modele": c.modele,
                        "fournisseur": source.fournisseur,
                        "type_acces": source.type_acces,
                        "horodatage": instant.isoformat(),
                    },
                )
            )
        return menace

    @activity.defn(name="projets_a_recapituler")
    async def projets_a_recapituler(self, entree: EntreeVeille) -> list[uuid.UUID]:
        """Projets dont le prochain récapitulatif a une annonce de modèle à porter."""
        requete = (
            select(Acces.projet_id)
            .join(Projet, Projet.id == Acces.projet_id)
            .join(
                AnnonceModele,
                (AnnonceModele.organisation_id == Acces.organisation_id)
                & (AnnonceModele.fournisseur == Acces.fournisseur)
                & (AnnonceModele.type_acces == Acces.type_acces),
            )
            .where(Projet.archive_le.is_(None), ACTIF, *a_recapituler(datetime.now().astimezone()))
            .distinct()
            .order_by(Acces.projet_id)
        )
        if entree.organisation_id is not None:
            requete = requete.where(Acces.organisation_id == entree.organisation_id)
        async with self.fabrique() as bd:
            return list(await bd.scalars(requete))

    def toutes(self) -> list[Callable[..., Any]]:
        return [self.sources_a_verifier, self.verifier_modeles, self.projets_a_recapituler]


# --- Annonces à envoyer (lues par `activites_escalade`) -------------------------------------


def _menace() -> Any:
    return AnnonceModele.nature.in_([n.value for n in NATURES_MENACE]) & (
        AnnonceModele.donnees["utilise"].as_boolean().is_(True)
    )


def a_recapituler(maintenant: datetime) -> tuple[Any, ...]:
    """Annonces en attente d'un récapitulatif : ni envoyées, ni masquées, ni urgentes."""
    return (
        AnnonceModele.envoi_id.is_(None),
        AnnonceModele.masquee_le.is_(None),
        AnnonceModele.cree_le > maintenant - AGE_MAX_ANNONCE,
        _menace().is_not(True),
    )


async def annonces_du_recapitulatif(
    bd: AsyncSession,
    organisation_id: uuid.UUID,
    projet_id: uuid.UUID,
    envoi_id: uuid.UUID,
    maintenant: datetime,
) -> list[AnnonceModele]:
    """Annonces que porte cet envoi. Chacune est réservée par un seul : deux projets chez le même
    fournisseur ne la répètent pas, et un envoi rejoué retrouve les siennes."""
    sources = await bd.execute(
        select(Acces.fournisseur, Acces.type_acces)
        .where(Acces.organisation_id == organisation_id, Acces.projet_id == projet_id, ACTIF)
        .distinct()
    )
    for fournisseur, type_acces in sources.tuples().all():
        await bd.execute(
            update(AnnonceModele)
            .where(
                AnnonceModele.organisation_id == organisation_id,
                AnnonceModele.fournisseur == fournisseur,
                AnnonceModele.type_acces == type_acces,
                *a_recapituler(maintenant),
            )
            .values(envoi_id=envoi_id)
            .execution_options(synchronize_session=False)
        )
    return await _portees(bd, organisation_id, envoi_id)


async def annonces_urgentes(
    bd: AsyncSession, organisation_id: uuid.UUID, envoi_id: uuid.UUID
) -> list[AnnonceModele]:
    """Modèles utilisés qui vont disparaître, réservés par ce courriel."""
    await bd.execute(
        update(AnnonceModele)
        .where(
            AnnonceModele.organisation_id == organisation_id,
            AnnonceModele.envoi_id.is_(None),
            AnnonceModele.masquee_le.is_(None),
            _menace(),
        )
        .values(envoi_id=envoi_id)
        .execution_options(synchronize_session=False)
    )
    return await _portees(bd, organisation_id, envoi_id)


async def _portees(
    bd: AsyncSession, organisation_id: uuid.UUID, envoi_id: uuid.UUID
) -> list[AnnonceModele]:
    return list(
        await bd.scalars(
            select(AnnonceModele)
            .where(
                AnnonceModele.organisation_id == organisation_id,
                AnnonceModele.envoi_id == envoi_id,
            )
            .order_by(AnnonceModele.fournisseur, AnnonceModele.modele, AnnonceModele.id)
        )
    )
