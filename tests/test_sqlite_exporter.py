"""Tests for SQLiteSpanExporter and OTel storage foundation.

Satisfies all Definition of Done requirements:
1. 3 nested spans via bare OTel API export with correct parent_span_id chain.
2. Durability check: closing and reopening the SQLite file preserves spans.
3. JSON round-trip: attribute and resource dicts (including nested structures) round-trip without loss.
4. Concurrency check: concurrent writer and reader on separate connections under WAL mode without "database is locked".
5. GenAI generated virtual columns and span events.
6. Environment variable configuration and error span status.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import sqlite3
import threading
import time

import pytest
from opentelemetry import trace
from opentelemetry.trace import format_span_id, format_trace_id, StatusCode
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor

from agentloupe.otel.provider import (
    build_resource,
    create_tracer_provider,
    get_tracer,
    init_tracer_provider,
    tracer as module_tracer,
)
from agentloupe.otel.semconv import (
    GEN_AI_OPERATION_NAME,
    GEN_AI_REQUEST_MODEL,
    GEN_AI_SYSTEM,
    GenAiOperationName,
    GenAiSystem,
)
from agentloupe.otel.sqlite_exporter import SQLiteSpanExporter
from agentloupe.storage.db import (
    ENV_DB_PATH,
    get_connection,
    get_db_path,
    init_db,
)


@pytest.fixture
def temp_db_path(tmp_path: Path) -> Path:
    """Provide a path to a temporary SQLite database file."""
    return tmp_path / "traces.db"


def test_three_nested_spans_parent_chain(temp_db_path: Path) -> None:
    """Verify 3 nested spans via bare OTel API produce 3 rows with correct parent_span_id chain."""
    exporter = SQLiteSpanExporter(db_path=temp_db_path)
    provider = TracerProvider(resource=Resource.create({"service.name": "test-service"}))
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    tracer = provider.get_tracer("test-tracer")

    with tracer.start_as_current_span("root_span") as root_span:
        root_ctx = root_span.get_span_context()
        with tracer.start_as_current_span("child_span") as child_span:
            child_ctx = child_span.get_span_context()
            with tracer.start_as_current_span("grandchild_span") as grandchild_span:
                grandchild_ctx = grandchild_span.get_span_context()

    exporter.shutdown()

    # Query SQLite database to verify rows and hierarchy
    conn = get_connection(temp_db_path)
    rows = conn.execute(
        "SELECT trace_id, span_id, parent_span_id, name, kind, status FROM spans ORDER BY start_time ASC"
    ).fetchall()
    conn.close()

    assert len(rows) == 3

    expected_trace_id = format_trace_id(root_ctx.trace_id)
    root_id = format_span_id(root_ctx.span_id)
    child_id = format_span_id(child_ctx.span_id)
    grandchild_id = format_span_id(grandchild_ctx.span_id)

    # All three spans share the identical trace_id
    assert all(row["trace_id"] == expected_trace_id for row in rows)

    row_map = {row["name"]: row for row in rows}

    assert row_map["root_span"]["span_id"] == root_id
    assert row_map["root_span"]["parent_span_id"] is None

    assert row_map["child_span"]["span_id"] == child_id
    assert row_map["child_span"]["parent_span_id"] == root_id

    assert row_map["grandchild_span"]["span_id"] == grandchild_id
    assert row_map["grandchild_span"]["parent_span_id"] == child_id


def test_durability_after_reopen(temp_db_path: Path) -> None:
    """Verify closing and reopening the SQLite file preserves previously written spans."""
    exporter = SQLiteSpanExporter(db_path=temp_db_path)
    provider = create_tracer_provider(exporter=exporter)
    tracer = provider.get_tracer("durability-tracer")

    with tracer.start_as_current_span("durable_span") as span:
        span.set_attribute("persisted_key", "durable_value")
        span.add_event("persisted_event", {"detail": 42})
        span_id = format_span_id(span.get_span_context().span_id)

    # Explicitly shut down exporter and ensure connection closed
    exporter.shutdown()
    provider.shutdown()

    # Reopen connection in a completely new session
    conn = get_connection(temp_db_path)
    span_row = conn.execute("SELECT * FROM spans WHERE span_id = ?", (span_id,)).fetchone()
    event_row = conn.execute("SELECT * FROM span_events WHERE span_id = ?", (span_id,)).fetchone()
    conn.close()

    assert span_row is not None
    assert span_row["name"] == "durable_span"
    attrs = json.loads(span_row["attributes_json"])
    assert attrs["persisted_key"] == "durable_value"

    assert event_row is not None
    assert event_row["name"] == "persisted_event"
    ev_attrs = json.loads(event_row["attributes_json"])
    assert ev_attrs["detail"] == 42


def test_json_roundtrip_nested_structures(temp_db_path: Path) -> None:
    """Verify attribute and resource dicts (including nested structures) round-trip without loss."""
    custom_resource = Resource.create({
        "service.name": "roundtrip-agent",
        "service.version": "1.0.0",
        "environment": "testing",
    })
    exporter = SQLiteSpanExporter(db_path=temp_db_path)
    provider = TracerProvider(resource=custom_resource)
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    tracer = provider.get_tracer("roundtrip-tracer")

    complex_attributes = {
        "string_val": "hello world",
        "int_val": 42,
        "float_val": 3.14159,
        "bool_val": True,
        "nested_dict": {
            "model_cfg": {
                "temperature": 0.7,
                "top_p": 0.95,
                "stop": ["\n\n", "STOP"],
            },
            "retries": 3,
        },
        "list_of_items": ["item1", 100, {"deep": "value"}],
    }

    with tracer.start_as_current_span("complex_span") as span:
        for k, v in complex_attributes.items():
            span.set_attribute(k, v)
        span_id = format_span_id(span.get_span_context().span_id)

    exporter.shutdown()

    conn = get_connection(temp_db_path)
    row = conn.execute("SELECT resource_json, attributes_json FROM spans WHERE span_id = ?", (span_id,)).fetchone()
    conn.close()

    assert row is not None
    loaded_attrs = json.loads(row["attributes_json"])
    loaded_resource = json.loads(row["resource_json"])

    # Assert lossless preservation of all primitive and nested structures
    assert loaded_attrs["string_val"] == complex_attributes["string_val"]
    assert loaded_attrs["int_val"] == complex_attributes["int_val"]
    assert pytest.approx(loaded_attrs["float_val"]) == complex_attributes["float_val"]
    assert loaded_attrs["bool_val"] is True
    assert loaded_attrs["nested_dict"] == complex_attributes["nested_dict"]
    assert loaded_attrs["list_of_items"] == complex_attributes["list_of_items"]

    assert loaded_resource["service.name"] == "roundtrip-agent"
    assert loaded_resource["service.version"] == "1.0.0"
    assert loaded_resource["environment"] == "testing"


def test_concurrency_wal_mode_no_database_locked(temp_db_path: Path) -> None:
    """Verify concurrent writer and reader on separate connections under WAL mode without locking errors."""
    init_db(temp_db_path)

    exporter = SQLiteSpanExporter(db_path=temp_db_path)
    provider = create_tracer_provider(exporter=exporter)
    tracer = provider.get_tracer("concurrency-tracer")

    errors: list[Exception] = []
    stop_event = threading.Event()
    read_count = [0]
    write_count = [0]

    def writer_worker() -> None:
        try:
            for i in range(50):
                with tracer.start_as_current_span(f"concurrent_span_{i}") as s:
                    s.set_attribute("index", i)
                    s.set_attribute(GEN_AI_REQUEST_MODEL, "claude-3-5-sonnet")
                    s.add_event(f"event_{i}", {"ts": time.time()})
                write_count[0] += 1
                time.sleep(0.002)
        except Exception as e:
            errors.append(e)
        finally:
            stop_event.set()

    def reader_worker() -> None:
        try:
            # Separate reader connection
            reader_conn = get_connection(temp_db_path)
            while not stop_event.is_set():
                cur = reader_conn.execute("SELECT count(*), max(start_time) FROM spans")
                _ = cur.fetchone()
                cur2 = reader_conn.execute(
                    "SELECT span_id, gen_ai_model FROM spans WHERE gen_ai_model = 'claude-3-5-sonnet'"
                )
                _ = cur2.fetchall()
                read_count[0] += 1
                time.sleep(0.001)
            reader_conn.close()
        except Exception as e:
            errors.append(e)

    writer_thread = threading.Thread(target=writer_worker)
    reader_thread = threading.Thread(target=reader_worker)

    reader_thread.start()
    writer_thread.start()

    writer_thread.join(timeout=15.0)
    stop_event.set()
    reader_thread.join(timeout=5.0)

    exporter.shutdown()
    provider.shutdown()

    assert not errors, f"Encountered concurrency errors: {errors}"
    assert write_count[0] == 50
    assert read_count[0] > 0

    # Verify all 50 spans were persisted in SQLite
    conn = get_connection(temp_db_path)
    count = conn.execute("SELECT count(*) FROM spans").fetchone()[0]
    conn.close()
    assert count == 50


def test_gen_ai_virtual_columns_and_events(temp_db_path: Path) -> None:
    """Verify SQLite Generated Virtual Columns and span events table indexing."""
    exporter = SQLiteSpanExporter(db_path=temp_db_path)
    provider = create_tracer_provider(exporter=exporter)
    tracer = provider.get_tracer("genai-tracer")

    with tracer.start_as_current_span("llm_call") as span:
        span.set_attribute(GEN_AI_REQUEST_MODEL, "gpt-4o")
        span.set_attribute(GEN_AI_OPERATION_NAME, GenAiOperationName.CHAT.value)
        span.set_attribute(GEN_AI_SYSTEM, GenAiSystem.OPENAI.value)
        span.set_attribute("agentloupe.run_id", "run-custom-123")
        span.add_event("gen_ai.content.first_chunk", {"ttft_ms": 230})
        span.add_event("gen_ai.content.completion", {"tokens": 512})
        span.set_status(StatusCode.OK)
        span_id = format_span_id(span.get_span_context().span_id)

    exporter.shutdown()

    conn = get_connection(temp_db_path)

    # Query via the generated virtual columns directly
    row = conn.execute(
        """
        SELECT span_id, gen_ai_model, gen_ai_operation_name, gen_ai_system, run_id, status
        FROM spans
        WHERE gen_ai_model = 'gpt-4o'
        """
    ).fetchone()

    assert row is not None
    assert row["span_id"] == span_id
    assert row["gen_ai_model"] == "gpt-4o"
    assert row["gen_ai_operation_name"] == "chat"
    assert row["gen_ai_system"] == "openai"
    assert row["run_id"] == "run-custom-123"
    assert row["status"] == "OK"

    # Query events linked to this span
    event_rows = conn.execute(
        "SELECT name, attributes_json FROM span_events WHERE span_id = ? ORDER BY id ASC",
        (span_id,),
    ).fetchall()
    conn.close()

    assert len(event_rows) == 2
    assert event_rows[0]["name"] == "gen_ai.content.first_chunk"
    assert json.loads(event_rows[0]["attributes_json"])["ttft_ms"] == 230
    assert event_rows[1]["name"] == "gen_ai.content.completion"
    assert json.loads(event_rows[1]["attributes_json"])["tokens"] == 512


def test_span_error_status_and_exception(temp_db_path: Path) -> None:
    """Verify spans recorded with ERROR status preserve status code and description."""
    exporter = SQLiteSpanExporter(db_path=temp_db_path)
    provider = create_tracer_provider(exporter=exporter)
    tracer = provider.get_tracer("error-tracer")

    with tracer.start_as_current_span("failing_operation") as span:
        span.set_status(StatusCode.ERROR, "Model rate limit exceeded")
        span.record_exception(ValueError("Rate limit 429"))
        span_id = format_span_id(span.get_span_context().span_id)

    exporter.shutdown()

    conn = get_connection(temp_db_path)
    row = conn.execute(
        "SELECT status, status_message FROM spans WHERE span_id = ?",
        (span_id,),
    ).fetchone()
    events = conn.execute(
        "SELECT name, attributes_json FROM span_events WHERE span_id = ?",
        (span_id,),
    ).fetchall()
    conn.close()

    assert row is not None
    assert row["status"] == "ERROR"
    assert row["status_message"] == "Model rate limit exceeded"

    assert len(events) == 1
    assert events[0]["name"] == "exception"
    ev_attrs = json.loads(events[0]["attributes_json"])
    assert ev_attrs.get("exception.type") == "ValueError"
    assert "Rate limit 429" in ev_attrs.get("exception.message", "")


def test_db_path_env_var_override(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify AGENTLOUPE_DB_PATH environment variable overrides the default path."""
    custom_env_path = tmp_path / "custom_env" / "traces.db"
    monkeypatch.setenv(ENV_DB_PATH, str(custom_env_path))

    resolved = get_db_path()
    assert resolved == custom_env_path.resolve()
    assert custom_env_path.parent.exists()


def test_init_tracer_provider_global(temp_db_path: Path) -> None:
    """Verify init_tracer_provider registers globally and module-level tracer works."""
    exporter = SQLiteSpanExporter(db_path=temp_db_path)
    provider = init_tracer_provider(exporter=exporter, set_global=True)

    # Use module-level tracer or get_tracer()
    t = get_tracer("global-test")
    with t.start_as_current_span("global_span") as s:
        s.set_attribute("global_key", "val")
        span_id = format_span_id(s.get_span_context().span_id)

    exporter.shutdown()
    provider.shutdown()

    conn = get_connection(temp_db_path)
    row = conn.execute("SELECT name, resource_json FROM spans WHERE span_id = ?", (span_id,)).fetchone()
    conn.close()

    assert row is not None
    assert row["name"] == "global_span"
    resource = json.loads(row["resource_json"])
    assert resource["service.name"] == "agentloupe"
