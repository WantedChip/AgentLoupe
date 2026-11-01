/**
 * Static pricing lookup table and cost estimation engine for AgentLoupe.
 *
 * Covers top models across OpenAI, Anthropic, Google, and open-source APIs.
 * Decouples usage data (token counts) from dollar pricing rates.
 * Prices are stored in USD per 1,000,000 tokens (1M).
 */

export interface ModelPricing {
  provider: 'openai' | 'anthropic' | 'google' | 'other';
  displayName: string;
  inputPerMillionUsd: number;
  outputPerMillionUsd: number;
}

/**
 * Standard list pricing table per 1M tokens.
 * Rates as of Q1 2025.
 */
export const PRICING_TABLE: Record<string, ModelPricing> = {
  // --- OpenAI Models ---
  'gpt-4o': {
    provider: 'openai',
    displayName: 'GPT-4o',
    inputPerMillionUsd: 2.50,
    outputPerMillionUsd: 10.00,
  },
  'gpt-4o-mini': {
    provider: 'openai',
    displayName: 'GPT-4o mini',
    inputPerMillionUsd: 0.15,
    outputPerMillionUsd: 0.60,
  },
  'o1': {
    provider: 'openai',
    displayName: 'o1',
    inputPerMillionUsd: 15.00,
    outputPerMillionUsd: 60.00,
  },
  'o1-mini': {
    provider: 'openai',
    displayName: 'o1-mini',
    inputPerMillionUsd: 3.00,
    outputPerMillionUsd: 12.00,
  },
  'o3-mini': {
    provider: 'openai',
    displayName: 'o3-mini',
    inputPerMillionUsd: 1.10,
    outputPerMillionUsd: 4.40,
  },
  'gpt-4-turbo': {
    provider: 'openai',
    displayName: 'GPT-4 Turbo',
    inputPerMillionUsd: 10.00,
    outputPerMillionUsd: 30.00,
  },
  'gpt-4': {
    provider: 'openai',
    displayName: 'GPT-4',
    inputPerMillionUsd: 30.00,
    outputPerMillionUsd: 60.00,
  },
  'gpt-3.5-turbo': {
    provider: 'openai',
    displayName: 'GPT-3.5 Turbo',
    inputPerMillionUsd: 0.50,
    outputPerMillionUsd: 1.50,
  },

  // --- Anthropic Models ---
  'claude-3-5-sonnet': {
    provider: 'anthropic',
    displayName: 'Claude 3.5 Sonnet',
    inputPerMillionUsd: 3.00,
    outputPerMillionUsd: 15.00,
  },
  'claude-3-5-haiku': {
    provider: 'anthropic',
    displayName: 'Claude 3.5 Haiku',
    inputPerMillionUsd: 0.80,
    outputPerMillionUsd: 4.00,
  },
  'claude-3-opus': {
    provider: 'anthropic',
    displayName: 'Claude 3 Opus',
    inputPerMillionUsd: 15.00,
    outputPerMillionUsd: 75.00,
  },
  'claude-3-sonnet': {
    provider: 'anthropic',
    displayName: 'Claude 3 Sonnet',
    inputPerMillionUsd: 3.00,
    outputPerMillionUsd: 15.00,
  },
  'claude-3-haiku': {
    provider: 'anthropic',
    displayName: 'Claude 3 Haiku',
    inputPerMillionUsd: 0.25,
    outputPerMillionUsd: 1.25,
  },

  // --- Google Models ---
  'gemini-1.5-pro': {
    provider: 'google',
    displayName: 'Gemini 1.5 Pro',
    inputPerMillionUsd: 1.25,
    outputPerMillionUsd: 5.00,
  },
  'gemini-1.5-flash': {
    provider: 'google',
    displayName: 'Gemini 1.5 Flash',
    inputPerMillionUsd: 0.075,
    outputPerMillionUsd: 0.30,
  },
  'gemini-1.5-flash-8b': {
    provider: 'google',
    displayName: 'Gemini 1.5 Flash-8B',
    inputPerMillionUsd: 0.0375,
    outputPerMillionUsd: 0.15,
  },
  'gemini-2.0-flash': {
    provider: 'google',
    displayName: 'Gemini 2.0 Flash',
    inputPerMillionUsd: 0.10,
    outputPerMillionUsd: 0.40,
  },
  'gemini-2.0-flash-lite': {
    provider: 'google',
    displayName: 'Gemini 2.0 Flash-Lite',
    inputPerMillionUsd: 0.075,
    outputPerMillionUsd: 0.30,
  },
  'gemini-2.0-pro': {
    provider: 'google',
    displayName: 'Gemini 2.0 Pro',
    inputPerMillionUsd: 1.25,
    outputPerMillionUsd: 5.00,
  },

  // --- Open Source / Other Models ---
  'llama-3.3-70b': {
    provider: 'other',
    displayName: 'Llama 3.3 70B',
    inputPerMillionUsd: 0.59,
    outputPerMillionUsd: 0.79,
  },
  'llama-3.1-70b': {
    provider: 'other',
    displayName: 'Llama 3.1 70B',
    inputPerMillionUsd: 0.59,
    outputPerMillionUsd: 0.79,
  },
  'llama-3.1-8b': {
    provider: 'other',
    displayName: 'Llama 3.1 8B',
    inputPerMillionUsd: 0.05,
    outputPerMillionUsd: 0.08,
  },
  'deepseek-chat': {
    provider: 'other',
    displayName: 'DeepSeek V3',
    inputPerMillionUsd: 0.14,
    outputPerMillionUsd: 0.28,
  },
  'deepseek-reasoner': {
    provider: 'other',
    displayName: 'DeepSeek R1',
    inputPerMillionUsd: 0.55,
    outputPerMillionUsd: 2.19,
  },
};

/**
 * Common model name aliases mapped to canonical keys in PRICING_TABLE.
 */
const MODEL_ALIASES: Record<string, string> = {
  // Anthropic aliases
  'claude-3.5-sonnet': 'claude-3-5-sonnet',
  'claude-3.5-haiku': 'claude-3-5-haiku',
  'claude-3.0-opus': 'claude-3-opus',
  'claude-3.0-sonnet': 'claude-3-sonnet',
  'claude-3.0-haiku': 'claude-3-haiku',
  // OpenAI aliases
  'o1-preview': 'o1',
  'gpt4o': 'gpt-4o',
  'gpt4': 'gpt-4',
  'chatgpt-4o-latest': 'gpt-4o',
  // Google aliases
  'gemini-1.5-pro-latest': 'gemini-1.5-pro',
  'gemini-1.5-flash-latest': 'gemini-1.5-flash',
  'gemini-2.0-flash-exp': 'gemini-2.0-flash',
  // DeepSeek aliases
  'deepseek-v3': 'deepseek-chat',
  'deepseek-r1': 'deepseek-reasoner',
};

/**
 * Normalizes a raw model string by:
 * 1. Lowercasing and trimming
 * 2. Stripping provider prefixes (e.g. "anthropic/", "openai/", "models/", "azure:")
 * 3. Stripping date stamps (e.g. "-20241022", "-2024-08-06", "-0613", "-0125")
 * 4. Stripping version/experimental suffixes (e.g. "-001", "-002", "-exp", "-latest")
 * 5. Mapping known aliases to canonical pricing table keys
 */
export function normalizeModelName(rawModel: string): string {
  if (!rawModel || typeof rawModel !== 'string') {
    return 'unknown';
  }

  let model = rawModel.trim().toLowerCase();

  // Strip protocol / scheme prefixes if present (e.g., "azure:gpt-4o" -> "gpt-4o")
  if (model.includes(':')) {
    const parts = model.split(':');
    model = parts[parts.length - 1];
  }

  // Strip path/provider prefixes (e.g., "anthropic/claude-3-5-sonnet" -> "claude-3-5-sonnet", "models/gemini-1.5-flash" -> "gemini-1.5-flash")
  if (model.includes('/')) {
    const parts = model.split('/');
    model = parts[parts.length - 1];
  }

  // Check alias table first before regex stripping
  if (MODEL_ALIASES[model]) {
    return MODEL_ALIASES[model];
  }

  // Check direct pricing table match
  if (PRICING_TABLE[model]) {
    return model;
  }

  // Strip date stamps:
  // - YYYY-MM-DD (e.g. -2024-08-06, -2025-01-31)
  // - YYYYMMDD (e.g. -20241022, -20240229)
  // - MMDD (e.g. -0613, -1106, -0125, -0314)
  let stripped = model
    .replace(/-\d{4}-\d{2}-\d{2}$/, '')
    .replace(/-\d{8}$/, '')
    .replace(/-\d{4}$/, '')
    .replace(/-(preview|latest|exp)$/, '')
    .replace(/-\d{3}$/, ''); // Google snapshots like -001, -002

  // Check alias on stripped
  if (MODEL_ALIASES[stripped]) {
    return MODEL_ALIASES[stripped];
  }

  if (PRICING_TABLE[stripped]) {
    return stripped;
  }

  // Handle dot notation variations (e.g. claude-3.5-sonnet -> claude-3-5-sonnet)
  const dotToDash = stripped.replace(/\./g, '-');
  if (MODEL_ALIASES[dotToDash]) {
    return MODEL_ALIASES[dotToDash];
  }
  if (PRICING_TABLE[dotToDash]) {
    return dotToDash;
  }

  // Return the best-effort normalized string
  return stripped;
}

export interface CostEstimate {
  costUsd: number | null;
  isKnown: boolean;
  normalizedModel: string;
  pricing?: ModelPricing;
}

/**
 * Estimates dollar cost based on model name and token counts.
 * Returns { costUsd: null, isKnown: false } if the model is not found in the pricing table.
 */
export function estimateCost(
  rawModel: string,
  inputTokens: number,
  outputTokens: number
): CostEstimate {
  const normalizedModel = normalizeModelName(rawModel);
  const pricing = PRICING_TABLE[normalizedModel];

  if (!pricing) {
    return {
      costUsd: null,
      isKnown: false,
      normalizedModel,
    };
  }

  const safeInput = Math.max(0, inputTokens || 0);
  const safeOutput = Math.max(0, outputTokens || 0);

  const inCost = (safeInput / 1_000_000) * pricing.inputPerMillionUsd;
  const outCost = (safeOutput / 1_000_000) * pricing.outputPerMillionUsd;
  const costUsd = inCost + outCost;

  return {
    costUsd,
    isKnown: true,
    normalizedModel,
    pricing,
  };
}

/**
 * Formats a raw token number into a human-readable string.
 * Examples:
 * - 450 -> "450"
 * - 1,500 -> "1.5k"
 * - 14,200 -> "14.2k"
 * - 1,250,000 -> "1.25M"
 */
export function formatTokens(tokens: number): string {
  if (tokens === null || tokens === undefined || isNaN(tokens) || tokens <= 0) {
    return '0';
  }

  if (tokens >= 1_000_000) {
    const val = (tokens / 1_000_000).toFixed(2);
    return `${val.replace(/\.?0+$/, '')}M`;
  }

  if (tokens >= 1_000) {
    const val = (tokens / 1_000).toFixed(1);
    return `${val.replace(/\.0$/, '')}k`;
  }

  return tokens.toLocaleString();
}

/**
 * Formats an estimated dollar cost for UI presentation.
 * Returns formatted estimate with "~$" prefix by default, e.g. "~$0.041".
 */
export function formatCost(
  costUsd: number | null,
  options: { includeTilde?: boolean } = {}
): string {
  if (costUsd === null || costUsd === undefined) {
    return '—';
  }

  const prefix = options.includeTilde !== false ? '~$' : '$';

  if (costUsd === 0) {
    return `${prefix}0.00`;
  }

  if (costUsd < 0.0001) {
    return `${prefix}<0.0001`;
  }

  if (costUsd < 0.01) {
    // 4 decimals for tiny fractions
    return `${prefix}${costUsd.toFixed(4)}`;
  }

  if (costUsd < 1) {
    // 3 decimals for sub-dollar amounts, e.g. ~$0.041
    return `${prefix}${costUsd.toFixed(3)}`;
  }

  // 2 decimals for larger amounts, e.g. ~$4.25
  return `${prefix}${costUsd.toFixed(2)}`;
}
