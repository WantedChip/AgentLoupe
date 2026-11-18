# AgentLoupe Ecosystem & Enterprise Integrations

Connect AgentLoupe with production OpenTelemetry Collectors, centralized backends (Grafana Tempo, Jaeger, Datadog), and pluggable LLM-as-Judge evaluation harnesses.

---

## Architecture Overview

AgentLoupe is designed around **OpenTelemetry-native standards**, allowing it to fit seamlessly into any existing enterprise observability topology. Whether you want to tap live traces from production pipelines into a local debugging view, scrape developer workstation sessions up to a shared team backend, explore multi-agent traces in Grafana Tempo, or evaluate agent reasoning with an LLM judge, the ecosystem provides battle-tested, zero-overhead connectors.

```mermaid
flowchart TB
    subgraph DevWorkstation["Developer Workstation"]
        App["AI Agent Application<br/>(LangGraph / PydanticAI / CrewAI)"]
        LocalLoupe["AgentLoupe Local Server (:8000)<br/>FastAPI + SQLite (.agentloupe/)"]
        VSCode["AgentLoupe VS Code Extension<br/>& Local Webview UI"]
        
        App -->|OTel Traces (Direct)| LocalLoupe
        LocalLoupe <-->|WebSocket & REST| VSCode
    end

    subgraph OTelCollector["Enterprise OpenTelemetry Collector"]
        OTLPRecv["OTLP Receiver (:4317 / :4318)"]
        BatchProc["Batch Processor"]
        
        ExporterComponent["agentloupeexporter<br/>(Tee In — Good Citizen)"]
        ReceiverComponent["agentloupereceiver<br/>(Scrape Out — Keyset Cursor)"]
        
        ProdExporter["Production Exporters<br/>(Datadog, Dynatrace, New Relic)"]
        TempoExporter["OTLP / Tempo Exporter"]
    end

    subgraph TeamObservability["Central Observability Stack"]
        Tempo[("Grafana Tempo<br/>TraceQL Engine")]
        Grafana["Grafana 10+<br/>AgentLoupe Starter Dashboard"]
        Tempo -->|TraceQL Queries| Grafana
    end

    subgraph EvaluationHooks["Pluggable Evaluation Layer"]
        JudgeHook["LLM-as-Judge Hook<br/>(OpenAI / Anthropic / Ollama / vLLM)"]
        LocalLoupe -->|On-Demand Request| JudgeHook
        JudgeHook -->|Immutable Child Span<br/>gen_ai.evaluation| LocalLoupe
    end

    %% Pipeline 1: Tee In
    App -.->|OTLP Telemetry| OTLPRecv
    OTLPRecv --> BatchProc
    BatchProc --> ProdExporter
    BatchProc --> ExporterComponent
    ExporterComponent -->|Drop-and-Log OTLP/HTTP| LocalLoupe

    %% Pipeline 2: Scrape Out
    LocalLoupe -->|GET /api/spans?since_cursor=X| ReceiverComponent
    ReceiverComponent --> BatchProc
    BatchProc --> TempoExporter
    TempoExporter --> Tempo
```

---

## Integration Guides

| Guide | Direction | Capability | Target Audience |
| :--- | :--- | :--- | :--- |
| **[Add AgentLoupe to an Existing OTel Collector Pipeline](./otel-collector-exporter.md)** | Existing Stack $\rightarrow$ AgentLoupe | **`agentloupeexporter`**: Tee production traces into local AgentLoupe without touching application code. | Platform / SRE teams running an OpenTelemetry Collector. |
| **[Bulk-Export AgentLoupe Sessions to Your Team's Backend](./otel-collector-receiver.md)** | AgentLoupe $\rightarrow$ Existing Stack | **`agentloupereceiver`**: Scrape local developer traces to central Grafana Tempo, Jaeger, or Datadog with durable checkpointing. | Engineering teams sharing local agent debugging traces across the organization. |
| **[Import the Grafana Starter Dashboard & TraceQL Guide](./grafana-tempo.md)** | Team Backend $\rightarrow$ Grafana | **`agentloupe-dashboard.json`**: Portable Grafana 10+ starter dashboard for node latencies, decision rationales, errors, and MCP tools. | Observability engineers and dashboard curators. |
| **[Enable LLM-as-Judge Scoring](./llm-judge.md)** | Local Server $\leftrightarrow$ LLM Provider | **`JudgeEvaluator`**: Pluggable evaluation hook scoring agent outputs and saving results as immutable `gen_ai.evaluation` child spans. | AI engineers benchmarking prompt quality and agent reasoning. |

---

## Core Guarantees & Design Principles

### 1. The Good Citizen Guarantee (Zero Backpressure)
Auxiliary local developer tools must never destabilize production infrastructure. When using `agentloupeexporter`, if the local AgentLoupe daemon is offline, stopped, hung, or returning error codes, the exporter logs a warning and drops the batch (`drop_on_failure: true`). It returns `nil` to the Collector pipeline so upstream production telemetry flowing to Datadog, Honeycomb, or Tempo is never blocked, delayed, or degraded.

### 2. Keyset Cursor Pagination & Zero Duplication
When using `agentloupereceiver` to scrape local sessions, traces are queried via deterministic keyset pagination on `(start_time, span_id)`. Checkpoints are stored in memory and optionally persisted to disk (`cursor_file`). When the Collector restarts, it resumes reading from the exact last span processed, ensuring zero duplicate spans and zero missed spans across poll cycles.

### 3. Zero Runtime Coupling
The Grafana dashboard template (`integrations/grafana/agentloupe-dashboard.json`) has zero code dependencies on AgentLoupe. It relies entirely on standard OpenTelemetry semantic conventions (`gen_ai.*`) and AgentLoupe conventions (`agentloupe.*`), querying Grafana Tempo via standard TraceQL. It uses dynamic datasource templating (`$datasource`), requiring no hardcoded datasource UIDs.

### 4. Strict "Off by Default" Security & Privacy Posture
AgentLoupe operates 100% locally with zero analytics, zero usage beacons, and zero telemetry phone-home. Outbound network requests are **never made automatically**. The LLM-as-Judge hook makes external calls only when explicitly initiated on-demand by the user, and can be configured with 100% local, air-gapped models (e.g., Ollama, vLLM). API keys and bearer tokens are automatically scrubbed from error messages, rationales, and span attributes.

For complete security guarantees, threat analysis, and air-gapped deployment guides:
- [Security Policy & Threat Model Guide](../threat-model.md)
- [Comprehensive Threat Model](../threat-model.md)
- [Component Hardening Checklist](../hardening-checklist.md)
