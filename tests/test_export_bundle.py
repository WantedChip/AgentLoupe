"""Comprehensive tests for AgentLoupe Export Data Bundling (v0.6.5).

Verifies:
1. Run with MCP calls and decision points bundles all attributes, spans, and child executions.
2. Run with zero MCP calls and zero decision rationales bundles cleanly without errors.
3. export_schema_version ("1.0") is present and valid on the bundle and JSON.
4. bundle_size_bytes is tracked, measurable, and validated against exact UTF-8 byte length.
5. Offline completeness: bundle JSON can be reloaded and matches all data needed by timeline,
   state inspector, and graph views without any database queries.
6. API endpoint GET /api/runs/{run_id}/export/bundle.json returns valid JSON, correct content-type,
   inline vs attachment Content-Disposition header, and handles 404 for missing runs.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
import pytest

from agentloupe import (
    EXPORT_SCHEMA_VERSION,
    McpServerExecutionExport,
    McpToolCallExport,
    RunBundle,
    build_export_bundle,
    load_export_bundle,
)
from agentloupe.server.app import create_app, save_span_rows
from agentloupe.storage.db import (
    get_connection,
    init_db,
    insert_anomaly_flag,
    insert_checkpoint,
    insert_decision_rationale,
)


@pytest.fixture
def rich_test_db(tmp_path: Path) -> tuple[Path, str]:
    """Create an isolated SQLite database with a full run containing MCP calls, rationales, and anomalies."""
    db_path = tmp_path / "rich_run.db"
    init_db(db_path)

    run_id = "run-mcp-decision-101"
    trace_id = "0123456789abcdef0123456789abcdef"

    root_span_id = "root000000000001"
    agent_span_id = "agent00000000002"
    client_mcp_span_id = "mcpclient0000003"
    server_mcp_span_id = "mcpserver0000004"
    leaf_span_id = "leaf000000000005"

    span_rows = [
        # 1. Pipeline root span
        (
            trace_id,
            root_span_id,
            None,
            "LangGraphPipeline",
            "INTERNAL",
            1_700_000_000_000_000_000,
            1_700_000_003_000_000_000,
            "OK",
            None,
            json.dumps({"service.name": "agentloupe-test"}),
            json.dumps({
                "agentloupe.run_id": run_id,
                "agentloupe.node.name": "pipeline_root",
                "gen_ai.system": "langgraph",
                "label.env": "production",
            }),
        ),
        # 2. Agent reasoning node with decision rationale in attributes
        (
            trace_id,
            agent_span_id,
            root_span_id,
            "planner_agent",
            "INTERNAL",
            1_700_000_000_100_000_000,
            1_700_000_001_500_000_000,
            "OK",
            None,
            json.dumps({"service.name": "agentloupe-test"}),
            json.dumps({
                "agentloupe.run_id": run_id,
                "agentloupe.node.name": "planner_agent",
                "gen_ai.system": "langgraph",
                "gen_ai.operation.name": "chat",
                "agentloupe.decision.reason": "Model decided external documentation search is necessary.",
                "agentloupe.decision.selected_edge": "search_tools",
                "agentloupe.decision.confidence": 0.94,
                "agentloupe.ttft_ms": 120.5,
            }),
        ),
        # 3. Client MCP Tool Call span (kind=CLIENT)
        (
            trace_id,
            client_mcp_span_id,
            agent_span_id,
            "mcp.tool_call",
            "CLIENT",
            1_700_000_001_600_000_000,
            1_700_000_002_400_000_000,
            "OK",
            None,
            json.dumps({"service.name": "agentloupe-test"}),
            json.dumps({
                "agentloupe.run_id": run_id,
                "gen_ai.system": "mcp",
                "gen_ai.operation.name": "execute_tool",
                "gen_ai.tool.name": "query_docs",
                "agentloupe.mcp.tool_name": "query_docs",
                "agentloupe.mcp.server": "docs_mcp_server",
                "agentloupe.mcp.arguments": json.dumps({"query": "offline export bundle", "top_k": 3}),
                "agentloupe.mcp.status": "ok",
            }),
        ),
        # 4. Server MCP Tool Execution child span (kind=SERVER, parented under client_mcp_span_id)
        (
            trace_id,
            server_mcp_span_id,
            client_mcp_span_id,
            "mcp.tool_execution",
            "SERVER",
            1_700_000_001_700_000_000,
            1_700_000_002_300_000_000,
            "OK",
            None,
            json.dumps({"service.name": "docs-mcp-service"}),
            json.dumps({
                "agentloupe.run_id": run_id,
                "gen_ai.system": "mcp",
                "gen_ai.operation.name": "execute_tool",
                "gen_ai.tool.name": "query_docs",
                "agentloupe.mcp.tool_name": "query_docs",
                "agentloupe.mcp.server": "docs_mcp_server",
                "agentloupe.mcp.arguments": json.dumps({"query": "offline export bundle", "top_k": 3}),
                "agentloupe.mcp.result": json.dumps([{"id": "doc1", "title": "Export Spec", "score": 0.98}]),
                "agentloupe.mcp.status": "ok",
            }),
        ),
        # 5. Synthesis leaf node
        (
            trace_id,
            leaf_span_id,
            root_span_id,
            "synthesis_node",
            "INTERNAL",
            1_700_000_002_500_000_000,
            1_700_000_002_900_000_000,
            "OK",
            None,
            json.dumps({"service.name": "agentloupe-test"}),
            json.dumps({
                "agentloupe.run_id": run_id,
                "agentloupe.node.name": "synthesis",
                "gen_ai.system": "langgraph",
            }),
        ),
    ]

    event_rows = [
        (
            agent_span_id,
            "gen_ai.content.first_chunk",
            1_700_000_000_220_500_000,
            json.dumps({"agentloupe.ttft_ms": 120.5}),
        ),
        (
            client_mcp_span_id,
            "mcp.request_sent",
            1_700_000_001_650_000_000,
            json.dumps({"transport": "stdio"}),
        ),
    ]

    save_span_rows(db_path, span_rows, event_rows)

    # Insert explicit decision rationale in database table
    insert_decision_rationale(
        {
            "span_id": agent_span_id,
            "run_id": run_id,
            "node_name": "planner_agent",
            "selected_edge": "search_tools",
            "reason": "Model decided external documentation search is necessary.",
            "confidence": 0.94,
            "created_at": 1_700_000_000_150,
        },
        db_path=db_path,
    )

    # Insert state snapshot checkpoint
    insert_checkpoint(
        {
            "checkpoint_id": "chk-001",
            "thread_id": "thread-exp-101",
            "run_id": run_id,
            "parent_checkpoint_id": None,
            "checkpoint_ns": "",
            "superstep_index": 0,
            "state_blob": json.dumps({"plan": ["search", "synthesize"], "done": False}),
            "metadata_json": json.dumps({"step": 0}),
            "checkpoint_json": json.dumps({"v": 1}),
            "created_at": 1_700_000_000_500,
        },
        db_path=db_path,
    )

    # Insert an anomaly flag
    insert_anomaly_flag(
        {
            "id": "anom-001",
            "run_id": run_id,
            "flag_type": "spike_latency",
            "severity": "warning",
            "detail_text": "Tool call latency elevated above 2.0s baseline cutoff.",
            "span_id": client_mcp_span_id,
            "node_id": "docs_mcp_server:query_docs",
            "metric_value": 800.0,
            "threshold_value": 500.0,
            "created_at": 1_700_000_002_450,
        },
        db_path=db_path,
    )

    return db_path, run_id


@pytest.fixture
def empty_auxiliary_db(tmp_path: Path) -> tuple[Path, str]:
    """Create an isolated SQLite database with a run having ZERO MCP calls and ZERO rationales."""
    db_path = tmp_path / "zero_aux.db"
    init_db(db_path)

    run_id = "run-zero-aux-202"
    trace_id = "fedcba9876543210fedcba9876543210"
    span_id = "span000000000001"

    span_rows = [
        (
            trace_id,
            span_id,
            None,
            "simple_pure_function",
            "INTERNAL",
            1_700_000_000_000_000_000,
            1_700_000_000_100_000_000,
            "OK",
            None,
            json.dumps({"service.name": "pure-test"}),
            json.dumps({
                "agentloupe.run_id": run_id,
                "agentloupe.node.name": "pure_node",
            }),
        ),
    ]

    save_span_rows(db_path, span_rows, [])
    return db_path, run_id


# -----------------------------------------------------------------------------
# 1. Test Run With MCP Calls and Decision Points
# -----------------------------------------------------------------------------


def test_build_export_bundle_with_mcp_and_decision_points(rich_test_db: tuple[Path, str]):
    """Verify run with MCP calls and decision points bundles all attributes, spans, and child executions."""
    db_path, run_id = rich_test_db

    bundle = build_export_bundle(run_id, db_path=db_path)

    assert isinstance(bundle, RunBundle)
    assert bundle.export_schema_version == "1.0"
    assert bundle.run_id == run_id
    assert bundle.exported_at.endswith("Z")
    assert bundle.bundle_size_bytes > 0

    # 1. Spans verification: all 5 spans with full attributes preserved
    assert len(bundle.spans) == 5
    span_names = {s.name for s in bundle.spans}
    assert "LangGraphPipeline" in span_names
    assert "planner_agent" in span_names
    assert "mcp.tool_call" in span_names
    assert "mcp.tool_execution" in span_names
    assert "synthesis_node" in span_names

    client_span = next(s for s in bundle.spans if s.name == "mcp.tool_call")
    assert client_span.kind == "CLIENT"
    assert client_span.attributes["agentloupe.mcp.tool_name"] == "query_docs"
    assert client_span.attributes["agentloupe.mcp.server"] == "docs_mcp_server"
    assert len(client_span.events) == 1
    assert client_span.events[0].name == "mcp.request_sent"

    server_span = next(s for s in bundle.spans if s.name == "mcp.tool_execution")
    assert server_span.kind == "SERVER"
    assert server_span.parent_span_id == client_span.span_id

    # 2. Nested MCP Tool Calls verification
    assert len(bundle.mcp_calls) == 1
    mcp_call = bundle.mcp_calls[0]
    assert isinstance(mcp_call, McpToolCallExport)
    assert mcp_call.span_id == client_span.span_id
    assert mcp_call.call_id == client_span.span_id
    assert mcp_call.tool_name == "query_docs"
    assert mcp_call.server_name == "docs_mcp_server"
    assert mcp_call.arguments == {"query": "offline export bundle", "top_k": 3}
    assert mcp_call.status == "ok"
    assert mcp_call.duration_ms == 800.0

    # Child server execution verification
    assert mcp_call.server_execution is not None
    assert isinstance(mcp_call.server_execution, McpServerExecutionExport)
    assert mcp_call.server_execution.span_id == server_span.span_id
    assert mcp_call.server_execution.parent_span_id == client_span.span_id
    assert mcp_call.server_execution.tool_name == "query_docs"
    assert mcp_call.server_execution.server_name == "docs_mcp_server"
    assert mcp_call.server_execution.result == [{"id": "doc1", "title": "Export Spec", "score": 0.98}]
    assert mcp_call.server_execution.duration_ms == 600.0
    assert len(mcp_call.server_executions) == 1

    # Inherited result on client call
    assert mcp_call.result == [{"id": "doc1", "title": "Export Spec", "score": 0.98}]

    # 3. Decision Rationales verification
    assert len(bundle.rationales) >= 1
    rationale = next(r for r in bundle.rationales if r.node_name == "planner_agent")
    assert rationale.selected_edge == "search_tools"
    assert "documentation search is necessary" in rationale.reason
    assert rationale.confidence == 0.94

    # 4. Checkpoints & Anomalies verification
    assert len(bundle.checkpoints) == 1
    assert bundle.checkpoints[0].checkpoint_id == "chk-001"
    assert bundle.checkpoints[0].state == {"plan": ["search", "synthesize"], "done": False}

    assert len(bundle.anomalies) == 1
    assert bundle.anomalies[0].flag_type == "spike_latency"
    assert bundle.anomalies[0].severity == "warning"

    # 5. Metadata & Timing Statistics verification
    meta = bundle.run_metadata
    assert meta.run_id == run_id
    assert meta.total_spans == 5
    assert meta.total_mcp_calls == 1
    assert meta.total_rationales >= 1
    assert meta.total_checkpoints == 1
    assert meta.total_anomalies == 1
    assert meta.bundle_size_bytes == bundle.bundle_size_bytes
    assert meta.timing_statistics["total_mcp_calls"] == 1
    assert meta.timing_statistics["ttft_ms"] == 120.5
    assert meta.timing_statistics["tool_duration_ms"] == 800.0


# -----------------------------------------------------------------------------
# 2. Test Run With Zero MCP Calls and Zero Rationales
# -----------------------------------------------------------------------------


def test_build_export_bundle_zero_mcp_zero_rationales(empty_auxiliary_db: tuple[Path, str]):
    """Verify run with zero MCP calls and zero decision rationales bundles cleanly without errors."""
    db_path, run_id = empty_auxiliary_db

    bundle = build_export_bundle(run_id, db_path=db_path)

    assert isinstance(bundle, RunBundle)
    assert bundle.export_schema_version == "1.0"
    assert bundle.run_id == run_id
    assert bundle.bundle_size_bytes > 0

    # Must be empty lists, never None, null references, or missing
    assert bundle.mcp_calls == []
    assert isinstance(bundle.mcp_calls, list)
    assert bundle.rationales == []
    assert isinstance(bundle.rationales, list)
    assert bundle.checkpoints == []
    assert isinstance(bundle.checkpoints, list)
    assert bundle.anomalies == []
    assert isinstance(bundle.anomalies, list)

    assert len(bundle.spans) == 1
    assert bundle.run_metadata.total_mcp_calls == 0
    assert bundle.run_metadata.total_rationales == 0
    assert bundle.run_metadata.total_checkpoints == 0
    assert bundle.run_metadata.total_anomalies == 0

    # Ensure to_json and to_dict work with zero null errors
    d = bundle.to_dict(deterministic=True)
    assert d["mcp_calls"] == []
    assert d["rationales"] == []
    assert d["export_schema_version"] == "1.0"

    j = bundle.to_json(deterministic=True)
    parsed = json.loads(j)
    assert parsed["mcp_calls"] == []
    assert parsed["rationales"] == []
    assert parsed["export_schema_version"] == "1.0"


# -----------------------------------------------------------------------------
# 3. Test export_schema_version Field Presence and Validation
# -----------------------------------------------------------------------------


def test_export_schema_version_present_and_valid(rich_test_db: tuple[Path, str]):
    """Verify export_schema_version is present on the top-level bundle object and output JSON."""
    db_path, run_id = rich_test_db

    bundle = build_export_bundle(run_id, db_path=db_path)

    assert hasattr(bundle, "export_schema_version")
    assert bundle.export_schema_version == "1.0"
    assert bundle.export_schema_version == EXPORT_SCHEMA_VERSION

    # In dictionary
    dict_repr = bundle.to_dict(deterministic=True)
    assert "export_schema_version" in dict_repr
    assert dict_repr["export_schema_version"] == "1.0"

    # In serialized JSON
    json_str = bundle.to_json(deterministic=True)
    json_obj = json.loads(json_str)
    assert "export_schema_version" in json_obj
    assert json_obj["export_schema_version"] == "1.0"

    # Backward compatibility format_version also maintained
    assert json_obj.get("format_version") == "1.0"


# -----------------------------------------------------------------------------
# 4. Test Bundle Byte Size Tracking and Convergence
# -----------------------------------------------------------------------------


def test_bundle_size_bytes_tracked_and_validated(rich_test_db: tuple[Path, str]):
    """Verify bundle size in bytes is tracked, recorded in metadata, and matches exact JSON UTF-8 size."""
    db_path, run_id = rich_test_db

    bundle = build_export_bundle(run_id, db_path=db_path)

    # 1. Top-level bundle_size_bytes
    assert bundle.bundle_size_bytes > 0
    assert isinstance(bundle.bundle_size_bytes, int)

    # 2. Metadata bundle_size_bytes matches
    assert bundle.run_metadata.bundle_size_bytes == bundle.bundle_size_bytes

    # 3. Exact UTF-8 byte length verification
    json_bytes = bundle.to_json(deterministic=True).encode("utf-8")
    assert len(json_bytes) == bundle.bundle_size_bytes, (
        f"Expected {bundle.bundle_size_bytes} bytes, got {len(json_bytes)}"
    )

    # Re-serialization yields identical byte length
    json_bytes_2 = bundle.to_json(deterministic=True).encode("utf-8")
    assert len(json_bytes_2) == bundle.bundle_size_bytes


# -----------------------------------------------------------------------------
# 5. Test Offline Completeness: Timeline, State Inspector, and Graph Views
# -----------------------------------------------------------------------------


def test_bundle_offline_renderability_timeline_inspector_graph(rich_test_db: tuple[Path, str]):
    """Verify bundle JSON carries 100% of data needed by timeline, inspector, and graph views offline."""
    db_path, run_id = rich_test_db

    bundle = build_export_bundle(run_id, db_path=db_path)
    json_str = bundle.to_json(deterministic=True)

    # Reload bundle purely from JSON string without database connection
    loaded = load_export_bundle(json_str)

    # --- Timeline View Requirements ---
    # Needs spans sorted by start_time, duration calculation, and MCP badges
    assert len(loaded.spans) > 0
    for span in loaded.spans:
        assert span.span_id
        assert span.name
        assert span.start_time is not None
        if span.end_time is not None:
            duration_ms = (span.end_time - span.start_time) / 1_000_000
            assert duration_ms >= 0

    mcp_tool_span = next(s for s in loaded.spans if s.name == "mcp.tool_call")
    assert mcp_tool_span.attributes.get("agentloupe.mcp.server") == "docs_mcp_server"
    assert mcp_tool_span.attributes.get("agentloupe.mcp.tool_name") == "query_docs"

    # Pre-assembled mcp_calls available for fast dedicated timeline pill rendering
    assert len(loaded.mcp_calls) == 1
    assert loaded.mcp_calls[0].tool_name == "query_docs"
    assert loaded.mcp_calls[0].server_execution is not None

    # --- State Inspector Requirements ---
    # Lookup span by id, inspect attributes, events, attached rationales and anomalies
    inspected_span = next(s for s in loaded.spans if s.name == "planner_agent")
    assert "agentloupe.decision.reason" in inspected_span.attributes
    assert len(inspected_span.events) == 1
    assert inspected_span.events[0].name == "gen_ai.content.first_chunk"

    # Find attached rationale
    attached_rationales = [r for r in loaded.rationales if r.span_id == inspected_span.span_id]
    assert len(attached_rationales) == 1
    assert attached_rationales[0].confidence == 0.94

    # Find attached anomaly for MCP call
    attached_anomalies = [a for a in loaded.anomalies if a.span_id == mcp_tool_span.span_id]
    assert len(attached_anomalies) == 1
    assert attached_anomalies[0].flag_type == "spike_latency"

    # --- Graph View Requirements ---
    # DAG construction: root has parent_span_id None; children reference valid span_ids
    span_id_set = {s.span_id for s in loaded.spans}
    roots = [s for s in loaded.spans if s.parent_span_id is None]
    assert len(roots) == 1
    assert roots[0].name == "LangGraphPipeline"

    for s in loaded.spans:
        if s.parent_span_id is not None:
            assert s.parent_span_id in span_id_set, f"Broken DAG edge from {s.name} to {s.parent_span_id}"


# -----------------------------------------------------------------------------
# 6. Test FastAPI /api/runs/{run_id}/export/bundle.json Endpoint
# -----------------------------------------------------------------------------


def test_export_bundle_api_endpoint(rich_test_db: tuple[Path, str]):
    """Verify GET /api/runs/{run_id}/export/bundle.json endpoint behavior."""
    db_path, run_id = rich_test_db
    app = create_app(db_path=db_path)
    client = TestClient(app)

    # 1. Default inline response
    resp = client.get(f"/api/runs/{run_id}/export/bundle.json")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/json"
    assert resp.headers["content-disposition"] == f'inline; filename="{run_id}.bundle.json"'
    assert "content-length" in resp.headers

    data = resp.json()
    assert data["export_schema_version"] == "1.0"
    assert data["run_id"] == run_id
    assert data["bundle_size_bytes"] == int(resp.headers["content-length"])
    assert len(data["spans"]) == 5
    assert len(data["mcp_calls"]) == 1
    assert len(data["rationales"]) >= 1
    assert len(data["checkpoints"]) == 1
    assert len(data["anomalies"]) == 1

    # 2. Download attachment mode
    resp_dl = client.get(f"/api/runs/{run_id}/export/bundle.json?download=true")
    assert resp_dl.status_code == 200
    assert resp_dl.headers["content-type"] == "application/json"
    assert resp_dl.headers["content-disposition"] == f'attachment; filename="{run_id}.bundle.json"'
    assert resp_dl.content == resp.content

    # 3. 404 for non-existent run
    resp_404 = client.get("/api/runs/non-existent-run-xyz/export/bundle.json")
    assert resp_404.status_code == 404
    assert "not found" in resp_404.json()["detail"].lower()


# -----------------------------------------------------------------------------
# 7. Test Deterministic Ordering and File Saving
# -----------------------------------------------------------------------------


def test_bundle_deterministic_ordering_and_file_export(rich_test_db: tuple[Path, str], tmp_path: Path):
    """Verify deterministic serialization produces identical output on repeated writes."""
    db_path, run_id = rich_test_db

    bundle1 = build_export_bundle(run_id, db_path=db_path)
    bundle2 = build_export_bundle(run_id, db_path=db_path)

    json1 = bundle1.to_json(deterministic=True)
    json2 = bundle2.to_json(deterministic=True)

    assert json1 == json2

    # File export and reload
    export_path = tmp_path / f"{run_id}.bundle.json"
    bundle1.to_file(export_path, deterministic=True)
    assert export_path.is_file()

    reloaded = load_export_bundle(export_path)
    assert reloaded.run_id == run_id
    assert reloaded.export_schema_version == "1.0"
    assert len(reloaded.spans) == len(bundle1.spans)
    assert len(reloaded.mcp_calls) == len(bundle1.mcp_calls)
