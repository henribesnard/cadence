"""Traces OpenTelemetry de bout en bout (`spec` § 3.11).

Chaîne couverte : requête HTTP de l'API (instrumentation FastAPI) → démarrage de workflow
ou signal (intercepteur `TracingInterceptor` du SDK Temporal, posé sur le client) →
workflow → activité → appel de l'adaptateur d'agent (`span_agent`). Le contexte de trace
traverse Temporal dans les en-têtes des appels : aucune propagation écrite à la main.

Export : OTLP/HTTP quand la variable standard `OTEL_EXPORTER_OTLP_ENDPOINT` (ou
`OTEL_EXPORTER_OTLP_TRACES_ENDPOINT`) est posée ; sinon les traces ne servent qu'à la
corrélation des journaux (`trace_id`). Nom du service : `OTEL_SERVICE_NAME`, sinon celui
du processus (`cadence-api`, `cadence-worker`).
"""

import os
from collections.abc import Iterator
from contextlib import contextmanager

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import SERVICE_NAME, Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SpanExporter

NOM_TRACEUR = "cadence"
VARIABLES_EXPORT = ("OTEL_EXPORTER_OTLP_ENDPOINT", "OTEL_EXPORTER_OTLP_TRACES_ENDPOINT")


def export_configure() -> bool:
    return any(os.environ.get(nom) for nom in VARIABLES_EXPORT)


def configurer_traces(
    nom_service: str, exportateur: SpanExporter | None = None
) -> TracerProvider:
    """Installe le fournisseur de traces global du processus (une fois au démarrage)."""
    ressource = Resource.create({SERVICE_NAME: os.environ.get("OTEL_SERVICE_NAME", nom_service)})
    fournisseur = TracerProvider(resource=ressource)
    if exportateur is None and export_configure():
        exportateur = OTLPSpanExporter()
    if exportateur is not None:
        fournisseur.add_span_processor(BatchSpanProcessor(exportateur))
    trace.set_tracer_provider(fournisseur)
    return fournisseur


def traceur() -> trace.Tracer:
    """Traceur de Cadence ; suit le fournisseur global, même installé plus tard."""
    return trace.get_tracer(NOM_TRACEUR)


@contextmanager
def span_agent(operation: str, adaptateur: str) -> Iterator[trace.Span]:
    """Span d'un appel à un adaptateur d'agent (`agent.demarrer`, `agent.etat`…)."""
    with traceur().start_as_current_span(
        f"agent.{operation}", attributes={"cadence.adaptateur": adaptateur}
    ) as span:
        yield span
