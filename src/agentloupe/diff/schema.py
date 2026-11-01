"""Diff schema and Pydantic models for AgentLoupe run comparison (v0.3.4).

Defines structured models for execution sequence alignment, state diffing,
and diverging branch detection across two agent pipeline runs.
"""

from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field


class ValueDiff(BaseModel):
    """Represents a modified state value transition from old to new."""

    model_config = ConfigDict(extra="allow")

    old: Any = None
    new: Any = None

    def __getitem__(self, item: str) -> Any:
        if item == "old":
            return self.old
        if item == "new":
            return self.new
        raise KeyError(item)


class StateDiff(BaseModel):
    """Sub-diff describing state mutations across matched execution steps."""

    model_config = ConfigDict(extra="allow")

    keys_added: list[str] = Field(default_factory=list)
    keys_removed: list[str] = Field(default_factory=list)
    keys_modified: dict[str, ValueDiff] = Field(default_factory=dict)

    @property
    def has_changes(self) -> bool:
        """True if any keys were added, removed, or modified."""
        return bool(self.keys_added or self.keys_removed or self.keys_modified)


class AlignedStep(BaseModel):
    """Represents a matched or unmatched step in the execution sequence alignment."""

    model_config = ConfigDict(extra="allow")

    step_index: int
    step_a: int | None = None
    step_b: int | None = None
    node_name: str
    subgraph_scope: str = ""
    status: Literal["identical", "modified", "only_a", "only_b"] | str
    state_diff: StateDiff | None = None
    duration_a_ms: float | None = None
    duration_b_ms: float | None = None
    duration_diff_ms: float | None = None
    span_id_a: str | None = None
    span_id_b: str | None = None
    checkpoint_id_a: str | None = None
    checkpoint_id_b: str | None = None


class DivergingEdge(BaseModel):
    """Identifies the earliest conditional branch where two runs split paths."""

    model_config = ConfigDict(extra="allow")

    source_node: str
    target_node_a: str | None = None
    target_node_b: str | None = None
    step_index_a: int | None = None
    step_index_b: int | None = None
    description: str = ""


class DiffSummary(BaseModel):
    """High-level quantitative summary of divergence between two runs."""

    model_config = ConfigDict(extra="allow")

    total_steps_a: int = 0
    total_steps_b: int = 0
    aligned_steps_count: int = 0
    identical_steps_count: int = 0
    modified_steps_count: int = 0
    only_a_steps_count: int = 0
    only_b_steps_count: int = 0
    has_state_divergence: bool = False
    has_structural_divergence: bool = False

    def __getitem__(self, item: str) -> Any:
        if hasattr(self, item):
            return getattr(self, item)
        raise KeyError(item)


class RunDiff(BaseModel):
    """Complete structured comparison between two execution runs."""

    model_config = ConfigDict(extra="allow")

    run_a_id: str
    run_b_id: str
    is_identical: bool
    aligned_steps: list[AlignedStep] = Field(default_factory=list)
    first_diverging_edge: DivergingEdge | None = None
    summary: DiffSummary = Field(default_factory=DiffSummary)
