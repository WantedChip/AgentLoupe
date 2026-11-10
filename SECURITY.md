# Security Policy

AgentLoupe takes security, user privacy, and data isolation seriously. Because AgentLoupe is designed to inspect, trace, and debug AI agent workloads—which frequently handle sensitive enterprise data, customer prompts, system instructions, and tool outputs—we enforce strict architectural boundaries to guarantee that your code and traces remain entirely under your control.

---

## 1. Reporting a Vulnerability

If you discover a security vulnerability or security weakness in AgentLoupe, please report it responsibly. **Do not create public GitHub issues for security vulnerabilities.**

### Disclosure Channels
- **GitHub Private Vulnerability Reporting (PVR) (Recommended):** Submit a confidential advisory directly via GitHub under the Security tab of the AgentLoupe repository.
- **Dedicated Security Email:** Email `security@agentloupe.dev` with full details, steps to reproduce, and impact assessment.

### Response SLA & Timeline
- **Initial Response & Acknowledgment:** Within **48 hours**.
- **Assessment & Triage:** Within **5 business days**, including severity rating and reproduction status.
- **Patch & Advisory Release:** Critical vulnerabilities are prioritized for resolution and patch distribution within **14 business days** or coordinated disclosure.

---

## 2. Network Egress & Data Privacy Guarantees

AgentLoupe is engineered from day one as a **100% local-first tool**. We uphold the following absolute guarantees:

### Zero Tracking & Telemetry
- **No Phone-Home:** AgentLoupe contains zero analytics, usage tracking, telemetry beacons, error reporting pingbacks, or background phone-home mechanisms.
- **Local SQLite Storage:** All captured traces, spans, decision rationales, and execution events are stored in a local SQLite database on your machine (defaulting to `~/.agentloupe/traces.db` or workspace-local `.agentloupe/traces.db`). Spans never leave your local environment unless you explicitly configure the OpenTelemetry Collector receiver to export them to an external endpoint.

### Outbound Network Calls: LLM-as-Judge Hook
- **Strictly Off-by-Default:** The LLM-as-Judge evaluation hook (`src/agentloupe/judge/`) is the **only component** in AgentLoupe capable of making outbound network calls.
- **Explicit On-Demand Trigger Only:** The judge hook makes **zero** network requests upon server startup, library import, extension activation, or trace ingestion. Outbound calls to configured LLM providers (e.g., OpenAI, Anthropic, or custom endpoints) occur **only and strictly** when an authorized user explicitly initiates an evaluation via `POST /api/traces/{trace_id}/spans/{span_id}/judge` or by clicking the "Judge" button in the State Inspector UI.

---

## 3. Guide to Running 100% Air-Gapped / Offline

For high-security, defense, healthcare, or air-gapped enterprise environments, AgentLoupe can run in complete isolation with zero internet connectivity.

### Step 1: Ensure Local-Only LLM Providers
If you use the LLM-as-Judge evaluation feature offline, point the evaluator at an on-premise or local model server (such as Ollama, vLLM, or LMStudio) using `localhost` or internal cluster addresses:
```bash
# Configure local Ollama or vLLM endpoint
export OPENAI_BASE_URL="http://127.0.0.1:11434/v1"
export OPENAI_API_KEY="local-no-auth"
```
Or simply leave the judge hook unconfigured. In this state, AgentLoupe makes zero outbound requests under any circumstance.

### Step 2: Collector Network Topology
When running the OpenTelemetry Collector components (`agentloupeexporter` or `agentloupereceiver`):
- Ensure `endpoint` fields in `example-collector-config.yaml` point strictly to internal loopback addresses (e.g. `http://127.0.0.1:8000/v1/traces` and `http://127.0.0.1:8000/api/spans`).
- Both Collector components enforce URL scheme validation (restricting targets strictly to `http` and `https`), rejecting unknown schemes and preventing unauthorized network tunneling.

### Step 3: Local Package Installation
When operating inside an offline air-gapped environment:
- Install Python wheels via local directory wheelhouses:
  ```bash
  uv pip install --no-index --find-links=/path/to/wheels agentloupe
  ```
- Install the VS Code extension using the pre-packaged `.vsix` bundle:
  ```bash
  code --install-extension agentloupe-0.8.0.vsix
  ```

---

## 4. Secrets Handling Guarantees

AI traces often touch authorization headers, API keys, and sensitive tool parameters. AgentLoupe enforces strict protections regarding credentials:

1. **No Secret Persistence in Telemetry:**
   - Provider API keys (OpenAI, Anthropic, Bearer tokens) are **never** stored in span attributes, span events, or SQLite database tables (`spans`, `span_events`, `decision_rationale`).
   - The judge evaluation runner persists only the evaluation criteria, score, label, model name, and evaluation rationale—never the authentication credentials used to query the judge model.
2. **No Secret Leakage in Logs or Error Messages:**
   - Exception handlers across the FastAPI daemon, Collector components, and judge hooks sanitize log messages.
   - When credentials are missing or invalid, errors state only the expected environment variable names (e.g. `$OPENAI_API_KEY`) and documentation pointers. They never echo partial tokens, file contents, or filesystem permission details.
3. **OS Keychain & Restricted File Permissions:**
   - Credentials stored via `CredentialManager` utilize the OS-native credential store (Windows Credential Manager, macOS Keychain, Linux SecretService) whenever available.
   - When falling back to file storage (`~/.config/agentloupe/credentials.json`), POSIX filesystem permissions are strictly enforced with mode `0600` (read/write restricted exclusively to the file owner).
4. **Child Span Metadata Scrubbing:**
   - `JudgeResult.metadata` records only operational execution metrics (such as latency, token usage, and parsing status). Authentication headers, tokens, and authorization parameters are strictly excluded.

---

## 5. Supported Versions

| Version | Supported |
|---|---|
| `v0.9.x` | :white_check_mark: |
| `v0.8.x` | :white_check_mark: |
| `< v0.8.0` | :x: |
