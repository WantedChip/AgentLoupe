"""AgentLoupe run diff engine and sequence alignment package (v0.3.4)."""

from typing import TYPE_CHECKING, Any

from agentloupe.diff.engine import (
    align_step_sequences,
    diff_runs,
    diff_states,
    extract_execution_steps,
    find_first_diverging_edge,
)
from agentloupe.diff.schema import (
    AlignedStep,
    DiffSummary,
    DivergingEdge,
    RunDiff,
    StateDiff,
    ValueDiff,
)

if TYPE_CHECKING:
    from agentloupe.ci.diff_adapter import (
        CIDiffConfig,
        CIDiffResult,
        RationaleChange,
        RationaleComparator,
        SequenceMatcherComparator,
        StructuralChange,
        ToolCallChange,
        compare_baselines,
        compare_runs,
        compare_to_baseline,
    )

_CI_DIFF_EXPORTS = {
    "CIDiffConfig",
    "CIDiffResult",
    "RationaleChange",
    "RationaleComparator",
    "SequenceMatcherComparator",
    "StructuralChange",
    "ToolCallChange",
    "compare_baselines",
    "compare_runs",
    "compare_to_baseline",
}


def __getattr__(name: str) -> Any:
    if name in _CI_DIFF_EXPORTS:
        import agentloupe.ci.diff_adapter as _adapter

        return getattr(_adapter, name)
    raise AttributeError(f"module '{__name__}' has no attribute '{name}'")


__all__ = [
    "AlignedStep",
    "CIDiffConfig",
    "CIDiffResult",
    "DiffSummary",
    "DivergingEdge",
    "RationaleChange",
    "RationaleComparator",
    "RunDiff",
    "SequenceMatcherComparator",
    "StateDiff",
    "StructuralChange",
    "ToolCallChange",
    "ValueDiff",
    "align_step_sequences",
    "compare_baselines",
    "compare_runs",
    "compare_to_baseline",
    "diff_runs",
    "diff_states",
    "extract_execution_steps",
    "find_first_diverging_edge",
]
