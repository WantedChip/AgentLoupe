"""Run diff engine for AgentLoupe (v0.3.4).

Performs sequence alignment and state-level comparison between two agent pipeline runs
using Myers Diff / Longest Common Subsequence (LCS) on (node_name, subgraph_scope).
Identifies the first diverging edge where execution transitions split.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import logging
from pathlib import Path
from typing import Any

from agentloupe.diff.schema import (
    AlignedStep,
    DiffSummary,
    DivergingEdge,
    RunDiff,
    StateDiff,
    ValueDiff,
)
from agentloupe.replay.export import build_run_bundle
from agentloupe.replay.schema import CheckpointRecordExport, RunBundle, SpanRecordExport

logger = logging.getLogger(__name__)


@dataclass
class ExecutionStep:
    """Internal normalized representation of a single execution step within a run."""

    index: int
    node_name: str
    subgraph_scope: str = ""
    state: dict[str, Any] = field(default_factory=dict)
    checkpoint_id: str | None = None
    span_id: str | None = None
    duration_ms: float | None = None
    attributes: dict[str, Any] = field(default_factory=dict)


def _calculate_span_duration_ms(start_time: int, end_time: int | None) -> float | None:
    """Calculate duration in milliseconds from start_time and end_time timestamps."""
    if end_time is None or start_time is None:
        return None
    delta = end_time - start_time
    if delta < 0:
        return 0.0
    # Nanoseconds (standard OTel) vs Milliseconds vs Seconds heuristic
    if start_time > 1_000_000_000_000_000 or delta > 1_000_000_000:
        return round(delta / 1_000_000.0, 3)
    elif start_time > 1_000_000_000:
        return round(float(delta), 3)
    else:
        return round(float(delta) * 1000.0, 3)


def _extract_node_name_from_checkpoint(
    cp: CheckpointRecordExport,
    prev_cp: CheckpointRecordExport | None = None,
) -> str:
    """Extract or infer the node name associated with a checkpoint record."""
    meta = cp.metadata if isinstance(cp.metadata, dict) else {}

    for key in ("node_name", "langgraph_node", "node"):
        if meta.get(key):
            return str(meta[key])

    if isinstance(meta.get("writes"), dict):
        valid_writes = [k for k in meta["writes"].keys() if not k.startswith("__")]
        if valid_writes:
            return valid_writes[0]

    raw_cp = cp.checkpoint if isinstance(cp.checkpoint, dict) else {}
    versions_seen = raw_cp.get("versions_seen", {})
    if isinstance(versions_seen, dict):
        prev_seen = set()
        if prev_cp and isinstance(prev_cp.checkpoint, dict):
            prev_seen = set(prev_cp.checkpoint.get("versions_seen", {}).keys())
        new_keys = [k for k in versions_seen.keys() if k not in prev_seen and not k.startswith("__")]
        if new_keys:
            return new_keys[0]
        valid_keys = [k for k in versions_seen.keys() if not k.startswith("__")]
        if valid_keys:
            return valid_keys[-1]

    if meta.get("source") == "input" or cp.superstep_index <= 0:
        return "__start__"

    updated = raw_cp.get("updated_channels", [])
    if isinstance(updated, list):
        for ch in updated:
            if isinstance(ch, str) and ch.startswith("branch:to:"):
                return ch.split("branch:to:", 1)[1]

    return f"step_{cp.superstep_index}"


def extract_execution_steps(bundle: RunBundle) -> list[ExecutionStep]:
    """Extract an ordered sequence of execution steps from a RunBundle.

    Correlates node-level OpenTelemetry spans with state checkpoints.
    Gracefully handles span-only, checkpoint-only, and composite runs.
    """
    steps: list[ExecutionStep] = []

    # Map checkpoints by superstep_index and ID
    checkpoints_by_step: dict[int, CheckpointRecordExport] = {}
    checkpoints_by_id: dict[str, CheckpointRecordExport] = {}
    sorted_checkpoints = sorted(
        bundle.checkpoints,
        key=lambda c: (c.superstep_index, c.created_at, c.checkpoint_id),
    )
    for c in sorted_checkpoints:
        checkpoints_by_step[c.superstep_index] = c
        checkpoints_by_id[c.checkpoint_id] = c

    # Identify node spans
    node_spans: list[SpanRecordExport] = []
    has_explicit_node_spans = any(
        s.attributes.get("agentloupe.node.name")
        or s.attributes.get("gen_ai.operation.name") == "node"
        for s in bundle.spans
    )

    if has_explicit_node_spans:
        candidate_spans = [
            s
            for s in bundle.spans
            if (s.attributes.get("agentloupe.node.name") or s.attributes.get("gen_ai.operation.name") == "node")
            and s.attributes.get("gen_ai.operation.name") != "invoke"
            and s.name not in ("LangGraph", "invoke", "agentloupe")
        ]
        candidate_ids = {s.span_id for s in candidate_spans}
        # Keep top-level node spans (exclude child spans nested inside another node span)
        node_spans = [s for s in candidate_spans if s.parent_span_id not in candidate_ids]
    else:
        # Fallback for generic pipelines: exclude root trace if multiple spans exist
        non_roots = [
            s
            for s in bundle.spans
            if s.parent_span_id is not None and s.name not in ("LangGraph", "invoke", "agentloupe")
        ]
        if non_roots:
            non_root_ids = {s.span_id for s in non_roots}
            node_spans = [s for s in non_roots if s.parent_span_id not in non_root_ids]
        elif bundle.spans:
            node_spans = list(bundle.spans)

    # Sort node spans chronologically
    node_spans.sort(key=lambda s: (s.start_time, s.span_id))

    # Case 1: Node spans present
    if node_spans:
        for idx, span in enumerate(node_spans):
            attrs = span.attributes if isinstance(span.attributes, dict) else {}
            node_name = str(attrs.get("agentloupe.node.name") or span.name)
            subgraph = str(attrs.get("agentloupe.subgraph") or "")
            step_attr = attrs.get("agentloupe.step")
            chk_id_attr = attrs.get("agentloupe.checkpoint_id")

            matched_cp: CheckpointRecordExport | None = None
            if chk_id_attr and chk_id_attr in checkpoints_by_id:
                matched_cp = checkpoints_by_id[chk_id_attr]
            elif step_attr is not None:
                try:
                    step_int = int(step_attr)
                    matched_cp = checkpoints_by_step.get(step_int)
                except (ValueError, TypeError):
                    pass

            if matched_cp is None and sorted_checkpoints:
                # Positional match against non-negative checkpoints
                exec_cps = [c for c in sorted_checkpoints if c.superstep_index >= 0]
                if idx < len(exec_cps):
                    matched_cp = exec_cps[idx]

            state_dict: dict[str, Any] = {}
            checkpoint_id: str | None = None
            if matched_cp is not None:
                state_dict = matched_cp.state if isinstance(matched_cp.state, dict) else {"_value": matched_cp.state}
                checkpoint_id = matched_cp.checkpoint_id
            elif "agentloupe.state" in attrs:
                raw_st = attrs["agentloupe.state"]
                try:
                    state_dict = json.loads(raw_st) if isinstance(raw_st, str) else dict(raw_st)
                except Exception:
                    state_dict = {"_value": str(raw_st)}
            elif "agentloupe.output" in attrs:
                raw_out = attrs["agentloupe.output"]
                try:
                    state_dict = json.loads(raw_out) if isinstance(raw_out, str) else dict(raw_out)
                except Exception:
                    state_dict = {"_value": str(raw_out)}

            duration_ms = _calculate_span_duration_ms(span.start_time, span.end_time)

            steps.append(
                ExecutionStep(
                    index=idx,
                    node_name=node_name,
                    subgraph_scope=subgraph,
                    state=state_dict,
                    checkpoint_id=checkpoint_id,
                    span_id=span.span_id,
                    duration_ms=duration_ms,
                    attributes=attrs,
                )
            )

    # Case 2: No node spans, but checkpoints present
    elif sorted_checkpoints:
        # Filter execution checkpoints (superstep >= 0 if present, else all)
        exec_cps = [c for c in sorted_checkpoints if c.superstep_index >= 0]
        if not exec_cps:
            exec_cps = sorted_checkpoints

        prev_cp: CheckpointRecordExport | None = None
        for idx, cp in enumerate(exec_cps):
            node_name = _extract_node_name_from_checkpoint(cp, prev_cp)
            state_dict = cp.state if isinstance(cp.state, dict) else {"_value": cp.state}
            duration_ms = (
                max(0.0, float(cp.created_at - prev_cp.created_at))
                if prev_cp is not None and cp.created_at is not None and prev_cp.created_at is not None
                else None
            )

            steps.append(
                ExecutionStep(
                    index=idx,
                    node_name=node_name,
                    subgraph_scope=cp.checkpoint_ns,
                    state=state_dict,
                    checkpoint_id=cp.checkpoint_id,
                    span_id=None,
                    duration_ms=duration_ms,
                    attributes=cp.metadata if isinstance(cp.metadata, dict) else {},
                )
            )
            prev_cp = cp

    return steps


def diff_states(state_a: Any, state_b: Any) -> StateDiff:
    """Compute key-level additions, removals, and modifications between two states."""
    keys_added: list[str] = []
    keys_removed: list[str] = []
    keys_modified: dict[str, ValueDiff] = {}

    if not isinstance(state_a, dict) and not isinstance(state_b, dict):
        if state_a != state_b:
            keys_modified["_value"] = ValueDiff(old=state_a, new=state_b)
        return StateDiff(
            keys_added=[],
            keys_removed=[],
            keys_modified=keys_modified,
        )

    dict_a = state_a if isinstance(state_a, dict) else {"_value": state_a}
    dict_b = state_b if isinstance(state_b, dict) else {"_value": state_b}

    all_keys = set(dict_a.keys()) | set(dict_b.keys())
    for k in sorted(all_keys):
        if k in dict_b and k not in dict_a:
            keys_added.append(k)
        elif k in dict_a and k not in dict_b:
            keys_removed.append(k)
        else:
            val_a = dict_a[k]
            val_b = dict_b[k]
            if val_a != val_b:
                keys_modified[k] = ValueDiff(old=val_a, new=val_b)

    keys_added.sort()
    keys_removed.sort()

    return StateDiff(
        keys_added=keys_added,
        keys_removed=keys_removed,
        keys_modified=keys_modified,
    )


def align_step_sequences(
    steps_a: list[ExecutionStep],
    steps_b: list[ExecutionStep],
) -> list[tuple[ExecutionStep | None, ExecutionStep | None]]:
    """Align two sequences of ExecutionStep using Longest Common Subsequence (LCS).

    Matches steps based on identity key: (node_name, subgraph_scope).
    Returns list of aligned pairs (step_a, step_b) where either element may be None.
    """
    n = len(steps_a)
    m = len(steps_b)

    if n == 0 and m == 0:
        return []
    if n == 0:
        return [(None, b) for b in steps_b]
    if m == 0:
        return [(a, None) for a in steps_a]

    # Compute DP table for LCS
    dp = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        key_a = (steps_a[i - 1].node_name, steps_a[i - 1].subgraph_scope)
        for j in range(1, m + 1):
            key_b = (steps_b[j - 1].node_name, steps_b[j - 1].subgraph_scope)
            if key_a == key_b:
                dp[i][j] = dp[i - 1][j - 1] + 1
            else:
                dp[i][j] = max(dp[i - 1][j], dp[i][j - 1])

    # Backtrack to reconstruct aligned sequence deterministically
    aligned_pairs: list[tuple[ExecutionStep | None, ExecutionStep | None]] = []
    i, j = n, m
    while i > 0 or j > 0:
        if i > 0 and j > 0 and (steps_a[i - 1].node_name, steps_a[i - 1].subgraph_scope) == (
            steps_b[j - 1].node_name,
            steps_b[j - 1].subgraph_scope,
        ):
            aligned_pairs.append((steps_a[i - 1], steps_b[j - 1]))
            i -= 1
            j -= 1
        elif i > 0 and (j == 0 or dp[i - 1][j] >= dp[i][j - 1]):
            # Deletion from A before insertion into B for deterministic tie-breaking
            aligned_pairs.append((steps_a[i - 1], None))
            i -= 1
        else:
            aligned_pairs.append((None, steps_b[j - 1]))
            j -= 1

    aligned_pairs.reverse()
    return aligned_pairs


def find_first_diverging_edge(
    steps_a: list[ExecutionStep],
    steps_b: list[ExecutionStep],
) -> DivergingEdge | None:
    """Identify the earliest conditional branch where two runs transition to differing target nodes.

    Returns DivergingEdge pointing at the branching decision point, or None if identical.
    """
    if not steps_a and not steps_b:
        return None

    if not steps_a or not steps_b:
        return DivergingEdge(
            source_node="START",
            target_node_a=steps_a[0].node_name if steps_a else None,
            target_node_b=steps_b[0].node_name if steps_b else None,
            step_index_a=0 if steps_a else None,
            step_index_b=0 if steps_b else None,
            description=(
                f"Run A started at '{steps_a[0].node_name}' while Run B was empty"
                if steps_a
                else f"Run A was empty while Run B started at '{steps_b[0].node_name}'"
            ),
        )

    # Divergence at the very first step
    if (steps_a[0].node_name, steps_a[0].subgraph_scope) != (steps_b[0].node_name, steps_b[0].subgraph_scope):
        return DivergingEdge(
            source_node="START",
            target_node_a=steps_a[0].node_name,
            target_node_b=steps_b[0].node_name,
            step_index_a=0,
            step_index_b=0,
            description=(
                f"At START, Run A branched to '{steps_a[0].node_name}' "
                f"while Run B branched to '{steps_b[0].node_name}'"
            ),
        )

    # Walk matching steps to identify where next transition branches
    min_len = min(len(steps_a), len(steps_b))
    for k in range(min_len):
        target_a = steps_a[k + 1].node_name if k + 1 < len(steps_a) else None
        scope_a = steps_a[k + 1].subgraph_scope if k + 1 < len(steps_a) else None

        target_b = steps_b[k + 1].node_name if k + 1 < len(steps_b) else None
        scope_b = steps_b[k + 1].subgraph_scope if k + 1 < len(steps_b) else None

        if (target_a, scope_a) != (target_b, scope_b):
            src_node = steps_a[k].node_name
            desc = (
                f"At node '{src_node}' (step {k}), Run A transitioned to "
                f"'{target_a or 'END'}' while Run B transitioned to '{target_b or 'END'}'"
            )
            return DivergingEdge(
                source_node=src_node,
                target_node_a=target_a,
                target_node_b=target_b,
                step_index_a=k,
                step_index_b=k,
                description=desc,
            )

    return None


def diff_runs(
    run_a_id: str | RunBundle | None = None,
    run_b_id: str | RunBundle | None = None,
    *,
    db_path: str | Path | None = None,
    run_a: str | RunBundle | None = None,
    run_b: str | RunBundle | None = None,
) -> RunDiff:
    """Compare two agent execution runs and return a structured RunDiff description.

    Performs sequence alignment on execution steps via Myers Diff / LCS,
    computes state mutations within matched step pairs, and flags the earliest
    conditional branching divergence.

    Args:
        run_a_id: Target run ID string or pre-loaded RunBundle for baseline Run A.
        run_b_id: Target run ID string or pre-loaded RunBundle for comparison Run B.
        db_path: Optional custom path to AgentLoupe SQLite database.
        run_a: Keyword alias for run_a_id.
        run_b: Keyword alias for run_b_id.

    Returns:
        Structured RunDiff instance.
    """
    a_input = run_a_id if run_a_id is not None else run_a
    b_input = run_b_id if run_b_id is not None else run_b

    if a_input is None or b_input is None:
        raise ValueError("Both Run A and Run B must be provided to diff_runs")

    # Load bundle A
    if isinstance(a_input, RunBundle):
        bundle_a = a_input
    else:
        bundle_a = build_run_bundle(str(a_input), db_path=db_path)
        if not bundle_a.spans and not bundle_a.checkpoints:
            raise ValueError(f"Run '{a_input}' not found or contains no telemetry data")

    # Load bundle B
    if isinstance(b_input, RunBundle):
        bundle_b = b_input
    else:
        bundle_b = build_run_bundle(str(b_input), db_path=db_path)
        if not bundle_b.spans and not bundle_b.checkpoints:
            raise ValueError(f"Run '{b_input}' not found or contains no telemetry data")

    steps_a = extract_execution_steps(bundle_a)
    steps_b = extract_execution_steps(bundle_b)

    aligned_pairs = align_step_sequences(steps_a, steps_b)
    first_diverging_edge = find_first_diverging_edge(steps_a, steps_b)

    aligned_steps: list[AlignedStep] = []
    identical_count = 0
    modified_count = 0
    only_a_count = 0
    only_b_count = 0

    for idx, (st_a, st_b) in enumerate(aligned_pairs):
        if st_a is not None and st_b is not None:
            state_diff = diff_states(st_a.state, st_b.state)
            dur_diff = (
                round(st_b.duration_ms - st_a.duration_ms, 3)
                if st_a.duration_ms is not None and st_b.duration_ms is not None
                else None
            )
            status_val = "modified" if state_diff.has_changes else "identical"
            if status_val == "identical":
                identical_count += 1
            else:
                modified_count += 1

            aligned_steps.append(
                AlignedStep(
                    step_index=idx,
                    step_a=st_a.index,
                    step_b=st_b.index,
                    node_name=st_a.node_name,
                    subgraph_scope=st_a.subgraph_scope,
                    status=status_val,
                    state_diff=state_diff,
                    duration_a_ms=st_a.duration_ms,
                    duration_b_ms=st_b.duration_ms,
                    duration_diff_ms=dur_diff,
                    span_id_a=st_a.span_id,
                    span_id_b=st_b.span_id,
                    checkpoint_id_a=st_a.checkpoint_id,
                    checkpoint_id_b=st_b.checkpoint_id,
                )
            )
        elif st_a is not None:
            only_a_count += 1
            aligned_steps.append(
                AlignedStep(
                    step_index=idx,
                    step_a=st_a.index,
                    step_b=None,
                    node_name=st_a.node_name,
                    subgraph_scope=st_a.subgraph_scope,
                    status="only_a",
                    state_diff=None,
                    duration_a_ms=st_a.duration_ms,
                    duration_b_ms=None,
                    duration_diff_ms=None,
                    span_id_a=st_a.span_id,
                    span_id_b=None,
                    checkpoint_id_a=st_a.checkpoint_id,
                    checkpoint_id_b=None,
                )
            )
        elif st_b is not None:
            only_b_count += 1
            aligned_steps.append(
                AlignedStep(
                    step_index=idx,
                    step_a=None,
                    step_b=st_b.index,
                    node_name=st_b.node_name,
                    subgraph_scope=st_b.subgraph_scope,
                    status="only_b",
                    state_diff=None,
                    duration_a_ms=None,
                    duration_b_ms=st_b.duration_ms,
                    duration_diff_ms=None,
                    span_id_a=None,
                    span_id_b=st_b.span_id,
                    checkpoint_id_a=None,
                    checkpoint_id_b=st_b.checkpoint_id,
                )
            )

    has_state_div = modified_count > 0
    has_struct_div = (only_a_count > 0 or only_b_count > 0) or (first_diverging_edge is not None)
    is_identical = (not has_state_div) and (not has_struct_div)

    summary = DiffSummary(
        total_steps_a=len(steps_a),
        total_steps_b=len(steps_b),
        aligned_steps_count=len(aligned_steps),
        identical_steps_count=identical_count,
        modified_steps_count=modified_count,
        only_a_steps_count=only_a_count,
        only_b_steps_count=only_b_count,
        has_state_divergence=has_state_div,
        has_structural_divergence=has_struct_div,
    )

    return RunDiff(
        run_a_id=bundle_a.run_id,
        run_b_id=bundle_b.run_id,
        is_identical=is_identical,
        aligned_steps=aligned_steps,
        first_diverging_edge=first_diverging_edge,
        summary=summary,
    )
