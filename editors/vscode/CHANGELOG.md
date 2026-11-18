# Change Log

All notable changes to the "agentloupe" extension will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-11-18

### Changed
- **Version Alignment (v1.0.0 General Availability)**:
  - Synchronized extension manifest version to `1.0.0` aligned with core `agentloupe` Python package and web UI.
  - Verified full compatibility with the frozen AgentLoupe v1.0 OpenTelemetry wire schema (`schema/agentloupe-otel-v1.schema.json`).
  - Integrated into the unified multi-registry release pipeline (`.github/workflows/release.yml`) publishing synchronously to Visual Studio Marketplace and Open VSX.

## [0.8.0] - 2026-11-10

### Added
- **Extension Scaffold & Toolchain (v0.8.1)**:
  - Isolated top-level `editors/vscode/` directory with independent `package.json`, `tsconfig.json`, and `esbuild.js` pipeline.
  - Custom `node-fs-resolver` esbuild plugin resolving sources across Windows NTFS directory junctions and symlinks.
  - Lifecycle management in `src/extension.ts` ensuring clean subscription disposals on extension deactivation.
  - F5 Extension Development Host debugging configuration in `.vscode/launch.json` and `.vscode/tasks.json`.
- **Local Server Connection & Resilient Discovery (v0.8.2)**:
  - Dual-endpoint health probing querying `/api/health` with automatic fallback to `/health`.
  - Auto-spawning background server launcher via `uv run agentloupe server` with cross-platform daemon process tracking.
  - Clean child process termination on extension deactivation (`taskkill /T /F` on Windows, `SIGTERM` on POSIX).
  - Robust WebSocket client (`AgentLoupeClient`) featuring exponential backoff reconnection (1s to 30s), ping/pong heartbeats, and typed telemetry event handling (`onSpan`, `onSpans`, `onBacklog`, `onStatusChange`).
  - Dedicated VS Code logging output channel (`AgentLoupeOutputChannel`) with timestamped log levels.
- **Inline Gutter Decorations & Rich Markdown Hovers (v0.8.3)**:
  - Theme-adaptive SVG loupe icons in `icons/` for function execution status: Green (success), Red (error/anomaly), and Blue (running active).
  - Dynamic symbol resolution via VS Code LSP API (`vscode.executeDocumentSymbolProvider`) with language-aware regex fallback (Python, TypeScript, JavaScript) to prevent line drift when files are edited.
  - In-memory execution index (`FunctionSpanMatcher`) normalizing file paths cross-platform and computing multi-scale durations (ns, us, ms).
  - Debounced gutter decorator (`TraceGutterDecorator`) with 300ms debounce preventing typing lag.
  - Rich Markdown hover provider (`TraceHoverProvider`) displaying execution status badges, duration, timestamps, Run ID, Span ID, formatted error callout blocks, decision rationales (route, confidence, reasoning), LLM token metrics, and clickable command links (`agentloupe.openTrace`, `agentloupe.copyRunId`).
- **Sidebar Graph View & Webview DAG Architecture (v0.8.4)**:
  - Dedicated Activity Bar container (`agentloupe-sidebar`) and webview view (`agentloupe.graphView`) titled "Execution Graph".
  - Strongly typed bidirectional `postMessage` bridge (`messageBridge.ts`) with runtime type guards for extension-to-webview and webview-to-extension messaging.
  - Pure SVG vertical DAG layout engine (`graphBuilder.ts`) tailored for 250px–400px sidebars, featuring iteration collapsing for ReAct loops, multi-run grouping, and component categorization (LLM, Tool, Agent, Chain, Custom).
  - Responsive webview client (`media/graph-webview/`) with cubic bezier edge paths, animated directional flow pulses, zoom/pan controls, and inspector detail drawer.
  - `ViewColumn.One` code navigation (`GraphViewProvider`): clicking any node card jumps directly to the function definition in the primary editor pane.
  - Strict Content Security Policy (`default-src 'none'`) with dynamic nonces on webview resources.
- **Packaging, Branding & Marketplace Publishing (v0.8.5)**:
  - Studio-grade 128x128 PNG extension icon (`icon.png`) featuring the dark brand palette (`#12141a`) and neon cyan-to-emerald gradient loupe emblem.
  - Manifest metadata finalizing categories, keywords, repository, bugs, homepage, badges, and dark gallery banner.
  - Comprehensive user-facing documentation (`README.md`) covering honest positioning, feature walkthroughs, configuration reference, and command tables.
  - Automated dual-registry GitHub Actions release workflow (`.github/workflows/publish-vscode-extension.yml`) deploying synchronously to Visual Studio Marketplace (`vsce`) and Open VSX (`ovsx`).
