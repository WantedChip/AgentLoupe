# Contributing to AgentLoupe

Thank you for your interest in contributing to **AgentLoupe**! We are building the standard, zero-infrastructure, OpenTelemetry-native local debugger for multi-agent LLM systems.

---

## 1. Code of Conduct

We are committed to providing a welcoming, inclusive, and harassment-free environment for all contributors. Please treat everyone with respect and empathy.

---

## 2. Architecture Overview

AgentLoupe is organized as a multi-language repository structured around clean separation of concerns:

```
agentloupe/
├── src/agentloupe/            # Core Python Package (src-layout)
│   ├── analysis/              # Welford O(1) anomaly detection & baselines
│   ├── capture/               # Checkpoint saver & decision rationale extraction
│   ├── ci/                    # Baseline extraction, CLI comparator & pytest plugin
│   ├── diff/                  # Myers Diff sequence alignment engine
│   ├── export/                # Standalone single-file HTML & bundle exports
│   ├── integrations/          # LangGraph & PydanticAI instrumentation handlers
│   ├── judge/                 # Pluggable LLM-as-Judge evaluation framework
│   ├── mcp/                   # Model Context Protocol tracing client & middleware
│   ├── otel/                  # OpenTelemetry semantic conventions & exporters
│   ├── redaction/             # Pre-storage regex PII & credential scrubbing
│   ├── replay/                # Breakpoints, session forking & run bundle loaders
│   ├── search/                # SQLite FTS5 Okapi BM25 full-text search
│   ├── server/                # FastAPI lazy server, WebSocket hub & static file hosting
│   └── storage/               # SQLite schema, WAL management & virtual columns
├── ui/                        # Web Frontend (Vite + React + TypeScript)
│   ├── src/components/        # Timeline waterfall, React Flow DAG, State Inspector
│   └── src/stores/            # Zustand v5 state stores & WebSocket subscribers
├── editors/vscode/            # Official VS Code Extension (TypeScript)
│   └── src/                   # Gutter decorators, hover providers & sidebar webview
├── collector/                 # OpenTelemetry Collector Custom Components (Go)
│   ├── exporter/              # agentloupeexporter (non-blocking trace teeing)
│   └── receiver/              # agentloupereceiver (keyset cursor scraping)
├── docs/                      # MkDocs Material Documentation Hub (Diátaxis structure)
├── tests/                     # 100% offline automated test suite
└── examples/                  # Production-grade examples (LangGraph, PydanticAI, CrewAI)
```

---

## 3. Development Environment Setup

### 3.1 Prerequisites
- **Python:** `>= 3.10`
- **uv:** (Recommended) Fast Python package manager ([Installation Guide](https://docs.astral.sh/uv/))
- **Node.js & pnpm:** `>= 18.0` and `pnpm >= 9.0` (for UI and VS Code extension development)
- **Go:** `>= 1.22` (only if modifying OpenTelemetry Collector components)

### 3.2 Setting Up the Python Environment
Clone the repository and install all development dependencies:

```bash
# Clone the repository
git clone https://github.com/agentloupe/agentloupe.git
cd agentloupe

# Sync virtual environment and dev dependencies with uv
uv sync --dev
```

Test that the CLI works locally:
```bash
uv run agentloupe --version
```

### 3.3 Setting Up the Frontend UI
If you are developing or modifying the browser UI:
```bash
cd ui
pnpm install
pnpm dev
```
The Vite development server will start with hot module reloading on `http://localhost:5173`.

### 3.4 Setting Up the VS Code Extension
If you are developing the VS Code extension:
```bash
cd editors/vscode
pnpm install
pnpm compile
```

---

## 4. Running Tests

We enforce high test coverage and strict regression testing across all surfaces.

### 4.1 Python Backend Tests
Run the complete Python test suite:
```bash
uv run pytest
```
Run tests with coverage or run specific modules:
```bash
uv run pytest tests/test_crewai_validation.py -v
```

### 4.2 Frontend UI Tests
```bash
pnpm --dir ui test
```

### 4.3 VS Code Extension Tests
```bash
pnpm --dir editors/vscode test
```

### 4.4 Go Collector Tests
```bash
cd collector
go test -v ./...
```

### 4.5 Security Vulnerability Auditing
We require zero known vulnerabilities in dependencies:
```bash
# Audit Python dependencies
uv run pip-audit

# Audit Go Collector dependencies
cd collector && govulncheck ./...
```

---

## 5. Building & Serving Documentation

Documentation is built using **MkDocs Material** following the Diátaxis framework.

### 5.1 Local Live Preview
Start the local MkDocs documentation server:
```bash
uv run mkdocs serve
```
Open `http://127.0.0.1:8000` to preview documentation changes in real time with instant live reload.

### 5.2 Strict Production Build
Before submitting documentation changes, ensure that `mkdocs build` completes with zero broken links or warnings:
```bash
uv run mkdocs build --strict
```

---

## 6. Architectural Invariants & Guarantees

Every contribution must honor AgentLoupe's locked architectural invariants:

1. **The Zero-Infrastructure Guarantee:**
   - AgentLoupe must **never** require Docker, Docker Compose, PostgreSQL, Redis, ClickHouse, or external cloud accounts for local debugging.
   - Core storage must remain embedded SQLite (WAL mode).
   - Server lifecycle must remain lazy and auto-terminating after 30 minutes of inactivity.

2. **100% Attribute-Driven Core:**
   - The core ingestion server (`/v1/traces`), database, DAG derivation engine, and CI baseline comparator must operate strictly on standard OpenTelemetry attributes (`gen_ai.*`, `code.*`) and namespaced extensions (`agentloupe.*`).
   - Framework-specific quirks must be isolated inside external adapters or lifecycle callbacks; never hardcode vendor branching in `src/agentloupe/storage/` or `src/agentloupe/server/`.

3. **Offline Test Isolation:**
   - All automated unit and integration tests must run 100% offline with zero live API keys and zero outbound network calls. Use deterministic mock models (`TestModel`, `FakeListLLM`) or offline fixtures.

4. **The Good Citizen Guarantee:**
   - Exporter components must implement non-blocking drop-and-log failure policies under server downtime to ensure upstream production telemetry pipelines never stall or backpressure.

5. **Zero Data Leakage / Privacy Posture:**
   - AgentLoupe has zero analytics, zero telemetry beacons, and zero phone-home.
   - PII and credentials must be sanitized before writing to SQLite or emitting spans.

---

## 7. Pull Request Workflow

1. **Create a Topic Branch:** Create a descriptively named branch off `main` (e.g. `feat/mcp-pagination`, `fix/timeline-waterfall-ttft`, `docs/crewai-guide`).
2. **Make Focused Changes:** Keep changes atomic and directly relevant to the issue or feature.
3. **Verify Tests & Linting:**
   - Ensure `uv run pytest` passes 100%.
   - Ensure `uv run mkdocs build --strict` passes cleanly if documentation was changed.
   - Verify zero security vulnerabilities with `uv run pip-audit`.
4. **Update Documentation & Changelog:**
   - If adding a feature or changing CLI/API behavior, update the relevant files in `docs/` and `CHANGELOG.md`.
5. **Submit Pull Request:** Open a PR against `main` with a clear explanation of what changed, why, and how it was verified.

