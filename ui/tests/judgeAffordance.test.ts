import assert from 'node:assert/strict';
import { Span } from '../src/types/span';
import { findEvaluationForSpan } from '../src/types/judge';
import { useJudgeStore } from '../src/state/judgeStore';

console.log('🧪 Starting LLM-as-Judge UI Affordance Unit Tests (v0.9.4)...\n');

// ---------------------------------------------------------------------------
// 1. findEvaluationForSpan: Missing / Un-evaluated Spans
// ---------------------------------------------------------------------------
console.log('Test 1: findEvaluationForSpan returns null for spans without evaluations');

const targetSpan: Span = {
  trace_id: 'trace-101',
  span_id: 'span-target-1',
  parent_span_id: null,
  name: 'generate_summary',
  kind: 'INTERNAL',
  start_time: 1000,
  end_time: 2000,
  status: 'OK',
  status_message: null,
  attributes: { 'gen_ai.request.model': 'gpt-4o' },
  run_id: 'run-1',
};

const siblingSpan: Span = {
  trace_id: 'trace-101',
  span_id: 'span-sibling-2',
  parent_span_id: null,
  name: 'format_output',
  kind: 'INTERNAL',
  start_time: 2100,
  end_time: 2500,
  status: 'OK',
  status_message: null,
  attributes: {},
  run_id: 'run-1',
};

assert.equal(findEvaluationForSpan(targetSpan, [targetSpan, siblingSpan]), null);
assert.equal(findEvaluationForSpan(null, [targetSpan]), null);
console.log('✅ Passed Test 1\n');

// ---------------------------------------------------------------------------
// 2. findEvaluationForSpan: Linked Child Evaluation Span
// ---------------------------------------------------------------------------
console.log('Test 2: findEvaluationForSpan resolves linked child gen_ai.evaluation span');

const evalChildSpan: Span = {
  trace_id: 'trace-101',
  span_id: 'span-eval-child-3',
  parent_span_id: 'span-target-1', // Linked to target span!
  name: 'gen_ai.evaluation',
  kind: 'INTERNAL',
  start_time: 2050,
  end_time: 2300,
  status: 'OK',
  status_message: null,
  attributes: {
    'gen_ai.evaluation.score': 0.95,
    'gen_ai.evaluation.label': 'pass',
    'gen_ai.evaluation.rationale': 'The generated summary was comprehensive, accurate, and concise.',
    'gen_ai.evaluation.rubric': 'General Quality Rubric v1',
    'gen_ai.evaluation.model': 'gpt-4o-mini',
    'agentloupe.judge.name': 'openai',
  },
  run_id: 'run-1',
};

const evalData = findEvaluationForSpan(targetSpan, [targetSpan, siblingSpan, evalChildSpan]);
assert.ok(evalData !== null);
assert.equal(evalData.score, 0.95);
assert.equal(evalData.label, 'pass');
assert.equal(evalData.rationale, 'The generated summary was comprehensive, accurate, and concise.');
assert.equal(evalData.rubric, 'General Quality Rubric v1');
assert.equal(evalData.model, 'gpt-4o-mini');
assert.equal(evalData.judge_name, 'openai');
assert.equal(evalData.child_span_id, 'span-eval-child-3');
console.log('✅ Passed Test 2\n');

// ---------------------------------------------------------------------------
// 3. findEvaluationForSpan: Direct Evaluation Span Selection
// ---------------------------------------------------------------------------
console.log('Test 3: findEvaluationForSpan resolves when the span itself is an evaluation span');

const directEval = findEvaluationForSpan(evalChildSpan, [targetSpan, evalChildSpan]);
assert.ok(directEval !== null);
assert.equal(directEval.score, 0.95);
assert.equal(directEval.label, 'pass');
assert.equal(directEval.child_span_id, 'span-eval-child-3');
console.log('✅ Passed Test 3\n');

// ---------------------------------------------------------------------------
// 4. findEvaluationForSpan: Score Fallback Labels (pass >= 0.7 vs fail < 0.7)
// ---------------------------------------------------------------------------
console.log('Test 4: Score threshold label fallback');

const lowScoreChild: Span = {
  trace_id: 'trace-101',
  span_id: 'span-eval-low-4',
  parent_span_id: 'span-target-1',
  name: 'gen_ai.evaluation',
  kind: 'INTERNAL',
  start_time: 2050,
  end_time: 2300,
  status: 'OK',
  status_message: null,
  attributes: {
    'gen_ai.evaluation.score': 0.45,
    'gen_ai.evaluation.rationale': 'Output contained hallucinations and failed constraints.',
  },
  run_id: 'run-1',
};

const lowData = findEvaluationForSpan(targetSpan, [targetSpan, lowScoreChild]);
assert.ok(lowData !== null);
assert.equal(lowData.score, 0.45);
assert.equal(lowData.label, 'fail');
console.log('✅ Passed Test 4\n');

// ---------------------------------------------------------------------------
// 5. useJudgeStore: Initial State & Offline Guard
// ---------------------------------------------------------------------------
console.log('Test 5: useJudgeStore state and clearError');

const state = useJudgeStore.getState();
assert.equal(state.evaluatingSpanId, null);
assert.equal(state.error, null);

useJudgeStore.setState({ error: 'Some error' });
assert.equal(useJudgeStore.getState().error, 'Some error');
useJudgeStore.getState().clearError();
assert.equal(useJudgeStore.getState().error, null);
console.log('✅ Passed Test 5\n');

console.log('🎉 All 5 LLM-as-Judge UI Affordance Unit Tests Passed Successfully!\n');
