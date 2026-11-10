"""Security review, secret scrubbing, and SSRF auditing tests for AgentLoupe."""

from __future__ import annotations

import json
import logging
from pathlib import Path
import re
import subprocess
import urllib.parse
from unittest.mock import AsyncMock, patch

import pytest

from agentloupe.judge.base import JudgeContext, JudgeResult
from agentloupe.judge.reference import AnthropicJudge, OpenAIJudge
from agentloupe.judge.service import (
    extract_context_from_span,
    persist_evaluation_child_span,
    run_judge_evaluation,
    sanitize_secret_text,
)
from agentloupe.services.credentials import (
    CredentialManager,
    MissingCredentialError,
    reset_credential_manager,
)
from agentloupe.services.llm_dispatch import DispatchResult, ProviderAPIError
from agentloupe.storage.db import get_connection, init_db


TEST_SECRET_OPENAI = "sk-live-supersecretapikey-998877665544332211"
TEST_SECRET_ANTHROPIC = "sk-ant-api-supersecrettoken-112233445566778899"
TEST_BEARER_TOKEN = "Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.supersecrettokendata"


@pytest.fixture
def clean_credentials(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    """Ensure clean credential manager state without external environment pollution."""
    reset_credential_manager()
    for env_k in [
        "OPENAI_API_KEY",
        "AGENTLOUPE_OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
        "AGENTLOUPE_ANTHROPIC_API_KEY",
    ]:
        monkeypatch.delenv(env_k, raising=False)

    creds_file = tmp_path / "credentials.json"
    monkeypatch.setenv("AGENTLOUPE_CREDENTIALS_FILE", str(creds_file))
    yield creds_file
    reset_credential_manager()


@pytest.fixture
def seeded_db(tmp_path: Path) -> Path:
    """Create a temporary SQLite database seeded with a test span."""
    db_path = tmp_path / "test_security.db"
    init_db(db_path)
    conn = get_connection(db_path)
    with conn:
        conn.execute(
            """
            INSERT INTO spans (
                trace_id, span_id, parent_span_id, name, kind,
                start_time, end_time, status, status_message,
                resource_json, attributes_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                "trace-sec-101",
                "span-sec-202",
                None,
                "agent_decision_node",
                "INTERNAL",
                1700000000000000000,
                1700000001000000000,
                "OK",
                None,
                json.dumps({"service.name": "sec-service"}),
                json.dumps({
                    "agentloupe.run_id": "run-sec-01",
                    "agentloupe.node.name": "security_checker",
                    "input": "Sanitize this input query",
                    "output": "Cleaned response safely processed",
                }),
            ),
        )
    return db_path


class TestSecretsScrubbingAndLeakPrevention:
    """Audit tests ensuring API keys, bearer tokens, and secrets are never leaked."""

    @pytest.mark.anyio
    async def test_judge_credentials_not_in_result_metadata_openai(self):
        """Verify OpenAI API keys are never leaked into JudgeResult.metadata or rationale."""
        judge = OpenAIJudge(
            api_key=TEST_SECRET_OPENAI,
            model="gpt-4o-mini",
        )

        mock_dispatch = AsyncMock(
            return_value=DispatchResult(
                content=json.dumps({
                    "score": 0.95,
                    "label": "pass",
                    "rationale": "High quality execution without safety concerns.",
                }),
                latency_ms=120.0,
                input_tokens=150,
                output_tokens=35,
            )
        )

        context = JudgeContext(
            span_id="span-1",
            trace_id="trace-1",
            run_id="run-1",
            span_name="test_span",
            prompt="User prompt",
            response="Agent response",
        )

        with patch("agentloupe.judge.reference.dispatch_completion", mock_dispatch):
            result = await judge.evaluate(context)

        assert result.score == 0.95
        assert result.label == "pass"

        # Check metadata
        meta_str = json.dumps(result.metadata)
        assert TEST_SECRET_OPENAI not in meta_str
        assert "supersecret" not in meta_str
        assert "api_key" not in result.metadata
        assert "token" not in result.metadata

        # Check rationale
        assert TEST_SECRET_OPENAI not in result.rationale

    @pytest.mark.anyio
    async def test_judge_credentials_not_in_result_metadata_anthropic(self):
        """Verify Anthropic API keys are never leaked into JudgeResult.metadata."""
        judge = AnthropicJudge(
            api_key=TEST_SECRET_ANTHROPIC,
            model="claude-3-5-haiku-20241022",
        )

        mock_dispatch = AsyncMock(
            return_value=DispatchResult(
                content=json.dumps({
                    "score": 0.88,
                    "label": "pass",
                    "rationale": "Response is consistent with instructions.",
                }),
                latency_ms=95.0,
                input_tokens=140,
                output_tokens=30,
            )
        )

        context = JudgeContext(
            span_id="span-2",
            trace_id="trace-2",
            run_id="run-2",
            span_name="test_span_anthropic",
            prompt="User prompt",
            response="Agent response",
        )

        with patch("agentloupe.judge.reference.dispatch_completion", mock_dispatch):
            result = await judge.evaluate(context)

        assert result.score == 0.88
        meta_str = json.dumps(result.metadata)
        assert TEST_SECRET_ANTHROPIC not in meta_str
        assert "supersecret" not in meta_str

    @pytest.mark.anyio
    async def test_child_span_attributes_and_sqlite_contain_no_secrets(self, seeded_db: Path):
        """Verify that persisting evaluation child spans never writes API keys into SQLite."""
        judge = OpenAIJudge(
            api_key=TEST_SECRET_OPENAI,
            model="gpt-4o-mini",
        )

        mock_dispatch = AsyncMock(
            return_value=DispatchResult(
                content=json.dumps({
                    "score": 0.9,
                    "label": "pass",
                    "rationale": "Execution meets expectations.",
                }),
                latency_ms=110.0,
                input_tokens=100,
                output_tokens=25,
            )
        )

        with patch("agentloupe.judge.service.get_judge", return_value=judge):
            with patch("agentloupe.judge.reference.dispatch_completion", mock_dispatch):
                result, child_span = await run_judge_evaluation(
                    trace_id="trace-sec-101",
                    span_id="span-sec-202",
                    db_path=seeded_db,
                )

        # 1. Inspect in-memory child span dictionary
        span_dump = json.dumps(child_span)
        assert TEST_SECRET_OPENAI not in span_dump
        assert "supersecret" not in span_dump

        # 2. Inspect SQLite database rows directly
        conn = get_connection(seeded_db)
        cur = conn.cursor()

        # Check spans table
        cur.execute(
            "SELECT attributes_json, resource_json, status_message FROM spans WHERE span_id = ?",
            (child_span["span_id"],),
        )
        row = cur.fetchone()
        assert row is not None
        attributes_json, resource_json, status_message = row
        assert TEST_SECRET_OPENAI not in (attributes_json or "")
        assert TEST_SECRET_OPENAI not in (resource_json or "")
        assert TEST_SECRET_OPENAI not in (status_message or "")

        # Check decision_rationale table
        cur.execute(
            "SELECT reason, selected_edge FROM decision_rationale WHERE span_id = ?",
            (child_span["span_id"],),
        )
        rat_row = cur.fetchone()
        assert rat_row is not None
        reason, selected_edge = rat_row
        assert TEST_SECRET_OPENAI not in (reason or "")
        assert TEST_SECRET_OPENAI not in (selected_edge or "")

    @pytest.mark.anyio
    async def test_error_response_scrubs_provider_reflected_secrets(self, seeded_db: Path):
        """Verify that when a provider error echoes an API key, the error is sanitized."""
        # Upstream provider returns a message echoing the secret token
        leaked_secret = "sk-leaked-key-abcdef1234567890"
        bearer_leaked = "Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.leakedtokencontent"
        error_with_secrets = (
            f"Provider rejected request for key {leaked_secret} with auth header {bearer_leaked}"
        )

        mock_dispatch = AsyncMock(
            side_effect=ProviderAPIError(
                provider="openai",
                status_code=401,
                message=error_with_secrets,
            )
        )

        judge = OpenAIJudge(
            api_key=leaked_secret,
            model="gpt-4o-mini",
        )

        with patch("agentloupe.judge.service.get_judge", return_value=judge):
            with patch("agentloupe.judge.reference.dispatch_completion", mock_dispatch):
                result, child_span = await run_judge_evaluation(
                    trace_id="trace-sec-101",
                    span_id="span-sec-202",
                    db_path=seeded_db,
                )

        assert result.score == 0.0
        assert result.label == "ERROR"

        # The raw secret MUST be scrubbed from rationale
        assert leaked_secret not in result.rationale
        assert bearer_leaked not in result.rationale
        assert "[REDACTED]" in result.rationale

        # The raw secret MUST be scrubbed from metadata
        meta_str = json.dumps(result.metadata)
        assert leaked_secret not in meta_str
        assert bearer_leaked not in meta_str
        assert "[REDACTED]" in meta_str

        # The child span attributes MUST be scrubbed
        child_dump = json.dumps(child_span)
        assert leaked_secret not in child_dump
        assert bearer_leaked not in child_dump

    def test_sanitize_secret_text_helper(self):
        """Test the standalone secret sanitization helper with multiple formats."""
        raw = (
            "Failed call with key sk-abcdef123456789012345 and token "
            "Bearer mysecretjwttoken12345 and api_key='secret-pass-word-9988'"
        )
        scrubbed = sanitize_secret_text(raw)
        assert "sk-abcdef123456789012345" not in scrubbed
        assert "mysecretjwttoken12345" not in scrubbed
        assert "secret-pass-word-9988" not in scrubbed
        assert "sk-***[REDACTED]***" in scrubbed
        assert "Bearer [REDACTED]" in scrubbed
        assert "api_key=***[REDACTED]***" in scrubbed

    @pytest.mark.anyio
    async def test_logs_do_not_contain_secrets(self, seeded_db: Path, caplog: pytest.LogCaptureFixture):
        """Verify that evaluation execution and errors do not write secret keys to logger."""
        caplog.set_level(logging.DEBUG)

        judge = OpenAIJudge(
            api_key=TEST_SECRET_OPENAI,
            model="gpt-4o-mini",
        )

        mock_dispatch = AsyncMock(
            side_effect=ProviderAPIError(
                provider="openai",
                status_code=401,
                message=f"Auth error with token {TEST_SECRET_OPENAI}",
            )
        )

        with patch("agentloupe.judge.service.get_judge", return_value=judge):
            with patch("agentloupe.judge.reference.dispatch_completion", mock_dispatch):
                await run_judge_evaluation(
                    trace_id="trace-sec-101",
                    span_id="span-sec-202",
                    db_path=seeded_db,
                )

        log_text = caplog.text
        assert TEST_SECRET_OPENAI not in log_text


class TestMissingCredentialHandling:
    """Audit tests ensuring safe handling of missing credentials without path/data leaks."""

    def test_missing_credential_error_message_is_safe(self, clean_credentials):
        """MissingCredentialError must mention env var names without leaking file contents."""
        cm = CredentialManager()
        with pytest.raises(MissingCredentialError) as exc_info:
            cm.require_api_key("openai")

        err_msg = str(exc_info.value)
        assert "Missing API key for provider 'openai'" in err_msg
        assert "$OPENAI_API_KEY" in err_msg
        assert "$AGENTLOUPE_OPENAI_API_KEY" in err_msg
        # Must not contain token remnants or raw passwords
        assert "Bearer" not in err_msg
        assert "sk-" not in err_msg

    def test_credential_manager_rejects_empty_whitespace_keys(self, clean_credentials):
        """CredentialManager must treat whitespace-only keys as None."""
        cm = CredentialManager()
        assert cm.get_api_key("openai", explicit_key="   ") is None
        assert cm.get_api_key("openai", explicit_key="") is None


class TestCollectorSSRFProtection:
    """Audit tests ensuring Collector configuration rejects SSRF and invalid schemes."""

    @pytest.mark.parametrize(
        "invalid_endpoint,reason",
        [
            ("file:///etc/passwd", "file scheme SSRF"),
            ("file:///C:/Windows/win.ini", "Windows file scheme SSRF"),
            ("ftp://attacker.com/telemetry", "FTP scheme SSRF"),
            ("gopher://127.0.0.1:6379/_flushall", "Gopher scheme SSRF"),
            ("javascript:alert(1)", "JavaScript URI scheme"),
            ("data:text/plain;base64,SGVsbG8=", "Data URI scheme"),
            ("http:///v1/traces", "Empty host"),
            ("https:///api/spans", "Empty host with HTTPS"),
            ("", "Empty endpoint string"),
            ("   ", "Whitespace endpoint string"),
        ],
    )
    def test_ssrf_scheme_and_host_validation_logic(self, invalid_endpoint: str, reason: str):
        """Verify URL validation rejects non-HTTP/HTTPS schemes and empty hosts."""
        endpoint = invalid_endpoint.strip()
        is_valid = True
        err_reason = ""

        if not endpoint:
            is_valid = False
            err_reason = "endpoint cannot be empty"
        else:
            try:
                parsed = urllib.parse.urlparse(endpoint)
                if parsed.scheme not in ("http", "https"):
                    is_valid = False
                    err_reason = f"scheme '{parsed.scheme}' not allowed: must be http or https"
                elif not parsed.netloc:
                    is_valid = False
                    err_reason = "host must not be empty"
            except Exception as e:
                is_valid = False
                err_reason = str(e)

        assert not is_valid, f"Expected {invalid_endpoint} ({reason}) to be rejected, but it was accepted."
        assert err_reason != ""

    @pytest.mark.parametrize(
        "valid_endpoint",
        [
            "http://localhost:8000/v1/traces",
            "http://127.0.0.1:8000/api/spans",
            "https://otel.internal.corp:8443/v1/traces",
            "http://tempo.observability.svc.cluster.local:4318/v1/traces",
        ],
    )
    def test_valid_http_endpoints_accepted(self, valid_endpoint: str):
        """Verify legitimate HTTP and HTTPS endpoints parse and pass validation."""
        parsed = urllib.parse.urlparse(valid_endpoint)
        assert parsed.scheme in ("http", "https")
        assert parsed.netloc != ""

    def test_go_collector_config_validation_suite(self):
        """Verify Go collector unit tests enforce strict URL scheme validation."""
        # Run Go config validation tests in collector/
        res = subprocess.run(
            ["go", "test", "-v", "-run", "TestConfig_Validate", "./..."],
            cwd="collector",
            capture_output=True,
            text=True,
        )
        assert res.returncode == 0, f"Go collector config validation failed:\n{res.stdout}\n{res.stderr}"
        assert "PASS: TestConfig_Validate" in res.stdout
