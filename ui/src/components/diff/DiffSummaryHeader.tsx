import React from 'react';
import { RunDiff } from '../../types/diff';
import {
  ArrowLeftRight,
  CheckCircle2,
  AlertTriangle,
  RefreshCw,
  ChevronsUpDown,
  ChevronsDownUp,
} from 'lucide-react';

interface DiffSummaryHeaderProps {
  availableRuns: string[];
  runA: string;
  runB: string;
  onSelectRunA: (runId: string) => void;
  onSelectRunB: (runId: string) => void;
  onSwapRuns: () => void;
  onRefreshDiff: () => void;
  isLoading: boolean;
  diff: RunDiff | null;
  onExpandAll: () => void;
  onCollapseAll: () => void;
  allExpanded: boolean;
}

export const DiffSummaryHeader: React.FC<DiffSummaryHeaderProps> = ({
  availableRuns,
  runA,
  runB,
  onSelectRunA,
  onSelectRunB,
  onSwapRuns,
  onRefreshDiff,
  isLoading,
  diff,
  onExpandAll,
  onCollapseAll,
  allExpanded,
}) => {
  return (
    <div className="diff-header-container">
      {/* Top Bar: Run Selectors & Comparison Actions */}
      <div className="diff-run-selectors-bar">
        <div className="run-selector-group">
          <label className="selector-label" htmlFor="diff-run-a-select">
            <span className="run-tag run-tag-a">Run A (Baseline)</span>
          </label>
          <div className="selector-input-wrap">
            {availableRuns.length > 0 ? (
              <select
                id="diff-run-a-select"
                className="diff-run-select mono"
                value={runA}
                onChange={(e) => onSelectRunA(e.target.value)}
              >
                <option value="">— Select baseline run —</option>
                {availableRuns.map((r) => (
                  <option key={`a-${r}`} value={r}>
                    {r}
                  </option>
                ))}
              </select>
            ) : null}
            <input
              type="text"
              className="diff-run-input mono"
              placeholder="or enter run_id..."
              value={runA}
              onChange={(e) => onSelectRunA(e.target.value)}
              aria-label="Run A ID"
            />
          </div>
        </div>

        {/* Swap Runs Button */}
        <button
          type="button"
          className="diff-swap-btn"
          onClick={onSwapRuns}
          title="Swap Run A and Run B"
          aria-label="Swap Run A and Run B"
        >
          <ArrowLeftRight size={16} />
        </button>

        <div className="run-selector-group">
          <label className="selector-label" htmlFor="diff-run-b-select">
            <span className="run-tag run-tag-b">Run B (Comparison)</span>
          </label>
          <div className="selector-input-wrap">
            {availableRuns.length > 0 ? (
              <select
                id="diff-run-b-select"
                className="diff-run-select mono"
                value={runB}
                onChange={(e) => onSelectRunB(e.target.value)}
              >
                <option value="">— Select comparison run —</option>
                {availableRuns.map((r) => (
                  <option key={`b-${r}`} value={r}>
                    {r}
                  </option>
                ))}
              </select>
            ) : null}
            <input
              type="text"
              className="diff-run-input mono"
              placeholder="or enter run_id..."
              value={runB}
              onChange={(e) => onSelectRunB(e.target.value)}
              aria-label="Run B ID"
            />
          </div>
        </div>

        {/* Compare / Refresh Button */}
        <button
          type="button"
          className={`diff-compare-btn ${isLoading ? 'is-loading' : ''}`}
          onClick={onRefreshDiff}
          disabled={!runA.trim() || !runB.trim() || isLoading}
          title="Re-query diff"
        >
          <RefreshCw size={14} className={isLoading ? 'animate-spin' : ''} />
          <span>{isLoading ? 'Comparing…' : 'Compare Runs'}</span>
        </button>
      </div>

      {/* Summary Metrics & Identical Badge */}
      {diff && (
        <div className="diff-summary-bar">
          <div className="summary-left">
            {diff.is_identical ? (
              <div className="identical-runs-badge">
                <CheckCircle2 size={16} />
                <span className="badge-text">IDENTICAL RUNS</span>
                <span className="badge-desc">
                  Both runs executed identical nodes with matching states and outputs.
                </span>
              </div>
            ) : (
              <div className="diverged-runs-badge">
                <AlertTriangle size={16} />
                <span className="badge-text">RUNS DIVERGED</span>
                <span className="badge-desc">
                  Execution sequences or states differ between runs.
                </span>
              </div>
            )}
          </div>

          <div className="summary-metrics">
            <div className="metric-pill pill-aligned" title="Total aligned steps in comparison">
              <span className="metric-count">{diff.summary.aligned_steps_count}</span>
              <span className="metric-label">Aligned Steps</span>
            </div>

            <div className="metric-pill pill-identical" title="Steps that executed identical node & state">
              <span className="metric-count">{diff.summary.identical_steps_count}</span>
              <span className="metric-label">Identical</span>
            </div>

            {diff.summary.modified_steps_count > 0 && (
              <div className="metric-pill pill-modified" title="Steps with modified state mutations or duration">
                <span className="metric-count">{diff.summary.modified_steps_count}</span>
                <span className="metric-label">Modified</span>
              </div>
            )}

            {diff.summary.only_a_steps_count > 0 && (
              <div className="metric-pill pill-only-a" title="Steps executed only in Run A">
                <span className="metric-count">{diff.summary.only_a_steps_count}</span>
                <span className="metric-label">Only in A</span>
              </div>
            )}

            {diff.summary.only_b_steps_count > 0 && (
              <div className="metric-pill pill-only-b" title="Steps executed only in Run B">
                <span className="metric-count">{diff.summary.only_b_steps_count}</span>
                <span className="metric-label">Only in B</span>
              </div>
            )}
          </div>

          {/* Expand/Collapse All State Diffs */}
          {diff.aligned_steps.length > 0 && (
            <div className="diff-expand-controls">
              {allExpanded ? (
                <button
                  type="button"
                  className="diff-expand-all-btn"
                  onClick={onCollapseAll}
                  title="Collapse all state diff drawers"
                >
                  <ChevronsDownUp size={14} />
                  <span>Collapse All</span>
                </button>
              ) : (
                <button
                  type="button"
                  className="diff-expand-all-btn"
                  onClick={onExpandAll}
                  title="Expand all state diff drawers"
                >
                  <ChevronsUpDown size={14} />
                  <span>Expand All</span>
                </button>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
