"""`GET /projets/{id}/indicateurs` (session 25) : calcul du domaine sur les passes en base."""

import uuid
from decimal import Decimal

import httpx
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cadence.persistance.modeles import Passe, Projet, Session, Verdict


async def test_indicateurs_du_projet(
    admin: httpx.AsyncClient, fabrique: async_sessionmaker[AsyncSession], organisation: uuid.UUID
) -> None:
    async with fabrique() as bd, bd.begin():
        projet = Projet(organisation_id=organisation, nom="P", depot="exemple/p", etat="EXECUTION")
        bd.add(projet)
        await bd.flush()
        sessions = {}
        for numero, etat in (("01", "FUSIONNEE"), ("02", "FUSIONNEE"), ("03", "EN_RECETTE")):
            sessions[numero] = Session(
                organisation_id=organisation,
                projet_id=projet.id,
                numero=numero,
                nom=numero,
                etat=etat,
            )
        bd.add_all(sessions.values())
        await bd.flush()
        for numero, rang, type_, modele, cout, verdict in (
            ("01", 1, "DEVELOPPEMENT", "mistral-medium", "1.00", None),
            ("01", 2, "RECETTE", "devstral", "0.20", "VALIDEE"),
            ("02", 1, "DEVELOPPEMENT", "mistral-medium", "2.00", None),
            ("02", 2, "RECETTE", "devstral", "0.20", "REFUSEE"),
            ("02", 3, "CORRECTION", "mistral-medium", "0.60", None),
            ("03", 1, "DEVELOPPEMENT", "devstral", "0.50", None),
        ):
            passe = Passe(
                organisation_id=organisation,
                session_id=sessions[numero].id,
                numero=rang,
                type=type_,
                modele=modele,
                etat="TERMINEE",
                cout_eur=Decimal(cout),
            )
            bd.add(passe)
            await bd.flush()
            if verdict is not None:
                bd.add(Verdict(organisation_id=organisation, passe_id=passe.id, valeur=verdict))
        projet_id = projet.id

    reponse = await admin.get(f"/projets/{projet_id}/indicateurs")
    assert reponse.status_code == 200, reponse.text
    corps = reponse.json()
    assert corps["sessions_fusionnees"] == 2
    assert Decimal(corps["cout_total_eur"]) == Decimal("4.50")
    assert Decimal(corps["cout_par_session_fusionnee_eur"]) == Decimal("2.25")
    assert Decimal(corps["passes_par_session"]) == Decimal(2)
    assert [
        (t["modele"], t["premieres_recettes"], t["validees"], Decimal(t["taux"]))
        for t in corps["par_modele"]
    ] == [("mistral-medium", 2, 1, Decimal("0.5"))]
    assert (await admin.get(f"/projets/{uuid.uuid4()}/indicateurs")).status_code == 404
