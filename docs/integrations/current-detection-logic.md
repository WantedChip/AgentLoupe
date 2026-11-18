# AgentLoupe Current Framework Detection Logic: Codebase Audit

**Version:** 1.0 (Audit)  
**Parent Milestone:** Phase v1.0 — Stable Public Release (Sub-phase v1.0.2)  
**Status:** Complete & Verified  
**Last Updated:** November 2026  

---

## 1. Executive Summary & Purpose

The goal of this audit is to provide an unvarnished, line-by-line examination of how AgentLoupe currently detects and processes spans from different multi-agent frameworks (specifically LangGraph, PydanticAI, CrewAI, and generic OpenTelemetry GenAI instrumentation).

In `.agents/MASTER_ARCHITECTURE_REPORT.md` (Decision #3), the core architecture mandates:
> **Core Ingestion Framework-Agnosticism:** Ingestion and DAG construction engines are 100% attribute-driven (`gen_ai.*` and `agentloupe.*`). All framework quirks isolated to external adapter layers.

This audit evaluates whether that principle holds true in the current implementation, catalogs every location where framework-specific heuristics or naming assumptions exist, and documents the exact fallback behavior across ingestion, storage, UI derivation, decision rationale extraction, baseline generation, and anomaly detection.

---

## 2. Ingestion & Storage Layer

### 2.1 Trace Ingestion Endpoints (`src/agentloupe/server/app.py`)
- **Protocol:** Standard OpenTelemetry OTLP/HTTP at `/v1/traces` (supporting JSON and Protobuf) and `/api/spans` keyset-paginated export.
- **Span Ingestion Flow:** When spans are received via OTLP or direct exporter calls, `_process_spans()` in `src/agentloupe/server/app.py` parses the JSON payloads.
- **Attribute Processing:**
  1. `run_id` Resolution:
     ```python
     # server/app.py:319, 341
     r_id = attrs.get(AGENTLOUPE_RUN_ID) or trace_id_str
     ```
     If an instrumentation layer fails to set `agentloupe.run_id`, AgentLoupe cleanly falls back to the OpenTelemetry `trace_id`.
  2. Session ID Resolution:
     ```python
     # server/app.py:310-316
     session_id = (
         attrs.get("agentloupe.session_id")
         or attrs.get("agentloupe.session.id")
         or attrs.get("session_id")
         or attrs.get("agentloupe.thread_id")
         or attrs.get("thread_id")
     )
     ```
     AgentLoupe checks generic session attributes first, with an explicit fallback to `agentloupe.thread_id` and `thread_id` (the LangGraph conversational state identifier).
  3. Decision Rationale Fallback:
     ```python
     # server/app.py:326-339
     reason = attrs.get(AGENTLOUPE_DECISION_REASON)
     selected_edge = attrs.get(AGENTLOUPE_DECISION_SELECTED_EDGE)
     confidence = attrs.get(AGENTLOUPE_DECISION_CONFIDENCE)

     if reason is None and selected_edge is None and confidence is None:
         if "final_result" in attrs:
             res = extract_decision_rationale(attrs["final_result"])
             if res.has_rationale:
                 reason, selected_edge, confidence = res.reason, res.selected_edge, res.confidence
         elif "agentloupe.output" in attrs:
             res = extract_decision_rationale(attrs["agentloupe.output"])
             if res.has_rationale:
                 reason, selected_edge, confidence = res.reason, res.selected_edge, res.confidence
     ```
     **Audit Finding (Framework Leakage):** While explicit `agentloupe.decision.*` attributes take precedence, the server contains fallback logic inspecting `attrs["final_result"]` (PydanticAI agent return attribute) and `attrs["agentloupe.output"]` (LangGraph callback output).

### 2.2 SQLite Storage & Virtual Columns (`src/agentloupe/storage/schema.sql` & `db.py`)
- **Table Definition:** `spans` table in `schema.sql` stores raw OTel attributes in `attributes_json TEXT`.
- **Generated Virtual Columns:**
  ```sql
  gen_ai_model TEXT GENERATED ALWAYS AS (json_extract(attributes_json, '$."gen_ai.request.model"')) VIRTUAL,
  gen_ai_operation_name TEXT GENERATED ALWAYS AS (json_extract(attributes_json, '$."gen_ai.operation.name"')) VIRTUAL,
  gen_ai_system TEXT GENERATED ALWAYS AS (json_extract(attributes_json, '$."gen_ai.system"')) VIRTUAL,
  run_id TEXT GENERATED ALWAYS AS (COALESCE(json_extract(attributes_json, '$."agentloupe.run_id"'), trace_id)) VIRTUAL
  ```
- **Audit Finding:** The database storage engine is **100% framework-agnostic**. It operates strictly on standard OpenTelemetry semantic conventions (`gen_ai.*`) and the namespaced `agentloupe.run_id` extension.

### 2.3 SQLite Span Exporter (`src/agentloupe/otel/sqlite_exporter.py`)
- In `SqliteSpanExporter.export()` (lines 165–205), the exact same rationale extraction and session detection logic is mirrored:
  ```python
  # sqlite_exporter.py:171-180
  if reason is None and selected_edge is None and confidence is None:
      if "final_result" in attrs:
          r = extract_decision_rationale(attrs["final_result"])
          if r.has_rationale:
              reason, selected_edge, confidence = r.reason, r.selected_edge, r.confidence
      elif "agentloupe.output" in attrs:
          r = extract_decision_rationale(attrs["agentloupe.output"])
          if r.has_rationale:
              reason, selected_edge, confidence = r.reason, r.selected_edge, r.confidence
  ```
  Node name for decision rationale records falls back as:
  ```python
  # sqlite_exporter.py:186-190
  node_name = (
      attrs.get(AGENTLOUPE_NODE_NAME)
      or attrs.get("gen_ai.agent.name")
      or span.name
  )
  ```

---

## 3. UI Graph Derivation & Visualization Layer

### 3.1 Node Identity & Collapsing (`ui/src/components/graph/deriveGraph.ts`)
The graph engine transforms a flat array of OpenTelemetry spans into a directed acyclic graph (DAG) laid out via Dagre:

```typescript
// ui/src/components/graph/deriveGraph.ts:63-121
export function getNodeIdentity(span: Span): {
  id: string;
  label: string;
  category: SpanCategory;
  model: string | null;
} {
  // 1. Explicit Node Name override takes highest precedence
  const explicitNodeName = span.attributes?.['agentloupe.node.name'];
  if (explicitNodeName) {
    const nameStr = String(explicitNodeName);
    return {
      id: `node:${nameStr}`,
      label: nameStr,
      category: 'chain',
      model: (span.attributes?.['gen_ai.request.model'] as string) || null,
    };
  }

  const categoryInfo = getSpanCategory(span);
  const system = (span.attributes?.['gen_ai.system'] || '').toString().toLowerCase();
  const model = (span.attributes?.['gen_ai.request.model'] || '').toString();

  // 2. LLM Call identity (grouped by span.name, system, model)
  if (categoryInfo.category === 'llm') {
    const sysPart = system ? `:${system}` : '';
    const modelPart = model ? `:${model}` : '';
    return {
      id: `llm:${span.name}${sysPart}${modelPart}`,
      label: span.name,
      category: 'llm',
      model: model || null,
    };
  }

  // 3. Tool Call identity
  if (categoryInfo.category === 'tool') {
    const cleanLabel = span.name.replace(/^tools\./i, '').replace(/^call tool:\s*/i, '');
    return {
      id: `tool:${span.name}`,
      label: cleanLabel || span.name,
      category: 'tool',
      model: null,
    };
  }

  // 4. Agent identity
  if (categoryInfo.category === 'agent') {
    const cleanLabel = span.name.replace(/^agent run:\s*/i, '');
    return {
      id: `agent:${span.name}`,
      label: cleanLabel || span.name,
      category: 'agent',
      model: null,
    };
  }

  return {
    id: `${categoryInfo.category}:${span.name}`,
    label: span.name,
    category: categoryInfo.category,
    model: (span.attributes?.['gen_ai.request.model'] as string) || null,
  };
}
```

**Audit Findings (Framework Naming Assumptions in UI):**
1. **Tool Name Stripping:** `cleanLabel` strips `tools.` (LangGraph LangChain convention, e.g. `tools.fetch_weather`) and `call tool:` (PydanticAI convention, e.g. `call tool: fetch_weather`).
2. **Agent Name Stripping:** `cleanLabel` strips `agent run:` (PydanticAI v2 span name convention, e.g. `agent run: researcher`).
3. **Loop Collapsing:** ReAct loops are collapsed when successive spans produce identical `nodeId`s (`parentNodeId === childNodeId`), accumulating a call counter badge (e.g. `x14`).

### 3.2 Span Categorization (`ui/src/components/timeline/SpanBadge.tsx`)
In `getSpanCategory(span)` (lines 19–136):
- **MCP Spans:** Matches `gen_ai.system === "mcp"`, `agentloupe.mcp.tool_name`, `agentloupe.mcp.server`, or name starting with `mcp.` / `mcp_`.
- **LLM Spans:** Matches `gen_ai.operation.name` in `("chat", "text_completion", "embeddings")`, presence of `gen_ai.request.model`, `span.name` starting with `"chat "` or containing `"model request"` (PydanticAI) or `"llm"`, or `gen_ai.system` in `("openai", "anthropic")`.
- **Tool Spans:** Matches `gen_ai.operation.name === "tool"` or `span.name` starting with `"tools."`, `"call tool:"`, containing `"tool"`, or starting with `"action"`.
- **Agent Spans:** Matches `span.name` containing `"agent"`, `agentloupe.subgraph` attribute, or `span.name` starting with `"agent run:"`.
- **Chain / Node Spans:** Matches `agentloupe.node.name` attribute, or `span.name` containing `"chain"`, `"graph"`, or `"node"`.

---

## 4. Decision Rationale Extraction (`src/agentloupe/capture/rationale.py`)

AgentLoupe provides a dedicated extractor `extract_decision_rationale(output)` that parses model or node output into a structured `DecisionRationale` tuple: `(reason, selected_edge, confidence)`.

### Keyword Heuristics
The extractor scans dictionary keys (case-insensitive, normalized for dashes and underscores):
```python
# capture/rationale.py:12-24
REASON_KEYS = ("reasoning", "reason", "rationale", "explanation", "thought")
SELECTED_EDGE_KEYS = (
    "selected_edge",
    "next_node",
    "edge",
    "target_node",
    "route",
    "destination",
    "goto",
    "category",
    "action",
)
CONFIDENCE_KEYS = ("confidence", "score", "probability")
```

### Supported Object Types
- Dictionaries (`dict`)
- Pydantic models (v1 `.dict()` or v2 `.model_dump()`)
- Python `dataclasses` (`dataclasses.asdict()`)
- Custom objects with `__dict__` or `.value`
- JSON strings (`json.loads()`)
- Recursive inspection: up to 2 levels deep in nested dictionaries and lists.

**Audit Finding:** `capture/rationale.py` is **framework-agnostic** in its implementation. It does not import LangGraph or PydanticAI directly; instead, it relies on standard Python introspection protocols (`model_dump`, `dict`, `asdict`).

---

## 5. CI Baseline & Diff Engine Layer

### 5.1 Framework Detection in CI (`src/agentloupe/ci/baseline.py`)
When generating baseline files (`tests/baselines/agentloupe/*.baseline.json`), AgentLoupe auto-detects the framework:

```python
# ci/baseline.py:429-468
# 1. Detect Framework
framework = "langgraph"
has_pydantic_ai = any(
    s["gen_ai_system"] == "pydantic_ai"
    or s["attributes"].get("gen_ai.system") == "pydantic_ai"
    or "pydantic" in str(s["name"]).lower()
    or s["gen_ai_operation_name"] == "invoke_agent"
    or s["attributes"].get("gen_ai.operation.name") == "invoke_agent"
    or "gen_ai.agent.name" in s["attributes"]
    or "pydantic_ai.all_messages" in s["attributes"]
    or any(k.startswith("pydantic") for k in s["attributes"].keys())
    or "invoke_agent" in str(s["name"])
    for s in spans
)
has_crewai = any(
    s["gen_ai_system"] == "crewai"
    or s["attributes"].get("gen_ai.system") == "crewai"
    for s in spans
)
if has_pydantic_ai:
    framework = "pydantic-ai"
elif has_crewai:
    framework = "crewai"
elif any(
    s["gen_ai_system"] == "langgraph"
    or s["attributes"].get("gen_ai.system") == "langgraph"
    or s["attributes"].get("agentloupe.node.name")
    or checkpoint_rows
    for s in spans
):
    framework = "langgraph"
elif spans:
    root_name = spans[0]["name"]
    if "LangGraph" in root_name:
        framework = "langgraph"
    elif "pydantic" in root_name.lower():
        framework = "pydantic-ai"
    else:
        framework = "unknown"
else:
    framework = "unknown"
```

**Audit Finding (Framework Heuristic):** Baseline generation actively classifies spans into `"pydantic-ai"`, `"crewai"`, `"langgraph"`, or `"unknown"` using attribute fingerprints and span name substrings.

### 5.2 Node Visit Extraction (`src/agentloupe/ci/baseline.py` & `diff/engine.py`)
To construct the sequence of node visits for Myers Diff and CI golden baselines:
```python
# ci/baseline.py:503-512 & diff/engine.py:129-135
candidate_node_spans = [
    s for s in spans
    if (attrs.get("agentloupe.node.name") or op == "node")
    and op != "invoke"
    and name not in ("LangGraph", "invoke", "agentloupe")
]
```
- If explicit node spans exist, top-level node spans (`parent_span_id not in candidate_ids`) form the execution sequence.
- **Checkpoints Fallback:** If node spans are absent, LangGraph checkpoints are read:
  ```python
  node_name = meta.get("node_name") or meta.get("langgraph_node") or meta.get("node")
  ```
- **Generic Fallback:** Child spans under root where operation is not in `("chat", "execute_tool", "embeddings")` and system is not `"mcp"`.

### 5.3 Tool Call Extraction (`src/agentloupe/ci/baseline.py`)
Tool calls are identified across:
```python
# ci/baseline.py:646-657
is_mcp = (
    attrs.get("gen_ai.system") == "mcp"
    or name.startswith("mcp.")
    or "agentloupe.mcp.tool_name" in attrs
)
is_tool_op = op == "execute_tool"
has_tool_name = bool(
    attrs.get("agentloupe.tool.name")
    or attrs.get("gen_ai.tool.name")
    or attrs.get("agentloupe.mcp.tool_name")
    or attrs.get("tool.name")
)
```
Tool arguments are resolved by checking:
```python
# ci/baseline.py:692-701
raw_args = (
    attrs.get("agentloupe.mcp.arguments")
    or attrs.get("gen_ai.tool.call.arguments")
    or attrs.get("tool.call.arguments")
    or attrs.get("agentloupe.tool.input")
    or attrs.get("agentloupe.input")
    or attrs.get("arguments")
    or attrs.get("args")
    or attrs.get("inputs")
)
```

---

## 6. Anomaly Detection & Baseline Statistics

### 6.1 Node Identity in Rolling Baselines (`src/agentloupe/analysis/baseline.py`)
In `_extract_span_data(span)` (lines 277–290):
```python
explicit_node_id = attrs.get("node_id") or attrs.get("agentloupe.node_id")
if explicit_node_id:
    node_id = str(explicit_node_id)
else:
    raw_node = (
        attrs.get("agentloupe.node.name")
        or attrs.get("node_name")
        or attrs.get("gen_ai.agent.name")
        or name
    )
    subgraph = attrs.get("agentloupe.subgraph") or attrs.get("subgraph")
    if subgraph and str(subgraph).strip() and raw_node:
        node_id = f"{subgraph}:{raw_node}"
    elif raw_node:
        node_id = str(raw_node)
```
- Node identity incorporates `agentloupe.subgraph` (or `subgraph`) to isolate sub-agent loops from parent graphs.
- Falls back to `agentloupe.node.name` -> `node_name` -> `gen_ai.agent.name` -> `span.name`.

### 6.2 Runaway Loop Detection (`src/agentloupe/analysis/anomaly.py`)
In `evaluate_run_anomalies(run_id)` (lines 271–280):
- Counts span occurrences grouped by `scoped_node_id` (`f"{subgraph}:{node_name}"`).
- Flags a runaway loop warning when any single node exceeds the threshold (default: 15 visits).

---

## 7. Audit Findings & Gap Analysis

| Component | Framework-Agnostic Status | Where Framework Specifics Exist | Remediation / Contract Recommendation |
| :--- | :--- | :--- | :--- |
| **Storage / DB** | **100% Agnostic** | None. Standard virtual columns on `gen_ai.*` and `agentloupe.run_id`. | None needed. |
| **OTLP Ingestion** | **~90% Agnostic** | Server falls back to `attrs["final_result"]` and `attrs["agentloupe.output"]` for decision rationale. | Frameworks should set `agentloupe.decision.reason` directly on the span. |
| **UI DAG Derivation** | **~85% Agnostic** | Strips prefix `tools.` and `call tool:` for tools; strips `agent run:` for agents. | Frameworks should emit clean `gen_ai.tool.name` and `gen_ai.agent.name`, or standard `agentloupe.node.name`. |
| **Decision Rationale** | **~95% Agnostic** | Keyword list searches `reasoning`, `selected_edge`, `next_node`, `confidence`, etc. | Standardize on emitting `agentloupe.decision.*` attributes. |
| **CI Baseline Engine** | **~75% Agnostic** | Explicitly branches on `"pydantic"`, `"crewai"`, `"langgraph"`, `"LangGraph"`. Excludes `"LangGraph"` span names. | Standardize on `gen_ai.system` and `agentloupe.node.name`. |
| **Anomaly Engine** | **100% Agnostic** | Fully attribute-driven (`agentloupe.node.name`, `gen_ai.agent.name`, `agentloupe.subgraph`). | None needed. |

---

## 8. Conclusion

AgentLoupe's ingestion and storage engines are fundamentally attribute-driven, satisfying Master Architecture Report Decision #3. However, practical developer ergonomics have introduced helpful fallback logic across UI string parsing, rationale extraction, and CI baseline classification.

To integrate any third or fourth framework cleanly without requiring modifications to AgentLoupe's core, an adapter or instrumentor must emit the standardized semantic conventions documented in `docs/integrations/framework-integration-guide.md`.
