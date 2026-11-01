"""AgentLoupe: Zero-infra, OpenTelemetry-native local debugger for multi-agent LLM pipelines."""

from agentloupe._version import __version__
from agentloupe.capture.checkpoint_saver import AgentLoupeCheckpointer
from agentloupe.integrations.langgraph import (
    AgentLoupeCallbackHandler,
    clear_thread_run_mappings,
    get_run_id_for_thread,
    get_thread_id_for_run,
    instrument,
    register_thread_run,
)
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
from agentloupe.storage.db import (
    CheckpointRecord,
    get_checkpoint,
    get_checkpoints,
    get_checkpoints_for_thread,
    get_connection,
    get_db_path,
    init_db,
    insert_checkpoint,
)

__all__ = [
    "AgentLoupeCallbackHandler",
    "AgentLoupeCheckpointer",
    "CheckpointRecord",
    "ConnectionManager",
    "LazyServerSpanExporter",
    "PYDANTIC_AI_DIVERGENCE_MAP",
    "SQLiteSpanExporter",
    "__version__",
    "app",
    "clear_thread_run_mappings",
    "create_app",
    "create_tracer_provider",
    "ensure_server_running",
    "get_checkpoint",
    "get_checkpoints",
    "get_checkpoints_for_thread",
    "get_connection",
    "get_db_path",
    "get_run_id_for_thread",
    "get_thread_id_for_run",
    "get_tracer",
    "init_db",
    "init_tracer_provider",
    "insert_checkpoint",
    "instrument",
    "instrument_pydantic_ai",
    "register_thread_run",
    "stop_server",
    "tracer",
]
