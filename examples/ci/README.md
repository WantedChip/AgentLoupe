# AgentLoupe CI Integration & GitHub Action Guide

This guide describes how to configure automated behavioral regression testing for multi-agent LLM pipelines in continuous integration using the AgentLoupe composite GitHub Action and sticky PR comment reporter.

---

## 1. Overview & Architecture

AgentLoupe CI evaluates candidate agent executions against checked-in golden baselines (`.baseline.json`) without requiring cloud infrastructure, hosted databases, or proprietary API tokens.

When triggered on a pull request:
1. **Behavioral Comparison:** Executes `agentloupe ci compare` to detect structural flow mutations (added/removed steps, branch divergence), decision rationale drift, and tool invocation changes (tool additions, removals, argument hash mismatches).
2. **Offline Trace Export:** Generates a standalone, self-contained single-file HTML viewer (`agentloupe-trace-<run_id>.html`) containing complete graph telemetry, decision rationales, and state checkpoints.
3. **Artifact Upload:** Uploads the HTML export bundle as a GitHub Actions run artifact via `actions/upload-artifact@v4`.
4. **Sticky PR Comment:** Posts or updates a single markdown comment on the pull request with status badges (✅ / ⚠️ / ❌), a metrics table, collapsible diff details, and trace download steps. Edits the existing comment in-place across subsequent pushes to avoid thread clutter.
5. **Regression Enforcement:** Fails the action step if a behavioral regression is detected and `fail-on-regression: true`.

---

## 2. Setup Instructions

### Step 1: Capture Golden Baselines
Extract an established good execution run from your local SQLite database:

```bash
uv run agentloupe ci baseline save <run_id> tests/baselines/agentloupe/customer_support.baseline.json
```

Commit this baseline file to git:
```bash
git add tests/baselines/agentloupe/customer_support.baseline.json
git commit -m "ci: add customer support agent golden baseline"
```

### Step 2: Configure GitHub Repository Permissions
Ensure the default `GITHUB_TOKEN` has permission to write comments on pull requests:
- Go to repository **Settings** ➔ **Actions** ➔ **General**.
- Under **Workflow permissions**, select **Read and write permissions**.
- Alternatively, include explicit permissions in your workflow YAML:
  ```yaml
  permissions:
    contents: read
    pull-requests: write
  ```

### Step 3: Add Workflow to `.github/workflows/agentloupe-ci.yml`
Copy the workflow from `examples/ci/github-actions-example.yml` to `.github/workflows/agentloupe-ci.yml` in your repository:

```yaml
name: AgentLoupe Regression CI

on:
  pull_request:
    branches: [ main ]
  workflow_dispatch:

permissions:
  contents: read
  pull-requests: write

jobs:
  agent-behavior-check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - uses: astral-sh/setup-uv@v3
        with:
          enable-cache: true
      - run: uv pip install --system -e ".[dev]"

      - name: Run Candidate Pipeline Execution
        id: run-agent
        run: |
          uv run pytest examples/ci/test_pipeline_behavior.py -q
          echo "candidate=tests/baselines/agentloupe/customer_support.baseline.json" >> "$GITHUB_OUTPUT"

      - name: AgentLoupe CI
        uses: ./.github/actions/agentloupe-ci
        with:
          baseline-path: tests/baselines/agentloupe/customer_support.baseline.json
          candidate: ${{ steps.run-agent.outputs.candidate }}
          github-token: ${{ secrets.GITHUB_TOKEN }}
          fail-on-regression: true
          fail-on-rationale: false
          rationale-threshold: 0.8
          export-html: true
```

---

## 3. Composite Action Parameters

| Input | Required | Default | Description |
| :--- | :---: | :---: | :--- |
| `baseline-path` | **Yes** | — | File path to the checked-in golden baseline (`.baseline.json`). |
| `candidate` | **Yes** | — | Candidate execution run ID (from SQLite) or candidate baseline file path. |
| `github-token` | No | `${{ github.token }}` | GitHub token used to query and post PR comments via REST API. |
| `fail-on-regression` | No | `true` | Fails the action step if any structural or tool changes occur. |
| `fail-on-rationale` | No | `false` | When `true`, fails if decision rationale drift drops below threshold. |
| `rationale-threshold` | No | `0.8` | Minimum rationale token similarity (0.0 to 1.0, default 80%). |
| `export-html` | No | `true` | Generates and uploads standalone offline HTML trace viewer artifact. |
| `db-path` | No | `""` | Optional custom SQLite database path (default: `.agentloupe/traces.db`). |

---

## 4. Manual Verification Checklist

Because GitHub Actions run inside GitHub runner environments, use this checklist to manually verify the action end-to-end when opening a pull request:

### Initial Pull Request
- [ ] Open a draft pull request on a branch modifying agent logic.
- [ ] Verify that the `AgentLoupe CI` workflow triggers automatically.
- [ ] Check workflow run logs:
  - Step `Run AgentLoupe CI comparison` outputs JSON diff result.
  - Step `Generate standalone HTML export` outputs export path (if candidate is a run ID).
  - Step `Upload HTML export bundle` uploads artifact named `agentloupe-trace-<candidate>`.
  - Step `Post or update PR comment` reports `Successfully posted AgentLoupe CI PR comment #<id>`.
- [ ] Open the pull request conversation tab:
  - Exactly one sticky comment appears containing `### ✅ AgentLoupe CI — Passed` (or `❌ Failed` / `⚠️ Passed with Warnings`).
  - Metrics summary table shows Golden Baseline, Candidate Target, Baseline Nodes/Edges, and change counts.
  - Collapsible `<details><summary>View Change Details</summary>` expands to show step-by-step diff.
  - Inspect Trace section provides artifact name and download instructions.

### Subsequent Push (Sticky Comment In-Place Update)
- [ ] Push a new commit to the pull request branch.
- [ ] Wait for the workflow run to complete.
- [ ] Open the pull request conversation tab:
  - Confirm **no new duplicate comment was created**.
  - Confirm the existing comment shows "edited" with updated timestamps, metrics, and artifact details matching the newest commit.

### Regression Detection
- [ ] Introduce an intentional behavior deviation (e.g. swap a tool call or branch target).
- [ ] Push commit and inspect the PR:
  - Workflow step `Evaluate regression verdict` fails with exit code 1.
  - PR comment updates to `### ❌ AgentLoupe CI — Failed (Regression Detected)`.
  - Collapsible details clearly highlight the unexpected node or argument hash divergence.

### Rationale Drift Tolerances
- [ ] Alter prompt wording without changing tool calls or branch routing.
- [ ] With `fail-on-rationale: false` (default):
  - PR comment updates to `### ⚠️ AgentLoupe CI — Passed with Warnings`.
  - Similarity score and expected vs candidate rationale quotes are displayed.
  - Workflow step passes without blocking merge.
- [ ] With `fail-on-rationale: true`:
  - Workflow step fails with exit code 1.
  - PR comment marks rationale drift as `❌ Failed`.

### Offline Trace Inspection
- [ ] In the GitHub Actions run summary, scroll to **Artifacts** and download `agentloupe-trace-<candidate>`.
- [ ] Extract the `.zip` archive.
- [ ] Double-click the extracted `.html` file.
- [ ] Confirm the trace loads immediately in your web browser with zero network connections, displaying interactive graph nodes, execution timeline, tool parameters, and decision rationales.

---

## 5. Troubleshooting & FAQ

#### `PermissionError: GitHub API permission error (403)`
**Cause:** The default `GITHUB_TOKEN` has read-only permissions in your repository.  
**Fix:** Add `permissions: { pull-requests: write }` to your workflow YAML, or adjust repository settings under Actions ➔ General ➔ Workflow permissions.

#### `Warning: GITHUB_REPOSITORY not specified` or no comment posted
**Cause:** The workflow was triggered on a non-PR event (e.g. `push` directly to main branch) where no pull request exists.  
**Behavior:** This is expected. The comment script automatically detects the absence of a PR and exits cleanly with code 0 without failing the build.

#### Multiple baselines in a single PR
**Behavior:** Each baseline comment embeds an individual marker (`<!-- agentloupe-ci baseline: <path> -->`). If your workflow checks multiple agents (e.g. support agent and billing agent), each baseline maintains its own dedicated sticky comment without collisions.
