"""Tests for AgentLoupe Decision Rationale Capture & Storage (Phase v0.4.1).

Verifies:
1. Extraction of reasoning, rationale, thought, explanation, selected_edge, confidence
   from dicts and Pydantic models.
2. LangGraph pipeline with router node returning structured rationale persisted in
   `decision_rationale` table.
3. PydanticAI agent outputting structured model with reasoning persisted and queryable
   by span_id.
4. Non-decision spans (or runs with no reason) ingest cleanly with NULL/no rationale row
   (backward compatibility).
5. SQLite storage functions and queries (insert_decision_rationale, get_decision_rationale,
   get_decision_rationales_for_run).
6. Export and import roundtrip preserves rationales in RunBundle (.loupe.json).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, TypedDict

import pytest
from langgraph.graph import END, START, StateGraph
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from pydantic import BaseModel
from pydantic_ai import Agent
from pydantic_ai.models.test import TestModel

from agentloupe.capture.rationale import (
    DecisionRationale,
    extract_decision_rationale,
)
from agentloupe.integrations.langgraph import AgentLoupeCallbackHandler
from agentloupe.integrations.pydantic_ai import _reset_instrumentation, instrument
from agentloupe.otel.provider import build_resource
from agentloupe.otel.semconv import (
    AGENTLOUPE_DECISION_CONFIDENCE,
    AGENTLOUPE_DECISION_REASON,
    AGENTLOUPE_DECISION_SELECTED_EDGE,
)
from agentloupe.otel.sqlite_exporter import SQLiteSpanExporter
from agentloupe.replay.export import build_run_bundle, export_run, load_run_bundle
from agentloupe.replay.loader import import_run_bundle
from agentloupe.storage.db import (
    DecisionRationaleRecord,
    get_connection,
    get_decision_rationale,
    get_decision_rationales_for_run,
    init_db,
    insert_decision_rationale,
)


@pytest.fixture(autouse=True)
def cleanup_pydantic_ai_instrumentation():
    """Ensure PydanticAI instrumentation is cleanly reset before and after each test."""
    _reset_instrumentation()
    yield
    _reset_instrumentation()


def _build_test_provider(db_path: Path, service_name: str = "test-rationale") -> tuple[TracerProvider, SQLiteSpanExporter]:
    """Helper to create an isolated TracerProvider writing to SQLite."""
    exporter = SQLiteSpanExporter(db_path=db_path)
    provider = TracerProvider(resource=build_resource(service_name))
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    return provider, exporter


# ---------------------------------------------------------------------------
# 1. Unit Tests: Extraction from Dicts and Pydantic Models
# ---------------------------------------------------------------------------


class RouterDecision(BaseModel):
    next_node: str
    reasoning: str
    confidence: float


class ThoughtDecision(BaseModel):
    selected_edge: str
    thought: str
    score: float


class ExplanationOnly(BaseModel):
    explanation: str


def test_extraction_from_dicts():
    """Verify extraction across various dictionary shapes and synonym keys."""
    # reasoning + next_node + confidence
    d1 = {"reasoning": "Needs deep research", "next_node": "researcher", "confidence": 0.95}
    r1 = extract_decision_rationale(d1)
    assert r1.reason == "Needs deep research"
    assert r1.selected_edge == "researcher"
    assert r1.confidence == 0.95
    assert r1.has_rationale is True

    # rationale + edge
    d2 = {"rationale": "Simple greeting", "edge": "chat"}
    r2 = extract_decision_rationale(d2)
    assert r2.reason == "Simple greeting"
    assert r2.selected_edge == "chat"
    assert r2.confidence is None

    # thought + selected_edge + score
    d3 = {"thought": "Calculating tax", "selected_edge": "calculator", "score": 0.88}
    r3 = extract_decision_rationale(d3)
    assert r3.reason == "Calculating tax"
    assert r3.selected_edge == "calculator"
    assert r3.confidence == 0.88

    # explanation + route
    d4 = {"explanation": "Invalid input", "route": "error_handler"}
    r4 = extract_decision_rationale(d4)
    assert r4.reason == "Invalid input"
    assert r4.selected_edge == "error_handler"

    # Nested dictionary
    d5 = {"status": "ok", "decision": {"reason": "User is VIP", "destination": "vip_queue"}}
    r5 = extract_decision_rationale(d5)
    assert r5.reason == "User is VIP"
    assert r5.selected_edge == "vip_queue"

    # Tuple unpacking test
    reason, edge, conf = extract_decision_rationale(d1)
    assert reason == "Needs deep research"
    assert edge == "researcher"
    assert conf == 0.95


def test_extraction_from_pydantic_models():
    """Verify extraction from Pydantic V2 BaseModel instances."""
    m1 = RouterDecision(next_node="rag", reasoning="Knowledge base lookup", confidence=0.92)
    r1 = extract_decision_rationale(m1)
    assert r1.reason == "Knowledge base lookup"
    assert r1.selected_edge == "rag"
    assert r1.confidence == 0.92

    m2 = ThoughtDecision(selected_edge="code_exec", thought="Python syntax detected", score=0.81)
    r2 = extract_decision_rationale(m2)
    assert r2.reason == "Python syntax detected"
    assert r2.selected_edge == "code_exec"
    assert r2.confidence == 0.81

    m3 = ExplanationOnly(explanation="Standard FAQ response")
    r3 = extract_decision_rationale(m3)
    assert r3.reason == "Standard FAQ response"
    assert r3.selected_edge is None
    assert r3.confidence is None


def test_extraction_negative_and_edge_cases():
    """Verify non-decision outputs, strings, None, and empty dicts return empty rationale."""
    assert extract_decision_rationale(None) == DecisionRationale(None, None, None)
    assert extract_decision_rationale({}) == DecisionRationale(None, None, None)
    assert extract_decision_rationale("plain text") == DecisionRationale(None, None, None)
    assert extract_decision_rationale({"output": "hello world", "step": 1}) == DecisionRationale(None, None, None)

    # JSON string containing decision
    json_str = json.dumps({"reasoning": "Parsed from JSON string", "next_node": "finish"})
    r_json = extract_decision_rationale(json_str)
    assert r_json.reason == "Parsed from JSON string"
    assert r_json.selected_edge == "finish"


# ---------------------------------------------------------------------------
# 2. SQLite Storage Functions and Queries
# ---------------------------------------------------------------------------


def test_sqlite_storage_functions(tmp_path: Path):
    """Verify insert_decision_rationale, get_decision_rationale, and get_decision_rationales_for_run."""
    db_path = tmp_path / "traces.db"
    init_db(db_path)

    rec1 = DecisionRationaleRecord(
        span_id="span-100",
        run_id="run-1",
        node_name="router",
        selected_edge="billing",
        reason="Invoice payment request",
        confidence=0.97,
        created_at=1000,
    )
    insert_decision_rationale(rec1, db_path=db_path)

    rec2 = DecisionRationaleRecord(
        span_id="span-200",
        run_id="run-1",
        node_name="validator",
        selected_edge="approved",
        reason="Balance sufficient",
        confidence=0.99,
        created_at=2000,
    )
    insert_decision_rationale(rec2, db_path=db_path)

    # Query single rationale by span_id
    queried1 = get_decision_rationale("span-100", db_path=db_path)
    assert queried1 is not None
    assert queried1.span_id == "span-100"
    assert queried1.run_id == "run-1"
    assert queried1.node_name == "router"
    assert queried1.selected_edge == "billing"
    assert queried1.reason == "Invoice payment request"
    assert queried1.confidence == 0.97
    assert queried1.created_at == 1000

    # Query missing span_id returns None
    assert get_decision_rationale("non-existent-span", db_path=db_path) is None

    # Query all rationales for run_id
    run_rationales = get_decision_rationales_for_run("run-1", db_path=db_path)
    assert len(run_rationales) == 2
    assert run_rationales[0].span_id == "span-100"
    assert run_rationales[1].span_id == "span-200"

    # Query missing run returns empty list
    assert get_decision_rationales_for_run("unknown-run", db_path=db_path) == []


# ---------------------------------------------------------------------------
# 3. LangGraph Pipeline with Structured Decision Rationale
# ---------------------------------------------------------------------------


class RouterState(TypedDict):
    input_text: str
    route: str
    reason: str
    confidence: float
    output: str


def test_langgraph_pipeline_with_router_rationale(tmp_path: Path):
    """Verify a LangGraph pipeline with a router node returning structured rationale persists to SQLite."""
    db_path = tmp_path / "traces.db"
    provider, exporter = _build_test_provider(db_path, "test-langgraph-rationale")
    tracer = provider.get_tracer("agentloupe.langgraph.test")
    handler = AgentLoupeCallbackHandler(tracer=tracer)

    builder = StateGraph(RouterState)

    def router_node(state: RouterState) -> dict[str, Any]:
        text = state["input_text"]
        if "pay" in text.lower():
            return {
                "route": "billing",
                "reasoning": "Detected payment intent in user query",
                "confidence": 0.96,
                "output": "Routed to billing",
            }
        return {
            "route": "support",
            "reasoning": "General query routing to support",
            "confidence": 0.85,
            "output": "Routed to support",
        }

    def billing_node(state: RouterState) -> dict[str, Any]:
        return {"output": "Billing handled"}

    def support_node(state: RouterState) -> dict[str, Any]:
        return {"output": "Support handled"}

    builder.add_node("router", router_node)
    builder.add_node("billing", billing_node)
    builder.add_node("support", support_node)

    builder.add_edge(START, "router")
    builder.add_conditional_edges("router", lambda s: s.get("route", "support"), ["billing", "support"])
    builder.add_edge("billing", END)
    builder.add_edge("support", END)

    graph = builder.compile()

    # Invoke pipeline with payment request
    res = graph.invoke(
        {"input_text": "I want to pay my invoice", "route": "", "reason": "", "confidence": 0.0, "output": ""},
        config={"callbacks": [handler], "configurable": {"thread_id": "thread-123"}},
    )
    assert res["output"] == "Billing handled"

    exporter.shutdown()
    provider.shutdown()

    conn = get_connection(db_path)
    # Check that spans were stored
    spans = conn.execute("SELECT span_id, name, attributes_json, run_id FROM spans").fetchall()
    assert len(spans) > 0

    # Locate the router node span that captured rationale
    router_span = next(
        s for s in spans
        if "router" in s["name"].lower() and AGENTLOUPE_DECISION_REASON in json.loads(s["attributes_json"])
    )
    attrs = json.loads(router_span["attributes_json"])

    # Span attributes should have decision rationale
    assert attrs.get(AGENTLOUPE_DECISION_REASON) == "Detected payment intent in user query"
    assert attrs.get(AGENTLOUPE_DECISION_SELECTED_EDGE) == "billing"
    assert attrs.get(AGENTLOUPE_DECISION_CONFIDENCE) == 0.96

    # Verify dedicated decision_rationale table row
    rationale_row = get_decision_rationale(router_span["span_id"], db_path=db_path)
    assert rationale_row is not None
    assert rationale_row.span_id == router_span["span_id"]
    assert rationale_row.reason == "Detected payment intent in user query"
    assert rationale_row.selected_edge == "billing"
    assert rationale_row.confidence == 0.96
    assert rationale_row.node_name == "router"

    # Query by run_id
    run_rationales = get_decision_rationales_for_run(router_span["run_id"], db_path=db_path)
    assert len(run_rationales) >= 1
    assert any(r.span_id == router_span["span_id"] for r in run_rationales)
    conn.close()


# ---------------------------------------------------------------------------
# 4. PydanticAI Agent with Structured Reasoning Model
# ---------------------------------------------------------------------------


class ClassificationDecision(BaseModel):
    category: str
    reasoning: str
    confidence: float


def test_pydantic_ai_agent_with_structured_reasoning(tmp_path: Path):
    """Verify a PydanticAI agent returning structured reasoning model lands in SQLite and decision_rationale."""
    db_path = tmp_path / "traces.db"
    provider, exporter = _build_test_provider(db_path, "test-pydantic-ai-rationale")

    # Instrument PydanticAI globally with our test provider
    instrument(tracer_provider=provider)

    test_model = TestModel(
        custom_output_args={
            "category": "technical_support",
            "reasoning": "User is experiencing connection timeout errors",
            "confidence": 0.94,
        }
    )

    agent = Agent(test_model, output_type=ClassificationDecision)
    result = agent.run_sync("My connection timed out when calling the API")
    assert result.output.category == "technical_support"
    assert result.output.reasoning == "User is experiencing connection timeout errors"

    exporter.shutdown()
    provider.shutdown()

    conn = get_connection(db_path)
    spans = conn.execute("SELECT span_id, name, gen_ai_operation_name, attributes_json, run_id FROM spans").fetchall()
    conn.close()

    root_span = next(s for s in spans if s["gen_ai_operation_name"] == "invoke_agent")
    attrs = json.loads(root_span["attributes_json"])

    # Root span attributes must have decision rationale
    assert attrs.get(AGENTLOUPE_DECISION_REASON) == "User is experiencing connection timeout errors"
    assert attrs.get(AGENTLOUPE_DECISION_SELECTED_EDGE) == "technical_support"
    assert attrs.get(AGENTLOUPE_DECISION_CONFIDENCE) == 0.94

    # Query decision_rationale table by span_id
    rationale = get_decision_rationale(root_span["span_id"], db_path=db_path)
    assert rationale is not None
    assert rationale.span_id == root_span["span_id"]
    assert rationale.reason == "User is experiencing connection timeout errors"
    assert rationale.selected_edge == "technical_support"
    assert rationale.confidence == 0.94


# ---------------------------------------------------------------------------
# 5. Backward Compatibility: Non-Decision Spans Ingest Cleanly
# ---------------------------------------------------------------------------


def test_non_decision_spans_backward_compatibility(tmp_path: Path):
    """Verify pipeline runs with no structured reasoning ingest cleanly with NULL rationale."""
    db_path = tmp_path / "traces.db"
    provider, exporter = _build_test_provider(db_path, "test-compat")
    tracer = provider.get_tracer("agentloupe.compat.test")
    handler = AgentLoupeCallbackHandler(tracer=tracer)

    class SimpleState(TypedDict):
        count: int

    builder = StateGraph(SimpleState)

    def step_node(state: SimpleState) -> dict[str, Any]:
        return {"count": state["count"] + 1}

    builder.add_node("step", step_node)
    builder.add_edge(START, "step")
    builder.add_edge("step", END)

    graph = builder.compile()
    res = graph.invoke({"count": 0}, config={"callbacks": [handler]})
    assert res["count"] == 1

    exporter.shutdown()
    provider.shutdown()

    conn = get_connection(db_path)
    spans = conn.execute("SELECT span_id, name, attributes_json FROM spans").fetchall()
    assert len(spans) >= 2  # Root + node span

    for s in spans:
        attrs = json.loads(s["attributes_json"])
        # No decision attributes should be attached
        assert AGENTLOUPE_DECISION_REASON not in attrs
        assert AGENTLOUPE_DECISION_SELECTED_EDGE not in attrs
        assert AGENTLOUPE_DECISION_CONFIDENCE not in attrs

        # Querying decision_rationale returns None (NULL)
        rationale = get_decision_rationale(s["span_id"], db_path=db_path)
        assert rationale is None

    # Total rows in decision_rationale must be 0
    total_rationales = conn.execute("SELECT COUNT(*) as c FROM decision_rationale").fetchone()["c"]
    assert total_rationales == 0
    conn.close()


# ---------------------------------------------------------------------------
# 6. Run Bundle Export & Import Roundtrip with Decision Rationales
# ---------------------------------------------------------------------------


def test_run_bundle_export_import_with_rationales(tmp_path: Path):
    """Verify RunBundle serializes decision rationales and imports them back idempotently."""
    db_path = tmp_path / "traces.db"
    init_db(db_path)

    # Insert test span
    conn = get_connection(db_path)
    conn.execute(
        """
        INSERT INTO spans (trace_id, span_id, name, kind, start_time, end_time, status, resource_json, attributes_json)
        VALUES ('t1', 's1', 'router_step', 'INTERNAL', 1000000, 2000000, 'OK', '{}', '{"agentloupe.run_id": "run-bundle-test"}')
        """
    )
    conn.commit()
    conn.close()

    # Insert test rationale
    rec = DecisionRationaleRecord(
        span_id="s1",
        run_id="run-bundle-test",
        node_name="router_step",
        selected_edge="route_a",
        reason="Route A chosen because priority",
        confidence=0.91,
        created_at=1000,
    )
    insert_decision_rationale(rec, db_path=db_path)

    # Build bundle
    bundle = build_run_bundle("run-bundle-test", db_path=db_path)
    assert len(bundle.rationales) == 1
    assert bundle.rationales[0].span_id == "s1"
    assert bundle.rationales[0].reason == "Route A chosen because priority"
    assert bundle.rationales[0].selected_edge == "route_a"
    assert bundle.rationales[0].confidence == 0.91
    assert bundle.run_metadata.total_rationales == 1

    # Export to .loupe.json
    export_path = tmp_path / "run_bundle_test.loupe.json"
    export_run("run-bundle-test", export_path, db_path=db_path)
    assert export_path.exists()

    # Import into a fresh clean database
    fresh_db_path = tmp_path / "fresh_traces.db"
    init_db(fresh_db_path)

    imported_spans, imported_cps = import_run_bundle(export_path, db_path=fresh_db_path)
    assert imported_spans == 1

    # Verify decision_rationale row in fresh DB
    imported_rationale = get_decision_rationale("s1", db_path=fresh_db_path)
    assert imported_rationale is not None
    assert imported_rationale.span_id == "s1"
    assert imported_rationale.run_id == "run-bundle-test"
    assert imported_rationale.selected_edge == "route_a"
    assert imported_rationale.reason == "Route A chosen because priority"
    assert imported_rationale.confidence == 0.91
