# CLI Reference

AgentLoupe provides a robust command-line interface (CLI) powered by [Typer](https://typer.tiangolo.com/) for managing the local server daemon, exporting execution baselines, comparing runs in CI, and inspecting configurations.

```bash
agentloupe [OPTIONS] COMMAND [ARGS]...
```

---

## 1. Global Options

| Option | Shorthand | Type | Description |
| :--- | :--- | :--- | :--- |
| `--version` | `-v` | Flag | Print AgentLoupe version and exit. |
| `--help` | `-h` | Flag | Show help message and exit. |

Example:
```bash
agentloupe --version
# Output: AgentLoupe version 0.1.0
```

---

## 2. Server Command (`agentloupe server`)

Launch the local FastAPI and WebSocket server daemon to host the UI and OTLP trace ingestion endpoint.

```bash
agentloupe server [OPTIONS]
```

### Options

| Option | Type | Default | Description |
| :--- | :--- | :--- | :--- |
| `--host` | `TEXT` | `127.0.0.1` | Network interface / host address to bind to. |
| `--port` | `INTEGER` | `8000` | Port to listen on. |
| `--db-path` | `TEXT` | `None` (resolves to `.agentloupe/traces.db`) | Explicit path to SQLite trace database. |
| `--reload` | `FLAG` | `False` | Enable auto-reload for local server development. |

### Examples

Start server on default port:
```bash
agentloupe server
```

Start server accessible across local network on custom port with custom database:
```bash
agentloupe server --host 0.0.0.0 --port 9000 --db-path ./custom_traces.db
```

---

## 3. CI Subcommands (`agentloupe ci`)

The `agentloupe ci` command group provides regression testing, golden baseline generation, and behavioral diffing.

```bash
agentloupe ci [COMMAND] [OPTIONS]
```

---

### 3.1 `agentloupe ci baseline save`

Extract a recorded execution run from SQLite and serialize it as a standardized, deterministic `.baseline.json` golden file.

```bash
agentloupe ci baseline save <RUN_ID> [PATH] [OPTIONS]
```

#### Arguments

| Argument | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `RUN_ID` | `TEXT` | Yes | The unique identifier of the execution run to extract from the SQLite database. |
| `PATH` | `PATH` | No | Target output file path. Defaults to `tests/baselines/agentloupe/<RUN_ID>.baseline.json`. |

#### Options

| Option | Type | Default | Description |
| :--- | :--- | :--- | :--- |
| `--include-tool-args` / `--no-include-tool-args` | `FLAG` | `False` | Retain unhashed raw tool arguments in the baseline document. By default, arguments are normalized and securely hashed with SHA-256 (`args_hash`). |
| `--include-rationale` / `--no-rationale` | `FLAG` | `True` | Include decision rationale explanations on graph transitions. |
| `--db-path` | `PATH` | `None` | Path to SQLite database containing the run. |
| `--config` / `-c` | `PATH` | `None` | Path to configuration file (TOML or YAML). |

#### Examples

Save baseline to default directory (`tests/baselines/agentloupe/`):
```bash
agentloupe ci baseline save run_20261118_101
```

Save baseline to custom location retaining unhashed tool arguments:
```bash
agentloupe ci baseline save run_20261118_101 tests/baselines/researcher_v1.baseline.json --include-tool-args
```

---

### 3.2 `agentloupe ci compare`

Compare a candidate run ID or candidate `.baseline.json` file against a golden `.baseline.json` file using the Myers Diff sequence alignment algorithm.

```bash
agentloupe ci compare <BASELINE_PATH> <RUN_ID_OR_CANDIDATE_PATH> [OPTIONS]
```

#### Arguments

| Argument | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `BASELINE_PATH` | `TEXT` | Yes | Path to golden `.baseline.json` file or baseline run ID. |
| `RUN_ID_OR_CANDIDATE_PATH` | `TEXT` | Yes | Path to candidate `.baseline.json` file or candidate run ID in SQLite store. |

#### Options

| Option | Type | Default | Description |
| :--- | :--- | :--- | :--- |
| `--format` / `-f` | `text` \| `json` | `text` | Output summary format. `json` outputs structured JSON diff payload. |
| `--rationale-threshold` | `FLOAT` | `0.8` | Text similarity threshold (`0.0`–`1.0`) for decision rationales using `difflib.SequenceMatcher`. |
| `--fail-on-rationale` / `--no-fail-on-rationale` | `FLAG` | `False` | If set, exits with code 1 if rationale similarity drops below `--rationale-threshold`. |
| `--fail-on-structural` / `--no-fail-on-structural` | `FLAG` | `True` | If set, exits with code 1 on graph node sequence additions, deletions, or edge deviations. |
| `--fail-on-tool` / `--no-fail-on-tool` | `FLAG` | `True` | If set, exits with code 1 if tool execution counts or hashed arguments diverge. |
| `--db-path` | `PATH` | `None` | Path to SQLite trace database. |
| `--config` / `-c` | `PATH` | `None` | Path to configuration file. |

#### Exit Codes

- `0`: Comparison passed (no disallowed regressions detected).
- `1`: Comparison failed (structural, tool, or rationale regression detected).
- `2`: Execution error (missing files, invalid format, or malformed baseline schema).

#### Examples

Compare candidate run against baseline with human-readable text output:
```bash
agentloupe ci compare tests/baselines/agentloupe/golden.baseline.json run_20261118_202
```

Strict comparison enforcing rationale consistency and outputting JSON:
```bash
agentloupe ci compare golden.baseline.json candidate.baseline.json \
  --format json \
  --fail-on-rationale \
  --rationale-threshold 0.85
```

---

### 3.3 `agentloupe ci run`

Execute an agent pipeline script or callable entrypoint, capture all emitted telemetry into SQLite, extract the candidate baseline, and immediately compare it against a golden baseline.

```bash
agentloupe ci run <PIPELINE_ENTRYPOINT> --compare-to <BASELINE_PATH> [OPTIONS]
```

#### Arguments

| Argument | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `PIPELINE_ENTRYPOINT` | `TEXT` | Yes | Pipeline target: either `path/to/script.py`, or `module:callable_func`. |

#### Options

| Option | Type | Default | Description |
| :--- | :--- | :--- | :--- |
| `--compare-to` | `PATH` | Required | Path to golden `.baseline.json` file to compare against. |
| `--format` / `-f` | `text` \| `json` | `text` | Output format (`text` or `json`). |
| `--run-id` | `TEXT` | `None` | Explicit run ID to select if multiple runs are recorded during execution. |
| `--rationale-threshold` | `FLOAT` | `0.8` | Text similarity threshold for rationale drift. |
| `--fail-on-rationale` / `--no-fail-on-rationale` | `FLAG` | `False` | Fail CI on rationale drift below threshold. |
| `--fail-on-structural` / `--no-fail-on-structural` | `FLAG` | `True` | Fail CI on structural node or edge deviations. |
| `--fail-on-tool` / `--no-fail-on-tool` | `FLAG` | `True` | Fail CI on tool count or argument differences. |
| `--db-path` | `PATH` | `None` | Path to SQLite database. |
| `--config` / `-c` | `PATH` | `None` | Path to configuration file. |

#### Examples

Execute script and compare against baseline:
```bash
agentloupe ci run examples/research_agent.py --compare-to tests/baselines/research.baseline.json
```

Execute Python module callable:
```bash
agentloupe ci run my_package.pipelines:run_supervisor --compare-to baselines/supervisor.baseline.json
```

---

## 4. Configuration File (`.agentloupe.toml` / `pyproject.toml`)

CLI options can be configured statically in a configuration file so that arguments do not need to be repeated on the command line.

AgentLoupe searches for configuration in:
1. File explicitly passed via `--config <path>`
2. `.agentloupe.toml` or `.agentloupe.yaml` in the current working directory
3. `pyproject.toml` under `[tool.agentloupe.ci]`

### Example `pyproject.toml` Configuration

```toml
[tool.agentloupe.ci]
baseline_dir = "tests/baselines/agentloupe"
db_path = ".agentloupe/traces.db"
format = "text"
include_tool_args = false
include_rationale = true
rationale_threshold = 0.85
fail_on_structural = true
fail_on_tool = true
fail_on_rationale = false
```

---

## 5. Environment Variables Reference

AgentLoupe supports comprehensive environment variable overrides across storage, server lifecycle, security, and LLM providers:

| Variable | Type | Default | Description |
| :--- | :--- | :--- | :--- |
| `AGENTLOUPE_DB_PATH` | `string` | `.agentloupe/traces.db` | Absolute or relative path to SQLite trace database file. Set to `:memory:` for in-memory temporary execution. |
| `AGENTLOUPE_SERVER_IDLE_TIMEOUT` | `float` | `1800.0` (30m) | Inactivity timeout in seconds before background server auto-terminates. Set to `0` to disable automatic shutdown. |
| `AGENTLOUPE_CAPTURE_PAYLOADS` | `boolean` | `true` | When `false`, disables capturing prompt messages, inputs, and completions to minimize disk usage and enforce strict privacy. |
| `AGENTLOUPE_USE_SERVER` | `boolean` | `true` | When `true`, spans export to the lazy background server via HTTP. When `false`, spans write directly to SQLite in-process. |
| `AGENTLOUPE_REDACTION_ENABLED` | `boolean` | `true` | When `true`, enables client-side regex masking of emails, phone numbers, IP addresses, credit cards, and API keys prior to storage. |
| `AGENTLOUPE_ANOMALY_Z_THRESHOLD` | `float` | `3.0` | Z-score statistical threshold for flagging latency, token, and cost spikes ($k \cdot \sigma$). |
| `AGENTLOUPE_LOOP_WARNING_THRESHOLD`| `integer` | `15` | Repetitive node visit count triggering a warning anomaly flag. |
| `AGENTLOUPE_LOOP_CRITICAL_THRESHOLD`| `integer` | `30` | Repetitive node visit count triggering a critical runaway loop alert. |
| `AGENTLOUPE_STRICT` | `boolean` | `false` | When `true`, raises runtime assertion errors on checkpointer or schema discrepancies. |
| `AGENTLOUPE_UI_DIST` | `string` | Bundled path | Custom filesystem path to Vite/React UI distribution directory. |
| `AGENTLOUPE_CREDENTIALS_FILE` | `string` | `None` | Path to custom credentials JSON file for playground model dispatches. |
| `AGENTLOUPE_CONFIG_DIR` | `string` | `None` | Directory containing `credentials.json` and local settings. |
| `AGENTLOUPE_JUDGE_DEFAULT` | `string` | `openai` | Default LLM judge provider name (`openai`, `anthropic`, or `ollama`). |
| `AGENTLOUPE_JUDGE_OPENAI_MODEL` | `string` | `gpt-4o-mini` | Default model used for OpenAI LLM-as-Judge evaluations. |
| `AGENTLOUPE_JUDGE_ANTHROPIC_MODEL`| `string` | `claude-3-5-haiku-20241022` | Default model used for Anthropic LLM-as-Judge evaluations. |
| `AGENTLOUPE_JUDGE_OLLAMA_MODEL` | `string` | `llama3.2` | Default model used for local Ollama evaluations. |
| `OLLAMA_BASE_URL` | `string` | `http://localhost:11434/v1` | Base URL for local Ollama OpenAI-compatible server. |
| `OPENAI_API_KEY` | `string` | `None` | API key for OpenAI model completions and judge evaluations. |
| `ANTHROPIC_API_KEY` | `string` | `None` | API key for Anthropic model completions and judge evaluations. |
| `GEMINI_API_KEY` | `string` | `None` | API key for Google Gemini model completions. |
| `GROQ_API_KEY` | `string` | `None` | API key for Groq model completions. |
| `MISTRAL_API_KEY` | `string` | `None` | API key for Mistral AI model completions. |
| `COHERE_API_KEY` | `string` | `None` | API key for Cohere model completions. |
