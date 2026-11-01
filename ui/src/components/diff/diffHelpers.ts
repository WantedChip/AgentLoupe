/**
 * Pure helper functions and utilities for the Run Diff UI (v0.3.5).
 */

import { AlignedStep, DivergingEdge, StateDiff } from '../../types/diff';
import { Span } from '../../types/span';

/**
 * Extracts unique, non-empty run IDs from the provided spans.
 * Preserves discovery order with newest/latest runs first.
 */
export function getAvailableRunIds(spans: Span[]): string[] {
  const seen = new Set<string>();
  const runs: string[] = [];

  for (let i = spans.length - 1; i >= 0; i--) {
    const runId = spans[i].run_id;
    if (runId && !seen.has(runId)) {
      seen.add(runId);
      runs.push(runId);
    }
  }

  return runs;
}

/**
 * Normalizes and classifies the status of an aligned execution step.
 */
export function classifyStepStatus(
  step: Pick<AlignedStep, 'status'>
): 'identical' | 'modified' | 'only_a' | 'only_b' {
  const s = (step.status || '').toLowerCase().trim();
  if (s === 'identical') return 'identical';
  if (s === 'modified') return 'modified';
  if (s === 'only_a') return 'only_a';
  if (s === 'only_b') return 'only_b';
  return 'modified';
}

/**
 * Formats duration delta (in milliseconds) with human-readable sign and precision.
 * e.g. +14.2 ms, -5.0 ms, 0 ms, +1.24 s
 */
export function formatDurationDelta(deltaMs: number | null | undefined): string {
  if (deltaMs === null || deltaMs === undefined || isNaN(deltaMs)) {
    return '—';
  }

  if (Math.abs(deltaMs) < 0.1) {
    return '0 ms';
  }

  const sign = deltaMs > 0 ? '+' : '';
  const abs = Math.abs(deltaMs);

  if (abs >= 1000) {
    return `${sign}${(deltaMs / 1000).toFixed(2)} s`;
  }

  return `${sign}${deltaMs.toFixed(1)} ms`;
}

/**
 * Checks whether a StateDiff contains any additions, deletions, or modifications.
 */
export function hasStateChanges(diff: StateDiff | null | undefined): boolean {
  if (!diff) return false;
  return (
    (Array.isArray(diff.keys_added) && diff.keys_added.length > 0) ||
    (Array.isArray(diff.keys_removed) && diff.keys_removed.length > 0) ||
    (diff.keys_modified && Object.keys(diff.keys_modified).length > 0)
  );
}

/**
 * Formats arbitrary state values into readable strings for diff inspection.
 */
export function formatStateValue(value: any): string {
  if (value === undefined) return 'undefined';
  if (value === null) return 'null';
  if (typeof value === 'string') return value;
  if (typeof value === 'number' || typeof value === 'boolean') return String(value);

  try {
    return JSON.stringify(value, null, 2);
  } catch {
    return String(value);
  }
}

/**
 * Formats a DivergingEdge into a prominent, readable explanation text.
 */
export function formatDivergingEdge(edge: DivergingEdge | null | undefined): string {
  if (!edge) return '';
  if (edge.description) return edge.description;

  const source = edge.source_node || 'START';
  const targetA = edge.target_node_a || 'END';
  const targetB = edge.target_node_b || 'END';

  return `Runs diverged after "${source}": Run A transitioned to "${targetA}" while Run B transitioned to "${targetB}".`;
}

/**
 * Pure helper to toggle expand/collapse state for an aligned step index.
 */
export function toggleStepExpansion(
  expandedSet: Set<number>,
  stepIndex: number
): Set<number> {
  const next = new Set(expandedSet);
  if (next.has(stepIndex)) {
    next.delete(stepIndex);
  } else {
    next.add(stepIndex);
  }
  return next;
}

/**
 * Pure helper to expand all steps that have state changes.
 */
export function expandAllSteps(steps: AlignedStep[]): Set<number> {
  const all = new Set<number>();
  for (const step of steps) {
    all.add(step.step_index);
  }
  return all;
}

/**
 * Pure helper to collapse all steps.
 */
export function collapseAllSteps(): Set<number> {
  return new Set<number>();
}
