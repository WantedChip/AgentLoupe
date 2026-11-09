"""Comprehensive tests for AgentLoupe CI baseline capture and storage (v0.7.1).

Verifies:
1. Extraction from stored runs:
   - with vs without decision rationale.
   - with vs without full tool arguments.
2. Byte-identical deterministic serialization across multiple extractions on the same data.
3. Save and load round-trip equality (BaselineDoc == loaded BaselineDoc).
4. Unsupported schema version rejection (raises UnsupportedSchemaVersionError).
5. Volatility protection: differing whitespace or key order in tool args yields the exact same args_hash.
6. Default baseline storage path resolution (tests/baselines/agentloupe/<name>.baseline.json).
7. End-to-end extraction from a live LangGraph pipeline with router node, rationales, and tools.
8. Error handling for non-existent runs, missing files, and corrupt JSON.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, TypedDict

from langchain_core.language_models.fake import FakeListLLM
from langchain_core.tools import tool
from langgraph.graph import END, START, StateGraph
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
import pytest

from agentloupe.ci import (
    BASELINE_SCHEMA_VERSION,
    DEFAULT_BASELINE_DIR,
    BaselineDoc,
    EdgeTraversal,
    NodeVisit,
    ToolCallSummary,
    UnsupportedSchemaVersionError,
    canonicalize_args,
    compute_args_hash,
    extract_baseline,
    get_default_baseline_path,
    load_baseline,
    save_baseline,
)
from agentloupe.integrations.langgraph import AgentLoupeCallbackHandler
from agentloupe.otel.provider import build_resource
from agentloupe.otel.sqlite_exporter import SQLiteSpanExporter
from agentloupe.storage.db import (
    DecisionRationaleRecord,
    get_connection,
    init_db,
    insert_decision_rationale,
)


def _build_test_provider(db_path: Path, service_name: str = "test-ci-baseline") -> tuple[TracerProvider, SQLiteSpanExporter]:
    """Helper to create an isolated TracerProvider writing to SQLite."""
    exporter = SQLiteSpanExporter(db_path=db_path)
    provider = TracerProvider(resource=build_resource(service_name))
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    return provider, exporter


def _insert_test_spans(db_path: Path, spans: list[dict[str, Any]]) -> None:
    """Helper to insert test spans directly into SQLite."""
    conn = get_connection(db_path)
    for s in spans:
        conn.execute(
            """
            INSERT INTO spans (trace_id, span_id, parent_span_id, name, kind,
                               start_time, end_time, status, status_message, attributes_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                s["trace_id"],
                s["span_id"],
                s.get("parent_span_id"),
                s["name"],
                s.get("kind", "INTERNAL"),
                s["start_time"],
                s.get("end_time"),
                s.get("status", "OK"),
                s.get("status_message"),
                json.dumps(s.get("attributes", {})),
            ),
        )
    conn.commit()
    conn.close()


# ---------------------------------------------------------------------------
# 1. Volatility Protection: Argument Canonicalization & Hashing
# ---------------------------------------------------------------------------


def test_canonicalize_and_hash_args_consistency():
    """Verify argument canonicalization eliminates flakiness from whitespace and key ordering."""
    args_dict_1 = {"city": "Paris", "count": 10, "units": "metric"}
    args_dict_2 = {"units": "metric", "city": "Paris", "count": 10}
    args_json_str = '{"count":  10,   "units": "metric", "city": "Paris"}'

    hash_1 = compute_args_hash(args_dict_1)
    hash_2 = compute_args_hash(args_dict_2)
    hash_3 = compute_args_hash(args_json_str)

    assert hash_1 == hash_2, "Dictionary key ordering should not affect args_hash"
    assert hash_1 == hash_3, "JSON string formatting and spacing should not affect args_hash"

    # None vs empty dict produce identical hashes
    assert compute_args_hash(None) == compute_args_hash({})


def test_tool_call_summary_model():
    """Verify ToolCallSummary model initialization and optional arguments."""
    ts1 = ToolCallSummary(name="weather", args_hash="abc123hash", args=None)
    assert ts1.name == "weather"
    assert ts1.args_hash == "abc123hash"
    assert ts1.args is None
    d1 = ts1.to_dict()
    assert "args" not in d1

    ts2 = ToolCallSummary(name="search", args={"query": "agentloupe"})
    assert ts2.name == "search"
    assert ts2.args == {"query": "agentloupe"}
    assert ts2.args_hash == compute_args_hash({"query": "agentloupe"})
    d2 = ts2.to_dict()
    assert d2["args"] == {"query": "agentloupe"}


# ---------------------------------------------------------------------------
# 2. Path Resolution & Storage Location Convention
# ---------------------------------------------------------------------------


def test_default_baseline_path():
    """Verify default baseline path adheres to tests/baselines/agentloupe/<name>.baseline.json."""
    resolved = get_default_baseline_path("my_agent", root_dir="/repo")
    expected = Path("/repo") / DEFAULT_BASELINE_DIR / "my_agent.baseline.json"
    assert resolved == expected

    # When already containing .baseline.json extension
    resolved_ext = get_default_baseline_path("my_agent.baseline.json", root_dir="/repo")
    assert resolved_ext == expected


# ---------------------------------------------------------------------------
# 3. Model Construction & Unsupported Schema Version Rejection
# ---------------------------------------------------------------------------


def test_baseline_doc_schema_version_validation():
    """Verify valid schema version succeeds and unknown schema version is rejected."""
    # Valid
    doc = BaselineDoc(
        schema_version="1.0",
        framework="langgraph",
        nodes=[NodeVisit(name="start_node"), NodeVisit(name="end_node")],
        edges=[EdgeTraversal(source="start_node", target="end_node")],
    )
    assert doc.schema_version == "1.0"
    assert len(doc.nodes) == 2
    assert len(doc.edges) == 1

    # Unsupported version raises UnsupportedSchemaVersionError
    with pytest.raises(UnsupportedSchemaVersionError, match="Unsupported baseline schema version '2.0'"):
        BaselineDoc.from_dict({
            "schema_version": "2.0",
            "framework": "langgraph",
            "nodes": [],
            "edges": [],
            "tool_calls": [],
        })

    with pytest.raises(UnsupportedSchemaVersionError, match="Expected '1.0'"):
        BaselineDoc.from_json('{"schema_version": "99.0", "framework": "langgraph"}')


# ---------------------------------------------------------------------------
# 4. Save and Load Round-Trip
# ---------------------------------------------------------------------------


def test_save_and_load_baseline_roundtrip(tmp_path: Path):
    """Verify saving a BaselineDoc to disk and loading it back yields an equal object."""
    doc = BaselineDoc(
        schema_version=BASELINE_SCHEMA_VERSION,
        framework="langgraph",
        nodes=[
            NodeVisit(name="classifier"),
            NodeVisit(name="billing_agent"),
            NodeVisit(name="summary"),
        ],
        edges=[
            EdgeTraversal(source="classifier", target="billing_agent", rationale="Invoice question"),
            EdgeTraversal(source="billing_agent", target="summary", rationale=None),
        ],
        tool_calls=[
            ToolCallSummary(
                name="lookup_invoice",
                args_hash=compute_args_hash({"id": 1042}),
                args={"id": 1042},
            )
        ],
        created_at="2026-11-09T12:00:00Z",
        metadata={"priority": "high", "team": "core"},
    )

    baseline_file = tmp_path / "test.baseline.json"
    saved_path = save_baseline(doc, baseline_file)
    assert saved_path == baseline_file
    assert baseline_file.exists()

    loaded_doc = load_baseline(baseline_file)
    assert loaded_doc == doc
    assert loaded_doc.schema_version == "1.0"
    assert loaded_doc.framework == "langgraph"
    assert len(loaded_doc.nodes) == 3
    assert len(loaded_doc.edges) == 2
    assert loaded_doc.edges[0].rationale == "Invoice question"
    assert loaded_doc.edges[1].rationale is None
    assert len(loaded_doc.tool_calls) == 1
    assert loaded_doc.tool_calls[0].args == {"id": 1042}
    assert loaded_doc.metadata == {"priority": "high", "team": "core"}


def test_load_baseline_error_handling(tmp_path: Path):
    """Verify file not found and corrupt JSON raise appropriate typed exceptions."""
    missing_file = tmp_path / "non_existent.baseline.json"
    with pytest.raises(FileNotFoundError, match="Baseline file not found"):
        load_baseline(missing_file)

    corrupt_file = tmp_path / "corrupt.baseline.json"
    corrupt_file.write_text("{ corrupt json data ...", encoding="utf-8")
    with pytest.raises(ValueError, match="Corrupt or invalid JSON"):
        load_baseline(corrupt_file)

    non_object_file = tmp_path / "array.baseline.json"
    non_object_file.write_text("[1, 2, 3]", encoding="utf-8")
    with pytest.raises(ValueError, match="expected JSON object"):
        load_baseline(non_object_file)


# ---------------------------------------------------------------------------
# 5. Extraction from Stored Runs: Synthetic Telemetry
# ---------------------------------------------------------------------------


def test_extract_baseline_with_and_without_rationale_and_tool_args(tmp_path: Path):
    """Verify extract_baseline with toggle options for rationale and tool arguments."""
    db_path = tmp_path / "traces.db"
    init_db(db_path)
    run_id = "test-run-synthetic-001"

    base_time_ns = 1_700_000_000_000_000_000

    # Insert 3 node spans and 1 tool span
    span_rows = [
        {
            "trace_id": "trace-001",
            "span_id": "span-root",
            "parent_span_id": None,
            "name": "SyntheticGraph",
            "kind": "INTERNAL",
            "start_time": base_time_ns,
            "end_time": base_time_ns + 500_000_000,
            "status": "OK",
            "attributes": {
                "agentloupe.run_id": run_id,
                "gen_ai.system": "langgraph",
                "gen_ai.operation.name": "invoke",
            },
        },
        {
            "trace_id": "trace-001",
            "span_id": "span-node-1",
            "parent_span_id": "span-root",
            "name": "router",
            "kind": "INTERNAL",
            "start_time": base_time_ns + 10_000_000,
            "end_time": base_time_ns + 50_000_000,
            "status": "OK",
            "attributes": {
                "agentloupe.run_id": run_id,
                "agentloupe.node.name": "router",
                "gen_ai.operation.name": "node",
                "agentloupe.decision.reason": "Routed to code execution engine",
                "agentloupe.decision.selected_edge": "executor",
            },
        },
        {
            "trace_id": "trace-001",
            "span_id": "span-node-2",
            "parent_span_id": "span-root",
            "name": "executor",
            "kind": "INTERNAL",
            "start_time": base_time_ns + 60_000_000,
            "end_time": base_time_ns + 200_000_000,
            "status": "OK",
            "attributes": {
                "agentloupe.run_id": run_id,
                "agentloupe.node.name": "executor",
                "gen_ai.operation.name": "node",
            },
        },
        {
            "trace_id": "trace-001",
            "span_id": "span-tool-1",
            "parent_span_id": "span-node-2",
            "name": "python_interpreter",
            "kind": "INTERNAL",
            "start_time": base_time_ns + 80_000_000,
            "end_time": base_time_ns + 150_000_000,
            "status": "OK",
            "attributes": {
                "agentloupe.run_id": run_id,
                "gen_ai.operation.name": "execute_tool",
                "gen_ai.tool.name": "python_interpreter",
                "gen_ai.tool.call.arguments": json.dumps({"code": "print('hello')", "timeout": 5}),
            },
        },
        {
            "trace_id": "trace-001",
            "span_id": "span-node-3",
            "parent_span_id": "span-root",
            "name": "formatter",
            "kind": "INTERNAL",
            "start_time": base_time_ns + 210_000_000,
            "end_time": base_time_ns + 300_000_000,
            "status": "OK",
            "attributes": {
                "agentloupe.run_id": run_id,
                "agentloupe.node.name": "formatter",
                "gen_ai.operation.name": "node",
            },
        },
    ]
    _insert_test_spans(db_path, span_rows)

    # Insert decision rationale in decision_rationale table
    insert_decision_rationale(
        DecisionRationaleRecord(
            span_id="span-node-1",
            run_id=run_id,
            node_name="router",
            selected_edge="executor",
            reason="Routed to code execution engine",
            confidence=0.98,
            created_at=base_time_ns + 10_000_000,
        ),
        db_path=db_path,
    )

    # 1. Extraction: default (include_rationale=True, include_tool_args=False)
    doc_default = extract_baseline(run_id, db_path=db_path, include_rationale=True, include_tool_args=False)
    assert doc_default.schema_version == "1.0"
    assert doc_default.framework == "langgraph"
    assert [n.name for n in doc_default.nodes] == ["router", "executor", "formatter"]
    assert len(doc_default.edges) == 2
    assert doc_default.edges[0].source == "router"
    assert doc_default.edges[0].target == "executor"
    assert doc_default.edges[0].rationale == "Routed to code execution engine"
    assert doc_default.edges[1].source == "executor"
    assert doc_default.edges[1].target == "formatter"
    assert doc_default.edges[1].rationale is None

    assert len(doc_default.tool_calls) == 1
    assert doc_default.tool_calls[0].name == "python_interpreter"
    expected_hash = compute_args_hash({"code": "print('hello')", "timeout": 5})
    assert doc_default.tool_calls[0].args_hash == expected_hash
    assert doc_default.tool_calls[0].args is None  # Omitted by default

    # 2. Extraction: include_rationale=False
    doc_no_rationale = extract_baseline(run_id, db_path=db_path, include_rationale=False, include_tool_args=False)
    assert doc_no_rationale.edges[0].rationale is None
    assert doc_no_rationale.edges[1].rationale is None

    # 3. Extraction: include_tool_args=True
    doc_with_tool_args = extract_baseline(run_id, db_path=db_path, include_rationale=True, include_tool_args=True)
    assert doc_with_tool_args.tool_calls[0].args == {"code": "print('hello')", "timeout": 5}
    assert doc_with_tool_args.tool_calls[0].args_hash == expected_hash


def test_extract_baseline_deterministic_byte_identical(tmp_path: Path):
    """Verify running extract_baseline twice on the same stored run yields byte-identical JSON."""
    db_path = tmp_path / "traces.db"
    init_db(db_path)
    run_id = "test-run-determinism-002"

    base_time_ns = 1_700_000_000_000_000_000

    span_rows = [
        {
            "trace_id": "trace-det",
            "span_id": "s-root",
            "parent_span_id": None,
            "name": "DeterministicGraph",
            "kind": "INTERNAL",
            "start_time": base_time_ns,
            "end_time": base_time_ns + 100_000_000,
            "status": "OK",
            "attributes": {"agentloupe.run_id": run_id, "gen_ai.system": "langgraph", "gen_ai.operation.name": "invoke"},
        },
        {
            "trace_id": "trace-det",
            "span_id": "s-node-1",
            "parent_span_id": "s-root",
            "name": "step_one",
            "kind": "INTERNAL",
            "start_time": base_time_ns + 10_000_000,
            "end_time": base_time_ns + 30_000_000,
            "status": "OK",
            "attributes": {"agentloupe.run_id": run_id, "agentloupe.node.name": "step_one", "gen_ai.operation.name": "node"},
        },
        {
            "trace_id": "trace-det",
            "span_id": "s-node-2",
            "parent_span_id": "s-root",
            "name": "step_two",
            "kind": "INTERNAL",
            "start_time": base_time_ns + 40_000_000,
            "end_time": base_time_ns + 80_000_000,
            "status": "OK",
            "attributes": {"agentloupe.run_id": run_id, "agentloupe.node.name": "step_two", "gen_ai.operation.name": "node"},
        },
    ]
    _insert_test_spans(db_path, span_rows)

    doc_a = extract_baseline(run_id, db_path=db_path)
    doc_b = extract_baseline(run_id, db_path=db_path)

    json_a = doc_a.to_json()
    json_b = doc_b.to_json()

    assert json_a == json_b, "Multiple extractions on the same stored run must be byte-identical"
    assert json_a.endswith("\n"), "Serialized JSON must end with trailing newline"


def test_extract_baseline_nonexistent_run(tmp_path: Path):
    """Verify attempting to extract a baseline from a non-existent run raises ValueError."""
    db_path = tmp_path / "traces.db"
    init_db(db_path)

    with pytest.raises(ValueError, match="Run 'nonexistent-run' not found"):
        extract_baseline("nonexistent-run", db_path=db_path)


# ---------------------------------------------------------------------------
# 6. End-to-End Integration: Real LangGraph Pipeline Execution
# ---------------------------------------------------------------------------


class AgentState(TypedDict):
    input_text: str
    category: str
    processed: bool
    output_text: str


def test_e2e_langgraph_pipeline_baseline_extraction(tmp_path: Path):
    """Verify baseline extraction from a live LangGraph pipeline with router node, rationales, and tools."""
    db_path = tmp_path / "traces.db"
    provider, exporter = _build_test_provider(db_path)
    tracer = provider.get_tracer("agentloupe.test")
    handler = AgentLoupeCallbackHandler(tracer=tracer)

    @tool
    def search_knowledge_base(topic: str) -> str:
        """Search internal documentation."""
        return f"Results for: {topic}"

    builder = StateGraph(AgentState)

    def router_node(state: AgentState) -> dict[str, Any]:
        return {
            "category": "technical",
            "selected_edge": "tech_handler",
            "reasoning": "Detected code debugging request",
            "confidence": 0.95,
        }

    def tech_handler(state: AgentState) -> dict[str, Any]:
        res = search_knowledge_base.invoke({"topic": state["input_text"]})
        return {"processed": True, "output_text": f"Solved via {res}"}

    def fallback_handler(state: AgentState) -> dict[str, Any]:
        return {"processed": False, "output_text": "Standard response"}

    builder.add_node("router", router_node)
    builder.add_node("tech_handler", tech_handler)
    builder.add_node("fallback_handler", fallback_handler)

    builder.add_edge(START, "router")
    builder.add_conditional_edges(
        "router",
        lambda state: state["category"] == "technical",
        {True: "tech_handler", False: "fallback_handler"},
    )
    builder.add_edge("tech_handler", END)
    builder.add_edge("fallback_handler", END)

    graph = builder.compile(name="E2EPipeline")

    graph.invoke(
        {"input_text": "TypeError in line 42", "category": "", "processed": False, "output_text": ""},
        config={"callbacks": [handler]},
    )

    exporter.shutdown()
    provider.shutdown()

    conn = get_connection(db_path)
    run_row = conn.execute("SELECT run_id FROM spans WHERE name = 'E2EPipeline' LIMIT 1").fetchone()
    assert run_row is not None
    run_id = run_row["run_id"]
    conn.close()

    # Extract baseline
    baseline = extract_baseline(run_id, db_path=db_path, include_rationale=True, include_tool_args=False)

    assert baseline.schema_version == "1.0"
    assert baseline.framework == "langgraph"

    # Verify node visits
    node_names = [n.name for n in baseline.nodes]
    assert node_names == ["router", "tech_handler"]

    # Verify edge traversals
    assert len(baseline.edges) >= 1
    edge_0 = baseline.edges[0]
    assert edge_0.source == "router"
    assert edge_0.target == "tech_handler"
    assert edge_0.rationale == "Detected code debugging request"

    # Verify tool calls
    assert len(baseline.tool_calls) == 1
    tool_call = baseline.tool_calls[0]
    assert tool_call.name == "search_knowledge_base"
    expected_hash = compute_args_hash({"topic": "TypeError in line 42"})
    assert tool_call.args_hash == expected_hash

    # Verify saving to standard baseline path
    baseline_path = get_default_baseline_path("e2e_pipeline", root_dir=tmp_path)
    save_baseline(baseline, baseline_path)
    assert baseline_path.exists()

    # Verify reloading
    loaded = load_baseline(baseline_path)
    assert loaded == baseline


# ---------------------------------------------------------------------------
# 7. MCP Tool Call Extraction and Cooperating Server Nesting
# ---------------------------------------------------------------------------


def test_mcp_tool_call_extraction_and_deduplication(tmp_path: Path):
    """Verify MCP client tool calls and cooperating server executions are extracted without duplicates."""
    db_path = tmp_path / "traces.db"
    init_db(db_path)
    run_id = "test-run-mcp-003"
    base_time_ns = 1_700_000_000_000_000_000

    spans = [
        {
            "trace_id": "trace-mcp",
            "span_id": "span-pipeline-node",
            "parent_span_id": None,
            "name": "orchestrator",
            "kind": "INTERNAL",
            "start_time": base_time_ns,
            "end_time": base_time_ns + 300_000_000,
            "attributes": {
                "agentloupe.run_id": run_id,
                "agentloupe.node.name": "orchestrator",
                "gen_ai.operation.name": "node",
            },
        },
        # Client tool call span
        {
            "trace_id": "trace-mcp",
            "span_id": "span-mcp-client",
            "parent_span_id": "span-pipeline-node",
            "name": "mcp.tool_call",
            "kind": "CLIENT",
            "start_time": base_time_ns + 50_000_000,
            "end_time": base_time_ns + 250_000_000,
            "attributes": {
                "agentloupe.run_id": run_id,
                "gen_ai.system": "mcp",
                "gen_ai.operation.name": "execute_tool",
                "agentloupe.mcp.tool_name": "database_query",
                "agentloupe.mcp.arguments": json.dumps({"query": "SELECT * FROM users", "limit": 10}),
            },
        },
        # Cooperating server execution span (child of client tool call)
        {
            "trace_id": "trace-mcp",
            "span_id": "span-mcp-server",
            "parent_span_id": "span-mcp-client",
            "name": "mcp.tool_execution",
            "kind": "SERVER",
            "start_time": base_time_ns + 60_000_000,
            "end_time": base_time_ns + 240_000_000,
            "attributes": {
                "agentloupe.run_id": run_id,
                "gen_ai.system": "mcp",
                "agentloupe.mcp.tool_name": "database_query",
                "agentloupe.mcp.arguments": json.dumps({"query": "SELECT * FROM users", "limit": 10}),
            },
        },
    ]
    _insert_test_spans(db_path, spans)

    doc = extract_baseline(run_id, db_path=db_path, include_tool_args=True)
    # The server execution span must NOT result in a second duplicate tool call
    assert len(doc.tool_calls) == 1
    tc = doc.tool_calls[0]
    assert tc.name == "database_query"
    assert tc.args == {"query": "SELECT * FROM users", "limit": 10}
    assert tc.args_hash == compute_args_hash({"limit": 10, "query": "SELECT * FROM users"})


# ---------------------------------------------------------------------------
# 8. PydanticAI Integration Baseline Extraction
# ---------------------------------------------------------------------------


def test_pydantic_ai_baseline_extraction(tmp_path: Path):
    """Verify baseline extraction from a PydanticAI agent run."""
    from pydantic_ai import Agent
    from pydantic_ai.models.test import TestModel
    from agentloupe.integrations.pydantic_ai import _reset_instrumentation, instrument

    _reset_instrumentation()
    db_path = tmp_path / "traces.db"
    provider, exporter = _build_test_provider(db_path, service_name="test-pydantic-ai")
    instrument(tracer_provider=provider)

    try:
        agent = Agent(TestModel(call_tools=["multiply_numbers"]))

        @agent.tool_plain
        def multiply_numbers(x: int, y: int) -> int:
            return x * y

        result = agent.run_sync("Calculate 7 times 8")
        assert result is not None

        exporter.shutdown()
        provider.shutdown()

        conn = get_connection(db_path)
        run_row = conn.execute("SELECT run_id FROM spans WHERE parent_span_id IS NULL LIMIT 1").fetchone()
        assert run_row is not None
        run_id = run_row["run_id"]
        conn.close()

        baseline = extract_baseline(run_id, db_path=db_path, include_tool_args=True)
        assert baseline.schema_version == "1.0"
        assert baseline.framework == "pydantic-ai"
        assert len(baseline.tool_calls) == 1
        assert baseline.tool_calls[0].name == "multiply_numbers"
    finally:
        _reset_instrumentation()

