"""OpenTelemetry trace context propagation for Model Context Protocol (MCP).

Provides W3C Trace Context (traceparent, tracestate) and W3C Baggage injection and
extraction for distributed tracing across MCP client-server boundaries per SEP-414.
"""

from __future__ import annotations

from typing import Any, Mapping
from opentelemetry import context as context_api
from opentelemetry.baggage.propagation import W3CBaggagePropagator
from opentelemetry.context import Context
from opentelemetry.propagators.composite import CompositePropagator
from opentelemetry.propagators.textmap import TextMapPropagator
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator


# Default composite propagator injecting/extracting both W3C traceparent and baggage
DEFAULT_PROPAGATOR: TextMapPropagator = CompositePropagator([
    TraceContextTextMapPropagator(),
    W3CBaggagePropagator(),
])


def inject_trace_context(
    carrier: dict[str, str] | None = None,
    context: Context | None = None,
    propagator: TextMapPropagator | None = None,
) -> dict[str, str]:
    """Inject active OpenTelemetry span context into a dict carrier.

    Writes W3C 'traceparent', 'tracestate', and 'baggage' (if present) into the carrier.

    Args:
        carrier: Dictionary to inject into. If None, a new dict is allocated and returned.
        context: OpenTelemetry Context to inject from. If None, uses current active context.
        propagator: Optional TextMapPropagator override. Defaults to CompositePropagator
            combining TraceContextTextMapPropagator and W3CBaggagePropagator.

    Returns:
        The mutated or newly created carrier dictionary containing W3C trace context keys.
    """
    if carrier is None:
        carrier = {}
    active_propagator = propagator or DEFAULT_PROPAGATOR
    active_propagator.inject(carrier, context=context)
    return carrier


def extract_trace_context(
    carrier: Mapping[str, Any] | None = None,
    context: Context | None = None,
    propagator: TextMapPropagator | None = None,
) -> Context:
    """Extract OpenTelemetry Context from a carrier dict.

    Reads W3C 'traceparent', 'tracestate', and 'baggage' from the carrier into an OTel Context.

    Args:
        carrier: Dictionary or mapping containing W3C trace context keys.
        context: Optional base context to merge into. If None, uses current active context.
        propagator: Optional TextMapPropagator override. Defaults to CompositePropagator.

    Returns:
        opentelemetry.context.Context containing the extracted remote span context and baggage.
    """
    base_context = context if context is not None else context_api.get_current()
    if not carrier or not isinstance(carrier, Mapping):
        return base_context

    active_propagator = propagator or DEFAULT_PROPAGATOR
    # Normalize values to string for the propagator
    str_carrier: dict[str, str] = {
        str(k): str(v) for k, v in carrier.items() if v is not None
    }
    return active_propagator.extract(str_carrier, context=base_context)


def inject_mcp_meta(
    params: dict[str, Any],
    context: Context | None = None,
    propagator: TextMapPropagator | None = None,
) -> dict[str, Any]:
    """Inject W3C trace context into params['_meta'] per MCP SEP-414.

    Handles either a raw params dictionary or an outer JSON-RPC request dictionary
    containing a 'params' dictionary.

    Args:
        params: The JSON-RPC params dict (e.g. for tools/call) or outer request dict.
        context: Optional context to inject from. Defaults to active context.
        propagator: Optional TextMapPropagator override.

    Returns:
        The params dictionary with '_meta' containing W3C trace context keys.
    """
    if not isinstance(params, dict):
        params = {}

    # If caller passed full JSON-RPC payload with a nested 'params' dict
    target = params
    if "params" in params and isinstance(params["params"], dict):
        target = params["params"]

    meta = target.setdefault("_meta", {})
    if not isinstance(meta, dict):
        meta = {}
        target["_meta"] = meta

    inject_trace_context(meta, context=context, propagator=propagator)
    return params


def extract_mcp_meta(
    params: Mapping[str, Any] | None,
    context: Context | None = None,
    propagator: TextMapPropagator | None = None,
) -> Context:
    """Extract W3C trace context from params['_meta'] per MCP SEP-414.

    Inspects params['_meta'], nested params['params']['_meta'], or top-level carrier keys.

    Args:
        params: The JSON-RPC params dict, full request dict, or mapping containing '_meta'.
        context: Optional base context to merge into. Defaults to active context.
        propagator: Optional TextMapPropagator override.

    Returns:
        The extracted opentelemetry.context.Context.
    """
    base_context = context if context is not None else context_api.get_current()
    if not params or not isinstance(params, Mapping):
        return base_context

    # Case 1: Nested JSON-RPC request with 'params' -> '_meta'
    if "params" in params and isinstance(params["params"], Mapping):
        inner_params = params["params"]
        if "_meta" in inner_params and isinstance(inner_params["_meta"], Mapping):
            return extract_trace_context(inner_params["_meta"], context=base_context, propagator=propagator)

    # Case 2: Direct '_meta' key in params
    if "_meta" in params and isinstance(params["_meta"], Mapping):
        return extract_trace_context(params["_meta"], context=base_context, propagator=propagator)

    # Case 3: Flat carrier with 'traceparent' directly in params
    if "traceparent" in params:
        return extract_trace_context(params, context=base_context, propagator=propagator)

    return base_context
