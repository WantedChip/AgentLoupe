# Add AgentLoupe to an Existing OTel Collector Pipeline

**Component:** `agentloupeexporter`  
**Phase:** v0.9.1 Ecosystem Connectors & Hardening  
**Target:** OpenTelemetry Collector v1.71.0 / v0.165.0+  
**Audience:** Platform, SRE, and AI engineering teams operating an OpenTelemetry Collector.

---

## 1. Overview

If your organization already collects application telemetry via an OpenTelemetry Collector, you can route agent traces directly into AgentLoupe **without modifying a single line of application code**.

By adding `agentloupeexporter` as a secondary exporter in your collector pipeline, the collector creates a local "tee" (tap), forwarding a copy of all trace spans directly to AgentLoupe's local OTLP ingestion endpoint (`http://localhost:8000/v1/traces`).

```mermaid
flowchart LR
    App["Application / Agent<br/>(OTel Instrumented)"] -->|OTLP gRPC :4317 / HTTP :4318| CollectorRecv["OTel Collector<br/>otlpreceiver"]
    CollectorRecv --> Batch["batch processor"]
    
    Batch -->|Primary Production Export| ProdBackend["Production Backend<br/>(Datadog / Tempo / Honeycomb)"]
    Batch -->|Secondary Parallel Tee| LoupeExp["agentloupeexporter<br/>(Good Citizen Drop-and-Log)"]
    
    LoupeExp -->|OTLP/HTTP /v1/traces| LocalLoupe["AgentLoupe Local Server<br/>(:8000)"]
    LocalLoupe --> LocalUI["Local Web UI & VS Code Extension"]
```

---

## 2. The Good Citizen Guarantee

Developer debugging tools must never degrade or destabilize upstream production infrastructure. `agentloupeexporter` is built around the **Good Citizen Guarantee**:

1. **Non-Blocking Drop-and-Log Failure Policy (`drop_on_failure: true`)**:
   If the local AgentLoupe server is stopped, restarting, unreachable, or responding with error codes (e.g. 429, 500, 502, 503), the exporter logs a warning containing the span count and target endpoint and drops the batch. It returns `nil` to the Collector pipeline, preventing upstream pipeline errors or stalls.
2. **Bounded In-Memory Queue (`queue_size: 1000`, clamped to `50000`)**:
   In-flight spans are buffered in a bounded in-memory queue. Spans are processed asynchronously with `BlockOnOverflow: false`, ensuring that sudden traffic spikes drop excess spans rather than blocking caller goroutines.
3. **Strict Request Timeout (`timeout: 5s`)**:
   Every HTTP request to AgentLoupe is bounded by a 5-second timeout. Hanging sockets or frozen daemons are aborted promptly, preventing goroutine leaks.
4. **Discarding Limit Reader**:
   Server responses are consumed via an `io.LimitReader(resp.Body, 64*1024)`, preventing memory exhaustion from oversized error payloads.

---

## 3. Quickstart Configuration

Add the following snippets to your OpenTelemetry Collector configuration file (e.g. `collector-config.yaml`):

```yaml
receivers:
  otlp:
    protocols:
      grpc:
        endpoint: "0.0.0.0:4317"
      http:
        endpoint: "0.0.0.0:4318"

processors:
  batch:
    timeout: 1s
    send_batch_size: 256

exporters:
  # 1. Your primary production exporter (e.g. Grafana Tempo, Datadog)
  otlp/tempo:
    endpoint: "tempo.internal:4317"
    tls:
      insecure: true

  # 2. Add the AgentLoupe tee exporter
  agentloupe:
    # Local AgentLoupe OTLP ingestion endpoint
    endpoint: "http://localhost:8000/v1/traces"
    # Timeout per export request
    timeout: 5s
    # In-memory queue size (max 50,000)
    queue_size: 1000
    # Drop failed batches without bubbling errors upstream
    drop_on_failure: true
    # Serialization format: "json" (default) or "protobuf"
    encoding: "json"

service:
  pipelines:
    traces:
      receivers: [otlp]
      processors: [batch]
      # Tee telemetry to both your team backend and local AgentLoupe
      exporters: [otlp/tempo, agentloupe]
```

---

## 4. Configuration Reference

| Option | Type | Default | Clamped Bounds | Description |
| :--- | :--- | :--- | :--- | :--- |
| `endpoint` | `string` | `"http://localhost:8000/v1/traces"` | Must be valid `http://` or `https://` URI with host | The OTLP/HTTP ingestion URL of the AgentLoupe daemon. |
| `timeout` | `duration` | `5s` | $> 0\text{s}$ | Maximum duration allowed for each HTTP export call. |
| `queue_size` | `int` | `1000` | $1 \le N \le 50000$ | Maximum number of trace batches stored in the bounded memory queue. |
| `drop_on_failure` | `bool` | `true` | `true` or `false` | When `true`, failed requests log a warning and return `nil`, protecting upstream pipelines. |
| `encoding` | `string` | `"json"` | `"json"` or `"protobuf"` | Wire format: `"json"` (`application/json`) or `"protobuf"` (`application/x-protobuf`). |
| `headers` | `map[string]string` | `{}` | Key-value pairs | Optional custom HTTP headers attached to each outgoing request. |

---

## 5. Building a Custom Collector with OCB

To compile `agentloupeexporter` into your collector distribution, use the [OpenTelemetry Collector Builder (OCB)](https://github.com/open-telemetry/opentelemetry-collector/tree/main/cmd/builder).

### Builder Configuration (`builder-config.yaml`)

```yaml
dist:
  name: custom-collector
  description: "OTel Collector with AgentLoupe components"
  output_path: ./dist
  otelcol_version: 0.165.0

receivers:
  - gomod: go.opentelemetry.io/collector/receiver/otlpreceiver v0.165.0

processors:
  - gomod: go.opentelemetry.io/collector/processor/batchprocessor v0.165.0

exporters:
  - gomod: go.opentelemetry.io/collector/exporter/debugexporter v0.165.0
  - gomod: go.opentelemetry.io/collector/exporter/otlpexporter v0.165.0
  # AgentLoupe Exporter module
  - gomod: github.com/agentloupe/agentloupe/collector/exporter/agentloupeexporter v0.9.1
    path: ./collector/exporter/agentloupeexporter
```

Run builder:
```bash
builder --config builder-config.yaml
```

---

## 6. Verification & Troubleshooting

### Verify Ingestion in AgentLoupe
1. Start AgentLoupe locally:
   ```bash
   uv run agentloupe server
   ```
2. Run your application or emit an OTel test trace to your Collector (`http://localhost:4318/v1/traces`).
3. Open `http://localhost:8000` in your browser or open the VS Code extension. The trace will appear in the timeline immediately.

### Inspecting Dropped Batches
If AgentLoupe is stopped while the Collector runs with `drop_on_failure: true`, check the Collector logs:
```
WARN  agentloupeexporter/exporter.go:74  agentloupe exporter: dropped batch due to connection error  {"endpoint": "http://localhost:8000/v1/traces", "spans": 12, "error": "dial tcp [::1]:8000: connectex: No connection could be made"}
```
The Collector logs this warning and continues forwarding all spans to your primary production exporters without disruption.
