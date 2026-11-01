import { create } from 'zustand';
import { Span } from '../types/span';
import { useSpanStore } from './spanStore';
import {
  estimateCost,
  normalizeModelName,
  PRICING_TABLE,
} from '../lib/pricing';

export interface ModelUsageStats {
  model: string;
  normalizedModel: string;
  displayName: string;
  provider: 'openai' | 'anthropic' | 'google' | 'other';
  calls: number;
  inputTokens: number;
  outputTokens: number;
  totalTokens: number;
  costUsd: number | null;
  isKnown: boolean;
}

export interface UsageTotals {
  totalInputTokens: number;
  totalOutputTokens: number;
  totalTokens: number;
  totalCostUsd: number;
  hasUnknownCost: boolean;
  totalCalls: number;
  perModelUsage: Record<string, ModelUsageStats>;
}

export interface UsageState extends UsageTotals {
  scopedRunId: string | null;
  setScopedRunId: (runId: string | null) => void;
  recompute: (spans?: Span[], runId?: string | null) => void;
  reset: () => void;
}

export function createInitialTotals(): UsageTotals {
  return {
    totalInputTokens: 0,
    totalOutputTokens: 0,
    totalTokens: 0,
    totalCostUsd: 0,
    hasUnknownCost: false,
    totalCalls: 0,
    perModelUsage: {},
  };
}

/**
 * Extracts numeric token counts and model name from an individual OTel span.
 * Handles standard GenAI attributes:
 * - gen_ai.usage.input_tokens / gen_ai.usage.prompt_tokens
 * - gen_ai.usage.output_tokens / gen_ai.usage.completion_tokens
 * - gen_ai.usage.total_tokens
 * - gen_ai.request.model / gen_ai.response.model / model
 */
export function extractSpanUsage(span: Span): {
  isLlmSpan: boolean;
  model: string;
  inputTokens: number;
  outputTokens: number;
  totalTokens: number;
} {
  const attrs = span.attributes || {};

  const rawIn =
    attrs['gen_ai.usage.input_tokens'] ??
    attrs['gen_ai.usage.prompt_tokens'] ??
    attrs['gen_ai.prompt.tokens'] ??
    attrs['llm.usage.prompt_tokens'];

  const rawOut =
    attrs['gen_ai.usage.output_tokens'] ??
    attrs['gen_ai.usage.completion_tokens'] ??
    attrs['gen_ai.completion.tokens'] ??
    attrs['llm.usage.completion_tokens'];

  const rawTot =
    attrs['gen_ai.usage.total_tokens'] ??
    attrs['llm.usage.total_tokens'];

  const isLlmOp =
    attrs['gen_ai.operation.name'] === 'chat' ||
    attrs['gen_ai.operation.name'] === 'completion' ||
    attrs['gen_ai.operation.name'] === 'generate_content' ||
    (typeof span.name === 'string' && /^(chat|completion)\b/i.test(span.name));

  const hasTokens =
    rawIn !== undefined || rawOut !== undefined || rawTot !== undefined;

  if (!hasTokens && !isLlmOp) {
    return {
      isLlmSpan: false,
      model: 'unknown',
      inputTokens: 0,
      outputTokens: 0,
      totalTokens: 0,
    };
  }

  const inputTokens = Math.max(
    0,
    typeof rawIn === 'number' ? rawIn : (parseInt(String(rawIn), 10) || 0)
  );
  const outputTokens = Math.max(
    0,
    typeof rawOut === 'number' ? rawOut : (parseInt(String(rawOut), 10) || 0)
  );

  let totalTokens = typeof rawTot === 'number'
    ? rawTot
    : (parseInt(String(rawTot), 10) || (inputTokens + outputTokens));

  if (totalTokens < inputTokens + outputTokens) {
    totalTokens = inputTokens + outputTokens;
  }

  const model =
    attrs['gen_ai.request.model'] ||
    attrs['gen_ai.response.model'] ||
    attrs['model'] ||
    (typeof span.name === 'string' ? span.name.match(/^(?:chat|completion)\s+(.+)$/i)?.[1] : null) ||
    attrs['gen_ai.system'] ||
    'unknown';

  return {
    isLlmSpan: true,
    model,
    inputTokens,
    outputTokens,
    totalTokens,
  };
}

/**
 * Pure incremental fold reducer. Folds a single span's token contribution into
 * existing UsageTotals.
 */
export function foldSpanUsage(prev: UsageTotals, span: Span): UsageTotals {
  const usage = extractSpanUsage(span);
  if (!usage.isLlmSpan) {
    return prev;
  }

  const normalized = normalizeModelName(usage.model);
  const pricing = PRICING_TABLE[normalized];
  const isKnown = !!pricing;
  const provider = pricing?.provider ?? (span.attributes?.['gen_ai.system'] as any) ?? 'other';
  const displayName = pricing?.displayName || usage.model;

  const existing = prev.perModelUsage[normalized];
  const updatedCalls = (existing?.calls || 0) + 1;
  const updatedIn = (existing?.inputTokens || 0) + usage.inputTokens;
  const updatedOut = (existing?.outputTokens || 0) + usage.outputTokens;
  const updatedTot = (existing?.totalTokens || 0) + usage.totalTokens;

  const costEst = estimateCost(normalized, updatedIn, updatedOut);

  const updatedPerModel: Record<string, ModelUsageStats> = {
    ...prev.perModelUsage,
    [normalized]: {
      model: usage.model,
      normalizedModel: normalized,
      displayName,
      provider,
      calls: updatedCalls,
      inputTokens: updatedIn,
      outputTokens: updatedOut,
      totalTokens: updatedTot,
      costUsd: costEst.costUsd,
      isKnown,
    },
  };

  // Re-aggregate totals across all models
  let totalInputTokens = 0;
  let totalOutputTokens = 0;
  let totalTokens = 0;
  let totalCostUsd = 0;
  let hasUnknownCost = false;
  let totalCalls = 0;

  for (const stats of Object.values(updatedPerModel)) {
    totalInputTokens += stats.inputTokens;
    totalOutputTokens += stats.outputTokens;
    totalTokens += stats.totalTokens;
    totalCalls += stats.calls;

    if (stats.isKnown && stats.costUsd !== null) {
      totalCostUsd += stats.costUsd;
    } else if (!stats.isKnown && (stats.totalTokens > 0 || stats.calls > 0)) {
      hasUnknownCost = true;
    }
  }

  return {
    totalInputTokens,
    totalOutputTokens,
    totalTokens,
    totalCostUsd,
    hasUnknownCost,
    totalCalls,
    perModelUsage: updatedPerModel,
  };
}

/**
 * Pure batch computation. Derives complete UsageTotals from an array of spans,
 * optionally filtered to a specific runId.
 */
export function computeUsageFromSpans(
  spans: Span[],
  scopedRunId?: string | null
): UsageTotals {
  if (!spans || spans.length === 0) {
    return createInitialTotals();
  }

  const filteredSpans =
    scopedRunId && scopedRunId !== 'all'
      ? spans.filter((s) => s.run_id === scopedRunId)
      : spans;

  return filteredSpans.reduce(foldSpanUsage, createInitialTotals());
}

export const useUsageStore = create<UsageState>((set, get) => ({
  ...createInitialTotals(),
  scopedRunId: null,

  setScopedRunId: (scopedRunId: string | null) => {
    set({ scopedRunId });
    const currentSpans = useSpanStore.getState().spans;
    const totals = computeUsageFromSpans(currentSpans, scopedRunId);
    set({ ...totals });
  },

  recompute: (spans?: Span[], runId?: string | null) => {
    const targetSpans = spans ?? useSpanStore.getState().spans;
    const targetRunId = runId !== undefined ? runId : get().scopedRunId;
    const totals = computeUsageFromSpans(targetSpans, targetRunId);
    set({ ...totals });
  },

  reset: () => {
    set({ ...createInitialTotals() });
  },
}));

// Synchronize usageStore live with spanStore
useSpanStore.subscribe((spanState) => {
  const currentScopedRunId = useUsageStore.getState().scopedRunId;
  const totals = computeUsageFromSpans(spanState.spans, currentScopedRunId);
  useUsageStore.setState({
    ...totals,
  });
});
