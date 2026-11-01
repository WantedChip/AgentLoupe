"""AgentLoupe: Zero-infra, OpenTelemetry-native local debugger for multi-agent LLM pipelines."""

from agentloupe._version import __version__
from agentloupe.otel.provider import get_tracer, init_tracer_provider, tracer
from agentloupe.otel.sqlite_exporter import SQLiteSpanExporter
from agentloupe.storage.db import get_connection, get_db_path, init_db

__all__ = [
    "SQLiteSpanExporter",
    "__version__",
    "get_connection",
    "get_db_path",
    "get_tracer",
    "init_db",
    "init_tracer_provider",
    "tracer",
]
