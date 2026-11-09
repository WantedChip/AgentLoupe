# AgentLoupe for Visual Studio Code

Zero-infra, OpenTelemetry-native local debugger and execution visualizer for multi-agent LLM pipelines directly in your editor.

## Overview

AgentLoupe provides in-editor visibility into multi-agent workflows (LangGraph, PydanticAI, CrewAI, MCP tools). It connects to the local AgentLoupe daemon to stream traces, display execution status in the editor gutter, and render interactive execution graphs in the sidebar.

> **Note:** This extension is currently in active development (Phase v0.8). v0.8.1 provides the foundational extension scaffold and activation host.

## Current Features (v0.8.1)

- **Extension Scaffold & Lifecycle**: Fast startup with lazy activation on command execution.
- **Commands**:
  - `AgentLoupe: Hello World` (`agentloupe.helloWorld`): Tests activation and displays an informational confirmation toast.

## Planned Features (v0.8 Roadmap)

- **v0.8.2 — Server Connection**: Auto-discovery and connection to the local AgentLoupe server (`/ws/traces` and `/api/health`).
- **v0.8.3 — Gutter & Hover Decorations**: Visual indicator markers in source files showing executed agent nodes, latency, token usage, and anomaly badges.
- **v0.8.4 — Sidebar Graph View**: Webview panel rendering interactive DAGs and timeline waterfall trees directly alongside code.
- **v0.8.5 — Packaging & Publishing**: Marketplace distribution for Visual Studio Marketplace and Open VSX.

## Development

### Prerequisites

- Node.js (>= 18.x or 20.x)
- pnpm (or npm)
- VS Code (>= 1.85.0)

### Setup & Building

1. Navigate to the extension folder:
   ```bash
   cd editors/vscode
   ```
2. Install dependencies:
   ```bash
   pnpm install
   ```
3. Typecheck and build:
   ```bash
   pnpm run build
   ```
4. Watch mode during development:
   ```bash
   pnpm run watch
   ```
5. Package `.vsix` extension bundle:
   ```bash
   pnpm run package-vsix
   ```

### Debugging with F5

1. Open `editors/vscode/` in VS Code.
2. Press `F5` (or select **Run Extension** in the Run & Debug view).
3. A new **Extension Development Host** window will open with AgentLoupe active.
4. Open the Command Palette (`Ctrl+Shift+P` / `Cmd+Shift+P`), type **AgentLoupe: Hello World**, and press Enter.

## License

[MIT](../../LICENSE)
