"""Unit tests for Breakpoint & Fork mode (Phase v0.3.6)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TypedDict
import uuid

from fastapi.testclient import TestClient
from langgraph.graph import END, START, StateGraph
import pytest

from agentloupe.capture.checkpoint_saver import AgentLoupeCheckpointer
from agentloupe.diff.engine import diff_runs
from agentloupe.integrations.langgraph import (
    AgentLoupeCallbackHandler,
    clear_thread_run_mappings,
    instrument,
)
from agentloupe.otel.provider import create_tracer_provider
from agentloupe.otel.sqlite_exporter import SQLiteSpanExporter
from agentloupe.replay.breakpoints import (
    clear_breakpoints,
    clear_sessions,
    get_breakpoints,
    get_session,
    is_breakpoint,
    register_session,
    remove_breakpoint,
    resume_session,
    set_breakpoint,
    sync_breakpoints_to_graph,
)
from agentloupe.replay.fork import fork_run
from agentloupe.server.app import create_app
from agentloupe.storage.db import get_checkpoints, get_connection, init_db


class PipelineState(TypedDict):
    val: str
    count: int


def _build_test_tracer_provider(db_path: Path):
    exporter = SQLiteSpanExporter(db_path=db_path)
    provider = create_tracer_provider(exporter=exporter)
    return provider, exporter


@pytest.fixture(autouse=True)
def clean_registries():
    """Ensure breakpoint, session, and ambient OTel context are clean between tests."""
    from opentelemetry import context, trace

    clear_breakpoints()
    clear_sessions()
    clear_thread_run_mappings()
    token = context.attach(trace.set_span_in_context(trace.INVALID_SPAN, context.Context()))
    yield
    try:
        context.detach(token)
    except Exception:
        pass
    clear_breakpoints()
    clear_sessions()
    clear_thread_run_mappings()


def test_breakpoint_registry_management():
    """Verify setting, checking, removing, and clearing breakpoints."""
    assert len(get_breakpoints()) == 0
    assert not is_breakpoint("node_a")

    # Set breakpoints
    bps = set_breakpoint("node_a")
    assert "node_a" in bps
    assert is_breakpoint("node_a")

    set_breakpoint("node_b")
    assert is_breakpoint("node_b")
    assert get_breakpoints() == {"node_a", "node_b"}

    # Remove single breakpoint
    bps = remove_breakpoint("node_a")
    assert "node_a" not in bps
    assert not is_breakpoint("node_a")
    assert is_breakpoint("node_b")

    # Clear all
    bps = clear_breakpoints()
    assert len(bps) == 0
    assert not is_breakpoint("node_b")


def test_live_graph_pause_on_breakpoint_and_resume(tmp_path: Path):
    """Verify live LangGraph pipeline execution pauses at a registered breakpoint and resumes."""
    db_path = tmp_path / "traces.db"
    provider, exporter = _build_test_tracer_provider(db_path)
    tracer = provider.get_tracer("test.breakpoint")
    handler = AgentLoupeCallbackHandler(tracer=tracer)

    checkpointer = AgentLoupeCheckpointer(db_path=db_path)

    builder = StateGraph(PipelineState)
    builder.add_node("step1", lambda s: {"val": s["val"] + " -> step1", "count": s["count"] + 1})
    builder.add_node("step2", lambda s: {"val": s["val"] + " -> step2", "count": s["count"] + 1})
    builder.add_node("step3", lambda s: {"val": s["val"] + " -> step3", "count": s["count"] + 1})
    builder.add_edge(START, "step1")
    builder.add_edge("step1", "step2")
    builder.add_edge("step2", "step3")
    builder.add_edge("step3", END)

    # Set breakpoint on step2
    set_breakpoint("step2")

    graph = builder.compile(checkpointer=checkpointer)
    instrument(graph, handler=handler, checkpointer=checkpointer, db_path=db_path)

    run_id = "test-live-run-1"
    thread_id = "thread-live-1"
    config = {
        "configurable": {"thread_id": thread_id},
        "callbacks": [handler],
    }

    # Register active session
    register_session(run_id=run_id, graph=graph, config=config, thread_id=thread_id)

    # Invoke pipeline: should execute step1 and pause before step2
    graph.invoke({"val": "init", "count": 0}, config=config)

    # Inspect paused state
    state_snap = graph.get_state(config)
    assert state_snap.values == {"val": "init -> step1", "count": 1}
    assert state_snap.next == ("step2",)

    session = get_session(run_id)
    assert session is not None
    assert session.status == "paused"

    # Resume session via resume_session API
    res = resume_session(run_id=run_id)
    assert res == {"val": "init -> step1 -> step2 -> step3", "count": 3}

    # Verify session completed
    assert session.status == "completed"
    final_state = graph.get_state(config)
    assert final_state.next == ()

    handler.close()
    exporter.shutdown()
    provider.shutdown()


def test_fork_run_shared_history_and_independent_continuation(tmp_path: Path):
    """Verify forking from an intermediate checkpoint shares ancestry and continues independently."""
    db_path = tmp_path / "traces.db"
    provider, exporter = _build_test_tracer_provider(db_path)
    tracer = provider.get_tracer("test.fork")
    handler = AgentLoupeCallbackHandler(tracer=tracer)

    checkpointer = AgentLoupeCheckpointer(db_path=db_path)

    builder = StateGraph(PipelineState)
    builder.add_node("step1", lambda s: {"val": s["val"] + " -> step1", "count": s["count"] + 1})
    builder.add_node("step2", lambda s: {"val": s["val"] + " -> step2", "count": s["count"] + 1})
    builder.add_node("step3", lambda s: {"val": s["val"] + " -> step3", "count": s["count"] + 1})
    builder.add_edge(START, "step1")
    builder.add_edge("step1", "step2")
    builder.add_edge("step2", "step3")
    builder.add_edge("step3", END)

    set_breakpoint("step2")

    graph = builder.compile(checkpointer=checkpointer)
    instrument(graph, handler=handler, checkpointer=checkpointer, db_path=db_path)

    parent_run_id = "parent-run-100"
    parent_thread = "thread-parent-100"
    config = {
        "configurable": {"thread_id": parent_thread},
        "callbacks": [handler],
    }

    register_session(run_id=parent_run_id, graph=graph, config=config, thread_id=parent_thread)

    # Initial invoke pauses before step2
    graph.invoke({"val": "root", "count": 0}, config=config)

    paused_state = graph.get_state(config)
    fork_checkpoint_id = paused_state.config["configurable"]["checkpoint_id"]
    assert fork_checkpoint_id is not None

    parent_cps = get_checkpoints(parent_run_id, db_path=db_path)
    assert len(parent_cps) >= 2

    # Fork run without state modification
    fork_res = fork_run(
        parent_run_id=parent_run_id,
        checkpoint_id=fork_checkpoint_id,
        new_run_id="child-run-200",
        db_path=db_path,
    )

    assert fork_res.parent_run_id == parent_run_id
    assert fork_res.new_run_id == "child-run-200"
    assert fork_res.checkpoint_id == fork_checkpoint_id
    assert fork_res.checkpoints_copied >= 2
    assert not fork_res.has_state_modification

    # Verify copied checkpoints in SQLite
    child_cps = get_checkpoints("child-run-200", db_path=db_path)
    assert len(child_cps) == fork_res.checkpoints_copied
    target_child_cp = next(c for c in child_cps if c.checkpoint_id == fork_checkpoint_id)
    assert target_child_cp.metadata.get("agentloupe.forked_from_run_id") == parent_run_id
    assert target_child_cp.metadata.get("agentloupe.forked_from_checkpoint_id") == fork_checkpoint_id

    # Verify active session for child was created and can be resumed independently
    child_session = get_session("child-run-200")
    assert child_session is not None
    assert child_session.thread_id == fork_res.new_thread_id

    # Resume child session
    child_res = resume_session("child-run-200")
    assert child_res["val"] == "root -> step1 -> step2 -> step3"
    assert child_res["count"] == 3

    # Verify parent is still paused at step2
    parent_state = graph.get_state(config)
    assert parent_state.next == ("step2",)
    assert parent_state.values == {"val": "root -> step1", "count": 1}

    # Resume parent
    parent_res = resume_session(parent_run_id)
    assert parent_res["val"] == "root -> step1 -> step2 -> step3"

    handler.close()
    exporter.shutdown()
    provider.shutdown()


def test_fork_with_modified_state(tmp_path: Path):
    """Verify forking with modified state updates the target checkpoint and continuation runs with it."""
    db_path = tmp_path / "traces.db"
    provider, exporter = _build_test_tracer_provider(db_path)
    tracer = provider.get_tracer("test.fork.mod")
    handler = AgentLoupeCallbackHandler(tracer=tracer)

    checkpointer = AgentLoupeCheckpointer(db_path=db_path)

    builder = StateGraph(PipelineState)
    builder.add_node("step1", lambda s: {"val": s["val"] + " -> step1", "count": s["count"] + 1})
    builder.add_node("step2", lambda s: {"val": s["val"] + " -> step2", "count": s["count"] + 1})
    builder.add_edge(START, "step1")
    builder.add_edge("step1", "step2")
    builder.add_edge("step2", END)

    set_breakpoint("step2")

    graph = builder.compile(checkpointer=checkpointer)
    instrument(graph, handler=handler, checkpointer=checkpointer, db_path=db_path)

    parent_run_id = "parent-run-mod"
    config = {
        "configurable": {"thread_id": "thread-mod-parent"},
        "callbacks": [handler],
    }
    register_session(run_id=parent_run_id, graph=graph, config=config, thread_id="thread-mod-parent")

    graph.invoke({"val": "hello", "count": 0}, config=config)
    paused_state = graph.get_state(config)
    fork_cp_id = paused_state.config["configurable"]["checkpoint_id"]

    # Fork with modified state
    fork_res = fork_run(
        parent_run_id=parent_run_id,
        checkpoint_id=fork_cp_id,
        modified_state={"val": "hello -> step1 (MODIFIED)", "count": 10},
        new_run_id="child-run-mod",
        db_path=db_path,
    )

    assert fork_res.has_state_modification is True
    child_cps = get_checkpoints("child-run-mod", db_path=db_path)
    forked_cp = next(c for c in child_cps if c.checkpoint_id == fork_cp_id)
    assert forked_cp.state["val"] == "hello -> step1 (MODIFIED)"
    assert forked_cp.state["count"] == 10
    assert forked_cp.metadata.get("agentloupe.state_modified") is True

    # Resume child session: step2 should execute on the modified state
    child_res = resume_session("child-run-mod")
    assert child_res["val"] == "hello -> step1 (MODIFIED) -> step2"
    assert child_res["count"] == 11

    handler.close()
    exporter.shutdown()
    provider.shutdown()


def test_diff_runs_parent_and_forked_run(tmp_path: Path):
    """Verify diffing parent run and forked run proves identical steps up to fork and divergence after."""
    db_path = tmp_path / "traces.db"
    provider, exporter = _build_test_tracer_provider(db_path)
    tracer = provider.get_tracer("test.diff.fork")
    handler = AgentLoupeCallbackHandler(tracer=tracer)

    checkpointer = AgentLoupeCheckpointer(db_path=db_path)

    builder = StateGraph(PipelineState)
    builder.add_node("step1", lambda s: {"val": s["val"] + " -> step1", "count": s["count"] + 1})
    builder.add_node("step2", lambda s: {"val": s["val"] + " -> step2", "count": s["count"] + 1})
    builder.add_node("step3", lambda s: {"val": s["val"] + " -> step3", "count": s["count"] + 1})
    builder.add_edge(START, "step1")
    builder.add_edge("step1", "step2")
    builder.add_edge("step2", "step3")
    builder.add_edge("step3", END)

    set_breakpoint("step2")

    graph = builder.compile(checkpointer=checkpointer)
    instrument(graph, handler=handler, checkpointer=checkpointer, db_path=db_path)

    parent_run = "diff-parent-run"
    config_parent = {
        "configurable": {"thread_id": "diff-thread-parent"},
        "callbacks": [handler],
    }
    register_session(run_id=parent_run, graph=graph, config=config_parent, thread_id="diff-thread-parent")

    graph.invoke({"val": "base", "count": 0}, config=config_parent)
    fork_cp_id = graph.get_state(config_parent).config["configurable"]["checkpoint_id"]

    # Fork run with modified state
    fork_run(
        parent_run_id=parent_run,
        checkpoint_id=fork_cp_id,
        modified_state={"val": "base -> step1_MODIFIED"},
        new_run_id="diff-child-run",
        db_path=db_path,
    )

    # Resume parent to completion
    resume_session(parent_run)

    # Resume child to completion
    resume_session("diff-child-run")

    handler.close()
    exporter.shutdown()
    provider.shutdown()

    # Diff parent vs child
    diff = diff_runs(parent_run, "diff-child-run", db_path=db_path)
    assert not diff.is_identical
    assert len(diff.aligned_steps) > 0

    # Earlier step (e.g. step1 or input) should be identical or aligned
    step1_matches = [s for s in diff.aligned_steps if s.node_name == "step1"]
    if step1_matches:
        # Step1 execution is aligned
        assert step1_matches[0].status in ("identical", "modified")

    # State divergence must be flagged
    assert diff.summary.has_state_divergence is True


def test_fastapi_endpoints_fork_breakpoints_resume(tmp_path: Path):
    """Verify FastAPI endpoints: /api/breakpoints, /api/runs/{run_id}/fork, /api/runs/{run_id}/resume."""
    db_path = tmp_path / "traces.db"
    init_db(db_path)
    app = create_app(db_path=db_path)
    client = TestClient(app)

    # 1. Breakpoints endpoint
    res = client.get("/api/breakpoints")
    assert res.status_code == 200
    assert res.json() == {"breakpoints": []}

    res = client.post("/api/breakpoints", json={"node_name": "eval_node"})
    assert res.status_code == 200
    assert "eval_node" in res.json()["breakpoints"]

    res = client.get("/api/breakpoints")
    assert res.json()["breakpoints"] == ["eval_node"]

    res = client.post("/api/breakpoints", json={"node_name": "eval_node", "action": "remove"})
    assert res.status_code == 200
    assert "eval_node" not in res.json()["breakpoints"]

    # 2. Fork endpoint - 404 on non-existent run
    res = client.post(
        "/api/runs/non-existent-run/fork",
        json={"checkpoint_id": "cp_123"},
    )
    assert res.status_code == 404

    # 3. Resume endpoint - 404 when no session registered
    res = client.post("/api/runs/non-existent-run/resume")
    assert res.status_code == 404

    # 4. Live execution and endpoint testing
    provider, exporter = _build_test_tracer_provider(db_path)
    tracer = provider.get_tracer("test.api")
    handler = AgentLoupeCallbackHandler(tracer=tracer)
    checkpointer = AgentLoupeCheckpointer(db_path=db_path)

    builder = StateGraph(PipelineState)
    builder.add_node("step1", lambda s: {"val": s["val"] + " 1", "count": 1})
    builder.add_node("step2", lambda s: {"val": s["val"] + " 2", "count": 2})
    builder.add_edge(START, "step1")
    builder.add_edge("step1", "step2")
    builder.add_edge("step2", END)

    set_breakpoint("step2")
    graph = builder.compile(checkpointer=checkpointer)
    instrument(graph, handler=handler, checkpointer=checkpointer, db_path=db_path)

    run_id = "api-test-run"
    cfg = {"configurable": {"thread_id": "thread-api-test"}, "callbacks": [handler]}
    register_session(run_id=run_id, graph=graph, config=cfg, thread_id="thread-api-test")

    graph.invoke({"val": "init", "count": 0}, config=cfg)
    cp_id = graph.get_state(cfg).config["configurable"]["checkpoint_id"]

    # Fork via POST /api/runs/{run_id}/fork
    fork_resp = client.post(
        f"/api/runs/{run_id}/fork",
        json={
            "checkpoint_id": cp_id,
            "modified_state": {"val": "init 1 MODIFIED"},
            "new_run_id": "api-forked-run",
        },
    )
    assert fork_resp.status_code == 200
    fork_data = fork_resp.json()
    assert fork_data["new_run_id"] == "api-forked-run"
    assert fork_data["has_state_modification"] is True

    # Resume via POST /api/runs/{run_id}/resume
    resume_resp = client.post("/api/runs/api-forked-run/resume")
    assert resume_resp.status_code == 200
    resume_data = resume_resp.json()
    assert resume_data["status"] == "resumed"
    assert resume_data["result"] == {"val": "init 1 MODIFIED 2", "count": 2}

    handler.close()
    exporter.shutdown()
    provider.shutdown()
