import { create } from 'zustand';
import { Span } from '../types/span';
import { useSpanStore } from './spanStore';
import { getNodeIdentity } from '../components/graph/deriveGraph';

export interface SelectionState {
  selectedSpanId: string | null;
  selectedNodeId: string | null;
  isInspectorOpen: boolean;

  selectSpan: (id: string | null) => void;
  selectNode: (id: string | null) => void;
  clearSelection: () => void;
  toggleInspector: () => void;
  setInspectorOpen: (open: boolean) => void;
}

/**
 * Pure selection resolution helper.
 * Resolves the active span from an array of spans by selectedSpanId,
 * or by selectedNodeId (finding the most recent/in-flight span for that node).
 */
export function resolveSelectedSpan(
  spans: Span[],
  selectedSpanId: string | null,
  selectedNodeId: string | null
): Span | null {
  if (!spans || spans.length === 0) return null;

  // 1. Direct span ID match
  if (selectedSpanId) {
    const directSpan = spans.find((s) => s.span_id === selectedSpanId);
    if (directSpan) return directSpan;
  }

  // 2. Resolve by selectedNodeId
  if (selectedNodeId) {
    // Check if the nodeId itself is a span_id
    const directSpanById = spans.find((s) => s.span_id === selectedNodeId);
    if (directSpanById) return directSpanById;

    // Filter spans whose derived component identity matches selectedNodeId
    const matchingSpans = spans.filter((s) => {
      try {
        const identity = getNodeIdentity(s);
        if (identity.id === selectedNodeId) return true;
      } catch {
        // Fallback matching if getNodeIdentity throws on partial/corrupted span
      }

      const explicitNodeName = s.attributes?.['agentloupe.node.name'];
      if (explicitNodeName && (selectedNodeId === `node:${explicitNodeName}` || selectedNodeId === explicitNodeName)) {
        return true;
      }

      if (s.name && (selectedNodeId === `span:${s.name}` || selectedNodeId === s.name)) {
        return true;
      }

      return false;
    });

    if (matchingSpans.length > 0) {
      // Return most recent or in-flight span for that node
      return [...matchingSpans].sort((a, b) => {
        // Prioritize in-flight spans (end_time === null)
        if (a.end_time === null && b.end_time !== null) return -1;
        if (a.end_time !== null && b.end_time === null) return 1;
        return b.start_time - a.start_time;
      })[0];
    }
  }

  return null;
}

export const useSelectionStore = create<SelectionState>((set) => ({
  selectedSpanId: null,
  selectedNodeId: null,
  isInspectorOpen: true, // Docked by default per locked decision

  selectSpan: (id: string | null) => {
    set((state) => ({
      selectedSpanId: id,
      // Automatically open drawer when an item is selected
      isInspectorOpen: id !== null ? true : state.isInspectorOpen,
    }));
    // Sync with spanStore if needed
    if (useSpanStore.getState().selectedSpanId !== id) {
      useSpanStore.setState({ selectedSpanId: id });
    }
  },

  selectNode: (id: string | null) => {
    set((state) => ({
      selectedNodeId: id,
      // Automatically open drawer when a node is selected
      isInspectorOpen: id !== null ? true : state.isInspectorOpen,
    }));
    // Sync with spanStore if needed
    if (useSpanStore.getState().selectedNodeId !== id) {
      useSpanStore.setState({ selectedNodeId: id });
    }
  },

  clearSelection: () => {
    set({
      selectedSpanId: null,
      selectedNodeId: null,
    });
    if (useSpanStore.getState().selectedSpanId !== null) {
      useSpanStore.setState({ selectedSpanId: null });
    }
    if (useSpanStore.getState().selectedNodeId !== null) {
      useSpanStore.setState({ selectedNodeId: null });
    }
  },

  toggleInspector: () => {
    set((state) => ({ isInspectorOpen: !state.isInspectorOpen }));
  },

  setInspectorOpen: (open: boolean) => {
    set({ isInspectorOpen: open });
  },
}));

// Two-way synchronization with spanStore
useSpanStore.subscribe((state) => {
  if (useSelectionStore.getState().selectedSpanId !== state.selectedSpanId) {
    useSelectionStore.setState({
      selectedSpanId: state.selectedSpanId,
      isInspectorOpen: state.selectedSpanId !== null ? true : useSelectionStore.getState().isInspectorOpen,
    });
  }
  if (useSelectionStore.getState().selectedNodeId !== state.selectedNodeId) {
    useSelectionStore.setState({
      selectedNodeId: state.selectedNodeId,
      isInspectorOpen: state.selectedNodeId !== null ? true : useSelectionStore.getState().isInspectorOpen,
    });
  }
});
