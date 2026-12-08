"""Dépôts (repositories) asynchrones, un par agrégat du modèle de données.

Chaque dépôt est lié à une session SQLAlchemy et à une organisation : il ne lit que les
lignes de cette organisation et pose lui-même `organisation_id` sur ce qu'il ajoute. Les
dépôts font `flush` (pour obtenir erreurs de contrainte et valeurs par défaut au plus tôt)
mais jamais `commit` : la transaction appartient à l'appelant (activité Temporal, API).

Ils ne contiennent aucune règle de gestion : les transitions d'état sont décidées par le
domaine (session 04), les dépôts ne font que lire et écrire.
"""

import uuid
from collections.abc import Sequence
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from cadence.controles.modele import BilanControles
from cadence.controles.presentation import TYPE_EVENEMENT as TYPE_CONTROLES
from cadence.controles.presentation import depuis_donnees
from cadence.persistance.modeles import (
    AbonnementNotif,
    Agent,
    Base,
    Cout,
    Decision,
    Dependance,
    Escalade,
    Evenement,
    Jalon,
    Passe,
    Plan,
    Projet,
    SecretRef,
    Session,
    SessionJalon,
    Specification,
    Verdict,
)


class OrganisationIncoherente(ValueError):
    """Objet rattaché à une autre organisation que celle du dépôt."""


class _Repository:
    """Accès commun : filtrage par organisation et ajout."""

    def __init__(self, bd: AsyncSession, organisation_id: uuid.UUID) -> None:
        self.bd = bd
        self.organisation_id = organisation_id

    async def _ajouter[M: Base](self, objet: M) -> M:
        if objet.organisation_id is None:
            objet.organisation_id = self.organisation_id
        elif objet.organisation_id != self.organisation_id:
            raise OrganisationIncoherente(
                f"{type(objet).__name__} appartient à une autre organisation que le dépôt"
            )
        self.bd.add(objet)
        await self.bd.flush()
        await self.bd.refresh(objet)  # valeurs posées par la base (défauts, horodatages)
        return objet

    async def _obtenir[M: Base](self, modele: type[M], identifiant: uuid.UUID) -> M | None:
        return await self._premier(modele, modele.id == identifiant)

    async def _premier[M: Base](self, modele: type[M], *criteres: ColumnElement[bool]) -> M | None:
        requete = select(modele).where(modele.organisation_id == self.organisation_id, *criteres)
        return (await self.bd.scalars(requete.limit(1))).first()

    async def _lister[M: Base](
        self,
        modele: type[M],
        *criteres: ColumnElement[bool],
        ordre: Sequence[Any] = (),
        limite: int | None = None,
    ) -> list[M]:
        requete = select(modele).where(modele.organisation_id == self.organisation_id, *criteres)
        requete = requete.order_by(*ordre, modele.id).limit(limite)
        return list(await self.bd.scalars(requete))


class ProjetRepository(_Repository):
    """Projet, spécifications, plans et jalons humains."""

    async def ajouter(self, projet: Projet) -> Projet:
        return await self._ajouter(projet)

    async def obtenir(self, projet_id: uuid.UUID) -> Projet | None:
        return await self._obtenir(Projet, projet_id)

    async def lister(self) -> list[Projet]:
        return await self._lister(Projet, ordre=(Projet.nom,))

    async def ajouter_specification(self, specification: Specification) -> Specification:
        return await self._ajouter(specification)

    async def derniere_specification(self, projet_id: uuid.UUID) -> Specification | None:
        resultat = await self._lister(
            Specification,
            Specification.projet_id == projet_id,
            ordre=(Specification.version.desc(),),
            limite=1,
        )
        return resultat[0] if resultat else None

    async def ajouter_plan(self, plan: Plan) -> Plan:
        return await self._ajouter(plan)

    async def plan_approuve(self, projet_id: uuid.UUID) -> Plan | None:
        return await self._premier(Plan, Plan.projet_id == projet_id, Plan.etat == "APPROUVE")

    async def ajouter_jalon(self, jalon: Jalon) -> Jalon:
        return await self._ajouter(jalon)

    async def jalons(self, projet_id: uuid.UUID) -> list[Jalon]:
        return await self._lister(Jalon, Jalon.projet_id == projet_id, ordre=(Jalon.code,))


class SessionRepository(_Repository):
    """Sessions du plan, leurs dépendances et leurs jalons."""

    async def ajouter(self, session: Session) -> Session:
        return await self._ajouter(session)

    async def obtenir(self, session_id: uuid.UUID) -> Session | None:
        return await self._obtenir(Session, session_id)

    async def par_numero(self, projet_id: uuid.UUID, numero: str) -> Session | None:
        return await self._premier(
            Session, Session.projet_id == projet_id, Session.numero == numero
        )

    async def lister(self, projet_id: uuid.UUID, etat: str | None = None) -> list[Session]:
        criteres = [Session.projet_id == projet_id]
        if etat is not None:
            criteres.append(Session.etat == etat)
        return await self._lister(Session, *criteres, ordre=(Session.numero,))

    async def ajouter_dependance(
        self, session_id: uuid.UUID, depend_de_session_id: uuid.UUID
    ) -> Dependance:
        return await self._ajouter(
            Dependance(session_id=session_id, depend_de_session_id=depend_de_session_id)
        )

    async def dependances(self, session_id: uuid.UUID) -> list[Session]:
        """Sessions dont dépend `session_id`."""
        cibles = select(Dependance.depend_de_session_id).where(
            Dependance.session_id == session_id,
            Dependance.organisation_id == self.organisation_id,
        )
        return await self._lister(Session, Session.id.in_(cibles), ordre=(Session.numero,))

    async def lier_jalon(self, session_id: uuid.UUID, jalon_id: uuid.UUID) -> SessionJalon:
        return await self._ajouter(SessionJalon(session_id=session_id, jalon_id=jalon_id))

    async def jalons(self, session_id: uuid.UUID) -> list[Jalon]:
        cibles = select(SessionJalon.jalon_id).where(
            SessionJalon.session_id == session_id,
            SessionJalon.organisation_id == self.organisation_id,
        )
        return await self._lister(Jalon, Jalon.id.in_(cibles), ordre=(Jalon.code,))


class PasseRepository(_Repository):
    """Passes d'agent et verdicts de recette."""

    async def ajouter(self, passe: Passe) -> Passe:
        return await self._ajouter(passe)

    async def obtenir(self, passe_id: uuid.UUID) -> Passe | None:
        return await self._obtenir(Passe, passe_id)

    async def lister(self, session_id: uuid.UUID) -> list[Passe]:
        return await self._lister(Passe, Passe.session_id == session_id)

    async def enregistrer_verdict(self, verdict: Verdict) -> Verdict:
        return await self._ajouter(verdict)

    async def verdict(self, passe_id: uuid.UUID) -> Verdict | None:
        return await self._premier(Verdict, Verdict.passe_id == passe_id)

    async def controles(self, passe_id: uuid.UUID) -> BilanControles | None:
        """Résultat des contrôles après passe (dernier événement `passe.controles`)."""
        evenements = await self._lister(
            Evenement, Evenement.passe_id == passe_id, Evenement.type == TYPE_CONTROLES
        )
        return depuis_donnees(evenements[-1].donnees) if evenements else None


class EscaladeRepository(_Repository):
    """Escalades au porteur et décisions qui y répondent."""

    async def ajouter(self, escalade: Escalade) -> Escalade:
        return await self._ajouter(escalade)

    async def obtenir(self, escalade_id: uuid.UUID) -> Escalade | None:
        return await self._obtenir(Escalade, escalade_id)

    async def ouvertes(self, projet_id: uuid.UUID) -> list[Escalade]:
        return await self._lister(
            Escalade, Escalade.projet_id == projet_id, Escalade.etat == "OUVERTE"
        )

    async def enregistrer_decision(self, decision: Decision) -> Decision:
        return await self._ajouter(decision)

    async def decision(self, escalade_id: uuid.UUID) -> Decision | None:
        return await self._premier(Decision, Decision.escalade_id == escalade_id)


class JournalRepository(_Repository):
    """Journal des événements, en ajout seul : ni modification ni suppression."""

    async def ajouter(
        self,
        projet_id: uuid.UUID,
        type: str,
        acteur: str,
        donnees: dict[str, Any] | None = None,
        session_id: uuid.UUID | None = None,
        passe_id: uuid.UUID | None = None,
    ) -> Evenement:
        return await self._ajouter(
            Evenement(
                projet_id=projet_id,
                session_id=session_id,
                passe_id=passe_id,
                type=type,
                acteur=acteur,
                donnees=donnees or {},
            )
        )

    async def lister(
        self,
        projet_id: uuid.UUID,
        session_id: uuid.UUID | None = None,
        limite: int | None = None,
    ) -> list[Evenement]:
        """Événements dans l'ordre de création (les UUID v7 sont croissants)."""
        criteres = [Evenement.projet_id == projet_id]
        if session_id is not None:
            criteres.append(Evenement.session_id == session_id)
        return await self._lister(Evenement, *criteres, limite=limite)


class CoutRepository(_Repository):
    """Coûts mesurés ou estimés."""

    async def ajouter(self, cout: Cout) -> Cout:
        return await self._ajouter(cout)

    async def lister(self, projet_id: uuid.UUID) -> list[Cout]:
        return await self._lister(Cout, Cout.projet_id == projet_id)

    async def total_eur(self, projet_id: uuid.UUID, depuis: datetime | None = None) -> Decimal:
        requete = select(func.coalesce(func.sum(Cout.montant_eur), 0)).where(
            Cout.organisation_id == self.organisation_id, Cout.projet_id == projet_id
        )
        if depuis is not None:
            requete = requete.where(Cout.cree_le >= depuis)
        total = await self.bd.scalar(requete)
        return Decimal(total if total is not None else 0)


class AgentRepository(_Repository):
    """Catalogue des modèles disponibles."""

    async def ajouter(self, agent: Agent) -> Agent:
        return await self._ajouter(agent)

    async def obtenir(self, agent_id: uuid.UUID) -> Agent | None:
        return await self._obtenir(Agent, agent_id)

    async def lister(self, inclure_exclus: bool = False) -> list[Agent]:
        criteres = [] if inclure_exclus else [Agent.exclu.is_(False)]
        return await self._lister(
            Agent, *criteres, ordre=(Agent.fournisseur, Agent.modele, Agent.adaptateur)
        )


class SecretRefRepository(_Repository):
    """Références aux secrets du coffre (noms et emplacements, jamais les valeurs)."""

    async def ajouter(self, secret: SecretRef) -> SecretRef:
        return await self._ajouter(secret)

    async def lister(self, projet_id: uuid.UUID) -> list[SecretRef]:
        return await self._lister(
            SecretRef, SecretRef.projet_id == projet_id, ordre=(SecretRef.nom,)
        )

    async def par_nom(self, projet_id: uuid.UUID, nom: str) -> SecretRef | None:
        return await self._premier(
            SecretRef, SecretRef.projet_id == projet_id, SecretRef.nom == nom
        )


class AbonnementNotifRepository(_Repository):
    """Abonnements des utilisateurs aux notifications, par catégorie et canal."""

    async def ajouter(self, abonnement: AbonnementNotif) -> AbonnementNotif:
        return await self._ajouter(abonnement)

    async def pour_categorie(self, categorie: str) -> list[AbonnementNotif]:
        return await self._lister(AbonnementNotif, AbonnementNotif.categorie == categorie)
