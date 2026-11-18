# AgentLoupe

> **A zero-infra, OpenTelemetry-native local debugger for multi-agent LLM pipelines.**

AgentLoupe is a local-first observability and debugging tool designed for developers building multi-agent AI pipelines with **LangGraph**, **PydanticAI**, **CrewAI**, or any framework emitting standard OpenTelemetry spans. `pip install`, add one decorator or adapter, and a browser tab opens showing exactly what your agents did and *why*. No Docker, no external databases, no signup, and zero cloud lock-in.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Status: v1.0.4](https://img.shields.io/badge/status-v1.0.4--ready-brightgreen.svg)](#status)
[![OpenTelemetry](https://img.shields.io/badge/built%20with-OpenTelemetry-425CC7.svg)](https://opentelemetry.io/)
[![Zero Infra](https://img.shields.io/badge/setup-zero--infra-brightgreen.svg)](#zero-infrastructure-guarantee)
[![Docs](https://img.shields.io/badge/docs-mkdocs--material-blue.svg)](docs/index.md)
[![Security Audited](https://img.shields.io/badge/security-audited-blue.svg)](SECURITY.md)

---

## What is AgentLoupe?

Multi-agent pipelines fail in ways that are hard to diagnose from flat terminal logs alone:
- **Invisible Routing:** Which conditional edge did the router fire, and *why* did it fire?
- **Opaque State Transitions:** How did agent scratchpads and memory evolve across 15 iterative ReAct loops?
- **Fragmented Tool Invocations:** Did the tool fail due to bad arguments, a network timeout, or Model Context Protocol (MCP) negotiation?
- **Infrastructure Overhead:** Why should debugging a local Python script require running Docker Compose stacks with Postgres, Redis, and ClickHouse?

AgentLoupe captures execution as standard OpenTelemetry spans and gives you a live, local timeline, in-editor VS Code gutter indicators, interactive React Flow execution graphs, and automated CI regression testing — with **zero infrastructure to stand up**.

---

## System Architecture

```mermaid
flowchart TD
    subgraph MultiAgentApp["Multi-Agent Applications"]
        LG["LangGraph<br/>(StateGraph & Pregel)"]
        PAI["PydanticAI<br/>(Type-Safe Agents)"]
        CRW["CrewAI<br/>(Hierarchical Crews)"]
        MCP["Model Context Protocol<br/>(MCP Clients & Servers)"]
    end

    subgraph CoreEngine["AgentLoupe Core Engine (Zero-Infra)"]
        Adapter["OpenTelemetry Instrumentation<br/>(OTel GenAI v1.42.0+)"]
        Storage[("Embedded SQLite WAL<br/>.agentloupe/traces.db")]
        Analysis["Welford Anomaly Detection<br/>& Myers Diff Engine"]
        Daemon["Lazy FastAPI Daemon (:8000)<br/>(30m auto-shutdown)"]
    end

    subgraph ObservabilitySurfaces["Observability & Delivery Surfaces"]
        UI["Web UI (:8000)<br/>Timeline Waterfall & React Flow DAG"]
        VSCode["VS Code Extension<br/>Gutter Indicators & Sidebar Webview"]
        CI["CI Regression Engine<br/>Pytest Marker & GitHub Action"]
        Collector["OTel Collector<br/>agentloupeexporter & receiver"]
        Grafana["Grafana Tempo<br/>TraceQL Starter Dashboard"]
    end

    MultiAgentApp -->|OTel Spans & Events| Adapter
    Adapter --> Storage
    Storage --> Analysis
    Storage --> Daemon
    Daemon --> UI
    Daemon --> VSCode
    Daemon --> CI
    Daemon --> Collector
    Collector --> Grafana
```

---

## 60-Second Quickstart

Install AgentLoupe into your virtual environment:

```bash
# Using uv (recommended)
uv add agentloupe

# Using standard pip
pip install agentloupe
```

Instrument your agent in three lines of code:

### LangGraph
```python
from langgraph.graph import StateGraph
from agentloupe.integrations.langgraph import instrument

# Build your workflow as normal
workflow = StateGraph(State)
# ... add nodes and conditional edges ...
app = workflow.compile()

# Instrument with AgentLoupe
instrument(app)

# Execute — telemetry is captured and the UI opens automatically!
app.invoke({"messages": [("user", "Analyze Q3 financial results")]})
```

### PydanticAI
```python
from pydantic_ai import Agent
from agentloupe.integrations.pydantic_ai import instrument_pydantic_ai

# Enable instrumentation
instrument_pydantic_ai()

# Run agent
agent = Agent("openai:gpt-4o-mini")
result = agent.run_sync("What is the current system health?")
```

### CrewAI
```python
from crewai import Crew
from examples.crewai_example.adapter import CrewAILoupeAdapter

# Attach AgentLoupe's OpenTelemetry SpanProcessor adapter
CrewAILoupeAdapter.attach()

# Run crew
crew = Crew(agents=[researcher, writer], tasks=[research_task, write_task])
crew.kickoff()
```

Open your browser to **`http://localhost:8000`** to inspect the live execution graph, timeline waterfall, decision rationales, and token costs.

---

## Key Capabilities

- **Zero-Infrastructure by Default:** Telemetry is written directly to a local, project-scoped SQLite database (`.agentloupe/traces.db`) using Write-Ahead Logging (WAL). An auto-terminating background server manages the UI without background CPU waste.
- **OpenTelemetry-Native:** Adheres strictly to standard OpenTelemetry GenAI semantic conventions (`gen_ai.*`, v1.42.0+) with namespaced extensions (`agentloupe.*`).
- **Decision Rationale Capture ("The Why"):** Extracts and displays the natural-language reasoning and confidence scores behind conditional routing choices.
- **Model Context Protocol (MCP) Tracing:** Injects W3C `traceparent` headers into MCP JSON-RPC metadata (`params._meta`), linking remote tool executions cleanly beneath calling agent nodes.
- **Interactive Browser UI:** Chrome DevTools-style waterfall timeline, hierarchical DAG auto-layout via `@xyflow/react` and `ELKjs`, automatic ReAct loop collapsing (`x14`), and a persistent State Inspector.
- **Time-Travel Replay & State Forking:** Export portable `.loupe.json` run bundles, diff runs with the Myers Diff algorithm, and fork runs at checkpoints with patched state.
- **Continuous Integration (CI):** Built-in CLI commands (`agentloupe ci compare`) and a bundled pytest plugin (`@pytest.mark.agentloupe_baseline`) to detect behavioral and rationale regressions on pull requests.
- **100% Local & Privacy-First:** Pre-storage regex masking of PII and credentials, zero cloud phone-home, zero analytics beacons, and air-gapped readiness. See [SECURITY.md](SECURITY.md).

---

## Ecosystem & Enterprise Integrations

AgentLoupe seamlessly scales from localhost to enterprise teams with centralized OpenTelemetry telemetry pipelines:

1. **Tee Production Traces into Workstations (`agentloupeexporter`):** Custom Go Collector exporter that taps live production traces into local developer machines with a non-blocking drop-and-log failure policy ("Good Citizen Guarantee"). See [Exporter Guide](docs/ecosystem/otel-collector-exporter.md).
2. **Bulk-Export Workstation Traces to Shared Backends (`agentloupereceiver`):** Scrapes local sessions via keyset pagination and pushes them to centralized Grafana Tempo or Jaeger backends. See [Receiver Guide](docs/ecosystem/otel-collector-receiver.md).
3. **Grafana Starter Dashboard & TraceQL:** Pre-built portable dashboard template (`integrations/grafana/agentloupe-dashboard.json`) for Grafana 10+ with custom TraceQL panels for decision rationales and token costs. See [Grafana Guide](docs/ecosystem/grafana-tempo.md).
4. **Pluggable LLM-as-Judge:** Opt-in, off-by-default scoring hook evaluating agent responses using OpenAI, Anthropic, or local Ollama models. See [LLM Judge Guide](docs/ecosystem/llm-judge.md).

---

## Documentation Hub (Diátaxis)

Our comprehensive documentation is published using **MkDocs Material**:

- 🎓 **[Tutorials: Zero to First Trace](docs/getting-started.md)** — Step-by-step onboarding across LangGraph, PydanticAI, and CrewAI.
- 💡 **[Core Concepts & Architecture](docs/concepts.md)** — Deep dive into OTel spans, DAG derivation, decision rationale capture, and replay.
- 📖 **[CLI Command Reference](docs/cli-reference.md)** — Complete options, arguments, exit codes, and environment variables.
- 🔌 **[API Reference](docs/api-reference.md)** — Exhaustive Python SDK, HTTP REST API, and WebSocket streaming reference.
- 🛠️ **[Framework Integration Guide](docs/integrations/framework-integration-guide.md)** — OpenTelemetry contract for adding custom agent frameworks.
- 📊 **[Verified Frameworks Matrix](docs/integrations/verified-frameworks.md)** — Official compatibility matrix for LangGraph, PydanticAI, and CrewAI.
- 🧪 **[CI Baselines Specification](docs/ci-baselines.md)** — Behavioral regression testing with golden `.baseline.json` files.
- 🤝 **[Contributing Guidelines](CONTRIBUTING.md)** — Development environment setup, testing conventions, and pull request workflow.

To browse the documentation locally with live reload:
```bash
uv run mkdocs serve
```

---

## Status

✅ **Phase v1.0 (Stable Public Release) — In Progress:**
- **v1.0.1 Complete:** OpenTelemetry Event & Span Schema Freeze (`schema/agentloupe-otel-v1.schema.json`, stability policy).
- **v1.0.2 Complete:** Framework Integration Interface Specification & Adapter Architecture (`docs/integrations/`).
- **v1.0.3 Complete:** Third Multi-Agent Framework Validation (`examples/crewai-example/`, compatibility matrix, test suite).
- **v1.0.4 Complete:** Documentation Polish & Production Readiness (MkDocs Material, Diátaxis layout, exhaustive CLI/API reference, CONTRIBUTING.md).
- **Next:** v1.0.5 License Audit & Compliance Verification.

---

## License

This project is licensed under the MIT License — see the [LICENSE](LICENSE) file for details.
