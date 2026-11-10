# AgentLoupe

> A zero-infra, OpenTelemetry-native local debugger for multi-agent pipelines.

AgentLoupe is a local-first debugging tool for multi-agent LLM pipelines — starting with LangGraph and PydanticAI, and expanding to any framework that speaks OpenTelemetry. `pip install`, add one decorator, and a browser tab opens showing exactly what your agents did and why. No Docker, no signup, no cloud account.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Status: v0.9.0](https://img.shields.io/badge/status-v0.9.0--complete-brightgreen.svg)](#status)
[![OpenTelemetry](https://img.shields.io/badge/built%20with-OpenTelemetry-425CC7.svg)](https://opentelemetry.io/)
[![Zero Infra](https://img.shields.io/badge/setup-zero--infra-brightgreen.svg)](#what-this-is)
[![Security Policy](https://img.shields.io/badge/security-audited-blue.svg)](SECURITY.md)

---

## What this is

Multi-agent pipelines fail in ways that are hard to see from logs alone — which branch a router took, why it took it, what state looked like at each step, what a tool call actually returned. AgentLoupe captures all of that as standard OpenTelemetry spans and gives you a live, local timeline, in-editor gutter decorations, and interactive execution graphs to step through it — no separate server to run, no infrastructure to stand up.

## Why

Tools like LangGraph Studio and Langfuse already do a lot of this well. LangGraph Studio needs its own desktop app and a running server; Langfuse needs Docker and a database. AgentLoupe aims to be genuinely zero-infra — plus go a level deeper on *why* a pipeline behaved the way it did, not just *what* happened: decision rationale at conditional edges, and Model Context Protocol (MCP) tool calls woven directly into the same timeline as the pipeline that triggered them.

---

## Key Highlights

- **Zero-infra by default** — `pip install agentloupe`, run your agent, and a browser tab opens showing live execution. Telemetry is saved locally in `.agentloupe/traces.db`.
- **OpenTelemetry-native** — Built on standard GenAI semantic conventions (`gen_ai.*`), not a bespoke event schema.
- **Decision-rationale capture** — View *why* a conditional routing edge fired, not just which one was chosen.
- **Model Context Protocol (MCP) tracing** — Trace MCP client/server tool invocations nested cleanly under the calling agent node.
- **In-Editor Experience** — Companion [VS Code Extension](editors/vscode/README.md) with gutter indicators, rich hovers, and an interactive sidebar execution graph.
- **Regression Testing in CI** — Standalone CLI commands and a [GitHub Action](.github/actions/agentloupe-ci) to detect behavioral and rationale regressions on pull requests.
- **100% Local & Air-Gapped** — Zero analytics, zero usage telemetry, and zero phone-home. See [SECURITY.md](SECURITY.md).

---

## Ecosystem & Enterprise Integrations

AgentLoupe scales from a solo developer on localhost to large enterprise teams with centralized OpenTelemetry pipelines. The ecosystem provides two custom OpenTelemetry Collector components, a portable Grafana Tempo starter dashboard, and a pluggable LLM-as-judge scoring hook.

> 📖 **Full Documentation:** Visit the [Ecosystem & Enterprise Integrations Hub](docs/ecosystem/README.md) or walk through the [Demo Script](docs/demo-script.md).

```mermaid
flowchart LR
    subgraph DevWorkstation["Developer Machine"]
        App["Instrumented Agent<br/>(LangGraph / PydanticAI)"] --> LocalLoupe["AgentLoupe (:8000)<br/>FastAPI + SQLite"]
    end

    subgraph Collector["OpenTelemetry Collector"]
        Recv["agentloupereceiver<br/>(Scrape Out)"]
        Exp["agentloupeexporter<br/>(Tee In)"]
    end

    subgraph CentralStack["Team Observability Stack"]
        Tempo[("Grafana Tempo<br/>TraceQL Engine")]
        Grafana["Grafana 10+<br/>Starter Dashboard"]
    end

    %% Pipeline flows
    App -.->|OTLP| Exp
    Exp -->|Drop-and-Log Tee| LocalLoupe
    LocalLoupe -->|Pull /api/spans| Recv
    Recv -->|OTLP gRPC| Tempo
    Tempo --> Grafana
```

### 1. Tee Production Traces into AgentLoupe (`agentloupeexporter`)
Add AgentLoupe to your existing OpenTelemetry Collector to tap live traces into developer workstations **without touching application code**.
- **The Good Citizen Guarantee:** Non-blocking drop-and-log failure policy (`drop_on_failure: true`), bounded memory queues, and strict timeouts ensure the exporter never backpressures production telemetry flowing to Datadog or Tempo.
- **Documentation:** [Add AgentLoupe to an Existing OTel Collector Pipeline](docs/ecosystem/otel-collector-exporter.md)

```yaml
exporters:
  agentloupe:
    endpoint: "http://localhost:8000/v1/traces"
    timeout: 5s
    queue_size: 1000
    drop_on_failure: true

service:
  pipelines:
    traces:
      receivers: [otlp]
      processors: [batch]
      exporters: [otlp/production, agentloupe]
```

### 2. Bulk-Export Workstation Traces to Shared Backends (`agentloupereceiver`)
Centralize local developer debugging runs into your team's Grafana Tempo, Jaeger, or Datadog cluster.
- **Keyset Cursor Scraping & Checkpointing:** Pulls from `GET /api/spans` using deterministic keyset pagination on `(start_time, span_id)`. Persists checkpoints atomically to disk (`cursor_file`) for restart resumption with zero duplicate traces.
- **Documentation:** [Bulk-Export AgentLoupe Sessions to Your Team's Backend](docs/ecosystem/otel-collector-receiver.md)

```yaml
receivers:
  agentloupe:
    endpoint: "http://localhost:8000/api/spans"
    poll_interval: 5s
    batch_size: 100
    cursor_file: ".agentloupe/collector.cursor"

service:
  pipelines:
    traces:
      receivers: [agentloupe]
      processors: [batch]
      exporters: [otlp/tempo]
```

### 3. Grafana Starter Dashboard & TraceQL
Transform agent traces in Grafana Tempo into rich panels for decision rationales, node execution latencies, MCP tool calls, and token costs.
- **Zero Runtime Coupling:** Shipped as a portable template (`integrations/grafana/agentloupe-dashboard.json`) targeting schemaVersion 38+ (Grafana 10+). Uses dynamic datasource templating (`$datasource`) with zero hardcoded UIDs.
- **Documentation:** [Import the Grafana Starter Dashboard & TraceQL Guide](docs/ecosystem/grafana-tempo.md)

### 4. Pluggable LLM-as-Judge Scoring Hook
Evaluate agent outputs, reasoning, and tool calls with automated LLM scoring.
- **Strict Off-by-Default Posture:** Zero outbound network calls on startup. Triggers only on explicit user request via the UI or REST API.
- **Immutable Linked Child Spans:** Persists verdicts as `gen_ai.evaluation` child spans following standard semantic conventions (`gen_ai.evaluation.score`, `rationale`, `model`).
- **Air-Gapped & Offline Ready:** Supports local models (Ollama, vLLM) with automatic secret scrubbing of credentials.
- **Documentation:** [Enable LLM-as-Judge Scoring](docs/ecosystem/llm-judge.md) | [Security Policy](SECURITY.md) | [Threat Model](docs/threat-model.md)

---

## Status

✅ **Phase v0.9 Complete (Ecosystem Connectors & Hardening):**
- Local Python Server & SQLite ingestion (`POST /v1/traces`, `GET /api/spans`, WebSocket streaming).
- Web UI & State Inspector (timeline waterfall, DAG graph, token counter, decision rationale, MCP viewer).
- In-Editor VS Code Extension (gutter icons, rich Markdown hovers, sidebar webview DAG).
- CI Integration (CLI diff, baseline assertions, sticky PR comments).
- OTel Collector Exporter (`agentloupeexporter`) & Receiver (`agentloupereceiver`).
- Grafana 10+ Starter Dashboard (`integrations/grafana/agentloupe-dashboard.json`).
- Pluggable LLM-as-Judge Scoring Hook (`agentloupe.judge`).
- Hardening & Security Audit verified (355 Python tests, 28 Go collector tests, 92 VS Code extension tests, 0 known vulnerabilities via `pip-audit`).

---

## License

This project is licensed under the MIT License — see [LICENSE](LICENSE) for details.
