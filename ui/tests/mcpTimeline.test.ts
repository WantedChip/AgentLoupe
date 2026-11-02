import assert from 'node:assert/strict';
import { Span } from '../src/types/span';
import {
  buildTimelineLayout,
  formatDuration,
  toMs,
} from '../src/components/timeline/useTimelineLayout';
import { getSpanCategory } from '../src/components/timeline/SpanBadge';

console.log('🧪 Starting MCP Timeline & Nesting Unit Tests (v0.5.2)...\n');

// -----------------------------------------------------------------------------
// Test 1: getSpanCategory classifies MCP client and server spans
// -----------------------------------------------------------------------------
console.log('Test 1: getSpanCategory classifies MCP client and server spans');

const baseTime = 1_700_000_000_000; // 1.7e12 ms

const mcpClientSpan: Span = {
  trace_id: 'trace_mcp_1',
  span_id: 'span_mcp_client',
  parent_span_id: 'span_node_1',
  name: 'mcp.tool_call',
  kind: 'CLIENT',
  start_time: baseTime + 100,
  end_time: baseTime + 350,
  status: 'OK',
  status_message: null,
  attributes: {
    'gen_ai.system': 'mcp',
    'gen_ai.operation.name': 'execute_tool',
    'gen_ai.tool.name': 'search_database',
    'agentloupe.mcp.tool_name': 'search_database',
    'agentloupe.mcp.server': 'db-server',
    'agentloupe.run_id': 'run_mcp_test',
  },
  run_id: 'run_mcp_test',
};

const clientCat = getSpanCategory(mcpClientSpan);
assert.equal(clientCat.category, 'mcp', 'Client span category should be mcp');
assert.equal(clientCat.label, 'MCP CALL', 'Client span label should be MCP CALL');
assert.equal(clientCat.badgeClass, 'badge-mcp');
assert.equal(clientCat.barBgClass, 'bar-mcp');

const mcpServerSpan: Span = {
  trace_id: 'trace_mcp_1',
  span_id: 'span_mcp_server',
  parent_span_id: 'span_mcp_client',
  name: 'mcp.tool_execution',
  kind: 'SERVER',
  start_time: baseTime + 150,
  end_time: baseTime + 300,
  status: 'OK',
  status_message: null,
  attributes: {
    'gen_ai.system': 'mcp',
    'gen_ai.operation.name': 'execute_tool',
    'gen_ai.tool.name': 'search_database',
    'agentloupe.mcp.tool_name': 'search_database',
    'agentloupe.mcp.server': 'db-server',
    'agentloupe.mcp.arguments': '{"query": "SELECT *"}',
    'agentloupe.mcp.result': '{"rows": 42}',
    'agentloupe.run_id': 'run_mcp_test',
  },
  run_id: 'run_mcp_test',
};

const serverCat = getSpanCategory(mcpServerSpan);
assert.equal(serverCat.category, 'mcp', 'Server span category should be mcp');
assert.equal(serverCat.label, 'MCP EXEC', 'Server span label should be MCP EXEC');
assert.equal(serverCat.badgeClass, 'badge-mcp');
assert.equal(serverCat.barBgClass, 'bar-mcp');

// Test attribute-driven fallback when span name is custom but gen_ai.system is mcp
const customMcpSpan: Span = {
  trace_id: 'trace_mcp_1',
  span_id: 'span_mcp_custom',
  parent_span_id: null,
  name: 'custom_mcp_action',
  kind: 'INTERNAL',
  start_time: baseTime,
  end_time: baseTime + 100,
  status: 'OK',
  status_message: null,
  attributes: {
    'agentloupe.mcp.tool_name': 'custom_tool',
    'agentloupe.mcp.server': 'custom_server',
  },
  run_id: 'run_mcp_test',
};
const customCat = getSpanCategory(customMcpSpan);
assert.equal(customCat.category, 'mcp');
assert.equal(customCat.label, 'MCP');

console.log('✅ Passed Test 1\n');

// -----------------------------------------------------------------------------
// Test 2: buildTimelineLayout nests 3-tier hierarchy (pipeline_node -> mcp.tool_call -> mcp.tool_execution)
// -----------------------------------------------------------------------------
console.log('Test 2: buildTimelineLayout nests 3-tier hierarchy (pipeline_node -> mcp.tool_call -> mcp.tool_execution)');

const nodeSpan: Span = {
  trace_id: 'trace_mcp_1',
  span_id: 'span_node_1',
  parent_span_id: null,
  name: 'research_node',
  kind: 'INTERNAL',
  start_time: baseTime,
  end_time: baseTime + 1000, // 1000 ms
  status: 'OK',
  status_message: null,
  attributes: {
    'agentloupe.node.name': 'research_node',
    'agentloupe.run_id': 'run_mcp_test',
  },
  run_id: 'run_mcp_test',
};

const layout3Tier = buildTimelineLayout([nodeSpan, mcpClientSpan, mcpServerSpan]);

assert.equal(layout3Tier.rows.length, 3, 'Should render exactly 3 rows');

const [row0, row1, row2] = layout3Tier.rows;

// Row 0: Pipeline Node (depth 0)
assert.equal(row0.span.span_id, 'span_node_1');
assert.equal(row0.depth, 0, 'Root node should be at depth 0');
assert.equal(row0.hasChildren, true);
assert.equal(row0.childCount, 2, 'Root node should count both client and server descendants');
assert.equal(row0.durationMs, 1000);

// Row 1: MCP Client Call (depth 1)
assert.equal(row1.span.span_id, 'span_mcp_client');
assert.equal(row1.depth, 1, 'Client call should be indented at depth 1 under pipeline node');
assert.equal(row1.hasChildren, true);
assert.equal(row1.childCount, 1, 'Client call should count 1 descendant (the server execution)');
assert.equal(row1.durationMs, 250);

// Row 2: MCP Server Execution (depth 2)
assert.equal(row2.span.span_id, 'span_mcp_server');
assert.equal(row2.depth, 2, 'Server execution should be indented at depth 2 under client call');
assert.equal(row2.hasChildren, false);
assert.equal(row2.childCount, 0);
assert.equal(row2.durationMs, 150, 'Server execution duration should reflect actual tool execution time (150ms)');

console.log('✅ Passed Test 2\n');

// -----------------------------------------------------------------------------
// Test 3: Multiple sibling MCP tool calls under the same pipeline node
// -----------------------------------------------------------------------------
console.log('Test 3: Multiple sibling MCP tool calls under the same pipeline node');

const mcpClientSpan2: Span = {
  trace_id: 'trace_mcp_1',
  span_id: 'span_mcp_client_2',
  parent_span_id: 'span_node_1',
  name: 'mcp.tool_call',
  kind: 'CLIENT',
  start_time: baseTime + 300,
  end_time: baseTime + 600,
  status: 'OK',
  status_message: null,
  attributes: {
    'gen_ai.system': 'mcp',
    'gen_ai.tool.name': 'summarize_data',
    'agentloupe.mcp.tool_name': 'summarize_data',
    'agentloupe.mcp.server': 'summary-server',
    'agentloupe.run_id': 'run_mcp_test',
  },
  run_id: 'run_mcp_test',
};

const mcpServerSpan2: Span = {
  trace_id: 'trace_mcp_1',
  span_id: 'span_mcp_server_2',
  parent_span_id: 'span_mcp_client_2',
  name: 'mcp.tool_execution',
  kind: 'SERVER',
  start_time: baseTime + 320,
  end_time: baseTime + 580,
  status: 'OK',
  status_message: null,
  attributes: {
    'gen_ai.system': 'mcp',
    'gen_ai.tool.name': 'summarize_data',
    'agentloupe.mcp.tool_name': 'summarize_data',
    'agentloupe.mcp.server': 'summary-server',
    'agentloupe.run_id': 'run_mcp_test',
  },
  run_id: 'run_mcp_test',
};

const layoutSiblings = buildTimelineLayout([
  nodeSpan,
  mcpClientSpan,
  mcpServerSpan,
  mcpClientSpan2,
  mcpServerSpan2,
]);

assert.equal(layoutSiblings.rows.length, 5, 'Should render 5 rows');
assert.equal(layoutSiblings.rows[0].span.span_id, 'span_node_1');
assert.equal(layoutSiblings.rows[0].childCount, 4, 'Root node should count 4 total descendants');

// Sibling 1
assert.equal(layoutSiblings.rows[1].span.span_id, 'span_mcp_client');
assert.equal(layoutSiblings.rows[1].depth, 1);
assert.equal(layoutSiblings.rows[2].span.span_id, 'span_mcp_server');
assert.equal(layoutSiblings.rows[2].depth, 2);

// Sibling 2
assert.equal(layoutSiblings.rows[3].span.span_id, 'span_mcp_client_2');
assert.equal(layoutSiblings.rows[3].depth, 1);
assert.equal(layoutSiblings.rows[4].span.span_id, 'span_mcp_server_2');
assert.equal(layoutSiblings.rows[4].depth, 2);

console.log('✅ Passed Test 3\n');

// -----------------------------------------------------------------------------
// Test 4: Expand and collapse toggles on MCP spans
// -----------------------------------------------------------------------------
console.log('Test 4: Expand and collapse toggles on MCP spans');

// Collapse client span 1
const collapsedClient1 = new Set(['span_mcp_client']);
const layoutCollapsedClient = buildTimelineLayout(
  [nodeSpan, mcpClientSpan, mcpServerSpan, mcpClientSpan2, mcpServerSpan2],
  { collapsedIds: collapsedClient1 }
);

// mcpServerSpan (depth 2 under client 1) should be hidden
assert.equal(layoutCollapsedClient.rows.length, 4);
const rowIds = layoutCollapsedClient.rows.map((r) => r.span.span_id);
assert.deepEqual(rowIds, [
  'span_node_1',
  'span_mcp_client',
  'span_mcp_client_2',
  'span_mcp_server_2',
]);
assert.equal(layoutCollapsedClient.rows[1].isExpanded, false);
assert.equal(layoutCollapsedClient.rows[1].childCount, 1);

// Collapse root node span
const collapsedRoot = new Set(['span_node_1']);
const layoutCollapsedRoot = buildTimelineLayout(
  [nodeSpan, mcpClientSpan, mcpServerSpan, mcpClientSpan2, mcpServerSpan2],
  { collapsedIds: collapsedRoot }
);

// All 4 descendants should be hidden
assert.equal(layoutCollapsedRoot.rows.length, 1);
assert.equal(layoutCollapsedRoot.rows[0].span.span_id, 'span_node_1');
assert.equal(layoutCollapsedRoot.rows[0].isExpanded, false);
assert.equal(layoutCollapsedRoot.rows[0].childCount, 4);

console.log('✅ Passed Test 4\n');

// -----------------------------------------------------------------------------
// Test 5: Bar placement and proportional widths
// -----------------------------------------------------------------------------
console.log('Test 5: Bar placement and proportional widths');

assert.ok(layout3Tier.totalDurationMs >= 1000, 'Total timeline duration should span at least 1000ms');
assert.equal(row0.leftPercent, 0, 'Root node starts at timeline beginning');
assert.ok(row1.leftPercent >= 0, 'Client call starts at offset >= 0');
assert.ok(row2.leftPercent >= row1.leftPercent, 'Server execution starts after client call start');
assert.ok(row2.widthPercent <= row1.widthPercent, 'Server execution bar is bounded within client call');

console.log('✅ Passed Test 5\n');

console.log('🎉 All MCP Timeline & Nesting Unit Tests Passed Successfully!\n');
