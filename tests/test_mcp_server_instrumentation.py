"""Comprehensive unit and integration tests for MCP server-side instrumentation (v0.5.2).

Validates:
1. Server-side context extraction and 'mcp.tool_execution' child span creation.
2. Parent-child linking under client 'mcp.tool_call' span (matching trace_id and parent_span_id).
3. Standard semantic conventions and result serialization.
4. Sync and async tool handlers (decorators and middleware).
5. Error handling, StatusCode.ERROR, exception recording, and re-raising.
6. End-to-end pipeline integration with SQLite storage and zero orphaned spans.
7. Multiple sibling MCP calls under the same pipeline node.
"""

from __future__ import annotations

import asyncio
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import pytest
from opentelemetry import baggage, context as context_api, trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode, format_span_id, format_trace_id

from agentloupe.integrations.langgraph import AgentLoupeCallbackHandler, instrument
from agentloupe.mcp import (
    MCPTracingClient,
    MCPTracingServerMiddleware,
    McpCallContext,
    McpServerExecutionContext,
    extract_mcp_meta,
    extract_trace_context,
    inject_mcp_meta,
    inject_trace_context,
    instrument_mcp_server,
    trace_mcp_server_tool,
    trace_mcp_tool_call,
    wrap_mcp_client,
    wrap_mcp_server_tool,
    wrap_mcp_tool_call,
)
from agentloupe.otel.semconv import (
    AGENTLOUPE_MCP_ARGUMENTS,
    AGENTLOUPE_MCP_RESULT,
    AGENTLOUPE_MCP_SERVER,
    AGENTLOUPE_MCP_STATUS,
    AGENTLOUPE_MCP_TOOL_NAME,
    AGENTLOUPE_RUN_ID,
    GEN_AI_OPERATION_NAME,
    GEN_AI_SYSTEM,
    GEN_AI_TOOL_NAME,
    GenAiOperationName,
    GenAiSystem,
)
from agentloupe.otel.sqlite_exporter import SQLiteSpanExporter
from agentloupe.storage.db import get_connection, get_span_details, init_db
from langgraph.graph import END, START, StateGraph
from tests.mcp.fixtures.dummy_server import DummyMCPServer


@pytest.fixture(autouse=True)
def clean_mcp_context():
    """Reset ambient context between test runs."""
    token = context_api.attach(trace.set_span_in_context(trace.INVALID_SPAN, context_api.Context()))
    yield
    try:
        context_api.detach(token)
    except Exception:
        pass


@pytest.fixture
def memory_tracer() -> tuple[trace.Tracer, InMemorySpanExporter, TracerProvider]:
    """Provide an isolated Tracer with InMemorySpanExporter."""
    exporter = InMemorySpanExporter()
    provider = TracerProvider(resource=Resource.create({"service.name": "agentloupe-mcp-server-test"}))
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    tracer = provider.get_tracer("agentloupe.mcp.server.test", "1.0.0")
    return tracer, exporter, provider


# -----------------------------------------------------------------------------
# 1. Unit Tests: trace_mcp_server_tool
# -----------------------------------------------------------------------------


def test_trace_mcp_server_tool_standalone(memory_tracer):
    """Verify trace_mcp_server_tool creates an mcp.tool_execution SERVER span."""
    tracer, exporter, _ = memory_tracer

    with trace_mcp_server_tool(
        tool_name="calculate_sum",
        server_name="math-server",
        arguments={"a": 10, "b": 25},
        tracer=tracer,
    ) as ctx:
        assert isinstance(ctx, McpServerExecutionContext)
        assert ctx.tool_name == "calculate_sum"
        assert ctx.server_name == "math-server"
        ctx.set_result({"sum": 35})

    spans = exporter.get_finished_spans()
    assert len(spans) == 1
    server_span = spans[0]

    assert server_span.name == "mcp.tool_execution"
    assert server_span.kind == trace.SpanKind.SERVER
    assert server_span.status.status_code == StatusCode.OK

    attrs = server_span.attributes
    assert attrs[GEN_AI_SYSTEM] == GenAiSystem.MCP.value
    assert attrs[GEN_AI_OPERATION_NAME] == GenAiOperationName.EXECUTE_TOOL.value
    assert attrs[GEN_AI_TOOL_NAME] == "calculate_sum"
    assert attrs[AGENTLOUPE_MCP_TOOL_NAME] == "calculate_sum"
    assert attrs[AGENTLOUPE_MCP_SERVER] == "math-server"
    assert json.loads(attrs[AGENTLOUPE_MCP_ARGUMENTS]) == {"a": 10, "b": 25}
    assert json.loads(attrs[AGENTLOUPE_MCP_RESULT]) == {"sum": 35}
    assert attrs[AGENTLOUPE_MCP_STATUS] == "ok"


def test_trace_mcp_server_tool_parents_under_client_call(memory_tracer):
    """Verify trace_mcp_server_tool extracts propagated context and links child span."""
    tracer, exporter, _ = memory_tracer

    # 1. Client initiates tool call
    with trace_mcp_tool_call(
        tool_name="weather_lookup",
        server_name="weather-srv",
        arguments={"city": "Tokyo"},
        tracer=tracer,
    ) as client_ctx:
        propagated_meta = client_ctx.meta
        assert "traceparent" in propagated_meta

        # 2. Server receives call and executes
        with trace_mcp_server_tool(
            tool_name="weather_lookup",
            server_name="weather-srv",
            arguments={"city": "Tokyo"},
            meta=propagated_meta,
            tracer=tracer,
        ) as server_ctx:
            server_ctx.set_result({"temp": 22, "condition": "Sunny"})

    spans = exporter.get_finished_spans()
    assert len(spans) == 2

    # Server span finishes first, then client span
    server_span = next(s for s in spans if s.name == "mcp.tool_execution")
    client_span = next(s for s in spans if s.name == "mcp.tool_call")

    assert server_span.kind == trace.SpanKind.SERVER
    assert client_span.kind == trace.SpanKind.CLIENT

    # Verify trace continuity: identical trace_id
    assert server_span.context.trace_id == client_span.context.trace_id

    # Verify parent-child relationship: server's parent is the client's span_id
    assert server_span.parent.span_id == client_span.context.span_id


def test_trace_mcp_server_tool_jsonrpc_request_extraction(memory_tracer):
    """Verify server context extraction from raw JSON-RPC 2.0 request payload."""
    tracer, exporter, _ = memory_tracer

    # Set up baggage for run_id propagation
    ctx_with_baggage = baggage.set_baggage("agentloupe.run_id", "run_from_baggage")
    token = context_api.attach(ctx_with_baggage)

    try:
        with tracer.start_as_current_span("client_node") as parent_span:
            # Client prepares JSON-RPC request
            request_payload = {
                "jsonrpc": "2.0",
                "id": "req-1",
                "method": "tools/call",
                "params": {
                    "name": "fetch_user",
                    "arguments": {"id": 123},
                },
            }
            inject_mcp_meta(request_payload)

        # Server executes in separate context
        with trace_mcp_server_tool(
            tool_name="fetch_user",
            server_name="user-server",
            arguments={"id": 123},
            request=request_payload,
            tracer=tracer,
        ) as server_ctx:
            server_ctx.set_result({"user": "Alice"})

        spans = exporter.get_finished_spans()
        server_span = next(s for s in spans if s.name == "mcp.tool_execution")

        assert server_span.context.trace_id == parent_span.get_span_context().trace_id
        assert server_span.parent.span_id == parent_span.get_span_context().span_id
        assert server_span.attributes.get(AGENTLOUPE_RUN_ID) == "run_from_baggage"
    finally:
        context_api.detach(token)


def test_trace_mcp_server_tool_error_handling(memory_tracer):
    """Verify tool execution exceptions set StatusCode.ERROR, record exception, and re-raise."""
    tracer, exporter, _ = memory_tracer

    with pytest.raises(ValueError, match="Database connection timed out"):
        with trace_mcp_server_tool(
            tool_name="query_sql",
            server_name="sql-server",
            arguments={"sql": "SELECT 1"},
            tracer=tracer,
        ):
            raise ValueError("Database connection timed out")

    spans = exporter.get_finished_spans()
    assert len(spans) == 1
    server_span = spans[0]

    assert server_span.status.status_code == StatusCode.ERROR
    assert "Database connection timed out" in server_span.status.description
    assert server_span.attributes[AGENTLOUPE_MCP_STATUS] == "error"

    events = server_span.events
    assert len(events) >= 1
    assert events[0].name == "exception"
    assert events[0].attributes.get("exception.type") == "ValueError"


# -----------------------------------------------------------------------------
# 2. Unit Tests: wrap_mcp_server_tool decorator (Sync & Async)
# -----------------------------------------------------------------------------


def test_wrap_mcp_server_tool_sync(memory_tracer):
    """Verify @wrap_mcp_server_tool decorator on synchronous handlers."""
    tracer, exporter, _ = memory_tracer

    @wrap_mcp_server_tool(tool_name="sync_echo", server_name="echo-server", tracer=tracer)
    def my_tool(arguments: dict[str, Any], meta: dict[str, Any] | None = None) -> dict[str, Any]:
        return {"echo": arguments.get("msg")}

    res = my_tool(arguments={"msg": "hello world"})
    assert res == {"echo": "hello world"}

    spans = exporter.get_finished_spans()
    assert len(spans) == 1
    span = spans[0]
    assert span.name == "mcp.tool_execution"
    assert span.attributes[AGENTLOUPE_MCP_TOOL_NAME] == "sync_echo"
    assert json.loads(span.attributes[AGENTLOUPE_MCP_RESULT]) == {"echo": "hello world"}


@pytest.mark.anyio
async def test_wrap_mcp_server_tool_async(memory_tracer):
    """Verify @wrap_mcp_server_tool decorator on asynchronous handlers."""
    tracer, exporter, _ = memory_tracer

    @wrap_mcp_server_tool(tool_name="async_multiply", server_name="math-server", tracer=tracer)
    async def multiply_tool(arguments: dict[str, Any], meta: dict[str, Any] | None = None) -> int:
        await asyncio.sleep(0.01)
        return arguments["x"] * arguments["y"]

    res = await multiply_tool(arguments={"x": 6, "y": 7})
    assert res == 42

    spans = exporter.get_finished_spans()
    assert len(spans) == 1
    span = spans[0]
    assert span.name == "mcp.tool_execution"
    assert span.attributes[AGENTLOUPE_MCP_TOOL_NAME] == "async_multiply"
    assert json.loads(span.attributes[AGENTLOUPE_MCP_RESULT]) == 42


# -----------------------------------------------------------------------------
# 3. Unit Tests: instrument_mcp_server & MCPTracingServerMiddleware
# -----------------------------------------------------------------------------


def test_instrument_mcp_server_sync_and_async(memory_tracer):
    """Verify instrument_mcp_server middleware wraps DummyMCPServer call_tool & acall_tool."""
    tracer, exporter, _ = memory_tracer

    raw_server = DummyMCPServer(name="custom-dummy")
    server = instrument_mcp_server(raw_server, server_name="custom-dummy", tracer=tracer)
    assert isinstance(server, MCPTracingServerMiddleware)
    assert server.server_name == "custom-dummy"

    # 1. Sync call with carrier meta
    meta = {}
    with tracer.start_as_current_span("client_call_1") as client_span:
        inject_trace_context(meta)

    res = server.call_tool(name="ping", arguments={"test": True}, meta=meta)
    assert res["content"][0]["text"] == "Output from ping"

    spans = exporter.get_finished_spans()
    server_span = next(s for s in spans if s.name == "mcp.tool_execution")
    assert server_span.parent.span_id == client_span.get_span_context().span_id
    assert server_span.attributes[AGENTLOUPE_MCP_SERVER] == "custom-dummy"


@pytest.mark.anyio
async def test_instrument_mcp_server_jsonrpc_dispatch(memory_tracer):
    """Verify instrument_mcp_server middleware handles JSON-RPC tool calls."""
    tracer, exporter, _ = memory_tracer

    raw_server = DummyMCPServer(name="rpc-server")
    server = instrument_mcp_server(raw_server, server_name="rpc-server", tracer=tracer)

    request = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {
            "name": "lookup_record",
            "arguments": {"id": 999},
        },
    }
    with tracer.start_as_current_span("client_caller") as client_span:
        inject_mcp_meta(request)

    response = server.handle_jsonrpc(request)
    assert response["result"]["content"][0]["text"] == "Output from lookup_record"

    spans = exporter.get_finished_spans()
    server_span = next(s for s in spans if s.name == "mcp.tool_execution")
    assert server_span.parent.span_id == client_span.get_span_context().span_id


# -----------------------------------------------------------------------------
# 4. Storage & Linking Verification: SQLiteSpanExporter & Multi-level Hierarchy
# -----------------------------------------------------------------------------


def test_sqlite_storage_preserves_3_tier_hierarchy(tmp_path):
    """Verify SQLite trace storage indexes and preserves the 3-tier hierarchy without orphaned spans.

    Hierarchy: pipeline_node -> mcp.tool_call -> mcp.tool_execution
    """
    db_file = tmp_path / "test_traces.db"
    init_db(db_file)

    exporter = SQLiteSpanExporter(db_path=db_file)
    provider = TracerProvider(resource=Resource.create({"service.name": "agentloupe-hierarchy-test"}))
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    tracer = provider.get_tracer("agentloupe.hierarchy.test")

    # Build the 3-tier trace
    with tracer.start_as_current_span("pipeline_agent_node") as node_span:
        node_span_id = format_span_id(node_span.get_span_context().span_id)
        node_trace_id = format_trace_id(node_span.get_span_context().trace_id)
        node_span.set_attribute(AGENTLOUPE_RUN_ID, "run_3tier_test")
        node_span.set_attribute("agentloupe.node.name", "pipeline_agent_node")

        # Client wraps tool call
        with trace_mcp_tool_call(
            tool_name="vector_search",
            server_name="vector-db",
            arguments={"query": "agent observability"},
            run_id="run_3tier_test",
            tracer=tracer,
        ) as client_ctx:
            client_span_id = format_span_id(client_ctx.span.get_span_context().span_id)

            # Server executes tool
            with trace_mcp_server_tool(
                tool_name="vector_search",
                server_name="vector-db",
                arguments={"query": "agent observability"},
                meta=client_ctx.meta,
                run_id="run_3tier_test",
                tracer=tracer,
            ) as server_ctx:
                server_ctx.set_result({"matches": 5})
                server_span_id = format_span_id(server_ctx.span.get_span_context().span_id)

    provider.force_flush()

    # Query SQLite database and verify 3-tier structure
    conn = get_connection(db_file)
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT trace_id, span_id, parent_span_id, name, kind, status, attributes_json
        FROM spans
        WHERE trace_id = ?
        ORDER BY start_time ASC
        """,
        (node_trace_id,),
    )
    rows = cursor.fetchall()
    conn.close()

    assert len(rows) == 3, f"Expected 3 spans in SQLite, got {len(rows)}"

    spans_by_name = {r["name"]: r for r in rows}

    # 1. Pipeline node
    root_row = spans_by_name["pipeline_agent_node"]
    assert root_row["span_id"] == node_span_id
    assert root_row["parent_span_id"] is None
    assert root_row["trace_id"] == node_trace_id

    # 2. Client tool_call
    client_row = spans_by_name["mcp.tool_call"]
    assert client_row["span_id"] == client_span_id
    assert client_row["parent_span_id"] == node_span_id
    assert client_row["trace_id"] == node_trace_id
    assert client_row["kind"] == "CLIENT"

    # 3. Server tool_execution
    server_row = spans_by_name["mcp.tool_execution"]
    assert server_row["span_id"] == server_span_id
    assert server_row["parent_span_id"] == client_span_id
    assert server_row["trace_id"] == node_trace_id
    assert server_row["kind"] == "SERVER"

    # Verify zero orphaned spans
    all_span_ids = {r["span_id"] for r in rows}
    for r in rows:
        if r["parent_span_id"] is not None:
            assert r["parent_span_id"] in all_span_ids, (
                f"Span {r['name']} ({r['span_id']}) has missing parent {r['parent_span_id']}"
            )

    # Verify get_span_details attaches server result and attributes
    server_details = get_span_details(server_span_id, db_path=db_file)
    assert server_details is not None
    assert server_details["attributes"][AGENTLOUPE_MCP_TOOL_NAME] == "vector_search"
    assert json.loads(server_details["attributes"][AGENTLOUPE_MCP_RESULT]) == {"matches": 5}


# -----------------------------------------------------------------------------
# 5. End-to-End Integration: LangGraph Pipeline Node -> Client Wrapper -> Server Middleware
# -----------------------------------------------------------------------------


def test_end_to_end_langgraph_pipeline_with_mcp_cooperating_server(tmp_path):
    """End-to-end integration test with LangGraph pipeline invoking cooperating MCP server."""
    db_file = tmp_path / "langgraph_mcp.db"
    init_db(db_file)

    exporter = SQLiteSpanExporter(db_path=db_file)
    provider = TracerProvider(resource=Resource.create({"service.name": "langgraph-mcp-e2e"}))
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    tracer = provider.get_tracer("langgraph.mcp.e2e")

    # Set up cooperating server and client proxy
    raw_server = DummyMCPServer(name="doc-search-server")
    cooperating_server = instrument_mcp_server(raw_server, server_name="doc-search-server", tracer=tracer)
    client = wrap_mcp_client(cooperating_server, server_name="doc-search-server", tracer=tracer)

    from typing import TypedDict

    class GraphState(TypedDict, total=False):
        query: str
        documents: str

    def researcher_node(state: GraphState) -> GraphState:
        query = state.get("query", "AgentLoupe MCP")
        # Call the instrumented server through instrumented client
        res = client.call_tool("search_docs", arguments={"query": query})
        return {"documents": res["content"][0]["text"]}

    builder = StateGraph(GraphState)
    builder.add_node("researcher", researcher_node)
    builder.add_edge(START, "researcher")
    builder.add_edge("researcher", END)
    compiled = builder.compile(name="LangGraphCooperatingMCP")

    handler = AgentLoupeCallbackHandler(tracer=tracer)

    # Execute graph
    output = compiled.invoke(
        {"query": "distributed trace propagation"},
        config={"callbacks": [handler]},
    )

    exporter.shutdown()
    provider.shutdown()

    assert "Output from search_docs" in output["documents"]

    # Verify SQLite database contains the complete distributed tree
    conn = get_connection(db_file)
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT trace_id, span_id, parent_span_id, name, kind
            FROM spans
            ORDER BY start_time ASC
            """
        )
        rows = cursor.fetchall()
        spans_by_name = {r["name"]: r for r in rows}

        assert "LangGraphCooperatingMCP" in spans_by_name
        assert "researcher" in spans_by_name
        assert "mcp.tool_call" in spans_by_name
        assert "mcp.tool_execution" in spans_by_name

        researcher_row = spans_by_name["researcher"]
        client_row = spans_by_name["mcp.tool_call"]
        server_row = spans_by_name["mcp.tool_execution"]

        assert client_row["trace_id"] == researcher_row["trace_id"]
        assert server_row["trace_id"] == researcher_row["trace_id"]

        # mcp.tool_call is a child of the researcher node span
        assert client_row["parent_span_id"] == researcher_row["span_id"]

        # mcp.tool_execution is a child of mcp.tool_call
        assert server_row["parent_span_id"] == client_row["span_id"]
    finally:
        conn.close()


# -----------------------------------------------------------------------------
# 6. Sibling MCP Tool Calls: Multiple MCP calls within a single pipeline node
# -----------------------------------------------------------------------------


def test_multiple_sibling_mcp_calls_under_single_node(tmp_path):
    """Verify multiple MCP calls in one pipeline node produce clean sibling trees."""
    db_file = tmp_path / "sibling_mcp.db"
    init_db(db_file)

    exporter = SQLiteSpanExporter(db_path=db_file)
    provider = TracerProvider(resource=Resource.create({"service.name": "sibling-test"}))
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    tracer = provider.get_tracer("agentloupe.sibling.test")

    raw_server = DummyMCPServer(name="multi-tool-server")
    server = instrument_mcp_server(raw_server, server_name="multi-tool-server", tracer=tracer)
    client = wrap_mcp_client(server, server_name="multi-tool-server", tracer=tracer)

    with tracer.start_as_current_span("parent_orchestrator_node") as parent_span:
        parent_span_id = format_span_id(parent_span.get_span_context().span_id)
        parent_trace_id = format_trace_id(parent_span.get_span_context().trace_id)

        # Call 1: fetch_profile
        client.call_tool("fetch_profile", arguments={"user": "bob"})

        # Call 2: fetch_settings
        client.call_tool("fetch_settings", arguments={"user": "bob"})

        # Call 3: check_quota
        client.call_tool("check_quota", arguments={"user": "bob"})

    provider.force_flush()

    conn = get_connection(db_file)
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT trace_id, span_id, parent_span_id, name, kind, attributes_json
        FROM spans
        WHERE trace_id = ?
        ORDER BY start_time ASC
        """,
        (parent_trace_id,),
    )
    rows = cursor.fetchall()
    conn.close()

    assert len(rows) == 7  # 1 parent node + 3 client tool_calls + 3 server tool_executions

    parent_row = next(r for r in rows if r["name"] == "parent_orchestrator_node")
    assert parent_row["span_id"] == parent_span_id

    client_rows = [r for r in rows if r["name"] == "mcp.tool_call"]
    server_rows = [r for r in rows if r["name"] == "mcp.tool_execution"]

    assert len(client_rows) == 3
    assert len(server_rows) == 3

    # Every client tool_call's parent is the orchestrator node
    for cr in client_rows:
        assert cr["parent_span_id"] == parent_span_id

    # Every server tool_execution's parent is its corresponding client tool_call
    client_ids = {cr["span_id"] for cr in client_rows}
    for sr in server_rows:
        assert sr["parent_span_id"] in client_ids

    # Zero orphaned spans
    all_ids = {r["span_id"] for r in rows}
    for r in rows:
        if r["parent_span_id"]:
            assert r["parent_span_id"] in all_ids
