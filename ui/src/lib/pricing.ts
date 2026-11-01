/**
 * Static pricing lookup table and cost estimation engine for AgentLoupe.
 *
 * Covers top models across OpenAI, Anthropic, Google, Meta, DeepSeek,
 * Mistral, Qwen, xAI, Amazon Nova, Microsoft Phi, Cohere, and Perplexity.
 * Decouples usage data (token counts) from dollar pricing rates.
 * Prices are stored in USD per 1,000,000 tokens (1M).
 */

export type ModelProvider =
  | 'openai'
  | 'anthropic'
  | 'google'
  | 'meta'
  | 'mistral'
  | 'deepseek'
  | 'qwen'
  | 'xai'
  | 'amazon'
  | 'microsoft'
  | 'cohere'
  | 'perplexity'
  | 'other';

export interface ModelPricing {
  provider: ModelProvider;
  displayName: string;
  inputPerMillionUsd: number;
  outputPerMillionUsd: number;
}

/**
 * Standard list pricing table per 1M tokens.
 * Rates as of 2025/2026 across major frontier, reasoning, and open-source models.
 */
export const PRICING_TABLE: Record<string, ModelPricing> = {
  // =========================================================================
  // OpenAI Models
  // =========================================================================
  'gpt-4.5': {
    provider: 'openai',
    displayName: 'GPT-4.5',
    inputPerMillionUsd: 75.00,
    outputPerMillionUsd: 150.00,
  },
  'o3': {
    provider: 'openai',
    displayName: 'o3',
    inputPerMillionUsd: 2.00,
    outputPerMillionUsd: 8.00,
  },
  'o3-pro': {
    provider: 'openai',
    displayName: 'o3-pro',
    inputPerMillionUsd: 20.00,
    outputPerMillionUsd: 80.00,
  },
  'o3-mini': {
    provider: 'openai',
    displayName: 'o3-mini',
    inputPerMillionUsd: 1.10,
    outputPerMillionUsd: 4.40,
  },
  'o4-mini': {
    provider: 'openai',
    displayName: 'o4-mini',
    inputPerMillionUsd: 1.10,
    outputPerMillionUsd: 4.40,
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
  'chatgpt-4o-latest': {
    provider: 'openai',
    displayName: 'ChatGPT-4o Latest',
    inputPerMillionUsd: 5.00,
    outputPerMillionUsd: 15.00,
  },
  'gpt-4o-realtime-preview': {
    provider: 'openai',
    displayName: 'GPT-4o Realtime',
    inputPerMillionUsd: 5.00,
    outputPerMillionUsd: 20.00,
  },
  'gpt-4o-audio-preview': {
    provider: 'openai',
    displayName: 'GPT-4o Audio',
    inputPerMillionUsd: 2.50,
    outputPerMillionUsd: 10.00,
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

  // =========================================================================
  // Anthropic Models
  // =========================================================================
  'claude-3-7-sonnet': {
    provider: 'anthropic',
    displayName: 'Claude 3.7 Sonnet',
    inputPerMillionUsd: 3.00,
    outputPerMillionUsd: 15.00,
  },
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

  // =========================================================================
  // Google Models
  // =========================================================================
  'gemini-2.5-pro': {
    provider: 'google',
    displayName: 'Gemini 2.5 Pro',
    inputPerMillionUsd: 1.25,
    outputPerMillionUsd: 10.00,
  },
  'gemini-2.5-flash': {
    provider: 'google',
    displayName: 'Gemini 2.5 Flash',
    inputPerMillionUsd: 0.30,
    outputPerMillionUsd: 2.50,
  },
  'gemini-2.0-pro': {
    provider: 'google',
    displayName: 'Gemini 2.0 Pro',
    inputPerMillionUsd: 1.25,
    outputPerMillionUsd: 5.00,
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
  'gemini-2.0-flash-thinking-exp': {
    provider: 'google',
    displayName: 'Gemini 2.0 Flash Thinking',
    inputPerMillionUsd: 0.10,
    outputPerMillionUsd: 0.40,
  },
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

  // =========================================================================
  // DeepSeek Models
  // =========================================================================
  'deepseek-chat': {
    provider: 'deepseek',
    displayName: 'DeepSeek V3',
    inputPerMillionUsd: 0.14,
    outputPerMillionUsd: 0.28,
  },
  'deepseek-reasoner': {
    provider: 'deepseek',
    displayName: 'DeepSeek R1',
    inputPerMillionUsd: 0.55,
    outputPerMillionUsd: 2.19,
  },
  'deepseek-v3': {
    provider: 'deepseek',
    displayName: 'DeepSeek V3',
    inputPerMillionUsd: 0.14,
    outputPerMillionUsd: 0.28,
  },
  'deepseek-r1': {
    provider: 'deepseek',
    displayName: 'DeepSeek R1',
    inputPerMillionUsd: 0.55,
    outputPerMillionUsd: 2.19,
  },
  'deepseek-r1-distill-llama-70b': {
    provider: 'deepseek',
    displayName: 'DeepSeek R1 Distill Llama 70B',
    inputPerMillionUsd: 0.59,
    outputPerMillionUsd: 0.79,
  },
  'deepseek-r1-distill-qwen-32b': {
    provider: 'deepseek',
    displayName: 'DeepSeek R1 Distill Qwen 32B',
    inputPerMillionUsd: 0.30,
    outputPerMillionUsd: 0.60,
  },
  'deepseek-r1-distill-llama-8b': {
    provider: 'deepseek',
    displayName: 'DeepSeek R1 Distill Llama 8B',
    inputPerMillionUsd: 0.05,
    outputPerMillionUsd: 0.08,
  },

  // =========================================================================
  // Meta / Llama Models
  // =========================================================================
  'llama-3.3-70b': {
    provider: 'meta',
    displayName: 'Llama 3.3 70B',
    inputPerMillionUsd: 0.59,
    outputPerMillionUsd: 0.79,
  },
  'llama-3.2-90b': {
    provider: 'meta',
    displayName: 'Llama 3.2 90B Vision',
    inputPerMillionUsd: 0.80,
    outputPerMillionUsd: 0.80,
  },
  'llama-3.2-11b': {
    provider: 'meta',
    displayName: 'Llama 3.2 11B Vision',
    inputPerMillionUsd: 0.16,
    outputPerMillionUsd: 0.16,
  },
  'llama-3.2-3b': {
    provider: 'meta',
    displayName: 'Llama 3.2 3B',
    inputPerMillionUsd: 0.06,
    outputPerMillionUsd: 0.06,
  },
  'llama-3.2-1b': {
    provider: 'meta',
    displayName: 'Llama 3.2 1B',
    inputPerMillionUsd: 0.04,
    outputPerMillionUsd: 0.04,
  },
  'llama-3.1-405b': {
    provider: 'meta',
    displayName: 'Llama 3.1 405B',
    inputPerMillionUsd: 1.80,
    outputPerMillionUsd: 1.80,
  },
  'llama-3.1-70b': {
    provider: 'meta',
    displayName: 'Llama 3.1 70B',
    inputPerMillionUsd: 0.59,
    outputPerMillionUsd: 0.79,
  },
  'llama-3.1-8b': {
    provider: 'meta',
    displayName: 'Llama 3.1 8B',
    inputPerMillionUsd: 0.05,
    outputPerMillionUsd: 0.08,
  },
  'llama-3-70b': {
    provider: 'meta',
    displayName: 'Llama 3 70B',
    inputPerMillionUsd: 0.59,
    outputPerMillionUsd: 0.79,
  },
  'llama-3-8b': {
    provider: 'meta',
    displayName: 'Llama 3 8B',
    inputPerMillionUsd: 0.05,
    outputPerMillionUsd: 0.08,
  },

  // =========================================================================
  // Mistral AI Models
  // =========================================================================
  'mistral-large-4': {
    provider: 'mistral',
    displayName: 'Mistral Large 4',
    inputPerMillionUsd: 0.70,
    outputPerMillionUsd: 2.10,
  },
  'mistral-large-2411': {
    provider: 'mistral',
    displayName: 'Mistral Large 2411',
    inputPerMillionUsd: 0.50,
    outputPerMillionUsd: 1.50,
  },
  'mistral-large': {
    provider: 'mistral',
    displayName: 'Mistral Large',
    inputPerMillionUsd: 0.50,
    outputPerMillionUsd: 1.50,
  },
  'mistral-small': {
    provider: 'mistral',
    displayName: 'Mistral Small 3',
    inputPerMillionUsd: 0.15,
    outputPerMillionUsd: 0.60,
  },
  'mistral-saba': {
    provider: 'mistral',
    displayName: 'Mistral Saba',
    inputPerMillionUsd: 0.20,
    outputPerMillionUsd: 0.60,
  },
  'codestral': {
    provider: 'mistral',
    displayName: 'Codestral',
    inputPerMillionUsd: 0.30,
    outputPerMillionUsd: 0.90,
  },
  'codestral-2501': {
    provider: 'mistral',
    displayName: 'Codestral 2501',
    inputPerMillionUsd: 0.30,
    outputPerMillionUsd: 0.90,
  },
  'ministral-8b': {
    provider: 'mistral',
    displayName: 'Ministral 8B',
    inputPerMillionUsd: 0.15,
    outputPerMillionUsd: 0.15,
  },
  'ministral-3b': {
    provider: 'mistral',
    displayName: 'Ministral 3B',
    inputPerMillionUsd: 0.10,
    outputPerMillionUsd: 0.10,
  },
  'pixtral-large': {
    provider: 'mistral',
    displayName: 'Pixtral Large',
    inputPerMillionUsd: 0.70,
    outputPerMillionUsd: 2.10,
  },
  'pixtral-12b': {
    provider: 'mistral',
    displayName: 'Pixtral 12B',
    inputPerMillionUsd: 0.15,
    outputPerMillionUsd: 0.15,
  },

  // =========================================================================
  // Qwen Models (Alibaba Cloud)
  // =========================================================================
  'qwen-2.5-72b': {
    provider: 'qwen',
    displayName: 'Qwen 2.5 72B',
    inputPerMillionUsd: 0.36,
    outputPerMillionUsd: 0.40,
  },
  'qwen-2.5-32b': {
    provider: 'qwen',
    displayName: 'Qwen 2.5 32B',
    inputPerMillionUsd: 0.20,
    outputPerMillionUsd: 0.20,
  },
  'qwen-2.5-14b': {
    provider: 'qwen',
    displayName: 'Qwen 2.5 14B',
    inputPerMillionUsd: 0.10,
    outputPerMillionUsd: 0.10,
  },
  'qwen-2.5-7b': {
    provider: 'qwen',
    displayName: 'Qwen 2.5 7B',
    inputPerMillionUsd: 0.05,
    outputPerMillionUsd: 0.08,
  },
  'qwen-2.5-coder-32b': {
    provider: 'qwen',
    displayName: 'Qwen 2.5 Coder 32B',
    inputPerMillionUsd: 0.66,
    outputPerMillionUsd: 1.00,
  },
  'qwen-2.5-coder-7b': {
    provider: 'qwen',
    displayName: 'Qwen 2.5 Coder 7B',
    inputPerMillionUsd: 0.08,
    outputPerMillionUsd: 0.12,
  },
  'qwq-32b': {
    provider: 'qwen',
    displayName: 'QwQ 32B Reasoning',
    inputPerMillionUsd: 0.30,
    outputPerMillionUsd: 0.60,
  },

  // =========================================================================
  // xAI (Grok) Models
  // =========================================================================
  'grok-3': {
    provider: 'xai',
    displayName: 'Grok 3',
    inputPerMillionUsd: 3.00,
    outputPerMillionUsd: 15.00,
  },
  'grok-3-mini': {
    provider: 'xai',
    displayName: 'Grok 3 Mini',
    inputPerMillionUsd: 0.30,
    outputPerMillionUsd: 0.50,
  },
  'grok-2': {
    provider: 'xai',
    displayName: 'Grok 2',
    inputPerMillionUsd: 2.00,
    outputPerMillionUsd: 10.00,
  },
  'grok-2-vision': {
    provider: 'xai',
    displayName: 'Grok 2 Vision',
    inputPerMillionUsd: 2.00,
    outputPerMillionUsd: 10.00,
  },
  'grok-beta': {
    provider: 'xai',
    displayName: 'Grok Beta',
    inputPerMillionUsd: 5.00,
    outputPerMillionUsd: 15.00,
  },

  // =========================================================================
  // Amazon Nova Models
  // =========================================================================
  'amazon-nova-pro': {
    provider: 'amazon',
    displayName: 'Amazon Nova Pro',
    inputPerMillionUsd: 0.80,
    outputPerMillionUsd: 3.20,
  },
  'amazon-nova-lite': {
    provider: 'amazon',
    displayName: 'Amazon Nova Lite',
    inputPerMillionUsd: 0.06,
    outputPerMillionUsd: 0.24,
  },
  'amazon-nova-micro': {
    provider: 'amazon',
    displayName: 'Amazon Nova Micro',
    inputPerMillionUsd: 0.035,
    outputPerMillionUsd: 0.14,
  },

  // =========================================================================
  // Microsoft Phi Models
  // =========================================================================
  'phi-4': {
    provider: 'microsoft',
    displayName: 'Phi-4',
    inputPerMillionUsd: 0.125,
    outputPerMillionUsd: 0.50,
  },
  'phi-4-mini': {
    provider: 'microsoft',
    displayName: 'Phi-4 Mini',
    inputPerMillionUsd: 0.075,
    outputPerMillionUsd: 0.30,
  },
  'phi-4-multimodal': {
    provider: 'microsoft',
    displayName: 'Phi-4 Multimodal',
    inputPerMillionUsd: 0.08,
    outputPerMillionUsd: 0.32,
  },
  'phi-3.5-mini': {
    provider: 'microsoft',
    displayName: 'Phi-3.5 Mini',
    inputPerMillionUsd: 0.13,
    outputPerMillionUsd: 0.52,
  },
  'phi-3.5-moe': {
    provider: 'microsoft',
    displayName: 'Phi-3.5 MoE',
    inputPerMillionUsd: 0.16,
    outputPerMillionUsd: 0.64,
  },
  'phi-3.5-vision': {
    provider: 'microsoft',
    displayName: 'Phi-3.5 Vision',
    inputPerMillionUsd: 0.13,
    outputPerMillionUsd: 0.52,
  },

  // =========================================================================
  // Cohere Models
  // =========================================================================
  'command-r-plus': {
    provider: 'cohere',
    displayName: 'Command R+',
    inputPerMillionUsd: 2.50,
    outputPerMillionUsd: 10.00,
  },
  'command-r': {
    provider: 'cohere',
    displayName: 'Command R',
    inputPerMillionUsd: 0.15,
    outputPerMillionUsd: 0.60,
  },
  'command-r7b': {
    provider: 'cohere',
    displayName: 'Command R7B',
    inputPerMillionUsd: 0.0375,
    outputPerMillionUsd: 0.15,
  },

  // =========================================================================
  // Perplexity Models
  // =========================================================================
  'sonar-pro': {
    provider: 'perplexity',
    displayName: 'Sonar Pro',
    inputPerMillionUsd: 3.00,
    outputPerMillionUsd: 15.00,
  },
  'sonar-reasoning': {
    provider: 'perplexity',
    displayName: 'Sonar Reasoning',
    inputPerMillionUsd: 2.00,
    outputPerMillionUsd: 8.00,
  },
  'sonar': {
    provider: 'perplexity',
    displayName: 'Sonar',
    inputPerMillionUsd: 1.00,
    outputPerMillionUsd: 1.00,
  },
  'sonar-deep-research': {
    provider: 'perplexity',
    displayName: 'Sonar Deep Research',
    inputPerMillionUsd: 2.00,
    outputPerMillionUsd: 8.00,
  },
};

/**
 * Common model name aliases mapped to canonical keys in PRICING_TABLE.
 */
const MODEL_ALIASES: Record<string, string> = {
  // Anthropic aliases
  'claude-3.7-sonnet': 'claude-3-7-sonnet',
  'claude-3.5-sonnet': 'claude-3-5-sonnet',
  'claude-3.5-haiku': 'claude-3-5-haiku',
  'claude-3.0-opus': 'claude-3-opus',
  'claude-3.0-sonnet': 'claude-3-sonnet',
  'claude-3.0-haiku': 'claude-3-haiku',
  // OpenAI aliases
  'o1-preview': 'o1',
  'gpt-4.5-preview': 'gpt-4.5',
  'gpt-4-5': 'gpt-4.5',
  'gpt4o': 'gpt-4o',
  'gpt4': 'gpt-4',
  // Google aliases
  'gemini-2.5-pro-preview': 'gemini-2.5-pro',
  'gemini-2.5-flash-preview': 'gemini-2.5-flash',
  'gemini-2.0-flash-exp': 'gemini-2.0-flash',
  'gemini-2.0-pro-exp': 'gemini-2.0-pro',
  'gemini-1.5-pro-latest': 'gemini-1.5-pro',
  'gemini-1.5-flash-latest': 'gemini-1.5-flash',
  // Meta aliases
  'llama-3.3-70b-instruct': 'llama-3.3-70b',
  'llama-3.1-405b-instruct': 'llama-3.1-405b',
  'llama-3.1-70b-instruct': 'llama-3.1-70b',
  'llama-3.1-8b-instruct': 'llama-3.1-8b',
  'llama-3.2-90b-vision-instruct': 'llama-3.2-90b',
  'llama-3.2-11b-vision-instruct': 'llama-3.2-11b',
  'llama-3.2-3b-instruct': 'llama-3.2-3b',
  'llama-3.2-1b-instruct': 'llama-3.2-1b',
  // Qwen aliases
  'qwen-2.5-coder-32b-instruct': 'qwen-2.5-coder-32b',
  'qwen-2.5-coder-7b-instruct': 'qwen-2.5-coder-7b',
  'qwen-2.5-72b-instruct': 'qwen-2.5-72b',
  'qwen-2.5-32b-instruct': 'qwen-2.5-32b',
  'qwen-2.5-14b-instruct': 'qwen-2.5-14b',
  'qwen-2.5-7b-instruct': 'qwen-2.5-7b',
  // DeepSeek aliases
  'deepseek-v3': 'deepseek-chat',
  'deepseek-r1': 'deepseek-reasoner',
  // Amazon Nova aliases
  'nova-pro': 'amazon-nova-pro',
  'nova-lite': 'amazon-nova-lite',
  'nova-micro': 'amazon-nova-micro',
  // xAI aliases
  'grok-2-1212': 'grok-2',
  'grok-2-vision-1212': 'grok-2-vision',
  // Cohere aliases
  'command-r-plus-08-2024': 'command-r-plus',
  'command-r-08-2024': 'command-r',
  // Perplexity aliases
  'sonar-medium': 'sonar-pro',
  'sonar-small': 'sonar',
};

/**
 * Normalizes a raw model string by:
 * 1. Lowercasing and trimming
 * 2. Stripping AWS Bedrock revision suffixes (e.g. ":0", ":1")
 * 3. Stripping provider prefixes (e.g. "anthropic/", "openai/", "models/", "azure:")
 * 4. Stripping AWS Bedrock cloud namespace prefixes (e.g. "us.anthropic.", "meta.")
 * 5. Stripping date stamps (e.g. "-20250219", "-2024-08-06", "-0613", "-0125")
 * 6. Stripping version/experimental suffixes (e.g. "-001", "-002", "-exp", "-latest", "-instruct")
 * 7. Mapping known aliases to canonical pricing table keys
 */
export function normalizeModelName(rawModel: string): string {
  if (!rawModel || typeof rawModel !== 'string') {
    return 'unknown';
  }

  let model = rawModel.trim().toLowerCase();

  // Strip trailing Bedrock/tag revisions if present (e.g. ":0" in "anthropic.claude-3-5-sonnet:0")
  model = model.replace(/:\d+$/, '');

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

  // Strip AWS Bedrock cloud namespace prefixes (e.g. "us.anthropic.claude-3-5-sonnet" -> "claude-3-5-sonnet")
  model = model.replace(/^(?:(?:us|eu|apac)\.)?(?:anthropic|meta|amazon|mistral|cohere)\./, '');

  // Helper to test if a candidate resolves to a known pricing table key or alias
  const resolveCandidate = (cand: string): string | null => {
    if (MODEL_ALIASES[cand]) return MODEL_ALIASES[cand];
    if (PRICING_TABLE[cand]) return cand;
    const dashed = cand.replace(/\./g, '-');
    if (MODEL_ALIASES[dashed]) return MODEL_ALIASES[dashed];
    if (PRICING_TABLE[dashed]) return dashed;
    return null;
  };

  // 1. Direct match check
  const directMatch = resolveCandidate(model);
  if (directMatch) return directMatch;

  // 2. Standard stripped candidate (date stamps & snapshot suffixes)
  const standardStripped = model
    .replace(/-\d{4}-\d{2}-\d{2}$/, '')
    .replace(/-\d{8}$/, '')
    .replace(/-\d{4}$/, '')
    .replace(/-(preview|latest|exp)$/, '')
    .replace(/-\d{3}$/, '');
  const standardResolved = resolveCandidate(standardStripped);
  if (standardResolved) return standardResolved;

  // 3. Extended candidate stripping (version tags, instruction suffixes, Bedrock revisions)
  const extendedCandidate = standardStripped
    .replace(/-(?:instruct|it)$/, '')
    .replace(/-v\d+(?:\.\d+)?$/, '')
    .replace(/-\d{8}$/, '');
  const extendedResolved = resolveCandidate(extendedCandidate);
  if (extendedResolved) return extendedResolved;

  // Return standard stripped string for unknown models
  return standardStripped;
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
