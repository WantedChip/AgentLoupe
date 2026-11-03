"""Export bundle assembly and data models for AgentLoupe (v0.6.5).

Self-contained portable export format carrying everything needed to fully render
the run offline in timeline, state inspector, and graph views without any database queries.

Payload Content Assumptions:
    The bundle format assumes text-only content for all telemetry payloads
    (prompts, completions, tool arguments, outputs, rationales, checkpoints).
    Binary attachments (images, raw audio/video files) are explicitly out of
    scope for schema version 1.0; binary values in span attributes or events
    must be hex/base64 encoded strings or truncated.
"""

from __future__ import annotations

from datetime import datetime, timezone
import gzip
import json
import logging
from pathlib import Path
from typing import Any

from agentloupe._version import __version__
from agentloupe.replay.schema import (
    AnomalyFlagRecordExport,
    CheckpointRecordExport,
    DecisionRationaleRecordExport,
    McpServerExecutionExport,
    McpToolCallExport,
    RunBundle,
    RunMetadata,
    SpanEventRecordExport,
    SpanRecordExport,
)
from agentloupe.storage.db import (
    get_anomaly_flags_for_run,
    get_checkpoints,
    get_checkpoints_for_thread,
    get_connection,
    get_decision_rationales_for_run,
    init_db,
)

logger = logging.getLogger(__name__)

EXPORT_SCHEMA_VERSION = "1.0"


def _parse_payload(val: Any) -> Any:
    """Parse JSON payload string if possible, or return value as-is."""
    if isinstance(val, str):
        try:
            return json.loads(val)
        except Exception:
            return val
    return val


def extract_mcp_calls_from_spans(
    spans: list[SpanRecordExport],
) -> list[McpToolCallExport]:
    """Extract and assemble nested MCP tool call hierarchies from recorded spans.

    Nests child cooperating server executions ('mcp.tool_execution', kind=SERVER)
    under their parent client tool calls ('mcp.tool_call', kind=CLIENT) based on
    W3C distributed traceparent lineage (child.parent_span_id == call.span_id).

    Handles runs with zero MCP calls gracefully by returning an empty list.
    """
    client_calls: list[SpanRecordExport] = []
    server_execs: list[SpanRecordExport] = []

    for s in spans:
        name = s.name or ""
        kind = (s.kind or "").upper()
        attrs = s.attributes or {}

        is_mcp_system = (
            attrs.get("gen_ai.system") == "mcp"
            or name.startswith("mcp.")
            or "agentloupe.mcp.tool_name" in attrs
        )

        if not is_mcp_system:
            continue

        if name == "mcp.tool_execution" or (
            kind == "SERVER" and ("agentloupe.mcp.tool_name" in attrs or is_mcp_system)
        ):
            server_execs.append(s)
        elif (
            name == "mcp.tool_call"
            or kind == "CLIENT"
            or "agentloupe.mcp.tool_name" in attrs
        ):
            client_calls.append(s)
        else:
            if "execution" in name.lower():
                server_execs.append(s)
            else:
                client_calls.append(s)

    # Convert server execution spans to McpServerExecutionExport
    server_models: list[McpServerExecutionExport] = []
    for s in server_execs:
        attrs = s.attributes or {}
        tool_name = (
            attrs.get("agentloupe.mcp.tool_name")
            or attrs.get("gen_ai.tool.name")
            or s.name
        )
        server_name = attrs.get("agentloupe.mcp.server")
        arguments = _parse_payload(attrs.get("agentloupe.mcp.arguments"))
        result = _parse_payload(attrs.get("agentloupe.mcp.result"))
        status = attrs.get("agentloupe.mcp.status") or s.status or "UNSET"
        duration_ms = (
            round((s.end_time - s.start_time) / 1_000_000, 3)
            if s.start_time is not None and s.end_time is not None
            else None
        )

        server_models.append(
            McpServerExecutionExport(
                span_id=s.span_id,
                parent_span_id=s.parent_span_id,
                server_name=server_name,
                tool_name=tool_name,
                arguments=arguments,
                result=result,
                status=status,
                status_message=s.status_message,
                start_time=s.start_time,
                end_time=s.end_time,
                duration_ms=duration_ms,
                attributes=attrs,
            )
        )

    # Group server models by parent_span_id
    server_by_parent: dict[str, list[McpServerExecutionExport]] = {}
    for sm in server_models:
        if sm.parent_span_id:
            server_by_parent.setdefault(sm.parent_span_id, []).append(sm)

    matched_server_span_ids: set[str] = set()
    mcp_tool_calls: list[McpToolCallExport] = []

    for s in client_calls:
        attrs = s.attributes or {}
        tool_name = (
            attrs.get("agentloupe.mcp.tool_name")
            or attrs.get("gen_ai.tool.name")
            or s.name
        )
        server_name = attrs.get("agentloupe.mcp.server")
        arguments = _parse_payload(attrs.get("agentloupe.mcp.arguments"))
        raw_result = attrs.get("agentloupe.mcp.result")
        result = _parse_payload(raw_result) if raw_result is not None else None
        status = attrs.get("agentloupe.mcp.status") or s.status or "UNSET"
        duration_ms = (
            round((s.end_time - s.start_time) / 1_000_000, 3)
            if s.start_time is not None and s.end_time is not None
            else None
        )

        child_server_execs = server_by_parent.get(s.span_id, [])
        for cse in child_server_execs:
            matched_server_span_ids.add(cse.span_id)

        # If client span didn't capture result but child server did, inherit result
        if result is None and child_server_execs and child_server_execs[0].result is not None:
            result = child_server_execs[0].result

        call_model = McpToolCallExport(
            call_id=s.span_id,
            span_id=s.span_id,
            parent_span_id=s.parent_span_id,
            server_name=server_name,
            tool_name=tool_name,
            arguments=arguments,
            result=result,
            status=status,
            status_message=s.status_message,
            start_time=s.start_time,
            end_time=s.end_time,
            duration_ms=duration_ms,
            attributes=attrs,
            server_execution=child_server_execs[0] if child_server_execs else None,
            server_executions=child_server_execs,
        )
        mcp_tool_calls.append(call_model)

    # Any unmatched/orphaned server executions become standalone calls
    for sm in server_models:
        if sm.span_id not in matched_server_span_ids:
            orphan_call = McpToolCallExport(
                call_id=sm.span_id,
                span_id=sm.span_id,
                parent_span_id=sm.parent_span_id,
                server_name=sm.server_name,
                tool_name=sm.tool_name,
                arguments=sm.arguments,
                result=sm.result,
                status=sm.status,
                status_message=sm.status_message,
                start_time=sm.start_time,
                end_time=sm.end_time,
                duration_ms=sm.duration_ms,
                attributes=sm.attributes,
                server_execution=sm,
                server_executions=[sm],
            )
            mcp_tool_calls.append(orphan_call)

    mcp_tool_calls.sort(key=lambda m: (m.start_time, m.span_id))
    return mcp_tool_calls


def compute_bundle_size_bytes(bundle: RunBundle) -> int:
    """Compute the exact serialized UTF-8 JSON byte size of the bundle.

    Runs an iterative convergence loop ensuring the number of digits in
    bundle_size_bytes does not shift the serialized length.
    """
    bundle.bundle_size_bytes = 0
    if bundle.run_metadata is not None:
        bundle.run_metadata.bundle_size_bytes = 0

    for _ in range(5):
        raw = bundle.to_json(deterministic=True).encode("utf-8")
        current_len = len(raw)
        if bundle.bundle_size_bytes == current_len and (
            bundle.run_metadata is None or bundle.run_metadata.bundle_size_bytes == current_len
        ):
            break
        bundle.bundle_size_bytes = current_len
        if bundle.run_metadata is not None:
            bundle.run_metadata.bundle_size_bytes = current_len

    return bundle.bundle_size_bytes


def build_export_bundle(
    run_id: str,
    db_path: str | Path | None = None,
    exported_at: str | None = None,
) -> RunBundle:
    """Query SQLite storage and assemble a self-contained RunBundle for run_id.

    Args:
        run_id: Target execution run ID (or root trace ID).
        db_path: Optional custom path to SQLite database.
        exported_at: Optional fixed ISO 8601 timestamp string. If None, derived
            deterministically from the latest timestamp in the run's data.

    Returns:
        Fully populated RunBundle instance containing:
        - export_schema_version: "1.0"
        - run_id
        - exported_at
        - bundle_size_bytes
        - run_metadata (including timing statistics)
        - spans (with events and full OTel attributes)
        - checkpoints
        - rationales
        - anomalies
        - mcp_calls (nested client calls and server executions)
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
                   resource_json, attributes_json, run_id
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
                       resource_json, attributes_json, run_id
                FROM spans
                WHERE trace_id = ?
                ORDER BY start_time ASC, span_id ASC
                """,
                (str(run_id),),
            )
            rows = cursor.fetchall()

        span_ids = [row["span_id"] for row in rows]

        # Query all events for these spans
        events_by_span: dict[str, list[SpanEventRecordExport]] = {}
        if span_ids:
            placeholders = ",".join("?" * len(span_ids))
            cursor.execute(
                f"""
                SELECT span_id, name, timestamp, attributes_json
                FROM span_events
                WHERE span_id IN ({placeholders})
                ORDER BY timestamp ASC, id ASC
                """,
                span_ids,
            )
            for ev_row in cursor.fetchall():
                try:
                    ev_attrs = (
                        json.loads(ev_row["attributes_json"])
                        if ev_row["attributes_json"]
                        else {}
                    )
                except Exception:
                    ev_attrs = {}

                events_by_span.setdefault(ev_row["span_id"], []).append(
                    SpanEventRecordExport(
                        name=ev_row["name"],
                        timestamp=int(ev_row["timestamp"]),
                        attributes=ev_attrs,
                    )
                )

        # Assemble SpanRecordExport objects
        spans: list[SpanRecordExport] = []
        for r in rows:
            try:
                res_dict = json.loads(r["resource_json"]) if r["resource_json"] else {}
            except Exception:
                res_dict = {}

            try:
                attrs_dict = (
                    json.loads(r["attributes_json"]) if r["attributes_json"] else {}
                )
            except Exception:
                attrs_dict = {}

            resolved_run_id = (
                r["run_id"]
                or attrs_dict.get("agentloupe.run_id")
                or r["trace_id"]
                or str(run_id)
            )

            spans.append(
                SpanRecordExport(
                    trace_id=r["trace_id"],
                    span_id=r["span_id"],
                    parent_span_id=r["parent_span_id"],
                    name=r["name"],
                    kind=r["kind"],
                    start_time=int(r["start_time"]),
                    end_time=int(r["end_time"]) if r["end_time"] is not None else None,
                    status=r["status"],
                    status_message=r["status_message"],
                    resource=res_dict,
                    attributes=attrs_dict,
                    run_id=resolved_run_id,
                    events=events_by_span.get(r["span_id"], []),
                )
            )

    finally:
        conn.close()

    # Query checkpoints for run_id
    raw_checkpoints = get_checkpoints(str(run_id), db_path=db_path)
    if not raw_checkpoints:
        raw_checkpoints = get_checkpoints_for_thread(str(run_id), db_path=db_path)

    checkpoints: list[CheckpointRecordExport] = [
        CheckpointRecordExport.from_record(cp) for cp in raw_checkpoints
    ]
    checkpoints.sort(key=lambda c: (c.superstep_index, c.created_at, c.checkpoint_id))

    # Query decision rationales for run_id
    raw_rationales = get_decision_rationales_for_run(str(run_id), db_path=db_path)
    rationales: list[DecisionRationaleRecordExport] = [
        DecisionRationaleRecordExport.from_record(r) for r in raw_rationales
    ]

    # Synthesize rationale from span attributes if not already in decision_rationales table
    existing_span_ids = {r.span_id for r in rationales}
    for s in spans:
        if s.span_id not in existing_span_ids and "agentloupe.decision.reason" in s.attributes:
            node_name = (
                s.attributes.get("agentloupe.node.name")
                or s.attributes.get("gen_ai.agent.name")
                or s.name
            )
            confidence_val = s.attributes.get("agentloupe.decision.confidence")
            rationales.append(
                DecisionRationaleRecordExport(
                    span_id=s.span_id,
                    run_id=s.run_id or str(run_id),
                    node_name=node_name,
                    selected_edge=s.attributes.get("agentloupe.decision.selected_edge"),
                    reason=s.attributes.get("agentloupe.decision.reason"),
                    confidence=float(confidence_val) if confidence_val is not None else None,
                    created_at=s.start_time,
                )
            )

    rationales.sort(key=lambda r: (r.created_at, r.span_id))

    # Query anomaly flags for run_id
    raw_anomalies = get_anomaly_flags_for_run(str(run_id), db_path=db_path)
    anomalies: list[AnomalyFlagRecordExport] = [
        AnomalyFlagRecordExport.from_record(a) for a in raw_anomalies
    ]
    anomalies.sort(key=lambda a: (a.created_at, a.id))

    # Assemble nested MCP tool-calls
    mcp_calls = extract_mcp_calls_from_spans(spans)

    # Derive RunMetadata & timing statistics
    start_time = min((s.start_time for s in spans), default=None)
    end_times = [s.end_time for s in spans if s.end_time is not None]
    end_time = max(end_times, default=None) if end_times else None
    duration_ms = (
        round((end_time - start_time) / 1_000_000, 3)
        if (start_time is not None and end_time is not None)
        else None
    )

    # Detect Framework
    framework: str | None = None
    if checkpoints:
        framework = "langgraph"
    else:
        for s in spans:
            if (
                "agentloupe.node.name" in s.attributes
                or "agentloupe.subgraph" in s.attributes
                or "agentloupe.thread_id" in s.attributes
            ):
                framework = "langgraph"
                break
            system_val = s.attributes.get("gen_ai.system", "")
            if system_val == "pydantic-ai" or "pydantic" in s.name.lower():
                framework = "pydantic_ai"
                break
            if system_val and not framework:
                framework = str(system_val)

    if framework is None:
        framework = "unknown" if spans or checkpoints else None

    # Thread ID
    thread_id = None
    if checkpoints:
        thread_id = checkpoints[0].thread_id
    else:
        for s in spans:
            if "agentloupe.thread_id" in s.attributes:
                thread_id = str(s.attributes["agentloupe.thread_id"])
                break

    # Extract top-level labels if any
    labels: dict[str, Any] = {}
    for s in spans:
        for k, v in s.attributes.items():
            if k.startswith("label.") or k.startswith("tag."):
                labels[k] = v

    # Extract TTFT
    ttft_ms: float | None = None
    for s in spans:
        if "agentloupe.ttft_ms" in s.attributes:
            try:
                ttft_ms = float(s.attributes["agentloupe.ttft_ms"])
                break
            except (ValueError, TypeError):
                pass
        for ev in s.events:
            if ev.name == "gen_ai.content.first_chunk":
                ttft_ms = round((ev.timestamp - s.start_time) / 1_000_000, 3)
                break
        if ttft_ms is not None:
            break

    llm_spans = [
        s
        for s in spans
        if s.attributes.get("gen_ai.operation.name") == "chat"
        or s.name.lower() in ("chat", "llm", "completion")
    ]
    llm_duration_ms = round(
        sum(((s.end_time - s.start_time) / 1_000_000 for s in llm_spans if s.end_time is not None)),
        3,
    )
    tool_duration_ms = round(
        sum(((m.duration_ms or 0.0) for m in mcp_calls)),
        3,
    )

    timing_statistics: dict[str, Any] = {
        "start_time_ns": start_time,
        "end_time_ns": end_time,
        "duration_ms": duration_ms,
        "ttft_ms": ttft_ms,
        "llm_duration_ms": llm_duration_ms,
        "tool_duration_ms": tool_duration_ms,
        "total_spans": len(spans),
        "total_mcp_calls": len(mcp_calls),
    }

    run_meta = RunMetadata(
        run_id=str(run_id),
        framework=framework,
        start_time=start_time,
        end_time=end_time,
        duration_ms=duration_ms,
        total_spans=len(spans),
        total_checkpoints=len(checkpoints),
        total_rationales=len(rationales),
        total_anomalies=len(anomalies),
        total_mcp_calls=len(mcp_calls),
        bundle_size_bytes=None,
        labels=labels,
        thread_id=thread_id,
        agentloupe_version=__version__,
        timing_statistics=timing_statistics,
    )

    # Deterministic exported_at timestamp
    if exported_at is not None:
        final_exported_at = str(exported_at)
    else:
        max_span_ns = max((s.end_time or s.start_time for s in spans), default=0)
        max_cp_ns = max((c.created_at * 1_000_000 for c in checkpoints), default=0)
        max_rat_ns = max((r.created_at * 1_000_000 for r in rationales), default=0)
        max_anom_ns = max((a.created_at * 1_000_000 for a in anomalies), default=0)
        max_mcp_ns = max((m.end_time or m.start_time for m in mcp_calls), default=0)
        latest_ns = max(max_span_ns, max_cp_ns, max_rat_ns, max_anom_ns, max_mcp_ns)
        if latest_ns > 0:
            dt = datetime.fromtimestamp(latest_ns / 1_000_000_000, tz=timezone.utc)
            final_exported_at = dt.strftime("%Y-%m-%dT%H:%M:%SZ")
        else:
            final_exported_at = "1970-01-01T00:00:00Z"

    bundle = RunBundle(
        export_schema_version=EXPORT_SCHEMA_VERSION,
        format_version="1.0",
        run_id=str(run_id),
        exported_at=final_exported_at,
        bundle_size_bytes=0,
        run_metadata=run_meta,
        spans=spans,
        checkpoints=checkpoints,
        rationales=rationales,
        anomalies=anomalies,
        mcp_calls=mcp_calls,
    )

    compute_bundle_size_bytes(bundle)

    logger.info(
        "Built export bundle for run_id=%s: schema_version=%s, size=%d bytes, spans=%d, mcp_calls=%d, rationales=%d, checkpoints=%d, anomalies=%d",
        run_id,
        bundle.export_schema_version,
        bundle.bundle_size_bytes,
        len(bundle.spans),
        len(bundle.mcp_calls),
        len(bundle.rationales),
        len(bundle.checkpoints),
        len(bundle.anomalies),
    )

    return bundle


def load_export_bundle(source: str | Path | bytes | dict[str, Any]) -> RunBundle:
    """Load and validate an export bundle from a file path, raw bytes, JSON string, or dict.

    Transparently detects and decompresses gzip format (.loupe.json.gz or .bundle.json.gz).
    """
    if isinstance(source, RunBundle):
        return source

    if isinstance(source, dict):
        return RunBundle.model_validate(source)

    if isinstance(source, (str, Path)):
        p = Path(source)
        if p.is_file():
            source_bytes = p.read_bytes()
        else:
            # Check if JSON string
            if isinstance(source, str) and (
                source.strip().startswith("{") or source.strip().startswith("[")
            ):
                return RunBundle.model_validate_json(source)
            raise FileNotFoundError(f"Export bundle file not found: {source}")
    else:
        source_bytes = bytes(source)

    if len(source_bytes) >= 2 and source_bytes[:2] == b"\x1f\x8b":
        decompressed = gzip.decompress(source_bytes)
        return RunBundle.model_validate_json(decompressed)

    return RunBundle.model_validate_json(source_bytes)
