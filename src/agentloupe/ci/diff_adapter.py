"""CI diff adapter and regression comparison engine for AgentLoupe (v0.7.2).

Wraps the v0.3.0 sequence alignment and replay/diff engine (agentloupe.diff.engine)
to evaluate candidate run telemetry against golden BaselineDoc captures. Produces
machine-readable pass/fail CI verdicts with configurable tolerances for rationale
wording drift and structural graph changes.
"""

from __future__ import annotations

import difflib
import json
import logging
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field

from agentloupe.ci.baseline import (
    BaselineDoc,
    extract_baseline,
    load_baseline,
)
from agentloupe.diff.engine import (
    ExecutionStep,
    align_step_sequences,
    find_first_diverging_edge,
)

logger = logging.getLogger(__name__)


@runtime_checkable
class RationaleComparator(Protocol):
    """Protocol for comparing decision rationale texts."""

    def similarity(self, text_a: str, text_b: str) -> float:
        """Compute similarity score between two rationale texts in range [0.0, 1.0]."""
        ...


class SequenceMatcherComparator:
    """Default zero-dependency rationale comparator using difflib.SequenceMatcher token ratio.

    Compares word tokens by default to tolerate minor phrasing variations while
    scoring semantic and structural similarity of rationale explanations.
    """

    def __init__(self, tokenize: bool = True) -> None:
        self.tokenize = tokenize

    def similarity(self, text_a: str, text_b: str) -> float:
        """Compute token-level similarity ratio between two texts."""
        str_a = str(text_a or "").strip()
        str_b = str(text_b or "").strip()

        if str_a == str_b:
            return 1.0
        if not str_a or not str_b:
            return 0.0

        if self.tokenize:
            tokens_a = str_a.split()
            tokens_b = str_b.split()
            if tokens_a == tokens_b:
                return 1.0
            matcher = difflib.SequenceMatcher(None, tokens_a, tokens_b)
            return round(float(matcher.ratio()), 4)
        else:
            matcher = difflib.SequenceMatcher(None, str_a, str_b)
            return round(float(matcher.ratio()), 4)


class StructuralChange(BaseModel):
    """Represents a structural execution graph difference (nodes, edges, order, branch)."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    change_type: str  # "node_added", "node_removed", "diverging_edge", "edge_count_mismatch", etc.
    node_name: str | None = None
    step_index: int | None = None
    source_node: str | None = None
    target_node_baseline: str | None = None
    target_node_candidate: str | None = None
    description: str = ""
    details: dict[str, Any] = Field(default_factory=dict)

    def __getitem__(self, item: str) -> Any:
        return getattr(self, item)

    def to_dict(self) -> dict[str, Any]:
        """Convert StructuralChange to a dictionary."""
        d: dict[str, Any] = {
            "change_type": self.change_type,
            "description": self.description,
        }
        if self.node_name is not None:
            d["node_name"] = self.node_name
        if self.step_index is not None:
            d["step_index"] = self.step_index
        if self.source_node is not None:
            d["source_node"] = self.source_node
        if self.target_node_baseline is not None:
            d["target_node_baseline"] = self.target_node_baseline
        if self.target_node_candidate is not None:
            d["target_node_candidate"] = self.target_node_candidate
        if self.details:
            d["details"] = self.details
        return d


class RationaleChange(BaseModel):
    """Represents a decision rationale text change and similarity assessment."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    source_node: str
    target_node: str
    baseline_rationale: str | None = None
    candidate_rationale: str | None = None
    similarity: float
    threshold: float
    meets_threshold: bool
    is_warning: bool = False
    is_failure: bool = False
    description: str = ""
    details: dict[str, Any] = Field(default_factory=dict)

    def __getitem__(self, item: str) -> Any:
        return getattr(self, item)

    def to_dict(self) -> dict[str, Any]:
        """Convert RationaleChange to a dictionary."""
        d: dict[str, Any] = {
            "source_node": self.source_node,
            "target_node": self.target_node,
            "baseline_rationale": self.baseline_rationale,
            "candidate_rationale": self.candidate_rationale,
            "similarity": self.similarity,
            "threshold": self.threshold,
            "meets_threshold": self.meets_threshold,
            "is_warning": self.is_warning,
            "is_failure": self.is_failure,
            "description": self.description,
        }
        if self.details:
            d["details"] = self.details
        return d


class ToolCallChange(BaseModel):
    """Represents a tool call difference (missing tool, added tool, or argument hash mismatch)."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    change_type: str  # "tool_missing", "tool_added", "args_hash_mismatch", "tool_mismatch"
    tool_name: str
    call_index: int | None = None
    baseline_args_hash: str | None = None
    candidate_args_hash: str | None = None
    baseline_args: Any = None
    candidate_args: Any = None
    description: str = ""
    details: dict[str, Any] = Field(default_factory=dict)

    def __getitem__(self, item: str) -> Any:
        return getattr(self, item)

    def to_dict(self) -> dict[str, Any]:
        """Convert ToolCallChange to a dictionary."""
        d: dict[str, Any] = {
            "change_type": self.change_type,
            "tool_name": self.tool_name,
            "description": self.description,
        }
        if self.call_index is not None:
            d["call_index"] = self.call_index
        if self.baseline_args_hash is not None:
            d["baseline_args_hash"] = self.baseline_args_hash
        if self.candidate_args_hash is not None:
            d["candidate_args_hash"] = self.candidate_args_hash
        if self.baseline_args is not None:
            d["baseline_args"] = self.baseline_args
        if self.candidate_args is not None:
            d["candidate_args"] = self.candidate_args
        if self.details:
            d["details"] = self.details
        return d


class CIDiffConfig(BaseModel):
    """Configuration options governing CI diff evaluation, tolerances, and failure policy."""

    model_config = ConfigDict(arbitrary_types_allowed=True, extra="allow")

    rationale_similarity_threshold: float = 0.8
    fail_on_structural_change: bool = True
    fail_on_rationale_change: bool = False
    fail_on_tool_change: bool = True
    comparator: Any = None

    @property
    def active_comparator(self) -> RationaleComparator:
        """Return the configured or default SequenceMatcherComparator."""
        if self.comparator is not None and hasattr(self.comparator, "similarity"):
            return self.comparator
        return SequenceMatcherComparator()


class CIDiffResult(BaseModel):
    """Verdict and quantitative diff report of comparing a run against a golden baseline."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    passed: bool
    structural_changes: list[StructuralChange] = Field(default_factory=list)
    rationale_changes: list[RationaleChange] = Field(default_factory=list)
    tool_changes: list[ToolCallChange] = Field(default_factory=list)
    summary_text: str = ""

    def __getitem__(self, item: str) -> Any:
        return getattr(self, item)

    def to_dict(self) -> dict[str, Any]:
        """Convert CIDiffResult to a dictionary."""
        return {
            "passed": self.passed,
            "summary_text": self.summary_text,
            "structural_changes": [s.to_dict() for s in self.structural_changes],
            "rationale_changes": [r.to_dict() for r in self.rationale_changes],
            "tool_changes": [t.to_dict() for t in self.tool_changes],
            "counts": {
                "structural": len(self.structural_changes),
                "rationale": len(self.rationale_changes),
                "tool": len(self.tool_changes),
            },
        }

    def to_json(self, indent: int | None = None) -> dict[str, Any]:
        """Return JSON-serializable dictionary representation for CLI and GitHub Action consumers."""
        return self.to_dict()

    def to_json_str(self, indent: int = 2) -> str:
        """Return deterministic JSON formatted string with indentation."""
        return json.dumps(self.to_dict(), indent=indent, sort_keys=True) + "\n"


def _resolve_baseline_doc(
    target: BaselineDoc | str | Path,
    *,
    db_path: str | Path | None = None,
) -> BaselineDoc:
    """Resolve a BaselineDoc from an existing instance, file path, or run ID."""
    if isinstance(target, BaselineDoc):
        return target

    p = Path(target) if isinstance(target, (str, Path)) else None
    if p is not None and (p.exists() or str(target).endswith(".json")):
        return load_baseline(p)

    # Treat as run_id in SQLite
    return extract_baseline(str(target), db_path=db_path)


def compare_baselines(
    baseline: BaselineDoc,
    candidate: BaselineDoc,
    config: CIDiffConfig | None = None,
) -> CIDiffResult:
    """Compare a candidate BaselineDoc against a golden BaselineDoc.

    Delegates sequence alignment and divergence detection to the v0.3.0 diff
    engine, scores decision rationale text similarity, evaluates tool call
    integrity, and produces a pass/fail CI verdict.

    Args:
        baseline: Golden reference BaselineDoc.
        candidate: Candidate BaselineDoc under test.
        config: Optional configuration governing thresholds and failure policies.

    Returns:
        CIDiffResult with pass/fail verdict, structural, rationale, and tool changes.
    """
    cfg = config if config is not None else CIDiffConfig()
    comparator = cfg.active_comparator

    structural_changes: list[StructuralChange] = []
    rationale_changes: list[RationaleChange] = []
    tool_changes: list[ToolCallChange] = []

    # 1. Structural Comparison: Delegate to v0.3.0 diff engine
    steps_baseline = [
        ExecutionStep(
            index=i,
            node_name=node.name,
            subgraph_scope=node.subgraph or "",
        )
        for i, node in enumerate(baseline.nodes)
    ]
    steps_candidate = [
        ExecutionStep(
            index=i,
            node_name=node.name,
            subgraph_scope=node.subgraph or "",
        )
        for i, node in enumerate(candidate.nodes)
    ]

    # Myers LCS sequence alignment
    aligned_pairs = align_step_sequences(steps_baseline, steps_candidate)
    for idx, (st_a, st_b) in enumerate(aligned_pairs):
        if st_a is not None and st_b is None:
            structural_changes.append(
                StructuralChange(
                    change_type="node_removed",
                    node_name=st_a.node_name,
                    step_index=st_a.index,
                    description=f"Node '{st_a.node_name}' (step {st_a.index}) present in baseline but missing in candidate",
                    details={"baseline_step": st_a.index},
                )
            )
        elif st_a is None and st_b is not None:
            structural_changes.append(
                StructuralChange(
                    change_type="node_added",
                    node_name=st_b.node_name,
                    step_index=st_b.index,
                    description=f"Node '{st_b.node_name}' (step {st_b.index}) added in candidate but not in baseline",
                    details={"candidate_step": st_b.index},
                )
            )

    # Diverging edge detection
    diverging_edge = find_first_diverging_edge(steps_baseline, steps_candidate)
    if diverging_edge is not None:
        structural_changes.append(
            StructuralChange(
                change_type="diverging_edge",
                source_node=diverging_edge.source_node,
                target_node_baseline=diverging_edge.target_node_a,
                target_node_candidate=diverging_edge.target_node_b,
                step_index=diverging_edge.step_index_a,
                description=diverging_edge.description,
                details={
                    "source_node": diverging_edge.source_node,
                    "target_node_baseline": diverging_edge.target_node_a,
                    "target_node_candidate": diverging_edge.target_node_b,
                    "step_index_a": diverging_edge.step_index_a,
                    "step_index_b": diverging_edge.step_index_b,
                },
            )
        )

    # Edge traversal structure check if nodes matched
    if not structural_changes and len(baseline.edges) != len(candidate.edges):
        structural_changes.append(
            StructuralChange(
                change_type="edge_count_mismatch",
                description=(
                    f"Edge count mismatch: baseline has {len(baseline.edges)} edges, "
                    f"candidate has {len(candidate.edges)} edges"
                ),
                details={
                    "baseline_edges": len(baseline.edges),
                    "candidate_edges": len(candidate.edges),
                },
            )
        )

    # 2. Rationale Comparison
    min_edges = min(len(baseline.edges), len(candidate.edges))
    for i in range(min_edges):
        b_edge = baseline.edges[i]
        c_edge = candidate.edges[i]

        if b_edge.source == c_edge.source and b_edge.target == c_edge.target:
            b_rat = b_edge.rationale
            c_rat = c_edge.rationale

            if b_rat is None and c_rat is None:
                continue

            sim = comparator.similarity(b_rat or "", c_rat or "")
            if sim < 1.0 or b_rat != c_rat:
                meets_th = sim >= cfg.rationale_similarity_threshold
                is_fail = (not meets_th) and cfg.fail_on_rationale_change
                is_warn = (not meets_th) and (not cfg.fail_on_rationale_change)

                desc = (
                    f"Rationale text drifted on edge '{b_edge.source}' -> '{b_edge.target}' "
                    f"(similarity: {sim:.2f}, threshold: {cfg.rationale_similarity_threshold:.2f})"
                )
                rationale_changes.append(
                    RationaleChange(
                        source_node=b_edge.source,
                        target_node=b_edge.target,
                        baseline_rationale=b_rat,
                        candidate_rationale=c_rat,
                        similarity=sim,
                        threshold=cfg.rationale_similarity_threshold,
                        meets_threshold=meets_th,
                        is_warning=is_warn,
                        is_failure=is_fail,
                        description=desc,
                        details={"edge_index": i},
                    )
                )

    # 3. Tool Call Comparison
    base_tools = baseline.tool_calls
    cand_tools = candidate.tool_calls
    max_tc_len = max(len(base_tools), len(cand_tools))

    for i in range(max_tc_len):
        if i < len(base_tools) and i < len(cand_tools):
            b_tc = base_tools[i]
            c_tc = cand_tools[i]
            if b_tc.name != c_tc.name:
                tool_changes.append(
                    ToolCallChange(
                        change_type="tool_mismatch",
                        tool_name=c_tc.name,
                        call_index=i,
                        baseline_args_hash=b_tc.args_hash,
                        candidate_args_hash=c_tc.args_hash,
                        baseline_args=b_tc.args,
                        candidate_args=c_tc.args,
                        description=(
                            f"Tool mismatch at call {i}: baseline called '{b_tc.name}', "
                            f"candidate called '{c_tc.name}'"
                        ),
                    )
                )
            elif b_tc.args_hash != c_tc.args_hash:
                tool_changes.append(
                    ToolCallChange(
                        change_type="args_hash_mismatch",
                        tool_name=b_tc.name,
                        call_index=i,
                        baseline_args_hash=b_tc.args_hash,
                        candidate_args_hash=c_tc.args_hash,
                        baseline_args=b_tc.args,
                        candidate_args=c_tc.args,
                        description=(
                            f"Tool '{b_tc.name}' at call {i} argument hash mismatch "
                            f"(baseline: {b_tc.args_hash[:8]}..., candidate: {c_tc.args_hash[:8]}...)"
                        ),
                    )
                )
        elif i < len(base_tools):
            b_tc = base_tools[i]
            tool_changes.append(
                ToolCallChange(
                    change_type="tool_missing",
                    tool_name=b_tc.name,
                    call_index=i,
                    baseline_args_hash=b_tc.args_hash,
                    baseline_args=b_tc.args,
                    description=f"Tool '{b_tc.name}' (call {i}) called in baseline but missing in candidate",
                )
            )
        else:
            c_tc = cand_tools[i]
            tool_changes.append(
                ToolCallChange(
                    change_type="tool_added",
                    tool_name=c_tc.name,
                    call_index=i,
                    candidate_args_hash=c_tc.args_hash,
                    candidate_args=c_tc.args,
                    description=f"Tool '{c_tc.name}' (call {i}) called in candidate but was not in baseline",
                )
            )

    # 4. Determine Verdict
    passed = True
    if structural_changes and cfg.fail_on_structural_change:
        passed = False
    if tool_changes and cfg.fail_on_tool_change:
        passed = False
    if cfg.fail_on_rationale_change and any(not r.meets_threshold for r in rationale_changes):
        passed = False

    # 5. Build Human-Readable Summary
    summary_lines: list[str] = []
    advisory_warnings = [r for r in rationale_changes if r.is_warning]
    rationale_failures = [r for r in rationale_changes if r.is_failure]

    if passed:
        if advisory_warnings:
            summary_lines.append(
                f"CI Diff: PASSED (with {len(advisory_warnings)} advisory rationale warning(s))."
            )
            for aw in advisory_warnings:
                summary_lines.append(f"  [WARN] {aw.description}")
        elif not structural_changes and not rationale_changes and not tool_changes:
            summary_lines.append("CI Diff: PASSED. Baseline and candidate runs are identical (0 changes).")
        else:
            summary_lines.append("CI Diff: PASSED. All changes are within configured tolerances.")
    else:
        summary_lines.append("CI Diff: FAILED.")
        if structural_changes and cfg.fail_on_structural_change:
            summary_lines.append(f"  [FAIL] {len(structural_changes)} structural change(s) detected:")
            for sc in structural_changes:
                summary_lines.append(f"    - {sc.description}")
        if tool_changes and cfg.fail_on_tool_change:
            summary_lines.append(f"  [FAIL] {len(tool_changes)} tool call change(s) detected:")
            for tc in tool_changes:
                summary_lines.append(f"    - {tc.description}")
        if rationale_failures:
            summary_lines.append(
                f"  [FAIL] {len(rationale_failures)} rationale change(s) below threshold "
                f"{cfg.rationale_similarity_threshold:.2f} (strict mode):"
            )
            for rf in rationale_failures:
                summary_lines.append(f"    - {rf.description}")
        if advisory_warnings:
            summary_lines.append(f"  [WARN] {len(advisory_warnings)} advisory rationale warning(s):")
            for aw in advisory_warnings:
                summary_lines.append(f"    - {aw.description}")

    summary_text = "\n".join(summary_lines)

    return CIDiffResult(
        passed=passed,
        structural_changes=structural_changes,
        rationale_changes=rationale_changes,
        tool_changes=tool_changes,
        summary_text=summary_text,
    )


def compare_to_baseline(
    run_id: str,
    baseline: BaselineDoc | str | Path,
    config: CIDiffConfig | None = None,
    *,
    db_path: str | Path | None = None,
) -> CIDiffResult:
    """Compare a completed execution run in SQLite against a golden baseline.

    Args:
        run_id: Completed run ID to extract from the database.
        baseline: BaselineDoc or path to .baseline.json file.
        config: Optional CIDiffConfig governing similarity thresholds and policies.
        db_path: Optional path to SQLite database.

    Returns:
        CIDiffResult with pass/fail verdict and detailed deltas.
    """
    candidate = extract_baseline(run_id, db_path=db_path)
    base_doc = _resolve_baseline_doc(baseline, db_path=db_path)
    return compare_baselines(base_doc, candidate, config=config)


def compare_runs(
    baseline: BaselineDoc | str | Path,
    candidate: BaselineDoc | str | Path,
    config: CIDiffConfig | None = None,
    *,
    db_path: str | Path | None = None,
) -> CIDiffResult:
    """Public Diff API comparing a candidate run against a baseline behavioral fingerprint.

    Bridges interactive visual UI and headless CI scoring. Accepts BaselineDoc instances,
    file paths to .baseline.json files, or run IDs in SQLite.

    Args:
        baseline: Golden BaselineDoc instance, file path to .baseline.json, or run ID string.
        candidate: Candidate BaselineDoc instance, file path to .baseline.json, or run ID string.
        config: Optional CIDiffConfig governing similarity thresholds and failure policies.
        db_path: Optional SQLite database path when run IDs need extraction.

    Returns:
        CIDiffResult with pass/fail verdict, structural, rationale, and tool changes.
    """
    base_doc = _resolve_baseline_doc(baseline, db_path=db_path)
    cand_doc = _resolve_baseline_doc(candidate, db_path=db_path)
    return compare_baselines(base_doc, cand_doc, config=config)
