"""AgentLoupe Breakpoint & Active Session Management for LangGraph (Phase v0.3.6).

Provides an in-process breakpoint registry and active session tracking engine for
live LangGraph pipelines, enabling node-boundary execution pausing, inspection,
dynamic state modification, and seamless resumption via LangGraph's native
`interrupt_before` and `Command(resume=...)` mechanisms.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import logging
import threading
import time
from typing import Any, Callable

logger = logging.getLogger(__name__)

# Thread-safe breakpoint registry
_BREAKPOINTS: set[str] = set()
_BREAKPOINT_LOCK = threading.Lock()

# Thread-safe active session registry
_ACTIVE_SESSIONS: dict[str, "ActiveSession"] = {}
_THREAD_TO_SESSION: dict[str, str] = {}
_SESSION_LOCK = threading.Lock()


@dataclass
class ActiveSession:
    """Represents a live running or paused LangGraph pipeline session."""

    run_id: str
    thread_id: str
    graph: Any
    config: dict[str, Any] = field(default_factory=dict)
    status: str = "paused"  # "running", "paused", "completed", "error"
    created_at: float = field(default_factory=time.time)
    last_active_at: float = field(default_factory=time.time)
    metadata: dict[str, Any] = field(default_factory=dict)


def set_breakpoint(node_name: str) -> set[str]:
    """Register a breakpoint for the given node name.

    Automatically syncs all active graph sessions so node execution will
    pause before entering this node.

    Args:
        node_name: Name of the LangGraph node to pause before.

    Returns:
        Set of all currently active breakpoint node names.
    """
    clean_name = str(node_name).strip()
    with _BREAKPOINT_LOCK:
        _BREAKPOINTS.add(clean_name)
        current = set(_BREAKPOINTS)

    _sync_all_active_sessions()
    return current


def remove_breakpoint(node_name: str) -> set[str]:
    """Remove a breakpoint for the given node name.

    Args:
        node_name: Name of the node breakpoint to remove.

    Returns:
        Set of all currently active breakpoint node names.
    """
    clean_name = str(node_name).strip()
    with _BREAKPOINT_LOCK:
        _BREAKPOINTS.discard(clean_name)
        current = set(_BREAKPOINTS)

    _sync_all_active_sessions()
    return current


def clear_breakpoints() -> set[str]:
    """Clear all registered breakpoints.

    Returns:
        Empty set of breakpoints.
    """
    with _BREAKPOINT_LOCK:
        _BREAKPOINTS.clear()

    _sync_all_active_sessions()
    return set()


def get_breakpoints() -> set[str]:
    """Retrieve a copy of all registered breakpoint node names."""
    with _BREAKPOINT_LOCK:
        return set(_BREAKPOINTS)


def is_breakpoint(node_name: str) -> bool:
    """Check if a node name is currently registered as an active breakpoint."""
    with _BREAKPOINT_LOCK:
        return str(node_name).strip() in _BREAKPOINTS


def sync_breakpoints_to_graph(graph: Any) -> None:
    """Synchronize registered breakpoints to a compiled LangGraph graph's interrupt_before_nodes.

    Args:
        graph: CompiledStateGraph or Pregel instance.
    """
    if not hasattr(graph, "interrupt_before_nodes"):
        return

    nodes_list = getattr(graph, "interrupt_before_nodes")
    if not isinstance(nodes_list, list):
        return

    active_bp = get_breakpoints()
    for node in active_bp:
        if node not in nodes_list:
            nodes_list.append(node)


def _sync_all_active_sessions() -> None:
    """Internal helper to synchronize current breakpoints to all registered graph sessions."""
    with _SESSION_LOCK:
        sessions = list(_ACTIVE_SESSIONS.values())

    for session in sessions:
        try:
            sync_breakpoints_to_graph(session.graph)
        except Exception as exc:
            logger.debug("Failed to sync breakpoints to session %s: %s", session.run_id, exc)


def register_session(
    run_id: str,
    graph: Any,
    config: dict[str, Any] | None = None,
    thread_id: str | None = None,
    status: str = "paused",
    metadata: dict[str, Any] | None = None,
) -> ActiveSession:
    """Register or update an active LangGraph execution session.

    Args:
        run_id: AgentLoupe run ID for this execution.
        graph: CompiledStateGraph or Pregel instance.
        config: RunnableConfig dictionary containing thread_id.
        thread_id: Optional explicit thread ID.
        status: Initial status ("paused", "running", etc.).
        metadata: Optional metadata dictionary.

    Returns:
        Registered ActiveSession instance.
    """
    cfg = dict(config or {})
    resolved_thread = thread_id
    if not resolved_thread:
        configurable = cfg.get("configurable", {})
        if isinstance(configurable, dict):
            resolved_thread = configurable.get("thread_id")

    if not resolved_thread:
        from agentloupe.integrations.langgraph import get_thread_id_for_run

        resolved_thread = get_thread_id_for_run(run_id) or run_id

    # Ensure config has thread_id and run_id set
    if "configurable" not in cfg or not isinstance(cfg["configurable"], dict):
        cfg["configurable"] = {}
    cfg["configurable"]["thread_id"] = resolved_thread
    cfg["configurable"]["run_id"] = str(run_id)
    cfg["run_id"] = str(run_id)

    # Register thread <-> run mapping so checkpointer and handler associate properly
    from agentloupe.integrations.langgraph import register_thread_run

    register_thread_run(resolved_thread, str(run_id))

    # Sync active breakpoints to the graph
    sync_breakpoints_to_graph(graph)

    session = ActiveSession(
        run_id=str(run_id),
        thread_id=str(resolved_thread),
        graph=graph,
        config=cfg,
        status=status,
        created_at=time.time(),
        last_active_at=time.time(),
        metadata=dict(metadata or {}),
    )

    with _SESSION_LOCK:
        _ACTIVE_SESSIONS[session.run_id] = session
        _THREAD_TO_SESSION[session.thread_id] = session.run_id

    return session


def get_session(identifier: str) -> ActiveSession | None:
    """Retrieve an active session by run_id or thread_id.

    Args:
        identifier: run_id or thread_id string.

    Returns:
        ActiveSession if found, None otherwise.
    """
    with _SESSION_LOCK:
        if identifier in _ACTIVE_SESSIONS:
            return _ACTIVE_SESSIONS[identifier]
        run_id = _THREAD_TO_SESSION.get(identifier)
        if run_id and run_id in _ACTIVE_SESSIONS:
            return _ACTIVE_SESSIONS[run_id]
        return None


def remove_session(identifier: str) -> ActiveSession | None:
    """Remove an active session from tracking by run_id or thread_id."""
    with _SESSION_LOCK:
        session = None
        if identifier in _ACTIVE_SESSIONS:
            session = _ACTIVE_SESSIONS.pop(identifier)
        else:
            run_id = _THREAD_TO_SESSION.pop(identifier, None)
            if run_id and run_id in _ACTIVE_SESSIONS:
                session = _ACTIVE_SESSIONS.pop(run_id)

        if session is not None:
            _THREAD_TO_SESSION.pop(session.thread_id, None)
        return session


def clear_sessions() -> None:
    """Clear all active session registrations."""
    with _SESSION_LOCK:
        _ACTIVE_SESSIONS.clear()
        _THREAD_TO_SESSION.clear()


def list_sessions() -> list[ActiveSession]:
    """Retrieve a list of all currently tracked active sessions."""
    with _SESSION_LOCK:
        return list(_ACTIVE_SESSIONS.values())


def resume_session(
    run_id: str,
    resume_value: Any = None,
    modified_state: dict[str, Any] | None = None,
) -> Any:
    """Resume a paused LangGraph execution session.

    If modified_state is provided, updates the graph state before resuming.
    If resume_value is provided, passes Command(resume=resume_value) to graph.invoke;
    otherwise invokes with None to continue execution from the current checkpoint.

    Args:
        run_id: Target session run_id or thread_id.
        resume_value: Optional value to pass to Command(resume=...).
        modified_state: Optional state dictionary to inject via graph.update_state.

    Returns:
        Graph invocation result.

    Raises:
        ValueError: If no active session exists for the given run_id.
    """
    session = get_session(run_id)
    if session is None:
        raise ValueError(f"No active live session found for run '{run_id}'")

    session.last_active_at = time.time()
    session.status = "running"

    try:
        # Update state if requested
        if modified_state is not None:
            if hasattr(session.graph, "update_state"):
                session.graph.update_state(session.config, modified_state)

        # Invoke continuation
        if resume_value is not None:
            try:
                from langgraph.types import Command

                result = session.graph.invoke(Command(resume=resume_value), config=session.config)
            except ImportError:
                result = session.graph.invoke(resume_value, config=session.config)
        else:
            result = session.graph.invoke(None, config=session.config)

        # Check post-invocation status
        if hasattr(session.graph, "get_state"):
            state = session.graph.get_state(session.config)
            if state and getattr(state, "next", None):
                session.status = "paused"
            else:
                session.status = "completed"
        else:
            session.status = "completed"

        return result

    except Exception as exc:
        # Check if pause was triggered via interrupt
        if hasattr(session.graph, "get_state"):
            state = session.graph.get_state(session.config)
            if state and getattr(state, "next", None):
                session.status = "paused"
                return None
        session.status = "error"
        raise exc


def check_breakpoint(node_name: str, message: str | None = None) -> None:
    """Interruption hook to be called inside or before a node execution.

    If node_name is registered as an active breakpoint, triggers LangGraph's
    native interrupt() mechanism to pause execution and record a checkpoint.

    Args:
        node_name: Name of the current node being evaluated.
        message: Optional custom pause message.
    """
    if is_breakpoint(node_name):
        try:
            from langgraph.types import interrupt

            interrupt(message or f"AgentLoupe breakpoint reached at node '{node_name}'")
        except ImportError:
            logger.warning(
                "langgraph.types.interrupt is not available; cannot interrupt node '%s'",
                node_name,
            )
