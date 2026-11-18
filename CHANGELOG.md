# Changelog

All notable changes to AgentLoupe will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.5] - 2026-11-18

### Added
- **License & Dependency Audit (v1.0.5):**
  - **Comprehensive Multi-Ecosystem License Audit (`docs/license-audit.md`):** Formal compliance report auditing all dependencies across Python (`pyproject.toml`), Browser UI (`ui/`), VS Code Extension (`editors/vscode/`), WebGPU Landing Page (`landing-page/`), and Go OpenTelemetry Collector components (`collector/`). Confirms 100% permissive licensing, zero copyleft/viral obligations (0 GPL, 0 AGPL, 0 SSPL), and clean compliance for v1.0.0 General Availability.
  - **Third-Party Notices & Attribution Registry (`THIRD_PARTY_NOTICES.md`):** Exhaustive repository-level registry detailing 152 Python libraries, 99 Browser UI libraries, 323 VS Code extension libraries, 346 Landing Page libraries, and 96 Go modules with exact versions, SPDX identifiers, author/maintainer attributions, and upstream project links.
  - **Publish Target Package Root Hygiene:** Verified and established standalone `LICENSE` (MIT) files across all package roots: repository root (`LICENSE`), VS Code Extension (`editors/vscode/LICENSE`), Browser UI (`ui/LICENSE`), WebGPU Landing Page (`landing-page/LICENSE`), and Go Collector (`collector/LICENSE`). Synchronized `package.json` license metadata across all JavaScript/TypeScript subsystems to `"license": "MIT"`.
  - **Automated Compliance Tooling (`pip-licenses`):** Integrated `pip-licenses>=5.0.0` into the Python development dependency group (`pyproject.toml`) and established standardized verification commands for local development and CI pipelines (`uv run pip-licenses --fail-on "GPL;AGPL;LGPL"`).

## [1.0.4] - 2026-11-18

### Added
- **Documentation Polish & Production Readiness (v1.0.4):**
  - **MkDocs Material Documentation Engine (`mkdocs.yml`):** Complete static site generation configuration deployed via GitHub Actions. Features clean Diátaxis navigation (Tutorials, How-to Guides, Concepts, Reference), slate dark mode with light toggle, instant search, copy-to-clipboard code annotations, and Mermaid diagram rendering.
  - **Landing Page & Documentation Hub (`docs/index.md`):** Complete landing page introducing AgentLoupe's zero-infra architecture, core capabilities, Diátaxis quadrant map, and 60-second quickstarts across frameworks.
  - **Zero to First Trace Tutorial (`docs/getting-started.md`):** Comprehensive step-by-step tutorial holding the reader's hand from installation to viewing live execution traces across LangGraph, PydanticAI, and CrewAI. Covers deterministic zero-cost offline simulation mode, UI navigation, and server management.
  - **Core Concepts & Architecture Deep Dive (`docs/concepts.md`):** In-depth technical explanations of OpenTelemetry span models (`gen_ai.*` v1.42.0+ and `agentloupe.*`), streaming TTFT granularity, dynamic DAG derivation, ReAct loop collapsing (`x14`), decision rationale capture ("The Why"), MCP distributed tracing (SEP-414), offline `.loupe.json` run bundles, Myers Diff alignment, zero-infra guarantees, Welford anomaly detection, and pre-storage PII redaction.
  - **Exhaustive CLI Reference (`docs/cli-reference.md`):** Complete documentation of all CLI commands (`agentloupe server`, `agentloupe ci baseline save`, `agentloupe ci compare`, `agentloupe ci run`), arguments, options, exit codes, configuration file schemas (`.agentloupe.toml`, `pyproject.toml`), and exhaustive table of 23 environment variables.
  - **Exhaustive Python, REST & WebSocket API Reference (`docs/api-reference.md`):** Detailed specifications of all public Python SDK exports (`agentloupe.integrations.*`, `agentloupe.capture.*`, `agentloupe.replay.*`, `agentloupe.diff.*`, `agentloupe.mcp.*`, `agentloupe.session.*`, `agentloupe.search.*`, `agentloupe.judge.*`, `agentloupe.ci.*`, `agentloupe.server.*`), REST endpoints (`POST /v1/traces`, `GET /api/spans`, `GET/POST /api/runs/*`, `GET /api/search`, `POST /api/judge/*`), and WebSocket streaming event message schemas (`hello`, `backlog`, `span`, `decision_rationale`, `anomaly_flag`).
  - **Contribution Guidelines (`CONTRIBUTING.md`):** Comprehensive guide covering project architecture, environment setup (`uv`, `pnpm`, `go`), testing conventions across backends and frontends, documentation serving/building, security auditing, and PR workflows.
  - **README.md Overhaul:** Modernized top-level pitch, architectural diagrams, quickstarts, feature highlights, and Diátaxis navigation links.
  - **Tooling & Dependency Updates (`pyproject.toml`):** Added `mkdocs-material>=9.7.7` to development dependency groups and validated zero warnings with `uv run mkdocs build --strict`.

## [1.0.3] - 2026-11-18

### Added
- **Third Framework Validation (CrewAI) (v1.0.3):**
  - **Verified Multi-Agent Frameworks Matrix (`docs/integrations/verified-frameworks.md`):** Comprehensive architectural matrix certifying LangGraph, PydanticAI, and CrewAI against AgentLoupe's external OpenTelemetry telemetry contract. Details framework versions, instrumentation approaches (Pattern A Native, Pattern B SpanProcessor, Pattern C Lifecycle Callback), agent boundary support, tool execution with SHA-256 argument hashing, conditional routing, and decision rationale capture.
  - **Production-Grade CrewAI Example (`examples/crewai-example/`):**
    - `adapter.py`: Standalone OpenTelemetry `SpanProcessor` (`CrewAILoupeAdapter`) translating OpenLLMetry / `opentelemetry-instrumentation-crewai` spans into the frozen AgentLoupe v1.0 schema: maps agent personas to `agentloupe.node.name`, team clusters to `agentloupe.subgraph`, tools to `gen_ai.operation.name="execute_tool"`, and manager delegation thoughts to `agentloupe.decision.*`.
    - `run_crew.py`: Complete, runnable multi-agent research crew example with hierarchical orchestration (Lead Manager -> Specialist Researcher with Tool -> Technical Writer). Includes deterministic offline execution mode running out-of-the-box with zero API keys, zero cost, and zero network calls, alongside optional live CrewAI execution.
    - `README.md`: In-depth guide explaining CrewAI concept mapping, exact attribute translation table, offline running instructions, UI inspection guide, and live OpenLLMetry configuration.
  - **Automated CrewAI Validation Test Suite (`tests/test_crewai_validation.py`):** 7 automated unit and integration tests verifying:
    - `CrewAILoupeAdapter` attribute translation and delegation decision normalization.
    - 100% strict schema validation of emitted CrewAI spans and RunBundles against `schema/agentloupe-otel-v1.schema.json` via JSON Schema Draft 2020-12.
    - SQLite persistence and generated virtual column extraction (`gen_ai_system="crewai"`).
    - Population and indexing of manager delegation rationales in the `decision_rationale` table.
    - CI baseline engine (`extract_baseline`) auto-detecting framework as `"crewai"`, extracting node visit sequences, hashed tool calls, and edges with attached rationales.
    - Myers Diff execution comparison accurately detecting branch divergence when manager agents route to alternate delegates.
    - Clean CLI execution of `run_crew.py` returning exit code 0.
  - **Core Agnosticism Verified:** Successfully validated full multi-agent ingestion, hierarchical routing, DAG visualization, and CI diff baselines with **zero modifications** to AgentLoupe core code (`src/agentloupe/`).

## [1.0.2] - 2026-11-18

### Added
- **Plugin & Framework-Integration Interface Specification (v1.0.2):**
  - **Framework Detection Codebase Audit (`docs/integrations/current-detection-logic.md`):** Complete, rigorous audit of all framework-specific recognition logic across the AgentLoupe codebase. Analyzes span ingestion, SQLite virtual columns, UI DAG derivation (`deriveGraph.ts`, `SpanBadge.tsx`), decision rationale keyword extraction (`capture/rationale.py`), and CI baseline framework detection (`ci/baseline.py`). Evaluates adherence to Master Architecture Report Decision #3 (100% attribute-driven core).
  - **Developer Framework Integration Guide (`docs/integrations/framework-integration-guide.md`):** Comprehensive step-by-step developer specification establishing the exact OpenTelemetry contract required for any multi-agent framework to integrate with AgentLoupe:
    - *Agent boundaries:* Emitting `gen_ai.system`, `agentloupe.run_id`, `agentloupe.node.name`, and `agentloupe.subgraph` for clean timeline visualization, DAG construction, and ReAct loop collapsing.
    - *Tool calls:* Capturing function invocations under `gen_ai.operation.name = "execute_tool"`, `gen_ai.tool.name`, `gen_ai.tool.call.arguments`, and `gen_ai.tool.call.result`, plus MCP extension attributes (`agentloupe.mcp.*`).
    - *Conditional edges & routing:* Establishing branch transitions and selected destinations via `agentloupe.decision.selected_edge`.
    - *Decision rationales:* Capturing natural-language justifications, routing explanations, and confidence scores via `agentloupe.decision.reason` and `agentloupe.decision.confidence`, with automatic keyword fallback extraction from output payloads.
    - *Integration patterns:* Documented architectural patterns covering Native OpenTelemetry (Pattern A), OpenTelemetry `SpanProcessor` adapters (Pattern B), and framework lifecycle callbacks (Pattern C).
  - **Appendix Adapter Skeleton (`docs/integrations/framework-integration-guide.md`):** Minimal, working "hello world" adapter skeleton for a hypothetical fourth framework (`AgentFrameworkX`) illustrating non-invasive `SpanProcessor` attribute translation, rationale extraction, and standard OTLP export.

## [1.0.1] - 2026-11-18

### Added
- **Event & Span Wire Schema Freeze (v1.0.1):**
  - **Comprehensive Span Reference (`docs/schema/otel-span-reference.md`):** Complete, audited reference cataloging every span and event attribute read or written by AgentLoupe across all sub-systems, frameworks, collectors, and UI components. Defines exact data types, required/optional status, example values, and semantic convention mappings (`gen_ai.*`, `code.*`, `agentloupe.*`).
  - **Versioned JSON Schema (`schema/agentloupe-otel-v1.schema.json`):** Formal Draft 2020-12 JSON Schema validating spans, events, traces, decision rationales, checkpoints, anomaly flags, MCP tool calls, and offline `.loupe.json` run bundles. Implements Postel's Law: permissive runtime ingestion paired with strict validation in CI.
  - **Telemetry Stability Policy (`docs/schema/stability-policy.md`):** Formal backward-compatibility commitment establishing that no breaking wire format or attribute changes will occur without a major version bump (v2.0.0+). Documents clear definitions of breaking vs. non-breaking changes, deprecation lifecycles, namespace governance, and 6 realistic worked examples.
  - **Automated Schema Test Suite (`tests/test_schema_freeze.py`):** 26 automated unit and integration tests verifying schema meta-validity, individual span validation, strict error enforcement, event validation, trace validation, and end-to-end validation of real SQLite stored traces and exported run bundles.

## [0.9.0] - 2026-11-10

### Added
- **OpenTelemetry Collector Exporter Component (`agentloupeexporter`) (v0.9.1):**
  - Custom Collector trace exporter teeing live pipeline spans into local AgentLoupe (`http://localhost:8000/v1/traces`) without modifying application code or production instrumentation.
  - Implemented the "Good Citizen Guarantee": non-blocking drop-and-log failure policy (`drop_on_failure: true`), bounded in-memory queue (`queue_size: 1000`, clamped to `50000`), request timeout guard (`timeout: 5s`), and payload limit reader discarding responses cleanly without memory leaks. Returns `nil` so upstream production pipelines never stall or backpressure.
  - Dual serialization format support: OTLP JSON (`application/json`) and Protobuf (`application/x-protobuf`).
  - Custom Collector distribution builder manifest (`collector/builder-config.yaml`) and runnable pipeline configuration (`collector/example-collector-config.yaml`).
- **OpenTelemetry Collector Receiver Component (`agentloupereceiver`) (v0.9.2):**
  - Puller/scraper receiver querying AgentLoupe's keyset cursor pagination endpoint (`GET /api/spans?since_cursor=X&limit=N`).
  - Deterministic keyset cursor pagination on `(start_time ASC, span_id ASC)` with tie-breaking on unique `span_id` and bulk event attachment from `span_events`.
  - Durable checkpointing: persists cursor to disk (`cursor_file`) for clean restart resumption with zero duplicate or skipped spans.
  - Seamless data translation to standard `ptrace.Traces` forwarding to central backends (Grafana Tempo, Jaeger, Datadog).
  - Tolerance for server downtime, restarts, and HTTP 5xx errors.
- **Grafana Starter Dashboard Template (`agentloupe-dashboard.json`) (v0.9.3):**
  - Portable Grafana 10+ dashboard template (`integrations/grafana/agentloupe-dashboard.json`, schemaVersion 38) with zero runtime coupling to AgentLoupe code.
  - Dynamic datasource templating (`$datasource` type `datasource` query `tempo`) with zero hardcoded UIDs, supporting multi-cluster environments and automated provisioning.
  - Multi-dimensional filter variables: `$service_name`, `$run_id`, and `$agent_name`.
  - 6 structured panel rows: Stat Summary Row, Node & Agent Execution Latency (TraceQL), Decision Rationale Explorer (surfacing conditional edge routing reasons, selected edges, confidence, and one-click Tempo trace deep links), Error & Anomaly Tracking, MCP Tool Call Latency Breakdown, and Token & Cost Utilization.
- **Pluggable LLM-as-Judge Scoring Hook (`agentloupe.judge`) (v0.9.4):**
  - Core evaluation protocol: `JudgeEvaluator` with `evaluate(context: JudgeContext) -> JudgeResult`.
  - Reference evaluators: `OpenAIJudge` (supporting OpenAI, Ollama, vLLM, LM Studio) and `AnthropicJudge`.
  - In-memory registry (`JudgeRegistry`) supporting custom evaluators and rubrics with zero core code changes.
  - Immutable linked child spans: evaluation results persisted as `gen_ai.evaluation` child spans (`parent_span_id=target_span_id`) adhering to standard semantic conventions (`gen_ai.evaluation.score`, `label`, `rationale`, `rubric`, `model`, `agentloupe.judge.name`).
  - Strict "Off by default" posture: zero network calls on startup, on-demand evaluation only via UI or API.
  - UI affordances: "Judge" button in State Inspector header, status bar badge, evaluation details card, and timeline waterfall score tags.
- **Hardening Pass & Resource Protection (v0.9.5):**
  - Exporter hardening: bounded memory queue (`MaxQueueSize = 50000`), non-blocking drops, `io.LimitReader(64KB)`.
  - Receiver hardening: batch clamp (`MaxBatchSize = 1000`), 32MB payload limit reader, resilient recovery from corrupted/binary cursor files, negative timestamp sanitization.
  - Judge hook hardening: context window protection (`truncate_text` capping inputs to 8,000 characters), resilient JSON response parsing with fallback to `score=0.0, label="ERROR"`, and error absorption for provider timeouts/rate limits/HTTP 5xx persisting failed child spans without crashing FastAPI.
  - Documented complete failure surfaces and resource budgets in `docs/hardening-checklist.md`.
- **Security Review & Vulnerability Auditing (v0.9.6):**
  - Formal Security Policy (`SECURITY.md`): vulnerability disclosure via GitHub Private Vulnerability Reporting (PVR) and `security@agentloupe.dev` (48-hour response SLA).
  - Network egress and privacy guarantees: zero usage tracking, zero phone-home, 100% air-gapped / offline support.
  - Secrets scrubbing defense-in-depth: `sanitize_secret_text` scrubbing API keys (`sk-...`) and bearer tokens from metadata, child span attributes, SQLite storage, logs, and error messages.
  - URL scheme and host validation for Collector configs to prevent SSRF vectors.
  - Documented attack surface and threat mitigations in `docs/threat-model.md`.
  - Automated CI security workflow (`.github/workflows/security-scan.yml`) with `pip-audit`, `govulncheck`, and Gitleaks.
- **Documentation Pass & Demo Script (v0.9.7):**
  - Authored Ecosystem & Enterprise Integrations Hub (`docs/ecosystem/README.md`).
  - Published dedicated copy-paste guides: `otel-collector-exporter.md`, `otel-collector-receiver.md`, `grafana-tempo.md`, and `llm-judge.md`.
  - Authored professional end-to-end demo script (`docs/demo-script.md`).
  - Updated top-level `README.md` with Ecosystem section and architecture diagrams.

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
