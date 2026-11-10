# AgentLoupe OpenTelemetry Collector Components

This directory contains the custom OpenTelemetry Collector components for **AgentLoupe**, enabling zero-friction integration with existing production observability pipelines.

The primary component introduced in Phase v0.9.1 is **`agentloupeexporter`**, an OTel Collector trace exporter that tees a parallel copy of live traces directly into a local AgentLoupe instance without modifying application code or production instrumentation.

---

## Architecture & "Good Citizen" Guarantee

In enterprise and production setups, applications often already stream OpenTelemetry traces to a central OpenTelemetry Collector, which in turn exports them to backends like Grafana Tempo, Jaeger, Datadog, or Honeycomb.

The **AgentLoupe Exporter** acts as a lightweight side-tap:

```mermaid
flowchart LR
    App1["Instrumented App (LangGraph / PydanticAI)"] -->|OTLP gRPC/HTTP| Recv["OTLP Receiver (:4317 / :4318)"]
    App2["Backend Services / Agents"] -->|OTLP| Recv

    subgraph Collector["OpenTelemetry Collector Pipeline"]
        Recv --> Batch["Batch Processor"]
        Batch --> FanOut{"Pipeline Fan-Out"}
        FanOut --> ProdExp["Production Exporters<br/>(Tempo / Jaeger / Datadog)"]
        FanOut --> LoupeExp["agentloupeexporter<br/>(Drop-and-Log Policy)"]
    end

    ProdExp --> CentralDB[("Central Telemetry Store")]
    LoupeExp -->|OTLP/HTTP /v1/traces| LocalLoupe["AgentLoupe Local Server<br/>(:8000)"]
    LocalLoupe --> SQLite[("Local SQLite (.agentloupe/)")]
    LocalLoupe --> UI["AgentLoupe DevTools UI & VS Code"]
```

### The Good Citizen Guarantee

AgentLoupe is an auxiliary developer debugging tool, not a critical telemetry sink. To ensure it **never degrades or backpressures production pipelines**, `agentloupeexporter` implements strict non-blocking guarantees:

1. **Non-Blocking Drop-and-Log Failure Policy (`drop_on_failure: true`)**:
   If the local AgentLoupe server is stopped, restarting, or unreachable, failed exports are logged as warnings and gracefully dropped. The exporter returns `nil` to the Collector pipeline, preventing upstream backpressure or pipeline errors.
2. **Bounded In-Memory Queue (`queue_size: 1000`)**:
   In-flight requests are buffered in a bounded in-memory queue that drops old items rather than blocking if telemetry spikes occur.
3. **Strict Timeout Guard (`timeout: 5s`)**:
   Requests to AgentLoupe are bounded by a configurable timeout (default 5 seconds), preventing hanging HTTP connections or goroutine leaks.

---

## Ready-to-Copy Configuration Snippet

To tap AgentLoupe into an existing Collector configuration, add `agentloupe` under `exporters` and include it in your traces pipeline `exporters` list:

```yaml
exporters:
  # 1. Define the AgentLoupe exporter
  agentloupe:
    # Target URL of AgentLoupe's local OTLP/HTTP ingestion endpoint
    endpoint: "http://localhost:8000/v1/traces"
    # Maximum time allowed per HTTP export attempt
    timeout: 5s
    # Bounded in-memory queue capacity (Good Citizen Guarantee)
    queue_size: 1000
    # Drop failed batches with a warning rather than failing the pipeline
    drop_on_failure: true
    # Wire encoding: "json" (default) or "protobuf"
    encoding: "json"

service:
  pipelines:
    traces:
      receivers: [otlp]
      processors: [batch]
      # 2. Add 'agentloupe' alongside your existing exporters
      exporters: [debug, agentloupe]
```

---

## Configuration Reference

| Option | Type | Default | Description |
| :--- | :--- | :--- | :--- |
| `endpoint` | `string` | `"http://localhost:8000/v1/traces"` | Target URL for AgentLoupe OTLP/HTTP trace ingestion. Must be valid `http` or `https` URL. |
| `timeout` | `duration` | `5s` | Maximum time allowed for each HTTP export request. |
| `queue_size` | `int` | `1000` | Maximum number of trace requests stored in the bounded memory queue. |
| `drop_on_failure` | `bool` | `true` | When `true`, logs a warning on connection failure or non-2xx status and returns `nil`, protecting upstream pipelines. |
| `encoding` | `string` | `"json"` | Telemetry serialization wire format: `"json"` (human-readable OTLP JSON) or `"protobuf"` (`application/x-protobuf`). |
| `headers` | `map[string]string` | `{}` | Optional custom HTTP headers attached to export requests (e.g. auth tokens or session headers). |

---

## Building the Custom Collector

Because custom Collector components must be compiled into the binary, we use the standard **OpenTelemetry Collector Builder (`ocb`)**.

### Prerequisites

- Go `1.23+` installed on your system.
- OpenTelemetry Collector Builder (`ocb`):
  ```bash
  go install go.opentelemetry.io/collector/cmd/builder@v0.165.0
  ```

### Step 1: Build the Binary

From the `collector/` directory, run:

```bash
builder --config builder-config.yaml
```

This compiles a custom Collector binary containing `agentloupeexporter`, `otlpreceiver`, `batchprocessor`, and `debugexporter` into `./dist/agentloupe-collector` (or `.exe` on Windows).

### Step 2: Validate Configuration

Validate your configuration without starting the server:

```bash
./dist/agentloupe-collector validate --config example-collector-config.yaml
```

### Step 3: Run the Collector

```bash
./dist/agentloupe-collector --config example-collector-config.yaml
```

Send test traces to `http://localhost:4318/v1/traces` or `grpc://localhost:4317`. They will simultaneously print to your terminal (via `debug`) and appear in your local AgentLoupe UI (via `agentloupe`).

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

Unit tests cover:
- Configuration validation (valid configurations, empty/invalid endpoints, non-positive timeouts/queues, unsupported encodings).
- Factory lifecycle and default configuration instantiation.
- Successful trace forwarding in both OTLP JSON and Protobuf formats against a mock HTTP server.
- Non-blocking drop-and-log failure policy verification against HTTP 500, HTTP 400, unreachable servers, and connection timeouts.
