import assert from 'node:assert/strict';
import {
  parseSnippetParts,
  formatCategoryLabel,
  getCategoryBadgeClass,
  SEARCH_CATEGORIES,
  SearchResult,
  SearchResponse,
} from '../src/types/search';
import { fetchSearchResults } from '../src/components/search/api';
import { useSearchStore } from '../src/state/searchStore';
import { useSpanStore } from '../src/state/spanStore';
import { useSelectionStore } from '../src/state/selectionStore';
import { useSessionStore } from '../src/state/sessionStore';

console.log('🧪 Starting Search Frontend Unit Tests (v0.6.4)...\n');

// Mock fetch for client store testing
const originalFetch = globalThis.fetch;
let mockFetchCalls: Array<{ url: string; options?: any }> = [];

function setupMockFetch(handler: (url: string, options?: any) => any) {
  mockFetchCalls = [];
  globalThis.fetch = (async (url: string, options?: any) => {
    mockFetchCalls.push({ url, options });
    return handler(url, options);
  }) as any;
}

function restoreFetch() {
  globalThis.fetch = originalFetch;
}

// ---------------------------------------------------------------------------
// 1. parseSnippetParts: Safe, XSS-Free <mark> Tag Tokenizer
// ---------------------------------------------------------------------------
console.log('Test 1: parseSnippetParts tokenizes highlighted <mark> tokens cleanly');

// 1.1 Empty / null input
assert.deepEqual(parseSnippetParts(''), []);

// 1.2 Snippet with no marks
const plainSnippet = 'No highlight in this text';
assert.deepEqual(parseSnippetParts(plainSnippet), [
  { text: 'No highlight in this text', isMatch: false },
]);

// 1.3 Single mark in the middle
const singleMarkSnippet = 'Query for <mark>database</mark> records';
assert.deepEqual(parseSnippetParts(singleMarkSnippet), [
  { text: 'Query for ', isMatch: false },
  { text: 'database', isMatch: true },
  { text: ' records', isMatch: false },
]);

// 1.4 Multiple marks
const multiMarkSnippet = 'Found <mark>fast</mark> and <mark>accurate</mark> results.';
assert.deepEqual(parseSnippetParts(multiMarkSnippet), [
  { text: 'Found ', isMatch: false },
  { text: 'fast', isMatch: true },
  { text: ' and ', isMatch: false },
  { text: 'accurate', isMatch: true },
  { text: ' results.', isMatch: false },
]);

// 1.5 Mark at the beginning and end
const edgeMarkSnippet = '<mark>Start</mark> middle <mark>End</mark>';
assert.deepEqual(parseSnippetParts(edgeMarkSnippet), [
  { text: 'Start', isMatch: true },
  { text: ' middle ', isMatch: false },
  { text: 'End', isMatch: true },
]);

console.log('✅ Passed Test 1\n');

// ---------------------------------------------------------------------------
// 2. Category Labels & Styling Helpers
// ---------------------------------------------------------------------------
console.log('Test 2: Category labels and badge class mappings');

assert.equal(formatCategoryLabel('prompt'), 'Prompt');
assert.equal(formatCategoryLabel('rationale'), 'Rationale');
assert.equal(formatCategoryLabel('tool'), 'Tool Call');
assert.equal(formatCategoryLabel('completion'), 'Completion');
assert.equal(formatCategoryLabel('span'), 'Span');
assert.equal(formatCategoryLabel('custom_category'), 'Custom_category');

assert.equal(getCategoryBadgeClass('prompt'), 'badge-search-prompt');
assert.equal(getCategoryBadgeClass('rationale'), 'badge-search-rationale');
assert.equal(getCategoryBadgeClass('tool'), 'badge-search-tool');
assert.equal(getCategoryBadgeClass('completion'), 'badge-search-completion');
assert.equal(getCategoryBadgeClass('span'), 'badge-search-span');
assert.equal(getCategoryBadgeClass('other'), 'badge-search-default');

assert.equal(SEARCH_CATEGORIES.length, 6);
assert.equal(SEARCH_CATEGORIES[0].id, 'all');

console.log('✅ Passed Test 2\n');

// ---------------------------------------------------------------------------
// 3. fetchSearchResults API Client
// ---------------------------------------------------------------------------
console.log('Test 3: fetchSearchResults API client dispatches requests and parses responses');

async function testApiClient() {
  const mockResponse: SearchResponse = {
    query: 'retrieve data',
    total: 2,
    results: [
      {
        run_id: 'run-101',
        span_id: 'span-202',
        name: 'execute_sql',
        category: 'tool',
        snippet: 'Tool called to <mark>retrieve data</mark>',
        score: 4.85,
      },
      {
        run_id: 'run-101',
        span_id: 'span-203',
        name: 'router',
        category: 'rationale',
        snippet: 'Decision to <mark>retrieve data</mark> via db',
        score: 3.12,
      },
    ],
  };

  setupMockFetch((url) => {
    return {
      ok: true,
      json: async () => mockResponse,
    };
  });

  // 3.1 Global search
  const res1 = await fetchSearchResults('retrieve data');
  assert.equal(res1.total, 2);
  assert.equal(res1.results.length, 2);
  assert.equal(res1.results[0].name, 'execute_sql');
  assert.match(mockFetchCalls[0].url, /\/api\/search\?q=retrieve\+data/);

  // 3.2 Scoped search with run_id and category
  await fetchSearchResults('retrieve data', {
    runId: 'run-101',
    category: 'tool',
    limit: 25,
  });
  const url2 = mockFetchCalls[1].url;
  assert.ok(url2.includes('run_id=run-101'));
  assert.ok(url2.includes('category=tool'));
  assert.ok(url2.includes('limit=25'));

  // 3.3 Empty query returns immediately without network request
  const initialCallCount = mockFetchCalls.length;
  const resEmpty = await fetchSearchResults('   ');
  assert.equal(resEmpty.total, 0);
  assert.deepEqual(resEmpty.results, []);
  assert.equal(mockFetchCalls.length, initialCallCount);

  // 3.4 Error handling
  setupMockFetch(() => ({
    ok: false,
    status: 500,
    statusText: 'Internal Server Error',
    json: async () => ({ detail: 'Database connection failed' }),
  }));

  await assert.rejects(
    async () => {
      await fetchSearchResults('query');
    },
    /Database connection failed/
  );

  restoreFetch();
}

await testApiClient();
console.log('✅ Passed Test 3\n');

// ---------------------------------------------------------------------------
// 4. useSearchStore: Modal Lifecycle, Query Debounce & State Transitions
// ---------------------------------------------------------------------------
console.log('Test 4: useSearchStore open/close, category filter, and debounced search');

async function testSearchStore() {
  const store = useSearchStore.getState();

  // Reset store
  store.clearSearch();
  store.closeSearch();

  assert.equal(useSearchStore.getState().isOpen, false);
  assert.equal(useSearchStore.getState().query, '');

  // 4.1 Open search
  store.openSearch({ initialQuery: 'test initial' });
  assert.equal(useSearchStore.getState().isOpen, true);
  assert.equal(useSearchStore.getState().query, 'test initial');

  // 4.2 Close search
  store.closeSearch();
  assert.equal(useSearchStore.getState().isOpen, false);

  // 4.3 Setup mock fetch for store execution
  const sampleResults: SearchResult[] = [
    {
      run_id: 'run-a',
      span_id: 'span-a',
      name: 'prompt:user',
      category: 'prompt',
      snippet: 'User asked about <mark>weather</mark>',
      score: 5.0,
    },
    {
      run_id: 'run-a',
      span_id: 'span-b',
      name: 'get_weather',
      category: 'tool',
      snippet: 'Called tool for <mark>weather</mark>',
      score: 4.2,
    },
    {
      run_id: 'run-b',
      span_id: 'span-c',
      name: 'completion',
      category: 'completion',
      snippet: 'The <mark>weather</mark> is sunny',
      score: 2.1,
    },
  ];

  setupMockFetch(() => ({
    ok: true,
    json: async () => ({
      query: 'weather',
      total: sampleResults.length,
      results: sampleResults,
    }),
  }));

  // 4.4 Immediate execution
  useSearchStore.setState({ query: 'weather' });
  await useSearchStore.getState().executeSearch(true);

  assert.equal(useSearchStore.getState().results.length, 3);
  assert.equal(useSearchStore.getState().total, 3);
  assert.equal(useSearchStore.getState().selectedIndex, 0);

  // 4.5 Keyboard navigation: selectNextResult & selectPreviousResult wrap-around
  useSearchStore.getState().selectNextResult();
  assert.equal(useSearchStore.getState().selectedIndex, 1);

  useSearchStore.getState().selectNextResult();
  assert.equal(useSearchStore.getState().selectedIndex, 2);

  // Wraps to 0
  useSearchStore.getState().selectNextResult();
  assert.equal(useSearchStore.getState().selectedIndex, 0);

  // Wraps to last item (2)
  useSearchStore.getState().selectPreviousResult();
  assert.equal(useSearchStore.getState().selectedIndex, 2);

  useSearchStore.getState().selectPreviousResult();
  assert.equal(useSearchStore.getState().selectedIndex, 1);

  // 4.6 Category filtering
  useSearchStore.getState().setCategory('tool');
  assert.equal(useSearchStore.getState().activeCategory, 'tool');

  useSearchStore.getState().setCategory('all');
  assert.equal(useSearchStore.getState().activeCategory, null);

  // 4.7 Scope to current run toggle
  assert.equal(useSearchStore.getState().scopeToCurrentRun, false);
  useSearchStore.getState().toggleScopeToCurrentRun();
  assert.equal(useSearchStore.getState().scopeToCurrentRun, true);
  useSearchStore.getState().toggleScopeToCurrentRun();
  assert.equal(useSearchStore.getState().scopeToCurrentRun, false);

  restoreFetch();
}

await testSearchStore();
console.log('✅ Passed Test 4\n');

// ---------------------------------------------------------------------------
// 5. Jump-to-Span Click-Through Wiring & Selection Synchronization
// ---------------------------------------------------------------------------
console.log('Test 5: Jump-to-span click-through selects run and span and closes search');

async function testJumpToSpan() {
  const store = useSearchStore.getState();

  // Reset stores
  useSpanStore.setState({ runId: 'run-original', selectedSpanId: null });
  useSelectionStore.setState({ selectedSpanId: null });
  useSessionStore.setState({ selectedTurnRunId: null });

  const targetResult: SearchResult = {
    run_id: 'run-target-999',
    span_id: 'span-target-888',
    name: 'target_node',
    category: 'span',
    snippet: 'Matched <mark>target_node</mark>',
    score: 10.0,
  };

  store.openSearch();
  assert.equal(useSearchStore.getState().isOpen, true);

  // Select result
  store.selectResult(targetResult);

  // Assert target run is selected
  assert.equal(useSpanStore.getState().runId, 'run-target-999');

  // Assert target span is selected in both selectionStore and spanStore
  assert.equal(useSelectionStore.getState().selectedSpanId, 'span-target-888');
  assert.equal(useSpanStore.getState().selectedSpanId, 'span-target-888');

  // Assert session turn is synchronized
  assert.equal(useSessionStore.getState().selectedTurnRunId, 'run-target-999');

  // Assert search modal is closed
  assert.equal(useSearchStore.getState().isOpen, false);
}

await testJumpToSpan();
console.log('✅ Passed Test 5\n');

console.log('🎉 All 5 Search Frontend Unit Tests Passed Successfully!\n');
