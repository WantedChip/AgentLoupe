"""Comprehensive unit tests for AgentLoupe replay loader & import engine (v0.3.3).

Verifies:
1. Importing a RunBundle into a clean SQLite database (spans, events, checkpoints).
2. Idempotent repeated loading: importing the same bundle twice does not produce duplicate
   rows in spans, span_events, or checkpoints.
3. Marking replayed spans with `agentloupe.source = "replayed"` while preserving live spans.
4. FastAPI `POST /api/runs/import` endpoint handling:
   - multipart/form-data file upload of `.loupe.json`
   - multipart/form-data file upload of `.loupe.json.gz` (compressed)
   - raw JSON body payload
   - HTTP 400 validation on empty or corrupt payload
5. Database integrity and round-trip verification after import.
"""

from __future__ import annotations

import gzip
import io
import json
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from agentloupe._version import __version__
from agentloupe.replay.export import export_run, load_run_bundle
from agentloupe.replay.loader import import_run_bundle, parse_bundle
from agentloupe.replay.schema import (
    CheckpointRecordExport,
    RunBundle,
    RunMetadata,
    SpanEventRecordExport,
    SpanRecordExport,
)
from agentloupe.server.app import create_app
from agentloupe.storage.db import (
    get_checkpoints,
    get_connection,
    init_db,
)


def make_sample_bundle(run_id: str = "test-replay-run-1") -> RunBundle:
    """Create a sample valid RunBundle with spans, events, checkpoints, and metadata."""
    span1 = SpanRecordExport(
        trace_id="0123456789abcdef0123456789abcdef",
        span_id="aaaa111122223333",
        parent_span_id=None,
        name="root_agent",
        kind="INTERNAL",
        start_time=1_700_000_000_000_000_000,
        end_time=1_700_000_002_000_000_000,
        status="OK",
        status_message=None,
        resource={"service.name": "agentloupe"},
        attributes={"agentloupe.node.name": "supervisor", "gen_ai.system": "langgraph"},
        run_id=run_id,
        events=[
            SpanEventRecordExport(
                name="step_started",
                timestamp=1_700_000_000_100_000_000,
                attributes={"step": 1},
            ),
            SpanEventRecordExport(
                name="step_completed",
                timestamp=1_700_000_001_900_000_000,
                attributes={"step": 1, "status": "done"},
            ),
        ],
    )

    span2 = SpanRecordExport(
        trace_id="0123456789abcdef0123456789abcdef",
        span_id="bbbb222233334444",
        parent_span_id="aaaa111122223333",
        name="llm_call",
        kind="CLIENT",
        start_time=1_700_000_000_500_000_000,
        end_time=1_700_000_001_500_000_000,
        status="OK",
        status_message=None,
        resource={"service.name": "agentloupe"},
        attributes={
            "gen_ai.system": "openai",
            "gen_ai.request.model": "gpt-4o",
            "gen_ai.usage.input_tokens": 120,
            "gen_ai.usage.output_tokens": 45,
        },
        run_id=run_id,
        events=[],
    )

    cp1 = CheckpointRecordExport(
        checkpoint_id="cp-001",
        thread_id="th-999",
        run_id=run_id,
        parent_checkpoint_id=None,
        checkpoint_ns="",
        superstep_index=0,
        state_blob=json.dumps({"messages": ["hello"], "step": 0}),
        metadata_json=json.dumps({"source": "input"}),
        checkpoint_json=json.dumps({"v": 1}),
        created_at=1_700_000_000_050,
    )

    cp2 = CheckpointRecordExport(
        checkpoint_id="cp-002",
        thread_id="th-999",
        run_id=run_id,
        parent_checkpoint_id="cp-001",
        checkpoint_ns="",
        superstep_index=1,
        state_blob=json.dumps({"messages": ["hello", "agent response"], "step": 1}),
        metadata_json=json.dumps({"source": "loop"}),
        checkpoint_json=json.dumps({"v": 1}),
        created_at=1_700_000_001_950,
    )

    meta = RunMetadata(
        run_id=run_id,
        framework="langgraph",
        start_time=1_700_000_000_000_000_000,
        end_time=1_700_000_002_000_000_000,
        duration_ms=2000.0,
        total_spans=2,
        total_checkpoints=2,
        thread_id="th-999",
        agentloupe_version=__version__,
    )

    return RunBundle(
        format_version="1.0",
        run_id=run_id,
        exported_at="2026-11-01T15:00:00Z",
        spans=[span1, span2],
        checkpoints=[cp1, cp2],
        run_metadata=meta,
    )


def test_import_run_bundle_into_clean_db(tmp_path: Path):
    """Test importing a RunBundle into a fresh SQLite database."""
    db_path = tmp_path / "clean_traces.db"
    bundle = make_sample_bundle("clean-run-01")

    spans_imported, checkpoints_imported = import_run_bundle(
        bundle, db_path=db_path, mark_replayed=True
    )

    assert spans_imported == 2
    assert checkpoints_imported == 2

    conn = get_connection(db_path)
    try:
        # Verify spans exist and are tagged as replayed
        cursor = conn.cursor()
        cursor.execute("SELECT span_id, name, attributes_json, run_id FROM spans ORDER BY start_time ASC")
        rows = cursor.fetchall()
        assert len(rows) == 2
        assert rows[0]["span_id"] == "aaaa111122223333"
        assert rows[1]["span_id"] == "bbbb222233334444"

        attrs0 = json.loads(rows[0]["attributes_json"])
        attrs1 = json.loads(rows[1]["attributes_json"])
        assert attrs0.get("agentloupe.source") == "replayed"
        assert attrs1.get("agentloupe.source") == "replayed"
        assert rows[0]["run_id"] == "clean-run-01"

        # Verify span events
        cursor.execute("SELECT span_id, name, attributes_json FROM span_events ORDER BY timestamp ASC")
        ev_rows = cursor.fetchall()
        assert len(ev_rows) == 2
        assert ev_rows[0]["name"] == "step_started"
        assert ev_rows[1]["name"] == "step_completed"

        # Verify checkpoints
        cursor.execute("SELECT checkpoint_id, thread_id, run_id, state_blob FROM checkpoints ORDER BY superstep_index ASC")
        cp_rows = cursor.fetchall()
        assert len(cp_rows) == 2
        assert cp_rows[0]["checkpoint_id"] == "cp-001"
        assert json.loads(cp_rows[0]["state_blob"])["step"] == 0
        assert cp_rows[1]["checkpoint_id"] == "cp-002"
        assert json.loads(cp_rows[1]["state_blob"])["step"] == 1
    finally:
        conn.close()


def test_idempotent_repeated_bundle_import(tmp_path: Path):
    """Verify that importing the exact same bundle multiple times produces identical state without duplicates."""
    db_path = tmp_path / "idempotent_traces.db"
    bundle = make_sample_bundle("idempotent-run-02")

    # First load
    s1, c1 = import_run_bundle(bundle, db_path=db_path, mark_replayed=True)
    assert s1 == 2
    assert c1 == 2

    # Second load with identical bundle
    s2, c2 = import_run_bundle(bundle, db_path=db_path, mark_replayed=True)
    assert s2 == 2
    assert c2 == 2

    # Third load via JSON string
    json_str = bundle.to_json(deterministic=True)
    s3, c3 = import_run_bundle(json_str, db_path=db_path, mark_replayed=True)
    assert s3 == 2
    assert c3 == 2

    conn = get_connection(db_path)
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) as cnt FROM spans WHERE run_id = ?", ("idempotent-run-02",))
        assert cursor.fetchone()["cnt"] == 2

        cursor.execute("SELECT COUNT(*) as cnt FROM span_events")
        assert cursor.fetchone()["cnt"] == 2

        cursor.execute("SELECT COUNT(*) as cnt FROM checkpoints WHERE run_id = ?", ("idempotent-run-02",))
        assert cursor.fetchone()["cnt"] == 2
    finally:
        conn.close()


def test_preserve_live_spans_on_import(tmp_path: Path):
    """Ensure that importing a replayed run preserves live spans from other runs without alteration."""
    db_path = tmp_path / "mixed_traces.db"
    init_db(db_path)

    # Insert a live span
    conn = get_connection(db_path)
    with conn:
        conn.execute(
            """
            INSERT INTO spans (
                trace_id, span_id, name, kind, start_time, end_time, status,
                resource_json, attributes_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "live-trace-1",
                "live-span-1",
                "live_agent_node",
                "INTERNAL",
                1_600_000_000_000_000_000,
                1_600_000_001_000_000_000,
                "OK",
                "{}",
                json.dumps({"agentloupe.run_id": "live-run-1"}),
            ),
        )
    conn.close()

    # Import replayed run bundle
    bundle = make_sample_bundle("replayed-run-1")
    import_run_bundle(bundle, db_path=db_path, mark_replayed=True)

    conn = get_connection(db_path)
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT span_id, attributes_json, run_id FROM spans ORDER BY start_time ASC")
        rows = cursor.fetchall()
        assert len(rows) == 3

        # Live span retains its original attributes without source='replayed'
        live_attrs = json.loads(rows[0]["attributes_json"])
        assert rows[0]["span_id"] == "live-span-1"
        assert rows[0]["run_id"] == "live-run-1"
        assert live_attrs.get("agentloupe.source") is None

        # Replayed spans have agentloupe.source == "replayed"
        replayed_attrs = json.loads(rows[1]["attributes_json"])
        assert replayed_attrs.get("agentloupe.source") == "replayed"
        assert rows[1]["run_id"] == "replayed-run-1"
    finally:
        conn.close()


def test_api_import_endpoint_loupe_json(tmp_path: Path):
    """Test POST /api/runs/import with uncompressed .loupe.json upload."""
    db_path = tmp_path / "api_test.db"
    app = create_app(db_path=db_path)
    client = TestClient(app)

    bundle = make_sample_bundle("api-run-json")
    json_bytes = bundle.to_json(deterministic=True).encode("utf-8")

    # Send as multipart file upload
    response = client.post(
        "/api/runs/import",
        files={"file": ("test.loupe.json", io.BytesIO(json_bytes), "application/json")},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["run_id"] == "api-run-json"
    assert data["spans_imported"] == 2
    assert data["checkpoints_imported"] == 2
    assert data["source"] == "replayed"
    assert len(data["spans"]) == 2

    # Verify spans in database
    conn = get_connection(db_path)
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) as cnt FROM spans WHERE run_id = ?", ("api-run-json",))
        assert cursor.fetchone()["cnt"] == 2
    finally:
        conn.close()


def test_api_import_endpoint_gzipped_bundle(tmp_path: Path):
    """Test POST /api/runs/import with gzip-compressed .loupe.json.gz upload."""
    db_path = tmp_path / "api_test_gz.db"
    app = create_app(db_path=db_path)
    client = TestClient(app)

    bundle = make_sample_bundle("api-run-gz")
    json_bytes = bundle.to_json(deterministic=True).encode("utf-8")
    gz_bytes = gzip.compress(json_bytes, mtime=0.0)

    # Send as multipart file upload
    response = client.post(
        "/api/runs/import",
        files={"file": ("test.loupe.json.gz", io.BytesIO(gz_bytes), "application/gzip")},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["run_id"] == "api-run-gz"
    assert data["spans_imported"] == 2
    assert data["checkpoints_imported"] == 2
    assert data["source"] == "replayed"

    # Also test sending raw bytes payload with Content-Type application/octet-stream
    response_raw = client.post(
        "/api/runs/import",
        content=gz_bytes,
        headers={"Content-Type": "application/octet-stream"},
    )
    assert response_raw.status_code == 200
    assert response_raw.json()["success"] is True


def test_api_import_endpoint_bad_payload(tmp_path: Path):
    """Test POST /api/runs/import with empty and malformed payloads."""
    db_path = tmp_path / "api_test_err.db"
    app = create_app(db_path=db_path)
    client = TestClient(app)

    # Empty payload
    res_empty = client.post("/api/runs/import", content=b"")
    assert res_empty.status_code == 400

    # Malformed JSON
    res_bad = client.post(
        "/api/runs/import",
        content=b"not valid json at all",
        headers={"Content-Type": "application/json"},
    )
    assert res_bad.status_code == 400
    assert "Invalid run bundle" in res_bad.json()["detail"]
