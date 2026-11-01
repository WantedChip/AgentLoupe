"""AgentLoupe: Zero-infra, OpenTelemetry-native local debugger for multi-agent LLM pipelines."""

from agentloupe._version import __version__
from agentloupe.analysis.baseline import (
    BaselineResult,
    get_all_baselines,
    get_baseline,
    record_span_metrics,
    update_baseline,
)
from agentloupe.capture.checkpoint_saver import AgentLoupeCheckpointer
from agentloupe.capture.rationale import (
    DecisionRationale,
    extract_decision_rationale,
)
from agentloupe.diff.engine import diff_runs
from agentloupe.diff.schema import (
    AlignedStep,
    DiffSummary,
    DivergingEdge,
    RunDiff,
    StateDiff,
    ValueDiff,
)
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
from agentloupe.replay.breakpoints import (
    ActiveSession,
    check_breakpoint,
    clear_breakpoints,
    clear_sessions,
    get_breakpoints,
    get_session,
    is_breakpoint,
    list_sessions,
    remove_breakpoint,
    remove_session,
    register_session,
    resume_session,
    set_breakpoint,
    sync_breakpoints_to_graph,
)
from agentloupe.replay.export import (
    build_run_bundle,
    export_run,
    load_run_bundle,
)
from agentloupe.replay.fork import (
    ForkResult,
    fork_run,
)
from agentloupe.replay.loader import (
    import_run_bundle,
    parse_bundle,
)
from agentloupe.replay.schema import (
    CheckpointRecordExport,
    DecisionRationaleExport,
    DecisionRationaleRecordExport,
    RunBundle,
    RunMetadata,
    SpanEventExport,
    SpanEventRecordExport,
    SpanRecordExport,
)
from agentloupe.server.app import app, create_app
from agentloupe.server.launcher import ensure_server_running, stop_server
from agentloupe.server.ws import ConnectionManager
from agentloupe.storage.db import (
    CheckpointRecord,
    DecisionRationaleRecord,
    NodeBaselineRecord,
    get_all_node_baselines,
    get_checkpoint,
    get_checkpoints,
    get_checkpoints_for_thread,
    get_connection,
    get_db_path,
    get_decision_rationale,
    get_decision_rationales_for_run,
    get_node_baseline,
    init_db,
    insert_checkpoint,
    insert_decision_rationale,
    upsert_node_baseline,
)

__all__ = [
    "ActiveSession",
    "AgentLoupeCallbackHandler",
    "AgentLoupeCheckpointer",
    "AlignedStep",
    "BaselineResult",
    "CheckpointRecord",
    "CheckpointRecordExport",
    "ConnectionManager",
    "DecisionRationale",
    "DecisionRationaleExport",
    "DecisionRationaleRecord",
    "DecisionRationaleRecordExport",
    "DiffSummary",
    "DivergingEdge",
    "ForkResult",
    "LazyServerSpanExporter",
    "NodeBaselineRecord",
    "PYDANTIC_AI_DIVERGENCE_MAP",
    "RunBundle",
    "RunDiff",
    "RunMetadata",
    "SQLiteSpanExporter",
    "SpanEventExport",
    "SpanEventRecordExport",
    "SpanRecordExport",
    "StateDiff",
    "ValueDiff",
    "__version__",
    "app",
    "build_run_bundle",
    "check_breakpoint",
    "clear_breakpoints",
    "clear_sessions",
    "clear_thread_run_mappings",
    "create_app",
    "create_tracer_provider",
    "diff_runs",
    "ensure_server_running",
    "export_run",
    "extract_decision_rationale",
    "fork_run",
    "get_all_baselines",
    "get_all_node_baselines",
    "get_baseline",
    "get_breakpoints",
    "get_checkpoint",
    "get_checkpoints",
    "get_checkpoints_for_thread",
    "get_connection",
    "get_db_path",
    "get_decision_rationale",
    "get_decision_rationales_for_run",
    "get_node_baseline",
    "get_run_id_for_thread",
    "get_session",
    "get_thread_id_for_run",
    "get_tracer",
    "import_run_bundle",
    "init_db",
    "init_tracer_provider",
    "insert_checkpoint",
    "insert_decision_rationale",
    "instrument",
    "instrument_pydantic_ai",
    "is_breakpoint",
    "list_sessions",
    "load_run_bundle",
    "parse_bundle",
    "record_span_metrics",
    "register_session",
    "register_thread_run",
    "remove_breakpoint",
    "remove_session",
    "resume_session",
    "set_breakpoint",
    "stop_server",
    "sync_breakpoints_to_graph",
    "tracer",
    "update_baseline",
    "upsert_node_baseline",
]
