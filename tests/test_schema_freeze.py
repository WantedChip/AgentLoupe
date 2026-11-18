"""Comprehensive test suite verifying the frozen OpenTelemetry & AgentLoupe schema (v1.0.1).

Validates:
1. JSON Schema Draft 2020-12 syntactic validity via jsonschema.Draft202012Validator.check_schema().
2. Individual Span validation:
   - Minimal valid spans (required fields only).
   - Standard GenAI completion spans with token usage, model parameters, and timing.
   - LangGraph / pipeline node spans with agentloupe.* routing and step attributes.
   - Decision rationale spans with reason, selected_edge, and confidence.
   - MCP tool call and execution spans.
   - LLM-as-Judge evaluation child spans (gen_ai.evaluation).
   - Postel's Law permissive ingestion: arbitrary user/vendor custom attributes validate cleanly.
3. Negative span validation:
   - Missing required fields (trace_id, span_id, name, start_time).
   - Malformed trace_id / span_id hex strings.
   - Invalid status and kind enums.
   - Negative timestamps.
   - Wrong attribute data types (e.g. string for integer token counts).
4. SpanEvent validation (prompt, completion, first_chunk, chunk_progress, custom events).
5. Trace and SpanListResponse validation (GET /api/spans envelope).
6. Offline RunBundle (.loupe.json) validation:
   - Programmatically generated RunBundle instances.
   - Stored SQLite runs assembled via build_run_bundle().
7. Live database trace validation: spans persisted via SQLiteSpanExporter and retrieved via
   get_recent_spans() validate cleanly against the frozen schema with zero errors.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError
import pytest

from agentloupe._version import __version__
from agentloupe.export.bundle import build_export_bundle
from agentloupe.replay.export import build_run_bundle
from agentloupe.server.ws import get_recent_spans
from agentloupe.storage.db import (
    AnomalyFlagRecord,
    CheckpointRecord,
    DecisionRationaleRecord,
    get_connection,
    init_db,
    insert_anomaly_flag,
    insert_checkpoint,
    insert_decision_rationale,
)


@pytest.fixture(scope="module")
def raw_schema() -> dict[str, Any]:
    """Load the frozen AgentLoupe JSON Schema from disk."""
    schema_path = Path("schema/agentloupe-otel-v1.schema.json")
    assert schema_path.is_file(), f"Schema file not found at {schema_path}"
    content = schema_path.read_text(encoding="utf-8")
    return json.loads(content)


@pytest.fixture(scope="module")
def schema_validator(raw_schema: dict[str, Any]) -> Draft202012Validator:
    """Create a Draft 2020-12 validator instance and verify schema syntax."""
    Draft202012Validator.check_schema(raw_schema)
    return Draft202012Validator(raw_schema)


@pytest.fixture(scope="module")
def span_validator(raw_schema: dict[str, Any]) -> Draft202012Validator:
    """Create a validator targeting the #/$defs/Span definition specifically."""
    span_subschema = {
        "$schema": raw_schema["$schema"],
        "$defs": raw_schema["$defs"],
        **raw_schema["$defs"]["Span"],
    }
    return Draft202012Validator(span_subschema)


@pytest.fixture(scope="module")
def run_bundle_validator(raw_schema: dict[str, Any]) -> Draft202012Validator:
    """Create a validator targeting the #/$defs/RunBundle definition specifically."""
    bundle_subschema = {
        "$schema": raw_schema["$schema"],
        "$defs": raw_schema["$defs"],
        **raw_schema["$defs"]["RunBundle"],
    }
    return Draft202012Validator(bundle_subschema)


@pytest.fixture(scope="module")
def event_validator(raw_schema: dict[str, Any]) -> Draft202012Validator:
    """Create a validator targeting the #/$defs/SpanEvent definition specifically."""
    event_subschema = {
        "$schema": raw_schema["$schema"],
        "$defs": raw_schema["$defs"],
        **raw_schema["$defs"]["SpanEvent"],
    }
    return Draft202012Validator(event_subschema)


@pytest.fixture(scope="module")
def span_list_validator(raw_schema: dict[str, Any]) -> Draft202012Validator:
    """Create a validator targeting the #/$defs/SpanListResponse definition specifically."""
    list_subschema = {
        "$schema": raw_schema["$schema"],
        "$defs": raw_schema["$defs"],
        **raw_schema["$defs"]["SpanListResponse"],
    }
    return Draft202012Validator(list_subschema)


@pytest.fixture(scope="module")
def trace_validator(raw_schema: dict[str, Any]) -> Draft202012Validator:
    """Create a validator targeting the #/$defs/Trace definition specifically."""
    trace_subschema = {
        "$schema": raw_schema["$schema"],
        "$defs": raw_schema["$defs"],
        **raw_schema["$defs"]["Trace"],
    }
    return Draft202012Validator(trace_subschema)


@pytest.fixture(scope="module")
def rationale_validator(raw_schema: dict[str, Any]) -> Draft202012Validator:
    """Create a validator targeting the #/$defs/DecisionRationale definition specifically."""
    rat_subschema = {
        "$schema": raw_schema["$schema"],
        "$defs": raw_schema["$defs"],
        **raw_schema["$defs"]["DecisionRationale"],
    }
    return Draft202012Validator(rat_subschema)


@pytest.fixture(scope="module")
def checkpoint_validator(raw_schema: dict[str, Any]) -> Draft202012Validator:
    """Create a validator targeting the #/$defs/CheckpointRecord definition specifically."""
    chk_subschema = {
        "$schema": raw_schema["$schema"],
        "$defs": raw_schema["$defs"],
        **raw_schema["$defs"]["CheckpointRecord"],
    }
    return Draft202012Validator(chk_subschema)


@pytest.fixture(scope="module")
def anomaly_validator(raw_schema: dict[str, Any]) -> Draft202012Validator:
    """Create a validator targeting the #/$defs/AnomalyFlagRecord definition specifically."""
    anom_subschema = {
        "$schema": raw_schema["$schema"],
        "$defs": raw_schema["$defs"],
        **raw_schema["$defs"]["AnomalyFlagRecord"],
    }
    return Draft202012Validator(anom_subschema)


@pytest.fixture(scope="module")
def mcp_call_validator(raw_schema: dict[str, Any]) -> Draft202012Validator:
    """Create a validator targeting the #/$defs/McpToolCall definition specifically."""
    mcp_subschema = {
        "$schema": raw_schema["$schema"],
        "$defs": raw_schema["$defs"],
        **raw_schema["$defs"]["McpToolCall"],
    }
    return Draft202012Validator(mcp_subschema)


# ============================================================================
# 1. Schema Syntax & Meta-Validation Tests
# ============================================================================

def test_schema_file_exists_and_is_valid_draft_2020_12(raw_schema: dict[str, Any]) -> None:
    """Verify that the schema file conforms strictly to the JSON Schema Draft 2020-12 meta-schema."""
    Draft202012Validator.check_schema(raw_schema)
    assert raw_schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert raw_schema["$id"] == "https://agentloupe.dev/schema/v1/agentloupe-otel.json"
    assert "Span" in raw_schema["$defs"]
    assert "SpanEvent" in raw_schema["$defs"]
    assert "Trace" in raw_schema["$defs"]
    assert "RunBundle" in raw_schema["$defs"]
    assert "SpanAttributes" in raw_schema["$defs"]


# ============================================================================
# 2. Positive Span Validation Tests
# ============================================================================

def test_minimal_valid_span(span_validator: Draft202012Validator) -> None:
    """A span with only required fields validates cleanly."""
    span = {
        "trace_id": "0123456789abcdef0123456789abcdef",
        "span_id": "0123456789abcdef",
        "name": "minimal_node",
        "start_time": 1700000000000000000,
        "attributes": {},
    }
    span_validator.validate(span)


def test_standard_genai_completion_span(span_validator: Draft202012Validator) -> None:
    """Standard GenAI completion span with usage, timing, and model parameters."""
    span = {
        "trace_id": "4bf92f3577b34da6a3ce929d0e0e4736",
        "span_id": "00f067aa0ba902b7",
        "parent_span_id": "5fb397be34d23b0f",
        "name": "chat gpt-4o",
        "kind": "CLIENT",
        "start_time": 1700000000000000000,
        "end_time": 1700000001500000000,
        "status": "OK",
        "status_message": None,
        "resource": {"service.name": "agentloupe-test"},
        "attributes": {
            "gen_ai.system": "openai",
            "gen_ai.operation.name": "chat",
            "gen_ai.request.model": "gpt-4o",
            "gen_ai.request.temperature": 0.7,
            "gen_ai.request.top_p": 0.95,
            "gen_ai.request.max_tokens": 4096,
            "gen_ai.response.model": "gpt-4o-2024-05-13",
            "gen_ai.response.time_to_first_token_ms": 142.5,
            "gen_ai.usage.input_tokens": 1250,
            "gen_ai.usage.output_tokens": 340,
            "gen_ai.usage.total_tokens": 1590,
            "gen_ai.usage.cost_usd": 0.015,
            "agentloupe.run_id": "run-test-100",
        },
        "run_id": "run-test-100",
        "events": [
            {
                "name": "gen_ai.content.first_chunk",
                "timestamp": 1700000000142500000,
                "attributes": {"ttft_ms": 142.5, "token_count": 1},
            },
            {
                "name": "gen_ai.content.completion",
                "timestamp": 1700000001500000000,
                "attributes": {"content": "Sample response text"},
            },
        ],
    }
    span_validator.validate(span)


def test_pipeline_node_and_decision_rationale_span(span_validator: Draft202012Validator) -> None:
    """Graph node span containing AgentLoupe routing and decision rationale attributes."""
    span = {
        "trace_id": "4bf92f3577b34da6a3ce929d0e0e4736",
        "span_id": "00f067aa0ba902b7",
        "parent_span_id": None,
        "name": "classify_intent",
        "kind": "INTERNAL",
        "start_time": 1700000000000000000,
        "end_time": 1700000000850000000,
        "status": "OK",
        "attributes": {
            "gen_ai.system": "langgraph",
            "gen_ai.operation.name": "node",
            "agentloupe.run_id": "run-test-100",
            "agentloupe.node.name": "classify_intent",
            "agentloupe.subgraph": "research_workflow",
            "agentloupe.step": 2,
            "agentloupe.decision.reason": "User inquiry relates to billing, routing to finance agent.",
            "agentloupe.decision.selected_edge": "finance_agent",
            "agentloupe.decision.confidence": 0.94,
            "agentloupe.thread_id": "thread-12345",
            "code.filepath": "src/workflow/nodes.py",
            "code.lineno": 105,
            "code.function": "classify_intent",
        },
        "run_id": "run-test-100",
    }
    span_validator.validate(span)


def test_mcp_tool_call_span(span_validator: Draft202012Validator) -> None:
    """Model Context Protocol (MCP) tool call span."""
    span = {
        "trace_id": "4bf92f3577b34da6a3ce929d0e0e4736",
        "span_id": "00f067aa0ba902b7",
        "name": "mcp.tool_call:read_file",
        "kind": "CLIENT",
        "start_time": 1700000000000000000,
        "end_time": 1700000000300000000,
        "status": "OK",
        "attributes": {
            "gen_ai.system": "mcp",
            "gen_ai.operation.name": "execute_tool",
            "gen_ai.tool.name": "read_file",
            "agentloupe.mcp.tool_name": "read_file",
            "agentloupe.mcp.server": "filesystem-server",
            "agentloupe.mcp.status": "ok",
            "agentloupe.mcp.arguments": "{\"path\": \"/docs/notes.txt\"}",
            "agentloupe.mcp.result": "{\"content\": \"File contents here\"}",
            "agentloupe.run_id": "run-test-100",
        },
    }
    span_validator.validate(span)


def test_llm_judge_evaluation_child_span(span_validator: Draft202012Validator) -> None:
    """Linked child evaluation span (gen_ai.evaluation) created by LLM-as-judge hook."""
    span = {
        "trace_id": "4bf92f3577b34da6a3ce929d0e0e4736",
        "span_id": "1122334455667788",
        "parent_span_id": "00f067aa0ba902b7",
        "name": "gen_ai.evaluation",
        "kind": "INTERNAL",
        "start_time": 1700000002000000000,
        "end_time": 1700000003000000000,
        "status": "OK",
        "attributes": {
            "gen_ai.evaluation.score": 0.95,
            "gen_ai.evaluation.label": "PASS",
            "gen_ai.evaluation.rationale": "Direct, factual response adhering to safety guidelines.",
            "gen_ai.evaluation.rubric": "factual_accuracy",
            "gen_ai.evaluation.model": "gpt-4o",
            "agentloupe.judge.name": "default-openai",
            "agentloupe.target_span_id": "00f067aa0ba902b7",
            "agentloupe.run_id": "run-test-100",
            "agentloupe.judge.meta.provider": "openai",
            "agentloupe.judge.meta.temperature": 0.0,
        },
        "run_id": "run-test-100",
    }
    span_validator.validate(span)


def test_postels_law_permissive_custom_attributes(span_validator: Draft202012Validator) -> None:
    """Postel's Law: Arbitrary user and third-party custom attributes validate cleanly."""
    span = {
        "trace_id": "4bf92f3577b34da6a3ce929d0e0e4736",
        "span_id": "00f067aa0ba902b7",
        "name": "custom_agent_step",
        "start_time": 1700000000000000000,
        "attributes": {
            "custom.user_id": "usr-9876",
            "enterprise.tenant": "acme-corp",
            "my_framework.retry_count": 3,
            "x_feature_flag": True,
            "metadata_blob": {"nested_key": 123},
        },
    }
    span_validator.validate(span)


# ============================================================================
# 3. Negative Span Validation Tests (Strict Schema Enforcement)
# ============================================================================

def test_missing_required_trace_id_fails(span_validator: Draft202012Validator) -> None:
    """Span missing required trace_id raises ValidationError."""
    span = {
        "span_id": "00f067aa0ba902b7",
        "name": "node",
        "start_time": 1700000000000000000,
        "attributes": {},
    }
    with pytest.raises(ValidationError) as excinfo:
        span_validator.validate(span)
    assert "'trace_id' is a required property" in str(excinfo.value)


def test_missing_required_span_id_fails(span_validator: Draft202012Validator) -> None:
    """Span missing required span_id raises ValidationError."""
    span = {
        "trace_id": "4bf92f3577b34da6a3ce929d0e0e4736",
        "name": "node",
        "start_time": 1700000000000000000,
        "attributes": {},
    }
    with pytest.raises(ValidationError) as excinfo:
        span_validator.validate(span)
    assert "'span_id' is a required property" in str(excinfo.value)


def test_missing_required_start_time_fails(span_validator: Draft202012Validator) -> None:
    """Span missing required start_time raises ValidationError."""
    span = {
        "trace_id": "4bf92f3577b34da6a3ce929d0e0e4736",
        "span_id": "00f067aa0ba902b7",
        "name": "node",
        "attributes": {},
    }
    with pytest.raises(ValidationError) as excinfo:
        span_validator.validate(span)
    assert "'start_time' is a required property" in str(excinfo.value)


def test_malformed_trace_id_hex_fails(span_validator: Draft202012Validator) -> None:
    """Trace ID that is not a 32-character hex string raises ValidationError."""
    span = {
        "trace_id": "invalid-trace-id-not-hex",
        "span_id": "00f067aa0ba902b7",
        "name": "node",
        "start_time": 1700000000000000000,
        "attributes": {},
    }
    with pytest.raises(ValidationError) as excinfo:
        span_validator.validate(span)
    assert "does not match '^[0-9a-fA-F]{32}$'" in str(excinfo.value)


def test_malformed_span_id_hex_fails(span_validator: Draft202012Validator) -> None:
    """Span ID that is not a 16-character hex string raises ValidationError."""
    span = {
        "trace_id": "4bf92f3577b34da6a3ce929d0e0e4736",
        "span_id": "too-short",
        "name": "node",
        "start_time": 1700000000000000000,
        "attributes": {},
    }
    with pytest.raises(ValidationError) as excinfo:
        span_validator.validate(span)
    assert "does not match '^[0-9a-fA-F]{16}$'" in str(excinfo.value)


def test_invalid_status_enum_fails(span_validator: Draft202012Validator) -> None:
    """Invalid status string outside enum ['UNSET', 'OK', 'ERROR'] raises ValidationError."""
    span = {
        "trace_id": "4bf92f3577b34da6a3ce929d0e0e4736",
        "span_id": "00f067aa0ba902b7",
        "name": "node",
        "start_time": 1700000000000000000,
        "status": "NON_STANDARD_STATUS",
        "attributes": {},
    }
    with pytest.raises(ValidationError) as excinfo:
        span_validator.validate(span)
    assert "'NON_STANDARD_STATUS' is not one of" in str(excinfo.value)


def test_invalid_kind_enum_fails(span_validator: Draft202012Validator) -> None:
    """Invalid kind string outside standard OTel kinds raises ValidationError."""
    span = {
        "trace_id": "4bf92f3577b34da6a3ce929d0e0e4736",
        "span_id": "00f067aa0ba902b7",
        "name": "node",
        "start_time": 1700000000000000000,
        "kind": "SUPER_KIND",
        "attributes": {},
    }
    with pytest.raises(ValidationError) as excinfo:
        span_validator.validate(span)
    assert "'SUPER_KIND' is not one of" in str(excinfo.value)


def test_negative_start_time_fails(span_validator: Draft202012Validator) -> None:
    """Negative start_time timestamp raises ValidationError."""
    span = {
        "trace_id": "4bf92f3577b34da6a3ce929d0e0e4736",
        "span_id": "00f067aa0ba902b7",
        "name": "node",
        "start_time": -100,
        "attributes": {},
    }
    with pytest.raises(ValidationError) as excinfo:
        span_validator.validate(span)
    assert "-100 is less than the minimum of 0" in str(excinfo.value)


def test_invalid_attribute_type_fails(span_validator: Draft202012Validator) -> None:
    """String provided where integer token count expected raises ValidationError."""
    span = {
        "trace_id": "4bf92f3577b34da6a3ce929d0e0e4736",
        "span_id": "00f067aa0ba902b7",
        "name": "node",
        "start_time": 1700000000000000000,
        "attributes": {
            "gen_ai.usage.input_tokens": "one_hundred",  # Must be integer
        },
    }
    with pytest.raises(ValidationError) as excinfo:
        span_validator.validate(span)
    assert "'one_hundred' is not of type 'integer'" in str(excinfo.value)


# ============================================================================
# 4. SpanEvent Validation Tests
# ============================================================================

def test_valid_span_events(event_validator: Draft202012Validator) -> None:
    """Standard span events validate cleanly."""
    prompt_event = {
        "name": "gen_ai.content.prompt",
        "timestamp": 1700000000100000000,
        "attributes": {"content": "What is the status?", "role": "user"},
    }
    event_validator.validate(prompt_event)

    first_chunk_event = {
        "name": "gen_ai.content.first_chunk",
        "timestamp": 1700000000185000000,
        "attributes": {"ttft_ms": 85.0, "token_count": 1, "chunk": "The"},
    }
    event_validator.validate(first_chunk_event)


def test_event_missing_name_fails(event_validator: Draft202012Validator) -> None:
    """Event missing name raises ValidationError."""
    event = {
        "timestamp": 1700000000100000000,
        "attributes": {},
    }
    with pytest.raises(ValidationError) as excinfo:
        event_validator.validate(event)
    assert "'name' is a required property" in str(excinfo.value)


# ============================================================================
# 5. Trace, Envelope, and Sub-component Validation Tests
# ============================================================================

def test_trace_validation(trace_validator: Draft202012Validator) -> None:
    """Grouped Trace object validates cleanly."""
    trace_payload = {
        "trace_id": "4bf92f3577b34da6a3ce929d0e0e4736",
        "run_id": "run-100",
        "start_time": 1700000000000000000,
        "end_time": 1700000002000000000,
        "duration_ms": 2000.0,
        "spans": [
            {
                "trace_id": "4bf92f3577b34da6a3ce929d0e0e4736",
                "span_id": "00f067aa0ba902b7",
                "name": "root_span",
                "start_time": 1700000000000000000,
                "attributes": {"gen_ai.system": "openai"},
            }
        ],
    }
    trace_validator.validate(trace_payload)


def test_decision_rationale_validation(rationale_validator: Draft202012Validator) -> None:
    """Decision rationale record validates cleanly."""
    rec = {
        "span_id": "00f067aa0ba902b7",
        "run_id": "run-100",
        "node_name": "classifier",
        "selected_edge": "agent_b",
        "reason": "Routing based on query category",
        "confidence": 0.88,
        "created_at": 1700000000000,
    }
    rationale_validator.validate(rec)


def test_checkpoint_record_validation(checkpoint_validator: Draft202012Validator) -> None:
    """Checkpoint record validates cleanly."""
    rec = {
        "checkpoint_id": "chk-001",
        "thread_id": "thread-main",
        "run_id": "run-100",
        "parent_checkpoint_id": None,
        "checkpoint_ns": "",
        "superstep_index": 1,
        "state_blob": "{\"count\": 2}",
        "metadata_json": "{}",
        "checkpoint_json": "{}",
        "created_at": 1700000000000,
    }
    checkpoint_validator.validate(rec)


def test_anomaly_flag_record_validation(anomaly_validator: Draft202012Validator) -> None:
    """Anomaly flag record validates cleanly."""
    rec = {
        "id": "anom-001",
        "run_id": "run-100",
        "span_id": "00f067aa0ba902b7",
        "node_id": "search_node",
        "flag_type": "spike_tokens",
        "severity": "warning",
        "detail_text": "Token count 12,000 exceeded threshold 4,000",
        "metric_value": 12000.0,
        "threshold_value": 4000.0,
        "created_at": 1700000000000,
    }
    anomaly_validator.validate(rec)


def test_mcp_tool_call_record_validation(mcp_call_validator: Draft202012Validator) -> None:
    """McpToolCall record with nested server execution validates cleanly."""
    rec = {
        "call_id": "00f067aa0ba902b7",
        "span_id": "00f067aa0ba902b7",
        "server_name": "fs-server",
        "tool_name": "write_file",
        "arguments": {"path": "/tmp/out.txt"},
        "result": {"written": 42},
        "status": "OK",
        "start_time": 1700000000000000000,
        "end_time": 1700000000100000000,
        "duration_ms": 100.0,
        "server_execution": {
            "span_id": "1122334455667788",
            "tool_name": "write_file",
            "server_name": "fs-server",
            "status": "OK",
        },
    }
    mcp_call_validator.validate(rec)


# ============================================================================
# 6. SpanListResponse (GET /api/spans) Validation Tests
# ============================================================================

def test_span_list_response_validation(span_list_validator: Draft202012Validator) -> None:
    """Paginated HTTP response from GET /api/spans validates cleanly."""
    payload = {
        "spans": [
            {
                "trace_id": "4bf92f3577b34da6a3ce929d0e0e4736",
                "span_id": "00f067aa0ba902b7",
                "name": "root_span",
                "start_time": 1700000000000000000,
                "attributes": {"gen_ai.system": "openai"},
            }
        ],
        "next_cursor": "1700000000000000000_00f067aa0ba902b7",
        "has_more": False,
    }
    span_list_validator.validate(payload)


# ============================================================================
# 6. RunBundle (.loupe.json) Validation Tests
# ============================================================================

def test_offline_run_bundle_schema_validation(run_bundle_validator: Draft202012Validator) -> None:
    """Exported RunBundle with metadata, spans, checkpoints, and rationales validates cleanly."""
    bundle = {
        "format_version": "1.0",
        "export_schema_version": "1.0",
        "run_id": "run-alpha-42",
        "exported_at": "2026-11-18T14:30:00Z",
        "bundle_size_bytes": 1024,
        "run_metadata": {
            "run_id": "run-alpha-42",
            "framework": "langgraph",
            "start_time": 1700000000000000000,
            "end_time": 1700000002000000000,
            "duration_ms": 2000.0,
            "total_spans": 1,
            "total_checkpoints": 1,
            "total_rationales": 1,
            "total_anomalies": 0,
            "total_mcp_calls": 0,
        },
        "spans": [
            {
                "trace_id": "4bf92f3577b34da6a3ce929d0e0e4736",
                "span_id": "00f067aa0ba902b7",
                "parent_span_id": None,
                "name": "agent_step",
                "kind": "INTERNAL",
                "start_time": 1700000000000000000,
                "end_time": 1700000002000000000,
                "status": "OK",
                "attributes": {
                    "gen_ai.system": "langgraph",
                    "agentloupe.run_id": "run-alpha-42",
                },
                "run_id": "run-alpha-42",
                "events": [],
            }
        ],
        "checkpoints": [
            {
                "checkpoint_id": "chk-1",
                "thread_id": "thread-10",
                "run_id": "run-alpha-42",
                "checkpoint_ns": "",
                "superstep_index": 0,
                "state_blob": "{\"count\": 1}",
                "metadata_json": "{}",
                "checkpoint_json": "{}",
                "created_at": 1700000000000,
            }
        ],
        "rationales": [
            {
                "span_id": "00f067aa0ba902b7",
                "run_id": "run-alpha-42",
                "node_name": "agent_step",
                "selected_edge": "END",
                "reason": "Goal reached.",
                "confidence": 0.99,
                "created_at": 1700000000000,
            }
        ],
        "anomalies": [],
        "mcp_calls": [],
    }
    run_bundle_validator.validate(bundle)


# ============================================================================
# 7. End-to-End Real Stored Traces Validation (SQLite & build_run_bundle)
# ============================================================================

def test_real_stored_traces_and_bundles_validate_against_schema(
    tmp_path: Path,
    raw_schema: dict[str, Any],
    span_validator: Draft202012Validator,
    run_bundle_validator: Draft202012Validator,
) -> None:
    """Build real database records in SQLite, assemble a RunBundle via build_run_bundle(),
    and verify that all spans and the complete bundle validate cleanly against the frozen schema.
    """
    db_path = tmp_path / "schema_freeze_traces.db"
    init_db(db_path)

    run_id = "run-freeze-test"
    trace_id = "0123456789abcdef0123456789abcdef"
    root_span_id = "abcdef0123456789"
    tool_span_id = "123456789abcdef0"
    judge_span_id = "deadbeefdeadbeef"

    conn = get_connection(db_path)
    try:
        with conn:
            # 1. Insert root agent span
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
                    root_span_id,
                    None,
                    "agent_coordinator",
                    "INTERNAL",
                    1_700_000_000_000_000_000,
                    1_700_000_002_000_000_000,
                    "OK",
                    None,
                    json.dumps({"service.name": "schema-freeze-suite"}),
                    json.dumps({
                        "gen_ai.system": "langgraph",
                        "gen_ai.operation.name": "node",
                        "agentloupe.run_id": run_id,
                        "agentloupe.node.name": "coordinator",
                        "agentloupe.thread_id": "thread-freeze",
                        "agentloupe.decision.reason": "Dispatching to search tool",
                        "agentloupe.decision.selected_edge": "search_tool",
                        "agentloupe.decision.confidence": 0.95,
                    }),
                ),
            )

            # 2. Insert child tool span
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
                    tool_span_id,
                    root_span_id,
                    "mcp.tool_call:fetch",
                    "CLIENT",
                    1_700_000_000_500_000_000,
                    1_700_000_001_500_000_000,
                    "OK",
                    None,
                    json.dumps({"service.name": "schema-freeze-suite"}),
                    json.dumps({
                        "gen_ai.system": "mcp",
                        "gen_ai.operation.name": "execute_tool",
                        "gen_ai.tool.name": "fetch",
                        "agentloupe.mcp.tool_name": "fetch",
                        "agentloupe.mcp.server": "api-server",
                        "agentloupe.mcp.status": "ok",
                        "agentloupe.run_id": run_id,
                    }),
                ),
            )

            # 3. Insert child judge evaluation span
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
                    judge_span_id,
                    root_span_id,
                    "gen_ai.evaluation",
                    "INTERNAL",
                    1_700_000_002_000_000_000,
                    1_700_000_002_500_000_000,
                    "OK",
                    None,
                    json.dumps({"service.name": "schema-freeze-suite"}),
                    json.dumps({
                        "gen_ai.evaluation.score": 0.98,
                        "gen_ai.evaluation.label": "PASS",
                        "gen_ai.evaluation.rationale": "High quality answer",
                        "agentloupe.judge.name": "default-openai",
                        "agentloupe.target_span_id": root_span_id,
                        "agentloupe.run_id": run_id,
                    }),
                ),
            )

            # 4. Insert events
            conn.execute(
                """
                INSERT INTO span_events (span_id, name, timestamp, attributes_json)
                VALUES (?, ?, ?, ?)
                """,
                (
                    root_span_id,
                    "gen_ai.content.prompt",
                    1_700_000_000_100_000_000,
                    json.dumps({"content": "Solve task"}),
                ),
            )
            conn.execute(
                """
                INSERT INTO span_events (span_id, name, timestamp, attributes_json)
                VALUES (?, ?, ?, ?)
                """,
                (
                    root_span_id,
                    "gen_ai.content.completion",
                    1_700_000_001_900_000_000,
                    json.dumps({"content": "Task completed successfully"}),
                ),
            )
    finally:
        conn.close()

    # 5. Insert checkpoint, rationale, anomaly flag records
    insert_checkpoint(
        {
            "checkpoint_id": "chk-freeze-1",
            "thread_id": "thread-freeze",
            "run_id": run_id,
            "checkpoint_ns": "",
            "superstep_index": 0,
            "state_blob": json.dumps({"step": 1, "done": False}),
            "metadata_json": "{}",
            "checkpoint_json": "{}",
            "created_at": 1700000000000,
        },
        db_path=db_path,
    )

    insert_decision_rationale(
        DecisionRationaleRecord(
            span_id=root_span_id,
            run_id=run_id,
            node_name="coordinator",
            selected_edge="search_tool",
            reason="Dispatching to search tool",
            confidence=0.95,
            created_at=1700000000000,
        ),
        db_path=db_path,
    )

    insert_anomaly_flag(
        AnomalyFlagRecord(
            id="anomaly-freeze-1",
            run_id=run_id,
            span_id=tool_span_id,
            node_id="search_tool",
            flag_type="spike_latency",
            severity="warning",
            detail_text="Tool duration exceeded 1.0s",
            metric_value=1000.0,
            threshold_value=800.0,
            created_at=1700000001000,
        ),
        db_path=db_path,
    )

    # 6. Retrieve recent spans and validate every single span individually
    recent_spans = get_recent_spans(db_path=db_path, limit=10)
    assert len(recent_spans) == 3
    for s in recent_spans:
        span_validator.validate(s)

    # 7. Build complete RunBundle from database and validate against RunBundle schema
    bundle = build_run_bundle(run_id=run_id, db_path=db_path)
    bundle_dict = bundle.to_dict()
    run_bundle_validator.validate(bundle_dict)

    # 8. Verify the bundle dictionary validates against the top-level schema (via oneOf)
    top_level_validator = Draft202012Validator(raw_schema)
    top_level_validator.validate(bundle_dict)
    for s in recent_spans:
        top_level_validator.validate(s)
