"""Full-text search module for AgentLoupe."""

from agentloupe.search.indexer import (
    MAX_TOOL_OUTPUT_LENGTH,
    SearchResponse,
    SearchResult,
    ensure_search_index,
    index_decision_rationale,
    index_span,
    index_span_rows,
    index_spans,
    index_tool_call,
    reindex_all,
    sanitize_fts5_query,
    search,
)

__all__ = [
    "MAX_TOOL_OUTPUT_LENGTH",
    "SearchResult",
    "SearchResponse",
    "search",
    "sanitize_fts5_query",
    "ensure_search_index",
    "index_span",
    "index_spans",
    "index_span_rows",
    "index_decision_rationale",
    "index_tool_call",
    "reindex_all",
]
