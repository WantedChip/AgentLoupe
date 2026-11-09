"""Tests for AgentLoupe CI CLI subcommands (v0.7.3).

Verifies exit code conventions:
- 0 = Success (comparison passed, baseline saved)
- 1 = Regression Failure (behavioral diff detected, passed=False)
- 2 = Unexpected Error (bad argument, missing file, malformed JSON, unhandled exception)
Also verifies deterministic JSON output, error stderr formatting, config file support,
and 'agentloupe ci run' pipeline execution.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
import pytest
from typer.testing import CliRunner

from agentloupe.ci.baseline import (
    BaselineDoc,
    EdgeTraversal,
    NodeVisit,
    ToolCallSummary,
    compute_args_hash,
    load_baseline,
    save_baseline,
)
from agentloupe.ci.cli import ci_app
from agentloupe.ci.diff_adapter import CIDiffResult
from agentloupe.cli import app
from agentloupe.storage.db import get_connection, init_db


@pytest.fixture
def runner() -> CliRunner:
    """Typer CLI runner fixture."""
    return CliRunner()


@pytest.fixture
def sample_db(tmp_path: Path) -> Path:
    """Create and seed a temporary SQLite database with known runs."""
    db_path = tmp_path / "traces.db"
    init_db(db_path)
    conn = get_connection(db_path)
    base_time_ns = 1_700_000_000_000_000_000

    # Seed run_success: nodes [start, planner, tool_exec, end]
    for idx, node in enumerate(["start", "planner", "tool_exec", "end"]):
        span_id = f"span_success_{idx:03d}"
        start_ns = base_time_ns + (idx * 100_000_000)
        end_ns = start_ns + 50_000_000
        attrs: dict[str, Any] = {
            "agentloupe.run_id": "run_success",
            "agentloupe.node.name": node,
            "gen_ai.operation.name": "node",
            "agentloupe.step": idx + 1,
        }
        if node == "tool_exec":
            attrs["gen_ai.tool.name"] = "search"
            attrs["gen_ai.tool.call.arguments"] = json.dumps({"q": "test"})
        conn.execute(
            """
            INSERT INTO spans (trace_id, span_id, parent_span_id, name, kind,
                               start_time, end_time, status, status_message, attributes_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            ("run_success", span_id, None, node, "INTERNAL", start_ns, end_ns, "OK", None, json.dumps(attrs)),
        )

    # Seed rationale for planner in run_success
    conn.execute(
        """
        INSERT INTO decision_rationale (span_id, run_id, node_name, selected_edge, reason, confidence, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        ("span_success_001", "run_success", "planner", "tool_exec", "Query needed searching", 0.95, base_time_ns + 150_000_000),
    )

    # Seed run_diverged: nodes [start, direct_answer, end] (missing planner & tool_exec)
    for idx, node in enumerate(["start", "direct_answer", "end"]):
        span_id = f"span_diverged_{idx:03d}"
        start_ns = base_time_ns + 1_000_000_000 + (idx * 100_000_000)
        end_ns = start_ns + 50_000_000
        attrs = {
            "agentloupe.run_id": "run_diverged",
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
            ("run_diverged", span_id, None, node, "INTERNAL", start_ns, end_ns, "OK", None, json.dumps(attrs)),
        )

    conn.commit()
    conn.close()
    return db_path


@pytest.fixture
def golden_baseline_path(tmp_path: Path) -> Path:
    """Create a golden baseline matching run_success."""
    doc = BaselineDoc(
        schema_version="1.0",
        framework="langgraph",
        nodes=[
            NodeVisit(name="start"),
            NodeVisit(name="planner"),
            NodeVisit(name="tool_exec"),
            NodeVisit(name="end"),
        ],
        edges=[
            EdgeTraversal(source="start", target="planner"),
            EdgeTraversal(source="planner", target="tool_exec", rationale="Query needed searching"),
            EdgeTraversal(source="tool_exec", target="end"),
        ],
        tool_calls=[
            ToolCallSummary(
                name="search",
                args_hash=compute_args_hash({"q": "test"}),
            )
        ],
        created_at="2026-11-09T00:00:00Z",
    )
    path = tmp_path / "golden.baseline.json"
    save_baseline(doc, path)
    return path


# ---------------------------------------------------------------------------
# 1. Discovery and Help
# ---------------------------------------------------------------------------


def test_cli_help_discovery(runner: CliRunner) -> None:
    """Verify that root agentloupe and ci subcommands are discoverable."""
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0, f"Output: {result.output}"
    assert "ci" in result.output
    assert "server" in result.output

    ci_result = runner.invoke(app, ["ci", "--help"])
    assert ci_result.exit_code == 0
    assert "baseline" in ci_result.output
    assert "compare" in ci_result.output
    assert "run" in ci_result.output

    baseline_result = runner.invoke(app, ["ci", "baseline", "--help"])
    assert baseline_result.exit_code == 0
    assert "save" in baseline_result.output


def test_cli_version(runner: CliRunner) -> None:
    """Verify --version flag prints version and exits 0."""
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0, f"Output: {result.output}"
    assert "AgentLoupe version" in result.output


# ---------------------------------------------------------------------------
# 2. Baseline Save
# ---------------------------------------------------------------------------


def test_baseline_save_success(runner: CliRunner, sample_db: Path, tmp_path: Path) -> None:
    """Verify 'agentloupe ci baseline save' extracts run and writes valid baseline file."""
    out_path = tmp_path / "extracted.baseline.json"
    result = runner.invoke(
        app,
        [
            "ci",
            "baseline",
            "save",
            "run_success",
            str(out_path),
            "--db-path",
            str(sample_db),
        ],
    )
    assert result.exit_code == 0, f"Output: {result.output}"
    assert "Baseline saved successfully" in result.output
    assert out_path.exists()

    loaded = load_baseline(out_path)
    assert loaded.schema_version == "1.0"
    assert [n.name for n in loaded.nodes] == ["start", "planner", "tool_exec", "end"]
    assert len(loaded.tool_calls) == 1
    assert loaded.tool_calls[0].name == "search"
    # Args should be hashed, raw args should be None by default
    assert loaded.tool_calls[0].args is None
    assert loaded.tool_calls[0].args_hash is not None


def test_baseline_save_include_tool_args_and_no_rationale(
    runner: CliRunner, sample_db: Path, tmp_path: Path
) -> None:
    """Verify flags --include-tool-args and --no-rationale."""
    out_path = tmp_path / "custom.baseline.json"
    result = runner.invoke(
        app,
        [
            "ci",
            "baseline",
            "save",
            "run_success",
            str(out_path),
            "--include-tool-args",
            "--no-rationale",
            "--db-path",
            str(sample_db),
        ],
    )
    assert result.exit_code == 0, f"Output: {result.output}"
    loaded = load_baseline(out_path)
    # Tool args should be retained
    assert loaded.tool_calls[0].args == {"q": "test"}
    # Rationale should be stripped
    for edge in loaded.edges:
        assert edge.rationale is None


def test_baseline_save_unknown_run_exits_2(runner: CliRunner, sample_db: Path, tmp_path: Path) -> None:
    """Verify unknown run produces exit code 2 and clear stderr message without traceback."""
    out_path = tmp_path / "out.json"
    result = runner.invoke(
        app,
        [
            "ci",
            "baseline",
            "save",
            "nonexistent_run",
            str(out_path),
            "--db-path",
            str(sample_db),
        ],
    )
    assert result.exit_code == 2
    assert "Error:" in result.output
    assert "not found" in result.output
    assert "Traceback" not in result.output


# ---------------------------------------------------------------------------
# 3. Compare Subcommand
# ---------------------------------------------------------------------------


def test_compare_matching_run_exit_0(
    runner: CliRunner, golden_baseline_path: Path, sample_db: Path
) -> None:
    """Verify 'agentloupe ci compare' returns exit code 0 when run matches baseline."""
    result = runner.invoke(
        app,
        [
            "ci",
            "compare",
            str(golden_baseline_path),
            "run_success",
            "--db-path",
            str(sample_db),
        ],
    )
    assert result.exit_code == 0, f"Output: {result.output}"
    assert "CI Diff: PASSED" in result.output


def test_compare_diverging_run_exit_1(
    runner: CliRunner, golden_baseline_path: Path, sample_db: Path
) -> None:
    """Verify 'agentloupe ci compare' returns exit code 1 when candidate has structural regression."""
    result = runner.invoke(
        app,
        [
            "ci",
            "compare",
            str(golden_baseline_path),
            "run_diverged",
            "--db-path",
            str(sample_db),
        ],
    )
    assert result.exit_code == 1
    assert "CI Diff: FAILED" in result.output
    assert "structural change(s) detected" in result.output


def test_compare_format_json_matching(
    runner: CliRunner, golden_baseline_path: Path, sample_db: Path
) -> None:
    """Verify --format json produces valid JSON matching CIDiffResult.to_json() schema."""
    result = runner.invoke(
        app,
        [
            "ci",
            "compare",
            str(golden_baseline_path),
            "run_success",
            "--format",
            "json",
            "--db-path",
            str(sample_db),
        ],
    )
    assert result.exit_code == 0, f"Output: {result.output}"
    data = json.loads(result.stdout)
    assert data["passed"] is True
    assert data["counts"]["structural"] == 0
    assert data["counts"]["rationale"] == 0
    assert data["counts"]["tool"] == 0
    assert "summary_text" in data
    assert isinstance(data["structural_changes"], list)
    assert isinstance(data["rationale_changes"], list)
    assert isinstance(data["tool_changes"], list)


def test_compare_format_json_diverging(
    runner: CliRunner, golden_baseline_path: Path, sample_db: Path
) -> None:
    """Verify --format json on regression produces exit code 1 and valid JSON with change lists."""
    result = runner.invoke(
        app,
        [
            "ci",
            "compare",
            str(golden_baseline_path),
            "run_diverged",
            "--format",
            "json",
            "--db-path",
            str(sample_db),
        ],
    )
    assert result.exit_code == 1
    data = json.loads(result.stdout)
    assert data["passed"] is False
    assert data["counts"]["structural"] > 0
    assert len(data["structural_changes"]) > 0


def test_compare_policy_flags_override(
    runner: CliRunner, golden_baseline_path: Path, sample_db: Path
) -> None:
    """Verify --no-fail-on-structural allows structural changes without failing CI (exit code 0)."""
    result = runner.invoke(
        app,
        [
            "ci",
            "compare",
            str(golden_baseline_path),
            "run_diverged",
            "--no-fail-on-structural",
            "--no-fail-on-tool",
            "--db-path",
            str(sample_db),
        ],
    )
    assert result.exit_code == 0, f"Output: {result.output}"
    assert "CI Diff: PASSED" in result.output


def test_compare_rationale_drift_strict_flag(
    runner: CliRunner, tmp_path: Path
) -> None:
    """Verify --fail-on-rationale triggers exit code 1 on rationale wording drift."""
    b1 = BaselineDoc(
        schema_version="1.0",
        framework="test",
        nodes=[NodeVisit(name="A"), NodeVisit(name="B")],
        edges=[EdgeTraversal(source="A", target="B", rationale="User requested immediate account termination")],
        tool_calls=[],
        created_at="2026-11-09T00:00:00Z",
    )
    b2 = BaselineDoc(
        schema_version="1.0",
        framework="test",
        nodes=[NodeVisit(name="A"), NodeVisit(name="B")],
        edges=[EdgeTraversal(source="A", target="B", rationale="User asked for account closure")],
        tool_calls=[],
        created_at="2026-11-09T00:00:00Z",
    )
    p1 = tmp_path / "b1.json"
    p2 = tmp_path / "b2.json"
    save_baseline(b1, p1)
    save_baseline(b2, p2)

    # Default policy: rationale drift is advisory warning -> exit 0
    default_res = runner.invoke(app, ["ci", "compare", str(p1), str(p2)])
    assert default_res.exit_code == 0
    assert "advisory" in default_res.output or "PASSED" in default_res.output

    # Strict policy: --fail-on-rationale -> exit 1
    strict_res = runner.invoke(app, ["ci", "compare", str(p1), str(p2), "--fail-on-rationale"])
    assert strict_res.exit_code == 1
    assert "FAILED" in strict_res.output


# ---------------------------------------------------------------------------
# 4. Error Handling (Exit Code 2)
# ---------------------------------------------------------------------------


def test_compare_missing_baseline_file_exits_2(runner: CliRunner, sample_db: Path) -> None:
    """Verify missing baseline file yields exit code 2 and clean error message."""
    result = runner.invoke(
        app,
        [
            "ci",
            "compare",
            "nonexistent_golden.baseline.json",
            "run_success",
            "--db-path",
            str(sample_db),
        ],
    )
    assert result.exit_code == 2
    assert "Error:" in result.output
    assert "not found" in result.output
    assert "Traceback" not in result.output


def test_compare_missing_candidate_run_exits_2(
    runner: CliRunner, golden_baseline_path: Path, sample_db: Path
) -> None:
    """Verify unknown candidate run yields exit code 2 and clean error message."""
    result = runner.invoke(
        app,
        [
            "ci",
            "compare",
            str(golden_baseline_path),
            "unknown_candidate_run_id",
            "--db-path",
            str(sample_db),
        ],
    )
    assert result.exit_code == 2
    assert "Error:" in result.output
    assert "not found" in result.output
    assert "Traceback" not in result.output


def test_compare_corrupt_json_file_exits_2(
    runner: CliRunner, tmp_path: Path, sample_db: Path
) -> None:
    """Verify corrupt JSON file yields exit code 2 and clean error message."""
    corrupt_file = tmp_path / "corrupt.baseline.json"
    corrupt_file.write_text("{not valid json", encoding="utf-8")

    result = runner.invoke(
        app,
        [
            "ci",
            "compare",
            str(corrupt_file),
            "run_success",
            "--db-path",
            str(sample_db),
        ],
    )
    assert result.exit_code == 2
    assert "Error:" in result.output
    assert "Traceback" not in result.output


def test_compare_unsupported_schema_version_exits_2(
    runner: CliRunner, tmp_path: Path, sample_db: Path
) -> None:
    """Verify unsupported schema version yields exit code 2 and clean error message."""
    bad_schema_file = tmp_path / "bad_schema.baseline.json"
    bad_schema_file.write_text(
        json.dumps({
            "schema_version": "99.0",
            "framework": "langgraph",
            "nodes": [],
            "edges": [],
            "tool_calls": [],
            "created_at": "2026-01-01T00:00:00Z",
        }),
        encoding="utf-8",
    )

    result = runner.invoke(
        app,
        [
            "ci",
            "compare",
            str(bad_schema_file),
            "run_success",
            "--db-path",
            str(sample_db),
        ],
    )
    assert result.exit_code == 2
    assert "Error:" in result.output
    assert "Unsupported baseline schema version" in result.output
    assert "Traceback" not in result.output


def test_compare_invalid_format_exits_2(
    runner: CliRunner, golden_baseline_path: Path, sample_db: Path
) -> None:
    """Verify invalid --format value yields exit code 2."""
    result = runner.invoke(
        app,
        [
            "ci",
            "compare",
            str(golden_baseline_path),
            "run_success",
            "--format",
            "yaml",
            "--db-path",
            str(sample_db),
        ],
    )
    assert result.exit_code == 2
    assert "Error: Invalid format" in result.output


# ---------------------------------------------------------------------------
# 5. Configuration File Support
# ---------------------------------------------------------------------------


def test_config_file_ci_toml_defaults(
    runner: CliRunner, golden_baseline_path: Path, sample_db: Path, tmp_path: Path
) -> None:
    """Verify reading defaults from .agentloupe/ci.toml or custom config file."""
    config_file = tmp_path / "custom_ci.toml"
    config_file.write_text(
        f"""
format = "json"
fail_on_rationale = true
db_path = "{sample_db.as_posix()}"
""",
        encoding="utf-8",
    )

    result = runner.invoke(
        app,
        [
            "ci",
            "compare",
            str(golden_baseline_path),
            "run_success",
            "--config",
            str(config_file),
        ],
    )
    assert result.exit_code == 0, f"Output: {result.output}"
    # Output should automatically be JSON format from config
    data = json.loads(result.stdout)
    assert data["passed"] is True


def test_config_cli_overrides_config_file(
    runner: CliRunner, golden_baseline_path: Path, sample_db: Path, tmp_path: Path
) -> None:
    """Verify explicit CLI flags override configuration file defaults."""
    config_file = tmp_path / "custom_ci.toml"
    config_file.write_text('format = "json"\n', encoding="utf-8")

    # Override format with --format text
    result = runner.invoke(
        app,
        [
            "ci",
            "compare",
            str(golden_baseline_path),
            "run_success",
            "--format",
            "text",
            "--config",
            str(config_file),
            "--db-path",
            str(sample_db),
        ],
    )
    assert result.exit_code == 0, f"Output: {result.output}"
    assert "CI Diff: PASSED" in result.output
    # Should be text, not json
    with pytest.raises(json.JSONDecodeError):
        json.loads(result.stdout)


# ---------------------------------------------------------------------------
# 6. 'agentloupe ci run' Pipeline Execution
# ---------------------------------------------------------------------------


def test_ci_run_callable_match_exit_0(
    runner: CliRunner, golden_baseline_path: Path, sample_db: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify 'agentloupe ci run' with a callable returning run_id matches baseline."""
    # Create a dummy module with a callable pipeline function
    py_module = tmp_path / "sample_pipeline.py"
    py_module.write_text(
        """
def run():
    return "run_success"
""",
        encoding="utf-8",
    )
    monkeypatch.syspath_prepend(str(tmp_path))

    result = runner.invoke(
        app,
        [
            "ci",
            "run",
            "sample_pipeline:run",
            "--compare-to",
            str(golden_baseline_path),
            "--db-path",
            str(sample_db),
        ],
    )
    assert result.exit_code == 0, f"Output: {result.output}"
    assert "CI Diff: PASSED" in result.output


def test_ci_run_callable_regression_exit_1(
    runner: CliRunner, golden_baseline_path: Path, sample_db: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify 'agentloupe ci run' with a callable returning a diverging run exits with code 1."""
    py_module = tmp_path / "failing_pipeline.py"
    py_module.write_text(
        """
def run():
    return "run_diverged"
""",
        encoding="utf-8",
    )
    monkeypatch.syspath_prepend(str(tmp_path))

    result = runner.invoke(
        app,
        [
            "ci",
            "run",
            "failing_pipeline:run",
            "--compare-to",
            str(golden_baseline_path),
            "--db-path",
            str(sample_db),
        ],
    )
    assert result.exit_code == 1
    assert "CI Diff: FAILED" in result.output


def test_ci_run_script_path_execution(
    runner: CliRunner, golden_baseline_path: Path, sample_db: Path, tmp_path: Path
) -> None:
    """Verify 'agentloupe ci run' with a script file path (.py)."""
    script_file = tmp_path / "script_runner.py"
    script_file.write_text(
        """
run_id = "run_success"
""",
        encoding="utf-8",
    )

    result = runner.invoke(
        app,
        [
            "ci",
            "run",
            str(script_file),
            "--compare-to",
            str(golden_baseline_path),
            "--db-path",
            str(sample_db),
        ],
    )
    assert result.exit_code == 0, f"Output: {result.output}"
    assert "CI Diff: PASSED" in result.output


def test_ci_run_pipeline_exception_exits_2(
    runner: CliRunner, golden_baseline_path: Path, sample_db: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify pipeline exception during 'ci run' exits with code 2 without raw traceback."""
    py_module = tmp_path / "broken_pipeline.py"
    py_module.write_text(
        """
def run():
    raise RuntimeError("Intentional pipeline error")
""",
        encoding="utf-8",
    )
    monkeypatch.syspath_prepend(str(tmp_path))

    result = runner.invoke(
        app,
        [
            "ci",
            "run",
            "broken_pipeline:run",
            "--compare-to",
            str(golden_baseline_path),
            "--db-path",
            str(sample_db),
        ],
    )
    assert result.exit_code == 2
    assert "Error:" in result.output
    assert "Intentional pipeline error" in result.output
    assert "Traceback" not in result.output
