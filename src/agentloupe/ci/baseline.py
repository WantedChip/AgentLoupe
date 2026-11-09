"""Baseline capture, serialization, and storage for AgentLoupe CI (v0.7.1).

Defines the git-committable golden baseline file format (.baseline.json)
capturing the behavioral fingerprint of an agent pipeline execution run:
node visit sequence, edge traversals with decision rationale, and tool call
summaries protected against argument volatility via canonical SHA-256 hashing.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import logging
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from agentloupe.storage.db import (
    DecisionRationaleRecord,
    get_connection,
    get_decision_rationales_for_run,
    init_db,
)

logger = logging.getLogger(__name__)

BASELINE_SCHEMA_VERSION = "1.0"
DEFAULT_BASELINE_DIR = Path("tests/baselines/agentloupe")


class UnsupportedSchemaVersionError(ValueError):
    """Raised when an unsupported baseline schema version is encountered."""

    pass


def _parse_payload(val: Any) -> Any:
    """Parse JSON payload string if possible, or return value as-is."""
    if isinstance(val, str):
        try:
            return json.loads(val)
        except Exception:
            return val
    return val


def canonicalize_args(args: Any) -> str:
    """Canonicalize tool call arguments into a deterministic JSON string.

    Parses JSON strings if needed, recursively sorts dictionary keys,
    uses standard separators (',', ':'), and ensures uniform representation.
    """
    if args is None:
        parsed: Any = {}
    elif isinstance(args, str):
        try:
            parsed = json.loads(args)
        except Exception:
            parsed = args
    elif isinstance(args, (dict, list, int, float, bool)):
        parsed = args
    else:
        parsed = str(args)

    return json.dumps(
        parsed,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    )


def compute_args_hash(args: Any) -> str:
    """Compute SHA-256 hash of canonicalized tool call arguments.

    Eliminates flakiness from non-deterministic whitespace, key ordering,
    or formatting in tool argument representations.
    """
    canonical = canonicalize_args(args)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def get_default_baseline_path(name: str, root_dir: str | Path | None = None) -> Path:
    """Resolve the default baseline storage path for a given test/agent name.

    Defaults to tests/baselines/agentloupe/<name>.baseline.json
    per MASTER_ARCHITECTURE_REPORT.md ratified decision.
    """
    root = Path(root_dir) if root_dir is not None else Path.cwd()
    filename = name if name.endswith(".baseline.json") else f"{name}.baseline.json"
    return root / DEFAULT_BASELINE_DIR / filename


class NodeVisit(BaseModel):
    """Represents a visit to an agent/graph node in a pipeline execution run."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    name: str
    subgraph: str | None = None

    def __getitem__(self, item: str) -> Any:
        return getattr(self, item)

    def to_dict(self) -> dict[str, Any]:
        """Convert NodeVisit to a dictionary."""
        d: dict[str, Any] = {"name": self.name}
        if self.subgraph:
            d["subgraph"] = self.subgraph
        return d


class EdgeTraversal(BaseModel):
    """Represents an edge transition between two nodes with optional decision rationale."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    source: str
    target: str
    rationale: str | None = None

    @model_validator(mode="before")
    @classmethod
    def _normalize_fields(cls, data: Any) -> Any:
        if isinstance(data, dict):
            source = data.get("source") or data.get("from_node") or data.get("source_node")
            target = data.get("target") or data.get("to_node") or data.get("target_node")
            rationale = data.get("rationale") or data.get("reason")
            out = dict(data)
            if source is not None:
                out["source"] = source
            if target is not None:
                out["target"] = target
            if rationale is not None:
                out["rationale"] = rationale
            return out
        return data

    @property
    def from_node(self) -> str:
        """Alias for source node."""
        return self.source

    @property
    def to_node(self) -> str:
        """Alias for target node."""
        return self.target

    def __getitem__(self, item: str) -> Any:
        return getattr(self, item)

    def to_dict(self) -> dict[str, Any]:
        """Convert EdgeTraversal to a dictionary."""
        d: dict[str, Any] = {
            "source": self.source,
            "target": self.target,
        }
        if self.rationale is not None:
            d["rationale"] = self.rationale
        return d


class ToolCallSummary(BaseModel):
    """Summary of a tool call containing tool name, args hash, and optional arguments."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    name: str
    args_hash: str
    args: Any = Field(default=None, alias="arguments")

    @model_validator(mode="before")
    @classmethod
    def _normalize_fields(cls, data: Any) -> Any:
        if isinstance(data, dict):
            name = data.get("name") or data.get("tool_name")
            args_hash = data.get("args_hash")
            args = data.get("args") if "args" in data else data.get("arguments")
            if args_hash is None and args is not None:
                args_hash = compute_args_hash(args)
            elif args_hash is None:
                args_hash = compute_args_hash({})
            out = dict(data)
            if name is not None:
                out["name"] = name
            out["args_hash"] = args_hash
            out["args"] = args
            return out
        return data

    def __getitem__(self, item: str) -> Any:
        return getattr(self, item)

    def to_dict(self) -> dict[str, Any]:
        """Convert ToolCallSummary to a dictionary."""
        d: dict[str, Any] = {
            "name": self.name,
            "args_hash": self.args_hash,
        }
        if self.args is not None:
            d["args"] = self.args
        return d


class BaselineDoc(BaseModel):
    """Golden baseline behavioral fingerprint of an agent pipeline execution."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    schema_version: str = BASELINE_SCHEMA_VERSION
    framework: str = "langgraph"
    nodes: list[NodeVisit] = Field(default_factory=list)
    edges: list[EdgeTraversal] = Field(default_factory=list)
    tool_calls: list[ToolCallSummary] = Field(default_factory=list)
    created_at: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="before")
    @classmethod
    def _validate_schema_version(cls, data: Any) -> Any:
        if isinstance(data, dict):
            version = data.get("schema_version")
            if version is not None and str(version) != BASELINE_SCHEMA_VERSION:
                raise UnsupportedSchemaVersionError(
                    f"Unsupported baseline schema version '{version}'. Expected '{BASELINE_SCHEMA_VERSION}'."
                )
        return data

    def to_dict(self) -> dict[str, Any]:
        """Convert BaselineDoc to a dictionary with stable key and list ordering."""
        return {
            "schema_version": self.schema_version,
            "framework": self.framework,
            "nodes": [
                n.to_dict() if hasattr(n, "to_dict") else n.model_dump(mode="json")
                for n in self.nodes
            ],
            "edges": [
                e.to_dict() if hasattr(e, "to_dict") else e.model_dump(mode="json")
                for e in self.edges
            ],
            "tool_calls": [
                t.to_dict() if hasattr(t, "to_dict") else t.model_dump(mode="json")
                for t in self.tool_calls
            ],
            "created_at": self.created_at,
            "metadata": dict(sorted(self.metadata.items())) if self.metadata else {},
        }

    def to_json(self, indent: int = 2) -> str:
        """Serialize BaselineDoc to deterministic JSON with sorted keys and trailing newline."""
        data = self.to_dict()
        return json.dumps(data, indent=indent, sort_keys=True, ensure_ascii=False) + "\n"

    def save(self, path: str | Path) -> Path:
        """Write baseline doc to file."""
        return save_baseline(self, path)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> BaselineDoc:
        """Construct BaselineDoc from a dictionary, checking schema version."""
        version = data.get("schema_version")
        if version is not None and str(version) != BASELINE_SCHEMA_VERSION:
            raise UnsupportedSchemaVersionError(
                f"Unsupported baseline schema version '{version}'. Expected '{BASELINE_SCHEMA_VERSION}'."
            )
        return cls.model_validate(data)

    @classmethod
    def from_json(cls, json_str: str) -> BaselineDoc:
        """Construct BaselineDoc from a JSON string, checking schema version."""
        try:
            data = json.loads(json_str)
        except json.JSONDecodeError as err:
            raise ValueError(f"Corrupt or invalid JSON string: {err}") from err
        if not isinstance(data, dict):
            raise ValueError(f"Invalid baseline JSON: expected object, got {type(data).__name__}")
        return cls.from_dict(data)

    @classmethod
    def load(cls, path: str | Path) -> BaselineDoc:
        """Load BaselineDoc from file."""
        return load_baseline(path)


def save_baseline(doc: BaselineDoc, path: str | Path) -> Path:
    """Save BaselineDoc to a file with deterministic JSON formatting."""
    target_path = Path(path)
    target_path.parent.mkdir(parents=True, exist_ok=True)
    content = doc.to_json(indent=2)
    target_path.write_text(content, encoding="utf-8")
    return target_path


def load_baseline(path: str | Path) -> BaselineDoc:
    """Load and validate a BaselineDoc from a file path."""
    source_path = Path(path)
    if not source_path.exists():
        raise FileNotFoundError(f"Baseline file not found at '{source_path}'")
    content = source_path.read_text(encoding="utf-8")
    try:
        data = json.loads(content)
    except json.JSONDecodeError as err:
        raise ValueError(f"Corrupt or invalid JSON in baseline file '{source_path}': {err}") from err
    if not isinstance(data, dict):
        raise ValueError(
            f"Invalid baseline format in '{source_path}': expected JSON object, got {type(data).__name__}"
        )
    return BaselineDoc.from_dict(data)


def extract_baseline(
    run_id: str,
    *,
    db_path: str | Path | None = None,
    include_rationale: bool = True,
    include_tool_args: bool = False,
    metadata: dict[str, Any] | None = None,
    created_at: str | None = None,
) -> BaselineDoc:
    """Extract a golden BaselineDoc behavioral fingerprint from a completed run in SQLite.

    Reduces raw OpenTelemetry spans, decision rationales, and tool executions
    down to structural essence:
    - Node visits in execution order
    - Edge transitions between nodes (optionally with decision rationale text)
    - Tool calls with SHA-256 argument hashes (and optional raw arguments)

    Args:
        run_id: Execution run ID or root trace ID.
        db_path: Optional path to SQLite database.
        include_rationale: Whether to retain rationale text on edge traversals (default: True).
        include_tool_args: Whether to store raw tool arguments in addition to args_hash (default: False).
        metadata: Optional custom metadata dictionary to attach to the baseline.
        created_at: Optional fixed ISO 8601 timestamp string. If None, derived deterministically
            from the earliest recorded span in the run.

    Returns:
        BaselineDoc instance representing the run's behavioral fingerprint.

    Raises:
        ValueError: If the run contains no telemetry in the database.
    """
    init_db(db_path)
    conn = get_connection(db_path, check_same_thread=False)

    try:
        cursor = conn.cursor()

        # Query all spans associated with this run_id (or fallback trace_id)
        cursor.execute(
            """
            SELECT trace_id, span_id, parent_span_id, name, kind,
                   start_time, end_time, status, status_message,
                   attributes_json, run_id, gen_ai_operation_name, gen_ai_system, gen_ai_model
            FROM spans
            WHERE run_id = ?
            ORDER BY start_time ASC, span_id ASC
            """,
            (str(run_id),),
        )
        rows = cursor.fetchall()

        if not rows:
            cursor.execute(
                """
                SELECT trace_id, span_id, parent_span_id, name, kind,
                       start_time, end_time, status, status_message,
                       attributes_json, run_id, gen_ai_operation_name, gen_ai_system, gen_ai_model
                FROM spans
                WHERE trace_id = ?
                ORDER BY start_time ASC, span_id ASC
                """,
                (str(run_id),),
            )
            rows = cursor.fetchall()

        # Check if rationales exist even if spans were cleaned up or empty
        rationales = get_decision_rationales_for_run(run_id, db_path=conn)

        # Check checkpoints
        cursor.execute(
            """
            SELECT checkpoint_id, superstep_index, metadata_json, created_at
            FROM checkpoints
            WHERE run_id = ?
            ORDER BY superstep_index ASC, created_at ASC
            """,
            (str(run_id),),
        )
        checkpoint_rows = cursor.fetchall()

        if not rows and not rationales and not checkpoint_rows:
            raise ValueError(
                f"Run '{run_id}' not found or contains no telemetry in SQLite store."
            )

        # Process spans
        spans: list[dict[str, Any]] = []
        for r in rows:
            raw_attrs = r["attributes_json"]
            try:
                attrs = json.loads(raw_attrs) if raw_attrs else {}
            except Exception:
                attrs = {}
            spans.append(
                {
                    "trace_id": r["trace_id"],
                    "span_id": r["span_id"],
                    "parent_span_id": r["parent_span_id"],
                    "name": r["name"],
                    "kind": r["kind"],
                    "start_time": r["start_time"],
                    "end_time": r["end_time"],
                    "status": r["status"],
                    "status_message": r["status_message"],
                    "attributes": attrs,
                    "run_id": r["run_id"],
                    "gen_ai_operation_name": r["gen_ai_operation_name"],
                    "gen_ai_system": r["gen_ai_system"],
                    "gen_ai_model": r["gen_ai_model"],
                }
            )

        # 1. Detect Framework
        framework = "langgraph"
        has_pydantic_ai = any(
            s["gen_ai_system"] == "pydantic_ai"
            or s["attributes"].get("gen_ai.system") == "pydantic_ai"
            or "pydantic" in str(s["name"]).lower()
            or s["gen_ai_operation_name"] == "invoke_agent"
            or s["attributes"].get("gen_ai.operation.name") == "invoke_agent"
            or "gen_ai.agent.name" in s["attributes"]
            or "pydantic_ai.all_messages" in s["attributes"]
            or any(k.startswith("pydantic") for k in s["attributes"].keys())
            or "invoke_agent" in str(s["name"])
            for s in spans
        )
        has_crewai = any(
            s["gen_ai_system"] == "crewai"
            or s["attributes"].get("gen_ai.system") == "crewai"
            for s in spans
        )
        if has_pydantic_ai:
            framework = "pydantic-ai"
        elif has_crewai:
            framework = "crewai"
        elif any(
            s["gen_ai_system"] == "langgraph"
            or s["attributes"].get("gen_ai.system") == "langgraph"
            or s["attributes"].get("agentloupe.node.name")
            or checkpoint_rows
            for s in spans
        ):
            framework = "langgraph"
        elif spans:
            root_name = spans[0]["name"]
            if "LangGraph" in root_name:
                framework = "langgraph"
            elif "pydantic" in root_name.lower():
                framework = "pydantic-ai"
            else:
                framework = "unknown"
        else:
            framework = "unknown"

        # 2. Index Decision Rationales
        rationales_by_span: dict[str, DecisionRationaleRecord] = {
            r.span_id: r for r in rationales
        }
        rationales_by_node: dict[str, list[DecisionRationaleRecord]] = {}
        for r in rationales:
            if r.node_name:
                rationales_by_node.setdefault(r.node_name, []).append(r)

        # Also inspect span attributes for decision rationale
        for s in spans:
            attrs = s["attributes"]
            reason = (
                attrs.get("agentloupe.decision.rationale")
                or attrs.get("agentloupe.decision.reason")
            )
            span_id = s["span_id"]
            if reason and span_id not in rationales_by_span:
                rec = DecisionRationaleRecord(
                    span_id=span_id,
                    run_id=str(run_id),
                    node_name=attrs.get("agentloupe.node.name") or s["name"],
                    selected_edge=attrs.get("agentloupe.decision.selected_edge"),
                    reason=reason,
                    confidence=attrs.get("agentloupe.decision.confidence"),
                    created_at=s["start_time"] or 0,
                )
                rationales_by_span[span_id] = rec
                if rec.node_name:
                    rationales_by_node.setdefault(rec.node_name, []).append(rec)

        # 3. Extract Node Visits
        candidate_node_spans: list[dict[str, Any]] = []
        for s in spans:
            attrs = s["attributes"]
            op = s["gen_ai_operation_name"] or attrs.get("gen_ai.operation.name")
            name = s["name"]
            has_node_name = bool(attrs.get("agentloupe.node.name"))
            is_node_op = op == "node"
            if has_node_name or is_node_op:
                if op != "invoke" and name not in ("LangGraph", "invoke", "agentloupe"):
                    candidate_node_spans.append(s)

        if candidate_node_spans:
            candidate_ids = {s["span_id"] for s in candidate_node_spans}
            top_node_spans = [
                s for s in candidate_node_spans if s["parent_span_id"] not in candidate_ids
            ]
        elif checkpoint_rows:
            # Reconstruct node sequence from checkpoints
            top_node_spans = []
            seen_nodes: list[str] = []
            for c in checkpoint_rows:
                meta_raw = c["metadata_json"]
                try:
                    meta = json.loads(meta_raw) if meta_raw else {}
                except Exception:
                    meta = {}
                node_name = (
                    meta.get("node_name")
                    or meta.get("langgraph_node")
                    or meta.get("node")
                )
                if not node_name and isinstance(meta.get("writes"), dict):
                    valid_writes = [k for k in meta["writes"].keys() if not k.startswith("__")]
                    if valid_writes:
                        node_name = valid_writes[0]
                if node_name:
                    seen_nodes.append(str(node_name))
        else:
            # Fallback: child spans under root span that are not tool or chat spans
            root_spans = [s for s in spans if s["parent_span_id"] is None]
            root_id = root_spans[0]["span_id"] if root_spans else None
            child_candidates = [
                s
                for s in spans
                if s["parent_span_id"] == root_id
                and (s["gen_ai_operation_name"] or s["attributes"].get("gen_ai.operation.name"))
                not in ("chat", "execute_tool", "embeddings")
                and s["attributes"].get("gen_ai.system") != "mcp"
            ]
            if child_candidates:
                top_node_spans = child_candidates
            elif spans:
                # If only root span exists (e.g. single-agent invocation)
                top_node_spans = [spans[0]]
            else:
                top_node_spans = []

        nodes: list[NodeVisit] = []
        if top_node_spans:
            for s in top_node_spans:
                attrs = s["attributes"]
                node_name = attrs.get("agentloupe.node.name") or s["name"]
                subgraph = attrs.get("agentloupe.subgraph")
                nodes.append(
                    NodeVisit(
                        name=str(node_name),
                        subgraph=str(subgraph) if subgraph else None,
                    )
                )
        elif checkpoint_rows and seen_nodes:
            for name in seen_nodes:
                nodes.append(NodeVisit(name=name))

        # 4. Extract Edge Traversals
        edges: list[EdgeTraversal] = []
        if len(nodes) > 1:
            for i in range(len(nodes) - 1):
                src = nodes[i].name
                tgt = nodes[i + 1].name
                rationale_text = None

                if include_rationale:
                    # Match by source span_id if available
                    if i < len(top_node_spans):
                        span_id = top_node_spans[i]["span_id"]
                        if span_id in rationales_by_span:
                            rationale_text = rationales_by_span[span_id].reason
                    # Fallback match by node name
                    if rationale_text is None and src in rationales_by_node:
                        rationale_text = rationales_by_node[src][0].reason

                edges.append(
                    EdgeTraversal(
                        source=src,
                        target=tgt,
                        rationale=rationale_text if include_rationale else None,
                    )
                )

            # Check if final node made a terminal transition with rationale
            if include_rationale and top_node_spans:
                last_span = top_node_spans[-1]
                last_span_id = last_span["span_id"]
                last_node_name = nodes[-1].name
                if last_span_id in rationales_by_span:
                    last_rat = rationales_by_span[last_span_id]
                    if last_rat.selected_edge and last_rat.reason:
                        edges.append(
                            EdgeTraversal(
                                source=last_node_name,
                                target=last_rat.selected_edge,
                                rationale=last_rat.reason,
                            )
                        )
        elif len(nodes) == 1 and rationales:
            # Single node with explicit decision rationales
            for r in rationales:
                edges.append(
                    EdgeTraversal(
                        source=r.node_name or nodes[0].name,
                        target=r.selected_edge or "END",
                        rationale=r.reason if include_rationale else None,
                    )
                )
        elif not nodes and rationales:
            # No node spans detected, but decision rationale records exist
            for r in rationales:
                edges.append(
                    EdgeTraversal(
                        source=r.node_name or "START",
                        target=r.selected_edge or "END",
                        rationale=r.reason if include_rationale else None,
                    )
                )

        # 5. Extract Tool Calls
        tool_spans: list[dict[str, Any]] = []
        client_tool_span_ids: set[str] = set()

        for s in spans:
            attrs = s["attributes"]
            name = s["name"]
            kind = str(s["kind"] or "").upper()
            op = s["gen_ai_operation_name"] or attrs.get("gen_ai.operation.name")
            is_mcp = (
                attrs.get("gen_ai.system") == "mcp"
                or name.startswith("mcp.")
                or "agentloupe.mcp.tool_name" in attrs
            )
            is_tool_op = op == "execute_tool"
            has_tool_name = bool(
                attrs.get("agentloupe.tool.name")
                or attrs.get("gen_ai.tool.name")
                or attrs.get("agentloupe.mcp.tool_name")
                or attrs.get("tool.name")
            )

            if is_mcp or is_tool_op or has_tool_name:
                if name == "mcp.tool_call" or kind == "CLIENT":
                    client_tool_span_ids.add(s["span_id"])
                tool_spans.append(s)

        # Filter out cooperating server executions when client tool call exists
        filtered_tool_spans: list[dict[str, Any]] = []
        for s in tool_spans:
            if (
                s["name"] == "mcp.tool_execution"
                and s["parent_span_id"] in client_tool_span_ids
            ):
                continue
            filtered_tool_spans.append(s)

        filtered_tool_spans.sort(
            key=lambda ts: (ts.get("start_time") or 0, ts.get("span_id") or "")
        )

        tool_calls: list[ToolCallSummary] = []
        for s in filtered_tool_spans:
            attrs = s["attributes"]
            name = s["name"]
            tool_name = (
                attrs.get("agentloupe.tool.name")
                or attrs.get("agentloupe.mcp.tool_name")
                or attrs.get("gen_ai.tool.name")
                or attrs.get("tool.name")
                or name
            )
            if tool_name.startswith("mcp.tool_call:"):
                tool_name = tool_name.split(":", 1)[1]

            raw_args = (
                attrs.get("agentloupe.mcp.arguments")
                or attrs.get("gen_ai.tool.call.arguments")
                or attrs.get("tool.call.arguments")
                or attrs.get("agentloupe.tool.input")
                or attrs.get("agentloupe.input")
                or attrs.get("arguments")
                or attrs.get("args")
                or attrs.get("inputs")
            )

            args_hash = compute_args_hash(raw_args)
            parsed_args = _parse_payload(raw_args) if include_tool_args else None

            tool_calls.append(
                ToolCallSummary(
                    name=str(tool_name),
                    args_hash=args_hash,
                    args=parsed_args,
                )
            )

        # 6. Determine created_at deterministically
        created_at_str = created_at
        if created_at_str is None and spans and spans[0]["start_time"]:
            t = spans[0]["start_time"]
            if t > 1_000_000_000_000_000:
                dt = datetime.fromtimestamp(t / 1_000_000_000.0, tz=timezone.utc)
            elif t > 1_000_000_000:
                dt = datetime.fromtimestamp(t / 1_000.0, tz=timezone.utc)
            else:
                dt = datetime.fromtimestamp(float(t), tz=timezone.utc)
            created_at_str = dt.strftime("%Y-%m-%dT%H:%M:%SZ")

        # 7. Metadata
        meta_dict = dict(sorted(metadata.items())) if metadata else {}

        return BaselineDoc(
            schema_version=BASELINE_SCHEMA_VERSION,
            framework=framework,
            nodes=nodes,
            edges=edges,
            tool_calls=tool_calls,
            created_at=created_at_str,
            metadata=meta_dict,
        )

    finally:
        conn.close()
