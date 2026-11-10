"""Tests for the Grafana Starter Dashboard template.

Verifies:
1. Valid JSON format conforming to Grafana 10+ dashboard schema (schemaVersion >= 38).
2. Dynamic datasource variable without hardcoded UIDs across all panels and targets.
3. Presence of all required templating filter variables ($datasource, $service_name, $run_id, $agent_name).
4. Presence of all required panels and TraceQL queries:
   - Stat / Summary Row (Total Spans, Total Runs, Error Rate %, Avg Duration, P95 Duration)
   - Node & Agent Execution Latency ({ span.gen_ai.agent.name != "" || span.agentloupe.node.name != "" })
   - Decision Rationale Explorer (surfacing reason, rationale, route chosen, confidence, timestamp)
   - Error & Anomaly Tracking ({ status = error })
   - MCP Tool Call Latency Breakdown ({ span.gen_ai.system = "mcp" || span.execute_tool != "" || span.agentloupe.tool.name != "" })
   - Token & Cost Utilization (prompt vs completion tokens)
5. Layout integrity, panel ID uniqueness, and valid TraceQL blocks.
6. Documentation completeness in integrations/grafana/README.md.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

INTEGRATIONS_DIR = Path(__file__).resolve().parent.parent / "integrations" / "grafana"
DASHBOARD_PATH = INTEGRATIONS_DIR / "agentloupe-dashboard.json"
README_PATH = INTEGRATIONS_DIR / "README.md"


@pytest.fixture(scope="module")
def dashboard_data() -> dict:
    """Loads and parses the Grafana dashboard JSON."""
    assert DASHBOARD_PATH.exists(), f"Dashboard file not found at {DASHBOARD_PATH}"
    with open(DASHBOARD_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def test_dashboard_json_valid_and_schema_version(dashboard_data: dict):
    """Verifies that the dashboard JSON is valid, schemaVersion is >= 38 (Grafana 10+), and portable."""
    assert isinstance(dashboard_data, dict)
    assert dashboard_data.get("id") is None, "Portable Grafana dashboards must have id=null"
    assert dashboard_data.get("schemaVersion", 0) >= 38, "Dashboard must target schemaVersion 38+ (Grafana 10+)"
    assert dashboard_data.get("title") == "AgentLoupe — Multi-Agent LLM Observability"
    assert "panels" in dashboard_data
    assert len(dashboard_data["panels"]) > 0


def test_templating_variables_present_and_configured(dashboard_data: dict):
    """Verifies that all required variables ($datasource, $service_name, $run_id, $agent_name) are present."""
    templating = dashboard_data.get("templating", {})
    variables = templating.get("list", [])
    var_map = {v.get("name"): v for v in variables}

    # Required variables
    assert "datasource" in var_map, "Missing $datasource variable"
    assert "service_name" in var_map, "Missing $service_name variable"
    assert "run_id" in var_map, "Missing $run_id variable"
    assert "agent_name" in var_map, "Missing $agent_name variable"

    # Datasource variable configuration
    ds_var = var_map["datasource"]
    assert ds_var.get("type") == "datasource"
    assert ds_var.get("query") == "tempo"

    # Filter variables configuration
    service_var = var_map["service_name"]
    assert service_var.get("type") == "query"
    assert service_var.get("includeAll") is True
    assert service_var.get("allValue") == ".*"
    assert service_var.get("multi") is True

    run_var = var_map["run_id"]
    assert run_var.get("type") == "query"
    assert run_var.get("includeAll") is True
    assert run_var.get("allValue") == ".*"

    agent_var = var_map["agent_name"]
    assert agent_var.get("type") == "query"
    assert agent_var.get("includeAll") is True
    assert agent_var.get("allValue") == ".*"


def test_no_hardcoded_datasource_uids(dashboard_data: dict):
    """Verifies that no panel or target contains a hardcoded datasource UID, preserving portability."""
    panels = dashboard_data.get("panels", [])

    def check_datasource(ds: object, location: str):
        if ds is None:
            return
        if isinstance(ds, dict):
            uid = ds.get("uid")
            if uid is not None and uid not in ("${datasource}", "$datasource", "-- Grafana --"):
                pytest.fail(f"Hardcoded datasource UID '{uid}' found in {location}")
        elif isinstance(ds, str):
            if ds not in ("${datasource}", "$datasource", "-- Grafana --"):
                pytest.fail(f"Hardcoded datasource string '{ds}' found in {location}")

    for panel in panels:
        title = panel.get("title", f"Panel {panel.get('id')}")
        if panel.get("type") != "row":
            check_datasource(panel.get("datasource"), f"panel '{title}'")
            for target in panel.get("targets", []):
                check_datasource(target.get("datasource"), f"target {target.get('refId')} in panel '{title}'")


def test_summary_stat_panels_exist(dashboard_data: dict):
    """Verifies that the Stat / Summary row contains Total Spans, Total Runs, Error Rate %, Avg Duration, P95 Duration."""
    panels = dashboard_data.get("panels", [])
    panel_titles = {p.get("title"): p for p in panels}

    expected_stats = [
        "Total Spans",
        "Total Runs",
        "Error Rate %",
        "Avg Duration",
        "P95 Duration",
    ]

    for expected in expected_stats:
        assert expected in panel_titles, f"Missing stat panel '{expected}'"
        panel = panel_titles[expected]
        assert panel.get("type") == "stat", f"Panel '{expected}' must have type 'stat'"
        targets = panel.get("targets", [])
        assert len(targets) > 0, f"Panel '{expected}' must have at least one target query"
        assert targets[0].get("queryType") == "traceql", f"Panel '{expected}' queryType must be 'traceql'"


def test_node_and_agent_latency_panels_and_traceql(dashboard_data: dict):
    """Verifies that Node & Agent Execution Latency panels exist with TraceQL query { span.gen_ai.agent.name != "" || span.agentloupe.node.name != "" }."""
    panels = dashboard_data.get("panels", [])
    found = False

    for panel in panels:
        if "Node & Agent Execution Latency" in panel.get("title", ""):
            targets = panel.get("targets", [])
            for target in targets:
                query = target.get("query", "")
                if 'span.gen_ai.agent.name != ""' in query and 'span.agentloupe.node.name != ""' in query:
                    found = True
                    break

    assert found, "Missing Node & Agent Execution Latency panel with required TraceQL query"


def test_decision_rationale_explorer_panel(dashboard_data: dict):
    """Verifies Decision Rationale Explorer table panel displaying conditional edge decisions, surfacing reason, rationale, route chosen, confidence, and timestamp."""
    panels = dashboard_data.get("panels", [])
    rationale_panel = None

    for panel in panels:
        if panel.get("title") == "Decision Rationale Explorer" and panel.get("type") == "table":
            rationale_panel = panel
            break

    assert rationale_panel is not None, "Missing 'Decision Rationale Explorer' table panel"
    assert rationale_panel.get("type") == "table", "Decision Rationale Explorer must be a table panel"

    # Verify query targets decision reason / rationale
    targets = rationale_panel.get("targets", [])
    assert len(targets) > 0
    query = targets[0].get("query", "")
    assert "agentloupe.decision.reason" in query or "agentloupe.decision.rationale" in query

    # Verify column overrides for surfaced attributes
    overrides = rationale_panel.get("fieldConfig", {}).get("overrides", [])
    surfaced_columns = set()
    for override in overrides:
        matcher = override.get("matcher", {})
        if matcher.get("id") == "byName":
            surfaced_columns.add(matcher.get("options"))

    assert "startTime" in surfaced_columns, "Must surface startTime (timestamp)"
    assert "span.agentloupe.decision.selected_edge" in surfaced_columns, "Must surface selected_edge (route chosen)"
    assert (
        "span.agentloupe.decision.reason" in surfaced_columns
        or "span.agentloupe.decision.rationale" in surfaced_columns
    ), "Must surface decision reason or rationale"
    assert "span.agentloupe.decision.confidence" in surfaced_columns, "Must surface confidence"


def test_error_and_anomaly_tracking_panel(dashboard_data: dict):
    """Verifies Error & Anomaly Tracking panel tracking failed spans ({ status = error }) and exceptions over time."""
    panels = dashboard_data.get("panels", [])
    found = False

    for panel in panels:
        if "Error & Anomaly Tracking" in panel.get("title", "") or "Failed Spans" in panel.get("title", ""):
            targets = panel.get("targets", [])
            for target in targets:
                query = target.get("query", "")
                if "status = error" in query:
                    found = True
                    break

    assert found, "Missing Error & Anomaly Tracking panel with { status = error } TraceQL query"


def test_mcp_tool_call_latency_breakdown_panel(dashboard_data: dict):
    """Verifies MCP Tool Call Latency Breakdown isolating MCP tools ({ span.gen_ai.system = "mcp" || span.execute_tool != "" || span.agentloupe.tool.name != "" }) with duration metrics."""
    panels = dashboard_data.get("panels", [])
    found = False

    for panel in panels:
        if "MCP Tool" in panel.get("title", ""):
            targets = panel.get("targets", [])
            for target in targets:
                query = target.get("query", "")
                if (
                    'span.gen_ai.system = "mcp"' in query
                    or 'span.execute_tool != ""' in query
                    or 'span.agentloupe.tool.name != ""' in query
                ):
                    found = True
                    break

    assert found, "Missing MCP Tool Call Latency Breakdown panel with required TraceQL query"


def test_token_and_cost_utilization_panels(dashboard_data: dict):
    """Verifies Token & Cost Utilization panels displaying prompt vs completion tokens (gen_ai.usage.input_tokens, gen_ai.usage.output_tokens)."""
    panels = dashboard_data.get("panels", [])
    found = False

    for panel in panels:
        if "Token" in panel.get("title", ""):
            targets = panel.get("targets", [])
            for target in targets:
                query = target.get("query", "")
                if "gen_ai.usage.input_tokens" in query and "gen_ai.usage.output_tokens" in query:
                    found = True
                    break

    assert found, "Missing Token Utilization panel with prompt vs completion tokens TraceQL query"


def test_panel_grid_and_id_integrity(dashboard_data: dict):
    """Verifies that all panel IDs are unique and grid positions fit within Grafana's 24-column grid."""
    panels = dashboard_data.get("panels", [])
    panel_ids = set()

    for panel in panels:
        pid = panel.get("id")
        assert pid is not None, "Panel must have an id"
        assert pid not in panel_ids, f"Duplicate panel id {pid} found"
        panel_ids.add(pid)

        grid = panel.get("gridPos", {})
        assert grid.get("w", 0) <= 24, f"Panel {pid} width ({grid.get('w')}) exceeds 24 columns"
        assert grid.get("w", 0) > 0, f"Panel {pid} width must be positive"
        assert grid.get("h", 0) > 0, f"Panel {pid} height must be positive"
        assert grid.get("x", 0) >= 0, f"Panel {pid} x position must be >= 0"
        assert grid.get("y", 0) >= 0, f"Panel {pid} y position must be >= 0"


def test_traceql_queries_well_formed(dashboard_data: dict):
    """Verifies that all TraceQL queries have balanced brackets and valid TraceQL block syntax."""
    panels = dashboard_data.get("panels", [])

    for panel in panels:
        for target in panel.get("targets", []):
            if target.get("queryType") == "traceql":
                query = target.get("query", "").strip()
                assert query.startswith("{") and query.endswith("}"), (
                    f"TraceQL query '{query}' in panel {panel.get('id')} must start with '{{' and end with '}}'"
                )
                assert query.count("{") == query.count("}"), (
                    f"TraceQL query '{query}' in panel {panel.get('id')} has unbalanced braces"
                )


def test_readme_documentation_complete():
    """Verifies that integrations/grafana/README.md exists and documents import steps, prerequisites, variables, and TraceQL queries."""
    assert README_PATH.exists(), f"README.md missing at {README_PATH}"
    content = README_PATH.read_text(encoding="utf-8")

    # Key topics documented
    assert "Grafana 10+" in content or "schemaVersion" in content
    assert "Tempo" in content
    assert "TraceQL" in content
    assert "agentloupe-dashboard.json" in content
    assert "Import" in content
    assert "$datasource" in content
    assert "$service_name" in content
    assert "$run_id" in content
    assert "$agent_name" in content
    assert "Decision Rationale Explorer" in content
    assert "MCP Tool Call Latency Breakdown" in content
    assert "agentloupeexporter" in content or "v0.9.1" in content
    assert "agentloupereceiver" in content or "v0.9.2" in content
