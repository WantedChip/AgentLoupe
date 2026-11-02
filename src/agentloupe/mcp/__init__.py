"""Model Context Protocol (MCP) trace context propagation and instrumentation.

Enables distributed tracing across MCP boundaries using W3C Trace Context (SEP-414).
"""

from agentloupe.mcp.client import (
    MCPTracingClient,
    McpCallContext,
    trace_mcp_tool_call,
    wrap_mcp_client,
    wrap_mcp_tool_call,
)
from agentloupe.mcp.propagation import (
    DEFAULT_PROPAGATOR,
    extract_mcp_meta,
    extract_trace_context,
    inject_mcp_meta,
    inject_trace_context,
)
from agentloupe.mcp.server_instrumentation import (
    MCPTracingServerMiddleware,
    McpServerExecutionContext,
    instrument_mcp_server,
    trace_mcp_server_tool,
    wrap_mcp_server_tool,
)

__all__ = [
    "DEFAULT_PROPAGATOR",
    "MCPTracingClient",
    "MCPTracingServerMiddleware",
    "McpCallContext",
    "McpServerExecutionContext",
    "extract_mcp_meta",
    "extract_trace_context",
    "inject_mcp_meta",
    "inject_trace_context",
    "instrument_mcp_server",
    "trace_mcp_server_tool",
    "trace_mcp_tool_call",
    "wrap_mcp_client",
    "wrap_mcp_server_tool",
    "wrap_mcp_tool_call",
]
