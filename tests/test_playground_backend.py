"""Comprehensive tests for AgentLoupe Playground Backend (sub-phase v0.6.1)."""

from __future__ import annotations

import json
import os
from pathlib import Path
import sqlite3
import sys
import time
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from starlette.testclient import TestClient

from agentloupe.models.playground import (
    PlaygroundCompletion,
    PlaygroundMessage,
    PlaygroundRequest,
    PlaygroundResponse,
    PlaygroundUsage,
)
from agentloupe.server.app import create_app
from agentloupe.services.credentials import (
    CredentialManager,
    MissingCredentialError,
    get_credential_manager,
    reset_credential_manager,
)
from agentloupe.services.llm_dispatch import (
    AnthropicAdapter,
    DispatchRegistry,
    DispatchResult,
    OpenAIAdapter,
    OpenAICompatibleAdapter,
    ProviderAPIError,
    ProviderConnectionError,
    UnsupportedProviderError,
    default_registry,
    dispatch_completion,
    extract_completion_from_span,
    extract_latency_from_span,
    extract_messages_from_span,
    infer_provider_from_model,
    parse_messages_payload,
)
from agentloupe.storage.db import get_connection, init_db


@pytest.fixture
def temp_db(tmp_path: Path) -> Path:
    """Fixture providing a temporary SQLite database path."""
    db_file = tmp_path / "playground_test.db"
    init_db(db_file)
    return db_file


@pytest.fixture
def client(temp_db: Path) -> TestClient:
    """Fixture providing a TestClient bound to a fresh app instance."""
    app = create_app(db_path=temp_db, idle_timeout=0)
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(autouse=True)
def clean_credentials_state(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Ensure tests run with an isolated credential configuration and reset singleton."""
    reset_credential_manager()
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("OLLAMA_API_KEY", raising=False)
    monkeypatch.delenv("AGENTLOUPE_OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("AGENTLOUPE_ANTHROPIC_API_KEY", raising=False)
    # Default credentials file to a clean non-existent path in tmp_path
    monkeypatch.setenv("AGENTLOUPE_CREDENTIALS_FILE", str(tmp_path / "creds.json"))
    yield
    reset_credential_manager()


# =============================================================================
# 1. Credential Manager Hierarchy & Security Tests
# =============================================================================

def test_credential_resolution_hierarchy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify strict credential resolution hierarchy:
    (1) Explicit key,
    (2) Environment variable,
    (3) OS keychain via keyring,
    (4) Local credentials.json file.
    """
    creds_file = tmp_path / "config" / "credentials.json"
    mgr = CredentialManager(credentials_file=creds_file)

    # 1. Initially missing -> raises MissingCredentialError
    with pytest.raises(MissingCredentialError) as exc_info:
        mgr.require_api_key("openai")
    assert "Missing API key for provider 'openai'" in str(exc_info.value)
    assert "$OPENAI_API_KEY" in str(exc_info.value)
    assert "~/.config/agentloupe/credentials.json" in str(exc_info.value)

    # 2. File fallback (priority 4)
    mgr.save_credential("openai", "sk-file-key")
    assert mgr.get_api_key("openai") == "sk-file-key"
    assert mgr.require_api_key("openai") == "sk-file-key"

    # 3. OS keychain (priority 3)
    mock_keyring = MagicMock()
    mock_keyring.get_password.return_value = "sk-keyring-key"
    with patch.dict(sys.modules, {"keyring": mock_keyring}):
        assert mgr.get_api_key("openai") == "sk-keyring-key"

    # 4. Environment variable (priority 2)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-env-key")
    with patch.dict(sys.modules, {"keyring": mock_keyring}):
        assert mgr.get_api_key("openai") == "sk-env-key"

    # 5. Explicit key argument (priority 1)
    with patch.dict(sys.modules, {"keyring": mock_keyring}):
        assert mgr.get_api_key("openai", explicit_key="sk-explicit-key") == "sk-explicit-key"


def test_credential_file_permissions(tmp_path: Path) -> None:
    """Verify saving credentials creates valid JSON and applies chmod 0600 on POSIX."""
    creds_file = tmp_path / "creds_perm_test.json"
    mgr = CredentialManager(credentials_file=creds_file)
    mgr.save_credential("anthropic", "sk-ant-12345", base_url="https://api.anthropic.com/v1")

    assert creds_file.exists()
    data = json.loads(creds_file.read_text(encoding="utf-8"))
    assert data["anthropic"]["api_key"] == "sk-ant-12345"
    assert data["anthropic"]["base_url"] == "https://api.anthropic.com/v1"

    if os.name != "nt":
        file_mode = oct(creds_file.stat().st_mode & 0o777)
        assert file_mode == oct(0o600)


def test_base_url_resolution(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify base URL resolution order and normalization."""
    creds_file = tmp_path / "creds_base.json"
    mgr = CredentialManager(credentials_file=creds_file)

    # Defaults
    assert mgr.get_base_url("openai") == "https://api.openai.com/v1"
    assert mgr.get_base_url("anthropic") == "https://api.anthropic.com/v1"
    assert mgr.get_base_url("ollama") == "http://localhost:11434/v1"

    # Ollama automatically appends /v1 if missing
    assert mgr.get_base_url("ollama", explicit_base_url="http://my-host:11434") == "http://my-host:11434/v1"

    # Env override
    monkeypatch.setenv("OPENAI_BASE_URL", "https://proxy.example.com/v1")
    assert mgr.get_base_url("openai") == "https://proxy.example.com/v1"


# =============================================================================
# 2. Outbound LLM Dispatch Adapter Tests (Mocked Transport)
# =============================================================================

@pytest.mark.anyio
async def test_openai_adapter_outbound_payload() -> None:
    """Verify OpenAIAdapter generates exact OpenAI REST payload and parses response."""
    captured_request: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured_request["url"] = str(request.url)
        captured_request["headers"] = dict(request.headers)
        captured_request["body"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={
                "id": "chatcmpl-test-123",
                "choices": [
                    {
                        "index": 0,
                        "message": {"role": "assistant", "content": "Paris is the capital of France."},
                        "finish_reason": "stop",
                    }
                ],
                "usage": {
                    "prompt_tokens": 15,
                    "completion_tokens": 8,
                    "total_tokens": 23,
                },
            },
        )

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as http_client:
        adapter = OpenAIAdapter()
        result = await adapter.complete(
            model="gpt-4o",
            messages=[
                PlaygroundMessage(role="system", content="You are a helpful geography tutor."),
                PlaygroundMessage(role="user", content="What is the capital of France?"),
            ],
            temperature=0.7,
            max_tokens=100,
            top_p=0.9,
            api_key="sk-test-openai-secret",
            client=http_client,
        )

    assert captured_request["url"] == "https://api.openai.com/v1/chat/completions"
    assert captured_request["headers"]["authorization"] == "Bearer sk-test-openai-secret"
    assert captured_request["body"] == {
        "model": "gpt-4o",
        "messages": [
            {"role": "system", "content": "You are a helpful geography tutor."},
            {"role": "user", "content": "What is the capital of France?"},
        ],
        "temperature": 0.7,
        "max_tokens": 100,
        "top_p": 0.9,
    }

    assert result.content == "Paris is the capital of France."
    assert result.role == "assistant"
    assert result.finish_reason == "stop"
    assert result.input_tokens == 15
    assert result.output_tokens == 8
    assert result.total_tokens == 23
    assert result.latency_ms >= 0


@pytest.mark.anyio
async def test_anthropic_adapter_outbound_payload() -> None:
    """Verify AnthropicAdapter extracts system prompt and handles Messages API formatting."""
    captured_request: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured_request["url"] = str(request.url)
        captured_request["headers"] = dict(request.headers)
        captured_request["body"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={
                "id": "msg-ant-test-456",
                "type": "message",
                "role": "assistant",
                "content": [{"type": "text", "text": "Canberra is the capital of Australia."}],
                "stop_reason": "end_turn",
                "usage": {
                    "input_tokens": 20,
                    "output_tokens": 7,
                },
            },
        )

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as http_client:
        adapter = AnthropicAdapter()
        result = await adapter.complete(
            model="claude-3-5-sonnet",
            messages=[
                PlaygroundMessage(role="system", content="System instruction 1"),
                PlaygroundMessage(role="system", content="System instruction 2"),
                PlaygroundMessage(role="user", content="Capital of Australia?"),
            ],
            temperature=0.3,
            max_tokens=250,
            api_key="sk-ant-test-key",
            client=http_client,
        )

    assert captured_request["url"] == "https://api.anthropic.com/v1/messages"
    assert captured_request["headers"]["x-api-key"] == "sk-ant-test-key"
    assert captured_request["headers"]["anthropic-version"] == "2023-06-01"
    assert captured_request["body"] == {
        "model": "claude-3-5-sonnet",
        "system": "System instruction 1\n\nSystem instruction 2",
        "messages": [{"role": "user", "content": "Capital of Australia?"}],
        "max_tokens": 250,
        "temperature": 0.3,
    }

    assert result.content == "Canberra is the capital of Australia."
    assert result.finish_reason == "end_turn"
    assert result.input_tokens == 20
    assert result.output_tokens == 7
    assert result.total_tokens == 27


@pytest.mark.anyio
async def test_openai_compatible_adapter_ollama() -> None:
    """Verify OpenAICompatibleAdapter targets custom base_url (Ollama / vLLM)."""
    captured_request: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured_request["url"] = str(request.url)
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"role": "assistant", "content": "Ollama response"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 5, "completion_tokens": 3, "total_tokens": 8},
            },
        )

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as http_client:
        adapter = OpenAICompatibleAdapter("ollama", "http://localhost:11434/v1")
        result = await adapter.complete(
            model="llama3.2:latest",
            messages=[PlaygroundMessage(role="user", content="Hi")],
            client=http_client,
        )

    assert captured_request["url"] == "http://localhost:11434/v1/chat/completions"
    assert result.content == "Ollama response"


@pytest.mark.anyio
async def test_adapter_provider_error_handling() -> None:
    """Verify ProviderAPIError is raised when provider returns 4xx/5xx HTTP status."""
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            401,
            json={"error": {"message": "Incorrect API key provided: sk-invalid"}},
        )

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as http_client:
        adapter = OpenAIAdapter()
        with pytest.raises(ProviderAPIError) as exc_info:
            await adapter.complete(
                model="gpt-4o",
                messages=[PlaygroundMessage(role="user", content="Test")],
                api_key="sk-invalid",
                client=http_client,
            )
        assert exc_info.value.status_code == 401
        assert "Incorrect API key provided" in exc_info.value.message


# =============================================================================
# 3. Span Attributes & Events Extraction Helpers Tests
# =============================================================================

def test_extract_messages_from_various_span_formats() -> None:
    """Verify extraction of prompt messages across OpenAI, LangChain, and PydanticAI shapes."""
    # 1. Standard OpenAI JSON messages
    span_standard = {
        "attributes": {
            "agentloupe.messages": json.dumps([
                {"role": "system", "content": "You are assistant"},
                {"role": "user", "content": "Hello world"},
            ])
        }
    }
    msgs = extract_messages_from_span(span_standard)
    assert len(msgs) == 2
    assert msgs[0].role == "system" and msgs[0].content == "You are assistant"
    assert msgs[1].role == "user" and msgs[1].content == "Hello world"

    # 2. LangChain serialized human/ai messages
    span_langchain = {
        "attributes": {
            "gen_ai.input.messages": json.dumps([
                {"type": "human", "content": "Explain gravity"},
                {"type": "ai", "content": "Gravity is curvature"},
            ])
        }
    }
    msgs_lc = extract_messages_from_span(span_langchain)
    assert len(msgs_lc) == 2
    assert msgs_lc[0].role == "user" and msgs_lc[0].content == "Explain gravity"
    assert msgs_lc[1].role == "assistant" and msgs_lc[1].content == "Gravity is curvature"

    # 3. PydanticAI messages with parts
    span_pydantic_ai = {
        "attributes": {
            "pydantic_ai.all_messages": json.dumps([
                {
                    "role": "user",
                    "parts": [{"part_kind": "user-prompt", "content": "Calculate 2+2"}],
                }
            ])
        }
    }
    msgs_pai = extract_messages_from_span(span_pydantic_ai)
    assert len(msgs_pai) == 1
    assert msgs_pai[0].role == "user" and msgs_pai[0].content == "Calculate 2+2"

    # 4. Fallback to gen_ai.content.prompt event
    span_event = {
        "attributes": {},
        "events": [
            {
                "name": "gen_ai.content.prompt",
                "attributes": {"content": "Direct prompt from event"},
            }
        ],
    }
    msgs_ev = extract_messages_from_span(span_event)
    assert len(msgs_ev) == 1
    assert msgs_ev[0].role == "user" and msgs_ev[0].content == "Direct prompt from event"


def test_extract_completion_and_latency() -> None:
    """Verify extraction of original completion and duration."""
    span_details = {
        "start_time": 1710000000000000000,
        "end_time": 1710000001500000000,
        "attributes": {
            "gen_ai.content.completion": "Original answer text",
        },
        "events": [],
    }
    comp = extract_completion_from_span(span_details)
    assert comp == "Original answer text"

    lat = extract_latency_from_span(span_details)
    assert lat == 1500.0  # 1.5 seconds in ms


def test_infer_provider_from_model() -> None:
    """Verify provider inference heuristics."""
    assert infer_provider_from_model("gpt-4o") == "openai"
    assert infer_provider_from_model("o3-mini") == "openai"
    assert infer_provider_from_model("claude-3-5-sonnet-20241022") == "anthropic"
    assert infer_provider_from_model("llama-3.2-3b") == "ollama"
    assert infer_provider_from_model("custom-finetune-xyz") is None


# =============================================================================
# 4. FastAPI Endpoint Integration Tests (POST /api/runs/{run_id}/spans/{span_id}/playground)
# =============================================================================

def _insert_test_span(
    db_path: Path,
    trace_id: str,
    span_id: str,
    run_id: str,
    operation_name: str = "chat",
    system: str = "openai",
    model: str = "gpt-4o",
    messages: list[dict[str, str]] | None = None,
    completion: str = "Original completion from pipeline",
    temperature: float = 0.7,
    max_tokens: int = 1000,
) -> None:
    """Insert a synthetic span row and events into the SQLite database."""
    conn = get_connection(db_path)
    now_ns = int(time.time() * 1e9)
    end_ns = now_ns + 850_000_000  # 850 ms

    if messages is None:
        messages = [
            {"role": "system", "content": "You are a concise AI assistant."},
            {"role": "user", "content": "What is OpenTelemetry?"},
        ]

    attrs = {
        "gen_ai.operation.name": operation_name,
        "gen_ai.system": system,
        "gen_ai.request.model": model,
        "gen_ai.request.temperature": temperature,
        "gen_ai.request.max_tokens": max_tokens,
        "agentloupe.run_id": run_id,
        "agentloupe.messages": json.dumps(messages),
        "agentloupe.completion": completion,
    }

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
            f"chat {model}",
            "CLIENT",
            now_ns,
            end_ns,
            "OK",
            None,
            json.dumps({"service.name": "test-agent"}),
            json.dumps(attrs),
        ),
    )

    # Insert prompt event
    conn.execute(
        """
        INSERT INTO span_events (span_id, name, timestamp, attributes_json)
        VALUES (?, ?, ?, ?);
        """,
        (span_id, "gen_ai.content.prompt", now_ns, json.dumps({"content": json.dumps(messages)})),
    )
    # Insert completion event
    conn.execute(
        """
        INSERT INTO span_events (span_id, name, timestamp, attributes_json)
        VALUES (?, ?, ?, ?);
        """,
        (span_id, "gen_ai.content.completion", end_ns, json.dumps({"content": completion})),
    )

    conn.commit()
    conn.close()


def test_playground_refire_no_overrides(client: TestClient, temp_db: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify calling playground endpoint with NO overrides re-fires with original model and messages."""
    trace_id = "trace-play-001"
    span_id = "span-play-001"
    run_id = "run-play-001"

    _insert_test_span(temp_db, trace_id, span_id, run_id, system="openai", model="gpt-4o")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-live-key")

    captured_outbound: dict[str, Any] = {}

    async def fake_post(self: httpx.AsyncClient, url: str | httpx.URL, **kwargs: Any) -> httpx.Response:
        captured_outbound["url"] = str(url)
        captured_outbound["headers"] = kwargs.get("headers", {})
        captured_outbound["json"] = kwargs.get("json", {})
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": "OpenTelemetry is an observability framework.",
                        },
                        "finish_reason": "stop",
                    }
                ],
                "usage": {"prompt_tokens": 18, "completion_tokens": 6, "total_tokens": 24},
            },
        )

    with patch.object(httpx.AsyncClient, "post", new=fake_post):
        # Empty body -> re-fire original
        resp = client.post(f"/api/runs/{run_id}/spans/{span_id}/playground", json={})

    assert resp.status_code == 200, resp.text
    data = resp.json()

    # Verify exact outbound request sent to provider
    assert captured_outbound["url"] == "https://api.openai.com/v1/chat/completions"
    assert captured_outbound["headers"]["Authorization"] == "Bearer sk-test-live-key"
    assert captured_outbound["json"]["model"] == "gpt-4o"
    assert captured_outbound["json"]["temperature"] == 0.7
    assert captured_outbound["json"]["max_tokens"] == 1000
    assert len(captured_outbound["json"]["messages"]) == 2

    # Verify response schema and comparative data
    assert data["span_id"] == span_id
    assert data["run_id"] == run_id
    assert data["provider"] == "openai"
    assert data["model"] == "gpt-4o"
    assert data["temperature"] == 0.7
    assert data["max_tokens"] == 1000
    assert data["completion"]["content"] == "OpenTelemetry is an observability framework."
    assert data["completion"]["role"] == "assistant"
    assert data["completion"]["finish_reason"] == "stop"
    assert data["usage"]["total_tokens"] == 24
    assert data["original_completion"] == "Original completion from pipeline"
    assert data["original_model"] == "gpt-4o"
    assert data["original_latency_ms"] is not None


def test_playground_refire_with_parameter_and_message_overrides(
    client: TestClient, temp_db: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify overriding messages, model, temperature, and max_tokens modifies outbound call."""
    trace_id = "trace-play-002"
    span_id = "span-play-002"
    run_id = "run-play-002"

    _insert_test_span(temp_db, trace_id, span_id, run_id, system="openai", model="gpt-4o")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-override-key")

    captured_outbound: dict[str, Any] = {}

    async def fake_post(self: httpx.AsyncClient, url: str | httpx.URL, **kwargs: Any) -> httpx.Response:
        captured_outbound["url"] = str(url)
        captured_outbound["json"] = kwargs.get("json", {})
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {"role": "assistant", "content": "Modified prompt answer."},
                        "finish_reason": "stop",
                    }
                ],
                "usage": {"prompt_tokens": 10, "completion_tokens": 4, "total_tokens": 14},
            },
        )

    override_payload = {
        "model": "gpt-4o-mini",
        "temperature": 0.1,
        "max_tokens": 500,
        "top_p": 0.8,
        "messages": [
            {"role": "user", "content": "Explain quantum computing in one sentence."}
        ],
    }

    with patch.object(httpx.AsyncClient, "post", new=fake_post):
        resp = client.post(
            f"/api/runs/{run_id}/spans/{span_id}/playground",
            json=override_payload,
        )

    assert resp.status_code == 200, resp.text
    data = resp.json()

    # Verify overridden outbound call
    assert captured_outbound["json"]["model"] == "gpt-4o-mini"
    assert captured_outbound["json"]["temperature"] == 0.1
    assert captured_outbound["json"]["max_tokens"] == 500
    assert captured_outbound["json"]["top_p"] == 0.8
    assert len(captured_outbound["json"]["messages"]) == 1
    assert captured_outbound["json"]["messages"][0]["content"] == "Explain quantum computing in one sentence."

    # Verify response
    assert data["model"] == "gpt-4o-mini"
    assert data["temperature"] == 0.1
    assert data["completion"]["content"] == "Modified prompt answer."
    assert data["original_model"] == "gpt-4o"


def test_playground_refire_anthropic_span(
    client: TestClient, temp_db: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify Anthropic span re-fire targets Anthropic API with formatted system and messages."""
    trace_id = "trace-ant-003"
    span_id = "span-ant-003"
    run_id = "run-ant-003"

    _insert_test_span(
        temp_db,
        trace_id,
        span_id,
        run_id,
        system="anthropic",
        model="claude-3-5-sonnet",
        messages=[
            {"role": "system", "content": "You are a philosophy expert."},
            {"role": "user", "content": "What is epistemology?"},
        ],
    )
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-auth")

    captured_outbound: dict[str, Any] = {}

    async def fake_post(self: httpx.AsyncClient, url: str | httpx.URL, **kwargs: Any) -> httpx.Response:
        captured_outbound["url"] = str(url)
        captured_outbound["headers"] = kwargs.get("headers", {})
        captured_outbound["json"] = kwargs.get("json", {})
        return httpx.Response(
            200,
            json={
                "content": [{"type": "text", "text": "Epistemology is the theory of knowledge."}],
                "stop_reason": "end_turn",
                "usage": {"input_tokens": 12, "output_tokens": 7},
            },
        )

    with patch.object(httpx.AsyncClient, "post", new=fake_post):
        resp = client.post(f"/api/runs/{run_id}/spans/{span_id}/playground")

    assert resp.status_code == 200, resp.text
    data = resp.json()

    assert captured_outbound["url"] == "https://api.anthropic.com/v1/messages"
    assert captured_outbound["headers"]["x-api-key"] == "sk-ant-test-auth"
    assert captured_outbound["json"]["system"] == "You are a philosophy expert."
    assert captured_outbound["json"]["messages"] == [{"role": "user", "content": "What is epistemology?"}]
    assert data["provider"] == "anthropic"
    assert data["completion"]["content"] == "Epistemology is the theory of knowledge."


def test_playground_unsupported_provider_returns_4xx(
    client: TestClient, temp_db: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify span with unsupported provider returns typed 400 naming the unsupported provider."""
    trace_id = "trace-err-001"
    span_id = "span-err-001"
    run_id = "run-err-001"

    _insert_test_span(temp_db, trace_id, span_id, run_id, system="vertex_ai", model="gemini-1.5-pro")

    resp = client.post(f"/api/runs/{run_id}/spans/{span_id}/playground")
    assert resp.status_code == 400
    assert "Unsupported provider: 'vertex_ai'" in resp.json()["detail"]


def test_playground_non_chat_span_returns_4xx(client: TestClient, temp_db: Path) -> None:
    """Verify attempting to playground a non-chat span (e.g. tool execution) returns clear 400 error."""
    trace_id = "trace-tool-001"
    span_id = "span-tool-001"
    run_id = "run-tool-001"

    # Operation is execute_tool (side-effecting tool span)
    _insert_test_span(temp_db, trace_id, span_id, run_id, operation_name="execute_tool")

    resp = client.post(f"/api/runs/{run_id}/spans/{span_id}/playground")
    assert resp.status_code == 400
    detail = resp.json()["detail"]
    assert "Unsupported span type" in detail
    assert "gen_ai.operation.name = 'chat'" in detail


def test_playground_missing_api_key_returns_4xx(client: TestClient, temp_db: Path) -> None:
    """Verify missing API key returns clear 400 explaining how to add it, not a 500 stack trace."""
    trace_id = "trace-auth-001"
    span_id = "span-auth-001"
    run_id = "run-auth-001"

    _insert_test_span(temp_db, trace_id, span_id, run_id, system="openai", model="gpt-4o")

    # Ensure no key in env or file
    resp = client.post(f"/api/runs/{run_id}/spans/{span_id}/playground")
    assert resp.status_code == 400
    detail = resp.json()["detail"]
    assert "Missing API key for provider 'openai'" in detail
    assert "$OPENAI_API_KEY" in detail
    assert "~/.config/agentloupe/credentials.json" in detail


def test_playground_nonexistent_or_mismatched_span_returns_404(client: TestClient, temp_db: Path) -> None:
    """Verify non-existent span or mismatched run ID returns 404 Not Found."""
    # 1. Non-existent span
    resp1 = client.post("/api/runs/any-run/spans/nonexistent-span-id/playground")
    assert resp1.status_code == 404
    assert "not found" in resp1.json()["detail"].lower()

    # 2. Span exists but belongs to a different run ID
    trace_id = "trace-mismatch-1"
    span_id = "span-mismatch-1"
    run_id = "run-correct"
    _insert_test_span(temp_db, trace_id, span_id, run_id)

    resp2 = client.post(f"/api/runs/wrong-run-id/spans/{span_id}/playground")
    assert resp2.status_code == 404
    assert "belongs to run 'run-correct'" in resp2.json()["detail"]


def test_playground_provider_error_returned_cleanly(
    client: TestClient, temp_db: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify upstream provider HTTP error returns clear 400 message without crash."""
    trace_id = "trace-prov-err"
    span_id = "span-prov-err"
    run_id = "run-prov-err"

    _insert_test_span(temp_db, trace_id, span_id, run_id, system="openai", model="gpt-4o")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-live-key")

    async def fake_post(self: httpx.AsyncClient, url: str | httpx.URL, **kwargs: Any) -> httpx.Response:
        return httpx.Response(
            429,
            json={"error": {"message": "You exceeded your current quota, please check your plan."}},
        )

    with patch.object(httpx.AsyncClient, "post", new=fake_post):
        resp = client.post(f"/api/runs/{run_id}/spans/{span_id}/playground")

    assert resp.status_code == 400
    assert "Provider 'openai' returned HTTP 429: You exceeded your current quota" in resp.json()["detail"]
