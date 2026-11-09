#!/usr/bin/env python3
"""AgentLoupe CI PR Comment Generator and Poster.

Formats CIDiffResult JSON into an informative, sticky GitHub PR comment
with metrics, collapsible change breakdowns, and trace artifact inspection links.
Posts or updates the comment in place via GitHub REST API to prevent comment clutter.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
from pathlib import Path
import sys
from typing import Any
import urllib.error
import urllib.request

logger = logging.getLogger(__name__)

# Sticky markers used to identify existing AgentLoupe PR comments
STICKY_SIGNATURE = "<!-- agentloupe-ci -->"
BASELINE_MARKER_PREFIX = "<!-- agentloupe-ci baseline: "


def _github_request(
    method: str,
    url: str,
    token: str,
    payload: dict[str, Any] | None = None,
) -> Any:
    """Execute an HTTP request against the GitHub REST API using urllib."""
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "agentloupe-ci",
    }
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"

    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req) as resp:
            status = getattr(resp, "status", None) or resp.getcode()
            if status == 204:
                return {}
            content = resp.read().decode("utf-8")
            if not content:
                return {}
            return json.loads(content)
    except urllib.error.HTTPError as err:
        err_body = err.read().decode("utf-8", errors="replace")
        if err.code in (401, 403):
            raise PermissionError(
                f"GitHub API permission error ({err.code}) for {method} {url}: {err_body}. "
                "Ensure workflow has 'permissions: pull-requests: write'."
            ) from err
        if err.code == 404:
            raise FileNotFoundError(
                f"GitHub API resource not found (404) at {url}: {err_body}."
            ) from err
        raise RuntimeError(
            f"GitHub API request {method} {url} failed with status {err.code}: {err_body}"
        ) from err


def format_pr_comment(
    diff_result: dict[str, Any],
    *,
    baseline_path: str,
    run_id: str | None = None,
    artifact_name: str | None = None,
    run_url: str | None = None,
) -> str:
    """Format CI diff evaluation result into a GitHub PR comment markdown string.

    Args:
        diff_result: Dictionary representation of CIDiffResult (from to_dict() / to_json()).
        baseline_path: File path of the golden baseline compared against.
        run_id: Optional candidate run ID (if candidate was a database execution run).
        artifact_name: Optional name of the uploaded HTML trace artifact.
        run_url: Optional URL linking to the GitHub Actions workflow run.

    Returns:
        A Markdown-formatted comment containing sticky markers, status badges,
        metrics summary table, collapsible change details, and trace download steps.
    """
    passed = bool(diff_result.get("passed", False))
    structural_changes = diff_result.get("structural_changes", [])
    rationale_changes = diff_result.get("rationale_changes", [])
    tool_changes = diff_result.get("tool_changes", [])

    # Evaluate warnings vs failures in rationales
    has_rationale_failures = any(r.get("is_failure", False) for r in rationale_changes)
    has_rationale_warnings = any(
        r.get("is_warning", False)
        or (not r.get("meets_threshold", True) and not r.get("is_failure", False))
        for r in rationale_changes
    )

    # Determine status heading and banner
    if not passed:
        status_heading = "### ❌ AgentLoupe CI — Failed (Regression Detected)"
        verdict_summary = (
            "> **Verdict: ❌ Behavioral Regression Detected**\n"
            "> Candidate agent execution deviated from the golden baseline. "
            "Inspect the diff and trace below before merging."
        )
    elif has_rationale_warnings:
        status_heading = "### ⚠️ AgentLoupe CI — Passed with Warnings"
        verdict_summary = (
            "> **Verdict: ⚠️ Passed with Warnings**\n"
            "> Structural flow and tool invocations matched, but decision rationale text drift "
            "fell below the similarity threshold."
        )
    else:
        status_heading = "### ✅ AgentLoupe CI — Passed"
        verdict_summary = (
            "> **Verdict: ✅ Passed**\n"
            "> Candidate execution matches the golden baseline with **0 regressions**."
        )

    # Normalize baseline path for sticky marker and display
    norm_baseline = baseline_path.replace("\\", "/")
    sticky_marker = f"{STICKY_SIGNATURE}\n{BASELINE_MARKER_PREFIX}{norm_baseline} -->"

    # Resolve node/edge counts if available from baseline file or diff_result
    node_count_str = "—"
    if "counts" in diff_result and "nodes" in diff_result["counts"]:
        node_count_str = f"{diff_result['counts']['nodes']} nodes"
    else:
        try:
            bp = Path(baseline_path)
            if bp.is_file():
                with open(bp, "r", encoding="utf-8") as bf:
                    b_data = json.load(bf)
                    num_nodes = len(b_data.get("nodes", []))
                    num_edges = len(b_data.get("edges", []))
                    node_count_str = f"{num_nodes} nodes, {num_edges} edges"
        except Exception:
            pass

    # Status badges for metrics table
    structural_badge = "✅ 0 changes" if not structural_changes else f"❌ {len(structural_changes)} changes"
    if not rationale_changes:
        rationale_badge = "✅ 0 drift"
    elif has_rationale_failures:
        rationale_badge = f"❌ {len(rationale_changes)} failed"
    elif has_rationale_warnings:
        rationale_badge = f"⚠️ {len(rationale_changes)} warnings"
    else:
        rationale_badge = f"ℹ️ {len(rationale_changes)} changes"

    tool_badge = "✅ 0 changes" if not tool_changes else f"❌ {len(tool_changes)} changes"

    candidate_display = f"`{run_id}`" if run_id else "*(Candidate baseline)*"

    # Metrics Summary Table
    table_lines = [
        "| Metric | Details / Value | Status |",
        "| :--- | :--- | :---: |",
        f"| **Golden Baseline** | `{norm_baseline}` | — |",
        f"| **Candidate Target** | {candidate_display} | — |",
        f"| **Baseline Nodes / Edges** | {node_count_str} | — |",
        f"| **Structural Flow** | {len(structural_changes)} changes | {structural_badge} |",
        f"| **Decision Rationales** | {len(rationale_changes)} evaluated | {rationale_badge} |",
        f"| **Tool Invocations** | {len(tool_changes)} changes | {tool_badge} |",
    ]
    metrics_table = "\n".join(table_lines)

    # Detailed Change Breakdowns
    details_content: list[str] = []

    # 1. Structural Changes
    if structural_changes:
        details_content.append(f"#### 🔀 Structural Changes ({len(structural_changes)})\n")
        details_content.append("| # | Change Type | Description | Details |")
        details_content.append("| :---: | :--- | :--- | :--- |")
        for idx, sc in enumerate(structural_changes, 1):
            ctype = sc.get("change_type", "unknown")
            desc = sc.get("description", "")
            step_str = f"Step {sc['step_index']}" if sc.get("step_index") is not None else f"#{idx}"
            det = []
            if sc.get("node_name"):
                det.append(f"Node: `{sc['node_name']}`")
            if sc.get("source_node") and (sc.get("target_node_baseline") or sc.get("target_node_candidate")):
                det.append(f"`{sc['source_node']}` ➔ `{sc.get('target_node_candidate')}` (baseline: `{sc.get('target_node_baseline')}`)")
            elif sc.get("source_node"):
                det.append(f"From: `{sc['source_node']}`")
            elif sc.get("target_node_baseline") or sc.get("target_node_candidate"):
                det.append(f"Target: `{sc.get('target_node_baseline')}` ➔ `{sc.get('target_node_candidate')}`")
            det_str = ", ".join(det) if det else "—"
            details_content.append(f"| {step_str} | `{ctype}` | {desc} | {det_str} |")
        details_content.append("")

    # 2. Decision Rationale Drift
    if rationale_changes:
        details_content.append(f"#### 🧠 Decision Rationale Drift ({len(rationale_changes)})\n")
        for r in rationale_changes:
            src = r.get("source_node", "start")
            tgt = r.get("target_node", "end")
            sim = r.get("similarity", 0.0)
            thresh = r.get("threshold", 0.8)
            is_fail = r.get("is_failure", False)
            status_tag = "❌ **Failure**" if is_fail else "⚠️ **Advisory Warning**"
            details_content.append(
                f"- **`{src}` ➔ `{tgt}`** — {status_tag} (Similarity: `{sim:.1%}` vs threshold `{thresh:.1%}`)"
            )
            base_rat = r.get("baseline_rationale")
            cand_rat = r.get("candidate_rationale")
            if base_rat:
                details_content.append(f"  - **Baseline:** *\"{base_rat}\"*")
            if cand_rat:
                details_content.append(f"  - **Candidate:** *\"{cand_rat}\"*")
        details_content.append("")

    # 3. Tool Call Changes
    if tool_changes:
        details_content.append(f"#### 🛠️ Tool Invocations ({len(tool_changes)})\n")
        details_content.append("| # | Tool Name | Change Type | Description | Arguments Hash |")
        details_content.append("| :---: | :--- | :--- | :--- | :--- |")
        for idx, tc in enumerate(tool_changes, 1):
            tname = tc.get("tool_name", "unknown")
            ctype = tc.get("change_type", "unknown")
            desc = tc.get("description", "")
            call_idx = f"Call {tc['call_index']}" if tc.get("call_index") is not None else f"#{idx}"
            b_hash = tc.get("baseline_args_hash")
            c_hash = tc.get("candidate_args_hash")
            if b_hash and c_hash:
                hash_str = f"`{b_hash[:8]}` vs `{c_hash[:8]}`"
            elif b_hash:
                hash_str = f"Base: `{b_hash[:8]}`"
            elif c_hash:
                hash_str = f"Cand: `{c_hash[:8]}`"
            else:
                hash_str = "—"
            details_content.append(f"| {call_idx} | `{tname}` | `{ctype}` | {desc} | {hash_str} |")
        details_content.append("")

    if not structural_changes and not rationale_changes and not tool_changes:
        details_content.append("✨ All execution steps, decision rationales, and tool invocations match the golden baseline perfectly.\n")

    details_body = "\n".join(details_content)
    collapsible_details = (
        "<details>\n"
        "<summary><b>View Change Details</b></summary>\n\n"
        f"{details_body}"
        "</details>"
    )

    # Trace Inspection Section
    if artifact_name:
        run_link_line = f"- **Workflow Run:** [View Run & Artifacts]({run_url})\n" if run_url else ""
        run_id_line = f"- **Candidate Run ID:** `{run_id}`\n" if run_id else ""
        trace_section = (
            "### 🔍 Inspect Trace\n\n"
            f"- **Uploaded Artifact:** `{artifact_name}`\n"
            f"{run_link_line}"
            f"{run_id_line}\n"
            "**How to inspect the standalone interactive trace:**\n"
            f"1. Download `{artifact_name}` from the workflow run artifacts.\n"
            "2. Unzip the downloaded archive.\n"
            f"3. Open `agentloupe-trace-{run_id or 'run'}.html` in any modern web browser (`file://`).\n"
            "4. Explore the interactive graph execution flow, decision rationales, timeline, and tool payloads completely offline."
        )
    else:
        trace_section = (
            "### 🔍 Inspect Trace\n\n"
            "*No trace HTML export artifact was uploaded for this comparison "
            "(comparison evaluated between static baseline files or export was disabled).*"
        )

    # Footer
    footer = "---\n*Generated by [AgentLoupe](https://github.com/agentloupe/agentloupe) CI Integration*"

    # Assemble complete PR comment
    comment_parts = [
        sticky_marker,
        status_heading,
        verdict_summary,
        metrics_table,
        collapsible_details,
        trace_section,
        footer,
    ]
    return "\n\n".join(comment_parts) + "\n"


def post_or_update_comment(
    comment_body: str,
    repo: str,
    pr_number: int | str,
    token: str,
    baseline_path: str | None = None,
) -> dict[str, Any]:
    """Find existing sticky comment on the PR and update it, or post a new one.

    Args:
        comment_body: Complete Markdown comment body.
        repo: GitHub repository in 'owner/repo' format.
        pr_number: Pull request number.
        token: GitHub API token (GITHUB_TOKEN).
        baseline_path: Optional baseline path to scope the sticky comment marker.

    Returns:
        GitHub API response dictionary for the created or updated comment,
        augmented with `"updated": True` if edited, or `"updated": False` if created.
    """
    repo = repo.strip()
    pr_number = str(pr_number).strip()
    api_base = "https://api.github.com"
    comments_url = f"{api_base}/repos/{repo}/issues/{pr_number}/comments?per_page=100"

    # Fetch existing comments on PR
    existing_comments = _github_request("GET", comments_url, token)
    if not isinstance(existing_comments, list):
        existing_comments = []

    # Search for sticky marker
    specific_marker = None
    if baseline_path:
        norm_baseline = baseline_path.replace("\\", "/")
        specific_marker = f"{BASELINE_MARKER_PREFIX}{norm_baseline} -->"

    target_comment_id: int | None = None

    # First pass: look for exact baseline marker
    if specific_marker:
        for c in existing_comments:
            body = c.get("body", "")
            if specific_marker in body:
                target_comment_id = c.get("id")
                break

    # Second pass: if no exact baseline marker found, look for generic sticky signature
    if target_comment_id is None:
        for c in existing_comments:
            body = c.get("body", "")
            if STICKY_SIGNATURE in body:
                # If searching with baseline_path, only adopt if comment has no other baseline marker
                if baseline_path and BASELINE_MARKER_PREFIX in body:
                    continue
                target_comment_id = c.get("id")
                break

    if target_comment_id is not None:
        # Update existing comment
        patch_url = f"{api_base}/repos/{repo}/issues/comments/{target_comment_id}"
        resp = _github_request("PATCH", patch_url, token, payload={"body": comment_body})
        if isinstance(resp, dict):
            resp["updated"] = True
            return resp
        return {"id": target_comment_id, "updated": True}
    else:
        # Create new comment
        post_url = f"{api_base}/repos/{repo}/issues/{pr_number}/comments"
        resp = _github_request("POST", post_url, token, payload={"body": comment_body})
        if isinstance(resp, dict):
            resp["updated"] = False
            return resp
        return {"updated": False}


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse command-line arguments for comment.py."""
    parser = argparse.ArgumentParser(
        description="AgentLoupe CI PR Comment Generator and Poster",
    )
    parser.add_argument(
        "--diff-file",
        "-d",
        required=False,
        default="agentloupe-diff.json",
        help="Path to CIDiffResult JSON file",
    )
    parser.add_argument(
        "--baseline-path",
        "-b",
        required=True,
        help="Path to golden baseline file",
    )
    parser.add_argument(
        "--candidate",
        "-c",
        required=False,
        default=None,
        help="Candidate run ID or candidate baseline path",
    )
    parser.add_argument(
        "--run-id",
        required=False,
        default=None,
        help="Explicit candidate run ID",
    )
    parser.add_argument(
        "--artifact-name",
        "-a",
        required=False,
        default=None,
        help="Uploaded HTML trace artifact name",
    )
    parser.add_argument(
        "--run-url",
        "-u",
        required=False,
        default=None,
        help="GitHub Actions run URL",
    )
    parser.add_argument(
        "--repo",
        "-r",
        required=False,
        default=None,
        help="GitHub repository (owner/repo). Defaults to GITHUB_REPOSITORY.",
    )
    parser.add_argument(
        "--pr-number",
        "-p",
        required=False,
        default=None,
        help="Pull Request or Issue number. Defaults to PR_NUMBER or GITHUB_REF.",
    )
    parser.add_argument(
        "--token",
        "-t",
        required=False,
        default=None,
        help="GitHub token. Defaults to GITHUB_TOKEN.",
    )
    parser.add_argument(
        "--export-html",
        required=False,
        default="true",
        help="Whether HTML trace export was enabled ('true'/'false')",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Format and print comment to stdout without posting to GitHub",
    )
    parser.add_argument(
        "--output-file",
        "-o",
        required=False,
        default=None,
        help="Optional file path to write formatted Markdown comment to",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """CLI execution entrypoint."""
    args = parse_args(argv)

    # 1. Load diff JSON file
    diff_path = Path(args.diff_file)
    if not diff_path.is_file():
        print(f"Error: Diff result file not found: {diff_path}", file=sys.stderr)
        return 2

    try:
        with open(diff_path, "r", encoding="utf-8") as f:
            diff_result = json.load(f)
    except Exception as e:
        print(f"Error: Failed to parse diff JSON from {diff_path}: {e}", file=sys.stderr)
        return 2

    # 2. Resolve run_id
    run_id = args.run_id or args.candidate
    if run_id and (Path(run_id).is_file() or run_id.endswith(".json")):
        run_id = None

    # 3. Resolve artifact name
    artifact_name = args.artifact_name
    if not artifact_name and str(args.export_html).lower() == "true" and run_id:
        artifact_name = f"agentloupe-trace-{run_id}"

    # 4. Format comment markdown
    comment_body = format_pr_comment(
        diff_result,
        baseline_path=args.baseline_path,
        run_id=run_id,
        artifact_name=artifact_name,
        run_url=args.run_url,
    )

    # 5. Save to output file if requested
    if args.output_file:
        out_p = Path(args.output_file)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(comment_body, encoding="utf-8")
        print(f"Saved formatted PR comment to {out_p}")

    # 6. Dry run check
    if args.dry_run:
        print(comment_body)
        return 0

    # 7. Resolve GitHub API parameters
    repo = args.repo or os.environ.get("GITHUB_REPOSITORY")
    token = args.token or os.environ.get("GITHUB_TOKEN")
    pr_num_str = args.pr_number or os.environ.get("PR_NUMBER")

    if not pr_num_str:
        ref = os.environ.get("GITHUB_REF", "")
        if ref.startswith("refs/pull/"):
            parts = ref.split("/")
            if len(parts) >= 3 and parts[2].isdigit():
                pr_num_str = parts[2]

    if not repo:
        print("Warning: GITHUB_REPOSITORY not specified. Skipping PR comment posting.", file=sys.stderr)
        return 0

    if not pr_num_str or pr_num_str in ("null", "None", ""):
        print("Info: No PR number detected (not a pull_request event). Skipping PR comment posting.")
        return 0

    if not token:
        print("Warning: GITHUB_TOKEN not specified. Skipping PR comment posting.", file=sys.stderr)
        return 0

    try:
        pr_number = int(pr_num_str)
    except ValueError:
        print(f"Error: Invalid PR number: {pr_num_str}", file=sys.stderr)
        return 2

    # 8. Post or update comment via GitHub REST API
    try:
        resp = post_or_update_comment(
            comment_body,
            repo=repo,
            pr_number=pr_number,
            token=token,
            baseline_path=args.baseline_path,
        )
        verb = "Updated" if resp.get("updated") else "Posted"
        comment_id = resp.get("id", "")
        print(f"Successfully {verb.lower()} AgentLoupe CI PR comment #{comment_id} on {repo}#{pr_number}")
        return 0
    except Exception as e:
        print(f"Error posting/updating GitHub comment: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
