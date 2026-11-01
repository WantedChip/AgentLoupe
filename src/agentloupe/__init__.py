"""AgentLoupe: Zero-infra, OpenTelemetry-native local debugger for multi-agent LLM pipelines."""

from agentloupe._version import __version__
from agentloupe.integrations.langgraph import AgentLoupeCallbackHandler, instrument
from agentloupe.integrations.pydantic_ai import (
    PYDANTIC_AI_DIVERGENCE_MAP,
    instrument_pydantic_ai,
)
from agentloupe.otel.http_exporter import LazyServerSpanExporter
from agentloupe.otel.provider import (
    create_tracer_provider,
    get_tracer,
    init_tracer_provider,
    tracer,
)
from agentloupe.otel.sqlite_exporter import SQLiteSpanExporter
from agentloupe.server.app import app, create_app
from agentloupe.server.launcher import ensure_server_running, stop_server
from agentloupe.server.ws import ConnectionManager
from agentloupe.storage.db import get_connection, get_db_path, init_db

__all__ = [
    "AgentLoupeCallbackHandler",
    "ConnectionManager",
    "LazyServerSpanExporter",
    "PYDANTIC_AI_DIVERGENCE_MAP",
    "SQLiteSpanExporter",
    "__version__",
    "app",
    "create_app",
    "create_tracer_provider",
    "ensure_server_running",
    "get_connection",
    "get_db_path",
    "get_tracer",
    "init_db",
    "init_tracer_provider",
    "instrument",
    "instrument_pydantic_ai",
    "stop_server",
    "tracer",
]
