# AgentLoupe OpenTelemetry Span & Attribute Reference

**Version:** 1.0 (Freeze)  
**Parent Milestone:** Phase v1.0 — Stable Public Release  
**Status:** Frozen Contract  
**Last Updated:** November 2026  

---

## 1. Executive Summary & Stability Guarantee

AgentLoupe is an OpenTelemetry-native local debugger and observability engine for multi-agent LLM pipelines. This document serves as the **authoritative, versioned wire format contract** for all telemetry ingested, processed, stored, and exported by AgentLoupe.

### Key Tenets
1. **OTel-Native Foundation:** Where standard OpenTelemetry semantic conventions exist (such as `gen_ai.*` and `code.*`), AgentLoupe adopts them directly. GenAI semantic conventions are pinned against OpenTelemetry GenAI Semantic Conventions `v1.42.0+` (mirrored in `src/agentloupe/otel/semconv.py`).
2. **Explicit Namespace Partitioning:** All AgentLoupe-specific capabilities (e.g. decision rationale capture, MCP tool call nesting, runtime anomalies, session grouping, and judge evaluations) are strictly namespaced under the `agentloupe.*` prefix to eliminate naming collisions with future upstream OpenTelemetry standards.
3. **Postel's Law (Robustness Principle):**
   - **Permissive Ingestion at Runtime:** The ingestion layer (`/v1/traces`, `/api/spans`, SQLite storage, and WebSocket streaming) accepts telemetry flexibly, tolerating missing optional attributes, extra vendor fields, and mild schema variations without dropping spans or aborting pipelines.
   - **Strict Validation in CI:** Test suites, baseline comparators, and automated integration pipelines validate traces strictly against `schema/agentloupe-otel-v1.schema.json`.
4. **Wire Format Stability Guarantee:** From AgentLoupe v1.0.0 onward, no breaking change to the attributes, wire types, required status, or semantics documented below will occur without a major version bump (v2.0.0+), governed by [Stability Policy](stability-policy.md).

---

## 2. Core Span Data Model

AgentLoupe spans represent individual units of execution (agent runs, graph nodes, model completions, tool calls, and judge evaluations). They correspond directly to the SQLite `spans` table, the `/api/spans` paginated API, WebSocket messages, and exported `.loupe.json` run bundles.

| Field Name | Type | Presence | Description | Example Value |
| :--- | :--- | :--- | :--- | :--- |
| `trace_id` | `string` | **Required** | Globally unique 16-byte OpenTelemetry trace identifier formatted as a 32-character lowercase hex string. | `"4bf92f3577b34da6a3ce929d0e0e4736"` |
| `span_id` | `string` | **Required** | Globally unique 8-byte OpenTelemetry span identifier formatted as a 16-character lowercase hex string. | `"00f067aa0ba902b7"` |
| `parent_span_id` | `string \| null` | Optional | Identifier of the parent span. `null` for root spans of an execution tree. | `"5fb397be34d23b0f"` |
| `name` | `string` | **Required** | Human-readable name of the operation (e.g., node name, tool name, or `"chat gpt-4o"`). | `"supervisor_agent"` |
| `kind` | `string` | Optional (default: `"INTERNAL"`) | Standard OTel span kind: `"INTERNAL"`, `"SERVER"`, `"CLIENT"`, `"PRODUCER"`, `"CONSUMER"`, or `"UNSPECIFIED"`. | `"INTERNAL"` |
| `start_time` | `integer` | **Required** | Start timestamp represented in nanoseconds since Unix epoch (UTC). | `1700000000000000000` |
| `end_time` | `integer \| null` | Optional | End timestamp in nanoseconds since Unix epoch (UTC). `null` for active/in-progress spans. | `1700000001500000000` |
| `status` | `string` | Optional (default: `"UNSET"`) | Standard OpenTelemetry status code: `"UNSET"`, `"OK"`, or `"ERROR"`. | `"OK"` |
| `status_message` | `string \| null` | Optional | Error description or diagnostic message when status is `"ERROR"`. | `"Rate limit exceeded (HTTP 429)"` |
| `resource` | `object` | Optional (default: `{}`) | Key-value mapping of resource-level attributes identifying the host, process, or service. | `{"service.name": "support-agent"}` |
| `attributes` | `object` | **Required** (default: `{}`) | Key-value dictionary containing standard GenAI conventions and AgentLoupe extensions. | `{"gen_ai.system": "openai"}` |
| `run_id` | `string` | Optional (default: `trace_id`) | AgentLoupe execution run identifier grouping all spans in an agent invocation. | `"run-20261118-01"` |
| `events` | `array[SpanEvent]` | Optional (default: `[]`) | Chronological list of timestamped events attached to the span. | `[{"name": "gen_ai.content.prompt", ...}]` |

---

## 3. Core Span Event Data Model

Span events record discrete, point-in-time occurrences during a span's lifetime (such as prompts, streaming chunks, and completion texts).

| Field Name | Type | Presence | Description | Example Value |
| :--- | :--- | :--- | :--- | :--- |
| `name` | `string` | **Required** | Standard event name identifying the occurrence. | `"gen_ai.content.prompt"` |
| `timestamp` | `integer` | **Required** | Event occurrence timestamp in nanoseconds since Unix epoch (UTC). | `1700000000150000000` |
| `attributes` | `object` | Optional (default: `{}`) | Key-value metadata associated with the event. | `{"content": "Analyze user input"}` |

### Standard GenAI Span Events

| Event Name | Key Event Attributes | Purpose | Emitted By |
| :--- | :--- | :--- | :--- |
| `gen_ai.content.prompt` | `content` (`string`), `role` (`string`) | Full prompt or input messages sent to the foundation model. | LangGraph, PydanticAI, Dispatch |
| `gen_ai.content.completion` | `content` (`string`), `role` (`string`) | Final output or response text returned by the model. | LangGraph, PydanticAI, Dispatch |
| `gen_ai.content.first_chunk` | `ttft_ms` (`number`), `token_count` (`integer`), `chunk` (`string`) | Emitted on token #1 to record Time to First Token (TTFT). | Streaming callbacks |
| `gen_ai.content.chunk_progress`| `token_count` (`integer`), `elapsed_ms` (`number`), `chunk` (`string`) | Batched progress update emitted every 50 tokens or 500 ms. | Streaming callbacks |
| `gen_ai.content.chunk` | `chunk` (`string`), `index` (`integer`) | Individual token chunk emitted during live streaming. | Streaming callbacks |
| `gen_ai.content.batch` | `batch_size` (`integer`), `messages` (`array`) | Batched multi-prompt or parallel message transmission. | Batch handlers |

---

## 4. Comprehensive Attribute Reference Table

The following table catalogs every attribute AgentLoupe reads or writes.

### Column Definitions
- **Attribute Name:** The exact wire key string.
- **Type:** JSON wire data type (`string`, `integer`, `number`, `boolean`, `array`, `object`).
- **Req / Opt:** Whether the attribute is required on relevant spans or optional.
- **Example Value:** Concrete example value.
- **Standard / Extension:** Mapping to OTel `gen_ai.*` (v1.42.0+ / v0.1.0 standalone), `code.*`, or `agentloupe.*` custom extension.
- **Code Reference:** Primary source files where the attribute is read or written.
- **Description & Semantics:** Functional role within AgentLoupe.

| Attribute Name | Type | Req / Opt | Example Value | Standard / Extension | Code Reference | Description & Semantics |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **`gen_ai.system`** | `string` | Required* | `"openai"` | OTel `gen_ai.*` | `otel/semconv.py`, `integrations/langgraph.py`, `storage/schema.sql` | Provider or system identifier (e.g. `"openai"`, `"anthropic"`, `"langgraph"`, `"pydantic_ai"`, `"crewai"`, `"mcp"`, `"ollama"`). Indexed in SQLite virtual columns. |
| **`gen_ai.operation.name`** | `string` | Required* | `"chat"` | OTel `gen_ai.*` | `otel/semconv.py`, `integrations/langgraph.py`, `storage/schema.sql` | Operation category (e.g. `"chat"`, `"completion"`, `"text_completion"`, `"embeddings"`, `"generate_content"`, `"execute_tool"`, `"node"`, `"chain"`, `"invoke"`). Indexed in SQLite virtual columns. |
| **`gen_ai.request.model`** | `string` | Optional | `"gpt-4o"` | OTel `gen_ai.*` | `otel/semconv.py`, `integrations/langgraph.py`, `storage/schema.sql` | Target foundation model requested. Indexed in SQLite virtual columns for instant filtering. |
| **`gen_ai.request.temperature`** | `number` | Optional | `0.7` | OTel `gen_ai.*` | `otel/semconv.py`, `integrations/langgraph.py`, `server/app.py` | Model sampling temperature parameter. |
| **`gen_ai.request.top_p`** | `number` | Optional | `0.95` | OTel `gen_ai.*` | `otel/semconv.py`, `server/app.py`, `ui/src/types/playground.ts` | Nucleus sampling probability cutoff parameter. |
| **`gen_ai.request.max_tokens`** | `integer` | Optional | `4096` | OTel `gen_ai.*` | `otel/semconv.py`, `integrations/langgraph.py`, `server/app.py` | Maximum generation tokens requested for completion. |
| **`gen_ai.request.presence_penalty`** | `number` | Optional | `0.0` | OTel `gen_ai.*` | `otel/semconv.py` | Presence penalty parameter discouraging topic repetition. |
| **`gen_ai.request.frequency_penalty`** | `number` | Optional | `0.0` | OTel `gen_ai.*` | `otel/semconv.py` | Frequency penalty parameter discouraging word repetition. |
| **`gen_ai.request.stop_sequences`** | `array[string]` | Optional | `["\n\n", "User:"]` | OTel `gen_ai.*` | `otel/semconv.py` | Array of stop sequences halting model generation. |
| **`gen_ai.response.id`** | `string` | Optional | `"chatcmpl-9xyz123"` | OTel `gen_ai.*` | `otel/semconv.py` | Unique response identifier returned by foundation model API provider. |
| **`gen_ai.response.model`** | `string` | Optional | `"gpt-4o-2024-05-13"` | OTel `gen_ai.*` | `otel/semconv.py`, `ui/src/types/playground.ts` | Actual foundation model version utilized for generating the completion. |
| **`gen_ai.response.finish_reasons`** | `array[string]` | Optional | `["stop"]` | OTel `gen_ai.*` | `otel/semconv.py` | Reason(s) generation terminated (e.g. `"stop"`, `"length"`, `"tool_calls"`, `"content_filter"`). |
| **`gen_ai.response.time_to_first_token_ms`** | `number` | Optional | `142.5` | OTel `gen_ai.*` | `otel/semconv.py`, `integrations/langgraph.py` | Latency in milliseconds from request dispatch to first streaming token (TTFT). |
| **`gen_ai.usage.input_tokens`** | `integer` | Optional | `1250` | OTel `gen_ai.*` | `otel/semconv.py`, `integrations/langgraph.py`, `analysis/baseline.py` | Count of prompt tokens processed and billed. |
| **`gen_ai.usage.output_tokens`** | `integer` | Optional | `340` | OTel `gen_ai.*` | `otel/semconv.py`, `integrations/langgraph.py`, `analysis/baseline.py` | Count of completion tokens generated and billed. |
| **`gen_ai.usage.total_tokens`** | `integer` | Optional | `1590` | OTel `gen_ai.*` | `otel/semconv.py`, `integrations/langgraph.py`, `analysis/baseline.py` | Aggregate sum of input and output tokens for the span. |
| **`gen_ai.usage.cost`** / **`gen_ai.usage.cost_usd`** | `number` | Optional | `0.015` | OTel `gen_ai.*` / Ext | `analysis/baseline.py`, `ui/src/lib/pricing.ts` | Estimated financial cost of the span execution in USD. |
| **`gen_ai.aggregated_usage.input_tokens`** | `integer` | Optional | `5200` | OTel `gen_ai.*` | `analysis/baseline.py` | Aggregated input tokens accumulated across an entire pipeline run. |
| **`gen_ai.aggregated_usage.output_tokens`** | `integer` | Optional | `1450` | OTel `gen_ai.*` | `analysis/baseline.py` | Aggregated output tokens accumulated across an entire pipeline run. |
| **`gen_ai.prompt`** | `string` | Optional | `"Translate to French"` | OTel `gen_ai.*` | `judge/service.py`, `search/indexer.py`, `services/llm_dispatch.py` | Canonical prompt text payload extracted for indexing, playground, and evaluation. |
| **`gen_ai.completion`** | `string` | Optional | `"Traduire en français"` | OTel `gen_ai.*` | `judge/service.py`, `search/indexer.py`, `services/llm_dispatch.py` | Canonical completion text payload extracted for indexing, playground, and evaluation. |
| **`gen_ai.input.messages`** | `string \| array` | Optional | `[{"role":"user","content":"Hi"}]` | OTel `gen_ai.*` | `integrations/pydantic_ai.py`, `search/indexer.py` | Serialized conversational input messages presented to the model. |
| **`gen_ai.output.messages`** | `string \| array` | Optional | `[{"role":"assistant","content":"Hey"}]` | OTel `gen_ai.*` | `integrations/pydantic_ai.py`, `search/indexer.py` | Serialized conversational output messages produced by the model. |
| **`gen_ai.tool.name`** | `string` | Optional | `"web_search"` | OTel `gen_ai.*` | `ci/baseline.py`, `export/bundle.py`, `mcp/client.py` | Name of the tool or function invoked during tool execution spans. |
| **`gen_ai.tool.call.id`** | `string` | Optional | `"call_abc123"` | OTel `gen_ai.*` | `integrations/pydantic_ai.py` | Provider-specific identifier linking tool call with its corresponding result. |
| **`gen_ai.tool.call.arguments`** | `string \| object`| Optional | `{"query": "AI agents"}` | OTel `gen_ai.*` | `ci/baseline.py`, `integrations/pydantic_ai.py` | Raw or serialized arguments passed to the tool invocation. |
| **`gen_ai.tool.call.result`** / **`gen_ai.tool.result`** | `string \| object`| Optional | `{"results": [...]}` | OTel `gen_ai.*` | `search/indexer.py`, `ci/baseline.py` | Output returned from tool execution. |
| **`gen_ai.tool.definitions`** | `string \| array` | Optional | `[{"name": "search", ...}]` | OTel `gen_ai.*` | `integrations/pydantic_ai.py` | Schemas and definitions of tools exposed to the model during the request. |
| **`gen_ai.agent.name`** | `string` | Optional | `"Researcher"` | OTel `gen_ai.*` | `ci/baseline.py`, `analysis/baseline.py`, `ui/deriveGraph.ts` | High-level agent or persona identity executing the step. |
| **`gen_ai.agent.call.id`** | `string` | Optional | `"call_agent_99"` | OTel `gen_ai.*` | `ci/baseline.py` | Unique invocation call ID for multi-agent delegation frameworks. |
| **`gen_ai.conversation.id`** | `string` | Optional | `"conv-session-1"` | OTel `gen_ai.*` | `otel/semconv.py` | High-level conversation session thread identifier. |
| **`gen_ai.evaluation.score`** | `number` | Optional** | `0.92` | OTel `gen_ai.*` (v0.9) | `otel/semconv.py`, `judge/service.py`, `ui/types/judge.ts` | Numerical quality or rubric score (0.0 to 1.0) on `gen_ai.evaluation` child spans. |
| **`gen_ai.evaluation.label`** | `string` | Optional** | `"PASS"` | OTel `gen_ai.*` (v0.9) | `otel/semconv.py`, `judge/service.py`, `ui/types/judge.ts` | Categorical evaluation label (e.g. `"PASS"`, `"FAIL"`, `"ERROR"`, `"RELEVANT"`). |
| **`gen_ai.evaluation.rationale`**| `string` | Optional | `"Accurate answer with citations"` | OTel `gen_ai.*` (v0.9) | `otel/semconv.py`, `judge/service.py`, `ui/types/judge.ts` | Natural-language explanation and reasoning provided by the LLM judge. |
| **`gen_ai.evaluation.rubric`** | `string` | Optional | `"factual_accuracy"` | OTel `gen_ai.*` (v0.9) | `otel/semconv.py`, `judge/service.py`, `ui/types/judge.ts` | Rubric or criterion evaluated (e.g. `"factual_accuracy"`, `"relevance"`, `"safety"`). |
| **`gen_ai.evaluation.model`** | `string` | Optional | `"gpt-4o"` | OTel `gen_ai.*` (v0.9) | `otel/semconv.py`, `judge/service.py`, `ui/types/judge.ts` | LLM model identifier utilized by the evaluation judge. |
| **`code.filepath`** | `string` | Optional | `"src/agent/nodes.py"` | OTel `code.*` | `editors/vscode/src/types/trace.ts`, `matching/` | File path defining the executed node or tool for in-editor gutter decorations. |
| **`code.lineno`** | `integer` | Optional | `42` | OTel `code.*` | `editors/vscode/src/types/trace.ts`, `matching/` | Source line number where the executed function/node is defined. |
| **`code.function`** | `string` | Optional | `"route_query"` | OTel `code.*` | `editors/vscode/src/types/trace.ts`, `matching/` | Python function or method name resolved by LSP. |
| **`code.namespace`** | `string` | Optional | `"agent.nodes"` | OTel `code.*` | `editors/vscode/src/types/trace.ts`, `matching/` | Module, package, or class namespace containing the executed function. |
| **`agentloupe.run_id`** | `string` | Required*** | `"run-alpha-42"` | AgentLoupe Extension | `otel/semconv.py`, `storage/schema.sql`, `export/bundle.py` | Pipeline execution run identifier tying all child spans into an aligned execution tree. |
| **`agentloupe.node.name`** | `string` | Optional | `"classify_intent"` | AgentLoupe Extension | `otel/semconv.py`, `integrations/langgraph.py`, `diff/engine.py` | Graph node name representing an explicit stage in a Pregel or ReAct workflow. |
| **`agentloupe.subgraph`** | `string` | Optional | `"subgraph_research"`| AgentLoupe Extension | `otel/semconv.py`, `integrations/langgraph.py`, `diff/engine.py` | Subgraph execution namespace path for recursive multi-agent workflows. |
| **`agentloupe.step`** | `integer` | Optional | `4` | AgentLoupe Extension | `integrations/langgraph.py`, `diff/engine.py`, `ui/App.tsx` | Superstep or execution order index within the pipeline run. |
| **`agentloupe.input`** | `string` | Optional | `"{\"query\": \"foo\"}"` | AgentLoupe Extension | `integrations/langgraph.py`, `judge/service.py`, `ci/baseline.py` | Serialized node or tool inputs (subject to 64 KB truncation guard). |
| **`agentloupe.output`** | `string` | Optional | `"{\"summary\": \"bar\"}"`| AgentLoupe Extension | `integrations/langgraph.py`, `diff/engine.py`, `capture/rationale.py` | Serialized node or tool outputs (subject to 64 KB truncation guard). |
| **`agentloupe.graph.name`** | `string` | Optional | `"SupportPipeline"` | AgentLoupe Extension | `integrations/langgraph.py` | Name of the root graph or pipeline structure being executed. |
| **`agentloupe.source`** | `string` | Optional | `"live"` | AgentLoupe Extension | `replay/fork.py`, `replay/loader.py`, `ui/TimelineView.tsx` | Origin tag indicating execution context: `"live"`, `"replayed"`, or `"forked"`. |
| **`agentloupe.ttft_ms`** | `number` | Optional | `142.5` | AgentLoupe Extension | `otel/semconv.py`, `integrations/langgraph.py`, `export/bundle.py` | Direct AgentLoupe alias for `gen_ai.response.time_to_first_token_ms`. |
| **`agentloupe.duration_ms`** | `number` | Optional | `450.2` | AgentLoupe Extension | `services/llm_dispatch.py`, `ui/types/playground.ts` | Total span execution duration in milliseconds. |
| **`agentloupe.status`** | `string` | Optional | `"running"` | AgentLoupe Extension | `editors/vscode/src/matching/functionSpanMatcher.ts` | Granular in-progress or custom status indicator. |
| **`agentloupe.decision.reason`** | `string` | Optional | `"User requested refund"`| AgentLoupe Extension | `otel/semconv.py`, `capture/rationale.py`, `storage/db.py` | Extracted reasoning/rationale behind an edge traversal or agent decision. |
| **`agentloupe.decision.selected_edge`** | `string` | Optional | `"refund_agent"` | AgentLoupe Extension | `otel/semconv.py`, `capture/rationale.py`, `storage/db.py` | Target node or branch edge selected at a conditional decision point. |
| **`agentloupe.decision.confidence`** | `number` | Optional | `0.94` | AgentLoupe Extension | `otel/semconv.py`, `capture/rationale.py`, `storage/db.py` | Model's self-reported confidence score (0.0 to 1.0) on a chosen decision. |
| **`agentloupe.decision.rationale`** | `string` | Optional | `"User requested refund"`| AgentLoupe Extension | `ci/baseline.py`, `integrations/grafana/` | Direct alias for `agentloupe.decision.reason` maintained for compatibility. |
| **`agentloupe.mcp.tool_name`** | `string` | Optional | `"read_file"` | AgentLoupe Extension | `otel/semconv.py`, `mcp/client.py`, `export/bundle.py` | Name of tool called via Model Context Protocol (MCP). |
| **`agentloupe.mcp.server`** | `string` | Optional | `"filesystem-server"` | AgentLoupe Extension | `otel/semconv.py`, `mcp/client.py`, `export/bundle.py` | Identifier of the target MCP server executing the tool call. |
| **`agentloupe.mcp.arguments`** | `string \| object`| Optional | `{"path": "file.txt"}` | AgentLoupe Extension | `otel/semconv.py`, `mcp/client.py`, `export/bundle.py` | Arguments delivered to the MCP tool invocation over JSON-RPC. |
| **`agentloupe.mcp.result`** | `string \| object`| Optional | `{"content": "..."}` | AgentLoupe Extension | `otel/semconv.py`, `mcp/server_instrumentation.py` | Payload returned by the MCP tool invocation. |
| **`agentloupe.mcp.status`** | `string` | Optional | `"ok"` | AgentLoupe Extension | `otel/semconv.py`, `mcp/client.py`, `export/bundle.py` | Status of the MCP tool call (`"ok"` or `"error"`). |
| **`agentloupe.mcp.method`** | `string` | Optional | `"tools/call"` | AgentLoupe Extension | `otel/semconv.py` | MCP JSON-RPC protocol method invoked. |
| **`agentloupe.session_id`** / **`agentloupe.session.id`** | `string` | Optional | `"session-customer-42"` | AgentLoupe Extension | `otel/semconv.py`, `storage/db.py`, `session.py` | Conversation session identifier grouping multiple chronological pipeline turns. |
| **`agentloupe.session_label`** / **`agentloupe.session.label`** | `string` | Optional | `"Billing Support Turn 2"` | AgentLoupe Extension | `otel/semconv.py`, `storage/db.py`, `session.py` | Human-readable title or label for a conversation session. |
| **`agentloupe.thread_id`** | `string` | Optional | `"thread-100"` | AgentLoupe Extension | `integrations/langgraph.py`, `export/bundle.py`, `storage/db.py` | LangGraph runtime thread ID automatically linked as session group identifier. |
| **`agentloupe.checkpoint_id`** | `string` | Optional | `"chk-step-3"` | AgentLoupe Extension | `diff/engine.py`, `replay/fork.py`, `ui/App.tsx` | SQLite checkpoint identifier linked to the state snapshot at this node execution. |
| **`agentloupe.forked_from_run_id`** | `string` | Optional | `"run-parent-01"` | AgentLoupe Extension | `replay/fork.py`, `ui/state/breakpointStore.ts` | Original execution run ID from which a forked/modified run was branched. |
| **`agentloupe.forked_from_checkpoint_id`** | `string` | Optional | `"chk-step-2"` | AgentLoupe Extension | `replay/fork.py` | Checkpoint identifier where the interactive state fork occurred. |
| **`agentloupe.state_modified`** | `boolean` | Optional | `true` | AgentLoupe Extension | `replay/fork.py` | Indicates whether state variables were mutated by the user during a fork. |
| **`agentloupe.state`** | `string \| object`| Optional | `{"messages": [...]}` | AgentLoupe Extension | `diff/engine.py` | State snapshot dictionary associated with node execution. |
| **`agentloupe.judge.name`** | `string` | Optional | `"default-openai"` | AgentLoupe Extension | `otel/semconv.py`, `judge/service.py`, `ui/types/judge.ts` | Name of the registered judge evaluator that created a `gen_ai.evaluation` child span. |
| **`agentloupe.target_span_id`** | `string` | Optional | `"00f067aa0ba902b7"` | AgentLoupe Extension | `otel/semconv.py`, `judge/service.py` | Span ID of the target span being evaluated by a `gen_ai.evaluation` child span. |
| **`agentloupe.judge.meta.<key>`** | `any` | Optional | `"gpt-4o-mini"` | AgentLoupe Extension | `judge/service.py` | User-defined custom metadata properties attached during evaluation. |
| **`agentloupe.prompts`** | `string \| array` | Optional | `["Prompt text"]` | AgentLoupe Extension | `integrations/langgraph.py`, `search/indexer.py` | Legacy/helper serialized list of prompts. |
| **`agentloupe.messages`** | `string \| array` | Optional | `[{"role":"user"}]` | AgentLoupe Extension | `integrations/langgraph.py`, `search/indexer.py` | Legacy/helper serialized list of input messages. |
| **`agentloupe.completion`** | `string` | Optional | `"Completion text"` | AgentLoupe Extension | `integrations/langgraph.py`, `search/indexer.py` | Legacy/helper completion text extracted from model response. |
| **`agentloupe.tool.name`** | `string` | Optional | `"calculator"` | AgentLoupe Extension | `integrations/langgraph.py`, `ci/baseline.py` | Legacy/helper tool name on tool execution spans. |
| **`agentloupe.tool.input`** | `string \| object`| Optional | `{"expr": "2+2"}` | AgentLoupe Extension | `ci/baseline.py` | Legacy/helper tool input arguments on tool execution spans. |
| **`agentloupe.total_tokens`** | `integer` | Optional | `1590` | AgentLoupe Extension | `analysis/baseline.py` | Direct alias for `gen_ai.usage.total_tokens`. |
| **`agentloupe.output_tokens`** | `integer` | Optional | `340` | AgentLoupe Extension | `integrations/langgraph.py`, `analysis/baseline.py` | Direct alias for `gen_ai.usage.output_tokens`. |
| **`agentloupe.cost_usd`** | `number` | Optional | `0.015` | AgentLoupe Extension | `analysis/baseline.py` | Direct alias for `gen_ai.usage.cost_usd`. |

\* *Required on GenAI model and tool spans according to OpenTelemetry semantic conventions.*  
\*\* *Required on LLM Judge evaluation child spans (`name="gen_ai.evaluation"`).*  
\*\*\* *Required on all AgentLoupe processed spans; automatically resolved from `trace_id` if omitted by external collectors.*

---

## 5. Wire Formats & Schemas

### 5.1 OTLP Ingest (`POST /v1/traces`)
AgentLoupe implements standard OpenTelemetry OTLP/HTTP at `/v1/traces`, supporting both `application/json` (OTLP JSON KeyValue arrays) and `application/x-protobuf` (`ExportTraceServiceRequest`).

### 5.2 Keyset-Paginated HTTP Export (`GET /api/spans`)
Used by collectors and downstream exporters to pull spans with deterministic ordering:
```json
{
  "spans": [
    {
      "trace_id": "4bf92f3577b34da6a3ce929d0e0e4736",
      "span_id": "00f067aa0ba902b7",
      "parent_span_id": null,
      "name": "agent_execution",
      "kind": "INTERNAL",
      "start_time": 1700000000000000000,
      "end_time": 1700000001500000000,
      "status": "OK",
      "status_message": null,
      "resource": {"service.name": "agentloupe-demo"},
      "attributes": {
        "gen_ai.system": "langgraph",
        "gen_ai.operation.name": "invoke",
        "agentloupe.run_id": "run-20261118-01"
      },
      "events": []
    }
  ],
  "next_cursor": "1700000000000000000_00f067aa0ba902b7",
  "has_more": false
}
```

### 5.3 WebSocket Protocol (`/ws/stream` and `/ws/traces`)
Streams JSON messages with typed envelopes:
- `{"type": "hello", "version": "0.9.7"}`
- `{"type": "backlog", "data": [Span, ...]}`
- `{"type": "span", "data": Span}`
- `{"type": "spans", "data": [Span, ...]}`
- `{"type": "pong"}`

### 5.4 Export Run Bundle (`.loupe.json`)
The complete offline portable run bundle format (`RunBundle` schema version `1.0`), documented and validated by `schema/agentloupe-otel-v1.schema.json`.
