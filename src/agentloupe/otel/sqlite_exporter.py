"""OpenTelemetry SpanExporter implementation storing spans and events in SQLite."""

from __future__ import annotations

import json
import logging
from pathlib import Path
import sqlite3
import threading
import time
from typing import Any, Sequence

from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.sdk.trace.export import SpanExporter, SpanExportResult
from opentelemetry.trace import format_span_id, format_trace_id

from agentloupe.analysis.baseline import record_span_metrics
from agentloupe.capture.rationale import extract_decision_rationale
from agentloupe.otel.semconv import (
    AGENTLOUPE_DECISION_CONFIDENCE,
    AGENTLOUPE_DECISION_REASON,
    AGENTLOUPE_DECISION_SELECTED_EDGE,
    AGENTLOUPE_NODE_NAME,
    AGENTLOUPE_RUN_ID,
    AGENTLOUPE_SESSION_ID,
    AGENTLOUPE_SESSION_LABEL,
)
from agentloupe.redaction.pipeline import (
    get_redaction_config,
    redact_attributes,
    redact_text,
)
from agentloupe.storage.db import (
    get_connection,
    get_db_path,
    init_db,
    link_session_run,
    upsert_session,
)

logger = logging.getLogger(__name__)


def _json_default(obj: Any) -> Any:
    """Fallback JSON serializer for non-standard attribute objects."""
    if hasattr(obj, "value"):
        return obj.value
    if hasattr(obj, "to_dict"):
        return obj.to_dict()
    if isinstance(obj, (set, frozenset, tuple)):
        return list(obj)
    if isinstance(obj, (bytes, bytearray)):
        return obj.decode("utf-8", errors="replace")
    return str(obj)


def _serialize_dict(d: Any) -> str:
    """Serialize a dictionary to a JSON string with safe defaults."""
    if not d:
        return "{}"
    if isinstance(d, dict):
        return json.dumps(d, ensure_ascii=False, default=_json_default)
    try:
        return json.dumps(dict(d), ensure_ascii=False, default=_json_default)
    except Exception:
        return json.dumps({"_raw": str(d)}, ensure_ascii=False)


class SQLiteSpanExporter(SpanExporter):
    """OpenTelemetry SpanExporter that persists spans and events into SQLite."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self.db_path = get_db_path(db_path)
        # Ensure schema tables and indexes are initialized
        init_db(self.db_path)
        self._lock = threading.Lock()
        self._conn = get_connection(self.db_path, check_same_thread=False)
        self._is_shutdown = False

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        """Export a batch of finished spans and their associated events to SQLite."""
        if self._is_shutdown:
            logger.warning("Attempted to export spans after SQLiteSpanExporter has been shut down.")
            return SpanExportResult.FAILURE

        if not spans:
            return SpanExportResult.SUCCESS

        redaction_cfg = get_redaction_config(db_path=self._conn)

        span_rows = []
        event_rows = []
        rationale_rows = []
        session_links: dict[tuple[str, str], tuple[str | None, int]] = {}

        for span in spans:
            ctx = span.get_span_context()
            trace_id_str = format_trace_id(ctx.trace_id)
            span_id_str = format_span_id(ctx.span_id)

            parent_span_id_str = (
                format_span_id(span.parent.span_id)
                if span.parent is not None and span.parent.is_valid
                else None
            )

            kind_str = span.kind.name if hasattr(span.kind, "name") else str(span.kind)
            status_code_str = (
                span.status.status_code.name
                if hasattr(span.status.status_code, "name")
                else str(span.status.status_code)
            )

            raw_attrs = span.attributes or {}
            if redaction_cfg.enabled:
                attrs = redact_attributes(dict(raw_attrs), config=redaction_cfg)
                res_attrs = (
                    redact_attributes(dict(span.resource.attributes), config=redaction_cfg)
                    if span.resource and span.resource.attributes
                    else {}
                )
                resource_json = _serialize_dict(res_attrs)
                status_desc = (
                    redact_text(span.status.description, config=redaction_cfg)
                    if span.status.description
                    else None
                )
            else:
                attrs = raw_attrs
                resource_json = (
                    _serialize_dict(span.resource.attributes)
                    if span.resource and span.resource.attributes
                    else "{}"
                )
                status_desc = span.status.description

            attributes_json = _serialize_dict(attrs)

            span_rows.append((
                trace_id_str,
                span_id_str,
                parent_span_id_str,
                span.name,
                kind_str,
                span.start_time,
                span.end_time,
                status_code_str,
                status_desc,
                resource_json,
                attributes_json,
            ))

            for event in span.events:
                ev_attrs = event.attributes or {}
                if redaction_cfg.enabled:
                    ev_attrs = redact_attributes(dict(ev_attrs), config=redaction_cfg)
                ev_attrs_json = _serialize_dict(ev_attrs)
                event_rows.append((
                    span_id_str,
                    event.name,
                    event.timestamp,
                    ev_attrs_json,
                ))

            # Inspect span attributes for decision rationale (using redacted attrs if enabled)
            reason = attrs.get(AGENTLOUPE_DECISION_REASON)
            selected_edge = attrs.get(AGENTLOUPE_DECISION_SELECTED_EDGE)
            confidence = attrs.get(AGENTLOUPE_DECISION_CONFIDENCE)

            # Fallback extraction from final_result or agentloupe.output if direct attributes not found
            if reason is None and selected_edge is None and confidence is None:
                if "final_result" in attrs:
                    r = extract_decision_rationale(attrs["final_result"])
                    if r.has_rationale:
                        reason, selected_edge, confidence = r.reason, r.selected_edge, r.confidence
                elif "agentloupe.output" in attrs:
                    r = extract_decision_rationale(attrs["agentloupe.output"])
                    if r.has_rationale:
                        reason, selected_edge, confidence = r.reason, r.selected_edge, r.confidence

            if reason is not None or selected_edge is not None or confidence is not None:
                resolved_run_id = (
                    attrs.get(AGENTLOUPE_RUN_ID)
                    or trace_id_str
                )
                node_name = (
                    attrs.get(AGENTLOUPE_NODE_NAME)
                    or attrs.get("gen_ai.agent.name")
                    or span.name
                )
                conf_val = float(confidence) if confidence is not None else None
                created_at = (
                    int(span.start_time // 1_000_000)
                    if span.start_time
                    else int(time.time() * 1000)
                )
                rationale_rows.append((
                    span_id_str,
                    str(resolved_run_id),
                    str(node_name) if node_name is not None else None,
                    str(selected_edge) if selected_edge is not None else None,
                    str(reason) if reason is not None else None,
                    conf_val,
                    created_at,
                ))

            # Detect session grouping metadata
            session_id = (
                attrs.get(AGENTLOUPE_SESSION_ID)
                or attrs.get("agentloupe.session.id")
                or attrs.get("session_id")
                or attrs.get("agentloupe.thread_id")
                or attrs.get("thread_id")
            )
            if session_id:
                sess_label = attrs.get(AGENTLOUPE_SESSION_LABEL) or attrs.get("agentloupe.session.label")
                r_id = attrs.get(AGENTLOUPE_RUN_ID) or trace_id_str
                c_at = int(span.start_time // 1_000_000) if span.start_time else int(time.time() * 1000)
                session_links[(str(session_id), str(r_id))] = (
                    str(sess_label) if sess_label is not None else None,
                    c_at,
                )


        try:
            with self._lock:
                if self._is_shutdown:
                    return SpanExportResult.FAILURE
                with self._conn:
                    self._conn.executemany(
                        """
                        INSERT OR REPLACE INTO spans (
                            trace_id, span_id, parent_span_id, name, kind,
                            start_time, end_time, status, status_message,
                            resource_json, attributes_json
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        span_rows,
                    )

                    if event_rows:
                        self._conn.executemany(
                            """
                            INSERT INTO span_events (
                                span_id, name, timestamp, attributes_json
                            ) VALUES (?, ?, ?, ?)
                            """,
                            event_rows,
                        )

                    if rationale_rows:
                        self._conn.executemany(
                            """
                            INSERT OR REPLACE INTO decision_rationale (
                                span_id, run_id, node_name, selected_edge, reason, confidence, created_at
                            ) VALUES (?, ?, ?, ?, ?, ?, ?)
                            """,
                            rationale_rows,
                        )

                    for (sess_id, r_id), (lbl, c_at) in session_links.items():
                        try:
                            upsert_session(sess_id, label=lbl, created_at=c_at, updated_at=c_at, db_path=self._conn)
                            link_session_run(sess_id, r_id, created_at=c_at, db_path=self._conn)
                        except Exception as exc:
                            logger.debug("Error linking session %s to run %s: %s", sess_id, r_id, exc)


                    from agentloupe.analysis.anomaly import (
                        evaluate_run_anomalies,
                        evaluate_span_anomalies,
                    )

                    for span in spans:
                        try:
                            evaluate_span_anomalies(span, db_path=self._conn)
                        except Exception as exc:
                            logger.debug("Error evaluating span anomalies: %s", exc)

                        try:
                            record_span_metrics(span, db_path=self._conn)
                        except Exception as exc:
                            logger.debug("Error recording baseline metrics for span: %s", exc)

                    # Evaluate runaway loop anomalies for unique run_ids
                    run_ids: set[str] = set()
                    for span in spans:
                        attrs = span.attributes or {}
                        r_id = attrs.get(AGENTLOUPE_RUN_ID)
                        if not r_id and hasattr(span, "context") and span.context:
                            r_id = f"{span.context.trace_id:032x}"
                        if r_id:
                            run_ids.add(str(r_id))

                    for r_id in run_ids:
                        try:
                            evaluate_run_anomalies(r_id, db_path=self._conn)
                        except Exception as exc:
                            logger.debug("Error evaluating run anomalies for run %s: %s", r_id, exc)

                    # Automatically index spans into full-text search index (Phase v0.6.3)
                    try:
                        from agentloupe.search.indexer import index_spans
                        index_spans(spans, db_path=self._conn)
                    except Exception as exc:
                        logger.debug("Error indexing spans for search: %s", exc)

            return SpanExportResult.SUCCESS
        except sqlite3.Error as exc:
            logger.exception("SQLite error exporting spans: %s", exc)
            return SpanExportResult.FAILURE
        except Exception as exc:
            logger.exception("Unexpected error exporting spans: %s", exc)
            return SpanExportResult.FAILURE

    def shutdown(self) -> None:
        """Close the database connection and mark exporter as shut down."""
        with self._lock:
            if not self._is_shutdown:
                self._is_shutdown = True
                try:
                    self._conn.close()
                except Exception:
                    pass

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        """Force flush is a no-op since writes commit synchronously inside export()."""
        return True
