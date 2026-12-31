"""Ajouter une clé d'API de n'importe quel fournisseur, sans commande (session 34, ADR 0030).

Le parcours de l'écran : choisir le fournisseur, coller la clé, la tester, choisir les modèles,
confirmer leurs tarifs et la limite. La préparation n'enregistre rien ; l'ajout vérifie tout de
nouveau, sans croire ce que l'écran renvoie. La clé suit la règle des Réglages : transmise, chiffrée
par le coffre, jamais rendue. Le worker la porte ensuite dans la passerelle.
"""

import re
import unicodedata
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated

import httpx
from fastapi import APIRouter, HTTPException, Path, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from cadence.adaptateurs.verification_acces import ResultatVerification, Verification
from cadence.api.contexte import AdminDep, BdDep, ConnecteDep, Contexte, CtxDep
from cadence.api.modeles import (
    agents_de,
    inscrire_au_catalogue,
    liste_de,
    noter_liste,
    reserver_a_l_assistant,
)
from cadence.api.pilote import prevenir
from cadence.api.routes.projets import (
    acces_lu,
    consigner,
    controler_acces,
    plafonds_du_projet,
    projet_ou_404,
)
from cadence.api.routes.reglages import (
    acces_ou_404,
    coffre_ou_503,
    reference_de,
    verifier_origine,
)
from cadence.api.schemas import (
    AccesCleCreation,
    AccesEnregistre,
    ChoixFournisseur,
    FournisseurLu,
    ModeleDeLaCle,
    PreparationAcces,
    PreparationLue,
    ServiceSaisi,
    TarifDuModele,
    TarifsDeLAcces,
    TarifsSaisis,
)
from cadence.api.tarifs import (
    confirmer_tarifs,
    fournisseur_lu,
    grille_de_l_organisation,
    tarif_du_fichier,
    tarif_propose,
    tarifs_confirmes,
    taux_lus,
)
from cadence.catalogue.equivalences import Equivalences, nom_principal
from cadence.catalogue.fournisseurs import (
    PREFIXE_SERVICE,
    REGISTRE,
    FournisseurCle,
    service_compatible,
)
from cadence.catalogue.sources import ModeleDecouvert, Prix
from cadence.catalogue.veille import etat_du_json
from cadence.passerelle.sortie_sure import AdresseInvalide, verifier_adresse
from cadence.persistance.cles import ACTIF
from cadence.persistance.fournisseurs import fournisseur_de
from cadence.persistance.modeles import Acces, ServiceCompatible

routeur = APIRouter(tags=["fournisseurs"])

SANS_PASSERELLE = (
    "La passerelle des clés d'API n'est pas installée sur ce serveur : aucune clé d'API ne peut "
    "être utilisée."
)


def _invalide(message: str) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, message)


def _conflit(message: str) -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, message)


def _identifiant(nom: str) -> str:
    """« Groq Cloud » → `service-groq-cloud`."""
    ascii_ = unicodedata.normalize("NFKD", nom).encode("ascii", "ignore").decode().lower()
    simple = re.sub(r"[^a-z0-9]+", "-", ascii_).strip("-")
    if not simple:
        raise _invalide("Donnez à ce service un nom avec des lettres ou des chiffres.")
    return f"{PREFIXE_SERVICE}{simple}"[:50]


async def _service(bd: AsyncSession, ctx: Contexte, saisi: ServiceSaisi) -> FournisseurCle:
    """Service par adresse : déjà connu de l'organisation, ou nouveau (pas encore enregistré)."""
    try:
        adresse = verifier_adresse(saisi.adresse)
    except AdresseInvalide as erreur:
        raise _invalide(str(erreur)) from None
    nom = " ".join(saisi.nom.split())
    f = service_compatible(_identifiant(nom), nom, adresse)
    connu = next((r for r in REGISTRE.values() if r.hote == f.hote), None)
    if connu is not None:
        raise _invalide(f"Cette adresse est celle de {connu.nom} : choisissez-le dans la liste.")
    lignes = await bd.scalars(
        select(ServiceCompatible).where(ServiceCompatible.organisation_id == ctx.organisation_id)
    )
    for ligne in lignes:
        if ligne.adresse == adresse:
            return service_compatible(ligne.identifiant, ligne.nom, ligne.adresse)
        if ligne.identifiant == f.identifiant:
            raise _conflit(
                f"« {ligne.nom} » désigne déjà une autre adresse : choisissez un autre nom."
            )
    return f


async def _choisi(bd: AsyncSession, ctx: Contexte, choix: ChoixFournisseur) -> FournisseurCle:
    if choix.service is not None:
        return await _service(bd, ctx, choix.service)
    f = await fournisseur_de(bd, ctx.organisation_id, choix.fournisseur or "")
    if f is None:
        raise _invalide("Cadence ne connaît pas ce fournisseur : choisissez-le dans la liste.")
    return f


async def _sonder(
    ctx: Contexte, f: FournisseurCle, valeur: str
) -> tuple[Verification, tuple[ModeleDecouvert, ...]]:
    """Teste la clé puis lit les modèles : deux lectures, aucun appel facturé."""
    verification = await ctx.verificateur.verifier(f, "cle_api", valeur)
    if verification.resultat is not ResultatVerification.VALIDE:
        return verification, ()
    try:
        modeles = await ctx.verificateur.modeles(f, valeur)
    except (httpx.HTTPError, ValueError):
        modeles = ()
    if not modeles:
        return (
            Verification(
                ResultatVerification.INJOIGNABLE,
                f"{f.nom} accepte la clé, mais sa liste de modèles est vide ou illisible : "
                "réessayez plus tard.",
            ),
            (),
        )
    return verification, modeles


@dataclass(frozen=True)
class _Pris:
    """Ce qui empêche d'ajouter un modèle, sous chacun des noms que son fournisseur lui donne."""

    memes: Equivalences
    exclus: frozenset[str]
    occupes: frozenset[str]
    """Modèles déjà servis par un autre accès du projet : un modèle n'en a qu'un."""

    def exclu(self, m: ModeleDecouvert) -> bool:
        return not self.exclus.isdisjoint({*self.memes.noms(m.modele), *m.alias})

    def refus(self, m: ModeleDecouvert) -> str | None:
        """Hors exclusion : celle-ci n'empêche pas un ajout pour l'assistant seulement."""
        if m.modele in self.occupes:
            return "Un autre accès du projet le sert déjà."
        if not m.appel_outils:
            return "Il n'utilise pas d'outils : un agent ne peut pas travailler avec lui."
        return None


async def _pris(
    bd: AsyncSession,
    ctx: Contexte,
    projet_id: uuid.UUID,
    fournisseur: str,
    lus: Sequence[ModeleDecouvert],
) -> _Pris:
    memes = Equivalences.des_modeles(lus)
    agents = await agents_de(bd, ctx.organisation_id, fournisseur, "cle_api")
    lignes = await bd.execute(
        select(Acces.fournisseur, Acces.modeles).where(
            Acces.organisation_id == ctx.organisation_id,
            Acces.projet_id == projet_id,
            Acces.type_acces == "cle_api",
            ACTIF,
        )
    )
    occupes: set[str] = set()
    for f, modeles in lignes:
        occupes |= memes.etendre(modeles) if f == fournisseur else set(modeles)
    return _Pris(memes, frozenset(a.modele for a in agents.values() if a.exclu), frozenset(occupes))


EXCLU = "Vous avez exclu ce modèle."


@routeur.get("/fournisseurs", summary="Fournisseurs de modèles joignables par clé d'API")
async def lister_fournisseurs(bd: BdDep, ctx: CtxDep, _: ConnecteDep) -> list[FournisseurLu]:
    services = await bd.scalars(
        select(ServiceCompatible)
        .where(ServiceCompatible.organisation_id == ctx.organisation_id)
        .order_by(ServiceCompatible.nom)
    )
    return [
        *(fournisseur_lu(f) for f in REGISTRE.values()),
        *(fournisseur_lu(service_compatible(s.identifiant, s.nom, s.adresse)) for s in services),
    ]


@routeur.post(
    "/projets/{projet_id}/acces-cle/preparation",
    summary="Tester une clé d'API et lire ses modèles, sans rien enregistrer",
)
async def preparer(
    projet_id: uuid.UUID, corps: PreparationAcces, bd: BdDep, ctx: CtxDep, _: AdminDep
) -> PreparationLue:
    await projet_ou_404(bd, ctx, projet_id)
    f = await _choisi(bd, ctx, corps)
    verification, lus = await _sonder(ctx, f, corps.valeur.get_secret_value())
    pris = await _pris(bd, ctx, projet_id, f.identifiant, lus)
    confirmes = await tarifs_confirmes(bd, ctx.organisation_id, f.identifiant)
    publies = {m.modele: m.prix for m in lus}
    # Une ligne par modèle : ses autres noms déclarés s'y lisent, sans s'ajouter en double.
    proposables = {m.modele for m in lus if m.proposable}

    def principal(m: ModeleDecouvert) -> bool:
        noms = pris.memes.noms(m.modele) & publies.keys()
        return m.modele == nom_principal(noms & proposables or noms)

    return PreparationLue(
        resultat=verification.resultat.value,
        message=verification.message,
        fournisseur=fournisseur_lu(f),
        modeles=[
            ModeleDeLaCle(
                modele=m.modele,
                autres_noms=pris.memes.autres(m.modele),
                nom=m.nom,
                contexte_max=m.contexte_max,
                proposable=m.proposable,
                outils_inconnus=m.outils_inconnus,
                refus=pris.refus(m) or (EXCLU if pris.exclu(m) else None),
                exclu=pris.refus(m) is None and pris.exclu(m),
                tarif=confirmes.get(m.modele)
                or tarif_propose(f, (m.modele, *pris.memes.autres(m.modele)), publies),
            )
            for m in lus
            if principal(m)
        ],
        taux=await taux_lus(ctx) if lus else [],
    )


def _choix_des_modeles(
    noms: Sequence[str],
    lus: Sequence[ModeleDecouvert],
    pris: _Pris,
    assistant_seulement: Sequence[str],
) -> list[ModeleDecouvert]:
    par_nom = {m.modele: m for m in lus}
    choisis: list[ModeleDecouvert] = []
    for nom in sorted(set(noms)):
        m = par_nom.get(nom)
        if m is None:
            raise _conflit(f"« {nom} » n'est pas dans la liste de modèles de cette clé.")
        exclu = pris.exclu(m) and nom not in assistant_seulement
        if (refus := pris.refus(m) or (EXCLU if exclu else None)) is not None:
            raise _conflit(f"« {nom} » ne peut pas être ajouté. {refus}")
        if (jumeau := pris.memes.parmi(nom, [c.modele for c in choisis])) is not None:
            raise _conflit(
                f"« {nom} » et « {jumeau} » sont deux noms du même modèle : gardez-en un seul."
            )
        choisis.append(m)
    return choisis


@routeur.post(
    "/projets/{projet_id}/acces-cle",
    status_code=201,
    summary="Ajouter une clé d'API : Cadence la met elle-même en service",
)
async def ajouter(
    projet_id: uuid.UUID, corps: AccesCleCreation, bd: BdDep, ctx: CtxDep, admin: AdminDep
) -> AccesEnregistre:
    coffre = coffre_ou_503(ctx)
    if ctx.passerelle is None:
        raise _conflit(SANS_PASSERELLE)
    projet = await projet_ou_404(bd, ctx, projet_id)
    f = await _choisi(bd, ctx, corps)
    if fournisseur_lu(f).abonnement_aussi:
        verifier_origine("cle_api", corps.origine_cle)
    if en_trop := {t.modele for t in corps.tarifs} - set(corps.modeles):
        raise _invalide(f"Un tarif porte sur un modèle non choisi : « {min(en_trop)} ».")
    if en_trop := set(corps.modeles_assistant_seulement) - set(corps.modeles):
        raise _invalide(f"Un modèle réservé à l'assistant n'est pas choisi : « {min(en_trop)} ».")
    valeur = corps.valeur.get_secret_value()
    verification, lus = await _sonder(ctx, f, valeur)
    if verification.resultat is not ResultatVerification.VALIDE:
        raise _conflit(f"Rien n'a été ajouté. {verification.message}")
    pris = await _pris(bd, ctx, projet_id, f.identifiant, lus)
    choisis = _choix_des_modeles(corps.modeles, lus, pris, corps.modeles_assistant_seulement)
    if f.libre:
        await _enregistrer_service(bd, ctx, f)
    maintenant = datetime.now(UTC)
    acces = Acces(
        organisation_id=ctx.organisation_id,
        projet_id=projet_id,
        nom=corps.nom,
        fournisseur=f.identifiant,
        type_acces="cle_api",
        modeles=[],
        plafond_mensuel_eur=corps.plafond_mensuel_eur,
        arret_pct=Decimal(100),
        quotas=[],
        verification=verification.resultat.value,
        verification_detail=verification.message,
        verifie_le=maintenant,
        service_revision=1,
        # Réglé par Cadence dès le départ : jamais sous le nom d'un accès réglé par fichier.
        service_faite=0,
    )
    controler_acces(await plafonds_du_projet(bd, ctx, projet), acces)
    bd.add(acces)
    try:
        await bd.flush()
    except IntegrityError:
        raise _conflit(f"Un accès « {corps.nom} » existe déjà.") from None
    ref = await reference_de(bd, ctx, acces)
    await coffre.ranger(bd, ctx.organisation_id, ref.id, valeur)
    del valeur
    await noter_liste(bd, ctx.organisation_id, f.identifiant, lus, maintenant)
    await inscrire_au_catalogue(bd, acces, choisis)
    await reserver_a_l_assistant(bd, acces, corps.modeles_assistant_seulement, pris.memes)
    if corps.tarifs:
        await confirmer_tarifs(bd, ctx, f, corps.tarifs, admin.login)
    await bd.refresh(acces)
    await consigner(
        bd,
        ctx,
        admin,
        "acces.cree",
        projet_id,
        {
            "acces": acces.nom,
            "fournisseur": f.nom,
            "type_acces": "cle_api",
            "modeles": acces.modeles,
            "modeles_assistant_seulement": sorted(set(corps.modeles_assistant_seulement)),
            "origine_cle": corps.origine_cle,
        },
        cible=str(acces.id),
    )
    lu = await acces_lu(bd, ctx, acces)
    await bd.commit()
    _, joignable = await prevenir(ctx.pilote.synchroniser_passerelle())
    return AccesEnregistre(**lu.model_dump(), moteur_joignable=joignable)


async def _enregistrer_service(bd: AsyncSession, ctx: Contexte, f: FournisseurCle) -> None:
    if await fournisseur_de(bd, ctx.organisation_id, f.identifiant) is not None:
        return
    bd.add(
        ServiceCompatible(
            organisation_id=ctx.organisation_id,
            identifiant=f.identifiant,
            nom=f.nom,
            adresse=f.api_base,
        )
    )
    try:
        await bd.flush()
    except IntegrityError:
        raise _conflit("Ce service vient d'être ajouté : réessayez.") from None


# --- Tarifs d'un accès existant --------------------------------------------------------------


AccesId = Annotated[uuid.UUID, Path()]


async def _acces_par_cle(
    bd: AsyncSession, ctx: Contexte, projet_id: uuid.UUID, acces_id: uuid.UUID
) -> tuple[Acces, FournisseurCle]:
    await projet_ou_404(bd, ctx, projet_id)
    acces = await acces_ou_404(bd, ctx, projet_id, acces_id)
    if acces.type_acces != "cle_api":
        raise _conflit("Un abonnement n'a pas de tarif par modèle.")
    f = await fournisseur_de(bd, ctx.organisation_id, acces.fournisseur)
    if f is None:
        raise _conflit("Cadence ne connaît pas le fournisseur de cet accès.")
    return acces, f


async def _derniere_liste(
    bd: AsyncSession, ctx: Contexte, f: FournisseurCle
) -> tuple[dict[str, Prix], Equivalences]:
    """Prix de la dernière liste lue par la veille (OpenRouter les y publie), noms équivalents."""
    liste = await liste_de(bd, ctx.organisation_id, f.identifiant, "cle_api")
    etat = etat_du_json(liste.modeles) if liste is not None else {}
    prix = {nom: m.prix for nom, m in etat.items() if m.prix is not None}
    return prix, Equivalences.de_l_etat(etat)


@routeur.get(
    "/projets/{projet_id}/acces/{acces_id}/tarifs", summary="Tarifs des modèles d'un accès"
)
async def lire_tarifs(
    projet_id: uuid.UUID, acces_id: AccesId, bd: BdDep, ctx: CtxDep, _: ConnecteDep
) -> TarifsDeLAcces:
    acces, f = await _acces_par_cle(bd, ctx, projet_id, acces_id)
    confirmes = await tarifs_confirmes(bd, ctx.organisation_id, f.identifiant)
    grille = await grille_de_l_organisation(bd, ctx)
    prix, memes = await _derniere_liste(bd, ctx, f)
    return TarifsDeLAcces(
        fournisseur=fournisseur_lu(f),
        modeles=[
            TarifDuModele(
                modele=m,
                nom_principal=nom_principal(memes.noms(m) & set(acces.modeles)),
                actuel=confirmes.get(m) or tarif_du_fichier(grille, f.identifiant, m),
                propose=tarif_propose(f, (m, *memes.autres(m)), prix),
            )
            for m in sorted(acces.modeles)
        ],
        taux=await taux_lus(ctx),
    )


@routeur.put(
    "/projets/{projet_id}/acces/{acces_id}/tarifs",
    summary="Confirmer les tarifs des modèles d'un accès",
)
async def enregistrer_tarifs(
    projet_id: uuid.UUID,
    acces_id: AccesId,
    corps: TarifsSaisis,
    bd: BdDep,
    ctx: CtxDep,
    admin: AdminDep,
) -> AccesEnregistre:
    acces, f = await _acces_par_cle(bd, ctx, projet_id, acces_id)
    if inconnus := {t.modele for t in corps.tarifs} - set(acces.modeles):
        raise _invalide(f"« {min(inconnus)} » n'est pas un modèle de cet accès.")
    await confirmer_tarifs(bd, ctx, f, corps.tarifs, admin.login)
    await bd.refresh(acces)
    await consigner(
        bd,
        ctx,
        admin,
        "acces.tarifs_confirmes",
        projet_id,
        {
            "acces": acces.nom,
            "tarifs": [t.model_dump(mode="json", exclude_none=True) for t in corps.tarifs],
        },
        cible=str(acces.id),
    )
    lu = await acces_lu(bd, ctx, acces)
    await bd.commit()
    _, joignable = await prevenir(ctx.pilote.synchroniser_passerelle())
    return AccesEnregistre(**lu.model_dump(), moteur_joignable=joignable)
