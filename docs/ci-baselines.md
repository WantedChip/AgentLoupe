# AgentLoupe CI Baseline Specification

**Schema Version:** 1.0  
**File Extension:** `.baseline.json`  
**Default Storage Location:** `tests/baselines/agentloupe/<name>.baseline.json`  
**Status:** Ratified (Phase v0.7.1)  

---

## 1. Overview & Purpose

In multi-agent systems, raw OpenTelemetry spans contain volatile runtime metadata that varies on every execution: timestamps, execution durations, ephemeral trace/span IDs, hostnames, and random session identifiers. Diffing raw traces in Continuous Integration (CI) leads to high rates of false-positive failures.

The **AgentLoupe Baseline Document** (`.baseline.json`) provides a **behavioral fingerprint** of a pipeline run. It extracts and preserves the structural essence of execution:
1. **Node Visits:** The ordered sequence of pipeline nodes visited during execution.
2. **Edge Traversals:** The directed transitions taken between nodes, including **decision rationale** text explaining why conditional routing branches fired.
3. **Tool Call Summaries:** Tool invocations protected against payload volatility via deterministic SHA-256 hashing of canonicalized arguments (`args_hash`).

Baselines are designed to be committed to version control (`git`) alongside test suites, enabling automated regression detection in CI without requiring access to a developer's local `.agentloupe/` SQLite trace store.

---

## 2. Storage Convention & Version Control

- **Default Directory:** `tests/baselines/agentloupe/`
- **Filename Convention:** `<agent_or_test_name>.baseline.json`
- **Git Tracking:** Baseline files **MUST** be committed to version control. Unlike `.agentloupe/` (which contains local SQLite databases and transient execution logs and is `.gitignore`d), `tests/baselines/agentloupe/` is tracked in git.

---

## 3. Schema Versioning & Forward Compatibility

Every baseline document explicitly declares:
```json
"schema_version": "1.0"
```

- When loaded by `load_baseline()`, the document's `schema_version` is validated.
- Any future, unknown, or incompatible version (e.g., `"2.0"`) immediately raises an `UnsupportedSchemaVersionError` (subclass of `ValueError`) with a clear error message.
- Minor forward-compatible attributes are allowed via open model schemas (`extra="allow"`).

---

## 4. Deterministic Serialization Guarantees

To ensure clean, readable, and non-flaky `git diff` outputs:
- **Sorted Keys:** All JSON dictionary keys are sorted recursively (`sort_keys=True`).
- **Stable List Ordering:** Node visits, edge transitions, and tool calls are ordered strictly chronologically by execution start time and span ID.
- **Normalized Indentation:** Standard 2-space indentation.
- **Trailing Newline:** Every file ends with a trailing newline (`\n`) to conform to POSIX standards and avoid git "No newline at end of file" warnings.
- **Extraction Determinism:** Extracting twice from the same stored run yields **byte-identical** JSON files. No ephemeral IDs or non-deterministic timestamps leak into default baseline documents.

---

## 5. Tool Call Volatility Protection

Tool call arguments frequently contain non-deterministic values:
- Current timestamps (e.g. `{"query": "news", "since": "2026-11-09T07:15:00Z"}`)
- Ephemeral request UUIDs or session IDs
- Temporary workspace file paths

### Canonicalization Algorithm
To prevent false-positive diff failures while verifying that tool invocations remain stable:
1. Argument payloads (dictionaries, JSON strings, or primitives) are parsed into Python data structures.
2. The data structure is canonicalized into compact JSON with recursively sorted keys and separators `(',', ':')`:
   ```python
   canonical = json.dumps(parsed, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
   ```
3. A SHA-256 hash is computed over the UTF-8 encoded canonical string:
   ```python
   args_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
   ```

### Opt-In Full Arguments (`--include-tool-args` / `include_tool_args=True`)
- By default (`include_tool_args=False`), only `name` and `args_hash` are stored (`"args": null` is omitted from the file).
- When explicitly opted in (`include_tool_args=True`), the parsed argument object is stored in the `"args"` field for deep inspection.

---

## 6. Data Model Specification

### 6.1 `BaselineDoc` (Root Object)

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `schema_version` | `string` | Yes | Must be `"1.0"`. |
| `framework` | `string` | Yes | Agent framework: `"langgraph"`, `"pydantic-ai"`, `"crewai"`, or `"unknown"`. |
| `nodes` | `list[NodeVisit]` | Yes | Ordered list of node visits. |
| `edges` | `list[EdgeTraversal]` | Yes | Ordered list of edge transitions with rationales. |
| `tool_calls` | `list[ToolCallSummary]` | Yes | Chronological list of tool call summaries. |
| `created_at` | `string \| null` | No | ISO 8601 UTC timestamp derived deterministically from run start. |
| `metadata` | `object` | No | User-defined or test metadata (keys sorted alphabetically). |

### 6.2 `NodeVisit`

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `name` | `string` | Yes | Pipeline node name (e.g. `"classifier"`, `"search_agent"`). |
| `subgraph` | `string \| null` | No | Optional subgraph scope or namespace. |

### 6.3 `EdgeTraversal`

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `source` | `string` | Yes | Source node name where the transition originated. |
| `target` | `string` | Yes | Target node name where execution transitioned. |
| `rationale` | `string \| null` | No | Decision rationale explaining why this edge was selected. |

### 6.4 `ToolCallSummary`

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `name` | `string` | Yes | Tool name (e.g. `"web_search"`, `"calculator"`). |
| `args_hash` | `string` | Yes | SHA-256 hex digest of canonicalized arguments. |
| `args` | `any` | No | Raw argument payload (only present if `include_tool_args=True`). |

---

## 7. Format Examples

### 7.1 Standard Baseline (Default: Rationale Included, Tool Args Hashed)

`tests/baselines/agentloupe/support_router.baseline.json`:
```json
{
  "created_at": "2026-11-09T12:00:00Z",
  "edges": [
    {
      "rationale": "User query mentions overdue invoice #1042",
      "source": "triage_router",
      "target": "billing_agent"
    },
    {
      "source": "billing_agent",
      "target": "response_generator"
    }
  ],
  "framework": "langgraph",
  "metadata": {},
  "nodes": [
    {
      "name": "triage_router"
    },
    {
      "name": "billing_agent"
    },
    {
      "name": "response_generator"
    }
  ],
  "schema_version": "1.0",
  "tool_calls": [
    {
      "args_hash": "b2c9e71f9a88e99e0df3e382b6b06e30b65bfba05a41a4a408ad9ec62b08a548",
      "name": "fetch_invoice_status"
    }
  ]
}
```

### 7.2 Baseline with Full Tool Arguments Opt-In (`include_tool_args=True`)

```json
{
  "created_at": "2026-11-09T12:00:00Z",
  "edges": [
    {
      "source": "calculator_node",
      "target": "summary_node"
    }
  ],
  "framework": "langgraph",
  "metadata": {
    "test_suite": "smoke"
  },
  "nodes": [
    {
      "name": "calculator_node"
    },
    {
      "name": "summary_node"
    }
  ],
  "schema_version": "1.0",
  "tool_calls": [
    {
      "args": {
        "operation": "add",
        "x": 40,
        "y": 2
      },
      "args_hash": "c200508a8d0f1998f8fc6fb0e0f31be4db8cf6166116630f9a263d91b79f6ab4",
      "name": "arithmetic"
    }
  ]
}
```

### 7.3 Baseline with Rationale Stripped (`include_rationale=False`)

```json
{
  "created_at": "2026-11-09T12:00:00Z",
  "edges": [
    {
      "source": "triage_router",
      "target": "billing_agent"
    }
  ],
  "framework": "langgraph",
  "metadata": {},
  "nodes": [
    {
      "name": "triage_router"
    },
    {
      "name": "billing_agent"
    }
  ],
  "schema_version": "1.0",
  "tool_calls": []
}
```

---

## 8. Python API Reference

```python
from agentloupe.ci import (
    BaselineDoc,
    NodeVisit,
    EdgeTraversal,
    ToolCallSummary,
    extract_baseline,
    save_baseline,
    load_baseline,
    get_default_baseline_path,
    UnsupportedSchemaVersionError,
)

# 1. Extract baseline from a completed run in SQLite
doc = extract_baseline(
    run_id="run-1042",
    include_rationale=True,
    include_tool_args=False,
)

# 2. Save baseline to standard location
path = get_default_baseline_path("support_router")
save_baseline(doc, path)

# 3. Load baseline for comparison
loaded_doc = load_baseline(path)
assert loaded_doc == doc
```
