import assert from 'node:assert/strict';
import { Span } from '../src/types/span';
import {
  deriveGraph,
  getNodeIdentity,
  toMs,
  DEFAULT_NODE_WIDTH,
  DEFAULT_NODE_HEIGHT,
} from '../src/components/graph/deriveGraph';

console.log('🧪 Starting Pipeline Graph & deriveGraph Unit Tests...\n');

const BASE_TIME_NS = 1_700_000_000_000_000_000;

// Helper to make test spans
function makeSpan(overrides: Partial<Span> & { span_id: string; name: string }): Span {
  return {
    trace_id: 'trace-1',
    parent_span_id: null,
    kind: 'INTERNAL',
    start_time: BASE_TIME_NS + 1000 * 1_000_000,
    end_time: BASE_TIME_NS + 1200 * 1_000_000,
    status: 'OK',
    status_message: null,
    attributes: {},
    run_id: 'run-1',
    ...overrides,
  };
}

// 1. Time conversion helper
console.log('Test 1: Time conversion helper');
assert.equal(toMs(1_700_000_000_000_000_000), 1_700_000_000_000); // Nanoseconds to ms
assert.equal(toMs(1_700_000_000_000), 1_700_000_000_000); // Already ms
console.log('✅ Passed Test 1\n');

// 2. Empty spans list returns empty graph
console.log('Test 2: Empty spans returns empty graph');
const emptyGraph = deriveGraph([]);
assert.equal(emptyGraph.nodes.length, 0);
assert.equal(emptyGraph.edges.length, 0);
console.log('✅ Passed Test 2\n');

// 3. Single span node creation & component identity
console.log('Test 3: Single span node creation & component identity');
const singleSpan = makeSpan({
  span_id: 's1',
  name: 'chat gpt-4o',
  attributes: {
    'gen_ai.operation.name': 'chat',
    'gen_ai.request.model': 'gpt-4o',
    'gen_ai.system': 'openai',
  },
});
const identity = getNodeIdentity(singleSpan);
assert.equal(identity.category, 'llm');
assert.equal(identity.model, 'gpt-4o');
assert.ok(identity.id.includes('gpt-4o'));

const singleGraph = deriveGraph([singleSpan]);
assert.equal(singleGraph.nodes.length, 1);
assert.equal(singleGraph.edges.length, 0);

const node = singleGraph.nodes[0];
assert.equal(node.id, identity.id);
assert.equal(node.data.label, 'chat gpt-4o');
assert.equal(node.data.callCount, 1);
assert.equal(node.data.latestSpanId, 's1');
assert.equal(node.data.isActive, false);
assert.equal(node.data.hasError, false);
assert.equal(node.data.totalDurationMs, 200); // 1200ms - 1000ms
assert.ok(typeof node.position.x === 'number');
assert.ok(typeof node.position.y === 'number');
console.log('✅ Passed Test 3\n');

// 4. Repeated call collapsing (ReAct loop prevention)
console.log('Test 4: Repeated call collapsing (ReAct loop prevention)');
const repeatedSpans: Span[] = [];
for (let i = 0; i < 14; i++) {
  repeatedSpans.push(
    makeSpan({
      span_id: `llm-${i}`,
      name: 'chat gpt-4o',
      start_time: BASE_TIME_NS + (1000 + i * 100) * 1_000_000,
      end_time: BASE_TIME_NS + (1050 + i * 100) * 1_000_000,
      attributes: {
        'gen_ai.operation.name': 'chat',
        'gen_ai.request.model': 'gpt-4o',
        'gen_ai.system': 'openai',
      },
    })
  );
}
const collapsedGraph = deriveGraph(repeatedSpans);
assert.equal(collapsedGraph.nodes.length, 1, 'Should collapse 14 identical calls into 1 node');
assert.equal(collapsedGraph.nodes[0].data.callCount, 14, 'callCount badge should be 14');
assert.equal(collapsedGraph.nodes[0].data.latestSpanId, 'llm-13');
assert.equal(collapsedGraph.nodes[0].data.totalDurationMs, 14 * 50);
assert.equal(collapsedGraph.nodes[0].data.avgDurationMs, 50);
console.log('✅ Passed Test 4\n');

// 5. Parent-Child Directed Edges & Hierarchical Ordering (Top-to-Bottom)
console.log('Test 5: Parent-Child Directed Edges & Hierarchical Ordering (TB)');
const chainSpans: Span[] = [
  makeSpan({
    span_id: 's_agent',
    parent_span_id: null,
    name: 'agent run: research_agent',
    attributes: { 'agentloupe.subgraph': true },
  }),
  makeSpan({
    span_id: 's_llm',
    parent_span_id: 's_agent',
    name: 'chat gpt-4o',
    attributes: {
      'gen_ai.operation.name': 'chat',
      'gen_ai.request.model': 'gpt-4o',
      'gen_ai.system': 'openai',
    },
  }),
  makeSpan({
    span_id: 's_tool',
    parent_span_id: 's_llm',
    name: 'tools.web_search',
    attributes: { 'gen_ai.operation.name': 'tool' },
  }),
];

const tbGraph = deriveGraph(chainSpans, { direction: 'TB' });
assert.equal(tbGraph.nodes.length, 3);
assert.equal(tbGraph.edges.length, 2);

const agentNode = tbGraph.nodes.find((n) => n.data.category === 'agent')!;
const llmNode = tbGraph.nodes.find((n) => n.data.category === 'llm')!;
const toolNode = tbGraph.nodes.find((n) => n.data.category === 'tool')!;

assert.ok(agentNode, 'Agent node exists');
assert.ok(llmNode, 'LLM node exists');
assert.ok(toolNode, 'Tool node exists');

// In Top-to-Bottom layout: y(Agent) < y(LLM) < y(Tool)
assert.ok(
  agentNode.position.y < llmNode.position.y,
  `Agent (y=${agentNode.position.y}) must be above LLM (y=${llmNode.position.y})`
);
assert.ok(
  llmNode.position.y < toolNode.position.y,
  `LLM (y=${llmNode.position.y}) must be above Tool (y=${toolNode.position.y})`
);

// Verify edges
const edge1 = tbGraph.edges.find((e) => e.source === agentNode.id && e.target === llmNode.id);
const edge2 = tbGraph.edges.find((e) => e.source === llmNode.id && e.target === toolNode.id);
assert.ok(edge1, 'Directed edge Agent -> LLM exists');
assert.ok(edge2, 'Directed edge LLM -> Tool exists');
assert.equal(edge1?.data?.callCount, 1);
assert.equal(edge2?.data?.callCount, 1);
console.log('✅ Passed Test 5\n');

// 6. Left-to-Right Layout (LR) Ordering
console.log('Test 6: Left-to-Right Layout (LR) Ordering');
const lrGraph = deriveGraph(chainSpans, { direction: 'LR' });
const agentNodeLR = lrGraph.nodes.find((n) => n.data.category === 'agent')!;
const llmNodeLR = lrGraph.nodes.find((n) => n.data.category === 'llm')!;
const toolNodeLR = lrGraph.nodes.find((n) => n.data.category === 'tool')!;

assert.ok(
  agentNodeLR.position.x < llmNodeLR.position.x,
  `Agent (x=${agentNodeLR.position.x}) must be to the left of LLM (x=${llmNodeLR.position.x})`
);
assert.ok(
  llmNodeLR.position.x < toolNodeLR.position.x,
  `LLM (x=${llmNodeLR.position.x}) must be to the left of Tool (x=${toolNodeLR.position.x})`
);
console.log('✅ Passed Test 6\n');

// 7. Full ReAct Loop with Repeated Tool Calls & Edge Call Counting
console.log('Test 7: Full ReAct Loop with Repeated Calls & Edge Aggregation');
const reactLoopSpans: Span[] = [
  // Root Agent
  makeSpan({ span_id: 'react_agent', parent_span_id: null, name: 'agent run: react_agent' }),
  // Iteration 1: Agent calls LLM, LLM calls search tool
  makeSpan({ span_id: 'llm_1', parent_span_id: 'react_agent', name: 'chat gpt-4o', attributes: { 'gen_ai.system': 'openai', 'gen_ai.request.model': 'gpt-4o' } }),
  makeSpan({ span_id: 'tool_1', parent_span_id: 'llm_1', name: 'tools.web_search' }),
  // Iteration 2: Agent calls LLM, LLM calls search tool again
  makeSpan({ span_id: 'llm_2', parent_span_id: 'react_agent', name: 'chat gpt-4o', attributes: { 'gen_ai.system': 'openai', 'gen_ai.request.model': 'gpt-4o' } }),
  makeSpan({ span_id: 'tool_2', parent_span_id: 'llm_2', name: 'tools.web_search' }),
  // Iteration 3: Agent calls LLM final response
  makeSpan({ span_id: 'llm_3', parent_span_id: 'react_agent', name: 'chat gpt-4o', attributes: { 'gen_ai.system': 'openai', 'gen_ai.request.model': 'gpt-4o' } }),
];

const reactGraph = deriveGraph(reactLoopSpans);
assert.equal(reactGraph.nodes.length, 3, 'Exactly 3 collapsed nodes: Agent, LLM, Tool');
assert.equal(reactGraph.edges.length, 2, 'Exactly 2 directed edges: Agent -> LLM, LLM -> Tool');

const llmNodeReact = reactGraph.nodes.find((n) => n.data.category === 'llm')!;
const toolNodeReact = reactGraph.nodes.find((n) => n.data.category === 'tool')!;
assert.equal(llmNodeReact.data.callCount, 3, 'LLM called 3 times');
assert.equal(toolNodeReact.data.callCount, 2, 'Tool called 2 times');

const agentToLlmEdge = reactGraph.edges.find((e) => e.target === llmNodeReact.id)!;
const llmToToolEdge = reactGraph.edges.find((e) => e.target === toolNodeReact.id)!;
assert.equal(agentToLlmEdge.data?.callCount, 3, 'Edge Agent->LLM traversed 3 times');
assert.equal(agentToLlmEdge.label, 'x3', 'Edge label shows x3');
assert.equal(llmToToolEdge.data?.callCount, 2, 'Edge LLM->Tool traversed 2 times');
assert.equal(llmToToolEdge.label, 'x2', 'Edge label shows x2');
console.log('✅ Passed Test 7\n');

// 8. In-Flight Execution Detection & Active Edge Animation
console.log('Test 8: In-Flight Execution Detection & Active Animation');
const inFlightSpans: Span[] = [
  makeSpan({ span_id: 'r_agent', parent_span_id: null, name: 'agent run: active_agent' }),
  makeSpan({
    span_id: 'r_llm_running',
    parent_span_id: 'r_agent',
    name: 'chat gpt-4o',
    end_time: null, // Still running!
    status: 'UNSET',
    attributes: { 'gen_ai.system': 'openai', 'gen_ai.request.model': 'gpt-4o' },
  }),
];

const inFlightGraph = deriveGraph(inFlightSpans);
const runningLlmNode = inFlightGraph.nodes.find((n) => n.data.category === 'llm')!;
assert.equal(runningLlmNode.data.isActive, true, 'Running node must have isActive: true');

const activeEdge = inFlightGraph.edges[0];
assert.equal(activeEdge.animated, true, 'Active edge must be animated');
assert.equal(activeEdge.data?.isActive, true);
console.log('✅ Passed Test 8\n');

// 9. Error Status Propagation
console.log('Test 9: Error Status Propagation');
const errorSpans: Span[] = [
  makeSpan({
    span_id: 'err_tool',
    name: 'tools.failing_api',
    status: 'ERROR',
    status_message: 'Connection timeout',
  }),
];
const errorGraph = deriveGraph(errorSpans);
assert.equal(errorGraph.nodes[0].data.hasError, true, 'Error span marks node hasError: true');
console.log('✅ Passed Test 9\n');

// 10. Multi-Branch Fan-Out Non-Overlapping Coordinates
console.log('Test 10: Multi-Branch Fan-Out Non-Overlapping Coordinates');
const fanOutSpans: Span[] = [
  makeSpan({ span_id: 'root', name: 'agent run: coordinator' }),
  makeSpan({
    span_id: 'worker_a',
    parent_span_id: 'root',
    name: 'worker_node_a',
    attributes: { 'agentloupe.node.name': 'worker_node_a' },
  }),
  makeSpan({
    span_id: 'worker_b',
    parent_span_id: 'root',
    name: 'worker_node_b',
    attributes: { 'agentloupe.node.name': 'worker_node_b' },
  }),
];

const fanOutGraph = deriveGraph(fanOutSpans, { direction: 'TB' });
assert.equal(fanOutGraph.nodes.length, 3);
assert.equal(fanOutGraph.edges.length, 2);

const nodeA = fanOutGraph.nodes.find((n) => n.data.label === 'worker_node_a')!;
const nodeB = fanOutGraph.nodes.find((n) => n.data.label === 'worker_node_b')!;

// Both children are on the same vertical level (same or similar y)
assert.equal(nodeA.position.y, nodeB.position.y, 'Parallel workers share same rank y');
// Non-overlapping: horizontal distance must be at least nodeWidth
const xDistance = Math.abs(nodeA.position.x - nodeB.position.x);
assert.ok(
  xDistance >= DEFAULT_NODE_WIDTH,
  `Workers must not overlap horizontally: distance is ${xDistance}px >= ${DEFAULT_NODE_WIDTH}px`
);
console.log('✅ Passed Test 10\n');

// 11. Orphan Span Handling (Missing Parent Reference)
console.log('Test 11: Orphan Span Handling (Missing Parent Reference)');
const orphanSpans: Span[] = [
  makeSpan({
    span_id: 'child_with_missing_parent',
    parent_span_id: 'non_existent_parent_id',
    name: 'tools.orphan_tool',
  }),
];

const orphanGraph = deriveGraph(orphanSpans);
assert.equal(orphanGraph.nodes.length, 1, 'Orphan node is retained');
assert.equal(orphanGraph.edges.length, 0, 'No edge created to missing parent');
assert.ok(typeof orphanGraph.nodes[0].position.x === 'number');
console.log('✅ Passed Test 11\n');

// 12. Custom Node Dimensions & Rank Separation
console.log('Test 12: Custom Node Dimensions & Rank Separation');
const customGraph = deriveGraph(chainSpans, {
  direction: 'TB',
  nodeWidth: 300,
  nodeHeight: 120,
  rankSeparation: 100,
});
assert.equal(customGraph.nodes.length, 3);
const customAgent = customGraph.nodes.find((n) => n.data.category === 'agent')!;
const customLlm = customGraph.nodes.find((n) => n.data.category === 'llm')!;
const rankGap = customLlm.position.y - customAgent.position.y;
assert.ok(
  rankGap >= 120 + 100,
  `Rank gap (${rankGap}) must accommodate custom height (120) + rankSeparation (100)`
);
console.log('✅ Passed Test 12\n');

console.log('🎉 All 12 deriveGraph & Pipeline Graph Unit Tests Passed Successfully!\n');
