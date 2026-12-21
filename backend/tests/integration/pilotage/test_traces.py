"""Traces OpenTelemetry de bout en bout (`spec` § 3.11), session 25.

1. Webhook → signal : la requête `POST /webhooks/github` (instrumentation FastAPI), le
   démarrage de `LivraisonGitHubWorkflow`, l'activité `traiter_livraison` et le signal
   `ci_changee` reçu par la session forment **une seule trace**.
2. Activité → agent : l'appel à l'adaptateur (`agent.demarrer`) est une span fille de
   l'activité `demarrer_passe`, dans la trace du workflow qui l'a lancée.

Le contexte traverse Temporal par l'intercepteur `TracingInterceptor` du SDK.
"""

import asyncio
import json
import uuid
from collections.abc import AsyncIterator

import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio.client import Client
from temporalio.contrib.opentelemetry import TracingInterceptor
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Worker

from aides.api import application_de_test, client_http, configuration_api
from aides.temoin_passe import TemoinPasse
from aides.temoins_github import TemoinSession
from cadence.adaptateurs.interface import OrdreDePasse, PoigneePasse
from cadence.api.pilote import PiloteTemporal
from cadence.domaine.etats.modele import TypePasse
from cadence.github.webhooks import signer
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import Projet
from cadence.persistance.repositories import ProjetRepository
from cadence.pilotage.activites import ActivitesAgent
from cadence.pilotage.github import ActivitesGitHub, LivraisonGitHubWorkflow, ParametresGitHub
from cadence.pilotage.regles import id_session

SECRET = "secret-webhook-traces-0123456789"  # noqa: S105 (valeur factice)
EXPORT = InMemorySpanExporter()
_FOURNISSEUR: TracerProvider | None = None


@pytest.fixture
def spans() -> InMemorySpanExporter:
    global _FOURNISSEUR
    if _FOURNISSEUR is None:
        _FOURNISSEUR = TracerProvider()
        _FOURNISSEUR.add_span_processor(SimpleSpanProcessor(EXPORT))
        trace.set_tracer_provider(_FOURNISSEUR)
    EXPORT.clear()
    return EXPORT


@pytest.fixture
async def client_trace(env: WorkflowEnvironment) -> AsyncIterator[Client]:
    configuration = env.client.config()
    configuration["interceptors"] = [TracingInterceptor()]
    yield Client(**configuration)


class AgentTemoin:
    nom = "temoin"

    async def demarrer(self, ordre: OrdreDePasse) -> PoigneePasse:
        return PoigneePasse(self.nom, str(ordre.passe_id))


def trace_de(spans: list[ReadableSpan], nom: str) -> int:
    trouvees = [s for s in spans if s.name == nom]
    assert trouvees, f"span {nom} absente : {[s.name for s in spans]}"
    contexte = trouvees[0].context
    assert contexte is not None
    identifiant: int = contexte.trace_id
    return identifiant


async def test_webhook_signal_activite_dans_une_seule_trace(
    spans: InMemorySpanExporter,
    client_trace: Client,
    fabrique: async_sessionmaker[AsyncSession],
    environnement: dict[str, str],
) -> None:
    organisation = uuid7()
    depot = f"exemple/traces-{uuid.uuid4().hex[:8]}"
    async with fabrique() as bd, bd.begin():
        projet = await ProjetRepository(bd, organisation).ajouter(
            Projet(nom="Traces", depot=depot, etat="EXECUTION")
        )
    file = f"essai-traces-{uuid.uuid4().hex}"
    github = ActivitesGitHub(
        fabrique,
        client_trace,
        lambda _: None,  # type: ignore[arg-type,return-value]  # aucun appel au dépôt (push)
        ParametresGitHub("orchestrateur", ()),
    )
    application = application_de_test(
        configuration_api(environnement, organisation),
        fabrique,
        PiloteTemporal(client_trace, file, SECRET),
    )
    async with Worker(
        client_trace,
        task_queue=file,
        workflows=[TemoinSession, LivraisonGitHubWorkflow],
        activities=github.toutes(),
    ):
        temoin = await client_trace.start_workflow(
            TemoinSession.run, id=id_session(projet.id, "03"), task_queue=file
        )
        EXPORT.clear()
        corps = json.dumps(
            {"ref": "refs/heads/session/03-essai", "repository": {"full_name": depot}}
        ).encode()
        async with client_http(application) as client:
            reponse = await client.post(
                "/webhooks/github",
                content=corps,
                headers={
                    "X-Hub-Signature-256": signer(SECRET, corps),
                    "X-GitHub-Event": "push",
                    "X-GitHub-Delivery": f"traces-{uuid.uuid4()}",
                },
            )
        assert reponse.status_code == 202, reponse.text
        async with asyncio.timeout(30):
            while await temoin.query("recus") < 1:
                await asyncio.sleep(0.05)
        assert await temoin.query("recus") == 1
        await temoin.signal("finir")
    terminees = list(spans.get_finished_spans())
    trace_http = trace_de(terminees, "POST /webhooks/github")
    for nom in (
        "StartWorkflow:LivraisonGitHubWorkflow",
        "RunActivity:traiter_livraison",
        "SignalWorkflow:ci_changee",
    ):
        assert trace_de(terminees, nom) == trace_http, nom
    # Le signal est traité dans la trace du workflow de session (celle de ses activités et
    # de ses appels d'agent), reliée par un lien OpenTelemetry à la trace du webhook.
    [signal] = [s for s in terminees if s.name == "HandleSignal:ci_changee"]
    assert [lien.context.trace_id for lien in signal.links] == [trace_http]


async def test_l_appel_agent_est_une_span_fille_de_l_activite(
    spans: InMemorySpanExporter, client_trace: Client
) -> None:
    file = f"essai-traces-agent-{uuid.uuid4().hex}"
    ordre = OrdreDePasse(
        passe_id=uuid7(),
        session_numero="03",
        type_passe=TypePasse.DEVELOPPEMENT,
        agent="temoin",
        depot="exemple/x",
        branche="session/03-x",
    )
    activites = ActivitesAgent({"temoin": AgentTemoin()})  # type: ignore[dict-item]

    async with Worker(
        client_trace, task_queue=file, workflows=[TemoinPasse], activities=activites.toutes()
    ):
        await client_trace.execute_workflow(
            TemoinPasse.run, ordre, id=f"temoin-passe-{uuid.uuid4()}", task_queue=file
        )
    terminees = list(spans.get_finished_spans())
    [agent] = [s for s in terminees if s.name == "agent.demarrer"]
    [activite] = [s for s in terminees if s.name == "RunActivity:demarrer_passe"]
    assert agent.parent is not None and activite.context is not None
    assert agent.parent.span_id == activite.context.span_id
    assert agent.attributes is not None and agent.attributes["cadence.adaptateur"] == "temoin"
    assert trace_de(terminees, "StartWorkflow:TemoinPasse") == activite.context.trace_id
