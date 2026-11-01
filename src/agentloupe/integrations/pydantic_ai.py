"""PydanticAI integration for AgentLoupe.

Wires PydanticAI's native OpenTelemetry instrumentation directly into AgentLoupe's
global TracerProvider and local server / SQLite trace store.

Unlike LangGraph (which requires an explicit callback handler to translate internal
Pregel graph events into spans), PydanticAI natively emits OpenTelemetry-compliant spans.
This integration is therefore primarily wiring:
1. Ensuring AgentLoupe's TracerProvider (configured for the local server / SQLite storage)
   is active as the OpenTelemetry provider before agents execute.
2. Hooking into PydanticAI's instrumentation entry points:
   - Global instrumentation via `Agent.instrument_all(settings)`
   - Per-agent instrumentation via `agent.instrument = settings`
   - Per-model instrumentation via `InstrumentedModel(model, settings)`
3. Guaranteeing strict idempotency across repeated calls in the same process.

Attribute Divergence Reference (LangGraph vs. PydanticAI)
---------------------------------------------------------
The Phase v0.2 UI unifies execution traces from both LangGraph and PydanticAI into a
single timeline and DAG graph view. Below is the reference map of how attribute names,
payloads, and hierarchies differ between the two frameworks:

1. Root Span & Run Identification:
   - LangGraph: Root span is named after the graph or 'LangGraph'; operation is 'chain';
     run ID is stored in 'agentloupe.run_id' and reflected in the virtual column 'run_id'.
   - PydanticAI: Root span is named 'invoke_agent {agent_name}' (or 'agent run' in v2);
     operation is 'invoke_agent'; run ID is stored in 'gen_ai.agent.call.id'; conversation
     ID is stored in 'gen_ai.conversation.id'. The SQLite storage virtual column 'run_id'
     coalesces 'agentloupe.run_id' with 'trace_id' so both group cleanly by trace.

2. Model / LLM Request Spans:
   - Both frameworks name LLM spans 'chat {model_name}' and set 'gen_ai.operation.name' to 'chat'.
   - LangGraph stores prompt and completion payloads in 'gen_ai.content.prompt' and
     'gen_ai.content.completion'.
   - PydanticAI stores messages in structured OpenTelemetry GenAI JSON arrays:
     'gen_ai.input.messages' and 'gen_ai.output.messages'.
   - PydanticAI additionally captures complete conversation history on the root span in
     'pydantic_ai.all_messages' and final output in 'final_result'.
   - PydanticAI records provider name in 'gen_ai.provider.name' alongside 'gen_ai.system'.

3. Tool Execution Spans:
   - LangGraph names tool spans 'tool {tool_name}'.
   - PydanticAI names tool spans 'execute_tool {tool_name}'.
   - Both frameworks set 'gen_ai.operation.name' to 'execute_tool' and 'gen_ai.tool.name'
     to the function name.
   - Both frameworks set 'gen_ai.tool.call.arguments' and 'gen_ai.tool.call.result'.
   - PydanticAI sets 'gen_ai.tool.call.id' matching the model's tool call ID.

4. Token Usage & Costs:
   - LangGraph sets 'gen_ai.usage.input_tokens', 'gen_ai.usage.output_tokens', and
     'gen_ai.usage.total_tokens' on individual LLM spans.
   - PydanticAI sets 'gen_ai.usage.input_tokens' and 'gen_ai.usage.output_tokens' on model
     spans, and aggregates them on the root agent span under
     'gen_ai.aggregated_usage.input_tokens' and 'gen_ai.aggregated_usage.output_tokens'.

5. Error Handling & Exception Events:
   - Both frameworks set span status to StatusCode.ERROR upon unhandled failure.
   - Both frameworks record an 'exception' event with 'exception.type', 'exception.message',
     and 'exception.stacktrace' attributes.
   - PydanticAI additionally marks 'pydantic_ai.tool.failure_stage' for pre-execution errors.
"""

from __future__ import annotations

import logging
from pathlib import Path
import threading
from typing import Any, Mapping

from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider

from agentloupe.capture.rationale import extract_decision_rationale
from agentloupe.otel.provider import init_tracer_provider
from agentloupe.otel.semconv import (
    AGENTLOUPE_DECISION_CONFIDENCE,
    AGENTLOUPE_DECISION_REASON,
    AGENTLOUPE_DECISION_SELECTED_EDGE,
)

logger = logging.getLogger(__name__)

# Divergence map exported for Phase v0.2 UI team reference
PYDANTIC_AI_DIVERGENCE_MAP: Mapping[str, Mapping[str, Any]] = {
    "root_span": {
        "langgraph_span_name": "Graph name or 'LangGraph'",
        "pydantic_ai_span_name": "invoke_agent {agent_name} (v3+) or 'agent run' (v2)",
        "langgraph_operation": "chain",
        "pydantic_ai_operation": "invoke_agent",
        "langgraph_run_id_attr": "agentloupe.run_id",
        "pydantic_ai_run_id_attr": "gen_ai.agent.call.id",
        "pydantic_ai_conversation_id_attr": "gen_ai.conversation.id",
        "langgraph_input_payload_attr": "gen_ai.content.prompt",
        "pydantic_ai_input_payload_attr": "pydantic_ai.all_messages",
        "langgraph_output_payload_attr": "gen_ai.content.completion",
        "pydantic_ai_output_payload_attr": "final_result",
    },
    "model_request_span": {
        "langgraph_span_name": "chat {model_name} or llm {model_name}",
        "pydantic_ai_span_name": "chat {model_name}",
        "operation_name": "chat",
        "model_attr": "gen_ai.request.model",
        "system_attr": "gen_ai.system",
        "pydantic_ai_provider_attr": "gen_ai.provider.name",
        "langgraph_messages_attr": "gen_ai.content.prompt / gen_ai.content.completion",
        "pydantic_ai_messages_attr": "gen_ai.input.messages / gen_ai.output.messages",
        "pydantic_ai_tool_definitions_attr": "gen_ai.tool.definitions",
        "pydantic_ai_model_params_attr": "model_request_parameters",
    },
    "tool_execution_span": {
        "langgraph_span_name": "tool {tool_name}",
        "pydantic_ai_span_name": "execute_tool {tool_name} (v3+) or 'running tool' (v2)",
        "operation_name": "execute_tool",
        "tool_name_attr": "gen_ai.tool.name",
        "tool_call_id_attr": "gen_ai.tool.call.id",
        "tool_arguments_attr": "gen_ai.tool.call.arguments",
        "tool_result_attr": "gen_ai.tool.call.result",
        "pydantic_ai_failure_stage_attr": "pydantic_ai.tool.failure_stage",
    },
    "token_usage": {
        "langgraph_usage_attrs": [
            "gen_ai.usage.input_tokens",
            "gen_ai.usage.output_tokens",
            "gen_ai.usage.total_tokens",
        ],
        "pydantic_ai_model_usage_attrs": [
            "gen_ai.usage.input_tokens",
            "gen_ai.usage.output_tokens",
        ],
        "pydantic_ai_aggregated_root_attrs": [
            "gen_ai.aggregated_usage.input_tokens",
            "gen_ai.aggregated_usage.output_tokens",
        ],
    },
    "error_handling": {
        "status_code": "StatusCode.ERROR",
        "event_name": "exception",
        "event_attrs": ["exception.type", "exception.message", "exception.stacktrace"],
    },
}

_lock = threading.Lock()
_is_globally_configured: bool = False
_instrumented_agents: set[int] = set()
_patched_pydantic_ai_rationale: bool = False


def _ensure_pydantic_ai_rationale_hook() -> None:
    """Ensure PydanticAI Instrumentation.wrap_run is hooked to extract decision rationale."""
    global _patched_pydantic_ai_rationale
    with _lock:
        if _patched_pydantic_ai_rationale:
            return
        try:
            import pydantic_ai.capabilities.instrumentation as inst

            orig_wrap_run = inst.Instrumentation.wrap_run

            async def patched_wrap_run(self: Any, ctx: Any, *, handler: Any) -> Any:
                async def rationale_handler() -> Any:
                    res = await handler()
                    try:
                        current_span = trace.get_current_span()
                        if current_span.is_recording() and hasattr(res, "output"):
                            rationale = extract_decision_rationale(res.output)
                            if rationale.has_rationale:
                                if rationale.reason is not None:
                                    current_span.set_attribute(
                                        AGENTLOUPE_DECISION_REASON, str(rationale.reason)
                                    )
                                if rationale.selected_edge is not None:
                                    current_span.set_attribute(
                                        AGENTLOUPE_DECISION_SELECTED_EDGE, str(rationale.selected_edge)
                                    )
                                if rationale.confidence is not None:
                                    current_span.set_attribute(
                                        AGENTLOUPE_DECISION_CONFIDENCE, float(rationale.confidence)
                                    )
                    except Exception as exc:
                        logger.debug("Error extracting decision rationale in PydanticAI hook: %s", exc)
                    return res

                return await orig_wrap_run(self, ctx, handler=rationale_handler)

            inst.Instrumentation.wrap_run = patched_wrap_run
            _patched_pydantic_ai_rationale = True
        except Exception as e:
            logger.debug("Could not hook PydanticAI Instrumentation.wrap_run: %s", e)


def _get_active_provider(
    tracer_provider: TracerProvider | None = None,
    db_path: str | Path | None = None,
    use_server: bool | None = None,
) -> TracerProvider:
    """Obtain or initialize the global OpenTelemetry TracerProvider."""
    if tracer_provider is not None:
        return tracer_provider

    current = trace.get_tracer_provider()
    if isinstance(current, TracerProvider):
        return current

    return init_tracer_provider(
        db_path=db_path,
        use_server=use_server,
        set_global=True,
    )


def _build_instrumentation_settings(provider: TracerProvider) -> Any:
    """Build PydanticAI InstrumentationSettings bound to the target TracerProvider."""
    try:
        from pydantic_ai.models.instrumented import InstrumentationSettings

        return InstrumentationSettings(tracer_provider=provider)
    except Exception as e:
        logger.debug("Could not create InstrumentationSettings, falling back to True: %s", e)
        return True


def instrument(
    agent: Any = None,
    *,
    tracer_provider: TracerProvider | None = None,
    db_path: str | Path | None = None,
    use_server: bool | None = None,
    settings: Any | None = None,
) -> Any:
    """Instrument PydanticAI agents or models to emit traces into AgentLoupe.

    Configures AgentLoupe's OpenTelemetry TracerProvider before any PydanticAI agent
    runs, and hooks into PydanticAI's native instrumentation entry points.

    Calling this function multiple times is strictly idempotent: it will not create
    duplicate providers, duplicate span processors, or duplicate spans.

    Args:
        agent: Optional PydanticAI Agent instance, Model instance, or None for global instrumentation.
               If None (the default), `Agent.instrument_all()` is configured globally so all
               subsequent Agent instances are automatically traced.
               If an Agent instance is passed, that specific agent is configured.
               If a Model instance is passed, an `InstrumentedModel` wrapper is returned.
        tracer_provider: Optional explicit OpenTelemetry TracerProvider. If None, the global
                         AgentLoupe provider is used (initializing it if necessary).
        db_path: Optional path to SQLite database for trace persistence.
        use_server: Optional flag to toggle background local server usage.
        settings: Optional custom PydanticAI `InstrumentationSettings`. If None, settings
                  are automatically constructed using the active TracerProvider.

    Returns:
        If `agent` is None: the active TracerProvider.
        If `agent` is an Agent or Model: the instrumented agent or model instance.
    """
    global _is_globally_configured

    provider = _get_active_provider(
        tracer_provider=tracer_provider,
        db_path=db_path,
        use_server=use_server,
    )

    _ensure_pydantic_ai_rationale_hook()

    inst_settings = settings if settings is not None else _build_instrumentation_settings(provider)

    # 1. Global instrumentation mode (agent is None)
    if agent is None:
        with _lock:
            if not _is_globally_configured or tracer_provider is not None:
                try:
                    from pydantic_ai import Agent

                    Agent.instrument_all(inst_settings)
                    _is_globally_configured = True
                except Exception as e:
                    logger.warning("Failed to configure PydanticAI global instrumentation: %s", e)
        return provider

    # 2. Specific Agent or Model instance mode
    with _lock:
        agent_id = id(agent)
        if agent_id in _instrumented_agents and tracer_provider is None:
            return agent

        # Check if agent is an Agent instance
        try:
            from pydantic_ai import Agent

            is_agent = isinstance(agent, Agent)
        except ImportError:
            is_agent = False

        # Check if agent is a Model instance
        try:
            from pydantic_ai.models import Model
            from pydantic_ai.models.instrumented import InstrumentedModel

            is_model = isinstance(agent, Model)
        except ImportError:
            is_model = False

        if is_agent:
            if callable(getattr(agent, "instrument", None)):
                agent.instrument(inst_settings)
            else:
                agent.instrument = inst_settings
            _instrumented_agents.add(agent_id)
            return agent
        elif is_model:
            wrapped = InstrumentedModel(agent, inst_settings)
            _instrumented_agents.add(id(wrapped))
            return wrapped
        elif hasattr(agent, "instrument"):
            if callable(getattr(agent, "instrument", None)):
                agent.instrument(inst_settings)
            else:
                agent.instrument = inst_settings
            _instrumented_agents.add(agent_id)
            return agent
        else:
            logger.warning("Target object %r lacks 'instrument' attribute/method", agent)
            return agent


# Public alias matching the naming convention
instrument_pydantic_ai = instrument


def _reset_instrumentation() -> None:
    """Reset internal instrumentation state (for unit test isolation)."""
    global _is_globally_configured
    with _lock:
        _is_globally_configured = False
        _instrumented_agents.clear()
        try:
            from pydantic_ai import Agent

            Agent.instrument_all(False)
        except Exception:
            pass
