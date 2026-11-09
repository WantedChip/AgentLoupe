"""Continuous Integration (CI) and regression testing module for AgentLoupe (v0.7)."""

from agentloupe.ci.baseline import (
    BASELINE_SCHEMA_VERSION,
    DEFAULT_BASELINE_DIR,
    BaselineDoc,
    EdgeTraversal,
    NodeVisit,
    ToolCallSummary,
    UnsupportedSchemaVersionError,
    canonicalize_args,
    compute_args_hash,
    extract_baseline,
    get_default_baseline_path,
    load_baseline,
    save_baseline,
)
from agentloupe.ci.cli import (
    baseline_app,
    ci_app,
)
from agentloupe.ci.config import (
    load_ci_config,
)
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
from agentloupe.ci.pytest_plugin import (
    AgentLoupeBaseline,
    agentloupe_baseline,
)
from agentloupe.ci.github import (
    format_pr_comment,
    post_or_update_comment,
)

__all__ = [
    "BASELINE_SCHEMA_VERSION",
    "CIDiffConfig",
    "CIDiffResult",
    "DEFAULT_BASELINE_DIR",
    "AgentLoupeBaseline",
    "agentloupe_baseline",
    "BaselineDoc",
    "EdgeTraversal",
    "NodeVisit",
    "RationaleChange",
    "RationaleComparator",
    "SequenceMatcherComparator",
    "StructuralChange",
    "ToolCallChange",
    "ToolCallSummary",
    "UnsupportedSchemaVersionError",
    "baseline_app",
    "canonicalize_args",
    "ci_app",
    "compare_baselines",
    "compare_runs",
    "compare_to_baseline",
    "compute_args_hash",
    "extract_baseline",
    "format_pr_comment",
    "get_default_baseline_path",
    "load_baseline",
    "load_ci_config",
    "post_or_update_comment",
    "save_baseline",
]
