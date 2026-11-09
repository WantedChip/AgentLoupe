# Change Log

All notable changes to the "agentloupe" extension will be documented in this file.

Check [Keep a Changelog](https://keepachangelog.com/) for recommendations on how to structure this file.

## [Unreleased]

- Sub-phase v0.8.2: Local daemon discovery and WebSocket trace ingestion.

## [0.8.1] - 2026-11-09

### Added
- Initial VS Code extension scaffold in isolated `editors/vscode/` directory.
- Configured TypeScript toolchain with `"strict": true` targeting Node 20 and VS Code `^1.85.0`.
- Configured fast `esbuild` bundling pipeline (`esbuild.js`) supporting compile, watch, and production minified modes.
- Implemented extension activation and deactivation lifecycle hooks in `src/extension.ts`.
- Registered placeholder command `agentloupe.helloWorld` ("AgentLoupe: Hello World") with disposable management on `context.subscriptions`.
- Added `.vscode/launch.json` and `.vscode/tasks.json` configuring F5 "Run Extension" launch into the Extension Development Host.
- Added `.vscodeignore` excluding TypeScript sources, developer configurations, and dependencies from the packaged `.vsix`.
- Added packaging workflow with `@vscode/vsce package --no-dependencies`.
