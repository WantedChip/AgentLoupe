import { create } from 'zustand';
import { SearchResult, SearchResponse } from '../types/search';
import { fetchSearchResults, SearchOptions } from '../components/search/api';
import { useSpanStore } from './spanStore';
import { useSelectionStore } from './selectionStore';
import { useSessionStore } from './sessionStore';

export interface SearchState {
  isOpen: boolean;
  query: string;
  activeCategory: string | null;
  scopeToCurrentRun: boolean;
  results: SearchResult[];
  total: number;
  selectedIndex: number;
  isLoading: boolean;
  error: string | null;

  // Actions
  openSearch: (options?: { initialQuery?: string; scopeToRun?: boolean }) => void;
  closeSearch: () => void;
  setQuery: (query: string) => void;
  setCategory: (category: string | null) => void;
  setScopeToCurrentRun: (scope: boolean) => void;
  toggleScopeToCurrentRun: () => void;
  setSelectedIndex: (index: number) => void;
  selectNextResult: () => void;
  selectPreviousResult: () => void;
  executeSearch: (immediate?: boolean) => Promise<void>;
  selectResult: (result: SearchResult) => void;
  clearSearch: () => void;
}

// Module-level debounce timer and abort controller
let debounceTimer: ReturnType<typeof setTimeout> | null = null;
let currentAbortController: AbortController | null = null;
const DEBOUNCE_DELAY_MS = 250;

export const useSearchStore = create<SearchState>((set, get) => ({
  isOpen: false,
  query: '',
  activeCategory: null,
  scopeToCurrentRun: false,
  results: [],
  total: 0,
  selectedIndex: -1,
  isLoading: false,
  error: null,

  openSearch: (options) => {
    const initialQuery = options?.initialQuery !== undefined ? options.initialQuery : get().query;
    const scope = options?.scopeToRun !== undefined ? options.scopeToRun : get().scopeToCurrentRun;

    set({
      isOpen: true,
      query: initialQuery,
      scopeToCurrentRun: scope,
      error: null,
      selectedIndex: get().results.length > 0 ? 0 : -1,
    });

    if (initialQuery.trim()) {
      get().executeSearch(true);
    }
  },

  closeSearch: () => {
    if (debounceTimer) {
      clearTimeout(debounceTimer);
      debounceTimer = null;
    }
    if (currentAbortController) {
      currentAbortController.abort();
      currentAbortController = null;
    }
    set({
      isOpen: false,
      isLoading: false,
    });
  },

  setQuery: (query: string) => {
    set({ query });

    if (debounceTimer) {
      clearTimeout(debounceTimer);
      debounceTimer = null;
    }

    if (!query.trim()) {
      if (currentAbortController) {
        currentAbortController.abort();
        currentAbortController = null;
      }
      set({
        results: [],
        total: 0,
        selectedIndex: -1,
        isLoading: false,
        error: null,
      });
      return;
    }

    set({ isLoading: true, error: null });

    debounceTimer = setTimeout(() => {
      get().executeSearch(true);
    }, DEBOUNCE_DELAY_MS);
  },

  setCategory: (category: string | null) => {
    const nextCat = category === 'all' || !category ? null : category;
    set({ activeCategory: nextCat });

    if (get().query.trim()) {
      get().executeSearch(true);
    }
  },

  setScopeToCurrentRun: (scope: boolean) => {
    set({ scopeToCurrentRun: scope });
    if (get().query.trim()) {
      get().executeSearch(true);
    }
  },

  toggleScopeToCurrentRun: () => {
    const nextScope = !get().scopeToCurrentRun;
    set({ scopeToCurrentRun: nextScope });
    if (get().query.trim()) {
      get().executeSearch(true);
    }
  },

  setSelectedIndex: (selectedIndex: number) => {
    const { results } = get();
    if (results.length === 0) {
      set({ selectedIndex: -1 });
      return;
    }
    const clamped = Math.max(0, Math.min(selectedIndex, results.length - 1));
    set({ selectedIndex: clamped });
  },

  selectNextResult: () => {
    const { results, selectedIndex } = get();
    if (results.length === 0) return;
    const nextIndex = selectedIndex >= results.length - 1 ? 0 : selectedIndex + 1;
    set({ selectedIndex: nextIndex });
  },

  selectPreviousResult: () => {
    const { results, selectedIndex } = get();
    if (results.length === 0) return;
    const prevIndex = selectedIndex <= 0 ? results.length - 1 : selectedIndex - 1;
    set({ selectedIndex: prevIndex });
  },

  executeSearch: async (_immediate = false) => {
    const { query, activeCategory, scopeToCurrentRun } = get();
    const cleanQuery = query.trim();

    if (!cleanQuery) {
      set({
        results: [],
        total: 0,
        selectedIndex: -1,
        isLoading: false,
        error: null,
      });
      return;
    }

    // Cancel existing in-flight request
    if (currentAbortController) {
      currentAbortController.abort();
    }
    const controller = new AbortController();
    currentAbortController = controller;

    set({ isLoading: true, error: null });

    // Determine target run ID if scoped to current run
    let targetRunId: string | null = null;
    if (scopeToCurrentRun) {
      targetRunId =
        useSpanStore.getState().runId ||
        useSessionStore.getState().selectedTurnRunId ||
        null;
    }

    const options: SearchOptions = {
      runId: targetRunId,
      category: activeCategory,
      limit: 50,
      signal: controller.signal,
    };

    try {
      const response: SearchResponse = await fetchSearchResults(cleanQuery, options);

      // Verify that this is still the active request
      if (currentAbortController === controller) {
        set({
          results: response.results,
          total: response.total,
          selectedIndex: response.results.length > 0 ? 0 : -1,
          isLoading: false,
          error: null,
        });
      }
    } catch (err: any) {
      if (err?.name === 'AbortError') {
        // Ignored aborted in-flight requests
        return;
      }
      if (currentAbortController === controller) {
        set({
          isLoading: false,
          error: err?.message || 'Error executing search',
        });
      }
    }
  },

  selectResult: (result: SearchResult) => {
    if (!result) return;

    // 1. Select the target run
    if (result.run_id) {
      useSpanStore.getState().selectRun(result.run_id);
      useSpanStore.getState().setRunId(result.run_id);

      // If session store has an active session with this run, select the turn
      const sessionStore = useSessionStore.getState();
      if (sessionStore.selectedTurnRunId !== result.run_id) {
        sessionStore.selectTurn(result.run_id);
      }
    }

    // 2. Select the matching span in selection store (and span store)
    if (result.span_id) {
      useSelectionStore.getState().selectSpan(result.span_id);
    }

    // 3. Scroll and focus the matching span row in the timeline view
    if (typeof window !== 'undefined') {
      setTimeout(() => {
        const rowId = `timeline-row-${result.span_id}`;
        const rowEl =
          document.getElementById(rowId) ||
          document.querySelector(`[data-span-id="${result.span_id}"]`);

        if (rowEl) {
          rowEl.scrollIntoView({ behavior: 'smooth', block: 'center' });
          if (typeof (rowEl as HTMLElement).focus === 'function') {
            (rowEl as HTMLElement).focus();
          }
        }
      }, 60);
    }

    // 4. Dismiss modal
    get().closeSearch();
  },

  clearSearch: () => {
    if (debounceTimer) {
      clearTimeout(debounceTimer);
      debounceTimer = null;
    }
    if (currentAbortController) {
      currentAbortController.abort();
      currentAbortController = null;
    }
    set({
      query: '',
      results: [],
      total: 0,
      selectedIndex: -1,
      isLoading: false,
      error: null,
    });
  },
}));
