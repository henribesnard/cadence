"""Un accès peut-il servir maintenant ? D'après ce que Cadence constate, jamais supposé (S-35).

Une clé d'API et un abonnement répondent à la même question avec les mêmes mots. `juger` est du code
pur : chaque état se lit dans un constat (coffre, dernier test, passerelle, limites, dernière passe
réussie). Ce que rien ne prouve est « à vérifier », pas « en service ».
"""

import uuid
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from cadence.api.contexte import Contexte
from cadence.api.limites import limites_du_projet
from cadence.api.schemas import AccesLu, EtatAccesLu
from cadence.catalogue.construction import modele_d_un_autre_editeur
from cadence.domaine.budgets import Blocage, Perimetre, blocage, premier_libere
from cadence.notifications.masquage import masquer
from cadence.persistance.fournisseurs import nom_servi
from cadence.persistance.modeles import Acces, Cout, Passe

PASSERELLE_MUETTE = "La passerelle des clés d'API ne répond pas."
PASSERELLE_ABSENTE = "La passerelle des clés d'API n'est pas installée sur ce serveur."


@dataclass(frozen=True)
class Constat:
    """Ce que Cadence sait d'un accès à cet instant."""

    abonnement: bool = False
    cle_enregistree: bool = True
    service: str | None = "PRET"
    """État de la clé dans la passerelle (`ServiceLu.etat`) ; `None` : abonnement."""
    message_service: str | None = None
    passerelle: bool = True
    sert: bool | None = True
    """La passerelle sert au moins un de ses modèles ; `None` : elle ne répond pas."""
    verification: str | None = None
    verifie_le: datetime | None = None
    derniere_reussite: datetime | None = None
    """Fin de la dernière passe terminée avec cet accès."""
    revoquee: bool = False
    etranger: str | None = None
    """Modèle déclaré qui est celui d'un autre éditeur : jamais employé."""
    aucun_des_siens: bool = False
    """Tous ses modèles sont dans ce cas."""
    arrete: bool = False
    reprise: datetime | None = None


def _hors_service(message: str) -> EtatAccesLu:
    return EtatAccesLu(etat="PAS_EN_SERVICE", message=message)


def _dans_la_passerelle(c: Constat) -> EtatAccesLu | None:
    """Ce qui empêche une clé d'API de servir ; `None` : rien."""
    if c.service == "INCONNU":
        return _hors_service("Cadence ne connaît pas ce fournisseur.")
    par_fichier = c.service == "SERVEUR"
    if c.service == "RETIRE" or not (c.cle_enregistree or par_fichier):
        return _hors_service("Aucune clé enregistrée.")
    if not c.passerelle:
        return _hors_service(PASSERELLE_ABSENTE)
    if c.service == "ERREUR":
        return _hors_service(c.message_service or "La mise en service a échoué.")
    if c.sert is None:
        return _hors_service(PASSERELLE_MUETTE)
    if c.service == "EN_COURS" or (not c.sert and not par_fichier):
        return EtatAccesLu(etat="MISE_EN_SERVICE")
    if not c.sert:
        return _hors_service("La passerelle ne sert aucun de ses modèles.")
    return None


def juger(c: Constat) -> EtatAccesLu:
    if c.abonnement and c.revoquee:
        return _hors_service("L'abonnement a été révoqué : enregistrez un nouveau jeton.")
    etranger = (
        f"« {c.etranger} » n'est pas un modèle de cet éditeur : Cadence ne s'en sert pas. "
        "Retirez-le de cet accès."
    )
    if c.aucun_des_siens:
        return _hors_service(etranger)
    if c.verification == "INVALIDE":
        return _hors_service(
            "L'abonnement a été refusé au dernier test."
            if c.abonnement
            else "La clé a été refusée par le fournisseur."
        )
    if not c.abonnement and (empeche := _dans_la_passerelle(c)) is not None:
        return empeche
    if c.arrete:
        return EtatAccesLu(etat="LIMITE_ATTEINTE", reprise=c.reprise)
    if c.etranger is not None:
        return EtatAccesLu(etat="A_VERIFIER", message=etranger)
    reussite = c.derniere_reussite is not None and (
        c.verifie_le is None or c.derniere_reussite > c.verifie_le
    )
    if c.verification == "VALIDE" or reussite:
        return EtatAccesLu(etat="EN_SERVICE")
    if c.verification == "QUOTA_EPUISE" and not c.abonnement:
        return EtatAccesLu(
            etat="LIMITE_ATTEINTE", message="Le fournisseur dit que son quota est épuisé."
        )
    messages = {
        # Un abonnement épuisé est arrêté jusqu'à sa reprise : ici, elle est passée.
        "QUOTA_EPUISE": "Son quota était épuisé au dernier test : testez-le de nouveau.",
        "INJOIGNABLE": "Le fournisseur n'a pas répondu au dernier test.",
    }
    return EtatAccesLu(
        etat="A_VERIFIER",
        message=messages.get(c.verification or "", "Jamais testé, et aucune passe réussie."),
    )


async def _dernieres_reussites(
    bd: AsyncSession, organisation_id: uuid.UUID, cles: Collection[uuid.UUID]
) -> dict[uuid.UUID, datetime]:
    """Dernière passe réussie avec chaque clé, quel que soit le projet."""
    lignes = await bd.execute(
        select(Acces.cle_id, func.max(Passe.fin))
        .select_from(Cout)
        .join(Passe, Passe.id == Cout.passe_id)
        .join(Acces, Acces.id == Cout.acces_id)
        .where(
            Cout.organisation_id == organisation_id,
            Acces.cle_id.in_(cles),
            Passe.etat == "TERMINEE",
            Passe.fin.is_not(None),
        )
        .group_by(Acces.cle_id)
    )
    return {cle: fin for cle, fin in lignes if fin is not None}


async def avec_etats(
    bd: AsyncSession,
    ctx: Contexte,
    projet_id: uuid.UUID,
    lignes: Sequence[Acces],
    lus: Sequence[AccesLu],
    *,
    cles_seules: bool = False,
) -> list[AccesLu]:
    """Les accès publiés, chacun avec son état. `cles_seules` : sans la limite mensuelle propre au
    projet, qui ne dit rien de la clé."""
    servis = await ctx.servis.lire(ctx.passerelle)
    _, toutes = await limites_du_projet(ctx, projet_id, datetime.now(UTC))
    # Le budget du projet n'est pas l'état d'un accès : seules ses propres limites comptent.
    limites = [
        e
        for e in toutes
        if e.acces is not None and not (cles_seules and e.perimetre is Perimetre.ACCES_MENSUEL)
    ]
    reussites = await _dernieres_reussites(bd, ctx.organisation_id, [a.cle_id for a in lignes])

    def arret(a: Acces) -> Blocage | None:
        """Tous ses modèles sont arrêtés : celui qui reprend le premier."""
        nom = masquer(a.nom, ctx.valeurs_secretes)
        modeles: list[str | None] = [*a.modeles] or [None]
        arrets = [blocage(limites, nom, Decimal(0), m) for m in modeles]
        poses = [b for b in arrets if b is not None]
        return premier_libere(poses) if len(poses) == len(arrets) else None

    etats = []
    for a, lu in zip(lignes, lus, strict=True):
        arrete = arret(a)
        etrangers = [m for m in a.modeles if modele_d_un_autre_editeur(a.fournisseur, m)]
        etats.append(
            juger(
                Constat(
                    abonnement=a.type_acces != "cle_api",
                    cle_enregistree=lu.cle_enregistree,
                    service=lu.service.etat if lu.service is not None else None,
                    message_service=lu.service.message if lu.service is not None else None,
                    passerelle=ctx.passerelle is not None,
                    sert=None
                    if servis is None
                    else any((nom_servi(a, m) or "") in servis for m in a.modeles),
                    verification=a.verification,
                    verifie_le=a.verifie_le,
                    derniere_reussite=reussites.get(a.cle_id),
                    etranger=etrangers[0] if etrangers else None,
                    aucun_des_siens=bool(etrangers) and len(etrangers) == len(a.modeles),
                    revoquee=a.retrait_le is not None,
                    arrete=arrete is not None,
                    reprise=arrete.reprise if arrete is not None else None,
                )
            )
        )
    return [lu.model_copy(update={"etat": etat}) for lu, etat in zip(lus, etats, strict=True)]
