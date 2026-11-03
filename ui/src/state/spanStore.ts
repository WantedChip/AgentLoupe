import { create } from 'zustand';
import { ConnectionStatusType, Span } from '../types/span';

export interface SpanState {
  spans: Span[];
  runId: string | null;
  status: ConnectionStatusType;
  receivedCount: number;
  serverVersion: string | null;
  selectedSpanId: string | null;
  selectedNodeId: string | null;

  addSpan: (span: Span) => void;
  addSpans: (spans: Span[]) => void;
  setStatus: (status: ConnectionStatusType) => void;
  setRunId: (runId: string | null) => void;
  selectRun: (runId: string | null) => void;
  setServerVersion: (version: string) => void;
  selectSpan: (id: string | null) => void;
  selectNode: (id: string | null) => void;
  clearSpans: () => void;
}

export const useSpanStore = create<SpanState>((set) => ({
  spans: [],
  runId: null,
  status: 'closed',
  receivedCount: 0,
  serverVersion: null,
  selectedSpanId: null,
  selectedNodeId: null,

  addSpan: (span: Span) =>
    set((state) => {
      const existingIdx = state.spans.findIndex((s) => s.span_id === span.span_id);
      let updatedSpans: Span[];

      if (existingIdx >= 0) {
        // Update existing span in place
        updatedSpans = [...state.spans];
        updatedSpans[existingIdx] = {
          ...updatedSpans[existingIdx],
          ...span,
          // Preserve and merge events
          events: span.events || updatedSpans[existingIdx].events || [],
        };
      } else {
        // Append new span and maintain chronological ordering by start_time
        updatedSpans = [...state.spans, span].sort((a, b) => a.start_time - b.start_time);
      }

      return {
        spans: updatedSpans,
        receivedCount: state.receivedCount + 1,
        runId: state.runId || span.run_id,
      };
    }),

  addSpans: (incomingSpans: Span[]) =>
    set((state) => {
      if (!incomingSpans.length) return state;

      const spanMap = new Map<string, Span>();
      for (const s of state.spans) {
        spanMap.set(s.span_id, s);
      }

      for (const s of incomingSpans) {
        const existing = spanMap.get(s.span_id);
        if (existing) {
          spanMap.set(s.span_id, {
            ...existing,
            ...s,
            events: s.events || existing.events || [],
          });
        } else {
          spanMap.set(s.span_id, s);
        }
      }

      const mergedSpans = Array.from(spanMap.values()).sort(
        (a, b) => a.start_time - b.start_time
      );

      const latestRunId =
        state.runId || (incomingSpans[incomingSpans.length - 1]?.run_id ?? null);

      return {
        spans: mergedSpans,
        receivedCount: state.receivedCount + incomingSpans.length,
        runId: latestRunId,
      };
    }),

  setStatus: (status: ConnectionStatusType) => set({ status }),

  setRunId: (runId: string | null) => set({ runId }),

  selectRun: (runId: string | null) => set({ runId }),

  setServerVersion: (serverVersion: string) => set({ serverVersion }),

  selectSpan: (selectedSpanId: string | null) => set({ selectedSpanId }),

  selectNode: (selectedNodeId: string | null) => set({ selectedNodeId }),

  clearSpans: () =>
    set({
      spans: [],
      receivedCount: 0,
      runId: null,
      selectedSpanId: null,
      selectedNodeId: null,
    }),
}));
