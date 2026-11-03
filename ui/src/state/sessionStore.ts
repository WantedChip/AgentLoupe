import { create } from 'zustand';
import { Session } from '../types/session';
import { Span } from '../types/span';
import { isStandaloneMode } from '../lib/standaloneBundle';

export interface SessionState {
  sessions: Session[];
  activeSessionId: string | null;
  activeSession: Session | null;
  selectedTurnRunId: string | null;
  isLoading: boolean;
  error: string | null;

  fetchSessions: () => Promise<void>;
  selectSession: (sessionId: string | null) => Promise<void>;
  selectTurn: (runId: string | null) => void;
  clearSession: () => void;
  syncFromSpans: (spans: Span[]) => void;
  setSessions: (sessions: Session[]) => void;
  setActiveSession: (session: Session | null) => void;
}

export const formatSessionLabel = (session: Session): string => {
  if (session.label && session.label.trim()) {
    return session.label;
  }
  if (session.session_id.length > 16) {
    return `${session.session_id.substring(0, 16)}…`;
  }
  return session.session_id;
};

export const formatTurnDuration = (durationMs: number): string => {
  if (durationMs <= 0) return '< 1 ms';
  if (durationMs < 1000) return `${Math.round(durationMs)} ms`;
  return `${(durationMs / 1000).toFixed(2)} s`;
};

export const useSessionStore = create<SessionState>((set, get) => ({
  sessions: [],
  activeSessionId: null,
  activeSession: null,
  selectedTurnRunId: null,
  isLoading: false,
  error: null,

  fetchSessions: async () => {
    if (isStandaloneMode()) return;
    set({ isLoading: true, error: null });
    try {
      const resp = await fetch('/api/sessions');
      if (!resp.ok) {
        throw new Error(`Failed to fetch sessions: HTTP ${resp.status}`);
      }
      const data: Session[] = await resp.json();
      set({ sessions: data, isLoading: false });

      // If activeSessionId is set, refresh active session details
      const currentActiveId = get().activeSessionId;
      if (currentActiveId) {
        await get().selectSession(currentActiveId);
      }
    } catch (err: any) {
      set({ error: err?.message || 'Error fetching sessions', isLoading: false });
    }
  },

  selectSession: async (sessionId: string | null) => {
    if (!sessionId) {
      set({
        activeSessionId: null,
        activeSession: null,
        selectedTurnRunId: null,
        error: null,
      });
      return;
    }

    if (isStandaloneMode()) {
      const match = get().sessions.find((s) => s.session_id === sessionId) || null;
      set({ activeSessionId: sessionId, activeSession: match, error: null });
      return;
    }

    set({ activeSessionId: sessionId, isLoading: true, error: null });
    try {
      const resp = await fetch(`/api/sessions/${encodeURIComponent(sessionId)}`);
      if (!resp.ok) {
        throw new Error(`Failed to fetch session '${sessionId}': HTTP ${resp.status}`);
      }
      const details: Session = await resp.json();
      const currentTurn = get().selectedTurnRunId;
      const turnStillValid = details.runs?.some((r) => r.run_id === currentTurn);
      const defaultTurn = turnStillValid
        ? currentTurn
        : details.runs && details.runs.length > 0
        ? details.runs[0].run_id
        : null;

      set({
        activeSession: details,
        selectedTurnRunId: defaultTurn,
        isLoading: false,
      });
    } catch (err: any) {
      set({ error: err?.message || 'Error loading session details', isLoading: false });
    }
  },

  selectTurn: (runId: string | null) => {
    set({ selectedTurnRunId: runId });
  },

  clearSession: () => {
    set({
      activeSessionId: null,
      activeSession: null,
      selectedTurnRunId: null,
      error: null,
    });
  },

  syncFromSpans: (spans: Span[]) => {
    if (!spans || spans.length === 0) return;

    const currentSessions = [...get().sessions];
    const sessionMap = new Map<string, Session>();
    for (const s of currentSessions) {
      sessionMap.set(s.session_id, s);
    }

    let changed = false;
    for (const span of spans) {
      const sessId =
        (span.attributes?.['agentloupe.session_id'] as string) ||
        (span.attributes?.['agentloupe.session.id'] as string) ||
        (span.attributes?.['agentloupe.thread_id'] as string);

      if (sessId) {
        const label = (span.attributes?.['agentloupe.session.label'] as string) || null;
        const existing = sessionMap.get(sessId);
        if (!existing) {
          sessionMap.set(sessId, {
            session_id: sessId,
            label,
            created_at: Math.floor(span.start_time / 1_000_000),
            updated_at: Math.floor(span.start_time / 1_000_000),
            turn_count: 1,
            runs: [],
          });
          changed = true;
        } else if (label && !existing.label) {
          existing.label = label;
          changed = true;
        }
      }
    }

    if (changed) {
      const updated = Array.from(sessionMap.values()).sort(
        (a, b) => b.updated_at - a.updated_at
      );
      set({ sessions: updated });
    }
  },

  setSessions: (sessions: Session[]) => set({ sessions }),
  setActiveSession: (session: Session | null) =>
    set({
      activeSession: session,
      activeSessionId: session ? session.session_id : null,
    }),
}));
