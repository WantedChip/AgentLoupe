# AgentLoupe for Visual Studio Code

[![Visual Studio Marketplace](https://img.shields.io/badge/Visual_Studio_Marketplace-agentloupe-blue?logo=visual-studio-code)](https://marketplace.visualstudio.com/items?itemName=agentloupe.agentloupe)
[![Open VSX](https://img.shields.io/badge/Open_VSX-agentloupe-purple)](https://open-vsx.org/extension/agentloupe/agentloupe)
[![License: MIT](https://img.shields.io/badge/License-MIT-emerald.svg)](https://github.com/agentloupe/agentloupe/blob/main/LICENSE)
[![OpenTelemetry Native](https://img.shields.io/badge/OpenTelemetry-Native-cyan.svg)](https://opentelemetry.io)

Zero-infra, OpenTelemetry-native local debugger and execution visualizer for multi-agent LLM pipelines directly in your editor.

---

## Honest Positioning: What AgentLoupe Is (and Isn't)

AgentLoupe is **not** a hosted enterprise SaaS platform, a cloud trace aggregation warehouse, or a complex production APM stack. It requires no Docker containers, no cloud accounts, and zero cloud API keys to run.

Instead, AgentLoupe is a **lightweight, developer-first, in-editor complement to production tools like LangGraph Studio, Langfuse, or Arize Phoenix**. While those platforms excel at team collaboration, prompt evaluation, and centralized production monitoring, AgentLoupe is optimized for the local inner development loop:

- **Zero-Infrastructure**: Everything runs locally on your workstation using SQLite and low-overhead WebSockets.
- **Directly in Context**: Telemetry, execution latency, decision rationales, and agent DAGs are presented right alongside your code, without constant context-switching to an external browser tab.
- **OpenTelemetry-Native**: Uses standard OpenTelemetry GenAI semantic conventions, making traces portable and vendor-neutral.

---

## Key Features & Walkthrough

### 1. Live Telemetry Streaming & Background Daemon Auto-Spawn
- Connects automatically to your local AgentLoupe server via WebSocket (`/ws/stream` or `/ws/traces`) with exponential backoff and automatic reconnects.
- Auto-spawns the background trace daemon on demand (`uv run agentloupe server`) if not already running, and cleanly terminates daemon process trees upon VS Code shutdown.
- Low-latency streaming delivers spans and token progress events as your agent pipelines execute in real time.

### 2. Inline Gutter Decorations & Execution Markers
- Functions executed by active agent runs are marked with theme-adaptive loupe indicators directly in the editor gutter:
  - 🟢 **Green Loupe**: Execution completed cleanly and successfully.
  - 🔴 **Red Loupe**: Execution failed or triggered an anomaly / exception flag.
  - 🔵 **Blue Loupe**: Function is actively executing.
- **Dynamic Symbol Resolution**: Uses VS Code's language server protocol (`vscode.executeDocumentSymbolProvider`) with language-aware regex fallback (Python, TypeScript, JavaScript), ensuring decorations stick to true function definition lines even as edits insert or remove lines elsewhere in the file.
- Recomputations are debounced at 300ms to guarantee zero typing latency.

### 3. Rich Markdown Telemetry Hovers
- Hover over any decorated function line to inspect rich Markdown execution telemetry:
  - **Execution Summary**: Status badges, duration (normalized across nanosecond, microsecond, and millisecond scales), and timestamp.
  - **Identification**: Run ID and Span ID.
  - **Error Diagnostic Blocks**: Formatted exception types, messages, and callouts when failures occur.
  - **Decision Rationales**: Routing choices, model confidence scores, and step rationales.
  - **Token Metrics**: Prompt tokens, completion tokens, and total usage.
  - **Quick Action Links**: Clickable commands to open the full trace in the web UI (`agentloupe.openTrace`) or copy the Run ID to the clipboard (`agentloupe.copyRunId`).

### 4. Interactive Activity Bar Sidebar DAG Graph View
- Access the **AgentLoupe** view container in the Activity Bar (`agentloupe-sidebar`) to view the live **Execution Graph**.
- Purpose-built SVG directed acyclic graph (DAG) layout engine designed specifically for narrow editor sidebars (250px–400px).
- Highlights agent loops, chains, tools, and LLM calls with categorized badges, active execution marker pulses, and directed bezier flow curves.
- Includes pan/zoom controls, fit-to-view, and an inspector detail drawer showing latency, call counts, model parameters, and code locations.

### 5. `ViewColumn.One` Code Navigation
- Clicking any node card or code reference link in the sidebar graph immediately opens the corresponding source file and jumps directly to the function definition in `ViewColumn.One`.
- Inspect multi-agent topology side-by-side with your active code implementation without losing context.

---

## Supported Frameworks

- **LangGraph** (`langgraph>=0.2.20`): Full Pregel execution trees, conditional router branches, tool calls, and state checkpoints.
- **PydanticAI** (`pydantic-ai>=0.1.0`): Native v2 instrumentation, structured model outputs, retry loops, and system prompts.
- **Model Context Protocol (MCP)**: Universal client-side instrumentation for local and remote MCP tools with session grouping.
- **CrewAI & OpenLLMetry**: OpenTelemetry-compliant multi-agent workflows and hierarchical routing.

---

## Getting Started

### Installation Options

#### 1. Visual Studio Marketplace
1. Open VS Code.
2. Open the Extensions view (`Ctrl+Shift+X` on Windows/Linux or `Cmd+Shift+X` on macOS).
3. Search for `AgentLoupe` and click **Install**.

#### 2. Open VSX Registry (Cursor, Windsurf, VSCodium)
1. Open your editor's Extension view.
2. Search for `AgentLoupe` and click **Install**.
3. Or install via the Open VSX CLI:
   ```bash
   ovsx get agentloupe.agentloupe
   ```

#### 3. Install from VSIX
1. Download `agentloupe-1.0.0.vsix` from the [GitHub Releases](https://github.com/agentloupe/agentloupe/releases) page.
2. Install via VS Code:
   ```bash
   code --install-extension agentloupe-1.0.0.vsix
   ```
   Or open the Extensions view, click the `...` menu in the top-right corner, and select **Install from VSIX...**.

### Prerequisites

- VS Code version `1.85.0` or higher (or compatible editors like Cursor, Windsurf, VSCodium).
- Python 3.10+ with `agentloupe` installed in your project:
  ```bash
  uv pip install agentloupe
  # or
  pip install agentloupe
  ```

---

## Configuration Settings

AgentLoupe can be customized in your VS Code settings (`settings.json`):

| Setting | Type | Default | Description |
| :--- | :--- | :--- | :--- |
| `agentloupe.serverHost` | `string` | `"127.0.0.1"` | Host address of the local AgentLoupe server daemon. |
| `agentloupe.serverPort` | `number` | `8000` | Port number of the local AgentLoupe server daemon. |
| `agentloupe.autoSpawnServer` | `boolean` | `true` | Automatically spawn the local AgentLoupe daemon via `uv run agentloupe server` if not already running. |
| `agentloupe.spawnCommand` | `string` | `"uv run agentloupe server"` | Custom shell command used to launch the local AgentLoupe server daemon. |
| `agentloupe.wsPath` | `string` | `"/ws/stream"` | WebSocket path for real-time trace streaming (`/ws/stream` or `/ws/traces`). |

---

## Commands Reference

The extension registers the following commands in the VS Code Command Palette (`Ctrl+Shift+P` / `Cmd+Shift+P`):

| Command | Command Identifier | Description |
| :--- | :--- | :--- |
| `AgentLoupe: Focus Execution Graph` | `agentloupe.focusGraphView` | Reveals and focuses the Execution Graph sidebar webview in the Activity Bar. |
| `AgentLoupe: Refresh Execution Graph` | `agentloupe.refreshGraph` | Forces recomputation and re-rendering of the sidebar DAG graph. |
| `AgentLoupe: Reconnect Server` | `agentloupe.reconnect` | Forces an immediate reconnection attempt to the local trace daemon. |
| `AgentLoupe: Show Output Channel` | `agentloupe.showOutputChannel` | Displays the dedicated `AgentLoupe` diagnostic output logging channel. |
| `AgentLoupe: Open Trace in Web UI` | `agentloupe.openTrace` | Opens the active run trace in the local AgentLoupe web application. |
| `AgentLoupe: Copy Run ID` | `agentloupe.copyRunId` | Copies the current trace run identifier to the system clipboard. |
| `AgentLoupe: Hello World` | `agentloupe.helloWorld` | Verifies extension activation and outputs an informational toast. |

---

## Security & Privacy Posture

- **100% Local**: Traces, payloads, and metrics are stored strictly on your local machine in `.agentloupe/traces.db`. No data is ever sent to third-party cloud endpoints or external servers.
- **Strict Content Security Policy**: The sidebar webview enforces a locked-down CSP (`default-src 'none'`) with dynamic nonces, ensuring safe local rendering.
- **Process Isolation**: The background daemon runs as a local child process and is cleanly cleaned up using process tree termination upon editor disposal.

---

## Contributing & Issues

- **GitHub Repository**: [https://github.com/agentloupe/agentloupe](https://github.com/agentloupe/agentloupe)
- **Issue Tracker**: [https://github.com/agentloupe/agentloupe/issues](https://github.com/agentloupe/agentloupe/issues)

## License

This extension is licensed under the [MIT License](https://github.com/agentloupe/agentloupe/blob/main/LICENSE).
