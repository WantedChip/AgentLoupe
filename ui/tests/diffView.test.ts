import assert from 'node:assert/strict';
import { AlignedStep, DivergingEdge, StateDiff, RunDiff } from '../src/types/diff';
import { Span } from '../src/types/span';
import {
  getAvailableRunIds,
  classifyStepStatus,
  formatDurationDelta,
  hasStateChanges,
  formatStateValue,
  formatDivergingEdge,
  toggleStepExpansion,
  expandAllSteps,
  collapseAllSteps,
} from '../src/components/diff/diffHelpers';

console.log('🧪 Starting Run Diff View Unit Tests (v0.3.5)...\n');

// ---------------------------------------------------------------------------
// 1. Available Run IDs Extraction
// ---------------------------------------------------------------------------
console.log('Test 1: getAvailableRunIds extraction and ordering');

const testSpans: Span[] = [
  {
    trace_id: 't1',
    span_id: 's1',
    parent_span_id: null,
    name: 'agent_start',
    kind: 'INTERNAL',
    start_time: 1000,
    end_time: 2000,
    status: 'OK',
    status_message: null,
    attributes: {},
    run_id: 'run-1',
  },
  {
    trace_id: 't2',
    span_id: 's2',
    parent_span_id: null,
    name: 'agent_step',
    kind: 'INTERNAL',
    start_time: 2000,
    end_time: 3000,
    status: 'OK',
    status_message: null,
    attributes: {},
    run_id: 'run-1', // duplicate
  },
  {
    trace_id: 't3',
    span_id: 's3',
    parent_span_id: null,
    name: 'agent_step',
    kind: 'INTERNAL',
    start_time: 3000,
    end_time: 4000,
    status: 'OK',
    status_message: null,
    attributes: {},
    run_id: 'run-2',
  },
  {
    trace_id: 't4',
    span_id: 's4',
    parent_span_id: null,
    name: 'agent_step',
    kind: 'INTERNAL',
    start_time: 4000,
    end_time: 5000,
    status: 'OK',
    status_message: null,
    attributes: {},
    run_id: '', // empty should be ignored
  },
];

const availableRuns = getAvailableRunIds(testSpans);
assert.equal(availableRuns.length, 2, 'Should extract exactly 2 unique runs');
assert.equal(availableRuns[0], 'run-2', 'Newest run should appear first');
assert.equal(availableRuns[1], 'run-1', 'Earlier run should appear second');

console.log('✅ Passed Test 1\n');

// ---------------------------------------------------------------------------
// 2. Aligned Step Classification
// ---------------------------------------------------------------------------
console.log('Test 2: classifyStepStatus normalization');

assert.equal(classifyStepStatus({ status: 'identical' }), 'identical');
assert.equal(classifyStepStatus({ status: 'IDENTICAL' }), 'identical');
assert.equal(classifyStepStatus({ status: '  modified  ' }), 'modified');
assert.equal(classifyStepStatus({ status: 'only_a' }), 'only_a');
assert.equal(classifyStepStatus({ status: 'ONLY_B' }), 'only_b');
assert.equal(classifyStepStatus({ status: 'unknown_status' }), 'modified');

console.log('✅ Passed Test 2\n');

// ---------------------------------------------------------------------------
// 3. State Diff Parsing & Detection
// ---------------------------------------------------------------------------
console.log('Test 3: hasStateChanges detection');

const cleanDiff: StateDiff = {
  keys_added: [],
  keys_removed: [],
  keys_modified: {},
};
assert.equal(hasStateChanges(cleanDiff), false, 'Empty StateDiff has no changes');
assert.equal(hasStateChanges(null), false, 'null has no changes');
assert.equal(hasStateChanges(undefined), false, 'undefined has no changes');

const addedDiff: StateDiff = {
  keys_added: ['count', 'query'],
  keys_removed: [],
  keys_modified: {},
};
assert.equal(hasStateChanges(addedDiff), true, 'keys_added triggers hasStateChanges');

const removedDiff: StateDiff = {
  keys_added: [],
  keys_removed: ['temp_buffer'],
  keys_modified: {},
};
assert.equal(hasStateChanges(removedDiff), true, 'keys_removed triggers hasStateChanges');

const modifiedDiff: StateDiff = {
  keys_added: [],
  keys_removed: [],
  keys_modified: {
    messages: {
      old: [{ role: 'user', content: 'hello' }],
      new: [{ role: 'user', content: 'hello' }, { role: 'assistant', content: 'hi' }],
    },
  },
};
assert.equal(hasStateChanges(modifiedDiff), true, 'keys_modified triggers hasStateChanges');

console.log('✅ Passed Test 3\n');

// ---------------------------------------------------------------------------
// 4. State Value Formatting
// ---------------------------------------------------------------------------
console.log('Test 4: formatStateValue formatting');

assert.equal(formatStateValue(undefined), 'undefined');
assert.equal(formatStateValue(null), 'null');
assert.equal(formatStateValue('simple string'), 'simple string');
assert.equal(formatStateValue(42), '42');
assert.equal(formatStateValue(true), 'true');

const formattedObj = formatStateValue({ key: 'val', num: 123 });
assert.ok(formattedObj.includes('"key": "val"'), 'Objects format as pretty JSON');
assert.ok(formattedObj.includes('"num": 123'), 'Numbers format in JSON');

console.log('✅ Passed Test 4\n');

// ---------------------------------------------------------------------------
// 5. First Diverging Edge Banner Logic
// ---------------------------------------------------------------------------
console.log('Test 5: formatDivergingEdge descriptions');

assert.equal(formatDivergingEdge(null), '', 'Null edge returns empty string');

const explicitEdge: DivergingEdge = {
  source_node: 'classify_intent',
  target_node_a: 'handle_search',
  target_node_b: 'handle_booking',
  step_index_a: 1,
  step_index_b: 1,
  description: 'Classification diverged: search vs booking',
};
assert.equal(
  formatDivergingEdge(explicitEdge),
  'Classification diverged: search vs booking',
  'Explicit description is preserved'
);

const synthesizedEdge: DivergingEdge = {
  source_node: 'decide_next_step',
  target_node_a: 'fetch_data',
  target_node_b: 'finalize_output',
  step_index_a: 2,
  step_index_b: 2,
  description: '',
};
const synthDesc = formatDivergingEdge(synthesizedEdge);
assert.ok(synthDesc.includes('decide_next_step'), 'Includes source node');
assert.ok(synthDesc.includes('fetch_data'), 'Includes Run A target node');
assert.ok(synthDesc.includes('finalize_output'), 'Includes Run B target node');

const startEdge: DivergingEdge = {
  source_node: 'START',
  target_node_a: 'route_alpha',
  target_node_b: 'route_beta',
  step_index_a: 0,
  step_index_b: 0,
  description: '',
};
const startDesc = formatDivergingEdge(startEdge);
assert.ok(startDesc.includes('START'), 'Handles START edge divergence');

console.log('✅ Passed Test 5\n');

// ---------------------------------------------------------------------------
// 6. Timing Delta Formatting
// ---------------------------------------------------------------------------
console.log('Test 6: formatDurationDelta deltas');

assert.equal(formatDurationDelta(null), '—');
assert.equal(formatDurationDelta(undefined), '—');
assert.equal(formatDurationDelta(0), '0 ms');
assert.equal(formatDurationDelta(0.05), '0 ms');
assert.equal(formatDurationDelta(14.24), '+14.2 ms');
assert.equal(formatDurationDelta(-8.76), '-8.8 ms');
assert.equal(formatDurationDelta(1500), '+1.50 s');
assert.equal(formatDurationDelta(-2400), '-2.40 s');

console.log('✅ Passed Test 6\n');

// ---------------------------------------------------------------------------
// 7. Step Expansion Toggling
// ---------------------------------------------------------------------------
console.log('Test 7: toggleStepExpansion, expandAllSteps, collapseAllSteps');

let expanded = new Set<number>();
assert.equal(expanded.size, 0);

expanded = toggleStepExpansion(expanded, 0);
assert.ok(expanded.has(0), 'Step 0 added to expansion set');
assert.equal(expanded.size, 1);

expanded = toggleStepExpansion(expanded, 2);
assert.ok(expanded.has(0) && expanded.has(2), 'Step 2 added to expansion set');
assert.equal(expanded.size, 2);

expanded = toggleStepExpansion(expanded, 0);
assert.ok(!expanded.has(0), 'Step 0 removed from expansion set on second toggle');
assert.ok(expanded.has(2), 'Step 2 retained');
assert.equal(expanded.size, 1);

const mockSteps: AlignedStep[] = [
  {
    step_index: 0,
    step_a: 0,
    step_b: 0,
    node_name: 'node_1',
    subgraph_scope: '',
    status: 'identical',
    state_diff: null,
    duration_a_ms: 10,
    duration_b_ms: 12,
    duration_diff_ms: 2,
    span_id_a: 's1',
    span_id_b: 's2',
    checkpoint_id_a: 'cp1',
    checkpoint_id_b: 'cp2',
  },
  {
    step_index: 1,
    step_a: 1,
    step_b: 1,
    node_name: 'node_2',
    subgraph_scope: '',
    status: 'modified',
    state_diff: modifiedDiff,
    duration_a_ms: 20,
    duration_b_ms: 25,
    duration_diff_ms: 5,
    span_id_a: 's3',
    span_id_b: 's4',
    checkpoint_id_a: 'cp3',
    checkpoint_id_b: 'cp4',
  },
  {
    step_index: 2,
    step_a: 2,
    step_b: null,
    node_name: 'node_3',
    subgraph_scope: '',
    status: 'only_a',
    state_diff: null,
    duration_a_ms: 15,
    duration_b_ms: null,
    duration_diff_ms: null,
    span_id_a: 's5',
    span_id_b: null,
    checkpoint_id_a: 'cp5',
    checkpoint_id_b: null,
  },
];

const allExpanded = expandAllSteps(mockSteps);
assert.equal(allExpanded.size, 3, 'expandAllSteps should expand all 3 steps');
assert.ok(allExpanded.has(0) && allExpanded.has(1) && allExpanded.has(2));

const allCollapsed = collapseAllSteps();
assert.equal(allCollapsed.size, 0, 'collapseAllSteps should return empty set');

console.log('✅ Passed Test 7\n');

// ---------------------------------------------------------------------------
// 8. End-to-End RunDiff Model Shape Validation
// ---------------------------------------------------------------------------
console.log('Test 8: RunDiff model structure validation');

const sampleRunDiff: RunDiff = {
  run_a_id: 'run-alpha',
  run_b_id: 'run-beta',
  is_identical: false,
  aligned_steps: mockSteps,
  first_diverging_edge: synthesizedEdge,
  summary: {
    total_steps_a: 3,
    total_steps_b: 2,
    aligned_steps_count: 3,
    identical_steps_count: 1,
    modified_steps_count: 1,
    only_a_steps_count: 1,
    only_b_steps_count: 0,
    has_state_divergence: true,
    has_structural_divergence: true,
  },
};

assert.equal(sampleRunDiff.run_a_id, 'run-alpha');
assert.equal(sampleRunDiff.run_b_id, 'run-beta');
assert.equal(sampleRunDiff.is_identical, false);
assert.equal(sampleRunDiff.summary.has_structural_divergence, true);
assert.equal(sampleRunDiff.aligned_steps.length, 3);
assert.equal(sampleRunDiff.first_diverging_edge?.source_node, 'decide_next_step');

console.log('✅ Passed Test 8\n');

console.log('🎉 All Run Diff View unit tests passed successfully!\n');
