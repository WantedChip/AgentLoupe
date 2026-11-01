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
    """Verify GET /health returns 200 with ok status and version info."""
    response = client.get("/health")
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
