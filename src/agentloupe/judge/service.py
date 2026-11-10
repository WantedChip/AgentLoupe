"""Evaluation runner and child span recording service for LLM-as-Judge scoring."""

from __future__ import annotations

import json
import logging
from pathlib import Path
import re
import secrets
import time
from typing import Any, Callable

from agentloupe.judge.base import JudgeContext, JudgeEvaluator, JudgeResult
from agentloupe.judge.reference import (
    DEFAULT_MAX_INPUT_LENGTH,
    DEFAULT_MAX_OUTPUT_LENGTH,
    TRUNCATION_MARKER,
    AnthropicJudge,
    OpenAIJudge,
    truncate_text,
)
from agentloupe.judge.registry import get_judge, get_registry
from agentloupe.services.credentials import MissingCredentialError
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
from agentloupe.storage.db import get_connection, get_db_path, get_span_details, init_db

logger = logging.getLogger(__name__)


class SpanNotFoundError(Exception):
    """Raised when the requested target span cannot be found in storage."""

    def __init__(self, span_id: str) -> None:
        self.span_id = span_id
        super().__init__(f"Target span '{span_id}' not found in storage.")


class JudgeNotFoundError(Exception):
    """Raised when no registered evaluator matches the requested judge identifier."""

    def __init__(self, judge_name: str | None) -> None:
        self.judge_name = judge_name
        super().__init__(f"No judge evaluator registered for name: '{judge_name}'.")


def sanitize_secret_text(text: str | None) -> str:
    """Scrub sensitive credentials, API keys, and bearer tokens from text."""
    if text is None:
        return ""
    # Redact standard API key formats (sk-..., Bearer ...)
    text = re.sub(r"\b(sk-[a-zA-Z0-9_\-]{8,})\b", "sk-***[REDACTED]***", text)
    text = re.sub(r"(Bearer\s+)[a-zA-Z0-9_\-\.]{8,}", r"\1[REDACTED]", text, flags=re.IGNORECASE)
    text = re.sub(
        r"(api[_-]?key|token|secret|password)\s*[:=]\s*['\"]?[a-zA-Z0-9_\-\.]{8,}['\"]?",
        r"\1=***[REDACTED]***",
        text,
        flags=re.IGNORECASE,
    )
    return text


def extract_context_from_span(
    span: dict[str, Any],
    max_input_length: int = DEFAULT_MAX_INPUT_LENGTH,
    max_output_length: int = DEFAULT_MAX_OUTPUT_LENGTH,
) -> tuple[str | None, str | None]:
    """Extract prompt/input and response/output text from a span's events and attributes.

    Returns:
        (prompt_text, response_text) capped to safe max lengths.
    """
    prompt: str | None = None
    response: str | None = None

    # 1. Search chronological span events
    events = span.get("events") or []
    for ev in events:
        ev_name = ev.get("name", "")
        ev_attrs = ev.get("attributes") or {}

        if ev_name == "gen_ai.content.prompt":
            p = ev_attrs.get("content") or ev_attrs.get("text") or ev_attrs.get("prompt")
            if p and not prompt:
                prompt = str(p)
        elif ev_name in ("gen_ai.content.completion", "gen_ai.content.chunk"):
            r = ev_attrs.get("content") or ev_attrs.get("text") or ev_attrs.get("completion")
            if r and not response:
                response = str(r)

    # 2. Check direct span attributes
    attrs = span.get("attributes") or {}

    if not prompt:
        candidate_prompt = (
            attrs.get("gen_ai.prompt")
            or attrs.get("agentloupe.input")
            or attrs.get("input")
            or attrs.get("prompt")
            or attrs.get("agentloupe.mcp.arguments")
        )
        if candidate_prompt:
            prompt = candidate_prompt if isinstance(candidate_prompt, str) else json.dumps(candidate_prompt, ensure_ascii=False)

    if not response:
        candidate_response = (
            attrs.get("gen_ai.completion")
            or attrs.get("agentloupe.output")
            or attrs.get("output")
            or attrs.get("response")
            or attrs.get("final_result")
            or attrs.get("agentloupe.mcp.result")
        )
        if candidate_response:
            response = candidate_response if isinstance(candidate_response, str) else json.dumps(candidate_response, ensure_ascii=False)

    # 3. Fallback for node or custom spans: format readable representation
    if not prompt and not response:
        node_name = attrs.get("agentloupe.node.name") or span.get("name")
        summary_parts = [f"Span: {node_name}"]
        if attrs:
            clean_attrs = {k: v for k, v in attrs.items() if not k.startswith("otel.")}
            summary_parts.append(json.dumps(clean_attrs, ensure_ascii=False, indent=2))
        prompt = "\n".join(summary_parts)
        response = span.get("status_message") or f"Executed with status {span.get('status', 'OK')}"

    # Enforce safe payload length truncation
    prompt = truncate_text(prompt, max_input_length)
    response = truncate_text(response, max_output_length)

    return prompt, response


def persist_evaluation_child_span(
    child_span: dict[str, Any],
    result: JudgeResult,
    db_path: str | Path | None = None,
) -> None:
    """Persist the evaluation child span and its attached rationale to SQLite storage."""
    db_resolved = get_db_path(db_path)
    init_db(db_resolved)
    conn = get_connection(db_resolved)

    try:
        with conn:
            resource_json = (
                json.dumps(child_span.get("resource", {}), ensure_ascii=False)
                if isinstance(child_span.get("resource"), dict)
                else str(child_span.get("resource", "{}"))
            )
            attributes_json = (
                json.dumps(child_span.get("attributes", {}), ensure_ascii=False)
                if isinstance(child_span.get("attributes"), dict)
                else str(child_span.get("attributes", "{}"))
            )

            conn.execute(
                """
                INSERT OR REPLACE INTO spans (
                    trace_id, span_id, parent_span_id, name, kind,
                    start_time, end_time, status, status_message,
                    resource_json, attributes_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    child_span["trace_id"],
                    child_span["span_id"],
                    child_span["parent_span_id"],
                    child_span["name"],
                    child_span.get("kind", "INTERNAL"),
                    int(child_span["start_time"]),
                    int(child_span["end_time"]) if child_span.get("end_time") else None,
                    child_span.get("status", "OK"),
                    child_span.get("status_message"),
                    resource_json,
                    attributes_json,
                ),
            )

            # Persist attached rationale to decision_rationale table
            run_id = (
                child_span.get("run_id")
                or child_span.get("attributes", {}).get(AGENTLOUPE_RUN_ID)
                or child_span["trace_id"]
            )
            judge_name = child_span.get("attributes", {}).get(AGENTLOUPE_JUDGE_NAME, "judge")
            st_nano = int(child_span["start_time"])
            created_at_ms = int(st_nano / 1_000_000) if st_nano > 10**14 else st_nano

            conn.execute(
                """
                INSERT OR REPLACE INTO decision_rationale (
                    span_id, run_id, node_name, selected_edge, reason, confidence, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    child_span["span_id"],
                    run_id,
                    f"judge:{judge_name}",
                    result.label,
                    result.rationale,
                    result.score,
                    created_at_ms,
                ),
            )
    finally:
        conn.close()


async def run_judge_evaluation(
    trace_id: str,
    span_id: str,
    *,
    judge_name: str | None = None,
    rubric: str | None = None,
    model: str | None = None,
    db_path: str | Path | None = None,
    broadcast_callback: Callable[[dict[str, Any]], Any] | None = None,
) -> tuple[JudgeResult, dict[str, Any]]:
    """Execute on-demand LLM-as-Judge evaluation on a target span.

    Steps:
    1. Retrieve the target span details from SQLite storage.
    2. Extract the prompt/input and response/output context.
    3. Resolve the configured JudgeEvaluator.
    4. Execute on-demand evaluation without side-effects.
    5. Record the score and rationale as an immutable linked child span (gen_ai.evaluation).
    6. Persist the child span to SQLite storage and optionally broadcast via WebSocket.

    Returns:
        tuple of (JudgeResult, child_span_dict)
    """
    db_resolved = get_db_path(db_path)
    span_details = get_span_details(span_id, db_path=db_resolved)

    if span_details is None:
        raise SpanNotFoundError(span_id)

    # 1. Extract context
    prompt, response = extract_context_from_span(span_details)
    run_id = span_details.get("run_id") or span_details.get("attributes", {}).get("agentloupe.run_id") or trace_id

    context = JudgeContext(
        span_id=span_id,
        trace_id=trace_id,
        run_id=run_id,
        span_name=span_details.get("name", "span"),
        prompt=prompt,
        response=response,
        attributes=span_details.get("attributes", {}),
        events=span_details.get("events", []),
    )

    # 2. Resolve evaluator
    evaluator: JudgeEvaluator | None = None
    if judge_name:
        evaluator = get_judge(judge_name)
    else:
        evaluator = get_judge()

    if evaluator is None:
        raise JudgeNotFoundError(judge_name)

    # 3. Apply optional overrides (rubric / model)
    if rubric or model:
        if isinstance(evaluator, OpenAIJudge):
            evaluator = OpenAIJudge(
                name=evaluator.name,
                model=model or evaluator.model,
                rubric=rubric or evaluator.rubric,
                system_prompt=evaluator.system_prompt,
                api_key=evaluator._explicit_api_key,
                base_url=evaluator._explicit_base_url,
                temperature=evaluator.temperature,
                credential_manager=evaluator._credential_manager,
                http_client=evaluator._http_client,
            )
        elif isinstance(evaluator, AnthropicJudge):
            evaluator = AnthropicJudge(
                name=evaluator.name,
                model=model or evaluator.model,
                rubric=rubric or evaluator.rubric,
                system_prompt=evaluator.system_prompt,
                api_key=evaluator._explicit_api_key,
                base_url=evaluator._explicit_base_url,
                temperature=evaluator.temperature,
                credential_manager=evaluator._credential_manager,
                http_client=evaluator._http_client,
            )

    start_time_nano = int(time.time() * 1_000_000_000)
    eval_error: Exception | None = None
    result: JudgeResult

    # 4. Execute evaluation with resilient fault handling
    try:
        result = await evaluator.evaluate(context)
    except MissingCredentialError:
        # Re-raise explicit configuration errors so API caller receives HTTP 400
        raise
    except Exception as exc:
        eval_error = exc
        raw_error = str(exc)
        sanitized_msg = sanitize_secret_text(raw_error)
        logger.warning("LLM Judge evaluation failed for span %s: %s", span_id, sanitized_msg)
        resolved_model = getattr(evaluator, "model", model or "unknown")
        resolved_rubric = getattr(evaluator, "rubric", rubric or "standard")
        status_code = getattr(exc, "status_code", None)

        result = JudgeResult(
            score=0.0,
            label="ERROR",
            rationale=f"Evaluation failed: {sanitized_msg}",
            rubric=resolved_rubric,
            model=resolved_model,
            metadata={
                "error": sanitized_msg,
                "error_type": type(exc).__name__,
                "status_code": status_code,
            },
        )

    end_time_nano = int(time.time() * 1_000_000_000)

    is_error = eval_error is not None or result.label.upper() == "ERROR"
    child_status = "ERROR" if is_error else "OK"
    child_status_message = sanitize_secret_text(str(eval_error)) if eval_error else (result.rationale if is_error else None)

    # 5. Format immutable linked child span
    child_span_id = secrets.token_hex(8)
    resolved_judge_name = getattr(evaluator, "name", judge_name or "judge")

    child_attributes: dict[str, Any] = {
        GEN_AI_EVALUATION_SCORE: result.score,
        GEN_AI_EVALUATION_LABEL: result.label,
        GEN_AI_EVALUATION_RATIONALE: result.rationale,
        GEN_AI_EVALUATION_RUBRIC: result.rubric,
        GEN_AI_EVALUATION_MODEL: result.model,
        AGENTLOUPE_JUDGE_NAME: resolved_judge_name,
        AGENTLOUPE_TARGET_SPAN_ID: span_id,
        AGENTLOUPE_RUN_ID: run_id,
    }

    # Add metadata attributes
    for mk, mv in result.metadata.items():
        if mv is not None and isinstance(mv, (str, int, float, bool)):
            child_attributes[f"agentloupe.judge.meta.{mk}"] = mv

    child_span_dict: dict[str, Any] = {
        "trace_id": trace_id,
        "span_id": child_span_id,
        "parent_span_id": span_id,  # Linked directly to target span!
        "name": GEN_AI_EVALUATION,
        "kind": "INTERNAL",
        "start_time": start_time_nano,
        "end_time": end_time_nano,
        "status": child_status,
        "status_message": child_status_message,
        "resource": span_details.get("resource", {}),
        "attributes": child_attributes,
        "run_id": run_id,
        "events": [],
    }

    # 6. Persist child span to SQLite
    persist_evaluation_child_span(child_span_dict, result, db_path=db_resolved)

    # 7. Broadcast via WebSocket if callback is provided
    if broadcast_callback:
        try:
            res = broadcast_callback(child_span_dict)
            if hasattr(res, "__await__"):
                await res
        except Exception as exc:
            logger.debug("Failed to broadcast judge evaluation child span: %s", exc)

    return result, child_span_dict
