import { create } from 'zustand';
import { Span } from '../types/span';

export type PlaybackSpeed = 1 | 2 | 5;

export interface ReplayState {
  cursorIndex: number; // 1-based position representing count of revealed spans (1 to totalSpans)
  isPlaying: boolean;
  speed: PlaybackSpeed;
  totalSpans: number;

  setTotalSpans: (total: number) => void;
  setCursorIndex: (index: number) => void;
  stepForward: () => void;
  stepBackward: () => void;
  play: () => void;
  pause: () => void;
  togglePlay: () => void;
  setSpeed: (speed: PlaybackSpeed) => void;
  resetToStart: () => void;
  jumpToEnd: () => void;
}

/**
 * Pure helper to clamp cursor position within [1, total].
 */
export function clampCursor(index: number, total: number): number {
  if (total <= 0) return 0;
  return Math.max(1, Math.min(index, total));
}

/**
 * Derives the active subset of spans revealed up to the playback cursor.
 */
export function getVisibleSpans(spans: Span[], cursorIndex: number): Span[] {
  if (!spans || spans.length === 0) return [];
  if (cursorIndex <= 0) return spans;
  if (cursorIndex >= spans.length) return spans;
  return spans.slice(0, cursorIndex);
}

/**
 * Checks whether any span in the run was imported from a recorded replay bundle.
 */
export function isReplayedRun(spans: Span[], runId?: string | null): boolean {
  if (!spans || spans.length === 0) return false;
  const targetSpans = runId ? spans.filter((s) => s.run_id === runId) : spans;
  return targetSpans.some(
    (s) => s.attributes?.['agentloupe.source'] === 'replayed'
  );
}

export const useReplayStore = create<ReplayState>((set, get) => ({
  cursorIndex: 0,
  isPlaying: false,
  speed: 1,
  totalSpans: 0,

  setTotalSpans: (total: number) =>
    set((state) => {
      if (total <= 0) {
        return { totalSpans: 0, cursorIndex: 0, isPlaying: false };
      }
      // If cursor was at the previous end or uninitialized, advance to the new end
      const shouldStickToEnd =
        state.cursorIndex === 0 || state.cursorIndex >= state.totalSpans;
      const newCursor = shouldStickToEnd ? total : clampCursor(state.cursorIndex, total);
      return { totalSpans: total, cursorIndex: newCursor };
    }),

  setCursorIndex: (index: number) =>
    set((state) => ({
      cursorIndex: clampCursor(index, state.totalSpans),
    })),

  stepForward: () =>
    set((state) => {
      if (state.totalSpans <= 0) return state;
      const next = Math.min(state.cursorIndex + 1, state.totalSpans);
      const isNowAtEnd = next >= state.totalSpans;
      return {
        cursorIndex: next,
        isPlaying: isNowAtEnd ? false : state.isPlaying,
      };
    }),

  stepBackward: () =>
    set((state) => {
      if (state.totalSpans <= 0) return state;
      const prev = Math.max(1, state.cursorIndex - 1);
      return {
        cursorIndex: prev,
        isPlaying: false, // User manual step pauses auto-play
      };
    }),

  play: () =>
    set((state) => {
      if (state.totalSpans <= 0) return state;
      // If at end, loop back to start
      const startCursor =
        state.cursorIndex >= state.totalSpans ? 1 : state.cursorIndex;
      return { cursorIndex: startCursor, isPlaying: true };
    }),

  pause: () => set({ isPlaying: false }),

  togglePlay: () => {
    const { isPlaying, play, pause } = get();
    if (isPlaying) {
      pause();
    } else {
      play();
    }
  },

  setSpeed: (speed: PlaybackSpeed) => set({ speed }),

  resetToStart: () =>
    set((state) => ({
      cursorIndex: state.totalSpans > 0 ? 1 : 0,
      isPlaying: false,
    })),

  jumpToEnd: () =>
    set((state) => ({
      cursorIndex: state.totalSpans,
      isPlaying: false,
    })),
}));
