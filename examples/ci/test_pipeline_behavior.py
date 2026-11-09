"""Example: Testing Agent Pipeline Behavior with AgentLoupe in Pytest (v0.7.4).

Demonstrates how to test multi-agent pipelines against golden baselines using:
1. `agentloupe_baseline` fixture directly (`assert_matches`).
2. `@pytest.mark.agentloupe_baseline(...)` marker returning the candidate run.
3. Combining marker and fixture for zero-boilerplate path resolution.
4. Overriding CI regression policies (e.g., rationale drift tolerance).

Run this test suite with:
    pytest examples/ci/test_pipeline_behavior.py
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from agentloupe.ci.baseline import (
    BaselineDoc,
    EdgeTraversal,
    NodeVisit,
    ToolCallSummary,
    compute_args_hash,
)
from agentloupe.ci.pytest_plugin import AgentLoupeBaseline

BASELINE_PATH = "examples/ci/baselines/customer_support.baseline.json"


# ---------------------------------------------------------------------------
# Simulated Multi-Agent Pipeline
# ---------------------------------------------------------------------------


def run_customer_support_pipeline(
    ticket_text: str,
    *,
    variant: str = "standard",
) -> BaselineDoc:
    """Simulate a customer support agent pipeline that classifies and responds.

    Returns a BaselineDoc representing the execution trace.
    In real usage, this would run your LangGraph or PydanticAI graph and extract
    the run from SQLite via run_id or extract_baseline(run_id).
    """
    if variant == "standard":
        # Standard workflow: classify -> search_kb -> draft_response
        nodes = [
            NodeVisit(name="classify_ticket", step_index=0),
            NodeVisit(name="search_kb", step_index=1),
            NodeVisit(name="draft_response", step_index=2),
        ]
        edges = [
            EdgeTraversal(
                source="classify_ticket",
                target="search_kb",
                rationale="Ticket contains billing inquiry; querying knowledge base articles.",
            ),
            EdgeTraversal(
                source="search_kb",
                target="draft_response",
                rationale="Found 2 matching KB articles; generating customer response.",
            ),
        ]
        tools = [
            ToolCallSummary(
                name="knowledge_base_search",
                args_hash=compute_args_hash({"category": "billing", "query": ticket_text}),
            )
        ]
    elif variant == "drifted_rationale":
        # Same graph nodes and tools, but slightly altered rationale wording
        nodes = [
            NodeVisit(name="classify_ticket", step_index=0),
            NodeVisit(name="search_kb", step_index=1),
            NodeVisit(name="draft_response", step_index=2),
        ]
        edges = [
            EdgeTraversal(
                source="classify_ticket",
                target="search_kb",
                rationale="Billing question identified; searching knowledge base for policy details.",
            ),
            EdgeTraversal(
                source="search_kb",
                target="draft_response",
                rationale="Retrieved 2 relevant articles; drafting helpful reply to user.",
            ),
        ]
        tools = [
            ToolCallSummary(
                name="knowledge_base_search",
                args_hash=compute_args_hash({"category": "billing", "query": ticket_text}),
            )
        ]
    else:
        # Diverged workflow (unexpected extra approval node)
        nodes = [
            NodeVisit(name="classify_ticket", step_index=0),
            NodeVisit(name="manager_escalation", step_index=1),
            NodeVisit(name="draft_response", step_index=2),
        ]
        edges = [
            EdgeTraversal(
                source="classify_ticket",
                target="manager_escalation",
                rationale="Escalating due to refund request.",
            ),
            EdgeTraversal(
                source="manager_escalation",
                target="draft_response",
                rationale="Manager approved refund; drafting reply.",
            ),
        ]
        tools = []

    return BaselineDoc(
        framework="langgraph",
        nodes=nodes,
        edges=edges,
        tool_calls=tools,
        metadata={"ticket": ticket_text, "variant": variant},
    )


# ---------------------------------------------------------------------------
# Test Cases Demonstrating Pytest Plugin Usage
# ---------------------------------------------------------------------------


def test_pipeline_with_fixture(agentloupe_baseline: AgentLoupeBaseline):
    """Style 1: Use `agentloupe_baseline` fixture directly with explicit path."""
    # Execute candidate pipeline
    candidate = run_customer_support_pipeline("How do I update my payment method?", variant="standard")

    # Assert no behavioral regressions against golden baseline
    result = agentloupe_baseline.assert_matches(candidate, baseline_path=BASELINE_PATH)
    assert result.passed
    assert len(result.structural_changes) == 0


@pytest.mark.agentloupe_baseline(BASELINE_PATH)
def test_pipeline_with_marker_declarative():
    """Style 2: Use `@pytest.mark.agentloupe_baseline` marker returning candidate."""
    # Returning candidate run or BaselineDoc triggers automatic assertion
    return run_customer_support_pipeline("How do I update my payment method?", variant="standard")


@pytest.mark.agentloupe_baseline(BASELINE_PATH)
def test_pipeline_with_marker_and_fixture(agentloupe_baseline: AgentLoupeBaseline):
    """Style 3: Marker provides baseline path; fixture runs assert_matches(candidate)."""
    candidate = run_customer_support_pipeline("How do I update my payment method?", variant="standard")

    # No need to re-specify baseline path — resolved automatically from marker!
    result = agentloupe_baseline.assert_matches(candidate)
    assert result.passed


def test_pipeline_advisory_rationale_drift(agentloupe_baseline: AgentLoupeBaseline):
    """Demonstrates that rationale phrasing drift passes with advisory warnings by default."""
    candidate = run_customer_support_pipeline("How do I update my payment method?", variant="drifted_rationale")

    # In default mode (fail_on_rationale_change=False), phrasing drift passes with warnings
    result = agentloupe_baseline.assert_matches(
        candidate,
        baseline_path=BASELINE_PATH,
        fail_on_rationale_change=False,
    )
    assert result.passed
    assert any("drif" in r.description.lower() for r in result.rationale_changes)


def test_pipeline_divergence_fails_cleanly(agentloupe_baseline: AgentLoupeBaseline):
    """Demonstrates that unexpected structural drift raises a clean AssertionError."""
    # Run the altered pipeline with an unexpected manager_escalation step
    candidate = run_customer_support_pipeline("How do I update my payment method?", variant="diverged")

    with pytest.raises(AssertionError) as exc_info:
        agentloupe_baseline.assert_matches(candidate, baseline_path=BASELINE_PATH)

    # The assertion error message contains the human-readable CI diff summary
    error_message = str(exc_info.value)
    assert "CI Diff: FAILED." in error_message
    assert "structural change(s) detected" in error_message
