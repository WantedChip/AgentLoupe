"""Run bundle loader and SQLite import engine for AgentLoupe (v0.3.3).

Provides deterministic, idempotent loading of recorded run bundles (.loupe.json
and .loupe.json.gz) into SQLite storage. Imported spans are tagged with
`agentloupe.source = "replayed"` to clearly distinguish them from live executions.
"""

from __future__ import annotations

import gzip
import json
import logging
from pathlib import Path
from typing import Any

from agentloupe.replay.export import load_run_bundle
from agentloupe.replay.schema import (
    CheckpointRecordExport,
    RunBundle,
    SpanEventRecordExport,
    SpanRecordExport,
)
from agentloupe.storage.db import get_connection, init_db

logger = logging.getLogger(__name__)


def parse_bundle(bundle_or_path: RunBundle | str | Path | bytes | dict[str, Any]) -> RunBundle:
    """Parse any supported bundle representation into a validated RunBundle instance.

    Args:
        bundle_or_path: RunBundle instance, file path (.loupe.json/.loupe.json.gz),
            raw bytes, JSON string, or dictionary.

    Returns:
        Validated RunBundle object.

    Raises:
        TypeError: If bundle_or_path is of an unsupported type.
        ValueError / ValidationError: If content fails schema validation.
    """
    if isinstance(bundle_or_path, RunBundle):
        return bundle_or_path

    if isinstance(bundle_or_path, dict):
        return RunBundle.model_validate(bundle_or_path)

    if isinstance(bundle_or_path, bytes):
        return load_run_bundle(bundle_or_path)

    if isinstance(bundle_or_path, Path):
        return load_run_bundle(bundle_or_path)

    if isinstance(bundle_or_path, str):
        try:
            p = Path(bundle_or_path)
            if p.is_file():
                return load_run_bundle(p)
        except (OSError, ValueError):
            pass
        return RunBundle.model_validate_json(bundle_or_path)

    raise TypeError(f"Unsupported bundle input type: {type(bundle_or_path)}")


def import_run_bundle(
    bundle_or_path: RunBundle | str | Path | bytes | dict[str, Any],
    db_path: str | Path | None = None,
    mark_replayed: bool = True,
) -> tuple[int, int]:
    """Import a RunBundle into SQLite storage idempotently.

    Inserts spans, span events, and checkpoints using INSERT OR REPLACE.
    When mark_replayed is True, tags all imported spans with
    `agentloupe.source = "replayed"` in attributes_json while preserving
    live spans as live.

    Loading the same file or bundle multiple times is strictly idempotent:
    it overwrites existing matching span and checkpoint records in-place
    and deletes/replaces associated span events to avoid duplicate rows.

    Args:
        bundle_or_path: RunBundle instance, file path (.loupe.json/.loupe.json.gz),
            raw bytes, JSON string, or dict.
        db_path: Optional custom SQLite database path.
        mark_replayed: Whether to tag spans with agentloupe.source="replayed" (default True).

    Returns:
        tuple[int, int]: Count of spans imported, count of checkpoints imported.
    """
    bundle = parse_bundle(bundle_or_path)
    init_db(db_path)
    conn = get_connection(db_path, check_same_thread=False)

    try:
        span_rows: list[tuple[Any, ...]] = []
        span_ids: list[str] = []
        event_rows: list[tuple[Any, ...]] = []

        for s in bundle.spans:
            attrs = dict(s.attributes) if s.attributes else {}
            if mark_replayed:
                attrs["agentloupe.source"] = "replayed"
            if "agentloupe.run_id" not in attrs:
                attrs["agentloupe.run_id"] = s.run_id or bundle.run_id

            res = s.resource if s.resource else {}
            res_json = json.dumps(res, sort_keys=True, ensure_ascii=False)
            attrs_json = json.dumps(attrs, sort_keys=True, ensure_ascii=False)

            span_rows.append((
                s.trace_id,
                s.span_id,
                s.parent_span_id,
                s.name,
                s.kind,
                int(s.start_time),
                int(s.end_time) if s.end_time is not None else None,
                s.status,
                s.status_message,
                res_json,
                attrs_json,
            ))
            span_ids.append(s.span_id)

            for ev in s.events:
                ev_attrs = ev.attributes if ev.attributes else {}
                ev_attrs_json = json.dumps(ev_attrs, sort_keys=True, ensure_ascii=False)
                event_rows.append((
                    s.span_id,
                    ev.name,
                    int(ev.timestamp),
                    ev_attrs_json,
                ))

        checkpoint_rows: list[tuple[Any, ...]] = []
        for cp in bundle.checkpoints:
            checkpoint_rows.append((
                str(cp.checkpoint_id),
                str(cp.thread_id),
                str(cp.run_id or bundle.run_id),
                str(cp.parent_checkpoint_id) if cp.parent_checkpoint_id else None,
                str(cp.checkpoint_ns or ""),
                int(cp.superstep_index),
                str(cp.state_blob or "{}"),
                str(cp.metadata_json or "{}"),
                str(cp.checkpoint_json or "{}"),
                int(cp.created_at),
            ))

        with conn:
            # 1. Insert or replace spans
            if span_rows:
                conn.executemany(
                    """
                    INSERT OR REPLACE INTO spans (
                        trace_id, span_id, parent_span_id, name, kind,
                        start_time, end_time, status, status_message,
                        resource_json, attributes_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    span_rows,
                )

            # 2. To ensure idempotency for span_events (which has an autoincrement ID),
            # delete existing events for the imported span IDs before inserting
            if span_ids:
                for i in range(0, len(span_ids), 500):
                    chunk = span_ids[i : i + 500]
                    placeholders = ",".join("?" * len(chunk))
                    conn.execute(
                        f"DELETE FROM span_events WHERE span_id IN ({placeholders})",
                        chunk,
                    )

            if event_rows:
                conn.executemany(
                    """
                    INSERT INTO span_events (
                        span_id, name, timestamp, attributes_json
                    ) VALUES (?, ?, ?, ?)
                    """,
                    event_rows,
                )

            # 3. Insert or replace checkpoints
            if checkpoint_rows:
                conn.executemany(
                    """
                    INSERT OR REPLACE INTO checkpoints (
                        checkpoint_id, thread_id, run_id, parent_checkpoint_id,
                        checkpoint_ns, superstep_index, state_blob, metadata_json,
                        checkpoint_json, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    checkpoint_rows,
                )

        return len(span_rows), len(checkpoint_rows)
    finally:
        conn.close()
