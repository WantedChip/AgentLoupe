"""Unit and integration tests for GitHub Action PR comment generation and posting (v0.7.5)."""

from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any
from unittest.mock import MagicMock, call, patch
import urllib.error

import pytest

# Ensure .github/actions/agentloupe-ci is in sys.path
_ACTION_DIR = Path(__file__).resolve().parents[2] / ".github" / "actions" / "agentloupe-ci"
if str(_ACTION_DIR) not in sys.path:
    sys.path.insert(0, str(_ACTION_DIR))

from comment import (
    BASELINE_MARKER_PREFIX,
    STICKY_SIGNATURE,
    _github_request,
    format_pr_comment,
    main,
    post_or_update_comment,
)


# ---------------------------------------------------------------------------
# Fixtures & Sample Diff Payloads
# ---------------------------------------------------------------------------

@pytest.fixture
def identical_diff() -> dict[str, Any]:
    """Sample CIDiffResult dictionary representing an identical run with 0 regressions."""
    return {
        "passed": True,
        "summary_text": "Comparison passed: zero behavioral or rationale differences detected.",
        "structural_changes": [],
        "rationale_changes": [],
        "tool_changes": [],
        "counts": {
            "structural": 0,
            "rationale": 0,
            "tool": 0,
            "nodes": 4,
        },
    }


@pytest.fixture
def structural_fail_diff() -> dict[str, Any]:
    """Sample CIDiffResult dictionary with structural node additions and diverging edge."""
    return {
        "passed": False,
        "summary_text": "Comparison failed: 2 structural differences detected.",
        "structural_changes": [
            {
                "change_type": "node_added",
                "description": "Candidate executed extra node 'human_escalation' at step 3",
                "node_name": "human_escalation",
                "step_index": 3,
            },
            {
                "change_type": "diverging_edge",
                "description": "Branch divergence at 'classifier': routed to 'refund_node' instead of 'faq_node'",
                "source_node": "classifier",
                "target_node_baseline": "faq_node",
                "target_node_candidate": "refund_node",
            },
        ],
        "rationale_changes": [],
        "tool_changes": [],
        "counts": {
            "structural": 2,
            "rationale": 0,
            "tool": 0,
        },
    }


@pytest.fixture
def rationale_warning_diff() -> dict[str, Any]:
    """Sample CIDiffResult dictionary with non-blocking decision rationale drift."""
    return {
        "passed": True,
        "summary_text": "Comparison passed with advisory warnings: 1 rationale change detected.",
        "structural_changes": [],
        "rationale_changes": [
            {
                "source_node": "router",
                "target_node": "support_agent",
                "baseline_rationale": "Customer requested account balance statement for November",
                "candidate_rationale": "User inquired about statement history and balance summary",
                "similarity": 0.62,
                "threshold": 0.80,
                "meets_threshold": False,
                "is_warning": True,
                "is_failure": False,
                "description": "Rationale similarity 62.0% below threshold 80.0%",
            }
        ],
        "tool_changes": [],
        "counts": {
            "structural": 0,
            "rationale": 1,
            "tool": 0,
        },
    }


@pytest.fixture
def tool_delta_diff() -> dict[str, Any]:
    """Sample CIDiffResult dictionary with missing tool and argument hash mismatch."""
    return {
        "passed": False,
        "summary_text": "Comparison failed: 2 tool differences detected.",
        "structural_changes": [],
        "rationale_changes": [],
        "tool_changes": [
            {
                "change_type": "tool_missing",
                "tool_name": "verify_identity",
                "call_index": 0,
                "baseline_args_hash": "a1b2c3d4e5f67890",
                "candidate_args_hash": None,
                "description": "Golden baseline invoked tool 'verify_identity' but candidate did not",
            },
            {
                "change_type": "args_hash_mismatch",
                "tool_name": "lookup_account",
                "call_index": 1,
                "baseline_args_hash": "1111222233334444",
                "candidate_args_hash": "5555666677778888",
                "description": "Tool 'lookup_account' argument hash mismatch",
            },
        ],
        "counts": {
            "structural": 0,
            "rationale": 0,
            "tool": 2,
        },
    }


# ---------------------------------------------------------------------------
# Tests: format_pr_comment
# ---------------------------------------------------------------------------

class TestFormatPrComment:
    """Test suite for pure format_pr_comment function."""

    def test_identical_run_pass(self, identical_diff: dict[str, Any]):
        """Identical run should output ✅ Passed, sticky markers, metrics table, and clean message."""
        md = format_pr_comment(
            identical_diff,
            baseline_path="tests/baselines/agentloupe/test.baseline.json",
            run_id="run_123456",
        )

        # Check sticky signatures
        assert STICKY_SIGNATURE in md
        assert "<!-- agentloupe-ci baseline: tests/baselines/agentloupe/test.baseline.json -->" in md

        # Check status heading & badge
        assert "### ✅ AgentLoupe CI — Passed" in md
        assert "Verdict: ✅ Passed" in md

        # Check metrics table
        assert "| **Golden Baseline** | `tests/baselines/agentloupe/test.baseline.json` |" in md
        assert "| **Candidate Target** | `run_123456` |" in md
        assert "| **Structural Flow** | 0 changes | ✅ 0 changes |" in md
        assert "| **Decision Rationales** | 0 evaluated | ✅ 0 drift |" in md
        assert "| **Tool Invocations** | 0 changes | ✅ 0 changes |" in md

        # Check collapsible details
        assert "<details>" in md
        assert "<summary><b>View Change Details</b></summary>" in md
        assert "All execution steps, decision rationales, and tool invocations match the golden baseline perfectly." in md

    def test_structural_change_fail(self, structural_fail_diff: dict[str, Any]):
        """Structural change should output ❌ Failed, detailed change breakdown with nodes and edges."""
        md = format_pr_comment(
            structural_fail_diff,
            baseline_path="tests/baselines/agentloupe/sample.baseline.json",
            run_id="run_diverged_999",
        )

        assert "### ❌ AgentLoupe CI — Failed (Regression Detected)" in md
        assert "Verdict: ❌ Behavioral Regression Detected" in md
        assert "| **Structural Flow** | 2 changes | ❌ 2 changes |" in md

        # Check structural breakdown
        assert "#### 🔀 Structural Changes (2)" in md
        assert "`node_added`" in md
        assert "`human_escalation`" in md
        assert "`diverging_edge`" in md
        assert "`classifier` ➔ `refund_node`" in md

    def test_rationale_warning(self, rationale_warning_diff: dict[str, Any]):
        """Advisory rationale drift should output ⚠️ Passed with Warnings and drift breakdown."""
        md = format_pr_comment(
            rationale_warning_diff,
            baseline_path="tests/baselines/agentloupe/nlp.baseline.json",
            run_id="run_nlp_candidate",
        )

        assert "### ⚠️ AgentLoupe CI — Passed with Warnings" in md
        assert "Verdict: ⚠️ Passed with Warnings" in md
        assert "| **Decision Rationales** | 1 evaluated | ⚠️ 1 warnings |" in md

        # Check rationale breakdown
        assert "#### 🧠 Decision Rationale Drift (1)" in md
        assert "`router` ➔ `support_agent`" in md
        assert "Similarity: `62.0%` vs threshold `80.0%`" in md
        assert "Customer requested account balance statement" in md
        assert "User inquired about statement history" in md

    def test_tool_call_delta(self, tool_delta_diff: dict[str, Any]):
        """Tool call deltas should output ❌ Failed with tool names, call indices, and argument hashes."""
        md = format_pr_comment(
            tool_delta_diff,
            baseline_path="tests/baselines/agentloupe/tools.baseline.json",
            run_id="run_tool_cand",
        )

        assert "### ❌ AgentLoupe CI — Failed (Regression Detected)" in md
        assert "| **Tool Invocations** | 2 changes | ❌ 2 changes |" in md

        # Check tool breakdown
        assert "#### 🛠️ Tool Invocations (2)" in md
        assert "`verify_identity`" in md
        assert "`tool_missing`" in md
        assert "`lookup_account`" in md
        assert "`args_hash_mismatch`" in md
        assert "`11112222` vs `55556666`" in md

    def test_artifact_link_inclusion(self, identical_diff: dict[str, Any]):
        """When artifact_name, run_url, and run_id are supplied, trace inspection links should be rendered."""
        md = format_pr_comment(
            identical_diff,
            baseline_path="tests/baselines/agentloupe/test.baseline.json",
            run_id="run_exp_42",
            artifact_name="agentloupe-trace-run_exp_42",
            run_url="https://github.com/org/repo/actions/runs/987654321",
        )

        assert "### 🔍 Inspect Trace" in md
        assert "- **Uploaded Artifact:** `agentloupe-trace-run_exp_42`" in md
        assert "[View Run & Artifacts](https://github.com/org/repo/actions/runs/987654321)" in md
        assert "- **Candidate Run ID:** `run_exp_42`" in md
        assert "Open `agentloupe-trace-run_exp_42.html` in any modern web browser (`file://`)." in md

    def test_artifact_omitted_when_none(self, identical_diff: dict[str, Any]):
        """When no artifact is provided, helpful message explaining why should be rendered."""
        md = format_pr_comment(
            identical_diff,
            baseline_path="tests/baselines/agentloupe/test.baseline.json",
            artifact_name=None,
        )

        assert "### 🔍 Inspect Trace" in md
        assert "No trace HTML export artifact was uploaded for this comparison" in md
        assert "*(Candidate baseline)*" in md

    def test_windows_baseline_path_normalized(self, identical_diff: dict[str, Any]):
        """Windows backslashes in baseline paths should be normalized to forward slashes in sticky markers."""
        md = format_pr_comment(
            identical_diff,
            baseline_path=r"tests\baselines\agentloupe\win.baseline.json",
        )
        assert "<!-- agentloupe-ci baseline: tests/baselines/agentloupe/win.baseline.json -->" in md


# ---------------------------------------------------------------------------
# Tests: post_or_update_comment (Sticky PR comment HTTP API logic)
# ---------------------------------------------------------------------------

class TestPostOrUpdateComment:
    """Test suite for post_or_update_comment with mocked GitHub REST API calls."""

    @patch("comment._github_request")
    def test_creates_new_comment_when_none_exists(self, mock_req: MagicMock):
        """When no existing comment has the sticky marker, should POST a new comment."""
        # GET returns other comments without our marker
        mock_req.side_effect = [
            [
                {"id": 101, "body": "LGTM! Looks good."},
                {"id": 102, "body": "Please add docstrings."},
            ],
            {"id": 201, "body": "comment_content"},  # POST response
        ]

        comment_body = "<!-- agentloupe-ci -->\n### Test"
        result = post_or_update_comment(
            comment_body,
            repo="agentloupe/agentloupe",
            pr_number=42,
            token="ghp_testtoken",
            baseline_path="tests/baselines/agentloupe/demo.baseline.json",
        )

        assert mock_req.call_count == 2
        # Call 1: GET
        get_call = mock_req.call_args_list[0]
        assert get_call[0][0] == "GET"
        assert "repos/agentloupe/agentloupe/issues/42/comments" in get_call[0][1]

        # Call 2: POST
        post_call = mock_req.call_args_list[1]
        assert post_call[0][0] == "POST"
        assert "repos/agentloupe/agentloupe/issues/42/comments" in post_call[0][1]
        assert post_call[1]["payload"] == {"body": comment_body}

        # Response indicates newly created
        assert result["id"] == 201
        assert result["updated"] is False

    @patch("comment._github_request")
    def test_updates_existing_comment_in_place(self, mock_req: MagicMock):
        """When an existing comment contains the matching marker, should PATCH it in place."""
        existing_marker = "<!-- agentloupe-ci baseline: tests/baselines/agentloupe/demo.baseline.json -->"
        mock_req.side_effect = [
            [
                {"id": 101, "body": "Some regular PR comment"},
                {"id": 555, "body": f"<!-- agentloupe-ci -->\n{existing_marker}\nOld report"},
            ],
            {"id": 555, "body": "Updated report"},  # PATCH response
        ]

        new_body = f"<!-- agentloupe-ci -->\n{existing_marker}\nNew report"
        result = post_or_update_comment(
            new_body,
            repo="agentloupe/agentloupe",
            pr_number=42,
            token="ghp_testtoken",
            baseline_path="tests/baselines/agentloupe/demo.baseline.json",
        )

        assert mock_req.call_count == 2
        # Call 2 should be PATCH to comments/555
        patch_call = mock_req.call_args_list[1]
        assert patch_call[0][0] == "PATCH"
        assert "repos/agentloupe/agentloupe/issues/comments/555" in patch_call[0][1]
        assert patch_call[1]["payload"] == {"body": new_body}

        # Response indicates update in place
        assert result["id"] == 555
        assert result["updated"] is True

    @patch("comment._github_request")
    def test_multi_baseline_isolation(self, mock_req: MagicMock):
        """Comments for baseline A and baseline B should target their respective comments without collision."""
        marker_a = "<!-- agentloupe-ci baseline: tests/baselines/agentloupe/agent_a.baseline.json -->"
        marker_b = "<!-- agentloupe-ci baseline: tests/baselines/agentloupe/agent_b.baseline.json -->"

        mock_req.side_effect = [
            [
                {"id": 701, "body": f"<!-- agentloupe-ci -->\n{marker_a}\nReport A"},
                {"id": 702, "body": f"<!-- agentloupe-ci -->\n{marker_b}\nReport B"},
            ],
            {"id": 702, "body": "Report B Updated"},
        ]

        post_or_update_comment(
            f"<!-- agentloupe-ci -->\n{marker_b}\nReport B Updated",
            repo="agentloupe/agentloupe",
            pr_number=88,
            token="ghp_testtoken",
            baseline_path="tests/baselines/agentloupe/agent_b.baseline.json",
        )

        patch_call = mock_req.call_args_list[1]
        assert "repos/agentloupe/agentloupe/issues/comments/702" in patch_call[0][1]

    @patch("comment._github_request")
    def test_permission_error_handling(self, mock_req: MagicMock):
        """PermissionError from GitHub API should be propagated with informative messaging."""
        mock_req.side_effect = PermissionError("GitHub API permission error (403): Resource not accessible")

        with pytest.raises(PermissionError, match="GitHub API permission error"):
            post_or_update_comment(
                "comment",
                repo="agentloupe/agentloupe",
                pr_number=1,
                token="ghp_token",
            )


# ---------------------------------------------------------------------------
# Tests: CLI execution of comment.py
# ---------------------------------------------------------------------------

class TestCommentCli:
    """Test suite for CLI execution and argument handling of comment.py."""

    def test_cli_dry_run(self, tmp_path: Path, capsys: pytest.CaptureFixture[str]):
        """CLI with --dry-run should parse diff JSON, output formatted markdown, and exit 0."""
        diff_file = tmp_path / "diff.json"
        diff_file.write_text(
            json.dumps({"passed": True, "structural_changes": [], "rationale_changes": [], "tool_changes": []}),
            encoding="utf-8",
        )

        exit_code = main([
            "--diff-file", str(diff_file),
            "--baseline-path", "tests/baselines/agentloupe/test.baseline.json",
            "--candidate", "run_test_cli",
            "--dry-run",
        ])

        assert exit_code == 0
        captured = capsys.readouterr()
        assert "### ✅ AgentLoupe CI — Passed" in captured.out
        assert "<!-- agentloupe-ci -->" in captured.out

    def test_cli_output_file(self, tmp_path: Path):
        """CLI with --output-file should write formatted Markdown directly to disk."""
        diff_file = tmp_path / "diff.json"
        diff_file.write_text(
            json.dumps({"passed": True, "structural_changes": [], "rationale_changes": [], "tool_changes": []}),
            encoding="utf-8",
        )
        out_file = tmp_path / "comment.md"

        exit_code = main([
            "--diff-file", str(diff_file),
            "--baseline-path", "tests/baselines/agentloupe/test.baseline.json",
            "--output-file", str(out_file),
            "--dry-run",
        ])

        assert exit_code == 0
        assert out_file.is_file()
        content = out_file.read_text(encoding="utf-8")
        assert "### ✅ AgentLoupe CI — Passed" in content

    def test_cli_missing_diff_file_returns_exit_code_2(self, capsys: pytest.CaptureFixture[str]):
        """CLI when diff file is missing should report error and exit 2."""
        exit_code = main([
            "--diff-file", "nonexistent_diff.json",
            "--baseline-path", "tests/baselines/agentloupe/test.baseline.json",
        ])
        assert exit_code == 2
        captured = capsys.readouterr()
        assert "Error: Diff result file not found" in captured.err

    def test_cli_skips_when_no_pr_number(self, tmp_path: Path, capsys: pytest.CaptureFixture[str]):
        """When not running on a pull request (no PR number), CLI should log info and exit 0."""
        diff_file = tmp_path / "diff.json"
        diff_file.write_text(json.dumps({"passed": True}), encoding="utf-8")

        with patch.dict("os.environ", {"GITHUB_REPOSITORY": "org/repo", "GITHUB_TOKEN": "token"}, clear=True):
            exit_code = main([
                "--diff-file", str(diff_file),
                "--baseline-path", "tests/baselines/agentloupe/test.baseline.json",
            ])

        assert exit_code == 0
        captured = capsys.readouterr()
        assert "No PR number detected" in captured.out

    @patch("comment.post_or_update_comment")
    def test_cli_invokes_post_or_update_comment(self, mock_post: MagicMock, tmp_path: Path):
        """CLI with valid repo, pr-number, and token should invoke post_or_update_comment."""
        diff_file = tmp_path / "diff.json"
        diff_file.write_text(json.dumps({"passed": True}), encoding="utf-8")
        mock_post.return_value = {"id": 999, "updated": False}

        exit_code = main([
            "--diff-file", str(diff_file),
            "--baseline-path", "tests/baselines/agentloupe/test.baseline.json",
            "--candidate", "run_999",
            "--repo", "agentloupe/agentloupe",
            "--pr-number", "55",
            "--token", "ghp_mocktoken",
        ])

        assert exit_code == 0
        mock_post.assert_called_once()
        args, kwargs = mock_post.call_args
        assert kwargs["repo"] == "agentloupe/agentloupe"
        assert kwargs["pr_number"] == 55
        assert kwargs["token"] == "ghp_mocktoken"
        assert kwargs["baseline_path"] == "tests/baselines/agentloupe/test.baseline.json"


# ---------------------------------------------------------------------------
# Tests: _github_request (HTTP transport & error status mapping)
# ---------------------------------------------------------------------------

class TestGithubRequest:
    """Test suite for _github_request helper."""

    @patch("urllib.request.urlopen")
    def test_github_request_success(self, mock_urlopen: MagicMock):
        """Successful request returns parsed JSON."""
        mock_resp = MagicMock()
        mock_resp.getcode.return_value = 200
        mock_resp.read.return_value = json.dumps({"key": "value"}).encode("utf-8")
        mock_urlopen.return_value.__enter__.return_value = mock_resp

        data = _github_request("GET", "https://api.github.com/test", "token")
        assert data == {"key": "value"}

    @patch("urllib.request.urlopen")
    def test_github_request_204_no_content(self, mock_urlopen: MagicMock):
        """204 No Content returns empty dict."""
        mock_resp = MagicMock()
        mock_resp.status = 204
        mock_urlopen.return_value.__enter__.return_value = mock_resp

        data = _github_request("DELETE", "https://api.github.com/test", "token")
        assert data == {}

    @patch("urllib.request.urlopen")
    def test_github_request_403_raises_permission_error(self, mock_urlopen: MagicMock):
        """403 HTTPError raises PermissionError."""
        err = urllib.error.HTTPError(
            url="https://api.github.com/test",
            code=403,
            msg="Forbidden",
            hdrs={},  # type: ignore
            fp=MagicMock(read=lambda: b'{"message": "Resource not accessible"}'),
        )
        mock_urlopen.side_effect = err

        with pytest.raises(PermissionError, match="GitHub API permission error"):
            _github_request("POST", "https://api.github.com/test", "token", {"body": "test"})

    @patch("urllib.request.urlopen")
    def test_github_request_404_raises_file_not_found(self, mock_urlopen: MagicMock):
        """404 HTTPError raises FileNotFoundError."""
        err = urllib.error.HTTPError(
            url="https://api.github.com/test",
            code=404,
            msg="Not Found",
            hdrs={},  # type: ignore
            fp=MagicMock(read=lambda: b'{"message": "Not Found"}'),
        )
        mock_urlopen.side_effect = err

        with pytest.raises(FileNotFoundError, match="GitHub API resource not found"):
            _github_request("GET", "https://api.github.com/test", "token")
