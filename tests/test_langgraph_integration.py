"""Tests for AgentLoupe LangGraph integration.

Verifies:
1. 3-node graph topology (node_a -> node_b with FakeListLLM -> node_c) produces exactly
   1 root span, 3 node spans, and 1 LLM span correctly nested under node_b.
2. Error propagation: node exceptions propagate to caller, while spans are marked ERROR
   and exception details are recorded in SQLite.
3. Both .invoke() and .stream() execution modes work without crashing.
4. Payload capture default vs. opt-out via AGENTLOUPE_CAPTURE_PAYLOADS=false.
5. 64 KB truncation guard on large payloads.
6. instrument(graph) convenience helper.
7. Tool call nesting inside graph nodes.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import TypedDict

import pytest
from langchain_core.language_models.fake import FakeListLLM
from langchain_core.tools import tool
from langgraph.graph import END, START, StateGraph
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor

from agentloupe.integrations.langgraph import (
    MAX_PAYLOAD_SIZE,
    AgentLoupeCallbackHandler,
    instrument,
)
from agentloupe.otel.provider import build_resource
from agentloupe.otel.semconv import (
    GEN_AI_OPERATION_NAME,
    GEN_AI_REQUEST_MODEL,
    GEN_AI_SYSTEM,
)
from agentloupe.otel.sqlite_exporter import SQLiteSpanExporter
from agentloupe.storage.db import get_connection


class PipelineState(TypedDict):
    text: str
    step_count: int


def _build_test_tracer_provider(db_path: Path) -> tuple[TracerProvider, SQLiteSpanExporter]:
    """Helper to construct an isolated TracerProvider writing to a local SQLite database."""
    exporter = SQLiteSpanExporter(db_path=db_path)
    provider = TracerProvider(resource=build_resource("test-langgraph"))
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    return provider, exporter


def test_three_node_graph_with_nested_llm(tmp_path: Path) -> None:
    """Verify 3-node graph produces 1 root, 3 node child spans, and 1 LLM span nested under node_b."""
    db_path = tmp_path / "traces.db"
    provider, exporter = _build_test_tracer_provider(db_path)
    tracer = provider.get_tracer("agentloupe.langgraph.test")
    handler = AgentLoupeCallbackHandler(tracer=tracer)

    fake_llm = FakeListLLM(responses=["summarized content from fake llm"])

    builder = StateGraph(PipelineState)

    def node_a(state: PipelineState) -> PipelineState:
        return {"text": state["text"] + " [A]", "step_count": state["step_count"] + 1}

    def node_b(state: PipelineState) -> PipelineState:
        llm_out = fake_llm.invoke(state["text"])
        return {"text": f"{state['text']} [B: {llm_out}]", "step_count": state["step_count"] + 1}

    def node_c(state: PipelineState) -> PipelineState:
        return {"text": state["text"] + " [C]", "step_count": state["step_count"] + 1}

    builder.add_node("node_a", node_a)
    builder.add_node("node_b", node_b)
    builder.add_node("node_c", node_c)

    builder.add_edge(START, "node_a")
    builder.add_edge("node_a", "node_b")
    builder.add_edge("node_b", "node_c")
    builder.add_edge("node_c", END)

    graph = builder.compile(name="ThreeNodeToyGraph")

    result = graph.invoke(
        {"text": "initial", "step_count": 0},
        config={"callbacks": [handler]},
    )

    assert "[A]" in result["text"]
    assert "[B: summarized content from fake llm]" in result["text"]
    assert "[C]" in result["text"]
    assert result["step_count"] == 3

    exporter.shutdown()
    provider.shutdown()

    conn = get_connection(db_path)
    spans = conn.execute(
        """
        SELECT trace_id, span_id, parent_span_id, name, gen_ai_system, gen_ai_model,
               gen_ai_operation_name, run_id, attributes_json, status
        FROM spans
        ORDER BY start_time ASC
        """
    ).fetchall()
    conn.close()

    # Exactly 5 spans: 1 root ("ThreeNodeToyGraph"), 3 nodes ("node_a", "node_b", "node_c"), 1 LLM
    assert len(spans) == 5, f"Expected 5 spans, got {len(spans)}: {[s['name'] for s in spans]}"

    by_name = {s["name"]: s for s in spans}

    # 1. Root span
    root = by_name.get("ThreeNodeToyGraph")
    assert root is not None, "Root span named 'ThreeNodeToyGraph' not found"
    assert root["parent_span_id"] is None
    assert root["status"] == "OK"
    assert root["gen_ai_system"] == "langgraph"
    assert root["gen_ai_operation_name"] == "invoke"
    assert root["run_id"] is not None

    root_span_id = root["span_id"]
    root_trace_id = root["trace_id"]
    run_id = root["run_id"]

    # All spans must share identical trace_id and run_id
    for s in spans:
        assert s["trace_id"] == root_trace_id
        assert s["run_id"] == run_id

    # 2. Node spans: node_a, node_b, node_c must be direct children of root
    for node_name in ("node_a", "node_b", "node_c"):
        node_span = by_name.get(node_name)
        assert node_span is not None, f"Node span '{node_name}' not found"
        assert node_span["parent_span_id"] == root_span_id
        assert node_span["status"] == "OK"
        assert node_span["gen_ai_system"] == "langgraph"
        assert node_span["gen_ai_operation_name"] == "node"
        attrs = json.loads(node_span["attributes_json"])
        assert attrs.get("agentloupe.node.name") == node_name

    # 3. LLM span must be a direct child of node_b
    node_b_span = by_name["node_b"]
    llm_spans = [s for s in spans if s["name"] not in ("ThreeNodeToyGraph", "node_a", "node_b", "node_c")]
    assert len(llm_spans) == 1, f"Expected exactly 1 LLM span, found {len(llm_spans)}"
    llm_span = llm_spans[0]

    assert llm_span["parent_span_id"] == node_b_span["span_id"]
    assert llm_span["gen_ai_model"] == "FakeListLLM"
    assert llm_span["gen_ai_operation_name"] == "completion"
    assert llm_span["status"] == "OK"


def test_error_propagation_and_status(tmp_path: Path) -> None:
    """Verify that node exceptions propagate to caller and mark spans with ERROR status."""
    db_path = tmp_path / "traces.db"
    provider, exporter = _build_test_tracer_provider(db_path)
    tracer = provider.get_tracer("agentloupe.langgraph.test")
    handler = AgentLoupeCallbackHandler(tracer=tracer)

    builder = StateGraph(PipelineState)

    def ok_node(state: PipelineState) -> PipelineState:
        return {"text": "ok", "step_count": 1}

    def failing_node(state: PipelineState) -> PipelineState:
        raise ValueError("Critical failure in node_b")

    builder.add_node("node_a", ok_node)
    builder.add_node("node_b", failing_node)
    builder.add_edge(START, "node_a")
    builder.add_edge("node_a", "node_b")
    builder.add_edge("node_b", END)

    graph = builder.compile(name="FailingGraph")

    # Handler must NEVER swallow user exceptions
    with pytest.raises(ValueError, match="Critical failure in node_b") as exc_info:
        graph.invoke({"text": "start", "step_count": 0}, config={"callbacks": [handler]})

    assert "Critical failure in node_b" in str(exc_info.value)

    exporter.shutdown()
    provider.shutdown()

    conn = get_connection(db_path)
    spans = conn.execute(
        """
        SELECT span_id, parent_span_id, name, status, status_message
        FROM spans
        ORDER BY start_time ASC
        """
    ).fetchall()

    by_name = {s["name"]: s for s in spans}

    assert "FailingGraph" in by_name
    assert "node_a" in by_name
    assert "node_b" in by_name

    # node_a completed successfully before failure
    assert by_name["node_a"]["status"] == "OK"

    # node_b and root graph must be marked ERROR
    assert by_name["node_b"]["status"] == "ERROR"
    assert "Critical failure in node_b" in (by_name["node_b"]["status_message"] or "")

    assert by_name["FailingGraph"]["status"] == "ERROR"

    # Exception events must be stored in span_events
    events = conn.execute(
        """
        SELECT name, attributes_json FROM span_events
        WHERE span_id = ?
        """,
        (by_name["node_b"]["span_id"],),
    ).fetchall()
    conn.close()

    assert any(e["name"] == "exception" for e in events)
    exc_attrs = [json.loads(e["attributes_json"]) for e in events if e["name"] == "exception"][0]
    assert exc_attrs.get("exception.type") == "ValueError"
    assert "Critical failure in node_b" in exc_attrs.get("exception.message", "")


def test_streaming_execution_mode(tmp_path: Path) -> None:
    """Verify that graph.stream() functions without crashing and produces the expected spans."""
    db_path = tmp_path / "traces.db"
    provider, exporter = _build_test_tracer_provider(db_path)
    tracer = provider.get_tracer("agentloupe.langgraph.test")
    handler = AgentLoupeCallbackHandler(tracer=tracer)

    builder = StateGraph(PipelineState)
    builder.add_node("step_one", lambda s: {"text": s["text"] + " -> 1", "step_count": s["step_count"] + 1})
    builder.add_node("step_two", lambda s: {"text": s["text"] + " -> 2", "step_count": s["step_count"] + 1})
    builder.add_edge(START, "step_one")
    builder.add_edge("step_one", "step_two")
    builder.add_edge("step_two", END)

    graph = builder.compile(name="StreamingGraph")

    chunks: list[dict] = []
    for chunk in graph.stream({"text": "stream_init", "step_count": 0}, config={"callbacks": [handler]}):
        chunks.append(chunk)

    assert len(chunks) == 2
    assert "step_one" in chunks[0]
    assert "step_two" in chunks[1]

    exporter.shutdown()
    provider.shutdown()

    conn = get_connection(db_path)
    rows = conn.execute("SELECT name, status FROM spans").fetchall()
    conn.close()

    names = {r["name"] for r in rows}
    assert "StreamingGraph" in names
    assert "step_one" in names
    assert "step_two" in names
    assert all(r["status"] == "OK" for r in rows)


def test_instrument_helper_attaches_automatically(tmp_path: Path) -> None:
    """Verify instrument(graph) attaches handler so bare .invoke() traces automatically."""
    db_path = tmp_path / "traces.db"
    provider, exporter = _build_test_tracer_provider(db_path)
    tracer = provider.get_tracer("agentloupe.langgraph.test")

    builder = StateGraph(PipelineState)
    builder.add_node("simple_node", lambda s: {"text": "done", "step_count": 1})
    builder.add_edge(START, "simple_node")
    builder.add_edge("simple_node", END)

    graph = builder.compile(name="AutoInstrumentedGraph")

    # Instrument without manually passing callbacks in .invoke()
    instrument(graph, tracer=tracer)

    # Bare invoke without callbacks config
    res = graph.invoke({"text": "test", "step_count": 0})
    assert res["text"] == "done"

    exporter.shutdown()
    provider.shutdown()

    conn = get_connection(db_path)
    rows = conn.execute("SELECT name FROM spans").fetchall()
    conn.close()

    names = {r["name"] for r in rows}
    assert "AutoInstrumentedGraph" in names
    assert "simple_node" in names


def test_payload_capture_enabled_and_disabled(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify full payload capture by default and payload suppression when disabled."""
    db_path_enabled = tmp_path / "traces_enabled.db"
    prov_enabled, exp_enabled = _build_test_tracer_provider(db_path_enabled)
    handler_enabled = AgentLoupeCallbackHandler(
        tracer=prov_enabled.get_tracer("test"),
        capture_payloads=True,
    )

    builder = StateGraph(PipelineState)
    builder.add_node("payload_node", lambda s: {"text": "output_val", "step_count": s["step_count"] + 1})
    builder.add_edge(START, "payload_node")
    builder.add_edge("payload_node", END)
    graph = builder.compile(name="PayloadGraph")

    graph.invoke({"text": "secret_input", "step_count": 0}, config={"callbacks": [handler_enabled]})
    exp_enabled.shutdown()
    prov_enabled.shutdown()

    conn = get_connection(db_path_enabled)
    row_enabled = conn.execute("SELECT attributes_json FROM spans WHERE name = 'payload_node'").fetchone()
    conn.close()

    attrs_enabled = json.loads(row_enabled["attributes_json"])
    assert "agentloupe.input" in attrs_enabled
    assert "secret_input" in attrs_enabled["agentloupe.input"]
    assert "agentloupe.output" in attrs_enabled
    assert "output_val" in attrs_enabled["agentloupe.output"]

    # Now test with capture_payloads=False via environment variable
    monkeypatch.setenv("AGENTLOUPE_CAPTURE_PAYLOADS", "false")
    db_path_disabled = tmp_path / "traces_disabled.db"
    prov_disabled, exp_disabled = _build_test_tracer_provider(db_path_disabled)
    handler_disabled = AgentLoupeCallbackHandler(tracer=prov_disabled.get_tracer("test"))

    graph.invoke({"text": "secret_input", "step_count": 0}, config={"callbacks": [handler_disabled]})
    exp_disabled.shutdown()
    prov_disabled.shutdown()

    conn = get_connection(db_path_disabled)
    row_disabled = conn.execute("SELECT attributes_json FROM spans WHERE name = 'payload_node'").fetchone()
    conn.close()

    attrs_disabled = json.loads(row_disabled["attributes_json"])
    assert "agentloupe.input" not in attrs_disabled
    assert "agentloupe.output" not in attrs_disabled


def test_payload_truncation_guard_64kb(tmp_path: Path) -> None:
    """Verify that inputs/outputs larger than 64 KB are truncated with ... [TRUNCATED]."""
    db_path = tmp_path / "traces.db"
    provider, exporter = _build_test_tracer_provider(db_path)
    handler = AgentLoupeCallbackHandler(tracer=provider.get_tracer("test"))

    large_string = "X" * (MAX_PAYLOAD_SIZE + 5000)

    builder = StateGraph(dict)
    builder.add_node("huge_node", lambda s: {"large": s["large"] + " YYY"})
    builder.add_edge(START, "huge_node")
    builder.add_edge("huge_node", END)
    graph = builder.compile(name="HugePayloadGraph")

    graph.invoke({"large": large_string}, config={"callbacks": [handler]})

    exporter.shutdown()
    provider.shutdown()

    conn = get_connection(db_path)
    row = conn.execute("SELECT attributes_json FROM spans WHERE name = 'huge_node'").fetchone()
    conn.close()

    attrs = json.loads(row["attributes_json"])
    assert "agentloupe.input" in attrs
    input_str = attrs["agentloupe.input"]
    assert "[TRUNCATED]" in input_str
    # Length should be capped near 64 KB + marker length
    assert len(input_str) <= MAX_PAYLOAD_SIZE + 50


def test_tool_execution_nesting(tmp_path: Path) -> None:
    """Verify that tool invocations inside a node nest under that node's span."""
    db_path = tmp_path / "traces.db"
    provider, exporter = _build_test_tracer_provider(db_path)
    handler = AgentLoupeCallbackHandler(tracer=provider.get_tracer("test"))

    @tool
    def compute_length(val: str) -> int:
        """Compute string length."""
        return len(val)

    builder = StateGraph(PipelineState)

    def tool_caller_node(state: PipelineState) -> PipelineState:
        tool_res = compute_length.invoke({"val": state["text"]})
        return {"text": f"length={tool_res}", "step_count": state["step_count"] + 1}

    builder.add_node("caller_node", tool_caller_node)
    builder.add_edge(START, "caller_node")
    builder.add_edge("caller_node", END)
    graph = builder.compile(name="ToolGraph")

    res = graph.invoke({"text": "hello_agentloupe", "step_count": 0}, config={"callbacks": [handler]})
    assert res["text"] == "length=16"

    exporter.shutdown()
    provider.shutdown()

    conn = get_connection(db_path)
    spans = conn.execute("SELECT span_id, parent_span_id, name, gen_ai_operation_name FROM spans").fetchall()
    conn.close()

    by_name = {s["name"]: s for s in spans}
    assert "ToolGraph" in by_name
    assert "caller_node" in by_name
    assert "compute_length" in by_name

    caller_span = by_name["caller_node"]
    tool_span = by_name["compute_length"]

    assert caller_span["parent_span_id"] == by_name["ToolGraph"]["span_id"]
    assert tool_span["parent_span_id"] == caller_span["span_id"]
    assert tool_span["gen_ai_operation_name"] == "execute_tool"
