"""LLM dispatch service and provider adapters for AgentLoupe Playground."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import logging
import time
from typing import Any, Protocol, runtime_checkable

import httpx

from agentloupe.models.playground import PlaygroundMessage

logger = logging.getLogger(__name__)


class UnsupportedProviderError(Exception):
    """Raised when an unrecognized or unsupported LLM provider is requested."""

    def __init__(self, provider: str, supported: list[str]) -> None:
        self.provider = provider
        self.supported = supported
        supported_str = ", ".join(f"'{p}'" for p in supported)
        super().__init__(
            f"Unsupported provider: '{provider}'. Supported providers are: {supported_str}."
        )


class ProviderAPIError(Exception):
    """Raised when an outbound provider API call fails with an HTTP error."""

    def __init__(self, provider: str, status_code: int, message: str) -> None:
        self.provider = provider
        self.status_code = status_code
        self.message = message
        super().__init__(f"Provider '{provider}' returned HTTP {status_code}: {message}")


class ProviderConnectionError(Exception):
    """Raised when connection to provider endpoint fails."""

    def __init__(self, provider: str, message: str) -> None:
        self.provider = provider
        self.message = message
        super().__init__(f"Failed to connect to provider '{provider}': {message}")


@dataclass
class DispatchResult:
    """Standardized result returned by LLM dispatch adapters."""

    content: str
    role: str = "assistant"
    finish_reason: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    latency_ms: float = 0.0
    raw_response: dict[str, Any] = field(default_factory=dict)


@runtime_checkable
class LLMAdapter(Protocol):
    """Protocol for provider-specific LLM dispatch adapters."""

    provider_name: str

    async def complete(
        self,
        model: str,
        messages: list[PlaygroundMessage],
        temperature: float | None = None,
        max_tokens: int | None = None,
        top_p: float | None = None,
        api_key: str | None = None,
        base_url: str | None = None,
        extra_params: dict[str, Any] | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> DispatchResult:
        """Execute a completion call against the provider."""
        ...


class OpenAIAdapter:
    """Adapter for OpenAI and OpenAI-compatible Chat Completions API."""

    def __init__(
        self,
        provider_name: str = "openai",
        default_base_url: str = "https://api.openai.com/v1",
    ) -> None:
        self.provider_name = provider_name
        self.default_base_url = default_base_url.rstrip("/")

    async def complete(
        self,
        model: str,
        messages: list[PlaygroundMessage],
        temperature: float | None = None,
        max_tokens: int | None = None,
        top_p: float | None = None,
        api_key: str | None = None,
        base_url: str | None = None,
        extra_params: dict[str, Any] | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> DispatchResult:
        resolved_base = (base_url or self.default_base_url).rstrip("/")
        endpoint_url = f"{resolved_base}/chat/completions"

        headers: dict[str, str] = {
            "Content-Type": "application/json",
        }
        if api_key and api_key.strip():
            headers["Authorization"] = f"Bearer {api_key.strip()}"

        payload: dict[str, Any] = {
            "model": model,
            "messages": [m.to_dict() for m in messages],
        }
        if temperature is not None:
            payload["temperature"] = temperature
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        if top_p is not None:
            payload["top_p"] = top_p
        if extra_params:
            payload.update(extra_params)

        start_time = time.perf_counter()
        owns_client = client is None
        http_client = client or httpx.AsyncClient(timeout=60.0)

        try:
            resp = await http_client.post(endpoint_url, json=payload, headers=headers)
        except httpx.RequestError as exc:
            raise ProviderConnectionError(self.provider_name, str(exc)) from exc
        finally:
            if owns_client:
                await http_client.aclose()

        latency_ms = (time.perf_counter() - start_time) * 1000.0

        if resp.is_error:
            err_msg = resp.text
            try:
                err_data = resp.json()
                if "error" in err_data:
                    err_obj = err_data["error"]
                    err_msg = err_obj.get("message") if isinstance(err_obj, dict) else str(err_obj)
            except Exception:
                pass
            raise ProviderAPIError(self.provider_name, resp.status_code, err_msg)

        data = resp.json()
        choices = data.get("choices", [])
        first_choice = choices[0] if choices else {}
        msg = first_choice.get("message", {})
        content = msg.get("content") or ""
        role = msg.get("role") or "assistant"
        finish_reason = first_choice.get("finish_reason")

        usage = data.get("usage", {})
        input_tokens = usage.get("prompt_tokens")
        output_tokens = usage.get("completion_tokens")
        total_tokens = usage.get("total_tokens")
        if total_tokens is None and (input_tokens is not None or output_tokens is not None):
            total_tokens = (input_tokens or 0) + (output_tokens or 0)

        return DispatchResult(
            content=content,
            role=role,
            finish_reason=finish_reason,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=total_tokens,
            latency_ms=round(latency_ms, 2),
            raw_response=data,
        )


class AnthropicAdapter:
    """Adapter for Anthropic Messages API."""

    def __init__(
        self,
        provider_name: str = "anthropic",
        default_base_url: str = "https://api.anthropic.com/v1",
        default_version: str = "2023-06-01",
    ) -> None:
        self.provider_name = provider_name
        self.default_base_url = default_base_url.rstrip("/")
        self.default_version = default_version

    async def complete(
        self,
        model: str,
        messages: list[PlaygroundMessage],
        temperature: float | None = None,
        max_tokens: int | None = None,
        top_p: float | None = None,
        api_key: str | None = None,
        base_url: str | None = None,
        extra_params: dict[str, Any] | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> DispatchResult:
        resolved_base = (base_url or self.default_base_url).rstrip("/")
        endpoint_url = f"{resolved_base}/messages"

        headers: dict[str, str] = {
            "Content-Type": "application/json",
            "anthropic-version": self.default_version,
        }
        if api_key and api_key.strip():
            headers["x-api-key"] = api_key.strip()

        # Separate system messages from user/assistant messages
        system_prompts: list[str] = []
        anthropic_messages: list[dict[str, str]] = []

        for m in messages:
            if m.role == "system":
                system_prompts.append(m.content)
            else:
                r = "assistant" if m.role == "assistant" else "user"
                anthropic_messages.append({"role": r, "content": m.content})

        if not anthropic_messages:
            # If only system messages were passed, convert system to user prompt
            if system_prompts:
                anthropic_messages.append({"role": "user", "content": "\n\n".join(system_prompts)})
                system_prompts = []
            else:
                anthropic_messages.append({"role": "user", "content": ""})

        payload: dict[str, Any] = {
            "model": model,
            "messages": anthropic_messages,
            "max_tokens": max_tokens or 4096,
        }
        if system_prompts:
            payload["system"] = "\n\n".join(system_prompts)
        if temperature is not None:
            payload["temperature"] = temperature
        if top_p is not None:
            payload["top_p"] = top_p
        if extra_params:
            payload.update(extra_params)

        start_time = time.perf_counter()
        owns_client = client is None
        http_client = client or httpx.AsyncClient(timeout=60.0)

        try:
            resp = await http_client.post(endpoint_url, json=payload, headers=headers)
        except httpx.RequestError as exc:
            raise ProviderConnectionError(self.provider_name, str(exc)) from exc
        finally:
            if owns_client:
                await http_client.aclose()

        latency_ms = (time.perf_counter() - start_time) * 1000.0

        if resp.is_error:
            err_msg = resp.text
            try:
                err_data = resp.json()
                if "error" in err_data:
                    err_obj = err_data["error"]
                    err_msg = err_obj.get("message") if isinstance(err_obj, dict) else str(err_obj)
            except Exception:
                pass
            raise ProviderAPIError(self.provider_name, resp.status_code, err_msg)

        data = resp.json()
        content_blocks = data.get("content", [])
        content = "".join(b.get("text", "") for b in content_blocks if b.get("type") == "text")
        role = data.get("role") or "assistant"
        finish_reason = data.get("stop_reason")

        usage = data.get("usage", {})
        input_tokens = usage.get("input_tokens")
        output_tokens = usage.get("output_tokens")
        total_tokens = None
        if input_tokens is not None or output_tokens is not None:
            total_tokens = (input_tokens or 0) + (output_tokens or 0)

        return DispatchResult(
            content=content,
            role=role,
            finish_reason=finish_reason,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=total_tokens,
            latency_ms=round(latency_ms, 2),
            raw_response=data,
        )


class OpenAICompatibleAdapter(OpenAIAdapter):
    """Adapter for local or third-party OpenAI-compatible servers (Ollama, vLLM, LM Studio)."""

    def __init__(
        self,
        provider_name: str = "openai-compatible",
        default_base_url: str = "http://localhost:11434/v1",
    ) -> None:
        super().__init__(provider_name=provider_name, default_base_url=default_base_url)


class DispatchRegistry:
    """Registry of pluggable LLM dispatch adapters."""

    def __init__(self) -> None:
        self._adapters: dict[str, LLMAdapter] = {}

    def register(self, name: str, adapter: LLMAdapter) -> None:
        """Register an adapter under one or more alias names."""
        self._adapters[name.lower().replace("-", "_")] = adapter

    def get(self, name: str) -> LLMAdapter | None:
        """Look up an adapter by provider name or alias."""
        key = name.lower().replace("-", "_")
        return self._adapters.get(key)

    def supported_providers(self) -> list[str]:
        """Return canonical list of supported provider names."""
        return sorted(list(self._adapters.keys()))


# Initialize default registry
default_registry = DispatchRegistry()
default_registry.register("openai", OpenAIAdapter())
default_registry.register("anthropic", AnthropicAdapter())
default_registry.register("ollama", OpenAICompatibleAdapter("ollama", "http://localhost:11434/v1"))
default_registry.register("vllm", OpenAICompatibleAdapter("vllm", "http://localhost:8000/v1"))
default_registry.register("openai_compatible", OpenAICompatibleAdapter("openai_compatible"))


def get_dispatch_registry() -> DispatchRegistry:
    """Return the global default dispatch registry."""
    return default_registry


async def dispatch_completion(
    provider: str,
    model: str,
    messages: list[PlaygroundMessage],
    temperature: float | None = None,
    max_tokens: int | None = None,
    top_p: float | None = None,
    api_key: str | None = None,
    base_url: str | None = None,
    extra_params: dict[str, Any] | None = None,
    client: httpx.AsyncClient | None = None,
    registry: DispatchRegistry | None = None,
) -> DispatchResult:
    """Dispatch an LLM completion call via the registered provider adapter."""
    reg = registry or default_registry
    adapter = reg.get(provider)
    if adapter is None:
        raise UnsupportedProviderError(provider, reg.supported_providers())

    return await adapter.complete(
        model=model,
        messages=messages,
        temperature=temperature,
        max_tokens=max_tokens,
        top_p=top_p,
        api_key=api_key,
        base_url=base_url,
        extra_params=extra_params,
        client=client,
    )


# --- Span extraction helpers ---

def parse_messages_payload(val: Any) -> list[PlaygroundMessage]:
    """Parse raw attributes, JSON strings, or lists into PlaygroundMessage objects."""
    if val is None:
        return []

    if isinstance(val, str):
        trimmed = val.strip()
        if (trimmed.startswith("[") and trimmed.endswith("]")) or (
            trimmed.startswith("{") and trimmed.endswith("}")
        ):
            try:
                parsed = json.loads(trimmed)
                return parse_messages_payload(parsed)
            except Exception:
                pass
        return [PlaygroundMessage(role="user", content=trimmed)]

    if isinstance(val, list):
        results: list[PlaygroundMessage] = []
        for item in val:
            if isinstance(item, list):
                results.extend(parse_messages_payload(item))
            elif isinstance(item, dict):
                results.extend(_dict_to_messages(item))
            elif isinstance(item, str):
                results.append(PlaygroundMessage(role="user", content=item))
            elif hasattr(item, "role") and hasattr(item, "content"):
                results.append(PlaygroundMessage(role=str(item.role), content=str(item.content)))
        return results

    if isinstance(val, dict):
        return _dict_to_messages(val)

    return [PlaygroundMessage(role="user", content=str(val))]


def _dict_to_messages(d: dict[str, Any]) -> list[PlaygroundMessage]:
    """Convert an individual message dictionary (OpenAI, Anthropic, LangChain, PydanticAI) to PlaygroundMessage."""
    # 1. PydanticAI structured messages with "parts"
    if "parts" in d and isinstance(d["parts"], list):
        role = d.get("role", "user")
        text_chunks: list[str] = []
        for part in d["parts"]:
            if isinstance(part, dict):
                content = part.get("content") or part.get("text") or part.get("prompt")
                if content:
                    text_chunks.append(str(content))
            elif isinstance(part, str):
                text_chunks.append(part)
        combined = "\n".join(text_chunks)
        return [PlaygroundMessage(role=_normalize_role(role), content=combined)]

    # 2. LangChain serialized format: {"lc": 1, "kwargs": {...}}
    if "kwargs" in d and isinstance(d["kwargs"], dict):
        kw = d["kwargs"]
        content = kw.get("content", "")
        role = "user"
        msg_id = d.get("id", [])
        if isinstance(msg_id, list) and msg_id:
            class_name = msg_id[-1].lower()
            if "system" in class_name:
                role = "system"
            elif "ai" in class_name or "assistant" in class_name:
                role = "assistant"
            elif "tool" in class_name or "function" in class_name:
                role = "tool"
        return [PlaygroundMessage(role=role, content=str(content))]

    # 3. LangChain flat format: {"type": "human", "content": "..."}
    if "type" in d and "content" in d and "role" not in d:
        t = str(d["type"]).lower()
        role = "user"
        if t in ("human", "user"):
            role = "user"
        elif t in ("ai", "assistant"):
            role = "assistant"
        elif t in ("system",):
            role = "system"
        elif t in ("tool", "function"):
            role = "tool"
        return [PlaygroundMessage(role=role, content=str(d["content"]))]

    # 4. Standard OTel / OpenAI format: {"role": "user", "content": "..."}
    role = _normalize_role(d.get("role", "user"))
    content = d.get("content") or d.get("text") or d.get("prompt") or ""
    if isinstance(content, (list, dict)):
        content = json.dumps(content)
    return [PlaygroundMessage(role=role, content=str(content), name=d.get("name"))]


def _normalize_role(r: str) -> str:
    r_low = str(r).lower()
    if r_low in ("human", "user"):
        return "user"
    if r_low in ("ai", "assistant", "model"):
        return "assistant"
    if r_low in ("system",):
        return "system"
    if r_low in ("tool", "function"):
        return "tool"
    return r_low


def extract_messages_from_span(span_details: dict[str, Any]) -> list[PlaygroundMessage]:
    """Extract input prompt messages from span attributes or events."""
    attrs = span_details.get("attributes", {})

    # Check primary attributes
    for key in (
        "agentloupe.messages",
        "gen_ai.input.messages",
        "pydantic_ai.all_messages",
        "agentloupe.prompts",
    ):
        if key in attrs and attrs[key]:
            msgs = parse_messages_payload(attrs[key])
            if msgs:
                return msgs

    # Check span events for gen_ai.content.prompt
    events = span_details.get("events", [])
    for ev in events:
        if ev.get("name") == "gen_ai.content.prompt":
            ev_attrs = ev.get("attributes", {})
            content = ev_attrs.get("content")
            if content:
                msgs = parse_messages_payload(content)
                if msgs:
                    return msgs

    # Fallback to gen_ai.prompt
    if "gen_ai.prompt" in attrs and attrs["gen_ai.prompt"]:
        return parse_messages_payload(attrs["gen_ai.prompt"])

    return []


def extract_completion_from_span(span_details: dict[str, Any]) -> str | None:
    """Extract original model completion text from span attributes or events."""
    attrs = span_details.get("attributes", {})

    # Check attributes
    for key in (
        "agentloupe.completion",
        "final_result",
        "gen_ai.content.completion",
        "gen_ai.output.messages",
    ):
        if key in attrs and attrs[key]:
            val = attrs[key]
            if isinstance(val, str):
                trimmed = val.strip()
                if trimmed.startswith("[") or trimmed.startswith("{"):
                    try:
                        parsed = json.loads(trimmed)
                        msgs = parse_messages_payload(parsed)
                        for m in reversed(msgs):
                            if m.role == "assistant":
                                return m.content
                        if msgs:
                            return msgs[-1].content
                    except Exception:
                        pass
                return trimmed
            elif isinstance(val, (list, dict)):
                msgs = parse_messages_payload(val)
                for m in reversed(msgs):
                    if m.role == "assistant":
                        return m.content
                if msgs:
                    return msgs[-1].content

    # Check span events
    events = span_details.get("events", [])
    for ev in events:
        name = ev.get("name")
        if name in ("gen_ai.content.completion", "gen_ai.content.first_chunk"):
            ev_attrs = ev.get("attributes", {})
            content = ev_attrs.get("content")
            if content and isinstance(content, str):
                return content

    return None


def extract_latency_from_span(span_details: dict[str, Any]) -> float | None:
    """Extract or compute original span duration in milliseconds."""
    attrs = span_details.get("attributes", {})
    if "agentloupe.duration_ms" in attrs:
        try:
            return round(float(attrs["agentloupe.duration_ms"]), 2)
        except (ValueError, TypeError):
            pass

    start_time = span_details.get("start_time")
    end_time = span_details.get("end_time")
    if start_time is not None and end_time is not None:
        try:
            s_val = float(start_time)
            e_val = float(end_time)
            if e_val >= s_val:
                diff = e_val - s_val
                # Standard nanosecond OTel timestamps
                if s_val > 1e14 or diff > 100_000 or (isinstance(start_time, int) and s_val >= 1e9):
                    return round(diff / 1_000_000.0, 2)
                elif s_val > 1e11:
                    return round(diff, 2)
                else:
                    return round(diff * 1000.0, 2)
        except (ValueError, TypeError):
            pass

    return None


def infer_provider_from_model(model: str) -> str | None:
    """Infer provider name from common model naming patterns."""
    m_low = model.lower()
    if any(m_low.startswith(p) for p in ("gpt-", "o1", "o3", "o4", "text-embedding")):
        return "openai"
    if "claude" in m_low:
        return "anthropic"
    if any(p in m_low for p in ("llama", "mistral", "qwen", "phi", "gemma")):
        return "ollama"
    return None
