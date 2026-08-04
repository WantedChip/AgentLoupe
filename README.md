# AgentLoupe

> A zero-infra, OpenTelemetry-native local debugger for multi-agent pipelines.

AgentLoupe is a local-first debugging tool for multi-agent LLM pipelines — starting with LangGraph and PydanticAI, and expanding to any framework that speaks OpenTelemetry. `pip install`, add one decorator, and a browser tab opens showing exactly what your agents did and why. No Docker, no signup, no cloud account.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Status](https://img.shields.io/badge/status-early--development-orange.svg)](#status)
[![OpenTelemetry](https://img.shields.io/badge/built%20with-OpenTelemetry-425CC7.svg)](https://opentelemetry.io/)
[![Zero Infra](https://img.shields.io/badge/setup-zero--infra-brightgreen.svg)](#what-this-is)

## What this is

Multi-agent pipelines fail in ways that are hard to see from logs alone — which branch a router took, why it took it, what state looked like at each step, what a tool call actually returned. AgentLoupe captures all of that as standard OpenTelemetry spans and gives you a live, local timeline and graph view to step through it — no separate server to run, no infrastructure to stand up.

## Why

Tools like LangGraph Studio and Langfuse already do a lot of this well. LangGraph Studio needs its own desktop app and a running server; Langfuse needs Docker and a database. AgentLoupe aims to be genuinely zero-infra — plus go a level deeper on *why* a pipeline behaved the way it did, not just *what* happened: decision rationale at conditional edges, and MCP tool calls woven directly into the same timeline as the pipeline that triggered them.

## Status

🚧 **Early development — nothing usable yet.** This repo is currently in the planning phase; code is on the way. Watch or star the repo to follow along.

## Planned highlights

- **Zero-infra** — `pip install`, one decorator, a browser tab opens. No Docker, no signup.
- **OpenTelemetry-native** — built on standard GenAI semantic conventions, not a bespoke event schema, so new frameworks plug in as they add OTel support.
- **Decision-rationale capture** — see *why* a conditional edge fired, not just which one.
- **MCP tool-call tracing** — nested into the same timeline as the pipeline node that called it.
- **Replay & diff** — save runs, fork from any checkpoint, compare behavior across runs.
- **A companion VS Code extension**, further down the line.

## License

This project is licensed under the MIT License — see [LICENSE](LICENSE) for details.
