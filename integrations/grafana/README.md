# Grafana Starter Dashboard for AgentLoupe

This directory provides a portable, zero-code **Grafana starter dashboard** (`agentloupe-dashboard.json`) designed to visualize OpenTelemetry traces captured from multi-agent LLM pipelines (LangGraph, PydanticAI, CrewAI, MCP).

The dashboard targets **Grafana Tempo** using **TraceQL** expressions, turning standard GenAI and AgentLoupe span attributes into rich panels for node latencies, conditional edge decision rationales, error and anomaly tracking, Model Context Protocol (MCP) tool execution, and token utilization.

---

## Architecture: Zero Runtime Coupling

The dashboard is shipped purely as a JSON template. AgentLoupe has **zero runtime coupling** with Grafana:
- AgentLoupe code never connects to Grafana APIs.
- Grafana requires no custom plugins or extensions beyond the standard Tempo datasource.
- The dashboard is built around a dynamic datasource template variable (`$datasource`) rather than hardcoded datasource UIDs, allowing it to import seamlessly into any Grafana instance.

```mermaid
flowchart LR
    subgraph Local["Developer Workstation"]
        Agent["Multi-Agent Pipeline<br/>(LangGraph / PydanticAI)"]
        LocalAL["AgentLoupe Local Server<br/>(:8000)"]
        Agent -->|OTel Traces| LocalAL
    end

    subgraph Collector["OTel Collector Pipeline"]
        direction TB
        Receiver["agentloupereceiver<br/>(v0.9.2 Scraper)"]
        Exporter["agentloupeexporter<br/>(v0.9.1 Tap)"]
    end

    subgraph Observability["Central Observability Stack"]
        Tempo[("Grafana Tempo<br/>(TraceQL Engine)")]
        Grafana["Grafana 10+<br/>(AgentLoupe Dashboard)"]
    end

    LocalAL -->|Pull /api/spans| Receiver
    Receiver -->|OTLP Traces| Tempo
    Agent -.->|OTLP Traces| Exporter
    Exporter -.->|Tee to AgentLoupe| LocalAL
    Exporter -.->|Forward upstream| Tempo
    Tempo -->|TraceQL Queries| Grafana
```

---

## Prerequisites

1. **Grafana**: Version **10.0+** (dashboard uses `schemaVersion: 38`).
2. **Tempo Datasource**: Grafana Tempo 2.0+ datasource configured in Grafana with **TraceQL** enabled.
3. **Telemetry Pipeline**: Agent traces forwarded to Tempo via either:
   - **v0.9.1 Exporter (`agentloupeexporter`)**: Tees traces from your upstream OpenTelemetry Collector into local AgentLoupe while shipping to Tempo.
   - **v0.9.2 Receiver (`agentloupereceiver`)**: Scrapes traces from local AgentLoupe SQLite storage (`/api/spans`) and forwards them into Tempo.

---

## How to Import the Dashboard

### Option A: Import via Grafana Web UI (Recommended)

1. Open your Grafana instance in a browser (`http://localhost:3000`).
2. Navigate to **Dashboards** in the left sidebar.
3. Click **New** (top right) $\rightarrow$ **Import**.
4. Click **Upload dashboard JSON file** and select `agentloupe-dashboard.json` (or paste the contents of `agentloupe-dashboard.json` into the text area).
5. Click **Load**.
6. On the configuration screen:
   - Verify or change the **Dashboard Name** and **Folder**.
   - Select your configured **Tempo** datasource from the **Datasource** dropdown.
7. Click **Import**. The dashboard will load immediately with your pipeline traces.

### Option B: Automated Provisioning (Grafana Provisioning)

If you manage Grafana configuration via infrastructure-as-code or Docker Compose, provision the dashboard automatically:

1. Copy `agentloupe-dashboard.json` into your Grafana provisioning directory:
   ```bash
   mkdir -p /etc/grafana/provisioning/dashboards/agentloupe
   cp integrations/grafana/agentloupe-dashboard.json /etc/grafana/provisioning/dashboards/agentloupe/
   ```

2. Create a dashboard provider definition in `/etc/grafana/provisioning/dashboards/agentloupe.yaml`:
   ```yaml
   apiVersion: 1

   providers:
     - name: "AgentLoupe Dashboards"
       orgId: 1
       folder: "AI & Agents"
       type: file
       disableDeletion: false
       updateIntervalSeconds: 10
       allowUiUpdates: true
       options:
         path: /etc/grafana/provisioning/dashboards/agentloupe
   ```

3. Restart or reload Grafana. The dashboard will appear under the **AI & Agents** folder.

---

## Template Variables Reference

The dashboard provides dynamic template variables for multi-dimensional filtering across services, runs, and agents:

| Variable | Type | Query / Definition | Purpose |
| :--- | :--- | :--- | :--- |
| `$datasource` | `datasource` | `tempo` | Dynamic datasource selector. Switch between staging/prod Tempo clusters without editing panels. |
| `$service_name` | `query` | `resource.service.name` | Filters traces by service name (e.g. `customer-support-agent`, `code-reviewer`). Supports multi-select and "All". |
| `$run_id` | `query` | `span.agentloupe.run_id` | Filters traces by AgentLoupe execution run ID. Supports single or multi-run comparisons. |
| `$agent_name` | `query` | `span.gen_ai.agent.name` | Filters panels by specific agent or pipeline node identities. |

---

## Panels & TraceQL Queries

### 1. Summary & KPI Overview (Stat Row)

| Panel Title | Visualization | TraceQL Query | Description |
| :--- | :--- | :--- | :--- |
| **Total Spans** | Stat | `{ status = ok \|\| status = error \|\| status = unset }` | Total number of execution spans captured across all runs in the time range. |
| **Total Runs** | Stat | `{ span.agentloupe.run_id != "" }` | Distinct count of agent execution runs / pipeline workflows. |
| **Error Rate %** | Stat | `{ status = error }` | Ratio of failed spans to total spans with color thresholds (0% green, 1% yellow, >5% red). |
| **Avg Duration** | Stat | `{ duration >= 0s }` | Average execution latency across all agent and node spans. |
| **P95 Duration** | Stat | `{ duration >= 0s }` | 95th percentile execution latency across all agent and node spans. |

### 2. Node & Agent Execution Latency

- **TraceQL Expression**:
  ```traceql
  { span.gen_ai.agent.name != "" || span.agentloupe.node.name != "" }
  ```
- **Panels**:
  - **Node & Agent Execution Latency (Horizontal Bar Chart)**: Compares average and maximum execution times for each agent node (e.g., `router`, `researcher`, `synthesizer`, `evaluator`).
  - **Node & Agent Latency Over Time (Time Series)**: Plots duration trends over time, highlighting performance degradation or spikes during agent loops.

### 3. Decision Rationale Explorer

- **TraceQL Expression**:
  ```traceql
  { span.agentloupe.decision.reason != "" || span.agentloupe.decision.rationale != "" }
  ```
- **Panel**: **Decision Rationale Explorer (Interactive Table)**:
  - Displays conditional routing decisions made at pipeline graph edges.
  - Surfaced columns:
    - `startTime`: Exact decision timestamp.
    - `name` / `span.agentloupe.node.name`: Node or agent component.
    - `span.agentloupe.decision.selected_edge`: Target branch or route chosen.
    - `span.agentloupe.decision.reason` / `span.agentloupe.decision.rationale`: Explanation or natural-language reasoning extracted from model outputs.
    - `span.agentloupe.decision.confidence`: Confidence percentage (with color gradients: green $\ge 85\%$, yellow $60-85\%$, red $< 60\%$).
    - `duration`: Decision latency.
    - `span.agentloupe.run_id`: Execution run identifier.
    - `traceID`: Trace identifier with a **one-click deep link** directly into Grafana Tempo's trace inspector.

### 4. Error & Anomaly Tracking

- **TraceQL Expression**:
  ```traceql
  { status = error }
  ```
- **Panels**:
  - **Error & Anomaly Tracking (Stacked Bar Time Series)**: Visualizes span error volume and unhandled exceptions over time.
  - **Failed Spans & Root Cause Explorer (Table)**: Lists failing spans with error statuses, exception messages (`events.exception.message`), durations, and clickable Tempo trace links.

### 5. MCP Tool Call Latency Breakdown

- **TraceQL Expression**:
  ```traceql
  { span.gen_ai.system = "mcp" || span.execute_tool != "" || span.agentloupe.tool.name != "" }
  ```
- **Panels**:
  - **MCP Tool Call Latency Breakdown (Horizontal Bar Chart)**: Ranks tool invocations by latency, identifying slow external MCP tools (e.g. database lookups, web searches, file system I/O).
  - **MCP Tool Invocations & Arguments (Table)**: Detailed log of tool calls, MCP server identities (`span.agentloupe.mcp.server`), tool names (`span.gen_ai.tool.name`), execution durations, and trace IDs.

### 6. Token & Cost Utilization

- **TraceQL Expression**:
  ```traceql
  { span.gen_ai.usage.input_tokens > 0 || span.gen_ai.usage.output_tokens > 0 }
  ```
- **Panels**:
  - **Prompt vs Completion Tokens Over Time (Time Series)**: Stacked bar chart tracking input prompt tokens versus output completion tokens across agent steps.
  - **Token Utilization by Model (Horizontal Bar Chart)**: Total token consumption grouped by underlying LLM model (e.g. `gpt-4o`, `claude-3-5-sonnet`, `gemini-1.5-pro`).

---

## How AgentLoupe Spans Populate the Dashboard

AgentLoupe instruments agent pipelines using standard OpenTelemetry GenAI semantic conventions and `agentloupe.*` extensions. When forwarded to Tempo:

| TraceQL Field | Source in AgentLoupe | Example Value |
| :--- | :--- | :--- |
| `resource.service.name` | `OTEL_SERVICE_NAME` or TracerProvider Resource | `"customer-service-agent"` |
| `span.agentloupe.run_id` | `AGENTLOUPE_RUN_ID` attribute | `"run_9f8e7d6c5b4a"` |
| `span.gen_ai.agent.name` | `GEN_AI_AGENT_NAME` / LangGraph node | `"researcher"` |
| `span.agentloupe.node.name` | `AGENTLOUPE_NODE_NAME` | `"evaluate_conditions"` |
| `span.agentloupe.decision.reason` | `AGENTLOUPE_DECISION_REASON` | `"Query requires real-time stock price lookup"` |
| `span.agentloupe.decision.selected_edge` | `AGENTLOUPE_DECISION_SELECTED_EDGE` | `"fetch_market_data"` |
| `span.agentloupe.decision.confidence` | `AGENTLOUPE_DECISION_CONFIDENCE` | `0.94` |
| `span.gen_ai.system` | `GEN_AI_SYSTEM` | `"mcp"`, `"openai"`, `"anthropic"` |
| `span.gen_ai.tool.name` | `GEN_AI_TOOL_NAME` | `"get_weather"`, `"execute_query"` |
| `span.gen_ai.usage.input_tokens` | `GEN_AI_USAGE_INPUT_TOKENS` | `1420` |
| `span.gen_ai.usage.output_tokens` | `GEN_AI_USAGE_OUTPUT_TOKENS` | `380` |

---

## Verification & Testing

To verify the dashboard JSON schema, templating variables, and TraceQL queries locally:

```bash
uv run pytest tests/test_grafana_dashboard.py
```
