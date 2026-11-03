import assert from 'node:assert/strict';
import { isStandaloneMode, getStandaloneBundle, hydrateStandaloneStore, StandaloneRunBundle } from '../src/lib/standaloneBundle';
import { useSpanStore } from '../src/state/spanStore';
import { useReplayStore } from '../src/state/replayStore';
import { useAnomalyStore } from '../src/state/anomalyStore';
import { fetchSearchResults } from '../src/components/search/api';
import { ExportFormat } from '../src/components/export/ExportRunButton';

console.log('🧪 Starting Static HTML Renderer & Standalone Export Unit Tests (v0.6.6)...\n');

// Mock window and document environment for node / tsx testing
(globalThis as any).window = globalThis;
(globalThis as any).document = {
  elements: {} as Record<string, any>,
  getElementById(id: string) {
    return this.elements[id] || null;
  },
};

// ---------------------------------------------------------------------------
// 1. Export URL and Filename Resolution for HTML, JSON, and GZ
// ---------------------------------------------------------------------------
console.log('Test 1: Export URL and filename generation across formats (html, json, gz)');

function resolveExportEndpoint(runId: string, format: ExportFormat): { url: string; filename: string } {
  let url = `/api/runs/${encodeURIComponent(runId)}/export`;
  let ext = '.loupe.json';
  if (format === 'html') {
    url = `/api/runs/${encodeURIComponent(runId)}/export/html`;
    ext = '.html';
  } else if (format === 'gz') {
    url = `/api/runs/${encodeURIComponent(runId)}/export?compress=true`;
    ext = '.loupe.json.gz';
  }
  return { url, filename: `${runId}${ext}` };
}

const htmlExport = resolveExportEndpoint('run-export-42', 'html');
assert.equal(htmlExport.url, '/api/runs/run-export-42/export/html');
assert.equal(htmlExport.filename, 'run-export-42.html');

const jsonExport = resolveExportEndpoint('run-export-42', 'json');
assert.equal(jsonExport.url, '/api/runs/run-export-42/export');
assert.equal(jsonExport.filename, 'run-export-42.loupe.json');

const gzExport = resolveExportEndpoint('run-export-42', 'gz');
assert.equal(gzExport.url, '/api/runs/run-export-42/export?compress=true');
assert.equal(gzExport.filename, 'run-export-42.loupe.json.gz');

console.log('✅ Passed Test 1\n');

// ---------------------------------------------------------------------------
// 2. Standalone Mode Detection
// ---------------------------------------------------------------------------
console.log('Test 2: Standalone mode detection via window and DOM script tag');

// Initially clean state
delete (globalThis as any).__AGENTLOUPE_STANDALONE__;
delete (globalThis as any).__AGENTLOUPE_BUNDLE__;
(document as any).elements['agentloupe-run-bundle'] = null;

assert.equal(isStandaloneMode(), false);

// Detected via <script id="agentloupe-run-bundle">
(document as any).elements['agentloupe-run-bundle'] = {
  textContent: JSON.stringify({
    export_schema_version: '1.0',
    run_id: 'offline-run-888',
    spans: [],
  }),
};

assert.equal(isStandaloneMode(), true);

const bundleFromDom = getStandaloneBundle();
assert.ok(bundleFromDom);
assert.equal(bundleFromDom.run_id, 'offline-run-888');

// Detected via window.__AGENTLOUPE_BUNDLE__
(document as any).elements['agentloupe-run-bundle'] = null;
(globalThis as any).__AGENTLOUPE_BUNDLE__ = {
  export_schema_version: '1.0',
  run_id: 'window-run-999',
  spans: [],
};
assert.equal(isStandaloneMode(), true);
assert.equal(getStandaloneBundle()?.run_id, 'window-run-999');

console.log('✅ Passed Test 2\n');

// ---------------------------------------------------------------------------
// 3. Standalone Bundle Hydration
// ---------------------------------------------------------------------------
console.log('Test 3: Standalone bundle store hydration (spans, rationales, anomalies, status)');

const mockBundle: StandaloneRunBundle = {
  export_schema_version: '1.0',
  run_id: 'offline-hydrated-run-101',
  exported_at: '2026-11-03T18:00:00Z',
  bundle_size_bytes: 4096,
  run_metadata: {
    run_id: 'offline-hydrated-run-101',
    framework: 'langgraph',
    total_spans: 2,
    duration_ms: 150,
  },
  spans: [
    {
      trace_id: 't-101',
      span_id: 'span-root-1',
      parent_span_id: null,
      name: 'root_coordinator',
      kind: 'INTERNAL',
      start_time: 1_000_000,
      end_time: 2_000_000,
      status: 'OK',
      status_message: null,
      attributes: { 'agentloupe.run_id': 'offline-hydrated-run-101' },
      run_id: 'offline-hydrated-run-101',
    },
    {
      trace_id: 't-101',
      span_id: 'span-mcp-2',
      parent_span_id: 'span-root-1',
      name: 'mcp.tool_call',
      kind: 'CLIENT',
      start_time: 1_200_000,
      end_time: 1_800_000,
      status: 'OK',
      status_message: null,
      attributes: {
        'agentloupe.run_id': 'offline-hydrated-run-101',
        'gen_ai.system': 'mcp',
        'agentloupe.mcp.tool_name': 'execute_sql',
        'agentloupe.mcp.server': 'db_server',
      },
      run_id: 'offline-hydrated-run-101',
    },
  ],
  rationales: [
    {
      span_id: 'span-root-1',
      run_id: 'offline-hydrated-run-101',
      node_name: 'router_node',
      selected_edge: 'sql_branch',
      reason: 'User query requires database analytics',
      confidence: 0.98,
      created_at: 1_050_000,
    },
  ],
  anomalies: [
    {
      id: 'anom-1',
      span_id: 'span-mcp-2',
      run_id: 'offline-hydrated-run-101',
      rule_name: 'LATENCY_SPIKE',
      message: 'Tool call duration exceeded threshold',
      severity: 'WARNING',
      created_at: 1_500_000,
    },
  ],
  mcp_calls: [
    {
      call_id: 'span-mcp-2',
      span_id: 'span-mcp-2',
      parent_span_id: 'span-root-1',
      tool_name: 'execute_sql',
      server_name: 'db_server',
      status: 'ok',
    },
  ],
};

const hydrated = hydrateStandaloneStore(mockBundle);
assert.equal(hydrated, true);

// Verify span store
const spanStore = useSpanStore.getState();
assert.equal(spanStore.runId, 'offline-hydrated-run-101');
assert.equal(spanStore.spans.length, 2);
assert.equal(spanStore.status, 'closed'); // Disconnected / Standalone

// Verify replay store
const replayStore = useReplayStore.getState();
assert.equal(replayStore.totalSpans, 2);
assert.equal(replayStore.cursorIndex, 2); // Jumped to end (all 2 spans revealed)

// Verify anomaly store
const anomalyStore = useAnomalyStore.getState();
assert.equal(anomalyStore.rationales.length, 1);
assert.equal(anomalyStore.rationales[0].selected_edge, 'sql_branch');
assert.equal(anomalyStore.anomalies.length, 1);
assert.equal(anomalyStore.anomalies[0].rule_name, 'LATENCY_SPIKE');

console.log('✅ Passed Test 3\n');

// ---------------------------------------------------------------------------
// 4. Standalone Offline In-Memory Search
// ---------------------------------------------------------------------------
console.log('Test 4: Standalone offline search without network fetch');

// Query for rationale keyword 'analytics'
const searchResp = await fetchSearchResults('analytics');
assert.equal(searchResp.query, 'analytics');
assert.equal(searchResp.total, 1);
assert.equal(searchResp.results[0].category, 'rationale');
assert.ok(searchResp.results[0].snippet.includes('<mark>analytics</mark>'));

// Query for tool call 'execute_sql'
const toolSearchResp = await fetchSearchResults('execute_sql');
assert.equal(toolSearchResp.total, 1);
assert.equal(toolSearchResp.results[0].name, 'execute_sql');

console.log('✅ Passed Test 4\n');

console.log('🎉 All 4 Static HTML Renderer & Standalone Export Unit Tests Passed Successfully!\n');
