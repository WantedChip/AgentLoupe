"""Tests for AgentLoupe PydanticAI integration.

Verifies:
1. End-to-end toy PydanticAI agent execution with TestModel lands in SQLite via the storage pipeline.
2. Parent-child span hierarchy with tools (root agent run -> model requests -> tool execution).
3. Calling instrument() multiple times is strictly idempotent and does not produce duplicate spans.
4. Error handling: tool exceptions propagate to caller while being recorded as StatusCode.ERROR on spans
   with exception events in SQLite.
5. End-to-end trace delivery via the local server / OTLP HTTP ingestion pipeline.
6. Per-agent instrumentation (instrumenting a specific Agent instance).
7. Exported PYDANTIC_AI_DIVERGENCE_MAP presence and structure.
"""

from __future__ import annotations

import json
from pathlib import Path
import time
from typing import Any

import pytest
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.trace import StatusCode
from pydantic_ai import Agent
from pydantic_ai.models.test import TestModel
from starlette.testclient import TestClient

from agentloupe.integrations.pydantic_ai import (
    PYDANTIC_AI_DIVERGENCE_MAP,
    _reset_instrumentation,
    instrument,
    instrument_pydantic_ai,
)
from agentloupe.otel.provider import build_resource, create_tracer_provider
from agentloupe.otel.sqlite_exporter import SQLiteSpanExporter
from agentloupe.server.app import create_app
from agentloupe.server.launcher import stop_server
from agentloupe.storage.db import get_connection


@pytest.fixture(autouse=True)
def cleanup_instrumentation():
    """Ensure PydanticAI instrumentation state is cleanly reset before and after every test."""
    _reset_instrumentation()
    yield
    _reset_instrumentation()


def _build_test_provider(db_path: Path) -> tuple[TracerProvider, SQLiteSpanExporter]:
    """Helper to construct an isolated TracerProvider writing directly to SQLite."""
    exporter = SQLiteSpanExporter(db_path=db_path)
    provider = TracerProvider(resource=build_resource("test-pydantic-ai"))
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    return provider, exporter


def test_pydantic_ai_toy_agent_storage_pipeline(tmp_path: Path) -> None:
    """Verify a toy PydanticAI agent run with TestModel persists correctly to SQLite."""
    db_path = tmp_path / "traces.db"
    provider, exporter = _build_test_provider(db_path)

    # Globally instrument PydanticAI pointing to our test provider
    instrument(tracer_provider=provider)

    agent = Agent(TestModel())
    result = agent.run_sync("What is the capital of France?")
    assert result.output == "success (no tool calls)"

    exporter.shutdown()
    provider.shutdown()

    conn = get_connection(db_path)
    spans = conn.execute(
        "SELECT span_id, parent_span_id, name, gen_ai_operation_name, gen_ai_model, gen_ai_system, run_id, attributes_json "
        "FROM spans ORDER BY start_time ASC"
    ).fetchall()
    conn.close()

    # Expect exactly 2 spans: root agent run span and nested model chat span
    assert len(spans) == 2

    root_span = next(s for s in spans if s["parent_span_id"] is None)
    chat_span = next(s for s in spans if s["parent_span_id"] == root_span["span_id"])

    assert "invoke_agent" in root_span["name"] or "agent" in root_span["name"]
    assert root_span["gen_ai_operation_name"] == "invoke_agent"
    assert root_span["run_id"] is not None

    root_attrs = json.loads(root_span["attributes_json"])
    assert "gen_ai.agent.name" in root_attrs or "agent_name" in root_attrs
    assert "final_result" in root_attrs

    assert "chat" in chat_span["name"]
    assert chat_span["gen_ai_operation_name"] == "chat"
    assert chat_span["gen_ai_model"] == "test"
    assert chat_span["gen_ai_system"] == "test"
    assert chat_span["run_id"] == root_span["run_id"]


def test_pydantic_ai_with_tools_hierarchy(tmp_path: Path) -> None:
    """Verify tool execution spans are nested under the root agent span with tool attributes."""
    db_path = tmp_path / "traces.db"
    provider, exporter = _build_test_provider(db_path)

    instrument(tracer_provider=provider)

    agent = Agent(TestModel(call_tools=["multiply"]))

    @agent.tool_plain
    def multiply(a: int, b: int) -> int:
        return a * b

    result = agent.run_sync("Multiply 6 by 7")
    assert result is not None

    exporter.shutdown()
    provider.shutdown()

    conn = get_connection(db_path)
    spans = conn.execute(
        "SELECT span_id, parent_span_id, name, gen_ai_operation_name, gen_ai_model, attributes_json "
        "FROM spans ORDER BY start_time ASC"
    ).fetchall()
    conn.close()

    # Spans: 1 root agent span, 1st model request, 1 tool execution, 2nd model request
    assert len(spans) == 4

    root_span = next(s for s in spans if s["parent_span_id"] is None)
    tool_spans = [s for s in spans if s["gen_ai_operation_name"] == "execute_tool"]
    chat_spans = [s for s in spans if s["gen_ai_operation_name"] == "chat"]

    assert len(tool_spans) == 1
    tool_span = tool_spans[0]
    assert tool_span["parent_span_id"] == root_span["span_id"]
    assert "multiply" in tool_span["name"]

    tool_attrs = json.loads(tool_span["attributes_json"])
    assert tool_attrs.get("gen_ai.tool.name") == "multiply"
    assert "gen_ai.tool.call.arguments" in tool_attrs
    assert "gen_ai.tool.call.result" in tool_attrs

    assert len(chat_spans) == 2
    for cs in chat_spans:
        assert cs["parent_span_id"] == root_span["span_id"]


def test_instrument_idempotency(tmp_path: Path) -> None:
    """Verify calling instrument() multiple times does not register duplicate spans or processors."""
    db_path = tmp_path / "traces.db"
    provider, exporter = _build_test_provider(db_path)

    # Call instrument multiple times
    instrument(tracer_provider=provider)
    instrument(tracer_provider=provider)
    instrument(tracer_provider=provider)
    instrument_pydantic_ai(tracer_provider=provider)

    agent = Agent(TestModel())
    # Also test per-agent instrument idempotency
    instrument(agent, tracer_provider=provider)
    instrument(agent, tracer_provider=provider)

    agent.run_sync("Hello again")

    exporter.shutdown()
    provider.shutdown()

    conn = get_connection(db_path)
    spans = conn.execute("SELECT span_id, name FROM spans").fetchall()
    conn.close()

    # Exactly 2 spans should be captured (1 agent run, 1 chat model) - NOT multiplied by 4 or 6
    assert len(spans) == 2


def test_error_handling_tool_exception(tmp_path: Path) -> None:
    """Verify exceptions in tools propagate to caller and are recorded as StatusCode.ERROR on spans."""
    db_path = tmp_path / "traces.db"
    provider, exporter = _build_test_provider(db_path)

    instrument(tracer_provider=provider)

    agent = Agent(TestModel(call_tools=["failing_tool"]))

    @agent.tool_plain
    def failing_tool(x: int) -> str:
        raise ValueError("Critical tool breakdown")

    # Invariant: Exception must propagate to caller and not be swallowed
    with pytest.raises(ValueError, match="Critical tool breakdown"):
        agent.run_sync("Trigger failure")

    exporter.shutdown()
    provider.shutdown()

    conn = get_connection(db_path)
    spans = conn.execute("SELECT span_id, name, status, status_message FROM spans").fetchall()
    events = conn.execute("SELECT span_id, name, attributes_json FROM span_events").fetchall()
    conn.close()

    # Both tool span and agent run span should be marked ERROR
    error_spans = [s for s in spans if s["status"] == "ERROR"]
    assert len(error_spans) >= 2

    # Span events should record the exception
    exception_events = [e for e in events if e["name"] == "exception"]
    assert len(exception_events) >= 1

    event_attrs = json.loads(exception_events[0]["attributes_json"])
    assert "ValueError" in event_attrs.get("exception.type", "")
    assert "Critical tool breakdown" in event_attrs.get("exception.message", "")


def test_specific_agent_instrumentation(tmp_path: Path) -> None:
    """Verify passing a specific agent instance to instrument() configures that agent."""
    db_path = tmp_path / "traces.db"
    provider, exporter = _build_test_provider(db_path)

    # Do not instrument globally
    agent1 = Agent(TestModel())
    agent2 = Agent(TestModel())

    # Instrument only agent1
    instrumented_agent = instrument(agent1, tracer_provider=provider)
    assert instrumented_agent is agent1

    agent1.run_sync("Run agent 1")

    exporter.shutdown()
    provider.shutdown()

    conn = get_connection(db_path)
    spans = conn.execute("SELECT span_id, name FROM spans").fetchall()
    conn.close()

    # Only spans from agent1 should have been exported
    assert len(spans) == 2


def test_pydantic_ai_end_to_end_via_server(tmp_path: Path) -> None:
    """Verify PydanticAI spans delivered through TracerProvider + lazy server land in SQLite."""
    db_path = tmp_path / "server_traces.db"
    try:
        provider = create_tracer_provider(db_path=db_path, use_server=True)
        instrument(tracer_provider=provider)

        agent = Agent(TestModel())
        res = agent.run_sync("Hello server")
        assert res.output == "success (no tool calls)"

        provider.force_flush()
        provider.shutdown()

        conn = get_connection(db_path)
        spans = conn.execute("SELECT span_id, name, gen_ai_operation_name, gen_ai_model FROM spans").fetchall()
        conn.close()

        assert len(spans) == 2
        assert any(s["gen_ai_operation_name"] == "invoke_agent" for s in spans)
        assert any(s["gen_ai_operation_name"] == "chat" for s in spans)
    finally:
        stop_server(db_path=db_path)


def test_divergence_map_exported() -> None:
    """Verify PYDANTIC_AI_DIVERGENCE_MAP is exported and contains all architectural divergence details."""
    assert PYDANTIC_AI_DIVERGENCE_MAP is not None
    assert "root_span" in PYDANTIC_AI_DIVERGENCE_MAP
    assert "model_request_span" in PYDANTIC_AI_DIVERGENCE_MAP
    assert "tool_execution_span" in PYDANTIC_AI_DIVERGENCE_MAP
    assert "token_usage" in PYDANTIC_AI_DIVERGENCE_MAP
    assert "error_handling" in PYDANTIC_AI_DIVERGENCE_MAP

    root = PYDANTIC_AI_DIVERGENCE_MAP["root_span"]
    assert root["langgraph_run_id_attr"] == "agentloupe.run_id"
    assert root["pydantic_ai_run_id_attr"] == "gen_ai.agent.call.id"
    assert root["langgraph_input_payload_attr"] == "gen_ai.content.prompt"
    assert root["pydantic_ai_input_payload_attr"] == "pydantic_ai.all_messages"
