"""WebSocket streaming manager and live trace protocol for AgentLoupe."""

from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path
import threading
from typing import Any

from fastapi import WebSocket

from agentloupe._version import __version__
from agentloupe.storage.db import get_connection

logger = logging.getLogger(__name__)


def make_hello_event(version: str = __version__) -> dict[str, Any]:
    """Generate handshake hello event for newly connected clients."""
    return {
        "type": "hello",
        "version": version,
    }


def make_backlog_event(spans: list[dict[str, Any]]) -> dict[str, Any]:
    """Generate backlog event containing historical spans."""
    return {
        "type": "backlog",
        "data": spans,
    }


def make_span_event(span: dict[str, Any]) -> dict[str, Any]:
    """Generate live span event."""
    return {
        "type": "span",
        "data": span,
    }


def make_spans_event(spans: list[dict[str, Any]]) -> dict[str, Any]:
    """Generate batch live spans event."""
    return {
        "type": "spans",
        "data": spans,
    }


def get_recent_spans(
    db_path: str | Path | None = None,
    limit: int = 200,
) -> list[dict[str, Any]]:
    """Query recent spans from SQLite in chronological order with attached events.

    Args:
        db_path: Path to the SQLite database.
        limit: Maximum number of recent spans to fetch.

    Returns:
        List of span dictionaries matching the AgentLoupe span schema.
    """
    try:
        conn = get_connection(db_path, check_same_thread=False)
    except Exception as exc:
        logger.debug("Could not connect to database for recent spans: %s", exc)
        return []

    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT trace_id, span_id, parent_span_id, name, kind,
                   start_time, end_time, status, status_message,
                   resource_json, attributes_json, run_id
            FROM spans
            ORDER BY start_time DESC
            LIMIT ?
            """,
            (limit,),
        )
        rows = cursor.fetchall()
        if not rows:
            return []

        rows.reverse()  # Return in chronological order (oldest first)

        spans: list[dict[str, Any]] = []
        span_ids: list[str] = []
        for row in rows:
            span_id = row["span_id"]
            span_ids.append(span_id)
            try:
                resource = json.loads(row["resource_json"]) if row["resource_json"] else {}
            except Exception:
                resource = {}
            try:
                attributes = json.loads(row["attributes_json"]) if row["attributes_json"] else {}
            except Exception:
                attributes = {}

            run_id = row["run_id"] or attributes.get("agentloupe.run_id") or row["trace_id"]

            spans.append({
                "trace_id": row["trace_id"],
                "span_id": span_id,
                "parent_span_id": row["parent_span_id"],
                "name": row["name"],
                "kind": row["kind"],
                "start_time": row["start_time"],
                "end_time": row["end_time"],
                "status": row["status"],
                "status_message": row["status_message"],
                "resource": resource,
                "attributes": attributes,
                "run_id": run_id,
                "events": [],
            })

        # Fetch span events for these spans
        if span_ids:
            try:
                placeholders = ",".join("?" * len(span_ids))
                cursor.execute(
                    f"""
                    SELECT span_id, name, timestamp, attributes_json
                    FROM span_events
                    WHERE span_id IN ({placeholders})
                    ORDER BY timestamp ASC
                    """,
                    span_ids,
                )
                events_by_span: dict[str, list[dict[str, Any]]] = {}
                for ev in cursor.fetchall():
                    try:
                        ev_attrs = json.loads(ev["attributes_json"]) if ev["attributes_json"] else {}
                    except Exception:
                        ev_attrs = {}
                    events_by_span.setdefault(ev["span_id"], []).append({
                        "name": ev["name"],
                        "timestamp": ev["timestamp"],
                        "attributes": ev_attrs,
                    })

                for s in spans:
                    if s["span_id"] in events_by_span:
                        s["events"] = events_by_span[s["span_id"]]
            except Exception as exc:
                logger.debug("Failed to query span events for backlog: %s", exc)

        return spans
    except Exception as exc:
        logger.debug("Failed to query recent spans: %s", exc)
        return []
    finally:
        conn.close()


class ConnectionManager:
    """Manages active WebSocket connections and handles thread-safe event broadcasting."""

    def __init__(self) -> None:
        self._active_connections: set[WebSocket] = set()
        self._async_lock = asyncio.Lock()
        self._thread_lock = threading.Lock()
        self._loop: asyncio.AbstractEventLoop | None = None

    def _ensure_loop(self) -> asyncio.AbstractEventLoop | None:
        """Capture or locate current running event loop."""
        try:
            loop = asyncio.get_running_loop()
            self._loop = loop
            return loop
        except RuntimeError:
            return self._loop

    async def connect(self, websocket: WebSocket) -> None:
        """Accept and register a new WebSocket connection."""
        self._ensure_loop()
        await websocket.accept()
        async with self._async_lock:
            with self._thread_lock:
                self._active_connections.add(websocket)
        logger.debug("WebSocket connected (%d total)", len(self._active_connections))

    async def disconnect(self, websocket: WebSocket) -> None:
        """Unregister a disconnected WebSocket connection."""
        async with self._async_lock:
            with self._thread_lock:
                self._active_connections.discard(websocket)
        logger.debug("WebSocket disconnected (%d total)", len(self._active_connections))

    def active_count(self) -> int:
        """Return the number of currently connected WebSocket clients."""
        with self._thread_lock:
            return len(self._active_connections)

    async def broadcast(self, event: dict[str, Any]) -> None:
        """Broadcast an event payload to all active WebSocket connections.

        Prunes any connections that encounter network or disconnection errors.
        """
        async with self._async_lock:
            with self._thread_lock:
                connections = list(self._active_connections)

        if not connections:
            return

        dead_connections: list[WebSocket] = []
        for ws in connections:
            try:
                await ws.send_json(event)
            except Exception as exc:
                logger.debug("Failed to send WebSocket event to client: %s", exc)
                dead_connections.append(ws)

        if dead_connections:
            async with self._async_lock:
                with self._thread_lock:
                    for ws in dead_connections:
                        self._active_connections.discard(ws)

    def broadcast_sync(self, event: dict[str, Any]) -> None:
        """Thread-safe synchronous broadcast dispatch."""
        loop = self._ensure_loop()
        if loop is not None and loop.is_running():
            asyncio.run_coroutine_threadsafe(self.broadcast(event), loop)
        else:
            try:
                asyncio.run(self.broadcast(event))
            except Exception as exc:
                logger.debug("Failed to broadcast synchronously: %s", exc)
