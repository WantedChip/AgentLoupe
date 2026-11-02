"""Universal client-side MCP call wrapper and OpenTelemetry instrumentation.

Instruments MCP tool calls with an 'mcp.tool_call' OpenTelemetry span, attaches
semantic conventions, and injects W3C trace context (SEP-414) into outgoing requests.
"""

from __future__ import annotations

import functools
import inspect
import json
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Callable, Generator, Mapping

from opentelemetry import baggage, trace
from opentelemetry.trace import Span, StatusCode, Tracer

from agentloupe.mcp.propagation import inject_mcp_meta, inject_trace_context
from agentloupe.otel.provider import get_tracer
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


@dataclass
class McpCallContext:
    """Context object returned when entering an MCP tool call trace block."""

    span: Span
    tool_name: str
    server_name: str
    carrier: dict[str, str] = field(default_factory=dict)
    meta: dict[str, Any] = field(default_factory=dict)

    def inject_meta(self, params: dict[str, Any]) -> dict[str, Any]:
        """Inject the active span's W3C trace context into a params dict or request."""
        return inject_mcp_meta(params)


def _resolve_active_run_id(explicit_run_id: str | None = None) -> str | None:
    """Attempt to discover active run_id from baggage or active span attributes."""
    if explicit_run_id:
        return explicit_run_id

    # Check baggage
    baggage_run_id = baggage.get_baggage("agentloupe.run_id")
    if baggage_run_id:
        return str(baggage_run_id)

    # Check parent span attributes if available
    parent_span = trace.get_current_span()
    if parent_span and hasattr(parent_span, "attributes") and parent_span.attributes:
        if AGENTLOUPE_RUN_ID in parent_span.attributes:
            return str(parent_span.attributes[AGENTLOUPE_RUN_ID])

    return None


@contextmanager
def trace_mcp_tool_call(
    tool_name: str,
    server_name: str = "default",
    arguments: dict[str, Any] | None = None,
    meta: dict[str, Any] | None = None,
    run_id: str | None = None,
    tracer: Tracer | None = None,
    span_name: str = "mcp.tool_call",
) -> Generator[McpCallContext, None, None]:
    """Context manager wrapping an outgoing MCP tool call with OpenTelemetry tracing.

    Starts an 'mcp.tool_call' client span, attaches standard MCP attributes,
    and injects W3C traceparent into the provided meta dictionary and carrier.

    Args:
        tool_name: Name of the MCP tool being invoked.
        server_name: Target MCP server identifier or connection label.
        arguments: Arguments dictionary passed to the tool.
        meta: Optional MCP _meta dictionary to mutate with W3C trace context.
        run_id: Optional AgentLoupe pipeline run ID.
        tracer: Optional OpenTelemetry Tracer override.
        span_name: Name of the OTel span to create. Defaults to 'mcp.tool_call'.

    Yields:
        McpCallContext containing the recording span, carrier, and meta dict.
    """
    active_tracer = tracer or get_tracer("agentloupe.mcp")

    with active_tracer.start_as_current_span(
        span_name,
        kind=trace.SpanKind.CLIENT,
    ) as span:
        # 1. Attach standard GenAI & AgentLoupe MCP semantic attributes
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

        resolved_run_id = _resolve_active_run_id(run_id)
        if resolved_run_id:
            span.set_attribute(AGENTLOUPE_RUN_ID, resolved_run_id)

        # 2. Inject W3C trace context into carrier and meta
        carrier: dict[str, str] = {}
        inject_trace_context(carrier)

        active_meta = meta if meta is not None else {}
        active_meta.update(carrier)

        call_ctx = McpCallContext(
            span=span,
            tool_name=tool_name,
            server_name=server_name,
            carrier=carrier,
            meta=active_meta,
        )

        try:
            yield call_ctx
        except Exception as exc:
            span.record_exception(exc)
            span.set_status(StatusCode.ERROR, str(exc))
            span.set_attribute(AGENTLOUPE_MCP_STATUS, "error")
            raise
        else:
            span.set_status(StatusCode.OK)
            span.set_attribute(AGENTLOUPE_MCP_STATUS, "ok")


def wrap_mcp_tool_call(
    fn: Callable[..., Any] | None = None,
    *,
    tool_name: str | None = None,
    server_name: str = "default",
    tracer: Tracer | None = None,
) -> Callable[..., Any]:
    """Decorator or function wrapper that instruments an MCP tool invocation function.

    Supports both synchronous functions and asynchronous coroutine functions,
    and can be used either as @wrap_mcp_tool_call(...) or wrap_mcp_tool_call(fn, ...).
    """
    def decorator(target_fn: Callable[..., Any]) -> Callable[..., Any]:
        resolved_name = tool_name or getattr(target_fn, "__name__", "mcp_tool")

        if inspect.iscoroutinefunction(target_fn):
            @functools.wraps(target_fn)
            async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
                arguments = kwargs.get("arguments")
                meta = kwargs.get("meta")
                with trace_mcp_tool_call(
                    tool_name=resolved_name,
                    server_name=server_name,
                    arguments=arguments if isinstance(arguments, dict) else None,
                    meta=meta if isinstance(meta, dict) else None,
                    tracer=tracer,
                ) as ctx:
                    if "meta" in inspect.signature(target_fn).parameters or any(
                        p.kind == inspect.Parameter.VAR_KEYWORD
                        for p in inspect.signature(target_fn).parameters.values()
                    ):
                        kwargs["meta"] = ctx.meta
                    return await target_fn(*args, **kwargs)

            return async_wrapper

        @functools.wraps(target_fn)
        def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
            arguments = kwargs.get("arguments")
            meta = kwargs.get("meta")
            with trace_mcp_tool_call(
                tool_name=resolved_name,
                server_name=server_name,
                arguments=arguments if isinstance(arguments, dict) else None,
                meta=meta if isinstance(meta, dict) else None,
                tracer=tracer,
            ) as ctx:
                if "meta" in inspect.signature(target_fn).parameters or any(
                    p.kind == inspect.Parameter.VAR_KEYWORD
                    for p in inspect.signature(target_fn).parameters.values()
                ):
                    kwargs["meta"] = ctx.meta
                return target_fn(*args, **kwargs)

        return sync_wrapper

    if fn is not None:
        return decorator(fn)
    return decorator


class MCPTracingClient:
    """Universal MCP client wrapper.

    Intercepts call_tool() and send_request() on any underlying MCP client
    (including the official mcp ClientSession or custom client implementations),
    wrapping invocations in OpenTelemetry spans and injecting SEP-414 trace context.
    """

    def __init__(
        self,
        client: Any,
        server_name: str = "default",
        tracer: Tracer | None = None,
    ) -> None:
        self._client = client
        self._server_name = server_name
        self._tracer = tracer

    @property
    def client(self) -> Any:
        """Access the underlying unwrapped MCP client."""
        return self._client

    @property
    def server_name(self) -> str:
        """Target server name label."""
        return self._server_name

    def call_tool(
        self,
        name: str,
        arguments: dict[str, Any] | None = None,
        *args: Any,
        meta: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> Any:
        """Call an MCP tool on the underlying client with distributed trace propagation."""
        underlying_call = getattr(self._client, "call_tool", None)
        if underlying_call is None:
            raise AttributeError(
                f"Underlying client {type(self._client).__name__} does not have a 'call_tool' method."
            )

        is_async = inspect.iscoroutinefunction(underlying_call)

        if is_async:
            async def _invoke_async() -> Any:
                active_meta = dict(meta) if meta else {}
                with trace_mcp_tool_call(
                    tool_name=name,
                    server_name=self._server_name,
                    arguments=arguments,
                    meta=active_meta,
                    tracer=self._tracer,
                ) as ctx:
                    # Check whether call_tool accepts meta argument
                    sig = inspect.signature(underlying_call)
                    accepts_meta = "meta" in sig.parameters or any(
                        p.kind == inspect.Parameter.VAR_KEYWORD
                        for p in sig.parameters.values()
                    )
                    call_kwargs = dict(kwargs)
                    if accepts_meta:
                        call_kwargs["meta"] = ctx.meta
                    elif isinstance(arguments, dict):
                        # Inject into arguments._meta if meta is not a separate parameter
                        arguments["_meta"] = ctx.meta

                    return await underlying_call(name, arguments=arguments, *args, **call_kwargs)

            return _invoke_async()

        # Synchronous invocation
        active_meta = dict(meta) if meta else {}
        with trace_mcp_tool_call(
            tool_name=name,
            server_name=self._server_name,
            arguments=arguments,
            meta=active_meta,
            tracer=self._tracer,
        ) as ctx:
            sig = inspect.signature(underlying_call)
            accepts_meta = "meta" in sig.parameters or any(
                p.kind == inspect.Parameter.VAR_KEYWORD
                for p in sig.parameters.values()
            )
            call_kwargs = dict(kwargs)
            if accepts_meta:
                call_kwargs["meta"] = ctx.meta
            elif isinstance(arguments, dict):
                arguments["_meta"] = ctx.meta

            return underlying_call(name, arguments=arguments, *args, **call_kwargs)

    def send_request(self, request: Any, *args: Any, **kwargs: Any) -> Any:
        """Intercept low-level JSON-RPC send_request calls and inject trace context."""
        underlying_send = getattr(self._client, "send_request", None)
        if underlying_send is None:
            raise AttributeError(
                f"Underlying client {type(self._client).__name__} does not have a 'send_request' method."
            )

        # Inspect if this is a tools/call request
        tool_name = "mcp_request"
        arguments = None
        if isinstance(request, dict):
            method = request.get("method")
            if method == "tools/call":
                params = request.get("params", {})
                tool_name = params.get("name", "unknown_tool")
                arguments = params.get("arguments")

        is_async = inspect.iscoroutinefunction(underlying_send)
        if is_async:
            async def _send_async() -> Any:
                with trace_mcp_tool_call(
                    tool_name=tool_name,
                    server_name=self._server_name,
                    arguments=arguments if isinstance(arguments, dict) else None,
                    tracer=self._tracer,
                ) as ctx:
                    if isinstance(request, dict):
                        ctx.inject_meta(request)
                    return await underlying_send(request, *args, **kwargs)

            return _send_async()

        with trace_mcp_tool_call(
            tool_name=tool_name,
            server_name=self._server_name,
            arguments=arguments if isinstance(arguments, dict) else None,
            tracer=self._tracer,
        ) as ctx:
            if isinstance(request, dict):
                ctx.inject_meta(request)
            return underlying_send(request, *args, **kwargs)

    def __getattr__(self, item: str) -> Any:
        return getattr(self._client, item)

    def __enter__(self) -> MCPTracingClient:
        if hasattr(self._client, "__enter__"):
            self._client.__enter__()
        return self

    def __exit__(self, *args: Any) -> Any:
        if hasattr(self._client, "__exit__"):
            return self._client.__exit__(*args)

    async def __aenter__(self) -> MCPTracingClient:
        if hasattr(self._client, "__aenter__"):
            await self._client.__aenter__()
        return self

    async def __aexit__(self, *args: Any) -> Any:
        if hasattr(self._client, "__aexit__"):
            return await self._client.__aexit__(*args)


def wrap_mcp_client(
    client: Any,
    server_name: str = "default",
    tracer: Tracer | None = None,
) -> MCPTracingClient:
    """Wrap any MCP client instance to automatically trace tool calls and propagate context.

    Args:
        client: The MCP client instance (e.g., mcp.ClientSession or custom client).
        server_name: Target server identifier label.
        tracer: Optional OpenTelemetry Tracer override.

    Returns:
        MCPTracingClient wrapping the provided client.
    """
    if isinstance(client, MCPTracingClient):
        return client
    return MCPTracingClient(client=client, server_name=server_name, tracer=tracer)
