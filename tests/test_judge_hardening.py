"""Comprehensive fault-injection and hardening test suite for the LLM-as-Judge hook (v0.9.5)."""

from __future__ import annotations

import json
from pathlib import Path
import time
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import status
from fastapi.testclient import TestClient
import httpx
import pytest

from agentloupe.judge.base import JudgeContext, JudgeResult
from agentloupe.judge.reference import (
    DEFAULT_JUDGE_RUBRIC,
    DEFAULT_MAX_INPUT_LENGTH,
    DEFAULT_MAX_OUTPUT_LENGTH,
    TRUNCATION_MARKER,
    AnthropicJudge,
    OpenAIJudge,
    _format_evaluation_prompt,
    _parse_judge_json_response,
    truncate_text,
)
from agentloupe.judge.registry import register_judge, reset_registry
from agentloupe.judge.service import extract_context_from_span, run_judge_evaluation
from agentloupe.otel.semconv import (
    GEN_AI_EVALUATION,
    GEN_AI_EVALUATION_LABEL,
    GEN_AI_EVALUATION_RATIONALE,
    GEN_AI_EVALUATION_SCORE,
)
from agentloupe.server.app import create_app
from agentloupe.services.credentials import CredentialManager
from agentloupe.services.llm_dispatch import ProviderAPIError, ProviderConnectionError
from agentloupe.storage.db import get_connection, get_decision_rationales_for_run, get_span_details, init_db


@pytest.fixture(autouse=True)
def clean_registry():
    """Ensure a clean registry before and after every test."""
    reset_registry()
    yield
    reset_registry()


@pytest.fixture
def temp_db(tmp_path: Path) -> Path:
    """Initialize a temporary SQLite trace store."""
    db_file = tmp_path / "test_hardening.db"
    init_db(db_file)
    return db_file


def _insert_test_span(
    db_path: Path,
    trace_id: str,
    span_id: str,
    name: str = "target_llm_node",
    prompt: str | None = None,
    response: str | None = None,
    attributes: dict[str, Any] | None = None,
) -> None:
    """Helper to insert a test span with optional prompt/response attributes."""
    init_db(db_path)
    conn = get_connection(db_path)
    now_nano = int(time.time() * 1_000_000_000)
    attrs = dict(attributes or {})
    if prompt:
        attrs["gen_ai.prompt"] = prompt
    if response:
        attrs["gen_ai.completion"] = response

    try:
        with conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO spans (
                    trace_id, span_id, parent_span_id, name, kind,
                    start_time, end_time, status, status_message,
                    resource_json, attributes_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    trace_id,
                    span_id,
                    None,
                    name,
                    "INTERNAL",
                    now_nano - 100_000_000,
                    now_nano,
                    "OK",
                    None,
                    json.dumps({"service.name": "hardening-test"}),
                    json.dumps(attrs),
                ),
            )
    finally:
        conn.close()


# ============================================================================
# 1. Payload Truncation & Resource Protection (>100k chars)
# ============================================================================


def test_truncate_text_helper():
    """Test truncate_text helper function capping boundaries."""
    assert truncate_text(None) is None
    assert truncate_text("short string", max_length=100) == "short string"

    massive = "A" * 150_000
    truncated = truncate_text(massive, max_length=8000)
    assert truncated is not None
    assert len(truncated) == 8000 + len(TRUNCATION_MARKER)
    assert truncated.startswith("A" * 8000)
    assert TRUNCATION_MARKER in truncated


def test_format_evaluation_prompt_massive_payload_truncation():
    """Verify that >100,000 char prompt and response are truncated before forming prompt."""
    massive_prompt = "P" * 120_000
    massive_response = "R" * 120_000
    massive_attrs = {"heavy_field": "X" * 50_000}

    ctx = JudgeContext(
        span_id="span-huge",
        trace_id="trace-huge",
        run_id="run-huge",
        span_name="massive_node",
        prompt=massive_prompt,
        response=massive_response,
        attributes=massive_attrs,
    )

    formatted = _format_evaluation_prompt(ctx, DEFAULT_JUDGE_RUBRIC)
    # The formatted prompt must not contain 120k characters of P or R
    assert "P" * 100_000 not in formatted
    assert "R" * 100_000 not in formatted
    assert "X" * 40_000 not in formatted
    assert TRUNCATION_MARKER in formatted
    assert "[...attributes truncated...]" in formatted


def test_extract_context_from_span_truncates_oversized_payloads(temp_db: Path):
    """Verify extract_context_from_span caps massive strings extracted from SQLite."""
    massive_input = "InputQuery " * 15_000  # ~165k chars
    massive_output = "ModelOutput " * 15_000  # ~180k chars

    _insert_test_span(temp_db, "t-huge", "s-huge", prompt=massive_input, response=massive_output)
    span = get_span_details("s-huge", db_path=temp_db)
    assert span is not None

    p, r = extract_context_from_span(span)
    assert p is not None and r is not None
    assert len(p) <= DEFAULT_MAX_INPUT_LENGTH + len(TRUNCATION_MARKER)
    assert len(r) <= DEFAULT_MAX_OUTPUT_LENGTH + len(TRUNCATION_MARKER)
    assert TRUNCATION_MARKER in p
    assert TRUNCATION_MARKER in r


# ============================================================================
# 2. Malformed LLM Outputs (Empty, Non-JSON, Markdown Garbage, Missing Score)
# ============================================================================


def test_parse_judge_json_response_empty_string():
    """Empty or whitespace output from LLM must return score=0.0 with label='ERROR'."""
    res_empty = _parse_judge_json_response("", "gpt-4o", DEFAULT_JUDGE_RUBRIC)
    assert res_empty.score == 0.0
    assert res_empty.label == "ERROR"
    assert "Empty response" in res_empty.rationale
    assert res_empty.metadata.get("error") == "empty_response"

    res_spaces = _parse_judge_json_response("   \n\t  ", "gpt-4o", DEFAULT_JUDGE_RUBRIC)
    assert res_spaces.score == 0.0
    assert res_spaces.label == "ERROR"


def test_parse_judge_json_response_markdown_garbage_without_score():
    """Markdown chat commentary without parseable score must return score=0.0 and label='ERROR'."""
    commentary = (
        "I am an AI assistant and I cannot fulfill this evaluation request because "
        "the prompt involves sensitive content. Please review our safety guidelines."
    )
    res = _parse_judge_json_response(commentary, "claude-3-5-haiku", DEFAULT_JUDGE_RUBRIC)
    assert res.score == 0.0
    assert res.label == "ERROR"
    assert "Could not parse evaluation score" in res.rationale
    assert res.metadata.get("parsed_json") is False


def test_parse_judge_json_response_non_json_garbage():
    """Complete garbage / unparseable output must degrade to score=0.0 and label='ERROR'."""
    garbage = "Fatal runtime error: segmentation fault (core dumped) in evaluator worker."
    res = _parse_judge_json_response(garbage, "ollama", DEFAULT_JUDGE_RUBRIC)
    assert res.score == 0.0
    assert res.label == "ERROR"
    assert res.metadata.get("error") == "unparseable_output"


def test_parse_judge_json_response_missing_score_key():
    """Valid JSON dictionary without a 'score' field must return score=0.0 and label='ERROR'."""
    payload = json.dumps({
        "verdict": "pass",
        "comments": "The answer was satisfactory but score was omitted.",
    })
    res = _parse_judge_json_response(payload, "gpt-4o-mini", DEFAULT_JUDGE_RUBRIC)
    assert res.score == 0.0
    assert res.label == "ERROR"
    assert "Missing 'score' field" in res.rationale
    assert res.metadata.get("error") == "missing_score_field"


def test_parse_judge_json_response_non_numeric_score():
    """Valid JSON dictionary with non-numeric score must return score=0.0 and label='ERROR'."""
    payload = json.dumps({
        "score": "outstanding_nine_out_of_ten",
        "label": "pass",
        "rationale": "High quality answer.",
    })
    res = _parse_judge_json_response(payload, "gpt-4o-mini", DEFAULT_JUDGE_RUBRIC)
    assert res.score == 0.0
    assert res.label == "ERROR"
    assert "Invalid non-numeric score" in res.rationale
    assert res.metadata.get("error") == "invalid_score_type"


# ============================================================================
# 3. Fault-Injection: Rate Limits (429), Provider Errors (500/503), Timeouts
# ============================================================================


@pytest.mark.anyio
async def test_run_judge_evaluation_handles_rate_limit_429(temp_db: Path):
    """Verify that HTTP 429 rate limit records a failed evaluation span without raising."""
    trace_id = "trace-rate-limit"
    span_id = "span-rate-limit"
    _insert_test_span(temp_db, trace_id, span_id, prompt="Summarize", response="Text")

    class RateLimitedJudge:
        @property
        def name(self) -> str:
            return "rate_limited_judge"

        async def evaluate(self, context: JudgeContext) -> JudgeResult:
            raise ProviderAPIError("openai", 429, "Rate limit reached. Please retry after 15 seconds.")

    register_judge("rate_limited_judge", RateLimitedJudge(), is_default=True)

    result, child_span = await run_judge_evaluation(
        trace_id=trace_id,
        span_id=span_id,
        db_path=temp_db,
    )

    # Result should reflect failure safely
    assert result.score == 0.0
    assert result.label == "ERROR"
    assert "Rate limit reached" in result.rationale
    assert result.metadata.get("status_code") == 429

    # Linked child span must be stored with ERROR status
    assert child_span["name"] == GEN_AI_EVALUATION
    assert child_span["parent_span_id"] == span_id
    assert child_span["status"] == "ERROR"
    assert child_span["attributes"][GEN_AI_EVALUATION_SCORE] == 0.0
    assert child_span["attributes"][GEN_AI_EVALUATION_LABEL] == "ERROR"

    # Verify persisted in SQLite
    stored_span = get_span_details(child_span["span_id"], db_path=temp_db)
    assert stored_span is not None
    assert stored_span["status"] == "ERROR"

    # Verify persisted in decision_rationale table
    rationales = get_decision_rationales_for_run(trace_id, db_path=temp_db)
    assert any(r.selected_edge == "ERROR" or "Rate limit" in r.reason for r in rationales)


@pytest.mark.anyio
async def test_run_judge_evaluation_handles_provider_timeout_and_connection_drop(temp_db: Path):
    """Verify that network timeout and connection reset record a failed span gracefully."""
    trace_id = "trace-timeout"
    span_id = "span-timeout"
    _insert_test_span(temp_db, trace_id, span_id, prompt="Translate", response="Hola")

    class TimingOutJudge:
        @property
        def name(self) -> str:
            return "timing_out_judge"

        async def evaluate(self, context: JudgeContext) -> JudgeResult:
            raise ProviderConnectionError("anthropic", "ReadTimeout: timed out waiting for upstream server")

    register_judge("timing_out_judge", TimingOutJudge(), is_default=True)

    result, child_span = await run_judge_evaluation(
        trace_id=trace_id,
        span_id=span_id,
        db_path=temp_db,
    )

    assert result.score == 0.0
    assert result.label == "ERROR"
    assert "timed out waiting" in result.rationale
    assert child_span["status"] == "ERROR"


@pytest.mark.anyio
async def test_run_judge_evaluation_handles_provider_500_503(temp_db: Path):
    """Verify HTTP 500 / 503 from provider generates a failed evaluation span."""
    trace_id = "trace-503"
    span_id = "span-503"
    _insert_test_span(temp_db, trace_id, span_id, prompt="Check grammar", response="Good")

    class OverloadedJudge:
        @property
        def name(self) -> str:
            return "overloaded_judge"

        async def evaluate(self, context: JudgeContext) -> JudgeResult:
            raise ProviderAPIError("anthropic", 503, "The server is overloaded. Please try again.")

    register_judge("overloaded_judge", OverloadedJudge(), is_default=True)

    result, child_span = await run_judge_evaluation(
        trace_id=trace_id,
        span_id=span_id,
        db_path=temp_db,
    )

    assert result.score == 0.0
    assert result.label == "ERROR"
    assert "The server is overloaded" in result.rationale
    assert child_span["status"] == "ERROR"
    assert child_span["attributes"][GEN_AI_EVALUATION_SCORE] == 0.0


# ============================================================================
# 4. Server API Fault-Injection: Endpoint Never Crashes With 500
# ============================================================================


def test_api_judge_endpoint_rate_limit_degrades_gracefully_to_200(temp_db: Path):
    """POST /api/traces/{trace_id}/spans/{span_id}/judge returns HTTP 200 with failed span on 429."""
    trace_id = "trace-api-429"
    span_id = "span-api-429"
    _insert_test_span(temp_db, trace_id, span_id, prompt="Generate code", response="code")

    class RateLimit429Judge:
        @property
        def name(self) -> str:
            return "rate_429"

        async def evaluate(self, context: JudgeContext) -> JudgeResult:
            raise ProviderAPIError("openai", 429, "Rate limit exceeded (TPM quota reached).")

    register_judge("rate_429", RateLimit429Judge(), is_default=True)

    app = create_app(db_path=temp_db)
    client = TestClient(app)

    resp = client.post(
        f"/api/traces/{trace_id}/spans/{span_id}/judge",
        json={"judge_name": "rate_429"},
    )

    # Must NOT throw 500 or crash FastAPI server
    assert resp.status_code == status.HTTP_200_OK
    data = resp.json()
    assert "result" in data
    assert data["result"]["score"] == 0.0
    assert data["result"]["label"] == "ERROR"
    assert "Rate limit exceeded" in data["result"]["rationale"]

    assert "span" in data
    assert data["span"]["status"] == "ERROR"
    assert data["span"]["attributes"][GEN_AI_EVALUATION_SCORE] == 0.0
    assert data["span"]["attributes"][GEN_AI_EVALUATION_LABEL] == "ERROR"


def test_api_judge_endpoint_provider_timeout_degrades_gracefully_to_200(temp_db: Path):
    """POST /api/traces/{trace_id}/spans/{span_id}/judge returns HTTP 200 with failed span on timeout."""
    trace_id = "trace-api-timeout"
    span_id = "span-api-timeout"
    _insert_test_span(temp_db, trace_id, span_id, prompt="Code review", response="LGTM")

    class TimeoutJudge:
        @property
        def name(self) -> str:
            return "timeout_judge"

        async def evaluate(self, context: JudgeContext) -> JudgeResult:
            raise ProviderConnectionError("anthropic", "ConnectTimeout: connection timed out after 30s")

    register_judge("timeout_judge", TimeoutJudge(), is_default=True)

    app = create_app(db_path=temp_db)
    client = TestClient(app)

    resp = client.post(
        f"/api/traces/{trace_id}/spans/{span_id}/judge",
        json={"judge_name": "timeout_judge"},
    )

    assert resp.status_code == status.HTTP_200_OK
    data = resp.json()
    assert data["result"]["score"] == 0.0
    assert data["result"]["label"] == "ERROR"
    assert data["span"]["status"] == "ERROR"


def test_api_judge_trace_root_endpoint_handles_unparseable_output_gracefully(temp_db: Path):
    """POST /api/traces/{trace_id}/judge with malformed output produces failed span and 200."""
    trace_id = "trace-root-unparseable"
    root_span_id = "span-root-target"
    _insert_test_span(temp_db, trace_id, root_span_id, prompt="Write unit test", response="def test(): pass")

    class MalformedOutputJudge:
        @property
        def name(self) -> str:
            return "malformed_judge"

        async def evaluate(self, context: JudgeContext) -> JudgeResult:
            # Returns unparseable non-JSON garbage string
            return _parse_judge_json_response(
                "Random hallucinated text with no score or json structure",
                "malformed-model",
                DEFAULT_JUDGE_RUBRIC,
            )

    register_judge("malformed_judge", MalformedOutputJudge(), is_default=True)

    app = create_app(db_path=temp_db)
    client = TestClient(app)

    resp = client.post(f"/api/traces/{trace_id}/judge", json={})
    assert resp.status_code == status.HTTP_200_OK
    data = resp.json()

    assert data["result"]["score"] == 0.0
    assert data["result"]["label"] == "ERROR"
    assert data["span"]["status"] == "ERROR"
    assert data["span"]["parent_span_id"] == root_span_id
