"""Comprehensive validation test suite for CrewAI integration (v1.0.3).

Verifies:
1. CrewAILoupeAdapter correctly normalizes OpenLLMetry/CrewAI telemetry into AgentLoupe conventions.
2. Emitted CrewAI spans and RunBundles strictly validate against schema/agentloupe-otel-v1.schema.json.
3. Telemetry persists correctly to SQLite with generated virtual columns (gen_ai_system="crewai").
4. Manager delegation decision rationales are correctly indexed into SQLite decision_rationale.
5. AgentLoupe CI baseline engine (extract_baseline) accurately identifies framework as "crewai",
   extracts node visits, edges with rationales, and hashed tool calls.
6. Myers Diff comparator detects behavioral divergence when a CrewAI agent selects an alternate route.
7. Runnable example script (examples/crewai-example/run_crew.py) executes end-to-end with code 0.
"""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
from typing import Any

from jsonschema import Draft202012Validator
import pytest
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.trace import SpanKind, StatusCode

from agentloupe.ci.baseline import extract_baseline
from agentloupe.diff.engine import diff_runs
from agentloupe.otel.semconv import (
    AGENTLOUPE_DECISION_CONFIDENCE,
    AGENTLOUPE_DECISION_REASON,
    AGENTLOUPE_DECISION_SELECTED_EDGE,
    AGENTLOUPE_NODE_NAME,
    AGENTLOUPE_RUN_ID,
    GEN_AI_OPERATION_NAME,
    GEN_AI_SYSTEM,
    GEN_AI_TOOL_NAME,
)
from agentloupe.otel.sqlite_exporter import SQLiteSpanExporter
from agentloupe.replay.export import build_run_bundle
from agentloupe.server.ws import get_recent_spans
from agentloupe.storage.db import get_connection, init_db

# Import from examples/crewai-example
sys.path.insert(0, str(Path("examples/crewai-example").resolve()))
from adapter import CrewAILoupeAdapter, configure_agentloupe_crewai  # type: ignore[import-not-found]
from run_crew import run_offline_crew_simulation  # type: ignore[import-not-found]


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def raw_schema() -> dict[str, Any]:
    """Load the frozen AgentLoupe JSON Schema."""
    schema_path = Path("schema/agentloupe-otel-v1.schema.json")
    assert schema_path.is_file(), f"Schema file not found at {schema_path}"
    return json.loads(schema_path.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def span_validator(raw_schema: dict[str, Any]) -> Draft202012Validator:
    """Validator targeting #/$defs/Span."""
    span_subschema = {
        "$schema": raw_schema["$schema"],
        "$defs": raw_schema["$defs"],
        **raw_schema["$defs"]["Span"],
    }
    return Draft202012Validator(span_subschema)


@pytest.fixture(scope="module")
def run_bundle_validator(raw_schema: dict[str, Any]) -> Draft202012Validator:
    """Validator targeting #/$defs/RunBundle."""
    bundle_subschema = {
        "$schema": raw_schema["$schema"],
        "$defs": raw_schema["$defs"],
        **raw_schema["$defs"]["RunBundle"],
    }
    return Draft202012Validator(bundle_subschema)


def _setup_crewai_test_provider(
    db_path: Path,
    run_id: str,
) -> tuple[TracerProvider, SQLiteSpanExporter, Any]:
    """Helper to configure an isolated TracerProvider with CrewAILoupeAdapter."""
    resource = Resource.create({"service.name": "test-crewai-validation"})
    provider = TracerProvider(resource=resource)
    adapter = configure_agentloupe_crewai(
        provider=provider,
        run_id=run_id,
        default_subgraph="research_crew",
    )
    exporter = SQLiteSpanExporter(db_path=db_path)
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    tracer = provider.get_tracer("agentloupe.crewai.test", "1.0.3")
    return provider, exporter, tracer


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_crewai_adapter_attribute_normalization() -> None:
    """Verify CrewAILoupeAdapter unit normalization of raw OpenLLMetry/CrewAI spans."""
    adapter = CrewAILoupeAdapter(run_id="run-unit-crew-1", default_subgraph="test_crew")

    class MockSpan:
        def __init__(self, name: str, attrs: dict[str, Any], has_parent: bool = False) -> None:
            self.name = name
            self._attributes = attrs
            self.parent_span_id = "parent12345678" if has_parent else None
            self.parent = type("MockParent", (), {"is_valid": has_parent, "span_id": 1234})() if has_parent else None

    # 1. Test root crew span normalization
    root_span = MockSpan("crew.kickoff", {"crewai.crew_name": "Test Crew"}, has_parent=False)
    adapter.on_end(root_span)
    assert root_span._attributes[GEN_AI_SYSTEM] == "crewai"
    assert root_span._attributes[AGENTLOUPE_RUN_ID] == "run-unit-crew-1"
    assert root_span._attributes[GEN_AI_OPERATION_NAME] == "chain"
    assert AGENTLOUPE_NODE_NAME not in root_span._attributes  # Root container must not have node name

    # 2. Test agent step normalization
    agent_span = MockSpan(
        "Agent: Financial Analyst",
        {"crewai.agent.role": "Financial Analyst", "crewai.thought": "Analyzing balance sheet"},
        has_parent=True,
    )
    adapter.on_end(agent_span)
    assert agent_span._attributes[GEN_AI_OPERATION_NAME] == "node"
    assert agent_span._attributes[AGENTLOUPE_NODE_NAME] == "financial_analyst"
    assert agent_span._attributes["agent.role"] == "Financial Analyst"
    assert agent_span._attributes["agentloupe.subgraph"] == "test_crew"

    # 3. Test tool call normalization
    tool_span = MockSpan(
        "execute_tool: calc_metrics",
        {
            "crewai.tool.name": "calc_metrics",
            "crewai.tool.args": {"revenue": 1000, "cost": 600},
            "crewai.tool.result": {"profit": 400},
        },
        has_parent=True,
    )
    adapter.on_end(tool_span)
    assert tool_span._attributes[GEN_AI_OPERATION_NAME] == "execute_tool"
    assert tool_span._attributes[GEN_AI_TOOL_NAME] == "calc_metrics"
    assert tool_span._attributes["agentloupe.tool.name"] == "calc_metrics"
    assert '"revenue": 1000' in tool_span._attributes["gen_ai.tool.call.arguments"]
    assert '"profit": 400' in tool_span._attributes["gen_ai.tool.call.result"]

    # 4. Test manager delegation decision normalization
    delegation_span = MockSpan(
        "Agent: Project Manager",
        {
            "crewai.agent.role": "Project Manager",
            "crewai.action": "Delegate work to coworker",
            "crewai.delegation.target_agent": "Auditor",
            "crewai.thought": "Calculations complete; delegating verification to Auditor.",
            "crewai.confidence": 0.98,
        },
        has_parent=True,
    )
    adapter.on_end(delegation_span)
    assert delegation_span._attributes[AGENTLOUPE_DECISION_SELECTED_EDGE] == "auditor"
    assert delegation_span._attributes[AGENTLOUPE_DECISION_REASON] == "Calculations complete; delegating verification to Auditor."
    assert delegation_span._attributes[AGENTLOUPE_DECISION_CONFIDENCE] == 0.98


def test_crewai_spans_and_bundle_validate_against_frozen_json_schema(
    tmp_path: Path,
    span_validator: Draft202012Validator,
    run_bundle_validator: Draft202012Validator,
) -> None:
    """Verify that every span and the complete RunBundle produced by CrewAI strictly validate
    against schema/agentloupe-otel-v1.schema.json with zero validation errors.
    """
    db_path = tmp_path / "crewai_schema_test.db"
    run_id = "run-crewai-schema-001"
    provider, exporter, tracer = _setup_crewai_test_provider(db_path, run_id)

    # Execute simulation
    run_offline_crew_simulation(tracer=tracer, run_id=run_id)
    exporter.shutdown()
    provider.shutdown()

    # Retrieve all spans as formatted by AgentLoupe
    all_spans = get_recent_spans(limit=100, db_path=db_path)
    spans = [s for s in all_spans if s.get("run_id") == run_id]
    assert len(spans) >= 6, f"Expected at least 6 spans, got {len(spans)}"

    # 1. Validate every individual span against #/$defs/Span
    for span in spans:
        errors = list(span_validator.iter_errors(span))
        assert not errors, f"Span validation error on span '{span.get('name')}': {errors}"

    # 2. Build RunBundle and validate against #/$defs/RunBundle
    bundle = build_run_bundle(run_id=run_id, db_path=db_path)
    bundle_dict = bundle.model_dump(mode="json")
    bundle_errors = list(run_bundle_validator.iter_errors(bundle_dict))
    assert not bundle_errors, f"RunBundle validation errors: {bundle_errors}"


def test_crewai_sqlite_persistence_and_virtual_columns(tmp_path: Path) -> None:
    """Verify CrewAI spans persist correctly to SQLite and populate generated virtual columns."""
    db_path = tmp_path / "crewai_storage_test.db"
    run_id = "run-crewai-storage-002"
    provider, exporter, tracer = _setup_crewai_test_provider(db_path, run_id)

    run_offline_crew_simulation(tracer=tracer, run_id=run_id)
    exporter.shutdown()
    provider.shutdown()

    conn = get_connection(db_path)
    rows = conn.execute(
        """
        SELECT span_id, parent_span_id, name, gen_ai_system, gen_ai_operation_name,
               run_id, attributes_json
        FROM spans
        WHERE run_id = ?
        ORDER BY start_time ASC
        """,
        (run_id,),
    ).fetchall()
    conn.close()

    assert len(rows) >= 6

    # Verify root crew span
    root_spans = [r for r in rows if r["parent_span_id"] is None]
    assert len(root_spans) == 1
    root = root_spans[0]
    assert root["gen_ai_system"] == "crewai"
    assert root["gen_ai_operation_name"] == "chain"
    assert root["run_id"] == run_id

    # Verify tool call span nested under researcher
    tool_spans = [r for r in rows if r["gen_ai_operation_name"] == "execute_tool"]
    assert len(tool_spans) == 1
    tool = tool_spans[0]
    assert tool["gen_ai_system"] == "crewai"
    assert "search_knowledge_base" in tool["name"]
    tool_attrs = json.loads(tool["attributes_json"])
    assert tool_attrs["gen_ai.tool.name"] == "search_knowledge_base"
    assert tool["parent_span_id"] is not None

    # Verify LLM chat spans
    chat_spans = [r for r in rows if r["gen_ai_operation_name"] == "chat"]
    assert len(chat_spans) >= 2
    for chat in chat_spans:
        assert chat["gen_ai_system"] == "openai"


def test_crewai_decision_rationale_indexing(tmp_path: Path) -> None:
    """Verify that manager delegation decisions are accurately captured and indexed in decision_rationale table."""
    db_path = tmp_path / "crewai_rationale_test.db"
    run_id = "run-crewai-rationale-003"
    provider, exporter, tracer = _setup_crewai_test_provider(db_path, run_id)

    run_offline_crew_simulation(tracer=tracer, run_id=run_id)
    exporter.shutdown()
    provider.shutdown()

    conn = get_connection(db_path)
    rationales = conn.execute(
        """
        SELECT span_id, run_id, node_name, selected_edge, reason, confidence
        FROM decision_rationale
        WHERE run_id = ?
        """,
        (run_id,),
    ).fetchall()
    conn.close()

    assert len(rationales) == 1
    rec = rationales[0]
    assert rec["run_id"] == run_id
    assert rec["node_name"] == "research_manager"
    assert rec["selected_edge"] == "technical_writer"
    assert "Research findings are verified and comprehensive" in rec["reason"]
    assert rec["confidence"] == pytest.approx(0.96, abs=0.01)


def test_crewai_ci_baseline_extraction_and_framework_detection(tmp_path: Path) -> None:
    """Verify that AgentLoupe CI baseline engine correctly classifies CrewAI and extracts behavioral fingerprint."""
    db_path = tmp_path / "crewai_baseline_test.db"
    run_id = "run-crewai-baseline-004"
    provider, exporter, tracer = _setup_crewai_test_provider(db_path, run_id)

    run_offline_crew_simulation(tracer=tracer, run_id=run_id)
    exporter.shutdown()
    provider.shutdown()

    baseline = extract_baseline(run_id=run_id, db_path=db_path)

    # 1. Framework auto-detection
    assert baseline.framework == "crewai", f"Expected framework 'crewai', got '{baseline.framework}'"

    # 2. Node visits extraction (manager -> researcher -> manager -> writer)
    node_names = [n.name for n in baseline.nodes]
    assert node_names == [
        "research_manager",
        "knowledge_researcher",
        "research_manager",
        "technical_writer",
    ]

    # 3. Tool call extraction with args_hash
    assert len(baseline.tool_calls) == 1
    tool_call = baseline.tool_calls[0]
    assert tool_call.name == "search_knowledge_base"
    assert tool_call.args_hash.startswith("sha256:") or len(tool_call.args_hash) == 64

    # 4. Edge traversal with decision rationale
    assert len(baseline.edges) >= 2
    delegation_edge = next(
        (e for e in baseline.edges if e.source == "research_manager" and e.target == "technical_writer"),
        None,
    )
    assert delegation_edge is not None, "Expected edge traversal from research_manager to technical_writer"
    assert delegation_edge.rationale is not None
    assert "Research findings are verified" in delegation_edge.rationale


def test_crewai_myers_diff_and_divergence_detection(tmp_path: Path) -> None:
    """Verify that diff_runs accurately detects behavioral divergence when a CrewAI agent chooses an alternate branch."""
    db_path = tmp_path / "crewai_diff_test.db"

    # Run 1: Standard path (delegating to technical_writer)
    run_id_1 = "run-crewai-standard"
    p1, e1, t1 = _setup_crewai_test_provider(db_path, run_id_1)
    run_offline_crew_simulation(tracer=t1, run_id=run_id_1)
    e1.shutdown()
    p1.shutdown()

    # Run 2: Divergent path (manager delegates to human_in_the_loop instead of technical_writer)
    run_id_2 = "run-crewai-divergent"
    p2, e2, t2 = _setup_crewai_test_provider(db_path, run_id_2)

    with t2.start_as_current_span("Technical Research Crew.kickoff", kind=SpanKind.INTERNAL) as crew_span:
        crew_span.set_attribute("gen_ai.system", "crewai")
        crew_span.set_attribute("agentloupe.run_id", run_id_2)

        # Step 1: Manager
        with t2.start_as_current_span("Agent: Research Manager", kind=SpanKind.INTERNAL) as s1:
            s1.set_attribute("crewai.agent.role", "Research Manager")
            s1.set_attribute("agentloupe.step", 1)

        # Step 2: Researcher
        with t2.start_as_current_span("Agent: Knowledge Researcher", kind=SpanKind.INTERNAL) as s2:
            s2.set_attribute("crewai.agent.role", "Knowledge Researcher")
            s2.set_attribute("agentloupe.step", 2)
            with t2.start_as_current_span("execute_tool: search_knowledge_base", kind=SpanKind.INTERNAL) as ts:
                ts.set_attribute("crewai.tool.name", "search_knowledge_base")
                ts.set_attribute("crewai.tool.args", json.dumps({"query": "conflicting data"}))
                ts.set_attribute("crewai.tool.result", json.dumps({"status": "conflict"}))

        # Step 3: Manager decides to escalate to human reviewer due to conflict
        with t2.start_as_current_span("Agent: Research Manager", kind=SpanKind.INTERNAL) as s3:
            s3.set_attribute("crewai.agent.role", "Research Manager")
            s3.set_attribute("agentloupe.step", 3)
            s3.set_attribute("crewai.action", "Delegate work to coworker")
            s3.set_attribute("crewai.delegation.target_agent", "Human Reviewer")
            s3.set_attribute("crewai.thought", "Data conflict detected; escalating to Human Reviewer.")
            s3.set_attribute("crewai.confidence", 0.70)

        # Step 4: Human Reviewer
        with t2.start_as_current_span("Agent: Human Reviewer", kind=SpanKind.INTERNAL) as s4:
            s4.set_attribute("crewai.agent.role", "Human Reviewer")
            s4.set_attribute("agentloupe.step", 4)

    e2.shutdown()
    p2.shutdown()

    # Compare execution runs using Myers Diff
    diff_result = diff_runs(run_id_1, run_id_2, db_path=db_path)
    assert not diff_result.is_identical, "Runs should differ"
    assert diff_result.summary.has_structural_divergence, "Expected structural divergence"
    # Divergence occurs: technical_writer in run 1 (only_a), human_reviewer in run 2 (only_b)
    step_statuses = {item.node_name: item.status for item in diff_result.aligned_steps}
    assert step_statuses.get("technical_writer") == "only_a"
    assert step_statuses.get("human_reviewer") == "only_b"


def test_crewai_run_crew_entrypoint_cli(tmp_path: Path) -> None:
    """Verify that examples/crewai-example/run_crew.py executes cleanly as a standalone CLI script."""
    db_file = tmp_path / "cli_traces.db"
    script_path = Path("examples/crewai-example/run_crew.py").resolve()

    cmd = [
        sys.executable,
        str(script_path),
        "--db-path",
        str(db_file),
        "--run-id",
        "run-cli-test-001",
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    assert result.returncode == 0, f"run_crew.py failed with code {result.returncode}:\n{result.stderr}"
    assert "AgentLoupe CrewAI Validation Example" in result.stdout
    assert "Execution complete!" in result.stdout
    assert db_file.is_file(), "Expected traces database file to be created"
