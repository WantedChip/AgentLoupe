"""AgentLoupe OpenTelemetry Adapter for CrewAI.

Implements Pattern B (OpenTelemetry SpanProcessor) as documented in:
docs/integrations/framework-integration-guide.md

Translates OpenLLMetry / opentelemetry-instrumentation-crewai spans,
agent boundaries, hierarchical routing decisions, and tool executions
into the frozen AgentLoupe OpenTelemetry v1.0 schema contract.
"""

from __future__ import annotations

import json
from typing import Any

from opentelemetry.context import Context
from opentelemetry.sdk.trace import ReadableSpan, SpanProcessor, TracerProvider
from opentelemetry.trace import Span

from agentloupe.capture.rationale import extract_decision_rationale
from agentloupe.otel.semconv import (
    AGENTLOUPE_DECISION_CONFIDENCE,
    AGENTLOUPE_DECISION_REASON,
    AGENTLOUPE_DECISION_SELECTED_EDGE,
    AGENTLOUPE_NODE_NAME,
    AGENTLOUPE_RUN_ID,
    AGENTLOUPE_SUBGRAPH,
    GEN_AI_OPERATION_NAME,
    GEN_AI_SYSTEM,
    GEN_AI_TOOL_NAME,
    GenAiOperationName,
    GenAiSystem,
)

GEN_AI_TOOL_CALL_ARGUMENTS = "gen_ai.tool.call.arguments"
GEN_AI_TOOL_CALL_RESULT = "gen_ai.tool.call.result"


class CrewAILoupeAdapter(SpanProcessor):
    """OpenTelemetry SpanProcessor translating CrewAI telemetry to AgentLoupe v1.0.

    Adheres strictly to the external integration contract:
    - Normalizes agent personas to agentloupe.node.name and gen_ai.agent.name
    - Preserves hierarchical team boundaries in agentloupe.subgraph
    - Maps tool execution spans to gen_ai.operation.name="execute_tool"
    - Extracts hierarchical manager delegation decisions to agentloupe.decision.*
    - Enforces agentloupe.run_id propagation across the trace
    """

    def __init__(
        self,
        run_id: str | None = None,
        default_subgraph: str = "crew",
    ) -> None:
        self.default_run_id = run_id
        self.default_subgraph = default_subgraph

    def on_start(self, span: Span, parent_context: Context | None = None) -> None:
        """Invoked when an OpenTelemetry span starts."""
        # Enforce agentloupe.run_id if configured
        if self.default_run_id:
            span.set_attribute(AGENTLOUPE_RUN_ID, self.default_run_id)

        # Default system identifier for non-provider spans
        span.set_attribute(GEN_AI_SYSTEM, GenAiSystem.CREW_AI.value)

    def on_end(self, span: ReadableSpan) -> None:
        """Invoked when an OpenTelemetry span finishes."""
        raw_attrs = getattr(span, "_attributes", None)
        if raw_attrs is None:
            return

        # Handle OpenTelemetry BoundedAttributes immutability
        if hasattr(raw_attrs, "_dict") and isinstance(raw_attrs._dict, dict):
            attrs = raw_attrs._dict
        else:
            attrs = raw_attrs

        span_name = str(span.name or "").strip()
        span_name_lower = span_name.lower()

        # -----------------------------------------------------------------
        # 1. System Identifier & Run ID
        # -----------------------------------------------------------------
        if GEN_AI_SYSTEM not in attrs:
            attrs[GEN_AI_SYSTEM] = GenAiSystem.CREW_AI.value

        if AGENTLOUPE_RUN_ID not in attrs and self.default_run_id:
            attrs[AGENTLOUPE_RUN_ID] = self.default_run_id

        # -----------------------------------------------------------------
        # 2. Tool Executions (Function Calls)
        # -----------------------------------------------------------------
        is_tool_span = (
            "crewai.tool.name" in attrs
            or "tool.name" in attrs
            or span_name_lower.startswith("tool:")
            or span_name_lower.startswith("execute_tool:")
            or attrs.get("traceloop.span.kind") == "tool"
            or attrs.get(GEN_AI_OPERATION_NAME) == GenAiOperationName.EXECUTE_TOOL.value
        )

        if is_tool_span:
            attrs[GEN_AI_OPERATION_NAME] = GenAiOperationName.EXECUTE_TOOL.value

            raw_tool = (
                attrs.get("crewai.tool.name")
                or attrs.get("tool.name")
                or span_name.replace("Tool:", "").replace("execute_tool:", "").strip()
            )
            clean_tool = str(raw_tool)
            attrs[GEN_AI_TOOL_NAME] = clean_tool
            attrs["agentloupe.tool.name"] = clean_tool

            # Arguments normalization
            raw_args = (
                attrs.get("crewai.tool.args")
                or attrs.get("tool.args")
                or attrs.get(GEN_AI_TOOL_CALL_ARGUMENTS)
                or attrs.get("arguments")
                or attrs.get("args")
            )
            if raw_args is not None:
                if isinstance(raw_args, (dict, list)):
                    attrs[GEN_AI_TOOL_CALL_ARGUMENTS] = json.dumps(raw_args)
                else:
                    attrs[GEN_AI_TOOL_CALL_ARGUMENTS] = str(raw_args)

            # Results normalization
            raw_result = (
                attrs.get("crewai.tool.result")
                or attrs.get("tool.result")
                or attrs.get(GEN_AI_TOOL_CALL_RESULT)
                or attrs.get("result")
            )
            if raw_result is not None:
                if isinstance(raw_result, (dict, list)):
                    attrs[GEN_AI_TOOL_CALL_RESULT] = json.dumps(raw_result)
                else:
                    attrs[GEN_AI_TOOL_CALL_RESULT] = str(raw_result)

            return  # Done processing tool span

        # -----------------------------------------------------------------
        # 3. Model Request / Chat Invocations
        # -----------------------------------------------------------------
        if (
            attrs.get(GEN_AI_OPERATION_NAME) in ("chat", "completion", "text_completion")
            or "gen_ai.request.model" in attrs
            or span_name_lower.startswith("chat ")
            or "llm" in span_name_lower
        ):
            # Model spans keep their own operation and system provider (e.g. OpenAI/Anthropic)
            return

        # -----------------------------------------------------------------
        # 4. Root Crew Span (Workflow Kickoff)
        # -----------------------------------------------------------------
        has_parent = False
        if hasattr(span, "parent") and span.parent is not None:
            has_parent = bool(getattr(span.parent, "is_valid", False))
        elif hasattr(span, "parent_span_id"):
            has_parent = getattr(span, "parent_span_id") is not None

        is_root_crew = (
            not has_parent
            or span_name_lower.endswith(".kickoff")
            or span_name_lower.startswith("crew:")
            or span_name_lower == "crew.kickoff"
            or attrs.get("traceloop.span.kind") == "workflow"
        )

        if is_root_crew:
            if GEN_AI_OPERATION_NAME not in attrs:
                attrs[GEN_AI_OPERATION_NAME] = "chain"
            # Note: We intentionally avoid setting agentloupe.node.name on the root span
            # container, allowing child agent/task spans to represent individual DAG nodes.
            return

        # -----------------------------------------------------------------
        # 5. Agent Boundaries & Task Steps
        # -----------------------------------------------------------------
        is_agent_span = (
            "crewai.agent.role" in attrs
            or span_name_lower.startswith("agent:")
            or attrs.get("traceloop.span.kind") == "agent"
            or "agent" in span_name_lower
        )

        is_task_span = (
            "crewai.task.description" in attrs
            or span_name_lower.startswith("task:")
            or attrs.get("traceloop.span.kind") == "task"
            or "task" in span_name_lower
        )

        if is_agent_span or is_task_span:
            attrs[GEN_AI_OPERATION_NAME] = "node"

            # Derive agent role
            role = (
                attrs.get("crewai.agent.role")
                or (
                    span_name.replace("Agent:", "").replace(".execute_task", "").strip()
                    if is_agent_span
                    else None
                )
            )
            if role:
                attrs["agent.role"] = str(role)

            # Stable node name for DAG layout & Myers Diff
            if AGENTLOUPE_NODE_NAME not in attrs:
                if role:
                    slug = str(role).lower().replace(" ", "_")
                    attrs[AGENTLOUPE_NODE_NAME] = slug
                elif is_task_span:
                    task_label = (
                        attrs.get("crewai.task.name")
                        or span_name.replace("Task:", "").strip()
                    )
                    attrs[AGENTLOUPE_NODE_NAME] = (
                        str(task_label).lower().replace(" ", "_")[:32]
                    )
                else:
                    attrs[AGENTLOUPE_NODE_NAME] = span_name

            # Subgraph assignment for hierarchical visibility
            if AGENTLOUPE_SUBGRAPH not in attrs:
                crew_subgraph = (
                    attrs.get("crewai.crew_name")
                    or self.default_subgraph
                )
                attrs[AGENTLOUPE_SUBGRAPH] = str(crew_subgraph)

        # -----------------------------------------------------------------
        # 6. Hierarchical Routing & Decision Rationale Extraction
        # -----------------------------------------------------------------
        # Check explicit CrewAI delegation attributes
        delegation_target = (
            attrs.get("crewai.delegation.target_agent")
            or attrs.get("delegation_target")
            or attrs.get(AGENTLOUPE_DECISION_SELECTED_EDGE)
        )
        delegation_thought = (
            attrs.get("crewai.thought")
            or attrs.get("crewai.delegation.thought")
            or attrs.get("thought")
            or attrs.get(AGENTLOUPE_DECISION_REASON)
        )
        is_delegation = (
            attrs.get("crewai.action") == "Delegate work to coworker"
            or delegation_target is not None
        )

        if is_delegation and delegation_target:
            clean_edge = str(delegation_target).lower().replace(" ", "_")
            attrs[AGENTLOUPE_DECISION_SELECTED_EDGE] = clean_edge
            attrs[AGENTLOUPE_DECISION_REASON] = str(
                delegation_thought or f"Delegating task to {delegation_target}"
            )
            if AGENTLOUPE_DECISION_CONFIDENCE not in attrs:
                attrs[AGENTLOUPE_DECISION_CONFIDENCE] = float(
                    attrs.get("crewai.confidence", 0.95)
                )

        # Fallback: inspect output payload via extract_decision_rationale
        has_rationale = (
            AGENTLOUPE_DECISION_REASON in attrs
            or AGENTLOUPE_DECISION_SELECTED_EDGE in attrs
        )
        if not has_rationale:
            candidate_payload = (
                attrs.get("crewai.task.output")
                or attrs.get("agentloupe.output")
                or attrs.get("final_result")
                or attrs.get("output")
            )
            if candidate_payload is not None:
                parsed = extract_decision_rationale(candidate_payload)
                if parsed.has_rationale:
                    if parsed.reason and AGENTLOUPE_DECISION_REASON not in attrs:
                        attrs[AGENTLOUPE_DECISION_REASON] = str(parsed.reason)
                    if (
                        parsed.selected_edge
                        and AGENTLOUPE_DECISION_SELECTED_EDGE not in attrs
                    ):
                        attrs[AGENTLOUPE_DECISION_SELECTED_EDGE] = (
                            str(parsed.selected_edge).lower().replace(" ", "_")
                        )
                    if (
                        parsed.confidence is not None
                        and AGENTLOUPE_DECISION_CONFIDENCE not in attrs
                    ):
                        attrs[AGENTLOUPE_DECISION_CONFIDENCE] = float(parsed.confidence)

    def shutdown(self) -> None:
        """Shutdown hook."""
        pass

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        """Flush hook."""
        return True


def configure_agentloupe_crewai(
    provider: TracerProvider | None = None,
    run_id: str | None = None,
    default_subgraph: str = "hierarchical_crew",
) -> CrewAILoupeAdapter:
    """Convenience helper to attach CrewAILoupeAdapter to a TracerProvider.

    Args:
        provider: TracerProvider instance. If None, uses global provider.
        run_id: Optional default run_id for grouping spans.
        default_subgraph: Name of the crew subgraph for hierarchical layout.

    Returns:
        The registered CrewAILoupeAdapter instance.
    """
    from opentelemetry import trace

    if provider is None:
        provider = trace.get_tracer_provider()  # type: ignore[assignment]

    adapter = CrewAILoupeAdapter(run_id=run_id, default_subgraph=default_subgraph)
    if hasattr(provider, "add_span_processor"):
        provider.add_span_processor(adapter)
    return adapter
