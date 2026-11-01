"""Decision rationale extraction from framework outputs (LangGraph, PydanticAI)."""

from __future__ import annotations

import dataclasses
import json
import logging
from typing import Any, NamedTuple

logger = logging.getLogger(__name__)

REASON_KEYS = ("reasoning", "reason", "rationale", "explanation", "thought")
SELECTED_EDGE_KEYS = (
    "selected_edge",
    "next_node",
    "edge",
    "target_node",
    "route",
    "destination",
    "goto",
    "category",
    "action",
)
CONFIDENCE_KEYS = ("confidence", "score", "probability")


class DecisionRationale(NamedTuple):
    """Extracted decision rationale containing reason, selected edge, and confidence."""

    reason: str | None = None
    selected_edge: str | None = None
    confidence: float | None = None

    @property
    def has_rationale(self) -> bool:
        """Return True if any rationale attribute is present."""
        return (
            self.reason is not None
            or self.selected_edge is not None
            or self.confidence is not None
        )


def _to_dict(obj: Any) -> dict[str, Any] | None:
    """Safely convert a model, dataclass, or dictionary-like object to a Python dict."""
    if obj is None:
        return None
    if isinstance(obj, dict):
        return obj
    if isinstance(obj, str):
        trimmed = obj.strip()
        if (trimmed.startswith("{") and trimmed.endswith("}")) or (
            trimmed.startswith("[") and trimmed.endswith("]")
        ):
            try:
                parsed = json.loads(trimmed)
                if isinstance(parsed, dict):
                    return parsed
            except Exception:
                pass
        return None
    if hasattr(obj, "model_dump") and callable(obj.model_dump):
        try:
            return obj.model_dump()
        except Exception:
            pass
    if hasattr(obj, "dict") and callable(obj.dict):
        try:
            return obj.dict()
        except Exception:
            pass
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        try:
            return dataclasses.asdict(obj)
        except Exception:
            pass
    if hasattr(obj, "__dict__"):
        try:
            return vars(obj)
        except Exception:
            pass
    return None


def extract_decision_rationale(output: Any) -> DecisionRationale:
    """Extract decision rationale (reason, selected_edge, confidence) from arbitrary framework output.

    Inspects dictionaries, Pydantic models, dataclasses, and nested structures across
    LangGraph and PydanticAI pipelines for reasoning fields ('reasoning', 'reason',
    'rationale', 'explanation', 'thought'), edge fields ('selected_edge', 'next_node',
    'edge', 'route', etc.), and confidence fields ('confidence', 'score', etc.).

    Args:
        output: Model output, node return value, dictionary, or agent response.

    Returns:
        DecisionRationale tuple of (reason, selected_edge, confidence).
    """
    if output is None:
        return DecisionRationale(None, None, None)

    if isinstance(output, (list, tuple)):
        for item in output:
            res = extract_decision_rationale(item)
            if res.has_rationale:
                return res
        return DecisionRationale(None, None, None)

    # Attempt to convert the output to a dictionary
    data = _to_dict(output)
    if data is None:
        return DecisionRationale(None, None, None)

    reason: str | None = None
    selected_edge: str | None = None
    confidence: float | None = None

    def _inspect_dict(d: dict[str, Any]) -> tuple[str | None, str | None, float | None]:
        r, e, c = None, None, None
        for k, v in d.items():
            if v is None:
                continue
            normalized_key = str(k).lower().strip().replace("-", "_")

            if r is None and normalized_key in REASON_KEYS:
                if isinstance(v, str):
                    s = v.strip()
                    if s:
                        r = s
                elif isinstance(v, (dict, list)):
                    try:
                        r = json.dumps(v, ensure_ascii=False)
                    except Exception:
                        r = str(v)
                else:
                    r = str(v)

            if e is None and normalized_key in SELECTED_EDGE_KEYS:
                if isinstance(v, str):
                    s = v.strip()
                    if s:
                        e = s
                elif hasattr(v, "value") and not isinstance(v.value, (dict, list)):
                    e = str(v.value)
                elif not isinstance(v, (dict, list, tuple, set)):
                    e = str(v)

            if c is None and normalized_key in CONFIDENCE_KEYS:
                try:
                    c = float(v)
                except (ValueError, TypeError):
                    pass
        return r, e, c

    # 1. Level 1: Direct keys in top-level dictionary
    reason, selected_edge, confidence = _inspect_dict(data)

    # 2. Level 2: If anything missing, inspect nested dicts / models
    if reason is None or selected_edge is None or confidence is None:
        for k, val in data.items():
            sub_dict = _to_dict(val)
            if sub_dict and isinstance(sub_dict, dict):
                sub_r, sub_e, sub_c = _inspect_dict(sub_dict)
                if reason is None and sub_r is not None:
                    reason = sub_r
                if selected_edge is None and sub_e is not None:
                    selected_edge = sub_e
                if confidence is None and sub_c is not None:
                    confidence = sub_c
                if (
                    reason is not None
                    and selected_edge is not None
                    and confidence is not None
                ):
                    break

    return DecisionRationale(reason, selected_edge, confidence)
