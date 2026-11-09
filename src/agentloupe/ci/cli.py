"""CLI subcommands for AgentLoupe CI regression testing and baseline management (v0.7.3)."""

from __future__ import annotations

import asyncio
import importlib
import inspect
import json
import logging
import os
from pathlib import Path
import runpy
import sys
import time
from typing import Any, Optional

import typer

from agentloupe.ci.baseline import (
    BaselineDoc,
    UnsupportedSchemaVersionError,
    extract_baseline,
    get_default_baseline_path,
    save_baseline,
)
from agentloupe.ci.config import load_ci_config
from agentloupe.ci.diff_adapter import (
    CIDiffConfig,
    compare_runs,
)
from agentloupe.storage.db import get_connection, get_db_path, init_db

logger = logging.getLogger(__name__)

ci_app = typer.Typer(
    name="ci",
    help="CI regression testing and baseline management.",
    no_args_is_help=True,
)

baseline_app = typer.Typer(
    name="baseline",
    help="Manage golden execution baselines.",
    no_args_is_help=True,
)
ci_app.add_typer(baseline_app, name="baseline")


@baseline_app.command("save", help="Capture and save a golden baseline for an execution run.")
def baseline_save(
    run_id: str = typer.Argument(..., help="Run ID of the execution to extract as baseline."),
    path: Optional[Path] = typer.Argument(
        None,
        help="Output path for the baseline file (defaults to tests/baselines/agentloupe/<run_id>.baseline.json).",
    ),
    include_tool_args: Optional[bool] = typer.Option(
        None,
        "--include-tool-args/--no-include-tool-args",
        help="Retain unhashed tool arguments in baseline (default: False).",
    ),
    include_rationale: Optional[bool] = typer.Option(
        None,
        "--include-rationale/--no-rationale",
        "--rationale/--no-rationale",
        help="Include decision rationales in baseline (default: True).",
    ),
    db_path: Optional[Path] = typer.Option(
        None,
        "--db-path",
        help="Path to SQLite trace database.",
    ),
    config_file: Optional[Path] = typer.Option(
        None,
        "--config",
        "-c",
        help="Path to config file.",
    ),
) -> None:
    """Extract an execution run from SQLite and save it as a golden baseline file."""
    config = load_ci_config(config_path=config_file)

    # Resolve options with config fallbacks
    if include_tool_args is None:
        include_tool_args = config.get("include_tool_args", False)
    if include_rationale is None:
        include_rationale = config.get("include_rationale", True)
    if db_path is None and "db_path" in config:
        db_path = Path(config["db_path"])

    baseline_dir = config.get("baseline_dir")
    target_path = path or get_default_baseline_path(run_id, root_dir=baseline_dir)

    try:
        doc = extract_baseline(
            run_id=run_id,
            db_path=db_path,
            include_rationale=include_rationale,
            include_tool_args=include_tool_args,
        )
        saved = save_baseline(doc, target_path)
        typer.echo(f"Baseline saved successfully: {saved}")
        raise typer.Exit(code=0)
    except typer.Exit:
        raise
    except (FileNotFoundError, ValueError, UnsupportedSchemaVersionError, json.JSONDecodeError) as e:
        typer.echo(f"Error: {e}", err=True)
        raise typer.Exit(code=2)
    except Exception as e:
        typer.echo(f"Error: {e}", err=True)
        raise typer.Exit(code=2)


@ci_app.command("compare", help="Compare an execution run or candidate baseline against a golden baseline.")
def compare(
    baseline_path: str = typer.Argument(..., help="Path to golden .baseline.json file or run ID."),
    run_id_or_candidate_path: str = typer.Argument(
        ..., help="Path to candidate .baseline.json file or candidate run ID."
    ),
    format: Optional[str] = typer.Option(
        None,
        "--format",
        "-f",
        help="Output format: text or json (default: text).",
    ),
    rationale_threshold: Optional[float] = typer.Option(
        None,
        "--rationale-threshold",
        help="Similarity threshold for rationale text drift (0.0 to 1.0, default: 0.8).",
    ),
    fail_on_rationale: Optional[bool] = typer.Option(
        None,
        "--fail-on-rationale/--no-fail-on-rationale",
        help="Fail CI on rationale drift below threshold (default: False).",
    ),
    fail_on_structural: Optional[bool] = typer.Option(
        None,
        "--fail-on-structural/--no-fail-on-structural",
        help="Fail CI on structural graph changes (default: True).",
    ),
    fail_on_tool: Optional[bool] = typer.Option(
        None,
        "--fail-on-tool/--no-fail-on-tool",
        help="Fail CI on tool call changes (default: True).",
    ),
    db_path: Optional[Path] = typer.Option(
        None,
        "--db-path",
        help="Path to SQLite trace database.",
    ),
    config_file: Optional[Path] = typer.Option(
        None,
        "--config",
        "-c",
        help="Path to config file.",
    ),
) -> None:
    """Compare an execution run or candidate baseline against a golden baseline."""
    config = load_ci_config(config_path=config_file)

    fmt = (format or config.get("format", "text")).strip().lower()
    if fmt not in ("text", "json"):
        typer.echo(f"Error: Invalid format '{fmt}'. Must be 'text' or 'json'.", err=True)
        raise typer.Exit(code=2)

    threshold = (
        rationale_threshold
        if rationale_threshold is not None
        else config.get("rationale_threshold", 0.8)
    )
    if fail_on_rationale is None:
        fail_on_rationale = config.get("fail_on_rationale", False)
    if fail_on_structural is None:
        fail_on_structural = config.get("fail_on_structural", True)
    if fail_on_tool is None:
        fail_on_tool = config.get("fail_on_tool", True)
    if db_path is None and "db_path" in config:
        db_path = Path(config["db_path"])

    diff_config = CIDiffConfig(
        rationale_similarity_threshold=threshold,
        fail_on_structural_change=fail_on_structural,
        fail_on_rationale_change=fail_on_rationale,
        fail_on_tool_change=fail_on_tool,
    )

    try:
        result = compare_runs(
            baseline=baseline_path,
            candidate=run_id_or_candidate_path,
            config=diff_config,
            db_path=db_path,
        )
    except typer.Exit:
        raise
    except (FileNotFoundError, ValueError, UnsupportedSchemaVersionError, json.JSONDecodeError) as e:
        typer.echo(f"Error: {e}", err=True)
        raise typer.Exit(code=2)
    except Exception as e:
        typer.echo(f"Error: {e}", err=True)
        raise typer.Exit(code=2)

    if fmt == "json":
        typer.echo(result.to_json_str().strip())
    else:
        typer.echo(result.summary_text)

    if result.passed:
        raise typer.Exit(code=0)
    else:
        raise typer.Exit(code=1)


def _get_existing_run_ids(active_db: Path) -> set[str]:
    """Return all run IDs present in spans table."""
    if not active_db.exists():
        return set()
    conn = get_connection(active_db)
    try:
        rows = conn.execute("SELECT DISTINCT run_id FROM spans").fetchall()
        return {r[0] for r in rows if r[0]}
    except Exception:
        return set()
    finally:
        conn.close()


@ci_app.command("run", help="Run a pipeline, capture execution trace, and compare against a baseline.")
def run_pipeline(
    pipeline_entrypoint: str = typer.Argument(
        ..., help="Pipeline entrypoint: 'module:callable' or path to python script."
    ),
    compare_to: Path = typer.Option(
        ...,
        "--compare-to",
        help="Path to golden .baseline.json file to compare against.",
    ),
    format: Optional[str] = typer.Option(
        None,
        "--format",
        "-f",
        help="Output format: text or json (default: text).",
    ),
    rationale_threshold: Optional[float] = typer.Option(
        None,
        "--rationale-threshold",
        help="Similarity threshold for rationale text drift (default: 0.8).",
    ),
    fail_on_rationale: Optional[bool] = typer.Option(
        None,
        "--fail-on-rationale/--no-fail-on-rationale",
        help="Fail CI on rationale drift below threshold (default: False).",
    ),
    fail_on_structural: Optional[bool] = typer.Option(
        None,
        "--fail-on-structural/--no-fail-on-structural",
        help="Fail CI on structural graph changes (default: True).",
    ),
    fail_on_tool: Optional[bool] = typer.Option(
        None,
        "--fail-on-tool/--no-fail-on-tool",
        help="Fail CI on tool call changes (default: True).",
    ),
    db_path: Optional[Path] = typer.Option(
        None,
        "--db-path",
        help="Path to SQLite trace database.",
    ),
    run_id: Optional[str] = typer.Option(
        None,
        "--run-id",
        help="Explicit run ID if not auto-detected from execution.",
    ),
    config_file: Optional[Path] = typer.Option(
        None,
        "--config",
        "-c",
        help="Path to config file.",
    ),
) -> None:
    """Run an agent pipeline entrypoint, capture execution telemetry, and compare against a baseline."""
    config = load_ci_config(config_path=config_file)

    fmt = (format or config.get("format", "text")).strip().lower()
    if fmt not in ("text", "json"):
        typer.echo(f"Error: Invalid format '{fmt}'. Must be 'text' or 'json'.", err=True)
        raise typer.Exit(code=2)

    threshold = (
        rationale_threshold
        if rationale_threshold is not None
        else config.get("rationale_threshold", 0.8)
    )
    if fail_on_rationale is None:
        fail_on_rationale = config.get("fail_on_rationale", False)
    if fail_on_structural is None:
        fail_on_structural = config.get("fail_on_structural", True)
    if fail_on_tool is None:
        fail_on_tool = config.get("fail_on_tool", True)
    if db_path is None and "db_path" in config:
        db_path = Path(config["db_path"])

    active_db = Path(db_path) if db_path else get_db_path()
    init_db(active_db)

    # Check baseline file existence early
    baseline_path_obj = Path(compare_to)
    if not baseline_path_obj.exists():
        typer.echo(f"Error: Baseline file not found at '{baseline_path_obj}'", err=True)
        raise typer.Exit(code=2)

    diff_config = CIDiffConfig(
        rationale_similarity_threshold=threshold,
        fail_on_structural_change=fail_on_structural,
        fail_on_rationale_change=fail_on_rationale,
        fail_on_tool_change=fail_on_tool,
    )

    # Snapshot existing runs and timestamp
    existing_runs = _get_existing_run_ids(active_db)
    before_ts_ns = int(time.time() * 1_000_000_000)

    # Ensure cwd is on sys.path
    cwd = os.getcwd()
    if cwd not in sys.path:
        sys.path.insert(0, cwd)

    exec_result: Any = None
    candidate_doc: Optional[BaselineDoc] = None

    # Execute pipeline
    target_path = Path(pipeline_entrypoint)
    if target_path.is_file() or pipeline_entrypoint.endswith(".py"):
        try:
            run_globals = runpy.run_path(str(target_path), run_name="__main__")
            exec_result = run_globals.get("run_id") or run_globals.get("result")
        except typer.Exit:
            raise
        except Exception as e:
            typer.echo(f"Error: Script execution failed: {e}", err=True)
            raise typer.Exit(code=2)
    elif ":" in pipeline_entrypoint:
        mod_or_file, func_name = pipeline_entrypoint.rsplit(":", 1)
        mod_path = Path(mod_or_file)
        callable_obj: Any = None
        if mod_path.is_file():
            try:
                run_globals = runpy.run_path(str(mod_path), run_name="__main__")
                callable_obj = run_globals.get(func_name)
            except Exception as e:
                typer.echo(f"Error: Failed to load script '{mod_path}': {e}", err=True)
                raise typer.Exit(code=2)
        else:
            try:
                mod = importlib.import_module(mod_or_file)
                callable_obj = getattr(mod, func_name, None)
            except Exception as e:
                typer.echo(f"Error: Failed to import module '{mod_or_file}': {e}", err=True)
                raise typer.Exit(code=2)

        if callable_obj is None:
            typer.echo(f"Error: '{pipeline_entrypoint}' has no attribute '{func_name}'", err=True)
            raise typer.Exit(code=2)
        if not callable(callable_obj):
            typer.echo(f"Error: '{pipeline_entrypoint}' is not callable", err=True)
            raise typer.Exit(code=2)

        try:
            if inspect.iscoroutinefunction(callable_obj):
                exec_result = asyncio.run(callable_obj())
            else:
                exec_result = callable_obj()
        except typer.Exit:
            raise
        except Exception as e:
            typer.echo(f"Error: Pipeline execution failed: {e}", err=True)
            raise typer.Exit(code=2)
    else:
        try:
            mod = importlib.import_module(pipeline_entrypoint)
            target_fn = getattr(mod, "main", None) or getattr(mod, "run", None)
            if target_fn and callable(target_fn):
                if inspect.iscoroutinefunction(target_fn):
                    exec_result = asyncio.run(target_fn())
                else:
                    exec_result = target_fn()
            else:
                typer.echo(
                    f"Error: Cannot find runnable entrypoint in module '{pipeline_entrypoint}'",
                    err=True,
                )
                raise typer.Exit(code=2)
        except typer.Exit:
            raise
        except Exception as e:
            typer.echo(f"Error: Failed to execute entrypoint '{pipeline_entrypoint}': {e}", err=True)
            raise typer.Exit(code=2)

    # Determine candidate
    candidate_target: Any = None
    if run_id:
        candidate_target = run_id
    elif isinstance(exec_result, BaselineDoc):
        candidate_target = exec_result
    elif isinstance(exec_result, str) and exec_result.strip():
        candidate_target = exec_result.strip()
    elif isinstance(exec_result, dict) and "run_id" in exec_result:
        candidate_target = str(exec_result["run_id"])
    elif hasattr(exec_result, "run_id") and getattr(exec_result, "run_id"):
        candidate_target = str(getattr(exec_result, "run_id"))
    else:
        # Search SQLite for new run
        conn = get_connection(active_db)
        try:
            rows = conn.execute(
                "SELECT DISTINCT run_id FROM spans WHERE start_time >= ? ORDER BY start_time DESC",
                (before_ts_ns - 2_000_000_000,),
            ).fetchall()
            new_runs = [r[0] for r in rows if r[0] and r[0] not in existing_runs]
            if not new_runs and rows:
                new_runs = [rows[0][0]]
            if not new_runs:
                last_row = conn.execute(
                    "SELECT run_id FROM spans ORDER BY start_time DESC LIMIT 1"
                ).fetchone()
                if last_row:
                    new_runs = [last_row[0]]
        finally:
            conn.close()

        if new_runs:
            candidate_target = new_runs[0]
        else:
            typer.echo("Error: Pipeline executed but no spans or run ID were recorded.", err=True)
            raise typer.Exit(code=2)

    # Perform comparison
    try:
        result = compare_runs(
            baseline=compare_to,
            candidate=candidate_target,
            config=diff_config,
            db_path=active_db,
        )
    except typer.Exit:
        raise
    except (FileNotFoundError, ValueError, UnsupportedSchemaVersionError, json.JSONDecodeError) as e:
        typer.echo(f"Error: {e}", err=True)
        raise typer.Exit(code=2)
    except Exception as e:
        typer.echo(f"Error: {e}", err=True)
        raise typer.Exit(code=2)

    if fmt == "json":
        typer.echo(result.to_json_str().strip())
    else:
        typer.echo(result.summary_text)

    if result.passed:
        raise typer.Exit(code=0)
    else:
        raise typer.Exit(code=1)
