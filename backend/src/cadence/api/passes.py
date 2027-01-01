"""Lecture des passes pour l'API : agent, adaptateur, accès et consommation.

Défauts D-P3-6 et I10 du pilote réel : l'interface doit montrer quel adaptateur et quel accès
ont servi à une passe, et ce qu'elle a consommé, même en échec. Une passe d'abonnement ne
coûte rien en euros (`cout_eur` à 0) : sa consommation est dans l'unité du quota de l'accès
(ex. `usd_cli`), portée par la ligne `cout` de la passe (`spec` § 3.9).
"""

import uuid
from collections.abc import Sequence
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from cadence.api.schemas import PasseLue, VerdictLu
from cadence.domaine.budgets import TypeAcces
from cadence.domaine.selection import type_acces_de
from cadence.persistance.modeles import Acces, Agent, Cout, Evenement, Passe, Verdict
from cadence.pilotage.activites_passerelle import EVENEMENT_ATTENTE, EVENEMENT_ATTENTE_FINIE


def resume_defaut(brut: Any) -> str:
    """Une ligne pour un défaut enregistré, quelle que soit la version qui l'a écrit."""
    d = brut if isinstance(brut, dict) else {}
    return str(d.get("titre") or d.get("critere") or d.get("etapes") or "Défaut sans description")


async def _attentes(
    bd: AsyncSession, organisation_id: uuid.UUID, passes: Sequence[Passe]
) -> dict[Any, str]:
    """Ce qu'attend chaque passe ouverte dont la clé ne l'est pas encore (session 38)."""
    ouvertes = [p.id for p in passes if p.etat == "EN_COURS"]
    if not ouvertes:
        return {}
    lignes = await bd.execute(
        select(Evenement.passe_id, Evenement.type, Evenement.donnees["raison"].astext).where(
            Evenement.organisation_id == organisation_id,
            Evenement.passe_id.in_(ouvertes),
            Evenement.type.in_((EVENEMENT_ATTENTE, EVENEMENT_ATTENTE_FINIE)),
        )
    )
    raisons: dict[Any, str] = {}
    parties = set()
    for passe_id, type_, raison in lignes.tuples():
        if type_ == EVENEMENT_ATTENTE_FINIE:
            parties.add(passe_id)
        else:
            raisons[passe_id] = raison
    return {p: raison for p, raison in raisons.items() if p not in parties}


async def passes_lues[P: PasseLue](
    bd: AsyncSession, organisation_id: uuid.UUID, passes: Sequence[Passe], modele: type[P]
) -> list[P]:
    """Passes triées par numéro, avec verdict, adaptateur, accès et consommation."""
    ids = [p.id for p in passes]
    verdicts: dict[Any, Verdict] = {}
    couts: dict[Any, tuple[Cout, str | None, str | None]] = {}
    if ids:
        verdicts = {
            v.passe_id: v
            for v in await bd.scalars(
                select(Verdict).where(
                    Verdict.organisation_id == organisation_id, Verdict.passe_id.in_(ids)
                )
            )
        }
        lignes = await bd.execute(
            select(Cout, Acces.nom, Acces.type_acces)
            .outerjoin(Acces, Acces.id == Cout.acces_id)
            .where(Cout.organisation_id == organisation_id, Cout.passe_id.in_(ids))
            .order_by(Cout.id)
        )
        couts = {cout.passe_id: (cout, nom, genre) for cout, nom, genre in lignes.tuples()}
    agent_ids = {p.agent_id for p in passes if p.agent_id is not None}
    adaptateurs: dict[Any, str] = {}
    if agent_ids:
        resultat = await bd.execute(
            select(Agent.id, Agent.adaptateur).where(
                Agent.organisation_id == organisation_id, Agent.id.in_(agent_ids)
            )
        )
        # Pas de `dict(resultat)` : un `Result` a une méthode `keys` (noms de colonnes).
        adaptateurs = {agent_id: adaptateur for agent_id, adaptateur in resultat.tuples()}
    attentes = await _attentes(bd, organisation_id, passes)
    types: dict[Any, str | None] = {}
    lues: list[P] = []
    for passe in sorted(passes, key=lambda p: p.numero):
        lue = modele.model_validate(passe)
        if passe.id in verdicts:
            lue.verdict = VerdictLu.model_validate(verdicts[passe.id])
        motifs = (passe.compte_rendu or {}).get("motifs_rejet")
        if isinstance(motifs, list):
            lue.motifs_rejet = [str(m) for m in motifs]
        lue.attente = attentes.get(passe.id)
        lue.adaptateur = adaptateurs.get(passe.agent_id)
        if passe.id in couts:
            cout, acces, genre = couts[passe.id]
            lue.acces = acces
            lue.consommation = cout.quantite
            lue.unite_consommation = cout.unite
            types[passe.id] = genre
        # Accès retiré depuis, ou passe sans ligne de coût : l'adaptateur dit le type d'accès.
        genre = types.get(passe.id) or type_acces_de(lue.adaptateur or "")
        lue.abonnement = genre == TypeAcces.ABONNEMENT
        lues.append(lue)
    return lues
