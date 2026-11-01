"""Run bundle extraction and file export/import for AgentLoupe (v0.3.2)."""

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


def build_run_bundle(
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
        Fully populated RunBundle instance.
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

    # Ensure deterministic checkpoint order
    checkpoints.sort(
        key=lambda c: (c.superstep_index, c.created_at, c.checkpoint_id)
    )

    # Query decision rationales for run_id
    raw_rationales = get_decision_rationales_for_run(str(run_id), db_path=db_path)
    rationales: list[DecisionRationaleRecordExport] = [
        DecisionRationaleRecordExport.from_record(r) for r in raw_rationales
    ]
    rationales.sort(key=lambda r: (r.created_at, r.span_id))

    # Query anomaly flags for run_id
    raw_anomalies = get_anomaly_flags_for_run(str(run_id), db_path=db_path)
    anomalies: list[AnomalyFlagRecordExport] = [
        AnomalyFlagRecordExport.from_record(a) for a in raw_anomalies
    ]
    anomalies.sort(key=lambda a: (a.created_at, a.id))

    # Derive RunMetadata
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
        labels=labels,
        thread_id=thread_id,
        agentloupe_version=__version__,
    )

    # Deterministic exported_at timestamp
    if exported_at is not None:
        final_exported_at = str(exported_at)
    else:
        # Determine latest timestamp in the run
        max_span_ns = max((s.end_time or s.start_time for s in spans), default=0)
        max_cp_ns = max((c.created_at * 1_000_000 for c in checkpoints), default=0)
        max_rat_ns = max((r.created_at * 1_000_000 for r in rationales), default=0)
        max_anom_ns = max((a.created_at * 1_000_000 for a in anomalies), default=0)
        latest_ns = max(max_span_ns, max_cp_ns, max_rat_ns, max_anom_ns)
        if latest_ns > 0:
            dt = datetime.fromtimestamp(latest_ns / 1_000_000_000, tz=timezone.utc)
            final_exported_at = dt.strftime("%Y-%m-%dT%H:%M:%SZ")
        else:
            final_exported_at = "1970-01-01T00:00:00Z"

    return RunBundle(
        format_version="1.0",
        run_id=str(run_id),
        exported_at=final_exported_at,
        spans=spans,
        checkpoints=checkpoints,
        rationales=rationales,
        anomalies=anomalies,
        run_metadata=run_meta,
    )


def export_run(
    run_id: str,
    dest_path: str | Path,
    compress: bool = False,
    db_path: str | Path | None = None,
    exported_at: str | None = None,
) -> Path:
    """Export a run from SQLite to a deterministic .loupe.json (or .loupe.json.gz) file.

    Args:
        run_id: Execution run ID to export.
        dest_path: Destination file or directory path.
        compress: If True, writes a gzip-compressed (.loupe.json.gz) bundle.
        db_path: Optional custom SQLite database path.
        exported_at: Optional fixed export timestamp for reproducibility.

    Returns:
        The Path of the written export file.
    """
    bundle = build_run_bundle(run_id, db_path=db_path, exported_at=exported_at)
    dest = Path(dest_path)

    if dest.is_dir() or str(dest_path).endswith("/") or str(dest_path).endswith("\\"):
        ext = ".loupe.json.gz" if compress else ".loupe.json"
        dest = dest / f"{run_id}{ext}"

    return bundle.to_file(dest, compress=compress, deterministic=True)


def load_run_bundle(source_path_or_bytes: str | Path | bytes) -> RunBundle:
    """Load and parse a RunBundle from a file path or raw bytes.

    Transparently detects and decompresses gzip format (.loupe.json.gz)
    via magic bytes (0x1f 0x8b) or file extension.

    Args:
        source_path_or_bytes: Path to .loupe.json/.loupe.json.gz or raw bytes.

    Returns:
        Validated RunBundle object.
    """
    if isinstance(source_path_or_bytes, (str, Path)):
        raw_bytes = Path(source_path_or_bytes).read_bytes()
    else:
        raw_bytes = bytes(source_path_or_bytes)

    # Transparent gzip detection via magic header bytes
    if len(raw_bytes) >= 2 and raw_bytes[:2] == b"\x1f\x8b":
        decompressed = gzip.decompress(raw_bytes)
        return RunBundle.model_validate_json(decompressed)

    return RunBundle.model_validate_json(raw_bytes)
