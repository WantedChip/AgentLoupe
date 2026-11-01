"""AgentLoupe Run Forking Engine for LangGraph (Phase v0.3.6).

Enables state-level branching and run forking from any captured checkpoint.
For live graph sessions, clones the checkpointer thread and allows live continuation.
For cold/historical runs, clones execution history (spans and checkpoints) up to the
specified checkpoint into a new run_id, establishing clean ancestry lineage for
subsequent execution, diffing, and replay.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
from pathlib import Path
from typing import Any
import uuid

from pydantic import BaseModel, ConfigDict, Field

from agentloupe.integrations.langgraph import register_thread_run
from agentloupe.replay.breakpoints import get_session, register_session
from agentloupe.replay.export import build_run_bundle
from agentloupe.storage.db import get_connection, init_db, insert_checkpoint

logger = logging.getLogger(__name__)


def _json_default(obj: Any) -> Any:
    """Safe JSON fallback serializer."""
    if hasattr(obj, "model_dump") and callable(obj.model_dump):
        try:
            return obj.model_dump()
        except Exception:
            pass
    if hasattr(obj, "dict") and callable(obj.dict):
        try:
            return obj.dict()
        except Exception:
            pass
    if hasattr(obj, "to_dict") and callable(obj.to_dict):
        try:
            return obj.to_dict()
        except Exception:
            pass
    if hasattr(obj, "value"):
        return obj.value
    if isinstance(obj, (set, frozenset, tuple)):
        return list(obj)
    if isinstance(obj, (bytes, bytearray)):
        return obj.decode("utf-8", errors="replace")
    return str(obj)


class ForkResult(BaseModel):
    """Result of a checkpoint run fork operation."""

    model_config = ConfigDict(extra="ignore")

    parent_run_id: str = Field(description="Originating parent run ID")
    new_run_id: str = Field(description="Newly created child run ID")
    checkpoint_id: str = Field(description="Target checkpoint ID forked from")
    spans_copied: int = Field(description="Number of telemetry spans copied into new run")
    checkpoints_copied: int = Field(
        description="Number of state checkpoints copied into new run"
    )
    has_state_modification: bool = Field(
        description="Whether checkpoint state was modified during fork"
    )
    forked_at: str = Field(description="ISO 8601 timestamp of fork execution")
    new_thread_id: str | None = Field(
        default=None, description="LangGraph thread ID mapped to new run"
    )


def fork_run(
    parent_run_id: str,
    checkpoint_id: str,
    modified_state: dict[str, Any] | None = None,
    new_run_id: str | None = None,
    db_path: str | Path | None = None,
) -> ForkResult:
    """Fork a new execution run from a specified checkpoint in parent_run_id.

    Copies all spans and checkpoints from the parent run up to the specified
    checkpoint_id into a new run_id. If modified_state is provided, updates the
    target checkpoint's state_blob and records lineage metadata. If a live active
    session exists for the parent run, clones the graph checkpointer thread and
    registers a new active session ready for live continuation.

    Args:
        parent_run_id: Source run ID to fork from.
        checkpoint_id: Target checkpoint ID to branch from.
        modified_state: Optional dictionary of modified state values to inject.
        new_run_id: Optional explicit run ID for the child run.
        db_path: Optional custom path to SQLite database.

    Returns:
        ForkResult describing the forked run and copied artifacts.

    Raises:
        ValueError: If parent run or checkpoint is not found.
    """
    init_db(db_path)

    # 1. Load parent bundle
    bundle = build_run_bundle(parent_run_id, db_path=db_path)
    if not bundle.spans and not bundle.checkpoints:
        raise ValueError(f"Parent run '{parent_run_id}' not found or contains no telemetry data")

    # 2. Locate checkpoint in parent checkpoints
    sorted_checkpoints = sorted(
        bundle.checkpoints,
        key=lambda c: (c.superstep_index, c.created_at, c.checkpoint_id),
    )
    target_idx = None
    for idx, cp in enumerate(sorted_checkpoints):
        if cp.checkpoint_id == checkpoint_id:
            target_idx = idx
            break

    if target_idx is None:
        raise ValueError(
            f"Checkpoint '{checkpoint_id}' not found in run '{parent_run_id}' "
            f"({len(sorted_checkpoints)} available checkpoints)"
        )

    target_checkpoint = sorted_checkpoints[target_idx]
    checkpoints_to_copy = sorted_checkpoints[: target_idx + 1]

    # 3. Generate new run_id and thread_id
    if not new_run_id:
        new_run_id = f"fork_{uuid.uuid4().hex[:12]}"
    clean_new_run_id = str(new_run_id).strip()

    parent_thread_id = target_checkpoint.thread_id or parent_run_id
    new_thread_id = f"{parent_thread_id}_fork_{clean_new_run_id[:8]}"

    # Register thread <-> run mapping
    register_thread_run(new_thread_id, clean_new_run_id)

    # 4. Copy checkpoints into SQLite
    merged_state: Any = None
    for cp in checkpoints_to_copy:
        cp_data = cp.model_dump()
        cp_data["run_id"] = clean_new_run_id
        cp_data["thread_id"] = new_thread_id

        if cp.checkpoint_id == checkpoint_id:
            # Fork point checkpoint
            if modified_state is not None:
                current_st = cp.state
                if isinstance(current_st, dict) and isinstance(modified_state, dict):
                    merged_state = {**current_st, **modified_state}
                else:
                    merged_state = modified_state
                cp_data["state_blob"] = json.dumps(merged_state, default=_json_default)

            meta = dict(cp.metadata if isinstance(cp.metadata, dict) else {})
            meta["agentloupe.forked_from_run_id"] = parent_run_id
            meta["agentloupe.forked_from_checkpoint_id"] = checkpoint_id
            if modified_state is not None:
                meta["agentloupe.state_modified"] = True
            cp_data["metadata_json"] = json.dumps(meta, default=_json_default)
        else:
            cp_data["state_blob"] = (
                cp.state_blob
                if isinstance(cp.state_blob, str)
                else json.dumps(cp.state_blob, default=_json_default)
            )
            cp_data["metadata_json"] = (
                cp.metadata_json
                if isinstance(cp.metadata_json, str)
                else json.dumps(cp.metadata, default=_json_default)
            )

        insert_checkpoint(cp_data, db_path=db_path)

    # 5. Determine spans to copy up to fork point
    spans_to_copy = []
    if bundle.spans:
        from agentloupe.diff.engine import extract_execution_steps

        steps = extract_execution_steps(bundle)
        target_step_idx = None
        for s_idx, st in enumerate(steps):
            if st.checkpoint_id == checkpoint_id:
                target_step_idx = s_idx
                break

        if target_step_idx is not None:
            included_steps = steps[: target_step_idx + 1]
            included_span_ids = {st.span_id for st in included_steps if st.span_id}

            # Find all spans that are node spans or descendants of included steps
            candidate_ids = set(included_span_ids)
            for s in bundle.spans:
                if s.parent_span_id in candidate_ids:
                    candidate_ids.add(s.span_id)

            # Include root span
            for s in bundle.spans:
                if s.parent_span_id is None or s.name in ("LangGraph", "invoke"):
                    candidate_ids.add(s.span_id)

            spans_to_copy = [s for s in bundle.spans if s.span_id in candidate_ids]
        else:
            # Fallback by created_at timestamp
            cutoff_time = target_checkpoint.created_at
            spans_to_copy = [
                s
                for s in bundle.spans
                if s.start_time <= (cutoff_time * 1_000_000 if s.start_time > 1_000_000_000_000_000 else cutoff_time)
                or s.parent_span_id is None
            ]

        # Chronological sort
        spans_to_copy.sort(key=lambda s: (s.start_time, s.span_id))

    # 6. Insert copied spans into SQLite with unique span IDs
    span_id_map: dict[str, str] = {}
    for s in spans_to_copy:
        span_id_map[s.span_id] = f"fork_{clean_new_run_id[:8]}_{s.span_id}"

    trace_id_map: dict[str, str] = {}
    for s in spans_to_copy:
        trace_id_map[s.trace_id] = f"fork_{clean_new_run_id[:8]}_{s.trace_id[:16]}"

    conn = get_connection(db_path)
    try:
        cursor = conn.cursor()
        for s in spans_to_copy:
            new_span_id = span_id_map[s.span_id]
            new_parent_id = span_id_map.get(
                s.parent_span_id, s.parent_span_id if s.parent_span_id is None else None
            )
            new_trace_id = trace_id_map.get(s.trace_id, s.trace_id)

            new_attrs = dict(s.attributes if isinstance(s.attributes, dict) else {})
            new_attrs["agentloupe.run_id"] = clean_new_run_id
            new_attrs["agentloupe.thread_id"] = new_thread_id
            new_attrs["agentloupe.forked_from_run_id"] = parent_run_id
            new_attrs["agentloupe.forked_from_checkpoint_id"] = checkpoint_id
            new_attrs["agentloupe.source"] = "forked"

            if (
                modified_state is not None
                and (s.attributes.get("agentloupe.checkpoint_id") == checkpoint_id or s == spans_to_copy[-1])
            ):
                new_attrs["agentloupe.state_modified"] = True
                if merged_state is not None:
                    new_attrs["agentloupe.output"] = json.dumps(merged_state, default=_json_default)

            cursor.execute(
                """
                INSERT OR REPLACE INTO spans (
                    trace_id, span_id, parent_span_id, name, kind,
                    start_time, end_time, status, status_message,
                    resource_json, attributes_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    new_trace_id,
                    new_span_id,
                    new_parent_id,
                    s.name,
                    s.kind,
                    s.start_time,
                    s.end_time,
                    s.status,
                    s.status_message,
                    json.dumps(s.resource, default=_json_default),
                    json.dumps(new_attrs, default=_json_default),
                ),
            )

            # Copy span events
            if s.events:
                for ev in s.events:
                    cursor.execute(
                        """
                        INSERT INTO span_events (span_id, name, timestamp, attributes_json)
                        VALUES (?, ?, ?, ?);
                        """,
                        (
                            new_span_id,
                            ev.name,
                            ev.timestamp,
                            json.dumps(ev.attributes, default=_json_default),
                        ),
                    )

        conn.commit()
    finally:
        conn.close()

    # 7. Live active session cloning (if parent session is active)
    parent_session = get_session(parent_run_id) or get_session(parent_thread_id)
    if parent_session is not None:
        graph = parent_session.graph
        checkpointer = getattr(graph, "checkpointer", None)
        if checkpointer is not None and hasattr(checkpointer, "copy_thread"):
            try:
                checkpointer.copy_thread(
                    parent_session.thread_id,
                    new_thread_id,
                    checkpoint_id=checkpoint_id,
                )
            except Exception as exc:
                logger.warning("Checkpointer thread copy encountered issue: %s", exc)

        # Update state on the cloned thread if modified
        new_config = {
            "configurable": {
                "thread_id": new_thread_id,
                "checkpoint_id": checkpoint_id,
                "checkpoint_ns": target_checkpoint.checkpoint_ns or "",
            }
        }
        if modified_state is not None and hasattr(graph, "update_state"):
            try:
                graph.update_state(new_config, modified_state)
            except Exception as exc:
                logger.warning("Failed to update graph state on cloned thread: %s", exc)

        # Register new active session
        register_session(
            run_id=clean_new_run_id,
            graph=graph,
            config={
                "configurable": {
                    "thread_id": new_thread_id,
                    "checkpoint_ns": target_checkpoint.checkpoint_ns or "",
                }
            },
            thread_id=new_thread_id,
            status="paused",
            metadata={
                "forked_from_run_id": parent_run_id,
                "forked_from_checkpoint_id": checkpoint_id,
                "has_state_modification": modified_state is not None,
            },
        )

    now_iso = datetime.now(timezone.utc).isoformat()
    return ForkResult(
        parent_run_id=parent_run_id,
        new_run_id=clean_new_run_id,
        checkpoint_id=checkpoint_id,
        spans_copied=len(spans_to_copy),
        checkpoints_copied=len(checkpoints_to_copy),
        has_state_modification=modified_state is not None,
        forked_at=now_iso,
        new_thread_id=new_thread_id,
    )
