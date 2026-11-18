# Core Concepts & Architecture

AgentLoupe is an OpenTelemetry-native, zero-infrastructure debugger engineered specifically for the non-deterministic, cyclical, and multi-step nature of modern multi-agent LLM systems.

This document explains the architectural principles, telemetry models, and engineering algorithms powering AgentLoupe.

---

## 1. OpenTelemetry-Native Telemetry Model

Traditional LLM debugging tools often invent proprietary JSON payloads or bespoke protocol events. When you change tools or deploy to production, your instrumentation must be completely rewritten.

AgentLoupe is built **100% on OpenTelemetry (OTel)**, the CNCF industry standard for distributed tracing.

```
┌────────────────────────────────────────────────────────┐
│ OpenTelemetry Span Hierarchy                           │
│                                                        │
│ [Trace: run_20261118_01]                               │
│  └─ [Span: supervisor]                                 │
│      ├─ [Span: gen_ai.call (model: gpt-4o)]            │
│      │   ├─ [Event: gen_ai.content.first_chunk (TTFT)] │
│      │   └─ [Event: gen_ai.content.chunk (batch 50)]   │
│      └─ [Span: researcher]                             │
│          └─ [Span: execute_tool (KnowledgeBaseSearch)] │
│              └─ [Span: mcp.tool_call (MCP Remote)]     │
└────────────────────────────────────────────────────────┘
```

### 1.1 Semantic Conventions (`gen_ai.*` and `code.*`)
AgentLoupe implements the official OpenTelemetry GenAI Semantic Conventions (`v1.42.0+`, maintained locally in `src/agentloupe/otel/semconv.py` to protect against upstream breaking renames):
- `gen_ai.operation.name`: Identifies the operation type (e.g. `chat`, `invoke_agent`, `execute_tool`).
- `gen_ai.request.model` & `gen_ai.response.model`: Capture the requested model and the provider's resolved model identifier.
- `gen_ai.usage.input_tokens` & `gen_ai.usage.output_tokens`: Track exact token consumption reported by LLM providers.
- `gen_ai.tool.name`, `gen_ai.tool.call.arguments`, `gen_ai.tool.call.result`: Capture function invocations and responses.

### 1.2 Streaming Granularity & TTFT
During token streaming, logging every single token creates overwhelming overhead. AgentLoupe employs an intelligent chunking policy:
- **Token #1:** Emits a `gen_ai.content.first_chunk` span event instantly, calculating **Time to First Token (TTFT)**.
- **Batching:** Emits streaming progress events every **50 tokens** or **500 milliseconds**.
- **Stream Completion:** Emits the final token totals and full aggregated text payload upon completion.

### 1.3 Namespace Partitioning
To prevent collisions with future OpenTelemetry standards:
- Standard fields strictly adhere to official `gen_ai.*` and `code.*` conventions.
- Custom extensions are strictly namespaced under **`agentloupe.*`** (e.g. `agentloupe.node.name`, `agentloupe.decision.reason`, `agentloupe.run_id`, `agentloupe.mcp.*`).

---

## 2. Dynamic DAG Derivation

Distributed tracing trees are typically rendered as flat timelines. However, multi-agent systems represent **state machines** and **directed acyclic graphs (DAGs)**. AgentLoupe's UI engine dynamically transforms raw OpenTelemetry spans into an interactive graph.

```mermaid
flowchart LR
    Start([Start]) --> Supervisor["supervisor<br/>(Planner Node)"]
    Supervisor -->|Route: Research| Researcher["researcher<br/>(Specialist Node)"]
    Supervisor -->|Route: Finalize| Finalizer["finalizer<br/>(Output Node)"]
    Researcher --> Tool["execute_tool<br/>(Search)"]
    Tool --> Supervisor
    Finalizer --> End([End])
```

### 2.1 Parent-Child Lineage & Edge Resolution
- Every node in the execution graph is identified by `agentloupe.node.name` (or `span.name`).
- Edges are derived from parent-child span lineages and temporal sequencing across the pipeline.
- Conditional branches attach `agentloupe.decision.selected_edge` to indicate which transition was activated.

### 2.2 ReAct Loop Collapsing
In autonomous ReAct (Reason + Act) agents, a loop may execute 15–30 iterations between the agent node and tool execution. Displaying 30 separate nodes in a graph creates unreadable visual sprawl.

AgentLoupe collapses consecutive cycles sharing the same identity `(span.name, gen_ai.system)`:
- Renders as a single node card in the DAG with an **execution counter badge** (e.g. `x14`).
- Shows an active glowing pulse while iterations are underway.
- Clicking the collapsed node in the UI expands all individual iterations in the timeline.

### 2.3 Topological Auto-Layout
Graphs are rendered using `@xyflow/react` (React Flow v12) paired with **ELKjs** (Eclipse Layout Kernel). The layout engine automatically balances hierarchical ranks, optimizes port routing, and minimizes edge crossings.

---

## 3. Decision Rationale Capture ("The Why")

Standard APM tools record *what* happened: *Node A called Node B*. But in autonomous agent architectures, the critical question is *why* the router chose Node B over Node C.

AgentLoupe elevates **decision rationales** to first-class citizens:

```
┌────────────────────────────────────────────────────────┐
│ Decision Rationale Record                              │
│                                                        │
│ Node: "supervisor"                                     │
│ Selected Edge: "researcher"                            │
│ Confidence: 0.94                                       │
│ Rationale: "User query involves Q3 numerical figures;   │
│             routing to research specialist for data    │
│             retrieval before drafting summary."        │
└────────────────────────────────────────────────────────┘
```

### 3.1 Explicit Attributes
When frameworks support explicit rationale logging, AgentLoupe captures:
- `agentloupe.decision.selected_edge`: The destination node chosen.
- `agentloupe.decision.reason`: The natural-language justification.
- `agentloupe.decision.confidence`: A numeric score between `0.0` and `1.0`.

### 3.2 Pragmatic Heuristic Extraction
When frameworks output structured JSON or manager delegation thoughts (such as LangGraph routing dictionaries, PydanticAI model outputs, or CrewAI manager delegation thoughts), AgentLoupe automatically extracts rationales using audited fallback patterns:
- Checking output dictionaries for keys such as `reason`, `rationale`, `thought`, `explanation`, or `justification`.
- Normalizing manager delegation thoughts in CrewAI from task outputs.
- Storing extracted rationales in a dedicated SQLite `decision_rationale` table, indexed with **FTS5** full-text search.

---

## 4. Model Context Protocol (MCP) Tracing

Anthropic's **Model Context Protocol (MCP)** standardizes client-server communication for tools, prompts, and resources. However, MCP runs over separate transport layers (STDIO or Server-Sent Events / SSE), often breaking distributed trace context.

AgentLoupe provides end-to-end MCP observability:

```mermaid
sequenceDiagram
    participant Agent as Agent Application
    participant MCPClient as AgentLoupe MCP Wrapper
    participant MCPServer as Remote MCP Server

    Agent->>MCPClient: tool_call("search_files", {query: "logs"})
    Note over MCPClient: Injects W3C traceparent into params._meta (SEP-414)
    MCPClient->>MCPServer: JSON-RPC tools/call (with _meta)
    MCPServer-->>MCPClient: JSON-RPC result
    Note over MCPClient: Emits span with agentloupe.mcp.* attributes
    MCPClient-->>Agent: Return tool result
```

### 4.1 Trace Context Propagation (SEP-414)
AgentLoupe implements the MCP distributed tracing proposal:
- Injects standard W3C `traceparent` headers into the JSON-RPC request metadata: `params._meta.traceparent`.
- If the downstream MCP server is instrumented with AgentLoupe's `MCPTracingServerMiddleware`, it extracts the `traceparent` and links remote server child spans directly into the parent trace.

### 4.2 Universal Blackbox Wrapper
Even if you do not control the remote MCP server source code, AgentLoupe's client wrapper (`wrap_mcp_client` or `wrap_mcp_tool_call`) intercepts outgoing JSON-RPC calls on the client side:
- Captures `mcp.method`, `mcp.server.name`, and arguments.
- Nests remote tool invocations directly beneath the calling agent node in the AgentLoupe UI.

---

## 5. Offline Replay, Checkpointing & State Forking

Debugging non-deterministic agents requires the ability to freeze time, examine state, and explore alternate branches.

```
Original Run:    [A] ──► [B] ──► [C] (Bug occurred here)
                              │
Forked Run:                   └─► [C'] (State modified: retry with new prompt)
```

### 5.1 Self-Contained `.loupe.json` Run Bundles
AgentLoupe exports complete execution runs into portable `.loupe.json` files:
- Contains all spans, span events, decision rationales, checkpoints, and anomaly flags.
- Completely self-contained: share with teammates or attach to bug reports without database dependencies.
- Supports transparent gzip compression (`.loupe.json.gz`).

### 5.2 Delegating Composite Checkpointer
For LangGraph workflows, `AgentLoupeCheckpointer` wraps any underlying checkpointer (Postgres, Redis, Memory):
- Transparently persists full channel state and node checkpoints to SQLite.
- Enables time-travel inspection of exact state dictionaries before and after every node execution.

### 5.3 Myers Diff Tree Comparison
AgentLoupe implements the **Myers Diff (LCS)** algorithm to compare two execution runs:
- Aligns execution paths chronologically.
- Pinpoints exact divergence: which edge deviated, what state values changed, and which tool arguments drifted.

### 5.4 Live Breakpoints & State Forking
Through the REST API (`POST /api/runs/{run_id}/fork`) or UI:
- Set breakpoints on specific graph nodes.
- Intercept the workflow, inspect pending state, modify state variables, and resume execution down a new branch.

---

## 6. Zero-Infrastructure Guarantee

Many developer tools claim to be "developer-friendly" yet require running Docker Compose stacks with PostgreSQL, Redis, ClickHouse, and backend daemons.

AgentLoupe enforces a strict **Zero-Infrastructure Guarantee**:

| Requirement | Traditional APM Tools | AgentLoupe |
| :--- | :--- | :--- |
| **Prerequisites** | Docker, Docker Compose, Node.js, Go | Standard Python (`uv` or `pip`) |
| **Database** | PostgreSQL / ClickHouse / Redis | Embedded SQLite (WAL mode) |
| **Server Setup** | Manual server startup and daemonization | Lazy background daemon (auto-starts on demand) |
| **Server Teardown**| Persistent background processes | Automatic shutdown after 30m idle timeout |
| **Reset State** | Complex database migration commands | `rm -rf .agentloupe/` |
| **Telemetry Privacy**| Requires SaaS accounts or cloud egress | 100% local, zero phone-home, air-gapped ready |

### 6.1 SQLite WAL Mode + Virtual Columns
- **Write-Ahead Logging (WAL):** Allows concurrent readers and writers without database locking conflicts.
- **Generated Virtual Columns:** High-frequency query targets (`gen_ai.request.model`, `gen_ai.operation.name`, `gen_ai.system`) are stored as generated columns with B-Tree indexes, achieving single-digit millisecond query times across tens of thousands of spans.

### 6.2 Lazy Background Server Lifecycle
- Telemetry exporters attempt to send spans to `http://localhost:8000/v1/traces`.
- If the server is not running, `LazyServerSpanExporter` uses platform-native detached processes to spawn the FastAPI daemon in the background.
- An atomic timestamp in `.agentloupe/server.lock` tracks server activity; after **30 minutes of inactivity** (zero spans received and zero open WebSocket connections), the server cleanly shuts down.

---

## 7. Anomaly Detection & Statistical Guardrails

Agent loops can accidentally spiral into runaway token-burning cycles. AgentLoupe incorporates real-time anomaly detection powered by **Welford's $O(1)$ online algorithm**:

- **Running Statistics:** Computes incremental mean and variance for latency, token counts, and USD cost per node without storing historical arrays.
- **Statistical Spike Detection:** Flags any node execution exceeding $k = 3.0\sigma$ ($3$ standard deviations above running mean) as a warning anomaly.
- **Runaway Loop Detection:** Evaluates graph visit frequencies; warns at 15 visits and raises critical alerts at 30 visits to prevent accidental multi-dollar billing runaway.
- **Non-Blocking Advisory:** Anomalies are purely advisory diagnostics; they never interrupt or crash your running pipeline.

---

## 8. Privacy, Security & Client-Side Redaction

Developer observability tools regularly inspect sensitive prompts, proprietary customer data, and system prompts. AgentLoupe enforces strict security:

1. **Pre-Storage Redaction:** Deterministic regex masking permanently sanitizes sensitive data before writing to disk:
   - Email addresses (`[REDACTED_EMAIL]`)
   - Phone numbers (`[REDACTED_PHONE]`)
   - IP addresses (`[REDACTED_IP]`)
   - Credit card numbers (`[REDACTED_CARD]`)
   - API keys and tokens (`[REDACTED_SECRET]`)
2. **Zero Phone-Home:** AgentLoupe contains **zero analytics, zero tracking beacons, and zero telemetry reporting**. No data ever leaves your local machine unless you explicitly configure an external OpenTelemetry Collector or Grafana backend.
3. **Air-Gapped Ready:** Operates seamlessly on offline developer workstations and secure enterprise enclaves.
