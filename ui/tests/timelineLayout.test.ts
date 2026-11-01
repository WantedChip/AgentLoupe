import assert from 'node:assert/strict';
import { Span } from '../src/types/span';
import {
  buildTimelineLayout,
  formatDuration,
  toMs,
} from '../src/components/timeline/useTimelineLayout';
import { getSpanCategory } from '../src/components/timeline/SpanBadge';

console.log('🧪 Starting Timeline View & Layout Unit Tests...\n');

// 1. Time conversion and duration formatting
console.log('Test 1: Time conversion and duration formatting');
assert.equal(toMs(1_700_000_000_000_000_000), 1_700_000_000_000); // Nanoseconds to ms
assert.equal(toMs(1_700_000_000_000), 1_700_000_000_000); // Milliseconds unchanged
assert.equal(formatDuration(0.4), '< 1 ms');
assert.equal(formatDuration(45), '45 ms');
assert.equal(formatDuration(1250), '1.25 s');
console.log('✅ Passed Test 1\n');

// 2. Span Semantic Badge Classification
console.log('Test 2: Span Semantic Badge Classification');
const llmSpan: Span = {
  trace_id: 't1',
  span_id: 's_llm',
  parent_span_id: null,
  name: 'chat gpt-4o',
  kind: 'CLIENT',
  start_time: 1000 * 1_000_000,
  end_time: 1500 * 1_000_000,
  status: 'OK',
  status_message: null,
  attributes: {
    'gen_ai.operation.name': 'chat',
    'gen_ai.request.model': 'gpt-4o',
    'gen_ai.system': 'openai',
  },
  run_id: 'r1',
};
const toolSpan: Span = {
  trace_id: 't1',
  span_id: 's_tool',
  parent_span_id: 's_llm',
  name: 'tools.web_search',
  kind: 'INTERNAL',
  start_time: 1100 * 1_000_000,
  end_time: 1400 * 1_000_000,
  status: 'OK',
  status_message: null,
  attributes: {
    'gen_ai.operation.name': 'tool',
  },
  run_id: 'r1',
};
const agentSpan: Span = {
  trace_id: 't1',
  span_id: 's_agent',
  parent_span_id: null,
  name: 'agent run: research_agent',
  kind: 'INTERNAL',
  start_time: 500 * 1_000_000,
  end_time: 2000 * 1_000_000,
  status: 'OK',
  status_message: null,
  attributes: {
    'agentloupe.subgraph': true,
  },
  run_id: 'r1',
};
const nodeSpan: Span = {
  trace_id: 't1',
  span_id: 's_node',
  parent_span_id: 's_agent',
  name: 'process_query',
  kind: 'INTERNAL',
  start_time: 600 * 1_000_000,
  end_time: 900 * 1_000_000,
  status: 'OK',
  status_message: null,
  attributes: {
    'agentloupe.node.name': 'process_query',
  },
  run_id: 'r1',
};
const eventSpan: Span = {
  trace_id: 't1',
  span_id: 's_event',
  parent_span_id: 's_node',
  name: 'first_chunk',
  kind: 'EVENT',
  start_time: 700 * 1_000_000,
  end_time: 700 * 1_000_000,
  status: 'OK',
  status_message: null,
  attributes: {},
  run_id: 'r1',
};

assert.equal(getSpanCategory(llmSpan).category, 'llm');
assert.equal(getSpanCategory(toolSpan).category, 'tool');
assert.equal(getSpanCategory(agentSpan).category, 'agent');
assert.equal(getSpanCategory(nodeSpan).category, 'chain');
assert.equal(getSpanCategory(eventSpan).category, 'event');
console.log('✅ Passed Test 2\n');

// 3. Tree Hierarchy & Depth Assignment
console.log('Test 3: Tree Hierarchy & Depth Assignment (Root -> Node -> LLM -> Tool)');
// Hierarchy:
// agent (root, depth 0)
//   └─ node (child of agent, depth 1)
//        └─ llm (child of node, depth 2)
//             └─ tool (child of llm, depth 3)
const deepSpans: Span[] = [
  { ...agentSpan, span_id: 'root', parent_span_id: null, start_time: 100 * 1e6, end_time: 1000 * 1e6 },
  { ...nodeSpan, span_id: 'child_node', parent_span_id: 'root', start_time: 200 * 1e6, end_time: 900 * 1e6 },
  { ...llmSpan, span_id: 'grandchild_llm', parent_span_id: 'child_node', start_time: 300 * 1e6, end_time: 800 * 1e6 },
  { ...toolSpan, span_id: 'great_grandchild_tool', parent_span_id: 'grandchild_llm', start_time: 400 * 1e6, end_time: 700 * 1e6 },
];

const layoutResult = buildTimelineLayout(deepSpans);
assert.equal(layoutResult.rows.length, 4);
assert.equal(layoutResult.rows[0].span.span_id, 'root');
assert.equal(layoutResult.rows[0].depth, 0);
assert.equal(layoutResult.rows[0].childCount, 3);

assert.equal(layoutResult.rows[1].span.span_id, 'child_node');
assert.equal(layoutResult.rows[1].depth, 1);
assert.equal(layoutResult.rows[1].childCount, 2);

assert.equal(layoutResult.rows[2].span.span_id, 'grandchild_llm');
assert.equal(layoutResult.rows[2].depth, 2);
assert.equal(layoutResult.rows[2].childCount, 1);

assert.equal(layoutResult.rows[3].span.span_id, 'great_grandchild_tool');
assert.equal(layoutResult.rows[3].depth, 3);
assert.equal(layoutResult.rows[3].childCount, 0);
console.log('✅ Passed Test 3\n');

// 4. Parallel Branches on Distinct Rows (No Bar Overlap)
console.log('Test 4: Parallel Branches on Distinct Rows');
const parallelSpans: Span[] = [
  { ...agentSpan, span_id: 'parent', parent_span_id: null, start_time: 100 * 1e6, end_time: 1000 * 1e6 },
  { ...toolSpan, span_id: 'tool_branch_1', parent_span_id: 'parent', name: 'search_a', start_time: 200 * 1e6, end_time: 600 * 1e6 },
  { ...toolSpan, span_id: 'tool_branch_2', parent_span_id: 'parent', name: 'search_b', start_time: 250 * 1e6, end_time: 700 * 1e6 },
];

const parallelLayout = buildTimelineLayout(parallelSpans);
assert.equal(parallelLayout.rows.length, 3);
assert.equal(parallelLayout.rows[0].span.span_id, 'parent');
assert.equal(parallelLayout.rows[1].span.span_id, 'tool_branch_1');
assert.equal(parallelLayout.rows[1].depth, 1);
assert.equal(parallelLayout.rows[2].span.span_id, 'tool_branch_2');
assert.equal(parallelLayout.rows[2].depth, 1);
// Each parallel tool is on a distinct row index
assert.notEqual(parallelLayout.rows[1].treeOrder, parallelLayout.rows[2].treeOrder);
console.log('✅ Passed Test 4\n');

// 5. Clean Orphan Span Handling
console.log('Test 5: Clean Orphan Span Handling (Missing parent renders at root)');
const orphanedSpans: Span[] = [
  { ...agentSpan, span_id: 's_normal_root', parent_span_id: null, start_time: 100 * 1e6, end_time: 500 * 1e6 },
  // This span points to parent "missing_parent_999" which does NOT exist
  { ...toolSpan, span_id: 's_orphan', parent_span_id: 'missing_parent_999', start_time: 200 * 1e6, end_time: 400 * 1e6 },
];

const orphanLayout = buildTimelineLayout(orphanedSpans);
assert.equal(orphanLayout.rows.length, 2);
const orphanRow = orphanLayout.rows.find((r) => r.span.span_id === 's_orphan');
assert.ok(orphanRow, 'Orphan span must be present in layout');
assert.equal(orphanRow.depth, 0, 'Orphan span must render at depth 0 root level');
assert.equal(orphanRow.isOrphan, true, 'Orphan flag must be set to true');
console.log('✅ Passed Test 5\n');

// 6. In-flight Span Detection
console.log('Test 6: In-Flight Span Detection (null end_time, UNSET status)');
const inFlightSpans: Span[] = [
  {
    ...llmSpan,
    span_id: 's_live_llm',
    parent_span_id: null,
    start_time: (Date.now() - 2000) * 1e6, // Started 2 seconds ago
    end_time: null, // Still running!
    status: 'UNSET',
  },
];

const liveLayout = buildTimelineLayout(inFlightSpans);
assert.equal(liveLayout.rows.length, 1);
assert.equal(liveLayout.rows[0].isInFlight, true, 'Span with null end_time must be flagged isInFlight');
assert.ok(liveLayout.rows[0].durationMs >= 1900, 'In flight duration must dynamically span to current time');
console.log('✅ Passed Test 6\n');

// 7. Auto-scaling Time Window & Minimum Bar Width
console.log('Test 7: Auto-scaling Time Window & Minimum Bar Width');
const wideTimeWindowSpans: Span[] = [
  // Span 1: 10 seconds duration
  { ...agentSpan, span_id: 'long_span', parent_span_id: null, start_time: 1000 * 1e6, end_time: 11000 * 1e6 },
  // Span 2: 1 ms duration inside the 10 second window
  { ...toolSpan, span_id: 'tiny_span', parent_span_id: null, start_time: 2000 * 1e6, end_time: 2001 * 1e6 },
];

const scaleLayout = buildTimelineLayout(wideTimeWindowSpans);
assert.equal(scaleLayout.rows.length, 2);
const tinyRow = scaleLayout.rows.find((r) => r.span.span_id === 'tiny_span')!;
assert.ok(tinyRow.widthPercent >= 0.6, `Tiny span widthPercent (${tinyRow.widthPercent}%) must satisfy minimum bar width (>= 0.6%)`);
assert.equal(scaleLayout.timeTicks.length, 5);
assert.equal(scaleLayout.timeTicks[0].percent, 0);
assert.equal(scaleLayout.timeTicks[4].percent, 100);
console.log('✅ Passed Test 7\n');

// 8. Collapse / Expand Descendants
console.log('Test 8: Collapse / Expand Descendants');
const collapseOptions = {
  collapsedIds: new Set(['root']),
};
const collapsedLayout = buildTimelineLayout(deepSpans, collapseOptions);
assert.equal(collapsedLayout.rows.length, 1, 'Only root should be rendered when root is collapsed');
assert.equal(collapsedLayout.rows[0].isExpanded, false);
assert.equal(collapsedLayout.rows[0].childCount, 3);
console.log('✅ Passed Test 8\n');

console.log('🎉 All 8 Timeline Layout & View Unit Tests Passed Successfully!\n');
