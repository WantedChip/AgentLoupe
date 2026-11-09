"""Unit and integration test suite for AgentLoupe pytest plugin (v0.7.4).

Tests:
1. pytester-based nested test executions verifying:
   - Identical baseline passes cleanly with fixture.
   - Structural divergence raises readable AssertionError with CI diff summary.
   - Marker style returning candidate passes and fails appropriately.
   - Marker + fixture combined workflow resolves baseline path from marker.
   - Configuration overrides from `.agentloupe/ci.toml` and marker kwargs.
   - Missing baseline file error handling.
   - Marked test without candidate return raises informative error.
2. Direct unit tests for AgentLoupeBaseline methods and configuration merging.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from agentloupe.ci.baseline import (
    BaselineDoc,
    EdgeTraversal,
    NodeVisit,
    ToolCallSummary,
    compute_args_hash,
    save_baseline,
)
from agentloupe.ci.diff_adapter import CIDiffConfig, CIDiffResult
from agentloupe.ci.pytest_plugin import AgentLoupeBaseline, pytest_configure, pytest_pyfunc_call
import agentloupe.pytest_plugin as top_pytest_plugin

pytest_plugins = ["pytester"]


# ---------------------------------------------------------------------------
# Helpers to generate BaselineDocs
# ---------------------------------------------------------------------------


def _make_sample_doc(
    *,
    nodes: list[str] | None = None,
    edges: list[tuple[str, str, str | None]] | None = None,
    tools: list[tuple[str, dict[str, Any]]] | None = None,
) -> BaselineDoc:
    node_names = nodes or ["start", "process", "end"]
    edge_tuples = edges if edges is not None else [
        ("start", "process", "Initial routing rationale"),
        ("process", "end", "Completion rationale"),
    ]
    tool_tuples = tools if tools is not None else [
        ("search_db", {"query": "sample query", "limit": 10})
    ]

    node_visits = [NodeVisit(name=name, step_index=i) for i, name in enumerate(node_names)]
    edge_traversals = [
        EdgeTraversal(source=src, target=tgt, rationale=rat)
        for src, tgt, rat in edge_tuples
    ]
    tool_summaries = [
        ToolCallSummary(name=t_name, args_hash=compute_args_hash(t_args))
        for t_name, t_args in tool_tuples
    ]

    return BaselineDoc(
        framework="langgraph",
        nodes=node_visits,
        edges=edge_traversals,
        tool_calls=tool_summaries,
    )


# ---------------------------------------------------------------------------
# Direct Unit Tests for AgentLoupeBaseline
# ---------------------------------------------------------------------------


def test_plugin_reexports_match():
    """Verify that `agentloupe.pytest_plugin` re-exports the identical symbols."""
    assert top_pytest_plugin.AgentLoupeBaseline is AgentLoupeBaseline
    assert top_pytest_plugin.pytest_configure is pytest_configure
    assert top_pytest_plugin.pytest_pyfunc_call is pytest_pyfunc_call


def test_agentloupe_baseline_compare_returns_cidiffresult(tmp_path: Path):
    """Direct test: compare() returns CIDiffResult without raising on divergence."""
    golden = _make_sample_doc(nodes=["start", "process", "end"])
    candidate = _make_sample_doc(nodes=["start", "unexpected_branch", "end"])

    golden_path = tmp_path / "golden.baseline.json"
    golden.save(golden_path)

    helper = AgentLoupeBaseline()
    result = helper.compare(candidate, baseline_path=golden_path)

    assert isinstance(result, CIDiffResult)
    assert not result.passed
    assert len(result.structural_changes) > 0
    assert helper.last_result is result


def test_agentloupe_baseline_assert_matches_passes_on_identical(tmp_path: Path):
    """Direct test: assert_matches() passes on identical baseline."""
    golden = _make_sample_doc()
    candidate = _make_sample_doc()

    golden_path = tmp_path / "golden.baseline.json"
    golden.save(golden_path)

    helper = AgentLoupeBaseline()
    result = helper.assert_matches(candidate, baseline_path=golden_path)

    assert result.passed
    assert helper._assert_called is True


def test_agentloupe_baseline_assert_matches_raises_assertion_error_with_summary(tmp_path: Path):
    """Direct test: assert_matches() raises AssertionError with readable summary on divergence."""
    golden = _make_sample_doc(nodes=["start", "process", "end"])
    candidate = _make_sample_doc(nodes=["start", "audit_log", "end"])

    golden_path = tmp_path / "golden.baseline.json"
    golden.save(golden_path)

    helper = AgentLoupeBaseline()

    with pytest.raises(AssertionError) as exc_info:
        helper.assert_matches(candidate, baseline_path=golden_path)

    error_text = str(exc_info.value)
    assert "CI Diff: FAILED." in error_text
    assert "structural change(s) detected" in error_text
    assert "Node 'process'" in error_text or "Node 'audit_log'" in error_text


def test_agentloupe_baseline_missing_file_raises_filenotfound(tmp_path: Path):
    """Direct test: missing baseline path raises FileNotFoundError with helpful guidance."""
    missing_path = tmp_path / "nonexistent.baseline.json"
    helper = AgentLoupeBaseline()

    with pytest.raises(FileNotFoundError) as exc_info:
        helper.compare(_make_sample_doc(), baseline_path=missing_path)

    assert f"Baseline file '{missing_path}' not found" in str(exc_info.value)
    assert "agentloupe ci baseline save" in str(exc_info.value)


def test_build_diff_config_hierarchical_merging():
    """Direct test: verify hierarchical configuration resolution."""
    file_defaults = {
        "fail_on_structural_change": True,
        "fail_on_rationale_change": False,
        "rationale_similarity_threshold": 0.75,
    }
    helper = AgentLoupeBaseline(default_config=file_defaults)

    # 1. Base from file defaults
    cfg1 = helper.build_diff_config()
    assert cfg1.fail_on_structural_change is True
    assert cfg1.fail_on_rationale_change is False
    assert cfg1.rationale_similarity_threshold == 0.75

    # 2. Call kwargs override file defaults
    cfg2 = helper.build_diff_config(
        fail_on_rationale_change=True,
        rationale_similarity_threshold=0.90,
    )
    assert cfg2.fail_on_rationale_change is True
    assert cfg2.rationale_similarity_threshold == 0.90
    assert cfg2.fail_on_structural_change is True


# ---------------------------------------------------------------------------
# Pytester Integration Tests (Nested Pytest Subsessions)
# ---------------------------------------------------------------------------


def test_pytester_fixture_style_passes(pytester: pytest.Pytester):
    """Pytester: test using agentloupe_baseline fixture against identical baseline passes."""
    golden = _make_sample_doc()
    golden_path = pytester.path / "golden.baseline.json"
    golden.save(golden_path)

    pytester.makepyfile(f"""
        from agentloupe.ci.baseline import load_baseline
        from agentloupe.ci.pytest_plugin import AgentLoupeBaseline

        def test_sample_pipeline(agentloupe_baseline: AgentLoupeBaseline):
            candidate = load_baseline(r"{golden_path}")
            result = agentloupe_baseline.assert_matches(candidate, baseline_path=r"{golden_path}")
            assert result.passed
    """)

    result = pytester.runpytest()
    result.assert_outcomes(passed=1, failed=0)


def test_pytester_fixture_style_fails_with_diff_summary(pytester: pytest.Pytester):
    """Pytester: test against diverged baseline fails and surfaces diff summary in failure output."""
    golden = _make_sample_doc(nodes=["step_a", "step_b"])
    golden_path = pytester.path / "golden.baseline.json"
    golden.save(golden_path)

    diverged = _make_sample_doc(nodes=["step_a", "diverged_step"])
    cand_path = pytester.path / "candidate.baseline.json"
    diverged.save(cand_path)

    pytester.makepyfile(f"""
        from agentloupe.ci.baseline import load_baseline
        from agentloupe.ci.pytest_plugin import AgentLoupeBaseline

        def test_diverged_pipeline(agentloupe_baseline: AgentLoupeBaseline):
            candidate = load_baseline(r"{cand_path}")
            agentloupe_baseline.assert_matches(candidate, baseline_path=r"{golden_path}")
    """)

    result = pytester.runpytest()
    result.assert_outcomes(passed=0, failed=1)
    # Verify that the human-readable summary appears in stdout/stderr
    result.stdout.fnmatch_lines([
        "*AssertionError: CI Diff: FAILED.*",
        "**structural change(s) detected*",
    ])


def test_pytester_marker_style_return_passes(pytester: pytest.Pytester):
    """Pytester: test with @pytest.mark.agentloupe_baseline returning candidate passes."""
    golden = _make_sample_doc()
    golden_path = pytester.path / "golden.baseline.json"
    golden.save(golden_path)

    pytester.makepyfile(f"""
        import pytest
        from agentloupe.ci.baseline import load_baseline

        @pytest.mark.agentloupe_baseline(r"{golden_path}")
        def test_declarative_pipeline():
            return load_baseline(r"{golden_path}")
    """)

    result = pytester.runpytest()
    result.assert_outcomes(passed=1, failed=0)


def test_pytester_marker_style_return_fails_with_summary(pytester: pytest.Pytester):
    """Pytester: declarative marker returning diverged candidate fails with summary."""
    golden = _make_sample_doc(nodes=["node_alpha", "node_beta"])
    golden_path = pytester.path / "golden.baseline.json"
    golden.save(golden_path)

    diverged = _make_sample_doc(nodes=["node_alpha", "node_gamma"])
    cand_path = pytester.path / "candidate.baseline.json"
    diverged.save(cand_path)

    pytester.makepyfile(f"""
        import pytest
        from agentloupe.ci.baseline import load_baseline

        @pytest.mark.agentloupe_baseline(r"{golden_path}")
        def test_declarative_pipeline_fails():
            return load_baseline(r"{cand_path}")
    """)

    result = pytester.runpytest()
    result.assert_outcomes(passed=0, failed=1)
    result.stdout.fnmatch_lines([
        "*AssertionError: CI Diff: FAILED.*",
        "**structural change(s) detected*",
    ])


def test_pytester_marker_and_fixture_combined(pytester: pytest.Pytester):
    """Pytester: marker sets baseline path, fixture assert_matches() resolves without path."""
    golden = _make_sample_doc()
    golden_path = pytester.path / "golden.baseline.json"
    golden.save(golden_path)

    pytester.makepyfile(f"""
        import pytest
        from agentloupe.ci.baseline import load_baseline
        from agentloupe.ci.pytest_plugin import AgentLoupeBaseline

        @pytest.mark.agentloupe_baseline(r"{golden_path}")
        def test_combined(agentloupe_baseline: AgentLoupeBaseline):
            candidate = load_baseline(r"{golden_path}")
            # Note: baseline_path omitted! Resolved from marker
            result = agentloupe_baseline.assert_matches(candidate)
            assert result.passed
    """)

    result = pytester.runpytest()
    result.assert_outcomes(passed=1, failed=0)


def test_pytester_marker_kwargs_strict_rationale(pytester: pytest.Pytester):
    """Pytester: marker kwargs (fail_on_rationale_change=True) turns phrasing drift into failure."""
    golden = _make_sample_doc(
        edges=[("start", "end", "The customer requested account cancellation.")]
    )
    golden_path = pytester.path / "golden.baseline.json"
    golden.save(golden_path)

    drifted = _make_sample_doc(
        edges=[("start", "end", "User wants to terminate their subscription completely.")]
    )
    cand_path = pytester.path / "candidate.baseline.json"
    drifted.save(cand_path)

    pytester.makepyfile(f"""
        import pytest
        from agentloupe.ci.baseline import load_baseline

        @pytest.mark.agentloupe_baseline(
            r"{golden_path}",
            fail_on_rationale_change=True,
            rationale_similarity_threshold=0.8,
        )
        def test_strict_rationale_fails():
            return load_baseline(r"{cand_path}")
    """)

    result = pytester.runpytest()
    result.assert_outcomes(passed=0, failed=1)
    result.stdout.fnmatch_lines([
        "*AssertionError: CI Diff: FAILED.*",
        "**rationale change(s) below threshold*",
    ])


def test_pytester_config_file_overrides_structural_failure(pytester: pytest.Pytester):
    """Pytester: configuration in .agentloupe/ci.toml can disable fail_on_structural_change."""
    golden = _make_sample_doc(nodes=["step1", "step2"])
    golden_path = pytester.path / "golden.baseline.json"
    golden.save(golden_path)

    diverged = _make_sample_doc(nodes=["step1", "step_extra", "step2"])
    cand_path = pytester.path / "candidate.baseline.json"
    diverged.save(cand_path)

    # Write .agentloupe/ci.toml
    ci_toml = pytester.path / ".agentloupe" / "ci.toml"
    ci_toml.parent.mkdir(parents=True, exist_ok=True)
    ci_toml.write_text(
        """
        [ci]
        fail_on_structural_change = false
        """,
        encoding="utf-8",
    )

    pytester.makepyfile(f"""
        import pytest
        from agentloupe.ci.baseline import load_baseline
        from agentloupe.ci.pytest_plugin import AgentLoupeBaseline

        def test_structural_ignored(agentloupe_baseline: AgentLoupeBaseline):
            candidate = load_baseline(r"{cand_path}")
            # Structural changes ignored per .agentloupe/ci.toml
            result = agentloupe_baseline.assert_matches(candidate, baseline_path=r"{golden_path}")
            assert result.passed
    """)

    result = pytester.runpytest()
    result.assert_outcomes(passed=1, failed=0)


def test_pytester_marked_test_without_candidate_or_fixture_fails(pytester: pytest.Pytester):
    """Pytester: test marked with @pytest.mark.agentloupe_baseline but returning None raises ValueError."""
    pytester.makepyfile("""
        import pytest

        @pytest.mark.agentloupe_baseline("baseline.json")
        def test_forgotten_return():
            x = 42
    """)

    result = pytester.runpytest()
    result.assert_outcomes(passed=0, failed=1)
    result.stdout.fnmatch_lines([
        "*ValueError: Test 'test_forgotten_return' is marked with @pytest.mark.agentloupe_baseline*",
    ])


def test_pytester_missing_baseline_file_reports_cleanly(pytester: pytest.Pytester):
    """Pytester: non-existent baseline file surfaces clear FileNotFoundError."""
    pytester.makepyfile("""
        from agentloupe.ci.baseline import BaselineDoc
        from agentloupe.ci.pytest_plugin import AgentLoupeBaseline

        def test_missing_baseline(agentloupe_baseline: AgentLoupeBaseline):
            doc = BaselineDoc(nodes=[], edges=[])
            agentloupe_baseline.assert_matches(doc, baseline_path="missing_file.baseline.json")
    """)

    result = pytester.runpytest()
    result.assert_outcomes(passed=0, failed=1)
    result.stdout.fnmatch_lines([
        "*FileNotFoundError: Baseline file *missing_file.baseline.json* not found.*",
    ])


def test_agentloupe_baseline_save_and_run_id_matching(tmp_path: Path):
    """Direct test: save() extracts run from SQLite and assert_matches() evaluates run_id."""
    from agentloupe.storage.db import get_connection, init_db

    db_path = tmp_path / "test_traces.db"
    init_db(db_path)
    conn = get_connection(db_path)
    base_time_ns = 1_700_000_000_000_000_000

    # Seed run_100
    for idx, node in enumerate(["step_1", "step_2"]):
        span_id = f"span_{idx}"
        start_ns = base_time_ns + (idx * 100_000_000)
        end_ns = start_ns + 50_000_000
        attrs = {
            "agentloupe.run_id": "run_100",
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
            ("run_100", span_id, None, node, "INTERNAL", start_ns, end_ns, "OK", None, json.dumps(attrs)),
        )

    # Seed diverged run_101
    for idx, node in enumerate(["step_1", "step_diverged"]):
        span_id = f"span_div_{idx}"
        start_ns = base_time_ns + (idx * 100_000_000)
        end_ns = start_ns + 50_000_000
        attrs = {
            "agentloupe.run_id": "run_101",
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
            ("run_101", span_id, None, node, "INTERNAL", start_ns, end_ns, "OK", None, json.dumps(attrs)),
        )
    conn.commit()
    conn.close()

    helper = AgentLoupeBaseline()
    baseline_file = tmp_path / "run_100.baseline.json"

    # Save baseline from run_100
    saved_path = helper.save("run_100", baseline_file, db_path=db_path)
    assert saved_path == baseline_file
    assert baseline_file.exists()

    # Compare run_100 against saved baseline (passes)
    res_pass = helper.assert_matches("run_100", baseline_path=baseline_file, db_path=db_path)
    assert res_pass.passed

    # Compare diverged run_101 against saved baseline (fails)
    with pytest.raises(AssertionError) as exc_info:
        helper.assert_matches("run_101", baseline_path=baseline_file, db_path=db_path)
    assert "CI Diff: FAILED." in str(exc_info.value)

