import { create } from 'zustand';
import {
  AnomalyFlag,
  DecisionRationale,
  SpanDetailsResponse,
  extractRationaleFromSpan,
} from '../types/anomalies';
import { Span } from '../types/span';
import { useSpanStore } from './spanStore';
import { isStandaloneMode } from '../lib/standaloneBundle';

export interface AnomalyState {
  anomalies: AnomalyFlag[];
  rationales: DecisionRationale[];
  isLoading: boolean;
  error: string | null;
  activeRunId: string | null;

  fetchForRun: (runId: string) => Promise<void>;
  fetchSpanDetails: (spanId: string) => Promise<SpanDetailsResponse | null>;
  addAnomaly: (flag: AnomalyFlag) => void;
  addRationale: (rationale: DecisionRationale) => void;
  hydrateFromBundle: (anomalies: AnomalyFlag[], rationales: DecisionRationale[]) => void;
  syncFromSpans: (spans: Span[]) => void;
  clear: () => void;
}

export const useAnomalyStore = create<AnomalyState>((set, get) => ({
  anomalies: [],
  rationales: [],
  isLoading: false,
  error: null,
  activeRunId: null,

  fetchForRun: async (runId: string) => {
    if (!runId || isStandaloneMode()) return;

    set({ isLoading: true, error: null, activeRunId: runId });

    try {
      const [anomaliesRes, rationalesRes] = await Promise.all([
        fetch(`/api/runs/${encodeURIComponent(runId)}/anomalies`).catch(() => null),
        fetch(`/api/runs/${encodeURIComponent(runId)}/rationales`).catch(() => null),
      ]);

      let incomingAnomalies: AnomalyFlag[] = [];
      if (anomaliesRes && anomaliesRes.ok) {
        incomingAnomalies = await anomaliesRes.json();
      }

      let incomingRationales: DecisionRationale[] = [];
      if (rationalesRes && rationalesRes.ok) {
        incomingRationales = await rationalesRes.json();
      }

      set((state) => {
        // Merge anomalies by id
        const anomalyMap = new Map<string, AnomalyFlag>();
        for (const a of state.anomalies) {
          if (a.run_id === runId) anomalyMap.set(a.id, a);
        }
        for (const a of incomingAnomalies) {
          anomalyMap.set(a.id, a);
        }

        // Merge rationales by span_id
        const rationaleMap = new Map<string, DecisionRationale>();
        for (const r of state.rationales) {
          if (r.run_id === runId) rationaleMap.set(r.span_id, r);
        }
        for (const r of incomingRationales) {
          rationaleMap.set(r.span_id, r);
        }

        return {
          anomalies: Array.from(anomalyMap.values()),
          rationales: Array.from(rationaleMap.values()),
          isLoading: false,
          error: null,
        };
      });
    } catch (err: any) {
      set({
        isLoading: false,
        error: err?.message || 'Failed loading anomalies and rationales',
      });
    }
  },

  fetchSpanDetails: async (spanId: string) => {
    if (!spanId) return null;
    if (isStandaloneMode()) {
      const store = get();
      const span = useSpanStore.getState().spans.find((s) => s.span_id === spanId);
      if (!span) return null;
      const rationale = store.rationales.find((r) => r.span_id === spanId) || null;
      const flags = store.anomalies.filter((a) => a.span_id === spanId);
      return {
        ...span,
        rationale,
        anomalies: flags,
        anomaly_flags: flags,
      };
    }
    try {
      const res = await fetch(`/api/spans/${encodeURIComponent(spanId)}/details`);
      if (!res.ok) return null;
      const details: SpanDetailsResponse = await res.json();

      set((state) => {
        let updatedAnomalies = state.anomalies;
        let updatedRationales = state.rationales;

        if (details.rationale) {
          const rMap = new Map<string, DecisionRationale>(
            state.rationales.map((r) => [r.span_id, r])
          );
          rMap.set(details.rationale.span_id, details.rationale);
          updatedRationales = Array.from(rMap.values());
        }

        const flags = details.anomalies || details.anomaly_flags || [];
        if (flags.length > 0) {
          const aMap = new Map<string, AnomalyFlag>(
            state.anomalies.map((a) => [a.id, a])
          );
          for (const f of flags) {
            aMap.set(f.id, f);
          }
          updatedAnomalies = Array.from(aMap.values());
        }

        return {
          anomalies: updatedAnomalies,
          rationales: updatedRationales,
        };
      });

      return details;
    } catch {
      return null;
    }
  },

  addAnomaly: (flag: AnomalyFlag) =>
    set((state) => {
      const idx = state.anomalies.findIndex((a) => a.id === flag.id);
      if (idx >= 0) {
        const next = [...state.anomalies];
        next[idx] = flag;
        return { anomalies: next };
      }
      return { anomalies: [...state.anomalies, flag] };
    }),

  addRationale: (rationale: DecisionRationale) =>
    set((state) => {
      const idx = state.rationales.findIndex((r) => r.span_id === rationale.span_id);
      if (idx >= 0) {
        const next = [...state.rationales];
        next[idx] = rationale;
        return { rationales: next };
      }
      return { rationales: [...state.rationales, rationale] };
    }),

  hydrateFromBundle: (anomalies: AnomalyFlag[], rationales: DecisionRationale[]) =>
    set({
      anomalies: anomalies || [],
      rationales: rationales || [],
      isLoading: false,
      error: null,
    }),

  syncFromSpans: (spans: Span[]) => {
    if (!spans || spans.length === 0) return;

    set((state) => {
      const rationaleMap = new Map<string, DecisionRationale>(
        state.rationales.map((r) => [r.span_id, r])
      );

      let hasNew = false;
      for (const span of spans) {
        if (!rationaleMap.has(span.span_id)) {
          const extracted = extractRationaleFromSpan(span);
          if (extracted) {
            rationaleMap.set(span.span_id, extracted);
            hasNew = true;
          }
        }
      }

      if (!hasNew) return state;

      return {
        rationales: Array.from(rationaleMap.values()),
      };
    });
  },

  clear: () =>
    set({
      anomalies: [],
      rationales: [],
      isLoading: false,
      error: null,
      activeRunId: null,
    }),
}));

// Two-way subscription to spanStore for automatic fetching & extraction
useSpanStore.subscribe((spanState, prevState) => {
  if (isStandaloneMode()) return;
  const currentRunId = spanState.runId;
  const store = useAnomalyStore.getState();

  // Run ID changed or established
  if (currentRunId && currentRunId !== store.activeRunId) {
    store.fetchForRun(currentRunId);
  }

  // Spans updated: extract any inline rationales
  if (spanState.spans !== prevState.spans && spanState.spans.length > 0) {
    store.syncFromSpans(spanState.spans);
  }
});
