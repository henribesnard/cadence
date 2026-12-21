"""Import idempotent du plan en base, et relecture de l'état pour régénérer `ROADMAP.md`.

Principe 2 de la spécification (§ 1.4) : la base n'est qu'un index du dépôt et peut être
reconstruite depuis lui. L'import :

- **synchronise la structure** décrite par les en-têtes (nom, environnement, complexité,
  fichiers déclarés, dépendances, jalons liés, libellés des jalons) à chaque appel ;
- **ne pose l'état** (état de session, n° de PR, jalon levé) qu'à la création : ensuite,
  les états ne changent que par la machine à états (principe 3) ;
- **ajoute au journal** (`evenement` de type `journal.ligne`, en ajout seul) chaque ligne
  du journal de `ROADMAP.md` absente ou complétée depuis le dernier import ;
- ne supprime jamais une session absente du plan (elle est signalée) ;
- ne modifie jamais une session finale (fusionnée ou abandonnée), ni ses dépendances ou ses
  jalons : le travail fusionné n'est pas touché par un changement de spécification
  (session 23 ; le contrôle du plan différentiel refuse déjà un tel plan avant la fusion).

Un second import du même plan ne crée, ne modifie ni n'ajoute rien.
"""

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, time
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from cadence.domaine.etats.modele import ETATS_FINAUX, Etat
from cadence.domaine.plan import (
    EtatJalonRoadmap,
    EtatRoadmap,
    EtatSessionRoadmap,
    LigneJournal,
    Plan,
)
from cadence.persistance.modeles import Dependance, Evenement, Jalon, Session, SessionJalon

TYPE_LIGNE_JOURNAL = "journal.ligne"
TYPE_PLAN_IMPORTE = "plan.importe"
ACTEUR_IMPORT = "import-plan"


@dataclass
class RapportImport:
    """Ce que l'import a changé ; tout à zéro pour un import répété."""

    sessions_creees: int = 0
    sessions_modifiees: int = 0
    dependances_ajoutees: int = 0
    dependances_retirees: int = 0
    jalons_crees: int = 0
    jalons_modifies: int = 0
    liens_jalons_ajoutes: int = 0
    liens_jalons_retires: int = 0
    lignes_journal_ajoutees: int = 0
    sessions_absentes_du_plan: list[str] = field(default_factory=list)

    @property
    def a_change(self) -> bool:
        return any(
            valeur for cle, valeur in vars(self).items() if cle != "sessions_absentes_du_plan"
        )


class _Import:
    def __init__(self, bd: AsyncSession, organisation_id: uuid.UUID, projet_id: uuid.UUID):
        self.bd = bd
        self.organisation_id = organisation_id
        self.projet_id = projet_id
        self.rapport = RapportImport()
        self.figees: set[str] = set()
        """Sessions finales déjà en base avant l'import : jamais modifiées (session 23)."""

    async def _lister[M: Session | Jalon](self, modele: type[M]) -> list[M]:
        requete = select(modele).where(
            modele.organisation_id == self.organisation_id, modele.projet_id == self.projet_id
        )
        return list(await self.bd.scalars(requete))

    def _ajouter(self, objet: Any) -> None:
        objet.organisation_id = self.organisation_id
        self.bd.add(objet)

    async def jalons(self, plan: Plan, etat: EtatRoadmap) -> dict[str, Jalon]:
        existants = {jalon.code: jalon for jalon in await self._lister(Jalon)}
        for jalon_plan in plan.jalons:
            jalon = existants.get(jalon_plan.code)
            if jalon is None:
                etat_jalon = etat.jalons.get(jalon_plan.code, EtatJalonRoadmap(leve=False))
                jalon = Jalon(
                    projet_id=self.projet_id,
                    code=jalon_plan.code,
                    libelle=jalon_plan.objet,
                    etat="LEVE" if etat_jalon.leve else "A_FAIRE",
                    leve_le=(
                        datetime.combine(etat_jalon.leve_le, time(), UTC)
                        if etat_jalon.leve_le
                        else None
                    ),
                )
                self._ajouter(jalon)
                existants[jalon.code] = jalon
                self.rapport.jalons_crees += 1
            elif jalon.libelle != jalon_plan.objet:
                jalon.libelle = jalon_plan.objet
                self.rapport.jalons_modifies += 1
        await self.bd.flush()
        return existants

    async def sessions(self, plan: Plan, etat: EtatRoadmap) -> dict[str, Session]:
        existantes = {session.numero: session for session in await self._lister(Session)}
        for session_plan in plan.sessions:
            valeurs = {
                "nom": session_plan.titre,
                "environnement": session_plan.environnement.value,
                "complexite": session_plan.complexite,
                "fichiers_declares": list(session_plan.fichiers_declares),
            }
            session = existantes.get(session_plan.numero)
            if session is None:
                etat_session = etat.sessions.get(
                    session_plan.numero, EtatSessionRoadmap(Etat.PLANIFIEE)
                )
                session = Session(
                    projet_id=self.projet_id,
                    numero=session_plan.numero,
                    etat=etat_session.etat.value,
                    pr_numero=etat_session.pr_numero,
                    **valeurs,
                )
                self._ajouter(session)
                existantes[session.numero] = session
                self.rapport.sessions_creees += 1
            elif Etat(session.etat) in ETATS_FINAUX:
                self.figees.add(session.numero)
                continue
            elif any(getattr(session, cle) != valeur for cle, valeur in valeurs.items()):
                for cle, valeur in valeurs.items():
                    setattr(session, cle, valeur)
                self.rapport.sessions_modifiees += 1
        await self.bd.flush()
        numeros_plan = {session.numero for session in plan.sessions}
        self.rapport.sessions_absentes_du_plan = sorted(set(existantes) - numeros_plan)
        return existantes

    async def liens(
        self,
        modele: type[Dependance] | type[SessionJalon],
        voulus: set[tuple[uuid.UUID, uuid.UUID]],
        sessions: set[uuid.UUID],
    ) -> tuple[int, int]:
        """Aligne les liens partant des sessions du plan sur `voulus` : (ajoutés, retirés)."""
        cible = Dependance.depend_de_session_id if modele is Dependance else SessionJalon.jalon_id
        requete = select(modele.session_id, cible).where(
            modele.organisation_id == self.organisation_id, modele.session_id.in_(sessions)
        )
        existants = {(ligne[0], ligne[1]) for ligne in await self.bd.execute(requete)}
        for session_id, cible_id in sorted(voulus - existants):
            if modele is Dependance:
                self._ajouter(Dependance(session_id=session_id, depend_de_session_id=cible_id))
            else:
                self._ajouter(SessionJalon(session_id=session_id, jalon_id=cible_id))
        for session_id, cible_id in existants - voulus:
            await self.bd.execute(
                delete(modele).where(
                    modele.organisation_id == self.organisation_id,
                    modele.session_id == session_id,
                    cible == cible_id,
                )
            )
        await self.bd.flush()
        return len(voulus - existants), len(existants - voulus)

    async def journal(self, etat: EtatRoadmap, sessions: dict[str, Session]) -> None:
        connues = await lire_journal(self.bd, self.organisation_id, self.projet_id)
        for cle, ligne in _indexer(etat.journal).items():
            if connues.get(cle) == ligne.cellules:
                continue
            session = sessions.get(ligne.session)
            self._ajouter(
                Evenement(
                    projet_id=self.projet_id,
                    session_id=session.id if session else None,
                    type=TYPE_LIGNE_JOURNAL,
                    acteur=ACTEUR_IMPORT,
                    donnees={"cle": list(cle), "cellules": list(ligne.cellules)},
                )
            )
            self.rapport.lignes_journal_ajoutees += 1
        await self.bd.flush()


def _indexer(lignes: tuple[LigneJournal, ...]) -> dict[tuple[str, ...], LigneJournal]:
    """Clé unique de chaque ligne : sa clé métier et son rang parmi les lignes de même clé."""
    vues: dict[tuple[str, ...], int] = {}
    index: dict[tuple[str, ...], LigneJournal] = {}
    for ligne in lignes:
        rang = vues.get(ligne.cle, 0)
        vues[ligne.cle] = rang + 1
        index[(*ligne.cle, str(rang))] = ligne
    return index


async def _evenements_journal(
    bd: AsyncSession, organisation_id: uuid.UUID, projet_id: uuid.UUID
) -> list[Evenement]:
    requete = (
        select(Evenement)
        .where(
            Evenement.organisation_id == organisation_id,
            Evenement.projet_id == projet_id,
            Evenement.type == TYPE_LIGNE_JOURNAL,
        )
        .order_by(Evenement.id)  # UUID v7 : ordre de création
    )
    return list(await bd.scalars(requete))


async def lire_journal(
    bd: AsyncSession, organisation_id: uuid.UUID, projet_id: uuid.UUID
) -> dict[tuple[str, ...], tuple[str, ...]]:
    """Dernière version de chaque ligne du journal, dans l'ordre de première apparition."""
    lignes: dict[tuple[str, ...], tuple[str, ...]] = {}
    for evenement in await _evenements_journal(bd, organisation_id, projet_id):
        lignes[tuple(evenement.donnees["cle"])] = tuple(evenement.donnees["cellules"])
    return lignes


async def importer_plan(
    bd: AsyncSession,
    organisation_id: uuid.UUID,
    projet_id: uuid.UUID,
    plan: Plan,
    etat: EtatRoadmap,
) -> RapportImport:
    """Importe `plan` (et l'état de `ROADMAP.md`) pour `projet_id`, sans `commit`.

    Le plan doit être valide (`lire_plan`, `valider_plan`) : dépendances existantes et acycliques.
    """
    travail = _Import(bd, organisation_id, projet_id)
    jalons = await travail.jalons(plan, etat)
    sessions = await travail.sessions(plan, etat)

    # Les liens d'une session finale ne sont jamais réalignés (session 23).
    modifiables = [s for s in plan.sessions if s.numero not in travail.figees]
    ids_plan = {sessions[s.numero].id for s in modifiables}
    dependances = {
        (sessions[s.numero].id, sessions[d].id) for s in modifiables for d in s.depend_de
    }
    ajoutes, retires = await travail.liens(Dependance, dependances, ids_plan)
    travail.rapport.dependances_ajoutees, travail.rapport.dependances_retirees = ajoutes, retires
    liens = {(sessions[s.numero].id, jalons[j].id) for s in modifiables for j in s.jalons}
    ajoutes, retires = await travail.liens(SessionJalon, liens, ids_plan)
    travail.rapport.liens_jalons_ajoutes, travail.rapport.liens_jalons_retires = ajoutes, retires

    await travail.journal(etat, sessions)
    rapport = travail.rapport
    if rapport.a_change:
        donnees = {cle: valeur for cle, valeur in vars(rapport).items()}
        travail._ajouter(
            Evenement(
                projet_id=projet_id, type=TYPE_PLAN_IMPORTE, acteur=ACTEUR_IMPORT, donnees=donnees
            )
        )
        await bd.flush()
    return rapport


async def lire_etat(
    bd: AsyncSession, organisation_id: uuid.UUID, projet_id: uuid.UUID
) -> EtatRoadmap:
    """État du projet en base, sous la forme attendue par `generer_roadmap`."""
    sessions = await bd.scalars(
        select(Session).where(
            Session.organisation_id == organisation_id, Session.projet_id == projet_id
        )
    )
    jalons = await bd.scalars(
        select(Jalon).where(Jalon.organisation_id == organisation_id, Jalon.projet_id == projet_id)
    )
    journal = await lire_journal(bd, organisation_id, projet_id)
    return EtatRoadmap(
        sessions={s.numero: EtatSessionRoadmap(Etat(s.etat), s.pr_numero) for s in sessions},
        jalons={
            j.code: EtatJalonRoadmap(
                leve=j.etat == "LEVE", leve_le=j.leve_le.date() if j.leve_le else None
            )
            for j in jalons
        },
        journal=tuple(LigneJournal(cle[0], cellules) for cle, cellules in journal.items()),
    )
