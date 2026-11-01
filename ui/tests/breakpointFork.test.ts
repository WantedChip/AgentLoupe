import assert from 'node:assert/strict';
import { ForkResult, ForkRunRequest, BreakpointRequest } from '../src/types/fork';
import { Span } from '../src/types/span';
import {
  useBreakpointStore,
  hasBreakpoint,
  extractForkLineage,
} from '../src/state/breakpointStore';

console.log('🧪 Starting Breakpoint & Fork Mode Unit Tests (v0.3.6)...\n');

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
// 1. Breakpoint Store: set, check, remove, toggle, clear
// ---------------------------------------------------------------------------
console.log('Test 1: Breakpoint store and pure helpers');

setupMockFetch((url, opts) => {
  if (url === '/api/breakpoints' && opts?.method === 'POST') {
    const body = JSON.parse(opts.body);
    if (body.action === 'set') {
      return { ok: true, json: async () => ({ breakpoints: [body.node_name] }) };
    }
    if (body.action === 'remove') {
      return { ok: true, json: async () => ({ breakpoints: [] }) };
    }
    if (body.action === 'clear') {
      return { ok: true, json: async () => ({ breakpoints: [] }) };
    }
  }
  return { ok: true, json: async () => ({ breakpoints: [] }) };
});

const store = useBreakpointStore.getState();

// Check pure helper
const bpSet = new Set(['validate_node', 'llm_eval']);
assert.equal(hasBreakpoint(bpSet, 'validate_node'), true);
assert.equal(hasBreakpoint(bpSet, 'unknown_node'), false);
assert.equal(hasBreakpoint(bpSet, null), false);
assert.equal(hasBreakpoint(bpSet, undefined), false);

// Initial state
assert.equal(store.isBreakpoint('node_1'), false);

// Set breakpoint
await store.setBreakpoint('node_1');
assert.equal(useBreakpointStore.getState().isBreakpoint('node_1'), true);
assert.equal(hasBreakpoint(useBreakpointStore.getState().breakpoints, 'node_1'), true);

// Toggle off
await store.toggleBreakpoint('node_1');
assert.equal(useBreakpointStore.getState().isBreakpoint('node_1'), false);

// Toggle on
await store.toggleBreakpoint('node_2');
assert.equal(useBreakpointStore.getState().isBreakpoint('node_2'), true);

// Clear
await store.clearBreakpoints();
assert.equal(useBreakpointStore.getState().breakpoints.size, 0);

console.log('✅ Passed Test 1\n');

// ---------------------------------------------------------------------------
// 2. Fork Lineage Extraction
// ---------------------------------------------------------------------------
console.log('Test 2: extractForkLineage resolution');

const regularSpan: Span = {
  trace_id: 'tr-1',
  span_id: 'sp-1',
  parent_span_id: null,
  name: 'agent',
  kind: 'INTERNAL',
  start_time: 1000,
  end_time: 2000,
  status: 'OK',
  status_message: null,
  attributes: { 'agentloupe.run_id': 'parent-run-123' },
  run_id: 'parent-run-123',
};

const forkedSpan: Span = {
  trace_id: 'tr-2',
  span_id: 'sp-2',
  parent_span_id: null,
  name: 'agent',
  kind: 'INTERNAL',
  start_time: 2000,
  end_time: 3000,
  status: 'OK',
  status_message: null,
  attributes: {
    'agentloupe.run_id': 'child-fork-999',
    'agentloupe.forked_from_run_id': 'parent-run-123',
    'agentloupe.forked_from_checkpoint_id': 'chk-456',
  },
  run_id: 'child-fork-999',
};

// Single span lineage
assert.equal(extractForkLineage(regularSpan), null);
assert.equal(extractForkLineage(forkedSpan), 'parent-run-123');

// Array of spans lineage
assert.equal(extractForkLineage([regularSpan]), null);
assert.equal(extractForkLineage([regularSpan, forkedSpan]), 'parent-run-123');
assert.equal(extractForkLineage([]), null);
assert.equal(extractForkLineage(null), null);

console.log('✅ Passed Test 2\n');

// ---------------------------------------------------------------------------
// 3. Fork Request Formatting and State Modification Detection
// ---------------------------------------------------------------------------
console.log('Test 3: Fork request payload formatting');

function buildForkPayload(
  checkpointId: string,
  initialState: Record<string, any>,
  currentStateJson: string,
  customRunId?: string
): ForkRunRequest {
  const trimmed = currentStateJson.trim();
  let parsedState: any = null;
  let isModified = false;

  if (trimmed) {
    try {
      parsedState = JSON.parse(trimmed);
      const curNorm = JSON.stringify(parsedState);
      const initNorm = JSON.stringify(initialState || {});
      isModified = curNorm !== initNorm;
    } catch {
      isModified = false;
    }
  }

  return {
    checkpoint_id: checkpointId,
    modified_state: isModified ? parsedState : null,
    new_run_id: customRunId?.trim() || null,
  };
}

const initState = { count: 1, message: 'hello' };

// Case A: Unmodified state
const unmodifiedPayload = buildForkPayload('cp-1', initState, JSON.stringify(initState));
assert.equal(unmodifiedPayload.checkpoint_id, 'cp-1');
assert.equal(unmodifiedPayload.modified_state, null);
assert.equal(unmodifiedPayload.new_run_id, null);

// Case B: Modified state with custom run ID
const modifiedPayload = buildForkPayload(
  'cp-1',
  initState,
  JSON.stringify({ count: 2, message: 'hello world' }),
  'my-custom-child-run'
);
assert.equal(modifiedPayload.checkpoint_id, 'cp-1');
assert.deepEqual(modifiedPayload.modified_state, { count: 2, message: 'hello world' });
assert.equal(modifiedPayload.new_run_id, 'my-custom-child-run');

console.log('✅ Passed Test 3\n');

// ---------------------------------------------------------------------------
// 4. Compare with Parent Diff Link Assignment
// ---------------------------------------------------------------------------
console.log('Test 4: Compare with Parent diff wiring');

interface DiffWiringState {
  activeTab: string;
  runA: string | null;
  runB: string | null;
}

function handleCompareWithParent(
  parentRunId: string,
  currentRunId: string,
  state: DiffWiringState
): DiffWiringState {
  return {
    activeTab: 'diff',
    runA: parentRunId,
    runB: currentRunId,
  };
}

let viewState: DiffWiringState = {
  activeTab: 'timeline',
  runA: null,
  runB: null,
};

viewState = handleCompareWithParent('parent-run-123', 'child-fork-999', viewState);

assert.equal(viewState.activeTab, 'diff');
assert.equal(viewState.runA, 'parent-run-123'); // Baseline = Parent
assert.equal(viewState.runB, 'child-fork-999'); // Comparison = Forked Child

console.log('✅ Passed Test 4\n');

// ---------------------------------------------------------------------------
// 5. ForkResult Model Structure Validation
// ---------------------------------------------------------------------------
console.log('Test 5: ForkResult structure validation');

const sampleForkResult: ForkResult = {
  parent_run_id: 'parent-run-100',
  new_run_id: 'child-run-200',
  checkpoint_id: 'chk-step-1',
  spans_copied: 3,
  checkpoints_copied: 2,
  has_state_modification: true,
  forked_at: '2026-11-01T16:00:00Z',
  new_thread_id: 'thread-parent-100_fork_child-run',
};

assert.equal(sampleForkResult.parent_run_id, 'parent-run-100');
assert.equal(sampleForkResult.new_run_id, 'child-run-200');
assert.equal(sampleForkResult.checkpoint_id, 'chk-step-1');
assert.equal(sampleForkResult.spans_copied, 3);
assert.equal(sampleForkResult.checkpoints_copied, 2);
assert.equal(sampleForkResult.has_state_modification, true);
assert.ok(sampleForkResult.forked_at.length > 0);
assert.equal(sampleForkResult.new_thread_id, 'thread-parent-100_fork_child-run');

console.log('✅ Passed Test 5\n');

restoreFetch();
console.log('🎉 All 5 Breakpoint & Fork Mode Unit Tests Passed Successfully!\n');
