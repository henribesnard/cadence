"""Écran « Serveur » (ADR 0035) : voir, entretenir et lire les journaux, administrateurs seulement.

Chaque action est une demande prise dans une liste fermée, que le serveur contrôle et exécute
lui-même. Celles qui changent la version redemandent le code à 6 chiffres.
"""

import asyncio
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Literal

import httpx
from fastapi import APIRouter, HTTPException, status
from fastapi import Path as DansLeChemin
from pydantic import BaseModel, Field
from sqlalchemy import select

from cadence.api.contexte import AdminDep, Connecte, Contexte, CtxDep, auditer_seul
from cadence.api.routes.authentification import confirmer_par_code
from cadence.api.schemas import CodeSaisi
from cadence.api.serveur import (
    Releve,
    ServeurMuet,
    ServeurRefuse,
    date_de,
    demander,
    historique,
    relever,
)
from cadence.gestion_serveur import LIRE, borner, masquer_journaux
from cadence.mesures_serveur import PROMETHEUS, analyser
from cadence.persistance.coffre import CoffreIndisponible
from cadence.persistance.modeles import SecretValeur

routeur = APIRouter(prefix="/serveur", tags=["serveur"])

Action = Literal[
    "mettre-a-jour",
    "revenir",
    "reprendre",
    "annuler",
    "sauvegarder",
    "essayer-restauration",
    "essayer-courriel",
]
Service = Literal[
    "api",
    "worker",
    "web",
    "caddy",
    "postgres",
    "temporal",
    "temporal-ui",
    "passerelle-llm",
    "passerelle-tls",
    "prometheus",
    "alertmanager",
    "node-exporter",
]
Resultat = Literal["en-cours", "reussie", "echouee", "interrompue"]
AVEC_CODE: frozenset[str] = frozenset({"mettre-a-jour", "revenir", "reprendre", "annuler"})

NON_GERE = HTTPException(status.HTTP_404_NOT_FOUND, "Il n'y a pas de serveur à gérer ici.")
MUET = (
    "Le serveur n'a pas répondu. Rafraîchissez dans une minute ; si rien n'a changé, réessayez ou "
    "lancez « sudo cadence etat » sur le serveur."
)
INDISPONIBLE = "Les mesures du serveur ne répondent pas."


class ServiceServeur(BaseModel):
    nom: str
    en_marche: bool


class ActionServeur(BaseModel):
    id: str
    action: str
    demandeur: str
    debut: datetime | None
    etape: str | None = Field(default=None, description="Ce que le serveur fait en ce moment.")
    detail: str | None = None
    fin: datetime | None = None
    resultat: Resultat
    message: str | None = None


class SauvegardeLue(BaseModel):
    reglee: bool
    cle_gardee: bool = Field(description="Le porteur a prouvé avoir la clé hors du serveur.")
    reussie_le: datetime | None
    echec: bool
    restauration_reussie_le: datetime | None
    restauration_echec: bool


class ServeurLu(BaseModel):
    gere: bool = Field(description="Faux sur un poste : aucun serveur à gérer.")
    horloge: datetime
    releve_le: datetime | None = Field(default=None, description="Dernier relevé du serveur.")
    version: str | None = None
    version_du: datetime | None = None
    disponible: str | None = Field(default=None, description="Dernière version publiée.")
    disponible_le: datetime | None = Field(default=None, description="Dernière vérification.")
    precedente: str | None = Field(default=None, description="Version où « revenir » mène.")
    precedente_le: datetime | None = Field(
        default=None, description="Date de ses données : ce qui a été fait depuis serait oublié."
    )
    services: list[ServiceServeur] = []
    disque_total: int | None = None
    disque_libre: int | None = None
    memoire_totale: int | None = None
    memoire_disponible: int | None = None
    sauvegarde: SauvegardeLue | None = None
    redemarrage_attendu: bool = False
    operation_coupee: Literal["mise-a-jour", "retour", "sauvegarde"] | None = Field(
        default=None, description="Opération arrêtée en route, à reprendre ou à annuler."
    )
    action: ActionServeur | None = Field(default=None, description="Dernière action, finie ou non.")
    historique: list[ActionServeur] = []


class UsageLu(BaseModel):
    service: str
    memoire_moyenne: float
    memoire_maximum: float
    processeur: float = Field(description="Cœurs occupés, en moyenne.")


class AlerteLue(BaseModel):
    nom: str
    resume: str
    description: str | None
    critique: bool
    active: bool
    derniere_fois: datetime


class MesuresServeur(BaseModel):
    jours: int
    services: list[UsageLu]
    passe_maximum: float | None = Field(description="Mémoire de la plus grosse passe relevée.")
    avis: str | None = Field(description="Ce que les mesures permettent de dire.")
    alertes: list[AlerteLue]


class DemandeServeur(BaseModel):
    action: Action
    code: CodeSaisi | None = Field(
        default=None, description="Code à 6 chiffres, exigé quand l'action change la version."
    )


class DemandeAcceptee(BaseModel):
    id: str


class JournauxService(BaseModel):
    service: Service
    texte: str


def _dossier(ctx: Contexte) -> Path:
    dossier = ctx.configuration.gestion_serveur
    if dossier is None:
        raise NON_GERE
    return dossier


def _cle(ctx: Contexte) -> str:
    cle = ctx.configuration.api_cle_session
    assert cle is not None  # noqa: S101 (exiger_api)
    return cle.get_secret_value()


def _resultat(lu: str | None) -> Resultat:
    for connu in ("en-cours", "reussie", "echouee"):
        if lu == connu:
            return connu
    return "interrompue"


def _action(lu: Releve) -> ActionServeur | None:
    identifiant, action = lu.texte("id"), lu.texte("action")
    if identifiant is None or action is None:
        return None
    return ActionServeur(
        id=identifiant,
        action=action,
        demandeur=lu.texte("acteur") or "inconnu",
        debut=lu.date("debut"),
        etape=lu.texte("etape"),
        detail=lu.texte("detail"),
        fin=lu.date("fin"),
        resultat=_resultat(lu.texte("resultat")),
        message=lu.texte("message"),
    )


def _passees(lignes: Iterable[list[str]]) -> list[ActionServeur]:
    return [
        ActionServeur(
            id=identifiant,
            action=action,
            demandeur=demandeur,
            debut=date_de(int(debut) if debut.isdecimal() else None),
            fin=date_de(int(fin) if fin.isdecimal() else None),
            resultat=_resultat(resultat),
            message=message or None,
        )
        for identifiant, action, demandeur, debut, fin, resultat, message in lignes
    ]


def _coupee(lu: str | None) -> Literal["mise-a-jour", "retour", "sauvegarde"] | None:
    match lu:
        case "mise-a-jour" | "retour" | "sauvegarde":
            return lu
    return None


@routeur.get("", summary="État du serveur, tel que relevé chaque minute")
async def lire_serveur(ctx: CtxDep, _: AdminDep) -> ServeurLu:
    dossier = ctx.configuration.gestion_serveur
    maintenant = datetime.now(UTC)
    if dossier is None:
        return ServeurLu(gere=False, horloge=maintenant)
    etat = await asyncio.to_thread(relever, dossier, "etat")
    action = await asyncio.to_thread(relever, dossier, "action")
    passees = await asyncio.to_thread(historique, dossier)
    services = [s.rpartition(" ") for s in etat.valeurs.get("service", [])]
    return ServeurLu(
        gere=True,
        horloge=maintenant,
        releve_le=etat.date("releve_le"),
        version=etat.texte("version"),
        version_du=etat.date("version_du"),
        disponible=etat.texte("disponible"),
        disponible_le=etat.date("disponible_le"),
        precedente=etat.texte("precedente"),
        precedente_le=etat.date("precedente_copie"),
        services=[ServiceServeur(nom=nom, en_marche=marche == "1") for nom, _, marche in services],
        disque_total=etat.entier("disque_total"),
        disque_libre=etat.entier("disque_libre"),
        memoire_totale=etat.entier("memoire_totale"),
        memoire_disponible=etat.entier("memoire_disponible"),
        sauvegarde=SauvegardeLue(
            reglee=etat.vrai("sauvegarde_reglee"),
            cle_gardee=etat.vrai("cle_gardee"),
            reussie_le=etat.date("sauvegarde_reussie"),
            echec=etat.vrai("sauvegarde_echec"),
            restauration_reussie_le=etat.date("restauration_reussie"),
            restauration_echec=etat.vrai("restauration_echec"),
        ),
        redemarrage_attendu=etat.vrai("redemarrage_attendu"),
        operation_coupee=_coupee(etat.texte("operation_coupee")),
        action=_action(action),
        historique=_passees(passees[:20]),
    )


@routeur.get("/mesures", summary="Mémoire, processeur et alertes des sept derniers jours")
async def lire_mesures(ctx: CtxDep, _: AdminDep) -> MesuresServeur:
    _dossier(ctx)
    try:
        return await asyncio.to_thread(_mesurer)
    except (httpx.HTTPError, KeyError, ValueError):
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, INDISPONIBLE) from None


def _mesurer(jours: int = 7) -> MesuresServeur:
    with httpx.Client(base_url=PROMETHEUS, timeout=30) as client:
        mesures = analyser(client, jours)
    return MesuresServeur.model_validate(mesures, from_attributes=True)


async def _demander(ctx: Contexte, admin: Connecte, action: str) -> tuple[str, str]:
    """Transmet au serveur ; consigne qui a demandé quoi, et la réponse. L'issue, elle, est gardée
    par le serveur, même quand une restauration remonte le temps de la base."""
    try:
        identifiant, suite = await demander(_dossier(ctx), _cle(ctx), action, admin.login)
    except ServeurMuet:
        await auditer_seul(
            ctx,
            admin.login,
            f"serveur.{action}",
            resultat="REFUSEE",
            donnees={"motif": "sans réponse du serveur"},
        )
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, MUET) from None
    except ServeurRefuse as refus:
        motif = str(refus)
        await auditer_seul(
            ctx, admin.login, f"serveur.{action}", resultat="REFUSEE", donnees={"motif": motif}
        )
        raise HTTPException(status.HTTP_409_CONFLICT, f"{motif[:1].upper()}{motif[1:]}.") from None
    await auditer_seul(ctx, admin.login, f"serveur.{action}", cible=identifiant)
    return identifiant, suite


@routeur.post("/actions", status_code=202, summary="Demander une action au serveur")
async def demander_action(corps: DemandeServeur, ctx: CtxDep, admin: AdminDep) -> DemandeAcceptee:
    dossier = _dossier(ctx)
    if (await asyncio.to_thread(relever, dossier, "action")).texte("resultat") == "en-cours":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Une autre action est en cours sur le serveur : attendez qu'elle se termine.",
        )
    etat = await asyncio.to_thread(relever, dossier, "etat")
    if corps.action == "revenir" and etat.texte("precedente") is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Aucune version d'avant à laquelle revenir.")
    if corps.action in AVEC_CODE:
        await confirmer_par_code(ctx, admin, corps.code, f"serveur.{corps.action}")
    identifiant, _ = await _demander(ctx, admin, corps.action)
    return DemandeAcceptee(id=identifiant)


async def _cles_enregistrees(ctx: Contexte) -> list[str]:
    """Clés saisies dans Réglages : le serveur ne les connaît pas, l'API les masque elle-même."""
    if ctx.coffre_secrets is None:
        return []
    async with ctx.fabrique() as bd:
        chiffrees = await bd.scalars(
            select(SecretValeur.valeur_chiffree).where(
                SecretValeur.organisation_id == ctx.organisation_id
            )
        )
    valeurs = []
    for chiffree in chiffrees:
        try:
            valeurs.append(ctx.coffre_secrets.dechiffrer(chiffree))
        except CoffreIndisponible:
            continue
    return valeurs


@routeur.get("/journaux/{service}", summary="Dernières lignes d'un service, secrets masqués")
async def lire_journaux(
    service: Annotated[Service, DansLeChemin()], ctx: CtxDep, admin: AdminDep
) -> JournauxService:
    _, texte = await _demander(ctx, admin, f"{LIRE}{service}")
    valeurs = [*ctx.valeurs_secretes, *await _cles_enregistrees(ctx)]
    return JournauxService(service=service, texte=borner(masquer_journaux(texte, valeurs)))
