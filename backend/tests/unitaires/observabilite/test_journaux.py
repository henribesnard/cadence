"""Journaux JSON : masquage des secrets et identifiants de corrélation (session 25)."""

import io
import json
import logging
import uuid
from collections.abc import Iterator
from dataclasses import dataclass, replace

import pytest
from opentelemetry.sdk.trace import TracerProvider
from temporalio import activity
from temporalio.testing import ActivityEnvironment

from cadence.observabilite.journaux import configurer_journaux, correler
from cadence.pilotage.intercepteurs import identifiants

SECRET_CONFIGURE = "valeur-secrete-de-configuration-1234"  # noqa: S105 (factice)
JETON_FACTICE = "ghp_" + "Z" * 36


@pytest.fixture
def sortie() -> Iterator[io.StringIO]:
    flux = io.StringIO()
    racine = logging.getLogger()
    avant = (list(racine.handlers), racine.level)
    configurer_journaux((SECRET_CONFIGURE,), "DEBUG", flux)
    yield flux
    racine.handlers[:] = avant[0]
    racine.setLevel(avant[1])


def lignes(flux: io.StringIO) -> list[dict[str, object]]:
    return [json.loads(ligne) for ligne in flux.getvalue().splitlines()]


def test_un_secret_injecte_dans_un_message_est_masque(sortie: io.StringIO) -> None:
    journal = logging.getLogger("cadence.essai")
    journal.info("Connexion avec %s et %s", SECRET_CONFIGURE, JETON_FACTICE)
    journal.warning("clé", extra={"detail": {"jeton": f"API_KEY={JETON_FACTICE}"}})
    try:
        raise RuntimeError(f"échec : mot de passe {SECRET_CONFIGURE}")
    except RuntimeError:
        journal.exception("Erreur")
    texte = sortie.getvalue()
    assert SECRET_CONFIGURE not in texte
    assert JETON_FACTICE not in texte
    assert texte.count("[valeur masquée]") >= 4
    premiere = lignes(sortie)[0]
    assert premiere["niveau"] == "INFO"
    assert premiere["journal"] == "cadence.essai"
    assert "timestamp" in premiere


def test_les_identifiants_de_correlation_sont_poses(sortie: io.StringIO) -> None:
    projet = uuid.uuid4()
    with correler(projet_id=projet, session="07", passe_id=None):
        logging.getLogger("cadence").info("dans le bloc")
    logging.getLogger("cadence").info("hors du bloc")
    dans, hors = lignes(sortie)
    assert dans["projet_id"] == str(projet)
    assert dans["session"] == "07"
    assert "passe_id" not in dans
    assert "projet_id" not in hors


def test_la_trace_courante_est_reprise(sortie: io.StringIO) -> None:
    traceur = TracerProvider().get_tracer("essai")
    with traceur.start_as_current_span("operation") as span:
        logging.getLogger("cadence").info("tracé")
    [ligne] = lignes(sortie)
    assert ligne["trace_id"] == format(span.get_span_context().trace_id, "032x")
    assert len(str(ligne["span_id"])) == 16


@dataclass(frozen=True)
class Ordre:
    session_numero: str
    passe_id: uuid.UUID


@dataclass(frozen=True)
class EntreeActivite:
    projet_id: uuid.UUID
    ordre: Ordre


def test_les_identifiants_sont_lus_dans_l_entree_d_une_activite() -> None:
    projet, passe = uuid.uuid4(), uuid.uuid4()
    trouves = identifiants([EntreeActivite(projet, Ordre("12", passe)), "autre"])
    assert trouves == {"projet_id": projet, "session": "12", "passe_id": passe}
    assert identifiants(["texte", 3]) == {}


async def test_une_activite_journalise_son_workflow(sortie: io.StringIO) -> None:
    @activity.defn(name="essai_journal")
    async def essai() -> None:
        logging.getLogger("cadence.activite").info("dans l'activité")

    environnement = ActivityEnvironment()
    environnement.info = replace(
        environnement.info, activity_type="essai_journal", workflow_id="session-p-07"
    )
    await environnement.run(essai)
    [ligne] = [li for li in lignes(sortie) if li["journal"] == "cadence.activite"]
    assert ligne["activite"] == "essai_journal"
    assert ligne["workflow_id"] == "session-p-07"
