"""Administration : catalogue des agents (exclusion) et comptes autorisés (liste blanche)."""

import uuid
from collections.abc import Sequence

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from cadence.api.contexte import AdminDep, BdDep, ConnecteDep, Contexte, CtxDep, auditer
from cadence.api.depenses import ActiviteAgent, activite_par_agent, depense_lue
from cadence.api.modeles import agents_de, session_imposant
from cadence.api.routes.authentification import confirmer_par_code
from cadence.api.schemas import (
    AgentLu,
    AgentModification,
    UtilisateurCreation,
    UtilisateurLu,
    UtilisateurModification,
)
from cadence.catalogue.equivalences import Equivalences, nom_principal
from cadence.catalogue.evaluation import evaluation_du_json
from cadence.catalogue.listes import equivalences_de
from cadence.catalogue.usages import usages, utilisateurs
from cadence.catalogue.veille import etat_du_json, trouver
from cadence.domaine.selection import Role
from cadence.persistance.depenses import lire_lignes
from cadence.persistance.modeles import Agent, ListeModeles, Utilisateur
from cadence.persistance.repositories import AgentRepository
from cadence.pilotage.activites_selection import a_l_essai, entree_catalogue

routeur = APIRouter(tags=["administration"])


def _utilisateur_lu(u: Utilisateur) -> UtilisateurLu:
    return UtilisateurLu(
        id=u.id,
        login=u.login,
        role=u.role,  # type: ignore[arg-type]  # valeur contrainte par CHECK
        actif=u.actif,
        categories=list(u.categories),
        second_facteur_configure=u.totp_chiffre is not None,
        derniere_connexion=u.derniere_connexion,
    )


async def _agents_lus(bd: AsyncSession, ctx: Contexte, agents: Sequence[Agent]) -> list[AgentLu]:
    """Agents publiés, avec leurs niveaux, les accès qui les servent et leur retrait annoncé."""
    acces = await usages(bd, ctx.organisation_id)
    listes = await bd.scalars(
        select(ListeModeles).where(ListeModeles.organisation_id == ctx.organisation_id)
    )
    etats = {(li.fournisseur, li.type_acces): etat_du_json(li.modeles) for li in listes}
    memes = {cle: Equivalences.de_l_etat(etat) for cle, etat in etats.items()}
    connus: dict[tuple[str, str], set[str]] = {}
    for f, t, m in await bd.execute(
        select(Agent.fournisseur, Agent.type_acces, Agent.modele).where(
            Agent.organisation_id == ctx.organisation_id
        )
    ):
        connus.setdefault((f, t), set()).add(m)
    declares: dict[tuple[str, str], set[str]] = {}
    for u in acces:
        declares.setdefault((u.fournisseur, u.type_acces), set()).update(u.modeles)
    servis = await ctx.servis.lire(ctx.passerelle)
    activites = activite_par_agent(await lire_lignes(bd, ctx.organisation_id))
    lus = []
    for a in agents:
        cle = (a.fournisseur, a.type_acces)
        suivi = trouver(etats.get(cle, {}), a.modele)
        noms = memes.get(cle, Equivalences()).noms(a.modele)
        entree = entree_catalogue(a)
        activite = activites.get(a.id, ActiviteAgent())
        siens = [u for u in utilisateurs(acces, [a.modele]) if (u.fournisseur, u.type_acces) == cle]
        lus.append(
            AgentLu.model_validate(a).model_copy(
                update={
                    "niveau_developpement": entree.niveau(Role.DEVELOPPEMENT),
                    "niveau_recette": entree.niveau(Role.RECETTE),
                    "mesure": a.taux_validation is not None
                    or bool(evaluation_du_json(a.niveau_par_role)),
                    "acces": list(dict.fromkeys(u.acces for u in siens)),
                    "en_attente": [
                        nom
                        for nom in dict.fromkeys(
                            u.acces
                            for u in siens
                            if servis is not None
                            and a.type_acces == "cle_api"
                            and (u.noms.get(a.modele) or "") not in servis
                        )
                    ],
                    "autres_noms": sorted(noms - {a.modele}),
                    "nom_principal": nom_principal(
                        noms & connus.get(cle, {a.modele}), declares.get(cle, ())
                    ),
                    "a_l_essai": a_l_essai(a),
                    "retrait_le": suivi.retrait_le if suivi is not None else None,
                    "passes": activite.passes,
                    "depense_par_session": depense_lue(activite.depense_par_session)
                    if activite.depense_par_session is not None
                    else None,
                }
            )
        )
    return lus


@routeur.get("/agents", summary="Catalogue des agents (modèles) disponibles")
async def lister_agents(bd: BdDep, ctx: CtxDep, _: ConnecteDep) -> list[AgentLu]:
    agents = await AgentRepository(bd, ctx.organisation_id).lister(inclure_exclus=True)
    return await _agents_lus(bd, ctx, agents)


async def meme_modele(bd: AsyncSession, organisation_id: uuid.UUID, agent: Agent) -> list[Agent]:
    """Cet agent, puis ceux que son fournisseur déclare être le même modèle sous un autre nom."""
    cle = (agent.fournisseur, agent.type_acces)
    noms = (await equivalences_de(bd, organisation_id)).get(cle, Equivalences()).noms(agent.modele)
    connus = await agents_de(bd, organisation_id, *cle)
    return [agent, *(connus[n] for n in sorted(noms - {agent.modele}) if n in connus)]


@routeur.patch(
    "/agents/{agent_id}", summary="Exclure ou réintégrer un modèle, sous tous ses noms équivalents"
)
async def modifier_agent(
    agent_id: uuid.UUID, corps: AgentModification, bd: BdDep, ctx: CtxDep, admin: AdminDep
) -> AgentLu:
    agent: Agent | None = await AgentRepository(bd, ctx.organisation_id).obtenir(agent_id)
    if agent is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Agent introuvable.")
    concernes = await meme_modele(bd, ctx.organisation_id, agent)
    if corps.exclu:
        imposee = await session_imposant(bd, ctx.organisation_id, [a.id for a in concernes])
        if imposee is not None:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                f"Ce modèle est imposé à la session {imposee} : retirez-le d'abord.",
            )
    for a in concernes:
        a.exclu = corps.exclu
    await bd.flush()
    await auditer(
        bd,
        ctx.organisation_id,
        admin.login,
        "agent.modifie",
        cible=str(agent_id),
        donnees={
            "modele": agent.modele,
            "exclu": corps.exclu,
            "autres_noms": [a.modele for a in concernes if a is not agent],
        },
    )
    return (await _agents_lus(bd, ctx, [agent]))[0]


@routeur.get("/utilisateurs", summary="Comptes autorisés")
async def lister_utilisateurs(bd: BdDep, ctx: CtxDep, _: AdminDep) -> list[UtilisateurLu]:
    lignes = await bd.scalars(
        select(Utilisateur)
        .where(Utilisateur.organisation_id == ctx.organisation_id)
        .order_by(Utilisateur.login)
    )
    return [_utilisateur_lu(u) for u in lignes]


@routeur.post("/utilisateurs", status_code=201, summary="Autoriser un compte GitHub")
async def ajouter_utilisateur(
    corps: UtilisateurCreation, bd: BdDep, ctx: CtxDep, admin: AdminDep
) -> UtilisateurLu:
    await confirmer_par_code(ctx, admin, corps.code, "utilisateur.ajoute")
    utilisateur = Utilisateur(
        organisation_id=ctx.organisation_id,
        login=corps.login,
        role=corps.role,
        categories=list(corps.categories),
    )
    bd.add(utilisateur)
    try:
        await bd.flush()
    except IntegrityError:
        raise HTTPException(status.HTTP_409_CONFLICT, "Ce compte est déjà autorisé.") from None
    await bd.refresh(utilisateur)
    await auditer(
        bd,
        ctx.organisation_id,
        admin.login,
        "utilisateur.ajoute",
        cible=corps.login,
        donnees={"role": corps.role},
    )
    return _utilisateur_lu(utilisateur)


@routeur.patch("/utilisateurs/{utilisateur_id}", summary="Modifier ou retirer un compte")
async def modifier_utilisateur(
    utilisateur_id: uuid.UUID,
    corps: UtilisateurModification,
    bd: BdDep,
    ctx: CtxDep,
    admin: AdminDep,
) -> UtilisateurLu:
    # Donner un droit, ou de quoi en prendre un, se confirme ; en retirer un reste immédiat.
    if corps.role == "ADMIN" or corps.actif or corps.reinitialiser_second_facteur:
        await confirmer_par_code(ctx, admin, corps.code, "utilisateur.modifie")
    utilisateur = await bd.scalar(
        select(Utilisateur).where(
            Utilisateur.organisation_id == ctx.organisation_id, Utilisateur.id == utilisateur_id
        )
    )
    if utilisateur is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Compte introuvable.")
    if utilisateur.login == admin.login and (corps.actif is False or corps.role == "RELECTEUR"):
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Vous ne pouvez pas retirer vos propres droits."
        )
    changes: dict[str, object] = {}
    if corps.role is not None:
        utilisateur.role = changes["role"] = corps.role
    if corps.actif is not None:
        utilisateur.actif = changes["actif"] = corps.actif
    if corps.categories is not None:
        utilisateur.categories = list(corps.categories)
        changes["categories"] = list(corps.categories)
    if corps.reinitialiser_second_facteur:
        utilisateur.totp_chiffre = None
        utilisateur.totp_active_le = None
        changes["second_facteur"] = "réinitialisé"
    await bd.flush()
    await auditer(
        bd,
        ctx.organisation_id,
        admin.login,
        "utilisateur.modifie",
        cible=utilisateur.login,
        donnees=changes,
    )
    return _utilisateur_lu(utilisateur)
