/**
 * TypeScript type definitions and pure snippet / category helpers for Search (v0.6.4).
 */

export type SearchCategory = 'prompt' | 'rationale' | 'tool' | 'completion' | 'span';

export interface SearchResult {
  run_id: string;
  span_id: string;
  name: string;
  category: SearchCategory | string;
  snippet: string;
  score: number;
}

export interface SearchResponse {
  query: string;
  total: number;
  results: SearchResult[];
}

export interface SearchFilterCategory {
  id: SearchCategory | 'all';
  label: string;
  description: string;
}

export const SEARCH_CATEGORIES: SearchFilterCategory[] = [
  { id: 'all', label: 'All', description: 'Search across all indexed categories' },
  { id: 'prompt', label: 'Prompts', description: 'Input prompts, messages, and user queries' },
  { id: 'rationale', label: 'Rationales', description: 'Agent decision reasoning and edge choices' },
  { id: 'tool', label: 'Tools', description: 'Tool invocations, arguments, and return outputs' },
  { id: 'completion', label: 'Completions', description: 'LLM generated responses and assistant completions' },
  { id: 'span', label: 'Spans', description: 'Pipeline execution nodes and trace spans' },
];

/**
 * Maps category identifier to human-readable title.
 */
export function formatCategoryLabel(category: string): string {
  const normalized = (category || '').toLowerCase();
  switch (normalized) {
    case 'prompt':
      return 'Prompt';
    case 'rationale':
      return 'Rationale';
    case 'tool':
      return 'Tool Call';
    case 'completion':
      return 'Completion';
    case 'span':
      return 'Span';
    default:
      return category ? category.charAt(0).toUpperCase() + category.slice(1) : 'Unknown';
  }
}

/**
 * Maps category identifier to dedicated CSS badge class.
 */
export function getCategoryBadgeClass(category: string): string {
  const normalized = (category || '').toLowerCase();
  switch (normalized) {
    case 'prompt':
      return 'badge-search-prompt';
    case 'rationale':
      return 'badge-search-rationale';
    case 'tool':
      return 'badge-search-tool';
    case 'completion':
      return 'badge-search-completion';
    case 'span':
      return 'badge-search-span';
    default:
      return 'badge-search-default';
  }
}

export interface SnippetPart {
  text: string;
  isMatch: boolean;
}

/**
 * Pure snippet parser that splits FTS5 snippet strings with `<mark>...</mark>` tags
 * into structured text segments for safe, XSS-free React rendering without dangerouslySetInnerHTML.
 *
 * Example:
 *   "User asked to <mark>calculate</mark> the sum" ->
 *   [
 *     { text: "User asked to ", isMatch: false },
 *     { text: "calculate", isMatch: true },
 *     { text: " the sum", isMatch: false }
 *   ]
 */
export function parseSnippetParts(snippet: string): SnippetPart[] {
  if (!snippet) {
    return [];
  }

  const parts: SnippetPart[] = [];
  const regex = /<mark>(.*?)<\/mark>/gi;
  let lastIndex = 0;
  let match: RegExpExecArray | null;

  while ((match = regex.exec(snippet)) !== null) {
    const matchStart = match.index;
    const matchEnd = regex.lastIndex;

    // Push preceding non-match text if present
    if (matchStart > lastIndex) {
      const textBefore = snippet.substring(lastIndex, matchStart);
      if (textBefore) {
        parts.push({ text: textBefore, isMatch: false });
      }
    }

    // Push matched highlight text
    const matchedText = match[1];
    if (matchedText) {
      parts.push({ text: matchedText, isMatch: true });
    }

    lastIndex = matchEnd;
  }

  // Push remaining trailing text if present
  if (lastIndex < snippet.length) {
    const textAfter = snippet.substring(lastIndex);
    if (textAfter) {
      parts.push({ text: textAfter, isMatch: false });
    }
  }

  // Handle case where snippet had no <mark> tags at all
  if (parts.length === 0 && snippet.length > 0) {
    parts.push({ text: snippet, isMatch: false });
  }

  return parts;
}
