"""Pytest plugin for AgentLoupe CI regression testing (v0.7.4).

Provides:
- `agentloupe_baseline` fixture: compares pipeline runs against golden baselines
  and asserts behavioral fidelity, raising clear `AssertionError` with diff summaries.
- `@pytest.mark.agentloupe_baseline`: declarative marker to associate tests with
  golden baselines and customize failure thresholds.
- PEP 621 `[project.entry-points.pytest11]` registration for zero-config auto-discovery.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import pytest

from agentloupe.ci.baseline import (
    BaselineDoc,
    extract_baseline,
    get_default_baseline_path,
    load_baseline,
    save_baseline,
)
from agentloupe.ci.config import load_ci_config
from agentloupe.ci.diff_adapter import (
    CIDiffConfig,
    CIDiffResult,
    compare_runs,
)

logger = logging.getLogger(__name__)


def pytest_configure(config: pytest.Config) -> None:
    """Register the AgentLoupe baseline pytest marker."""
    config.addinivalue_line(
        "markers",
        "agentloupe_baseline(baseline_path=None, ...): Mark test to assert agent execution against an AgentLoupe golden baseline.",
    )


class AgentLoupeBaseline:
    """Helper object provided by the `agentloupe_baseline` fixture.

    Supports comparing candidate agent execution runs (or candidate BaselineDoc instances)
    against golden baselines directly in-process without shelling out to CLI subprocesses.
    """

    def __init__(
        self,
        request: pytest.FixtureRequest | None = None,
        default_config: dict[str, Any] | None = None,
    ) -> None:
        self.request = request
        self.default_config: dict[str, Any] = dict(default_config or {})
        self._marker: pytest.Mark | None = (
            request.node.get_closest_marker("agentloupe_baseline")
            if request is not None and hasattr(request, "node")
            else None
        )
        self._assert_called: bool = False
        self.last_result: CIDiffResult | None = None

    @property
    def marker(self) -> pytest.Mark | None:
        """Get the `@pytest.mark.agentloupe_baseline` marker if applied to the test."""
        if self._marker is not None:
            return self._marker
        if self.request is not None and hasattr(self.request, "node"):
            return self.request.node.get_closest_marker("agentloupe_baseline")
        return None

    def _locate_path(self, target: str | Path) -> Path:
        """Locate a baseline file path relative to cwd, pytest root, or test file."""
        p = Path(target)
        if p.is_absolute() and p.exists():
            return p
        if p.exists():
            return p.resolve()

        # Try relative to pytest rootdir
        root_dir = None
        if self.request is not None and hasattr(self.request, "config") and hasattr(self.request.config, "rootpath"):
            root_dir = Path(self.request.config.rootpath)
        else:
            root_dir = Path.cwd()

        candidate = (root_dir / p).resolve()
        if candidate.exists():
            return candidate

        # Try relative to test file's directory
        if self.request is not None:
            test_file = getattr(self.request, "path", None)
            if test_file is None and hasattr(self.request, "fspath"):
                test_file = Path(str(self.request.fspath))
            if test_file is not None:
                file_dir_candidate = (test_file.parent / p).resolve()
                if file_dir_candidate.exists():
                    return file_dir_candidate

        return candidate

    def resolve_baseline(
        self,
        baseline_path: str | Path | BaselineDoc | None = None,
    ) -> BaselineDoc | Path:
        """Resolve the baseline target into a BaselineDoc or validated file Path."""
        if isinstance(baseline_path, BaselineDoc):
            return baseline_path

        if baseline_path is not None:
            return self._locate_path(baseline_path)

        # 1. Check marker args / kwargs
        m = self.marker
        if m is not None:
            if m.args and m.args[0]:
                return self._locate_path(m.args[0])
            if "baseline_path" in m.kwargs and m.kwargs["baseline_path"]:
                return self._locate_path(m.kwargs["baseline_path"])

        # 2. Check loaded configuration defaults
        if self.default_config.get("baseline_path"):
            return self._locate_path(self.default_config["baseline_path"])

        # 3. Derive standard path from test function name
        if self.request is not None and hasattr(self.request, "node"):
            test_name = self.request.node.name
            clean_name = test_name.split("[")[0]
            root = getattr(self.request.config, "rootpath", Path.cwd()) if hasattr(self.request, "config") else Path.cwd()
            default_path = get_default_baseline_path(clean_name, root_dir=root)
            if default_path.exists():
                return default_path
            if clean_name != test_name:
                full_path = get_default_baseline_path(test_name, root_dir=root)
                if full_path.exists():
                    return full_path
            return default_path

        raise ValueError("No baseline path provided and unable to infer baseline from test context.")

    def build_diff_config(
        self,
        *,
        fail_on_structural_change: bool | None = None,
        fail_on_rationale_change: bool | None = None,
        fail_on_tool_change: bool | None = None,
        rationale_similarity_threshold: float | None = None,
        comparator: Any = None,
        **extra: Any,
    ) -> CIDiffConfig:
        """Construct CIDiffConfig merging config file defaults, marker kwargs, and call kwargs."""
        merged: dict[str, Any] = dict(self.default_config)

        # Layer marker kwargs
        m = self.marker
        if m is not None and m.kwargs:
            for k, v in m.kwargs.items():
                if k != "baseline_path" and v is not None:
                    merged[k] = v

        # Layer explicit call arguments
        if fail_on_structural_change is not None:
            merged["fail_on_structural_change"] = fail_on_structural_change
        if fail_on_rationale_change is not None:
            merged["fail_on_rationale_change"] = fail_on_rationale_change
        if fail_on_tool_change is not None:
            merged["fail_on_tool_change"] = fail_on_tool_change
        if rationale_similarity_threshold is not None:
            merged["rationale_similarity_threshold"] = float(rationale_similarity_threshold)
        if comparator is not None:
            merged["comparator"] = comparator

        for k, v in extra.items():
            if v is not None:
                merged[k] = v

        return CIDiffConfig(**merged)

    def compare(
        self,
        candidate: str | Path | BaselineDoc,
        baseline_path: str | Path | BaselineDoc | None = None,
        *,
        fail_on_structural_change: bool | None = None,
        fail_on_rationale_change: bool | None = None,
        fail_on_tool_change: bool | None = None,
        rationale_similarity_threshold: float | None = None,
        comparator: Any = None,
        db_path: str | Path | None = None,
        **extra: Any,
    ) -> CIDiffResult:
        """Compare candidate run or baseline against the golden baseline.

        Args:
            candidate: Completed run ID, file path to candidate .baseline.json, or BaselineDoc.
            baseline_path: Golden baseline file path or BaselineDoc. Defaults to marker or test name.
            fail_on_structural_change: Toggle failure on graph structural mutations.
            fail_on_rationale_change: Toggle strict failure on rationale text drift below threshold.
            fail_on_tool_change: Toggle failure on tool mismatch or argument hash mismatch.
            rationale_similarity_threshold: Float threshold for rationale similarity (default 0.8).
            comparator: Custom RationaleComparator protocol instance.
            db_path: Optional SQLite database path when run IDs need extraction.

        Returns:
            CIDiffResult containing passed verdict and detailed changes.

        Raises:
            FileNotFoundError: If the resolved baseline file does not exist.
        """
        resolved_baseline = self.resolve_baseline(baseline_path)
        if isinstance(resolved_baseline, Path) and not resolved_baseline.exists():
            raise FileNotFoundError(
                f"Baseline file '{resolved_baseline}' not found. "
                f"Save a baseline first using 'agentloupe ci baseline save <run_id> {resolved_baseline}'."
            )

        # Resolve db_path
        actual_db_path = db_path
        if actual_db_path is None and self.marker and "db_path" in self.marker.kwargs:
            actual_db_path = self.marker.kwargs["db_path"]
        if actual_db_path is None and "db_path" in self.default_config:
            actual_db_path = self.default_config["db_path"]

        diff_cfg = self.build_diff_config(
            fail_on_structural_change=fail_on_structural_change,
            fail_on_rationale_change=fail_on_rationale_change,
            fail_on_tool_change=fail_on_tool_change,
            rationale_similarity_threshold=rationale_similarity_threshold,
            comparator=comparator,
            **extra,
        )

        result = compare_runs(
            baseline=resolved_baseline,
            candidate=candidate,
            config=diff_cfg,
            db_path=actual_db_path,
        )
        self.last_result = result
        return result

    def assert_matches(
        self,
        candidate: str | Path | BaselineDoc,
        baseline_path: str | Path | BaselineDoc | None = None,
        *,
        fail_on_structural_change: bool | None = None,
        fail_on_rationale_change: bool | None = None,
        fail_on_tool_change: bool | None = None,
        rationale_similarity_threshold: float | None = None,
        comparator: Any = None,
        db_path: str | Path | None = None,
        **extra: Any,
    ) -> CIDiffResult:
        """Compare candidate against golden baseline and assert no behavioral regression occurred.

        Raises:
            AssertionError: When comparison fails (not result.passed), with result.summary_text.
            FileNotFoundError: If the baseline file does not exist.
        """
        self._assert_called = True
        result = self.compare(
            candidate=candidate,
            baseline_path=baseline_path,
            fail_on_structural_change=fail_on_structural_change,
            fail_on_rationale_change=fail_on_rationale_change,
            fail_on_tool_change=fail_on_tool_change,
            rationale_similarity_threshold=rationale_similarity_threshold,
            comparator=comparator,
            db_path=db_path,
            **extra,
        )

        if not result.passed:
            raise AssertionError(result.summary_text)

        return result

    def save(
        self,
        run_id: str,
        path: str | Path | None = None,
        *,
        include_tool_args: bool = False,
        include_rationale: bool = True,
        db_path: str | Path | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> Path:
        """Convenience method to save an execution run as a golden baseline."""
        target_path: Path | None = None
        if path is not None:
            target_path = Path(path)
        elif self.request is not None and hasattr(self.request, "node"):
            root = getattr(self.request.config, "rootpath", Path.cwd()) if hasattr(self.request, "config") else Path.cwd()
            target_path = get_default_baseline_path(self.request.node.name.split("[")[0], root_dir=root)
        else:
            target_path = get_default_baseline_path(run_id)

        doc = extract_baseline(
            run_id,
            db_path=db_path or self.default_config.get("db_path"),
            include_rationale=include_rationale,
            include_tool_args=include_tool_args,
            metadata=metadata,
        )
        return save_baseline(doc, target_path)


@pytest.fixture
def agentloupe_baseline(request: pytest.FixtureRequest) -> AgentLoupeBaseline:
    """Fixture providing AgentLoupe baseline comparison and regression assertions."""
    root_dir = getattr(request.config, "rootpath", None)
    ci_cfg = load_ci_config(root_dir=root_dir)
    return AgentLoupeBaseline(request=request, default_config=ci_cfg)


@pytest.hookimpl(tryfirst=True)
def pytest_pyfunc_call(pyfuncitem: pytest.Function) -> bool | None:
    """Hook to execute tests marked with @pytest.mark.agentloupe_baseline."""
    marker = pyfuncitem.get_closest_marker("agentloupe_baseline")
    if marker is None:
        return None

    testfunction = pyfuncitem.obj
    funcargs = pyfuncitem.funcargs
    testargs = {arg: funcargs[arg] for arg in pyfuncitem._fixtureinfo.argnames}
    result = testfunction(**testargs)

    fixture_inst: AgentLoupeBaseline | None = funcargs.get("agentloupe_baseline")
    if fixture_inst is not None and fixture_inst._assert_called:
        return True

    # If the test function returned a candidate (run_id, BaselineDoc, or path):
    if result is not None:
        baseline_path = None
        if marker.args:
            baseline_path = marker.args[0]
        elif "baseline_path" in marker.kwargs:
            baseline_path = marker.kwargs["baseline_path"]

        marker_kwargs = {k: v for k, v in marker.kwargs.items() if k != "baseline_path"}

        if fixture_inst is not None:
            fixture_inst.assert_matches(result, baseline_path=baseline_path, **marker_kwargs)
        else:
            root_dir = getattr(pyfuncitem.config, "rootpath", None)
            ci_cfg = load_ci_config(root_dir=root_dir)
            helper = AgentLoupeBaseline(
                request=getattr(pyfuncitem, "_request", None),
                default_config=ci_cfg,
            )
            helper._marker = marker
            helper.assert_matches(result, baseline_path=baseline_path, **marker_kwargs)
        return True

    # If result was None and fixture wasn't used to call assert_matches:
    if fixture_inst is None:
        raise ValueError(
            f"Test '{pyfuncitem.name}' is marked with @pytest.mark.agentloupe_baseline "
            f"but did not return a candidate (run_id, BaselineDoc, or path) and did not use "
            f"the 'agentloupe_baseline' fixture to call assert_matches()."
        )

    return True
