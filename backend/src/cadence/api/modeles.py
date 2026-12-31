"""Modèles d'un accès : ce que l'écran propose, et ce que le porteur ajoute ou retire (S-32).

La clé et les limites d'un accès ne sont jamais touchées ici. Un modèle ne s'ajoute que s'il est
publié par le fournisseur, annoncé par la CLI officielle ou confirmé par un essai volontaire.
"""

import uuid
from collections.abc import Collection, Sequence
from datetime import UTC, datetime
from decimal import Decimal
from functools import lru_cache

from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from cadence.adaptateurs.interface import IssueEssai
from cadence.api.contexte import Contexte
from cadence.api.routes.systeme import grille_tarifaire
from cadence.api.schemas import EssaiModeleLu, ModeleProposeLu, PrixLu
from cadence.catalogue.annonces import nom_source
from cadence.catalogue.commande import enregistrer
from cadence.catalogue.construction import AccesDeclare, construire, modele_d_un_autre_editeur
from cadence.catalogue.equivalences import Equivalences, nom_principal
from cadence.catalogue.sources import ModeleDecouvert, Prix
from cadence.catalogue.usages import usages
from cadence.catalogue.veille import (
    ModeleSuivi,
    Nature,
    comparer,
    etat_du_json,
    etat_en_json,
    nom_ecarte,
    trouver,
)
from cadence.persistance.cles import ACTIF, modeles_de
from cadence.persistance.fournisseurs import grille_de, nom_servi
from cadence.persistance.modeles import (
    Acces,
    Agent,
    AnnonceModele,
    ListeModeles,
    Passe,
    Projet,
    Session,
)
from cadence.prompts.references import charger

ETATS_FINAUX = ("FUSIONNEE", "ABANDONNEE")


@lru_cache(maxsize=1)
def nombre_de_references() -> int:
    """Sessions de référence d'une évaluation : une passe chacune."""
    return len(charger())


def _conflit(message: str) -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, message)


async def liste_de(
    bd: AsyncSession, organisation_id: uuid.UUID, fournisseur: str, type_acces: str
) -> ListeModeles | None:
    ligne: ListeModeles | None = await bd.scalar(
        select(ListeModeles).where(
            ListeModeles.organisation_id == organisation_id,
            ListeModeles.fournisseur == fournisseur,
            ListeModeles.type_acces == type_acces,
        )
    )
    return ligne


async def agents_de(
    bd: AsyncSession, organisation_id: uuid.UUID, fournisseur: str, type_acces: str
) -> dict[str, Agent]:
    lignes = await bd.scalars(
        select(Agent).where(
            Agent.organisation_id == organisation_id,
            Agent.fournisseur == fournisseur,
            Agent.type_acces == type_acces,
        )
    )
    return {a.modele: a for a in lignes}


async def equivalences_de(
    bd: AsyncSession, organisation_id: uuid.UUID
) -> dict[tuple[str, str], Equivalences]:
    """Noms déclarés équivalents, par fournisseur et type d'accès : jamais de l'un à l'autre."""
    listes = await bd.scalars(
        select(ListeModeles).where(ListeModeles.organisation_id == organisation_id)
    )
    return {
        (li.fournisseur, li.type_acces): Equivalences.de_l_etat(etat_du_json(li.modeles))
        for li in listes
    }


async def session_imposant(
    bd: AsyncSession, organisation_id: uuid.UUID, agents: Collection[uuid.UUID]
) -> int | None:
    """Première session en cours à laquelle un de ces modèles est imposé."""
    numero: int | None = await bd.scalar(
        select(Session.numero)
        .where(
            Session.organisation_id == organisation_id,
            Session.modele_impose.in_(agents),
            Session.etat.not_in(ETATS_FINAUX),
        )
        .order_by(Session.numero)
        .limit(1)
    )
    return numero


def prix_lu(prix: Prix | None) -> PrixLu | None:
    return PrixLu(entree=prix.entree, sortie=prix.sortie) if prix is not None else None


def essai_lu(liste: ListeModeles | None, modele: str) -> EssaiModeleLu | None:
    brut = liste.essais.get(modele) if liste is not None else None
    return EssaiModeleLu.model_validate(brut) if brut else None


def _repond(liste: ListeModeles | None, modele: str) -> bool:
    essai = essai_lu(liste, modele)
    return essai is not None and essai.resultat == IssueEssai.VALIDE.value


def cout_evaluation(ctx: Contexte, modele: str) -> Decimal | None:
    """`None` : inconnu, jamais 0."""
    grille = grille_tarifaire(ctx.configuration.grille_tarifaire)
    par_passe = grille.defaut_du_modele(modele)
    return par_passe * nombre_de_references() if par_passe is not None else None


async def modeles_proposes(
    bd: AsyncSession, ctx: Contexte, acces: Acces, liste: ListeModeles | None
) -> list[ModeleProposeLu]:
    """Modèles déclarés d'abord, puis ceux que l'accès pourrait servir. Les noms équivalents d'un
    modèle à ajouter tiennent en une ligne ; un nom déjà déclaré garde la sienne."""
    agents = await agents_de(bd, ctx.organisation_id, acces.fournisseur, acces.type_acces)
    etat = etat_du_json(liste.modeles) if liste is not None else {}
    declares = set(acces.modeles)
    essayes = set(liste.essais) if liste is not None else set()
    abonnement = acces.type_acces == "abonnement"
    exclus = {a.modele for a in agents.values() if a.exclu}
    servis = await ctx.servis.lire(ctx.passerelle) if not abonnement else None
    grille = await grille_de(
        bd, ctx.organisation_id, grille_tarifaire(ctx.configuration.grille_tarifaire)
    )
    memes = Equivalences.de_l_etat(etat)
    candidats = declares | essayes | {m.modele for m in etat.values() if m.proposable and m.present}
    principaux = {n: nom_principal(memes.noms(n) & candidats, declares) for n in candidats}
    noms = declares | set(principaux.values())
    proposes = []
    for nom in sorted(noms, key=lambda n: (n not in declares, n)):
        m = trouver(etat, nom)
        agent = agents.get(nom)
        proposes.append(
            ModeleProposeLu(
                modele=nom,
                autres_noms=memes.autres(nom),
                nom_principal=principaux[nom],
                nom=m.nom if m else None,
                contexte_max=(m.contexte_max if m else None)
                or (agent.contexte_max if agent else None),
                prix=prix_lu(m.prix) if m and not abonnement else None,
                obsolete=m.obsolete if m else False,
                retrait_le=m.retrait_le if m else None,
                remplacant=m.remplacant if m else None,
                retire=_retire(m, agent),
                annonce=m is not None and m.present,
                declare=nom in declares,
                exclu=nom in exclus,
                exclu_sous=(
                    nom_ecarte(m, exclus) or memes.parmi(nom, exclus)
                    if nom not in declares and nom not in exclus
                    else None
                ),
                servi=(
                    (nom_servi(acces, nom) or "") in servis
                    if servis is not None and nom in declares
                    else None
                ),
                tarif_connu=None if abonnement else grille.facturable(acces.fournisseur, nom),
                essai=essai_lu(liste, nom),
                cout_evaluation_eur=None if abonnement else cout_evaluation(ctx, nom),
            )
        )
    return proposes


def _retire(m: ModeleSuivi | None, agent: Agent | None) -> bool:
    return (m is not None and m.retire_le is not None) or (
        agent is not None and agent.retire_le is not None
    )


async def refuser_autre_editeur(
    bd: AsyncSession,
    organisation_id: uuid.UUID,
    fournisseur: str,
    type_acces: str,
    modeles: Collection[str],
) -> None:
    """422 si un de ces modèles est celui d'un autre éditeur : d'après son nom ou, pour un
    abonnement, parce que seul l'outil d'un autre éditeur l'annonce."""
    etrangers = [m for m in sorted(modeles) if modele_d_un_autre_editeur(fournisseur, m)]
    if not etrangers and type_acces == "abonnement" and modeles:
        annonces: dict[str, set[str]] = {}
        for liste in await bd.scalars(
            select(ListeModeles).where(
                ListeModeles.organisation_id == organisation_id,
                ListeModeles.type_acces == type_acces,
            )
        ):
            etat = etat_du_json(liste.modeles)
            for m in modeles:
                if (suivi := trouver(etat, m)) is not None and suivi.present:
                    annonces.setdefault(m, set()).add(liste.fournisseur)
        etrangers = sorted(m for m, noms in annonces.items() if fournisseur not in noms)
    if etrangers:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"« {etrangers[0]} » n'est pas un modèle de {nom_source(fournisseur, '')} : choisissez "
            "un modèle de cet éditeur, ou ajoutez un accès chez le sien.",
        )


def _verifier_ajout(
    acces: Acces,
    modele: str,
    liste: ListeModeles | None,
    agent: Agent | None,
    exclus: Collection[str],
    memes: Equivalences,
) -> ModeleSuivi | None:
    """L'entrée du fournisseur pour ce modèle, ou 409 en disant pourquoi il ne s'ajoute pas."""
    if modele in exclus:
        raise _conflit(f"Le modèle « {modele} » est exclu : réintégrez-le avant de l'ajouter.")
    m = trouver(etat_du_json(liste.modeles), modele) if liste is not None else None
    if (autre := nom_ecarte(m, exclus) or memes.parmi(modele, exclus)) is not None:
        raise _conflit(
            f"« {modele} » est un autre nom de « {autre} », que vous avez exclu : réintégrez-le "
            "avant de l'ajouter."
        )
    abonnement = acces.type_acces == "abonnement"
    if abonnement and _repond(liste, modele):
        return m
    if _retire(m, agent) and not abonnement:
        raise _conflit(f"Le modèle « {modele} » a été retiré par son fournisseur.")
    if m is None or not m.present:
        raise _conflit(
            f"La CLI officielle n'annonce pas « {modele} » : testez-le d'abord dans cet accès."
            if abonnement
            else f"« {modele} » n'est pas dans la dernière liste lue chez ce fournisseur : "
            "vérifiez les modèles, puis réessayez."
        )
    if not m.appel_outils:
        raise _conflit(
            f"Le modèle « {modele} » n'appelle pas d'outils : un agent ne peut pas l'utiliser."
        )
    return m


async def _verifier_retrait(
    bd: AsyncSession, acces: Acces, retires: Collection[str], agents: Sequence[Agent]
) -> None:
    # Une limite de la clé reste utile tant qu'un autre projet se sert de ce modèle.
    plus_servis = set(retires) - set(await modeles_de(bd, acces.cle_id, sauf=acces.id))
    if limites := {q.get("modele") for q in acces.quotas} & plus_servis:
        raise _conflit(
            f"Une limite de cet accès porte sur « {min(limites)} » : retirez-la d'abord."
        )
    await refuser_si_impose(bd, acces, agents)


async def refuser_si_impose(bd: AsyncSession, acces: Acces, agents: Sequence[Agent]) -> None:
    """Un modèle imposé à une session en cours ne se retire pas sous elle."""
    if not agents:
        return
    impose = (
        await bd.execute(
            select(Session.numero, Agent.modele)
            .join(Agent, Agent.id == Session.modele_impose)
            .where(
                Session.organisation_id == acces.organisation_id,
                Session.projet_id == acces.projet_id,
                Session.modele_impose.in_([a.id for a in agents]),
                Session.etat.not_in(ETATS_FINAUX),
            )
            .order_by(Session.numero)
            .limit(1)
        )
    ).first()
    if impose is not None:
        raise _conflit(
            f"Le modèle « {impose[1]} » est imposé à la session {impose[0]} : "
            "rétablissez d'abord le choix automatique."
        )


async def _jamais_utilises(
    bd: AsyncSession, acces: Acces, modeles: Collection[str]
) -> frozenset[str]:
    """Modèles qu'aucun projet actif ne déclare et qu'aucune passe n'a employés : les seuls à
    mettre à l'essai. Un modèle déjà au travail garde ses rôles quand on l'ajoute ailleurs."""
    org = acces.organisation_id
    declares = await bd.scalars(
        select(Acces.modeles)
        .join(Projet, Projet.id == Acces.projet_id)
        .where(
            Acces.organisation_id == org,
            Acces.fournisseur == acces.fournisseur,
            Acces.type_acces == acces.type_acces,
            Projet.archive_le.is_(None),
            ACTIF,
        )
    )
    passes = await bd.scalars(
        select(Passe.modele)
        .where(Passe.organisation_id == org, Passe.modele.in_(modeles))
        .distinct()
    )
    connus = {m for liste in declares for m in liste} | set(passes)
    return frozenset(modeles) - connus


async def changer_modeles(
    bd: AsyncSession,
    ctx: Contexte,
    acces: Acces,
    ajoutes: Collection[str],
    retires: Collection[str],
    assistant_seulement: Collection[str] = (),
) -> None:
    """Change la liste des modèles d'un accès, déjà verrouillé par l'appelant.

    Un modèle ajouté entre au catalogue au niveau 1 (aucun niveau mesuré), à l'essai s'il n'a
    jamais servi : ni planification ni vérification finale sans l'accord du porteur. Un modèle
    retiré y reste, avec son historique, mais aucun accès ne le sert plus. `assistant_seulement` :
    modèles ajoutés que les agents ne prendront jamais (voir `reserver_a_l_assistant`)."""
    if commun := set(ajoutes) & set(retires):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"« {min(commun)} » est à la fois ajouté et retiré.",
        )
    org = ctx.organisation_id
    nouveaux = sorted(set(ajoutes) - set(acces.modeles))
    await refuser_autre_editeur(bd, org, acces.fournisseur, acces.type_acces, nouveaux)
    agents = await agents_de(bd, org, acces.fournisseur, acces.type_acces)
    liste = await liste_de(bd, org, acces.fournisseur, acces.type_acces)
    await _verifier_retrait(bd, acces, retires, [agents[m] for m in retires if m in agents])
    if hors := set(assistant_seulement) - set(ajoutes):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"« {min(hors)} » n'est pas ajouté : il ne peut pas être réservé à l'assistant.",
        )
    memes = Equivalences.de_l_etat(etat_du_json(liste.modeles) if liste is not None else {})
    exclus = {a.modele for a in agents.values() if a.exclu}
    gardes = set(acces.modeles) - set(retires)
    decouverts = []
    for modele in nouveaux:
        if (jumeau := memes.parmi(modele, gardes)) is not None:
            raise _conflit(
                f"« {modele} » et « {jumeau} » sont deux noms du même modèle : gardez-en un seul."
            )
        gardes.add(modele)
        ecartes = () if modele in assistant_seulement else exclus
        m = _verifier_ajout(acces, modele, liste, agents.get(modele), ecartes, memes)
        if m is not None:
            decouverts.append(
                ModeleDecouvert(
                    acces.fournisseur, modele, m.contexte_max, m.appel_outils, m.obsolete
                )
            )
    modeles = sorted((set(acces.modeles) | set(nouveaux)) - set(retires))
    if not modeles:
        raise _conflit("Un accès garde au moins un modèle. Pour ne plus s'en servir, excluez-le.")
    acces.modeles = [m for m in modeles if m not in nouveaux]
    if nouveaux:
        await inscrire_au_catalogue(bd, acces, decouverts, nouveaux)
    # Un modèle déjà servi par cet accès n'est pas « ajouté » : son usage par les agents se règle
    # par son interrupteur, jamais ici.
    await reserver_a_l_assistant(bd, acces, set(assistant_seulement) & set(nouveaux), memes)


async def reserver_a_l_assistant(
    bd: AsyncSession, acces: Acces, modeles: Collection[str], memes: Equivalences
) -> None:
    """Exclut des agents des modèles qu'on vient d'ajouter, dans la même transaction : aucune
    sélection ne peut les voir utilisables. L'assistant ne les prend que si le porteur les choisit.

    L'exclusion vaut pour toute l'organisation et tous les noms du modèle : refusée si un accès le
    fait déjà travailler, pour ne pas l'arrêter ailleurs sans le dire."""
    if not modeles:
        return
    if acces.type_acces != "cle_api":
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "L'assistant n'utilise jamais un abonnement : ajoutez ce modèle à une clé d'API.",
        )
    org = acces.organisation_id
    noms = memes.etendre(modeles)
    agents = [
        a
        for a in (await agents_de(bd, org, acces.fournisseur, acces.type_acces)).values()
        if a.modele in noms
    ]
    libres = {a.modele for a in agents if not a.exclu}
    for u in await usages(bd, org, acces.fournisseur, acces.type_acces):
        if u.acces_id != acces.id and (partages := libres & set(u.modeles)):
            raise _conflit(
                f"« {min(partages)} » sert déjà aux agents par l'accès « {u.acces} » du projet "
                f"« {u.projet} ». Pour le réserver à l'assistant, excluez-le d'abord dans "
                "Réglages, section Modèles."
            )
    if (imposee := await session_imposant(bd, org, [a.id for a in agents])) is not None:
        raise _conflit(
            f"Ce modèle est imposé à la session {imposee} : rétablissez d'abord le choix "
            "automatique."
        )
    await bd.execute(
        update(Agent)
        .where(Agent.id.in_([a.id for a in agents]))
        .values(exclu=True)
        .execution_options(synchronize_session="fetch")
    )


async def noter_liste(
    bd: AsyncSession,
    organisation_id: uuid.UUID,
    fournisseur: str,
    lus: Collection[ModeleDecouvert],
    instant: datetime,
) -> None:
    """Point de départ de la veille d'un fournisseur nouveau : la liste que sa clé vient de donner.
    Une liste déjà suivie reste à la veille, qui sait annoncer ce qui y change."""
    comparaison = comparer(None, lus, instant)
    await bd.execute(
        insert(ListeModeles)
        .values(
            organisation_id=organisation_id,
            fournisseur=fournisseur,
            type_acces="cle_api",
            etat="LUE",
            verifiee_le=instant,
            lue_le=instant,
            modeles=etat_en_json(comparaison.etat),
        )
        .on_conflict_do_nothing(index_elements=["organisation_id", "fournisseur", "type_acces"])
    )


async def inscrire_au_catalogue(
    bd: AsyncSession,
    acces: Acces,
    decouverts: Sequence[ModeleDecouvert],
    noms: Sequence[str] | None = None,
) -> None:
    """Ajoute des modèles, déjà vérifiés, à un accès et au catalogue ; à l'essai s'ils n'ont jamais
    servi."""
    nouveaux = sorted(noms if noms is not None else [m.modele for m in decouverts])
    essais = await _jamais_utilises(bd, acces, nouveaux)
    acces.modeles = sorted({*acces.modeles, *nouveaux})
    await enregistrer(
        bd,
        acces.organisation_id,
        construire(
            [AccesDeclare(acces.nom, acces.fournisseur, acces.type_acces, tuple(nouveaux))],
            {acces.fournisseur: decouverts},
        ),
    )
    await bd.execute(
        update(Agent)
        .where(
            Agent.organisation_id == acces.organisation_id,
            Agent.fournisseur == acces.fournisseur,
            Agent.type_acces == acces.type_acces,
            Agent.modele.in_(essais),
        )
        .values(ajoute_le=datetime.now(UTC))
        .execution_options(synchronize_session=False)
    )
    # L'annonce a servi : ni l'écran ni le récapitulatif ne la répètent.
    await bd.execute(
        update(AnnonceModele)
        .where(
            AnnonceModele.organisation_id == acces.organisation_id,
            AnnonceModele.fournisseur == acces.fournisseur,
            AnnonceModele.type_acces == acces.type_acces,
            AnnonceModele.modele.in_(nouveaux),
            AnnonceModele.nature == Nature.NOUVEAU.value,
            AnnonceModele.masquee_le.is_(None),
        )
        .values(masquee_le=datetime.now(UTC))
        .execution_options(synchronize_session=False)
    )
