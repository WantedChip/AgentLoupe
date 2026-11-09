"""Comprehensive unit and integration tests for AgentLoupe CI diff adapter (v0.7.2).

Verifies:
(a) Identical baseline vs candidate -> passed=True, 0 changes.
(b) Structural change (node added/removed/order changed, diverging edge) -> passed=False under default config.
(c) Rationale wording drift above threshold -> passed=True.
(d) Rationale wording drift below threshold: passed=True (advisory warning) under default config,
    passed=False when fail_on_rationale_change=True.
(e) Tool call changes (missing tool, different args_hash) -> detected and graded.
(f) to_json() output stability and structure for CLI / GitHub Action consumption.
(g) compare_to_baseline(run_id, ...) against SQLite runs.
(h) Pluggable RationaleComparator protocol support and SequenceMatcherComparator edge cases.
(i) Public API compare_runs contract in agentloupe.diff and agentloupe.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

import agentloupe as al
from agentloupe.ci import (
    BaselineDoc,
    CIDiffConfig,
    CIDiffResult,
    EdgeTraversal,
    NodeVisit,
    RationaleChange,
    RationaleComparator,
    SequenceMatcherComparator,
    StructuralChange,
    ToolCallChange,
    ToolCallSummary,
    compare_baselines,
    compare_runs,
    compare_to_baseline,
    compute_args_hash,
    save_baseline,
)
import agentloupe.diff as al_diff
from agentloupe.storage.db import get_connection, init_db


def _make_baseline(
    *,
    nodes: list[str] | None = None,
    edges: list[tuple[str, str, str | None]] | None = None,
    tools: list[tuple[str, dict[str, Any]]] | None = None,
) -> BaselineDoc:
    """Helper to construct deterministic BaselineDoc fixtures."""
    node_names = nodes if nodes is not None else ["router", "search", "composer"]
    node_visits = [NodeVisit(name=name) for name in node_names]

    edge_traversals: list[EdgeTraversal] = []
    if edges is not None:
        for src, tgt, rat in edges:
            edge_traversals.append(EdgeTraversal(source=src, target=tgt, rationale=rat))
    else:
        # Default chain matching node_names
        for i in range(len(node_names) - 1):
            edge_traversals.append(
                EdgeTraversal(
                    source=node_names[i],
                    target=node_names[i + 1],
                    rationale=f"Default transition from {node_names[i]} to {node_names[i+1]}",
                )
            )

    tool_summaries: list[ToolCallSummary] = []
    if tools is not None:
        for t_name, t_args in tools:
            tool_summaries.append(
                ToolCallSummary(
                    name=t_name,
                    args_hash=compute_args_hash(t_args),
                    args=t_args,
                )
            )

    return BaselineDoc(
        schema_version="1.0",
        framework="langgraph",
        nodes=node_visits,
        edges=edge_traversals,
        tool_calls=tool_summaries,
        created_at="2026-11-09T12:00:00Z",
    )


# ---------------------------------------------------------------------------
# Comparator Protocol & SequenceMatcher Tests
# ---------------------------------------------------------------------------


def test_sequence_matcher_comparator_metrics():
    """Verify SequenceMatcher token ratio scoring and edge cases."""
    comp = SequenceMatcherComparator(tokenize=True)

    # Identical texts
    assert comp.similarity("exact match here", "exact match here") == 1.0

    # Empty text handling
    assert comp.similarity("", "") == 1.0
    assert comp.similarity("hello", "") == 0.0
    assert comp.similarity("", "world") == 0.0

    # Token ratio
    t1 = "User query is factual, routing to web search"
    t2 = "User query is factual, routing to google search"
    score = comp.similarity(t1, t2)
    assert 0.8 <= score < 1.0

    # Character-based comparator mode
    char_comp = SequenceMatcherComparator(tokenize=False)
    char_score = char_comp.similarity("abc", "abd")
    assert 0.6 <= char_score < 0.7


def test_custom_rationale_comparator_protocol():
    """Verify custom RationaleComparator implementations plug cleanly into CIDiffConfig."""

    class KeywordMatchComparator:
        """Custom comparator that checks keyword overlap ratio."""

        def similarity(self, text_a: str, text_b: str) -> float:
            words_a = set(text_a.lower().split())
            words_b = set(text_b.lower().split())
            if not words_a and not words_b:
                return 1.0
            if not words_a or not words_b:
                return 0.0
            overlap = len(words_a & words_b)
            union = len(words_a | words_b)
            return round(overlap / union, 4)

    assert isinstance(KeywordMatchComparator(), RationaleComparator)

    cfg = CIDiffConfig(
        rationale_similarity_threshold=0.5,
        comparator=KeywordMatchComparator(),
    )
    assert isinstance(cfg.active_comparator, KeywordMatchComparator)


# ---------------------------------------------------------------------------
# (a) Identical Baseline vs Candidate
# ---------------------------------------------------------------------------


def test_identical_baseline_vs_candidate_passes():
    """Verify identical baseline vs candidate yields passed=True and 0 changes."""
    base = _make_baseline(
        nodes=["input", "classifier", "agent", "output"],
        edges=[
            ("input", "classifier", "Parse user question"),
            ("classifier", "agent", "Question is high priority"),
            ("agent", "output", "Final synthesis complete"),
        ],
        tools=[("calculator", {"expr": "42 * 2"}), ("search", {"query": "weather"})],
    )
    candidate = _make_baseline(
        nodes=["input", "classifier", "agent", "output"],
        edges=[
            ("input", "classifier", "Parse user question"),
            ("classifier", "agent", "Question is high priority"),
            ("agent", "output", "Final synthesis complete"),
        ],
        tools=[("calculator", {"expr": "42 * 2"}), ("search", {"query": "weather"})],
    )

    result = compare_baselines(base, candidate)

    assert result.passed is True
    assert len(result.structural_changes) == 0
    assert len(result.rationale_changes) == 0
    assert len(result.tool_changes) == 0
    assert "0 changes" in result.summary_text
    assert "PASSED" in result.summary_text


# ---------------------------------------------------------------------------
# (b) Structural Changes
# ---------------------------------------------------------------------------


def test_structural_change_node_added_fails():
    """Verify an unexpected node addition fails under default config."""
    base = _make_baseline(nodes=["start", "process", "end"])
    cand = _make_baseline(nodes=["start", "process", "validator", "end"])

    result = compare_baselines(base, cand)

    assert result.passed is False
    assert len(result.structural_changes) >= 1
    types = [sc.change_type for sc in result.structural_changes]
    assert "node_added" in types
    assert "FAILED" in result.summary_text


def test_structural_change_node_removed_fails():
    """Verify a missing node fails under default config."""
    base = _make_baseline(nodes=["start", "cache_lookup", "compute", "end"])
    cand = _make_baseline(nodes=["start", "compute", "end"])

    result = compare_baselines(base, cand)

    assert result.passed is False
    types = [sc.change_type for sc in result.structural_changes]
    assert "node_removed" in types
    assert "FAILED" in result.summary_text


def test_structural_change_diverging_edge_fails():
    """Verify execution branching divergence fails under default config."""
    base = _make_baseline(
        nodes=["router", "rag_agent", "end"],
        edges=[("router", "rag_agent", "RAG path"), ("rag_agent", "end", "Done")],
    )
    cand = _make_baseline(
        nodes=["router", "web_search_agent", "end"],
        edges=[("router", "web_search_agent", "Search path"), ("web_search_agent", "end", "Done")],
    )

    result = compare_baselines(base, cand)

    assert result.passed is False
    types = [sc.change_type for sc in result.structural_changes]
    assert "diverging_edge" in types
    div_change = next(sc for sc in result.structural_changes if sc.change_type == "diverging_edge")
    assert div_change.source_node == "router"
    assert div_change.target_node_baseline == "rag_agent"
    assert div_change.target_node_candidate == "web_search_agent"


def test_structural_change_node_order_changed_fails():
    """Verify permutation in node sequence order triggers structural change failure."""
    base = _make_baseline(nodes=["step_a", "step_b", "step_c"])
    cand = _make_baseline(nodes=["step_a", "step_c", "step_b"])

    result = compare_baselines(base, cand)

    assert result.passed is False
    assert len(result.structural_changes) > 0


def test_structural_change_policy_toggle():
    """Verify fail_on_structural_change=False allows structural diff without hard failure."""
    base = _make_baseline(nodes=["step_a", "step_b"])
    cand = _make_baseline(nodes=["step_a", "step_b", "step_c"])

    cfg = CIDiffConfig(fail_on_structural_change=False)
    result = compare_baselines(base, cand, config=cfg)

    # Verdict passes because policy disabled hard structural failure
    assert result.passed is True
    assert len(result.structural_changes) > 0


# ---------------------------------------------------------------------------
# (c) Rationale Wording Drift Above Threshold
# ---------------------------------------------------------------------------


def test_rationale_wording_drift_above_threshold_passes():
    """Verify subtle phrasing variations above similarity threshold pass."""
    base = _make_baseline(
        nodes=["router", "tool"],
        edges=[
            (
                "router",
                "tool",
                "User asked for the weather in Paris, routing to weather tool",
            )
        ],
    )
    cand = _make_baseline(
        nodes=["router", "tool"],
        edges=[
            (
                "router",
                "tool",
                "User requested the weather in Paris, routing to weather tool",
            )
        ],
    )

    cfg = CIDiffConfig(rationale_similarity_threshold=0.80)
    result = compare_baselines(base, cand, config=cfg)

    assert result.passed is True
    assert len(result.structural_changes) == 0
    assert len(result.tool_changes) == 0
    assert len(result.rationale_changes) == 1

    rc = result.rationale_changes[0]
    assert rc.meets_threshold is True
    assert rc.similarity >= 0.80
    assert rc.is_warning is False
    assert rc.is_failure is False


# ---------------------------------------------------------------------------
# (d) Rationale Wording Drift Below Threshold
# ---------------------------------------------------------------------------


def test_rationale_drift_below_threshold_advisory_default():
    """Verify significant rationale drift surfaces as an advisory warning by default."""
    base = _make_baseline(
        nodes=["router", "search"],
        edges=[
            (
                "router",
                "search",
                "Identified complex factual inquiry requiring live academic knowledgebase retrieval",
            )
        ],
    )
    cand = _make_baseline(
        nodes=["router", "search"],
        edges=[
            (
                "router",
                "search",
                "Random fallback trigger",
            )
        ],
    )

    # Default config: fail_on_rationale_change = False
    cfg = CIDiffConfig(rationale_similarity_threshold=0.80, fail_on_rationale_change=False)
    result = compare_baselines(base, cand, config=cfg)

    assert result.passed is True
    assert len(result.rationale_changes) == 1

    rc = result.rationale_changes[0]
    assert rc.meets_threshold is False
    assert rc.similarity < 0.80
    assert rc.is_warning is True
    assert rc.is_failure is False
    assert "advisory" in result.summary_text.lower() or "warn" in result.summary_text.lower()


def test_rationale_drift_below_threshold_strict_fails():
    """Verify fail_on_rationale_change=True hard-fails when similarity drops below threshold."""
    base = _make_baseline(
        nodes=["router", "search"],
        edges=[
            (
                "router",
                "search",
                "Identified complex factual inquiry requiring live academic knowledgebase retrieval",
            )
        ],
    )
    cand = _make_baseline(
        nodes=["router", "search"],
        edges=[
            (
                "router",
                "search",
                "Random fallback trigger",
            )
        ],
    )

    # Strict mode: fail_on_rationale_change = True
    cfg = CIDiffConfig(rationale_similarity_threshold=0.80, fail_on_rationale_change=True)
    result = compare_baselines(base, cand, config=cfg)

    assert result.passed is False
    assert len(result.rationale_changes) == 1

    rc = result.rationale_changes[0]
    assert rc.meets_threshold is False
    assert rc.is_failure is True
    assert "FAILED" in result.summary_text


# ---------------------------------------------------------------------------
# (e) Tool Call Changes
# ---------------------------------------------------------------------------


def test_tool_call_change_missing_tool_fails():
    """Verify a missing tool invocation fails under default config."""
    base = _make_baseline(
        tools=[("calculator", {"a": 1, "b": 2}), ("database", {"query": "SELECT 1"})]
    )
    cand = _make_baseline(
        tools=[("calculator", {"a": 1, "b": 2})]
    )

    result = compare_baselines(base, cand)

    assert result.passed is False
    assert len(result.tool_changes) == 1
    tc = result.tool_changes[0]
    assert tc.change_type == "tool_missing"
    assert tc.tool_name == "database"


def test_tool_call_change_args_hash_mismatch_fails():
    """Verify differing tool arguments fail under default config."""
    base = _make_baseline(
        tools=[("fetch_page", {"url": "https://example.com/baseline"})]
    )
    cand = _make_baseline(
        tools=[("fetch_page", {"url": "https://example.com/candidate"})]
    )

    result = compare_baselines(base, cand)

    assert result.passed is False
    assert len(result.tool_changes) == 1
    tc = result.tool_changes[0]
    assert tc.change_type == "args_hash_mismatch"
    assert tc.tool_name == "fetch_page"
    assert tc.baseline_args_hash != tc.candidate_args_hash


def test_tool_call_change_policy_toggle():
    """Verify fail_on_tool_change=False allows tool argument drift without failing CI."""
    base = _make_baseline(
        tools=[("fetch_page", {"url": "https://example.com/v1"})]
    )
    cand = _make_baseline(
        tools=[("fetch_page", {"url": "https://example.com/v2"})]
    )

    cfg = CIDiffConfig(fail_on_tool_change=False)
    result = compare_baselines(base, cand, config=cfg)

    assert result.passed is True
    assert len(result.tool_changes) == 1


# ---------------------------------------------------------------------------
# (f) to_json() Output Stability & Structure
# ---------------------------------------------------------------------------


def test_to_json_structure_and_stability():
    """Verify to_json() produces the exact schema expected by CLI and GitHub Actions."""
    base = _make_baseline(
        nodes=["router", "agent"],
        edges=[("router", "agent", "Original plan")],
        tools=[("search", {"q": "python"})],
    )
    cand = _make_baseline(
        nodes=["router", "agent"],
        edges=[("router", "agent", "Diverged plan")],
        tools=[("search", {"q": "rust"})],
    )

    cfg = CIDiffConfig(fail_on_tool_change=False, fail_on_rationale_change=False)
    result = compare_baselines(base, cand, config=cfg)

    # to_json() returns dictionary for structured programmatic consumption
    json_dict = result.to_json()
    assert isinstance(json_dict, dict)

    required_keys = {
        "passed",
        "summary_text",
        "structural_changes",
        "rationale_changes",
        "tool_changes",
        "counts",
    }
    assert required_keys.issubset(json_dict.keys())

    assert isinstance(json_dict["passed"], bool)
    assert isinstance(json_dict["summary_text"], str)
    assert isinstance(json_dict["structural_changes"], list)
    assert isinstance(json_dict["rationale_changes"], list)
    assert isinstance(json_dict["tool_changes"], list)
    assert isinstance(json_dict["counts"], dict)

    # JSON string round-trip test
    dumped = json.dumps(json_dict)
    loaded = json.loads(dumped)
    assert loaded["passed"] == json_dict["passed"]
    assert loaded["counts"] == json_dict["counts"]

    # to_json_str output stability
    str_1 = result.to_json_str()
    str_2 = result.to_json_str()
    assert str_1 == str_2
    assert str_1.endswith("\n")


# ---------------------------------------------------------------------------
# (g) compare_to_baseline(run_id, ...) Against SQLite Runs
# ---------------------------------------------------------------------------


def _insert_run_spans(db_path: Path, run_id: str, nodes: list[str]) -> None:
    """Helper to seed SQLite with spans representing an execution run."""
    conn = get_connection(db_path)
    base_time_ns = 1_700_000_000_000_000_000
    for idx, node in enumerate(nodes):
        span_id = f"span_{run_id}_{idx:03d}"
        start_ns = base_time_ns + (idx * 100_000_000)
        end_ns = start_ns + 50_000_000
        attrs = {
            "agentloupe.run_id": run_id,
            "agentloupe.node.name": node,
            "gen_ai.operation.name": "node",
            "agentloupe.step": idx + 1,
        }
        conn.execute(
            """
            INSERT INTO spans (trace_id, span_id, parent_span_id, name, kind,
                               start_time, end_time, status, status_message, attributes_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id,
                span_id,
                None,
                node,
                "INTERNAL",
                start_ns,
                end_ns,
                "OK",
                None,
                json.dumps(attrs),
            ),
        )
    conn.commit()
    conn.close()


def test_compare_to_baseline_sqlite_run_success(tmp_path: Path):
    """Verify compare_to_baseline matches a live SQLite run against golden baseline."""
    db_file = tmp_path / "test_agentloupe.db"
    init_db(db_file)

    run_id = "run_sqlite_001"
    _insert_run_spans(db_file, run_id, ["entry", "process", "exit"])

    golden = _make_baseline(nodes=["entry", "process", "exit"])

    result = compare_to_baseline(run_id, golden, db_path=db_file)
    assert result.passed is True
    assert len(result.structural_changes) == 0


def test_compare_to_baseline_sqlite_run_diverged(tmp_path: Path):
    """Verify compare_to_baseline flags structural regression in a live SQLite run."""
    db_file = tmp_path / "test_agentloupe.db"
    init_db(db_file)

    run_id = "run_sqlite_002"
    _insert_run_spans(db_file, run_id, ["entry", "diverged_node", "exit"])

    golden = _make_baseline(nodes=["entry", "process", "exit"])

    result = compare_to_baseline(run_id, golden, db_path=db_file)
    assert result.passed is False
    assert len(result.structural_changes) > 0


# ---------------------------------------------------------------------------
# Public API Contract (agentloupe.diff and top-level agentloupe)
# ---------------------------------------------------------------------------


def test_compare_runs_public_api_contract(tmp_path: Path):
    """Verify public compare_runs contract across BaselineDoc, file paths, and run IDs."""
    db_file = tmp_path / "test_public_api.db"
    init_db(db_file)

    run_id = "run_public_001"
    _insert_run_spans(db_file, run_id, ["node_1", "node_2"])

    base_doc = _make_baseline(nodes=["node_1", "node_2"])
    base_file = tmp_path / "golden.baseline.json"
    save_baseline(base_doc, base_file)

    # 1. Compare two BaselineDoc instances
    res1 = al_diff.compare_runs(base_doc, base_doc)
    assert res1.passed is True

    # 2. Compare file path against live run_id
    res2 = al.compare_runs(base_file, run_id, db_path=db_file)
    assert res2.passed is True

    # 3. Top-level re-export parity
    assert al.compare_runs is compare_runs
    assert al_diff.compare_runs is compare_runs
