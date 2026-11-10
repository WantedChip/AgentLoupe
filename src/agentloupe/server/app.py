"""FastAPI application for AgentLoupe local OTLP/HTTP ingestion and health."""

from __future__ import annotations

import asyncio
import base64
from contextlib import asynccontextmanager
import gzip
import json
import logging
import os
from pathlib import Path
import sqlite3
import sys
import time
from typing import Any, AsyncGenerator

from fastapi import FastAPI, HTTPException, Query, Request, Response, WebSocket, WebSocketDisconnect, status
from google.protobuf import json_format
from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import (
    ExportTraceServiceRequest,
    ExportTraceServiceResponse,
)
from opentelemetry.proto.common.v1.common_pb2 import AnyValue
from opentelemetry.proto.trace.v1.trace_pb2 import Span, Status
from pydantic import BaseModel, Field
from starlette.staticfiles import StaticFiles

from agentloupe._version import __version__
from agentloupe.models.playground import (
    PlaygroundCompletion,
    PlaygroundMessage,
    PlaygroundRequest,
    PlaygroundResponse,
    PlaygroundUsage,
)


class JudgeEvaluationRequest(BaseModel):
    """Payload for on-demand LLM-as-Judge scoring requests."""

    judge_name: str | None = None
    rubric: str | None = None
    model: str | None = None

from agentloupe.analysis.baseline import record_span_metrics
from agentloupe.capture.rationale import extract_decision_rationale
from agentloupe.otel.semconv import (
    AGENTLOUPE_DECISION_CONFIDENCE,
    AGENTLOUPE_DECISION_REASON,
    AGENTLOUPE_DECISION_SELECTED_EDGE,
    AGENTLOUPE_NODE_NAME,
    AGENTLOUPE_RUN_ID,
)
from agentloupe.server.ws import (
    ConnectionManager,
    get_recent_spans,
    make_backlog_event,
    make_hello_event,
    make_span_event,
)
from agentloupe.storage.db import get_connection, get_db_path, init_db

logger = logging.getLogger(__name__)

DEFAULT_IDLE_TIMEOUT = 1800.0  # 30 minutes in seconds
MAX_PAYLOAD_SIZE = 64 * 1024  # 64 KB truncation guard per field
ENV_IDLE_TIMEOUT = "AGENTLOUPE_SERVER_IDLE_TIMEOUT"
ENV_CAPTURE_PAYLOADS = "AGENTLOUPE_CAPTURE_PAYLOADS"

KIND_MAP: dict[int, str] = {
    0: "UNSPECIFIED",
    1: "INTERNAL",
    2: "SERVER",
    3: "CLIENT",
    4: "PRODUCER",
    5: "CONSUMER",
}

STATUS_MAP: dict[int, str] = {
    0: "UNSET",
    1: "OK",
    2: "ERROR",
}


def _json_default(obj: Any) -> Any:
    """Safe fallback serializer for JSON blobs."""
    if hasattr(obj, "value"):
        return obj.value
    if hasattr(obj, "to_dict"):
        return obj.to_dict()
    if isinstance(obj, (set, frozenset, tuple)):
        return list(obj)
    if isinstance(obj, (bytes, bytearray)):
        return obj.decode("utf-8", errors="replace")
    return str(obj)


def truncate_payload(val: Any, max_len: int = MAX_PAYLOAD_SIZE) -> Any:
    """Apply 64 KB truncation guard to string values."""
    if isinstance(val, str):
        if len(val) > max_len:
            return val[:max_len] + "... [TRUNCATED]"
        return val
    if isinstance(val, dict):
        return {k: truncate_payload(v, max_len) for k, v in val.items()}
    if isinstance(val, list):
        return [truncate_payload(x, max_len) for x in val]
    return val


def parse_proto_any_value(val: AnyValue) -> Any:
    """Convert an OpenTelemetry AnyValue protobuf message to a Python value."""
    field = val.WhichOneof("value")
    if field is None:
        return None
    if field == "string_value":
        return truncate_payload(val.string_value)
    if field == "bool_value":
        return val.bool_value
    if field == "int_value":
        return val.int_value
    if field == "double_value":
        return val.double_value
    if field == "bytes_value":
        return val.bytes_value.hex()
    if field == "array_value":
        return [parse_proto_any_value(item) for item in val.array_value.values]
    if field == "kvlist_value":
        return {item.key: parse_proto_any_value(item.value) for item in val.kvlist_value.values}
    return str(getattr(val, field))


def parse_otlp_json_value(val: Any) -> Any:
    """Extract a native Python value from standard OTLP JSON value objects or primitives."""
    if isinstance(val, dict):
        for k in ("stringValue", "string_value"):
            if k in val:
                return truncate_payload(val[k])
        for k in ("intValue", "int_value"):
            if k in val:
                try:
                    return int(val[k])
                except (ValueError, TypeError):
                    return val[k]
        for k in ("doubleValue", "double_value"):
            if k in val:
                return float(val[k])
        for k in ("boolValue", "bool_value"):
            if k in val:
                return bool(val[k])
        for k in ("bytesValue", "bytes_value"):
            if k in val:
                return str(val[k])
        for k in ("arrayValue", "array_value"):
            if k in val:
                return [parse_otlp_json_value(x) for x in val[k].get("values", [])]
        for k in ("kvlistValue", "kvlist_value"):
            if k in val:
                return {
                    item.get("key", ""): parse_otlp_json_value(item.get("value"))
                    for item in val[k].get("values", [])
                }
        return {k: parse_otlp_json_value(v) for k, v in val.items()}
    if isinstance(val, list):
        return [parse_otlp_json_value(x) for x in val]
    if isinstance(val, str):
        return truncate_payload(val)
    return val


def parse_otlp_json_attributes(attrs: Any) -> dict[str, Any]:
    """Parse OTLP attributes list of KeyValue dicts or direct dictionary."""
    if not attrs:
        return {}
    if isinstance(attrs, dict):
        return {k: parse_otlp_json_value(v) for k, v in attrs.items()}
    if isinstance(attrs, list):
        res: dict[str, Any] = {}
        for item in attrs:
            if isinstance(item, dict) and "key" in item:
                res[item["key"]] = parse_otlp_json_value(item.get("value"))
        return res
    return {}


def normalize_id(val: str | bytes | None, expected_bytes: int) -> str | None:
    """Normalize trace_id (16 bytes) and span_id (8 bytes) to lowercase hex strings."""
    if not val:
        return None
    if isinstance(val, bytes):
        return val.hex().lower()
    if isinstance(val, str):
        val = val.strip()
        expected_hex_len = expected_bytes * 2
        if len(val) == expected_hex_len:
            try:
                int(val, 16)
                return val.lower()
            except ValueError:
                pass
        # Try base64 decoding (standard protobuf JSON mapping)
        try:
            decoded = base64.b64decode(val)
            if len(decoded) == expected_bytes:
                return decoded.hex().lower()
        except Exception:
            pass
        return val.lower()
    return str(val).lower()


def parse_kind(val: Any) -> str:
    """Normalize span kind to uppercase string (e.g. INTERNAL, SERVER, etc.)."""
    if isinstance(val, int):
        return KIND_MAP.get(val, "INTERNAL")
    if isinstance(val, str):
        cleaned = val.upper().replace("SPAN_KIND_", "").replace("SPANKIND.", "").strip()
        return cleaned if cleaned else "INTERNAL"
    return "INTERNAL"


def parse_status(status_obj: Any) -> tuple[str, str | None]:
    """Normalize status object to (status_code_str, status_message)."""
    if not isinstance(status_obj, dict):
        return "UNSET", None
    code_raw = status_obj.get("code") or status_obj.get("status_code", 0)
    msg = status_obj.get("message") or status_obj.get("description")
    if isinstance(code_raw, int):
        status_str = STATUS_MAP.get(code_raw, "UNSET")
    elif isinstance(code_raw, str):
        status_str = code_raw.upper().replace("STATUS_CODE_", "").strip()
    else:
        status_str = "UNSET"
    return status_str or "UNSET", msg or None


def save_span_rows(
    db_path: str | Path | None,
    span_rows: list[tuple[Any, ...]],
    event_rows: list[tuple[Any, ...]],
) -> None:
    """Persist span and event rows into SQLite with WAL mode."""
    if not span_rows:
        return

    from agentloupe.analysis.anomaly import (
        evaluate_run_anomalies,
        evaluate_span_anomalies,
    )
    from agentloupe.redaction.pipeline import (
        get_redaction_config,
        redact_attributes,
        redact_text,
    )

    redaction_cfg = get_redaction_config(db_path=db_path)
    if redaction_cfg.enabled:
        new_span_rows = []
        for r in span_rows:
            trace_id_str, span_id_str, parent_id_str, name, kind_str, start_nano, end_nano, status_str, status_msg, res_json, attrs_json = r
            try:
                attrs = json.loads(attrs_json) if attrs_json else {}
                redacted_attrs = redact_attributes(attrs, config=redaction_cfg)
                attrs_json = json.dumps(redacted_attrs, ensure_ascii=False, default=_json_default)
            except Exception:
                attrs_json = redact_text(attrs_json, config=redaction_cfg)

            try:
                res = json.loads(res_json) if res_json else {}
                redacted_res = redact_attributes(res, config=redaction_cfg)
                res_json = json.dumps(redacted_res, ensure_ascii=False, default=_json_default)
            except Exception:
                res_json = redact_text(res_json, config=redaction_cfg)

            if status_msg:
                status_msg = redact_text(status_msg, config=redaction_cfg)

            new_span_rows.append((
                trace_id_str, span_id_str, parent_id_str, name, kind_str,
                start_nano, end_nano, status_str, status_msg, res_json, attrs_json,
            ))
        span_rows[:] = new_span_rows

        new_event_rows = []
        for ev in event_rows:
            span_id_str, ev_name, ev_ts, ev_attrs_json = ev
            try:
                ev_attrs = json.loads(ev_attrs_json) if ev_attrs_json else {}
                redacted_ev_attrs = redact_attributes(ev_attrs, config=redaction_cfg)
                ev_attrs_json = json.dumps(redacted_ev_attrs, ensure_ascii=False, default=_json_default)
            except Exception:
                ev_attrs_json = redact_text(ev_attrs_json, config=redaction_cfg)
            new_event_rows.append((
                span_id_str, ev_name, ev_ts, ev_attrs_json,
            ))
        event_rows[:] = new_event_rows

    rationale_rows: list[tuple[Any, ...]] = []
    session_links: dict[tuple[str, str], tuple[str | None, int]] = {}
    for r in span_rows:
        trace_id_str, span_id_str, parent_id_str, name, kind_str, start_nano, end_nano, status_str, status_msg, res_json, attrs_json = r
        try:
            attrs = json.loads(attrs_json) if attrs_json else {}
        except Exception:
            attrs = {}

        # Detect session metadata
        session_id = (
            attrs.get("agentloupe.session_id")
            or attrs.get("agentloupe.session.id")
            or attrs.get("session_id")
            or attrs.get("agentloupe.thread_id")
            or attrs.get("thread_id")
        )
        if session_id:
            sess_label = attrs.get("agentloupe.session.label")
            r_id = attrs.get(AGENTLOUPE_RUN_ID) or trace_id_str
            c_at = int(start_nano // 1_000_000) if start_nano else int(time.time() * 1000)
            session_links[(str(session_id), str(r_id))] = (
                str(sess_label) if sess_label is not None else None,
                c_at,
            )

        reason = attrs.get(AGENTLOUPE_DECISION_REASON)
        selected_edge = attrs.get(AGENTLOUPE_DECISION_SELECTED_EDGE)
        confidence = attrs.get(AGENTLOUPE_DECISION_CONFIDENCE)

        if reason is None and selected_edge is None and confidence is None:
            if "final_result" in attrs:
                res = extract_decision_rationale(attrs["final_result"])
                if res.has_rationale:
                    reason, selected_edge, confidence = res.reason, res.selected_edge, res.confidence
            elif "agentloupe.output" in attrs:
                res = extract_decision_rationale(attrs["agentloupe.output"])
                if res.has_rationale:
                    reason, selected_edge, confidence = res.reason, res.selected_edge, res.confidence

        if reason is not None or selected_edge is not None or confidence is not None:
            resolved_run_id = attrs.get(AGENTLOUPE_RUN_ID) or trace_id_str
            node_name = attrs.get(AGENTLOUPE_NODE_NAME) or attrs.get("gen_ai.agent.name") or name
            conf_val = float(confidence) if confidence is not None else None
            created_at = int(start_nano // 1_000_000) if start_nano else int(time.time() * 1000)
            rationale_rows.append((
                span_id_str,
                str(resolved_run_id),
                str(node_name) if node_name is not None else None,
                str(selected_edge) if selected_edge is not None else None,
                str(reason) if reason is not None else None,
                conf_val,
                created_at,
            ))

    conn = get_connection(db_path, check_same_thread=False)
    try:
        with conn:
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
            if event_rows:
                conn.executemany(
                    """
                    INSERT INTO span_events (
                        span_id, name, timestamp, attributes_json
                    ) VALUES (?, ?, ?, ?)
                    """,
                    event_rows,
                )
            if rationale_rows:
                conn.executemany(
                    """
                    INSERT OR REPLACE INTO decision_rationale (
                        span_id, run_id, node_name, selected_edge, reason, confidence, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    rationale_rows,
                )
            if session_links:
                from agentloupe.storage.db import link_session_run, upsert_session
                for (sess_id, r_id), (lbl, c_at) in session_links.items():
                    try:
                        upsert_session(sess_id, label=lbl, created_at=c_at, updated_at=c_at, db_path=conn)
                        link_session_run(sess_id, r_id, created_at=c_at, db_path=conn)
                    except Exception as exc:
                        logger.debug("Failed to link session %s to run %s: %s", sess_id, r_id, exc)

            for r in span_rows:
                try:
                    evaluate_span_anomalies(r, db_path=conn)
                except Exception as exc:
                    logger.debug("Failed to evaluate span anomalies for row: %s", exc)
                try:
                    record_span_metrics(r, db_path=conn)
                except Exception as exc:
                    logger.debug("Failed to record baseline metrics for span row: %s", exc)

            # Evaluate runaway loops for affected run_ids
            affected_runs: set[str] = set()
            for r in span_rows:
                trace_id_str = str(r[0]) if len(r) > 0 and r[0] else ""
                attrs_json = r[10] if len(r) > 10 else "{}"
                try:
                    attrs = json.loads(attrs_json) if isinstance(attrs_json, str) else attrs_json
                except Exception:
                    attrs = {}
                r_id = attrs.get(AGENTLOUPE_RUN_ID) or trace_id_str
                if r_id:
                    affected_runs.add(str(r_id))

            for r_id in affected_runs:
                try:
                    evaluate_run_anomalies(r_id, db_path=conn)
                except Exception as exc:
                    logger.debug("Failed to evaluate run anomalies for %s: %s", r_id, exc)

            # Automatically index span rows into full-text search index (Phase v0.6.3)
            try:
                from agentloupe.search.indexer import index_span_rows
                index_span_rows(span_rows, event_rows, db_path=conn)
            except Exception as exc:
                logger.debug("Failed to index span rows for search: %s", exc)

    finally:
        conn.close()


class ForkRunPayload(BaseModel):
    checkpoint_id: str
    modified_state: dict[str, Any] | None = None
    new_run_id: str | None = None


class BreakpointPayload(BaseModel):
    node_name: str | None = None
    action: str | None = "set"
    enabled: bool | None = None


class ResumeRunPayload(BaseModel):
    resume_value: Any | None = None
    modified_state: dict[str, Any] | None = None


class SettingsPayload(BaseModel):
    redaction_enabled: bool | None = None
    enabled: bool | None = None
    categories: dict[str, bool] | None = None


class ServerState:
    """State tracking for AgentLoupe local server."""

    def __init__(
        self,
        db_path: str | Path | None = None,
        idle_timeout: float | None = None,
        lock_file: Path | None = None,
    ) -> None:
        self.db_path = get_db_path(db_path)
        if idle_timeout is not None:
            self.idle_timeout = float(idle_timeout)
        else:
            env_timeout = os.environ.get(ENV_IDLE_TIMEOUT)
            self.idle_timeout = float(env_timeout) if env_timeout is not None else DEFAULT_IDLE_TIMEOUT

        self.start_time = time.time()
        self.last_activity = time.time()
        self.is_shutting_down = False
        self.lock_file = lock_file or (Path(self.db_path).parent / "server.lock")
        self._idle_task: asyncio.Task[None] | None = None
        self.connection_manager = ConnectionManager()

    def record_activity(self) -> None:
        """Update activity timestamp."""
        self.last_activity = time.time()
        self._update_lockfile_activity()

    def _update_lockfile_activity(self) -> None:
        """Optionally update last_activity timestamp in server.lock."""
        try:
            if self.lock_file and self.lock_file.exists():
                text = self.lock_file.read_text(encoding="utf-8")
                data = json.loads(text)
                if data.get("pid") == os.getpid():
                    data["last_activity"] = self.last_activity
                    self.lock_file.write_text(json.dumps(data), encoding="utf-8")
        except Exception:
            pass


def create_app(
    db_path: str | Path | None = None,
    idle_timeout: float | None = None,
    lock_file: Path | None = None,
) -> FastAPI:
    """Application factory for AgentLoupe FastAPI server."""
    state = ServerState(
        db_path=db_path,
        idle_timeout=idle_timeout,
        lock_file=lock_file,
    )

    @asynccontextmanager
    async def lifespan(app_instance: FastAPI) -> AsyncGenerator[None, None]:
        # Initialize SQLite database schema
        init_db(state.db_path)
        logger.info(
            "AgentLoupe server started (PID: %d, DB: %s, idle_timeout: %.1fs)",
            os.getpid(),
            state.db_path,
            state.idle_timeout,
        )

        async def _idle_check_loop() -> None:
            """Background watcher checking for inactivity timeout."""
            while not state.is_shutting_down:
                await asyncio.sleep(min(2.0, max(0.2, state.idle_timeout / 5 if state.idle_timeout > 0 else 2.0)))
                # If there are active WebSocket connections, keep server alive
                if state.connection_manager.active_count() > 0:
                    state.record_activity()
                    continue

                if state.idle_timeout > 0:
                    idle_sec = time.time() - state.last_activity
                    if idle_sec >= state.idle_timeout:
                        logger.info(
                            "AgentLoupe server idle for %.1fs (>= timeout %.1fs). Auto-shutting down.",
                            idle_sec,
                            state.idle_timeout,
                        )
                        state.is_shutting_down = True
                        if state.lock_file and state.lock_file.exists():
                            try:
                                text = state.lock_file.read_text(encoding="utf-8")
                                data = json.loads(text)
                                if data.get("pid") == os.getpid():
                                    state.lock_file.unlink(missing_ok=True)
                            except Exception:
                                pass
                        os._exit(0)

        if state.idle_timeout > 0:
            state._idle_task = asyncio.create_task(_idle_check_loop())

        try:
            yield
        finally:
            state.is_shutting_down = True
            if state._idle_task:
                state._idle_task.cancel()
            if state.lock_file and state.lock_file.exists():
                try:
                    text = state.lock_file.read_text(encoding="utf-8")
                    data = json.loads(text)
                    if data.get("pid") == os.getpid():
                        state.lock_file.unlink(missing_ok=True)
                except Exception:
                    pass

    app = FastAPI(
        title="AgentLoupe Local Server",
        version=__version__,
        lifespan=lifespan,
    )
    app.state.server_state = state

    @app.get("/health")
    @app.get("/api/health")
    async def health() -> dict[str, Any]:
        """Health check endpoint returning 200 with version and server status."""
        return {
            "status": "ok",
            "version": __version__,
            "pid": os.getpid(),
            "uptime_seconds": time.time() - state.start_time,
            "idle_timeout": state.idle_timeout,
            "last_activity": state.last_activity,
            "db_path": str(state.db_path),
        }

    @app.post("/shutdown")
    async def shutdown() -> dict[str, str]:
        """Administrative endpoint to trigger server shutdown."""
        state.is_shutting_down = True

        async def _delayed_exit() -> None:
            await asyncio.sleep(0.1)
            if state.lock_file and state.lock_file.exists():
                try:
                    text = state.lock_file.read_text(encoding="utf-8")
                    data = json.loads(text)
                    if data.get("pid") == os.getpid():
                        state.lock_file.unlink(missing_ok=True)
                except Exception:
                    pass
            os._exit(0)

        asyncio.create_task(_delayed_exit())
        return {"status": "shutting_down"}

    @app.websocket("/ws/stream")
    @app.websocket("/ws/traces")
    async def websocket_stream(websocket: WebSocket) -> None:
        """WebSocket live stream endpoint for AgentLoupe spans."""
        await state.connection_manager.connect(websocket)
        state.record_activity()
        try:
            # 1. Send handshake hello
            await websocket.send_json(make_hello_event(__version__))
            # 2. Send backlog of recent spans
            backlog = get_recent_spans(state.db_path, limit=200)
            await websocket.send_json(make_backlog_event(backlog))
            # 3. Message loop
            while True:
                data = await websocket.receive_text()
                state.record_activity()
                try:
                    msg = json.loads(data)
                    if msg.get("type") == "ping":
                        await websocket.send_json({"type": "pong"})
                except Exception:
                    pass
        except WebSocketDisconnect:
            pass
        except Exception as exc:
            logger.debug("WebSocket client disconnected: %s", exc)
        finally:
            await state.connection_manager.disconnect(websocket)

    @app.post("/v1/traces")
    async def ingest_traces(request: Request) -> Response:
        """OTLP/HTTP trace ingestion endpoint supporting Protobuf and JSON."""
        state.record_activity()

        content_type = request.headers.get("content-type", "").lower()
        content_encoding = request.headers.get("content-encoding", "").lower()

        raw_body = await request.body()
        if content_encoding == "gzip" or (len(raw_body) >= 2 and raw_body[:2] == b"\x1f\x8b"):
            try:
                raw_body = gzip.decompress(raw_body)
            except Exception as exc:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Failed to decompress gzip body: {exc}",
                )

        span_rows: list[tuple[Any, ...]] = []
        event_rows: list[tuple[Any, ...]] = []

        # Determine payload type
        is_proto = "application/x-protobuf" in content_type

        if is_proto:
            # Parse Protobuf binary
            try:
                proto_req = ExportTraceServiceRequest()
                proto_req.ParseFromString(raw_body)
            except Exception as exc:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid protobuf ExportTraceServiceRequest: {exc}",
                )

            for rs in proto_req.resource_spans:
                res_attrs = {
                    kv.key: parse_proto_any_value(kv.value)
                    for kv in rs.resource.attributes
                }
                res_json = json.dumps(res_attrs, ensure_ascii=False, default=_json_default)

                for ss in rs.scope_spans:
                    for sp in ss.spans:
                        trace_id_str = normalize_id(sp.trace_id, 16) or ""
                        span_id_str = normalize_id(sp.span_id, 8) or ""
                        parent_id_str = normalize_id(sp.parent_span_id, 8) if sp.parent_span_id else None

                        kind_str = (
                            Span.SpanKind.Name(sp.kind).replace("SPAN_KIND_", "")
                            if sp.kind
                            else "INTERNAL"
                        )

                        status_str = (
                            Status.StatusCode.Name(sp.status.code).replace("STATUS_CODE_", "")
                            if sp.status and sp.status.code
                            else "UNSET"
                        )
                        status_msg = sp.status.message if sp.status and sp.status.message else None

                        attrs = {
                            kv.key: parse_proto_any_value(kv.value)
                            for kv in sp.attributes
                        }
                        attrs_json = json.dumps(attrs, ensure_ascii=False, default=_json_default)

                        span_rows.append((
                            trace_id_str,
                            span_id_str,
                            parent_id_str,
                            sp.name,
                            kind_str,
                            sp.start_time_unix_nano,
                            sp.end_time_unix_nano or None,
                            status_str,
                            status_msg,
                            res_json,
                            attrs_json,
                        ))

                        for ev in sp.events:
                            ev_attrs = {
                                kv.key: parse_proto_any_value(kv.value)
                                for kv in ev.attributes
                            }
                            ev_attrs_json = json.dumps(ev_attrs, ensure_ascii=False, default=_json_default)
                            event_rows.append((
                                span_id_str,
                                ev.name,
                                ev.time_unix_nano,
                                ev_attrs_json,
                            ))

        else:
            # Parse JSON payload
            try:
                data = json.loads(raw_body.decode("utf-8")) if raw_body else {}
            except Exception as exc:
                # Fallback: maybe client sent protobuf without application/x-protobuf header
                try:
                    proto_req = ExportTraceServiceRequest()
                    proto_req.ParseFromString(raw_body)
                    is_proto = True
                except Exception:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"Could not parse payload as JSON or Protobuf: {exc}",
                    )

            if not is_proto:
                # Process OTLP JSON dictionary
                resource_spans = data.get("resourceSpans") or data.get("resource_spans")
                if resource_spans is None and "spans" in data:
                    # Allow a flat spans array for permissive ingestion
                    resource_spans = [{"scopeSpans": [{"spans": data["spans"]}]}]
                elif resource_spans is None:
                    resource_spans = []

                for rs in resource_spans:
                    res_raw = rs.get("resource", {})
                    res_attrs = parse_otlp_json_attributes(res_raw.get("attributes", []))
                    res_json = json.dumps(res_attrs, ensure_ascii=False, default=_json_default)

                    scope_spans = rs.get("scopeSpans") or rs.get("scope_spans") or []
                    for ss in scope_spans:
                        spans_list = ss.get("spans", [])
                        for sp in spans_list:
                            trace_id_str = normalize_id(sp.get("traceId") or sp.get("trace_id"), 16) or ""
                            span_id_str = normalize_id(sp.get("spanId") or sp.get("span_id"), 8) or ""
                            parent_raw = sp.get("parentSpanId") or sp.get("parent_span_id")
                            parent_id_str = normalize_id(parent_raw, 8) if parent_raw else None

                            name = sp.get("name", "unnamed_span")
                            kind_str = parse_kind(sp.get("kind", 1))

                            start_nano = int(sp.get("startTimeUnixNano") or sp.get("start_time_unix_nano") or sp.get("start_time") or 0)
                            end_nano_raw = sp.get("endTimeUnixNano") or sp.get("end_time_unix_nano") or sp.get("end_time")
                            end_nano = int(end_nano_raw) if end_nano_raw else None

                            status_str, status_msg = parse_status(sp.get("status", {}))

                            attrs = parse_otlp_json_attributes(sp.get("attributes", []))
                            attrs_json = json.dumps(attrs, ensure_ascii=False, default=_json_default)

                            span_rows.append((
                                trace_id_str,
                                span_id_str,
                                parent_id_str,
                                name,
                                kind_str,
                                start_nano,
                                end_nano,
                                status_str,
                                status_msg,
                                res_json,
                                attrs_json,
                            ))

                            for ev in sp.get("events", []):
                                ev_name = ev.get("name", "")
                                ev_ts = int(ev.get("timeUnixNano") or ev.get("time_unix_nano") or ev.get("timestamp") or 0)
                                ev_attrs = parse_otlp_json_attributes(ev.get("attributes", []))
                                ev_attrs_json = json.dumps(ev_attrs, ensure_ascii=False, default=_json_default)
                                event_rows.append((
                                    span_id_str,
                                    ev_name,
                                    ev_ts,
                                    ev_attrs_json,
                                ))

        # Write to SQLite
        try:
            save_span_rows(state.db_path, span_rows, event_rows)
        except Exception as exc:
            logger.exception("Failed to write ingested spans to SQLite: %s", exc)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Database error writing spans: {exc}",
            )

        # Broadcast live spans to all connected WebSockets
        if span_rows:
            events_by_span: dict[str, list[dict[str, Any]]] = {}
            for ev_row in event_rows:
                s_id, ev_name, ev_ts, ev_attrs_json = ev_row
                try:
                    ev_attrs = json.loads(ev_attrs_json) if isinstance(ev_attrs_json, str) else ev_attrs_json
                except Exception:
                    ev_attrs = {}
                events_by_span.setdefault(s_id, []).append({
                    "name": ev_name,
                    "timestamp": ev_ts,
                    "attributes": ev_attrs,
                })

            for r in span_rows:
                t_id, s_id, p_id, s_name, s_kind, s_start, s_end, s_status, s_msg, s_res_json, s_attrs_json = r
                try:
                    res_dict = json.loads(s_res_json) if isinstance(s_res_json, str) else s_res_json
                except Exception:
                    res_dict = {}
                try:
                    attrs_dict = json.loads(s_attrs_json) if isinstance(s_attrs_json, str) else s_attrs_json
                except Exception:
                    attrs_dict = {}

                run_id = attrs_dict.get("agentloupe.run_id") or t_id
                s_events = events_by_span.get(s_id, [])

                span_dict = {
                    "trace_id": t_id,
                    "span_id": s_id,
                    "parent_span_id": p_id,
                    "name": s_name,
                    "kind": s_kind,
                    "start_time": s_start,
                    "end_time": s_end,
                    "status": s_status,
                    "status_message": s_msg,
                    "resource": res_dict,
                    "attributes": attrs_dict,
                    "run_id": run_id,
                    "events": s_events,
                }
                await state.connection_manager.broadcast(make_span_event(span_dict))

        # Return standard OTLP response
        if is_proto:
            resp = ExportTraceServiceResponse()
            return Response(content=resp.SerializeToString(), media_type="application/x-protobuf")
        else:
            return Response(
                content=json.dumps({"partialSuccess": {}}),
                media_type="application/json",
            )

    @app.get("/api/runs/{run_id}/export")
    @app.post("/api/runs/{run_id}/export")
    async def export_run_endpoint(
        run_id: str,
        compress: bool = False,
        format: str = Query("json", description="Export format: json, gz, or html"),
    ) -> Response:
        """Export a complete run bundle (.loupe.json, .loupe.json.gz, or .html) for download.

        Supports both GET and POST requests, with optional gzip compression via ?compress=true
        or standalone HTML via ?format=html.
        """
        from agentloupe.export.bundle import build_export_bundle
        from agentloupe.export.render import render_standalone_html
        from agentloupe.replay.export import build_run_bundle

        state.record_activity()

        try:
            bundle = build_export_bundle(run_id, db_path=state.db_path)
        except Exception as exc:
            logger.exception("Failed to build run bundle for run_id %s: %s", run_id, exc)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Database error building run bundle: {exc}",
            )

        if not bundle.spans and not bundle.checkpoints:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Run '{run_id}' not found or contains no telemetry data",
            )

        if format.lower() == "html":
            html_str = render_standalone_html(bundle)
            html_bytes = html_str.encode("utf-8")
            filename = f"{run_id}.html"
            return Response(
                content=html_bytes,
                media_type="text/html",
                headers={
                    "Content-Disposition": f'attachment; filename="{filename}"',
                    "Content-Length": str(len(html_bytes)),
                },
            )

        json_bytes = bundle.to_json(deterministic=True).encode("utf-8")

        if compress or format.lower() == "gz":
            compressed = gzip.compress(json_bytes, mtime=0.0)
            filename = f"{run_id}.loupe.json.gz"
            return Response(
                content=compressed,
                media_type="application/gzip",
                headers={
                    "Content-Disposition": f'attachment; filename="{filename}"',
                    "Content-Length": str(len(compressed)),
                },
            )
        else:
            filename = f"{run_id}.loupe.json"
            return Response(
                content=json_bytes,
                media_type="application/json",
                headers={
                    "Content-Disposition": f'attachment; filename="{filename}"',
                    "Content-Length": str(len(json_bytes)),
                },
            )

    @app.get("/api/runs/{run_id}/export/html")
    async def export_run_html_endpoint(
        run_id: str,
    ) -> Response:
        """Export a self-contained, single-file offline HTML viewer.

        Carries all telemetry and the full interactive UI pre-rendered in a single file
        with zero external network dependencies, ready to open offline via file://.
        """
        from agentloupe.export.bundle import build_export_bundle
        from agentloupe.export.render import render_standalone_html

        state.record_activity()

        try:
            bundle = build_export_bundle(run_id, db_path=state.db_path)
        except Exception as exc:
            logger.exception("Failed to build export bundle for run_id %s: %s", run_id, exc)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Database error building export bundle: {exc}",
            )

        if not bundle.spans and not bundle.checkpoints:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Run '{run_id}' not found or contains no telemetry data",
            )

        html_str = render_standalone_html(bundle)
        html_bytes = html_str.encode("utf-8")
        filename = f"{run_id}.html"

        return Response(
            content=html_bytes,
            media_type="text/html",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
                "Content-Length": str(len(html_bytes)),
            },
        )

    @app.get("/api/runs/{run_id}/export/bundle.json")
    async def export_run_bundle_json_endpoint(
        run_id: str,
        download: bool = Query(False, description="Whether to trigger file download via attachment header"),
    ) -> Response:
        """Export a self-contained portable run bundle JSON document.

        Carries all telemetry needed to fully render the run offline:
        run metadata, full spans, nested MCP tool calls, decision rationales,
        checkpoints, anomaly flags, and timing statistics.
        """
        from agentloupe.export.bundle import build_export_bundle

        state.record_activity()

        try:
            bundle = build_export_bundle(run_id, db_path=state.db_path)
        except Exception as exc:
            logger.exception("Failed to build export bundle for run_id %s: %s", run_id, exc)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Database error building export bundle: {exc}",
            )

        if not bundle.spans and not bundle.checkpoints:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Run '{run_id}' not found or contains no telemetry data",
            )

        json_bytes = bundle.to_json(deterministic=True).encode("utf-8")
        disposition_type = "attachment" if download else "inline"
        filename = f"{run_id}.bundle.json"

        return Response(
            content=json_bytes,
            media_type="application/json",
            headers={
                "Content-Disposition": f'{disposition_type}; filename="{filename}"',
                "Content-Length": str(len(json_bytes)),
            },
        )

    @app.post("/api/runs/import")
    async def import_run_endpoint(
        request: Request,
    ) -> dict[str, Any]:
        """Import a run bundle (.loupe.json or .loupe.json.gz) into SQLite storage.

        Accepts multipart/form-data with a file upload, or raw body payload (JSON or gzip).
        Broadcasts imported spans to active WebSocket clients and returns import summary.
        """
        from agentloupe.replay.loader import import_run_bundle, parse_bundle
        from agentloupe.server.ws import make_spans_event

        state.record_activity()
        content_type = request.headers.get("content-type", "")
        raw_bytes: bytes = b""

        if "multipart/form-data" in content_type:
            form = await request.form()
            file_obj = form.get("file")
            if file_obj is not None and hasattr(file_obj, "read"):
                raw_bytes = await file_obj.read()
            else:
                for val in form.values():
                    if hasattr(val, "read"):
                        raw_bytes = await val.read()
                        break
        else:
            raw_bytes = await request.body()

        if not raw_bytes:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No file or payload provided for run bundle import",
            )

        try:
            bundle = parse_bundle(raw_bytes)
        except Exception as exc:
            logger.warning("Failed to parse imported run bundle: %s", exc)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid run bundle payload: {exc}",
            )

        try:
            spans_count, cp_count = import_run_bundle(
                bundle,
                db_path=state.db_path,
                mark_replayed=True,
            )
        except Exception as exc:
            logger.exception("Failed to import run bundle into database: %s", exc)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Database error during import: {exc}",
            )

        span_dicts: list[dict[str, Any]] = []
        for s in bundle.spans:
            attrs = dict(s.attributes) if s.attributes else {}
            attrs["agentloupe.source"] = "replayed"
            if "agentloupe.run_id" not in attrs:
                attrs["agentloupe.run_id"] = bundle.run_id

            span_dict = {
                "trace_id": s.trace_id,
                "span_id": s.span_id,
                "parent_span_id": s.parent_span_id,
                "name": s.name,
                "kind": s.kind,
                "start_time": s.start_time,
                "end_time": s.end_time,
                "status": s.status,
                "status_message": s.status_message,
                "resource": s.resource,
                "attributes": attrs,
                "run_id": bundle.run_id,
                "events": [
                    {
                        "name": ev.name,
                        "timestamp": ev.timestamp,
                        "attributes": ev.attributes,
                    }
                    for ev in s.events
                ],
            }
            span_dicts.append(span_dict)

        if span_dicts:
            try:
                await state.connection_manager.broadcast(make_spans_event(span_dicts))
            except Exception as exc:
                logger.debug("Failed to broadcast replayed spans over WebSocket: %s", exc)

        return {
            "success": True,
            "run_id": bundle.run_id,
            "spans_imported": spans_count,
            "checkpoints_imported": cp_count,
            "source": "replayed",
            "spans": span_dicts,
        }

    @app.get("/api/runs/diff")
    async def diff_runs_endpoint(
        a: str,
        b: str,
    ) -> Any:
        """Compare two execution runs and return a structured RunDiff description.

        Query parameters:
        - a: Baseline run_id
        - b: Comparison run_id
        """
        from agentloupe.diff.engine import diff_runs
        from agentloupe.replay.export import build_run_bundle

        state.record_activity()

        if not a or not b:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Both 'a' and 'b' query parameters must be specified",
            )

        # Validate existence of both runs
        try:
            bundle_a = build_run_bundle(a, db_path=state.db_path)
        except Exception as exc:
            logger.exception("Failed to query run '%s': %s", a, exc)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Database error querying run '{a}': {exc}",
            )

        if not bundle_a.spans and not bundle_a.checkpoints:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Run '{a}' not found or contains no telemetry data",
            )

        try:
            bundle_b = build_run_bundle(b, db_path=state.db_path)
        except Exception as exc:
            logger.exception("Failed to query run '%s': %s", b, exc)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Database error querying run '{b}': {exc}",
            )

        if not bundle_b.spans and not bundle_b.checkpoints:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Run '{b}' not found or contains no telemetry data",
            )

        try:
            diff_result = diff_runs(bundle_a, bundle_b, db_path=state.db_path)
            return diff_result
        except Exception as exc:
            logger.exception("Failed to diff runs '%s' and '%s': %s", a, b, exc)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Error computing diff: {exc}",
            )

    @app.post("/api/runs/{run_id}/fork")
    async def fork_run_endpoint(
        run_id: str,
        payload: ForkRunPayload,
    ) -> Any:
        """Fork a new run from a specific checkpoint in an existing run."""
        from agentloupe.replay.export import build_run_bundle
        from agentloupe.replay.fork import fork_run
        from agentloupe.server.ws import make_span_event

        state.record_activity()
        if not payload.checkpoint_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="checkpoint_id is required to fork a run",
            )

        try:
            fork_res = fork_run(
                parent_run_id=run_id,
                checkpoint_id=payload.checkpoint_id,
                modified_state=payload.modified_state,
                new_run_id=payload.new_run_id,
                db_path=state.db_path,
            )
        except ValueError as exc:
            err_msg = str(exc)
            if "not found" in err_msg.lower():
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=err_msg,
                )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=err_msg,
            )
        except Exception as exc:
            logger.exception("Failed to fork run '%s': %s", run_id, exc)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Error forking run: {exc}",
            )

        # Broadcast newly copied spans to connected UI clients
        try:
            forked_bundle = build_run_bundle(fork_res.new_run_id, db_path=state.db_path)
            if forked_bundle.spans:
                span_dicts = [s.model_dump() for s in forked_bundle.spans]
                await state.manager.broadcast(make_span_event(span_dicts))
        except Exception as exc:
            logger.debug("Failed to broadcast forked spans over WebSocket: %s", exc)

        return fork_res

    @app.get("/api/breakpoints")
    async def get_breakpoints_endpoint() -> dict[str, Any]:
        """Retrieve list of currently active breakpoint node names."""
        from agentloupe.replay.breakpoints import get_breakpoints

        state.record_activity()
        bps = sorted(list(get_breakpoints()))
        return {"breakpoints": bps}

    @app.post("/api/breakpoints")
    async def set_breakpoint_endpoint(
        payload: BreakpointPayload,
    ) -> dict[str, Any]:
        """Set, remove, or clear breakpoint node names."""
        from agentloupe.replay.breakpoints import (
            clear_breakpoints,
            get_breakpoints,
            remove_breakpoint,
            set_breakpoint,
        )

        state.record_activity()
        action = (payload.action or "set").lower()

        if action == "clear":
            clear_breakpoints()
            return {"breakpoints": []}

        if not payload.node_name:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="node_name is required for breakpoint operations",
            )

        node_name = payload.node_name.strip()
        if action == "remove" or payload.enabled is False:
            remove_breakpoint(node_name)
        else:
            set_breakpoint(node_name)

        return {"breakpoints": sorted(list(get_breakpoints()))}

    @app.post("/api/runs/{run_id}/resume")
    async def resume_run_endpoint(
        run_id: str,
        payload: ResumeRunPayload | None = None,
    ) -> dict[str, Any]:
        """Resume a paused live LangGraph pipeline execution."""
        from agentloupe.replay.breakpoints import resume_session

        state.record_activity()
        resume_val = payload.resume_value if payload else None
        mod_state = payload.modified_state if payload else None

        try:
            result = resume_session(
                run_id=run_id,
                resume_value=resume_val,
                modified_state=mod_state,
            )
            return {
                "status": "resumed",
                "run_id": run_id,
                "result": result,
            }
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=str(exc),
            )
        except Exception as exc:
            logger.exception("Failed to resume run '%s': %s", run_id, exc)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Error resuming run: {exc}",
            )

    @app.get("/api/runs/{run_id}/anomalies")
    async def get_run_anomalies_endpoint(
        run_id: str,
    ) -> list[dict[str, Any]]:
        """Retrieve all anomaly flags for a given run_id."""
        from agentloupe.analysis.anomaly import evaluate_run_anomalies
        from agentloupe.storage.db import get_anomaly_flags_for_run

        state.record_activity()
        try:
            evaluate_run_anomalies(run_id, db_path=state.db_path)
        except Exception as exc:
            logger.debug("Failed evaluating run anomalies on query for %s: %s", run_id, exc)

        flags = get_anomaly_flags_for_run(run_id, db_path=state.db_path)
        return [flag.to_dict() if hasattr(flag, "to_dict") else dict(flag) for flag in flags]

    @app.get("/api/anomalies/config")
    async def get_anomaly_config_endpoint() -> dict[str, Any]:
        """Retrieve the current anomaly detection configuration."""
        from agentloupe.analysis.config import get_anomaly_config

        state.record_activity()
        cfg = get_anomaly_config()
        return cfg.to_dict()

    @app.get("/api/runs/{run_id}/rationales")
    async def get_run_rationales_endpoint(
        run_id: str,
    ) -> list[dict[str, Any]]:
        """Retrieve all decision rationale records for a given run_id."""
        from agentloupe.storage.db import get_decision_rationales_for_run

        state.record_activity()
        records = get_decision_rationales_for_run(run_id, db_path=state.db_path)
        return [r.to_dict() if hasattr(r, "to_dict") else dict(r) for r in records]

    @app.get("/api/spans")
    async def list_spans_endpoint(
        since_cursor: str | None = None,
        since_time: int | None = None,
        limit: int = Query(100, ge=1, le=1000),
    ) -> dict[str, Any]:
        """Paginated export endpoint for pulling spans out of local storage.

        Supports cursor-based keyset pagination and timestamp filtering.
        Returns:
            {
                "spans": [...],
                "next_cursor": str | None,
                "has_more": bool,
            }
        """
        state.record_activity()
        from agentloupe.storage.db import get_connection, init_db

        init_db(state.db_path)
        conn = get_connection(state.db_path)
        try:
            where_clauses: list[str] = []
            params: list[Any] = []

            cursor_time: int | None = None
            cursor_span_id: str = ""

            if since_cursor:
                cursor_str = since_cursor.strip()
                parsed = False
                for sep in ("_", ":"):
                    if sep in cursor_str:
                        parts = cursor_str.split(sep, 1)
                        try:
                            cursor_time = int(parts[0])
                            cursor_span_id = parts[1]
                            parsed = True
                            break
                        except ValueError:
                            pass
                if not parsed:
                    try:
                        decoded = base64.urlsafe_b64decode(cursor_str.encode("ascii")).decode("utf-8")
                        for sep in ("_", ":"):
                            if sep in decoded:
                                parts = decoded.split(sep, 1)
                                cursor_time = int(parts[0])
                                cursor_span_id = parts[1]
                                parsed = True
                                break
                    except Exception:
                        pass
                if not parsed:
                    try:
                        cursor_time = int(cursor_str)
                        cursor_span_id = ""
                        parsed = True
                    except ValueError:
                        pass
                if not parsed:
                    cursor_row = conn.execute(
                        "SELECT start_time FROM spans WHERE span_id = ? LIMIT 1;",
                        (cursor_str,),
                    ).fetchone()
                    if cursor_row:
                        cursor_time = int(cursor_row["start_time"])
                        cursor_span_id = cursor_str
                        parsed = True

            if cursor_time is not None:
                if cursor_span_id:
                    where_clauses.append("(start_time > ? OR (start_time = ? AND span_id > ?))")
                    params.extend([cursor_time, cursor_time, cursor_span_id])
                else:
                    where_clauses.append("start_time > ?")
                    params.append(cursor_time)

            if since_time is not None:
                where_clauses.append("start_time >= ?")
                params.append(int(since_time))

            where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
            fetch_limit = limit + 1
            params.append(fetch_limit)

            cursor = conn.execute(
                f"""
                SELECT trace_id, span_id, parent_span_id, name, kind,
                       start_time, end_time, status, status_message,
                       resource_json, attributes_json, run_id
                FROM spans
                {where_sql}
                ORDER BY start_time ASC, span_id ASC
                LIMIT ?;
                """,
                params,
            )
            rows = cursor.fetchall()

            has_more = len(rows) > limit
            page_rows = rows[:limit]

            events_by_span: dict[str, list[dict[str, Any]]] = {}
            if page_rows:
                span_ids = [r["span_id"] for r in page_rows]
                placeholders = ",".join("?" for _ in span_ids)
                ev_cursor = conn.execute(
                    f"""
                    SELECT span_id, name, timestamp, attributes_json
                    FROM span_events
                    WHERE span_id IN ({placeholders})
                    ORDER BY timestamp ASC;
                    """,
                    span_ids,
                )
                for er in ev_cursor.fetchall():
                    try:
                        ev_attrs = json.loads(er["attributes_json"]) if er["attributes_json"] else {}
                    except Exception:
                        ev_attrs = {}
                    events_by_span.setdefault(er["span_id"], []).append({
                        "name": er["name"],
                        "timestamp": er["timestamp"],
                        "attributes": ev_attrs,
                    })

            spans_result = []
            for r in page_rows:
                sid = r["span_id"]
                try:
                    res = json.loads(r["resource_json"]) if r["resource_json"] else {}
                except Exception:
                    res = {}
                try:
                    attrs = json.loads(r["attributes_json"]) if r["attributes_json"] else {}
                except Exception:
                    attrs = {}

                spans_result.append({
                    "trace_id": r["trace_id"],
                    "span_id": sid,
                    "parent_span_id": r["parent_span_id"],
                    "name": r["name"],
                    "kind": r["kind"],
                    "start_time": r["start_time"],
                    "end_time": r["end_time"],
                    "status": r["status"],
                    "status_message": r["status_message"],
                    "attributes": attrs,
                    "resource": res,
                    "events": events_by_span.get(sid, []),
                })

            next_cursor = None
            if spans_result:
                last_span = spans_result[-1]
                next_cursor = f"{last_span['start_time']}_{last_span['span_id']}"

            return {
                "spans": spans_result,
                "next_cursor": next_cursor,
                "has_more": has_more,
            }
        finally:
            conn.close()

    @app.get("/api/spans/{span_id}/details")
    @app.get("/api/spans/{span_id}")
    async def get_span_details_endpoint(
        span_id: str,
    ) -> dict[str, Any]:
        """Retrieve full details for a span including attached rationale and anomalies."""
        from agentloupe.storage.db import get_span_details

        state.record_activity()
        details = get_span_details(span_id, db_path=state.db_path)
        if details is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Span '{span_id}' not found",
            )
        return details

    @app.get("/api/sessions")
    async def list_sessions_endpoint() -> list[dict[str, Any]]:
        """List all conversation sessions ordered by updated_at descending."""
        from agentloupe.storage.db import list_sessions

        state.record_activity()
        sessions = list_sessions(db_path=state.db_path)
        return [s.to_dict() for s in sessions]

    @app.get("/api/sessions/{session_id}")
    async def get_session_endpoint(session_id: str) -> dict[str, Any]:
        """Retrieve details for a specific session including member runs in chronological order."""
        from agentloupe.storage.db import get_session

        state.record_activity()
        sess = get_session(session_id, db_path=state.db_path)
        if sess is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Session '{session_id}' not found",
            )
        return sess.to_dict()

    @app.get("/api/settings")
    async def get_settings_endpoint() -> dict[str, Any]:
        """Retrieve current system and privacy settings."""
        from agentloupe.redaction.pipeline import get_redaction_config

        state.record_activity()
        cfg = get_redaction_config(db_path=state.db_path)
        return {
            "redaction_enabled": cfg.enabled,
            "categories": cfg.categories,
        }

    @app.put("/api/settings")
    @app.post("/api/settings")
    async def update_settings_endpoint(payload: SettingsPayload) -> dict[str, Any]:
        """Update system and privacy settings."""
        from agentloupe.redaction.pipeline import (
            RedactionConfig,
            get_redaction_config,
            set_redaction_config,
        )

        state.record_activity()
        current_cfg = get_redaction_config(db_path=state.db_path)

        new_enabled = current_cfg.enabled
        if payload.redaction_enabled is not None:
            new_enabled = payload.redaction_enabled
        elif payload.enabled is not None:
            new_enabled = payload.enabled

        new_categories = dict(current_cfg.categories)
        if payload.categories is not None:
            for k, v in payload.categories.items():
                if k in new_categories:
                    new_categories[k] = bool(v)

        updated_cfg = RedactionConfig(enabled=new_enabled, categories=new_categories)
        set_redaction_config(updated_cfg, persist=True, db_path=state.db_path)

        return {
            "redaction_enabled": updated_cfg.enabled,
            "categories": updated_cfg.categories,
        }

    @app.post("/api/runs/{run_id}/spans/{span_id}/playground", response_model=PlaygroundResponse)
    async def playground_span_endpoint(
        run_id: str,
        span_id: str,
        payload: PlaygroundRequest | None = None,
    ) -> PlaygroundResponse:
        """Re-fire a model completion span with optional message / parameter overrides."""
        from agentloupe.models.playground import (
            PlaygroundCompletion,
            PlaygroundResponse,
            PlaygroundUsage,
        )
        from agentloupe.services.credentials import (
            MissingCredentialError,
            get_credential_manager,
        )
        from agentloupe.services.llm_dispatch import (
            ProviderAPIError,
            ProviderConnectionError,
            UnsupportedProviderError,
            dispatch_completion,
            extract_completion_from_span,
            extract_latency_from_span,
            extract_messages_from_span,
            get_dispatch_registry,
            infer_provider_from_model,
        )
        from agentloupe.storage.db import get_span_details

        state.record_activity()

        span_details = get_span_details(span_id, db_path=state.db_path)
        if span_details is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Span '{span_id}' not found",
            )

        # Validate run_id matches span
        span_run_id = (
            span_details.get("run_id")
            or span_details.get("attributes", {}).get("agentloupe.run_id")
            or span_details.get("trace_id")
        )
        if span_run_id and span_run_id != run_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Span '{span_id}' belongs to run '{span_run_id}', not '{run_id}'",
            )

        # Validate span is a model completion span (strictly gen_ai.operation.name == 'chat')
        attributes = span_details.get("attributes", {})
        op_name = attributes.get("gen_ai.operation.name")
        if op_name != "chat":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Unsupported span type: operation '{op_name or 'none'}' is not supported. "
                    "Playground strictly targets model completion spans (gen_ai.operation.name = 'chat'), "
                    "excluding tool and non-chat spans."
                ),
            )

        # Resolve provider
        provider = None
        if payload and payload.provider:
            provider = payload.provider.strip()
        if not provider:
            provider = attributes.get("gen_ai.system") or attributes.get("gen_ai.provider.name")
        if not provider:
            # Try to infer from model name
            model_candidate = (
                (payload.model if payload else None)
                or attributes.get("gen_ai.request.model")
                or attributes.get("gen_ai.response.model")
            )
            if model_candidate:
                provider = infer_provider_from_model(str(model_candidate))

        reg = get_dispatch_registry()
        if not provider:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "Could not determine LLM provider from span attributes. "
                    f"Please provide 'provider' in request body. Supported: {', '.join(reg.supported_providers())}"
                ),
            )

        p_norm = provider.lower().replace("-", "_")
        if reg.get(p_norm) is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported provider: '{provider}'. Supported providers are: {', '.join(reg.supported_providers())}.",
            )

        # Resolve model
        model = None
        if payload and payload.model:
            model = payload.model.strip()
        if not model:
            model = attributes.get("gen_ai.request.model") or attributes.get("gen_ai.response.model")
        if not model:
            span_name = span_details.get("name", "")
            if span_name.lower().startswith("chat "):
                model = span_name[5:].strip()
            elif span_name:
                model = span_name

        if not model:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Could not determine model from span attributes. Please specify 'model' in request body.",
            )

        # Resolve parameters (temperature, max_tokens, top_p)
        temperature = payload.temperature if (payload and payload.temperature is not None) else None
        if temperature is None and "gen_ai.request.temperature" in attributes:
            try:
                temperature = float(attributes["gen_ai.request.temperature"])
            except (ValueError, TypeError):
                pass

        max_tokens = payload.max_tokens if (payload and payload.max_tokens is not None) else None
        if max_tokens is None and "gen_ai.request.max_tokens" in attributes:
            try:
                max_tokens = int(attributes["gen_ai.request.max_tokens"])
            except (ValueError, TypeError):
                pass

        top_p = payload.top_p if (payload and payload.top_p is not None) else None
        if top_p is None and "gen_ai.request.top_p" in attributes:
            try:
                top_p = float(attributes["gen_ai.request.top_p"])
            except (ValueError, TypeError):
                pass

        # Resolve messages
        messages = None
        if payload and payload.messages:
            messages = payload.messages
        else:
            messages = extract_messages_from_span(span_details)

        if not messages:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"No input messages found on span '{span_id}'. Please specify 'messages' in request body.",
            )

        # Resolve credentials
        cred_mgr = get_credential_manager()
        explicit_key = payload.api_key if payload else None
        explicit_base_url = payload.base_url if payload else None

        base_url = cred_mgr.get_base_url(p_norm, explicit_base_url=explicit_base_url)

        # Check API key requirement
        is_local = "localhost" in base_url.lower() or "127.0.0.1" in base_url.lower()
        key_required = p_norm not in ("ollama",) and not (p_norm in ("openai_compatible", "vllm") and is_local)

        api_key: str | None = None
        if key_required:
            try:
                api_key = cred_mgr.require_api_key(p_norm, explicit_key=explicit_key)
            except MissingCredentialError as exc:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=str(exc),
                )
        else:
            api_key = cred_mgr.get_api_key(p_norm, explicit_key=explicit_key) or ("ollama" if is_local else None)

        # Outbound call
        extra_params = payload.extra_params if payload else None
        try:
            dispatch_res = await dispatch_completion(
                provider=p_norm,
                model=str(model),
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
                top_p=top_p,
                api_key=api_key,
                base_url=base_url,
                extra_params=extra_params,
                registry=reg,
            )
        except UnsupportedProviderError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
        except MissingCredentialError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
        except ProviderAPIError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Provider '{provider}' returned HTTP {exc.status_code}: {exc.message}",
            )
        except ProviderConnectionError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Failed connecting to provider '{provider}': {exc.message}",
            )
        except Exception as exc:
            logger.exception("Unexpected error in playground dispatch: %s", exc)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Playground execution failed: {exc}",
            )

        original_completion = extract_completion_from_span(span_details)
        original_latency = extract_latency_from_span(span_details)
        original_model = attributes.get("gen_ai.request.model") or attributes.get("gen_ai.response.model")

        return PlaygroundResponse(
            span_id=span_id,
            run_id=run_id,
            provider=p_norm,
            model=str(model),
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            top_p=top_p,
            completion=PlaygroundCompletion(
                content=dispatch_res.content,
                role=dispatch_res.role,
                finish_reason=dispatch_res.finish_reason,
            ),
            usage=PlaygroundUsage(
                input_tokens=dispatch_res.input_tokens,
                output_tokens=dispatch_res.output_tokens,
                total_tokens=dispatch_res.total_tokens,
            ),
            latency_ms=dispatch_res.latency_ms,
            original_completion=original_completion,
            original_latency_ms=original_latency,
            original_model=str(original_model) if original_model else None,
        )

    @app.get("/api/search")
    async def search_endpoint(
        q: str = Query("", description="Full-text search query string"),
        limit: int = Query(50, ge=1, le=200, description="Max results to return"),
        run_id: str | None = Query(None, description="Optional run ID to filter"),
        category: str | None = Query(None, description="Optional category filter (prompt, rationale, tool, completion, span)"),
    ) -> dict[str, Any]:
        """Full-text lexical search with BM25 ranking across prompts, rationales, tool calls, and completions."""
        state.record_activity()
        from agentloupe.search.indexer import search

        res = search(
            query=q,
            run_id=run_id,
            category=category,
            limit=limit,
            db_path=state.db_path,
        )
        return res.to_dict()

    @app.get("/api/judge/config")
    async def get_judge_config_endpoint() -> dict[str, Any]:
        """Return judge availability, configured providers, and default judge."""
        state.record_activity()
        from agentloupe.judge.registry import get_registry

        reg = get_registry()
        all_judges = reg.list_judges()

        configured_judges: list[str] = []
        for j_name in all_judges:
            evaluator = reg.get(j_name)
            if evaluator is None:
                continue
            if hasattr(evaluator, "is_configured"):
                if evaluator.is_configured():
                    configured_judges.append(j_name)
            else:
                configured_judges.append(j_name)

        default_judge = reg.get_default_judge_name()
        if default_judge not in configured_judges and configured_judges:
            default_judge = configured_judges[0]

        return {
            "enabled": len(configured_judges) > 0,
            "available_judges": all_judges,
            "default_judge": default_judge,
            "configured_judges": configured_judges,
        }

    @app.post("/api/traces/{trace_id}/spans/{span_id}/judge")
    async def evaluate_span_judge_endpoint(
        trace_id: str,
        span_id: str,
        body: JudgeEvaluationRequest | None = None,
    ) -> dict[str, Any]:
        """Trigger on-demand evaluation of a span using an LLM-as-Judge scoring evaluator."""
        state.record_activity()
        from agentloupe.judge.service import (
            JudgeNotFoundError,
            SpanNotFoundError,
            run_judge_evaluation,
        )
        from agentloupe.services.credentials import MissingCredentialError
        from agentloupe.services.llm_dispatch import ProviderAPIError, ProviderConnectionError

        req = body or JudgeEvaluationRequest()

        async def _broadcast_span(child_span_dict: dict[str, Any]) -> None:
            try:
                await state.connection_manager.broadcast(make_span_event(child_span_dict))
            except Exception as exc:
                logger.debug("Failed to broadcast judge span: %s", exc)

        try:
            result, child_span = await run_judge_evaluation(
                trace_id=trace_id,
                span_id=span_id,
                judge_name=req.judge_name,
                rubric=req.rubric,
                model=req.model,
                db_path=state.db_path,
                broadcast_callback=_broadcast_span,
            )
            return {
                "result": result.to_dict(),
                "span": child_span,
            }
        except SpanNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
        except JudgeNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
        except MissingCredentialError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
        except (ProviderAPIError, ProviderConnectionError) as exc:
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))
        except Exception as exc:
            logger.exception("Error evaluating span with LLM judge: %s", exc)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Judge evaluation failed: {exc}",
            )

    @app.post("/api/traces/{trace_id}/judge")
    async def evaluate_trace_judge_endpoint(
        trace_id: str,
        body: JudgeEvaluationRequest | None = None,
    ) -> dict[str, Any]:
        """Trigger on-demand evaluation of the root span of an entire trace."""
        state.record_activity()
        from agentloupe.storage.db import get_connection, init_db

        init_db(state.db_path)
        conn = get_connection(state.db_path)
        try:
            # Query for root span (parent_span_id IS NULL or empty)
            row = conn.execute(
                """
                SELECT span_id FROM spans
                WHERE trace_id = ? AND (parent_span_id IS NULL OR parent_span_id = '')
                ORDER BY start_time ASC
                LIMIT 1;
                """,
                (trace_id,),
            ).fetchone()
            if not row:
                row = conn.execute(
                    """
                    SELECT span_id FROM spans
                    WHERE trace_id = ?
                    ORDER BY start_time ASC
                    LIMIT 1;
                    """,
                    (trace_id,),
                ).fetchone()

            if not row:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"No spans found for trace '{trace_id}'.",
                )
            root_span_id = str(row["span_id"])
        finally:
            conn.close()

        return await evaluate_span_judge_endpoint(
            trace_id=trace_id,
            span_id=root_span_id,
            body=body,
        )


    # Mount frontend static distribution if built
    ui_dist_candidates = [
        os.environ.get("AGENTLOUPE_UI_DIST"),
        str(Path(__file__).resolve().parent.parent.parent.parent / "ui" / "dist"),
    ]
    for candidate in ui_dist_candidates:
        if candidate:
            cand_path = Path(candidate)
            if cand_path.is_dir() and (cand_path / "index.html").exists():
                logger.info("Mounting UI static files from: %s", cand_path)
                app.mount("/", StaticFiles(directory=str(cand_path), html=True), name="ui")
                break

    return app


# Default module-level application instance for uvicorn
app = create_app()
