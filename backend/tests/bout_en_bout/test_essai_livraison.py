"""De la spécification à la livraison, sans rien faire hors de Cadence (correction S-29).

Le parcours réel de l'essai sur le poste, rejoué sur la pile complète et depuis l'API seule :
livraison avec retours, plan différentiel poussé sans PR, session bloquée par son périmètre
puis autorisée, seconde livraison, clôture. Chaque question arrive dans la boîte du porteur
(Mailpit), une fois, sans attendre le récapitulatif.
"""

import os

import httpx

from bout_en_bout.pile import Pile, attendre, pile_demarree
from bout_en_bout.test_cloture import livraison
from bout_en_bout.verifications import types
from cadence.adaptateurs.simule import CI_PROTEGEE, TEST_HORS_ZONES, Comportement, Scenario
from cadence.domaine.etats.modele import TypePasse

MAILPIT = f"http://127.0.0.1:{os.environ.get('CADENCE_DEV_MAILPIT_UI_PORT', '8025')}"


async def annonces(escalade_id: str) -> int:
    """Nombre de courriels reçus pour cette question."""
    async with httpx.AsyncClient(base_url=MAILPIT, trust_env=False, timeout=30) as mailpit:
        recherche = await mailpit.get("/api/v1/search", params={"query": f'"{escalade_id}"'})
        recherche.raise_for_status()
        return int(recherche.json()["messages_count"])


async def test_de_la_specification_a_la_cloture_sans_rien_faire_ailleurs(url_base: str) -> None:
    comportements = {
        # DP-6 : le plan d'itération est poussé sans PR (les deux premières passes sont la
        # critique et le plan d'origine ; une critique n'ouvre pas de PR, elle n'est pas touchée).
        ("", TypePasse.PLANIFICATION, rang): Comportement.PLAN_SANS_PR
        for rang in (3, 4)
    }
    async with pile_demarree(url_base, scenario=Scenario(comportements)) as pile:
        projet_id = await pile.creer_projet_jouet()
        racine = f"/projets/{projet_id}/cloture"
        await pile.attendre_fin()
        await livraison(pile, 1, "TAG_A_CHOISIR")
        livrees = await pile.sessions()
        await pile.api("POST", f"{racine}/decision", json={"choix": "TAG"})
        await livraison(pile, 1, "EN_ESSAI")
        for titre in ("Exporter sur le carnet détruit les notes", "Accents perdus à la saisie"):
            retour = {"nature": "DEFAUT", "titre": titre, "attendu": "les notes sont gardées"}
            await pile.api("POST", f"{racine}/retours", json=retour)

        # DP-12 : la première session de l'itération sera bloquée par un test déjà livré.
        bloquee = f"{len(livrees) + 1:02d}"
        comportements[bloquee, TypePasse.DEVELOPPEMENT, 1] = Comportement.HORS_ZONES
        await pile.api("POST", f"{racine}/decision", json={"choix": "RETOURS"})

        async def ouverte(categorie: str) -> dict[str, object] | None:
            return next(
                (e for e in await pile.escalades("OUVERTE") if e["categorie"] == categorie), None
            )

        await attendre(lambda: ouverte("VALIDATION_PLAN"), message="plan d'itération proposé")
        plan = await pile.api("GET", f"/projets/{projet_id}/plan")
        assert plan["differentiel"] is not None
        await pile.api("POST", f"/projets/{projet_id}/plan/approuver")

        question = await attendre(lambda: ouverte("CHOIX_TECHNIQUE"), message="session bloquée")
        assert question["options"][0].endswith(f": `{TEST_HORS_ZONES}`")
        assert not any(CI_PROTEGEE in option for option in question["options"])
        await _prevenu(pile, question["id"])  # attend sa réponse : le courriel est déjà parti
        await pile.redemarrer_worker()
        await pile.api("POST", f"/escalades/{question['id']}/reponse", json={"choix": "A"})

        await livraison(pile, 2, "TAG_A_CHOISIR")
        sessions = await pile.sessions()
        assert len(sessions) == len(livrees) + 2
        assert {s["etat"] for s in sessions.values()} == {"FUSIONNEE"}
        await pile.api("POST", f"{racine}/decision", json={"choix": "TAG"})
        await livraison(pile, 2, "EN_ESSAI")
        await pile.api("POST", f"{racine}/decision", json={"choix": "VALIDER"})

        async def cloture() -> bool:
            return bool((await pile.api("GET", f"/projets/{projet_id}"))["etat"] == "CLOTURE")

        await attendre(cloture, message="projet clôturé")
        journal = await pile.journal()
        assert types(journal).count("session.perimetre_elargi") == 1
        assert types(journal).count("plan.pr_ouverte") == 1
        assert "notification.echouee" not in types(journal)

        # Une question restée ouverte plus que la fenêtre de regroupement a été annoncée ;
        # aucune ne l'a été deux fois, et le journal dit la même chose que la boîte.
        envoyees = [
            identifiant
            for e in journal
            if e["type"] == "notification.envoyee"
            for identifiant in e["donnees"]["escalades"]
        ]
        assert question["id"] in envoyees and len(set(envoyees)) == len(envoyees)
        for escalade in await pile.escalades():
            recus = await annonces(escalade["id"])
            assert recus == envoyees.count(escalade["id"]), escalade["question"]
            # Un plan approuvé depuis son écran clôt sa question sans réponse écrite.
            attendu = "ANNULEE" if escalade["categorie"] == "VALIDATION_PLAN" else "REPONDUE"
            assert escalade["etat"] == attendu, escalade["question"]


async def _prevenu(pile: Pile, escalade_id: str) -> None:
    async def recu() -> bool:
        return await annonces(escalade_id) == 1

    await attendre(recu, 40, "courriel immédiat")
    lue = await pile.api("GET", f"/escalades/{escalade_id}")
    assert lue["notification"]["etat"] == "ENVOYEE"
    assert lue["notification"]["immediate"] is True
    assert [e["canal"] for e in lue["notification"]["envois"]] == ["COURRIEL"]
