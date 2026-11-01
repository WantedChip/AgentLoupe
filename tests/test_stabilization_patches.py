"""Tests for Sub-phase v0.1.5: Edge-Case Stabilization Patches.

Verifies:
1. Streaming LLM calls produce exactly ONE span with TTFT first-chunk event,
   batched progress events (50 tokens or 500 ms), accurate latency, and full completion text.
2. Time-based progress event emission when tokens arrive with intervals >= 500 ms.
3. Mid-node error resilience: deliberate exceptions are never swallowed at the Python level,
   spans are guaranteed to be closed with StatusCode.ERROR and recorded exception details,
   and no spans remain orphaned.
4. Multi-level nested subgraphs (outer graph -> outer node -> inner subgraph -> inner node
   -> leaf subgraph -> leaf node) maintain identical trace_id sharing and exact parent_span_id
   hierarchy across boundaries.
"""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import time
from typing import Any, Iterator, List, Optional, TypedDict

import pytest
from langchain_core.callbacks.manager import CallbackManagerForLLMRun
from langchain_core.language_models.llms import LLM
from langchain_core.outputs import GenerationChunk
from langgraph.graph import END, START, StateGraph
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor

from agentloupe.integrations.langgraph import (
    AgentLoupeCallbackHandler,
    instrument,
)
from agentloupe.otel.semconv import (
    AGENTLOUPE_NODE_NAME,
    AGENTLOUPE_RUN_ID,
    AGENTLOUPE_TTFT_MS,
    GEN_AI_CONTENT_CHUNK_PROGRESS,
    GEN_AI_CONTENT_COMPLETION,
    GEN_AI_CONTENT_FIRST_CHUNK,
    GEN_AI_CONTENT_PROMPT,
    GEN_AI_OPERATION_NAME,
    GEN_AI_RESPONSE_TIME_TO_FIRST_TOKEN_MS,
    GEN_AI_USAGE_OUTPUT_TOKENS,
    GEN_AI_USAGE_TOTAL_TOKENS,
)
from agentloupe.otel.sqlite_exporter import SQLiteSpanExporter
from agentloupe.storage.db import db_session


class ToyStreamingLLM(LLM):
    """Deterministic streaming LLM for testing token events and batching."""

    token_list: list[str] = []
    delay_per_token: float = 0.0

    @property
    def _llm_type(self) -> str:
        return "toy_streaming"

    def _call(
        self,
        prompt: str,
        stop: Optional[List[str]] = None,
        run_manager: Optional[CallbackManagerForLLMRun] = None,
        **kwargs: Any,
    ) -> str:
        return "".join(self.token_list)

    def _stream(
        self,
        prompt: str,
        stop: Optional[List[str]] = None,
        run_manager: Optional[CallbackManagerForLLMRun] = None,
        **kwargs: Any,
    ) -> Iterator[GenerationChunk]:
        for tok in self.token_list:
            if self.delay_per_token > 0:
                time.sleep(self.delay_per_token)
            if run_manager:
                run_manager.on_llm_new_token(tok)
            yield GenerationChunk(text=tok)


def _setup_test_handler(db_path: Path) -> tuple[AgentLoupeCallbackHandler, SQLiteSpanExporter]:
    exporter = SQLiteSpanExporter(db_path=db_path)
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    handler = AgentLoupeCallbackHandler(tracer_provider=provider)
    return handler, exporter


# ---------------------------------------------------------------------------
# 1. Streaming Token Batching & TTFT Tests
# ---------------------------------------------------------------------------


def test_streaming_llm_single_span_and_ttft_and_batched_events(tmp_path: Path) -> None:
    """Verifies that a streaming LLM call produces exactly one span with TTFT and batched progress events."""
    db_path = tmp_path / "streaming.db"
    handler, exporter = _setup_test_handler(db_path)

    total_tokens = 120
    llm = ToyStreamingLLM(token_list=[f"token_{i} " for i in range(total_tokens)])

    class StreamState(TypedDict):
        prompt: str
        result: str

    def stream_node(state: StreamState) -> dict[str, Any]:
        chunks = list(llm.stream(state["prompt"]))
        return {"result": "".join(chunks)}

    builder = StateGraph(StreamState)
    builder.add_node("stream_node", stream_node)
    builder.add_edge(START, "stream_node")
    builder.add_edge("stream_node", END)
    graph = builder.compile()

    result = graph.invoke(
        {"prompt": "Generate 120 tokens", "result": ""},
        config={"callbacks": [handler]},
    )
    assert len(result["result"]) > 0

    exporter.shutdown()

    with db_session(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT span_id, name, gen_ai_operation_name, attributes_json, start_time, end_time FROM spans")
        spans = cursor.fetchall()

        # Exactly 3 spans in graph: LangGraph (invoke), stream_node (node), ToyStreamingLLM (completion)
        # Crucially: exactly ONE span for the 120-token LLM call!
        llm_spans = [s for s in spans if s["name"] == "ToyStreamingLLM"]
        assert len(llm_spans) == 1, f"Expected exactly 1 LLM span, found {len(llm_spans)}"

        llm_span = llm_spans[0]
        assert llm_span["start_time"] < llm_span["end_time"], "Span duration must be positive"

        attrs = json.loads(llm_span["attributes_json"])
        assert attrs[GEN_AI_USAGE_OUTPUT_TOKENS] == total_tokens
        assert attrs[GEN_AI_USAGE_TOTAL_TOKENS] == total_tokens
        assert attrs[GEN_AI_RESPONSE_TIME_TO_FIRST_TOKEN_MS] > 0
        assert attrs[AGENTLOUPE_TTFT_MS] > 0
        assert "token_0 token_1" in attrs["agentloupe.completion"]

        # Inspect events on the LLM span
        cursor.execute(
            "SELECT name, attributes_json FROM span_events WHERE span_id = ? ORDER BY id ASC",
            (llm_span["span_id"],),
        )
        events = cursor.fetchall()

        event_names = [e["name"] for e in events]
        assert GEN_AI_CONTENT_PROMPT in event_names
        assert GEN_AI_CONTENT_FIRST_CHUNK in event_names
        assert GEN_AI_CONTENT_CHUNK_PROGRESS in event_names
        assert GEN_AI_CONTENT_COMPLETION in event_names

        # First chunk event asserts TTFT
        first_chunk_events = [e for e in events if e["name"] == GEN_AI_CONTENT_FIRST_CHUNK]
        assert len(first_chunk_events) == 1
        first_chunk_attrs = json.loads(first_chunk_events[0]["attributes_json"])
        assert first_chunk_attrs[GEN_AI_RESPONSE_TIME_TO_FIRST_TOKEN_MS] > 0
        assert first_chunk_attrs["token_index"] == 1
        assert "token_0" in first_chunk_attrs["content"]

        # Batched progress events emitted every 50 tokens (e.g. at 51, 101)
        progress_events = [e for e in events if e["name"] == GEN_AI_CONTENT_CHUNK_PROGRESS]
        assert len(progress_events) >= 2
        batch_1_attrs = json.loads(progress_events[0]["attributes_json"])
        assert batch_1_attrs["token_count"] == 51
        assert batch_1_attrs["batch_size"] == 50

        batch_2_attrs = json.loads(progress_events[1]["attributes_json"])
        assert batch_2_attrs["token_count"] == 101
        assert batch_2_attrs["batch_size"] == 50


def test_streaming_time_based_chunk_progress(tmp_path: Path) -> None:
    """Verifies that progress events trigger after >= 500 ms even with fewer than 50 tokens."""
    db_path = tmp_path / "streaming_time.db"
    handler, exporter = _setup_test_handler(db_path)

    # 4 tokens total: token 0 (instant), then 0.55s sleep, then tokens 1, 2, 3
    class SlowStreamingLLM(LLM):
        @property
        def _llm_type(self) -> str:
            return "slow_streaming"

        def _call(self, prompt: str, stop=None, run_manager=None, **kwargs) -> str:
            return "tok0 tok1 tok2 tok3"

        def _stream(self, prompt: str, stop=None, run_manager=None, **kwargs) -> Iterator[GenerationChunk]:
            if run_manager:
                run_manager.on_llm_new_token("tok0 ")
            yield GenerationChunk(text="tok0 ")

            time.sleep(0.55)  # Triggers the 500 ms time threshold

            for tok in ["tok1 ", "tok2 ", "tok3 "]:
                if run_manager:
                    run_manager.on_llm_new_token(tok)
                yield GenerationChunk(text=tok)

    llm = SlowStreamingLLM()

    class StreamState(TypedDict):
        text: str

    def node(state: StreamState) -> dict[str, Any]:
        return {"text": "".join(list(llm.stream(state["text"])))}

    builder = StateGraph(StreamState)
    builder.add_node("slow_node", node)
    builder.add_edge(START, "slow_node")
    builder.add_edge("slow_node", END)
    graph = builder.compile()

    graph.invoke({"text": "go"}, config={"callbacks": [handler]})
    exporter.shutdown()

    with db_session(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT span_id FROM spans WHERE name = 'SlowStreamingLLM'")
        row = cursor.fetchone()
        assert row is not None
        span_id = row["span_id"]

        cursor.execute("SELECT name, attributes_json FROM span_events WHERE span_id = ?", (span_id,))
        events = cursor.fetchall()
        event_names = [e["name"] for e in events]

        assert GEN_AI_CONTENT_FIRST_CHUNK in event_names
        # Time-based batch must have fired
        assert GEN_AI_CONTENT_CHUNK_PROGRESS in event_names
        time_event = next(e for e in events if e["name"] == GEN_AI_CONTENT_CHUNK_PROGRESS)
        time_attrs = json.loads(time_event["attributes_json"])
        assert time_attrs["token_count"] >= 2
        assert time_attrs["elapsed_ms"] >= 500.0


# ---------------------------------------------------------------------------
# 2. Mid-Node Error Resilience Tests
# ---------------------------------------------------------------------------


def test_mid_node_error_resilience_and_status(tmp_path: Path) -> None:
    """Verifies that mid-node exceptions are not swallowed, spans are closed with status=ERROR, and exceptions recorded."""
    db_path = tmp_path / "error_resilience.db"
    handler, exporter = _setup_test_handler(db_path)

    class ErrState(TypedDict):
        count: int

    def normal_step(state: ErrState) -> dict[str, Any]:
        return {"count": state["count"] + 1}

    def failing_step(state: ErrState) -> dict[str, Any]:
        raise RuntimeError("deliberate mid-node failure for testing")

    builder = StateGraph(ErrState)
    builder.add_node("normal_step", normal_step)
    builder.add_node("failing_step", failing_step)
    builder.add_edge(START, "normal_step")
    builder.add_edge("normal_step", "failing_step")
    builder.add_edge("failing_step", END)
    graph = builder.compile()

    # Invariant: User exception must never be swallowed at Python level
    with pytest.raises(RuntimeError, match="deliberate mid-node failure for testing"):
        graph.invoke({"count": 0}, config={"callbacks": [handler]})

    exporter.shutdown()

    # Zero unclosed spans remaining in handler
    assert len(handler._runs) == 0, f"Expected 0 unclosed spans, found {len(handler._runs)}"

    with db_session(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT span_id, name, status, status_message, end_time FROM spans ORDER BY start_time ASC")
        rows = cursor.fetchall()

        # normal_step should be OK
        normal_span = next((r for r in rows if r["name"] == "normal_step"), None)
        assert normal_span is not None
        assert normal_span["status"] == "OK"
        assert normal_span["end_time"] is not None

        # failing_step must be ERROR and closed
        fail_span = next((r for r in rows if r["name"] == "failing_step"), None)
        assert fail_span is not None
        assert fail_span["status"] == "ERROR"
        assert "deliberate mid-node failure" in fail_span["status_message"]
        assert fail_span["end_time"] is not None

        # Root graph span must also be ERROR and closed
        root_span = next((r for r in rows if r["name"] == "LangGraph"), None)
        assert root_span is not None
        assert root_span["status"] == "ERROR"
        assert root_span["end_time"] is not None

        # Failing span must have recorded the exception event in span_events
        cursor.execute(
            "SELECT name, attributes_json FROM span_events WHERE span_id = ? AND name = 'exception'",
            (fail_span["span_id"],),
        )
        exc_event = cursor.fetchone()
        assert exc_event is not None
        exc_attrs = json.loads(exc_event["attributes_json"])
        assert "deliberate mid-node failure" in exc_attrs.get("exception.message", "")


def test_aborted_run_orphaned_spans_cleanup(tmp_path: Path) -> None:
    """Verifies that calling handler.close() cleans up orphaned spans with status=ERROR and guarantees span.end()."""
    db_path = tmp_path / "orphans.db"
    handler, exporter = _setup_test_handler(db_path)

    # Manually start two spans (e.g. root and child)
    from uuid import uuid4

    root_id = uuid4()
    child_id = uuid4()

    handler.on_chain_start(
        serialized={"name": "root_pipeline"},
        inputs={"in": 1},
        run_id=root_id,
        parent_run_id=None,
    )
    handler.on_chain_start(
        serialized={"name": "child_step"},
        inputs={"in": 2},
        run_id=child_id,
        parent_run_id=root_id,
    )

    assert len(handler._runs) == 2

    # Simulate pipeline abortion / cancellation
    abort_err = KeyboardInterrupt("Execution cancelled by user")
    handler.close(error=abort_err)

    assert len(handler._runs) == 0

    exporter.shutdown()

    with db_session(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT span_id, name, status, status_message, end_time FROM spans")
        rows = cursor.fetchall()

        assert len(rows) == 2
        for r in rows:
            assert r["status"] == "ERROR"
            assert "Execution cancelled by user" in (r["status_message"] or "")
            assert r["end_time"] is not None


# ---------------------------------------------------------------------------
# 3. Multi-Level Nested Subgraph Tests
# ---------------------------------------------------------------------------


def test_multilevel_nested_subgraph_hierarchy(tmp_path: Path) -> None:
    """Verifies that subgraphs calling subgraphs (3+ generations deep) maintain identical trace_id and correct parent_span_id."""
    db_path = tmp_path / "nested_subgraphs.db"
    handler, exporter = _setup_test_handler(db_path)

    class NestedState(TypedDict):
        trail: list[str]

    # Leaf subgraph (Level 3)
    leaf_builder = StateGraph(NestedState)
    leaf_builder.add_node("leaf_node", lambda s: {"trail": s["trail"] + ["leaf_node"]})
    leaf_builder.add_edge(START, "leaf_node")
    leaf_builder.add_edge("leaf_node", END)
    leaf_graph = leaf_builder.compile()

    # Inner subgraph (Level 2): calls leaf_graph
    inner_builder = StateGraph(NestedState)
    inner_builder.add_node("inner_node", lambda s: {"trail": s["trail"] + ["inner_node"]})
    inner_builder.add_node("sub_leaf", leaf_graph)
    inner_builder.add_edge(START, "inner_node")
    inner_builder.add_edge("inner_node", "sub_leaf")
    inner_builder.add_edge("sub_leaf", END)
    inner_graph = inner_builder.compile()

    # Outer root graph (Level 1): calls inner_graph
    outer_builder = StateGraph(NestedState)
    outer_builder.add_node("outer_node", lambda s: {"trail": s["trail"] + ["outer_node"]})
    outer_builder.add_node("sub_inner", inner_graph)
    outer_builder.add_edge(START, "outer_node")
    outer_builder.add_edge("outer_node", "sub_inner")
    outer_builder.add_edge("sub_inner", END)
    outer_graph = outer_builder.compile()

    instrument(outer_graph, handler=handler)

    result = outer_graph.invoke({"trail": ["start"]})
    assert result["trail"] == ["start", "outer_node", "inner_node", "leaf_node"]

    exporter.shutdown()

    with db_session(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT span_id, parent_span_id, trace_id, name, gen_ai_operation_name, run_id FROM spans ORDER BY start_time ASC"
        )
        spans = cursor.fetchall()

        # Print tree for inspection
        print(f"\nCaptured {len(spans)} spans in nested graph hierarchy:")
        for s in spans:
            print(f"  {s['name']:<15} span_id={s['span_id'][:8]} parent={str(s['parent_span_id'])[:8]} trace_id={s['trace_id'][:8]} op={s['gen_ai_operation_name']}")

        # Invariant 1: 100% of spans in the execution tree must share the exact same trace_id
        trace_ids = {s["trace_id"] for s in spans}
        assert len(trace_ids) == 1, f"Expected 1 unique trace_id across all nested subgraphs, got: {trace_ids}"
        shared_trace_id = list(trace_ids)[0]

        # Invariant 2: Exactly one root span with parent_span_id IS NULL
        root_spans = [s for s in spans if s["parent_span_id"] is None]
        assert len(root_spans) == 1
        root_span = root_spans[0]
        assert root_span["name"] == "LangGraph"

        # Map span_id -> span for easy tree navigation
        span_by_id = {s["span_id"]: s for s in spans}

        # Find outer nodes
        outer_node_span = next(s for s in spans if s["name"] == "outer_node")
        assert outer_node_span["parent_span_id"] == root_span["span_id"]

        sub_inner_node_span = next(s for s in spans if s["name"] == "sub_inner" and s["gen_ai_operation_name"] == "node")
        assert sub_inner_node_span["parent_span_id"] == root_span["span_id"]

        # Inner subgraph invocation span: parent must be sub_inner_node_span
        inner_subgraph_span = next(s for s in spans if s["parent_span_id"] == sub_inner_node_span["span_id"])
        assert inner_subgraph_span is not None

        # Inner node span: parent must be inner_subgraph_span
        inner_node_span = next(s for s in spans if s["name"] == "inner_node")
        assert inner_node_span["parent_span_id"] == inner_subgraph_span["span_id"]

        # Sub_leaf node inside inner subgraph: parent must be inner_subgraph_span
        sub_leaf_node_span = next(s for s in spans if s["name"] == "sub_leaf" and s["gen_ai_operation_name"] == "node")
        assert sub_leaf_node_span["parent_span_id"] == inner_subgraph_span["span_id"]

        # Leaf subgraph invocation span: parent must be sub_leaf_node_span
        leaf_subgraph_span = next(s for s in spans if s["parent_span_id"] == sub_leaf_node_span["span_id"])
        assert leaf_subgraph_span is not None

        # Leaf node: parent must be leaf_subgraph_span
        leaf_node_span = next(s for s in spans if s["name"] == "leaf_node")
        assert leaf_node_span["parent_span_id"] == leaf_subgraph_span["span_id"]

        # Invariant 3: Recursive depth check (at least 6 generations deep: root -> outer node -> inner subgraph -> sub_leaf node -> leaf subgraph -> leaf node)
        def compute_depth(sid: str) -> int:
            depth = 0
            curr = span_by_id[sid]
            while curr["parent_span_id"] is not None:
                depth += 1
                curr = span_by_id[curr["parent_span_id"]]
            return depth

        leaf_depth = compute_depth(leaf_node_span["span_id"])
        assert leaf_depth >= 5, f"Expected leaf node depth >= 5, got {leaf_depth}"
