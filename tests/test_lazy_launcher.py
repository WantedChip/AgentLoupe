"""Tests for lazy-starting local server launcher and lifecycle management."""

from __future__ import annotations

import concurrent.futures
import json
from pathlib import Path
import sqlite3
import time

import pytest
from opentelemetry.trace import StatusCode, format_span_id, format_trace_id

from agentloupe._version import __version__
from agentloupe.otel.provider import create_tracer_provider
from agentloupe.otel.semconv import GEN_AI_REQUEST_MODEL
from agentloupe.server.launcher import (
    check_health,
    ensure_server_running,
    get_lock_path,
    get_running_server_info,
    is_process_alive,
    is_server_running,
    read_lock,
    stop_server,
)
from agentloupe.storage.db import get_connection


@pytest.fixture
def temp_db(tmp_path: Path) -> Path:
    """Fixture providing an isolated database path and guaranteeing server cleanup."""
    db_path = tmp_path / "launcher_test" / "traces.db"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        yield db_path
    finally:
        stop_server(db_path=db_path)


def test_lazy_server_spawn_and_health(temp_db: Path) -> None:
    """Verify ensure_server_running spawns detached server, records lockfile, and answers /health."""
    lock_path = get_lock_path(temp_db)
    assert not lock_path.exists()

    port, base_url = ensure_server_running(db_path=temp_db, timeout=10.0)
    assert port > 0
    assert base_url == f"http://127.0.0.1:{port}"
    assert check_health(port)

    # Check lockfile contents
    assert lock_path.exists()
    lock_data = read_lock(lock_path)
    assert lock_data is not None
    assert lock_data["port"] == port
    assert lock_data["pid"] > 0
    assert is_process_alive(lock_data["pid"])
    assert "started_at" in lock_data

    # Check info helper
    info = get_running_server_info(temp_db)
    assert info is not None
    assert info["port"] == port
    assert info["pid"] == lock_data["pid"]
    assert info["base_url"] == base_url


def test_lazy_server_reuse_no_duplicate_spawn(temp_db: Path) -> None:
    """Verify subsequent ensure_server_running calls reuse the existing server without spawning extra processes."""
    port1, url1 = ensure_server_running(db_path=temp_db, timeout=10.0)
    lock1 = read_lock(get_lock_path(temp_db))
    assert lock1 is not None

    port2, url2 = ensure_server_running(db_path=temp_db, timeout=10.0)
    lock2 = read_lock(get_lock_path(temp_db))
    assert lock2 is not None

    assert port1 == port2
    assert url1 == url2
    assert lock1["pid"] == lock2["pid"]


def test_lazy_server_respawn_after_kill(temp_db: Path) -> None:
    """Verify that if the server is stopped or killed, next call respawns a new server."""
    port1, _ = ensure_server_running(db_path=temp_db, timeout=10.0)
    lock1 = read_lock(get_lock_path(temp_db))
    assert lock1 is not None
    old_pid = lock1["pid"]

    # Terminate server
    stopped = stop_server(db_path=temp_db)
    assert stopped is True
    assert not is_server_running(db_path=temp_db)

    # Next call should respawn
    port2, _ = ensure_server_running(db_path=temp_db, timeout=10.0)
    lock2 = read_lock(get_lock_path(temp_db))
    assert lock2 is not None
    new_pid = lock2["pid"]

    assert check_health(port2)
    assert new_pid != old_pid


def test_concurrent_ensure_server_running(temp_db: Path) -> None:
    """Simulate concurrent client callers; assert only one server process is spawned."""
    results: list[tuple[int, str]] = []

    def caller() -> tuple[int, str]:
        return ensure_server_running(db_path=temp_db, timeout=15.0)

    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
        futures = [executor.submit(caller) for _ in range(3)]
        for f in concurrent.futures.as_completed(futures):
            results.append(f.result())

    # All three callers must agree on the identical port and URL
    assert len(results) == 3
    first_port, first_url = results[0]
    assert all(p == first_port for p, _ in results)
    assert all(u == first_url for _, u in results)


def test_tracer_provider_lazy_end_to_end(temp_db: Path) -> None:
    """Verify emitting spans through TracerProvider transparently starts server and persists to SQLite."""
    provider = create_tracer_provider(db_path=temp_db, use_server=True)
    tracer = provider.get_tracer("e2e-lazy-tracer")

    with tracer.start_as_current_span("parent_workload") as parent:
        parent.set_attribute(GEN_AI_REQUEST_MODEL, "gpt-4o-mini")
        parent.set_attribute("agentloupe.run_id", "run-lazy-e2e")
        parent_id = format_span_id(parent.get_span_context().span_id)

        with tracer.start_as_current_span("child_call") as child:
            child.set_attribute("custom_param", "nested_val")
            child.add_event("token_batch", {"count": 50})
            child_id = format_span_id(child.get_span_context().span_id)

    provider.force_flush()
    provider.shutdown()

    # Query SQLite database to confirm spans arrived over HTTP
    conn = get_connection(temp_db)
    rows = conn.execute(
        "SELECT span_id, parent_span_id, name, gen_ai_model, run_id FROM spans ORDER BY start_time ASC"
    ).fetchall()

    event_row = conn.execute(
        "SELECT span_id, name, attributes_json FROM span_events WHERE span_id = ?",
        (child_id,),
    ).fetchone()
    conn.close()

    assert len(rows) == 2
    row_map = {r["span_id"]: r for r in rows}

    assert row_map[parent_id]["name"] == "parent_workload"
    assert row_map[parent_id]["parent_span_id"] is None
    assert row_map[parent_id]["gen_ai_model"] == "gpt-4o-mini"
    assert row_map[parent_id]["run_id"] == "run-lazy-e2e"

    assert row_map[child_id]["name"] == "child_call"
    assert row_map[child_id]["parent_span_id"] == parent_id

    assert event_row is not None
    assert event_row["name"] == "token_batch"
    ev_attrs = json.loads(event_row["attributes_json"])
    assert ev_attrs["count"] == 50
