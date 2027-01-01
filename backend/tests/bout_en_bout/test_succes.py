"""Scénario nominal : de la spécification à cinq sessions fusionnées (session 24).

Parcours du porteur par l'API (projet, spécification, planification, approbation du plan),
puis pilotage réel (Temporal, worker de production) avec l'agent simulé. Chaque passe de
session passe d'abord par le vrai runner et le vrai proxy de sortie
(`bout_en_bout.bac_a_sable`).
"""

from bout_en_bout.bac_a_sable import AgentEnBacASable, bac_a_sable
from bout_en_bout.pile import attendre, pile_demarree, plan_attendu
from bout_en_bout.verifications import (
    ids,
    passes_lancees,
    types,
    verifier_fusions,
    verifier_historiques,
    verifier_journal,
    verifier_plan_attendu,
)


async def test_succes_de_la_specification_aux_cinq_fusions(url_base: str) -> None:
    with bac_a_sable() as habillage:
        async with pile_demarree(url_base, habillage=habillage) as pile:
            await pile.creer_projet_jouet()
            await verifier_plan_attendu(pile)
            etats = await pile.attendre_fin()
            journal = await pile.journal()
            sessions = await pile.sessions()

            # État final : cinq sessions fusionnées, en base, sur le faux dépôt et au journal.
            numeros = [s["numero"] for s in plan_attendu()["sessions"]]
            assert etats == dict.fromkeys(numeros, "FUSIONNEE")
            await verifier_fusions(pile, journal)
            await verifier_journal(pile, journal)
            await verifier_historiques(pile)
            # Une passe par étape : développement puis recette, rien de plus.
            assert passes_lancees(journal, sessions) == {
                n: ["DEVELOPPEMENT", "RECETTE"] for n in numeros
            }
            assert {"plan.approuve", "projet.demarre", "projet.termine"} <= set(types(journal))

            # Runner et proxy : chaque passe de session a tourné dans un conteneur, a joint le
            # domaine autorisé avec la clé posée par le proxy (jamais vue dans le conteneur)
            # et s'est vu refuser le domaine interdit ; rien ne reste sur le démon.
            agent = pile.agent
            assert isinstance(agent, AgentEnBacASable)
            de_session = [e for e in journal if e["type"] == "passe.lancee" and e["session_id"]]
            assert set(ids(de_session)) <= set(agent.executions)
            for execution in agent.executions.values():
                execution.verifier()
            await attendre(lambda: not agent.ressources_restantes(), 30, "nettoyage des passes")
