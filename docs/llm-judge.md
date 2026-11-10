# AgentLoupe Pluggable LLM-as-Judge Scoring Hook

**Specification Version:** 1.0  
**Phase:** v0.9.4 Ecosystem Connectors & Hardening  
**Status:** Ratified  

---

## 1. Overview & Architecture

**LLM-as-Judge** is a standard, battle-tested evaluation pattern for AI agents: instead of building and maintaining a heavyweight, bespoke evaluation harness, AgentLoupe uses an opt-in, second LLM call to evaluate the quality of an agent's output, tool invocation, or reasoning at any point in an execution trace.

AgentLoupe implements this capability via **dependency inversion**:
- Core evaluation logic relies on an abstract Python `JudgeEvaluator` protocol (`evaluate(context: JudgeContext) -> JudgeResult`).
- Reference implementations are provided for OpenAI, Anthropic, and local OpenAI-compatible endpoints (Ollama, vLLM, LM Studio).
- Custom evaluation heuristics, domain-specific rubrics, and proprietary models can be registered as plugins without modifying core code.
- Evaluation results are persisted as **immutable linked child spans** (`gen_ai.evaluation`) following OpenTelemetry semantic conventions. Because evaluations are standard child spans, they seamlessly flow through existing SQLite storage, OTel Collector exporters (`agentloupeexporter`), receivers (`agentloupereceiver`), and Grafana Tempo dashboards (`agentloupe-dashboard.json`) with zero custom telemetry adapters.

```
┌────────────────────────────────────────────────────────┐
│ Target Agent Span                                      │
│ span_id: "s-target" (e.g. generate_response)           │
│ attributes: { gen_ai.prompt: "...", ... }              │
└───────────────────────────┬────────────────────────────┘
                            │
              parent_span_id = "s-target"
                            ▼
┌────────────────────────────────────────────────────────┐
│ Immutable Linked Child Span                            │
│ name: "gen_ai.evaluation"                              │
│ span_id: "s-eval-101"                                  │
│ attributes:                                            │
│   gen_ai.evaluation.score: 0.92                        │
│   gen_ai.evaluation.label: "pass"                      │
│   gen_ai.evaluation.rationale: "..."                   │
│   gen_ai.evaluation.rubric: "..."                      │
│   gen_ai.evaluation.model: "gpt-4o-mini"               │
│   agentloupe.judge.name: "openai"                      │
│   agentloupe.target_span_id: "s-target"                │
└────────────────────────────────────────────────────────┘
```

---

## 2. Strict "Off by Default" Zero-Surprise-Cost Posture

In keeping with AgentLoupe's zero-infrastructure and no-surprise-cost philosophy:
- **Zero outbound network calls by default:** Importing `agentloupe.judge` or starting the server makes **zero** network requests.
- **On-demand execution only:** LLM judge calls are never triggered automatically unless explicitly invoked via the UI "Judge" button, the HTTP API (`POST /api/traces/{trace_id}/spans/{span_id}/judge`), or Python test assertions.
- **Graceful degradation:** If no API keys or local endpoints are configured, the UI cleanly hides or disables scoring affordances, preventing failed calls or unexpected error popups.

---

## 3. Core Protocol & Data Models

The scoring hook is defined in `agentloupe.judge.base`:

```python
from typing import Any, Protocol, runtime_checkable
from dataclasses import dataclass, field

@dataclass
class JudgeContext:
    """Context extracted from the target span being evaluated."""
    span_id: str
    trace_id: str
    run_id: str
    span_name: str
    prompt: str | None = None
    response: str | None = None
    attributes: dict[str, Any] = field(default_factory=dict)
    events: list[dict[str, Any]] = field(default_factory=list)

@dataclass
class JudgeResult:
    """Structured evaluation score and rationale."""
    score: float       # Normalized between 0.0 and 1.0
    label: str         # "pass", "fail", or custom verdict
    rationale: str     # Explanation justifying the score
    rubric: str        # Rubric used for evaluation
    model: str         # Model name that evaluated the span
    metadata: dict[str, Any] = field(default_factory=dict)

@runtime_checkable
class JudgeEvaluator(Protocol):
    """Abstract protocol for swappable judge implementations."""
    @property
    def name(self) -> str: ...

    async def evaluate(self, context: JudgeContext) -> JudgeResult: ...
```

---

## 4. Reference Implementations

AgentLoupe ships three built-in reference evaluators in `agentloupe.judge.reference`:

### 4.1 OpenAI (`OpenAIJudge`)
Connects to OpenAI's Chat Completions API.
- **Default Model:** `gpt-4o-mini` (configurable via `AGENTLOUPE_JUDGE_OPENAI_MODEL`)
- **Credentials:** Resolved securely via `OPENAI_API_KEY`, `AGENTLOUPE_OPENAI_API_KEY`, OS keychain (`keyring`), or `~/.config/agentloupe/credentials.json`.
- **Default Rubric:** Evaluates Correctness, Relevance, Completeness, and Quality on a 0.0 to 1.0 scale with a 0.7 pass threshold.

### 4.2 Anthropic (`AnthropicJudge`)
Connects to the Anthropic Messages API.
- **Default Model:** `claude-3-5-haiku-20241022` (configurable via `AGENTLOUPE_JUDGE_ANTHROPIC_MODEL`)
- **Credentials:** Resolved via `ANTHROPIC_API_KEY`, `AGENTLOUPE_ANTHROPIC_API_KEY`, OS keychain, or local credentials file.

### 4.3 Local & Self-Hosted Models (Ollama, vLLM, LM Studio)
Enables 100% offline, zero-cost, private evaluation on developer workstations:
```bash
# Example: Local Ollama Judge
export OLLAMA_BASE_URL="http://localhost:11434/v1"
export AGENTLOUPE_JUDGE_OLLAMA_MODEL="llama3.2"
export AGENTLOUPE_JUDGE_DEFAULT="ollama"
```

---

## 5. Writing and Registering a Custom Judge Plugin

You can implement custom evaluation logic (e.g. specialized domain rubrics, regex/AST code verifiers, or internal corporate LLM gateways) without editing any files in AgentLoupe:

### Example: Custom SQL Correctness Judge
```python
from agentloupe.judge import JudgeContext, JudgeEvaluator, JudgeResult, register_judge

class SQLCorrectnessJudge(JudgeEvaluator):
    @property
    def name(self) -> str:
        return "sql_validator"

    async def evaluate(self, context: JudgeContext) -> JudgeResult:
        query = context.response or ""
        # Deterministic heuristic checks
        has_select = "SELECT" in query.upper()
        has_semicolon = query.strip().endswith(";")
        no_drop = "DROP" not in query.upper()

        if has_select and has_semicolon and no_drop:
            score = 1.0
            label = "pass"
            rationale = "Generated SQL syntax is valid and free of destructive statements."
        else:
            score = 0.2
            label = "fail"
            rationale = f"SQL validation failed: select={has_select}, semicolon={has_semicolon}, no_drop={no_drop}"

        return JudgeResult(
            score=score,
            label=label,
            rationale=rationale,
            rubric="SQL Syntax & Safety Rules v1",
            model="deterministic-sql-parser",
        )

# Register globally as the default judge
register_judge("sql_validator", SQLCorrectnessJudge(), is_default=True)
```

---

## 6. Server API Reference

The AgentLoupe FastAPI server exposes the following endpoints:

| Endpoint | Method | Description |
| :--- | :--- | :--- |
| `/api/judge/config` | `GET` | Returns judge availability, configured providers, and the default judge. |
| `/api/traces/{trace_id}/spans/{span_id}/judge` | `POST` | Triggers on-demand evaluation of a specific span. |
| `/api/traces/{trace_id}/judge` | `POST` | Resolves the root span of the trace and evaluates it. |

### Request Payload (`POST /api/traces/{trace_id}/spans/{span_id}/judge`)
```json
{
  "judge_name": "openai",
  "rubric": "Custom rubric text (optional override)",
  "model": "gpt-4o (optional override)"
}
```

### Response Payload (`HTTP 200 OK`)
```json
{
  "result": {
    "score": 0.95,
    "label": "pass",
    "rationale": "Response is concise, factually accurate, and directly answers the question.",
    "rubric": "Evaluate the agent's output...",
    "model": "gpt-4o-mini",
    "metadata": {
      "latency_ms": 320.5,
      "input_tokens": 120,
      "output_tokens": 42
    }
  },
  "span": {
    "trace_id": "c1f8a846e9b418a0b0a8...",
    "span_id": "48f1c8b392a0194e",
    "parent_span_id": "89b3f091c3d82a17",
    "name": "gen_ai.evaluation",
    "kind": "INTERNAL",
    "start_time": 1731258000000000000,
    "end_time": 1731258000320500000,
    "status": "OK",
    "status_message": null,
    "attributes": {
      "gen_ai.evaluation.score": 0.95,
      "gen_ai.evaluation.label": "pass",
      "gen_ai.evaluation.rationale": "Response is concise...",
      "gen_ai.evaluation.rubric": "Evaluate the agent's output...",
      "gen_ai.evaluation.model": "gpt-4o-mini",
      "agentloupe.judge.name": "openai",
      "agentloupe.target_span_id": "89b3f091c3d82a17"
    }
  }
}
```

---

## 7. UI Affordances

1. **State Inspector Header:**
   - **"Judge" Button:** Appears in the top action bar when a judge is configured. Clicking triggers evaluation on-demand with a loading spinner.
   - **Evaluation Badge:** Displays the score and verdict (`0.95 PASS` or `0.45 FAIL`) with tooltip rationale.
2. **Evaluation Section:**
   - A dedicated card beneath Decision Rationale surfacing the score pill, label, model, and detailed explanation.
3. **Timeline Waterfall:**
   - Evaluated spans display an inline score tag with hover tooltips showing the evaluation verdict and rationale.
