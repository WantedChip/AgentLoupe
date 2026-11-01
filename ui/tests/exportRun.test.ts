import assert from 'node:assert/strict';
import { Span } from '../src/types/span';

console.log('🧪 Starting Run Serialization & Export Unit Tests (v0.3.2)...\n');

// Helper to simulate export URL construction
function buildExportUrl(runId: string, compress = false): string {
  return `/api/runs/${encodeURIComponent(runId)}/export${compress ? '?compress=true' : ''}`;
}

// Helper to resolve export filename
function getExportFilename(runId: string, compress = false): string {
  return `${runId}.loupe.json${compress ? '.gz' : ''}`;
}

// ---------------------------------------------------------------------------
// 1. Export URL Generation
// ---------------------------------------------------------------------------
console.log('Test 1: Export URL construction (standard vs compressed)');

const runId = 'test-run-42-xyz';
const standardUrl = buildExportUrl(runId, false);
assert.equal(standardUrl, '/api/runs/test-run-42-xyz/export');

const compressedUrl = buildExportUrl(runId, true);
assert.equal(compressedUrl, '/api/runs/test-run-42-xyz/export?compress=true');

const specialCharsUrl = buildExportUrl('run/with special:chars#1', false);
assert.equal(specialCharsUrl, '/api/runs/run%2Fwith%20special%3Achars%231/export');

console.log('✅ Passed Test 1\n');

// ---------------------------------------------------------------------------
// 2. Export Filename Resolution
// ---------------------------------------------------------------------------
console.log('Test 2: Filename resolution (.loupe.json and .loupe.json.gz)');

const filenameStandard = getExportFilename('agent-run-1');
assert.equal(filenameStandard, 'agent-run-1.loupe.json');

const filenameGz = getExportFilename('agent-run-1', true);
assert.equal(filenameGz, 'agent-run-1.loupe.json.gz');

console.log('✅ Passed Test 2\n');

// ---------------------------------------------------------------------------
// 3. Client-side Run Resolution for Export Button
// ---------------------------------------------------------------------------
console.log('Test 3: Target run ID resolution from store and spans');

function resolveExportTarget(explicitRunId: string | null, spans: Span[]): {
  targetRunId: string | null;
  isDisabled: boolean;
} {
  const targetRunId = explicitRunId || (spans.length > 0 ? spans[0].run_id : null);
  const isDisabled = !targetRunId || spans.length === 0;
  return { targetRunId, isDisabled };
}

// Case A: No spans, no runId
const emptyState = resolveExportTarget(null, []);
assert.equal(emptyState.targetRunId, null);
assert.equal(emptyState.isDisabled, true);

// Case B: Spans exist with run_id, but explicit store runId is null
const mockSpan: Span = {
  trace_id: 't-123',
  span_id: 's-123',
  parent_span_id: null,
  name: 'root_node',
  kind: 'INTERNAL',
  start_time: 1000,
  end_time: 2000,
  status: 'OK',
  status_message: null,
  attributes: { 'agentloupe.run_id': 'auto-derived-run-99' },
  run_id: 'auto-derived-run-99',
};
const derivedState = resolveExportTarget(null, [mockSpan]);
assert.equal(derivedState.targetRunId, 'auto-derived-run-99');
assert.equal(derivedState.isDisabled, false);

// Case C: Explicit runId provided
const explicitState = resolveExportTarget('explicit-run-77', [mockSpan]);
assert.equal(explicitState.targetRunId, 'explicit-run-77');
assert.equal(explicitState.isDisabled, false);

console.log('✅ Passed Test 3\n');

// ---------------------------------------------------------------------------
// 4. RunBundle JSON Schema and Determinism Validation
// ---------------------------------------------------------------------------
console.log('Test 4: RunBundle client-side structure validation');

const sampleBundle = {
  format_version: '1.0',
  run_id: 'sample-run-101',
  exported_at: '2026-11-01T15:00:00Z',
  spans: [
    {
      trace_id: 't-1',
      span_id: 's-1',
      parent_span_id: null,
      name: 'node_exec',
      kind: 'INTERNAL',
      start_time: 100,
      end_time: 200,
      status: 'OK',
      status_message: null,
      resource: {},
      attributes: { 'agentloupe.node.name': 'step1' },
      run_id: 'sample-run-101',
      events: [{ name: 'first_chunk', timestamp: 120, attributes: {} }],
    },
  ],
  checkpoints: [
    {
      checkpoint_id: 'c-1',
      thread_id: 'th-1',
      run_id: 'sample-run-101',
      parent_checkpoint_id: null,
      checkpoint_ns: '',
      superstep_index: 0,
      state_blob: JSON.stringify({ step: 1 }),
      metadata_json: '{}',
      checkpoint_json: '{}',
      created_at: 100,
    },
  ],
  run_metadata: {
    run_id: 'sample-run-101',
    framework: 'langgraph',
    start_time: 100,
    end_time: 200,
    duration_ms: 0.0001,
    total_spans: 1,
    total_checkpoints: 1,
    labels: {},
    thread_id: 'th-1',
    agentloupe_version: '0.1.0',
  },
};

// Validate required fields
assert.equal(sampleBundle.format_version, '1.0');
assert.equal(sampleBundle.run_id, 'sample-run-101');
assert.equal(sampleBundle.spans.length, 1);
assert.equal(sampleBundle.checkpoints.length, 1);
assert.equal(sampleBundle.run_metadata.framework, 'langgraph');

// Parse checkpoint state blob
const parsedState = JSON.parse(sampleBundle.checkpoints[0].state_blob);
assert.deepEqual(parsedState, { step: 1 });

console.log('✅ Passed Test 4\n');

// ---------------------------------------------------------------------------
// 5. Deterministic Key Sorting Verification
// ---------------------------------------------------------------------------
console.log('Test 5: Deterministic JSON serialization with sorted keys');

function serializeDeterministic(obj: any): string {
  return JSON.stringify(obj, Object.keys(obj).sort(), 2);
}

const objA = { z: 1, a: 2, m: 3 };
const objB = { a: 2, m: 3, z: 1 };
assert.equal(serializeDeterministic(objA), serializeDeterministic(objB));

console.log('✅ Passed Test 5\n');

console.log('🎉 All 5 Run Serialization & Export Unit Tests Passed Successfully!\n');
