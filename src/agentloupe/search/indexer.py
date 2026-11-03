"""Full-text search indexing and query service for AgentLoupe using SQLite FTS5 and Okapi BM25."""

from __future__ import annotations

from dataclasses import dataclass
import json
import logging
from pathlib import Path
import re
import sqlite3
from typing import Any, Sequence

from agentloupe.storage.db import get_connection, init_db

logger = logging.getLogger(__name__)

# Hard constraint: index only up to 500 chars of tool output to prevent index bloat
MAX_TOOL_OUTPUT_LENGTH = 500


@dataclass
class SearchResult:
    """A single matched record from the full-text search index."""

    run_id: str
    span_id: str
    name: str
    category: str
    snippet: str
    score: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "span_id": self.span_id,
            "name": self.name,
            "category": self.category,
            "snippet": self.snippet,
            "score": self.score,
        }


@dataclass
class SearchResponse:
    """Structured response container for full-text search results."""

    query: str
    total: int
    results: list[SearchResult]

    def to_dict(self) -> dict[str, Any]:
        return {
            "query": self.query,
            "total": self.total,
            "results": [r.to_dict() for r in self.results],
        }


def sanitize_fts5_query(query: str) -> str:
    """Sanitize user query string for safe SQLite FTS5 MATCH execution.

    Handles empty or whitespace queries by returning ''.
    Strips dangerous operators and special syntax characters that trigger FTS5 syntax errors:
    parentheses, unescaped quotes, colons (:), asterisks, carets (^), plus (+), etc.
    Wraps extracted words and phrases in double quotes, escaping embedded quotes,
    so that boolean operators (AND, OR, NOT) are matched literally rather than causing syntax errors.
    """
    if not query or not query.strip():
        return ""

    tokens = re.findall(r'"([^"]*)"|(\S+)', query)
    sanitized: list[str] = []

    for quoted, word in tokens:
        if quoted:
            cleaned = re.sub(r'[^\w\s\-\.]', ' ', quoted).strip()
            terms = [t.strip('.-_') for t in cleaned.split() if t.strip('.-_')]
            if terms:
                phrase_content = " ".join(terms).replace('"', '""')
                sanitized.append(f'"{phrase_content}"')
        else:
            cleaned = re.sub(r'[^\w\s\-\.]', ' ', word).strip()
            for term in cleaned.split():
                term_clean = term.strip('.-_')
                if term_clean:
                    escaped = term_clean.replace('"', '""')
                    sanitized.append(f'"{escaped}"')

    return " ".join(sanitized)


def ensure_search_index(conn: sqlite3.Connection) -> None:
    """Ensure the search_index virtual table and triggers exist in the SQLite connection."""
    conn.execute(
        """
        CREATE VIRTUAL TABLE IF NOT EXISTS search_index USING fts5(
            run_id UNINDEXED,
            span_id UNINDEXED,
            category UNINDEXED,
            name,
            content
        );
        """
    )
    conn.execute(
        """
        CREATE TRIGGER IF NOT EXISTS trg_decision_rationale_search_insert AFTER INSERT ON decision_rationale
        BEGIN
            DELETE FROM search_index WHERE span_id = new.span_id AND category = 'rationale';
            INSERT INTO search_index (run_id, span_id, category, name, content)
            VALUES (new.run_id, new.span_id, 'rationale', coalesce(new.node_name, 'rationale'), coalesce(new.reason, ''));
        END;
        """
    )
    conn.execute(
        """
        CREATE TRIGGER IF NOT EXISTS trg_decision_rationale_search_update AFTER UPDATE ON decision_rationale
        BEGIN
            DELETE FROM search_index WHERE span_id = old.span_id AND category = 'rationale';
            INSERT INTO search_index (run_id, span_id, category, name, content)
            VALUES (new.run_id, new.span_id, 'rationale', coalesce(new.node_name, 'rationale'), coalesce(new.reason, ''));
        END;
        """
    )
    conn.execute(
        """
        CREATE TRIGGER IF NOT EXISTS trg_decision_rationale_search_delete AFTER DELETE ON decision_rationale
        BEGIN
            DELETE FROM search_index WHERE span_id = old.span_id AND category = 'rationale';
        END;
        """
    )
    conn.execute(
        """
        CREATE TRIGGER IF NOT EXISTS trg_spans_search_delete AFTER DELETE ON spans
        BEGIN
            DELETE FROM search_index WHERE span_id = old.span_id;
        END;
        """
    )


def _resolve_connection(db_path: str | Path | sqlite3.Connection | None) -> tuple[sqlite3.Connection, bool]:
    """Helper resolving connection and indicating whether caller owns the connection."""
    if isinstance(db_path, sqlite3.Connection):
        ensure_search_index(db_path)
        return db_path, False
    conn = get_connection(db_path)
    ensure_search_index(conn)
    return conn, True


def _extract_prompt_messages(attrs: dict[str, Any], events: list[dict[str, Any]]) -> list[tuple[str, str]]:
    """Extract (role, text) prompt messages from span attributes and events."""
    messages: list[tuple[str, str]] = []

    # Check attributes
    for key in (
        "agentloupe.messages",
        "gen_ai.input.messages",
        "pydantic_ai.all_messages",
        "agentloupe.prompts",
    ):
        if key in attrs and attrs[key]:
            val = attrs[key]
            parsed = _parse_messages_raw(val)
            for r, c in parsed:
                if c.strip():
                    messages.append((r, c))
            if messages:
                return messages

    # Check span events
    for ev in events:
        ev_name = ev.get("name", "")
        if ev_name in ("gen_ai.content.prompt", "prompt"):
            ev_attrs = ev.get("attributes", {})
            content = ev_attrs.get("content") or ev_attrs.get("prompt")
            if content:
                parsed = _parse_messages_raw(content)
                for r, c in parsed:
                    if c.strip():
                        messages.append((r, c))
                if messages:
                    return messages

    # Fallback to gen_ai.prompt
    if "gen_ai.prompt" in attrs and attrs["gen_ai.prompt"]:
        parsed = _parse_messages_raw(attrs["gen_ai.prompt"])
        for r, c in parsed:
            if c.strip():
                messages.append((r, c))

    return messages


def _parse_messages_raw(val: Any) -> list[tuple[str, str]]:
    """Parse messages from string, list, or dict into [(role, content)]."""
    if val is None:
        return []

    if isinstance(val, str):
        trimmed = val.strip()
        if (trimmed.startswith("[") and trimmed.endswith("]")) or (
            trimmed.startswith("{") and trimmed.endswith("}")
        ):
            try:
                parsed = json.loads(trimmed)
                return _parse_messages_raw(parsed)
            except Exception:
                pass
        return [("user", trimmed)]

    if isinstance(val, list):
        res: list[tuple[str, str]] = []
        for item in val:
            if isinstance(item, list):
                res.extend(_parse_messages_raw(item))
            elif isinstance(item, dict):
                # PydanticAI parts
                if "parts" in item and isinstance(item["parts"], list):
                    role = str(item.get("role", "user"))
                    parts_txt = []
                    for p in item["parts"]:
                        if isinstance(p, dict):
                            c = p.get("content") or p.get("text") or p.get("prompt")
                            if c:
                                parts_txt.append(str(c))
                        elif isinstance(p, str):
                            parts_txt.append(p)
                    res.append((role, "\n".join(parts_txt)))
                # LangChain kwargs
                elif "kwargs" in item and isinstance(item["kwargs"], dict):
                    kw = item["kwargs"]
                    c = kw.get("content", "")
                    res.append(("user", str(c)))
                else:
                    role = str(item.get("role", "user"))
                    c = item.get("content") or item.get("text") or item.get("prompt") or ""
                    if isinstance(c, (dict, list)):
                        c = json.dumps(c)
                    res.append((role, str(c)))
            elif isinstance(item, str):
                res.append(("user", item))
        return res

    if isinstance(val, dict):
        role = str(val.get("role", "user"))
        c = val.get("content") or val.get("text") or val.get("prompt") or ""
        if isinstance(c, (dict, list)):
            c = json.dumps(c)
        return [(role, str(c))]

    return [("user", str(val))]


def _extract_completion(attrs: dict[str, Any], events: list[dict[str, Any]]) -> str | None:
    """Extract completion text from span attributes or events."""
    for key in (
        "agentloupe.completion",
        "final_result",
        "gen_ai.content.completion",
        "gen_ai.output.messages",
    ):
        if key in attrs and attrs[key]:
            val = attrs[key]
            if isinstance(val, str):
                trimmed = val.strip()
                if (trimmed.startswith("[") and trimmed.endswith("]")) or (
                    trimmed.startswith("{") and trimmed.endswith("}")
                ):
                    try:
                        parsed = json.loads(trimmed)
                        messages = _parse_messages_raw(parsed)
                        for r, c in reversed(messages):
                            if r in ("assistant", "ai", "model"):
                                return c
                        if messages:
                            return messages[-1][1]
                    except Exception:
                        pass
                return trimmed
            elif isinstance(val, (list, dict)):
                messages = _parse_messages_raw(val)
                for r, c in reversed(messages):
                    if r in ("assistant", "ai", "model"):
                        return c
                if messages:
                    return messages[-1][1]

    for ev in events:
        name = ev.get("name", "")
        if name in ("gen_ai.content.completion", "gen_ai.content.first_chunk"):
            ev_attrs = ev.get("attributes", {})
            c = ev_attrs.get("content")
            if c and isinstance(c, str):
                return c

    return None


def _extract_tool_info(
    name: str,
    kind: str,
    attrs: dict[str, Any],
    events: list[dict[str, Any]],
) -> tuple[str, str | None, str | None] | None:
    """Detect if span is a tool call and extract (tool_name, arguments_str, output_str)."""
    is_tool = (
        kind in ("TOOL", "SpanKind.TOOL", "client", "server")
        or attrs.get("gen_ai.operation.name") == "execute_tool"
        or "gen_ai.tool.name" in attrs
        or "agentloupe.mcp.tool_name" in attrs
        or "tool_name" in attrs
        or "agentloupe.mcp.arguments" in attrs
        or name.startswith("mcp.tool_")
        or name.startswith("tool_")
        or "tool" in name.lower()
    )
    if not is_tool:
        return None

    tool_name = (
        attrs.get("gen_ai.tool.name")
        or attrs.get("agentloupe.mcp.tool_name")
        or attrs.get("tool_name")
        or name
    )
    tool_args = (
        attrs.get("agentloupe.mcp.arguments")
        or attrs.get("tool_arguments")
        or attrs.get("arguments")
        or attrs.get("args")
    )
    tool_output = (
        attrs.get("agentloupe.mcp.result")
        or attrs.get("gen_ai.tool.result")
        or attrs.get("tool_result")
        or attrs.get("tool_output")
        or attrs.get("output")
        or attrs.get("agentloupe.output")
    )

    args_str = None
    if tool_args is not None:
        args_str = json.dumps(tool_args) if isinstance(tool_args, (dict, list)) else str(tool_args)

    output_str = None
    if tool_output is not None:
        output_str = json.dumps(tool_output) if isinstance(tool_output, (dict, list)) else str(tool_output)

    return str(tool_name), args_str, output_str


def index_tool_call(
    run_id: str,
    span_id: str,
    tool_name: str,
    arguments: Any = None,
    output: Any = None,
    db_path: str | Path | sqlite3.Connection | None = None,
) -> int:
    """Index a tool call with tool name, arguments, and output truncated to 500 chars."""
    conn, close_after = _resolve_connection(db_path)
    try:
        parts: list[str] = [f"Tool: {tool_name}"]
        if arguments is not None:
            args_str = json.dumps(arguments) if isinstance(arguments, (dict, list)) else str(arguments)
            parts.append(f"Arguments: {args_str}")
        if output is not None:
            out_str = json.dumps(output) if isinstance(output, (dict, list)) else str(output)
            # Truncate strictly to MAX_TOOL_OUTPUT_LENGTH characters
            parts.append(f"Output: {out_str[:MAX_TOOL_OUTPUT_LENGTH]}")

        content = "\n".join(parts)
        with conn:
            conn.execute(
                "DELETE FROM search_index WHERE span_id = ? AND category = 'tool';",
                (span_id,),
            )
            conn.execute(
                """
                INSERT INTO search_index (run_id, span_id, category, name, content)
                VALUES (?, ?, 'tool', ?, ?);
                """,
                (run_id, span_id, tool_name, content),
            )
        return 1
    finally:
        if close_after:
            conn.close()


def index_decision_rationale(
    rationale: Any,
    db_path: str | Path | sqlite3.Connection | None = None,
) -> int:
    """Index a decision rationale record into the full-text search index."""
    conn, close_after = _resolve_connection(db_path)
    try:
        if isinstance(rationale, dict):
            span_id = str(rationale.get("span_id", ""))
            run_id = str(rationale.get("run_id", ""))
            node_name = rationale.get("node_name") or "decision_rationale"
            reason = rationale.get("reason", "")
            edge = rationale.get("selected_edge")
        else:
            span_id = str(getattr(rationale, "span_id", ""))
            run_id = str(getattr(rationale, "run_id", ""))
            node_name = getattr(rationale, "node_name", None) or "decision_rationale"
            reason = getattr(rationale, "reason", "") or ""
            edge = getattr(rationale, "selected_edge", None)

        content = f"{reason} -> {edge}" if edge else str(reason)
        with conn:
            conn.execute(
                "DELETE FROM search_index WHERE span_id = ? AND category = 'rationale';",
                (span_id,),
            )
            conn.execute(
                """
                INSERT INTO search_index (run_id, span_id, category, name, content)
                VALUES (?, ?, 'rationale', ?, ?);
                """,
                (run_id, span_id, str(node_name), content),
            )
        return 1
    finally:
        if close_after:
            conn.close()


def index_span(
    span_data: Any,
    db_path: str | Path | sqlite3.Connection | None = None,
) -> int:
    """Index an individual span across all applicable categories (span, prompt, completion, tool, rationale)."""
    return index_spans([span_data], db_path=db_path)


def index_spans(
    spans: Sequence[Any],
    db_path: str | Path | sqlite3.Connection | None = None,
) -> int:
    """Index a collection of spans (OTel ReadableSpan or dict/row representations)."""
    if not spans:
        return 0

    conn, close_after = _resolve_connection(db_path)
    inserted_count = 0
    try:
        index_rows: list[tuple[str, str, str, str, str]] = []
        span_ids_to_clear: set[str] = set()

        for span in spans:
            # Normalize span attributes, name, ids, kind, events
            if hasattr(span, "context") and hasattr(span, "name"):
                # OTel ReadableSpan
                trace_id_str = f"{span.context.trace_id:032x}"
                span_id_str = f"{span.context.span_id:016x}"
                span_name = span.name
                kind_str = span.kind.name if hasattr(span.kind, "name") else str(span.kind)
                attrs = dict(span.attributes or {})
                run_id = str(attrs.get("agentloupe.run_id") or trace_id_str)
                events = [
                    {
                        "name": ev.name,
                        "attributes": dict(ev.attributes or {}),
                    }
                    for ev in getattr(span, "events", [])
                ]
                status_desc = span.status.description if hasattr(span, "status") and span.status else ""
            elif isinstance(span, tuple):
                # Row tuple from save_span_rows:
                # trace_id_str, span_id_str, parent_id_str, name, kind_str, start, end, status, status_msg, res_json, attrs_json
                trace_id_str = str(span[0])
                span_id_str = str(span[1])
                span_name = str(span[3])
                kind_str = str(span[4])
                status_desc = str(span[8] or "")
                attrs_json = span[10] if len(span) > 10 else "{}"
                try:
                    attrs = json.loads(attrs_json) if isinstance(attrs_json, str) else dict(attrs_json)
                except Exception:
                    attrs = {}
                run_id = str(attrs.get("agentloupe.run_id") or trace_id_str)
                events = []
            elif isinstance(span, dict):
                span_id_str = str(span.get("span_id", ""))
                trace_id_str = str(span.get("trace_id", span_id_str))
                span_name = str(span.get("name", "span"))
                kind_str = str(span.get("kind", "INTERNAL"))
                status_desc = str(span.get("status_message") or "")
                raw_attrs = span.get("attributes") or span.get("attributes_json") or {}
                if isinstance(raw_attrs, str):
                    try:
                        attrs = json.loads(raw_attrs)
                    except Exception:
                        attrs = {}
                else:
                    attrs = dict(raw_attrs)
                run_id = str(attrs.get("agentloupe.run_id") or span.get("run_id") or trace_id_str)
                events = span.get("events", [])
            else:
                # Fallback object
                span_id_str = str(getattr(span, "span_id", ""))
                trace_id_str = str(getattr(span, "trace_id", span_id_str))
                span_name = str(getattr(span, "name", "span"))
                kind_str = str(getattr(span, "kind", "INTERNAL"))
                status_desc = str(getattr(span, "status_message", ""))
                attrs = dict(getattr(span, "attributes", {}))
                run_id = str(attrs.get("agentloupe.run_id") or trace_id_str)
                events = getattr(span, "events", [])

            span_ids_to_clear.add(span_id_str)
            node_name = attrs.get("agentloupe.node.name") or attrs.get("gen_ai.agent.name")

            # 1. Category: span
            span_content_parts = [span_name]
            if node_name:
                span_content_parts.append(f"Node: {node_name}")
            if status_desc:
                span_content_parts.append(f"Status: {status_desc}")
            index_rows.append((run_id, span_id_str, "span", span_name, " ".join(span_content_parts)))

            # 2. Category: prompt
            prompt_msgs = _extract_prompt_messages(attrs, events)
            for role, msg_text in prompt_msgs:
                if msg_text and msg_text.strip():
                    index_rows.append((run_id, span_id_str, "prompt", f"{span_name}:{role}", msg_text.strip()))

            # 3. Category: completion
            completion = _extract_completion(attrs, events)
            if completion and completion.strip():
                index_rows.append((run_id, span_id_str, "completion", f"{span_name}:completion", completion.strip()))

            # 4. Category: tool
            tool_info = _extract_tool_info(span_name, kind_str, attrs, events)
            if tool_info is not None:
                tool_name, tool_args, tool_output = tool_info
                parts = [f"Tool: {tool_name}"]
                if tool_args:
                    parts.append(f"Arguments: {tool_args}")
                if tool_output:
                    # Truncate output to MAX_TOOL_OUTPUT_LENGTH
                    parts.append(f"Output: {str(tool_output)[:MAX_TOOL_OUTPUT_LENGTH]}")
                index_rows.append((run_id, span_id_str, "tool", tool_name, "\n".join(parts)))

            # 5. Category: rationale
            reason = attrs.get("agentloupe.decision.reason")
            selected_edge = attrs.get("agentloupe.decision.selected_edge")
            if not reason and "final_result" in attrs:
                from agentloupe.capture.rationale import extract_decision_rationale
                r = extract_decision_rationale(attrs["final_result"])
                if r.has_rationale:
                    reason, selected_edge = r.reason, r.selected_edge
            if not reason and "agentloupe.output" in attrs:
                from agentloupe.capture.rationale import extract_decision_rationale
                r = extract_decision_rationale(attrs["agentloupe.output"])
                if r.has_rationale:
                    reason, selected_edge = r.reason, r.selected_edge

            if reason:
                rationale_content = f"{reason} -> {selected_edge}" if selected_edge else str(reason)
                r_node = node_name or span_name
                index_rows.append((run_id, span_id_str, "rationale", str(r_node), rationale_content))

        with conn:
            for s_id in span_ids_to_clear:
                conn.execute("DELETE FROM search_index WHERE span_id = ?;", (s_id,))
            if index_rows:
                conn.executemany(
                    """
                    INSERT INTO search_index (run_id, span_id, category, name, content)
                    VALUES (?, ?, ?, ?, ?);
                    """,
                    index_rows,
                )
                inserted_count = len(index_rows)
        return inserted_count
    finally:
        if close_after:
            conn.close()


def index_span_rows(
    span_rows: list[tuple[Any, ...]],
    event_rows: list[tuple[Any, ...]] | None = None,
    db_path: str | Path | sqlite3.Connection | None = None,
) -> int:
    """Index span rows and associated event rows directly during ingestion."""
    if not span_rows:
        return 0

    # Group events by span_id
    events_by_span: dict[str, list[dict[str, Any]]] = {}
    if event_rows:
        for ev in event_rows:
            s_id = str(ev[0])
            name = str(ev[1])
            attrs_json = ev[3] if len(ev) > 3 else "{}"
            try:
                ev_attrs = json.loads(attrs_json) if isinstance(attrs_json, str) else dict(attrs_json)
            except Exception:
                ev_attrs = {}
            events_by_span.setdefault(s_id, []).append({"name": name, "attributes": ev_attrs})

    span_dicts: list[dict[str, Any]] = []
    for r in span_rows:
        trace_id_str = str(r[0])
        span_id_str = str(r[1])
        span_name = str(r[3])
        kind_str = str(r[4])
        status_msg = str(r[8] or "")
        attrs_json = r[10] if len(r) > 10 else "{}"
        try:
            attrs = json.loads(attrs_json) if isinstance(attrs_json, str) else dict(attrs_json)
        except Exception:
            attrs = {}

        span_dicts.append({
            "trace_id": trace_id_str,
            "span_id": span_id_str,
            "name": span_name,
            "kind": kind_str,
            "status_message": status_msg,
            "attributes": attrs,
            "events": events_by_span.get(span_id_str, []),
        })

    return index_spans(span_dicts, db_path=db_path)


def reindex_all(db_path: str | Path | sqlite3.Connection | None = None) -> int:
    """Completely re-index all stored spans and decision rationales in the database."""
    conn, close_after = _resolve_connection(db_path)
    total_indexed = 0
    try:
        with conn:
            conn.execute("DELETE FROM search_index;")

        # 1. Fetch all events grouped by span_id
        events_by_span: dict[str, list[dict[str, Any]]] = {}
        try:
            cur_events = conn.execute("SELECT span_id, name, attributes_json FROM span_events ORDER BY id ASC;")
            for s_id, ev_name, ev_attrs_json in cur_events.fetchall():
                try:
                    ev_attrs = json.loads(ev_attrs_json) if ev_attrs_json else {}
                except Exception:
                    ev_attrs = {}
                events_by_span.setdefault(str(s_id), []).append({"name": str(ev_name), "attributes": ev_attrs})
        except Exception as exc:
            logger.debug("Could not fetch span events for reindexing: %s", exc)

        # 2. Fetch all spans
        span_dicts: list[dict[str, Any]] = []
        try:
            cur_spans = conn.execute(
                """
                SELECT trace_id, span_id, name, kind, status_message, attributes_json, run_id
                FROM spans
                ORDER BY start_time ASC;
                """
            )
            for row in cur_spans.fetchall():
                s_id = str(row[1])
                raw_attrs = row[5]
                try:
                    attrs = json.loads(raw_attrs) if raw_attrs else {}
                except Exception:
                    attrs = {}
                span_dicts.append({
                    "trace_id": str(row[0]),
                    "span_id": s_id,
                    "name": str(row[2]),
                    "kind": str(row[3]),
                    "status_message": str(row[4] or ""),
                    "attributes": attrs,
                    "run_id": str(row[6] or row[0]),
                    "events": events_by_span.get(s_id, []),
                })
        except Exception as exc:
            logger.debug("Could not fetch spans for reindexing: %s", exc)

        if span_dicts:
            total_indexed += index_spans(span_dicts, db_path=conn)

        # 3. Fetch all decision rationales
        try:
            cur_rat = conn.execute(
                """
                SELECT span_id, run_id, node_name, selected_edge, reason
                FROM decision_rationale;
                """
            )
            for r_row in cur_rat.fetchall():
                total_indexed += index_decision_rationale(
                    {
                        "span_id": str(r_row[0]),
                        "run_id": str(r_row[1]),
                        "node_name": str(r_row[2]) if r_row[2] is not None else None,
                        "selected_edge": str(r_row[3]) if r_row[3] is not None else None,
                        "reason": str(r_row[4]) if r_row[4] is not None else None,
                    },
                    db_path=conn,
                )
        except Exception as exc:
            logger.debug("Could not fetch decision rationales for reindexing: %s", exc)

        return total_indexed
    finally:
        if close_after:
            conn.close()


def search(
    query: str,
    run_id: str | None = None,
    category: str | None = None,
    limit: int = 50,
    db_path: str | Path | sqlite3.Connection | None = None,
) -> SearchResponse:
    """Full-text lexical search query using SQLite FTS5 MATCH with BM25 ranking.

    Returns ranked results with highlighted snippet and BM25 relevance score.
    Gracefully returns empty results for empty, whitespace, or invalid syntax queries.
    """
    clean_query = query.strip() if query else ""
    if not clean_query:
        return SearchResponse(query=query, total=0, results=[])

    sanitized = sanitize_fts5_query(clean_query)
    if not sanitized:
        return SearchResponse(query=query, total=0, results=[])

    conn, close_after = _resolve_connection(db_path)
    try:
        # Build query filters
        clauses = ["search_index MATCH ?"]
        params: list[Any] = [sanitized]

        if run_id and run_id.strip():
            clauses.append("run_id = ?")
            params.append(run_id.strip())

        if category and category.strip():
            clauses.append("category = ?")
            params.append(category.strip())

        where_sql = " AND ".join(clauses)

        # Get total matching count
        count_sql = f"SELECT count(*) FROM search_index WHERE {where_sql};"
        total_matches = 0
        try:
            total_matches = conn.execute(count_sql, params).fetchone()[0]
        except Exception as exc:
            logger.debug("Error counting search results: %s", exc)

        # Query with snippet and BM25 rank ordering
        select_sql = f"""
            SELECT
                run_id,
                span_id,
                name,
                category,
                snippet(search_index, -1, '<mark>', '</mark>', '...', 15) AS match_snippet,
                rank AS score,
                content
            FROM search_index
            WHERE {where_sql}
            ORDER BY rank ASC
            LIMIT ?;
        """
        query_params = list(params)
        query_params.append(max(1, limit))

        results: list[SearchResult] = []
        try:
            cur = conn.execute(select_sql, query_params)
            for row in cur.fetchall():
                r_id = str(row[0])
                s_id = str(row[1])
                r_name = str(row[2])
                r_cat = str(row[3])
                r_snippet = str(row[4] or "")
                raw_rank = float(row[5]) if row[5] is not None else 0.0
                r_content = str(row[6] or "")

                if not r_snippet:
                    r_snippet = r_content[:120]

                # FTS5 rank is negative Okapi BM25 score; convert to positive relevance score
                score = abs(float(raw_rank))

                results.append(
                    SearchResult(
                        run_id=r_id,
                        span_id=s_id,
                        name=r_name,
                        category=r_cat,
                        snippet=r_snippet,
                        score=score,
                    )
                )
        except sqlite3.OperationalError as exc:
            logger.warning("FTS5 query execution failed for query '%s' (sanitized: '%s'): %s", clean_query, sanitized, exc)
            return SearchResponse(query=query, total=0, results=[])

        return SearchResponse(
            query=query,
            total=total_matches,
            results=results,
        )
    finally:
        if close_after:
            conn.close()
