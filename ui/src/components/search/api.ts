import { SearchResponse } from '../../types/search';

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
