"""Pluggable LLM-as-Judge scoring hook for AgentLoupe traces and spans."""

from agentloupe.judge.base import (
    JudgeContext,
    JudgeEvaluator,
    JudgeResult,
)
from agentloupe.judge.reference import (
    DEFAULT_JUDGE_RUBRIC,
    AnthropicJudge,
    OpenAIJudge,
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
    sanitize_secret_text,
)

__all__ = [
    "JudgeContext",
    "JudgeResult",
    "JudgeEvaluator",
    "OpenAIJudge",
    "AnthropicJudge",
    "DEFAULT_JUDGE_RUBRIC",
    "JudgeRegistry",
    "get_registry",
    "register_judge",
    "get_judge",
    "list_judges",
    "reset_registry",
    "run_judge_evaluation",
    "persist_evaluation_child_span",
    "extract_context_from_span",
    "sanitize_secret_text",
    "SpanNotFoundError",
    "JudgeNotFoundError",
]
