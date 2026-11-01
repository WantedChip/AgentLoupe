"""Comprehensive unit and integration tests for AgentLoupe diff engine (v0.3.4).

Verifies:
1. Identical runs: is_identical=True, empty diff, no diverging edge.
2. Divergence at the very first step: source_node="START", target_node_a and b identified.
3. Divergence deep into pipeline after common prefix: source_node points to branching point.
4. Different total lengths with inserted/deleted steps: LCS alignment prevents cascading false divergence.
5. State mutation diffing: keys_added, keys_removed, and keys_modified with old/new transitions.
6. Absolute determinism: running diff_runs twice produces identical JSON outputs.
7. FastAPI GET /api/runs/diff endpoint: 200 with valid RunDiff, 404 for missing runs, 422 for missing params.
8. End-to-end LangGraph pipeline diff using SQLite storage.
"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from agentloupe.diff.engine import (
    align_step_sequences,
    diff_runs,
    diff_states,
    extract_execution_steps,
    find_first_diverging_edge,
)
from agentloupe.diff.schema import (
    AlignedStep,
    DiffSummary,
    DivergingEdge,
    RunDiff,
    StateDiff,
    ValueDiff,
)
from agentloupe.replay.schema import (
    CheckpointRecordExport,
    RunBundle,
    RunMetadata,
    SpanRecordExport,
)
from agentloupe.server.app import create_app, save_span_rows
from agentloupe.storage.db import init_db, insert_checkpoint
from typing import TypedDict


class FlowState(TypedDict):
    val: int
    decision: str


def _make_test_bundle(
    run_id: str,
    node_names: list[str],
    states: list[dict] | None = None,
    subgraphs: list[str] | None = None,
    durations_ms: list[float] | None = None,
) -> RunBundle:
    """Helper to construct a deterministic RunBundle fixture for diff testing."""
    spans: list[SpanRecordExport] = []
    checkpoints: list[CheckpointRecordExport] = []

    base_time_ns = 1_700_000_000_000_000_000
    for idx, name in enumerate(node_names):
        subgraph = subgraphs[idx] if subgraphs and idx < len(subgraphs) else ""
        dur_ms = durations_ms[idx] if durations_ms and idx < len(durations_ms) else 100.0
        dur_ns = int(dur_ms * 1_000_000)
        start_ns = base_time_ns + (idx * 200_000_000)
        end_ns = start_ns + dur_ns

        span_id = f"span_{run_id}_{idx:03d}"
        attrs = {
            "agentloupe.run_id": run_id,
            "agentloupe.node.name": name,
            "gen_ai.operation.name": "node",
            "agentloupe.step": idx + 1,
        }
        if subgraph:
            attrs["agentloupe.subgraph"] = subgraph

        spans.append(
            SpanRecordExport(
                trace_id=f"trace_{run_id}",
                span_id=span_id,
                parent_span_id=f"root_{run_id}",
                name=name,
                kind="INTERNAL",
                start_time=start_ns,
                end_time=end_ns,
                status="OK",
                attributes=attrs,
                run_id=run_id,
            )
        )

        st = states[idx] if states and idx < len(states) else {"step_idx": idx}
        cp_id = f"chk_{run_id}_{idx:03d}"
        checkpoints.append(
            CheckpointRecordExport(
                checkpoint_id=cp_id,
                thread_id=f"thread_{run_id}",
                run_id=run_id,
                superstep_index=idx + 1,
                checkpoint_ns=subgraph,
                state_blob=json.dumps(st),
                metadata_json=json.dumps({"node": name, "step": idx + 1}),
                checkpoint_json=json.dumps({"id": cp_id}),
                created_at=int(end_ns / 1_000_000),
            )
        )

    return RunBundle(
        format_version="1.0",
        run_id=run_id,
        exported_at="2026-11-01T00:00:00Z",
        spans=spans,
        checkpoints=checkpoints,
        run_metadata=RunMetadata(
            run_id=run_id,
            framework="langgraph",
            start_time=base_time_ns,
            end_time=base_time_ns + 10_000_000,
            duration_ms=10.0,
            total_spans=len(spans),
            total_checkpoints=len(checkpoints),
            labels={},
            thread_id=f"thread_{run_id}",
            agentloupe_version="0.3.4",
        ),
    )


def test_identical_runs() -> None:
    """Verify comparing two identical runs produces is_identical=True and empty diffs."""
    nodes = ["ingest", "analyze", "synthesize", "finish"]
    states = [
        {"input": "data", "count": 1},
        {"input": "data", "count": 2, "findings": ["ok"]},
        {"input": "data", "count": 3, "summary": "done"},
        {"input": "data", "count": 4, "status": "completed"},
    ]

    bundle_a = _make_test_bundle("run-identical-A", nodes, states)
    bundle_b = _make_test_bundle("run-identical-B", nodes, states)

    diff = diff_runs(bundle_a, bundle_b)

    assert isinstance(diff, RunDiff)
    assert diff.run_a_id == "run-identical-A"
    assert diff.run_b_id == "run-identical-B"
    assert diff.is_identical is True
    assert diff.first_diverging_edge is None

    assert len(diff.aligned_steps) == 4
    for idx, step in enumerate(diff.aligned_steps):
        assert step.node_name == nodes[idx]
        assert step.status == "identical"
        assert step.state_diff is not None
        assert step.state_diff.has_changes is False
        assert step.state_diff.keys_added == []
        assert step.state_diff.keys_removed == []
        assert step.state_diff.keys_modified == {}

    assert diff.summary.total_steps_a == 4
    assert diff.summary.total_steps_b == 4
    assert diff.summary.identical_steps_count == 4
    assert diff.summary.modified_steps_count == 0
    assert diff.summary.only_a_steps_count == 0
    assert diff.summary.only_b_steps_count == 0
    assert diff.summary.has_state_divergence is False
    assert diff.summary.has_structural_divergence is False


def test_divergence_at_very_first_step() -> None:
    """Verify divergence at the very first step points source_node to START."""
    nodes_a = ["planner_fast", "executor", "evaluator"]
    nodes_b = ["planner_deliberative", "executor", "evaluator"]

    bundle_a = _make_test_bundle("run-div1-A", nodes_a)
    bundle_b = _make_test_bundle("run-div1-B", nodes_b)

    diff = diff_runs(bundle_a, bundle_b)

    assert diff.is_identical is False
    assert diff.first_diverging_edge is not None
    assert diff.first_diverging_edge.source_node == "START"
    assert diff.first_diverging_edge.target_node_a == "planner_fast"
    assert diff.first_diverging_edge.target_node_b == "planner_deliberative"
    assert diff.first_diverging_edge.step_index_a == 0
    assert diff.first_diverging_edge.step_index_b == 0

    # Common subsequent steps remain aligned
    matched_nodes = [s.node_name for s in diff.aligned_steps if s.status in ("identical", "modified")]
    assert "executor" in matched_nodes
    assert "evaluator" in matched_nodes

    assert diff.summary.only_a_steps_count == 1  # planner_fast
    assert diff.summary.only_b_steps_count == 1  # planner_deliberative
    assert diff.summary.has_structural_divergence is True


def test_divergence_deep_into_pipeline_after_common_prefix() -> None:
    """Verify earliest divergence deep in pipeline correctly identifies source decision node."""
    nodes_a = ["start", "route", "classify", "handle_billing", "send_receipt"]
    nodes_b = ["start", "route", "classify", "handle_support", "open_ticket"]

    bundle_a = _make_test_bundle("run-deep-A", nodes_a)
    bundle_b = _make_test_bundle("run-deep-B", nodes_b)

    diff = diff_runs(bundle_a, bundle_b)

    assert diff.is_identical is False
    assert diff.first_diverging_edge is not None
    assert diff.first_diverging_edge.source_node == "classify"
    assert diff.first_diverging_edge.target_node_a == "handle_billing"
    assert diff.first_diverging_edge.target_node_b == "handle_support"
    assert diff.first_diverging_edge.step_index_a == 2
    assert diff.first_diverging_edge.step_index_b == 2

    # Verify first 3 steps are aligned identically
    for i in range(3):
        assert diff.aligned_steps[i].node_name == nodes_a[i]
        assert diff.aligned_steps[i].status == "identical"


def test_different_total_lengths_with_inserted_retry_steps() -> None:
    """Verify LCS sequence alignment prevents cascading false divergence when steps are inserted."""
    # Run A experienced retries; Run B took the happy path directly
    nodes_a = ["fetch", "validate", "retry_backoff", "validate", "process", "save"]
    nodes_b = ["fetch", "validate", "process", "save"]

    bundle_a = _make_test_bundle("run-len-A", nodes_a)
    bundle_b = _make_test_bundle("run-len-B", nodes_b)

    diff = diff_runs(bundle_a, bundle_b)

    assert diff.is_identical is False
    assert diff.summary.total_steps_a == 6
    assert diff.summary.total_steps_b == 4

    # Diverging edge occurs at step 1 ('validate') where Run A went to retry_backoff and B to process
    assert diff.first_diverging_edge is not None
    assert diff.first_diverging_edge.source_node == "validate"
    assert diff.first_diverging_edge.target_node_a == "retry_backoff"
    assert diff.first_diverging_edge.target_node_b == "process"

    # Crucial: 'process' and 'save' at the tail must match without cascading misalignment
    tail_matched = [s for s in diff.aligned_steps if s.status in ("identical", "modified")]
    tail_matched_names = [s.node_name for s in tail_matched]
    assert "process" in tail_matched_names
    assert "save" in tail_matched_names

    # Check the inserted steps are marked only_a
    only_a_steps = [s for s in diff.aligned_steps if s.status == "only_a"]
    assert len(only_a_steps) >= 1
    assert any(s.node_name == "retry_backoff" for s in only_a_steps)


def test_state_mutation_diffing() -> None:
    """Verify StateDiff accurately reports added, removed, and modified keys with old/new values."""
    nodes = ["init", "mutate_step", "finalize"]
    states_a = [
        {"x": 1},
        {"user_id": "u123", "score": 42, "legacy_flag": True, "tags": ["alpha"]},
        {"status": "ok"},
    ]
    states_b = [
        {"x": 1},
        {"user_id": "u123", "score": 99, "new_metadata": "v2", "tags": ["alpha", "beta"]},
        {"status": "ok"},
    ]

    bundle_a = _make_test_bundle("run-state-A", nodes, states_a)
    bundle_b = _make_test_bundle("run-state-B", nodes, states_b)

    diff = diff_runs(bundle_a, bundle_b)

    assert diff.is_identical is False
    assert diff.first_diverging_edge is None  # Graph topology is identical
    assert diff.summary.has_state_divergence is True
    assert diff.summary.has_structural_divergence is False
    assert diff.summary.modified_steps_count == 1
    assert diff.summary.identical_steps_count == 2

    # Check step 1 (mutate_step)
    mut_step = diff.aligned_steps[1]
    assert mut_step.node_name == "mutate_step"
    assert mut_step.status == "modified"
    assert mut_step.state_diff is not None
    assert mut_step.state_diff.has_changes is True

    # Added keys
    assert mut_step.state_diff.keys_added == ["new_metadata"]
    # Removed keys
    assert mut_step.state_diff.keys_removed == ["legacy_flag"]
    # Modified keys
    assert "score" in mut_step.state_diff.keys_modified
    assert "tags" in mut_step.state_diff.keys_modified

    # Validate ValueDiff access via attribute and dict indexing
    score_diff = mut_step.state_diff.keys_modified["score"]
    assert score_diff.old == 42
    assert score_diff.new == 99
    assert score_diff["old"] == 42
    assert score_diff["new"] == 99


def test_diff_determinism() -> None:
    """Verify running diff_runs twice on identical inputs produces byte-for-byte identical output."""
    nodes_a = ["start", "route", "branch_a", "merge", "end"]
    nodes_b = ["start", "route", "branch_b", "merge", "end"]
    states_a = [{"val": 1}, {"val": 2}, {"val": 10}, {"val": 100}, {"val": 1000}]
    states_b = [{"val": 1}, {"val": 2}, {"val": 20}, {"val": 100}, {"val": 2000}]

    bundle_a = _make_test_bundle("run-det-A", nodes_a, states_a)
    bundle_b = _make_test_bundle("run-det-B", nodes_b, states_b)

    diff_1 = diff_runs(bundle_a, bundle_b)
    diff_2 = diff_runs(bundle_a, bundle_b)

    json_1 = diff_1.model_dump_json(indent=2)
    json_2 = diff_2.model_dump_json(indent=2)

    assert json_1 == json_2


def test_fastapi_diff_endpoint(tmp_path: Path) -> None:
    """Verify FastAPI GET /api/runs/diff endpoint with 200, 404, and 422 responses."""
    db_path = tmp_path / "test_api_diff.db"
    init_db(db_path)

    # Insert test spans and checkpoints for run_1 and run_2
    bundle_1 = _make_test_bundle("run-api-1", ["step1", "step2"], [{"v": 1}, {"v": 2}])
    bundle_2 = _make_test_bundle("run-api-2", ["step1", "step2"], [{"v": 1}, {"v": 3}])

    # Persist bundle_1 into SQLite
    for s in bundle_1.spans:
        save_span_rows(
            db_path,
            [(
                s.trace_id,
                s.span_id,
                s.parent_span_id,
                s.name,
                s.kind,
                s.start_time,
                s.end_time,
                s.status,
                s.status_message,
                json.dumps(s.resource),
                json.dumps(s.attributes),
            )],
            [],
        )
    for c in bundle_1.checkpoints:
        insert_checkpoint(
            {
                "checkpoint_id": c.checkpoint_id,
                "thread_id": c.thread_id,
                "run_id": c.run_id,
                "parent_checkpoint_id": c.parent_checkpoint_id,
                "checkpoint_ns": c.checkpoint_ns,
                "superstep_index": c.superstep_index,
                "state_blob": c.state_blob,
                "metadata_json": c.metadata_json,
                "checkpoint_json": c.checkpoint_json,
                "created_at": c.created_at,
            },
            db_path=db_path,
        )

    # Persist bundle_2 into SQLite
    for s in bundle_2.spans:
        save_span_rows(
            db_path,
            [(
                s.trace_id,
                s.span_id,
                s.parent_span_id,
                s.name,
                s.kind,
                s.start_time,
                s.end_time,
                s.status,
                s.status_message,
                json.dumps(s.resource),
                json.dumps(s.attributes),
            )],
            [],
        )
    for c in bundle_2.checkpoints:
        insert_checkpoint(
            {
                "checkpoint_id": c.checkpoint_id,
                "thread_id": c.thread_id,
                "run_id": c.run_id,
                "parent_checkpoint_id": c.parent_checkpoint_id,
                "checkpoint_ns": c.checkpoint_ns,
                "superstep_index": c.superstep_index,
                "state_blob": c.state_blob,
                "metadata_json": c.metadata_json,
                "checkpoint_json": c.checkpoint_json,
                "created_at": c.created_at,
            },
            db_path=db_path,
        )

    app = create_app(db_path=db_path)
    client = TestClient(app)

    # 1. Successful diff
    resp = client.get("/api/runs/diff?a=run-api-1&b=run-api-2")
    assert resp.status_code == 200
    data = resp.json()
    assert data["run_a_id"] == "run-api-1"
    assert data["run_b_id"] == "run-api-2"
    assert data["is_identical"] is False
    assert len(data["aligned_steps"]) == 2
    assert data["aligned_steps"][1]["status"] == "modified"

    # 2. Run A not found -> 404
    resp_404_a = client.get("/api/runs/diff?a=nonexistent-run&b=run-api-2")
    assert resp_404_a.status_code == 404
    assert "nonexistent-run" in resp_404_a.json()["detail"]

    # 3. Run B not found -> 404
    resp_404_b = client.get("/api/runs/diff?a=run-api-1&b=nonexistent-run")
    assert resp_404_b.status_code == 404
    assert "nonexistent-run" in resp_404_b.json()["detail"]

    # 4. Missing query parameter -> 422
    resp_missing = client.get("/api/runs/diff?a=run-api-1")
    assert resp_missing.status_code == 422


def test_subgraph_scope_alignment() -> None:
    """Verify sequence alignment respects (node_name, subgraph_scope) tuple identity."""
    nodes = ["step_common", "process", "step_common"]
    subgraphs_a = ["", "subgraph_one", ""]
    subgraphs_b = ["", "subgraph_two", ""]

    bundle_a = _make_test_bundle("run-sub-A", nodes, subgraphs=subgraphs_a)
    bundle_b = _make_test_bundle("run-sub-B", nodes, subgraphs=subgraphs_b)

    diff = diff_runs(bundle_a, bundle_b)

    assert diff.is_identical is False
    # Even though node_name is 'process' in both, differing subgraph scopes mean they do not match
    unmatched_process = [s for s in diff.aligned_steps if s.node_name == "process"]
    assert len(unmatched_process) == 2
    statuses = {s.status for s in unmatched_process}
    assert "only_a" in statuses
    assert "only_b" in statuses

    # Surrounding step_common with matching scope "" aligns identically
    matched_common = [s for s in diff.aligned_steps if s.node_name == "step_common"]
    assert len(matched_common) == 2
    for s in matched_common:
        assert s.status == "identical"


def test_end_to_end_langgraph_pipeline_diff(tmp_path: Path) -> None:
    """Verify diffing two real LangGraph pipeline executions with state checkpoints and OTel spans."""
    from typing import TypedDict
    from langgraph.graph import StateGraph, START, END
    from agentloupe.capture.checkpoint_saver import AgentLoupeCheckpointer
    from agentloupe.integrations.langgraph import AgentLoupeCallbackHandler, clear_thread_run_mappings
    from agentloupe.otel.sqlite_exporter import SQLiteSpanExporter
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor

    clear_thread_run_mappings()
    db_path = tmp_path / "langgraph_diff.db"
    exporter = SQLiteSpanExporter(db_path=db_path)
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    tracer = provider.get_tracer("test.diff")
    handler = AgentLoupeCallbackHandler(tracer=tracer)
    checkpointer = AgentLoupeCheckpointer(db_path=db_path)

    def node_start(s: FlowState) -> FlowState:
        dec = "high" if s["val"] > 10 else "low"
        return {"val": s["val"], "decision": dec}

    def node_high(s: FlowState) -> FlowState:
        return {"val": s["val"] * 2, "decision": "processed_high"}

    def node_low(s: FlowState) -> FlowState:
        return {"val": s["val"] + 1, "decision": "processed_low"}

    def route_decision(s: FlowState) -> str:
        return "high_branch" if s["decision"] == "high" else "low_branch"

    builder = StateGraph(FlowState)
    builder.add_node("node_start", node_start)
    builder.add_node("high_branch", node_high)
    builder.add_node("low_branch", node_low)
    builder.add_edge(START, "node_start")
    builder.add_conditional_edges(
        "node_start",
        route_decision,
        {
            "high_branch": "high_branch",
            "low_branch": "low_branch",
        },
    )
    builder.add_edge("high_branch", END)
    builder.add_edge("low_branch", END)

    graph = builder.compile(checkpointer=checkpointer)

    # Run A: low branch (val=5)
    config_a = {
        "configurable": {"thread_id": "thread-low"},
        "callbacks": [handler],
    }
    graph.invoke({"val": 5, "decision": "init"}, config_a)

    # Run B: high branch (val=20)
    config_b = {
        "configurable": {"thread_id": "thread-high"},
        "callbacks": [handler],
    }
    graph.invoke({"val": 20, "decision": "init"}, config_b)

    exporter.shutdown()
    provider.shutdown()

    # Query resolved run_ids from SQLite
    import sqlite3
    conn = sqlite3.connect(str(db_path))
    run_a_id = conn.execute(
        "SELECT run_id FROM spans WHERE attributes_json LIKE '%thread-low%' LIMIT 1"
    ).fetchone()[0]
    run_b_id = conn.execute(
        "SELECT run_id FROM spans WHERE attributes_json LIKE '%thread-high%' LIMIT 1"
    ).fetchone()[0]
    conn.close()

    # Diff the two runs using SQLite db_path directly
    diff = diff_runs(run_a_id, run_b_id, db_path=db_path)

    assert diff.run_a_id == run_a_id
    assert diff.run_b_id == run_b_id
    assert diff.is_identical is False
    assert diff.first_diverging_edge is not None
    assert diff.first_diverging_edge.source_node == "node_start"
    assert diff.first_diverging_edge.target_node_a == "low_branch"
    assert diff.first_diverging_edge.target_node_b == "high_branch"
    assert diff.first_diverging_edge.step_index_a == 0
    assert diff.first_diverging_edge.step_index_b == 0

    # Summary checks
    assert diff.summary.total_steps_a == 2  # node_start, low_branch
    assert diff.summary.total_steps_b == 2  # node_start, high_branch
    assert diff.summary.has_structural_divergence is True

