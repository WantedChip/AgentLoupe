"""In-memory registry and auto-discovery for pluggable JudgeEvaluator implementations."""

from __future__ import annotations

import logging
import os
from typing import Any

from agentloupe.judge.base import JudgeEvaluator
from agentloupe.judge.reference import AnthropicJudge, OpenAIJudge

logger = logging.getLogger(__name__)


class JudgeRegistry:
    """Registry maintaining available LLM-as-Judge scoring evaluators."""

    def __init__(self) -> None:
        self._judges: dict[str, JudgeEvaluator] = {}
        self._default_judge: str | None = None

    def register(
        self,
        name: str,
        evaluator: JudgeEvaluator,
        is_default: bool = False,
    ) -> None:
        """Register an evaluator under a unique case-insensitive identifier."""
        key = name.lower().strip()
        self._judges[key] = evaluator
        if is_default or self._default_judge is None:
            self._default_judge = key

    def get(self, name: str | None = None) -> JudgeEvaluator | None:
        """Retrieve an evaluator by name, or return the default evaluator if name is None."""
        if name is None:
            name = self._default_judge
        if name is None:
            return None
        return self._judges.get(name.lower().strip())

    def list_judges(self) -> list[str]:
        """Return the sorted list of registered judge identifiers."""
        return sorted(list(self._judges.keys()))

    def get_default_judge_name(self) -> str | None:
        """Return the identifier of the current default judge."""
        return self._default_judge

    def set_default(self, name: str) -> None:
        """Set the default judge by registered identifier."""
        key = name.lower().strip()
        if key not in self._judges:
            raise KeyError(f"Judge '{name}' is not registered in JudgeRegistry.")
        self._default_judge = key

    def clear(self) -> None:
        """Clear all registered judges (used primarily in test suites)."""
        self._judges.clear()
        self._default_judge = None

    def populate_defaults(self) -> None:
        """Populate the registry with standard reference judges (OpenAI, Anthropic, Ollama).

        Note: Reference judge objects are configured but remain strictly 'Off by default'.
        Zero outbound network calls are made during registration or discovery.
        """
        openai_model = os.environ.get("AGENTLOUPE_JUDGE_OPENAI_MODEL", "gpt-4o-mini")
        anthropic_model = os.environ.get("AGENTLOUPE_JUDGE_ANTHROPIC_MODEL", "claude-3-5-haiku-20241022")
        ollama_model = os.environ.get("AGENTLOUPE_JUDGE_OLLAMA_MODEL", "llama3.2")
        ollama_base_url = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434/v1")

        self.register("openai", OpenAIJudge(name="openai", model=openai_model))
        self.register("anthropic", AnthropicJudge(name="anthropic", model=anthropic_model))
        self.register("ollama", OpenAIJudge(name="ollama", model=ollama_model, base_url=ollama_base_url))

        # Respect explicit environment preference if provided
        env_pref = os.environ.get("AGENTLOUPE_JUDGE_DEFAULT", "").lower().strip()
        if env_pref and env_pref in self._judges:
            self._default_judge = env_pref
        else:
            self._default_judge = "openai"


# Global singleton registry instance
_GLOBAL_JUDGE_REGISTRY: JudgeRegistry | None = None


def get_registry() -> JudgeRegistry:
    """Return or initialize the global JudgeRegistry singleton with default judges."""
    global _GLOBAL_JUDGE_REGISTRY
    if _GLOBAL_JUDGE_REGISTRY is None:
        _GLOBAL_JUDGE_REGISTRY = JudgeRegistry()
        _GLOBAL_JUDGE_REGISTRY.populate_defaults()
    return _GLOBAL_JUDGE_REGISTRY


def register_judge(name: str, evaluator: JudgeEvaluator, is_default: bool = False) -> None:
    """Register a custom judge evaluator in the global registry."""
    get_registry().register(name, evaluator, is_default=is_default)


def get_judge(name: str | None = None) -> JudgeEvaluator | None:
    """Retrieve a judge evaluator from the global registry."""
    return get_registry().get(name)


def list_judges() -> list[str]:
    """List all registered judge evaluators in the global registry."""
    return get_registry().list_judges()


def reset_registry() -> None:
    """Reset the global registry singleton to clean initial state."""
    global _GLOBAL_JUDGE_REGISTRY
    _GLOBAL_JUDGE_REGISTRY = None
