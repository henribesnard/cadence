"""Lecture du journal `evenement` par curseur : pages filtrées, export CSV et flux SSE.

**Curseur sans perte.** Un événement est repéré par `(xact, rang)` : transaction d'insertion
(`pg_current_xact_id()`) puis ordre d'insertion. Les deux sont attribués avant la validation
de la transaction, si bien qu'une transaction lente peut devenir visible *après* une plus
récente. On ne lit donc que les événements dont la transaction est plus ancienne que
l'horizon `pg_snapshot_xmin(pg_current_snapshot())` (toutes les transactions antérieures sont
terminées) : au-delà, rien ne peut plus apparaître avant le curseur. C'est la lecture usuelle
d'une table d'événements PostgreSQL en ordre de validation (ADR 0014). Le retard ajouté est
la durée de la plus vieille transaction en cours (quelques millisecondes en pratique).

Les données des événements sont masquées (`notifications.masquage`) avant de sortir.
"""

import csv
import io
import json
import re
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from pydantic import BaseModel
from sqlalchemy import ColumnElement, Select, Text, and_, bindparam, cast, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from cadence.api.schemas import EvenementLu
from cadence.domaine.etats.modele import Etat
from cadence.notifications.masquage import masquer_donnees
from cadence.persistance.modeles import Evenement, Xid8

MOTIF_CURSEUR = re.compile(r"^(?P<xact>[0-9]{1,20})-(?P<rang>[0-9]{1,19})$")
RANG_MAX = 2**63 - 1
COLONNES_CSV = (
    "curseur",
    "cree_le",
    "type",
    "acteur",
    "session_id",
    "passe_id",
    "id",
    "donnees",
)


class CurseurInvalide(ValueError):
    pass


@dataclass(frozen=True, order=True)
class Curseur:
    xact: int
    rang: int

    def __str__(self) -> str:
        return f"{self.xact}-{self.rang}"

    @classmethod
    def lire(cls, texte: str) -> "Curseur":
        correspondance = MOTIF_CURSEUR.match(texte.strip())
        if correspondance is None:
            raise CurseurInvalide("curseur illisible : attendu « transaction-rang »")
        rang = int(correspondance["rang"])
        if rang > RANG_MAX:
            raise CurseurInvalide("curseur illisible : rang hors limites")
        return cls(int(correspondance["xact"]), rang)


@dataclass(frozen=True)
class Filtres:
    types: tuple[str, ...] = ()
    """Types exacts ou préfixes terminés par `*` (ex. `session.*`)."""
    session_id: uuid.UUID | None = None
    acteur: str | None = None
    depuis: datetime | None = None
    jusqua: datetime | None = None
    sans_changement: bool = True
    """Garder les transitions qui ne changent pas l'état affiché (« En recette → En recette ») :
    oui par défaut (API, export, flux), non pour l'écran (RP-41)."""


def _changement_visible() -> ColumnElement[bool]:
    """Une session laissée bloquée par le porteur reste racontée : c'est sa décision."""
    de, vers = Evenement.donnees["de"].astext, Evenement.donnees["vers"].astext
    return or_(
        Evenement.type != "session.transition",
        de.is_(None),
        de != vers,
        de == Etat.BLOQUEE.value,
    )


def _horizon() -> Any:
    return func.pg_snapshot_xmin(func.pg_current_snapshot())


def _requete(
    organisation_id: uuid.UUID, projet_id: uuid.UUID, filtres: Filtres, apres: Curseur | None
) -> Select[Evenement]:
    requete = select(Evenement).where(
        Evenement.organisation_id == organisation_id,
        Evenement.projet_id == projet_id,
        Evenement.xact < _horizon(),
    )
    if apres is not None:
        # Pas de conversion directe entier → xid8 dans PostgreSQL : on passe par le texte.
        xact = cast(bindparam("apres_xact", str(apres.xact), type_=Text), Xid8())
        requete = requete.where(
            or_(
                Evenement.xact > xact,
                and_(Evenement.xact == xact, Evenement.rang > apres.rang),
            )
        )
    if filtres.types:
        conditions = [
            Evenement.type.startswith(t[:-1], autoescape=True)
            if t.endswith("*")
            else Evenement.type == t
            for t in filtres.types
        ]
        requete = requete.where(or_(*conditions))
    if not filtres.sans_changement:
        requete = requete.where(_changement_visible())
    if filtres.session_id is not None:
        requete = requete.where(Evenement.session_id == filtres.session_id)
    if filtres.acteur is not None:
        requete = requete.where(Evenement.acteur == filtres.acteur)
    if filtres.depuis is not None:
        requete = requete.where(Evenement.cree_le >= filtres.depuis)
    if filtres.jusqua is not None:
        requete = requete.where(Evenement.cree_le < filtres.jusqua)
    return requete.order_by(Evenement.xact, Evenement.rang)


def masquer_modele[M: BaseModel](modele: M, secrets: tuple[str, ...]) -> M:
    """Copie de `modele` dont toutes les chaînes sont masquées (défense en profondeur : le
    compte rendu d'une passe et le texte d'une escalade viennent en partie d'un agent)."""
    return type(modele).model_validate(masquer_donnees(modele.model_dump(), secrets))


def lu(evenement: Evenement, secrets: tuple[str, ...] = ()) -> EvenementLu:
    return EvenementLu(
        id=evenement.id,
        curseur=str(Curseur(int(evenement.xact), evenement.rang)),
        projet_id=evenement.projet_id,
        session_id=evenement.session_id,
        passe_id=evenement.passe_id,
        type=evenement.type,
        acteur=evenement.acteur,
        donnees=masquer_donnees(evenement.donnees, secrets),
        cree_le=evenement.cree_le,
    )


async def lire(
    bd: AsyncSession,
    organisation_id: uuid.UUID,
    projet_id: uuid.UUID,
    filtres: Filtres = Filtres(),
    apres: Curseur | None = None,
    limite: int = 200,
    secrets: tuple[str, ...] = (),
) -> list[EvenementLu]:
    """Événements après `apres` (exclu), dans l'ordre du curseur, au plus `limite`."""
    lignes = await bd.scalars(_requete(organisation_id, projet_id, filtres, apres).limit(limite))
    return [lu(e, secrets) for e in lignes]


async def compter(
    bd: AsyncSession, organisation_id: uuid.UUID, projet_id: uuid.UUID, sans_changement: bool
) -> int:
    """Lignes du journal sans aucun filtre."""
    toutes = _requete(organisation_id, projet_id, Filtres(sans_changement=sans_changement), None)
    return int(
        await bd.scalar(select(func.count()).select_from(toutes.order_by(None).subquery())) or 0
    )


async def des_evenements_attendent(
    bd: AsyncSession, organisation_id: uuid.UUID, projet_id: uuid.UUID
) -> bool:
    """Des événements validés sont encore derrière l'horizon : une transaction plus ancienne
    court toujours, même sans rapport (autre projet, autre base). Rien ne préviendra de sa fin."""
    attendent = select(Evenement.id).where(
        Evenement.organisation_id == organisation_id,
        Evenement.projet_id == projet_id,
        Evenement.xact >= _horizon(),
    )
    return bool(await bd.scalar(select(attendent.exists())))


async def position_courante(bd: AsyncSession) -> Curseur:
    """Curseur placé juste avant l'horizon : un flux qui part de là ne rejoue pas l'historique.

    Les quelques événements déjà validés mais au-delà de l'horizon seront diffusés : mieux
    vaut un doublon apparent qu'une perte.
    """
    horizon = await bd.scalar(select(cast(_horizon(), Xid8())))
    return Curseur(max(int(horizon or 0) - 1, 0), RANG_MAX)


def _cellule(valeur: object) -> str:
    """Neutralise les formules de tableur (cellule commençant par =, +, -, @, tabulation)."""
    texte = "" if valeur is None else str(valeur)
    return "'" + texte if texte[:1] in ("=", "+", "-", "@", "\t", "\r") else texte


def en_csv(evenements: Iterable[EvenementLu]) -> str:
    """Export CSV (séparateur `;`, UTF-8 avec BOM pour les tableurs), une ligne par événement."""
    tampon = io.StringIO()
    tampon.write("﻿")
    ecrivain = csv.writer(tampon, delimiter=";", lineterminator="\r\n")
    ecrivain.writerow(COLONNES_CSV)
    for e in evenements:
        ecrivain.writerow(
            _cellule(v)
            for v in (
                e.curseur,
                e.cree_le.isoformat(),
                e.type,
                e.acteur,
                e.session_id,
                e.passe_id,
                e.id,
                json.dumps(e.donnees, ensure_ascii=False, sort_keys=True, default=str),
            )
        )
    return tampon.getvalue()
