"""Integration modules for agent frameworks in AgentLoupe."""

from agentloupe.capture.checkpoint_saver import (
    AgentLoupeCheckpointer,
    extract_state_snapshot_values,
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

__all__ = [
    "AgentLoupeCallbackHandler",
    "AgentLoupeCheckpointer",
    "PYDANTIC_AI_DIVERGENCE_MAP",
    "clear_thread_run_mappings",
    "extract_state_snapshot_values",
    "get_run_id_for_thread",
    "get_thread_id_for_run",
    "instrument",
    "instrument_pydantic_ai",
    "register_thread_run",
]
