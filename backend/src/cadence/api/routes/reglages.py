"""Réglages (session 13) : accès et leurs clés, modèle imposé, notifications.

Une clé d'API ou un jeton d'abonnement est **transmis une seule fois** par le navigateur
(HTTPS), chiffré aussitôt par le coffre (`persistance.coffre`, clé maître hors base) et
plus jamais rendu : les réponses ne disent que « enregistrée » et le résultat du dernier
test. Ni l'audit ni le journal ne portent la valeur ; les erreurs de validation ne la
renvoient pas (`application.saisie_invalide`).
"""

import uuid
from collections.abc import Mapping
from datetime import UTC, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from cadence.adaptateurs.verification_acces import ResultatVerification, Verification
from cadence.api.contexte import AdminDep, BdDep, Connecte, ConnecteDep, Contexte, CtxDep, auditer
from cadence.api.limites import limites_du_projet
from cadence.api.metriques import FUSEAU_BUDGET
from cadence.api.modeles import (
    agents_de,
    essai_lu,
    liste_de,
    refuser_autre_editeur,
    refuser_si_impose,
)
from cadence.api.partage import projets_partageant, retirer
from cadence.api.pilote import EtatEssai, prevenir
from cadence.api.routes.projets import (
    acces_lu,
    annoncer_reglages,
    consigner,
    consigner_accepte,
    controler_acces,
    plafonds_du_projet,
    projet_ou_404,
    quotas_en_base,
    reutiliser,
)
from cadence.api.schemas import (
    AbonnementLu,
    AccesCreation,
    AccesEnregistre,
    AccesLu,
    AccesReutilise,
    CategorieNotification,
    CleSaisie,
    EssaiAccesLu,
    EssaiDemande,
    ModeleImpose,
    NomModele,
    NotificationsLues,
    NotificationsSaisie,
    SessionLue,
    VerificationLue,
)
from cadence.api.tarifs import grille_de_l_organisation
from cadence.catalogue.construction import ADAPTATEURS_ABONNEMENT
from cadence.catalogue.usages import exclus
from cadence.catalogue.veille import etat_du_json, nom_ecarte, trouver
from cadence.domaine.budgets import EUR, blocage, premier_libere, texte_blocage
from cadence.domaine.escalades import REGLES, ModeEnvoi
from cadence.persistance.cles import ACTIF, modeles_de
from cadence.persistance.coffre import Coffre, CoffreIndisponible
from cadence.persistance.fournisseurs import demander_reglage, fournisseur_de
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import (
    AbonnementNotif,
    Acces,
    Agent,
    Projet,
    SecretRef,
    Session,
)
from cadence.pilotage.types import EntreeEssaiAcces, ReglagesModifies

routeur = APIRouter(tags=["réglages"])

ETATS_FINAUX = ("FUSIONNEE", "ABANDONNEE")
CANAL_COURRIEL = "COURRIEL"


def coffre_ou_503(ctx: Contexte) -> Coffre:
    if ctx.coffre_secrets is None:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Le coffre des secrets n'est pas configuré sur ce serveur (CADENCE_COFFRE_CLE) : "
            "aucune clé ne peut être enregistrée.",
        )
    return ctx.coffre_secrets


async def acces_ou_404(
    bd: AsyncSession,
    ctx: Contexte,
    projet_id: uuid.UUID,
    acces_id: uuid.UUID,
    *,
    verrou: bool = False,
) -> Acces:
    requete = select(Acces).where(
        Acces.organisation_id == ctx.organisation_id,
        Acces.projet_id == projet_id,
        Acces.id == acces_id,
        ACTIF,
    )
    if verrou:
        requete = requete.with_for_update().execution_options(populate_existing=True)
    acces = await bd.scalar(requete)
    if acces is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Accès introuvable.")
    return acces


async def reference_de(bd: AsyncSession, ctx: Contexte, acces: Acces) -> SecretRef:
    """Référence de la clé de l'accès, créée au premier enregistrement."""
    if acces.secret_ref_id is not None:
        ref = await bd.scalar(
            select(SecretRef).where(
                SecretRef.organisation_id == ctx.organisation_id,
                SecretRef.id == acces.secret_ref_id,
            )
        )
        if ref is not None:
            return ref
    identifiant = uuid7()
    nom = f"acces/{acces.nom}"
    if await bd.scalar(
        select(SecretRef.id).where(SecretRef.projet_id == acces.projet_id, SecretRef.nom == nom)
    ):
        # Nom d'un accès retiré depuis, dont la clé sert peut-être encore ailleurs.
        nom = f"{nom}/{acces.cle_id}"
    ref = SecretRef(
        id=identifiant,
        organisation_id=ctx.organisation_id,
        projet_id=acces.projet_id,
        nom=nom,
        coffre_chemin=f"secret_valeur/{identifiant}",
    )
    bd.add(ref)
    await bd.flush()
    acces.secret_ref_id = ref.id
    await bd.flush()
    return ref


def verifier_origine(type_acces: str, origine: str | None) -> None:
    """La clé d'un abonnement ne s'utilise que dans l'outil officiel de son éditeur (`spec`
    § 3.5). Aucun format documenté ne la distingue d'une clé d'API : le porteur déclare son
    origine, et une clé d'outil est refusée avant d'être enregistrée."""
    if type_acces != "cle_api" or origine == "CONSOLE":
        return
    raise HTTPException(
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        "Indiquez d'où vient cette clé : console d'API du fournisseur ou outil d'abonnement."
        if origine is None
        else "Une clé d'abonnement (Vibe, Claude Code) ne s'utilise que dans l'outil officiel : "
        "déclarez un accès de type abonnement.",
    )


@routeur.post(
    "/projets/{projet_id}/acces",
    status_code=201,
    summary="Déclarer un accès (clé d'API ou abonnement) et enregistrer sa clé",
)
async def creer_acces(
    projet_id: uuid.UUID, corps: AccesCreation, bd: BdDep, ctx: CtxDep, admin: AdminDep
) -> AccesEnregistre:
    coffre = coffre_ou_503(ctx)
    projet = await projet_ou_404(bd, ctx, projet_id)
    if corps.type_acces == "abonnement" and corps.plafond_mensuel_eur is not None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Un abonnement se règle en quotas, pas en euros."
        )
    if corps.type_acces == "cle_api" and any(q.unite != EUR for q in corps.quotas):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Une clé d'API se règle en euros, pas en quotas.",
        )
    verifier_origine(corps.type_acces, corps.origine_cle)
    if (
        corps.type_acces == "cle_api"
        and await fournisseur_de(bd, ctx.organisation_id, corps.fournisseur) is None
    ):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"Cadence ne connaît pas le fournisseur « {corps.fournisseur} » : choisissez-le dans "
            "la liste.",
        )
    await refuser_autre_editeur(
        bd, ctx.organisation_id, corps.fournisseur, corps.type_acces, corps.modeles
    )
    acces = Acces(
        organisation_id=ctx.organisation_id,
        projet_id=projet_id,
        nom=corps.nom,
        fournisseur=corps.fournisseur,
        type_acces=corps.type_acces,
        modeles=sorted(set(corps.modeles)),
        plafond_mensuel_eur=corps.plafond_mensuel_eur,
        arret_pct=corps.arret_pct,
        quotas=quotas_en_base(corps.quotas),
    )
    controler_acces(await plafonds_du_projet(bd, ctx, projet), acces)
    bd.add(acces)
    try:
        await bd.flush()
    except IntegrityError:
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"Un accès « {corps.nom} » existe déjà."
        ) from None
    ref = await reference_de(bd, ctx, acces)
    await coffre.ranger(bd, ctx.organisation_id, ref.id, corps.valeur.get_secret_value())
    await consigner(
        bd,
        ctx,
        admin,
        "acces.cree",
        projet_id,
        {
            "acces": acces.nom,
            "fournisseur": acces.fournisseur,
            "type_acces": acces.type_acces,
            "origine_cle": corps.origine_cle,
        },
        cible=str(acces.id),
    )
    lu = await acces_lu(bd, ctx, acces)
    await bd.commit()
    # Un nouvel accès peut débloquer ce qui attendait un accès arrêté.
    _, joignable = await prevenir(
        ctx.pilote.signaler_projet(
            projet_id,
            "reglages_modifies",
            ReglagesModifies(projet.parallelisme_max, projet.heure_recapitulatif),
        )
    )
    return AccesEnregistre(**lu.model_dump(), moteur_joignable=joignable)


@routeur.post(
    "/projets/{projet_id}/acces/reutilisation",
    status_code=201,
    summary="Se servir d'une clé ou d'un abonnement déjà enregistré dans l'organisation",
)
async def reutiliser_acces(
    projet_id: uuid.UUID, corps: AccesReutilise, bd: BdDep, ctx: CtxDep, admin: AdminDep
) -> AccesEnregistre:
    """Modèles et tarifs déjà confirmés sont repris ; seule la limite mensuelle se règle ici.
    Aucune valeur de clé n'est demandée, lue ni rendue."""
    projet = await projet_ou_404(bd, ctx, projet_id)
    acces = await reutiliser(bd, ctx, admin, projet, corps)
    lu = await acces_lu(bd, ctx, acces)
    await bd.commit()
    joignable = await annoncer_reglages(ctx, projet)
    await prevenir(ctx.pilote.synchroniser_passerelle())
    return AccesEnregistre(**lu.model_dump(), moteur_joignable=joignable)


@routeur.delete(
    "/projets/{projet_id}/acces/{acces_id}",
    status_code=204,
    summary="Retirer un accès de ce projet, sans toucher aux autres ni à la clé",
)
async def retirer_acces(
    projet_id: uuid.UUID, acces_id: uuid.UUID, bd: BdDep, ctx: CtxDep, admin: AdminDep
) -> None:
    projet = await projet_ou_404(bd, ctx, projet_id)
    acces = await acces_ou_404(bd, ctx, projet_id, acces_id, verrou=True)
    agents = await agents_de(bd, ctx.organisation_id, acces.fournisseur, acces.type_acces)
    await refuser_si_impose(bd, acces, [agents[m] for m in acces.modeles if m in agents])
    await retirer(bd, acces)
    await consigner(
        bd, ctx, admin, "acces.retire", projet_id, {"acces": acces.nom}, cible=str(acces.id)
    )
    await bd.commit()
    await annoncer_reglages(ctx, projet)
    await prevenir(ctx.pilote.synchroniser_passerelle())


async def _dire_a_tous(
    bd: AsyncSession,
    ctx: Contexte,
    admin: Connecte,
    action: str,
    acces: Acces,
    donnees: Mapping[str, object] | None = None,
) -> list[Projet]:
    """Une clé change pour tous les projets qui s'en servent : chacun le lit dans son journal."""
    projets = await projets_partageant(bd, ctx.organisation_id, acces)
    for p in projets:
        await consigner(
            bd,
            ctx,
            admin,
            action,
            p.projet.id,
            {"acces": p.acces.nom, **(donnees or {})},
            cible=str(p.acces.id),
        )
    return [p.projet for p in projets]


@routeur.put(
    "/projets/{projet_id}/acces/{acces_id}/cle",
    summary="Enregistrer ou remplacer la clé d'un accès (jamais rendue ensuite)",
)
async def enregistrer_cle(
    projet_id: uuid.UUID,
    acces_id: uuid.UUID,
    corps: CleSaisie,
    bd: BdDep,
    ctx: CtxDep,
    admin: AdminDep,
) -> AccesLu:
    coffre = coffre_ou_503(ctx)
    await projet_ou_404(bd, ctx, projet_id)
    acces = await acces_ou_404(bd, ctx, projet_id, acces_id)
    if acces.type_acces != "cle_api" or acces.fournisseur in ADAPTATEURS_ABONNEMENT:
        verifier_origine(acces.type_acces, corps.origine_cle)
    valeur = corps.valeur.get_secret_value()
    verification = await _essai_avant_service(bd, ctx, acces, valeur)
    acces = await acces_ou_404(bd, ctx, projet_id, acces_id, verrou=True)
    ref = await reference_de(bd, ctx, acces)
    await coffre.ranger(bd, ctx.organisation_id, ref.id, valeur)
    del valeur
    acces.verification = verification.resultat.value if verification is not None else None
    acces.verification_detail = verification.message if verification is not None else None
    acces.verifie_le = datetime.now(UTC) if verification is not None else None
    if verification is not None:
        # Un accès réglé par fichier garde l'ancien réglage jusqu'à ce que le nouveau serve.
        acces.service_revision = (acces.service_revision or 0) + 1
        acces.service_erreur = None
        acces.retrait_le = None
    if acces.type_acces == "abonnement":
        # Le jeton saisi sert désormais, à la place de celui installé sur le serveur.
        acces.retrait_le, acces.cle.jeton_serveur = None, False
    await bd.flush()
    projets = await _dire_a_tous(
        bd, ctx, admin, "acces.cle_enregistree", acces, {"origine_cle": corps.origine_cle}
    )
    lu = await acces_lu(bd, ctx, acces)
    await bd.commit()
    if verification is not None:
        await prevenir(ctx.pilote.synchroniser_passerelle())
    elif acces.type_acces == "abonnement":
        for projet in projets:
            await annoncer_reglages(ctx, projet)
    return lu


async def _essai_avant_service(
    bd: AsyncSession, ctx: Contexte, acces: Acces, valeur: str
) -> Verification | None:
    """Test d'une clé que Cadence va mettre elle-même en service ; `None` : elle ne le peut pas,
    et l'accès reste réglé sur le serveur.

    Pour un accès déjà réglé par Cadence, une clé refusée ne remplace jamais celle qui sert. Un
    accès réglé par fichier n'est pris en charge que si rien n'y manque : passerelle, fournisseur
    connu, tarif de chaque modèle et clé acceptée."""
    if acces.type_acces != "cle_api" or ctx.passerelle is None:
        return None
    f = await fournisseur_de(bd, ctx.organisation_id, acces.fournisseur)
    gere = acces.service_revision is not None
    if f is None:
        return None
    if not gere:
        grille = await grille_de_l_organisation(bd, ctx)
        servis = await modeles_de(bd, acces.cle_id)
        if not servis or not all(grille.facturable(f.identifiant, m) for m in servis):
            return None
    verification = await ctx.verificateur.verifier(f, "cle_api", valeur)
    if verification.resultat is ResultatVerification.VALIDE:
        return verification
    if not gere:
        return None
    raise HTTPException(
        status.HTTP_409_CONFLICT, f"La clé actuelle reste en place. {verification.message}"
    )


@routeur.post(
    "/projets/{projet_id}/acces/{acces_id}/cle/tester",
    summary="Tester la validité de la clé d'un accès auprès de son fournisseur",
)
async def tester_cle(
    projet_id: uuid.UUID, acces_id: uuid.UUID, bd: BdDep, ctx: CtxDep, admin: AdminDep
) -> VerificationLue:
    coffre = coffre_ou_503(ctx)
    await projet_ou_404(bd, ctx, projet_id)
    acces = await acces_ou_404(bd, ctx, projet_id, acces_id)
    valeur = None
    if acces.secret_ref_id is not None:
        try:
            valeur = await coffre.lire(bd, ctx.organisation_id, acces.secret_ref_id)
        except CoffreIndisponible as erreur:
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(erreur)) from None
    if valeur is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Aucune clé enregistrée pour cet accès : ajoutez-la."
        )
    f = (
        await fournisseur_de(bd, ctx.organisation_id, acces.fournisseur)
        if acces.type_acces == "cle_api"
        else None
    )
    verification = await ctx.verificateur.verifier(
        f if f is not None and f.libre else acces.fournisseur, acces.type_acces, valeur
    )
    del valeur
    maintenant = datetime.now(UTC)
    acces.verification = verification.resultat.value
    acces.verification_detail = verification.message
    acces.verifie_le = maintenant
    await bd.flush()
    await consigner(
        bd,
        ctx,
        admin,
        "acces.cle_testee",
        projet_id,
        {"acces": acces.nom, "resultat": verification.resultat.value},
        cible=str(acces.id),
    )
    return VerificationLue(
        resultat=verification.resultat.value,
        message=verification.message,
        verifie_le=maintenant,
    )


async def _abonnement_ou_409(
    bd: AsyncSession, ctx: Contexte, projet_id: uuid.UUID, acces_id: uuid.UUID
) -> Acces:
    await projet_ou_404(bd, ctx, projet_id)
    acces = await acces_ou_404(bd, ctx, projet_id, acces_id)
    if acces.type_acces != "abonnement":
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Une clé d'API se teste sans appel de modèle, par sa clé."
        )
    return acces


def _essai_lu(acces: Acces, etat: EtatEssai) -> EssaiAccesLu:
    if etat is EtatEssai.EN_COURS:
        return EssaiAccesLu(etat="EN_COURS")
    if etat is EtatEssai.SANS_REPONSE:
        return EssaiAccesLu(
            etat="SANS_REPONSE",
            message="Le test n'a pas abouti : vérifiez que le worker de pilotage fonctionne.",
        )
    if etat is EtatEssai.AUCUN:
        return EssaiAccesLu(etat="AUCUN")
    return EssaiAccesLu(
        etat="TERMINE",
        resultat=acces.verification,  # type: ignore[arg-type]
        message=acces.verification_detail,
        verifie_le=acces.verifie_le,
    )


async def _modeles_arretes(
    bd: AsyncSession, ctx: Contexte, acces: Acces, demande: str | None = None
) -> tuple[str, ...]:
    """Modèles de l'accès à ne pas essayer. Refusé (409) si aucun ne peut l'être (RQ-4), ou si
    le modèle demandé ne le peut pas."""
    _, liste = await limites_du_projet(ctx, acces.projet_id, datetime.now(UTC))
    # Seuls les modèles du catalogue s'essaient ; sans catalogue, le worker dira pourquoi.
    essayables = await bd.scalars(
        select(Agent.modele)
        .where(
            Agent.organisation_id == ctx.organisation_id,
            Agent.type_acces == "abonnement",
            Agent.fournisseur == acces.fournisseur,
            Agent.modele.in_(acces.modeles),
        )
        .distinct()
    )
    modeles: list[str | None] = (
        [demande] if demande is not None else [*essayables] or [*acces.modeles] or [None]
    )
    arrets = {m: blocage(liste, acces.nom, Decimal(0), m) for m in modeles}
    if all(arrets.values()):
        arret = premier_libere(a for a in arrets.values() if a is not None)
        assert arret is not None  # noqa: S101 (au moins un modèle, tous arrêtés)
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Test impossible pour l'instant. {texte_blocage(arret, ZoneInfo(FUSEAU_BUDGET))}",
        )
    return tuple(sorted(m for m, arret in arrets.items() if m is not None and arret is not None))


@routeur.post(
    "/projets/{projet_id}/acces/{acces_id}/essai",
    status_code=202,
    summary="Tester un abonnement par un appel minimal de sa CLI officielle",
)
async def essayer_acces(
    projet_id: uuid.UUID,
    acces_id: uuid.UUID,
    bd: BdDep,
    ctx: CtxDep,
    admin: AdminDep,
    corps: EssaiDemande | None = None,
) -> EssaiAccesLu:
    """Seulement à la demande du porteur : l'appel consomme un peu de forfait (annoncé par
    l'écran, compté dans les limites de l'accès). Le jeton essayé est celui dont ses passes se
    servent. Le résultat se lit ensuite par `GET …/essai`. Un modèle
    arrêté n'est pas essayé ; refusé s'ils le sont tous : l'appel dépasserait le seuil réglé."""
    acces = await _abonnement_ou_409(bd, ctx, projet_id, acces_id)
    modele = corps.modele if corps is not None else None
    if modele is not None:
        await refuser_autre_editeur(
            bd, ctx.organisation_id, acces.fournisseur, acces.type_acces, [modele]
        )
        exclus_ = await exclus(bd, ctx.organisation_id, acces.fournisseur, acces.type_acces)
        if modele in exclus_:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                f"Le modèle « {modele} » est exclu : réintégrez-le avant de le tester.",
            )
        liste = await liste_de(bd, ctx.organisation_id, acces.fournisseur, acces.type_acces)
        suivi = trouver(etat_du_json(liste.modeles), modele) if liste is not None else None
        if (autre := nom_ecarte(suivi, exclus_)) is not None:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                f"« {modele} » est un autre nom de « {autre} », que vous avez exclu : "
                "réintégrez-le avant de le tester.",
            )
    arretes = await _modeles_arretes(bd, ctx, acces, modele)
    lance = await ctx.pilote.demarrer_essai_acces(
        EntreeEssaiAcces(projet_id, ctx.organisation_id, acces_id, arretes, modele)
    )
    if not lance:
        raise HTTPException(status.HTTP_409_CONFLICT, "Un test de cet accès est déjà en cours.")
    await consigner_accepte(
        bd,
        ctx,
        admin,
        "acces.essai_demande",
        projet_id,
        {"acces": acces.nom, **({"modele": modele} if modele is not None else {})},
        cible=str(acces.id),
    )
    return EssaiAccesLu(etat="EN_COURS")


@routeur.get(
    "/projets/{projet_id}/acces/{acces_id}/essai",
    summary="Où en est le test d'un abonnement",
)
async def lire_essai(
    projet_id: uuid.UUID,
    acces_id: uuid.UUID,
    bd: BdDep,
    ctx: CtxDep,
    _: ConnecteDep,
    modele: NomModele | None = None,
) -> EssaiAccesLu:
    """Avec `modele` : ce que ce modèle a répondu, et non l'état de l'accès (session 32)."""
    acces = await _abonnement_ou_409(bd, ctx, projet_id, acces_id)
    etat = await ctx.pilote.etat_essai_acces(acces_id)
    if modele is not None:
        if etat is not EtatEssai.TERMINE:
            return EssaiAccesLu(etat=etat.value)  # type: ignore[arg-type]
        liste = await liste_de(bd, ctx.organisation_id, acces.fournisseur, acces.type_acces)
        essai = essai_lu(liste, modele)
        if essai is None:
            return EssaiAccesLu(etat="SANS_REPONSE")
        return EssaiAccesLu(
            etat="TERMINE",
            resultat=essai.resultat,
            message=essai.message,
            verifie_le=essai.le,
        )
    await bd.refresh(acces)
    return _essai_lu(acces, etat)


@routeur.delete(
    "/projets/{projet_id}/acces/{acces_id}/cle",
    summary="Révoquer la clé d'un accès (valeur effacée du coffre)",
)
async def revoquer_cle(
    projet_id: uuid.UUID, acces_id: uuid.UUID, bd: BdDep, ctx: CtxDep, admin: AdminDep
) -> AccesLu:
    """La valeur chiffrée est effacée du coffre ; l'accès reste déclaré, « clé manquante ». La clé
    est révoquée pour **tous** les projets qui s'en servent (l'écran les nomme avant). Elle n'est
    plus choisie dès maintenant ; les passes en cours finissent avec elle.
    Révoquer la clé chez le fournisseur reste à faire par le porteur (l'écran le rappelle)."""
    await projet_ou_404(bd, ctx, projet_id)
    acces = await acces_ou_404(bd, ctx, projet_id, acces_id, verrou=True)
    abonnement = acces.type_acces == "abonnement"
    effacee = acces.secret_ref_id is not None and await Coffre.detruire(
        bd, ctx.organisation_id, acces.secret_ref_id
    )
    # Un abonnement qui se sert du jeton du serveur s'arrête aussi, même sans valeur au coffre.
    if not effacee and not (abonnement and acces.cle.jeton_serveur and acces.retrait_le is None):
        raise HTTPException(status.HTTP_409_CONFLICT, "Aucune clé enregistrée pour cet accès.")
    acces.verification = None
    acces.verification_detail = None
    acces.verifie_le = None
    gere = acces.service_revision is not None
    if gere:
        demander_reglage(acces)
    if gere or abonnement:
        acces.retrait_le = datetime.now(UTC)
    await bd.flush()
    projets = await _dire_a_tous(bd, ctx, admin, "acces.cle_revoquee", acces)
    lu = await acces_lu(bd, ctx, acces)
    await bd.commit()
    if gere:
        await prevenir(ctx.pilote.synchroniser_passerelle())
    for projet in projets:
        await annoncer_reglages(ctx, projet)
    return lu


@routeur.post(
    "/projets/{projet_id}/acces/{acces_id}/jeton-serveur",
    summary="Revenir au jeton d'abonnement installé sur le serveur",
)
async def reprendre_jeton_serveur(
    projet_id: uuid.UUID, acces_id: uuid.UUID, bd: BdDep, ctx: CtxDep, admin: AdminDep
) -> AccesLu:
    """Le jeton saisi est effacé du coffre et celui du serveur sert dès la prochaine passe, pour
    tous les projets qui partagent cet abonnement. L'API ne sait pas s'il y en a un : « Tester
    l'abonnement » le dit."""
    await projet_ou_404(bd, ctx, projet_id)
    acces = await acces_ou_404(bd, ctx, projet_id, acces_id, verrou=True)
    if acces.type_acces != "abonnement":
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Seul un abonnement se sert du jeton du serveur."
        )
    if acces.cle.jeton_serveur and acces.retrait_le is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Cet abonnement se sert déjà du jeton du serveur."
        )
    if acces.secret_ref_id is not None:
        await Coffre.detruire(bd, ctx.organisation_id, acces.secret_ref_id)
    acces.retrait_le, acces.cle.jeton_serveur = None, True
    acces.verification = acces.verification_detail = acces.verifie_le = None
    await bd.flush()
    projets = await _dire_a_tous(bd, ctx, admin, "acces.jeton_serveur", acces)
    lu = await acces_lu(bd, ctx, acces)
    await bd.commit()
    for projet in projets:
        await annoncer_reglages(ctx, projet)
    return lu


# --- Modèle imposé ---------------------------------------------------------------------------


@routeur.put("/sessions/{session_id}/modele-impose", summary="Imposer un modèle à une session")
async def imposer_modele(
    session_id: uuid.UUID, corps: ModeleImpose, bd: BdDep, ctx: CtxDep, admin: AdminDep
) -> SessionLue:
    """Le modèle imposé remplace la sélection automatique pour les prochaines passes de la
    session (`spec` § 3.3, `session.modele_impose`) ; `null` la rétablit. Un modèle exclu
    ne peut pas être imposé."""
    org = ctx.organisation_id
    session = await bd.scalar(
        select(Session).where(Session.organisation_id == org, Session.id == session_id)
    )
    if session is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Session introuvable.")
    if session.etat in ETATS_FINAUX:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Session terminée : son modèle ne se change plus."
        )
    modele: str | None = None
    if corps.agent_id is not None:
        agent = await bd.scalar(
            select(Agent).where(Agent.organisation_id == org, Agent.id == corps.agent_id)
        )
        if agent is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Modèle introuvable.")
        if agent.exclu:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                f"Le modèle « {agent.modele} » est exclu : réintégrez-le avant de l'imposer.",
            )
        if agent.retire_le is not None:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                f"Le modèle « {agent.modele} » a été retiré par son fournisseur.",
            )
        modele = agent.modele
    session.modele_impose = corps.agent_id
    await bd.flush()
    await consigner(
        bd,
        ctx,
        admin,
        "session.modele_impose",
        session.projet_id,
        {"session": session.numero, "modele": modele},
        cible=str(session.id),
        session_id=session.id,
    )
    return SessionLue.model_validate(session)


# --- Notifications ---------------------------------------------------------------------------


def _categories() -> list[CategorieNotification]:
    return [
        CategorieNotification(
            categorie=categorie.value,
            libelle=regle.libelle,
            immediat=regle.envoi is ModeEnvoi.IMMEDIAT,
        )
        for categorie, regle in REGLES.items()
    ]


async def _notifications(
    bd: AsyncSession, ctx: Contexte, utilisateur_id: uuid.UUID
) -> NotificationsLues:
    lignes = list(
        await bd.scalars(
            select(AbonnementNotif)
            .where(
                AbonnementNotif.organisation_id == ctx.organisation_id,
                AbonnementNotif.utilisateur_id == utilisateur_id,
            )
            .order_by(AbonnementNotif.categorie, AbonnementNotif.canal)
        )
    )
    courriel = next((a.cible for a in lignes if a.canal == CANAL_COURRIEL and a.cible), None)
    return NotificationsLues(
        courriel=courriel,
        abonnements=[
            AbonnementLu(categorie=a.categorie, canal=a.canal)  # type: ignore[arg-type]
            for a in lignes
        ],
        categories=_categories(),
        courriel_par_defaut=bool(ctx.configuration.smtp_host and ctx.configuration.email_to),
    )


@routeur.get("/moi/notifications", summary="Mes notifications : canaux par catégorie")
async def lire_notifications(bd: BdDep, ctx: CtxDep, connecte: ConnecteDep) -> NotificationsLues:
    return await _notifications(bd, ctx, connecte.id)


@routeur.put("/moi/notifications", summary="Choisir mes canaux de notification par catégorie")
async def modifier_notifications(
    corps: NotificationsSaisie, bd: BdDep, ctx: CtxDep, connecte: ConnecteDep
) -> NotificationsLues:
    """Remplace les abonnements du compte. Le courriel part à l'adresse donnée ; les autres
    canaux (mobile, Slack ou Teams, issue GitHub) vers la destination réglée au déploiement
    (session 25). Une question qui arrête le travail, et toute escalade Budget ou Sécurité,
    est envoyée aussitôt ; les autres sont regroupées dans le récapitulatif quotidien."""
    paires = sorted({(a.categorie, a.canal) for a in corps.abonnements})
    if any(canal == CANAL_COURRIEL for _, canal in paires) and not corps.courriel:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Indiquez une adresse de courriel pour recevoir des notifications par courriel.",
        )
    await bd.execute(
        delete(AbonnementNotif).where(
            AbonnementNotif.organisation_id == ctx.organisation_id,
            AbonnementNotif.utilisateur_id == connecte.id,
        )
    )
    for categorie, canal in paires:
        bd.add(
            AbonnementNotif(
                organisation_id=ctx.organisation_id,
                utilisateur_id=connecte.id,
                categorie=categorie,
                canal=canal,
                cible=(corps.courriel or "") if canal == CANAL_COURRIEL else "",
            )
        )
    await bd.flush()
    await auditer(
        bd,
        ctx.organisation_id,
        connecte.login,
        "notifications.modifiees",
        donnees={"abonnements": [f"{c}:{k}" for c, k in paires]},
    )
    return await _notifications(bd, ctx, connecte.id)
