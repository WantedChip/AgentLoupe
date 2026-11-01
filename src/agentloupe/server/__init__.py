"""AgentLoupe local server package."""

from __future__ import annotations

from agentloupe.server.app import app, create_app
from agentloupe.server.launcher import (
    ensure_server_running,
    get_lock_path,
    get_running_server_info,
    is_server_running,
    stop_server,
)
from agentloupe.server.ws import (
    ConnectionManager,
    get_recent_spans,
    make_backlog_event,
    make_hello_event,
    make_span_event,
    make_spans_event,
)

__all__ = [
    "ConnectionManager",
    "app",
    "create_app",
    "ensure_server_running",
    "get_lock_path",
    "get_recent_spans",
    "get_running_server_info",
    "is_server_running",
    "make_backlog_event",
    "make_hello_event",
    "make_span_event",
    "make_spans_event",
    "stop_server",
]
