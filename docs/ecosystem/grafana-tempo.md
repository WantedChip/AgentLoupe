# Import the Grafana Starter Dashboard & TraceQL Guide

**Integration:** Grafana Starter Dashboard Template  
**File:** `integrations/grafana/agentloupe-dashboard.json`  
**Phase:** v0.9.3 Ecosystem Connectors & Hardening  
**Target:** Grafana 10.0+ (`schemaVersion: 38`), Grafana Tempo 2.0+ (TraceQL)  
**Audience:** Observability engineers, SREs, and AI developers monitoring multi-agent pipelines in Grafana.

---

## 1. Overview

The **AgentLoupe Starter Dashboard** transforms raw OpenTelemetry agent traces forwarded into **Grafana Tempo** into an executive and diagnostic command center. 

Instead of generic HTTP latency graphs, the dashboard visualizes the domain-specific semantics of multi-agent LLM systems:
- Execution latencies by agent and pipeline node.
- Conditional edge routing rationale (why an agent chose route A over route B).
- Model Context Protocol (MCP) tool call execution times.
- Prompt vs. completion token volume over time.
- Unhandled agent loop exceptions and error distributions.

```mermaid
flowchart LR
    Spans["Agent Spans<br/>(OTel GenAI + AgentLoupe SemConv)"] --> Ingestion["Forwarded via<br/>agentloupeexporter or receiver"]
    Ingestion --> Tempo[("Grafana Tempo<br/>(TraceQL Engine)")]
    Tempo --> Dash["AgentLoupe Grafana Dashboard<br/>(agentloupe-dashboard.json)"]
    
    subgraph DashboardPanels["Dashboard Panels"]
        P1["Node & Agent Latency (Bar Chart)"]
        P2["Decision Rationale Explorer (Table)"]
        P3["MCP Tool Call Latency (Timeline)"]
        P4["Token & Cost Utilization (Time Series)"]
    end
    Dash --> DashboardPanels
```

---

## 2. Zero-Runtime Coupling & Dynamic Datasources

The dashboard is 100% decoupled from the AgentLoupe runtime:
- **No hardcoded datasource UIDs:** Uses the dynamic datasource template variable `$datasource` (`type: "datasource"`, `query: "tempo"`). It can be imported into any Grafana instance without editing JSON.
- **Multi-dimensional filtering:** Provides interactive dropdowns for `$service_name`, `$run_id`, and `$agent_name`.
- **Zero bespoke plugins:** Relies entirely on core Grafana panels (Bar Chart, Time Series, Stat, Table) and standard Tempo TraceQL.

---

## 3. Step-by-Step Import Instructions

### Option A: Import via the Grafana Web UI (Recommended)

1. Open Grafana in your web browser (e.g. `http://localhost:3000`).
2. Navigate to **Dashboards** in the left navigation sidebar.
3. In the top-right corner, click **New** $\rightarrow$ **Import**.
4. Click **Upload dashboard JSON file** and select:
   ```
   integrations/grafana/agentloupe-dashboard.json
   ```
   *(Alternatively, copy and paste the raw text of the file into the JSON text area.)*
5. In the **Datasource** dropdown, select your configured **Grafana Tempo** datasource.
6. Click **Import**. The dashboard will load immediately with your telemetry.

---

### Option B: Automated Provisioning (Docker / Kubernetes / IaC)

To deploy the dashboard automatically as part of your infrastructure setup:

1. Copy `integrations/grafana/agentloupe-dashboard.json` into your Grafana provisioning directory:
   ```bash
   mkdir -p /etc/grafana/provisioning/dashboards/agentloupe
   cp integrations/grafana/agentloupe-dashboard.json /etc/grafana/provisioning/dashboards/agentloupe/
   ```

2. Register the dashboard provider in `/etc/grafana/provisioning/dashboards/agentloupe.yaml`:
   ```yaml
   apiVersion: 1

   providers:
     - name: "AgentLoupe Dashboards"
       orgId: 1
       folder: "AI & Agents"
       type: file
       disableDeletion: false
       updateIntervalSeconds: 15
       allowUiUpdates: true
       options:
         path: /etc/grafana/provisioning/dashboards/agentloupe
   ```

3. Restart or reload Grafana. The dashboard will automatically appear under the **AI & Agents** folder.

---

## 4. Panel Suite & TraceQL Reference

The dashboard organizes multi-agent observability into 6 focused rows:

### 1. Stat Summary Row
Provides high-level KPIs across the selected time range and filtered runs:
- **Total Spans:** Count of all captured spans.
- **Total Runs:** Distinct count of agent workflow executions (`span.agentloupe.run_id`).
- **Error Rate %:** Percentage of spans with `status = error` (color-coded: green $< 1\%$, yellow $< 5\%$, red $\ge 5\%$).
- **Avg Duration & P95 Duration:** Overall end-to-end latency benchmarks.

### 2. Node & Agent Execution Latency
Visualizes execution duration across pipeline steps and agents to identify bottlenecks:
- **TraceQL Query:**
  ```traceql
  { span.gen_ai.agent.name != "" || span.agentloupe.node.name != "" }
  ```
- **Visualizations:** Horizontal Bar Chart comparing average latency by component; timeline view highlighting long-running LLM inferences.

### 3. Decision Rationale Explorer
Surfaces the internal reasoning of router nodes and conditional edges:
- **Table Columns:** Start Time, Node Name, Selected Edge (`span.agentloupe.decision.selected_edge`), Reason (`span.agentloupe.decision.reason`), Rationale (`span.agentloupe.decision.rationale`), Confidence % (`span.agentloupe.decision.confidence`), Duration, and Run ID.
- **Deep Links:** Click any row to jump directly into Tempo's full trace waterfall view for that execution.

### 4. Error & Anomaly Tracking
Isolates agent failures, infinite loop breaks, and tool crashes:
- **TraceQL Query:**
  ```traceql
  { status = error }
  ```
- **Visualizations:** Time series error frequency bar chart and tabular error log displaying exception messages (`events.exception.message`) and stack traces.

### 5. MCP Tool Call Latency Breakdown
Isolates Model Context Protocol (MCP) tools and agent function calls:
- **TraceQL Query:**
  ```traceql
  { span.gen_ai.system = "mcp" || span.execute_tool != "" || span.agentloupe.tool.name != "" }
  ```
- **Visualizations:** Duration breakdown per tool name (e.g. `web_search`, `read_file`, `sql_query`) to identify slow external APIs.

### 6. Token & Cost Utilization
Tracks language model token consumption:
- **Metrics Tracked:** Input/Prompt Tokens (`span.gen_ai.usage.input_tokens`) vs. Output/Completion Tokens (`span.gen_ai.usage.output_tokens`).
- **Visualizations:** Stacked bar chart over time and model breakdown (e.g. `gpt-4o`, `claude-3-5-sonnet`, `llama-3.1-70b`).

---

## 5. TraceQL Cheatsheet for Ad-Hoc Exploration

Use these queries in Grafana Tempo's **Explore** tab to investigate specific trace behaviors:

```traceql
# Find all traces where an agent routed to a human escalation node
{ span.agentloupe.decision.selected_edge = "human_review" }

# Find low-confidence routing decisions (< 75%)
{ span.agentloupe.decision.confidence < 0.75 }

# Find MCP tool executions taking longer than 2 seconds
{ span.gen_ai.system = "mcp" && duration > 2s }

# Find LLM-as-judge evaluations that resulted in a FAIL verdict
{ span.name = "gen_ai.evaluation" && span.gen_ai.evaluation.label = "FAIL" }

# Find traces for a specific run ID
{ span.agentloupe.run_id = "run-20261110-abc123" }
```
