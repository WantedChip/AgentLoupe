# Changelog

All notable changes to AgentLoupe will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.5] - 2026-11-01

### Added
- **Streaming Token Batching & TTFT Measurement (`AgentLoupeCallbackHandler.on_llm_new_token`):**
  - Emits `gen_ai.content.first_chunk` span event on token #1, measuring and recording Time to First Token (TTFT) in `gen_ai.response.time_to_first_token_ms` and `agentloupe.ttft_ms`.
  - Emits periodic progress events (`gen_ai.content.chunk_progress`) every 50 tokens or 500 ms to prevent row explosion in SQLite while preserving visibility into stream dynamics.
  - Maintains strictly ONE OpenTelemetry span per streaming LLM call (never creates a span per token).
  - On stream end (`on_llm_end`), records final output token counts and complete aggregated completion text in SQLite and span attributes.
- **Mid-Node Error Resilience & Guaranteed Span Closure:**
  - Audited all span-opening paths across `langgraph.py` and `pydantic_ai.py` with `try/finally` blocks guaranteeing `span.end()` and context detachment always execute even under exceptions during attribute setting or serialization.
  - On node failure, records exception details and sets `status=ERROR` without swallowing user exceptions at the Python level.
  - Automatic cleanup and closure of orphaned descendant spans when an enclosing run or parent graph aborts.
  - Added `AgentLoupeCallbackHandler.close(error=...)` and context manager support (`with handler:`) for lifecycle safety.
- **Multi-Generation Nested Subgraph Propagation:**
  - Implemented recursive `_resolve_parent_context()` and completed context caching in `AgentLoupeCallbackHandler`, threading context across compiled LangGraph subgraphs calling subgraphs (arbitrary runtime depth, verified 6 generations deep: root graph -> outer node -> inner subgraph -> inner node -> leaf subgraph -> leaf node).
  - Guarantees 100% identical `trace_id` sharing and exact `parent_span_id` hierarchy across subgraph boundaries.
  - Ensured explicit root spans (`parent_key is None`) start with `trace.INVALID_SPAN` context, avoiding unintended parent inheritance from ambient third-party test/framework tracers.

## [0.1.4] - 2026-11-01

### Added
- Native PydanticAI v2 instrumentation in `src/agentloupe/integrations/pydantic_ai.py`.
- Wires AgentLoupe's global `TracerProvider` into PydanticAI via `Agent.instrument_all()` and per-agent `instrument()` settings.
- Strictly idempotent instrumentation preventing duplicate span processors or spans across repeated invocations.
- Exported cross-framework architectural divergence map (`PYDANTIC_AI_DIVERGENCE_MAP`) detailing attribute naming, payloads, span hierarchies, and error handling for the Phase v0.2 UI team.

## [0.1.3] - 2026-11-01

### Added
- Native LangGraph callback handler in `src/agentloupe/integrations/langgraph.py` (`AgentLoupeCallbackHandler`).
- Maps LangGraph Pregel execution lifecycle (`on_chain_start/end/error`, `on_llm_start/end/error`, `on_tool_start/end/error`) into nested OpenTelemetry GenAI spans.
- Full payload capture with 64 KB truncation guard per field and opt-out toggle `AGENTLOUPE_CAPTURE_PAYLOADS=false`.
- `instrument(graph)` convenience function attaching callback handler to compiled Pregel / CompiledStateGraph instances.

## [0.1.2] - 2026-11-01

### Added
- FastAPI local ingestion server in `src/agentloupe/server/app.py` with standard OTLP/HTTP `POST /v1/traces` endpoint supporting JSON and Protobuf formats and `GET /health`.
- 30-minute idle auto-shutdown tracking (`AGENTLOUPE_SERVER_IDLE_TIMEOUT`).
- Lazy-starting background server launcher in `src/agentloupe/server/launcher.py` with cross-platform atomic lockfile management and detached daemon spawning.
- `LazyServerSpanExporter` in `src/agentloupe/otel/http_exporter.py` transparently ensuring local server execution before exporting traces over HTTP.

## [0.1.1] - 2026-11-01

### Added
- OpenTelemetry SDK integration and SQLite storage layer with WAL mode and generated virtual columns for GenAI attributes (`gen_ai.request.model`, `gen_ai.operation.name`, `gen_ai.system`, `agentloupe.run_id`).
- Local pinned semantic conventions mirroring OTel GenAI v1.42.0+ in `src/agentloupe/otel/semconv.py`.
- `SQLiteSpanExporter` persisting spans and events into project-local `.agentloupe/traces.db`.
