# Enable LLM-as-Judge Scoring

**Component:** Pluggable LLM-as-Judge Scoring Hook  
**Module:** `agentloupe.judge`  
**Phase:** v0.9.4 Ecosystem Connectors & Hardening  
**Audience:** AI developers, quality engineers, and security reviewers evaluating multi-agent decision quality.

---

## 1. Overview & Architecture

**LLM-as-Judge** is an evaluation pattern where an LLM is prompted to score the reasoning, factual correctness, safety, or prompt alignment of an agent's output.

AgentLoupe implements LLM-as-Judge via **dependency inversion**:
- The core scoring engine operates against an abstract Python protocol: `JudgeEvaluator`.
- Scores and justifications are persisted as **immutable linked child spans** (`name: "gen_ai.evaluation"`, `parent_span_id: <target_span_id>`) adhering to standard OpenTelemetry semantic conventions.
- Because evaluation results are standard OpenTelemetry child spans, they flow seamlessly through SQLite storage, Collector exporters (`agentloupeexporter`), receivers (`agentloupereceiver`), and Grafana dashboards (`agentloupe-dashboard.json`) without any bespoke evaluation databases.

```mermaid
flowchart TD
    TargetSpan["Target Agent Span<br/>(e.g. generate_recommendations)<br/>span_id: s-1234"]
    
    subgraph JudgeHook["Pluggable LLM-as-Judge Hook"]
        Runner["run_judge_evaluation()"]
        Evaluator["JudgeEvaluator<br/>(OpenAI / Anthropic / Ollama / Custom)"]
        Scrubber["sanitize_secret_text<br/>(Scrub API keys & tokens)"]
        
        Runner --> Evaluator
        Evaluator --> Scrubber
    end

    ChildSpan["Immutable Child Span<br/>name: gen_ai.evaluation<br/>parent_span_id: s-1234<br/>gen_ai.evaluation.score: 0.94<br/>gen_ai.evaluation.label: pass<br/>gen_ai.evaluation.rationale: ..."]
    
    TargetSpan -->|On-Demand UI or API Trigger| Runner
    Scrubber --> ChildSpan
    ChildSpan -->|Persist| SQLite[("Local SQLite & WebSocket Broadcast")]
```

---

## 2. Strict "Off by Default" Security & Privacy Posture

In strict adherence to AgentLoupe's zero-infrastructure and data privacy guarantees:

1. **Zero Phone-Home / Zero Egress on Startup:**
   Importing `agentloupe.judge` or running the AgentLoupe server initiates **zero network calls**. The judge hook never contacts any external service unless explicitly invoked on-demand by the user.
2. **Secret Scrubbing Guarantee:**
   All evaluation contexts, error messages, model responses, and rationales pass through `sanitize_secret_text` before persistence. API keys (`sk-...`), bearer tokens, and credentials are never stored in SQLite database tables, never saved in span attributes, and never reflected in error messages.
3. **100% Air-Gapped & Offline Support:**
   In regulated or air-gapped environments, the judge hook connects seamlessly to local model runners (Ollama, vLLM, LM Studio), ensuring **zero telemetry or prompts leave developer workstations**.

> [!IMPORTANT]
> For complete data-handling guarantees, attack surface analysis, and privacy policies, read:
> - [AgentLoupe Security Policy & Air-Gapped Operation (`SECURITY.md`)](../../SECURITY.md)
> - [Comprehensive Threat Model & Entry Point Analysis (`docs/threat-model.md`)](../threat-model.md)
> - [Component Hardening & Resource Protection Checklist (`docs/hardening-checklist.md`)](../hardening-checklist.md)

---

## 3. Configuring Built-In Providers

AgentLoupe provides three built-in reference evaluator implementations in `agentloupe.judge.reference`:

### 3.1 Local & Air-Gapped (Ollama / vLLM / LM Studio)
Run evaluations locally without spending API credits or transmitting data outside your machine:

```bash
# Point to your local Ollama instance (OpenAI-compatible)
export OPENAI_BASE_URL="http://localhost:11434/v1"
export OPENAI_API_KEY="ollama" # placeholder, not used externally
export AGENTLOUPE_JUDGE_PROVIDER="openai"
export AGENTLOUPE_JUDGE_MODEL="llama3.2"
```

### 3.2 OpenAI
Uses the OpenAI Chat Completions API:

```bash
export OPENAI_API_KEY="sk-..."
export AGENTLOUPE_JUDGE_PROVIDER="openai"
export AGENTLOUPE_JUDGE_MODEL="gpt-4o-mini"
```

### 3.3 Anthropic
Uses the Anthropic Messages API:

```bash
export ANTHROPIC_API_KEY="sk-ant-..."
export AGENTLOUPE_JUDGE_PROVIDER="anthropic"
export AGENTLOUPE_JUDGE_MODEL="claude-3-5-haiku-20241022"
```

---

## 4. Writing and Registering a Custom Judge Plugin

You can implement custom domain rubrics, deterministic AST linters, or corporate LLM gateway adapters by implementing the `JudgeEvaluator` protocol:

```python
from agentloupe.judge import (
    JudgeContext,
    JudgeEvaluator,
    JudgeResult,
    register_judge,
)

class PIIComplianceJudge(JudgeEvaluator):
    """Deterministic evaluator that checks for unredacted sensitive tokens."""
    
    @property
    def name(self) -> str:
        return "pii_compliance"

    async def evaluate(self, context: JudgeContext) -> JudgeResult:
        response = context.response or ""
        
        # Check for mock violations
        has_ssn = "SSN:" in response
        has_password = "password=" in response.lower()

        if has_ssn or has_password:
            return JudgeResult(
                score=0.0,
                label="FAIL",
                rationale="Response contains unredacted credentials or SSN patterns.",
                rubric="Enterprise Data Loss Prevention Policy v1",
                model="pii-rule-engine",
            )

        return JudgeResult(
            score=1.0,
            label="PASS",
            rationale="No sensitive data patterns identified in completion output.",
            rubric="Enterprise Data Loss Prevention Policy v1",
            model="pii-rule-engine",
        )

# Register globally as the default evaluator
register_judge("pii_compliance", PIIComplianceJudge(), is_default=True)
```

---

## 5. API Reference

### Check Judge Availability & Configuration
```http
GET /api/judge/config
```

**Response:**
```json
{
  "enabled": true,
  "default_judge": "openai",
  "available_judges": ["openai", "anthropic", "pii_compliance"],
  "configured_judges": ["openai", "pii_compliance"]
}
```

### Trigger On-Demand Evaluation for a Span
```http
POST /api/traces/{trace_id}/spans/{span_id}/judge
Content-Type: application/json

{
  "judge_name": "openai",
  "rubric": "Verify that the agent cited at least 2 primary sources."
}
```

**Response (`HTTP 200 OK`):**
```json
{
  "result": {
    "score": 0.95,
    "label": "PASS",
    "rationale": "Agent cited three reputable primary documentation sources.",
    "rubric": "Verify that the agent cited at least 2 primary sources.",
    "model": "gpt-4o-mini",
    "metadata": {
      "input_tokens": 280,
      "output_tokens": 45
    }
  },
  "span": {
    "span_id": "48f1c8b392a0194e",
    "parent_span_id": "89b3f091c3d82a17",
    "name": "gen_ai.evaluation",
    "status": "OK",
    "attributes": {
      "gen_ai.evaluation.score": 0.95,
      "gen_ai.evaluation.label": "PASS",
      "gen_ai.evaluation.rationale": "Agent cited three reputable primary documentation sources.",
      "agentloupe.judge.name": "openai"
    }
  }
}
```

---

## 6. UI Affordances

- **Span Header "Judge" Action:** Located in the State Inspector action bar. Enabled when a judge is available; clicking starts evaluation on-demand with live loading indicators.
- **Score Badge:** Displays the score and verdict pill (`0.95 PASS` or `0.30 FAIL`) directly on the span header and timeline waterfall row.
- **Evaluation Detail Card:** An expandable section detailing the model used, scoring rationale, rubric applied, and token consumption.
