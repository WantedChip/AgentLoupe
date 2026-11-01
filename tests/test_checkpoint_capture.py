"""Comprehensive tests for AgentLoupe LangGraph checkpoint capture (v0.3.1).

Verifies:
1. Delegating Composite Checkpointer (AgentLoupeCheckpointer) captures state snapshots
   into SQLite at every superstep.
2. Exact state match between captured state_blob and LangGraph's native graph.get_state_history().
3. Exact superstep ordering (step -1, 0, 1, 2...) and parent_checkpoint_id ancestry chain.
4. Seamless run_id linking between OTel spans and checkpoints in SQLite.
5. Thread ID isolation across multi-turn runs (same thread_id partitioned by distinct run_ids).
6. Delegating checkpointer preserves underlying user checkpointer state (e.g. MemorySaver).
7. Primary checkpointer operation when no base checkpointer is supplied.
8. Async graph execution (.ainvoke()) with async checkpoint capture.
9. Reducer channels (Annotated[list, operator.add]) and complex multi-channel graphs.
"""

from __future__ import annotations

import json
import operator
from pathlib import Path
from typing import Annotated, TypedDict

import pytest
from langchain_core.language_models.fake import FakeListLLM
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor

from agentloupe.capture.checkpoint_saver import (
    AgentLoupeCheckpointer,
    extract_state_snapshot_values,
)
from agentloupe.integrations.langgraph import (
    AgentLoupeCallbackHandler,
    clear_thread_run_mappings,
    get_run_id_for_thread,
    instrument,
)
from agentloupe.otel.provider import build_resource
from agentloupe.otel.sqlite_exporter import SQLiteSpanExporter
from agentloupe.storage.db import (
    get_checkpoint,
    get_checkpoints,
    get_checkpoints_for_thread,
    get_connection,
)


@pytest.fixture(autouse=True)
def clean_thread_registry():
    """Ensure clean thread-to-run registry before and after every test."""
    clear_thread_run_mappings()
    yield
    clear_thread_run_mappings()


def _build_test_tracer_provider(db_path: Path) -> tuple[TracerProvider, SQLiteSpanExporter]:
    """Helper to construct an isolated TracerProvider writing to a local SQLite database."""
    exporter = SQLiteSpanExporter(db_path=db_path)
    provider = TracerProvider(resource=build_resource("test-checkpoint"))
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    return provider, exporter


class SimpleState(TypedDict):
    val: int
    note: str


def test_delegating_checkpointer_primary_mode(tmp_path: Path) -> None:
    """Verify AgentLoupeCheckpointer acts as primary checkpointer when none is configured."""
    db_path = tmp_path / "traces.db"
    checkpointer = AgentLoupeCheckpointer(db_path=db_path)

    builder = StateGraph(SimpleState)
    builder.add_node("step1", lambda s: {"val": s["val"] + 1, "note": "step1_done"})
    builder.add_node("step2", lambda s: {"val": s["val"] * 2, "note": "step2_done"})
    builder.add_edge(START, "step1")
    builder.add_edge("step1", "step2")
    builder.add_edge("step2", END)

    graph = builder.compile(checkpointer=checkpointer)
    config = {"configurable": {"thread_id": "thread-primary-test"}}
    res = graph.invoke({"val": 5, "note": "start"}, config)

    assert res["val"] == 12
    assert res["note"] == "step2_done"

    # Query checkpoints from SQLite for this thread
    checkpoints = get_checkpoints_for_thread("thread-primary-test", db_path=db_path)
    assert len(checkpoints) == 4  # steps -1, 0, 1, 2

    # Verify superstep indexes in strict order
    steps = [c.superstep_index for c in checkpoints]
    assert steps == [-1, 0, 1, 2]

    # Check terminal state snapshot in SQLite
    final_cp = checkpoints[-1]
    assert final_cp.state["val"] == 12
    assert final_cp.state["note"] == "step2_done"


def test_checkpoint_state_matches_get_state_history(tmp_path: Path) -> None:
    """Verify captured checkpoint state in SQLite exactly matches graph.get_state_history()."""
    db_path = tmp_path / "traces.db"
    checkpointer = AgentLoupeCheckpointer(db_path=db_path)

    builder = StateGraph(SimpleState)
    builder.add_node("step_a", lambda s: {"val": s["val"] + 10, "note": "A"})
    builder.add_node("step_b", lambda s: {"val": s["val"] + 20, "note": "B"})
    builder.add_edge(START, "step_a")
    builder.add_edge("step_a", "step_b")
    builder.add_edge("step_b", END)

    graph = builder.compile(checkpointer=checkpointer)
    config = {"configurable": {"thread_id": "thread-history-match"}}
    graph.invoke({"val": 100, "note": "init"}, config)

    # Native LangGraph state history (comes back in reverse chronological order)
    native_history = list(graph.get_state_history(config))
    # AgentLoupe storage checkpoints (comes back in chronological order)
    captured_checkpoints = get_checkpoints_for_thread("thread-history-match", db_path=db_path)

    assert len(native_history) == len(captured_checkpoints) == 4

    # Map native history by checkpoint_id
    native_by_id = {
        h.config["configurable"]["checkpoint_id"]: h
        for h in native_history
    }

    # Verify each captured checkpoint matches the corresponding native snapshot
    for cp in captured_checkpoints:
        assert cp.checkpoint_id in native_by_id
        native_snap = native_by_id[cp.checkpoint_id]
        assert cp.superstep_index == native_snap.metadata.get("step")
        assert cp.state == native_snap.values


def test_supersteps_order_and_parent_ancestry(tmp_path: Path) -> None:
    """Verify 4-node pipeline produces checkpoints in exact chronological order with parent links."""
    db_path = tmp_path / "traces.db"
    checkpointer = AgentLoupeCheckpointer(db_path=db_path)

    class MultiStepState(TypedDict):
        count: int
        history: list[str]

    builder = StateGraph(MultiStepState)
    builder.add_node("n1", lambda s: {"count": s["count"] + 1, "history": s["history"] + ["n1"]})
    builder.add_node("n2", lambda s: {"count": s["count"] + 1, "history": s["history"] + ["n2"]})
    builder.add_node("n3", lambda s: {"count": s["count"] + 1, "history": s["history"] + ["n3"]})
    builder.add_node("n4", lambda s: {"count": s["count"] + 1, "history": s["history"] + ["n4"]})

    builder.add_edge(START, "n1")
    builder.add_edge("n1", "n2")
    builder.add_edge("n2", "n3")
    builder.add_edge("n3", "n4")
    builder.add_edge("n4", END)

    graph = builder.compile(checkpointer=checkpointer)
    config = {"configurable": {"thread_id": "thread-order-test"}}
    graph.invoke({"count": 0, "history": []}, config)

    checkpoints = get_checkpoints_for_thread("thread-order-test", db_path=db_path)
    assert len(checkpoints) == 6  # steps: -1, 0, 1, 2, 3, 4

    # Check ascending sequence
    expected_steps = [-1, 0, 1, 2, 3, 4]
    actual_steps = [c.superstep_index for c in checkpoints]
    assert actual_steps == expected_steps

    # Verify parent pointer chain
    # Step -1 has parent_checkpoint_id = None
    assert checkpoints[0].parent_checkpoint_id is None
    # For every subsequent checkpoint, parent_checkpoint_id should equal the preceding checkpoint's id
    for i in range(1, len(checkpoints)):
        curr = checkpoints[i]
        prev = checkpoints[i - 1]
        assert curr.parent_checkpoint_id == prev.checkpoint_id


def test_run_id_linking_between_spans_and_checkpoints(tmp_path: Path) -> None:
    """Verify spans and checkpoints share the exact same run_id when executed with callback handler."""
    db_path = tmp_path / "traces.db"
    provider, exporter = _build_test_tracer_provider(db_path)
    tracer = provider.get_tracer("test.tracer")
    handler = AgentLoupeCallbackHandler(tracer=tracer)

    checkpointer = AgentLoupeCheckpointer(db_path=db_path)

    builder = StateGraph(SimpleState)
    builder.add_node("calc", lambda s: {"val": s["val"] * 10, "note": "calculated"})
    builder.add_edge(START, "calc")
    builder.add_edge("calc", END)

    graph = builder.compile(checkpointer=checkpointer)

    thread_id = "thread-linking-test"
    config = {
        "configurable": {"thread_id": thread_id},
        "callbacks": [handler],
    }
    graph.invoke({"val": 3, "note": "start"}, config)

    exporter.shutdown()
    provider.shutdown()

    # Read spans from SQLite
    conn = get_connection(db_path)
    span_rows = conn.execute("SELECT span_id, name, run_id, attributes_json FROM spans").fetchall()
    conn.close()

    assert len(span_rows) > 0
    root_spans = [s for s in span_rows if s["name"] == "LangGraph"]
    assert len(root_spans) == 1
    expected_run_id = root_spans[0]["run_id"]

    # Verify all spans carry agentloupe.thread_id attribute
    for s in span_rows:
        attrs = json.loads(s["attributes_json"])
        assert attrs.get("agentloupe.thread_id") == thread_id
        assert s["run_id"] == expected_run_id

    # Read checkpoints from SQLite using get_checkpoints(run_id)
    cps = get_checkpoints(expected_run_id, db_path=db_path)
    assert len(cps) == 3  # steps -1, 0, 1
    for cp in cps:
        assert cp.run_id == expected_run_id
        assert cp.thread_id == thread_id


def test_multi_turn_thread_run_id_isolation(tmp_path: Path) -> None:
    """Verify same thread_id across multiple turns partitions checkpoints by their respective run_id."""
    db_path = tmp_path / "traces.db"
    provider, exporter = _build_test_tracer_provider(db_path)
    tracer = provider.get_tracer("test.tracer")
    handler = AgentLoupeCallbackHandler(tracer=tracer)

    checkpointer = AgentLoupeCheckpointer(db_path=db_path)

    class TurnState(TypedDict):
        turns: int
        message: str

    builder = StateGraph(TurnState)
    builder.add_node("turn_step", lambda s: {"turns": s["turns"] + 1, "message": f"turn_{s['turns'] + 1}"})
    builder.add_edge(START, "turn_step")
    builder.add_edge("turn_step", END)

    graph = builder.compile(checkpointer=checkpointer)

    thread_id = "conv-session-42"

    # Turn 1
    config1 = {"configurable": {"thread_id": thread_id}, "callbacks": [handler]}
    graph.invoke({"turns": 0, "message": "hello"}, config1)

    # Get run_id for turn 1
    run_1_id = get_run_id_for_thread(thread_id)
    assert run_1_id is not None

    # Turn 2 (resuming same thread_id with new input)
    config2 = {"configurable": {"thread_id": thread_id}, "callbacks": [handler]}
    graph.invoke({"message": "continue"}, config2)

    # Get run_id for turn 2
    run_2_id = get_run_id_for_thread(thread_id)
    assert run_2_id is not None
    assert run_1_id != run_2_id

    exporter.shutdown()
    provider.shutdown()

    # Query checkpoints for run 1
    turn1_cps = get_checkpoints(run_1_id, db_path=db_path)
    assert len(turn1_cps) == 3  # steps -1, 0, 1
    assert all(cp.run_id == run_1_id for cp in turn1_cps)

    # Query checkpoints for run 2
    turn2_cps = get_checkpoints(run_2_id, db_path=db_path)
    assert len(turn2_cps) == 3  # steps 2, 3, 4
    assert all(cp.run_id == run_2_id for cp in turn2_cps)

    # Query all checkpoints for thread
    all_cps = get_checkpoints_for_thread(thread_id, db_path=db_path)
    assert len(all_cps) == 6
    all_steps = [cp.superstep_index for cp in all_cps]
    assert all_steps == [-1, 0, 1, 2, 3, 4]


def test_delegating_composite_wraps_user_checkpointer(tmp_path: Path) -> None:
    """Verify AgentLoupeCheckpointer delegates to user-provided MemorySaver while writing to SQLite."""
    db_path = tmp_path / "traces.db"
    user_mem = MemorySaver()
    composite_checkpointer = AgentLoupeCheckpointer(base_checkpointer=user_mem, db_path=db_path)

    builder = StateGraph(SimpleState)
    builder.add_node("proc", lambda s: {"val": s["val"] + 5, "note": "done"})
    builder.add_edge(START, "proc")
    builder.add_edge("proc", END)

    graph = builder.compile(checkpointer=composite_checkpointer)
    config = {"configurable": {"thread_id": "thread-user-checkpointer"}}
    graph.invoke({"val": 10, "note": "start"}, config)

    # 1. Verify user MemorySaver has the checkpoints
    mem_tuples = list(user_mem.list(config))
    assert len(mem_tuples) == 3

    # 2. Verify AgentLoupe SQLite has the exact same checkpoints
    db_cps = get_checkpoints_for_thread("thread-user-checkpointer", db_path=db_path)
    assert len(db_cps) == 3

    # Compare checkpoint IDs between user checkpointer and AgentLoupe storage
    mem_ids = {t.config["configurable"]["checkpoint_id"] for t in mem_tuples}
    db_ids = {c.checkpoint_id for c in db_cps}
    assert mem_ids == db_ids


def test_instrument_auto_attaches_checkpointer(tmp_path: Path) -> None:
    """Verify instrument(graph, checkpointer=True) attaches AgentLoupeCheckpointer."""
    db_path = tmp_path / "traces.db"
    provider, exporter = _build_test_tracer_provider(db_path)
    tracer = provider.get_tracer("test.tracer")

    builder = StateGraph(SimpleState)
    builder.add_node("node1", lambda s: {"val": s["val"] + 1, "note": "auto_inst"})
    builder.add_edge(START, "node1")
    builder.add_edge("node1", END)

    # Compile without checkpointer
    graph = builder.compile()
    assert graph.checkpointer is None

    # Auto-instrument with checkpointer=True
    instrument(graph, checkpointer=True, tracer=tracer, db_path=db_path)
    assert isinstance(graph.checkpointer, AgentLoupeCheckpointer)

    thread_id = "thread-auto-inst"
    graph.invoke({"val": 99, "note": "start"}, {"configurable": {"thread_id": thread_id}})

    exporter.shutdown()
    provider.shutdown()

    cps = get_checkpoints_for_thread(thread_id, db_path=db_path)
    assert len(cps) == 3
    assert cps[-1].state["val"] == 100


@pytest.mark.anyio
async def test_async_graph_execution_with_checkpoint_capture(tmp_path: Path) -> None:
    """Verify async graph execution (.ainvoke()) captures checkpoints via aput()."""
    db_path = tmp_path / "traces.db"
    checkpointer = AgentLoupeCheckpointer(db_path=db_path)

    builder = StateGraph(SimpleState)

    async def async_node(s: SimpleState) -> SimpleState:
        return {"val": s["val"] * 3, "note": "async_computed"}

    builder.add_node("async_step", async_node)
    builder.add_edge(START, "async_step")
    builder.add_edge("async_step", END)

    graph = builder.compile(checkpointer=checkpointer)
    config = {"configurable": {"thread_id": "thread-async-test"}}

    res = await graph.ainvoke({"val": 7, "note": "start"}, config)
    assert res["val"] == 21
    assert res["note"] == "async_computed"

    cps = get_checkpoints_for_thread("thread-async-test", db_path=db_path)
    assert len(cps) == 3
    assert cps[-1].state["val"] == 21


def test_reducer_and_complex_state_snapshots(tmp_path: Path) -> None:
    """Verify reducer channels (Annotated[list, operator.add]) are captured losslessly at each superstep."""
    db_path = tmp_path / "traces.db"
    checkpointer = AgentLoupeCheckpointer(db_path=db_path)

    class ReducerState(TypedDict):
        messages: Annotated[list[str], operator.add]
        metadata: dict[str, int]

    builder = StateGraph(ReducerState)

    def node_first(s: ReducerState) -> dict:
        return {"messages": ["hello from first"], "metadata": {"first": 1}}

    def node_second(s: ReducerState) -> dict:
        return {"messages": ["hello from second"], "metadata": {"second": 2}}

    builder.add_node("first", node_first)
    builder.add_node("second", node_second)
    builder.add_edge(START, "first")
    builder.add_edge("first", "second")
    builder.add_edge("second", END)

    graph = builder.compile(checkpointer=checkpointer)
    config = {"configurable": {"thread_id": "thread-reducer-test"}}
    graph.invoke({"messages": ["initial_msg"], "metadata": {"init": 0}}, config)

    cps = get_checkpoints_for_thread("thread-reducer-test", db_path=db_path)
    assert len(cps) == 4

    # Verify state matches get_state_history for each step
    native_history = {
        h.metadata["step"]: h.values
        for h in graph.get_state_history(config)
    }

    for cp in cps:
        step = cp.superstep_index
        if step >= 0:
            assert cp.state == native_history[step]
        else:
            assert cp.metadata.get("source") == "input"

    # Verify final state accumulated list properly
    final_state = cps[-1].state
    assert final_state["messages"] == ["initial_msg", "hello from first", "hello from second"]
    assert final_state["metadata"] == {"second": 2}


def test_get_single_checkpoint_helper(tmp_path: Path) -> None:
    """Verify get_checkpoint helper retrieves by checkpoint_id with thread_id scoping."""
    db_path = tmp_path / "traces.db"
    checkpointer = AgentLoupeCheckpointer(db_path=db_path)

    builder = StateGraph(SimpleState)
    builder.add_node("step", lambda s: {"val": s["val"] + 1, "note": "ok"})
    builder.add_edge(START, "step")
    builder.add_edge("step", END)

    graph = builder.compile(checkpointer=checkpointer)
    config = {"configurable": {"thread_id": "single-query-test"}}
    graph.invoke({"val": 1, "note": "start"}, config)

    all_cps = get_checkpoints_for_thread("single-query-test", db_path=db_path)
    target_cp = all_cps[-1]

    # Retrieve by ID only
    fetched = get_checkpoint(target_cp.checkpoint_id, db_path=db_path)
    assert fetched is not None
    assert fetched.checkpoint_id == target_cp.checkpoint_id
    assert fetched.state == target_cp.state

    # Retrieve by ID and thread_id
    fetched_thread = get_checkpoint(target_cp.checkpoint_id, thread_id="single-query-test", db_path=db_path)
    assert fetched_thread is not None
    assert fetched_thread.checkpoint_id == target_cp.checkpoint_id

    # Retrieve with wrong thread_id returns None
    assert get_checkpoint(target_cp.checkpoint_id, thread_id="wrong-thread", db_path=db_path) is None
    # Retrieve non-existent ID returns None
    assert get_checkpoint("non-existent-id", db_path=db_path) is None
