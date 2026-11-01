import { useState, useMemo, useCallback } from 'react';
import { Span } from '../../types/span';

export interface TimelineRowItem {
  span: Span;
  depth: number;
  treeOrder: number;
  hasChildren: boolean;
  isExpanded: boolean;
  childCount: number;
  isOrphan: boolean;
  isInFlight: boolean;
  durationMs: number;
  startOffsetMs: number;
  leftPercent: number;
  widthPercent: number;
}

export interface TimeTick {
  percent: number;
  timeMs: number;
  label: string;
}

export interface TimelineLayoutResult {
  rows: TimelineRowItem[];
  minStartTimeMs: number;
  maxEndTimeMs: number;
  totalDurationMs: number;
  timeTicks: TimeTick[];
  runs: string[];
  collapsedIds: Set<string>;
  toggleExpand: (spanId: string) => void;
  expandAll: () => void;
  collapseAll: () => void;
}

export interface BuildTimelineLayoutOptions {
  collapsedIds?: Set<string>;
  nowMs?: number;
}

/**
 * Normalizes timestamps (which may arrive as nanoseconds, milliseconds, or seconds)
 * to milliseconds since epoch.
 */
export function toMs(ts: number | null | undefined): number {
  if (!ts) return 0;
  if (ts > 1e14) return ts / 1_000_000; // Nanoseconds -> ms
  if (ts > 1e11) return ts;             // Milliseconds
  return ts * 1000;                     // Seconds -> ms
}

/**
 * Formats a duration in milliseconds for labels and ticks.
 */
export function formatDuration(durationMs: number): string {
  if (durationMs < 1) return '< 1 ms';
  if (durationMs < 1000) return `${Math.round(durationMs)} ms`;
  return `${(durationMs / 1000).toFixed(2)} s`;
}

/**
 * Formats a timestamp in milliseconds into a concise HH:MM:SS.mmm string.
 */
export function formatTimestamp(ms: number): string {
  if (!ms) return '';
  const date = new Date(ms);
  const pad = (n: number, z = 2) => ('00' + n).slice(-z);
  return `${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}.${pad(date.getMilliseconds(), 3)}`;
}

/**
 * Pure function that calculates hierarchical tree structure, time bounds,
 * and proportional bar metrics for a list of spans.
 */
export function buildTimelineLayout(
  filteredSpans: Span[],
  options: BuildTimelineLayoutOptions = {}
): {
  rows: TimelineRowItem[];
  minStartTimeMs: number;
  maxEndTimeMs: number;
  totalDurationMs: number;
  timeTicks: TimeTick[];
} {
  const { collapsedIds = new Set(), nowMs = Date.now() } = options;

  if (filteredSpans.length === 0) {
    return {
      rows: [],
      minStartTimeMs: 0,
      maxEndTimeMs: 0,
      totalDurationMs: 0,
      timeTicks: [],
    };
  }

  const spanMap = new Map<string, Span>();
  for (const s of filteredSpans) {
    spanMap.set(s.span_id, s);
  }

  // 1. Calculate global time bounds across all spans
  let minStart = Infinity;
  let maxEnd = -Infinity;

  for (const s of filteredSpans) {
    const start = toMs(s.start_time);
    if (start < minStart) minStart = start;

    const isInFlight =
      s.end_time == null ||
      s.end_time === 0 ||
      (s.status === 'UNSET' && (s.end_time === s.start_time || s.end_time == null));

    const end = isInFlight
      ? Math.max(nowMs, start + 1)
      : Math.max(start, toMs(s.end_time));

    if (end > maxEnd) maxEnd = end;
  }

  if (minStart === Infinity) minStart = nowMs;
  if (maxEnd === -Infinity || maxEnd <= minStart) maxEnd = minStart + 1;

  const totalDuration = Math.max(1, maxEnd - minStart);

  // 2. Build tree hierarchy (parent -> children)
  const childrenMap = new Map<string, Span[]>();
  const rootSpans: Span[] = [];
  const orphanSet = new Set<string>();

  for (const s of filteredSpans) {
    if (s.parent_span_id && spanMap.has(s.parent_span_id)) {
      let childList = childrenMap.get(s.parent_span_id);
      if (!childList) {
        childList = [];
        childrenMap.set(s.parent_span_id, childList);
      }
      childList.push(s);
    } else {
      // Missing parent (orphan) or root span
      if (s.parent_span_id && !spanMap.has(s.parent_span_id)) {
        orphanSet.add(s.span_id);
      }
      rootSpans.push(s);
    }
  }

  // Sort roots and each children list by start_time ascending
  const compareSpans = (a: Span, b: Span) => {
    const diff = toMs(a.start_time) - toMs(b.start_time);
    if (diff !== 0) return diff;
    return a.span_id.localeCompare(b.span_id);
  };

  rootSpans.sort(compareSpans);
  for (const list of childrenMap.values()) {
    list.sort(compareSpans);
  }

  // Precompute total descendant count for each span
  const descendantCountMap = new Map<string, number>();
  const computeDescendants = (spanId: string): number => {
    const children = childrenMap.get(spanId) || [];
    let count = children.length;
    for (const child of children) {
      count += computeDescendants(child.span_id);
    }
    descendantCountMap.set(spanId, count);
    return count;
  };
  for (const root of rootSpans) {
    computeDescendants(root.span_id);
  }

  // 3. Hierarchical DFS traversal to assign depth, treeOrder, and proportional bar metrics
  const resultRows: TimelineRowItem[] = [];
  let treeOrderCounter = 0;
  const MIN_BAR_PERCENT = 0.6; // Ensures small or 0-duration spans remain visible

  const traverse = (span: Span, depth: number) => {
    const spanStartMs = toMs(span.start_time);
    const isInFlight =
      span.end_time == null ||
      span.end_time === 0 ||
      (span.status === 'UNSET' && (span.end_time === span.start_time || span.end_time == null));

    const spanEndMs = isInFlight
      ? Math.max(nowMs, spanStartMs + 1)
      : Math.max(spanStartMs, toMs(span.end_time));

    const durationMs = Math.max(0, spanEndMs - spanStartMs);
    const startOffsetMs = Math.max(0, spanStartMs - minStart);

    const leftPercent = Math.max(0, Math.min(100, (startOffsetMs / totalDuration) * 100));
    const rawWidthPercent = (durationMs / totalDuration) * 100;
    const widthPercent = Math.min(100 - leftPercent, Math.max(MIN_BAR_PERCENT, rawWidthPercent));

    const children = childrenMap.get(span.span_id) || [];
    const hasChildren = children.length > 0;
    const isExpanded = !collapsedIds.has(span.span_id);
    const childCount = descendantCountMap.get(span.span_id) || 0;
    const isOrphan = orphanSet.has(span.span_id);

    resultRows.push({
      span,
      depth,
      treeOrder: treeOrderCounter++,
      hasChildren,
      isExpanded,
      childCount,
      isOrphan,
      isInFlight,
      durationMs,
      startOffsetMs,
      leftPercent,
      widthPercent,
    });

    // If expanded, traverse children
    if (isExpanded && hasChildren) {
      for (const child of children) {
        traverse(child, depth + 1);
      }
    }
  };

  for (const root of rootSpans) {
    traverse(root, 0);
  }

  // 4. Generate time axis ticks at 0%, 25%, 50%, 75%, 100%
  const ticks: TimeTick[] = [0, 25, 50, 75, 100].map((percent) => {
    const timeMs = (totalDuration * percent) / 100;
    return {
      percent,
      timeMs,
      label: formatDuration(timeMs),
    };
  });

  return {
    rows: resultRows,
    minStartTimeMs: minStart,
    maxEndTimeMs: maxEnd,
    totalDurationMs: totalDuration,
    timeTicks: ticks,
  };
}

export function useTimelineLayout(
  spans: Span[],
  selectedRunId?: string | null
): TimelineLayoutResult {
  const [collapsedIds, setCollapsedIds] = useState<Set<string>>(new Set());

  // Distinct list of run IDs across all spans
  const runs = useMemo(() => {
    const set = new Set<string>();
    for (const span of spans) {
      if (span.run_id) set.add(span.run_id);
    }
    return Array.from(set);
  }, [spans]);

  // Filter spans by selected run ID (if specified and not 'all')
  const filteredSpans = useMemo(() => {
    if (!selectedRunId || selectedRunId === 'all') {
      return spans;
    }
    return spans.filter((s) => s.run_id === selectedRunId);
  }, [spans, selectedRunId]);

  const toggleExpand = useCallback((spanId: string) => {
    setCollapsedIds((prev) => {
      const next = new Set(prev);
      if (next.has(spanId)) {
        next.delete(spanId);
      } else {
        next.add(spanId);
      }
      return next;
    });
  }, []);

  const expandAll = useCallback(() => {
    setCollapsedIds(new Set());
  }, []);

  const collapseAll = useCallback(() => {
    // Collapse all spans that have children
    const spanMap = new Map<string, Span>(filteredSpans.map((s) => [s.span_id, s]));
    const parentIds = new Set<string>();
    for (const s of filteredSpans) {
      if (s.parent_span_id && spanMap.has(s.parent_span_id)) {
        parentIds.add(s.parent_span_id);
      }
    }
    setCollapsedIds(parentIds);
  }, [filteredSpans]);

  const { rows, minStartTimeMs, maxEndTimeMs, totalDurationMs, timeTicks } = useMemo(() => {
    return buildTimelineLayout(filteredSpans, { collapsedIds });
  }, [filteredSpans, collapsedIds]);

  return {
    rows,
    minStartTimeMs,
    maxEndTimeMs,
    totalDurationMs,
    timeTicks,
    runs,
    collapsedIds,
    toggleExpand,
    expandAll,
    collapseAll,
  };
}
