# AgentLoupe Documentation

> **Zero-infra, OpenTelemetry-native local debugger for multi-agent LLM pipelines.**

Welcome to the official documentation for **AgentLoupe**. AgentLoupe is a local-first observability and debugging tool designed specifically for developers building multi-agent AI pipelines with **LangGraph**, **PydanticAI**, **CrewAI**, or any framework emitting standard OpenTelemetry spans.

---

## Why AgentLoupe?

Multi-agent pipelines fail differently than traditional microservices. When an autonomous pipeline misbehaves, debugging via flat terminal logs is notoriously painful:

- **Invisible Routing:** Which conditional edge did the router choose, and *why* did it choose it?
- **Opaque State Transitions:** How did agent scratchpads and memory evolve across 15 iterative ReAct loops?
- **Fragmented Tool Invocations:** Did the tool fail due to bad arguments, a network timeout, or Model Context Protocol (MCP) negotiation?
- **Heavyweight Infrastructure:** Why should debugging a local Python script require running Docker containers, Postgres, ClickHouse, or signing up for a cloud SaaS?

AgentLoupe solves this with a **zero-infrastructure, local-first** architecture:
```bash
pip install agentloupe
```
Run your pipeline as normal. Telemetry is persisted locally in `.agentloupe/traces.db` via SQLite (WAL mode). An auto-terminating background server opens a browser tab with a rich interactive timeline, an auto-layout DAG execution graph, state inspectors, and token cost tracking.

---

## Key Capabilities

```mermaid
flowchart TD
    subgraph MultiAgentPipeline["Multi-Agent Application"]
        LG["LangGraph"]
        PAI["PydanticAI"]
        CRW["CrewAI"]
        MCP["Model Context Protocol (MCP)"]
    end

    subgraph AgentLoupeEngine["AgentLoupe Core (Zero-Infra)"]
        Handler["OTel Instrumentation & Adapters"]
        Storage[("SQLite WAL Store<br/>.agentloupe/traces.db")]
        Analysis["Welford Anomaly Detection<br/>& Myers Diff Engine"]
        Server["Lazy FastAPI Daemon<br/>(30m auto-shutdown)"]
    end

    subgraph ObservabilitySurfaces["Observability Surfaces"]
        UI["Web UI (:8000)<br/>Timeline + React Flow DAG"]
        VSCode["VS Code Extension<br/>Gutter Icons & Sidebar Graph"]
        CI["CI Regression Engine<br/>Pytest & GitHub Action"]
        Collector["OTel Collector<br/>Exporter & Receiver"]
        Grafana["Grafana Tempo<br/>TraceQL Dashboard"]
    end

    MultiAgentPipeline -->|OTel Spans & Events| Handler
    Handler --> Storage
    Storage --> Analysis
    Storage --> Server
    Server --> UI
    Server --> VSCode
    Server --> CI
    Server --> Collector
    Collector --> Grafana
```

- **OpenTelemetry-Native:** Strict adherence to OpenTelemetry GenAI semantic conventions (`gen_ai.*`, v1.42.0+) with clean namespaced extensions (`agentloupe.*`).
- **Decision Rationale Capture:** Records the LLM's internal thinking, justifications, and confidence scores directly on conditional routing edges.
- **Model Context Protocol (MCP) Tracing:** Injects W3C `traceparent` headers into MCP JSON-RPC messages, nesting remote tool executions cleanly beneath calling agent nodes.
- **Interactive Web UI:** Hierarchical Chrome DevTools-style timeline waterfall, React Flow DAG with automated ELKjs layout, ReAct loop collapsing (`x14`), and a persistent State Inspector.
- **Time-Travel Replay & State Forking:** Export self-contained `.loupe.json` run bundles, diff execution trees with the Myers Diff algorithm, and fork runs at checkpoints with modified state.
- **Continuous Integration (CI):** Built-in CLI commands (`agentloupe ci compare`) and a bundled `pytest` plugin (`@pytest.mark.agentloupe_baseline`) to block behavioural and rationale regressions before merge.
- **Ecosystem Connectors:** Custom Go OpenTelemetry Collector components (`agentloupeexporter`, `agentloupereceiver`), Grafana Tempo starter dashboard, and a pluggable LLM-as-Judge scoring hook.
- **100% Air-Gapped & Local:** Zero analytics, zero usage telemetry, zero cloud phone-home, and automated client-side PII/credential redaction.

---

## Documentation Structure (Diátaxis)

Our documentation is organized following the **Diátaxis framework**, dividing content into four distinct modes to support you at every stage:

<div class="grid cards" markdown>

-   :material-school: **[Tutorials](getting-started.md)**

    ---

    **Learning-oriented.** Step-by-step guidance holding your hand from zero installation to viewing your first multi-agent trace across LangGraph, PydanticAI, and CrewAI.

    [:octicons-arrow-right-24: Get Started](getting-started.md)

-   :material-wrench: **[How-to Guides](integrations/framework-integration-guide.md)**

    ---

    **Task-oriented.** Practical recipes for integrating custom agent frameworks, configuring CI regression testing, setting up Grafana dashboards, and running LLM-as-judge evaluations.

    [:octicons-arrow-right-24: Browse Guides](integrations/framework-integration-guide.md)

-   :material-lightbulb: **[Concepts](concepts.md)**

    ---

    **Understanding-oriented.** In-depth explanations of OpenTelemetry span models, dynamic DAG derivation, decision rationale capture, MCP propagation, and zero-infra guarantees.

    [:octicons-arrow-right-24: Understand Architecture](concepts.md)

-   :material-book-open: **[Reference](cli-reference.md)**

    ---

    **Information-oriented.** Exhaustive, authoritative technical specifications covering all CLI commands, Python SDK exports, REST/WebSocket APIs, and OpenTelemetry span attributes.

    [:octicons-arrow-right-24: View Reference](cli-reference.md)

</div>

---

## 60-Second Quickstart

Install AgentLoupe into your Python environment:

=== "uv (Recommended)"
    ```bash
    uv add agentloupe
    ```

=== "pip"
    ```bash
    pip install agentloupe
    ```

Instrument your agent in three lines of code:

=== "LangGraph"
    ```python
    from agentloupe.integrations.langgraph import instrument

    # Instrument your compiled StateGraph
    app = workflow.compile()
    instrument(app)

    # Run as normal — AgentLoupe captures telemetry and opens the UI
    app.invoke({"messages": [("user", "Analyze Q3 revenue report")]})
    ```

=== "PydanticAI"
    ```python
    from agentloupe.integrations.pydantic_ai import instrument_pydantic_ai
    from pydantic_ai import Agent

    instrument_pydantic_ai()

    agent = Agent("openai:gpt-4o-mini")
    result = agent.run_sync("Summarize current server health.")
    ```

=== "CrewAI"
    ```python
    from examples.crewai_example.adapter import CrewAILoupeAdapter
    from crewai import Crew

    # Attach the AgentLoupe SpanProcessor adapter
    CrewAILoupeAdapter.attach()

    crew = Crew(agents=[researcher, writer], tasks=[research_task, write_task])
    crew.kickoff()
    ```

Open your browser to **`http://localhost:8000`** to inspect the live execution graph, timeline waterfall, decision rationales, and token costs.
