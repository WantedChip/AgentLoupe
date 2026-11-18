# Python, REST & WebSocket API Reference

This document provides an exhaustive reference for the AgentLoupe Python SDK, HTTP REST API, and WebSocket streaming protocols.

---

## 1. Python SDK Public API

Import public classes and helper functions directly from `agentloupe` or its submodules.

```python
import agentloupe
```

---

### 1.1 Framework Integrations

#### `agentloupe.integrations.langgraph.instrument(graph)`
Instruments a compiled LangGraph `CompiledGraph` / `Pregel` instance by attaching the `AgentLoupeCallbackHandler`.
```python
from langgraph.graph import StateGraph
from agentloupe.integrations.langgraph import instrument

workflow = StateGraph(State)
# ... add nodes and edges ...
app = workflow.compile()
instrument(app)
```
- **Parameters:**
  - `graph`: Compiled LangGraph application instance.
- **Returns:** None. In-place handler attachment.

#### `agentloupe.integrations.langgraph.AgentLoupeCallbackHandler`
LangChain / LangGraph lifecycle callback handler that translates graph node starts, LLM completions, token streams, and tool executions into OpenTelemetry spans.
```python
from agentloupe.integrations.langgraph import AgentLoupeCallbackHandler

handler = AgentLoupeCallbackHandler(
    run_id="custom-run-123",
    capture_payloads=True,
)
```

#### `agentloupe.integrations.pydantic_ai.instrument_pydantic_ai()`
Configures OpenTelemetry instrumentation for PydanticAI agents, attaching Logfire/OTel listeners and mapping agent calls to AgentLoupe span hierarchies.
```python
from agentloupe.integrations.pydantic_ai import instrument_pydantic_ai

instrument_pydantic_ai()
```

#### `CrewAILoupeAdapter` (`examples.crewai_example.adapter.CrewAILoupeAdapter`)
OpenTelemetry `SpanProcessor` (Pattern B) that normalizes `opentelemetry-instrumentation-crewai` / OpenLLMetry spans into the frozen AgentLoupe v1.0 schema:
```python
from examples.crewai_example.adapter import CrewAILoupeAdapter

CrewAILoupeAdapter.attach()
```

---

### 1.2 Checkpointing, Replay & State Forking

#### `agentloupe.capture.checkpoint_saver.AgentLoupeCheckpointer`
Delegating composite checkpointer for LangGraph. Wraps an optional underlying checkpointer while persisting state channels and checkpoints into AgentLoupe's SQLite database.
```python
from agentloupe.capture.checkpoint_saver import AgentLoupeCheckpointer

checkpointer = AgentLoupeCheckpointer(base_checkpointer=None)
app = workflow.compile(checkpointer=checkpointer)
```

#### `agentloupe.replay.export.build_run_bundle(run_id, db_path=None) -> RunBundle`
Extracts all spans, span events, decision rationales, checkpoints, and anomaly flags for a run into an in-memory `RunBundle` data structure.

#### `agentloupe.replay.export.export_run(run_id, output_path, compress=False, db_path=None) -> Path`
Serializes a run bundle to disk as a `.loupe.json` (or `.loupe.json.gz` if `compress=True`).

#### `agentloupe.replay.export.load_run_bundle(file_path) -> RunBundle`
Parses and validates a `.loupe.json` or `.loupe.json.gz` file from disk.

#### `agentloupe.replay.fork.fork_run(run_id, checkpoint_id, state_patch, db_path=None) -> ForkResult`
Clones a recorded run up to a specified `checkpoint_id`, applies a dictionary `state_patch`, and prepares a new `forked_run_id` for resumed execution.

#### `agentloupe.diff.engine.diff_runs(run_a, run_b, db_path=None) -> RunDiff`
Executes Myers Diff / LCS sequence alignment across two execution runs, identifying diverging nodes, state delta mutations, and tool argument discrepancies.

#### `agentloupe.export.export_run_to_html(run_id, output_path=None, db_path=None) -> Path`
Exports an entire run into a self-contained, single-file interactive HTML document containing an embedded offline viewer bundle.

---

### 1.3 Model Context Protocol (MCP) Tracing

#### `agentloupe.mcp.client.wrap_mcp_client(client, server_name="mcp_server")`
Wraps an MCP client instance to automatically inject W3C `traceparent` metadata into outgoing JSON-RPC calls (`params._meta`) and emit client-side tool execution spans.

#### `agentloupe.mcp.client.wrap_mcp_tool_call(tool_func, server_name="mcp_server")`
Decorator or wrapper for individual MCP tool calls.

#### `agentloupe.mcp.server_instrumentation.instrument_mcp_server(server, server_name="mcp_server")`
Instruments a Python MCP server (FastMCP or standard server) to extract incoming `traceparent` context and link server child spans to the parent pipeline trace.

---

### 1.4 Session Grouping & Redaction

#### `agentloupe.session.session(session_id=None, session_label=None)`
Context manager for grouping multiple agent runs (e.g. conversational multi-turn threads) under a unified `session_id`.
```python
from agentloupe import session

with session(session_id="chat-user-42", session_label="Support Ticket #802"):
    app.invoke(...)
```

#### `agentloupe.redaction.redact_text(text: str) -> str`
Applies pre-storage regex masking to strip email addresses, phone numbers, credit card numbers, IP addresses, and secret tokens (`sk-...`).

---

### 1.5 Full-Text Search

#### `agentloupe.search.search(query, db_path=None, limit=20, offset=0) -> SearchResponse`
Executes Okapi BM25 ranked lexical full-text search across span attributes, prompts, completions, and decision rationales using SQLite FTS5.
```python
from agentloupe.search import search

results = search("database connection timeout", limit=10)
for match in results.results:
    print(f"Match in span {match.span_id}: score={match.score}")
```

---

### 1.6 Pluggable LLM-as-Judge

#### `agentloupe.judge.register_judge(name: str, evaluator: JudgeEvaluator)`
Registers a custom LLM judge implementation in the in-memory judge registry.
```python
from agentloupe.judge import JudgeEvaluator, JudgeContext, JudgeResult, register_judge

class ToneJudge:
    async def evaluate(self, ctx: JudgeContext) -> JudgeResult:
        return JudgeResult(score=1.0, label="polite", rationale="Tone was friendly.")

register_judge("tone_eval", ToneJudge())
```

#### `agentloupe.judge.run_judge_evaluation(span_id, judge_name=None, rubric=None, model=None, db_path=None)`
Executes an on-demand judge evaluation against a target span, persisting the verdict as an immutable linked `gen_ai.evaluation` child span.

---

### 1.7 Continuous Integration & Baselines

#### `@pytest.mark.agentloupe_baseline(baseline_path=None, fail_on_structural=True, ...)`
Pytest decorator bundled in the `agentloupe` pytest plugin. Automatically captures the execution of a test agent and compares it against a committed `.baseline.json` golden file.
```python
import pytest

@pytest.mark.agentloupe_baseline("tests/baselines/agentloupe/router.baseline.json")
def test_router_pipeline():
    result = run_router_pipeline()
    assert result["status"] == "complete"
```

#### `agentloupe.ci.extract_baseline(run_id, db_path=None, include_rationale=True, include_tool_args=False) -> BaselineDoc`
Extracts a normalized, deterministic baseline document from a recorded run.

#### `agentloupe.ci.compare_runs(baseline, candidate, config=None, db_path=None) -> CIDiffResult`
Programmatically compares a candidate run against a baseline document.

---

### 1.8 Server Lifecycle Management

#### `agentloupe.server.launcher.ensure_server_running(host="127.0.0.1", port=8000, db_path=None)`
Checks if the local background server is responsive; if not, spawns the server as a detached background process and waits for health check confirmation.

#### `agentloupe.server.launcher.stop_server(host="127.0.0.1", port=8000)`
Sends a graceful shutdown request (`POST /shutdown`) to terminate the running server.

#### `agentloupe.server.app.create_app(db_path=None) -> FastAPI`
Factory function creating the configured FastAPI application instance.

---

## 2. REST API Reference

The AgentLoupe server exposes standard RESTful endpoints on `http://127.0.0.1:8000`.

### 2.1 Telemetry Ingestion

#### `POST /v1/traces`
Standard OpenTelemetry OTLP/HTTP ingestion endpoint.
- **Headers:**
  - `Content-Type: application/json` or `Content-Type: application/x-protobuf`
- **Body:** OTLP `ExportTraceServiceRequest` payload containing resource spans, scope spans, and attributes.
- **Response:**
  - `200 OK`: `{"partialSuccess": {}}`

---

### 2.2 Health & Daemon Control

#### `GET /health` / `GET /api/health`
Check server health and version.
- **Response:** `200 OK`
```json
{
  "status": "ok",
  "version": "0.1.0",
  "db_path": "C:\\workspace\\.agentloupe\\traces.db",
  "uptime_seconds": 142.5
}
```

#### `POST /shutdown`
Request graceful termination of the local background daemon.
- **Response:** `200 OK` `{"message": "Server shutting down..."}`

---

### 2.3 Spans & Traces

#### `GET /api/spans`
Query spans using deterministic keyset pagination.
- **Query Parameters:**
  - `since_cursor` (`string`, optional): Keyset cursor in format `<start_time_unix_nano>:<span_id>`.
  - `limit` (`integer`, default: 100, max: 1000): Number of spans to retrieve.
  - `run_id` (`string`, optional): Filter spans by run identifier.
  - `system` (`string`, optional): Filter by `gen_ai.system` (e.g. `langgraph`, `pydantic_ai`, `crewai`).
  - `model` (`string`, optional): Filter by model name.
  - `status` (`string`, optional): Filter by status (`OK`, `ERROR`, `UNSET`).
- **Response:** `200 OK`
```json
{
  "spans": [
    {
      "span_id": "3f8e4a9b2c1d0e5f",
      "trace_id": "a1b2c3d4e5f60718293a4b5c6d7e8f90",
      "parent_span_id": null,
      "name": "supervisor",
      "kind": "INTERNAL",
      "start_time": 1731940000000000000,
      "end_time": 1731940000120000000,
      "duration_ms": 120.0,
      "status": "OK",
      "run_id": "run_20261118_101",
      "attributes": {
        "gen_ai.system": "langgraph",
        "agentloupe.node.name": "supervisor"
      }
    }
  ],
  "next_cursor": "1731940000120000000:3f8e4a9b2c1d0e5f",
  "has_more": false
}
```

#### `GET /api/spans/{span_id}`
Retrieve a single span by ID.

#### `GET /api/spans/{span_id}/details`
Retrieve a single span with attached events, child spans, and associated decision rationales.

---

### 2.4 Runs, Export & Import

#### `GET /api/runs/{run_id}/export`
Export a run as a raw JSON bundle.

#### `GET /api/runs/{run_id}/export/html`
Download a self-contained, single-file HTML report of the run for offline distribution.

#### `POST /api/runs/import`
Import a `.loupe.json` run bundle into the local SQLite store.
- **Body:** JSON `RunBundle` payload.
- **Response:** `200 OK` `{"imported_run_id": "run_20261118_101", "span_count": 14}`

#### `GET /api/runs/diff`
Compare two runs via Myers Diff.
- **Query Parameters:**
  - `run_a` (`string`, required): Baseline run ID.
  - `run_b` (`string`, required): Candidate run ID.
- **Response:** `200 OK` JSON `RunDiff` object.

#### `POST /api/runs/{run_id}/fork`
Fork a run from a checkpoint.
- **Body:**
```json
{
  "checkpoint_id": "cp-step-2",
  "state_patch": {"pending_action": "override_tool_call"}
}
```
- **Response:** `200 OK` `{"forked_run_id": "run_fork_9921", "checkpoint_id": "cp-step-2"}`

---

### 2.5 Rationales, Anomalies & Search

#### `GET /api/runs/{run_id}/rationales`
List all decision rationales recorded for a run.

#### `GET /api/runs/{run_id}/anomalies`
Evaluate and return statistical anomaly flags (cost spikes, latency spikes, runaway loops) for a run.

#### `GET /api/anomalies/config`
Return current anomaly detection parameters and thresholds.

#### `GET /api/search`
Perform lexical Okapi BM25 full-text search across all spans and rationales.
- **Query Parameters:**
  - `q` (`string`, required): Search keyword query.
  - `limit` (`integer`, default: 20): Result limit.
  - `offset` (`integer`, default: 0): Pagination offset.

---

### 2.6 Interactive Playground & LLM Judge

#### `POST /api/runs/{run_id}/spans/{span_id}/playground`
Re-fire a completion span with modified prompt text, temperature, or model parameters.
- **Body:**
```json
{
  "prompt": "Summarize in 3 bullet points instead.",
  "model": "gpt-4o-mini",
  "temperature": 0.2
}
```
- **Response:** `200 OK` `PlaygroundResponse` object containing the re-fired completion and usage metrics.

#### `GET /api/judge/config`
List registered LLM-as-judge evaluators and active provider models.

#### `POST /api/traces/{trace_id}/spans/{span_id}/judge`
Trigger an on-demand LLM evaluation against a specific span.
- **Body:**
```json
{
  "judge_name": "openai",
  "rubric": "factual_correctness",
  "model": "gpt-4o-mini"
}
```

---

## 3. WebSocket Streaming API Reference

The WebSocket interface streams execution telemetry in real time to connected browser UI clients, IDE extensions, and monitoring tools.

### Endpoint
```
ws://127.0.0.1:8000/ws/stream
```
*(Also aliased at `/ws/traces`)*

### Protocol Flow

```mermaid
sequenceDiagram
    participant Client as Browser UI / VS Code
    participant Server as AgentLoupe Server (:8000)

    Client->>Server: Connect (WebSocket)
    Server-->>Client: {"type": "hello", "version": "0.1.0"}
    Server-->>Client: {"type": "backlog", "spans": [...]}
    loop Live Pipeline Execution
        Server-->>Client: {"type": "span", "data": {...}}
        Server-->>Client: {"type": "span_event", "data": {...}}
        Server-->>Client: {"type": "decision_rationale", "data": {...}}
    end
    Client->>Server: {"type": "ping"}
    Server-->>Client: {"type": "pong"}
```

### Event Message Schemas

#### 1. `hello`
Sent immediately upon connection:
```json
{
  "type": "hello",
  "version": "0.1.0",
  "server_time_unix_ms": 1731940000000
}
```

#### 2. `backlog`
Transmits the most recent spans to populate UI state immediately upon connection:
```json
{
  "type": "backlog",
  "spans": [...]
}
```

#### 3. `span`
Broadcast whenever an OpenTelemetry span is ingested:
```json
{
  "type": "span",
  "data": {
    "span_id": "3f8e4a9b2c1d0e5f",
    "trace_id": "a1b2c3d4e5f60718293a4b5c6d7e8f90",
    "parent_span_id": null,
    "name": "supervisor",
    "start_time": 1731940000000000000,
    "end_time": 1731940000120000000,
    "status": "OK",
    "run_id": "run_20261118_101",
    "attributes": {
      "gen_ai.system": "langgraph",
      "agentloupe.node.name": "supervisor"
    }
  }
}
```

#### 4. `decision_rationale`
Broadcast when a routing justification is recorded or extracted:
```json
{
  "type": "decision_rationale",
  "data": {
    "run_id": "run_20261118_101",
    "span_id": "3f8e4a9b2c1d0e5f",
    "node_name": "supervisor",
    "selected_edge": "researcher",
    "rationale": "User query requested data research.",
    "confidence": 0.95
  }
}
```

#### 5. `anomaly_flag`
Broadcast when a statistical spike or runaway loop is detected:
```json
{
  "type": "anomaly_flag",
  "data": {
    "run_id": "run_20261118_101",
    "span_id": "3f8e4a9b2c1d0e5f",
    "flag_type": "SPIKE_LATENCY",
    "severity": "WARNING",
    "message": "Node latency 1850ms exceeded baseline threshold."
  }
}
```
