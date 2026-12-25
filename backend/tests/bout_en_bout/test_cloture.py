"""De la fin du plan à la clôture, sur la pile complète et par l'API (session 29).

Le porteur suit l'écran « Livraison » : nom refusé puis tag, guide de test, un défaut et une
amélioration, plan d'itération, nouveau tag, validation. Le worker redémarre pendant l'attente.
"""

from typing import Any

from bout_en_bout.pile import Pile, attendre, pile_demarree
from bout_en_bout.verifications import types


async def livraison(pile: Pile, numero: int, etat: str, sauf: str | None = None) -> dict[str, Any]:
    """Attend la question de la livraison `numero` dans cet état ; `sauf` : déjà répondue."""

    async def lue() -> dict[str, Any] | None:
        cloture = await pile.api("GET", f"/projets/{pile.projet_id}/cloture")
        courante: dict[str, Any] | None = cloture["courante"]
        if (
            courante is None
            or (courante["numero"], courante["etat"]) != (numero, etat)
            or courante["escalade_id"] in (None, sauf)
        ):
            return None
        # La livraison nomme sa question juste avant que celle-ci soit écrite en base : d'ici là,
        # l'API répond que rien n'est encore attendu.
        ouvertes = {e["id"] for e in await pile.escalades("OUVERTE")}
        return courante if courante["escalade_id"] in ouvertes else None

    trouvee: dict[str, Any] = await attendre(lue, message=f"livraison {numero} : {etat}")
    return trouvee


async def refuse(pile: Pile, decision: dict[str, Any]) -> str:
    reponse = await pile.http.post(f"/projets/{pile.projet_id}/cloture/decision", json=decision)
    assert reponse.status_code == 409, reponse.text
    return str(reponse.json()["detail"])


async def test_livraison_iteration_puis_cloture(url_base: str) -> None:
    async with pile_demarree(url_base) as pile:
        projet_id = await pile.creer_projet_jouet()
        racine = f"/projets/{projet_id}/cloture"
        assert (await pile.http.post(racine)).status_code == 409  # sessions pas terminées
        await pile.attendre_fin()
        tag = await livraison(pile, 1, "TAG_A_CHOISIR")

        # Le projet n'est plus « en cours », dans la liste comme sur sa fiche.
        [projet] = await pile.api("GET", "/projets")
        assert (projet["etat"], projet["plan_execute"]) == ("EN_VALIDATION", True)
        assert projet["cloture_etat"] == "TAG_A_CHOISIR"
        livrees = {n for n, s in (await pile.sessions()).items() if s["etat"] == "FUSIONNEE"}
        assert {n for p in tag["guide"] for n in p["sessions"]} == livrees
        assert tag["rapport"]["livrees"] == len(livrees)

        assert "nom de version" in await refuse(pile, {"choix": "TAG", "tag": "finale"})
        assert "Aucun retour" in await refuse(pile, {"choix": "RETOURS"})
        assert "pas proposé" in await refuse(pile, {"choix": "VALIDER"})
        await pile.redemarrer_worker()
        await pile.api("POST", f"{racine}/decision", json={"choix": "TAG"})
        essai = await livraison(pile, 1, "EN_ESSAI")
        assert pile.depot.tags == {"v1.0.0": tag["commit_sha"]}

        # Essais : un défaut constaté sur un point du guide, une amélioration.
        point = essai["guide"][0]["code"]
        await pile.api("PUT", f"{racine}/essais/{point}", json={"resultat": "DEFAUT"})
        assert point in await refuse(pile, {"choix": "VALIDER"})
        for retour in (
            {
                "nature": "DEFAUT",
                "titre": "Exporter sur le carnet détruit les notes",
                "attendu": "la commande refuse d'écrire sur le carnet",
                "point": point,
            },
            {"nature": "AMELIORATION", "titre": "Garder les champs inconnus d'une note"},
        ):
            await pile.api("POST", f"{racine}/retours", json=retour)
        assert "2 retours non envoyés" in await refuse(pile, {"choix": "VALIDER"})
        await pile.api("POST", f"{racine}/decision", json={"choix": "RETOURS"})

        async def plan_propose() -> bool:
            return any(e["categorie"] == "VALIDATION_PLAN" for e in await pile.escalades("OUVERTE"))

        await attendre(plan_propose, message="plan d'itération proposé")
        plan = await pile.api("GET", f"/projets/{projet_id}/plan")
        assert plan["differentiel"] is not None
        assert {p["type"] for p in plan["passes"]} == {"PLANIFICATION"}
        await pile.api("POST", f"/projets/{projet_id}/plan/approuver")

        second = await livraison(pile, 2, "TAG_A_CHOISIR")
        sessions = await pile.sessions()
        assert len(sessions) == len(livrees) + 2
        assert {s["etat"] for s in sessions.values()} == {"FUSIONNEE"}
        await pile.api("POST", f"{racine}/decision", json={"choix": "TAG", "tag": "v1.1.0"})
        await livraison(pile, 2, "EN_ESSAI")
        await pile.api("POST", f"{racine}/decision", json={"choix": "VALIDER"})

        async def cloture() -> bool:
            projet = await pile.api("GET", f"/projets/{projet_id}")
            return bool(projet["etat"] == "CLOTURE")

        await attendre(cloture, message="projet clôturé")
        assert pile.depot.tags == {"v1.0.0": tag["commit_sha"], "v1.1.0": second["commit_sha"]}
        lue = await pile.api("GET", racine)
        assert (lue["ouvrable"], lue["courante"]["valide_par"]) == (False, "humain:porteur-e2e")
        assert [(p["numero"], p["tag"]) for p in lue["precedentes"]] == [(1, "v1.0.0")]
        journal = types(await pile.journal())
        assert (journal.count("tag.pose"), journal.count("projet.cloture")) == (2, 1)
