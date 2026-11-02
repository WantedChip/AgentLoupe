/**
 * Static pricing lookup table and cost estimation engine for AgentLoupe.
 *
 * Covers frontier, reasoning, open-source, and cloud-hosted models across:
 * OpenAI, Anthropic, Google, Meta, Xiaomi (MiMo), MiniMax, DeepSeek,
 * Mistral, Qwen, xAI, NVIDIA, Zhipu AI (GLM), Moonshot AI (Kimi),
 * Nous Research, AI21 Labs, Cohere, Amazon Nova, Microsoft Phi,
 * 01.AI, Upstage, and Perplexity.
 *
 * Decouples usage data (token counts) from dollar pricing rates.
 * Prices are stored in USD per 1,000,000 tokens (1M).
 */

export type ModelProvider =
  | 'openai'
  | 'anthropic'
  | 'google'
  | 'meta'
  | 'xiaomi'
  | 'minimax'
  | 'mistral'
  | 'deepseek'
  | 'qwen'
  | 'xai'
  | 'nvidia'
  | 'zhipu'
  | 'moonshot'
  | 'nous'
  | 'ai21'
  | 'cohere'
  | 'amazon'
  | 'microsoft'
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
  // OpenAI Models (including Astra, Sol, Terra, Luna, o-series, GPT-5, GPT-4)
  // =========================================================================
  'gpt-6-astra': {
    provider: 'openai',
    displayName: 'GPT-6 Astra',
    inputPerMillionUsd: 10.00,
    outputPerMillionUsd: 50.00,
  },
  'gpt-6-1-sol': {
    provider: 'openai',
    displayName: 'GPT-6.1 Sol',
    inputPerMillionUsd: 2.00,
    outputPerMillionUsd: 10.00,
  },
  'gpt-6-sol': {
    provider: 'openai',
    displayName: 'GPT-6 Sol',
    inputPerMillionUsd: 2.00,
    outputPerMillionUsd: 10.00,
  },
  'gpt-6-1-terra': {
    provider: 'openai',
    displayName: 'GPT-6.1 Terra',
    inputPerMillionUsd: 1.00,
    outputPerMillionUsd: 5.00,
  },
  'gpt-6-luna': {
    provider: 'openai',
    displayName: 'GPT-6 Luna',
    inputPerMillionUsd: 0.10,
    outputPerMillionUsd: 0.50,
  },
  'gpt-5-6-sol': {
    provider: 'openai',
    displayName: 'GPT-5.6 Sol',
    inputPerMillionUsd: 4.00,
    outputPerMillionUsd: 20.00,
  },
  'gpt-5-6': {
    provider: 'openai',
    displayName: 'GPT-5.6',
    inputPerMillionUsd: 2.50,
    outputPerMillionUsd: 15.00,
  },
  'gpt-5-5': {
    provider: 'openai',
    displayName: 'GPT-5.5',
    inputPerMillionUsd: 2.50,
    outputPerMillionUsd: 15.00,
  },
  'gpt-5-codex': {
    provider: 'openai',
    displayName: 'GPT-5 Codex',
    inputPerMillionUsd: 2.00,
    outputPerMillionUsd: 10.00,
  },
  'gpt-5': {
    provider: 'openai',
    displayName: 'GPT-5',
    inputPerMillionUsd: 1.25,
    outputPerMillionUsd: 10.00,
  },
  'gpt-5-mini': {
    provider: 'openai',
    displayName: 'GPT-5 Mini',
    inputPerMillionUsd: 0.25,
    outputPerMillionUsd: 1.25,
  },
  'o3-pro': {
    provider: 'openai',
    displayName: 'o3-pro',
    inputPerMillionUsd: 20.00,
    outputPerMillionUsd: 80.00,
  },
  'o3': {
    provider: 'openai',
    displayName: 'o3',
    inputPerMillionUsd: 2.00,
    outputPerMillionUsd: 8.00,
  },
  'o4-mini': {
    provider: 'openai',
    displayName: 'o4-mini',
    inputPerMillionUsd: 1.10,
    outputPerMillionUsd: 4.40,
  },
  'o3-mini': {
    provider: 'openai',
    displayName: 'o3-mini',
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
    inputPerMillionUsd: 1.10,
    outputPerMillionUsd: 4.40,
  },
  'gpt-4.5': {
    provider: 'openai',
    displayName: 'GPT-4.5',
    inputPerMillionUsd: 75.00,
    outputPerMillionUsd: 150.00,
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
  // Anthropic Models (Claude 5.5, Fable, Mythos, 4.x, 3.x)
  // =========================================================================
  'claude-fable-5-1': {
    provider: 'anthropic',
    displayName: 'Claude Fable 5.1',
    inputPerMillionUsd: 10.00,
    outputPerMillionUsd: 50.00,
  },
  'claude-opus-5-5': {
    provider: 'anthropic',
    displayName: 'Claude Opus 5.5',
    inputPerMillionUsd: 4.00,
    outputPerMillionUsd: 20.00,
  },
  'claude-sonnet-5-5': {
    provider: 'anthropic',
    displayName: 'Claude Sonnet 5.5',
    inputPerMillionUsd: 2.00,
    outputPerMillionUsd: 10.00,
  },
  'claude-haiku-5-5': {
    provider: 'anthropic',
    displayName: 'Claude Haiku 5.5',
    inputPerMillionUsd: 0.10,
    outputPerMillionUsd: 0.50,
  },
  'claude-opus-4-6': {
    provider: 'anthropic',
    displayName: 'Claude Opus 4.6',
    inputPerMillionUsd: 5.00,
    outputPerMillionUsd: 25.00,
  },
  'claude-sonnet-4-5': {
    provider: 'anthropic',
    displayName: 'Claude Sonnet 4.5',
    inputPerMillionUsd: 3.00,
    outputPerMillionUsd: 15.00,
  },
  'claude-haiku-4-5': {
    provider: 'anthropic',
    displayName: 'Claude Haiku 4.5',
    inputPerMillionUsd: 0.25,
    outputPerMillionUsd: 1.25,
  },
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
  // Google DeepMind (Gemini 4 Argon, Gemini 3, Gemini 2.5, Gemini 1.5)
  // =========================================================================
  'gemini-4-argon': {
    provider: 'google',
    displayName: 'Gemini 4 Argon',
    inputPerMillionUsd: 2.50,
    outputPerMillionUsd: 12.50,
  },
  'gemini-3-deep-think': {
    provider: 'google',
    displayName: 'Gemini 3 Deep Think',
    inputPerMillionUsd: 2.50,
    outputPerMillionUsd: 10.00,
  },
  'gemini-3.8-flash': {
    provider: 'google',
    displayName: 'Gemini 3.8 Flash',
    inputPerMillionUsd: 0.15,
    outputPerMillionUsd: 0.60,
  },
  'gemini-3-8-flash': {
    provider: 'google',
    displayName: 'Gemini 3.8 Flash',
    inputPerMillionUsd: 0.15,
    outputPerMillionUsd: 0.60,
  },
  'gemini-3-pro': {
    provider: 'google',
    displayName: 'Gemini 3 Pro',
    inputPerMillionUsd: 1.25,
    outputPerMillionUsd: 5.00,
  },
  'gemini-3.1-flash-lite': {
    provider: 'google',
    displayName: 'Gemini 3.1 Flash-Lite',
    inputPerMillionUsd: 0.075,
    outputPerMillionUsd: 0.30,
  },
  'gemini-3-1-flash-lite': {
    provider: 'google',
    displayName: 'Gemini 3.1 Flash-Lite',
    inputPerMillionUsd: 0.075,
    outputPerMillionUsd: 0.30,
  },
  'gemini-2.5-pro': {
    provider: 'google',
    displayName: 'Gemini 2.5 Pro',
    inputPerMillionUsd: 1.25,
    outputPerMillionUsd: 10.00,
  },
  'gemini-2-5-pro': {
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
  'gemini-2-5-flash': {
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
  'gemini-2-0-pro': {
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
  'gemini-2-0-flash': {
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
  'gemini-2-0-flash-lite': {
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
  'gemini-2-0-flash-thinking-exp': {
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
  'gemini-1-5-pro': {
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
  'gemini-1-5-flash': {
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
  'gemini-1-5-flash-8b': {
    provider: 'google',
    displayName: 'Gemini 1.5 Flash-8B',
    inputPerMillionUsd: 0.0375,
    outputPerMillionUsd: 0.15,
  },

  // =========================================================================
  // Meta (Meta Muse Series & Llama 4 / 3.x)
  // =========================================================================
  'meta-muse-wonder': {
    provider: 'meta',
    displayName: 'Meta Muse Wonder 1.0',
    inputPerMillionUsd: 4.00,
    outputPerMillionUsd: 20.00,
  },
  'meta-muse-wonder-full': {
    provider: 'meta',
    displayName: 'Meta Muse Wonder Full',
    inputPerMillionUsd: 4.00,
    outputPerMillionUsd: 20.00,
  },
  'meta-muse-code': {
    provider: 'meta',
    displayName: 'Meta Muse Code',
    inputPerMillionUsd: 4.00,
    outputPerMillionUsd: 20.00,
  },
  'llama-4-maverick': {
    provider: 'meta',
    displayName: 'Llama 4 Maverick',
    inputPerMillionUsd: 0.30,
    outputPerMillionUsd: 1.00,
  },
  'llama-4-scout': {
    provider: 'meta',
    displayName: 'Llama 4 Scout',
    inputPerMillionUsd: 0.15,
    outputPerMillionUsd: 0.45,
  },
  'llama-3.3-70b': {
    provider: 'meta',
    displayName: 'Llama 3.3 70B',
    inputPerMillionUsd: 0.14,
    outputPerMillionUsd: 0.40,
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
  // Xiaomi (MiMo Model Series)
  // =========================================================================
  'mimo-v2-6-pro': {
    provider: 'xiaomi',
    displayName: 'Xiaomi MiMo-V2.6-Pro',
    inputPerMillionUsd: 0.40,
    outputPerMillionUsd: 0.80,
  },
  'mimo-v2-6-flash': {
    provider: 'xiaomi',
    displayName: 'Xiaomi MiMo-V2.6-Flash',
    inputPerMillionUsd: 0.14,
    outputPerMillionUsd: 0.28,
  },
  'mimo-v2-6-pro-ultraspeed': {
    provider: 'xiaomi',
    displayName: 'Xiaomi MiMo-V2.6-Pro UltraSpeed',
    inputPerMillionUsd: 0.80,
    outputPerMillionUsd: 1.60,
  },

  // =========================================================================
  // MiniMax Series
  // =========================================================================
  'minimax-01': {
    provider: 'minimax',
    displayName: 'MiniMax-01',
    inputPerMillionUsd: 0.20,
    outputPerMillionUsd: 1.10,
  },
  'minimax-text-01': {
    provider: 'minimax',
    displayName: 'MiniMax-Text-01',
    inputPerMillionUsd: 0.20,
    outputPerMillionUsd: 1.10,
  },
  'minimax-vl-01': {
    provider: 'minimax',
    displayName: 'MiniMax-VL-01',
    inputPerMillionUsd: 0.20,
    outputPerMillionUsd: 1.10,
  },

  // =========================================================================
  // DeepSeek Models
  // =========================================================================
  'deepseek-v4-pro': {
    provider: 'deepseek',
    displayName: 'DeepSeek V4-Pro',
    inputPerMillionUsd: 1.32,
    outputPerMillionUsd: 3.96,
  },
  'deepseek-v4-1-flash': {
    provider: 'deepseek',
    displayName: 'DeepSeek V4.1-Flash',
    inputPerMillionUsd: 0.30,
    outputPerMillionUsd: 1.20,
  },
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
  // Mistral AI Models
  // =========================================================================
  'mistral-large-4': {
    provider: 'mistral',
    displayName: 'Mistral Large 4',
    inputPerMillionUsd: 1.36,
    outputPerMillionUsd: 4.00,
  },
  'mistral-large-3': {
    provider: 'mistral',
    displayName: 'Mistral Large 3',
    inputPerMillionUsd: 0.50,
    outputPerMillionUsd: 1.50,
  },
  'mistral-large-2411': {
    provider: 'mistral',
    displayName: 'Mistral Large 2411',
    inputPerMillionUsd: 2.00,
    outputPerMillionUsd: 6.00,
  },
  'mistral-medium-3-5': {
    provider: 'mistral',
    displayName: 'Mistral Medium 3.5',
    inputPerMillionUsd: 1.50,
    outputPerMillionUsd: 7.50,
  },
  'mistral-small-4': {
    provider: 'mistral',
    displayName: 'Mistral Small 4',
    inputPerMillionUsd: 0.15,
    outputPerMillionUsd: 0.60,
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
    inputPerMillionUsd: 0.10,
    outputPerMillionUsd: 0.10,
  },
  'ministral-3b': {
    provider: 'mistral',
    displayName: 'Ministral 3B',
    inputPerMillionUsd: 0.04,
    outputPerMillionUsd: 0.04,
  },
  'pixtral-large': {
    provider: 'mistral',
    displayName: 'Pixtral Large',
    inputPerMillionUsd: 0.70,
    outputPerMillionUsd: 2.10,
  },

  // =========================================================================
  // Alibaba Qwen Models
  // =========================================================================
  'qwen-3.8-max': {
    provider: 'qwen',
    displayName: 'Qwen 3.8-Max',
    inputPerMillionUsd: 2.00,
    outputPerMillionUsd: 6.00,
  },
  'qwen-3-8-max': {
    provider: 'qwen',
    displayName: 'Qwen 3.8-Max',
    inputPerMillionUsd: 2.00,
    outputPerMillionUsd: 6.00,
  },
  'qwen-3.7-max': {
    provider: 'qwen',
    displayName: 'Qwen 3.7-Max',
    inputPerMillionUsd: 1.80,
    outputPerMillionUsd: 5.40,
  },
  'qwen-3-7-max': {
    provider: 'qwen',
    displayName: 'Qwen 3.7-Max',
    inputPerMillionUsd: 1.80,
    outputPerMillionUsd: 5.40,
  },
  'qwen-3-max-thinking': {
    provider: 'qwen',
    displayName: 'Qwen 3 Max Thinking',
    inputPerMillionUsd: 2.00,
    outputPerMillionUsd: 6.00,
  },
  'qwen-3.5-397b': {
    provider: 'qwen',
    displayName: 'Qwen 3.5 397B',
    inputPerMillionUsd: 0.40,
    outputPerMillionUsd: 1.20,
  },
  'qwen-3-5-397b': {
    provider: 'qwen',
    displayName: 'Qwen 3.5 397B',
    inputPerMillionUsd: 0.40,
    outputPerMillionUsd: 1.20,
  },
  'qwen-3-plus': {
    provider: 'qwen',
    displayName: 'Qwen 3 Plus',
    inputPerMillionUsd: 0.40,
    outputPerMillionUsd: 1.20,
  },
  'qwen-3-flash': {
    provider: 'qwen',
    displayName: 'Qwen 3 Flash',
    inputPerMillionUsd: 0.10,
    outputPerMillionUsd: 0.30,
  },
  'qwq-32b': {
    provider: 'qwen',
    displayName: 'QwQ 32B Reasoning',
    inputPerMillionUsd: 0.30,
    outputPerMillionUsd: 0.60,
  },
  'qwen-2.5-coder-32b': {
    provider: 'qwen',
    displayName: 'Qwen 2.5 Coder 32B',
    inputPerMillionUsd: 0.66,
    outputPerMillionUsd: 1.00,
  },
  'qwen-2-5-coder-32b': {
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
  'qwen-2-5-coder-7b': {
    provider: 'qwen',
    displayName: 'Qwen 2.5 Coder 7B',
    inputPerMillionUsd: 0.08,
    outputPerMillionUsd: 0.12,
  },
  'qwen-2.5-72b': {
    provider: 'qwen',
    displayName: 'Qwen 2.5 72B',
    inputPerMillionUsd: 0.36,
    outputPerMillionUsd: 0.40,
  },
  'qwen-2-5-72b': {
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
  'qwen-2-5-32b': {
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
  'qwen-2-5-14b': {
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
  'qwen-2-5-7b': {
    provider: 'qwen',
    displayName: 'Qwen 2.5 7B',
    inputPerMillionUsd: 0.05,
    outputPerMillionUsd: 0.08,
  },

  // =========================================================================
  // xAI (Grok) Models
  // =========================================================================
  'grok-4-7': {
    provider: 'xai',
    displayName: 'Grok 4.7',
    inputPerMillionUsd: 2.00,
    outputPerMillionUsd: 6.00,
  },
  'grok-4-3': {
    provider: 'xai',
    displayName: 'Grok 4.3',
    inputPerMillionUsd: 1.25,
    outputPerMillionUsd: 2.50,
  },
  'grok-4-1-fast': {
    provider: 'xai',
    displayName: 'Grok 4.1 Fast',
    inputPerMillionUsd: 0.20,
    outputPerMillionUsd: 0.50,
  },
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
  // NVIDIA (Nemotron Series)
  // =========================================================================
  'nvidia-nemotron-3-ultra': {
    provider: 'nvidia',
    displayName: 'Nemotron 3 Ultra',
    inputPerMillionUsd: 1.50,
    outputPerMillionUsd: 4.50,
  },
  'nvidia-llama-3-1-nemotron-70b': {
    provider: 'nvidia',
    displayName: 'Llama 3.1 Nemotron 70B',
    inputPerMillionUsd: 0.60,
    outputPerMillionUsd: 0.60,
  },
  'nvidia-nemotron-4-340b': {
    provider: 'nvidia',
    displayName: 'Nemotron 4 340B',
    inputPerMillionUsd: 2.00,
    outputPerMillionUsd: 6.00,
  },
  'nvidia-nemotron-super-vl': {
    provider: 'nvidia',
    displayName: 'Nemotron Super VL',
    inputPerMillionUsd: 0.40,
    outputPerMillionUsd: 0.80,
  },

  // =========================================================================
  // Zhipu AI / Z.ai (GLM Series)
  // =========================================================================
  'glm-5': {
    provider: 'zhipu',
    displayName: 'GLM-5',
    inputPerMillionUsd: 0.60,
    outputPerMillionUsd: 2.20,
  },
  'glm-4-5': {
    provider: 'zhipu',
    displayName: 'GLM-4.5',
    inputPerMillionUsd: 0.50,
    outputPerMillionUsd: 2.00,
  },
  'glm-4-plus': {
    provider: 'zhipu',
    displayName: 'GLM-4 Plus',
    inputPerMillionUsd: 0.50,
    outputPerMillionUsd: 2.00,
  },
  'glm-5-3-flash': {
    provider: 'zhipu',
    displayName: 'GLM-5.3 Flash',
    inputPerMillionUsd: 0.03,
    outputPerMillionUsd: 0.09,
  },

  // =========================================================================
  // Moonshot AI (Kimi Series)
  // =========================================================================
  'kimi-k3-1-pro': {
    provider: 'moonshot',
    displayName: 'Kimi K3.1 Pro',
    inputPerMillionUsd: 2.00,
    outputPerMillionUsd: 10.00,
  },
  'kimi-k2-5': {
    provider: 'moonshot',
    displayName: 'Kimi K2.5',
    inputPerMillionUsd: 0.50,
    outputPerMillionUsd: 2.50,
  },
  'kimi-k1-5': {
    provider: 'moonshot',
    displayName: 'Kimi K1.5',
    inputPerMillionUsd: 0.30,
    outputPerMillionUsd: 1.20,
  },

  // =========================================================================
  // Nous Research (Hermes Agent Series)
  // =========================================================================
  'hermes-4-405b': {
    provider: 'nous',
    displayName: 'Hermes 4 405B',
    inputPerMillionUsd: 1.80,
    outputPerMillionUsd: 2.50,
  },
  'hermes-4-70b': {
    provider: 'nous',
    displayName: 'Hermes 4 70B',
    inputPerMillionUsd: 0.40,
    outputPerMillionUsd: 0.80,
  },
  'deephermes-3': {
    provider: 'nous',
    displayName: 'DeepHermes 3',
    inputPerMillionUsd: 0.30,
    outputPerMillionUsd: 0.60,
  },
  'hermes-3-70b': {
    provider: 'nous',
    displayName: 'Hermes 3 70B',
    inputPerMillionUsd: 0.40,
    outputPerMillionUsd: 0.80,
  },

  // =========================================================================
  // AI21 Labs (Jamba SSM-Transformer Series)
  // =========================================================================
  'jamba-1-6-large': {
    provider: 'ai21',
    displayName: 'Jamba 1.6 Large',
    inputPerMillionUsd: 1.50,
    outputPerMillionUsd: 6.00,
  },
  'jamba-1-5-large': {
    provider: 'ai21',
    displayName: 'Jamba 1.5 Large',
    inputPerMillionUsd: 2.00,
    outputPerMillionUsd: 8.00,
  },
  'jamba-1-5-mini': {
    provider: 'ai21',
    displayName: 'Jamba 1.5 Mini',
    inputPerMillionUsd: 0.20,
    outputPerMillionUsd: 0.40,
  },

  // =========================================================================
  // Cohere (Enterprise RAG & Aya Series)
  // =========================================================================
  'command-a-plus': {
    provider: 'cohere',
    displayName: 'Command A+',
    inputPerMillionUsd: 2.00,
    outputPerMillionUsd: 8.00,
  },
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
  'aya-expanse-32b': {
    provider: 'cohere',
    displayName: 'Aya Expanse 32B',
    inputPerMillionUsd: 0.20,
    outputPerMillionUsd: 0.40,
  },
  'aya-expanse-8b': {
    provider: 'cohere',
    displayName: 'Aya Expanse 8B',
    inputPerMillionUsd: 0.05,
    outputPerMillionUsd: 0.10,
  },

  // =========================================================================
  // Amazon Nova Models
  // =========================================================================
  'amazon-nova-premier': {
    provider: 'amazon',
    displayName: 'Amazon Nova Premier',
    inputPerMillionUsd: 2.00,
    outputPerMillionUsd: 8.00,
  },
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
  // 01.AI & Upstage Models
  // =========================================================================
  'yi-lightning': {
    provider: 'other',
    displayName: 'Yi Lightning',
    inputPerMillionUsd: 0.14,
    outputPerMillionUsd: 0.28,
  },
  'yi-large': {
    provider: 'other',
    displayName: 'Yi Large',
    inputPerMillionUsd: 1.50,
    outputPerMillionUsd: 3.00,
  },
  'solar-pro': {
    provider: 'other',
    displayName: 'Solar Pro',
    inputPerMillionUsd: 0.25,
    outputPerMillionUsd: 0.50,
  },

  // =========================================================================
  // Perplexity Models
  // =========================================================================
  'sonar-deep-research': {
    provider: 'perplexity',
    displayName: 'Sonar Deep Research',
    inputPerMillionUsd: 2.00,
    outputPerMillionUsd: 8.00,
  },
  'sonar-reasoning': {
    provider: 'perplexity',
    displayName: 'Sonar Reasoning',
    inputPerMillionUsd: 2.00,
    outputPerMillionUsd: 8.00,
  },
  'sonar-pro': {
    provider: 'perplexity',
    displayName: 'Sonar Pro',
    inputPerMillionUsd: 3.00,
    outputPerMillionUsd: 15.00,
  },
  'sonar': {
    provider: 'perplexity',
    displayName: 'Sonar',
    inputPerMillionUsd: 1.00,
    outputPerMillionUsd: 1.00,
  },
};

/**
 * Common model name aliases mapped to canonical keys in PRICING_TABLE.
 */
const MODEL_ALIASES: Record<string, string> = {
  // OpenAI aliases
  'gpt-6': 'gpt-6-astra',
  'astra': 'gpt-6-astra',
  'gpt-6-mini': 'gpt-6-luna',
  'luna': 'gpt-6-luna',
  'gpt-sol': 'gpt-6-1-sol',
  'gpt-6-sol-latest': 'gpt-6-1-sol',
  'sol': 'gpt-6-1-sol',
  'gpt-terra': 'gpt-6-1-terra',
  'terra': 'gpt-6-1-terra',
  'gpt5': 'gpt-5',
  'gpt-5-turbo': 'gpt-5-5',
  'gpt-5.3-codex': 'gpt-5-codex',
  'codex-5': 'gpt-5-codex',
  'gpt-5-nano': 'gpt-5-mini',
  'o1-preview': 'o1',
  'gpt-4.5-preview': 'gpt-4.5',
  'gpt-4-5': 'gpt-4.5',
  'gpt4o': 'gpt-4o',
  'gpt4': 'gpt-4',
  'chatgpt-4o-latest': 'gpt-4o',
  'o3-mini-high': 'o3-mini',
  'o3-mini-medium': 'o3-mini',

  // Anthropic aliases
  'claude-fable-5': 'claude-fable-5-1',
  'claude-mythos': 'claude-fable-5-1',
  'fable-5.1': 'claude-fable-5-1',
  'claude-5.5-opus': 'claude-opus-5-5',
  'opus-5.5': 'claude-opus-5-5',
  'claude-5.5-sonnet': 'claude-sonnet-5-5',
  'sonnet-5.5': 'claude-sonnet-5-5',
  'claude-5.5-haiku': 'claude-haiku-5-5',
  'haiku-5.5': 'claude-haiku-5-5',
  'claude-4.6-opus': 'claude-opus-4-6',
  'claude-4.5-sonnet': 'claude-sonnet-4-5',
  'claude-4.5-haiku': 'claude-haiku-4-5',
  'claude-3.7-sonnet': 'claude-3-7-sonnet',
  'claude-3-7-sonnet-latest': 'claude-3-7-sonnet',
  'claude-3.5-sonnet': 'claude-3-5-sonnet',
  'claude-3.5-haiku': 'claude-3-5-haiku',
  'claude-3.0-opus': 'claude-3-opus',
  'claude-3.0-sonnet': 'claude-3-sonnet',
  'claude-3.0-haiku': 'claude-3-haiku',

  // Google aliases
  'gemini-4': 'gemini-4-argon',
  'gemini-4-argon-thinking': 'gemini-4-argon',
  'gemini-4-thinking': 'gemini-4-argon',
  'argon': 'gemini-4-argon',
  'gemini-3-thinking': 'gemini-3-deep-think',
  'deep-think': 'gemini-3-deep-think',
  'gemini-3-flash': 'gemini-3-8-flash',
  'gemini-3.1-pro': 'gemini-3-pro',
  'gemini-3-pro-preview': 'gemini-3-pro',
  'gemini-3.1-lite': 'gemini-3-1-flash-lite',
  'gemini-2.5-pro-preview': 'gemini-2.5-pro',
  'gemini-2.5-flash-preview': 'gemini-2.5-flash',
  'gemini-2.0-flash-exp': 'gemini-2.0-flash',
  'gemini-2.0-pro-exp': 'gemini-2.0-pro',
  'gemini-1.5-pro-latest': 'gemini-1.5-pro',
  'gemini-1.5-flash-latest': 'gemini-1.5-flash',

  // Meta Muse & Llama aliases
  'muse-wonder': 'meta-muse-wonder',
  'muse': 'meta-muse-wonder',
  'muse-wonder-full': 'meta-muse-wonder-full',
  'muse-code': 'meta-muse-code',
  'llama-4': 'llama-4-maverick',
  'llama4-maverick': 'llama-4-maverick',
  'llama4-scout': 'llama-4-scout',
  'llama-3.3-70b-instruct': 'llama-3.3-70b',
  'llama-3.1-405b-instruct': 'llama-3.1-405b',
  'llama-3.1-70b-instruct': 'llama-3.1-70b',
  'llama-3.1-8b-instruct': 'llama-3.1-8b',
  'llama-3.2-90b-vision-instruct': 'llama-3.2-90b',
  'llama-3.2-11b-vision-instruct': 'llama-3.2-11b',
  'llama-3.2-3b-instruct': 'llama-3.2-3b',
  'llama-3.2-1b-instruct': 'llama-3.2-1b',

  // Xiaomi MiMo aliases
  'mimo-pro': 'mimo-v2-6-pro',
  'mimo-flash': 'mimo-v2-6-flash',
  'mimo-ultraspeed': 'mimo-v2-6-pro-ultraspeed',

  // MiniMax aliases
  'minimax-text': 'minimax-text-01',
  'minimax-vl': 'minimax-vl-01',

  // DeepSeek aliases
  'deepseek-v4': 'deepseek-v4-pro',
  'deepseek-pro': 'deepseek-v4-pro',
  'deepseek-v4.1': 'deepseek-v4-1-flash',
  'deepseek-flash': 'deepseek-v4-1-flash',
  'deepseek-v3': 'deepseek-chat',
  'deepseek-r1': 'deepseek-reasoner',
  'deepseek-r1-distill-70b': 'deepseek-r1-distill-llama-70b',
  'deepseek-r1-qwen-32b': 'deepseek-r1-distill-qwen-32b',
  'deepseek-r1-8b': 'deepseek-r1-distill-llama-8b',

  // Mistral aliases
  'mistral-large': 'mistral-large-3',
  'mistral-large-2610': 'mistral-large-4',
  'mistral-medium': 'mistral-medium-3-5',
  'mistral-small': 'mistral-small-4',
  'codestral': 'codestral-2501',
  'ministral': 'ministral-8b',

  // Qwen aliases
  'qwen-max': 'qwen-3.8-max',
  'qwen3.8-max': 'qwen-3.8-max',
  'qwen3.7-max': 'qwen-3.7-max',
  'qwen3-thinking': 'qwen-3-max-thinking',
  'qwen3.5-moe': 'qwen-3.5-397b',
  'qwen3-plus': 'qwen-3-plus',
  'qwen3-flash': 'qwen-3-flash',
  'qwen-3.8-flash-next': 'qwen-3-flash',
  'qwq': 'qwq-32b',
  'qwen-2.5-coder-32b-instruct': 'qwen-2.5-coder-32b',
  'qwen-2.5-coder-7b-instruct': 'qwen-2.5-coder-7b',
  'qwen-2.5-72b-instruct': 'qwen-2.5-72b',
  'qwen-2.5-32b-instruct': 'qwen-2.5-32b',
  'qwen-2.5-14b-instruct': 'qwen-2.5-14b',
  'qwen-2.5-7b-instruct': 'qwen-2.5-7b',

  // xAI aliases
  'grok-4': 'grok-4-7',
  'grok-4-fast': 'grok-4-1-fast',
  'grok-build-0.1': 'grok-4-1-fast',
  'grok-3-beta': 'grok-3',
  'grok-3-mini-beta': 'grok-3-mini',
  'grok-2-1212': 'grok-2',
  'grok-2-vision-1212': 'grok-2-vision',

  // NVIDIA aliases
  'nemotron-3-ultra': 'nvidia-nemotron-3-ultra',
  'llama-3.1-nemotron-70b-instruct': 'nvidia-llama-3-1-nemotron-70b',
  'nemotron-4-340b': 'nvidia-nemotron-4-340b',
  'nemotron-super-vl': 'nvidia-nemotron-super-vl',

  // Z.ai / GLM aliases
  'glm-4-flash': 'glm-5-3-flash',

  // Moonshot Kimi aliases
  'kimi-k3-pro': 'kimi-k3-1-pro',
  'kimi-k2.7-code': 'kimi-k2-5',
  'moonshot-v1': 'kimi-k1-5',

  // Nous Research aliases
  'hermes-4': 'hermes-4-70b',
  'hermes-3-llama-3.1-70b': 'hermes-3-70b',

  // AI21 aliases
  'jamba-1.6': 'jamba-1-6-large',

  // Cohere aliases
  'command-a+': 'command-a-plus',
  'command-r-plus-08-2024': 'command-r-plus',
  'command-r-08-2024': 'command-r',

  // Amazon Nova aliases
  'nova-premier': 'amazon-nova-premier',
  'nova-pro': 'amazon-nova-pro',
  'nova-lite': 'amazon-nova-lite',
  'nova-micro': 'amazon-nova-micro',

  // Perplexity aliases
  'sonar-deep': 'sonar-deep-research',
  'sonar-reasoning-pro': 'sonar-reasoning',
  'sonar-medium': 'sonar-pro',
  'sonar-small': 'sonar',
};

/**
 * Normalizes a raw model string by:
 * 1. Lowercasing and trimming
 * 2. Stripping OpenRouter/Bedrock/proxy revision suffixes (e.g. ":free", ":nitro", ":thinking", ":0", ":1")
 * 3. Stripping protocol / scheme prefixes (e.g. "azure:gpt-4o" -> "gpt-4o")
 * 4. Stripping path/provider prefixes (e.g. "openrouter/xiaomi/mimo-v2.6-pro" -> "mimo-v2-6-pro")
 * 5. Stripping cloud namespace prefixes (e.g. "us.anthropic.", "meta.")
 * 6. Stripping date stamps (e.g. "-20260930", "-20250219", "-2024-08-06")
 * 7. Mapping known aliases to canonical pricing table keys
 */
export function normalizeModelName(rawModel: string): string {
  if (!rawModel || typeof rawModel !== 'string') {
    return 'unknown';
  }

  let model = rawModel.trim().toLowerCase();

  // Strip trailing OpenRouter tags or Bedrock revision numbers (e.g. ":free", ":nitro", ":thinking", ":0")
  model = model.replace(/:(?:free|nitro|thinking|\d+|latest)$/, '');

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

  // Strip cloud namespace prefixes (e.g. "us.anthropic.claude-3-5-sonnet" -> "claude-3-5-sonnet")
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
    .replace(/-(?:instruct|it|thinking|reasoning)$/, '')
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
