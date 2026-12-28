"""`GET /projets/{id}/indicateurs` (session 25) : calcul du domaine sur les passes en base."""

import uuid
from decimal import Decimal
from typing import Any

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cadence.persistance.modeles import Acces, Agent, Cout, Passe, Plan, Projet, Session, Verdict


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


def _passe(organisation: uuid.UUID, type_: str, agent: Agent | None, **rattachement: Any) -> Passe:
    return Passe(
        organisation_id=organisation,
        numero=1,
        type=type_,
        etat="TERMINEE",
        agent_id=agent.id if agent is not None else None,
        cout_eur=Decimal(0),
        **rattachement,
    )


@pytest.mark.parametrize("acces_du_projet", ["abonnement", "cle_api", "les deux"])
async def test_depenses_selon_le_type_d_acces(
    admin: httpx.AsyncClient,
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
    acces_du_projet: str,
) -> None:
    """Chaque dépense est comptée une fois, dans son unité, sessions et hors sessions (RP-8,
    RP-17, RP-26, RP-43)."""
    abonnement, cle = (acces_du_projet in (t, "les deux") for t in ("abonnement", "cle_api"))
    async with fabrique() as bd, bd.begin():
        projet = Projet(organisation_id=organisation, nom="P", depot="exemple/p", etat="EXECUTION")
        bd.add(projet)
        await bd.flush()
        plan = Plan(organisation_id=organisation, projet_id=projet.id, version=1, etat="APPROUVE")
        sessions = [
            Session(
                organisation_id=organisation,
                projet_id=projet.id,
                numero=numero,
                nom=numero,
                etat="FUSIONNEE",
            )
            for numero in ("01", "02")
        ]
        bd.add_all([plan, *sessions])
        await bd.flush()

        async def cout(acces: Acces, passe: Passe | None, **valeurs: Any) -> None:
            if passe is not None:
                bd.add(passe)
                await bd.flush()
            bd.add(
                Cout(
                    **{
                        "organisation_id": organisation,
                        "projet_id": projet.id,
                        "acces_id": acces.id,
                        "passe_id": passe.id if passe is not None else None,
                        "fournisseur": acces.fournisseur,
                        "montant_eur": Decimal(0),
                        "source": "MESURE",
                    }
                    | valeurs
                )
            )

        agents = {}
        for type_acces, adaptateur, voulu in (
            ("abonnement", "claude_code", abonnement),
            ("cle_api", "moteur_neutre", cle),
        ):
            if not voulu:
                continue
            agent = agents[type_acces] = Agent(
                organisation_id=organisation,
                adaptateur=adaptateur,
                fournisseur="exemple",
                modele=f"modele-{type_acces}",
                type_acces=type_acces,
            )
            acces = Acces(
                organisation_id=organisation,
                projet_id=projet.id,
                nom=type_acces,
                fournisseur="exemple",
                type_acces=type_acces,
                modeles=[agent.modele],
            )
            bd.add_all([agent, acces])
            await bd.flush()
            if type_acces == "abonnement":
                usd = {"unite": "usd_cli"}
                for session, quantite in ((sessions[0], "26.199"), (sessions[1], "2.0")):
                    passe = _passe(organisation, "DEVELOPPEMENT", agent, session_id=session.id)
                    await cout(acces, passe, quantite=Decimal(quantite), **usd)
                passe = _passe(organisation, "PLANIFICATION", agent, plan_id=plan.id)
                await cout(acces, passe, quantite=Decimal("2.60"), **usd)
                await cout(acces, None, quantite=Decimal(8491), unite="jetons")
            else:
                passe = _passe(organisation, "RECETTE", agent, session_id=sessions[0].id)
                await cout(acces, passe, montant_eur=Decimal("3.00"))
                await cout(acces, None, montant_eur=Decimal("0.0004"), assistant=True)
        projet_id = projet.id

    corps = (await admin.get(f"/projets/{projet_id}/indicateurs")).json()

    def lue(depense: dict[str, Any]) -> tuple[Decimal, dict[str, Decimal]]:
        return Decimal(depense["montant_eur"]), {
            c["unite"]: Decimal(c["quantite"]) for c in depense["consommations"]
        }

    euros = Decimal("3.0004") if cle else Decimal(0)
    unites = {"usd_cli": Decimal("30.799"), "jetons": Decimal(8491)} if abonnement else {}
    assert lue(corps["depense"]) == (euros, unites)
    assert lue(corps["depense_par_session_fusionnee"]) == (
        Decimal("1.5") if cle else Decimal(0),
        {"usd_cli": Decimal("14.0995")} if abonnement else {},
    )
    parts = {p["famille"]: lue(p["depense"]) for p in corps["repartition"]}
    attendues: dict[str, Any] = {
        "SESSIONS": (
            Decimal(3) if cle else Decimal(0),
            {"usd_cli": Decimal("28.199")} if abonnement else {},
        )
    }
    if abonnement:
        attendues["PLANIFICATION"] = (Decimal(0), {"usd_cli": Decimal("2.60")})
        attendues["ESSAIS_ACCES"] = (Decimal(0), {"jetons": Decimal(8491)})
    if cle:
        attendues["ASSISTANT"] = (Decimal("0.0004"), {})
    assert parts == attendues
    detail = (await admin.get(f"/projets/{projet_id}")).json()
    assert Decimal(detail["cout_total_eur"]) == euros

    lus = {a["type_acces"]: a for a in (await admin.get("/agents")).json()}
    if abonnement:
        assert lus["abonnement"]["passes"] == 3
        assert lue(lus["abonnement"]["depense_par_session"]) == (
            Decimal(0),
            {"usd_cli": Decimal("14.0995")},
        )
    if cle:
        assert lus["cle_api"]["passes"] == 1
        assert lue(lus["cle_api"]["depense_par_session"]) == (Decimal(3), {})
