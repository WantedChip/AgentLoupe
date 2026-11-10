# AgentLoupe Ecosystem Demo Script & Walkthrough

**Format:** Screencast with voiceover  
**Target Duration:** 4 minutes 30 seconds  
**Objective:** Demonstrate AgentLoupe's ecosystem integrations end-to-end, showing zero-code OTel Collector teeing, bulk forwarding to Grafana Tempo, the portable starter dashboard, and on-demand LLM-as-judge evaluation.

---

## Technical Prerequisites

Before recording, ensure the following local environment is prepared:
1. **AgentLoupe Server & UI:** Running on `http://localhost:8000` via `uv run agentloupe server`.
2. **VS Code:** Opened with the AgentLoupe extension activated and the Execution Graph webview docked in the sidebar.
3. **OpenTelemetry Collector:** Built with `agentloupeexporter` and `agentloupereceiver` (`./collector/agentloupe-collector.exe`).
4. **Grafana & Tempo:** Running locally (e.g. via Docker Compose on port 3000 and 4317) with Tempo datasource configured.
5. **Sample Agent:** A LangGraph or PydanticAI customer support router with tools (`examples/langgraph/` or similar).

---

## Storyboard & Script

### Scene 1: Introduction & Live In-Editor Telemetry (0:00 – 0:50)

**Visual:**
- Split screen: VS Code on the left showing an agent router file (`support_agent.py`) and AgentLoupe's Execution Graph sidebar; browser on the right showing AgentLoupe's web UI (`http://localhost:8000`).
- The developer runs the agent script in terminal: `python support_agent.py "My refund is delayed"`.
- Live telemetry streams in: green/blue gutter icons appear beside Python functions; the sidebar DAG animates; the browser timeline waterfall expands with the agent execution trace.

**Voiceover:**
> *"AgentLoupe was built to give AI engineers immediate, zero-infrastructure observability into multi-agent systems. You install it with `pip`, run your LangGraph or PydanticAI agent, and get live in-editor gutter decorations, interactive DAG graphs, and full execution timelines with zero cloud accounts or Docker containers.*
>
> *Today, we're looking at what happens when your pipeline grows: how AgentLoupe integrates cleanly into enterprise OpenTelemetry Collectors, team Grafana Tempo backends, and automated LLM-as-judge evaluation."*

---

### Scene 2: Teeing In with `agentloupeexporter` (0:50 – 1:40)

**Visual:**
- Open terminal showing an existing production OpenTelemetry Collector running in a Kubernetes cluster or local daemon.
- Open `collector-config.yaml` in VS Code.
- Highlight the `exporters` section. Paste in the `agentloupe` exporter block:
  ```yaml
  exporters:
    agentloupe:
      endpoint: "http://localhost:8000/v1/traces"
      timeout: 5s
      queue_size: 1000
      drop_on_failure: true
  ```
- Add `agentloupe` to `service.pipelines.traces.exporters`.
- Reload collector config (`kill -SIGHUP` or restart collector).
- Send a trace from an external client through the Collector's `:4318` port.
- Switch to AgentLoupe UI: the trace instantly appears in the timeline without changing a single line of application instrumentation!
- Stop the AgentLoupe server (`Ctrl+C`) and send another trace. Point out the Collector log:
  ```
  WARN agentloupeexporter/exporter.go:74 agentloupe exporter: dropped batch due to connection error
  ```
- Note that the primary production pipeline continues shipping spans to Datadog/Tempo uninterrupted.

**Voiceover:**
> *"First: what if your application is already instrumented and sending OTel traces to an enterprise collector? You don't need to touch your application code.
>
> With `agentloupeexporter`, you simply add six lines of YAML to your Collector config. The collector creates a non-blocking parallel tap, teeing spans straight into your local AgentLoupe instance.
>
> Notice our Good Citizen Guarantee: if AgentLoupe is stopped or slow, the exporter drops the batch and returns `nil`. Your primary production telemetry pipeline never stalls or backpressures."*

---

### Scene 3: Scraping Out with `agentloupereceiver` (1:40 – 2:30)

**Visual:**
- Switch back to `collector-config.yaml`.
- Highlight the `receivers` section and paste the `agentloupe` receiver config:
  ```yaml
  receivers:
    agentloupe:
      endpoint: "http://localhost:8000/api/spans"
      poll_interval: 5s
      batch_size: 100
      cursor_file: ".agentloupe/collector.cursor"
  ```
- Wire it to an exporter targeting the team's central Grafana Tempo backend:
  ```yaml
  service:
    pipelines:
      traces/scrape:
        receivers: [agentloupe]
        processors: [batch]
        exporters: [otlp/tempo]
  ```
- Start the Collector. Terminal shows:
  ```
  INFO agentloupereceiver: scraped and dispatched 36 spans, next_cursor: 1731283200000_s-01
  ```
- Show the generated `.agentloupe/collector.cursor` file in the project folder.
- Restart the collector to show it resumes without re-emitting old spans.

**Voiceover:**
> *"Now let's look at the reverse flow: taking granular debugging sessions captured on developer workstations and centralizing them into your team's shared backend.
>
> The `agentloupereceiver` runs as a puller receiver in the Collector. It polls AgentLoupe's keyset-paginated export API and maps spans into standard OTel traces.
>
> With durable file-based checkpointing, the receiver tracks its exact position on disk. You can restart the collector anytime — it will never duplicate or skip a trace."*

---

### Scene 4: Grafana Starter Dashboard & TraceQL (2:30 – 3:30)

**Visual:**
- Open Grafana (`http://localhost:3000`).
- Go to **Dashboards $\rightarrow$ New $\rightarrow$ Import**.
- Drag and drop `integrations/grafana/agentloupe-dashboard.json`.
- Select the `Tempo` datasource from the dropdown and click **Import**.
- The dashboard immediately populates with data!
- Walk through key panels:
  1. **Node & Agent Latency:** Point out the bar chart comparing router vs tool execution times.
  2. **Decision Rationale Explorer:** Zoom in on a conditional routing decision. Point out the route chosen (`human_escalation`), the reason (`customer sentiment negative`), and confidence score (`0.92`).
  3. **MCP Tool Call Latency:** Point out the tool breakdown for `web_search` and `database_lookup`.
  4. Click a trace ID in the table: Tempo's full trace waterfall opens instantly in Grafana.

**Voiceover:**
> *"Once your agent spans are in Tempo, our portable Grafana starter dashboard brings them to life.
>
> The dashboard requires zero bespoke plugins and zero hardcoded datasource IDs. It uses standard TraceQL to surface what AI engineers actually care about:
>
> In the Decision Rationale Explorer, you can see not just where an agent routed, but the explicit reasoning and confidence score behind that choice. And when an edge case fails, one click takes you straight into Tempo's trace viewer."*

---

### Scene 5: On-Demand LLM-as-Judge Scoring (3:30 – 4:10)

**Visual:**
- Switch back to AgentLoupe UI (`http://localhost:8000`).
- Select an LLM completion span in the State Inspector (`generate_response`).
- Notice the **"Judge"** button in the header action bar.
- Click **"Judge"**. A subtle spinner appears for 600ms.
- A score badge appears: `🟢 0.94 PASS`.
- Expand the Evaluation details card: show the rubric ("Correctness & Conciseness"), the model (`gpt-4o-mini`), and the detailed rationale: *"The response accurately summarized the refund status without hallucinating dates."*
- Click on the timeline waterfall: a child span named `gen_ai.evaluation` has been created beneath the original span.
- Switch to Grafana Tempo TraceQL query: `{ span.name = "gen_ai.evaluation" }`. Show the evaluation span mirrored in Tempo!

**Voiceover:**
> *"Finally, AgentLoupe includes a pluggable LLM-as-judge scoring hook.
>
> True to our philosophy, it is completely off by default — zero network calls until you click 'Judge'. You can use OpenAI, Anthropic, or 100% offline local models with Ollama or vLLM.
>
> Every evaluation is recorded as an immutable OpenTelemetry child span. That means your scores and justifications don't live in a silo — they flow through SQLite, your Collector, and into your team's Grafana dashboard automatically."*

---

### Scene 6: Conclusion (4:10 – 4:30)

**Visual:**
- Full screen terminal with `pip install agentloupe`.
- Show links to GitHub repository, `docs/ecosystem/`, and `SECURITY.md`.

**Voiceover:**
> *"Zero infrastructure when you're exploring on localhost. Seamless enterprise scale when you connect to your team's OpenTelemetry pipeline.
>
> Check out the documentation in `docs/ecosystem/` to get started, or read our security policy in `SECURITY.md`. Thanks for watching!"*
