import assert from 'node:assert/strict';
import { Span } from '../src/types/span';
import {
  getValueType,
  nodeMatchesFilter,
  tryParseJson,
} from '../src/components/inspector/AttributeTree';
import {
  formatSpanTimestamp,
  formatSpanFullDate,
} from '../src/components/inspector/SpanHeader';
import {
  resolveSelectedSpan,
  useSelectionStore,
} from '../src/state/selectionStore';
import { useSpanStore } from '../src/state/spanStore';

console.log('🧪 Starting State Inspector & Selection Store Unit Tests...\n');

// ---------------------------------------------------------------------------
// 1. AttributeTree: Value Type Detection
// ---------------------------------------------------------------------------
console.log('Test 1: AttributeTree value type detection');
assert.equal(getValueType('hello'), 'string');
assert.equal(getValueType(42), 'number');
assert.equal(getValueType(3.14159), 'number');
assert.equal(getValueType(true), 'boolean');
assert.equal(getValueType(false), 'boolean');
assert.equal(getValueType(null), 'null');
assert.equal(getValueType(undefined), 'undefined');
assert.equal(getValueType([1, 2, 3]), 'array');
assert.equal(getValueType([]), 'array');
assert.equal(getValueType({ key: 'val' }), 'object');
assert.equal(getValueType({}), 'object');
console.log('✅ Passed Test 1\n');

// ---------------------------------------------------------------------------
// 2. AttributeTree: JSON String Detection & Parsing
// ---------------------------------------------------------------------------
console.log('Test 2: AttributeTree JSON string detection and parsing');
assert.deepEqual(tryParseJson('{"temperature": 0.7, "max_tokens": 500}'), {
  temperature: 0.7,
  max_tokens: 500,
});
assert.deepEqual(tryParseJson('["gpt-4o", "claude-3-5-sonnet"]'), [
  'gpt-4o',
  'claude-3-5-sonnet',
]);
assert.equal(tryParseJson('plain string with no json'), null);
assert.equal(tryParseJson('{invalid json}'), null);
assert.equal(tryParseJson(''), null);
assert.equal(tryParseJson(123 as any), null);
console.log('✅ Passed Test 2\n');

// ---------------------------------------------------------------------------
// 3. AttributeTree: Filter & Search Matching
// ---------------------------------------------------------------------------
console.log('Test 3: AttributeTree filter & search matching');
// Key matching
assert.equal(nodeMatchesFilter('gen_ai.request.model', 'gpt-4o', 'model'), true);
assert.equal(nodeMatchesFilter('gen_ai.request.model', 'gpt-4o', 'MODEL'), true); // case-insensitive
assert.equal(nodeMatchesFilter('agentloupe.node.name', 'planner', 'tool'), false);

// Value matching
assert.equal(nodeMatchesFilter('model', 'claude-3-5-sonnet', 'sonnet'), true);
assert.equal(nodeMatchesFilter('usage_tokens', 1540, '1540'), true);
assert.equal(nodeMatchesFilter('is_streaming', true, 'true'), true);

// Deep recursive matching in objects
const nestedConfig = {
  options: {
    retry: {
      max_attempts: 3,
      backoff: 'exponential',
    },
  },
};
assert.equal(nodeMatchesFilter('config', nestedConfig, 'exponential'), true);
assert.equal(nodeMatchesFilter('config', nestedConfig, 'attempts'), true);
assert.equal(nodeMatchesFilter('config', nestedConfig, 'missing_field'), false);

// Empty filter query matches everything
assert.equal(nodeMatchesFilter('any_key', 'any_val', ''), true);
console.log('✅ Passed Test 3\n');

// ---------------------------------------------------------------------------
// 4. Timestamp & Duration Formatting
// ---------------------------------------------------------------------------
console.log('Test 4: Span timestamp formatting');
// Milliseconds or nanoseconds handling
const sampleTimestampNs = 1_700_000_000_123_000_000;
const formattedTime = formatSpanTimestamp(sampleTimestampNs);
assert.match(formattedTime, /^\d{2}:\d{2}:\d{2}\.\d{3}$/);
assert.equal(formatSpanTimestamp(null), '—');
assert.equal(formatSpanTimestamp(undefined), '—');
console.log('✅ Passed Test 4\n');

// ---------------------------------------------------------------------------
// 5. Selection Resolution by Span ID
// ---------------------------------------------------------------------------
console.log('Test 5: Selection resolution by direct Span ID');
const mockSpans: Span[] = [
  {
    trace_id: 'trace_1',
    span_id: 'span_root',
    parent_span_id: null,
    name: 'agent run: Supervisor',
    kind: 'SERVER',
    start_time: 1000 * 1_000_000,
    end_time: 2500 * 1_000_000,
    status: 'OK',
    status_message: null,
    attributes: {
      'agentloupe.node.name': 'supervisor',
      'agentloupe.run_id': 'run_100',
    },
    run_id: 'run_100',
  },
  {
    trace_id: 'trace_1',
    span_id: 'span_llm_1',
    parent_span_id: 'span_root',
    name: 'chat gpt-4o',
    kind: 'CLIENT',
    start_time: 1100 * 1_000_000,
    end_time: 1800 * 1_000_000,
    status: 'OK',
    status_message: null,
    attributes: {
      'gen_ai.operation.name': 'chat',
      'gen_ai.request.model': 'gpt-4o',
      'gen_ai.system': 'openai',
    },
    run_id: 'run_100',
  },
  {
    trace_id: 'trace_1',
    span_id: 'span_tool_1',
    parent_span_id: 'span_llm_1',
    name: 'tools.web_search',
    kind: 'INTERNAL',
    start_time: 1300 * 1_000_000,
    end_time: 1600 * 1_000_000,
    status: 'OK',
    status_message: null,
    attributes: {
      'gen_ai.operation.name': 'execute_tool',
    },
    run_id: 'run_100',
  },
];

// Direct lookup by span_id
const resolvedSpan1 = resolveSelectedSpan(mockSpans, 'span_llm_1', null);
assert.notEqual(resolvedSpan1, null);
assert.equal(resolvedSpan1?.span_id, 'span_llm_1');
assert.equal(resolvedSpan1?.name, 'chat gpt-4o');

const resolvedSpan2 = resolveSelectedSpan(mockSpans, 'span_tool_1', null);
assert.equal(resolvedSpan2?.span_id, 'span_tool_1');

// Non-existent span_id returns null
const notFound = resolveSelectedSpan(mockSpans, 'non_existent_id', null);
assert.equal(notFound, null);
console.log('✅ Passed Test 5\n');

// ---------------------------------------------------------------------------
// 6. Selection Resolution by Node ID (Component Identity Fallback)
// ---------------------------------------------------------------------------
console.log('Test 6: Selection resolution by Node ID fallback');
// Lookup by explicit node name: "node:supervisor"
const resolvedNodeSupervisor = resolveSelectedSpan(mockSpans, null, 'node:supervisor');
assert.notEqual(resolvedNodeSupervisor, null);
assert.equal(resolvedNodeSupervisor?.span_id, 'span_root');

// Lookup by tool component ID: "tool:tools.web_search"
const resolvedNodeTool = resolveSelectedSpan(mockSpans, null, 'tool:tools.web_search');
assert.notEqual(resolvedNodeTool, null);
assert.equal(resolvedNodeTool?.span_id, 'span_tool_1');

// Lookup when nodeId is directly a span_id
const resolvedNodeDirectSpanId = resolveSelectedSpan(mockSpans, null, 'span_llm_1');
assert.equal(resolvedNodeDirectSpanId?.span_id, 'span_llm_1');
console.log('✅ Passed Test 6\n');

// ---------------------------------------------------------------------------
// 7. Node ID Resolution with Repeated Invocations & In-Flight Priority
// ---------------------------------------------------------------------------
console.log('Test 7: Node ID resolution with repeated calls and in-flight priority');
const multiCallSpans: Span[] = [
  {
    trace_id: 't2',
    span_id: 'call_1',
    parent_span_id: null,
    name: 'tools.calculator',
    kind: 'INTERNAL',
    start_time: 1000 * 1_000_000,
    end_time: 1100 * 1_000_000,
    status: 'OK',
    status_message: null,
    attributes: { 'agentloupe.node.name': 'calculator' },
    run_id: 'r2',
  },
  {
    trace_id: 't2',
    span_id: 'call_2_completed_later',
    parent_span_id: null,
    name: 'tools.calculator',
    kind: 'INTERNAL',
    start_time: 1200 * 1_000_000,
    end_time: 1300 * 1_000_000,
    status: 'OK',
    status_message: null,
    attributes: { 'agentloupe.node.name': 'calculator' },
    run_id: 'r2',
  },
  {
    trace_id: 't2',
    span_id: 'call_3_inflight',
    parent_span_id: null,
    name: 'tools.calculator',
    kind: 'INTERNAL',
    start_time: 1400 * 1_000_000,
    end_time: null, // In-flight
    status: 'UNSET',
    status_message: null,
    attributes: { 'agentloupe.node.name': 'calculator' },
    run_id: 'r2',
  },
];

// Node selection should prioritize the active in-flight span for that node
const resolvedActiveNode = resolveSelectedSpan(multiCallSpans, null, 'node:calculator');
assert.notEqual(resolvedActiveNode, null);
assert.equal(resolvedActiveNode?.span_id, 'call_3_inflight');
assert.equal(resolvedActiveNode?.end_time, null);

// If all completed, it should return the newest span
const completedOnlySpans = multiCallSpans.slice(0, 2);
const resolvedNewestCompleted = resolveSelectedSpan(completedOnlySpans, null, 'node:calculator');
assert.equal(resolvedNewestCompleted?.span_id, 'call_2_completed_later');
console.log('✅ Passed Test 7\n');

// ---------------------------------------------------------------------------
// 8. In-Flight Resilience & Partial Span Objects
// ---------------------------------------------------------------------------
console.log('Test 8: In-flight resilience and partial span objects');
const partialSpan: Span = {
  trace_id: 't3',
  span_id: 'partial_span_1',
  parent_span_id: null,
  name: 'streaming_generation',
  kind: 'CLIENT',
  start_time: 1000 * 1_000_000,
  end_time: null, // Missing end time (in-flight)
  status: 'UNSET',
  status_message: null,
  attributes: {}, // Empty attributes
  run_id: 'r3',
  // events and resource undefined
};

const resolvedPartial = resolveSelectedSpan([partialSpan], 'partial_span_1', null);
assert.notEqual(resolvedPartial, null);
assert.equal(resolvedPartial?.end_time, null);
assert.deepEqual(resolvedPartial?.attributes, {});
assert.equal(resolvedPartial?.events, undefined);

// Ensure empty array resolution doesn't throw
assert.equal(resolveSelectedSpan([], 'any_id', null), null);
assert.equal(resolveSelectedSpan([], null, 'node:test'), null);
assert.equal(resolveSelectedSpan(null as any, null, null), null);
console.log('✅ Passed Test 8\n');

// ---------------------------------------------------------------------------
// 9. Selection Store State Transitions & Auto-Open Drawer
// ---------------------------------------------------------------------------
console.log('Test 9: Selection store state transitions and auto-open drawer');
const store = useSelectionStore.getState();

// Initial state
assert.equal(store.isInspectorOpen, true); // Docked by default
assert.equal(store.selectedSpanId, null);
assert.equal(store.selectedNodeId, null);

// Collapse drawer
store.setInspectorOpen(false);
assert.equal(useSelectionStore.getState().isInspectorOpen, false);

// Selecting a span automatically opens the inspector drawer
store.selectSpan('span_123');
assert.equal(useSelectionStore.getState().selectedSpanId, 'span_123');
assert.equal(useSelectionStore.getState().isInspectorOpen, true);

// Collapse again and select a node -> should also open drawer
store.setInspectorOpen(false);
assert.equal(useSelectionStore.getState().isInspectorOpen, false);
store.selectNode('node:agent');
assert.equal(useSelectionStore.getState().selectedNodeId, 'node:agent');
assert.equal(useSelectionStore.getState().isInspectorOpen, true);

// Clear selection
store.clearSelection();
assert.equal(useSelectionStore.getState().selectedSpanId, null);
assert.equal(useSelectionStore.getState().selectedNodeId, null);

// Toggle inspector
const currentOpen = useSelectionStore.getState().isInspectorOpen;
store.toggleInspector();
assert.equal(useSelectionStore.getState().isInspectorOpen, !currentOpen);
store.toggleInspector();
assert.equal(useSelectionStore.getState().isInspectorOpen, currentOpen);
console.log('✅ Passed Test 9\n');

// ---------------------------------------------------------------------------
// 10. Two-Way Store Synchronization between spanStore & selectionStore
// ---------------------------------------------------------------------------
console.log('Test 10: Two-way store synchronization with spanStore');
// Updating selectionStore syncs to spanStore
useSelectionStore.getState().selectSpan('synced_span_42');
assert.equal(useSpanStore.getState().selectedSpanId, 'synced_span_42');

// Updating spanStore syncs to selectionStore
useSpanStore.getState().selectSpan('from_span_store_99');
assert.equal(useSelectionStore.getState().selectedSpanId, 'from_span_store_99');

// Clear from selectionStore
useSelectionStore.getState().clearSelection();
assert.equal(useSpanStore.getState().selectedSpanId, null);
assert.equal(useSelectionStore.getState().selectedSpanId, null);
console.log('✅ Passed Test 10\n');

console.log('🎉 All 10 State Inspector & Selection Store Unit Tests Passed Successfully!\n');
