"""Comprehensive unit and integration tests for MCP trace context propagation (v0.5.1).

Validates:
1. W3C trace context injection into carrier with matching active span trace ID.
2. W3C trace context extraction and round-trip fidelity (including baggage).
3. MCP SEP-414 '_meta' injection and extraction across params and JSON-RPC payloads.
4. Universal client wrapper starting 'mcp.tool_call' spans as children of calling pipeline spans.
5. Error recording, status handling, and exception re-raising.
6. Sync and async client wrapping (wrap_mcp_client and wrap_mcp_tool_call).
7. Integration test: pipeline node calls DummyMCPServer fixture with full distributed trace propagation.
8. Persistence verification in SQLiteSpanExporter.
"""

from __future__ import annotations

import asyncio
import json
import re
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

from agentloupe.mcp import (
    DEFAULT_PROPAGATOR,
    MCPTracingClient,
    McpCallContext,
    extract_mcp_meta,
    extract_trace_context,
    inject_mcp_meta,
    inject_trace_context,
    trace_mcp_tool_call,
    wrap_mcp_client,
    wrap_mcp_tool_call,
)
from agentloupe.otel.semconv import (
    AGENTLOUPE_MCP_ARGUMENTS,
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
from agentloupe.storage.db import get_connection, init_db
from tests.mcp.fixtures.dummy_server import DummyMCPServer
from langgraph.graph import END, START, StateGraph
from agentloupe.integrations.langgraph import AgentLoupeCallbackHandler, instrument

W3C_TRACEPARENT_REGEX = re.compile(r"^00-[0-9a-f]{32}-[0-9a-f]{16}-[0-9a-f]{2}$")


@pytest.fixture(autouse=True)
def clean_mcp_context():
    """Ensure ambient OTel context is reset between tests."""
    from opentelemetry import context, trace

    token = context.attach(trace.set_span_in_context(trace.INVALID_SPAN, context.Context()))
    yield
    try:
        context.detach(token)
    except Exception:
        pass


@pytest.fixture
def memory_tracer() -> tuple[trace.Tracer, InMemorySpanExporter, TracerProvider]:
    """Create an isolated Tracer with an InMemorySpanExporter for test assertions."""
    exporter = InMemorySpanExporter()
    provider = TracerProvider(resource=Resource.create({"service.name": "agentloupe-mcp-test"}))
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    tracer = provider.get_tracer("agentloupe.mcp.test", "1.0.0")
    return tracer, exporter, provider


# -----------------------------------------------------------------------------
# 1. Unit Tests: inject_trace_context
# -----------------------------------------------------------------------------


def test_inject_trace_context_active_span(memory_tracer):
    tracer, _, _ = memory_tracer

    with tracer.start_as_current_span("parent_agent_step") as span:
        ctx_span = span.get_span_context()
        expected_trace_id = format_trace_id(ctx_span.trace_id)
        expected_span_id = format_span_id(ctx_span.span_id)

        carrier: dict[str, str] = {}
        result = inject_trace_context(carrier)

        assert result is carrier
        assert "traceparent" in carrier
        tp = carrier["traceparent"]
        assert W3C_TRACEPARENT_REGEX.match(tp), f"Invalid W3C traceparent: {tp}"

        parts = tp.split("-")
        assert parts[0] == "00"
        assert parts[1] == expected_trace_id
        assert parts[2] == expected_span_id
        assert parts[3] == "01" or parts[3] == "03"  # Sampled flags


def test_inject_trace_context_creates_dict_when_none(memory_tracer):
    tracer, _, _ = memory_tracer

    with tracer.start_as_current_span("test_step") as span:
        expected_trace_id = format_trace_id(span.get_span_context().trace_id)
        carrier = inject_trace_context(None)

        assert isinstance(carrier, dict)
        assert "traceparent" in carrier
        assert expected_trace_id in carrier["traceparent"]


def test_inject_trace_context_no_active_span():
    # Calling injection outside of any active span should safely produce empty or non-crashing carrier
    carrier = inject_trace_context({})
    assert isinstance(carrier, dict)
    # Without active span, traceparent is not generated
    assert "traceparent" not in carrier


# -----------------------------------------------------------------------------
# 2. Unit Tests: extract_trace_context & Roundtrip Fidelity
# -----------------------------------------------------------------------------


def test_extract_trace_context_roundtrip_with_baggage(memory_tracer):
    tracer, _, _ = memory_tracer

    ctx_with_baggage = baggage.set_baggage("pipeline.tenant", "acme-corp")
    token = context_api.attach(ctx_with_baggage)
    try:
        with tracer.start_as_current_span("producer_step") as orig_span:
            orig_trace_id = format_trace_id(orig_span.get_span_context().trace_id)
            orig_span_id = format_span_id(orig_span.get_span_context().span_id)

            carrier = inject_trace_context()
            assert "traceparent" in carrier
            assert "baggage" in carrier

            # Extract into a clean context
            extracted_context = extract_trace_context(carrier)
            extracted_span = trace.get_current_span(extracted_context)
            extracted_span_ctx = extracted_span.get_span_context()

            assert format_trace_id(extracted_span_ctx.trace_id) == orig_trace_id
            assert format_span_id(extracted_span_ctx.span_id) == orig_span_id

            # Verify baggage round-trip
            extracted_tenant = baggage.get_baggage("pipeline.tenant", context=extracted_context)
            assert extracted_tenant == "acme-corp"
    finally:
        context_api.detach(token)


def test_extract_trace_context_graceful_fallbacks():
    # Empty carrier
    empty_ctx = extract_trace_context({})
    assert empty_ctx is not None

    # None carrier
    none_ctx = extract_trace_context(None)
    assert none_ctx is not None

    # Non-dict carrier
    invalid_ctx = extract_trace_context("not-a-dict")  # type: ignore
    assert invalid_ctx is not None


# -----------------------------------------------------------------------------
# 3. Unit Tests: SEP-414 helpers (inject_mcp_meta & extract_mcp_meta)
# -----------------------------------------------------------------------------


def test_sep414_inject_and_extract_flat_params(memory_tracer):
    tracer, _, _ = memory_tracer

    with tracer.start_as_current_span("planner_node") as span:
        expected_trace_id = format_trace_id(span.get_span_context().trace_id)

        params = {
            "name": "search_docs",
            "arguments": {"query": "OpenTelemetry SEP-414", "limit": 5},
        }

        injected = inject_mcp_meta(params)
        assert injected is params
        assert "_meta" in params
        assert "traceparent" in params["_meta"]
        assert expected_trace_id in params["_meta"]["traceparent"]

        # Extraction
        extracted_ctx = extract_mcp_meta(params)
        extracted_span = trace.get_current_span(extracted_ctx)
        assert format_trace_id(extracted_span.get_span_context().trace_id) == expected_trace_id


def test_sep414_inject_and_extract_nested_jsonrpc_request(memory_tracer):
    tracer, _, _ = memory_tracer

    with tracer.start_as_current_span("agent_executor") as span:
        expected_trace_id = format_trace_id(span.get_span_context().trace_id)

        jsonrpc_request = {
            "jsonrpc": "2.0",
            "id": "req-42",
            "method": "tools/call",
            "params": {
                "name": "eval_code",
                "arguments": {"code": "print(1 + 1)"},
            },
        }

        inject_mcp_meta(jsonrpc_request)
        assert "_meta" in jsonrpc_request["params"]
        assert "traceparent" in jsonrpc_request["params"]["_meta"]

        extracted_ctx = extract_mcp_meta(jsonrpc_request)
        extracted_span = trace.get_current_span(extracted_ctx)
        assert format_trace_id(extracted_span.get_span_context().trace_id) == expected_trace_id


def test_sep414_extract_meta_fallbacks():
    # Empty params
    assert extract_mcp_meta({}) is not None
    # Params without _meta
    assert extract_mcp_meta({"name": "test"}) is not None
    # None params
    assert extract_mcp_meta(None) is not None


# -----------------------------------------------------------------------------
# 4. Unit Tests: Client-side trace_mcp_tool_call wrapper
# -----------------------------------------------------------------------------


def test_trace_mcp_tool_call_span_creation_and_attributes(memory_tracer):
    tracer, exporter, _ = memory_tracer

    with tracer.start_as_current_span("agent_node_decision") as parent_span:
        parent_trace_id = format_trace_id(parent_span.get_span_context().trace_id)
        parent_span_id = format_span_id(parent_span.get_span_context().span_id)

        tool_args = {"city": "San Francisco", "units": "metric"}
        outgoing_meta: dict[str, Any] = {"client_session_id": "sess-99"}

        with trace_mcp_tool_call(
            tool_name="weather_lookup",
            server_name="weather-mcp-server",
            arguments=tool_args,
            meta=outgoing_meta,
            tracer=tracer,
        ) as call_ctx:
            assert isinstance(call_ctx, McpCallContext)
            assert call_ctx.tool_name == "weather_lookup"
            assert call_ctx.server_name == "weather-mcp-server"

            # Check carrier and meta were populated
            assert "traceparent" in call_ctx.carrier
            assert "traceparent" in outgoing_meta
            assert outgoing_meta["client_session_id"] == "sess-99"

            # The propagated traceparent MUST have:
            # - same trace_id as the parent
            # - span_id matching call_ctx.span (the mcp.tool_call span itself!)
            tp_parts = call_ctx.carrier["traceparent"].split("-")
            assert tp_parts[1] == parent_trace_id
            tool_call_span_id = format_span_id(call_ctx.span.get_span_context().span_id)
            assert tp_parts[2] == tool_call_span_id

    # Check exported spans in memory exporter
    spans = exporter.get_finished_spans()
    assert len(spans) == 2

    # First finished span is the inner tool call span
    mcp_span = spans[0]
    parent_finished_span = spans[1]

    assert mcp_span.name == "mcp.tool_call"
    assert format_trace_id(mcp_span.context.trace_id) == parent_trace_id
    assert format_span_id(mcp_span.parent.span_id) == parent_span_id
    assert mcp_span.status.status_code == StatusCode.OK

    # Verify OTel semantic conventions
    attrs = mcp_span.attributes
    assert attrs[GEN_AI_SYSTEM] == GenAiSystem.MCP.value
    assert attrs[GEN_AI_OPERATION_NAME] == GenAiOperationName.EXECUTE_TOOL.value
    assert attrs[GEN_AI_TOOL_NAME] == "weather_lookup"
    assert attrs[AGENTLOUPE_MCP_TOOL_NAME] == "weather_lookup"
    assert attrs[AGENTLOUPE_MCP_SERVER] == "weather-mcp-server"
    assert attrs[AGENTLOUPE_MCP_STATUS] == "ok"
    assert json.loads(attrs[AGENTLOUPE_MCP_ARGUMENTS]) == tool_args


def test_trace_mcp_tool_call_error_recording(memory_tracer):
    tracer, exporter, _ = memory_tracer

    with pytest.raises(ConnectionResetError, match="MCP server disconnected"):
        with trace_mcp_tool_call(
            tool_name="unstable_tool",
            server_name="crash_server",
            tracer=tracer,
        ):
            raise ConnectionResetError("MCP server disconnected")

    spans = exporter.get_finished_spans()
    assert len(spans) == 1
    mcp_span = spans[0]

    assert mcp_span.status.status_code == StatusCode.ERROR
    assert "MCP server disconnected" in mcp_span.status.description
    assert mcp_span.attributes[AGENTLOUPE_MCP_STATUS] == "error"

    # Verify exception event recorded
    events = mcp_span.events
    assert any(e.name == "exception" for e in events)


def test_trace_mcp_tool_call_run_id_discovery(memory_tracer):
    tracer, exporter, _ = memory_tracer

    # Case A: explicit run_id
    with trace_mcp_tool_call("tool_a", run_id="custom-run-123", tracer=tracer):
        pass

    span_a = exporter.get_finished_spans()[-1]
    assert span_a.attributes[AGENTLOUPE_RUN_ID] == "custom-run-123"

    # Case B: run_id via baggage
    ctx_with_baggage = baggage.set_baggage("agentloupe.run_id", "baggage-run-456")
    token = context_api.attach(ctx_with_baggage)
    try:
        with trace_mcp_tool_call("tool_b", tracer=tracer):
            pass

        span_b = exporter.get_finished_spans()[-1]
        assert span_b.attributes[AGENTLOUPE_RUN_ID] == "baggage-run-456"
    finally:
        context_api.detach(token)


# -----------------------------------------------------------------------------
# 5. Unit Tests: Function Wrapper (wrap_mcp_tool_call)
# -----------------------------------------------------------------------------


def test_wrap_mcp_tool_call_sync(memory_tracer):
    tracer, exporter, _ = memory_tracer

    @wrap_mcp_tool_call(tool_name="calculate_sum", server_name="math_service", tracer=tracer)
    def calculate_sum(arguments: dict[str, Any], meta: dict[str, Any] | None = None) -> int:
        assert meta is not None
        assert "traceparent" in meta
        return arguments["a"] + arguments["b"]

    res = calculate_sum({"a": 10, "b": 25})
    assert res == 35

    spans = exporter.get_finished_spans()
    assert len(spans) == 1
    assert spans[0].name == "mcp.tool_call"
    assert spans[0].attributes[AGENTLOUPE_MCP_TOOL_NAME] == "calculate_sum"


@pytest.mark.anyio
async def test_wrap_mcp_tool_call_async(memory_tracer):
    tracer, exporter, _ = memory_tracer

    @wrap_mcp_tool_call(tool_name="async_query", server_name="async_service", tracer=tracer)
    async def async_query(arguments: dict[str, Any], meta: dict[str, Any] | None = None) -> str:
        assert meta is not None
        assert "traceparent" in meta
        await asyncio.sleep(0.01)
        return f"Echo: {arguments['query']}"

    res = await async_query({"query": "hello"})
    assert res == "Echo: hello"

    spans = exporter.get_finished_spans()
    assert len(spans) == 1
    assert spans[0].attributes[AGENTLOUPE_MCP_TOOL_NAME] == "async_query"


# -----------------------------------------------------------------------------
# 6. Unit Tests: Universal Client Wrapper (wrap_mcp_client & MCPTracingClient)
# -----------------------------------------------------------------------------


def test_wrap_mcp_client_sync_client(memory_tracer):
    tracer, exporter, _ = memory_tracer
    dummy_server = DummyMCPServer(name="finance-mcp")

    client = wrap_mcp_client(dummy_server, server_name="finance-mcp", tracer=tracer)
    assert isinstance(client, MCPTracingClient)
    assert client.server_name == "finance-mcp"
    assert client.client is dummy_server

    # Calling wrap_mcp_client on an already wrapped client returns it idempotently
    assert wrap_mcp_client(client) is client

    # Invoke tool call
    result = client.call_tool("get_stock_quote", {"ticker": "GOOG"})
    assert result["isError"] is False

    # Verify dummy server saw the propagated traceparent
    last_call = dummy_server.last_call
    assert last_call is not None
    assert last_call["name"] == "get_stock_quote"
    assert last_call["traceparent"] is not None
    assert W3C_TRACEPARENT_REGEX.match(last_call["traceparent"])

    # Verify span created
    spans = exporter.get_finished_spans()
    assert len(spans) == 1
    assert spans[0].name == "mcp.tool_call"
    assert spans[0].attributes[AGENTLOUPE_MCP_TOOL_NAME] == "get_stock_quote"
    assert spans[0].attributes[AGENTLOUPE_MCP_SERVER] == "finance-mcp"


@pytest.mark.anyio
async def test_wrap_mcp_client_async_client(memory_tracer):
    tracer, exporter, _ = memory_tracer
    dummy_server = DummyMCPServer(name="cloud-mcp")

    class AsyncMockClient:
        async def call_tool(self, name: str, arguments: dict[str, Any] | None = None, meta: dict[str, Any] | None = None):
            return dummy_server.call_tool(name, arguments, meta=meta)

    raw_client = AsyncMockClient()
    wrapped_async_client = wrap_mcp_client(raw_client, server_name="cloud-mcp", tracer=tracer)

    result = await wrapped_async_client.call_tool("deploy_container", {"image": "python:3.14"})
    assert result["isError"] is False

    last_call = dummy_server.last_call
    assert last_call is not None
    assert last_call["name"] == "deploy_container"
    assert last_call["traceparent"] is not None

    spans = exporter.get_finished_spans()
    assert len(spans) == 1
    assert spans[0].attributes[AGENTLOUPE_MCP_TOOL_NAME] == "deploy_container"


def test_wrap_mcp_client_send_request_jsonrpc(memory_tracer):
    tracer, exporter, _ = memory_tracer
    dummy_server = DummyMCPServer(name="jsonrpc-server")

    class JsonRpcClient:
        def send_request(self, req: dict[str, Any]) -> dict[str, Any]:
            return dummy_server.handle_jsonrpc(req)

    wrapped = wrap_mcp_client(JsonRpcClient(), server_name="jsonrpc-server", tracer=tracer)

    req = {
        "jsonrpc": "2.0",
        "id": "req-101",
        "method": "tools/call",
        "params": {
            "name": "lookup_user",
            "arguments": {"id": 42},
        },
    }

    resp = wrapped.send_request(req)
    assert resp["result"]["isError"] is False

    last_call = dummy_server.last_call
    assert last_call is not None
    assert last_call["traceparent"] is not None

    spans = exporter.get_finished_spans()
    assert len(spans) == 1
    assert spans[0].attributes[AGENTLOUPE_MCP_TOOL_NAME] == "lookup_user"


# -----------------------------------------------------------------------------
# 7. Integration Test: Pipeline Node -> Dummy MCP Fixture Distributed Tracing
# -----------------------------------------------------------------------------


def test_pipeline_integration_with_dummy_mcp_fixture(memory_tracer):
    """End-to-end integration test:

    1. A pipeline execution node runs inside an active trace.
    2. The node makes an MCP tool call to the DummyMCPServer fixture via wrap_mcp_client.
    3. The DummyMCPServer verifies receipt of a valid W3C traceparent carrier.
    4. The DummyMCPServer extracts the context and simulates executing a child span on the server.
    5. All spans form a continuous distributed trace tree: pipeline_node -> mcp.tool_call -> mcp.tool_execution.
    """
    tracer, exporter, _ = memory_tracer
    dummy_server = DummyMCPServer(name="rag-search-server")
    mcp_client = wrap_mcp_client(dummy_server, server_name="rag-search-server", tracer=tracer)

    # 1. Pipeline root node starts
    with tracer.start_as_current_span("node:document_retriever") as pipeline_node_span:
        pipeline_trace_id = format_trace_id(pipeline_node_span.get_span_context().trace_id)
        pipeline_span_id = format_span_id(pipeline_node_span.get_span_context().span_id)

        # 2. Pipeline node calls the wrapped MCP client
        search_result = mcp_client.call_tool(
            "retrieve_chunks",
            arguments={"query": "semantic retrieval", "k": 3},
        )
        assert search_result["isError"] is False

        # 3. Verify the dummy server recorded the call and received valid W3C carrier
        call_record = dummy_server.last_call
        assert call_record is not None
        assert call_record["name"] == "retrieve_chunks"
        assert call_record["traceparent"] is not None
        assert call_record["extracted_trace_id"] == pipeline_trace_id

        # 4. Simulate the MCP server creating a child span under the extracted context
        server_child_span = dummy_server.execute_with_child_span("retrieve_chunks", tracer=tracer)
        server_child_trace_id = format_trace_id(server_child_span.get_span_context().trace_id)
        server_child_parent_id = format_span_id(server_child_span.parent.span_id)

        # The child span created on the MCP server side MUST share the pipeline trace ID!
        assert server_child_trace_id == pipeline_trace_id

    # 5. Examine the finished spans and assert full hierarchy
    spans = exporter.get_finished_spans()
    assert len(spans) == 3

    # Map spans by name
    spans_by_name = {s.name: s for s in spans}
    assert "node:document_retriever" in spans_by_name
    assert "mcp.tool_call" in spans_by_name
    assert "mcp.tool_execution:retrieve_chunks" in spans_by_name

    root_span = spans_by_name["node:document_retriever"]
    tool_call_span = spans_by_name["mcp.tool_call"]
    tool_exec_span = spans_by_name["mcp.tool_execution:retrieve_chunks"]

    # Verify complete hierarchy:
    # root_span (trace_id = X, parent = None)
    #   -> tool_call_span (trace_id = X, parent = root_span.span_id)
    #     -> tool_exec_span (trace_id = X, parent = tool_call_span.span_id)
    assert format_trace_id(root_span.context.trace_id) == pipeline_trace_id
    assert format_trace_id(tool_call_span.context.trace_id) == pipeline_trace_id
    assert format_trace_id(tool_exec_span.context.trace_id) == pipeline_trace_id

    assert format_span_id(tool_call_span.parent.span_id) == format_span_id(root_span.context.span_id)
    assert format_span_id(tool_exec_span.parent.span_id) == format_span_id(tool_call_span.context.span_id)


# -----------------------------------------------------------------------------
# 8. Integration Test: Real SQLiteSpanExporter Persistence
# -----------------------------------------------------------------------------


def test_sqlite_exporter_mcp_span_persistence(tmp_path):
    """Confirm MCP tool call spans persist cleanly into SQLite database."""
    db_file = tmp_path / "agentloupe_mcp_test.db"
    init_db(db_file)

    exporter = SQLiteSpanExporter(db_path=db_file)
    provider = TracerProvider(resource=Resource.create({"service.name": "sqlite-mcp-test"}))
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    tracer = provider.get_tracer("agentloupe.sqlite.mcp", "1.0.0")

    dummy_server = DummyMCPServer(name="sqlite-test-server")
    client = wrap_mcp_client(dummy_server, server_name="sqlite-test-server", tracer=tracer)

    with tracer.start_as_current_span("agent_root"):
        client.call_tool("db_query", {"table": "users"})

    # Inspect SQLite database directly
    conn = get_connection(db_file)
    try:
        cur = conn.cursor()
        cur.execute("SELECT name, attributes_json, status FROM spans WHERE name = 'mcp.tool_call'")
        row = cur.fetchone()
        assert row is not None
        assert row["name"] == "mcp.tool_call"
        assert row["status"] == "OK"

        saved_attrs = json.loads(row["attributes_json"])
        assert saved_attrs[GEN_AI_SYSTEM] == GenAiSystem.MCP.value
        assert saved_attrs[AGENTLOUPE_MCP_TOOL_NAME] == "db_query"
        assert saved_attrs[AGENTLOUPE_MCP_SERVER] == "sqlite-test-server"
    finally:
        conn.close()


def test_langgraph_pipeline_calling_mcp_tool_end_to_end(tmp_path):
    """End-to-end integration: LangGraph pipeline node invokes an MCP tool via wrap_mcp_client."""
    db_file = tmp_path / "langgraph_mcp.db"
    init_db(db_file)

    exporter = SQLiteSpanExporter(db_path=db_file)
    provider = TracerProvider(resource=Resource.create({"service.name": "langgraph-mcp"}))
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    tracer = provider.get_tracer("agentloupe.langgraph.test", "1.0.0")

    handler = AgentLoupeCallbackHandler(tracer=tracer)
    dummy_server = DummyMCPServer(name="sentiment-server")
    mcp_client = wrap_mcp_client(dummy_server, server_name="sentiment-server", tracer=tracer)

    from typing import TypedDict

    class GraphState(TypedDict, total=False):
        input_text: str
        mcp_result: str

    builder = StateGraph(GraphState)

    def extract_node(state: GraphState) -> GraphState:
        return {"input_text": "AgentLoupe MCP tracing is fast"}

    def mcp_node(state: GraphState) -> GraphState:
        # Node calls the wrapped MCP client
        res = mcp_client.call_tool("analyze_sentiment", {"text": state["input_text"]})
        # Dummy server simulates downstream server execution
        dummy_server.execute_with_child_span("analyze_sentiment", tracer=tracer)
        return {"mcp_result": res["content"][0]["text"]}

    builder.add_node("extract", extract_node)
    builder.add_node("mcp_step", mcp_node)
    builder.add_edge(START, "extract")
    builder.add_edge("extract", "mcp_step")
    builder.add_edge("mcp_step", END)

    compiled = builder.compile(name="LangGraphMCP")
    final_state = compiled.invoke({"input_text": ""}, config={"callbacks": [handler]})
    assert "mcp_result" in final_state

    exporter.shutdown()
    provider.shutdown()

    # Verify dummy server saw the propagated trace
    last_call = dummy_server.last_call
    assert last_call is not None
    assert last_call["name"] == "analyze_sentiment"
    assert last_call["traceparent"] is not None

    # Query database and verify all spans
    conn = get_connection(db_file)
    try:
        cur = conn.cursor()
        cur.execute("SELECT span_id, parent_span_id, trace_id, name, status FROM spans")
        rows = cur.fetchall()
        spans_by_name = {r["name"]: r for r in rows}

        assert "LangGraphMCP" in spans_by_name
        assert "extract" in spans_by_name
        assert "mcp_step" in spans_by_name
        assert "mcp.tool_call" in spans_by_name
        assert "mcp.tool_execution:analyze_sentiment" in spans_by_name

        mcp_step_span = spans_by_name["mcp_step"]
        mcp_call_span = spans_by_name["mcp.tool_call"]
        mcp_exec_span = spans_by_name["mcp.tool_execution:analyze_sentiment"]

        # All spans belong to the exact same trace
        assert mcp_call_span["trace_id"] == mcp_step_span["trace_id"]
        assert mcp_exec_span["trace_id"] == mcp_step_span["trace_id"]

        # mcp.tool_call is a child of the mcp_step node span
        assert mcp_call_span["parent_span_id"] == mcp_step_span["span_id"]

        # mcp.tool_execution (server side) is a child of mcp.tool_call (client side)
        assert mcp_exec_span["parent_span_id"] == mcp_call_span["span_id"]
    finally:
        conn.close()
