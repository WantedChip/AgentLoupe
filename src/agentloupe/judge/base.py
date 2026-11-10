"""Base abstractions and protocols for the pluggable LLM-as-Judge scoring hook."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable


@dataclass
class JudgeContext:
    """Evaluation context extracted from a target span in an execution trace."""

    span_id: str
    trace_id: str
    run_id: str
    span_name: str
    prompt: str | None = None
    response: str | None = None
    attributes: dict[str, Any] = field(default_factory=dict)
    events: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Convert context to standard dictionary representation."""
        return {
            "span_id": self.span_id,
            "trace_id": self.trace_id,
            "run_id": self.run_id,
            "span_name": self.span_name,
            "prompt": self.prompt,
            "response": self.response,
            "attributes": dict(self.attributes),
            "events": list(self.events),
        }


@dataclass
class JudgeResult:
    """Structured evaluation score and rationale returned by a JudgeEvaluator."""

    score: float
    label: str
    rationale: str
    rubric: str
    model: str
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Convert result to standard dictionary representation."""
        return {
            "score": float(self.score),
            "label": str(self.label),
            "rationale": str(self.rationale),
            "rubric": str(self.rubric),
            "model": str(self.model),
            "metadata": dict(self.metadata),
        }


@runtime_checkable
class JudgeEvaluator(Protocol):
    """Abstract protocol for swappable LLM-as-Judge scoring implementations."""

    @property
    def name(self) -> str:
        """Unique identifier or provider name for this judge evaluator."""
        ...

    async def evaluate(self, context: JudgeContext) -> JudgeResult:
        """Evaluate the provided span context and return a structured JudgeResult."""
        ...
