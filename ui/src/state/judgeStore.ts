import { create } from 'zustand';
import { JudgeConfigDto, JudgeResultDto } from '../types/judge';
import { useSpanStore } from './spanStore';
import { isStandaloneMode } from '../lib/standaloneBundle';

export interface JudgeState {
  config: JudgeConfigDto | null;
  isLoadingConfig: boolean;
  evaluatingSpanId: string | null;
  error: string | null;
  lastResult: JudgeResultDto | null;

  fetchConfig: () => Promise<void>;
  evaluateSpan: (
    traceId: string,
    spanId: string,
    options?: { judge_name?: string; rubric?: string; model?: string }
  ) => Promise<JudgeResultDto | null>;
  clearError: () => void;
}

export const useJudgeStore = create<JudgeState>((set) => ({
  config: null,
  isLoadingConfig: false,
  evaluatingSpanId: null,
  error: null,
  lastResult: null,

  fetchConfig: async () => {
    if (isStandaloneMode()) {
      set({
        config: {
          enabled: false,
          available_judges: [],
          default_judge: null,
          configured_judges: [],
        },
      });
      return;
    }

    set({ isLoadingConfig: true });
    try {
      const res = await fetch('/api/judge/config');
      if (res.ok) {
        const data: JudgeConfigDto = await res.json();
        set({ config: data, isLoadingConfig: false });
      } else {
        set({ isLoadingConfig: false });
      }
    } catch {
      set({ isLoadingConfig: false });
    }
  },

  evaluateSpan: async (traceId: string, spanId: string, options) => {
    if (isStandaloneMode()) {
      set({ error: 'LLM Judge evaluation is disabled in offline standalone export mode.' });
      return null;
    }

    set({ evaluatingSpanId: spanId, error: null });

    try {
      const res = await fetch(`/api/traces/${encodeURIComponent(traceId)}/spans/${encodeURIComponent(spanId)}/judge`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(options || {}),
      });

      if (!res.ok) {
        let errMsg = `Evaluation failed (${res.status})`;
        try {
          const errData = await res.json();
          if (errData && errData.detail) {
            errMsg = errData.detail;
          }
        } catch {
          // ignore json parse failure
        }
        set({ evaluatingSpanId: null, error: errMsg });
        return null;
      }

      const data = await res.json();
      const result: JudgeResultDto = data.result;

      // Add child span to global spanStore
      if (data.span) {
        useSpanStore.getState().addSpan(data.span);
      }

      set({ evaluatingSpanId: null, lastResult: result, error: null });
      return result;
    } catch (err: any) {
      const errMsg = err?.message || 'Network error executing judge evaluation';
      set({ evaluatingSpanId: null, error: errMsg });
      return null;
    }
  },

  clearError: () => set({ error: null }),
}));
