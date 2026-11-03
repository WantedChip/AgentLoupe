import { Span } from './span';

export type MessageRole = 'system' | 'user' | 'assistant' | 'tool' | string;

export interface PlaygroundMessage {
  role: MessageRole;
  content: string;
  name?: string;
  tool_call_id?: string;
}

export interface PlaygroundRequest {
  model?: string;
  messages?: PlaygroundMessage[];
  temperature?: number;
  max_tokens?: number;
  top_p?: number;
  provider?: string;
  base_url?: string;
  api_key?: string;
  extra_params?: Record<string, any>;
}

export interface PlaygroundCompletion {
  content: string;
  role?: string;
  finish_reason?: string | null;
}

export interface PlaygroundUsage {
  input_tokens?: number | null;
  output_tokens?: number | null;
  total_tokens?: number | null;
}

export interface PlaygroundResponse {
  span_id: string;
  run_id: string;
  provider: string;
  model: string;
  messages: PlaygroundMessage[];
  temperature?: number | null;
  max_tokens?: number | null;
  top_p?: number | null;
  completion: PlaygroundCompletion;
  usage: PlaygroundUsage;
  latency_ms: number;
  original_completion?: string | null;
  original_latency_ms?: number | null;
  original_model?: string | null;
}

/**
 * Predicate determining whether a span is eligible to be opened and re-fired in Playground.
 * Strictly targets model-completion spans (gen_ai.operation.name === 'chat').
 * Excludes tool calls, graph nodes, and non-chat spans.
 */
export function isPlaygroundEligible(span: Span | null | undefined): boolean {
  if (!span || !span.attributes) return false;
  return span.attributes['gen_ai.operation.name'] === 'chat';
}

/**
 * Normalizes message role strings across frameworks (OpenAI, LangChain human/ai, PydanticAI).
 */
export function normalizeRole(role: string | null | undefined): MessageRole {
  if (!role) return 'user';
  const r = role.toLowerCase().trim();
  if (r === 'human' || r === 'user') return 'user';
  if (r === 'ai' || r === 'assistant' || r === 'model') return 'assistant';
  if (r === 'system') return 'system';
  if (r === 'tool' || r === 'function') return 'tool';
  return r;
}

/**
 * Converts a raw dictionary or object into a list of PlaygroundMessage objects.
 * Supports PydanticAI (parts), LangChain (kwargs / type), and OpenAI (role/content).
 */
export function dictToMessages(d: Record<string, any>): PlaygroundMessage[] {
  if (!d || typeof d !== 'object') return [];

  // 1. PydanticAI structured messages with "parts"
  if (Array.isArray(d.parts)) {
    const role = normalizeRole(d.role || 'user');
    const textChunks: string[] = [];
    for (const part of d.parts) {
      if (typeof part === 'string') {
        textChunks.push(part);
      } else if (part && typeof part === 'object') {
        const text = part.content || part.text || part.prompt;
        if (text) textChunks.push(String(text));
      }
    }
    return [{ role, content: textChunks.join('\n') }];
  }

  // 2. LangChain serialized format: {"lc": 1, "kwargs": {...}}
  if (d.kwargs && typeof d.kwargs === 'object') {
    const kw = d.kwargs;
    const content = kw.content || '';
    let role: MessageRole = 'user';
    if (Array.isArray(d.id) && d.id.length > 0) {
      const cls = String(d.id[d.id.length - 1]).toLowerCase();
      if (cls.includes('system')) role = 'system';
      else if (cls.includes('ai') || cls.includes('assistant')) role = 'assistant';
      else if (cls.includes('tool') || cls.includes('function')) role = 'tool';
    }
    return [{ role, content: String(content) }];
  }

  // 3. LangChain flat format: {"type": "human"|"ai", "content": "..."}
  if (d.type && d.content !== undefined && !d.role) {
    const role = normalizeRole(d.type);
    return [{ role, content: String(d.content) }];
  }

  // 4. Standard OTel / OpenAI format: {"role": "user", "content": "..."}
  const role = normalizeRole(d.role || 'user');
  let content = d.content ?? d.text ?? d.prompt ?? '';
  if (typeof content !== 'string') {
    try {
      content = JSON.stringify(content);
    } catch {
      content = String(content);
    }
  }

  return [
    {
      role,
      content,
      name: d.name ? String(d.name) : undefined,
      tool_call_id: d.tool_call_id ? String(d.tool_call_id) : undefined,
    },
  ];
}

/**
 * Parses message payloads from stringified JSON, arrays, or objects.
 */
export function parseMessagesPayload(val: any): PlaygroundMessage[] {
  if (!val) return [];

  if (typeof val === 'string') {
    const trimmed = val.trim();
    if (trimmed.startsWith('[') || trimmed.startsWith('{')) {
      try {
        const parsed = JSON.parse(trimmed);
        return parseMessagesPayload(parsed);
      } catch {
        return [{ role: 'user', content: trimmed }];
      }
    }
    return [{ role: 'user', content: trimmed }];
  }

  if (Array.isArray(val)) {
    const results: PlaygroundMessage[] = [];
    for (const item of val) {
      if (Array.isArray(item)) {
        results.push(...parseMessagesPayload(item));
      } else if (item && typeof item === 'object') {
        results.push(...dictToMessages(item));
      } else if (typeof item === 'string') {
        results.push({ role: 'user', content: item });
      }
    }
    return results;
  }

  if (typeof val === 'object') {
    return dictToMessages(val);
  }

  return [{ role: 'user', content: String(val) }];
}

/**
 * Extracts prompt messages from span attributes and span events.
 */
export function extractSpanMessages(span: Span): PlaygroundMessage[] {
  if (!span) return [];
  const attrs = span.attributes || {};

  // Check primary attributes
  const messageAttrs = [
    'agentloupe.messages',
    'gen_ai.input.messages',
    'pydantic_ai.all_messages',
    'agentloupe.prompts',
  ];
  for (const key of messageAttrs) {
    if (attrs[key]) {
      const msgs = parseMessagesPayload(attrs[key]);
      if (msgs.length > 0) return msgs;
    }
  }

  // Check span events for gen_ai.content.prompt
  if (span.events && span.events.length > 0) {
    for (const ev of span.events) {
      if (ev.name === 'gen_ai.content.prompt') {
        const content = ev.attributes?.content;
        if (content) {
          const msgs = parseMessagesPayload(content);
          if (msgs.length > 0) return msgs;
        }
      }
    }
  }

  // Fallback to gen_ai.prompt
  if (attrs['gen_ai.prompt']) {
    return parseMessagesPayload(attrs['gen_ai.prompt']);
  }

  return [];
}

/**
 * Extracts original completion text from span attributes and events.
 */
export function extractSpanCompletion(span: Span): string | null {
  if (!span) return null;
  const attrs = span.attributes || {};

  const completionAttrs = [
    'agentloupe.completion',
    'final_result',
    'gen_ai.content.completion',
    'gen_ai.output.messages',
  ];
  for (const key of completionAttrs) {
    if (attrs[key]) {
      const val = attrs[key];
      if (typeof val === 'string') {
        const trimmed = val.trim();
        if (trimmed.startsWith('[') || trimmed.startsWith('{')) {
          try {
            const parsed = JSON.parse(trimmed);
            const msgs = parseMessagesPayload(parsed);
            for (let i = msgs.length - 1; i >= 0; i--) {
              if (msgs[i].role === 'assistant') {
                return msgs[i].content;
              }
            }
            if (msgs.length > 0) return msgs[msgs.length - 1].content;
          } catch {
            // keep trimmed string
          }
        }
        return trimmed;
      } else if (typeof val === 'object') {
        const msgs = parseMessagesPayload(val);
        for (let i = msgs.length - 1; i >= 0; i--) {
          if (msgs[i].role === 'assistant') {
            return msgs[i].content;
          }
        }
        if (msgs.length > 0) return msgs[msgs.length - 1].content;
      }
    }
  }

  if (span.events && span.events.length > 0) {
    for (const ev of span.events) {
      if (ev.name === 'gen_ai.content.completion' || ev.name === 'gen_ai.content.first_chunk') {
        const content = ev.attributes?.content;
        if (content && typeof content === 'string') {
          return content;
        }
      }
    }
  }

  return null;
}

/**
 * Infers provider system identifier from model string.
 */
export function inferProviderFromModel(model: string): string {
  const m = (model || '').toLowerCase().trim();
  if (m.startsWith('gpt') || m.startsWith('o1') || m.startsWith('o3') || m.startsWith('o4')) {
    return 'openai';
  }
  if (m.startsWith('claude')) {
    return 'anthropic';
  }
  if (
    m.includes('llama') ||
    m.includes('mistral') ||
    m.includes('qwen') ||
    m.includes('deepseek') ||
    m.includes('phi') ||
    m.includes('gemma')
  ) {
    return 'ollama';
  }
  if (m.startsWith('gemini')) {
    return 'google';
  }
  return 'openai';
}

/**
 * Extracts parameters (model, provider, temperature, max_tokens, top_p) from span attributes.
 */
export function extractSpanParameters(span: Span): {
  model: string;
  provider: string;
  temperature: number | null;
  max_tokens: number | null;
  top_p: number | null;
} {
  const attrs = span.attributes || {};

  let model =
    (attrs['gen_ai.request.model'] as string) ||
    (attrs['gen_ai.response.model'] as string) ||
    '';

  if (!model && span.name) {
    if (span.name.toLowerCase().startsWith('chat ')) {
      model = span.name.substring(5).trim();
    } else {
      model = span.name;
    }
  }

  let provider =
    (attrs['gen_ai.system'] as string) ||
    (attrs['gen_ai.provider.name'] as string) ||
    '';

  if (!provider && model) {
    provider = inferProviderFromModel(model);
  }
  if (!provider) {
    provider = 'openai';
  }

  let temperature: number | null = null;
  if (attrs['gen_ai.request.temperature'] !== undefined) {
    const parsed = parseFloat(String(attrs['gen_ai.request.temperature']));
    if (!isNaN(parsed)) temperature = parsed;
  }

  let max_tokens: number | null = null;
  if (attrs['gen_ai.request.max_tokens'] !== undefined) {
    const parsed = parseInt(String(attrs['gen_ai.request.max_tokens']), 10);
    if (!isNaN(parsed)) max_tokens = parsed;
  }

  let top_p: number | null = null;
  if (attrs['gen_ai.request.top_p'] !== undefined) {
    const parsed = parseFloat(String(attrs['gen_ai.request.top_p']));
    if (!isNaN(parsed)) top_p = parsed;
  }

  return {
    model: model || 'gpt-4o',
    provider,
    temperature,
    max_tokens,
    top_p,
  };
}

/**
 * Extracts or computes original span latency in milliseconds.
 */
export function extractSpanLatency(span: Span): number | null {
  if (!span) return null;
  const attrs = span.attributes || {};

  if (attrs['agentloupe.duration_ms'] !== undefined) {
    const parsed = parseFloat(String(attrs['agentloupe.duration_ms']));
    if (!isNaN(parsed)) return Math.round(parsed * 100) / 100;
  }

  if (span.start_time !== undefined && span.end_time !== null && span.end_time !== undefined) {
    const s = Number(span.start_time);
    const e = Number(span.end_time);
    if (e >= s) {
      if (s > 1e14) {
        // Nanoseconds -> milliseconds
        const diffMs = (e - s) / 1_000_000;
        return Math.round(diffMs * 100) / 100;
      }
      const diff = e - s;
      return Math.round(diff * 100) / 100;
    }
  }

  return null;
}

/**
 * Extracts token usage from span attributes if present.
 */
export function extractSpanUsage(span: Span): PlaygroundUsage | null {
  if (!span || !span.attributes) return null;
  const attrs = span.attributes;

  const inTok =
    attrs['gen_ai.usage.input_tokens'] ??
    attrs['gen_ai.usage.prompt_tokens'] ??
    attrs['llm.usage.prompt_tokens'];

  const outTok =
    attrs['gen_ai.usage.output_tokens'] ??
    attrs['gen_ai.usage.completion_tokens'] ??
    attrs['llm.usage.completion_tokens'];

  const totTok =
    attrs['gen_ai.usage.total_tokens'] ??
    attrs['llm.usage.total_tokens'];

  const input_tokens = inTok !== undefined ? parseInt(String(inTok), 10) : null;
  const output_tokens = outTok !== undefined ? parseInt(String(outTok), 10) : null;
  const total_tokens = totTok !== undefined ? parseInt(String(totTok), 10) : null;

  if (input_tokens === null && output_tokens === null && total_tokens === null) {
    return null;
  }

  return {
    input_tokens: isNaN(Number(input_tokens)) ? null : input_tokens,
    output_tokens: isNaN(Number(output_tokens)) ? null : output_tokens,
    total_tokens: isNaN(Number(total_tokens)) ? null : total_tokens,
  };
}
