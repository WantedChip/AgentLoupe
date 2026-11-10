"""Reference LLM-as-Judge implementations for OpenAI-compatible and Anthropic models."""

from __future__ import annotations

import json
import logging
import re
from typing import Any

import httpx

from agentloupe.judge.base import JudgeContext, JudgeEvaluator, JudgeResult
from agentloupe.models.playground import PlaygroundMessage
from agentloupe.services.credentials import CredentialManager, MissingCredentialError, get_credential_manager
from agentloupe.services.llm_dispatch import dispatch_completion

logger = logging.getLogger(__name__)

DEFAULT_JUDGE_RUBRIC = """\
Evaluate the agent's output given the prompt/input and trace context.
Evaluation Criteria:
1. Correctness: Is the response factually accurate, logically sound, and free of hallucinations?
2. Relevance: Does the output directly and appropriately address the input/task?
3. Completeness: Are all required instructions and constraints addressed?
4. Quality & Tone: Is the output clear, coherent, professional, and well-structured?

Score Scale:
- 0.9 - 1.0: Outstanding / fully correct and comprehensive (PASS)
- 0.7 - 0.89: Acceptable / mostly correct with minor omissions (PASS)
- 0.5 - 0.69: Flawed / partially incorrect or incomplete (FAIL)
- 0.0 - 0.49: Poor / completely incorrect, evasive, or counterproductive (FAIL)

Respond ONLY with a valid JSON object matching this schema:
{
  "score": <float between 0.0 and 1.0>,
  "label": <"pass" if score >= 0.7 else "fail">,
  "rationale": <concise 1-3 sentence explanation justifying the score>
}
"""

DEFAULT_SYSTEM_PROMPT = (
    "You are an impartial, highly rigorous AI Judge. Your task is to evaluate the provided "
    "agent execution output against the rubric. You MUST output ONLY valid JSON without "
    "any markdown commentary, conversational introduction, or extra text."
)


def _format_evaluation_prompt(context: JudgeContext, rubric: str) -> str:
    """Format the evaluation prompt combining context, inputs, outputs, and rubric."""
    prompt_text = context.prompt if context.prompt is not None else "(no input prompt recorded)"
    response_text = context.response if context.response is not None else "(no output response recorded)"

    parts = [
        "## Trace Context",
        f"- Target Span Name: {context.span_name}",
        f"- Span ID: {context.span_id}",
        f"- Trace ID: {context.trace_id}",
        "",
        "## Input / Prompt",
        prompt_text,
        "",
        "## Agent Output / Response",
        response_text,
    ]

    # Include meaningful attributes if available
    relevant_attrs = {
        k: v for k, v in context.attributes.items()
        if not k.startswith("otel.") and k not in ("span_id", "trace_id", "run_id")
    }
    if relevant_attrs:
        parts.extend([
            "",
            "## Key Execution Attributes",
            json.dumps(relevant_attrs, ensure_ascii=False, indent=2),
        ])

    parts.extend([
        "",
        "## Evaluation Rubric",
        rubric,
    ])

    return "\n".join(parts)


def _parse_judge_json_response(content: str, model_name: str, rubric: str) -> JudgeResult:
    """Safely parse JSON response from LLM judge into a structured JudgeResult."""
    text = content.strip()

    # Strip code block wrappers if present (e.g. ```json ... ```)
    if "```" in text:
        match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", text, re.IGNORECASE)
        if match:
            text = match.group(1).strip()

    parsed_json = False
    data: dict[str, Any] = {}
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            parsed_json = True
    except Exception:
        pass

    if parsed_json:
        score_val = data.get("score")
        try:
            score = float(score_val) if score_val is not None else 0.5
        except (ValueError, TypeError):
            score = 0.5

        label = str(data.get("label") or ("pass" if score >= 0.7 else "fail")).strip().lower()
        rationale = str(data.get("rationale") or "").strip()
    else:
        # Fallback heuristic regex extraction for models that output surrounding commentary
        score_m = re.search(r'"score"\s*:\s*([0-9.]+)', text)
        label_m = re.search(r'"label"\s*:\s*"([^"]+)"', text, re.IGNORECASE)
        rationale_m = re.search(r'"rationale"\s*:\s*"([^"]+)"', text)

        try:
            score = float(score_m.group(1)) if score_m else 0.5
        except (ValueError, TypeError):
            score = 0.5

        label = label_m.group(1).lower() if label_m else ("pass" if score >= 0.7 else "fail")
        rationale = rationale_m.group(1) if rationale_m else text[:400]

    # Clamp score to [0.0, 1.0]
    score = max(0.0, min(1.0, score))
    if not rationale:
        rationale = f"Evaluated output with score {score:.2f} ({label})."

    return JudgeResult(
        score=round(score, 3),
        label=label,
        rationale=rationale,
        rubric=rubric,
        model=model_name,
        metadata={
            "parsed_json": parsed_json,
            "raw_response": content if not parsed_json else None,
        },
    )


class OpenAIJudge(JudgeEvaluator):
    """Reference LLM-as-Judge using OpenAI or OpenAI-compatible endpoints.

    Supports OpenAI (e.g. gpt-4o, gpt-4o-mini) and local OpenAI-compatible endpoints
    such as Ollama, vLLM, and LMStudio with zero runtime dependencies beyond httpx.

    Strictly follows an 'Off by default' posture: zero outbound network calls are made
    at import or instantiation time. Network calls are only initiated on explicit
    on-demand evaluate() calls.
    """

    def __init__(
        self,
        name: str = "openai",
        model: str = "gpt-4o-mini",
        rubric: str = DEFAULT_JUDGE_RUBRIC,
        system_prompt: str | None = None,
        api_key: str | None = None,
        base_url: str | None = None,
        temperature: float = 0.0,
        credential_manager: CredentialManager | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._name = name.lower().strip()
        self.model = model
        self.rubric = rubric
        self.system_prompt = system_prompt or DEFAULT_SYSTEM_PROMPT
        self._explicit_api_key = api_key
        self._explicit_base_url = base_url
        self.temperature = temperature
        self._credential_manager = credential_manager
        self._http_client = http_client

    @property
    def name(self) -> str:
        return self._name

    def _get_cm(self) -> CredentialManager:
        return self._credential_manager or get_credential_manager()

    def is_configured(self) -> bool:
        """Check whether credentials or endpoint are configured without making network calls."""
        if self._explicit_api_key:
            return True
        provider_key = "openai" if self._name == "openai" else self._name
        if provider_key in ("ollama", "vllm", "openai_compatible"):
            return True
        cm = self._get_cm()
        return cm.get_api_key(provider_key) is not None

    async def evaluate(self, context: JudgeContext) -> JudgeResult:
        """Execute on-demand evaluation of target span context."""
        cm = self._get_cm()
        provider_key = "openai" if self._name == "openai" else self._name

        # Resolve credentials
        api_key = self._explicit_api_key or cm.get_api_key(provider_key)
        # Ollama / local endpoints do not strictly require an API key
        if not api_key and provider_key not in ("ollama", "vllm", "openai_compatible"):
            raise MissingCredentialError(provider_key, cm.get_provider_env_vars(provider_key))

        base_url = self._explicit_base_url or cm.get_base_url(provider_key)

        prompt_body = _format_evaluation_prompt(context, self.rubric)
        messages = [
            PlaygroundMessage(role="system", content=self.system_prompt),
            PlaygroundMessage(role="user", content=prompt_body),
        ]

        dispatch_provider = "openai"
        if provider_key in ("ollama", "vllm", "openai_compatible"):
            dispatch_provider = provider_key

        result = await dispatch_completion(
            provider=dispatch_provider,
            model=self.model,
            messages=messages,
            temperature=self.temperature,
            api_key=api_key or "local",
            base_url=base_url,
            client=self._http_client,
        )

        judge_result = _parse_judge_json_response(result.content, self.model, self.rubric)
        judge_result.metadata["latency_ms"] = result.latency_ms
        judge_result.metadata["input_tokens"] = result.input_tokens
        judge_result.metadata["output_tokens"] = result.output_tokens
        return judge_result


class AnthropicJudge(JudgeEvaluator):
    """Reference LLM-as-Judge using Anthropic Claude models.

    Strictly follows an 'Off by default' posture: zero outbound network calls are made
    until an explicit on-demand evaluate() call is executed.
    """

    def __init__(
        self,
        name: str = "anthropic",
        model: str = "claude-3-5-haiku-20241022",
        rubric: str = DEFAULT_JUDGE_RUBRIC,
        system_prompt: str | None = None,
        api_key: str | None = None,
        base_url: str | None = None,
        temperature: float = 0.0,
        credential_manager: CredentialManager | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._name = name.lower().strip()
        self.model = model
        self.rubric = rubric
        self.system_prompt = system_prompt or DEFAULT_SYSTEM_PROMPT
        self._explicit_api_key = api_key
        self._explicit_base_url = base_url
        self.temperature = temperature
        self._credential_manager = credential_manager
        self._http_client = http_client

    @property
    def name(self) -> str:
        return self._name

    def _get_cm(self) -> CredentialManager:
        return self._credential_manager or get_credential_manager()

    def is_configured(self) -> bool:
        """Check whether Anthropic credentials are configured without network calls."""
        if self._explicit_api_key:
            return True
        return self._get_cm().get_api_key("anthropic") is not None

    async def evaluate(self, context: JudgeContext) -> JudgeResult:
        """Execute on-demand evaluation of target span context."""
        cm = self._get_cm()
        api_key = self._explicit_api_key or cm.get_api_key("anthropic")
        if not api_key:
            raise MissingCredentialError("anthropic", cm.get_provider_env_vars("anthropic"))

        base_url = self._explicit_base_url or cm.get_base_url("anthropic")

        prompt_body = _format_evaluation_prompt(context, self.rubric)
        messages = [
            PlaygroundMessage(role="system", content=self.system_prompt),
            PlaygroundMessage(role="user", content=prompt_body),
        ]

        result = await dispatch_completion(
            provider="anthropic",
            model=self.model,
            messages=messages,
            temperature=self.temperature,
            api_key=api_key,
            base_url=base_url,
            client=self._http_client,
        )

        judge_result = _parse_judge_json_response(result.content, self.model, self.rubric)
        judge_result.metadata["latency_ms"] = result.latency_ms
        judge_result.metadata["input_tokens"] = result.input_tokens
        judge_result.metadata["output_tokens"] = result.output_tokens
        return judge_result
