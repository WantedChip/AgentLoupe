import { SearchResponse, SearchResult } from '../../types/search';
import { isStandaloneMode } from '../../lib/standaloneBundle';
import { useSpanStore } from '../../state/spanStore';
import { useAnomalyStore } from '../../state/anomalyStore';

export interface SearchOptions {
  runId?: string | null;
  category?: string | null;
  limit?: number;
  signal?: AbortSignal;
}

/**
 * Executes a full-text search query against the AgentLoupe search API (v0.6.3 / v0.6.4).
 *
 * Calls `GET /api/search?q=...&run_id=...&category=...&limit=...`
 *
 * @param query The search query string
 * @param options Optional filters (runId, category, limit, AbortSignal)
 * @returns SearchResponse containing query, total count, and ranked results with snippets
 */
export async function fetchSearchResults(
  query: string,
  options: SearchOptions = {}
): Promise<SearchResponse> {
  const cleanQuery = query ? query.trim() : '';

  if (!cleanQuery) {
    return {
      query,
      total: 0,
      results: [],
    };
  }

  // Handle standalone offline search without external fetch requests
  if (isStandaloneMode()) {
    const spans = useSpanStore.getState().spans;
    const rationales = useAnomalyStore.getState().rationales;
    const lowerQ = cleanQuery.toLowerCase();
    const results: SearchResult[] = [];

    const makeSnippet = (text: string): string => {
      const idx = text.toLowerCase().indexOf(lowerQ);
      if (idx === -1) return text.substring(0, 100);
      const start = Math.max(0, idx - 30);
      const end = Math.min(text.length, idx + lowerQ.length + 50);
      const before = text.substring(start, idx);
      const match = text.substring(idx, idx + lowerQ.length);
      const after = text.substring(idx + lowerQ.length, end);
      return `${start > 0 ? '…' : ''}${before}<mark>${match}</mark>${after}${end < text.length ? '…' : ''}`;
    };

    // 1. Search Rationales
    if (!options.category || options.category === 'all' || options.category === 'rationale') {
      for (const r of rationales) {
        if (options.runId && r.run_id !== options.runId) continue;
        const text = `${r.node_name || ''} ${r.selected_edge || ''} ${r.reason || ''}`;
        if (text.toLowerCase().includes(lowerQ)) {
          results.push({
            run_id: r.run_id,
            span_id: r.span_id,
            name: r.node_name || 'Decision Router',
            category: 'rationale',
            snippet: makeSnippet(r.reason || text),
            score: 1.0,
          });
        }
      }
    }

    // 2. Search Spans
    for (const s of spans) {
      if (options.runId && s.run_id !== options.runId) continue;
      const attrs = s.attributes || {};
      const prompt = attrs['gen_ai.prompt'] || attrs['agentloupe.prompt'] || '';
      const completion = attrs['gen_ai.completion'] || attrs['agentloupe.completion'] || '';
      const toolName = attrs['agentloupe.mcp.tool_name'] || attrs['gen_ai.tool.name'] || '';
      const toolArgs = attrs['agentloupe.mcp.arguments'] || '';
      const toolResult = attrs['agentloupe.mcp.result'] || '';

      if (prompt && (!options.category || options.category === 'all' || options.category === 'prompt')) {
        const pStr = typeof prompt === 'string' ? prompt : JSON.stringify(prompt);
        if (pStr.toLowerCase().includes(lowerQ)) {
          results.push({
            run_id: s.run_id,
            span_id: s.span_id,
            name: s.name,
            category: 'prompt',
            snippet: makeSnippet(pStr),
            score: 0.9,
          });
          continue;
        }
      }

      if (completion && (!options.category || options.category === 'all' || options.category === 'completion')) {
        const cStr = typeof completion === 'string' ? completion : JSON.stringify(completion);
        if (cStr.toLowerCase().includes(lowerQ)) {
          results.push({
            run_id: s.run_id,
            span_id: s.span_id,
            name: s.name,
            category: 'completion',
            snippet: makeSnippet(cStr),
            score: 0.8,
          });
          continue;
        }
      }

      if ((toolName || toolArgs || toolResult) && (!options.category || options.category === 'all' || options.category === 'tool')) {
        const tStr = `${toolName} ${typeof toolArgs === 'string' ? toolArgs : JSON.stringify(toolArgs)} ${typeof toolResult === 'string' ? toolResult : JSON.stringify(toolResult)}`;
        if (tStr.toLowerCase().includes(lowerQ)) {
          results.push({
            run_id: s.run_id,
            span_id: s.span_id,
            name: toolName || s.name,
            category: 'tool',
            snippet: makeSnippet(tStr),
            score: 0.7,
          });
          continue;
        }
      }

      if (!options.category || options.category === 'all' || options.category === 'span') {
        if (s.name.toLowerCase().includes(lowerQ)) {
          results.push({
            run_id: s.run_id,
            span_id: s.span_id,
            name: s.name,
            category: 'span',
            snippet: makeSnippet(s.name),
            score: 0.5,
          });
        }
      }
    }

    const limit = options.limit && options.limit > 0 ? options.limit : 50;
    return {
      query: cleanQuery,
      total: results.length,
      results: results.slice(0, limit),
    };
  }

  const params = new URLSearchParams();
  params.set('q', cleanQuery);

  if (options.runId && options.runId.trim()) {
    params.set('run_id', options.runId.trim());
  }

  if (options.category && options.category.trim() && options.category.trim() !== 'all') {
    params.set('category', options.category.trim());
  }

  if (options.limit && options.limit > 0) {
    params.set('limit', String(options.limit));
  }

  const url = `/api/search?${params.toString()}`;

  const response = await fetch(url, {
    method: 'GET',
    headers: {
      Accept: 'application/json',
    },
    signal: options.signal,
  });

  if (!response.ok) {
    let errorMessage = `HTTP ${response.status}: ${response.statusText}`;
    try {
      const errorJson = await response.json();
      if (errorJson && errorJson.detail) {
        errorMessage =
          typeof errorJson.detail === 'string'
            ? errorJson.detail
            : JSON.stringify(errorJson.detail);
      }
    } catch {
      try {
        const text = await response.text();
        if (text) errorMessage = text;
      } catch {
        // Fallback to default message
      }
    }
    throw new Error(errorMessage);
  }

  const data = (await response.json()) as SearchResponse;

  return {
    query: data.query || query,
    total: typeof data.total === 'number' ? data.total : (data.results?.length || 0),
    results: Array.isArray(data.results) ? data.results : [],
  };
}
