"""Activité `synchroniser_passerelle` : porte dans LiteLLM les clés réglées par Cadence (S-34).

La base de Cadence fait foi : accès, clés du coffre et tarifs confirmés. Chaque passage compare ce
que la passerelle connaît à ce qui est voulu, et ne pose que les différences : le rejouer ne change
rien, et une passerelle repartie de zéro est remplie de nouveau. Les accès se règlent un par un :
l'échec de l'un s'écrit sur sa ligne et n'arrête pas les autres.

La clé est lue dans le coffre ici, au dernier moment, et ne va que dans la demande à la passerelle :
ni l'entrée, ni le résultat, ni une erreur de l'activité ne la portent.

Un modèle ôté (clé retirée, modèle retiré de l'accès) reste dans la passerelle tant qu'une passe en
cours s'en sert, mais n'est plus choisi. Choix : `docs/adr/0030-fournisseurs-par-cle-d-api.md`.
"""

import hashlib
import json
import logging
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import exists, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import aliased
from temporalio import activity

from cadence.catalogue.fournisseurs import FournisseurCle
from cadence.domaine.budgets import GrilleTarifaire
from cadence.passerelle.client import (
    PASSERELLE_A_METTRE_A_JOUR,
    ErreurPasserelle,
    ModelePose,
    ModeleRegle,
    Passerelle,
    PasserelleIndisponible,
)
from cadence.passerelle.regles import id_modele, nom_gere, tarif_litellm
from cadence.passerelle.sortie_sure import AdresseInvalide, sceller, verifier_adresse
from cadence.persistance.cles import modeles_de, projets_de
from cadence.persistance.coffre import Coffre, CoffreIndisponible
from cadence.persistance.fournisseurs import fournisseur_de, grille_de
from cadence.persistance.modeles import Acces, CleAcces, Evenement, SecretValeur
from cadence.pilotage.activites_passerelle import EVENEMENT_CLE_OUVERTE, EVENEMENT_CLE_REVOQUEE
from cadence.pilotage.types import BilanSynchro, ProjetServi, ReglagesModifies

journal = logging.getLogger(__name__)

VERROU = 0x5EC0_0034
"""Verrou consultatif : un seul passage à la fois, même après la reprise d'une activité."""

AGE_MAX_CLE = timedelta(days=2)
"""Une clé de passe plus ancienne a expiré, même si sa révocation n'a pas pu être consignée."""

COFFRE_ILLISIBLE = (
    "La clé est enregistrée, mais le worker ne peut pas lire le coffre : donnez-lui la même valeur "
    "de CADENCE_COFFRE_CLE qu'à l'API, puis relancez-le."
)
SANS_CLE = "Aucune clé enregistrée : ajoutez-la à cet accès."
INCONNU = "Cadence ne connaît pas ce fournisseur : ajoutez un nouvel accès depuis la liste."
INJOIGNABLE = "La passerelle du serveur ne répond pas. Cadence réessaie d'elle-même."


@dataclass(frozen=True)
class _Voulu:
    revision: int
    modeles: tuple[ModeleRegle, ...]
    libre: bool
    en_cours: bool
    """Une passe se sert encore de cet accès."""


class ReglageImpossible(Exception):
    """Cet accès ne peut pas être servi ; le message, en français, dit pourquoi."""


async def passe_en_cours(bd: AsyncSession, cle: CleAcces) -> bool:
    """Une clé de passe est ouverte avec cette clé, dans l'un de ses projets, et pas encore
    révoquée. Un accès retiré d'un projet compte : sa dernière passe peut tourner encore."""
    fin = aliased(Evenement)
    acces = exists().where(
        Acces.cle_id == cle.id,
        Acces.projet_id == Evenement.projet_id,
        Acces.nom == Evenement.donnees["acces"].astext,
    )
    ouverte = await bd.scalar(
        select(Evenement.id)
        .where(
            Evenement.organisation_id == cle.organisation_id,
            Evenement.type == EVENEMENT_CLE_OUVERTE,
            acces,
            Evenement.cree_le > datetime.now(UTC) - AGE_MAX_CLE,
            ~exists().where(
                fin.projet_id == Evenement.projet_id,
                fin.passe_id == Evenement.passe_id,
                fin.type == EVENEMENT_CLE_REVOQUEE,
            ),
        )
        .limit(1)
    )
    return ouverte is not None


def parametres(f: FournisseurCle, modele: str, tarif: dict[str, float]) -> dict[str, Any]:
    """Paramètres LiteLLM d'un modèle, sans sa clé."""
    valeurs: dict[str, Any] = {"model": f"{f.prefixe}/{modele}", **tarif}
    if f.libre:
        # La garde de sortie ne sert que la conversation : LiteLLM y ramène le reste.
        valeurs |= {
            "api_base": sceller(f.api_base or ""),
            "use_chat_completions_api": True,
            # Sans cela, LiteLLM refuse le choix d'outil d'OpenHands quand le nom contient « gpt-5 »
            # sans être dans ses listes (RL-38). Les autres réglages y sont acceptés.
            "allowed_openai_params": ["tools", "tool_choice"],
        }
    elif f.api_base is not None:
        valeurs["api_base"] = f.api_base
    return valeurs


class ActivitesSynchro:
    def __init__(
        self,
        fabrique: async_sessionmaker[AsyncSession],
        grille: GrilleTarifaire,
        passerelle: Passerelle | None = None,
        coffre: Coffre | None = None,
    ) -> None:
        self.fabrique = fabrique
        self.grille = grille
        self.passerelle = passerelle
        self.coffre = coffre

    @activity.defn(name="synchroniser_passerelle")
    async def synchroniser_passerelle(self) -> BilanSynchro:
        async with self.fabrique() as bd:
            ids = list(
                await bd.scalars(
                    select(CleAcces.id)
                    .where(CleAcces.service_revision.is_not(None), CleAcces.type_acces == "cle_api")
                    .order_by(CleAcces.id)
                )
            )
        if self.passerelle is None:
            return BilanSynchro()
        try:
            # Avant tout réglage, accès par fichier compris : les clés émises par une version
            # précédente ouvraient plus que la conversation.
            await self.passerelle.restreindre_cles()
        except PasserelleIndisponible:
            if not ids:
                return BilanSynchro(a_reprendre=True)
        except ErreurPasserelle as erreur:
            journal.warning("Clés de passe non restreintes : %s", erreur)
        if not ids:
            return BilanSynchro()
        async with self.fabrique() as verrou, verrou.begin():
            await verrou.execute(select(func.pg_advisory_xact_lock(VERROU)))
            return await self._tous(self.passerelle, ids)

    async def _tous(self, passerelle: Passerelle, ids: Sequence[uuid.UUID]) -> BilanSynchro:
        try:
            poses = await passerelle.modeles_poses()
        except (PasserelleIndisponible, ErreurPasserelle) as erreur:
            journal.warning("Passerelle non réglée : %s", erreur)
            for cle_id in ids:
                await self._noter_attente(cle_id, INJOIGNABLE)
            return BilanSynchro(a_reprendre=True)
        servis: dict[uuid.UUID, ProjetServi] = {}
        a_reprendre = False
        for cle_id in ids:
            siens = [p for p in poses if p.acces_id == str(cle_id)]
            revision, message = await self._un(passerelle, cle_id, siens)
            if message is not None:
                a_reprendre |= message == INJOIGNABLE
            for projet in await self._noter(cle_id, revision, message):
                servis[projet.projet_id] = projet
        return BilanSynchro(tuple(servis.values()), a_reprendre)

    async def _un(
        self, passerelle: Passerelle, cle_id: uuid.UUID, poses: Sequence[ModelePose]
    ) -> tuple[int | None, str | None]:
        """Règle une clé ; rend la révision portée et, en cas d'échec, sa raison."""
        revision: int | None = None
        try:
            async with self.fabrique() as bd:
                cle = await bd.get(CleAcces, cle_id)
                if cle is None or cle.service_revision is None:
                    return None, None
                revision = cle.service_revision
                voulu = await self._voulu(bd, cle, revision)
            if voulu.libre and voulu.modeles and not await passerelle.garde_active():
                # Même déjà en service, même si une passe s'en sert : sans garde, il ne sert plus.
                for p in poses:
                    await passerelle.oter_modele(p.id)
                raise ReglageImpossible(PASSERELLE_A_METTRE_A_JOUR)
            presents = {p.id for p in poses}
            for modele in voulu.modeles:
                if modele.id not in presents:
                    await passerelle.poser_modele(modele)
            ids, noms = {m.id for m in voulu.modeles}, {m.nom for m in voulu.modeles}
            for p in poses:
                # Remplacé par un autre réglage du même modèle : ôté aussitôt, le nouveau sert déjà.
                if p.id not in ids and (p.nom in noms or not voulu.en_cours):
                    await passerelle.oter_modele(p.id)
        except ReglageImpossible as erreur:
            return revision, str(erreur)
        except PasserelleIndisponible:
            return revision, INJOIGNABLE
        except ErreurPasserelle as erreur:
            return revision, str(erreur)
        return revision, None

    async def _voulu(self, bd: AsyncSession, cle: CleAcces, revision: int) -> _Voulu:
        en_cours = await passe_en_cours(bd, cle)
        servis = await modeles_de(bd, cle.id)
        # Révoquée, ou retirée de tous ses projets : la passerelle n'a plus à la connaître.
        if cle.retrait_le is not None or not servis:
            return _Voulu(revision, (), False, en_cours)
        f = await fournisseur_de(bd, cle.organisation_id, cle.fournisseur)
        if f is None:
            raise ReglageImpossible(INCONNU)
        if f.libre:
            try:
                verifier_adresse(f.api_base or "")
            except AdresseInvalide as erreur:
                raise ReglageImpossible(str(erreur)) from None
        chiffre, valeur = await self._cle(bd, cle)
        grille = await grille_de(bd, cle.organisation_id, self.grille, [cle.fournisseur])
        modeles = []
        for modele in servis:
            tarif = grille.tarif(cle.fournisseur, modele)
            if tarif is None or not grille.facturable(cle.fournisseur, modele):
                continue  # l'écran le dit : sans tarif, un modèle ne sert pas
            valeurs = parametres(f, modele, tarif_litellm(tarif))
            version = f"{hashlib.sha256(chiffre.encode()).hexdigest()}" + json.dumps(
                valeurs, sort_keys=True
            )
            modeles.append(
                ModeleRegle(
                    id=id_modele(cle.id, modele, version),
                    nom=nom_gere(cle.id, modele),
                    acces_id=str(cle.id),
                    parametres={**valeurs, "api_key": valeur},
                    adresse_libre=f.libre,
                )
            )
        return _Voulu(revision, tuple(modeles), f.libre, en_cours)

    async def _cle(self, bd: AsyncSession, cle: CleAcces) -> tuple[str, str]:
        chiffre = await bd.scalar(
            select(SecretValeur.valeur_chiffree).where(
                SecretValeur.organisation_id == cle.organisation_id,
                SecretValeur.secret_ref_id == cle.secret_ref_id,
            )
        )
        if chiffre is None:
            raise ReglageImpossible(SANS_CLE)
        if self.coffre is None:
            raise ReglageImpossible(COFFRE_ILLISIBLE)
        try:
            return chiffre, self.coffre.dechiffrer(chiffre)
        except CoffreIndisponible:
            raise ReglageImpossible(COFFRE_ILLISIBLE) from None

    async def _noter_attente(self, cle_id: uuid.UUID, message: str) -> None:
        async with self.fabrique() as bd, bd.begin():
            await bd.execute(
                update(CleAcces)
                .where(
                    CleAcces.id == cle_id,
                    CleAcces.service_faite.is_distinct_from(CleAcces.service_revision),
                )
                .values(service_erreur=message)
            )

    async def _noter(
        self, cle_id: uuid.UUID, revision: int | None, message: str | None
    ) -> list[ProjetServi]:
        """Écrit l'état de la clé, sauf s'il a changé entre-temps : le passage suivant, déjà
        demandé, s'en charge. Rend ses projets quand elle vient d'être servie."""
        if revision is None:
            return []
        async with self.fabrique() as bd, bd.begin():
            cle = await bd.scalar(
                select(CleAcces)
                .where(CleAcces.id == cle_id, CleAcces.service_revision == revision)
                .with_for_update()
            )
            if cle is None:
                return []
            if cle.service_erreur != message:
                cle.service_erreur = message
            if message is not None or cle.service_faite == revision:
                return []
            cle.service_faite = revision
            siens = (await projets_de(bd, cle.organisation_id, [cle.id])).get(cle.id, [])
            return [
                ProjetServi(
                    p.projet.id,
                    ReglagesModifies(p.projet.parallelisme_max, p.projet.heure_recapitulatif),
                )
                for p in siens
            ]

    def toutes(self) -> list[Callable[..., Any]]:
        return [self.synchroniser_passerelle]
