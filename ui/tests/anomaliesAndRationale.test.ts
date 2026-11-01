import assert from 'node:assert/strict';
import { Span } from '../src/types/span';
import {
  AnomalyFlag,
  DecisionRationale,
  extractRationaleFromSpan,
  getAnomaliesForSpan,
  getAnomaliesForNode,
  getHighestSeverity,
  formatFlagTypeLabel,
  formatMetricDetail,
  getSpanNodeNames,
} from '../src/types/anomalies';
import { useAnomalyStore } from '../src/state/anomalyStore';

console.log('🧪 Starting Decision Rationale & Anomaly Flags Unit Tests (v0.4.4)...\n');

// ---------------------------------------------------------------------------
// 1. Extraction and Formatting of Decision Rationale
// ---------------------------------------------------------------------------
console.log('Test 1: Extraction and formatting of decision rationale');

const sampleDecisionSpan: Span = {
  trace_id: 'tr_100',
  span_id: 'sp_100',
  parent_span_id: null,
  name: 'route_query',
  kind: 'INTERNAL',
  start_time: 1730480000000,
  end_time: 1730480000150,
  status: 'OK',
  status_message: null,
  run_id: 'run_abc',
  attributes: {
    'agentloupe.node.name': 'router_agent',
    'agentloupe.decision.reason': 'User requested financial report generation',
    'agentloupe.decision.selected_edge': 'financial_analyst',
    'agentloupe.decision.confidence': 0.96,
  },
};

const extracted = extractRationaleFromSpan(sampleDecisionSpan);
assert.notEqual(extracted, null);
assert.equal(extracted?.span_id, 'sp_100');
assert.equal(extracted?.run_id, 'run_abc');
assert.equal(extracted?.node_name, 'router_agent');
assert.equal(extracted?.selected_edge, 'financial_analyst');
assert.equal(extracted?.reason, 'User requested financial report generation');
assert.equal(extracted?.confidence, 0.96);

// Edge case: Span without decision rationale
const normalSpan: Span = {
  trace_id: 'tr_101',
  span_id: 'sp_101',
  parent_span_id: 'sp_100',
  name: 'fetch_data',
  kind: 'INTERNAL',
  start_time: 1730480000200,
  end_time: 1730480000300,
  status: 'OK',
  status_message: null,
  run_id: 'run_abc',
  attributes: {
    'agentloupe.node.name': 'fetch_data',
  },
};

assert.equal(extractRationaleFromSpan(normalSpan), null);
assert.equal(extractRationaleFromSpan(null), null);
assert.equal(extractRationaleFromSpan(undefined), null);

console.log('✅ Passed Test 1\n');

// ---------------------------------------------------------------------------
// 2. Anomaly Severity Badge Classification & Metric Detail Formatting
// ---------------------------------------------------------------------------
console.log('Test 2: Anomaly severity badge classification and metric detail formatting');

// Format flag type labels
assert.equal(formatFlagTypeLabel('spike_latency'), 'Latency Spike');
assert.equal(formatFlagTypeLabel('spike_cost'), 'Cost Spike');
assert.equal(formatFlagTypeLabel('spike_tokens'), 'Token Spike');
assert.equal(formatFlagTypeLabel('runaway_loop'), 'Runaway Loop');
assert.equal(formatFlagTypeLabel('custom_error_rate'), 'Custom Error Rate');

// Format metric details
const spikeLatencyFlag: AnomalyFlag = {
  id: 'flag_1',
  run_id: 'run_abc',
  span_id: 'sp_100',
  node_id: 'router_agent',
  flag_type: 'spike_latency',
  severity: 'warning',
  detail_text: 'Observed 1250 ms vs threshold 800 ms',
  metric_value: 1250,
  threshold_value: 800,
  created_at: 1730480000000,
};
assert.equal(formatMetricDetail(spikeLatencyFlag), 'Observed 1250 ms vs threshold 800 ms');

const fallbackLatencyFlag: AnomalyFlag = {
  ...spikeLatencyFlag,
  detail_text: '',
};
assert.ok(formatMetricDetail(fallbackLatencyFlag).includes('1250 ms'));
assert.ok(formatMetricDetail(fallbackLatencyFlag).includes('800 ms'));

const loopFlag: AnomalyFlag = {
  id: 'flag_loop_1',
  run_id: 'run_abc',
  span_id: null,
  node_id: 'search_node',
  flag_type: 'runaway_loop',
  severity: 'critical',
  detail_text: '',
  metric_value: 16,
  threshold_value: 15,
  created_at: 1730480000000,
};
assert.ok(formatMetricDetail(loopFlag).includes('16 times'));
assert.ok(formatMetricDetail(loopFlag).includes('15'));

// Highest severity computation
assert.equal(getHighestSeverity([spikeLatencyFlag]), 'warning');
assert.equal(getHighestSeverity([spikeLatencyFlag, loopFlag]), 'critical');
assert.equal(
  getHighestSeverity([
    { ...spikeLatencyFlag, severity: 'info' },
    { ...spikeLatencyFlag, severity: 'warning' },
  ]),
  'warning'
);
assert.equal(getHighestSeverity([]), null);

console.log('✅ Passed Test 2\n');

// ---------------------------------------------------------------------------
// 3. Node-Level and Span-Level Anomaly Grouping
// ---------------------------------------------------------------------------
console.log('Test 3: Node-level and span-level anomaly grouping');

const flagsCollection: AnomalyFlag[] = [
  {
    id: 'f1',
    run_id: 'run_abc',
    span_id: 'sp_100',
    node_id: 'router_agent',
    flag_type: 'spike_latency',
    severity: 'warning',
    detail_text: 'Latency spike on router',
    metric_value: 1200,
    threshold_value: 900,
    created_at: 1000,
  },
  {
    id: 'f2',
    run_id: 'run_abc',
    span_id: null,
    node_id: 'router_agent',
    flag_type: 'runaway_loop',
    severity: 'critical',
    detail_text: 'Loop on router_agent',
    metric_value: 15,
    threshold_value: 10,
    created_at: 1100,
  },
  {
    id: 'f3',
    run_id: 'run_diff',
    span_id: 'sp_diff',
    node_id: 'other_node',
    flag_type: 'spike_cost',
    severity: 'warning',
    detail_text: 'Cost spike in other run',
    metric_value: 0.15,
    threshold_value: 0.05,
    created_at: 1200,
  },
];

// Resolving node names for a span
const nodeNames = getSpanNodeNames(sampleDecisionSpan);
assert.ok(nodeNames.includes('router_agent'));
assert.ok(nodeNames.includes('route_query'));

// Grouping anomalies for span sp_100
const spanFlags = getAnomaliesForSpan(sampleDecisionSpan, flagsCollection);
assert.equal(spanFlags.length, 2);
assert.ok(spanFlags.some((f) => f.id === 'f1'));
assert.ok(spanFlags.some((f) => f.id === 'f2'));
assert.ok(!spanFlags.some((f) => f.id === 'f3')); // from different run/node

// Grouping anomalies for graph node
const nodeFlags = getAnomaliesForNode('node:router_agent', 'router_agent', flagsCollection);
assert.equal(nodeFlags.length, 2);
assert.ok(nodeFlags.some((f) => f.id === 'f1'));
assert.ok(nodeFlags.some((f) => f.id === 'f2'));

const unrelatedNodeFlags = getAnomaliesForNode('node:unrelated', 'unrelated', flagsCollection);
assert.equal(unrelatedNodeFlags.length, 0);

console.log('✅ Passed Test 3\n');

// ---------------------------------------------------------------------------
// 4. Quiet Baseline: Normal Spans Produce Zero Badges or Noise
// ---------------------------------------------------------------------------
console.log('Test 4: Quiet baseline verification (zero noise on clean runs)');

const cleanSpan: Span = {
  trace_id: 'tr_clean',
  span_id: 'sp_clean',
  parent_span_id: null,
  name: 'clean_tool',
  kind: 'INTERNAL',
  start_time: 1730480000000,
  end_time: 1730480000050,
  status: 'OK',
  status_message: null,
  run_id: 'run_clean',
  attributes: {
    'gen_ai.system': 'openai',
  },
};

// Check that normal spans extract zero rationale and zero anomalies
assert.equal(extractRationaleFromSpan(cleanSpan), null);
assert.deepEqual(getAnomaliesForSpan(cleanSpan, flagsCollection), []);
assert.deepEqual(getAnomaliesForNode('tool:clean_tool', 'clean_tool', flagsCollection), []);
assert.equal(getHighestSeverity([]), null);

console.log('✅ Passed Test 4\n');

// ---------------------------------------------------------------------------
// 5. Anomaly Store: Actions, Fetching, and Sync
// ---------------------------------------------------------------------------
console.log('Test 5: Anomaly store operations and reactivity');

const store = useAnomalyStore.getState();
store.clear();

assert.equal(store.anomalies.length, 0);
assert.equal(store.rationales.length, 0);
assert.equal(store.activeRunId, null);

// Add anomaly manually
store.addAnomaly(spikeLatencyFlag);
assert.equal(useAnomalyStore.getState().anomalies.length, 1);
assert.equal(useAnomalyStore.getState().anomalies[0].id, 'flag_1');

// Update existing anomaly in place
store.addAnomaly({ ...spikeLatencyFlag, severity: 'critical' });
assert.equal(useAnomalyStore.getState().anomalies.length, 1);
assert.equal(useAnomalyStore.getState().anomalies[0].severity, 'critical');

// Add rationale manually
const sampleRationale: DecisionRationale = {
  span_id: 'sp_100',
  run_id: 'run_abc',
  node_name: 'router_agent',
  selected_edge: 'financial_analyst',
  reason: 'Financial query',
  confidence: 0.99,
  created_at: 1000,
};
store.addRationale(sampleRationale);
assert.equal(useAnomalyStore.getState().rationales.length, 1);
assert.equal(useAnomalyStore.getState().rationales[0].selected_edge, 'financial_analyst');

// Sync from spans
const batchSpans: Span[] = [
  sampleDecisionSpan,
  cleanSpan,
  {
    ...sampleDecisionSpan,
    span_id: 'sp_200',
    attributes: {
      'agentloupe.decision.reason': 'Escalated to human supervisor',
      'agentloupe.decision.selected_edge': 'human_review',
    },
  },
];
store.syncFromSpans(batchSpans);
assert.equal(useAnomalyStore.getState().rationales.length, 2);
const humanRationale = useAnomalyStore.getState().rationales.find((r) => r.span_id === 'sp_200');
assert.notEqual(humanRationale, undefined);
assert.equal(humanRationale?.selected_edge, 'human_review');

// Mock fetch for fetchForRun and fetchSpanDetails
const originalFetch = globalThis.fetch;
try {
  globalThis.fetch = (async (url: string) => {
    if (url.includes('/api/runs/run_fetch/anomalies')) {
      return {
        ok: true,
        json: async () => [
          {
            id: 'flag_api_1',
            run_id: 'run_fetch',
            span_id: 'sp_fetch_1',
            node_id: 'worker',
            flag_type: 'spike_tokens',
            severity: 'warning',
            detail_text: 'Token count 4500 is 3.5σ above baseline',
            metric_value: 4500,
            threshold_value: 3000,
            created_at: 2000,
          },
        ],
      };
    }
    if (url.includes('/api/runs/run_fetch/rationales')) {
      return {
        ok: true,
        json: async () => [
          {
            span_id: 'sp_fetch_1',
            run_id: 'run_fetch',
            node_name: 'worker',
            selected_edge: 'finish',
            reason: 'Task finished successfully',
            confidence: 1.0,
            created_at: 2000,
          },
        ],
      };
    }
    if (url.includes('/api/spans/sp_detail_99/details')) {
      return {
        ok: true,
        json: async () => ({
          trace_id: 'tr_99',
          span_id: 'sp_detail_99',
          parent_span_id: null,
          name: 'complex_decision',
          kind: 'INTERNAL',
          start_time: 3000,
          end_time: 3500,
          status: 'OK',
          status_message: null,
          attributes: {},
          run_id: 'run_detail',
          rationale: {
            span_id: 'sp_detail_99',
            run_id: 'run_detail',
            node_name: 'complex_decision',
            selected_edge: 'branch_b',
            reason: 'Branch B chosen based on constraints',
            confidence: 0.88,
            created_at: 3000,
          },
          anomalies: [
            {
              id: 'flag_detail_1',
              run_id: 'run_detail',
              span_id: 'sp_detail_99',
              node_id: 'complex_decision',
              flag_type: 'spike_latency',
              severity: 'critical',
              detail_text: '500ms latency spike',
              metric_value: 500,
              threshold_value: 200,
              created_at: 3000,
            },
          ],
        }),
      };
    }
    return { ok: false, status: 404 };
  }) as any;

  // Test fetchForRun
  await store.fetchForRun('run_fetch');
  const fetchedState = useAnomalyStore.getState();
  assert.equal(fetchedState.activeRunId, 'run_fetch');
  assert.ok(fetchedState.anomalies.some((a) => a.id === 'flag_api_1'));
  assert.ok(fetchedState.rationales.some((r) => r.span_id === 'sp_fetch_1'));

  // Test fetchSpanDetails
  const details = await store.fetchSpanDetails('sp_detail_99');
  assert.notEqual(details, null);
  assert.equal(details?.rationale?.selected_edge, 'branch_b');
  assert.equal(details?.anomalies?.length, 1);

  const stateAfterDetail = useAnomalyStore.getState();
  assert.ok(stateAfterDetail.rationales.some((r) => r.span_id === 'sp_detail_99'));
  assert.ok(stateAfterDetail.anomalies.some((a) => a.id === 'flag_detail_1'));
} finally {
  globalThis.fetch = originalFetch;
}

store.clear();
assert.equal(useAnomalyStore.getState().anomalies.length, 0);
assert.equal(useAnomalyStore.getState().rationales.length, 0);

console.log('✅ Passed Test 5\n');

console.log('🎉 All 5 Decision Rationale & Anomaly Flags Unit Tests Passed Successfully!\n');
