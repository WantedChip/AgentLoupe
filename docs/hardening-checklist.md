# AgentLoupe Hardening & Fault-Tolerance Checklist

**Specification Version:** 1.0  
**Phase:** v0.9.5 Ecosystem Connectors & Hardening  
**Status:** Ratified & Automated  

---

## 1. Overview & Good Citizen Philosophy

AgentLoupe is an auxiliary local developer tool and in-editor debugging companion. When operating within production telemetry pipelines (via the OpenTelemetry Collector components) or invoking third-party foundation models (via the LLM-as-Judge hook), **AgentLoupe must never destabilize or backpressure the user's outer systems**.

This document records the complete hardening pass executed in sub-phase **v0.9.5**:
1. All tested failure surfaces and fault-injection scenarios.
2. Codified resource boundaries, timeout budgets, and non-blocking failure policies.
3. Automated verification coverage across Go and Python components.
4. Known remaining limitations and trade-offs.

---

## 2. Hardening Matrix & Resource Boundaries

| Component | Failure Surface | Bound / Timeout | Implemented Policy | Verified Behavior |
|---|---|---|---|---|
| **Collector Exporter** (`agentloupeexporter`) | Local AgentLoupe server offline / network partition | `timeout: 5s` (configurable) | **Drop-and-log (Good Citizen Guarantee)** | Batch is dropped immediately with warning; returns `nil` so upstream pipelines never experience backpressure. |
| **Collector Exporter** (`agentloupeexporter`) | Hanging upstream server / deadlocks | `timeout: 5s` request deadline | Context timeout abort | Client context cancels request; exporter logs warning and returns `nil`. |
| **Collector Exporter** (`agentloupeexporter`) | Massive span batches (>10,000 spans) | Unbounded batch size, `queue_size: 1000` | Stream marshaling & memory safety | Tested with 12,500 spans without memory panic or collector crash. |
| **Collector Exporter** (`agentloupeexporter`) | Server error status codes (429, 500, 502, 503) | Bounded response body read (4 KB) | Non-blocking queue drops | When `drop_on_failure: true`, non-2xx responses are logged and discarded without propagating errors upstream. |
| **Collector Receiver** (`agentloupereceiver`) | Oversized poll request (`batch_size`) | `MaxBatchSize = 1000` | Hard batch clamp | Incoming config >1,000 is automatically clamped to 1,000 in `Validate()` and outgoing HTTP requests. |
| **Collector Receiver** (`agentloupereceiver`) | Corrupted or unparseable `CursorFile` | Length `<= 256`, printable ASCII | Resilient recovery from scratch | Corrupted, binary, `null`, or oversized cursor files log a warning and reset cursor to `""` without crashing. |
| **Collector Receiver** (`agentloupereceiver`) | Server returning garbage / HTML / truncated JSON | `io.LimitReader(resp.Body, 32MB)` | Graceful JSON error absorption | Non-JSON, truncated, or binary payloads log a warning and return `false, nil`, continuing the polling ticker cleanly. |
| **Collector Receiver** (`agentloupereceiver`) | AgentLoupe server restart / downtime | `timeout: 5s`, `poll_interval: 5s` | Non-fatal poll cycle skip | Connection refused or network drops log a warning and retry on the next interval without crashing the Collector. |
| **Collector Receiver** (`agentloupereceiver`) | Negative or corrupted span timestamps | `timestamp >= 0` uint64 clamp | Nanosecond wrap-around prevention | Negative timestamps are clamped to 0 to prevent 64-bit unsigned integer underflow wrap-arounds. |
| **LLM-as-Judge Hook** (`agentloupe.judge`) | Runaway prompt or response payloads | `max_input_length = 8000`, `max_output_length = 8000` | Automatic string truncation | Strings exceeding 8,000 chars are cleanly truncated with `[...truncated to protect context window...]`. |
| **LLM-as-Judge Hook** (`agentloupe.judge`) | Oversized execution attributes JSON | `max_input_length = 8000` | Attribute block truncation | Large dictionary attributes are capped with `[...attributes truncated...]`. |
| **LLM-as-Judge Hook** (`agentloupe.judge`) | Provider rate limit (HTTP 429) | Caught in `run_judge_evaluation` | Failed evaluation span recording | Persists `gen_ai.evaluation` child span with `score=0.0`, `label="ERROR"`, and metadata status code 429; returns HTTP 200. |
| **LLM-as-Judge Hook** (`agentloupe.judge`) | Provider outage (HTTP 500 / 503) | Caught in `run_judge_evaluation` | Failed evaluation span recording | Persists failed child span; does not crash FastAPI daemon. |
| **LLM-as-Judge Hook** (`agentloupe.judge`) | Read timeouts & connection drops | Standard HTTPX timeout budget | Failed evaluation span recording | Timed out calls record `status="ERROR"` and `score=0.0` with connection drop details in rationale. |
| **LLM-as-Judge Hook** (`agentloupe.judge`) | Malformed LLM output (empty string) | Strict string validation | Degradation to `score=0.0`, `label="ERROR"` | Empty responses return clean error result instead of defaulting to 0.5 pass. |
| **LLM-as-Judge Hook** (`agentloupe.judge`) | Malformed LLM output (markdown refusal) | Robust JSON & regex fallback | Degradation to `score=0.0`, `label="ERROR"` | Unparseable responses return score 0.0 with reason captured in rationale. |
| **LLM-as-Judge Hook** (`agentloupe.judge`) | Missing `"score"` key or non-numeric score | Type & key validation | Degradation to `score=0.0`, `label="ERROR"` | Malformed JSON schema objects are flagged as ERROR. |
| **Server Keyset API** (`GET /api/spans`) | Corrupted or arbitrary cursor string | Keyset parser fallbacks | Deterministic tie-breaking | Composite `ts_id`, base64, and numeric timestamp formats resolved cleanly. |

---

## 3. Tested Failure Surfaces & Verification Suites

### 3.1. Go Collector Exporter (`collector/exporter/agentloupeexporter/`)

Automated tests in `collector/exporter/agentloupeexporter/hardening_test.go`:
- **`TestExporterHardening_MassiveSpanBatch`**: Generates 12,500 spans in a single trace batch and verifies end-to-end JSON marshaling, transmission, and server ingestion without memory panic.
- **`TestExporterHardening_ServerNetworkPartition`**: Binds a socket, immediately closes it, and fires trace export. Verifies drop-and-log non-blocking guarantee (`err == nil` when `DropOnFailure: true`, completes in `<1s`).
- **`TestExporterHardening_HangingServerTimeout`**: Simulates a backend server that sleeps for 500ms when exporter timeout is 50ms. Verifies prompt context cancellation and clean batch drop.
- **`TestExporterHardening_NonBlockingErrorStatusCodes`**: Injects HTTP 429, 500, 502, and 503 responses. Verifies that batches are dropped without propagating errors upstream.

### 3.2. Go Collector Receiver (`collector/receiver/agentloupereceiver/`)

Automated tests in `collector/receiver/agentloupereceiver/hardening_test.go`:
- **`TestReceiverHardening_CorruptedCursorFileRecovery`**: Tests recovery against binary null bytes (`\x00\x01\xff`), `"null"`, `"undefined"`, terminal escape codes, and 1 KB garbage strings. Verifies cursor is safely reset to `""` and polling continues.
- **`TestReceiverHardening_ServerGarbageResponses`**: Simulates server returning HTML 502 error pages, truncated JSON streams, and raw binary garbage (`\x1f\x8b...`). Verifies decoder error absorption (`hasMore=false`, `err=nil`).
- **`TestReceiverHardening_HangingServerTimeout`**: Simulates a hanging server with strict 50ms timeout. Verifies poll cycle returns without hanging the collector.
- **`TestReceiverHardening_MassiveBatchClamp`**: Configures `batch_size: 15000`. Verifies clamping to `1000` in `Validate()` and in outgoing HTTP query parameters (`?limit=1000`).

### 3.3. Python LLM-as-Judge Hook (`src/agentloupe/judge/`)

Automated tests in `tests/test_judge_hardening.py`:
- **`test_truncate_text_helper` & `test_format_evaluation_prompt_massive_payload_truncation`**: Injects >120,000 char inputs and verifies truncation to `<= 8000` chars with `[...truncated...]` indicators.
- **`test_extract_context_from_span_truncates_oversized_payloads`**: Verifies that spans stored with massive attributes or events in SQLite are capped upon extraction.
- **`test_parse_judge_json_response_empty_string`**: Verifies empty or whitespace LLM responses degrade to `score=0.0` and `label="ERROR"`.
- **`test_parse_judge_json_response_markdown_garbage_without_score`**: Verifies refusal text or commentary without score degrades to `score=0.0` and `label="ERROR"`.
- **`test_parse_judge_json_response_missing_score_key` & `test_parse_judge_json_response_non_numeric_score`**: Verifies malformed JSON structures fail safely.
- **`test_run_judge_evaluation_handles_rate_limit_429`**: Simulates HTTP 429 from provider. Verifies child span is persisted with `status="ERROR"` and rationale recorded in SQLite.
- **`test_run_judge_evaluation_handles_provider_timeout_and_connection_drop`**: Simulates network timeouts and connection resets.
- **`test_run_judge_evaluation_handles_provider_500_503`**: Simulates 500/503 server errors.
- **`test_api_judge_endpoint_rate_limit_degrades_gracefully_to_200`**: Verifies FastAPI endpoint `POST /api/traces/{trace_id}/spans/{span_id}/judge` returns HTTP 200 with error details rather than throwing 500/502.

---

## 4. Known Remaining Limitations & Trade-Offs

1. **Local SQLite Concurrency:** SQLite in WAL mode handles multiple concurrent readers and serialized writers efficiently on single developer workstations. Under extreme write contention (>5,000 writes/sec), transactions may experience lock contention. For massive enterprise-scale trace ingestion, traces should be routed to a centralized backend (Tempo/Jaeger) via the v0.9.1 exporter rather than storing millions of historical spans locally.
2. **Context Window Truncation Trade-Off:** Capping prompt and completion payloads to 8,000 characters protects LLM context windows and cost budgets. In rare cases where an agent outputs extremely long code files (>8,000 chars), the middle or end of the output will be truncated before reaching the judge. If full-file evaluation is required, users can configure a custom judge with higher limits.
3. **Collector Scraper Backlog Recovery:** The scraper receiver pulls up to 1,000 spans per request. If AgentLoupe accumulates millions of spans while the Collector is down, catching up will occur sequentially across poll cycles to prevent bursting Collector memory.
