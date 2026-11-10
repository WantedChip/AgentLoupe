"""Tests for AgentLoupe FastAPI local server application and OTLP ingestion."""

from __future__ import annotations

import gzip
import json
from pathlib import Path
import sqlite3
import time

import pytest
from starlette.testclient import TestClient
from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest
from opentelemetry.proto.common.v1.common_pb2 import AnyValue
from opentelemetry.proto.trace.v1.trace_pb2 import Span, Status

from agentloupe._version import __version__
from agentloupe.server.app import MAX_PAYLOAD_SIZE, create_app
from agentloupe.storage.db import get_connection


@pytest.fixture
def temp_db(tmp_path: Path) -> Path:
    """Fixture providing a temporary SQLite database path."""
    return tmp_path / "server_test.db"


@pytest.fixture
def client(temp_db: Path) -> TestClient:
    """Fixture providing a TestClient bound to a fresh app instance."""
    app = create_app(db_path=temp_db, idle_timeout=0)
    with TestClient(app) as test_client:
        yield test_client


def test_health_endpoint(client: TestClient, temp_db: Path) -> None:
    """Verify GET /health and /api/health return 200 with ok status and version info."""
    for path in ("/health", "/api/health"):
        response = client.get(path)
        assert response.status_code == 200

        data = response.json()
        assert data["status"] == "ok"
        assert data["version"] == __version__
        assert "pid" in data
        assert data["pid"] > 0
        assert "uptime_seconds" in data
        assert data["uptime_seconds"] >= 0
        assert data["db_path"] == str(temp_db.resolve())


def test_post_traces_otlp_json(client: TestClient, temp_db: Path) -> None:
    """Verify POST /v1/traces ingests standard OTLP JSON into SQLite storage."""
    trace_id = "4bf92f3577b34da6a3ce929d0e0e4736"
    span_id = "00f067aa0ba902b7"

    payload = {
        "resourceSpans": [
            {
                "resource": {
                    "attributes": [
                        {"key": "service.name", "value": {"stringValue": "json-test-agent"}},
                        {"key": "service.version", "value": {"stringValue": "1.0.0"}},
                    ]
                },
                "scopeSpans": [
                    {
                        "scope": {"name": "test-scope"},
                        "spans": [
                            {
                                "traceId": trace_id,
                                "spanId": span_id,
                                "parentSpanId": "",
                                "name": "json_span_root",
                                "kind": 1,
                                "startTimeUnixNano": "1700000000000000000",
                                "endTimeUnixNano": "1700000001000000000",
                                "attributes": [
                                    {"key": "gen_ai.request.model", "value": {"stringValue": "gpt-4o"}},
                                    {"key": "gen_ai.operation.name", "value": {"stringValue": "chat"}},
                                    {"key": "gen_ai.system", "value": {"stringValue": "openai"}},
                                    {"key": "agentloupe.run_id", "value": {"stringValue": "run-json-999"}},
                                ],
                                "events": [
                                    {
                                        "timeUnixNano": "1700000000500000000",
                                        "name": "gen_ai.content.first_chunk",
                                        "attributes": [{"key": "ttft_ms", "value": {"intValue": 180}}],
                                    }
                                ],
                                "status": {"code": 1, "message": "All good"},
                            }
                        ],
                    }
                ],
            }
        ]
    }

    response = client.post(
        "/v1/traces",
        json=payload,
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 200

    # Query SQLite database to verify row insertion and virtual columns
    conn = get_connection(temp_db)
    row = conn.execute(
        """
        SELECT trace_id, span_id, name, kind, status, status_message,
               gen_ai_model, gen_ai_operation_name, gen_ai_system, run_id,
               resource_json, attributes_json
        FROM spans WHERE span_id = ?
        """,
        (span_id,),
    ).fetchone()

    event_row = conn.execute(
        "SELECT span_id, name, timestamp, attributes_json FROM span_events WHERE span_id = ?",
        (span_id,),
    ).fetchone()
    conn.close()

    assert row is not None
    assert row["trace_id"] == trace_id
    assert row["span_id"] == span_id
    assert row["name"] == "json_span_root"
    assert row["kind"] == "INTERNAL"
    assert row["status"] == "OK"
    assert row["status_message"] == "All good"
    assert row["gen_ai_model"] == "gpt-4o"
    assert row["gen_ai_operation_name"] == "chat"
    assert row["gen_ai_system"] == "openai"
    assert row["run_id"] == "run-json-999"

    res_dict = json.loads(row["resource_json"])
    assert res_dict["service.name"] == "json-test-agent"

    attrs_dict = json.loads(row["attributes_json"])
    assert attrs_dict["gen_ai.request.model"] == "gpt-4o"

    assert event_row is not None
    assert event_row["name"] == "gen_ai.content.first_chunk"
    ev_attrs = json.loads(event_row["attributes_json"])
    assert ev_attrs["ttft_ms"] == 180


def test_post_traces_otlp_protobuf(client: TestClient, temp_db: Path) -> None:
    """Verify POST /v1/traces ingests binary OTLP Protobuf format correctly."""
    trace_bytes = bytes.fromhex("aabbccddeeff00112233445566778899")
    span_bytes = bytes.fromhex("1122334455667788")
    parent_bytes = bytes.fromhex("9988776655443322")

    req = ExportTraceServiceRequest()
    rs = req.resource_spans.add()
    rs.resource.attributes.add(key="service.name", value=AnyValue(string_value="proto-agent"))

    ss = rs.scope_spans.add()
    ss.scope.name = "agentloupe.test"
    sp = ss.spans.add()
    sp.trace_id = trace_bytes
    sp.span_id = span_bytes
    sp.parent_span_id = parent_bytes
    sp.name = "llm_completion"
    sp.kind = Span.SPAN_KIND_CLIENT
    sp.start_time_unix_nano = 1710000000000000000
    sp.end_time_unix_nano = 1710000002000000000
    sp.status.code = Status.STATUS_CODE_ERROR
    sp.status.message = "Overloaded"

    sp.attributes.add(key="gen_ai.request.model", value=AnyValue(string_value="claude-3-opus"))
    sp.attributes.add(key="gen_ai.system", value=AnyValue(string_value="anthropic"))
    sp.attributes.add(key="prompt_tokens", value=AnyValue(int_value=250))

    ev = sp.events.add()
    ev.name = "error_event"
    ev.time_unix_nano = 1710000001500000000
    ev.attributes.add(key="error_code", value=AnyValue(int_value=503))

    pb_data = req.SerializeToString()

    response = client.post(
        "/v1/traces",
        content=pb_data,
        headers={"Content-Type": "application/x-protobuf"},
    )
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/x-protobuf"

    conn = get_connection(temp_db)
    row = conn.execute(
        """
        SELECT trace_id, span_id, parent_span_id, name, kind, status, status_message,
               gen_ai_model, gen_ai_system, attributes_json
        FROM spans WHERE span_id = ?
        """,
        (span_bytes.hex(),),
    ).fetchone()

    ev_row = conn.execute(
        "SELECT name, attributes_json FROM span_events WHERE span_id = ?",
        (span_bytes.hex(),),
    ).fetchone()
    conn.close()

    assert row is not None
    assert row["trace_id"] == trace_bytes.hex()
    assert row["span_id"] == span_bytes.hex()
    assert row["parent_span_id"] == parent_bytes.hex()
    assert row["name"] == "llm_completion"
    assert row["kind"] == "CLIENT"
    assert row["status"] == "ERROR"
    assert row["status_message"] == "Overloaded"
    assert row["gen_ai_model"] == "claude-3-opus"
    assert row["gen_ai_system"] == "anthropic"

    attrs = json.loads(row["attributes_json"])
    assert attrs["prompt_tokens"] == 250

    assert ev_row is not None
    assert ev_row["name"] == "error_event"
    ev_attrs = json.loads(ev_row["attributes_json"])
    assert ev_attrs["error_code"] == 503


def test_post_traces_gzip_compression(client: TestClient, temp_db: Path) -> None:
    """Verify gzip compressed OTLP request is automatically decompressed and ingested."""
    trace_id = "0102030405060708090a0b0c0d0e0f10"
    span_id = "0102030405060708"

    payload = {
        "resourceSpans": [
            {
                "scopeSpans": [
                    {
                        "spans": [
                            {
                                "traceId": trace_id,
                                "spanId": span_id,
                                "name": "gzipped_span",
                                "startTimeUnixNano": "1720000000000000000",
                                "attributes": [
                                    {"key": "compressed", "value": {"boolValue": True}}
                                ],
                            }
                        ]
                    }
                ]
            }
        ]
    }

    raw_json = json.dumps(payload).encode("utf-8")
    compressed = gzip.compress(raw_json)

    response = client.post(
        "/v1/traces",
        content=compressed,
        headers={
            "Content-Type": "application/json",
            "Content-Encoding": "gzip",
        },
    )
    assert response.status_code == 200

    conn = get_connection(temp_db)
    row = conn.execute("SELECT name, attributes_json FROM spans WHERE span_id = ?", (span_id,)).fetchone()
    conn.close()

    assert row is not None
    assert row["name"] == "gzipped_span"
    attrs = json.loads(row["attributes_json"])
    assert attrs["compressed"] is True


def test_payload_truncation_guard(client: TestClient, temp_db: Path) -> None:
    """Verify string attributes exceeding 64 KB are automatically truncated."""
    span_id = "beefbeefcafe0001"
    huge_string = "A" * (MAX_PAYLOAD_SIZE + 500)

    payload = {
        "spans": [
            {
                "traceId": "00000000000000000000000000000001",
                "spanId": span_id,
                "name": "large_payload_span",
                "startTimeUnixNano": "1700000000000000000",
                "attributes": {
                    "gen_ai.prompt": huge_string,
                    "normal_key": "short",
                },
            }
        ]
    }

    response = client.post("/v1/traces", json=payload)
    assert response.status_code == 200

    conn = get_connection(temp_db)
    row = conn.execute("SELECT attributes_json FROM spans WHERE span_id = ?", (span_id,)).fetchone()
    conn.close()

    assert row is not None
    attrs = json.loads(row["attributes_json"])
    assert attrs["normal_key"] == "short"
    assert attrs["gen_ai.prompt"].endswith("... [TRUNCATED]")
    assert len(attrs["gen_ai.prompt"]) < len(huge_string)


def test_idle_activity_tracking(client: TestClient) -> None:
    """Verify receiving traces updates server last_activity timestamp."""
    health_before = client.get("/health").json()
    time.sleep(0.05)

    client.post("/v1/traces", json={"spans": []})

    health_after = client.get("/health").json()
    assert health_after["last_activity"] > health_before["last_activity"]


def test_invalid_payload_error(client: TestClient) -> None:
    """Verify malformed payload returns 400 Bad Request."""
    response = client.post(
        "/v1/traces",
        content=b"this is not valid protobuf or json",
        headers={"Content-Type": "application/x-protobuf"},
    )
    assert response.status_code == 400


def test_rationales_and_span_details_endpoints(client: TestClient, temp_db: Path) -> None:
    """Verify GET /api/runs/{run_id}/rationales and GET /api/spans/{span_id}/details endpoints."""
    from agentloupe.storage.db import (
        AnomalyFlagRecord,
        DecisionRationaleRecord,
        insert_anomaly_flag,
        insert_decision_rationale,
    )

    # 1. 404 for unknown span
    res404 = client.get("/api/spans/nonexistent_span_id/details")
    assert res404.status_code == 404

    # 2. Ingest a span with rationale and anomaly flag
    trace_id = "test_trace_123"
    span_id = "test_span_456"
    run_id = "test_run_789"

    # Insert raw span row into DB
    conn = get_connection(temp_db)
    now_ms = int(time.time() * 1000)
    conn.execute(
        """
        INSERT INTO spans (
            trace_id, span_id, parent_span_id, name, kind,
            start_time, end_time, status, status_message,
            resource_json, attributes_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
        """,
        (
            trace_id,
            span_id,
            None,
            "router_node",
            "INTERNAL",
            now_ms,
            now_ms + 150,
            "OK",
            None,
            json.dumps({"service.name": "agentloupe"}),
            json.dumps({
                "agentloupe.run_id": run_id,
                "agentloupe.node.name": "router_node",
                "agentloupe.decision.reason": "Query requires urgent human specialist routing",
                "agentloupe.decision.selected_edge": "escalate",
                "agentloupe.decision.confidence": 0.95,
            }),
        ),
    )
    conn.commit()
    conn.close()

    # Insert decision rationale
    insert_decision_rationale(
        DecisionRationaleRecord(
            span_id=span_id,
            run_id=run_id,
            node_name="router_node",
            selected_edge="escalate",
            reason="Query requires urgent human specialist routing",
            confidence=0.95,
            created_at=now_ms,
        ),
        db_path=temp_db,
    )

    # Insert anomaly flag
    insert_anomaly_flag(
        AnomalyFlagRecord(
            id=f"flag_{span_id}_spike",
            run_id=run_id,
            span_id=span_id,
            node_id="router_node",
            flag_type="spike_latency",
            severity="warning",
            detail_text="Latency spike on router_node: 150ms is 3.2σ above baseline",
            metric_value=150.0,
            threshold_value=120.0,
            created_at=now_ms,
        ),
        db_path=temp_db,
    )

    # Query GET /api/runs/{run_id}/rationales
    res_rationales = client.get(f"/api/runs/{run_id}/rationales")
    assert res_rationales.status_code == 200
    rationales = res_rationales.json()
    assert len(rationales) == 1
    assert rationales[0]["span_id"] == span_id
    assert rationales[0]["selected_edge"] == "escalate"
    assert rationales[0]["reason"] == "Query requires urgent human specialist routing"
    assert rationales[0]["confidence"] == 0.95

    # Query GET /api/spans/{span_id}/details
    res_details = client.get(f"/api/spans/{span_id}/details")
    assert res_details.status_code == 200
    details = res_details.json()
    assert details["span_id"] == span_id
    assert details["name"] == "router_node"
    assert details["rationale"] is not None
    assert details["rationale"]["selected_edge"] == "escalate"
    assert len(details["anomalies"]) == 1
    assert details["anomalies"][0]["flag_type"] == "spike_latency"
    assert details["anomalies"][0]["severity"] == "warning"

    # Also verify alias /api/spans/{span_id}
    res_alias = client.get(f"/api/spans/{span_id}")
    assert res_alias.status_code == 200
    assert res_alias.json()["span_id"] == span_id


def test_list_spans_empty(client: TestClient) -> None:
    """Verify GET /api/spans on empty database returns empty spans list and null next_cursor."""
    res = client.get("/api/spans")
    assert res.status_code == 200
    data = res.json()
    assert data["spans"] == []
    assert data["next_cursor"] is None
    assert data["has_more"] is False


def test_list_spans_cursor_pagination_and_ordering(client: TestClient, temp_db: Path) -> None:
    """Verify GET /api/spans supports keyset cursor pagination, deterministic ordering, and event attachments."""
    conn = get_connection(temp_db)
    trace_id = "trace_cursor_test_001"

    # Insert 5 spans: span1 (t=1000), span2 (t=1000, tie-break by span_id), span3 (t=2000), span4 (t=3000), span5 (t=3000)
    spans_to_insert = [
        ("span_b", "node_b", 1000, 1050),
        ("span_a", "node_a", 1000, 1080),
        ("span_c", "node_c", 2000, 2100),
        ("span_e", "node_e", 3000, 3100),
        ("span_d", "node_d", 3000, 3050),
    ]
    for sid, name, start_t, end_t in spans_to_insert:
        conn.execute(
            """
            INSERT INTO spans (
                trace_id, span_id, parent_span_id, name, kind,
                start_time, end_time, status, status_message,
                resource_json, attributes_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                trace_id,
                sid,
                None,
                name,
                "INTERNAL",
                start_t,
                end_t,
                "OK",
                "",
                json.dumps({"service.name": "test-svc"}),
                json.dumps({"test.id": sid}),
            ),
        )

    # Attach an event to span_c
    conn.execute(
        """
        INSERT INTO span_events (span_id, name, timestamp, attributes_json)
        VALUES (?, ?, ?, ?);
        """,
        ("span_c", "chunk_received", 2050, json.dumps({"bytes": 64})),
    )
    conn.commit()
    conn.close()

    # Page 1: limit=2
    res1 = client.get("/api/spans?limit=2")
    assert res1.status_code == 200
    data1 = res1.json()
    assert len(data1["spans"]) == 2
    assert data1["has_more"] is True
    # In deterministic sort (start_time ASC, span_id ASC):
    # (1000, "span_a") comes before (1000, "span_b")
    assert data1["spans"][0]["span_id"] == "span_a"
    assert data1["spans"][1]["span_id"] == "span_b"
    cursor1 = data1["next_cursor"]
    assert cursor1 is not None

    # Page 2: since_cursor=cursor1, limit=2
    res2 = client.get(f"/api/spans?since_cursor={cursor1}&limit=2")
    assert res2.status_code == 200
    data2 = res2.json()
    assert len(data2["spans"]) == 2
    assert data2["has_more"] is True
    # (2000, "span_c"), then (3000, "span_d")
    assert data2["spans"][0]["span_id"] == "span_c"
    assert data2["spans"][0]["events"] == [
        {"name": "chunk_received", "timestamp": 2050, "attributes": {"bytes": 64}}
    ]
    assert data2["spans"][1]["span_id"] == "span_d"
    cursor2 = data2["next_cursor"]
    assert cursor2 is not None

    # Page 3: since_cursor=cursor2, limit=2
    res3 = client.get(f"/api/spans?since_cursor={cursor2}&limit=2")
    assert res3.status_code == 200
    data3 = res3.json()
    assert len(data3["spans"]) == 1
    assert data3["has_more"] is False
    assert data3["spans"][0]["span_id"] == "span_e"
    cursor3 = data3["next_cursor"]
    assert cursor3 is not None

    # Page 4: since_cursor=cursor3, limit=2 (no more spans)
    res4 = client.get(f"/api/spans?since_cursor={cursor3}&limit=2")
    assert res4.status_code == 200
    data4 = res4.json()
    assert len(data4["spans"]) == 0
    assert data4["has_more"] is False
    assert data4["next_cursor"] is None

    # Test since_time filtering
    res_time = client.get("/api/spans?since_time=2000")
    assert res_time.status_code == 200
    data_time = res_time.json()
    assert len(data_time["spans"]) == 3
    assert [s["span_id"] for s in data_time["spans"]] == ["span_c", "span_d", "span_e"]


