"""Comprehensive tests for AgentLoupe Export Static Renderer (v0.6.6).

Verifies:
1. Renders valid standalone HTML file from RunBundle (and export_run_to_html).
2. HTML contains zero external script/link tags (no http/https CDN references).
3. Opens offline without network requests, correctly populating embedded bundle data.
4. Byte size is measured and logged (with warning above 10 MB limit).
5. Resilient built-in fallback template renders cleanly if precompiled template is absent.
6. Handles script tag escaping in telemetry payloads safely.
7. FastAPI GET /api/runs/{run_id}/export/html and ?format=html endpoint tests.
"""

from __future__ import annotations

import json
from pathlib import Path
import re
from unittest.mock import patch

from fastapi.testclient import TestClient
import pytest

from agentloupe import (
    EXPORT_SCHEMA_VERSION,
    RunBundle,
    build_export_bundle,
    export_run_to_html,
    render_standalone_html,
)
from agentloupe.export.render import (
    FALLBACK_TEMPLATE_HTML,
    HARD_SIZE_LIMIT_BYTES,
    SOFT_SIZE_TARGET_BYTES,
)
from agentloupe.server.app import create_app, save_span_rows
from agentloupe.storage.db import (
    init_db,
    insert_anomaly_flag,
    insert_checkpoint,
    insert_decision_rationale,
)


@pytest.fixture
def test_db_with_run(tmp_path: Path) -> tuple[Path, str]:
    """Create an isolated SQLite database with a rich execution run."""
    db_path = tmp_path / "renderer_test.db"
    init_db(db_path)

    run_id = "run-renderer-test-99"
    trace_id = "trace00000000001"

    root_id = "span-root-01"
    agent_id = "span-agent-02"
    mcp_call_id = "span-mcp-call-03"
    mcp_exec_id = "span-mcp-exec-04"

    span_rows = [
        (
            trace_id,
            root_id,
            None,
            "pipeline_root",
            "INTERNAL",
            1_000_000_000,
            5_000_000_000,
            "OK",
            None,
            json.dumps({"service.name": "test-service"}),
            json.dumps({
                "agentloupe.run_id": run_id,
                "agentloupe.node.name": "entrypoint",
            }),
        ),
        (
            trace_id,
            agent_id,
            root_id,
            "agent_node",
            "INTERNAL",
            1_200_000_000,
            4_500_000_000,
            "OK",
            None,
            "{}",
            json.dumps({
                "agentloupe.run_id": run_id,
                "agentloupe.node.name": "router",
                "gen_ai.operation.name": "chat",
                "gen_ai.system": "openai",
                "gen_ai.prompt": "Route user query to database tool",
                "gen_ai.completion": "Calling db_query tool",
            }),
        ),
        (
            trace_id,
            mcp_call_id,
            agent_id,
            "mcp.tool_call",
            "CLIENT",
            2_000_000_000,
            4_000_000_000,
            "OK",
            None,
            "{}",
            json.dumps({
                "agentloupe.run_id": run_id,
                "gen_ai.system": "mcp",
                "agentloupe.mcp.server": "sqlite_server",
                "agentloupe.mcp.tool_name": "query_users",
                "agentloupe.mcp.arguments": json.dumps({"limit": 5}),
                "agentloupe.mcp.status": "ok",
            }),
        ),
        (
            trace_id,
            mcp_exec_id,
            mcp_call_id,
            "mcp.tool_execution",
            "SERVER",
            2_100_000_000,
            3_900_000_000,
            "OK",
            None,
            "{}",
            json.dumps({
                "agentloupe.run_id": run_id,
                "gen_ai.system": "mcp",
                "agentloupe.mcp.server": "sqlite_server",
                "agentloupe.mcp.tool_name": "query_users",
                "agentloupe.mcp.arguments": json.dumps({"limit": 5}),
                "agentloupe.mcp.result": json.dumps([{"id": 1, "name": "Alice"}]),
                "agentloupe.mcp.status": "ok",
            }),
        ),
    ]
    save_span_rows(db_path, span_rows, [])

    insert_decision_rationale(
        {
            "span_id": agent_id,
            "run_id": run_id,
            "node_name": "router",
            "selected_edge": "db_tool_branch",
            "reason": "User requested analytical data query",
            "confidence": 0.97,
            "created_at": 1_250_000_000,
        },
        db_path=db_path,
    )

    insert_checkpoint(
        {
            "checkpoint_id": "chk-001",
            "thread_id": run_id,
            "run_id": run_id,
            "state_blob": json.dumps({"step": 1, "status": "in_progress"}),
            "superstep_index": 1,
            "created_at": 1_300_000_000,
        },
        db_path=db_path,
    )

    insert_anomaly_flag(
        {
            "id": "flag-001",
            "span_id": mcp_call_id,
            "run_id": run_id,
            "flag_type": "LATENCY_SPIKE",
            "rule_name": "LATENCY_SPIKE",
            "detail_text": "MCP tool call duration was 2000ms (+3.2 sigma)",
            "message": "MCP tool call duration was 2000ms (+3.2 sigma)",
            "severity": "WARNING",
            "created_at": 2_500_000_000,
            "details": "{}",
        },
        db_path=db_path,
    )

    return db_path, run_id


def test_render_standalone_html_from_bundle(test_db_with_run: tuple[Path, str], tmp_path: Path):
    """Verify render_standalone_html produces a valid, measurable HTML document and saves to disk."""
    db_path, run_id = test_db_with_run
    bundle = build_export_bundle(run_id, db_path=db_path)

    out_file = tmp_path / "standalone_export.html"
    rendered_html = render_standalone_html(bundle, output_path=out_file)

    # 1. Verify file exists on disk and content matches return value
    assert out_file.is_file()
    saved_content = out_file.read_text(encoding="utf-8")
    assert saved_content == rendered_html

    # 2. Verify measurable UTF-8 byte size
    size_bytes = len(rendered_html.encode("utf-8"))
    assert size_bytes > 0
    # Soft target check: precompiled template is ~760 kB (< 2 MB)
    assert size_bytes < HARD_SIZE_LIMIT_BYTES

    # 3. Verify HTML structure
    assert "<!DOCTYPE html>" in rendered_html or "<!doctype html>" in rendered_html
    assert "<html" in rendered_html
    assert "</html>" in rendered_html


def test_zero_external_network_references(test_db_with_run: tuple[Path, str]):
    """Verify the rendered HTML makes zero external network requests and references no CDNs."""
    db_path, run_id = test_db_with_run
    bundle = build_export_bundle(run_id, db_path=db_path)
    rendered_html = render_standalone_html(bundle)

    # 1. No script tags with remote src attributes
    remote_script_matches = re.findall(
        r'<script[^>]+src=["\'](https?://[^"\']+)["\']', rendered_html, re.IGNORECASE
    )
    assert remote_script_matches == [], f"Found remote script tags: {remote_script_matches}"

    # 2. No stylesheet link tags with remote href attributes
    remote_link_matches = re.findall(
        r'<link[^>]+href=["\'](https?://[^"\']+)["\']', rendered_html, re.IGNORECASE
    )
    assert remote_link_matches == [], f"Found remote stylesheet link tags: {remote_link_matches}"

    # 3. No common CDN domains in script/link tags
    cdn_domains = ["cdn.jsdelivr.net", "cdnjs.cloudflare.com", "unpkg.com", "fonts.googleapis.com"]
    for cdn in cdn_domains:
        assert f"src=\"https://{cdn}" not in rendered_html
        assert f"href=\"https://{cdn}" not in rendered_html


def test_offline_bundle_hydration_and_data_integrity(test_db_with_run: tuple[Path, str]):
    """Verify bundle JSON embedded in <script id="agentloupe-run-bundle"> matches all telemetry exactly."""
    db_path, run_id = test_db_with_run
    bundle = build_export_bundle(run_id, db_path=db_path)
    rendered_html = render_standalone_html(bundle)

    # Extract embedded JSON
    match = re.search(
        r'<script\s+id=["\']agentloupe-run-bundle["\'][^>]*>(.*?)</script>',
        rendered_html,
        re.DOTALL,
    )
    assert match is not None, "Did not find <script id='agentloupe-run-bundle'> in rendered HTML"

    raw_json = match.group(1).strip()
    # Unescape safe script closing tag
    clean_json = raw_json.replace("<\\/script>", "</script>")
    parsed = json.loads(clean_json)

    # Validate data integrity
    assert parsed["export_schema_version"] == "1.0"
    assert parsed["run_id"] == run_id
    assert len(parsed["spans"]) == 4
    assert len(parsed["rationales"]) == 1
    assert parsed["rationales"][0]["selected_edge"] == "db_tool_branch"
    assert len(parsed["mcp_calls"]) == 1
    assert parsed["mcp_calls"][0]["tool_name"] == "query_users"
    assert parsed["mcp_calls"][0]["server_execution"] is not None
    assert len(parsed["checkpoints"]) == 1
    assert len(parsed["anomalies"]) == 1


def test_fallback_template_resilience(test_db_with_run: tuple[Path, str], tmp_path: Path):
    """Verify resilient built-in fallback template renders completely when precompiled template is missing."""
    db_path, run_id = test_db_with_run
    bundle = build_export_bundle(run_id, db_path=db_path)

    with patch("agentloupe.export.render._get_precompiled_template", return_value=None):
        out_file = tmp_path / "fallback_export.html"
        rendered = render_standalone_html(bundle, output_path=out_file)

        assert out_file.is_file()
        assert "Standalone Run Viewer" in rendered
        assert "Offline Export (Zero-Infra)" in rendered
        assert run_id in rendered
        assert "query_users" in rendered
        assert "db_tool_branch" in rendered

        # Verify embedded bundle in fallback template
        match = re.search(
            r'<script\s+id=["\']agentloupe-run-bundle["\'][^>]*>(.*?)</script>',
            rendered,
            re.DOTALL,
        )
        assert match is not None
        parsed = json.loads(match.group(1).strip())
        assert parsed["run_id"] == run_id
        assert parsed["export_schema_version"] == "1.0"


def test_script_tag_escaping_in_telemetry_payload(tmp_path: Path):
    """Verify that dangerous script tags in prompt or output telemetry do not break HTML parsing."""
    run_id = "xss-test-run"
    dangerous_prompt = 'Hello </script><script>alert("xss")</script> World'

    bundle_dict = {
        "export_schema_version": "1.0",
        "run_id": run_id,
        "exported_at": "2026-11-03T12:00:00Z",
        "bundle_size_bytes": 0,
        "run_metadata": {"run_id": run_id},
        "spans": [
            {
                "trace_id": "t1",
                "span_id": "s1",
                "parent_span_id": None,
                "name": "dangerous_node",
                "kind": "INTERNAL",
                "start_time": 1000,
                "end_time": 2000,
                "status": "OK",
                "status_message": None,
                "resource": {},
                "attributes": {"gen_ai.prompt": dangerous_prompt},
                "run_id": run_id,
                "events": [],
            }
        ],
        "checkpoints": [],
        "rationales": [],
        "anomalies": [],
        "mcp_calls": [],
    }

    rendered = render_standalone_html(bundle_dict)

    # Check that literal unescaped </script> is not present inside the script data block
    match = re.search(
        r'<script\s+id=["\']agentloupe-run-bundle["\'][^>]*>(.*?)</script>',
        rendered,
        re.DOTALL,
    )
    assert match is not None
    embedded_raw = match.group(1)
    assert "</script>" not in embedded_raw
    assert "<\\/script>" in embedded_raw

    # When unescaped, JSON parses back cleanly
    clean_json = embedded_raw.replace("<\\/script>", "</script>")
    parsed = json.loads(clean_json)
    assert parsed["spans"][0]["attributes"]["gen_ai.prompt"] == dangerous_prompt


def test_export_run_to_html_helper(test_db_with_run: tuple[Path, str], tmp_path: Path):
    """Verify export_run_to_html queries storage, builds bundle, and renders standalone HTML."""
    db_path, run_id = test_db_with_run
    out_file = tmp_path / "exported_from_db.html"

    result_html = export_run_to_html(run_id, output_path=out_file, db_path=db_path)
    assert out_file.is_file()
    assert result_html == out_file.read_text(encoding="utf-8")
    assert run_id in result_html


def test_fastapi_export_html_endpoints(test_db_with_run: tuple[Path, str]):
    """Verify FastAPI GET /api/runs/{run_id}/export/html and ?format=html routes."""
    db_path, run_id = test_db_with_run
    app = create_app(db_path=db_path)
    client = TestClient(app)

    # 1. 404 on missing run
    resp_404 = client.get("/api/runs/nonexistent-run-404/export/html")
    assert resp_404.status_code == 404
    assert "not found" in resp_404.json()["detail"].lower()

    # 2. GET /api/runs/{run_id}/export/html returns valid HTML attachment
    resp_html = client.get(f"/api/runs/{run_id}/export/html")
    assert resp_html.status_code == 200
    assert "text/html" in resp_html.headers.get("content-type", "")
    assert f'filename="{run_id}.html"' in resp_html.headers.get("content-disposition", "")
    assert len(resp_html.content) > 0
    assert run_id in resp_html.text

    # 3. GET /api/runs/{run_id}/export?format=html returns valid HTML attachment
    resp_format = client.get(f"/api/runs/{run_id}/export?format=html")
    assert resp_format.status_code == 200
    assert "text/html" in resp_format.headers.get("content-type", "")
    assert f'filename="{run_id}.html"' in resp_format.headers.get("content-disposition", "")
    assert len(resp_format.content) == len(resp_html.content)
