"""Comprehensive tests for AgentLoupe run serialization and export format (v0.3.2).

Verifies:
1. Assembly of RunBundle from SQLite database (spans, span events, checkpoints, metadata).
2. Lossless round-trip deserialization via RunBundle.model_validate_json() and bundle.to_json().
3. Deterministic, byte-identical export on repeat for unchanged data (both uncompressed and gzipped).
4. Transparent gzip detection and loading from files and raw bytes (.loupe.json vs .loupe.json.gz).
5. FastAPI export endpoints (GET and POST /api/runs/{run_id}/export) with compress query param,
   content-disposition headers, and 404 handling.
"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from agentloupe._version import __version__
from agentloupe.replay.export import (
    build_run_bundle,
    export_run,
    load_run_bundle,
)
from agentloupe.replay.schema import (
    CheckpointRecordExport,
    RunBundle,
    RunMetadata,
    SpanEventRecordExport,
    SpanRecordExport,
)
from agentloupe.server.app import create_app, save_span_rows
from agentloupe.storage.db import (
    get_connection,
    init_db,
    insert_checkpoint,
)


@pytest.fixture
def test_db(tmp_path: Path) -> Path:
    """Create an isolated temporary SQLite database populated with spans and checkpoints."""
    db_path = tmp_path / "test_traces.db"
    init_db(db_path)

    # Insert test spans for run 'run-alpha-42'
    run_id = "run-alpha-42"
    trace_id = "0123456789abcdef0123456789abcdef"
    root_span_id = "abcdef0123456789"
    child_span_id = "123456789abcdef0"

    root_attrs = {
        "agentloupe.run_id": run_id,
        "agentloupe.node.name": "agent_reasoning",
        "agentloupe.thread_id": "thread-100",
        "gen_ai.system": "langgraph",
        "label.environment": "testing",
    }
    child_attrs = {
        "agentloupe.run_id": run_id,
        "agentloupe.node.name": "search_tool",
        "gen_ai.system": "langgraph",
        "gen_ai.request.model": "gpt-4o",
    }

    span_rows = [
        (
            trace_id,
            root_span_id,
            None,
            "agent_node",
            "INTERNAL",
            1_700_000_000_000_000_000,
            1_700_000_001_500_000_000,
            "OK",
            None,
            json.dumps({"service.name": "agentloupe-test"}),
            json.dumps(root_attrs),
        ),
        (
            trace_id,
            child_span_id,
            root_span_id,
            "search_tool_call",
            "TOOL",
            1_700_000_000_500_000_000,
            1_700_000_001_200_000_000,
            "OK",
            None,
            json.dumps({"service.name": "agentloupe-test"}),
            json.dumps(child_attrs),
        ),
    ]

    event_rows = [
        (
            root_span_id,
            "gen_ai.content.first_chunk",
            1_700_000_000_100_000_000,
            json.dumps({"agentloupe.ttft_ms": 100}),
        ),
        (
            child_span_id,
            "tool_call_started",
            1_700_000_000_600_000_000,
            json.dumps({"tool.input": "query AgentLoupe architecture"}),
        ),
    ]

    save_span_rows(db_path, span_rows, event_rows)

    # Insert test checkpoints for run 'run-alpha-42'
    insert_checkpoint(
        {
            "checkpoint_id": "chk-001",
            "thread_id": "thread-100",
            "run_id": run_id,
            "parent_checkpoint_id": None,
            "checkpoint_ns": "",
            "superstep_index": -1,
            "state_blob": json.dumps({"messages": [], "count": 0}),
            "metadata_json": json.dumps({"source": "input", "step": -1}),
            "checkpoint_json": json.dumps({"id": "chk-001", "v": 1}),
            "created_at": 1_700_000_000_000,
        },
        db_path=db_path,
    )

    insert_checkpoint(
        {
            "checkpoint_id": "chk-002",
            "thread_id": "thread-100",
            "run_id": run_id,
            "parent_checkpoint_id": "chk-001",
            "checkpoint_ns": "",
            "superstep_index": 0,
            "state_blob": json.dumps({"messages": ["hello agent"], "count": 1}),
            "metadata_json": json.dumps({"source": "loop", "step": 0}),
            "checkpoint_json": json.dumps({"id": "chk-002", "v": 1}),
            "created_at": 1_700_000_001_500,
        },
        db_path=db_path,
    )

    return db_path


def test_build_run_bundle_assembly(test_db: Path):
    """Test that build_run_bundle properly queries SQLite and populates all bundle fields."""
    run_id = "run-alpha-42"
    bundle = build_run_bundle(run_id, db_path=test_db)

    assert isinstance(bundle, RunBundle)
    assert bundle.format_version == "1.0"
    assert bundle.run_id == run_id
    assert bundle.exported_at.endswith("Z")

    # Spans verification
    assert len(bundle.spans) == 2
    root_span = next(s for s in bundle.spans if s.parent_span_id is None)
    child_span = next(s for s in bundle.spans if s.parent_span_id is not None)

    assert root_span.span_id == "abcdef0123456789"
    assert root_span.name == "agent_node"
    assert root_span.attributes["agentloupe.node.name"] == "agent_reasoning"
    assert len(root_span.events) == 1
    assert root_span.events[0].name == "gen_ai.content.first_chunk"

    assert child_span.span_id == "123456789abcdef0"
    assert child_span.parent_span_id == root_span.span_id
    assert len(child_span.events) == 1

    # Checkpoints verification
    assert len(bundle.checkpoints) == 2
    cp1 = bundle.checkpoints[0]
    cp2 = bundle.checkpoints[1]

    assert cp1.checkpoint_id == "chk-001"
    assert cp1.superstep_index == -1
    assert cp1.state == {"messages": [], "count": 0}
    assert cp1["state"] == {"messages": [], "count": 0}
    assert cp1.metadata == {"source": "input", "step": -1}

    assert cp2.checkpoint_id == "chk-002"
    assert cp2.parent_checkpoint_id == "chk-001"
    assert cp2.superstep_index == 0
    assert cp2.state == {"messages": ["hello agent"], "count": 1}

    # Metadata verification
    meta = bundle.run_metadata
    assert meta.run_id == run_id
    assert meta.framework == "langgraph"
    assert meta.total_spans == 2
    assert meta.total_checkpoints == 2
    assert meta.thread_id == "thread-100"
    assert meta.start_time == 1_700_000_000_000_000_000
    assert meta.end_time == 1_700_000_001_500_000_000
    assert meta.duration_ms == 1500.0
    assert meta.labels.get("label.environment") == "testing"
    assert meta.agentloupe_version == __version__


def test_lossless_round_trip_serialization(test_db: Path):
    """Test lossless round-trip serialization via model_validate_json() and to_json()."""
    run_id = "run-alpha-42"
    bundle = build_run_bundle(run_id, db_path=test_db)

    json_str = bundle.to_json(deterministic=True)
    assert isinstance(json_str, str)

    # Reconstruct from JSON
    reconstructed = RunBundle.model_validate_json(json_str)

    assert reconstructed.format_version == bundle.format_version
    assert reconstructed.run_id == bundle.run_id
    assert reconstructed.exported_at == bundle.exported_at
    assert len(reconstructed.spans) == len(bundle.spans)
    assert len(reconstructed.checkpoints) == len(bundle.checkpoints)
    assert reconstructed.run_metadata.model_dump() == bundle.run_metadata.model_dump()

    # Byte-identical re-serialization check
    assert reconstructed.to_json(deterministic=True) == json_str


def test_deterministic_byte_identical_export(test_db: Path, tmp_path: Path):
    """Verify exporting the same unchanged run twice yields 100% byte-identical files."""
    run_id = "run-alpha-42"

    file1 = tmp_path / "export1.loupe.json"
    file2 = tmp_path / "export2.loupe.json"

    p1 = export_run(run_id, file1, db_path=test_db)
    p2 = export_run(run_id, file2, db_path=test_db)

    bytes1 = p1.read_bytes()
    bytes2 = p2.read_bytes()

    assert bytes1 == bytes2
    assert len(bytes1) > 0

    # Also test directory destination auto-naming
    dir_dest = tmp_path / "exports"
    dir_dest.mkdir()
    auto_file = export_run(run_id, dir_dest, db_path=test_db)
    assert auto_file.name == f"{run_id}.loupe.json"
    assert auto_file.read_bytes() == bytes1


def test_gzip_compression_and_transparent_import(test_db: Path, tmp_path: Path):
    """Verify gzip export (.loupe.json.gz) determinism and transparent loading."""
    run_id = "run-alpha-42"

    gz_file1 = tmp_path / "export1.loupe.json.gz"
    gz_file2 = tmp_path / "export2.loupe.json.gz"

    p_gz1 = export_run(run_id, gz_file1, compress=True, db_path=test_db)
    p_gz2 = export_run(run_id, gz_file2, compress=True, db_path=test_db)

    # Gzip output must be byte-identical thanks to mtime=0.0
    assert p_gz1.read_bytes() == p_gz2.read_bytes()

    # Load from gzip file path
    bundle_from_gz = load_run_bundle(p_gz1)
    assert bundle_from_gz.run_id == run_id
    assert len(bundle_from_gz.spans) == 2
    assert len(bundle_from_gz.checkpoints) == 2

    # Load from gzip raw bytes
    bundle_from_bytes = load_run_bundle(p_gz1.read_bytes())
    assert bundle_from_bytes.run_id == run_id
    assert len(bundle_from_bytes.spans) == 2

    # Load from uncompressed file path
    uncompressed_file = tmp_path / "export.loupe.json"
    export_run(run_id, uncompressed_file, compress=False, db_path=test_db)
    bundle_uncompressed = load_run_bundle(uncompressed_file)
    assert bundle_uncompressed.run_id == run_id

    # Verify RunBundle.from_file convenience classmethod
    loaded_via_classmethod = RunBundle.from_file(p_gz1)
    assert loaded_via_classmethod.run_id == run_id


def test_fastapi_export_endpoints(test_db: Path):
    """Verify FastAPI GET/POST /api/runs/{run_id}/export endpoint behaviors."""
    app = create_app(db_path=test_db)
    client = TestClient(app)
    run_id = "run-alpha-42"

    # 1. GET /api/runs/{run_id}/export (uncompressed)
    resp = client.get(f"/api/runs/{run_id}/export")
    assert resp.status_code == 200
    assert "application/json" in resp.headers["content-type"]
    assert f'filename="{run_id}.loupe.json"' in resp.headers["content-disposition"]

    bundle = RunBundle.model_validate_json(resp.text)
    assert bundle.run_id == run_id
    assert len(bundle.spans) == 2

    # 2. GET /api/runs/{run_id}/export?compress=true (gzipped)
    resp_gz = client.get(f"/api/runs/{run_id}/export?compress=true")
    assert resp_gz.status_code == 200
    assert "application/gzip" in resp_gz.headers["content-type"]
    assert f'filename="{run_id}.loupe.json.gz"' in resp_gz.headers["content-disposition"]

    bundle_gz = load_run_bundle(resp_gz.content)
    assert bundle_gz.run_id == run_id
    assert len(bundle_gz.checkpoints) == 2

    # 3. POST /api/runs/{run_id}/export
    resp_post = client.post(f"/api/runs/{run_id}/export")
    assert resp_post.status_code == 200
    bundle_post = RunBundle.model_validate_json(resp_post.text)
    assert bundle_post.run_id == run_id

    # 4. 404 for unknown/empty run
    resp_404 = client.get("/api/runs/non-existent-run-999/export")
    assert resp_404.status_code == 404
    assert "not found" in resp_404.json()["detail"].lower()
