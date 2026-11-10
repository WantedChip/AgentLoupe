"""Comprehensive test suite for the pluggable LLM-as-Judge scoring hook (Phase v0.9.4)."""

from __future__ import annotations

import json
from pathlib import Path
import sqlite3
import time
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import status
from fastapi.testclient import TestClient
import httpx
import pytest

from agentloupe.judge.base import (
    JudgeContext,
    JudgeEvaluator,
    JudgeResult,
)
from agentloupe.judge.reference import (
    DEFAULT_JUDGE_RUBRIC,
    AnthropicJudge,
    OpenAIJudge,
    _format_evaluation_prompt,
    _parse_judge_json_response,
)
from agentloupe.judge.registry import (
    JudgeRegistry,
    get_judge,
    get_registry,
    list_judges,
    register_judge,
    reset_registry,
)
from agentloupe.judge.service import (
    JudgeNotFoundError,
    SpanNotFoundError,
    extract_context_from_span,
    persist_evaluation_child_span,
    run_judge_evaluation,
)
from agentloupe.otel.semconv import (
    AGENTLOUPE_JUDGE_NAME,
    AGENTLOUPE_RUN_ID,
    AGENTLOUPE_TARGET_SPAN_ID,
    GEN_AI_EVALUATION,
    GEN_AI_EVALUATION_LABEL,
    GEN_AI_EVALUATION_MODEL,
    GEN_AI_EVALUATION_RATIONALE,
    GEN_AI_EVALUATION_RUBRIC,
    GEN_AI_EVALUATION_SCORE,
)
from agentloupe.server.app import create_app
from agentloupe.services.credentials import CredentialManager, MissingCredentialError
from agentloupe.storage.db import get_connection, get_span_details, init_db


@pytest.fixture(autouse=True)
def clean_registry():
    """Ensure a clean registry before and after every test."""
    reset_registry()
    yield
    reset_registry()


@pytest.fixture
def temp_db(tmp_path: Path) -> Path:
    """Initialize a temporary SQLite trace store."""
    db_file = tmp_path / "test_agentloupe.db"
    init_db(db_file)
    return db_file


# ============================================================================
# 1. Base Protocol & Data Models
# ============================================================================


def test_judge_context_and_result_models():
    """Test JudgeContext and JudgeResult initialization and dictionary serialization."""
    ctx = JudgeContext(
        span_id="span-123",
        trace_id="trace-abc",
        run_id="run-789",
        span_name="agent_call",
        prompt="Summarize this text",
        response="Here is the summary",
        attributes={"gen_ai.system": "openai"},
        events=[{"name": "gen_ai.content.prompt", "timestamp": 1000}],
    )

    d = ctx.to_dict()
    assert d["span_id"] == "span-123"
    assert d["trace_id"] == "trace-abc"
    assert d["run_id"] == "run-789"
    assert d["prompt"] == "Summarize this text"
    assert d["response"] == "Here is the summary"
    assert d["attributes"]["gen_ai.system"] == "openai"
    assert len(d["events"]) == 1

    res = JudgeResult(
        score=0.92,
        label="pass",
        rationale="Clear and accurate summary.",
        rubric=DEFAULT_JUDGE_RUBRIC,
        model="gpt-4o-mini",
        metadata={"latency_ms": 150.0},
    )

    rd = res.to_dict()
    assert rd["score"] == 0.92
    assert rd["label"] == "pass"
    assert rd["rationale"] == "Clear and accurate summary."
    assert rd["model"] == "gpt-4o-mini"
    assert rd["metadata"]["latency_ms"] == 150.0


def test_judge_evaluator_protocol_satisfaction():
    """Test that custom classes can implement JudgeEvaluator without subclassing."""

    class CustomHeuristicJudge:
        @property
        def name(self) -> str:
            return "custom_heuristic"

        async def evaluate(self, context: JudgeContext) -> JudgeResult:
            has_response = bool(context.response and len(context.response) > 10)
            score = 1.0 if has_response else 0.0
            return JudgeResult(
                score=score,
                label="pass" if score >= 0.7 else "fail",
                rationale="Response meets length threshold" if has_response else "Empty response",
                rubric="Length > 10 chars",
                model="heuristic-rule",
            )

    judge = CustomHeuristicJudge()
    assert isinstance(judge, JudgeEvaluator)
    assert judge.name == "custom_heuristic"


# ============================================================================
# 2. Judge Registry & Auto-Discovery
# ============================================================================


def test_registry_registration_and_lookup():
    """Test registering, retrieving, and setting defaults in JudgeRegistry."""
    reg = JudgeRegistry()
    assert reg.list_judges() == []
    assert reg.get_default_judge_name() is None

    class MockJudge:
        def __init__(self, name: str) -> None:
            self._name = name

        @property
        def name(self) -> str:
            return self._name

        async def evaluate(self, context: JudgeContext) -> JudgeResult:
            return JudgeResult(1.0, "pass", "ok", "rubric", self._name)

    j1 = MockJudge("judge_one")
    j2 = MockJudge("judge_two")

    reg.register("judge_one", j1)
    assert reg.get_default_judge_name() == "judge_one"
    assert reg.get("judge_one") is j1
    assert reg.get() is j1  # default lookup

    reg.register("judge_two", j2, is_default=True)
    assert reg.get_default_judge_name() == "judge_two"
    assert reg.get() is j2
    assert reg.get("judge_one") is j1

    assert reg.list_judges() == ["judge_one", "judge_two"]

    reg.set_default("judge_one")
    assert reg.get_default_judge_name() == "judge_one"

    with pytest.raises(KeyError):
        reg.set_default("non_existent")

    reg.clear()
    assert reg.list_judges() == []
    assert reg.get_default_judge_name() is None


def test_global_registry_populated_with_reference_judges():
    """Test that get_registry() defaults include openai, anthropic, and ollama."""
    reg = get_registry()
    judges = reg.list_judges()
    assert "openai" in judges
    assert "anthropic" in judges
    assert "ollama" in judges

    default_name = reg.get_default_judge_name()
    assert default_name in ("openai", "anthropic", "ollama")

    oj = get_judge("openai")
    assert isinstance(oj, OpenAIJudge)
    assert oj.name == "openai"

    aj = get_judge("anthropic")
    assert isinstance(aj, AnthropicJudge)
    assert aj.name == "anthropic"


def test_global_register_and_list_judges():
    """Test global register_judge and list_judges helper functions."""

    class SimpleJudge:
        @property
        def name(self) -> str:
            return "simple"

        async def evaluate(self, context: JudgeContext) -> JudgeResult:
            return JudgeResult(0.8, "pass", "good", "test", "simple")

    register_judge("simple", SimpleJudge())
    assert "simple" in list_judges()
    assert get_judge("simple") is not None


# ============================================================================
# 3. Response Parsing & Formatting
# ============================================================================


def test_parse_judge_json_response_clean():
    """Test parsing clean JSON response from LLM judge."""
    content = json.dumps({
        "score": 0.88,
        "label": "pass",
        "rationale": "Logical arguments and verified facts.",
    })
    res = _parse_judge_json_response(content, "gpt-4o-mini", DEFAULT_JUDGE_RUBRIC)
    assert res.score == 0.88
    assert res.label == "pass"
    assert res.rationale == "Logical arguments and verified facts."
    assert res.model == "gpt-4o-mini"
    assert res.metadata.get("parsed_json") is True


def test_parse_judge_json_response_with_markdown_fences():
    """Test parsing JSON wrapped in markdown code blocks."""
    content = """Here is my evaluation:
```json
{
  "score": 0.35,
  "label": "fail",
  "rationale": "Failed to follow output constraints."
}
```
Thank you."""
    res = _parse_judge_json_response(content, "claude-3-5-haiku", DEFAULT_JUDGE_RUBRIC)
    assert res.score == 0.35
    assert res.label == "fail"
    assert res.rationale == "Failed to follow output constraints."


def test_parse_judge_json_response_fallback_regex():
    """Test regex fallback for non-strict JSON output."""
    content = 'Evaluation Result: "score": 0.95, "label": "pass", "rationale": "High quality answer."'
    res = _parse_judge_json_response(content, "test-model", DEFAULT_JUDGE_RUBRIC)
    assert res.score == 0.95
    assert res.label == "pass"
    assert "High quality answer" in res.rationale


def test_format_evaluation_prompt():
    """Test formatting the evaluation prompt from context and rubric."""
    ctx = JudgeContext(
        span_id="s1",
        trace_id="t1",
        run_id="r1",
        span_name="sql_generator",
        prompt="SELECT users where active=1",
        response="SELECT * FROM users WHERE active = 1;",
        attributes={"agentloupe.node.name": "generator"},
    )
    prompt_text = _format_evaluation_prompt(ctx, DEFAULT_JUDGE_RUBRIC)
    assert "Target Span Name: sql_generator" in prompt_text
    assert "SELECT users where active=1" in prompt_text
    assert "SELECT * FROM users WHERE active = 1;" in prompt_text
    assert "Evaluation Rubric" in prompt_text


# ============================================================================
# 4. Reference Implementations: OpenAIJudge & AnthropicJudge
# ============================================================================


@pytest.mark.anyio
async def test_openai_judge_missing_credentials_raises_error():
    """Verify strict off-by-default posture: missing credentials raise without network calls."""
    cm = CredentialManager(credentials_file=Path("/nonexistent/credentials.json"))
    with patch.dict("os.environ", {}, clear=True):
        judge = OpenAIJudge(credential_manager=cm)
        assert not judge.is_configured()

        ctx = JudgeContext(
            span_id="s1",
            trace_id="t1",
            run_id="r1",
            span_name="test",
            prompt="Hi",
            response="Hello",
        )
        with pytest.raises(MissingCredentialError) as exc_info:
            await judge.evaluate(ctx)

        assert "openai" in str(exc_info.value).lower()


@pytest.mark.anyio
async def test_openai_judge_successful_evaluation():
    """Test OpenAIJudge evaluation with mocked HTTP completion."""
    cm = CredentialManager(credentials_file=Path("/nonexistent/credentials.json"))
    mock_payload = {
        "choices": [
            {
                "message": {
                    "role": "assistant",
                    "content": json.dumps({
                        "score": 0.91,
                        "label": "pass",
                        "rationale": "Accurate response with zero hallucinations.",
                    }),
                },
                "finish_reason": "stop",
            }
        ],
        "usage": {"prompt_tokens": 80, "completion_tokens": 25, "total_tokens": 105},
    }

    mock_resp = MagicMock(spec=httpx.Response)
    mock_resp.status_code = 200
    mock_resp.is_error = False
    mock_resp.json.return_value = mock_payload
    mock_resp.text = json.dumps(mock_payload)

    mock_client = MagicMock(spec=httpx.AsyncClient)
    mock_client.post = AsyncMock(return_value=mock_resp)
    mock_client.aclose = AsyncMock()

    judge = OpenAIJudge(
        api_key="sk-test-key-12345",
        model="gpt-4o-mini",
        credential_manager=cm,
        http_client=mock_client,
    )
    assert judge.is_configured()

    ctx = JudgeContext(
        span_id="span-target",
        trace_id="trace-target",
        run_id="run-1",
        span_name="call_model",
        prompt="What is Python?",
        response="Python is a high-level programming language.",
    )

    result = await judge.evaluate(ctx)
    assert result.score == 0.91
    assert result.label == "pass"
    assert "zero hallucinations" in result.rationale
    assert result.model == "gpt-4o-mini"
    assert result.metadata.get("input_tokens") == 80
    assert result.metadata.get("output_tokens") == 25


@pytest.mark.anyio
async def test_anthropic_judge_successful_evaluation():
    """Test AnthropicJudge evaluation with mocked Messages API response."""
    cm = CredentialManager(credentials_file=Path("/nonexistent/credentials.json"))
    mock_payload = {
        "content": [
            {
                "type": "text",
                "text": json.dumps({
                    "score": 0.85,
                    "label": "pass",
                    "rationale": "Helpful and well-articulated response.",
                }),
            }
        ],
        "stop_reason": "end_turn",
        "usage": {"input_tokens": 95, "output_tokens": 30},
    }

    mock_resp = MagicMock(spec=httpx.Response)
    mock_resp.status_code = 200
    mock_resp.is_error = False
    mock_resp.json.return_value = mock_payload
    mock_resp.text = json.dumps(mock_payload)

    mock_client = MagicMock(spec=httpx.AsyncClient)
    mock_client.post = AsyncMock(return_value=mock_resp)
    mock_client.aclose = AsyncMock()

    judge = AnthropicJudge(
        api_key="sk-ant-test-key",
        model="claude-3-5-haiku-20241022",
        credential_manager=cm,
        http_client=mock_client,
    )
    assert judge.is_configured()

    ctx = JudgeContext(
        span_id="span-ant",
        trace_id="trace-ant",
        run_id="run-ant",
        span_name="claude_node",
        prompt="Explain recursion",
        response="Recursion occurs when a function calls itself.",
    )

    result = await judge.evaluate(ctx)
    assert result.score == 0.85
    assert result.label == "pass"
    assert "well-articulated" in result.rationale
    assert result.model == "claude-3-5-haiku-20241022"


# ============================================================================
# 5. Service & Child Span Persistence
# ============================================================================


def _insert_test_span(
    db_path: Path,
    trace_id: str,
    span_id: str,
    name: str = "agent_call",
    prompt: str | None = None,
    response: str | None = None,
    attributes: dict[str, Any] | None = None,
    events: list[dict[str, Any]] | None = None,
) -> None:
    """Helper to insert a target span and events into the SQLite test store."""
    conn = get_connection(db_path)
    try:
        with conn:
            attrs = dict(attributes or {})
            if prompt and "gen_ai.prompt" not in attrs:
                attrs["gen_ai.prompt"] = prompt
            if response and "gen_ai.completion" not in attrs:
                attrs["gen_ai.completion"] = response

            now_nano = int(time.time() * 1_000_000_000)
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
                    name,
                    "INTERNAL",
                    now_nano - 1_000_000_000,
                    now_nano,
                    "OK",
                    None,
                    json.dumps({"service.name": "agentloupe"}),
                    json.dumps(attrs),
                ),
            )

            if events:
                for ev in events:
                    conn.execute(
                        """
                        INSERT INTO span_events (
                            span_id, name, timestamp, attributes_json
                        ) VALUES (?, ?, ?, ?);
                        """,
                        (
                            span_id,
                            ev.get("name", "event"),
                            ev.get("timestamp", now_nano),
                            json.dumps(ev.get("attributes", {})),
                        ),
                    )
    finally:
        conn.close()


def test_extract_context_from_span_events_and_attributes(temp_db: Path):
    """Test extracting input and output text from events vs attributes."""
    events = [
        {"name": "gen_ai.content.prompt", "timestamp": 100, "attributes": {"content": "Prompt from event"}},
        {"name": "gen_ai.content.completion", "timestamp": 200, "attributes": {"content": "Completion from event"}},
    ]
    _insert_test_span(temp_db, "t-ev", "s-ev", events=events)
    span = get_span_details("s-ev", db_path=temp_db)
    assert span is not None

    p, r = extract_context_from_span(span)
    assert p == "Prompt from event"
    assert r == "Completion from event"


@pytest.mark.anyio
async def test_run_judge_evaluation_creates_immutable_linked_child_span(temp_db: Path):
    """Verify that run_judge_evaluation generates an immutable linked child span (gen_ai.evaluation)."""
    trace_id = "trace-eval-100"
    target_span_id = "span-target-100"

    _insert_test_span(
        temp_db,
        trace_id=trace_id,
        span_id=target_span_id,
        name="tool_execution",
        prompt="Calculate 2 + 2",
        response="4",
    )

    class FastMockJudge:
        @property
        def name(self) -> str:
            return "fast_mock"

        async def evaluate(self, context: JudgeContext) -> JudgeResult:
            assert context.span_id == target_span_id
            assert context.prompt == "Calculate 2 + 2"
            assert context.response == "4"
            return JudgeResult(
                score=1.0,
                label="pass",
                rationale="Math equation is factually correct.",
                rubric="Accuracy",
                model="fast-mock-v1",
                metadata={"test_meta": "yes"},
            )

    register_judge("fast_mock", FastMockJudge(), is_default=True)

    result, child_span = await run_judge_evaluation(
        trace_id=trace_id,
        span_id=target_span_id,
        db_path=temp_db,
    )

    # Verify JudgeResult
    assert result.score == 1.0
    assert result.label == "pass"
    assert result.rationale == "Math equation is factually correct."

    # Verify Child Span Schema
    assert child_span["name"] == GEN_AI_EVALUATION
    assert child_span["trace_id"] == trace_id
    assert child_span["parent_span_id"] == target_span_id  # Linked directly to target!
    assert child_span["status"] == "OK"

    # Verify Standard Semantic Conventions
    attrs = child_span["attributes"]
    assert attrs[GEN_AI_EVALUATION_SCORE] == 1.0
    assert attrs[GEN_AI_EVALUATION_LABEL] == "pass"
    assert attrs[GEN_AI_EVALUATION_RATIONALE] == "Math equation is factually correct."
    assert attrs[GEN_AI_EVALUATION_RUBRIC] == "Accuracy"
    assert attrs[GEN_AI_EVALUATION_MODEL] == "fast-mock-v1"
    assert attrs[AGENTLOUPE_JUDGE_NAME] == "fast_mock"
    assert attrs[AGENTLOUPE_TARGET_SPAN_ID] == target_span_id
    assert attrs["agentloupe.judge.meta.test_meta"] == "yes"

    # Verify Child Span is persisted in SQLite
    child_id = child_span["span_id"]
    persisted = get_span_details(child_id, db_path=temp_db)
    assert persisted is not None
    assert persisted["parent_span_id"] == target_span_id
    assert persisted["attributes"][GEN_AI_EVALUATION_SCORE] == 1.0

    # Verify attached rationale in decision_rationale table
    conn = get_connection(temp_db)
    try:
        row = conn.execute(
            "SELECT * FROM decision_rationale WHERE span_id = ?;",
            (child_id,),
        ).fetchone()
        assert row is not None
        assert row["node_name"] == "judge:fast_mock"
        assert row["selected_edge"] == "pass"
        assert row["confidence"] == 1.0
        assert row["reason"] == "Math equation is factually correct."
    finally:
        conn.close()


@pytest.mark.anyio
async def test_run_judge_evaluation_missing_target_span_raises(temp_db: Path):
    """Verify that attempting to score a nonexistent span raises SpanNotFoundError."""
    with pytest.raises(SpanNotFoundError):
        await run_judge_evaluation("trace-1", "nonexistent-span", db_path=temp_db)


# ============================================================================
# 6. Server API Endpoints
# ============================================================================


def test_api_judge_config_endpoint(temp_db: Path):
    """Test GET /api/judge/config with custom and default judges."""
    app = create_app(db_path=temp_db)
    client = TestClient(app)

    # Register a known custom judge so enabled is True
    class CustomReadyJudge:
        @property
        def name(self) -> str:
            return "custom_ready"

        def is_configured(self) -> bool:
            return True

        async def evaluate(self, context: JudgeContext) -> JudgeResult:
            return JudgeResult(1.0, "pass", "ok", "rubric", "custom")

    register_judge("custom_ready", CustomReadyJudge(), is_default=True)

    resp = client.get("/api/judge/config")
    assert resp.status_code == status.HTTP_200_OK
    data = resp.json()
    assert data["enabled"] is True
    assert "custom_ready" in data["available_judges"]
    assert data["default_judge"] == "custom_ready"


def test_api_judge_span_endpoint_success(temp_db: Path):
    """Test POST /api/traces/{trace_id}/spans/{span_id}/judge."""
    trace_id = "trace-api-test"
    span_id = "span-api-target"
    _insert_test_span(temp_db, trace_id, span_id, prompt="Translate to Spanish", response="Hola")

    class SpanishJudge:
        @property
        def name(self) -> str:
            return "spanish_evaluator"

        async def evaluate(self, context: JudgeContext) -> JudgeResult:
            return JudgeResult(
                score=0.98,
                label="pass",
                rationale="Translation is natural and precise.",
                rubric="Spanish Translation",
                model="spanish-judge-v1",
            )

    register_judge("spanish_evaluator", SpanishJudge(), is_default=True)

    app = create_app(db_path=temp_db)
    client = TestClient(app)

    resp = client.post(
        f"/api/traces/{trace_id}/spans/{span_id}/judge",
        json={"judge_name": "spanish_evaluator"},
    )
    assert resp.status_code == status.HTTP_200_OK
    data = resp.json()

    assert "result" in data
    assert data["result"]["score"] == 0.98
    assert data["result"]["label"] == "pass"

    assert "span" in data
    assert data["span"]["name"] == GEN_AI_EVALUATION
    assert data["span"]["parent_span_id"] == span_id
    assert data["span"]["attributes"][GEN_AI_EVALUATION_SCORE] == 0.98


def test_api_judge_span_endpoint_not_found(temp_db: Path):
    """Test POST /api/traces/{trace_id}/spans/{span_id}/judge returns 404 for missing span."""
    app = create_app(db_path=temp_db)
    client = TestClient(app)

    resp = client.post("/api/traces/t-none/spans/s-none/judge")
    assert resp.status_code == status.HTTP_404_NOT_FOUND


def test_api_judge_span_endpoint_missing_judge(temp_db: Path):
    """Test POST /api/traces/{trace_id}/spans/{span_id}/judge returns 400 for unknown judge."""
    trace_id = "trace-unknown"
    span_id = "span-unknown"
    _insert_test_span(temp_db, trace_id, span_id, prompt="Hi", response="Bye")

    app = create_app(db_path=temp_db)
    client = TestClient(app)

    resp = client.post(
        f"/api/traces/{trace_id}/spans/{span_id}/judge",
        json={"judge_name": "unknown_judge_xyz"},
    )
    assert resp.status_code == status.HTTP_400_BAD_REQUEST
    assert "No judge evaluator registered" in resp.json()["detail"]


def test_api_judge_trace_endpoint_evaluates_root(temp_db: Path):
    """Test POST /api/traces/{trace_id}/judge automatically resolves the root span."""
    trace_id = "trace-root-eval"
    root_span_id = "span-root-0"
    _insert_test_span(temp_db, trace_id, root_span_id, prompt="Pipeline prompt", response="Final agent output")

    class EchoJudge:
        @property
        def name(self) -> str:
            return "echo_judge"

        async def evaluate(self, context: JudgeContext) -> JudgeResult:
            return JudgeResult(0.89, "pass", "Root output verified", "Pipeline Rubric", "echo-v1")

    register_judge("echo_judge", EchoJudge(), is_default=True)

    app = create_app(db_path=temp_db)
    client = TestClient(app)

    resp = client.post(f"/api/traces/{trace_id}/judge", json={})
    assert resp.status_code == status.HTTP_200_OK
    data = resp.json()
    assert data["span"]["parent_span_id"] == root_span_id
    assert data["result"]["score"] == 0.89
