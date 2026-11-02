"""OpenTelemetry TracerProvider and tracer configuration for AgentLoupe."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Mapping
from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor, SpanExporter, SpanProcessor

from agentloupe._version import __version__
from agentloupe.otel.http_exporter import LazyServerSpanExporter
from agentloupe.otel.sqlite_exporter import SQLiteSpanExporter

DEFAULT_SERVICE_NAME = "agentloupe"
ENV_USE_SERVER = "AGENTLOUPE_USE_SERVER"


def build_resource(
    service_name: str = DEFAULT_SERVICE_NAME,
    service_version: str | None = None,
    attributes: Mapping[str, Any] | None = None,
) -> Resource:
    """Build an OpenTelemetry Resource with service name and version."""
    attrs: dict[str, Any] = {
        "service.name": service_name,
        "service.version": service_version or __version__,
    }
    if attributes:
        attrs.update(attributes)
    return Resource.create(attrs)


def create_tracer_provider(
    exporter: SpanExporter | None = None,
    processor: SpanProcessor | None = None,
    resource: Resource | None = None,
    db_path: str | Path | None = None,
    use_server: bool | None = None,
) -> TracerProvider:
    """Construct a TracerProvider configured with the AgentLoupe resource and exporter.

    If an explicit exporter is provided, it is used directly.
    Otherwise, if use_server is True (or env AGENTLOUPE_USE_SERVER != 'false'),
    LazyServerSpanExporter is used to lazily start and communicate with the local server over HTTP.
    Otherwise, falls back to direct SQLiteSpanExporter.
    """
    res = resource or build_resource()
    provider = TracerProvider(resource=res)

    from agentloupe.session import SessionSpanProcessor
    provider.add_span_processor(SessionSpanProcessor())

    if processor is not None:
        provider.add_span_processor(processor)
    else:
        if exporter is not None:
            active_exporter = exporter
        else:
            if use_server is None:
                env_val = os.environ.get(ENV_USE_SERVER, "true").strip().lower()
                should_use_server = env_val not in ("0", "false", "no", "off")
            else:
                should_use_server = use_server

            if should_use_server:
                active_exporter = LazyServerSpanExporter(db_path=db_path)
            else:
                active_exporter = SQLiteSpanExporter(db_path=db_path)

        provider.add_span_processor(SimpleSpanProcessor(active_exporter))

    return provider


def init_tracer_provider(
    exporter: SpanExporter | None = None,
    processor: SpanProcessor | None = None,
    resource: Resource | None = None,
    db_path: str | Path | None = None,
    use_server: bool | None = None,
    set_global: bool = True,
) -> TracerProvider:
    """Initialize the TracerProvider and optionally register it as the global OpenTelemetry provider."""
    provider = create_tracer_provider(
        exporter=exporter,
        processor=processor,
        resource=resource,
        db_path=db_path,
        use_server=use_server,
    )
    if set_global:
        trace.set_tracer_provider(provider)
    return provider


def get_tracer(
    name: str = DEFAULT_SERVICE_NAME,
    version: str | None = None,
) -> trace.Tracer:
    """Obtain a tracer instance bound to the active TracerProvider."""
    return trace.get_tracer(name, version or __version__)


# Module-level tracer for general AgentLoupe tracing
tracer: trace.Tracer = get_tracer()
