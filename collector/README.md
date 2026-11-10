# AgentLoupe OpenTelemetry Collector Components

This directory contains custom OpenTelemetry Collector components for **AgentLoupe**, enabling zero-friction bidirectional integration with existing production observability pipelines.

The package provides two complementary Collector components:

1. **`agentloupeexporter` (Tee In)**: An OTel Collector trace exporter that tees a parallel copy of live traces directly into a local AgentLoupe instance without modifying application code or production instrumentation.
2. **`agentloupereceiver` (Scrape Out)**: A puller/scraper-style trace receiver that queries spans out of a local AgentLoupe instance's storage (`GET /api/spans`) and feeds them into the Collector pipeline — bulk-forwarding local debugging sessions up to shared team backends (e.g. Grafana Tempo, Jaeger, Datadog) or the debug exporter.

---

## Bidirectional Architecture

```mermaid
flowchart LR
    subgraph Apps["Application Layer"]
        App1["Instrumented App<br/>(LangGraph / PydanticAI)"]
        App2["Backend Services / Agents"]
    end

    subgraph Collector["OpenTelemetry Collector Distribution"]
        Recv["OTLP Receiver (:4317 / :4318)"]
        Batch["Batch Processor"]
        LoupeRecv["agentloupereceiver<br/>(Cursor Scraper)"]
        
        ProdExp["Central Backends<br/>(Tempo / Jaeger / Datadog)"]
        DebugExp["debug exporter"]
        LoupeExp["agentloupeexporter<br/>(Drop-and-Log Policy)"]
    end

    subgraph LocalLoupe["AgentLoupe Local Environment (:8000)"]
        Server["AgentLoupe Server (FastAPI)"]
        DB[("Local SQLite (.agentloupe/)")]
        UI["AgentLoupe DevTools UI & VS Code"]
    end

    %% Ingestion Flow (Tee In)
    App1 -->|OTLP gRPC/HTTP| Recv
    App2 -->|OTLP| Recv
    Recv --> Batch
    Batch -->|Production Telemetry| ProdExp
    Batch -->|Tee Copy| LoupeExp
    LoupeExp -->|OTLP/HTTP /v1/traces| Server

    %% Storage & UI
    Server --> DB
    DB --> UI

    %% Scraping Flow (Scrape Out)
    Server -->|GET /api/spans?since_cursor=X| LoupeRecv
    LoupeRecv -->|ptrace.Traces| Batch
    Batch --> ProdExp
    Batch --> DebugExp
```

---

## 1. `agentloupeexporter` (Existing Stack → AgentLoupe)

### The Good Citizen Guarantee

AgentLoupe is an auxiliary developer debugging tool, not a critical telemetry sink. To ensure it **never degrades or backpressures production pipelines**, `agentloupeexporter` implements strict non-blocking guarantees:

1. **Non-Blocking Drop-and-Log Failure Policy (`drop_on_failure: true`)**:
   If the local AgentLoupe server is stopped, restarting, or unreachable, failed exports are logged as warnings and gracefully dropped. The exporter returns `nil` to the Collector pipeline, preventing upstream backpressure or pipeline errors.
2. **Bounded In-Memory Queue (`queue_size: 1000`)**:
   In-flight requests are buffered in a bounded in-memory queue that drops old items rather than blocking if telemetry spikes occur.
3. **Strict Timeout Guard (`timeout: 5s`)**:
   Requests to AgentLoupe are bounded by a configurable timeout (default 5 seconds), preventing hanging HTTP connections or goroutine leaks.

### Exporter Configuration Example

```yaml
exporters:
  agentloupe:
    endpoint: "http://localhost:8000/v1/traces"
    timeout: 5s
    queue_size: 1000
    drop_on_failure: true
    encoding: "json"

service:
  pipelines:
    traces:
      receivers: [otlp]
      processors: [batch]
      exporters: [debug, agentloupe]
```

### Exporter Configuration Reference

| Option | Type | Default | Description |
| :--- | :--- | :--- | :--- |
| `endpoint` | `string` | `"http://localhost:8000/v1/traces"` | Target URL for AgentLoupe OTLP/HTTP trace ingestion. |
| `timeout` | `duration` | `5s` | Maximum time allowed for each HTTP export request. |
| `queue_size` | `int` | `1000` | Maximum number of trace requests stored in the bounded memory queue. |
| `drop_on_failure` | `bool` | `true` | When `true`, logs a warning on connection failure or non-2xx status and returns `nil`. |
| `encoding` | `string` | `"json"` | Telemetry serialization wire format: `"json"` (default) or `"protobuf"`. |
| `headers` | `map[string]string` | `{}` | Optional custom HTTP headers attached to export requests. |

---

## 2. `agentloupereceiver` (AgentLoupe → Existing Stack)

### Scraper Architecture & Checkpointing

Unlike push-based receivers (such as `otlpreceiver`), `agentloupereceiver` is a **puller/scraper receiver** operating on a configurable timer:

1. **Keyset Cursor Pagination (`GET /api/spans?since_cursor=X&limit=N`)**:
   Polls the local AgentLoupe instance at `poll_interval` using keyset cursors `(start_time, span_id)`. Deterministic ordering ensures zero missed or duplicated spans across poll cycles.
2. **Durable Checkpointing (`cursor_file`)**:
   The receiver tracks its cursor in memory and optionally persists it to disk (`cursor_file`). When the Collector restarts, it reads the saved cursor and resumes exactly where it left off.
3. **Downtime Resilience**:
   If the local AgentLoupe server is offline, restarting, or returns HTTP 5xx errors, the receiver logs a warning and retries on the next poll cycle without crashing the Collector process.
4. **OTel Data Model Conversion**:
   Translates AgentLoupe span JSON objects into standard `ptrace.Traces`, accurately setting TraceID, SpanID, ParentSpanID, Name, Kind, StartTime, EndTime, Status, Resource attributes, Span attributes, and Span events.

### Receiver Configuration Example

Forward locally captured agent traces to a team Grafana Tempo or Jaeger backend:

```yaml
receivers:
  agentloupe:
    # Target URL of AgentLoupe's pagination endpoint
    endpoint: "http://localhost:8000/api/spans"
    # Polling frequency
    poll_interval: 5s
    # Max spans fetched per HTTP request
    batch_size: 100
    # Optional checkpoint file persisting cursor across Collector restarts
    cursor_file: ".agentloupe/collector.cursor"
    # Request timeout
    timeout: 5s

processors:
  batch:
    timeout: 1s
    send_batch_size: 256

exporters:
  # Export to shared team Tempo / Jaeger backend via OTLP gRPC
  otlp/tempo:
    endpoint: "tempo.internal:4317"
    tls:
      insecure: true

  # Or print to stdout for debugging
  debug:
    verbosity: detailed

service:
  pipelines:
    traces/forward:
      receivers: [agentloupe]
      processors: [batch]
      exporters: [otlp/tempo, debug]
```

### Receiver Configuration Reference

| Option | Type | Default | Description |
| :--- | :--- | :--- | :--- |
| `endpoint` | `string` | `"http://localhost:8000/api/spans"` | Target URL for AgentLoupe spans pagination endpoint. |
| `poll_interval` | `duration` | `5s` | Time between consecutive poll cycles. |
| `batch_size` | `int` | `100` | Maximum number of spans requested per HTTP call. |
| `cursor_file` | `string` | `""` | Optional file path for persisting the pagination cursor across Collector restarts. |
| `api_key` | `string` | `""` | Optional bearer token attached to the HTTP `Authorization` header. |
| `timeout` | `duration` | `5s` | Maximum time allowed for each HTTP poll request. |

---

## Complete Bidirectional Configuration

See `collector/example-collector-config.yaml` for a runnable configuration that runs both pipelines simultaneously:
- **`traces/ingest`**: OTLP Receiver → Batch → AgentLoupe Exporter + Debug.
- **`traces/scrape`**: AgentLoupe Receiver → Batch → Debug (or Tempo/Jaeger).

---

## Building the Custom Collector Distribution

We use the standard **OpenTelemetry Collector Builder (`ocb`)** to compile custom components into a standalone executable.

### Prerequisites

- Go `1.23+` installed on your system.
- OpenTelemetry Collector Builder (`ocb`):
  ```bash
  go install go.opentelemetry.io/collector/cmd/builder@v0.165.0
  ```

### Step 1: Compile the Binary

From the `collector/` directory:

```bash
builder --config builder-config.yaml
```

This compiles `agentloupe-collector` into `./dist/` bundling:
- Receivers: `agentloupe`, `otlp`
- Processors: `batch`
- Exporters: `agentloupe`, `debug`

### Step 2: Validate Configuration

Validate configuration syntax and semantics without launching services:

```bash
./dist/agentloupe-collector validate --config example-collector-config.yaml
```

### Step 3: Run the Collector

```bash
./dist/agentloupe-collector --config example-collector-config.yaml
```

---

## Development & Testing

Run unit tests and verify package compilation directly via the Go toolchain:

```bash
cd collector

# Run all unit tests with verbose output
go test -v ./...

# Verify clean compilation of all packages
go build ./...
```

The test suites verify:
- **`agentloupeexporter`**:
  - Configuration validation (valid configs, empty/invalid endpoints, zero timeouts, invalid encodings).
  - Factory lifecycle and default configuration instantiation.
  - Successful trace forwarding in both OTLP JSON and Protobuf formats.
  - Non-blocking drop-and-log failure policy verification against HTTP 500, HTTP 400, unreachable servers, and connection timeouts.
- **`agentloupereceiver`**:
  - Configuration validation (valid configs, negative intervals, batch sizes, invalid endpoints).
  - Accurate data mapping from AgentLoupe JSON to `ptrace.Traces` (TraceID, SpanID, ParentSpanID, Name, Kind, StartTime, EndTime, Status, Attributes, Resource, Events).
  - Keyset cursor pagination draining multiple pages sequentially.
  - Duplicate prevention ensuring zero duplicated spans across multiple poll cycles.
  - File-based cursor checkpointing surviving simulated Collector restarts.
  - Resilient error and downtime tolerance against HTTP 500/503 errors and unreachable servers.
  - Downstream consumer error handling ensuring cursor does not advance if consumer rejects a batch.
