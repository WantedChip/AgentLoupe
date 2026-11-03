"""Tests for sub-phase v0.6.3: Full-Text Search Backend (SQLite FTS5 + Okapi BM25)."""

import json
from pathlib import Path
import sqlite3
import pytest
from fastapi.testclient import TestClient

from agentloupe.capture.rationale import DecisionRationale
from agentloupe.otel.sqlite_exporter import SQLiteSpanExporter
from agentloupe.search.indexer import (
    MAX_TOOL_OUTPUT_LENGTH,
    SearchResult,
    SearchResponse,
    ensure_search_index,
    index_decision_rationale,
    index_span,
    index_spans,
    index_tool_call,
    reindex_all,
    sanitize_fts5_query,
    search,
)
from agentloupe.server.app import create_app, save_span_rows
from agentloupe.storage.db import get_connection, init_db, insert_decision_rationale


@pytest.fixture
def temp_db(tmp_path: Path) -> Path:
    """Create a clean SQLite database initialized with schema."""
    db_file = tmp_path / "test_search.db"
    init_db(db_file)
    return db_file


@pytest.fixture
def client(temp_db: Path) -> TestClient:
    """FastAPI TestClient with temporary database."""
    app = create_app(db_path=temp_db)
    return TestClient(app)


def test_keyword_in_decision_rationale_returns_correct_run_and_span(temp_db: Path) -> None:
    """A keyword that appears only inside decision-rationale text returns correct run and span."""
    # Insert a rationale with a distinct keyword
    insert_decision_rationale(
        {
            "span_id": "span-rat-100",
            "run_id": "run-rat-1",
            "node_name": "router_agent",
            "selected_edge": "retry_backoff",
            "reason": "Exponential backoff recalibration triggered due to upstream HTTP 429 rate limit",
            "confidence": 0.98,
        },
        db_path=temp_db,
    )

    # Search for the distinct rationale keyword
    res = search("recalibration", db_path=temp_db)
    assert res.total >= 1
    assert len(res.results) >= 1

    first = res.results[0]
    assert first.run_id == "run-rat-1"
    assert first.span_id == "span-rat-100"
    assert first.category == "rationale"
    assert "<mark>recalibration</mark>" in first.snippet
    assert first.score > 0.0


def test_bm25_relevance_ordering(temp_db: Path) -> None:
    """BM25 relevance ranking ensures concentrated/rarer matches outrank weaker ones."""
    conn = get_connection(temp_db)
    try:
        # Weak match: term occurs once in long text with filler words
        conn.execute(
            """
            INSERT INTO search_index (run_id, span_id, category, name, content)
            VALUES (?, ?, ?, ?, ?);
            """,
            (
                "run-bm25",
                "span-weak",
                "prompt",
                "agent_node",
                "The system was operating normally and happened to observe a single anomaly occurring during verification phase",
            ),
        )

        # Strong match: term occurs multiple times in high concentration
        conn.execute(
            """
            INSERT INTO search_index (run_id, span_id, category, name, content)
            VALUES (?, ?, ?, ?, ?);
            """,
            (
                "run-bm25",
                "span-strong",
                "prompt",
                "anomaly_detector",
                "anomaly anomaly anomaly confirmed in execution trace",
            ),
        )
        conn.commit()
    finally:
        conn.close()

    res = search("anomaly", db_path=temp_db)
    assert res.total == 2
    # Strong match must outrank weak match
    assert res.results[0].span_id == "span-strong"
    assert res.results[1].span_id == "span-weak"
    # Score of strong match should be higher
    assert res.results[0].score >= res.results[1].score


def test_automatic_indexing_on_span_write_without_manual_trigger(temp_db: Path) -> None:
    """Writing a new run/span via save_span_rows makes it searchable without manual reindexing."""
    run_id = "run-auto-1"
    span_id = "span-auto-42"
    trace_id = "00000000000000000000000000000001"

    attrs = {
        "agentloupe.run_id": run_id,
        "agentloupe.node.name": "code_evaluator",
        "agentloupe.messages": [
            {"role": "user", "content": "Please synthesize the Fibonacci quantum sequence"}
        ],
        "final_result": "Here is the Fibonacci sequence implementation in Python",
    }
    attrs_json = json.dumps(attrs)

    span_rows = [
        (
            trace_id,
            span_id,
            None,
            "evaluator_node",
            "INTERNAL",
            1_700_000_000_000_000_000,
            1_700_000_001_000_000_000,
            "OK",
            None,
            "{}",
            attrs_json,
        )
    ]

    # Write span rows directly using the standard ingestion chokepoint
    save_span_rows(db_path=temp_db, span_rows=span_rows, event_rows=[])

    # Search immediately without any manual reindex step
    res_prompt = search("Fibonacci quantum", db_path=temp_db)
    assert res_prompt.total >= 1
    assert any(r.span_id == span_id for r in res_prompt.results)

    # Search for completion
    res_comp = search("implementation in Python", db_path=temp_db)
    assert res_comp.total >= 1
    assert any(r.span_id == span_id for r in res_comp.results)


def test_tool_call_name_args_and_truncated_output(temp_db: Path) -> None:
    """Tool call name and args are indexed; tool output is strictly truncated to 500 chars."""
    run_id = "run-tool-test"
    span_id = "span-tool-99"

    # Construct tool output with 400 chars of initial text + 300 chars of tail text
    # The tail text contains a secret canary word that must NOT be indexed
    canary_word = "SECRET_CANARY_OVER_500_CHARS_LONG"
    long_output = "Initial valid tool output summary " * 15  # ~510 characters
    long_output += f" {canary_word} end of tool output"

    assert len(long_output) > 500
    assert canary_word in long_output[500:]

    index_tool_call(
        run_id=run_id,
        span_id=span_id,
        tool_name="web_browser_search",
        arguments={"query": "latest frontier LLM models", "max_results": 10},
        output=long_output,
        db_path=temp_db,
    )

    # 1. Tool name is searchable
    res_name = search("web_browser_search", db_path=temp_db)
    assert res_name.total >= 1
    assert res_name.results[0].span_id == span_id

    # 2. Tool arguments are searchable
    res_args = search("latest frontier", db_path=temp_db)
    assert res_args.total >= 1
    assert res_args.results[0].span_id == span_id

    # 3. Tool output prefix within 500 chars is searchable
    res_prefix = search("Initial valid tool output", db_path=temp_db)
    assert res_prefix.total >= 1
    assert res_prefix.results[0].span_id == span_id

    # 4. Canary word located past 500 characters is NOT indexed
    res_canary = search(canary_word, db_path=temp_db)
    assert res_canary.total == 0
    assert len(res_canary.results) == 0


def test_empty_zero_match_and_special_syntax_resilience(temp_db: Path) -> None:
    """Empty query, zero match query, and special character syntax never trigger errors."""
    # 1. Empty and whitespace queries
    assert search("", db_path=temp_db).total == 0
    assert search("   ", db_path=temp_db).total == 0
    assert search("\t\n", db_path=temp_db).total == 0

    # 2. Zero match query
    res_zero = search("nonexistent_term_xyz_12345", db_path=temp_db)
    assert res_zero.total == 0
    assert res_zero.results == []

    # 3. Dangerous FTS5 special character queries that would normally crash raw FTS5
    dangerous_inputs = [
        '"',
        '""',
        '"""',
        "(",
        ")",
        "()",
        "AND",
        "OR",
        "NOT",
        "AND OR NOT",
        "foo*",
        "col:value",
        "syntax error: near (",
        'test "unterminated quote',
        "SELECT * FROM spans;",
        "price $100 & % # @ !",
        "a + b - c",
        "---",
        "***",
        "test (AND (OR NOT))",
    ]

    for query_str in dangerous_inputs:
        res = search(query_str, db_path=temp_db)
        # Must return valid SearchResponse object without raising sqlite3.OperationalError
        assert isinstance(res, SearchResponse)
        assert res.query == query_str
        assert isinstance(res.total, int)
        assert isinstance(res.results, list)


def test_api_search_endpoint(client: TestClient, temp_db: Path) -> None:
    """FastAPI GET /api/search endpoint returns structured BM25 results and supports filters."""
    # Seed index with records
    insert_decision_rationale(
        {
            "span_id": "span-api-1",
            "run_id": "run-alpha",
            "node_name": "agent_supervisor",
            "selected_edge": "execute",
            "reason": "Supervisor routed task to specialist agent for code generation",
            "confidence": 0.95,
        },
        db_path=temp_db,
    )
    insert_decision_rationale(
        {
            "span_id": "span-api-2",
            "run_id": "run-beta",
            "node_name": "agent_supervisor",
            "selected_edge": "defer",
            "reason": "Supervisor deferred action pending user approval",
            "confidence": 0.88,
        },
        db_path=temp_db,
    )

    # 1. Standard search query
    resp = client.get("/api/search?q=specialist")
    assert resp.status_code == 200
    data = resp.json()
    assert data["query"] == "specialist"
    assert data["total"] == 1
    assert data["results"][0]["span_id"] == "span-api-1"
    assert data["results"][0]["run_id"] == "run-alpha"
    assert data["results"][0]["category"] == "rationale"
    assert "score" in data["results"][0]

    # 2. Filter by run_id
    resp_alpha = client.get("/api/search?q=supervisor&run_id=run-alpha")
    assert resp_alpha.status_code == 200
    data_alpha = resp_alpha.json()
    assert data_alpha["total"] == 1
    assert data_alpha["results"][0]["run_id"] == "run-alpha"

    resp_beta = client.get("/api/search?q=supervisor&run_id=run-beta")
    assert resp_beta.status_code == 200
    data_beta = resp_beta.json()
    assert data_beta["total"] == 1
    assert data_beta["results"][0]["run_id"] == "run-beta"

    # 3. Empty query returns 200 with empty list
    resp_empty = client.get("/api/search?q=")
    assert resp_empty.status_code == 200
    assert resp_empty.json() == {"query": "", "total": 0, "results": []}

    # 4. Special syntax resilience via HTTP endpoint
    resp_syntax = client.get("/api/search?q=AND%20OR%20NOT%20(%22%22)")
    assert resp_syntax.status_code == 200
    assert "total" in resp_syntax.json()


def test_reindex_all_backfill(temp_db: Path) -> None:
    """reindex_all backfills the search_index from existing raw spans and rationales."""
    conn = get_connection(temp_db)
    try:
        # Insert raw span directly
        conn.execute(
            """
            INSERT INTO spans (
                trace_id, span_id, parent_span_id, name, kind,
                start_time, end_time, status, status_message,
                resource_json, attributes_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                "trace-reindex",
                "span-reindex-1",
                None,
                "data_transformer",
                "INTERNAL",
                1_700_000_000,
                1_700_001_000,
                "OK",
                None,
                "{}",
                json.dumps({
                    "agentloupe.run_id": "run-reindex",
                    "agentloupe.messages": [{"role": "user", "content": "Extract quarterly revenue data"}],
                    "agentloupe.completion": "Quarterly revenue grew by 15 percent",
                }),
            ),
        )
        # Clear search index manually to simulate an unindexed legacy database
        conn.execute("DELETE FROM search_index;")
        conn.commit()
    finally:
        conn.close()

    # Verify search returns 0 matches prior to reindex
    assert search("quarterly revenue", db_path=temp_db).total == 0

    # Execute reindex_all
    indexed_count = reindex_all(db_path=temp_db)
    assert indexed_count > 0

    # Verify content is now fully findable
    res = search("quarterly revenue", db_path=temp_db)
    assert res.total >= 1
    assert any(r.span_id == "span-reindex-1" for r in res.results)


def test_sqlite_exporter_automatic_indexing(temp_db: Path) -> None:
    """Spans exported via SQLiteSpanExporter are automatically indexed and searchable."""
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor

    exporter = SQLiteSpanExporter(db_path=temp_db)
    provider = TracerProvider(resource=Resource.create({"service.name": "test-service"}))
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    tracer = provider.get_tracer("test-search-tracer")

    with tracer.start_as_current_span("planner_node") as span:
        span_ctx = span.get_span_context()
        span_id_hex = f"{span_ctx.span_id:016x}"
        span.set_attribute("agentloupe.run_id", "run-exporter-test")
        span.set_attribute(
            "agentloupe.messages",
            json.dumps([{"role": "user", "content": "Analyze the astrophysical neutrino flux"}]),
        )
        span.set_attribute("final_result", "Neutrino flux conforms to expected power law spectrum")
        span.set_attribute("agentloupe.decision.reason", "Astrophysical model selected due to high energy cutoff")
        span.set_attribute("agentloupe.decision.selected_edge", "power_law_fit")

    exporter.shutdown()

    # Search for prompt term
    res_prompt = search("astrophysical neutrino", db_path=temp_db)
    assert res_prompt.total >= 1
    assert any(r.span_id == span_id_hex for r in res_prompt.results)

    # Search for completion term
    res_comp = search("power law spectrum", db_path=temp_db)
    assert res_comp.total >= 1
    assert any(r.span_id == span_id_hex for r in res_comp.results)

    # Search for decision rationale term
    res_rat = search("high energy cutoff", db_path=temp_db)
    assert res_rat.total >= 1
    assert any(r.span_id == span_id_hex for r in res_rat.results)


def test_span_deletion_cleans_up_search_index(temp_db: Path) -> None:
    """When a span is deleted from SQLite, its FTS search index entries are removed via trigger."""
    conn = get_connection(temp_db)
    try:
        conn.execute(
            """
            INSERT INTO spans (
                trace_id, span_id, parent_span_id, name, kind,
                start_time, end_time, status, status_message,
                resource_json, attributes_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                "trace-del",
                "span-del-1",
                None,
                "temp_span",
                "INTERNAL",
                1_700_000_000,
                1_700_001_000,
                "OK",
                None,
                "{}",
                json.dumps({
                    "agentloupe.run_id": "run-del",
                    "agentloupe.messages": [{"role": "user", "content": "Ephemeral secret message to be deleted"}],
                }),
            ),
        )
        conn.commit()
    finally:
        conn.close()

    # Index span
    reindex_all(db_path=temp_db)
    assert search("ephemeral secret", db_path=temp_db).total >= 1

    # Delete span from spans table
    conn = get_connection(temp_db)
    try:
        conn.execute("DELETE FROM spans WHERE span_id = ?;", ("span-del-1",))
        conn.commit()
    finally:
        conn.close()

    # Trigger should have cleaned up the search index
    assert search("ephemeral secret", db_path=temp_db).total == 0


def test_category_filtering(temp_db: Path) -> None:
    """Search correctly filters by category (prompt, completion, tool, rationale, span)."""
    index_tool_call(
        run_id="run-cat-1",
        span_id="span-cat-tool",
        tool_name="weather_station",
        arguments={"location": "San Francisco"},
        output="Temperature is 65F with sunny skies",
        db_path=temp_db,
    )
    insert_decision_rationale(
        {
            "span_id": "span-cat-rat",
            "run_id": "run-cat-1",
            "node_name": "weather_router",
            "selected_edge": "fetch_weather",
            "reason": "User requested San Francisco current temperature",
            "confidence": 0.99,
        },
        db_path=temp_db,
    )

    # Both contain 'San Francisco'
    res_all = search("San Francisco", db_path=temp_db)
    assert res_all.total == 2

    # Filter by category='tool'
    res_tool = search("San Francisco", category="tool", db_path=temp_db)
    assert res_tool.total == 1
    assert res_tool.results[0].category == "tool"
    assert res_tool.results[0].span_id == "span-cat-tool"

    # Filter by category='rationale'
    res_rat = search("San Francisco", category="rationale", db_path=temp_db)
    assert res_rat.total == 1
    assert res_rat.results[0].category == "rationale"
    assert res_rat.results[0].span_id == "span-cat-rat"

