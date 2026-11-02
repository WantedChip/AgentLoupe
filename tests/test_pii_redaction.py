"""Unit and integration tests for PII redaction rules, pipeline, storage, and API."""

from __future__ import annotations

import json
from pathlib import Path
import sqlite3
import time
from typing import Any

from fastapi.testclient import TestClient
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.trace import Status, StatusCode
import pytest

from agentloupe.otel.sqlite_exporter import SQLiteSpanExporter
from agentloupe.redaction.pipeline import (
    DEFAULT_CATEGORIES,
    RedactionConfig,
    get_redaction_config,
    redact_attributes,
    redact_text,
    redact_value,
    reset_redaction_config,
    set_redaction_config,
)
from agentloupe.redaction.rules import (
    CATEGORIES,
    detect_api_key,
    detect_credit_card,
    detect_email,
    detect_ip_address,
    detect_phone,
    detect_pii,
    mask_pii,
)
from agentloupe.server.app import create_app
from agentloupe.storage.db import (
    get_all_settings,
    get_connection,
    get_setting,
    init_db,
    set_setting,
)


@pytest.fixture(autouse=True)
def clean_redaction_state():
    """Ensure in-memory redaction config is reset before and after every test."""
    reset_redaction_config()
    yield
    reset_redaction_config()


def test_detectors_individual_positive_and_negative():
    """Verify each of the 5 category detectors matches true positives and rejects negatives."""
    # 1. Email
    emails_text = "Contact Alice at alice.smith+work@example.com or bob-123@sub.corp.co.uk."
    detected_emails = detect_email(emails_text)
    assert len(detected_emails) == 2
    assert "alice.smith+work@example.com" in detected_emails
    assert "bob-123@sub.corp.co.uk" in detected_emails
    assert detect_email("Hello world, not-an-email, user@domain") == []

    # 2. Phone
    phones_text = "Call +1 (555) 123-4567, 555-987-6543, or 555.000.1111 x432."
    detected_phones = detect_phone(phones_text)
    assert len(detected_phones) == 3
    assert any("555" in p for p in detected_phones)
    assert detect_phone("Step 1234 on 2026-11-02 at x999") == []

    # 3. Credit Card
    cards_text = "Cards: 4111-2222-3333-4444, 5555 4444 3333 2222, and Amex 3782 822463 10005."
    detected_cards = detect_credit_card(cards_text)
    assert len(detected_cards) == 3
    assert "4111-2222-3333-4444" in detected_cards
    assert detect_credit_card("Order number 1234-5678, short 4111-2222") == []

    # 4. API Key / Tokens
    keys_text = (
        "Keys: sk-proj-12345678901234567890, "
        "ghp_123456789012345678901234567890123456, "
        "AKIAIOSFODNN7EXAMPLE, "
        "secret_abcdef1234567890, "
        "and Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9."
    )
    detected_keys = detect_api_key(keys_text)
    assert len(detected_keys) == 5
    assert "sk-proj-12345678901234567890" in detected_keys
    assert "AKIAIOSFODNN7EXAMPLE" in detected_keys
    assert detect_api_key("Normal token sk-short, key-short, not_a_secret") == []

    # 5. IPv4 Address
    ips_text = "Server IP: 192.168.1.1, Gateway: 10.0.0.1, DNS: 8.8.8.8."
    detected_ips = detect_ip_address(ips_text)
    assert len(detected_ips) == 3
    assert "192.168.1.1" in detected_ips
    assert "8.8.8.8" in detected_ips
    assert detect_ip_address("Version v1.2.3 or 1.2.3 or text") == []


def test_mask_pii_irreversible_replacement():
    """Verify mask_pii irreversibly replaces matches with [REDACTED:<category>]."""
    text = (
        "User user@example.com (tel: +1 555-123-4567) using API key "
        "sk-proj-12345678901234567890 with card 4111-2222-3333-4444 "
        "from host 192.168.1.1."
    )

    masked = mask_pii(text)

    # All 5 categories replaced
    assert "[REDACTED:email]" in masked
    assert "[REDACTED:phone]" in masked
    assert "[REDACTED:api_key]" in masked
    assert "[REDACTED:credit_card]" in masked
    assert "[REDACTED:ip_address]" in masked

    # Zero raw PII survives
    assert "user@example.com" not in masked
    assert "555-123-4567" not in masked
    assert "sk-proj-12345678901234567890" not in masked
    assert "4111-2222-3333-4444" not in masked
    assert "192.168.1.1" not in masked

    # Selective category masking
    selective = mask_pii(text, categories={"email": True, "api_key": True})
    assert "[REDACTED:email]" in selective
    assert "[REDACTED:api_key]" in selective
    # Disabled categories remain untouched
    assert "+1 555-123-4567" in selective
    assert "192.168.1.1" in selective


def test_redaction_pipeline_recursive():
    """Verify recursive redaction on nested dicts, lists, sets, and attributes."""
    config = RedactionConfig(enabled=True)

    data = {
        "user_email": "john.doe@example.com",
        "contacts": [
            {"type": "primary_phone", "value": "555-123-4567"},
            {"type": "backup_ip", "value": "10.0.0.1"},
        ],
        "metadata": {
            "auth": "Bearer secret_token_1234567890123456",
            "active": True,
            "count": 42,
        },
        "tags": {"user@example.com", "clean_tag"},
    }

    redacted = redact_value(data, config=config)

    assert redacted["user_email"] == "[REDACTED:email]"
    assert redacted["contacts"][0]["value"] == "[REDACTED:phone]"
    assert redacted["contacts"][1]["value"] == "[REDACTED:ip_address]"
    assert redacted["metadata"]["auth"] == "[REDACTED:api_key]"
    assert redacted["metadata"]["active"] is True
    assert redacted["metadata"]["count"] == 42
    assert "[REDACTED:email]" in redacted["tags"]
    assert "clean_tag" in redacted["tags"]

    # When disabled, values are preserved untouched
    disabled_cfg = RedactionConfig(enabled=False)
    unchanged = redact_value(data, config=disabled_cfg)
    assert unchanged["user_email"] == "john.doe@example.com"


def test_sqlite_exporter_redaction_enabled(tmp_path: Path):
    """Direct SQLite inspection: with redaction enabled, spans written contain only [REDACTED:...] tokens."""
    db_file = tmp_path / "test_redacted.db"
    init_db(db_file)

    # Enable redaction for this database
    set_redaction_config(RedactionConfig(enabled=True), db_path=db_file)

    exporter = SQLiteSpanExporter(db_path=db_file)
    provider = TracerProvider()
    tracer = provider.get_tracer("test_redaction")

    # Create a span bearing all 5 PII categories in attributes and events
    with tracer.start_as_current_span("node_execute") as span:
        span.set_attribute("user.email", "alice@wonderland.org")
        span.set_attribute("user.phone", "+1 (555) 019-2834")
        span.set_attribute("openai.key", "sk-proj-99999999999999999999")
        span.set_attribute("billing.card", "4111-2222-3333-4444")
        span.set_attribute("client.ip", "192.168.10.50")
        span.set_attribute(
            "agentloupe.output",
            json.dumps({"reason": "Called user alice@wonderland.org from 192.168.10.50"}),
        )
        span.add_event(
            "network_request",
            {"endpoint": "https://api.openai.com", "auth": "Bearer secret_token_1234567890123456"},
        )
        span.set_status(Status(StatusCode.ERROR, "Failed contacting alice@wonderland.org"))

        readable: ReadableSpan = span  # type: ignore

    # Export to SQLite
    res = exporter.export([readable])
    assert res.name == "SUCCESS"

    # Direct SQLite Inspection
    conn = get_connection(db_file)
    try:
        cur = conn.execute("SELECT attributes_json, status_message FROM spans;")
        span_row = cur.fetchone()
        assert span_row is not None
        attrs_json = span_row["attributes_json"]
        status_msg = span_row["status_message"]

        # 1. Zero raw values exist in SQLite
        assert "alice@wonderland.org" not in attrs_json
        assert "+1 (555) 019-2834" not in attrs_json
        assert "sk-proj-99999999999999999999" not in attrs_json
        assert "4111-2222-3333-4444" not in attrs_json
        assert "192.168.10.50" not in attrs_json

        # 2. Typed tokens exist in SQLite
        assert "[REDACTED:email]" in attrs_json
        assert "[REDACTED:phone]" in attrs_json
        assert "[REDACTED:api_key]" in attrs_json
        assert "[REDACTED:credit_card]" in attrs_json
        assert "[REDACTED:ip_address]" in attrs_json

        # 3. Status message was redacted
        assert status_msg == "Failed contacting [REDACTED:email]"

        # 4. Span events were redacted
        cur_ev = conn.execute("SELECT attributes_json FROM span_events;")
        ev_row = cur_ev.fetchone()
        assert ev_row is not None
        ev_attrs = ev_row["attributes_json"]
        assert "secret_token_1234567890123456" not in ev_attrs
        assert "[REDACTED:api_key]" in ev_attrs
    finally:
        conn.close()


def test_sqlite_exporter_redaction_disabled(tmp_path: Path):
    """With redaction disabled, raw values are stored unchanged in SQLite."""
    db_file = tmp_path / "test_raw.db"
    init_db(db_file)

    # Redaction explicitly disabled
    set_redaction_config(RedactionConfig(enabled=False), db_path=db_file)

    exporter = SQLiteSpanExporter(db_path=db_file)
    provider = TracerProvider()
    tracer = provider.get_tracer("test_raw")

    with tracer.start_as_current_span("raw_node") as span:
        span.set_attribute("user.email", "raw_user@example.com")
        span.set_attribute("user.phone", "555-456-7890")
        span.set_attribute("client.ip", "10.0.0.99")
        readable: ReadableSpan = span  # type: ignore

    res = exporter.export([readable])
    assert res.name == "SUCCESS"

    conn = get_connection(db_file)
    try:
        cur = conn.execute("SELECT attributes_json FROM spans;")
        row = cur.fetchone()
        assert row is not None
        attrs_json = row["attributes_json"]
        assert "raw_user@example.com" in attrs_json
        assert "555-456-7890" in attrs_json
        assert "10.0.0.99" in attrs_json
        assert "[REDACTED:" not in attrs_json
    finally:
        conn.close()


def test_dynamic_toggle_subsequent_spans(tmp_path: Path):
    """Toggling redaction takes effect on the next ingested span without restart, preserving historical spans."""
    db_file = tmp_path / "test_toggle.db"
    init_db(db_file)

    exporter = SQLiteSpanExporter(db_path=db_file)
    provider = TracerProvider()
    tracer = provider.get_tracer("test_toggle")

    # Step 1: Disabled -> Span 1 captured raw
    set_redaction_config(RedactionConfig(enabled=False), db_path=db_file)
    with tracer.start_as_current_span("span_1_raw") as span:
        span.set_attribute("secret", "key-1234567890abcdef")
        readable1: ReadableSpan = span  # type: ignore
    exporter.export([readable1])

    # Step 2: Dynamically toggle enabled
    set_redaction_config(RedactionConfig(enabled=True), db_path=db_file)
    with tracer.start_as_current_span("span_2_redacted") as span:
        span.set_attribute("secret", "key-1234567890abcdef")
        readable2: ReadableSpan = span  # type: ignore
    exporter.export([readable2])

    # Step 3: Verify SQLite state
    conn = get_connection(db_file)
    try:
        cur = conn.execute("SELECT name, attributes_json FROM spans ORDER BY start_time ASC;")
        rows = cur.fetchall()
        assert len(rows) == 2

        # Span 1 (historical) was NOT retroactively changed
        assert rows[0]["name"] == "span_1_raw"
        assert "key-1234567890abcdef" in rows[0]["attributes_json"]

        # Span 2 (ingested after toggle) was redacted
        assert rows[1]["name"] == "span_2_redacted"
        assert "key-1234567890abcdef" not in rows[1]["attributes_json"]
        assert "[REDACTED:api_key]" in rows[1]["attributes_json"]
    finally:
        conn.close()


def test_mcp_and_session_redaction_write_path(tmp_path: Path):
    """Verify MCP tool calls and session runs are properly redacted before hitting SQLite."""
    db_file = tmp_path / "test_mcp_session_redacted.db"
    init_db(db_file)
    set_redaction_config(RedactionConfig(enabled=True), db_path=db_file)

    exporter = SQLiteSpanExporter(db_path=db_file)
    provider = TracerProvider()
    tracer = provider.get_tracer("test_mcp")

    # 1. MCP Tool Call span (from v0.5.2) with sensitive arguments and result
    with tracer.start_as_current_span("mcp.tool_call") as mcp_span:
        mcp_span.set_attribute("agentloupe.session_id", "session-customer-42")
        mcp_span.set_attribute("agentloupe.run_id", "run-mcp-1")
        mcp_span.set_attribute("agentloupe.mcp.tool_name", "query_customer")
        mcp_span.set_attribute(
            "agentloupe.mcp.arguments",
            json.dumps({"customer_email": "customer@acme.org", "api_key": "sk-12345678901234567890"}),
        )
        mcp_span.set_attribute(
            "agentloupe.mcp.result",
            json.dumps({"phone": "+1 555-987-6543", "ip": "172.16.0.4"}),
        )
        readable: ReadableSpan = mcp_span  # type: ignore

    exporter.export([readable])

    conn = get_connection(db_file)
    try:
        cur = conn.execute("SELECT attributes_json FROM spans WHERE name = 'mcp.tool_call';")
        row = cur.fetchone()
        assert row is not None
        attrs = row["attributes_json"]

        # Raw values gone
        assert "customer@acme.org" not in attrs
        assert "sk-12345678901234567890" not in attrs
        assert "555-987-6543" not in attrs
        assert "172.16.0.4" not in attrs

        # Redacted tokens present
        assert "[REDACTED:email]" in attrs
        assert "[REDACTED:api_key]" in attrs
        assert "[REDACTED:phone]" in attrs
        assert "[REDACTED:ip_address]" in attrs
    finally:
        conn.close()


def test_settings_api_endpoints(tmp_path: Path):
    """Test GET and PUT/POST /api/settings endpoints for dynamic configuration and immediate effect."""
    db_file = tmp_path / "test_api_settings.db"
    init_db(db_file)

    app = create_app(db_path=db_file)
    client = TestClient(app)

    # 1. Initial GET /api/settings returns defaults
    res = client.get("/api/settings")
    assert res.status_code == 200
    data = res.json()
    assert data["redaction_enabled"] is False
    assert data["categories"]["email"] is True
    assert data["categories"]["api_key"] is True

    # 2. PUT /api/settings updates settings
    put_res = client.put(
        "/api/settings",
        json={
            "redaction_enabled": True,
            "categories": {"email": True, "phone": False},
        },
    )
    assert put_res.status_code == 200
    updated = put_res.json()
    assert updated["redaction_enabled"] is True
    assert updated["categories"]["email"] is True
    assert updated["categories"]["phone"] is False
    assert updated["categories"]["api_key"] is True  # preserved default

    # 3. Direct DB check on settings table
    stored = get_all_settings(db_path=db_file)
    assert "redaction_config" in stored
    assert "redaction_enabled" in stored
    assert stored["redaction_enabled"] == "true"

    # 4. Ingest span via /v1/traces and verify immediate redaction takes effect
    trace_payload = {
        "resourceSpans": [
            {
                "scopeSpans": [
                    {
                        "spans": [
                            {
                                "traceId": "0123456789abcdef0123456789abcdef",
                                "spanId": "0123456789abcdef",
                                "name": "api_ingested_span",
                                "kind": 1,
                                "startTimeUnixNano": str(int(time.time() * 1_000_000_000)),
                                "endTimeUnixNano": str(int((time.time() + 1) * 1_000_000_000)),
                                "attributes": [
                                    {"key": "user.email", "value": {"stringValue": "api_user@test.com"}},
                                    {"key": "user.phone", "value": {"stringValue": "555-123-4567"}},
                                    {"key": "api.token", "value": {"stringValue": "sk-secret99999999999999999"}},
                                ],
                            }
                        ]
                    }
                ]
            }
        ]
    }
    ingest_res = client.post("/v1/traces", json=trace_payload)
    assert ingest_res.status_code == 200

    # 5. Direct DB check on the ingested span
    conn = get_connection(db_file)
    try:
        cur = conn.execute("SELECT attributes_json FROM spans WHERE name = 'api_ingested_span';")
        row = cur.fetchone()
        assert row is not None
        attrs = row["attributes_json"]
        # Email and API token were enabled -> redacted
        assert "api_user@test.com" not in attrs
        assert "[REDACTED:email]" in attrs
        assert "sk-secret99999999999999999" not in attrs
        assert "[REDACTED:api_key]" in attrs
        # Phone was toggled off -> raw value preserved
        assert "555-123-4567" in attrs
        assert "[REDACTED:phone]" not in attrs
    finally:
        conn.close()
