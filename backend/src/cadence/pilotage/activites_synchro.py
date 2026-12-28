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
from cadence.persistance.coffre import Coffre, CoffreIndisponible
from cadence.persistance.fournisseurs import fournisseur_de, grille_de
from cadence.persistance.modeles import Acces, Evenement, Projet, SecretValeur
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
    projet_id: uuid.UUID
    modeles: tuple[ModeleRegle, ...]
    libre: bool
    en_cours: bool
    """Une passe se sert encore de cet accès."""


class ReglageImpossible(Exception):
    """Cet accès ne peut pas être servi ; le message, en français, dit pourquoi."""


async def passe_en_cours(bd: AsyncSession, acces: Acces) -> bool:
    """Une clé de passe de cet accès est ouverte et pas encore révoquée."""
    fin = aliased(Evenement)
    ouverte = await bd.scalar(
        select(Evenement.id)
        .where(
            Evenement.organisation_id == acces.organisation_id,
            Evenement.projet_id == acces.projet_id,
            Evenement.type == EVENEMENT_CLE_OUVERTE,
            Evenement.donnees["acces"].astext == acces.nom,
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
                    select(Acces.id)
                    .where(Acces.service_revision.is_not(None), Acces.type_acces == "cle_api")
                    .order_by(Acces.id)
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
            for acces_id in ids:
                await self._noter_attente(acces_id, INJOIGNABLE)
            return BilanSynchro(a_reprendre=True)
        servis: dict[uuid.UUID, ProjetServi] = {}
        a_reprendre = False
        for acces_id in ids:
            siens = [p for p in poses if p.acces_id == str(acces_id)]
            revision, message = await self._un(passerelle, acces_id, siens)
            if message is not None:
                a_reprendre |= message == INJOIGNABLE
            projet = await self._noter(acces_id, revision, message)
            if projet is not None:
                servis[projet.projet_id] = projet
        return BilanSynchro(tuple(servis.values()), a_reprendre)

    async def _un(
        self, passerelle: Passerelle, acces_id: uuid.UUID, poses: Sequence[ModelePose]
    ) -> tuple[int | None, str | None]:
        """Règle un accès ; rend la révision portée et, en cas d'échec, sa raison."""
        revision: int | None = None
        try:
            async with self.fabrique() as bd:
                acces = await bd.scalar(select(Acces).where(Acces.id == acces_id))
                if acces is None or acces.service_revision is None:
                    return None, None
                revision = acces.service_revision
                voulu = await self._voulu(bd, acces, revision)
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

    async def _voulu(self, bd: AsyncSession, acces: Acces, revision: int) -> _Voulu:
        en_cours = await passe_en_cours(bd, acces)
        if acces.retrait_le is not None:
            return _Voulu(revision, acces.projet_id, (), False, en_cours)
        f = await fournisseur_de(bd, acces.organisation_id, acces.fournisseur)
        if f is None:
            raise ReglageImpossible(INCONNU)
        if f.libre:
            try:
                verifier_adresse(f.api_base or "")
            except AdresseInvalide as erreur:
                raise ReglageImpossible(str(erreur)) from None
        chiffre, cle = await self._cle(bd, acces)
        grille = await grille_de(bd, acces.organisation_id, self.grille, [acces.fournisseur])
        modeles = []
        for modele in sorted(set(acces.modeles)):
            tarif = grille.tarif(acces.fournisseur, modele)
            if tarif is None or not grille.facturable(acces.fournisseur, modele):
                continue  # l'écran le dit : sans tarif, un modèle ne sert pas
            valeurs = parametres(f, modele, tarif_litellm(tarif))
            version = f"{hashlib.sha256(chiffre.encode()).hexdigest()}" + json.dumps(
                valeurs, sort_keys=True
            )
            modeles.append(
                ModeleRegle(
                    id=id_modele(acces.id, modele, version),
                    nom=nom_gere(acces.id, modele),
                    acces_id=str(acces.id),
                    parametres={**valeurs, "api_key": cle},
                    adresse_libre=f.libre,
                )
            )
        return _Voulu(revision, acces.projet_id, tuple(modeles), f.libre, en_cours)

    async def _cle(self, bd: AsyncSession, acces: Acces) -> tuple[str, str]:
        chiffre = await bd.scalar(
            select(SecretValeur.valeur_chiffree).where(
                SecretValeur.organisation_id == acces.organisation_id,
                SecretValeur.secret_ref_id == acces.secret_ref_id,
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

    async def _noter_attente(self, acces_id: uuid.UUID, message: str) -> None:
        async with self.fabrique() as bd, bd.begin():
            await bd.execute(
                update(Acces)
                .where(
                    Acces.id == acces_id,
                    Acces.service_faite.is_distinct_from(Acces.service_revision),
                )
                .values(service_erreur=message)
            )

    async def _noter(
        self, acces_id: uuid.UUID, revision: int | None, message: str | None
    ) -> ProjetServi | None:
        """Écrit l'état de l'accès, sauf s'il a changé entre-temps : le passage suivant, déjà
        demandé, s'en charge. Rend son projet quand cet accès vient d'être servi."""
        if revision is None:
            return None
        async with self.fabrique() as bd, bd.begin():
            acces = await bd.scalar(
                select(Acces)
                .where(Acces.id == acces_id, Acces.service_revision == revision)
                .with_for_update()
            )
            if acces is None:
                return None
            if acces.service_erreur != message:
                acces.service_erreur = message
            if message is not None or acces.service_faite == revision:
                return None
            acces.service_faite = revision
            projet = await bd.get_one(Projet, acces.projet_id)
            return ProjetServi(
                acces.projet_id,
                ReglagesModifies(projet.parallelisme_max, projet.heure_recapitulatif),
            )

    def toutes(self) -> list[Callable[..., Any]]:
        return [self.synchroniser_passerelle]
