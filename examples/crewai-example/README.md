# CrewAI Integration Example for AgentLoupe

**Milestone:** Phase v1.0 — Stable Public Release (Sub-phase v1.0.3: Third Framework Validation)  
**Integration Pattern:** Pattern B — OpenTelemetry `SpanProcessor` Adapter  
**Target Schema:** `schema/agentloupe-otel-v1.schema.json` (OpenTelemetry GenAI Conventions v1.42.0+)  
**Core Agnosticism:** Verified with **zero modifications** to `src/agentloupe/`  

---

## 1. Executive Summary

This directory contains a complete, production-grade example demonstrating how **CrewAI** multi-agent pipelines integrate with AgentLoupe.

Per `.agents/MASTER_ARCHITECTURE_REPORT.md` (Decision #4), CrewAI was selected as the **third validated framework** (alongside LangGraph and PydanticAI) to rigorously prove that AgentLoupe's ingestion, DAG layout, timeline waterfalls, decision rationale indexing, and Myers Diff baselines function strictly from the external OpenTelemetry telemetry contract documented in `docs/integrations/framework-integration-guide.md`.

### Validated Capabilities
- **Hierarchical Multi-Agent Delegation:** Visualizing manager agents coordinating and delegating tasks to worker agents.
- **Agent Boundary & Subgraph Isolation:** Mapping distinct agent roles to stable DAG nodes clustered within team subgraphs.
- **Tool Invocations:** Capturing function calling with normalized parameters, return values, and deterministic SHA-256 argument hashing in CI.
- **Conditional Routing & Decision Rationales:** Illuminating manager delegation thoughts, target agent selection, and confidence scores.
- **Zero-API-Key Offline Determinism:** Out-of-the-box offline execution mode ensuring instant, cost-free verification in local environments and CI pipelines.

---

## 2. Architecture & Concept Mapping

CrewAI organizes work around **Crews**, **Agents**, and **Tasks**, orchestrated either sequentially or hierarchically. `CrewAILoupeAdapter` intercepts these events and translates them into the frozen AgentLoupe OpenTelemetry v1.0 schema:

```
┌────────────────────────────────────────────────────────┐
│              CrewAI Hierarchical Pipeline              │
│  • ResearchManager (Lead Orchestrator)                 │
│  • KnowledgeResearcher (Specialist with Search Tool)   │
│  • TechnicalWriter (Executive Synthesis)               │
└───────────────────────────┬────────────────────────────┘
                            │ OpenLLMetry / OTel Spans
                            ▼
┌────────────────────────────────────────────────────────┐
│        CrewAILoupeAdapter (SpanProcessor)              │
│  - Sets gen_ai.system = "crewai"                       │
│  - Maps agent roles to agentloupe.node.name            │
│  - Captures tool calls as gen_ai.operation="execute_tool"│
│  - Extracts delegation as agentloupe.decision.*        │
└───────────────────────────┬────────────────────────────┘
                            │ SQLiteSpanExporter or OTLP/HTTP
                            ▼
┌────────────────────────────────────────────────────────┐
│                      AgentLoupe                        │
│   • Local SQLite Database (.agentloupe/traces.db)      │
│   • Hierarchical React Flow + Dagre DAG View           │
│   • Chronological Waterfall Timeline                   │
│   • Decision Rationale Explorer & CI Myers Diff        │
└────────────────────────────────────────────────────────┘
```

### Concept Mapping Table

| CrewAI Primitive | AgentLoupe / OpenTelemetry Representation | Visual UI & Storage Mapping |
| :--- | :--- | :--- |
| **Crew Kickoff (`crew.kickoff`)** | Root Pipeline Span (`gen_ai.system="crewai"`, `gen_ai.operation.name="chain"`) | Trace root container; groups all execution steps under `agentloupe.run_id`. |
| **Agent Step (`Agent: <Role>`)** | Step Span (`agentloupe.node.name="<slug>"`, `gen_ai.operation.name="node"`) | Rendered as a distinct node card in the DAG with duration and model counters. |
| **Tool Execution (`Tool: <name>`)** | Discrete Child Span (`gen_ai.operation.name="execute_tool"`, `gen_ai.tool.name`) | Nested directly below the calling agent with JSON arguments and result payloads. |
| **Hierarchical Delegation** | Routing Span (`agentloupe.decision.selected_edge`, `agentloupe.decision.reason`) | Directed edge traversal in DAG; stored in SQLite `decision_rationale` table. |
| **LLM Call (OpenAI/Anthropic)** | Model Child Span (`gen_ai.operation.name="chat"`, `gen_ai.request.model`) | Populates token usage breakdown (prompt/completion) and model latency. |

---

## 3. Attribute Mapping Reference

`CrewAILoupeAdapter` translates vendor and framework attributes into standard OpenTelemetry GenAI semantic conventions and AgentLoupe extensions:

| Source CrewAI / OpenLLMetry Attribute | Target AgentLoupe Attribute | Type | Description |
| :--- | :--- | :--- | :--- |
| Framework context | `gen_ai.system` | `string` | Pinned to `"crewai"` (or provider name like `"openai"` for model spans). |
| Ambient or configured run ID | `agentloupe.run_id` | `string` | Groups all spans in the crew execution run. |
| `crewai.agent.role` or span name | `agentloupe.node.name` | `string` | Clean snake_case identifier used for DAG node identity and Myers Diff. |
| `crewai.agent.role` | `agent.role` | `string` | Human-readable role of the agent persona. |
| Agent/Task execution | `gen_ai.operation.name` | `string` | Set to `"node"` for agent steps, `"execute_tool"` for tools, `"chain"` for crew. |
| `crewai.crew_name` | `agentloupe.subgraph` | `string` | Subgraph clustering key for multi-team or hierarchical workflows. |
| `crewai.tool.name` | `gen_ai.tool.name` | `string` | Clean name of the tool being executed (e.g. `search_knowledge_base`). |
| `crewai.tool.name` | `agentloupe.tool.name` | `string` | Compatibility alias for tool name. |
| `crewai.tool.args` | `gen_ai.tool.call.arguments` | `string` | JSON-serialized input parameters passed to the tool. |
| `crewai.tool.result` | `gen_ai.tool.call.result` | `string` | JSON-serialized return payload from tool execution. |
| `crewai.delegation.target_agent` | `agentloupe.decision.selected_edge` | `string` | Target agent identifier selected by the manager for the next step. |
| `crewai.thought` | `agentloupe.decision.reason` | `string` | Natural-language explanation of why the delegation was made. |
| `crewai.confidence` | `agentloupe.decision.confidence` | `number` | Confidence score between `0.0` and `1.0` (defaults to `0.95`). |

---

## 4. Running the Example

### 4.1 Zero-API-Key Offline Mode (Default)
The included `run_crew.py` script runs completely offline without requiring any external LLM API keys (OpenAI, Anthropic, etc.) or live internet access:

```bash
# Run the CrewAI example with default SQLite database (.agentloupe/traces.db)
uv run python examples/crewai-example/run_crew.py

# Or specify a custom database and run ID
uv run python examples/crewai-example/run_crew.py --db-path ./my_traces.db --run-id demo-run-1
```

**Expected Terminal Output:**
```text
====================================================================
  AgentLoupe CrewAI Validation Example (Phase v1.0.3)
====================================================================
  • Run ID:          run-crewai-demo-1
  • Database Target: .agentloupe/traces.db
  • Framework:       CrewAI (Hierarchical Process)
--------------------------------------------------------------------
  • Exporter:        SQLiteSpanExporter (.agentloupe/traces.db)

[1/3] Executing multi-agent research workflow...
[2/3] Flushing spans to storage...
[3/3] Execution complete!

Trace Structure Emitted:
  └── Technical Research Crew (invoke_agent)
      ├── research_manager (node)
      │   └── chat gpt-4o (chat)
      ├── knowledge_researcher (node)
      │   └── search_knowledge_base (execute_tool)
      ├── research_manager [Decision Point] (node)
      │   └── Route chosen: technical_writer (Confidence: 0.96)
      └── technical_writer (node)
          └── chat gpt-4o (chat)

Visual Inspection:
  To inspect this trace in the AgentLoupe web UI, run:
      uv run agentloupe ui
  Or open the timeline for Run ID: run-crewai-demo-1
====================================================================
```

### 4.2 Inspecting in AgentLoupe Web UI
Start the local AgentLoupe server and UI:

```bash
uv run agentloupe ui
```

Then navigate to `http://localhost:8000`:
1. **DAG Graph View:** View the 4-step execution flow: `research_manager` ➔ `knowledge_researcher` ➔ `research_manager` ➔ `technical_writer`.
2. **Timeline View:** Expand the nested waterfall hierarchy: see the tool `search_knowledge_base` nested beneath `knowledge_researcher`, and LLM chat requests nested beneath the respective agents.
3. **State Inspector:** Click on the second `research_manager` span to inspect the **Decision Rationale** badge displaying `Route chosen: technical_writer` and the natural-language justification.

---

## 5. Using with Live CrewAI and OpenLLMetry

To use this adapter with a live installation of CrewAI and OpenLLMetry in your own project:

```bash
pip install crewai opentelemetry-instrumentation-crewai opentelemetry-instrumentation-openai
```

### Example Setup Code

```python
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.crewai import CrewAIInstrumentor
from opentelemetry.instrumentation.openai import OpenAIInstrumentor

from adapter import CrewAILoupeAdapter

# 1. Initialize TracerProvider
provider = TracerProvider()

# 2. Attach AgentLoupe Adapter (Pattern B)
provider.add_span_processor(CrewAILoupeAdapter(run_id="prod-crew-001"))

# 3. Attach standard OTLP/HTTP Exporter targeting AgentLoupe local server
provider.add_span_processor(
    BatchSpanProcessor(OTLPSpanExporter(endpoint="http://localhost:8000/v1/traces"))
)
trace.set_tracer_provider(provider)

# 4. Enable CrewAI & OpenAI automated instrumentation
CrewAIInstrumentor().instrument()
OpenAIInstrumentor().instrument()

# 5. Define and execute your CrewAI workflow as normal
from crewai import Agent, Crew, Task, Process

# (Define agents, tasks, and kickoff crew...)
```

---

## 6. Verification Checklist

Adheres 100% to the verification checklist from `docs/integrations/framework-integration-guide.md`:

- [x] **Run Identification:** All spans share a common `agentloupe.run_id`.
- [x] **Node Names:** Agent personas map to stable `agentloupe.node.name` identifiers (`research_manager`, `knowledge_researcher`, `technical_writer`).
- [x] **Tool Names & Args:** Tool calls emit `gen_ai.operation.name="execute_tool"` with clean `gen_ai.tool.name` and serialized arguments in `gen_ai.tool.call.arguments`.
- [x] **Parent-Child Hierarchy:** Tool and LLM spans have `parent_span_id` pointing to their parent agent step; agent steps point to the root crew span.
- [x] **Rationales:** Manager delegation step emits `agentloupe.decision.selected_edge`, `agentloupe.decision.reason`, and `agentloupe.decision.confidence`.
- [x] **Token Usage:** LLM spans report `gen_ai.usage.input_tokens` and `gen_ai.usage.output_tokens`.
- [x] **Status Codes:** Execution spans set `span.status = StatusCode.OK`.
- [x] **CI Schema Validation:** All emitted spans validate with zero errors against `schema/agentloupe-otel-v1.schema.json`.
