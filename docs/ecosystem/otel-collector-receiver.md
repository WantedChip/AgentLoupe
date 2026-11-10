# Bulk-Export AgentLoupe Sessions to Your Team's Backend

**Component:** `agentloupereceiver`  
**Phase:** v0.9.2 Ecosystem Connectors & Hardening  
**Target:** OpenTelemetry Collector v1.71.0 / v0.165.0+  
**Audience:** Platform engineers, AI developers, and observability leads centralizing local agent traces.

---

## 1. Overview

While developers debug agent runs locally using AgentLoupe's zero-infra SQLite database (`.agentloupe/traces.db`), team leaders and platform engineers frequently need to centralize those debugging runs into a shared backend (e.g. **Grafana Tempo**, **Jaeger**, **Datadog**, or an OpenSearch trace cluster) for team retrospectives, benchmark scoring, and regression tracking.

The `agentloupereceiver` is a puller/scraper trace receiver that queries the local AgentLoupe daemon's machine-readable export endpoint (`GET /api/spans`), converts stored spans into standard `ptrace.Traces`, and dispatches them through the Collector pipeline.

```mermaid
flowchart LR
    subgraph DeveloperMachine["Developer Workstation"]
        Agent["Multi-Agent Pipeline<br/>(LangGraph / PydanticAI)"] -->|Local Traces| LocalLoupe["AgentLoupe Local Server (:8000)<br/>FastAPI + SQLite"]
        
        subgraph LocalCollector["OpenTelemetry Collector Daemon"]
            Receiver["agentloupereceiver<br/>(Puller Scraper)"]
            Batch["batch processor"]
            CursorFile[("Durable Checkpoint<br/>.agentloupe/collector.cursor")]
            
            Receiver <-->|Read / Write Cursor| CursorFile
            Receiver --> Batch
        end
    end

    subgraph CentralObservability["Shared Central Backends"]
        Batch -->|OTLP gRPC :4317| Tempo[("Grafana Tempo / Jaeger<br/>Central Cluster")]
        Batch -->|OTLP Export| Other["Datadog / New Relic"]
    end

    LocalLoupe -->|GET /api/spans?since_cursor=X| Receiver
```

---

## 2. Keyset Cursor Scraping & Checkpoint Architecture

### Deterministic Keyset Cursor Pagination
Push-based streaming into a Collector can cause duplicate spans or dropped events during network disruptions. `agentloupereceiver` uses deterministic keyset cursor pagination:
- Queries `GET /api/spans?since_cursor=<cursor>&limit=<batch_size>`.
- The server queries SQLite using a composite index on `(start_time, span_id)`, executing:
  ```sql
  WHERE (start_time > ? OR (start_time = ? AND span_id > ?))
  ORDER BY start_time ASC, span_id ASC
  LIMIT ?
  ```
- Span events and attributes are bulk-retrieved from `span_events` and attached.
- The server returns `{ "spans": [...], "next_cursor": "<cursor>", "has_more": bool }`.
- When `has_more: true`, the receiver drains subsequent pages immediately before sleeping for `poll_interval`.

### Durable File-Based Checkpointing (`cursor_file`)
- When configured, the receiver updates an on-disk cursor file (e.g. `.agentloupe/collector.cursor`) atomically upon every successful dispatch.
- If the developer reboots their machine or restarts the Collector daemon, the receiver reads the saved cursor and resumes exactly where it stopped.
- **Zero duplicates:** No spans are processed or exported twice.
- **Corrupted Cursor Recovery:** If the cursor file becomes unreadable, binary, or corrupted, the receiver automatically falls back to an empty cursor without crashing, logging a warning and re-syncing safely.

### Downtime & Error Tolerance
- If the local AgentLoupe daemon is offline or restarting, the receiver absorbs connection errors and retries on the next poll cycle.
- HTML error pages (e.g. 502 Bad Gateway from local reverse proxies) and truncated responses are safely ignored without panicking.
- Outgoing payloads are capped to 32MB via `io.LimitReader`, and negative timestamps are clamped to zero to prevent 64-bit integer underflow.

---

## 3. Quickstart Configuration

Add `agentloupe` under `receivers` in your collector configuration:

```yaml
receivers:
  agentloupe:
    # URL of AgentLoupe's pagination endpoint
    endpoint: "http://localhost:8000/api/spans"
    # Polling frequency
    poll_interval: 5s
    # Max spans fetched per HTTP request (clamped to 1000)
    batch_size: 100
    # Checkpoint file for restart persistence
    cursor_file: ".agentloupe/collector.cursor"
    # HTTP request timeout
    timeout: 5s
    # Optional API key if local server requires authentication
    api_key: ""

processors:
  batch:
    timeout: 1s
    send_batch_size: 256

exporters:
  # Forward to your shared team Tempo instance
  otlp/tempo:
    endpoint: "tempo.internal:4317"
    tls:
      insecure: true

  # Also write to stdout for verification
  debug:
    verbosity: basic

service:
  pipelines:
    traces:
      receivers: [agentloupe]
      processors: [batch]
      exporters: [otlp/tempo, debug]
```

---

## 4. Configuration Reference

| Option | Type | Default | Clamped Bounds | Description |
| :--- | :--- | :--- | :--- | :--- |
| `endpoint` | `string` | `"http://localhost:8000/api/spans"` | Must be valid `http://` or `https://` URI with host | The pagination endpoint of the AgentLoupe daemon. |
| `poll_interval` | `duration` | `5s` | $> 0\text{s}$ | How often the receiver queries AgentLoupe for new spans. |
| `batch_size` | `int` | `100` | $1 \le N \le 1000$ | Maximum number of spans retrieved per HTTP request. |
| `cursor_file` | `string` | `""` | File path | Optional file path where the keyset cursor is stored across restarts. |
| `timeout` | `duration` | `5s` | $> 0\text{s}$ | HTTP request timeout for each scrape query. |
| `api_key` | `string` | `""` | Any string | Optional Bearer authorization token sent in the `Authorization` header. |

---

## 5. Building with OpenTelemetry Collector Builder (OCB)

To bundle `agentloupereceiver` into a custom collector binary:

### Builder Manifest (`builder-config.yaml`)

```yaml
dist:
  name: custom-collector
  output_path: ./dist
  otelcol_version: 0.165.0

receivers:
  - gomod: go.opentelemetry.io/collector/receiver/otlpreceiver v0.165.0
  # AgentLoupe Receiver module
  - gomod: github.com/agentloupe/agentloupe/collector/receiver/agentloupereceiver v0.9.2
    path: ./collector/receiver/agentloupereceiver

processors:
  - gomod: go.opentelemetry.io/collector/processor/batchprocessor v0.165.0

exporters:
  - gomod: go.opentelemetry.io/collector/exporter/debugexporter v0.165.0
  - gomod: go.opentelemetry.io/collector/exporter/otlpexporter v0.165.0
```

Run builder:
```bash
builder --config builder-config.yaml
```

---

## 6. Verification & Troubleshooting

### Inspecting Scrape Progress
Start your collector and watch the console output:
```
INFO  agentloupereceiver/receiver.go:120  scraped and dispatched span batch  {"endpoint": "http://localhost:8000/api/spans", "spans": 24, "next_cursor": "1731283200000_s-01"}
```

### Checking the Checkpoint
Verify the checkpoint file has been written to disk:
```bash
cat .agentloupe/collector.cursor
# Output: 1731283200000_s-01
```

If the Collector is restarted, it will log:
```
INFO  agentloupereceiver/receiver.go:75  resuming scraping from saved cursor  {"cursor": "1731283200000_s-01"}
```
Only new spans recorded after that timestamp and ID will be queried and forwarded.
