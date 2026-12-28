"""RP-47 : ce qu'une recette reproche à une session est enregistré en entier, secrets masqués."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from aides.pilotage import SessionJouet, creer_projet
from cadence.adaptateurs.compte_rendu import valider, vers_interface
from cadence.adaptateurs.interface import CompteRendu, ResultatPasse
from cadence.domaine.etats.modele import EtatCompteRendu, TypePasse
from cadence.domaine.etats.modele import Verdict as ValeurVerdict
from cadence.notifications.masquage import MASQUE
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import Passe, Verdict
from cadence.pilotage.activites import ActivitesPersistance
from cadence.pilotage.types import ADAPTATEUR_SIMULE, CloturePasse, OuverturePasse

Fabrique = async_sessionmaker[AsyncSession]
DEBUT = datetime(2026, 12, 7, 12, tzinfo=UTC)
CONNUE = "valeur-connue-de-cet-essai"
FORME = "-".join(("sk", "valeur", "factice", "propre", "a", "cet", "essai"))


def defaut(titre: str, gravite: str, **champs: str) -> dict[str, str]:
    base = {
        "etapes": "ouvrir la page",
        "attendu": "une réponse 200",
        "obtenu": "une erreur 500",
    }
    return {"titre": titre, "gravite": gravite, **base, **champs}


def critere(code: str, atteint: bool = True, bloquant: bool = True) -> dict[str, Any]:
    return {
        "code": code,
        "texte": f"Critère {code}",
        "atteint": atteint,
        "bloquant": bloquant,
        "preuve": f"constaté pour {code}",
    }


def rendu(verdict: str, criteres: list[Any], defauts: list[Any]) -> CompteRendu:
    return vers_interface(
        valider(
            {
                "type_passe": "recette",
                "etat": "terminée",
                "verdict": verdict,
                "criteres": criteres,
                "defauts": defauts,
            }
        )
    )


async def enregistrer(fabrique: Fabrique, compte_rendu: CompteRendu) -> tuple[Verdict, Passe]:
    activites = ActivitesPersistance(fabrique, (CONNUE,))
    projet, org = await creer_projet(fabrique, [SessionJouet("01", "Socle")])
    passe_id = uuid7()
    await activites.ouvrir_passe(
        OuverturePasse(passe_id, projet, org, "01", 1, TypePasse.RECETTE, "rec", DEBUT, uuid7())
    )
    cloture = CloturePasse(
        passe_id,
        projet,
        org,
        "01",
        uuid.uuid4(),
        "TERMINEE",
        DEBUT + timedelta(minutes=5),
        ResultatPasse(compte_rendu, cout_eur=Decimal("0.10")),
        cout_id=uuid7(),
        adaptateur=ADAPTATEUR_SIMULE,
    )
    for _ in range(2):  # rejouée par Temporal : une seule fois en base
        await activites.clore_passe(cloture)
    async with fabrique() as bd:
        [verdict] = await bd.scalars(select(Verdict).where(Verdict.passe_id == passe_id))
        passe = await bd.get(Passe, passe_id)
        assert passe is not None
        return verdict, passe


async def test_defaut_bloquant_et_tous_les_criteres_atteints(fabrique: Fabrique) -> None:
    """Le cas du poste : la recette refuse pour un défaut que nul critère ne couvre."""
    verdict, _ = await enregistrer(
        fabrique,
        rendu(
            "REFUSÉE",
            [critere("C1"), critere("C2")],
            [defaut("Le total est faux", "bloquant"), defaut("Texte en anglais", "majeur")],
        ),
    )
    assert verdict.valeur == "REFUSEE"
    assert verdict.defauts == [
        {**defaut("Le total est faux", "bloquant"), "critere": None},
        {**defaut("Texte en anglais", "majeur"), "critere": None},
    ]


async def test_critere_bloquant_non_atteint_dit_pourquoi(fabrique: Fabrique) -> None:
    verdict, _ = await enregistrer(
        fabrique, rendu("REFUSÉE", [critere("C1"), critere("C2", atteint=False)], [])
    )
    [seul] = verdict.defauts
    assert (seul["critere"], seul["gravite"]) == ("C2", "bloquant")
    assert (seul["attendu"], seul["obtenu"]) == ("Critère C2", "constaté pour C2")
    assert "finale" not in seul["etapes"]


async def test_reserves_enregistrees(fabrique: Fabrique) -> None:
    """Défauts non bloquants et critères facultatifs non atteints, sans doublon."""
    verdict, _ = await enregistrer(
        fabrique,
        rendu(
            "VALIDÉE AVEC RÉSERVES",
            [critere("C1"), critere("C2", atteint=False, bloquant=False)],
            [defaut("Marge trop étroite", "mineur")],
        ),
    )
    assert [(d["titre"], d["gravite"]) for d in verdict.defauts] == [
        ("Marge trop étroite", "mineur"),
        ("C2 : constaté pour C2", "mineur"),
    ]


@pytest.mark.parametrize("secret", [CONNUE, FORME])
@pytest.mark.parametrize("avant", [96, 104, 112])
async def test_secret_a_cheval_sur_la_coupe_du_titre(
    fabrique: Fabrique, secret: str, avant: int
) -> None:
    """Recette du lot 3, D2 : le titre d'un critère manqué était coupé avant d'être masqué."""
    manque = critere("C1", atteint=False) | {"preuve": f"{'x' * avant} {secret} dans la page"}
    verdict, passe = await enregistrer(fabrique, rendu("REFUSÉE", [manque], []))
    ecrit = str(verdict.defauts) + str(passe.compte_rendu)
    assert secret[:7] not in ecrit
    titre = verdict.defauts[0]["titre"]
    assert titre is not None and len(titre) <= 120
    assert MASQUE in str(verdict.defauts[0]["obtenu"])


@pytest.mark.parametrize("secret", [CONNUE, FORME])
async def test_secret_masque_partout(fabrique: Fabrique, secret: str) -> None:
    verdict, passe = await enregistrer(
        fabrique,
        rendu(
            "REFUSÉE",
            [critere("C1")],
            [defaut(f"Fuite de {secret}", "bloquant", obtenu=f"la page affiche {secret}")],
        ),
    )
    assert secret not in str(verdict.defauts) + str(passe.compte_rendu)
    assert verdict.defauts[0]["obtenu"] == f"la page affiche {MASQUE}"


async def test_compte_rendu_d_un_ancien_worker(fabrique: Fabrique) -> None:
    """Passe commencée avant la mise à jour : le nombre de critères manqués reste dit."""
    ancien = CompteRendu(
        TypePasse.RECETTE,
        EtatCompteRendu.TERMINEE,
        verdict=ValeurVerdict.REFUSEE,
        criteres_bloquants_en_echec=2,
    )
    verdict, _ = await enregistrer(fabrique, ancien)
    assert verdict.defauts == [{"critere": "bloquant 1"}, {"critere": "bloquant 2"}]
