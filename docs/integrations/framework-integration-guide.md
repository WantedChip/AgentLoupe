# Framework Integration Guide & Adapter Specification

**Version:** 1.0  
**Parent Milestone:** Phase v1.0 — Stable Public Release (Sub-phase v1.0.2)  
**Status:** Canonical Developer Specification  
**Last Updated:** November 2026  

---

## 1. Introduction: The AgentLoupe Integration Model

AgentLoupe is an OpenTelemetry-native local debugger and observability engine for multi-agent LLM pipelines. Unlike systems that require heavyweight language plugins or in-process native bindings, AgentLoupe defines an **OpenTelemetry-native integration contract**.

### 1.1 "Plugin" as an OpenTelemetry Telemetry Contract
In AgentLoupe, "integrating a framework" does not mean loading dynamic `.so` or `.dll` extensions into the backend. Because AgentLoupe ingests standard OpenTelemetry over OTLP/HTTP (`/v1/traces`), WebSocket, or local SQLite (`.agentloupe/traces.db`), any agent framework integrates cleanly by ensuring its emitted spans conform to the attribute and topology contract defined in this guide.

```
┌────────────────────────────────────────────────────────┐
│             Third-Party Agent Framework                │
│    (CrewAI, AutoGen, Semantic Kernel, Custom Graph)    │
└───────────────────────────┬────────────────────────────┘
                            │ Native OTel or Adapter
                            ▼
┌────────────────────────────────────────────────────────┐
│            OpenTelemetry TracerProvider                │
│  ┌──────────────────────────────────────────────────┐  │
│  │ Optional AgentLoupe SpanProcessor (Thin Adapter) │  │
│  │  - Maps vendor attributes to gen_ai.*            │  │
│  │  - Injects agentloupe.node.name & run_id         │  │
│  │  - Extracts agentloupe.decision.* rationales     │  │
│  └──────────────────────────────────────────────────┘  │
└───────────────────────────┬────────────────────────────┘
                            │ Standard OTLP/HTTP or SQLite
                            ▼
┌────────────────────────────────────────────────────────┐
│                      AgentLoupe                        │
│   • Local FastAPI Daemon (/v1/traces)                  │
│   • SQLite Storage (.agentloupe/traces.db)             │
│   • React Flow + Dagre DAG Visualization               │
│   • Myers Diff Execution Comparator & CI Baselines     │
└────────────────────────────────────────────────────────┘
```

### 1.2 Core Architectural Principles
1. **100% Attribute-Driven Ingestion:** AgentLoupe's ingestion, indexing, and DAG construction engines are driven by standard OpenTelemetry semantic conventions (`gen_ai.*`, `code.*`) and namespaced AgentLoupe extensions (`agentloupe.*`). All framework-specific quirks must be isolated in external instrumentation or thin adapter layers.
2. **Postel's Law (Robustness Principle):**
   - *Permissive at runtime:* The local server accepts spans permissively, tolerating minor attribute variations, extra vendor properties, and missing optional fields without dropping telemetry.
   - *Strict in CI:* Golden trace comparators and baseline suites validate traces strictly against `schema/agentloupe-otel-v1.schema.json`.
3. **No Vendor Lock-In:** A framework instrumented for AgentLoupe produces 100% standard OpenTelemetry spans that remain fully compatible with Grafana Tempo, Jaeger, Datadog, or the OpenTelemetry Collector.

---

## 2. Telemetry Contract Specification

To enable full visualization (DAG graphs, chronological timelines, state inspectors, token cost counters, anomaly detection, and CI diff baselines), an agent framework or adapter must emit spans that satisfy four key areas:

1. **Agent Boundaries & Node Hierarchy**
2. **Tool Calls & Invocations**
3. **Conditional Edges & Routing**
4. **Decision Rationales & Model Events**

---

### 2.1 Agent Boundaries & Node Hierarchy

AgentLoupe represents multi-agent workflows as hierarchical trees of spans, which the UI projects into both a Chrome-DevTools-style timeline waterfall and a collapsed directed acyclic graph (DAG).

#### Required Topology & Span Kinds
- **Root Pipeline Span:** Represents the high-level workflow or agent invocation.
  - Span Kind: `INTERNAL`
  - Span Name: Name of the pipeline or agent (e.g., `"ResearchAgent"`, `"SupportWorkflow"`).
  - Parent Span ID: `None` (or ambient parent if invoked from an upstream web service).
- **Node / Step Spans:** Represents individual agent steps, tasks, or graph nodes.
  - Span Kind: `INTERNAL`
  - Parent Span ID: Root pipeline span ID (or parent node span ID for nested subgraphs).

#### Expected Span Attributes for Agent Boundaries

| Attribute Name | Type | Presence | Description | Example Value |
| :--- | :--- | :--- | :--- | :--- |
| `gen_ai.system` | `string` | **Required** | Identifies the framework or model provider. | `"crewai"`, `"autogen"`, `"custom_framework"` |
| `agentloupe.run_id` | `string` | **Required**\* | Unique identifier grouping all spans belonging to a single pipeline invocation. | `"run-prod-20261118-01"` |
| `agentloupe.node.name` | `string` | **Recommended** | Stable logical name of the step or node. Used as the primary identity key in DAG derivation and Myers Diff. | `"classify_intent"`, `"search_web"` |
| `gen_ai.agent.name` | `string` | Optional | Name of the persona, role, or agent executing this step. | `"Researcher"`, `"FactChecker"` |
| `gen_ai.operation.name` | `string` | Optional | Semantic category of the operation: `"invoke_agent"`, `"node"`, `"chain"`, or `"invoke"`. | `"node"`, `"invoke_agent"` |
| `agentloupe.subgraph` | `string` | Optional | Subgraph or team namespace path for nested/hierarchical agents. | `"research_team/search_node"` |
| `agentloupe.step` | `integer` | Optional | Monotonically increasing execution step index. | `1`, `2`, `3` |
| `agentloupe.input` | `string` | Optional | JSON-serialized input payload provided to this node or agent step (subject to 64 KB truncation). | `"{\"query\": \"latest GDP figures\"}"` |
| `agentloupe.output` | `string` | Optional | JSON-serialized output payload returned by this node or agent step (subject to 64 KB truncation). | `"{\"result\": \"GDP grew by 2.8%\"}"` |

*\* If `agentloupe.run_id` is omitted by the framework, AgentLoupe automatically defaults `run_id` to the OpenTelemetry `trace_id`.*

#### UI Derivation Behavior
- **Node Identity:** In `ui/src/components/graph/deriveGraph.ts`, `getNodeIdentity()` evaluates:
  1. `agentloupe.node.name` (highest precedence: creates `node:<name>`).
  2. If missing, resolves via `gen_ai.agent.name` or `span.name`.
- **Loop Collapsing:** When an agent repeatedly visits the same node (e.g., in a ReAct reasoning loop), AgentLoupe collapses identical consecutive or cyclical steps into a single node with a visit counter (`x14`) and accumulates latency and token totals.

---

### 2.2 Tool Calls & Invocations

Tool calls (including local function calling and remote Model Context Protocol / MCP invocations) must be captured as discrete child spans nested directly beneath the executing agent or node step.

#### Required Topology & Span Kinds
- **Tool Span Kind:** `INTERNAL` (or `CLIENT` for remote tool calls).
- **Parent Span ID:** The span ID of the node or agent step that decided to execute the tool.

#### Expected Span Attributes for Tool Calls

| Attribute Name | Type | Presence | Description | Example Value |
| :--- | :--- | :--- | :--- | :--- |
| `gen_ai.system` | `string` | **Required** | System identifier (`"crewai"`, `"langgraph"`, `"pydantic_ai"`, or `"mcp"`). | `"crewai"` |
| `gen_ai.operation.name` | `string` | **Required** | Must be set to `"execute_tool"` for tool execution spans. | `"execute_tool"` |
| `gen_ai.tool.name` | `string` | **Required** | The clean function or tool name being called (without prefixes). | `"query_database"` |
| `gen_ai.tool.call.id` | `string` | Optional | Unique tool call ID generated by the foundation model. | `"call_9j8xL3kQ2"` |
| `gen_ai.tool.call.arguments` | `string \| object` | Optional | The arguments passed to the tool invocation. Can be raw JSON string or structured object. | `{"table": "users", "limit": 10}` |
| `gen_ai.tool.call.result` | `string \| object` | Optional | The return value or payload produced by the tool execution. | `{"rows_returned": 3}` |
| `agentloupe.tool.name` | `string` | Optional | Direct AgentLoupe alias for `gen_ai.tool.name`. | `"query_database"` |
| `agentloupe.input` | `string` | Optional | Serialized input arguments (fallback). | `"{\"query\": \"...\"}"` |
| `agentloupe.output` | `string` | Optional | Serialized tool result (fallback). | `"{\"status\": \"ok\"}"` |

#### MCP (Model Context Protocol) Extensions
If the tool is invoked via an MCP server:
- Set `gen_ai.system = "mcp"`.
- Set `agentloupe.mcp.tool_name = "<tool_name>"`.
- Set `agentloupe.mcp.server = "<server_name>"`.
- Set `agentloupe.mcp.arguments = "<json_arguments>"`.
- Set `agentloupe.mcp.result = "<json_result>"`.
- Set `agentloupe.mcp.status = "ok"` or `"error"`.

#### CI Baseline Hashing
In automated CI baselines (`src/agentloupe/ci/baseline.py`), tool arguments are automatically normalized and hashed using SHA-256 (`args_hash: sha256:...`). Supplying arguments under `gen_ai.tool.call.arguments` ensures deterministic golden-file comparisons without brittle formatting diffs.

---

### 2.3 Conditional Edges & Routing

In multi-agent systems and graph workflows, routing decisions determine which node or agent runs next. AgentLoupe visualizes routing paths in the DAG and tracks diverging paths between execution runs.

#### Edge Resolution Mechanism
AgentLoupe derives directed edges dynamically from parent-child span lineage:
- **Parent -> Child Edge:** When node B is created with `parent_span_id` pointing to node A, a directed edge `node:A -> node:B` is constructed.
- **Sequential Edge:** In linear or graph workflows where steps are sibling child spans under a common root run, AgentLoupe orders spans chronologically (`start_time`), constructing sequential transitions `step[i] -> step[i+1]`.

#### Explicit Decision Attributes on Routing Spans
When an agent or router evaluates a conditional branch, the span completing the decision must emit:

| Attribute Name | Type | Presence | Description | Example Value |
| :--- | :--- | :--- | :--- | :--- |
| `agentloupe.decision.selected_edge` | `string` | **Required**\* | The name of the chosen destination branch, target node, or next agent. | `"escalate_to_human"`, `"search_agent"` |
| `agentloupe.decision.reason` | `string` | **Recommended** | Natural-language explanation of why this edge or action was chosen. | `"Confidence < 0.65; requires human review."` |
| `agentloupe.decision.confidence` | `number` | Optional | Floating-point confidence score between `0.0` and `1.0`. | `0.85` |

*\* Emitting `agentloupe.decision.selected_edge` allows AgentLoupe to populate the `decision_rationale` table and illuminate diverging branch trajectories in the UI and Myers Diff engine.*

---

### 2.4 Decision Rationales & Model Events

Capturing *why* an agent made a decision is central to AgentLoupe's debugging experience.

#### Standard Span Attributes

| Attribute Name | Type | Description |
| :--- | :--- | :--- |
| `agentloupe.decision.reason` | `string` | The primary natural-language rationale explaining the agent's choice. |
| `agentloupe.decision.rationale` | `string` | Standard compatibility alias for `agentloupe.decision.reason`. |
| `agentloupe.decision.selected_edge` | `string` | The target edge, tool, or next agent selected. |
| `agentloupe.decision.confidence` | `number` | Numerical confidence score (`0.0` – `1.0`). |

#### Automatic Output Fallback Extraction
If a framework's native instrumentation cannot easily attach `agentloupe.decision.*` attributes to active spans, AgentLoupe provides a built-in fallback parser (`src/agentloupe/capture/rationale.py`).

If the node's output payload is attached to the span as `agentloupe.output` or `final_result`, AgentLoupe automatically inspects the dictionary or Pydantic model for any of the following keys:
- **Reasoning Keys:** `"reasoning"`, `"reason"`, `"rationale"`, `"explanation"`, `"thought"`
- **Routing Keys:** `"selected_edge"`, `"next_node"`, `"edge"`, `"target_node"`, `"route"`, `"destination"`, `"goto"`, `"category"`, `"action"`
- **Confidence Keys:** `"confidence"`, `"score"`, `"probability"`

If matching keys are found, AgentLoupe extracts them and automatically populates the `decision_rationale` table during span ingestion.

#### Foundation Model Completion Spans & Streaming Events
For model invocations (`gen_ai.operation.name = "chat"` or `"completion"`):
- Set `gen_ai.system = "<provider>"` (e.g. `"openai"`, `"anthropic"`).
- Set `gen_ai.request.model = "<model_name>"` (e.g. `"gpt-4o"`).
- Set token counts: `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.usage.total_tokens`.
- Streaming progress events:
  - Token #1: emit span event `gen_ai.content.first_chunk` with `ttft_ms` (Time to First Token).
  - Every 50 tokens or 500 ms: emit span event `gen_ai.content.chunk_progress` with `token_count` and `elapsed_ms`.
  - Stream completion: emit span event `gen_ai.content.completion` with full `content`.

---

## 3. Integration Patterns

Depending on how a framework is built and instrumented, there are three primary patterns for integrating it with AgentLoupe:

```
┌────────────────────────────────────────────────────────────────────────┐
│                        Integration Patterns                            │
├───────────────────┬───────────────────────────────┬────────────────────┤
│ Pattern A         │ Pattern B                     │ Pattern C          │
│ Native OTel       │ OpenTelemetry SpanProcessor   │ Framework Callback │
│ (Zero Adapter)    │ (Anti-Corruption Layer)       │ / Lifecycle Hook   │
├───────────────────┼───────────────────────────────┼────────────────────┤
│ Framework already │ Framework emits custom or     │ Framework provides │
│ emits standard    │ partial OTel spans. A thin    │ lifecycle events   │
│ gen_ai.* spans.   │ SpanProcessor reshapes them.  │ (e.g. callbacks).  │
└───────────────────┴───────────────────────────────┴────────────────────┘
```

### Pattern A: Native OpenTelemetry (Zero Adapter)
If the framework already emits OpenTelemetry GenAI semantic conventions:
1. Configure the framework's tracer provider to use AgentLoupe's `SqliteSpanExporter` or standard `OTLPSpanExporter` targeting `http://localhost:8000/v1/traces`.
2. Ensure spans include `agentloupe.run_id` (or rely on `trace_id` fallback) and `agentloupe.node.name`.

### Pattern B: OpenTelemetry SpanProcessor (The Adapter Pattern)
When a framework emits OpenTelemetry spans that use proprietary attribute names (e.g. `workflow.step` instead of `agentloupe.node.name` or `tool.call` instead of `gen_ai.tool.name`), the recommended approach is an OpenTelemetry `SpanProcessor`.

A `SpanProcessor` intercepts spans before export, translating and enriching attributes in-memory without altering framework internals.

### Pattern C: Framework Lifecycle Hooks / Callback Handlers
When a framework exposes an event callback interface (such as LangChain/LangGraph's `BaseCallbackHandler` or CrewAI's task listeners), a custom listener creates OpenTelemetry spans directly during lifecycle events (`on_task_start`, `on_task_end`, `on_tool_start`, etc.).

---

## 4. Verification & Testing Checklist

Before certifying an integration for AgentLoupe, verify the following:

- [ ] **Run Identification:** Spans share a consistent `agentloupe.run_id` or common `trace_id`.
- [ ] **Node Names:** Every agent or pipeline stage has an identifiable `agentloupe.node.name` or `gen_ai.agent.name`.
- [ ] **Tool Names & Args:** Tool calls emit `gen_ai.operation.name = "execute_tool"` with clean `gen_ai.tool.name` and serialized arguments in `gen_ai.tool.call.arguments`.
- [ ] **Parent-Child Hierarchy:** Child spans set `parent_span_id` matching their enclosing step span.
- [ ] **Rationales:** Routing nodes emit `agentloupe.decision.selected_edge` and `agentloupe.decision.reason`.
- [ ] **Token Usage:** LLM spans report `gen_ai.usage.input_tokens` and `gen_ai.usage.output_tokens`.
- [ ] **Status Codes:** Errors set `span.status = StatusCode.ERROR` with `exception` events.
- [ ] **CI Schema Validation:** Spans pass strict schema validation against `schema/agentloupe-otel-v1.schema.json`.

---

## Appendix: Minimal "Hello World" Adapter Skeleton

Below is a complete, standalone Python adapter demonstrating **Pattern B (OpenTelemetry SpanProcessor)** for a hypothetical framework called `AgentFrameworkX`.

This architecture pattern intercepts non-conforming framework spans, translates proprietary keys to standard `gen_ai.*` and `agentloupe.*` attributes, extracts decision rationales, and exports to AgentLoupe.

```python
"""AgentLoupe Adapter for AgentFrameworkX (Architectural Reference Pattern).

Demonstrates a thin, non-invasive OpenTelemetry SpanProcessor that translates
proprietary framework telemetry into the frozen AgentLoupe v1.0 schema contract.
"""

from __future__ import annotations

import json
from typing import Any
from opentelemetry.context import Context
from opentelemetry.sdk.trace import SpanProcessor, ReadableSpan
from opentelemetry.trace import Span

from agentloupe.capture.rationale import extract_decision_rationale
from agentloupe.otel.semconv import (
    AGENTLOUPE_DECISION_CONFIDENCE,
    AGENTLOUPE_DECISION_REASON,
    AGENTLOUPE_DECISION_SELECTED_EDGE,
    AGENTLOUPE_NODE_NAME,
    AGENTLOUPE_RUN_ID,
    GEN_AI_OPERATION_NAME,
    GEN_AI_SYSTEM,
    GEN_AI_TOOL_CALL_ARGUMENTS,
    GEN_AI_TOOL_CALL_RESULT,
    GEN_AI_TOOL_NAME,
    GenAiOperationName,
)


class AgentFrameworkXLoupeAdapter(SpanProcessor):
    """Translates AgentFrameworkX spans to AgentLoupe OpenTelemetry conventions."""

    def __init__(self, run_id: str | None = None) -> None:
        self.default_run_id = run_id

    def on_start(self, span: Span, parent_context: Context | None = None) -> None:
        """Invoked when a span is started. Enforces baseline attributes."""
        # 1. Guarantee framework system identifier
        span.set_attribute(GEN_AI_SYSTEM, "agent_framework_x")

        # 2. Propagate or assign agentloupe.run_id
        if self.default_run_id:
            span.set_attribute(AGENTLOUPE_RUN_ID, self.default_run_id)

    def on_end(self, span: ReadableSpan) -> None:
        """Invoked when a span ends. Normalizes attributes and rationales.

        Note: ReadableSpan attributes are writable via span._attributes in the OTel SDK.
        """
        # Obtain mutable attributes mapping
        attrs = getattr(span, "_attributes", None)
        if attrs is None:
            return

        span_name = str(span.name or "").lower()

        # -------------------------------------------------------------
        # 1. Normalize Node Identity & Agent Boundaries
        # -------------------------------------------------------------
        if "agentloupe.node.name" not in attrs:
            # Map framework-specific step attributes (e.g. 'framework_x.step_name')
            if "framework_x.step_name" in attrs:
                attrs[AGENTLOUPE_NODE_NAME] = str(attrs["framework_x.step_name"])
            elif "framework_x.task" in attrs:
                attrs[AGENTLOUPE_NODE_NAME] = str(attrs["framework_x.task"])
            elif "agent" in span_name or "step" in span_name:
                attrs[AGENTLOUPE_NODE_NAME] = span.name

        # Ensure operation name is categorized
        if GEN_AI_OPERATION_NAME not in attrs:
            if "agentloupe.node.name" in attrs:
                attrs[GEN_AI_OPERATION_NAME] = "node"
            elif span.parent_span_id is None:
                attrs[GEN_AI_OPERATION_NAME] = "invoke_agent"

        # -------------------------------------------------------------
        # 2. Normalize Tool Calls
        # -------------------------------------------------------------
        if "framework_x.tool" in attrs or span_name.startswith("tool:"):
            attrs[GEN_AI_OPERATION_NAME] = GenAiOperationName.EXECUTE_TOOL.value

            # Extract clean tool name
            raw_tool = attrs.get("framework_x.tool") or span_name.replace("tool:", "").strip()
            attrs[GEN_AI_TOOL_NAME] = str(raw_tool)
            attrs["agentloupe.tool.name"] = str(raw_tool)

            # Map arguments and results
            if "framework_x.args" in attrs and GEN_AI_TOOL_CALL_ARGUMENTS not in attrs:
                attrs[GEN_AI_TOOL_CALL_ARGUMENTS] = attrs["framework_x.args"]
            if "framework_x.result" in attrs and GEN_AI_TOOL_CALL_RESULT not in attrs:
                attrs[GEN_AI_TOOL_CALL_RESULT] = attrs["framework_x.result"]

        # -------------------------------------------------------------
        # 3. Extract Decision Rationales & Routing Edges
        # -------------------------------------------------------------
        # Check if rationale was already explicitly set
        has_rationale = (
            AGENTLOUPE_DECISION_REASON in attrs
            or AGENTLOUPE_DECISION_SELECTED_EDGE in attrs
        )

        if not has_rationale:
            # Check proprietary framework output payloads
            candidate_payload = (
                attrs.get("framework_x.output")
                or attrs.get("agentloupe.output")
                or attrs.get("output")
            )
            if candidate_payload is not None:
                rationale = extract_decision_rationale(candidate_payload)
                if rationale.has_rationale:
                    if rationale.reason:
                        attrs[AGENTLOUPE_DECISION_REASON] = str(rationale.reason)
                    if rationale.selected_edge:
                        attrs[AGENTLOUPE_DECISION_SELECTED_EDGE] = str(rationale.selected_edge)
                    if rationale.confidence is not None:
                        attrs[AGENTLOUPE_DECISION_CONFIDENCE] = float(rationale.confidence)

    def shutdown(self) -> None:
        pass

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        return True


# =====================================================================
# Example Setup & Registration with OpenTelemetry
# =====================================================================
def configure_agentloupe_for_framework_x(
    run_id: str = "run-demo-01",
    otlp_endpoint: str = "http://localhost:8000/v1/traces",
) -> None:
    """Wire the AgentFrameworkXLoupeAdapter into the global TracerProvider."""
    from opentelemetry import trace
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    # 1. Initialize or obtain TracerProvider
    provider = TracerProvider()

    # 2. Attach AgentLoupe Translation Adapter (executes first)
    provider.add_span_processor(AgentFrameworkXLoupeAdapter(run_id=run_id))

    # 3. Attach standard OTLP HTTP Exporter targeting local AgentLoupe server
    exporter = OTLPSpanExporter(endpoint=otlp_endpoint)
    provider.add_span_processor(BatchSpanProcessor(exporter))

    # 4. Set as global TracerProvider
    trace.set_tracer_provider(provider)
```
