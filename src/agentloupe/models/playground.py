"""Pydantic models for AgentLoupe Playground requests and responses."""

from __future__ import annotations

from typing import Any
from pydantic import BaseModel, Field


class PlaygroundMessage(BaseModel):
    """A single chat message in playground request/response."""

    role: str = Field(description="Role of the message author: 'system', 'user', 'assistant', 'tool'.")
    content: str = Field(description="Text content of the message.")
    name: str | None = Field(default=None, description="Optional name identifier for tool or author.")
    tool_call_id: str | None = Field(default=None, description="Optional tool call identifier if tool output.")

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"role": self.role, "content": self.content}
        if self.name is not None:
            d["name"] = self.name
        if self.tool_call_id is not None:
            d["tool_call_id"] = self.tool_call_id
        return d


class PlaygroundRequest(BaseModel):
    """Payload for re-firing an LLM completion span with optional parameter overrides."""

    model: str | None = Field(default=None, description="Override the model identifier.")
    messages: list[PlaygroundMessage] | None = Field(default=None, description="Override the input messages.")
    temperature: float | None = Field(default=None, ge=0.0, le=2.0, description="Override sampling temperature.")
    max_tokens: int | None = Field(default=None, ge=1, description="Override max output tokens.")
    top_p: float | None = Field(default=None, ge=0.0, le=1.0, description="Override nucleus sampling probability.")
    provider: str | None = Field(default=None, description="Override provider system ('openai', 'anthropic', 'ollama', etc.).")
    base_url: str | None = Field(default=None, description="Override provider base URL (e.g. for Ollama or vLLM).")
    api_key: str | None = Field(default=None, description="Explicit provider API key override.")
    extra_params: dict[str, Any] | None = Field(default=None, description="Arbitrary additional parameters for provider.")


class PlaygroundCompletion(BaseModel):
    """Generated model completion details."""

    content: str = Field(description="Assistant completion text.")
    role: str = Field(default="assistant", description="Message role.")
    finish_reason: str | None = Field(default=None, description="Reason why the model stopped generating tokens.")


class PlaygroundUsage(BaseModel):
    """Token usage metrics."""

    input_tokens: int | None = Field(default=None, description="Number of input prompt tokens.")
    output_tokens: int | None = Field(default=None, description="Number of output completion tokens.")
    total_tokens: int | None = Field(default=None, description="Total tokens consumed.")


class PlaygroundResponse(BaseModel):
    """Response returned by the playground re-fire execution."""

    span_id: str = Field(description="Identifier of the targeted span.")
    run_id: str = Field(description="Run / Trace identifier.")
    provider: str = Field(description="Provider used for execution ('openai', 'anthropic', 'ollama', etc.).")
    model: str = Field(description="Model used for execution.")
    messages: list[PlaygroundMessage] = Field(description="Messages sent to the provider.")
    temperature: float | None = Field(default=None, description="Temperature used.")
    max_tokens: int | None = Field(default=None, description="Max tokens used.")
    top_p: float | None = Field(default=None, description="Top-p used.")
    completion: PlaygroundCompletion = Field(description="Generated completion from the provider.")
    usage: PlaygroundUsage = Field(description="Token usage stats.")
    latency_ms: float = Field(description="Round-trip dispatch latency in milliseconds.")
    original_completion: str | None = Field(default=None, description="Original recorded completion from the span.")
    original_latency_ms: float | None = Field(default=None, description="Original recorded span duration in milliseconds.")
    original_model: str | None = Field(default=None, description="Original model recorded on the span.")
