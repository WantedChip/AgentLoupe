"""Server-side MCP tool execution instrumentation and child span emission.

Extracts propagated W3C trace context (SEP-414), creates 'mcp.tool_execution'
OpenTelemetry server spans parented under the client's call span, records execution
duration, attributes, results, and error statuses.
"""

from __future__ import annotations

import functools
import inspect
import json
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Callable, Generator, Mapping

from opentelemetry import baggage, context as context_api, trace
from opentelemetry.context import Context
from opentelemetry.trace import Span, StatusCode, Tracer

from agentloupe.mcp.propagation import extract_mcp_meta, extract_trace_context
from agentloupe.otel.provider import get_tracer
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


@dataclass
class McpServerExecutionContext:
    """Context object returned when executing a server-side MCP tool."""

    span: Span
    tool_name: str
    server_name: str
    parent_context: Context
    arguments: Any = None
    result: Any = None

    def set_result(self, result: Any) -> None:
        """Record the serialized tool execution result on the span."""
        self.result = result
        if result is None:
            return

        try:
            serialized = json.dumps(result, default=str)
        except Exception:
            serialized = str(result)

        self.span.set_attribute(AGENTLOUPE_MCP_RESULT, serialized)


def _resolve_server_run_id(
    explicit_run_id: str | None = None,
    parent_context: Context | None = None,
    arguments: Any = None,
) -> str | None:
    """Attempt to discover run_id from arguments, parent context baggage, or parent span attributes."""
    if explicit_run_id:
        return explicit_run_id

    # Check baggage in parent context or ambient context
    baggage_val = baggage.get_baggage("agentloupe.run_id", context=parent_context)
    if not baggage_val:
        baggage_val = baggage.get_baggage("agentloupe.run_id")
    if baggage_val:
        return str(baggage_val)

    # Check parent span attributes if local span
    if parent_context is not None:
        parent_span = trace.get_current_span(parent_context)
        if parent_span and hasattr(parent_span, "attributes") and parent_span.attributes:
            if AGENTLOUPE_RUN_ID in parent_span.attributes:
                return str(parent_span.attributes[AGENTLOUPE_RUN_ID])

    # Check arguments dictionary
    if isinstance(arguments, Mapping):
        for key in ("agentloupe.run_id", "run_id", "_run_id"):
            if key in arguments and arguments[key] is not None:
                return str(arguments[key])

    return None


@contextmanager
def trace_mcp_server_tool(
    tool_name: str,
    server_name: str = "default",
    arguments: Any = None,
    meta: Mapping[str, Any] | None = None,
    carrier: Mapping[str, Any] | None = None,
    request: Mapping[str, Any] | None = None,
    context: Context | None = None,
    run_id: str | None = None,
    tracer: Tracer | None = None,
    span_name: str = "mcp.tool_execution",
) -> Generator[McpServerExecutionContext, None, None]:
    """Context manager wrapping a server-side MCP tool execution in an OpenTelemetry server span.

    Extracts W3C trace context from meta, carrier, or request, creating an
    'mcp.tool_execution' child span (kind=SERVER) parented under the caller's span.

    Args:
        tool_name: Name of the executed tool.
        server_name: Name or identifier of the MCP server.
        arguments: Tool invocation arguments dictionary.
        meta: Optional MCP _meta dictionary containing W3C trace context.
        carrier: Optional generic carrier mapping with traceparent.
        request: Optional JSON-RPC request dictionary containing params._meta.
        context: Optional explicit OpenTelemetry Context to parent the span under.
        run_id: Optional AgentLoupe pipeline run ID.
        tracer: Optional Tracer override.
        span_name: Name of the span to emit. Defaults to 'mcp.tool_execution'.

    Yields:
        McpServerExecutionContext instance for setting results and inspecting state.
    """
    # 1. Resolve parent context from available propagation sources
    parent_ctx: Context
    if context is not None:
        parent_ctx = context
    elif request is not None and isinstance(request, Mapping):
        parent_ctx = extract_mcp_meta(request)
    elif meta is not None and isinstance(meta, Mapping):
        parent_ctx = extract_trace_context(meta)
    elif carrier is not None and isinstance(carrier, Mapping):
        parent_ctx = extract_trace_context(carrier)
    elif isinstance(arguments, Mapping) and "_meta" in arguments and isinstance(arguments["_meta"], Mapping):
        parent_ctx = extract_trace_context(arguments["_meta"])
    else:
        parent_ctx = context_api.get_current()

    active_tracer = tracer or get_tracer("agentloupe.mcp")

    with active_tracer.start_as_current_span(
        span_name,
        context=parent_ctx,
        kind=trace.SpanKind.SERVER,
    ) as span:
        # 2. Attach standard GenAI and AgentLoupe MCP semantic conventions
        span.set_attribute(GEN_AI_SYSTEM, GenAiSystem.MCP.value)
        span.set_attribute(GEN_AI_OPERATION_NAME, GenAiOperationName.EXECUTE_TOOL.value)
        span.set_attribute(GEN_AI_TOOL_NAME, tool_name)
        span.set_attribute(AGENTLOUPE_MCP_TOOL_NAME, tool_name)
        span.set_attribute(AGENTLOUPE_MCP_SERVER, server_name)

        if arguments is not None:
            try:
                span.set_attribute(
                    AGENTLOUPE_MCP_ARGUMENTS,
                    json.dumps(arguments, default=str),
                )
            except Exception:
                span.set_attribute(AGENTLOUPE_MCP_ARGUMENTS, str(arguments))

        resolved_run_id = _resolve_server_run_id(
            explicit_run_id=run_id,
            parent_context=parent_ctx,
            arguments=arguments,
        )
        if resolved_run_id:
            span.set_attribute(AGENTLOUPE_RUN_ID, resolved_run_id)

        ctx_obj = McpServerExecutionContext(
            span=span,
            tool_name=tool_name,
            server_name=server_name,
            parent_context=parent_ctx,
            arguments=arguments,
        )

        try:
            yield ctx_obj
        except Exception as exc:
            span.record_exception(exc)
            span.set_status(StatusCode.ERROR, str(exc))
            span.set_attribute(AGENTLOUPE_MCP_STATUS, "error")
            raise
        else:
            span.set_status(StatusCode.OK)
            span.set_attribute(AGENTLOUPE_MCP_STATUS, "ok")


def wrap_mcp_server_tool(
    fn: Callable[..., Any] | None = None,
    *,
    tool_name: str | None = None,
    server_name: str = "default",
    tracer: Tracer | None = None,
) -> Callable[..., Any]:
    """Decorator wrapping an MCP server tool handler (sync or async) with server-side tracing.

    Extracts propagated context from arguments or metadata, emits an 'mcp.tool_execution'
    span, records return value in agentloupe.mcp.result, and catches/records exceptions.
    """
    def decorator(target_fn: Callable[..., Any]) -> Callable[..., Any]:
        resolved_name = tool_name or getattr(target_fn, "__name__", "mcp_tool")

        def _extract_call_args(args: tuple[Any, ...], kwargs: dict[str, Any]) -> tuple[Any, Any, Any]:
            # Discover arguments, meta, request
            arguments = kwargs.get("arguments")
            if arguments is None and args:
                # If target_fn(name, arguments, ...) or target_fn(arguments)
                sig = inspect.signature(target_fn)
                params_list = list(sig.parameters.keys())
                if "arguments" in params_list:
                    idx = params_list.index("arguments")
                    if idx < len(args):
                        arguments = args[idx]
                elif len(args) == 1 and isinstance(args[0], (dict, list)):
                    arguments = args[0]

            meta = kwargs.get("meta") or kwargs.get("_meta")
            request = kwargs.get("request") or kwargs.get("raw_request")
            return arguments, meta, request

        if inspect.iscoroutinefunction(target_fn):
            @functools.wraps(target_fn)
            async def async_server_tool_wrapper(*args: Any, **kwargs: Any) -> Any:
                arguments, meta, request = _extract_call_args(args, kwargs)
                with trace_mcp_server_tool(
                    tool_name=resolved_name,
                    server_name=server_name,
                    arguments=arguments,
                    meta=meta,
                    request=request,
                    tracer=tracer,
                ) as ctx:
                    result = await target_fn(*args, **kwargs)
                    ctx.set_result(result)
                    return result

            return async_server_tool_wrapper
        else:
            @functools.wraps(target_fn)
            def sync_server_tool_wrapper(*args: Any, **kwargs: Any) -> Any:
                arguments, meta, request = _extract_call_args(args, kwargs)
                with trace_mcp_server_tool(
                    tool_name=resolved_name,
                    server_name=server_name,
                    arguments=arguments,
                    meta=meta,
                    request=request,
                    tracer=tracer,
                ) as ctx:
                    result = target_fn(*args, **kwargs)
                    ctx.set_result(result)
                    return result

            return sync_server_tool_wrapper

    if fn is not None:
        return decorator(fn)
    return decorator


class MCPTracingServerMiddleware:
    """Middleware interceptor that wraps an MCP server instance or tool dispatcher.

    Intercepts 'call_tool', 'acall_tool', and 'handle_jsonrpc' calls, automatically
    extracting propagated trace context from SEP-414 metadata and emitting
    'mcp.tool_execution' server spans.
    """

    def __init__(
        self,
        server: Any,
        server_name: str = "default",
        tracer: Tracer | None = None,
    ) -> None:
        self._server = server
        self.server_name = server_name
        self._tracer = tracer

    @property
    def unwrapped_server(self) -> Any:
        """Retrieve underlying uninstrumented server instance."""
        return self._server

    def call_tool(
        self,
        name: str,
        arguments: dict[str, Any] | None = None,
        *args: Any,
        meta: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> Any:
        """Intercept synchronous tool call on the MCP server."""
        # Check if arguments itself contains _meta
        resolved_meta = meta
        if resolved_meta is None and isinstance(arguments, Mapping) and "_meta" in arguments:
            resolved_meta = arguments.get("_meta")

        with trace_mcp_server_tool(
            tool_name=name,
            server_name=self.server_name,
            arguments=arguments,
            meta=resolved_meta,
            tracer=self._tracer,
        ) as ctx:
            if hasattr(self._server, "call_tool"):
                result = self._server.call_tool(name, arguments, *args, meta=meta, **kwargs)
            else:
                result = self._server(name, arguments, *args, **kwargs)
            ctx.set_result(result)
            return result

    async def acall_tool(
        self,
        name: str,
        arguments: dict[str, Any] | None = None,
        *args: Any,
        meta: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> Any:
        """Intercept asynchronous tool call on the MCP server."""
        resolved_meta = meta
        if resolved_meta is None and isinstance(arguments, Mapping) and "_meta" in arguments:
            resolved_meta = arguments.get("_meta")

        with trace_mcp_server_tool(
            tool_name=name,
            server_name=self.server_name,
            arguments=arguments,
            meta=resolved_meta,
            tracer=self._tracer,
        ) as ctx:
            if hasattr(self._server, "acall_tool"):
                result = await self._server.acall_tool(name, arguments, *args, meta=meta, **kwargs)
            elif hasattr(self._server, "call_tool"):
                res = self._server.call_tool(name, arguments, *args, meta=meta, **kwargs)
                if inspect.isawaitable(res):
                    result = await res
                else:
                    result = res
            else:
                res = self._server(name, arguments, *args, **kwargs)
                result = await res if inspect.isawaitable(res) else res

            ctx.set_result(result)
            return result

    def handle_jsonrpc(
        self,
        request: dict[str, Any],
        *args: Any,
        **kwargs: Any,
    ) -> Any:
        """Intercept synchronous JSON-RPC 2.0 tool execution request."""
        params = request.get("params", {}) if isinstance(request, Mapping) else {}
        name = params.get("name", "unknown") if isinstance(params, Mapping) else "unknown"
        arguments = params.get("arguments") if isinstance(params, Mapping) else None

        with trace_mcp_server_tool(
            tool_name=name,
            server_name=self.server_name,
            arguments=arguments,
            request=request,
            tracer=self._tracer,
        ) as ctx:
            target_fn = getattr(self._server, "handle_jsonrpc", getattr(self._server, "handle_request", None))
            if target_fn is not None:
                result = target_fn(request, *args, **kwargs)
            else:
                result = self._server(request, *args, **kwargs)
            ctx.set_result(result)
            return result

    async def ahandle_jsonrpc(
        self,
        request: dict[str, Any],
        *args: Any,
        **kwargs: Any,
    ) -> Any:
        """Intercept asynchronous JSON-RPC 2.0 tool execution request."""
        params = request.get("params", {}) if isinstance(request, Mapping) else {}
        name = params.get("name", "unknown") if isinstance(params, Mapping) else "unknown"
        arguments = params.get("arguments") if isinstance(params, Mapping) else None

        with trace_mcp_server_tool(
            tool_name=name,
            server_name=self.server_name,
            arguments=arguments,
            request=request,
            tracer=self._tracer,
        ) as ctx:
            target_fn = getattr(self._server, "ahandle_jsonrpc", getattr(self._server, "handle_jsonrpc", None))
            if target_fn is not None:
                res = target_fn(request, *args, **kwargs)
            else:
                res = self._server(request, *args, **kwargs)

            result = await res if inspect.isawaitable(res) else res
            ctx.set_result(result)
            return result

    def __getattr__(self, item: str) -> Any:
        return getattr(self._server, item)


def instrument_mcp_server(
    server: Any,
    server_name: str = "default",
    tracer: Tracer | None = None,
) -> MCPTracingServerMiddleware:
    """Instrument an MCP server instance with server-side tracing middleware.

    Args:
        server: MCP server instance (such as a custom server, FastAPI MCP app, or tool dispatcher).
        server_name: Server name identifier for telemetry.
        tracer: Optional OpenTelemetry Tracer override.

    Returns:
        MCPTracingServerMiddleware proxying the server with automated trace capture.
    """
    if isinstance(server, MCPTracingServerMiddleware):
        return server
    return MCPTracingServerMiddleware(server=server, server_name=server_name, tracer=tracer)
