"""In-memory dummy MCP server fixture for testing distributed trace propagation."""

from __future__ import annotations

from typing import Any, Mapping

from opentelemetry import trace
from opentelemetry.context import Context

from agentloupe.mcp.propagation import extract_mcp_meta, extract_trace_context


class DummyMCPServer:
    """A lightweight MCP server fixture that receives tool calls and inspects propagated trace context."""

    def __init__(self, name: str = "dummy-mcp-server", should_fail: bool = False) -> None:
        self.name = name
        self.should_fail = should_fail
        self.received_calls: list[dict[str, Any]] = []

    def _record_call(
        self,
        name: str,
        arguments: dict[str, Any] | None = None,
        meta: dict[str, Any] | None = None,
        raw_request: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Extract and record the call details and trace context."""
        # Find meta either explicitly passed or nested in arguments
        resolved_meta: dict[str, Any] = {}
        if meta and isinstance(meta, Mapping):
            resolved_meta = dict(meta)
        elif arguments and isinstance(arguments, Mapping) and "_meta" in arguments:
            resolved_meta = dict(arguments["_meta"])

        # Extract OTel context using the SEP-414 extractor
        extracted_ctx: Context
        if raw_request:
            extracted_ctx = extract_mcp_meta(raw_request)
        elif resolved_meta:
            extracted_ctx = extract_trace_context(resolved_meta)
        elif arguments and isinstance(arguments, Mapping):
            extracted_ctx = extract_mcp_meta(arguments)
        else:
            extracted_ctx = extract_trace_context({})

        extracted_span = trace.get_current_span(extracted_ctx)
        span_ctx = extracted_span.get_span_context() if extracted_span else None

        trace_id_str = f"{span_ctx.trace_id:032x}" if span_ctx and span_ctx.trace_id else None
        span_id_str = f"{span_ctx.span_id:016x}" if span_ctx and span_ctx.span_id else None

        call_record = {
            "name": name,
            "arguments": arguments,
            "meta": resolved_meta,
            "traceparent": resolved_meta.get("traceparent"),
            "tracestate": resolved_meta.get("tracestate"),
            "baggage": resolved_meta.get("baggage"),
            "extracted_context": extracted_ctx,
            "extracted_trace_id": trace_id_str,
            "extracted_parent_span_id": span_id_str,
            "raw_request": raw_request,
        }
        self.received_calls.append(call_record)
        return call_record

    def call_tool(
        self,
        name: str,
        arguments: dict[str, Any] | None = None,
        *args: Any,
        meta: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Synchronous tool invocation endpoint."""
        call_record = self._record_call(name=name, arguments=arguments, meta=meta)
        if self.should_fail:
            raise RuntimeError(f"Dummy tool '{name}' simulated error")
        return {
            "content": [{"type": "text", "text": f"Output from {name}"}],
            "isError": False,
            "_echo": call_record,
        }

    async def acall_tool(
        self,
        name: str,
        arguments: dict[str, Any] | None = None,
        *args: Any,
        meta: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Asynchronous tool invocation endpoint."""
        return self.call_tool(name, arguments=arguments, meta=meta, *args, **kwargs)

    def handle_jsonrpc(self, request: dict[str, Any]) -> dict[str, Any]:
        """Handle raw JSON-RPC 2.0 tool call requests."""
        params = request.get("params", {})
        name = params.get("name", "unknown")
        arguments = params.get("arguments")
        meta = params.get("_meta")

        call_record = self._record_call(
            name=name,
            arguments=arguments,
            meta=meta,
            raw_request=request,
        )

        req_id = request.get("id")
        if self.should_fail:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {
                    "code": -32000,
                    "message": f"Dummy tool '{name}' failed",
                },
            }

        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "content": [{"type": "text", "text": f"Output from {name}"}],
                "isError": False,
                "_echo": call_record,
            },
        }

    def execute_with_child_span(
        self,
        name: str,
        tracer: trace.Tracer,
        context: Context | None = None,
    ) -> trace.Span:
        """Simulate execution on the MCP server creating a child span under the propagated context."""
        active_ctx = context
        if active_ctx is None and self.received_calls:
            active_ctx = self.received_calls[-1]["extracted_context"]

        span = tracer.start_span(
            f"mcp.tool_execution:{name}",
            context=active_ctx,
            kind=trace.SpanKind.SERVER,
        )
        span.set_attribute("mcp.server.name", self.name)
        span.set_attribute("mcp.tool.name", name)
        span.end()
        return span

    @property
    def last_call(self) -> dict[str, Any] | None:
        """Return the most recent recorded call."""
        return self.received_calls[-1] if self.received_calls else None

    def clear(self) -> None:
        """Clear recorded calls."""
        self.received_calls.clear()
