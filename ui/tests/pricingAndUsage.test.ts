import assert from 'node:assert/strict';
import { Span } from '../src/types/span';
import {
  PRICING_TABLE,
  normalizeModelName,
  estimateCost,
  formatTokens,
  formatCost,
} from '../src/lib/pricing';
import {
  extractSpanUsage,
  foldSpanUsage,
  computeUsageFromSpans,
  createInitialTotals,
  useUsageStore,
} from '../src/state/usageStore';
import { useSpanStore } from '../src/state/spanStore';

console.log('🧪 Starting Token & Cost Counter Unit Tests (v0.2.5)...\n');

// ---------------------------------------------------------------------------
// 1. Pricing Lookups & Table Coverage
// ---------------------------------------------------------------------------
console.log('Test 1: Static pricing lookups across OpenAI, Anthropic, Google');

// OpenAI
assert.ok(PRICING_TABLE['gpt-4o']);
assert.equal(PRICING_TABLE['gpt-4o'].provider, 'openai');
assert.equal(PRICING_TABLE['gpt-4o'].inputPerMillionUsd, 2.50);
assert.equal(PRICING_TABLE['gpt-4o'].outputPerMillionUsd, 10.00);

assert.ok(PRICING_TABLE['gpt-4.5']);
assert.equal(PRICING_TABLE['gpt-4.5'].provider, 'openai');
assert.equal(PRICING_TABLE['gpt-4.5'].inputPerMillionUsd, 75.00);
assert.equal(PRICING_TABLE['gpt-4.5'].outputPerMillionUsd, 150.00);

assert.ok(PRICING_TABLE['o3']);
assert.equal(PRICING_TABLE['o3'].provider, 'openai');
assert.equal(PRICING_TABLE['o3'].inputPerMillionUsd, 2.00);
assert.equal(PRICING_TABLE['o3'].outputPerMillionUsd, 8.00);

assert.ok(PRICING_TABLE['o3-pro']);
assert.equal(PRICING_TABLE['o3-pro'].inputPerMillionUsd, 20.00);

assert.ok(PRICING_TABLE['o4-mini']);
assert.equal(PRICING_TABLE['o4-mini'].inputPerMillionUsd, 1.10);

assert.ok(PRICING_TABLE['gpt-4o-mini']);
assert.equal(PRICING_TABLE['gpt-4o-mini'].inputPerMillionUsd, 0.15);
assert.equal(PRICING_TABLE['gpt-4o-mini'].outputPerMillionUsd, 0.60);

assert.ok(PRICING_TABLE['o1']);
assert.equal(PRICING_TABLE['o1'].inputPerMillionUsd, 15.00);
assert.equal(PRICING_TABLE['o1'].outputPerMillionUsd, 60.00);

assert.ok(PRICING_TABLE['o3-mini']);
assert.equal(PRICING_TABLE['o3-mini'].inputPerMillionUsd, 1.10);

// Anthropic
assert.ok(PRICING_TABLE['claude-3-7-sonnet']);
assert.equal(PRICING_TABLE['claude-3-7-sonnet'].provider, 'anthropic');
assert.equal(PRICING_TABLE['claude-3-7-sonnet'].inputPerMillionUsd, 3.00);
assert.equal(PRICING_TABLE['claude-3-7-sonnet'].outputPerMillionUsd, 15.00);

assert.ok(PRICING_TABLE['claude-3-5-sonnet']);
assert.equal(PRICING_TABLE['claude-3-5-sonnet'].provider, 'anthropic');
assert.equal(PRICING_TABLE['claude-3-5-sonnet'].inputPerMillionUsd, 3.00);
assert.equal(PRICING_TABLE['claude-3-5-sonnet'].outputPerMillionUsd, 15.00);

assert.ok(PRICING_TABLE['claude-3-5-haiku']);
assert.equal(PRICING_TABLE['claude-3-5-haiku'].inputPerMillionUsd, 0.80);
assert.equal(PRICING_TABLE['claude-3-5-haiku'].outputPerMillionUsd, 4.00);

assert.ok(PRICING_TABLE['claude-3-opus']);
assert.equal(PRICING_TABLE['claude-3-opus'].inputPerMillionUsd, 15.00);
assert.equal(PRICING_TABLE['claude-3-opus'].outputPerMillionUsd, 75.00);

// Google
assert.ok(PRICING_TABLE['gemini-2.5-pro']);
assert.equal(PRICING_TABLE['gemini-2.5-pro'].provider, 'google');
assert.equal(PRICING_TABLE['gemini-2.5-pro'].inputPerMillionUsd, 1.25);
assert.equal(PRICING_TABLE['gemini-2.5-pro'].outputPerMillionUsd, 10.00);

assert.ok(PRICING_TABLE['gemini-2.5-flash']);
assert.equal(PRICING_TABLE['gemini-2.5-flash'].inputPerMillionUsd, 0.30);
assert.equal(PRICING_TABLE['gemini-2.5-flash'].outputPerMillionUsd, 2.50);

assert.ok(PRICING_TABLE['gemini-1.5-pro']);
assert.equal(PRICING_TABLE['gemini-1.5-pro'].provider, 'google');
assert.equal(PRICING_TABLE['gemini-1.5-pro'].inputPerMillionUsd, 1.25);
assert.equal(PRICING_TABLE['gemini-1.5-pro'].outputPerMillionUsd, 5.00);

assert.ok(PRICING_TABLE['gemini-1.5-flash']);
assert.equal(PRICING_TABLE['gemini-1.5-flash'].inputPerMillionUsd, 0.075);
assert.equal(PRICING_TABLE['gemini-1.5-flash'].outputPerMillionUsd, 0.30);

assert.ok(PRICING_TABLE['gemini-2.0-flash']);
assert.equal(PRICING_TABLE['gemini-2.0-flash'].inputPerMillionUsd, 0.10);
assert.equal(PRICING_TABLE['gemini-2.0-flash'].outputPerMillionUsd, 0.40);

// DeepSeek & Open-Source
assert.ok(PRICING_TABLE['deepseek-chat']);
assert.equal(PRICING_TABLE['deepseek-chat'].provider, 'deepseek');
assert.equal(PRICING_TABLE['deepseek-reasoner'].provider, 'deepseek');
assert.equal(PRICING_TABLE['llama-3.3-70b'].provider, 'meta');
assert.equal(PRICING_TABLE['mistral-large-4'].provider, 'mistral');
assert.equal(PRICING_TABLE['qwen-2.5-coder-32b'].provider, 'qwen');
assert.equal(PRICING_TABLE['grok-3'].provider, 'xai');
assert.equal(PRICING_TABLE['amazon-nova-pro'].provider, 'amazon');
assert.equal(PRICING_TABLE['phi-4'].provider, 'microsoft');
assert.equal(PRICING_TABLE['command-r-plus'].provider, 'cohere');
assert.equal(PRICING_TABLE['sonar-pro'].provider, 'perplexity');

// Frontier & 2025/2026 Ecosystem Additions
assert.ok(PRICING_TABLE['gpt-6-astra']);
assert.equal(PRICING_TABLE['gpt-6-astra'].provider, 'openai');
assert.equal(PRICING_TABLE['gpt-6-astra'].inputPerMillionUsd, 10.00);
assert.equal(PRICING_TABLE['gpt-6-astra'].outputPerMillionUsd, 50.00);

assert.ok(PRICING_TABLE['gpt-6-1-sol']);
assert.equal(PRICING_TABLE['gpt-6-1-sol'].provider, 'openai');
assert.equal(PRICING_TABLE['gpt-6-1-sol'].inputPerMillionUsd, 2.00);
assert.equal(PRICING_TABLE['gpt-6-1-sol'].outputPerMillionUsd, 10.00);

assert.ok(PRICING_TABLE['claude-fable-5-1']);
assert.equal(PRICING_TABLE['claude-fable-5-1'].provider, 'anthropic');
assert.equal(PRICING_TABLE['claude-fable-5-1'].inputPerMillionUsd, 10.00);
assert.equal(PRICING_TABLE['claude-fable-5-1'].outputPerMillionUsd, 50.00);

assert.ok(PRICING_TABLE['claude-opus-5-5']);
assert.equal(PRICING_TABLE['claude-opus-5-5'].provider, 'anthropic');

assert.ok(PRICING_TABLE['gemini-4-argon']);
assert.equal(PRICING_TABLE['gemini-4-argon'].provider, 'google');

assert.ok(PRICING_TABLE['meta-muse-wonder']);
assert.equal(PRICING_TABLE['meta-muse-wonder'].provider, 'meta');

assert.ok(PRICING_TABLE['mimo-v2-6-pro']);
assert.equal(PRICING_TABLE['mimo-v2-6-pro'].provider, 'xiaomi');
assert.equal(PRICING_TABLE['mimo-v2-6-pro'].inputPerMillionUsd, 0.40);
assert.equal(PRICING_TABLE['mimo-v2-6-pro'].outputPerMillionUsd, 0.80);

assert.ok(PRICING_TABLE['minimax-01']);
assert.equal(PRICING_TABLE['minimax-01'].provider, 'minimax');

assert.ok(PRICING_TABLE['nvidia-llama-3-1-nemotron-70b']);
assert.equal(PRICING_TABLE['nvidia-llama-3-1-nemotron-70b'].provider, 'nvidia');

assert.ok(PRICING_TABLE['glm-5']);
assert.equal(PRICING_TABLE['glm-5'].provider, 'zhipu');

assert.ok(PRICING_TABLE['kimi-k3-1-pro']);
assert.equal(PRICING_TABLE['kimi-k3-1-pro'].provider, 'moonshot');

assert.ok(PRICING_TABLE['hermes-4-405b']);
assert.equal(PRICING_TABLE['hermes-4-405b'].provider, 'nous');

assert.ok(PRICING_TABLE['jamba-1-6-large']);
assert.equal(PRICING_TABLE['jamba-1-6-large'].provider, 'ai21');

console.log('✅ Passed Test 1\n');

// ---------------------------------------------------------------------------
// 2. Model Normalization
// ---------------------------------------------------------------------------
console.log('Test 2: Model name normalization');

// Provider prefix removal
assert.equal(normalizeModelName('anthropic/claude-3-5-sonnet-20241022'), 'claude-3-5-sonnet');
assert.equal(normalizeModelName('anthropic/claude-3-7-sonnet-20250219'), 'claude-3-7-sonnet');
assert.equal(normalizeModelName('openai/gpt-4o-2024-08-06'), 'gpt-4o');
assert.equal(normalizeModelName('openai/o3'), 'o3');
assert.equal(normalizeModelName('openai/gpt-4.5-preview'), 'gpt-4.5');
assert.equal(normalizeModelName('models/gemini-1.5-flash-002'), 'gemini-1.5-flash');
assert.equal(normalizeModelName('models/gemini-2.5-pro-preview'), 'gemini-2.5-pro');
assert.equal(normalizeModelName('meta-llama/llama-3.3-70b-instruct'), 'llama-3.3-70b');
assert.equal(normalizeModelName('mistralai/mistral-large-2411'), 'mistral-large-2411');
assert.equal(normalizeModelName('qwen/qwen-2.5-coder-32b-instruct'), 'qwen-2.5-coder-32b');
assert.equal(normalizeModelName('xai/grok-3'), 'grok-3');
assert.equal(normalizeModelName('amazon/nova-pro'), 'amazon-nova-pro');
assert.equal(normalizeModelName('azure:gpt-4-turbo'), 'gpt-4-turbo');
assert.equal(normalizeModelName('openrouter/anthropic/claude-3.5-haiku'), 'claude-3-5-haiku');
assert.equal(normalizeModelName('us.anthropic.claude-3-5-sonnet-20241022-v2:0'), 'claude-3-5-sonnet');

// Dot notation aliases
assert.equal(normalizeModelName('claude-3.7-sonnet'), 'claude-3-7-sonnet');
assert.equal(normalizeModelName('claude-3.5-sonnet'), 'claude-3-5-sonnet');
assert.equal(normalizeModelName('claude-3.5-haiku'), 'claude-3-5-haiku');
assert.equal(normalizeModelName('claude-opus-5.5'), 'claude-opus-5-5');

// 2025/2026 Ecosystem normalization & platform prefixes
assert.equal(normalizeModelName('openrouter/xiaomi/mimo-v2.6-pro:nitro'), 'mimo-v2-6-pro');
assert.equal(normalizeModelName('meta/muse-wonder'), 'meta-muse-wonder');
assert.equal(normalizeModelName('openai/gpt-6.1-sol'), 'gpt-6-1-sol');
assert.equal(normalizeModelName('minimax/minimax-01'), 'minimax-01');
assert.equal(normalizeModelName('z-ai/glm-5'), 'glm-5');
assert.equal(normalizeModelName('moonshot/kimi-k3.1-pro'), 'kimi-k3-1-pro');
assert.equal(normalizeModelName('gemini-4-argon-thinking'), 'gemini-4-argon');

// Date / snapshot / experimental suffixes
assert.equal(normalizeModelName('gpt-4o-mini-2024-07-18'), 'gpt-4o-mini');
assert.equal(normalizeModelName('o3-mini-2025-01-31'), 'o3-mini');
assert.equal(normalizeModelName('gemini-2.0-flash-exp'), 'gemini-2.0-flash');
assert.equal(normalizeModelName('gemini-1.5-pro-latest'), 'gemini-1.5-pro');
assert.equal(normalizeModelName('o1-preview'), 'o1');
assert.equal(normalizeModelName('deepseek-v3'), 'deepseek-chat');

// Safe handling of null/undefined/empty
assert.equal(normalizeModelName(''), 'unknown');
assert.equal(normalizeModelName(null as any), 'unknown');
assert.equal(normalizeModelName(undefined as any), 'unknown');

// Unknown model preservation
assert.equal(normalizeModelName('my-custom-mistral-7b'), 'my-custom-mistral-7b');

console.log('✅ Passed Test 2\n');

// ---------------------------------------------------------------------------
// 3. Cost Estimation & Unknown Model Fallback
// ---------------------------------------------------------------------------
console.log('Test 3: Cost estimation calculation and unknown model fallback');

// Known model: GPT-4o with 10,000 in, 5,000 out
// in: 10,000 / 1M * $2.50 = $0.025
// out: 5,000 / 1M * $10.00 = $0.050
// total: $0.075
const gpt4oEst = estimateCost('openai/gpt-4o-2024-08-06', 10_000, 5_000);
assert.equal(gpt4oEst.isKnown, true);
assert.equal(gpt4oEst.normalizedModel, 'gpt-4o');
assert.ok(gpt4oEst.costUsd !== null);
assert.ok(Math.abs(gpt4oEst.costUsd - 0.075) < 0.000001);

// Known model: Claude 3.5 Sonnet with 1,000 in, 2,000 out
// in: 1,000 / 1M * $3.00 = $0.003
// out: 2,000 / 1M * $15.00 = $0.030
// total: $0.033
const claudeEst = estimateCost('claude-3.5-sonnet', 1_000, 2_000);
assert.equal(claudeEst.isKnown, true);
assert.ok(claudeEst.costUsd !== null);
assert.ok(Math.abs(claudeEst.costUsd - 0.033) < 0.000001);

// Known model: Claude 3.7 Sonnet (10,000 in, 5,000 out)
// in: 10,000 / 1M * $3.00 = $0.030
// out: 5,000 / 1M * $15.00 = $0.075
// total: $0.105
const claude37Est = estimateCost('anthropic/claude-3-7-sonnet-20250219', 10_000, 5_000);
assert.equal(claude37Est.isKnown, true);
assert.equal(claude37Est.normalizedModel, 'claude-3-7-sonnet');
assert.ok(claude37Est.costUsd !== null);
assert.ok(Math.abs(claude37Est.costUsd - 0.105) < 0.000001);

// Known model: OpenAI o3 (20,000 in, 5,000 out)
// in: 20,000 / 1M * $2.00 = $0.040
// out: 5,000 / 1M * $8.00 = $0.040
// total: $0.080
const o3Est = estimateCost('o3', 20_000, 5_000);
assert.equal(o3Est.isKnown, true);
assert.ok(o3Est.costUsd !== null);
assert.ok(Math.abs(o3Est.costUsd - 0.080) < 0.000001);

// Known model: DeepSeek R1 (100,000 in, 10,000 out)
// in: 100,000 / 1M * $0.55 = $0.055
// out: 10,000 / 1M * $2.19 = $0.0219
// total: $0.0769
const r1Est = estimateCost('deepseek-r1', 100_000, 10_000);
assert.equal(r1Est.isKnown, true);
assert.ok(r1Est.costUsd !== null);
assert.ok(Math.abs(r1Est.costUsd - 0.0769) < 0.000001);

// Known model: GPT-6 Astra (10,000 in, 5,000 out)
// in: 10,000 / 1M * $10.00 = $0.10
// out: 5,000 / 1M * $50.00 = $0.25
// total: $0.35
const gpt6AstraEst = estimateCost('openai/gpt-6-astra', 10_000, 5_000);
assert.equal(gpt6AstraEst.isKnown, true);
assert.equal(gpt6AstraEst.normalizedModel, 'gpt-6-astra');
assert.ok(gpt6AstraEst.costUsd !== null);
assert.ok(Math.abs(gpt6AstraEst.costUsd - 0.35) < 0.000001);

// Known model: Xiaomi MiMo-V2.6-Pro (100,000 in, 50,000 out)
// in: 100,000 / 1M * $0.40 = $0.04
// out: 50,000 / 1M * $0.80 = $0.04
// total: $0.08
const mimoEst = estimateCost('openrouter/xiaomi/mimo-v2.6-pro:nitro', 100_000, 50_000);
assert.equal(mimoEst.isKnown, true);
assert.equal(mimoEst.normalizedModel, 'mimo-v2-6-pro');
assert.ok(mimoEst.costUsd !== null);
assert.ok(Math.abs(mimoEst.costUsd - 0.08) < 0.000001);

// Unknown model fallback
const unknownEst = estimateCost('unlisted-model-v1', 5_000, 1_000);
assert.equal(unknownEst.isKnown, false);
assert.equal(unknownEst.costUsd, null);
assert.equal(unknownEst.normalizedModel, 'unlisted-model-v1');

console.log('✅ Passed Test 3\n');

// ---------------------------------------------------------------------------
// 4. Formatter Helpers: formatTokens and formatCost
// ---------------------------------------------------------------------------
console.log('Test 4: Formatter helpers');

// Token formatter
assert.equal(formatTokens(0), '0');
assert.equal(formatTokens(450), '450');
assert.equal(formatTokens(1_000), '1k');
assert.equal(formatTokens(1_500), '1.5k');
assert.equal(formatTokens(14_200), '14.2k');
assert.equal(formatTokens(100_000), '100k');
assert.equal(formatTokens(1_250_000), '1.25M');
assert.equal(formatTokens(-5), '0');
assert.equal(formatTokens(NaN), '0');

// Cost formatter
assert.equal(formatCost(null), '—');
assert.equal(formatCost(undefined as any), '—');
assert.equal(formatCost(0), '~$0.00');
assert.equal(formatCost(0, { includeTilde: false }), '$0.00');
assert.equal(formatCost(0.041), '~$0.041');
assert.equal(formatCost(0.0042), '~$0.0042');
assert.equal(formatCost(1.25), '~$1.25');
assert.equal(formatCost(14.5), '~$14.50');

console.log('✅ Passed Test 4\n');

// ---------------------------------------------------------------------------
// 5. Span Usage Extraction (OTel Semantic Conventions)
// ---------------------------------------------------------------------------
console.log('Test 5: Extract span usage attributes');

const standardSpan: Span = {
  trace_id: 't1',
  span_id: 's1',
  parent_span_id: null,
  name: 'chat gpt-4o',
  kind: 'CLIENT',
  start_time: 1000,
  end_time: 2000,
  status: 'OK',
  status_message: null,
  run_id: 'run-1',
  attributes: {
    'gen_ai.request.model': 'gpt-4o',
    'gen_ai.usage.input_tokens': 1200,
    'gen_ai.usage.output_tokens': 300,
    'gen_ai.usage.total_tokens': 1500,
  },
};

const extracted1 = extractSpanUsage(standardSpan);
assert.equal(extracted1.isLlmSpan, true);
assert.equal(extracted1.model, 'gpt-4o');
assert.equal(extracted1.inputTokens, 1200);
assert.equal(extracted1.outputTokens, 300);
assert.equal(extracted1.totalTokens, 1500);

// Alternative semantic names: prompt_tokens / completion_tokens
const altSpan: Span = {
  trace_id: 't1',
  span_id: 's2',
  parent_span_id: null,
  name: 'chat claude-3-5-sonnet',
  kind: 'CLIENT',
  start_time: 1000,
  end_time: 2000,
  status: 'OK',
  status_message: null,
  run_id: 'run-1',
  attributes: {
    'gen_ai.system': 'anthropic',
    'gen_ai.usage.prompt_tokens': '800', // string representation resilience
    'gen_ai.usage.completion_tokens': '200',
  },
};

const extracted2 = extractSpanUsage(altSpan);
assert.equal(extracted2.isLlmSpan, true);
assert.equal(extracted2.inputTokens, 800);
assert.equal(extracted2.outputTokens, 200);
assert.equal(extracted2.totalTokens, 1000);

// Non-LLM span (e.g. tool execution)
const toolSpan: Span = {
  trace_id: 't1',
  span_id: 's3',
  parent_span_id: null,
  name: 'execute_tool search_database',
  kind: 'INTERNAL',
  start_time: 1000,
  end_time: 2000,
  status: 'OK',
  status_message: null,
  run_id: 'run-1',
  attributes: {
    'agentloupe.node.name': 'search_node',
  },
};

const extracted3 = extractSpanUsage(toolSpan);
assert.equal(extracted3.isLlmSpan, false);
assert.equal(extracted3.totalTokens, 0);

console.log('✅ Passed Test 5\n');

// ---------------------------------------------------------------------------
// 6. Incremental Reducer Fold (foldSpanUsage)
// ---------------------------------------------------------------------------
console.log('Test 6: Incremental fold reducer');

let totals = createInitialTotals();
assert.equal(totals.totalTokens, 0);
assert.equal(totals.totalCostUsd, 0);
assert.equal(totals.totalCalls, 0);

// Fold first span (GPT-4o: 10,000 in, 5,000 out) -> cost $0.075
totals = foldSpanUsage(totals, {
  ...standardSpan,
  attributes: {
    'gen_ai.request.model': 'gpt-4o',
    'gen_ai.usage.input_tokens': 10_000,
    'gen_ai.usage.output_tokens': 5_000,
  },
});

assert.equal(totals.totalCalls, 1);
assert.equal(totals.totalInputTokens, 10_000);
assert.equal(totals.totalOutputTokens, 5_000);
assert.equal(totals.totalTokens, 15_000);
assert.ok(Math.abs(totals.totalCostUsd - 0.075) < 0.000001);
assert.equal(totals.hasUnknownCost, false);

// Fold second span with same model (GPT-4o: 2,000 in, 1,000 out) -> adds $0.015
totals = foldSpanUsage(totals, {
  ...standardSpan,
  span_id: 's1-b',
  attributes: {
    'gen_ai.request.model': 'gpt-4o',
    'gen_ai.usage.input_tokens': 2_000,
    'gen_ai.usage.output_tokens': 1_000,
  },
});

assert.equal(totals.totalCalls, 2);
assert.equal(totals.totalInputTokens, 12_000);
assert.equal(totals.totalOutputTokens, 6_000);
assert.equal(totals.totalTokens, 18_000);
assert.ok(Math.abs(totals.totalCostUsd - 0.090) < 0.000001);
assert.equal(totals.perModelUsage['gpt-4o'].calls, 2);

// Non-LLM span should not mutate totals
totals = foldSpanUsage(totals, toolSpan);
assert.equal(totals.totalCalls, 2);
assert.equal(totals.totalTokens, 18_000);

console.log('✅ Passed Test 6\n');

// ---------------------------------------------------------------------------
// 7. Unknown Model Resilience & Partial Cost Indication (+?)
// ---------------------------------------------------------------------------
console.log('Test 7: Unknown model resilience and (+?) flag');

// Fold an unpriced model (e.g. self-hosted llama)
totals = foldSpanUsage(totals, {
  ...standardSpan,
  span_id: 's-unknown',
  attributes: {
    'gen_ai.request.model': 'self-hosted-llama-v2',
    'gen_ai.usage.input_tokens': 5_000,
    'gen_ai.usage.output_tokens': 2_000,
  },
});

assert.equal(totals.totalCalls, 3);
assert.equal(totals.totalTokens, 25_000); // 18k + 7k
assert.equal(totals.hasUnknownCost, true); // Flagged as having unpriced models!
// Total cost still accumulates known models ($0.090) without NaN or crash
assert.ok(Math.abs(totals.totalCostUsd - 0.090) < 0.000001);

const unknownModelStats = totals.perModelUsage['self-hosted-llama-v2'];
assert.ok(unknownModelStats);
assert.equal(unknownModelStats.isKnown, false);
assert.equal(unknownModelStats.costUsd, null);
assert.equal(unknownModelStats.totalTokens, 7_000);

console.log('✅ Passed Test 7\n');

// ---------------------------------------------------------------------------
// 8. Run Scoping & Multi-Run Filtering
// ---------------------------------------------------------------------------
console.log('Test 8: Run scoping and multi-run filtering');

const multiRunSpans: Span[] = [
  // Run A: Gemini 1.5 Flash (100k in, 20k out)
  {
    trace_id: 't1',
    span_id: 'ra-1',
    parent_span_id: null,
    name: 'chat gemini-1.5-flash',
    kind: 'CLIENT',
    start_time: 1000,
    end_time: 2000,
    status: 'OK',
    status_message: null,
    run_id: 'run-alpha',
    attributes: {
      'gen_ai.request.model': 'gemini-1.5-flash',
      'gen_ai.usage.input_tokens': 100_000,
      'gen_ai.usage.output_tokens': 20_000,
    },
  },
  // Run B: Claude 3.5 Haiku (50k in, 10k out)
  {
    trace_id: 't2',
    span_id: 'rb-1',
    parent_span_id: null,
    name: 'chat claude-3-5-haiku',
    kind: 'CLIENT',
    start_time: 3000,
    end_time: 4000,
    status: 'OK',
    status_message: null,
    run_id: 'run-beta',
    attributes: {
      'gen_ai.request.model': 'claude-3-5-haiku',
      'gen_ai.usage.input_tokens': 50_000,
      'gen_ai.usage.output_tokens': 10_000,
    },
  },
];

// Scope to Run Alpha only
const runAlphaTotals = computeUsageFromSpans(multiRunSpans, 'run-alpha');
assert.equal(runAlphaTotals.totalCalls, 1);
assert.equal(runAlphaTotals.totalTokens, 120_000);
// Gemini 1.5 Flash: 100k * $0.075/1M + 20k * $0.30/1M = $0.0075 + $0.006 = $0.0135
assert.ok(Math.abs(runAlphaTotals.totalCostUsd - 0.0135) < 0.000001);
assert.equal(Object.keys(runAlphaTotals.perModelUsage).length, 1);
assert.ok(runAlphaTotals.perModelUsage['gemini-1.5-flash']);

// Scope to Run Beta only
const runBetaTotals = computeUsageFromSpans(multiRunSpans, 'run-beta');
assert.equal(runBetaTotals.totalCalls, 1);
assert.equal(runBetaTotals.totalTokens, 60_000);
// Claude 3.5 Haiku: 50k * $0.80/1M + 10k * $4.00/1M = $0.040 + $0.040 = $0.080
assert.ok(Math.abs(runBetaTotals.totalCostUsd - 0.080) < 0.000001);

// Scope across All Runs (scopedRunId: null or 'all')
const allRunsTotals = computeUsageFromSpans(multiRunSpans, null);
assert.equal(allRunsTotals.totalCalls, 2);
assert.equal(allRunsTotals.totalTokens, 180_000);
assert.ok(Math.abs(allRunsTotals.totalCostUsd - (0.0135 + 0.080)) < 0.000001);

console.log('✅ Passed Test 8\n');

// ---------------------------------------------------------------------------
// 9. Store Reactivity and SpanStore Synchronization
// ---------------------------------------------------------------------------
console.log('Test 9: Store reactivity and live synchronization with spanStore');

// Reset both stores
useSpanStore.getState().clearSpans();
useUsageStore.getState().reset();
useUsageStore.getState().setScopedRunId(null);

assert.equal(useUsageStore.getState().totalTokens, 0);
assert.equal(useUsageStore.getState().totalCostUsd, 0);

// Add a span to spanStore
useSpanStore.getState().addSpan({
  trace_id: 't-live',
  span_id: 's-live-1',
  parent_span_id: null,
  name: 'chat gpt-4o',
  kind: 'CLIENT',
  start_time: 1000,
  end_time: 2000,
  status: 'OK',
  status_message: null,
  run_id: 'run-live',
  attributes: {
    'gen_ai.request.model': 'gpt-4o',
    'gen_ai.usage.input_tokens': 4_000,
    'gen_ai.usage.output_tokens': 1_000,
  },
});

// Verify usageStore reactively received the tokens
const liveState1 = useUsageStore.getState();
assert.equal(liveState1.totalCalls, 1);
assert.equal(liveState1.totalTokens, 5_000);
// 4k * $2.50/1M + 1k * $10.00/1M = $0.010 + $0.010 = $0.020
assert.ok(Math.abs(liveState1.totalCostUsd - 0.020) < 0.000001);

// Clear spans via spanStore
useSpanStore.getState().clearSpans();
const liveStateAfterClear = useUsageStore.getState();
assert.equal(liveStateAfterClear.totalTokens, 0);
assert.equal(liveStateAfterClear.totalCostUsd, 0);
assert.equal(liveStateAfterClear.totalCalls, 0);

console.log('✅ Passed Test 9\n');

console.log('🎉 All 9 Token & Cost Counter Unit Tests Passed Successfully!\n');
