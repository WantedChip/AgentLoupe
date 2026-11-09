"""Tests for AgentLoupe WebSocket streaming endpoint and live span broadcasting."""

import json
from pathlib import Path
import time
from typing import Any

from fastapi.testclient import TestClient
import pytest

from agentloupe._version import __version__
from agentloupe.server.app import create_app
from agentloupe.server.ws import ConnectionManager, get_recent_spans
from agentloupe.storage.db import get_connection, init_db


@pytest.fixture
def temp_db_path(tmp_path: Path) -> Path:
    """Fixture providing an isolated SQLite database path."""
    db_file = tmp_path / "test_traces.db"
    init_db(db_file)
    return db_file


@pytest.fixture
def test_app(temp_db_path: Path):
    """Fixture creating a FastAPI application bound to the temporary database."""
    return create_app(db_path=temp_db_path, idle_timeout=0)


def _seed_span(
    db_path: Path,
    trace_id: str = "4bf92f3577b34da6a3ce929d0e0e4736",
    span_id: str = "00f067aa0ba902b7",
    name: str = "test_operation",
    run_id: str | None = None,
) -> None:
    """Helper to insert a test span directly into SQLite."""
    conn = get_connection(db_path)
    with conn:
        conn.execute(
            """
            INSERT INTO spans (
                trace_id, span_id, parent_span_id, name, kind,
                start_time, end_time, status, status_message,
                resource_json, attributes_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                trace_id,
                span_id,
                None,
                name,
                "INTERNAL",
                1_000_000_000,
                1_500_000_000,
                "OK",
                None,
                json.dumps({"service.name": "test_service"}),
                json.dumps({"gen_ai.system": "test", "agentloupe.run_id": run_id or trace_id}),
            ),
        )
        conn.execute(
            """
            INSERT INTO span_events (span_id, name, timestamp, attributes_json)
            VALUES (?, ?, ?, ?)
            """,
            (
                span_id,
                "gen_ai.content.first_chunk",
                1_100_000_000,
                json.dumps({"agentloupe.ttft_ms": 100.0}),
            ),
        )


def test_ws_handshake_and_empty_backlog(test_app: Any):
    """Test WebSocket connection receives hello handshake followed by empty backlog."""
    client = TestClient(test_app)

    for endpoint in ("/ws/stream", "/ws/traces"):
        with client.websocket_connect(endpoint) as websocket:
            # 1. Handshake hello
            msg1 = websocket.receive_json()
            assert msg1["type"] == "hello"
            assert msg1["version"] == __version__

            # 2. Backlog
            msg2 = websocket.receive_json()
            assert msg2["type"] == "backlog"
            assert msg2["data"] == []


def test_ws_backlog_delivery_with_spans_and_events(test_app: Any, temp_db_path: Path):
    """Test that connecting clients receive historical spans and events in backlog."""
    _seed_span(temp_db_path, trace_id="11111111111111112222222222222222", span_id="3333333344444444", name="agent_step_1", run_id="run-123")
    _seed_span(temp_db_path, trace_id="11111111111111112222222222222222", span_id="5555555566666666", name="agent_step_2", run_id="run-123")

    client = TestClient(test_app)
    with client.websocket_connect("/ws/stream") as websocket:
        msg1 = websocket.receive_json()
        assert msg1["type"] == "hello"

        msg2 = websocket.receive_json()
        assert msg2["type"] == "backlog"
        spans = msg2["data"]
        assert len(spans) == 2
        assert spans[0]["name"] == "agent_step_1"
        assert spans[0]["run_id"] == "run-123"
        assert len(spans[0]["events"]) == 1
        assert spans[0]["events"][0]["name"] == "gen_ai.content.first_chunk"
        assert spans[1]["name"] == "agent_step_2"


def test_ws_live_broadcast_on_trace_ingestion(test_app: Any):
    """Test that spans ingested via POST /v1/traces are broadcast to connected WebSockets."""
    client = TestClient(test_app)

    with client.websocket_connect("/ws/stream") as websocket:
        # Discard handshake and backlog
        assert websocket.receive_json()["type"] == "hello"
        assert websocket.receive_json()["type"] == "backlog"

        # Ingest a span via POST /v1/traces
        otlp_payload = {
            "resourceSpans": [
                {
                    "resource": {
                        "attributes": [{"key": "service.name", "value": {"stringValue": "agent_svc"}}]
                    },
                    "scopeSpans": [
                        {
                            "spans": [
                                {
                                    "traceId": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
                                    "spanId": "bbbbbbbbbbbbbbbb",
                                    "name": "chat_completion",
                                    "kind": 1,
                                    "startTimeUnixNano": 1000,
                                    "endTimeUnixNano": 2000,
                                    "status": {"code": 1},
                                    "attributes": [
                                        {"key": "gen_ai.request.model", "value": {"stringValue": "gpt-4o"}},
                                        {"key": "agentloupe.run_id", "value": {"stringValue": "run-abc"}},
                                    ],
                                }
                            ]
                        }
                    ],
                }
            ]
        }

        resp = client.post("/v1/traces", json=otlp_payload)
        assert resp.status_code == 200

        # WebSocket should receive live span broadcast
        broadcast_msg = websocket.receive_json()
        assert broadcast_msg["type"] == "span"
        data = broadcast_msg["data"]
        assert data["trace_id"] == "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
        assert data["span_id"] == "bbbbbbbbbbbbbbbb"
        assert data["name"] == "chat_completion"
        assert data["run_id"] == "run-abc"
        assert data["attributes"]["gen_ai.request.model"] == "gpt-4o"


def test_ws_multiple_clients_fanout(test_app: Any):
    """Test that multiple connected clients all receive the broadcasted live spans."""
    client = TestClient(test_app)

    with client.websocket_connect("/ws/stream") as ws1:
        assert ws1.receive_json()["type"] == "hello"
        assert ws1.receive_json()["type"] == "backlog"

        with client.websocket_connect("/ws/stream") as ws2:
            assert ws2.receive_json()["type"] == "hello"
            assert ws2.receive_json()["type"] == "backlog"

            # Ingest trace
            otlp_payload = {
                "spans": [
                    {
                        "trace_id": "cccccccccccccccccccccccccccccccc",
                        "span_id": "dddddddddddddddd",
                        "name": "fanout_test",
                        "start_time": 5000,
                        "end_time": 6000,
                    }
                ]
            }

            resp = client.post("/v1/traces", json=otlp_payload)
            assert resp.status_code == 200

            # Both clients receive the span
            msg1 = ws1.receive_json()
            msg2 = ws2.receive_json()

            assert msg1["type"] == "span"
            assert msg2["type"] == "span"
            assert msg1["data"]["span_id"] == "dddddddddddddddd"
            assert msg2["data"]["span_id"] == "dddddddddddddddd"
            assert msg1["data"]["run_id"] == "cccccccccccccccccccccccccccccccc"


def test_ws_ping_pong_and_disconnect(test_app: Any):
    """Test that ping message returns pong and disconnect cleans up connection registry."""
    state = test_app.state.server_state
    manager: ConnectionManager = state.connection_manager

    assert manager.active_count() == 0
    client = TestClient(test_app)

    with client.websocket_connect("/ws/stream") as websocket:
        assert manager.active_count() == 1
        websocket.receive_json()  # hello
        websocket.receive_json()  # backlog

        websocket.send_json({"type": "ping"})
        pong = websocket.receive_json()
        assert pong == {"type": "pong"}

    # After exiting context manager, client is disconnected
    assert manager.active_count() == 0


def test_get_recent_spans_limit_and_fallback():
    """Test get_recent_spans returns gracefully on missing or empty database."""
    res = get_recent_spans(None)
    assert isinstance(res, list)

    res_missing = get_recent_spans("/non/existent/path/db.sqlite")
    assert res_missing == []


def test_static_ui_mount(test_app: Any):
    """Test that built UI in ui/dist is mounted and served at /."""
    client = TestClient(test_app)
    resp = client.get("/")
    assert resp.status_code == 200
    assert "AgentLoupe" in resp.text

