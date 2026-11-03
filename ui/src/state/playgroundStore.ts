import { create } from 'zustand';
import { Span } from '../types/span';
import {
  PlaygroundMessage,
  PlaygroundRequest,
  PlaygroundResponse,
  PlaygroundUsage,
  MessageRole,
  isPlaygroundEligible,
  extractSpanMessages,
  extractSpanParameters,
  extractSpanCompletion,
  extractSpanLatency,
  extractSpanUsage,
} from '../types/playground';
import { refirePlayground } from '../components/playground/api';

export interface PlaygroundStoreState {
  isOpen: boolean;
  selectedSpan: Span | null;
  runId: string | null;

  // Working / Editable Parameters
  model: string;
  provider: string;
  temperature: number | '' | null;
  maxTokens: number | '' | null;
  topP: number | '' | null;
  baseUrl: string;
  apiKey: string;

  // Working / Editable Messages
  messages: PlaygroundMessage[];

  // Immutable Original Snapshot (captured from trace)
  originalModel: string;
  originalProvider: string;
  originalTemperature: number | null;
  originalMaxTokens: number | null;
  originalTopP: number | null;
  originalMessages: PlaygroundMessage[];
  originalCompletion: string | null;
  originalLatencyMs: number | null;
  originalUsage: PlaygroundUsage | null;

  // Re-fire Execution State
  isSubmitting: boolean;
  response: PlaygroundResponse | null;
  error: string | null;

  // Actions
  openPlayground: (span: Span, runId?: string) => void;
  closePlayground: () => void;
  setModel: (model: string) => void;
  setProvider: (provider: string) => void;
  setTemperature: (temp: number | '' | null) => void;
  setMaxTokens: (tokens: number | '' | null) => void;
  setTopP: (topP: number | '' | null) => void;
  setBaseUrl: (baseUrl: string) => void;
  setApiKey: (apiKey: string) => void;
  setMessages: (messages: PlaygroundMessage[]) => void;
  updateMessage: (index: number, updates: Partial<PlaygroundMessage>) => void;
  addMessage: (role?: MessageRole, content?: string) => void;
  removeMessage: (index: number) => void;
  moveMessage: (index: number, direction: 'up' | 'down') => void;
  resetToOriginal: () => void;
  refire: () => Promise<PlaygroundResponse | null>;
  clearError: () => void;
}

export const usePlaygroundStore = create<PlaygroundStoreState>((set, get) => ({
  isOpen: false,
  selectedSpan: null,
  runId: null,

  model: 'gpt-4o',
  provider: 'openai',
  temperature: null,
  maxTokens: null,
  topP: null,
  baseUrl: '',
  apiKey: '',
  messages: [],

  originalModel: 'gpt-4o',
  originalProvider: 'openai',
  originalTemperature: null,
  originalMaxTokens: null,
  originalTopP: null,
  originalMessages: [],
  originalCompletion: null,
  originalLatencyMs: null,
  originalUsage: null,

  isSubmitting: false,
  response: null,
  error: null,

  openPlayground: (span: Span, explicitRunId?: string) => {
    if (!span || !isPlaygroundEligible(span)) {
      console.warn('Cannot open Playground for non-chat span:', span?.name);
      return;
    }

    const targetRunId = explicitRunId || span.run_id || (span.attributes?.['agentloupe.run_id'] as string) || span.trace_id;

    // Extract exact original messages & parameters from the span
    const extractedMsgs = extractSpanMessages(span);
    const initialMsgs =
      extractedMsgs.length > 0
        ? extractedMsgs.map((m) => ({ ...m }))
        : [{ role: 'user', content: '' }];

    const originalSnapshotMsgs = initialMsgs.map((m) => ({ ...m }));

    const params = extractSpanParameters(span);
    const originalCompletion = extractSpanCompletion(span);
    const originalLatency = extractSpanLatency(span);
    const originalUsage = extractSpanUsage(span);

    set({
      isOpen: true,
      selectedSpan: span,
      runId: targetRunId,

      // Editable draft initialized to original values
      model: params.model,
      provider: params.provider,
      temperature: params.temperature,
      maxTokens: params.max_tokens,
      topP: params.top_p,
      baseUrl: '',
      apiKey: '',
      messages: initialMsgs,

      // Stored original snapshot
      originalModel: params.model,
      originalProvider: params.provider,
      originalTemperature: params.temperature,
      originalMaxTokens: params.max_tokens,
      originalTopP: params.top_p,
      originalMessages: originalSnapshotMsgs,
      originalCompletion,
      originalLatencyMs: originalLatency,
      originalUsage,

      // Execution status
      isSubmitting: false,
      response: null,
      error: null,
    });
  },

  closePlayground: () => {
    set({ isOpen: false });
  },

  setModel: (model: string) => set({ model }),
  setProvider: (provider: string) => set({ provider }),
  setTemperature: (temperature) => set({ temperature }),
  setMaxTokens: (maxTokens) => set({ maxTokens }),
  setTopP: (topP) => set({ topP }),
  setBaseUrl: (baseUrl: string) => set({ baseUrl }),
  setApiKey: (apiKey: string) => set({ apiKey }),

  setMessages: (messages: PlaygroundMessage[]) => set({ messages: messages.map((m) => ({ ...m })) }),

  updateMessage: (index: number, updates: Partial<PlaygroundMessage>) => {
    const { messages } = get();
    if (index < 0 || index >= messages.length) return;
    const updated = [...messages];
    updated[index] = { ...updated[index], ...updates };
    set({ messages: updated });
  },

  addMessage: (role: MessageRole = 'user', content: string = '') => {
    const { messages } = get();
    set({ messages: [...messages, { role, content }] });
  },

  removeMessage: (index: number) => {
    const { messages } = get();
    if (index < 0 || index >= messages.length) return;
    // Keep at least one message
    if (messages.length <= 1) {
      set({ messages: [{ role: 'user', content: '' }] });
      return;
    }
    const updated = messages.filter((_, i) => i !== index);
    set({ messages: updated });
  },

  moveMessage: (index: number, direction: 'up' | 'down') => {
    const { messages } = get();
    const targetIndex = direction === 'up' ? index - 1 : index + 1;
    if (index < 0 || index >= messages.length || targetIndex < 0 || targetIndex >= messages.length) {
      return;
    }
    const updated = [...messages];
    const temp = updated[index];
    updated[index] = updated[targetIndex];
    updated[targetIndex] = temp;
    set({ messages: updated });
  },

  resetToOriginal: () => {
    const {
      originalModel,
      originalProvider,
      originalTemperature,
      originalMaxTokens,
      originalTopP,
      originalMessages,
    } = get();

    set({
      model: originalModel,
      provider: originalProvider,
      temperature: originalTemperature,
      maxTokens: originalMaxTokens,
      topP: originalTopP,
      baseUrl: '',
      apiKey: '',
      messages: originalMessages.map((m) => ({ ...m })),
      error: null,
    });
  },

  refire: async () => {
    const {
      selectedSpan,
      runId,
      model,
      provider,
      temperature,
      maxTokens,
      topP,
      baseUrl,
      apiKey,
      messages,
      isSubmitting,
    } = get();

    if (!selectedSpan || !runId || isSubmitting) {
      return null;
    }

    set({ isSubmitting: true, error: null });

    const requestPayload: PlaygroundRequest = {
      model: model || undefined,
      provider: provider || undefined,
      temperature: typeof temperature === 'number' ? temperature : undefined,
      max_tokens: typeof maxTokens === 'number' ? maxTokens : undefined,
      top_p: typeof topP === 'number' ? topP : undefined,
      base_url: baseUrl.trim() ? baseUrl.trim() : undefined,
      api_key: apiKey.trim() ? apiKey.trim() : undefined,
      messages: messages.map((m) => ({ ...m })),
    };

    try {
      const resp = await refirePlayground(runId, selectedSpan.span_id, requestPayload);
      set({ response: resp, isSubmitting: false, error: null });
      return resp;
    } catch (err: any) {
      const errMsg = err?.message || 'Playground re-fire failed';
      set({ error: errMsg, isSubmitting: false });
      return null;
    }
  },

  clearError: () => set({ error: null }),
}));
