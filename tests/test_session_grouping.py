"""Tests for v0.5.3 Session / Conversation Grouping."""

import asyncio
from pathlib import Path
import sqlite3
import time
from typing import Any

from fastapi.testclient import TestClient
from opentelemetry import baggage, trace
import pytest

import agentloupe
from agentloupe.integrations.langgraph import AgentLoupeCallbackHandler, clear_thread_run_mappings
from agentloupe.otel.provider import create_tracer_provider
from agentloupe.otel.semconv import AGENTLOUPE_SESSION_ID, AGENTLOUPE_SESSION_LABEL
from agentloupe.otel.sqlite_exporter import SQLiteSpanExporter
from agentloupe.server.app import create_app
from agentloupe.session import (
    get_current_session_id,
    get_current_session_label,
    session,
    set_current_session_id,
    set_current_session_label,
)
from agentloupe.storage.db import (
    get_session,
    get_session_runs,
    init_db,
    link_session_run,
    list_sessions,
    upsert_session,
)


@pytest.fixture(autouse=True)
def cleanup():
    """Ensure thread mappings and session context are clean before and after each test."""
    clear_thread_run_mappings()
    set_current_session_id(None)
    set_current_session_label(None)
    yield
    clear_thread_run_mappings()
    set_current_session_id(None)
    set_current_session_label(None)


def test_session_context_manager_and_helpers():
    """Verify session context manager sets and restores ContextVar and Baggage."""
    assert get_current_session_id() is None
    assert get_current_session_label() is None

    with session("session-1", label="Customer Support"):
        assert get_current_session_id() == "session-1"
        assert get_current_session_label() == "Customer Support"
        assert baggage.get_baggage(AGENTLOUPE_SESSION_ID) == "session-1"
        assert baggage.get_baggage(AGENTLOUPE_SESSION_LABEL) == "Customer Support"

        # Nested session override
        with session("nested-session", label="Sub-task"):
            assert get_current_session_id() == "nested-session"
            assert get_current_session_label() == "Sub-task"

        # Restores outer
        assert get_current_session_id() == "session-1"
        assert get_current_session_label() == "Customer Support"

    assert get_current_session_id() is None
    assert get_current_session_label() is None


def test_session_decorator_sync_and_async():
    """Verify session decorator wraps synchronous and asynchronous functions."""
    @session("sync-sess-99", label="Sync Turn")
    def run_sync(x: int) -> int:
        assert get_current_session_id() == "sync-sess-99"
        assert get_current_session_label() == "Sync Turn"
        return x * 2

    assert run_sync(21) == 42
    assert get_current_session_id() is None

    @session("async-sess-100", label="Async Turn")
    async def run_async(y: str) -> str:
        assert get_current_session_id() == "async-sess-100"
        assert get_current_session_label() == "Async Turn"
        return y.upper()

    res = asyncio.run(run_async("hello"))
    assert res == "HELLO"
    assert get_current_session_id() is None


def test_session_empty_id_raises():
    """Verify session raises ValueError for empty or whitespace IDs."""
    with pytest.raises(ValueError):
        session("")

    with pytest.raises(ValueError):
        session("   ")


def test_storage_db_functions(tmp_path: Path):
    """Verify SQLite CRUD functions for sessions and session_runs."""
    db_file = tmp_path / "test_sessions.db"
    init_db(db_file)

    # 1. Upsert session
    s1 = upsert_session("sess-alpha", label="Support Ticket", db_path=db_file)
    assert s1.session_id == "sess-alpha"
    assert s1.label == "Support Ticket"

    # 2. Link runs
    link_session_run("sess-alpha", "run-turn-1", created_at=1000, db_path=db_file)
    link_session_run("sess-alpha", "run-turn-2", created_at=2000, db_path=db_file)

    # 3. Retrieve session details
    rec = get_session("sess-alpha", db_path=db_file)
    assert rec is not None
    assert rec.session_id == "sess-alpha"
    assert rec.turn_count == 2
    assert len(rec.runs) == 2
    assert rec.runs[0]["run_id"] == "run-turn-1"
    assert rec.runs[1]["run_id"] == "run-turn-2"

    # 4. List sessions
    all_sess = list_sessions(db_path=db_file)
    assert len(all_sess) == 1
    assert all_sess[0].session_id == "sess-alpha"
    assert all_sess[0].turn_count == 2

    # Non-existent session
    assert get_session("unknown", db_path=db_file) is None


def test_two_pipeline_runs_grouped_under_one_session(tmp_path: Path):
    """Verify two runs executed under the same session ID are linked in SQLite."""
    db_file = tmp_path / "grouped_runs.db"
    exporter = SQLiteSpanExporter(db_path=db_file)
    provider = create_tracer_provider(exporter=exporter, db_path=db_file)
    tracer = provider.get_tracer("test-agent")

    # Turn 1
    with session("multi-turn-conv", label="Chat Session"):
        with tracer.start_as_current_span("turn_1") as s1:
            s1.set_attribute("agentloupe.run_id", "run-turn-1")
            s1.set_attribute("agentloupe.node.name", "chatbot")

    # Turn 2
    with session("multi-turn-conv", label="Chat Session"):
        with tracer.start_as_current_span("turn_2") as s2:
            s2.set_attribute("agentloupe.run_id", "run-turn-2")
            s2.set_attribute("agentloupe.node.name", "chatbot")

    provider.force_flush()
    exporter.shutdown()

    # Verify database linkage
    sess = get_session("multi-turn-conv", db_path=db_file)
    assert sess is not None
    assert sess.session_id == "multi-turn-conv"
    assert sess.label == "Chat Session"
    assert sess.turn_count == 2
    assert [r["run_id"] for r in sess.runs] == ["run-turn-1", "run-turn-2"]


def test_ungrouped_run_remains_isolated(tmp_path: Path):
    """Verify runs executed without a session ID are never linked to any session."""
    db_file = tmp_path / "ungrouped.db"
    exporter = SQLiteSpanExporter(db_path=db_file)
    provider = create_tracer_provider(exporter=exporter, db_path=db_file)
    tracer = provider.get_tracer("test-agent")

    # Run without session
    with tracer.start_as_current_span("single_shot_run") as s:
        s.set_attribute("agentloupe.run_id", "run-isolated-1")
        s.set_attribute("agentloupe.node.name", "generator")

    provider.force_flush()
    exporter.shutdown()

    # Sessions table must be completely empty
    sessions_list = list_sessions(db_path=db_file)
    assert len(sessions_list) == 0


def test_auto_derivation_from_langgraph_thread_id(tmp_path: Path):
    """Verify that when no explicit session is set, LangGraph thread_id is automatically used as session_id."""
    db_file = tmp_path / "langgraph_thread.db"
    exporter = SQLiteSpanExporter(db_path=db_file)
    provider = create_tracer_provider(exporter=exporter, db_path=db_file)
    tracer = provider.get_tracer("langgraph-agent")

    handler = AgentLoupeCallbackHandler(tracer=tracer)

    # First turn of thread-456
    run_id_1 = "lg-run-1"
    handler.on_chain_start(
        serialized={"name": "agent_graph"},
        inputs={"messages": ["Hello"]},
        run_id=run_id_1,
        metadata={"thread_id": "thread-456"},
    )
    handler.on_chain_end(outputs={"messages": ["Hi there"]}, run_id=run_id_1)

    # Second turn of thread-456
    run_id_2 = "lg-run-2"
    handler.on_chain_start(
        serialized={"name": "agent_graph"},
        inputs={"messages": ["How are you?"]},
        run_id=run_id_2,
        metadata={"thread_id": "thread-456"},
    )
    handler.on_chain_end(outputs={"messages": ["I'm doing great!"]}, run_id=run_id_2)

    provider.force_flush()
    exporter.shutdown()

    # Verify session automatically derived from thread_id
    sess = get_session("thread-456", db_path=db_file)
    assert sess is not None
    assert sess.session_id == "thread-456"
    assert sess.turn_count == 2
    assert [r["run_id"] for r in sess.runs] == [run_id_1, run_id_2]


def test_api_sessions_endpoints(tmp_path: Path):
    """Verify GET /api/sessions and GET /api/sessions/{session_id} FastAPI endpoints."""
    db_file = tmp_path / "api_sessions.db"
    init_db(db_file)

    # Seed 2 sessions
    upsert_session("session-alpha", label="Alpha Conversation", created_at=1000, updated_at=1000, db_path=db_file)
    link_session_run("session-alpha", "run-1", created_at=1000, db_path=db_file)
    link_session_run("session-alpha", "run-2", created_at=2000, db_path=db_file)

    upsert_session("session-beta", label="Beta Conversation", created_at=3000, updated_at=3000, db_path=db_file)
    link_session_run("session-beta", "run-3", created_at=3000, db_path=db_file)

    # Add spans for run-1 and run-2 to verify run metadata calculation
    exporter = SQLiteSpanExporter(db_path=db_file)
    provider = create_tracer_provider(exporter=exporter, db_path=db_file)
    tracer = provider.get_tracer("api-test")

    with tracer.start_as_current_span("span_1") as s:
        s.set_attribute("agentloupe.run_id", "run-1")
    with tracer.start_as_current_span("span_2") as s:
        s.set_attribute("agentloupe.run_id", "run-2")

    provider.force_flush()
    exporter.shutdown()

    app = create_app(db_path=db_file)
    client = TestClient(app)

    # 1. GET /api/sessions
    resp = client.get("/api/sessions")
    assert resp.status_code == 200
    sessions_data = resp.json()
    assert len(sessions_data) == 2
    # Ordered by updated_at DESC (session-beta: 3000, session-alpha: 2000)
    assert sessions_data[0]["session_id"] == "session-beta"
    assert sessions_data[0]["turn_count"] == 1
    assert sessions_data[1]["session_id"] == "session-alpha"
    assert sessions_data[1]["turn_count"] == 2

    # 2. GET /api/sessions/session-alpha
    resp_alpha = client.get("/api/sessions/session-alpha")
    assert resp_alpha.status_code == 200
    alpha_data = resp_alpha.json()
    assert alpha_data["session_id"] == "session-alpha"
    assert alpha_data["label"] == "Alpha Conversation"
    assert alpha_data["turn_count"] == 2
    runs = alpha_data["runs"]
    assert len(runs) == 2
    assert runs[0]["run_id"] == "run-1"
    assert runs[1]["run_id"] == "run-2"
    assert runs[0]["span_count"] >= 1
    assert "duration_ms" in runs[0]
    assert "status" in runs[0]

    # 3. GET /api/sessions/unknown -> 404
    resp_unknown = client.get("/api/sessions/non-existent")
    assert resp_unknown.status_code == 404
    assert "not found" in resp_unknown.json()["detail"].lower()
