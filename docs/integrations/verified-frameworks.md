# Verified Multi-Agent Frameworks Matrix

**Milestone:** Phase v1.0 — Stable Public Release (Sub-phase v1.0.3)  
**Status:** Canonical Compatibility Matrix  
**Last Updated:** November 2026  

---

## 1. Overview & Verification Policy

AgentLoupe is an OpenTelemetry-native local debugger and observability engine for multi-agent LLM systems. Per `.agents/MASTER_ARCHITECTURE_REPORT.md` (Decision #3 and Decision #4), AgentLoupe enforces a strict **100% attribute-driven core**:
- Ingestion endpoints (`/v1/traces`, `/api/spans`), SQLite storage (`spans`, `decision_rationale`), the React Flow DAG derivation engine, and CI baseline comparators operate strictly on OpenTelemetry semantic conventions (`gen_ai.*`, `code.*`) and namespaced extensions (`agentloupe.*`).
- Framework-specific quirks are isolated strictly in external instrumentation packages or thin OpenTelemetry adapters.

To certify a multi-agent framework as **Verified**, it must satisfy three criteria:
1. **End-to-End Tracing:** A real or deterministic runnable example produces full execution traces covering agent boundaries, tool executions, and routing decisions.
2. **Schema Compliance:** All emitted spans, events, and offline run bundles pass strict validation against `schema/agentloupe-otel-v1.schema.json` with zero errors.
3. **Zero Core Modifications:** The framework integrates cleanly using only the documented contract from `docs/integrations/framework-integration-guide.md`, requiring zero changes to `src/agentloupe/`.

---

## 2. Master Framework Compatibility Matrix

| Capability / Metric | **LangGraph** | **PydanticAI** | **CrewAI** |
| :--- | :--- | :--- | :--- |
| **Framework Version Tested** | `>= 0.2.20` through `v1.x` | `>= 0.1.0` through `v2.x` | `>= 0.80.0` through `v1.x` |
| **Integration Pattern** | **Pattern C** (Lifecycle Callback Handler) | **Pattern A** (Native OpenTelemetry / Logfire) | **Pattern B** (OpenTelemetry `SpanProcessor` Adapter) |
| **Instrumentation Package** | `agentloupe.integrations.langgraph.AgentLoupeCallbackHandler` | `pydantic-ai` native OTel instrumentation | `opentelemetry-instrumentation-crewai` / `CrewAILoupeAdapter` |
| **Agent / Node Boundaries** | Explicit Pregel graph nodes mapped to `agentloupe.node.name` | Agent run root span (`gen_ai.operation.name="invoke_agent"`) | Agent personas mapped to `agentloupe.node.name` and team `agentloupe.subgraph` |
| **Tool Execution Capture** | `gen_ai.operation.name="execute_tool"` with clean `gen_ai.tool.name` | Native tool execution child spans | Extracted from `Tool.run` with serialized args and return values |
| **Tool Argument Hashing** | SHA-256 normalized hash in CI baselines | SHA-256 normalized hash in CI baselines | SHA-256 normalized hash in CI baselines |
| **MCP (Model Context Protocol)** | First-class via `mcp.tool_call` and W3C `traceparent` | First-class via `mcp.tool_call` and W3C `traceparent` | First-class via `mcp.tool_call` and W3C `traceparent` |
| **Conditional Routing** | Dynamic edge resolution from parent-child lineage | Sequential and model-guided branch transitions | Hierarchical manager delegation along conditional edges |
| **Decision Rationale Capture** | Explicit `agentloupe.decision.*` or output dict fallback | Pydantic model dump inspection / `final_result` fallback | Manager delegation thought extraction / task output fallback |
| **Confidence Scoring** | `agentloupe.decision.confidence` (`0.0`–`1.0`) | Model probability / confidence attribute | Manager confidence score (`0.0`–`1.0`) |
| **State Checkpointing** | Yes (`AgentLoupeCheckpointer` with time-travel replay) | Not currently (stateless / functional agent runs) | Not currently (stateless task pipeline) |
| **Live Breakpoint & Fork** | Yes (via LangGraph `interrupt()` and `Command(resume=...)`) | Not supported by framework | Not supported by framework |
| **Documentation Link** | [`docs/integrations/framework-integration-guide.md`](file:///c:/Users/Dev2/Documents/workspace/agentloupe/docs/integrations/framework-integration-guide.md) | [`docs/integrations/framework-integration-guide.md`](file:///c:/Users/Dev2/Documents/workspace/agentloupe/docs/integrations/framework-integration-guide.md) | [`examples/crewai-example/README.md`](file:///c:/Users/Dev2/Documents/workspace/agentloupe/examples/crewai-example/README.md) |
| **Runnable Example** | [`tests/test_langgraph_integration.py`](file:///c:/Users/Dev2/Documents/workspace/agentloupe/tests/test_langgraph_integration.py) | [`tests/test_pydantic_ai_integration.py`](file:///c:/Users/Dev2/Documents/workspace/agentloupe/tests/test_pydantic_ai_integration.py) | [`examples/crewai-example/run_crew.py`](file:///c:/Users/Dev2/Documents/workspace/agentloupe/examples/crewai-example/run_crew.py) |

---

## 3. Deep Dive: Framework Integration Details

### 3.1 LangGraph (StateGraph & Pregel Engine)
- **Integration Approach:** Pattern C (Lifecycle Callback Handler).
- **Architecture:** LangGraph executes multi-agent workflows as stateful directed graphs using its Pregel engine. The `AgentLoupeCallbackHandler` hooks into LangChain's callback lifecycle:
  - `on_chain_start` / `on_chain_end`: Captures graph and node boundaries, injecting `agentloupe.node.name`.
  - `on_tool_start` / `on_tool_end`: Records tool execution spans nested directly beneath graph nodes.
  - `on_llm_start` / `on_llm_new_token` / `on_llm_end`: Emits streaming token chunks (`gen_ai.content.first_chunk` on token #1, batched progress every 50 tokens) and final token usage.
- **State Checkpointing & Replay:** Full support for `AgentLoupeCheckpointer`. Checkpoints are saved to SQLite on every superstep, enabling time-travel rewind, Myers Diff state comparison, and live breakpoint forking.

### 3.2 PydanticAI (Type-Safe Agent Framework)
- **Integration Approach:** Pattern A (Native OpenTelemetry / Logfire Instrumentation).
- **Architecture:** PydanticAI natively instruments agent executions using standard OpenTelemetry GenAI semantic conventions.
  - Root Span: `agent run: <name>` with `gen_ai.operation.name="invoke_agent"`.
  - Child Spans: Model requests (`model request`) and function tool calls (`call tool: <name>`).
  - Rationale Extraction: When PydanticAI agents return structured Pydantic models containing reasoning fields (`reasoning`, `thought`, `route`, `confidence`), AgentLoupe's built-in fallback parser (`src/agentloupe/capture/rationale.py`) automatically indexes them into the `decision_rationale` table.

### 3.3 CrewAI (Hierarchical & Multi-Agent Teams)
- **Integration Approach:** Pattern B (OpenTelemetry `SpanProcessor` Adapter).
- **Architecture:** CrewAI organizes autonomous agents into collaborative teams with specialized roles and goals. OpenLLMetry's `opentelemetry-instrumentation-crewai` emits spans for crews, tasks, agents, and tools.
- **Adapter Functionality (`CrewAILoupeAdapter`):**
  - **Node Identity:** Maps agent roles (`crewai.agent.role`) to stable snake_case node names (`agentloupe.node.name="research_manager"`).
  - **Team Subgraphs:** Groups agents into their respective crew subgraphs (`agentloupe.subgraph="research_crew"`).
  - **Tool Normalization:** Translates `Tool.run` spans into `gen_ai.operation.name="execute_tool"` with clean `gen_ai.tool.name` and serialized arguments in `gen_ai.tool.call.arguments`.
  - **Hierarchical Delegation:** Captures manager agent decisions (`crewai.action == "Delegate work to coworker"`), translating the target into `agentloupe.decision.selected_edge` and the manager's reasoning into `agentloupe.decision.reason`.

---

## 4. UI Feature Parity Across Verified Frameworks

All three verified frameworks provide full feature parity across AgentLoupe's user interface surfaces:

| Feature / UI View | LangGraph | PydanticAI | CrewAI |
| :--- | :---: | :---: | :---: |
| **Hierarchical DAG Graph View** | ✅ | ✅ | ✅ |
| **Chronological Waterfall Timeline** | ✅ | ✅ | ✅ |
| **ReAct Loop Collapsing (`x14`)** | ✅ | ✅ | ✅ |
| **State Inspector Drawer** | ✅ | ✅ | ✅ |
| **Decision Rationale Badges & Drawer** | ✅ | ✅ | ✅ |
| **Token & Cost Utilization Counters** | ✅ | ✅ | ✅ |
| **MCP Tool Call Inspection** | ✅ | ✅ | ✅ |
| **Welford Statistical Anomaly Flags** | ✅ | ✅ | ✅ |
| **CI Golden Baseline Hashing** | ✅ | ✅ | ✅ |
| **Myers Diff Execution Comparator** | ✅ | ✅ | ✅ |
| **Interactive Breakpoint & Fork** | ✅ | ❌ | ❌ |

---

## 5. Architectural Conclusions

The successful validation of CrewAI as the third framework establishes two foundational invariants:

1. **Agnostic Ingestion Verified:** AgentLoupe's core ingestion pipeline, SQLite virtual columns, UI DAG derivation (`deriveGraph.ts`), and Myers Diff comparator function entirely from the OpenTelemetry contract without needing framework-specific code in `src/agentloupe/`.
2. **Adapter Portability Proven:** Frameworks that do not natively emit the exact AgentLoupe attribute names can integrate seamlessly via a thin OpenTelemetry `SpanProcessor` (Pattern B) in fewer than 200 lines of standard Python, preserving full compatibility with upstream tools (OTel Collector, Grafana Tempo, Jaeger).
