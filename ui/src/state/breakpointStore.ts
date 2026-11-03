import { create } from 'zustand';
import { Span } from '../types/span';
import { BreakpointRequest } from '../types/fork';
import { isStandaloneMode } from '../lib/standaloneBundle';

export interface BreakpointState {
  breakpoints: Set<string>;
  loading: boolean;
  error: string | null;

  fetchBreakpoints: () => Promise<void>;
  setBreakpoint: (nodeName: string) => Promise<void>;
  removeBreakpoint: (nodeName: string) => Promise<void>;
  toggleBreakpoint: (nodeName: string) => Promise<void>;
  clearBreakpoints: () => Promise<void>;
  isBreakpoint: (nodeName: string) => boolean;
}

export const useBreakpointStore = create<BreakpointState>((set, get) => ({
  breakpoints: new Set<string>(),
  loading: false,
  error: null,

  fetchBreakpoints: async () => {
    if (isStandaloneMode()) return;
    set({ loading: true, error: null });
    try {
      const resp = await fetch('/api/breakpoints');
      if (resp.ok) {
        const data = await resp.json();
        const bps = new Set<string>(data.breakpoints || []);
        set({ breakpoints: bps, loading: false });
      } else {
        set({ loading: false, error: `Failed to fetch breakpoints (${resp.status})` });
      }
    } catch (err: any) {
      set({ loading: false, error: err?.message || 'Network error fetching breakpoints' });
    }
  },

  setBreakpoint: async (nodeName: string) => {
    if (isStandaloneMode()) return;
    const cleanName = nodeName.trim();
    if (!cleanName) return;

    // Optimistic update
    set((state) => {
      const updated = new Set(state.breakpoints);
      updated.add(cleanName);
      return { breakpoints: updated };
    });

    try {
      const req: BreakpointRequest = { node_name: cleanName, action: 'set' };
      const resp = await fetch('/api/breakpoints', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(req),
      });
      if (resp.ok) {
        const data = await resp.json();
        set({ breakpoints: new Set(data.breakpoints || []) });
      }
    } catch (err: any) {
      console.error('Failed to set breakpoint:', err);
    }
  },

  removeBreakpoint: async (nodeName: string) => {
    if (isStandaloneMode()) return;
    const cleanName = nodeName.trim();
    if (!cleanName) return;

    // Optimistic update
    set((state) => {
      const updated = new Set(state.breakpoints);
      updated.delete(cleanName);
      return { breakpoints: updated };
    });

    try {
      const req: BreakpointRequest = { node_name: cleanName, action: 'remove' };
      const resp = await fetch('/api/breakpoints', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(req),
      });
      if (resp.ok) {
        const data = await resp.json();
        set({ breakpoints: new Set(data.breakpoints || []) });
      }
    } catch (err: any) {
      console.error('Failed to remove breakpoint:', err);
    }
  },

  toggleBreakpoint: async (nodeName: string) => {
    if (isStandaloneMode()) return;
    const cleanName = nodeName.trim();
    if (!cleanName) return;

    const currentBps = get().breakpoints;
    if (currentBps.has(cleanName)) {
      await get().removeBreakpoint(cleanName);
    } else {
      await get().setBreakpoint(cleanName);
    }
  },

  clearBreakpoints: async () => {
    if (isStandaloneMode()) return;
    set({ breakpoints: new Set<string>() });
    try {
      const req: BreakpointRequest = { action: 'clear' };
      await fetch('/api/breakpoints', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(req),
      });
    } catch (err: any) {
      console.error('Failed to clear breakpoints:', err);
    }
  },

  isBreakpoint: (nodeName: string) => {
    return get().breakpoints.has(nodeName.trim());
  },
}));

/**
 * Pure helper to check if a node has a breakpoint set.
 */
export function hasBreakpoint(breakpoints: Set<string>, nodeName: string | null | undefined): boolean {
  if (!nodeName) return false;
  return breakpoints.has(nodeName.trim());
}

/**
 * Pure helper to extract forked_from_run_id lineage from spans or a single span.
 */
export function extractForkLineage(spanOrSpans: Span | Span[] | null | undefined): string | null {
  if (!spanOrSpans) return null;
  if (Array.isArray(spanOrSpans)) {
    for (const s of spanOrSpans) {
      const forkedFrom = s.attributes?.['agentloupe.forked_from_run_id'];
      if (forkedFrom) return String(forkedFrom);
    }
    return null;
  }
  return (spanOrSpans.attributes?.['agentloupe.forked_from_run_id'] as string) || null;
}
