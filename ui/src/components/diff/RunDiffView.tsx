import React, { useState, useEffect, useMemo, useCallback } from 'react';
import { RunDiff } from '../../types/diff';
import { Span } from '../../types/span';
import {
  getAvailableRunIds,
  toggleStepExpansion,
  expandAllSteps,
  collapseAllSteps,
} from './diffHelpers';
import { DiffSummaryHeader } from './DiffSummaryHeader';
import { DivergingEdgeBanner } from './DivergingEdgeBanner';
import { AlignedStepRow } from './AlignedStepRow';
import {
  GitCompare,
  AlertCircle,
  Layers,
} from 'lucide-react';

interface RunDiffViewProps {
  spans: Span[];
  activeRunId?: string | null;
  initialRunA?: string | null;
  initialRunB?: string | null;
}

export const RunDiffView: React.FC<RunDiffViewProps> = ({
  spans,
  activeRunId,
  initialRunA,
  initialRunB,
}) => {
  const availableRuns = useMemo(() => getAvailableRunIds(spans), [spans]);

  // Default run A and B from available runs if possible
  const [runA, setRunA] = useState<string>(() => {
    if (initialRunA) return initialRunA;
    if (availableRuns.length >= 2) return availableRuns[1];
    if (availableRuns.length === 1) return availableRuns[0];
    return activeRunId || '';
  });

  const [runB, setRunB] = useState<string>(() => {
    if (initialRunB) return initialRunB;
    if (availableRuns.length >= 2) return availableRuns[0];
    return activeRunId || '';
  });

  // Update runA and runB when initialRunA or initialRunB change
  useEffect(() => {
    if (initialRunA) setRunA(initialRunA);
  }, [initialRunA]);

  useEffect(() => {
    if (initialRunB) setRunB(initialRunB);
  }, [initialRunB]);

  // Automatically update selected runs if spans change and runA/B are unset
  useEffect(() => {
    if (!runA && availableRuns.length > 0) {
      if (availableRuns.length >= 2) {
        setRunA(availableRuns[1]);
        setRunB(availableRuns[0]);
      } else {
        setRunA(availableRuns[0]);
      }
    }
  }, [availableRuns, runA]);

  const [diff, setDiff] = useState<RunDiff | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [expandedIndices, setExpandedIndices] = useState<Set<number>>(new Set());

  // Fetch diff from backend API
  const fetchDiff = useCallback(async (a: string, b: string) => {
    const cleanA = a.trim();
    const cleanB = b.trim();

    if (!cleanA || !cleanB) {
      setDiff(null);
      setErrorMessage(null);
      return;
    }

    setIsLoading(true);
    setErrorMessage(null);

    try {
      const resp = await fetch(
        `/api/runs/diff?a=${encodeURIComponent(cleanA)}&b=${encodeURIComponent(cleanB)}`
      );

      if (!resp.ok) {
        let errText = `HTTP ${resp.status} ${resp.statusText}`;
        try {
          const errJson = await resp.json();
          if (errJson.detail) {
            errText = typeof errJson.detail === 'string' ? errJson.detail : JSON.stringify(errJson.detail);
          }
        } catch {
          // fallback to status text
        }
        throw new Error(errText);
      }

      const data: RunDiff = await resp.json();
      setDiff(data);
      // Reset expanded drawers on new comparison
      setExpandedIndices(new Set());
    } catch (err: any) {
      setDiff(null);
      setErrorMessage(err.message || 'Failed to fetch diff between runs');
    } finally {
      setIsLoading(false);
    }
  }, []);

  // Fetch automatically when runA and runB change and are distinct and valid
  useEffect(() => {
    if (runA.trim() && runB.trim()) {
      fetchDiff(runA, runB);
    }
  }, [runA, runB, fetchDiff]);

  // Actions
  const handleSwap = () => {
    const nextA = runB;
    const nextB = runA;
    setRunA(nextA);
    setRunB(nextB);
  };

  const handleToggleExpand = (stepIndex: number) => {
    setExpandedIndices((prev) => toggleStepExpansion(prev, stepIndex));
  };

  const handleExpandAll = () => {
    if (diff) {
      setExpandedIndices(expandAllSteps(diff.aligned_steps));
    }
  };

  const handleCollapseAll = () => {
    setExpandedIndices(collapseAllSteps());
  };

  const handleJumpToStep = (stepIndex: number) => {
    // Open the step
    setExpandedIndices((prev) => {
      const next = new Set(prev);
      next.add(stepIndex);
      return next;
    });

    // Scroll element into view
    setTimeout(() => {
      const el = document.getElementById(`diff-step-${stepIndex}`);
      if (el) {
        el.scrollIntoView({ behavior: 'smooth', block: 'center' });
      }
    }, 50);
  };

  const allExpanded = Boolean(
    diff &&
      diff.aligned_steps.length > 0 &&
      expandedIndices.size === diff.aligned_steps.length
  );

  // Diverging step index
  const divergingStepIndex = diff?.first_diverging_edge
    ? diff.first_diverging_edge.step_index_a ??
      diff.first_diverging_edge.step_index_b ??
      null
    : null;

  return (
    <div className="run-diff-container">
      {/* Diff Header Bar */}
      <DiffSummaryHeader
        availableRuns={availableRuns}
        runA={runA}
        runB={runB}
        onSelectRunA={setRunA}
        onSelectRunB={setRunB}
        onSwapRuns={handleSwap}
        onRefreshDiff={() => fetchDiff(runA, runB)}
        isLoading={isLoading}
        diff={diff}
        onExpandAll={handleExpandAll}
        onCollapseAll={handleCollapseAll}
        allExpanded={allExpanded}
      />

      {/* Prominent Callout Banner for Earliest Diverging Edge */}
      {diff && diff.first_diverging_edge && (
        <DivergingEdgeBanner
          edge={diff.first_diverging_edge}
          onJumpToStep={handleJumpToStep}
        />
      )}

      {/* Content Area */}
      {errorMessage ? (
        <div className="diff-error-state" role="alert">
          <AlertCircle size={28} className="diff-error-icon" />
          <div className="diff-error-content">
            <h3 className="diff-error-title">Comparison Failed</h3>
            <p className="diff-error-desc">{errorMessage}</p>
            <p className="diff-error-help">
              Ensure both run IDs exist in the AgentLoupe storage. You can load previously saved runs via the "Load Run" button in the header.
            </p>
            <button
              type="button"
              className="diff-retry-btn"
              onClick={() => fetchDiff(runA, runB)}
            >
              Retry Comparison
            </button>
          </div>
        </div>
      ) : !runA.trim() || !runB.trim() ? (
        <div className="diff-empty-state">
          <GitCompare size={48} className="empty-icon animate-pulse" />
          <div className="empty-title">Select two runs to compare</div>
          <p className="empty-desc">
            Choose baseline Run A and comparison Run B from the selectors above,
            or enter their run IDs. You can load run bundles (.loupe.json) via "Load Run".
          </p>
        </div>
      ) : isLoading && !diff ? (
        <div className="diff-loading-state">
          <GitCompare size={36} className="empty-icon animate-spin" />
          <div className="empty-title">Comparing execution runs...</div>
          <p className="empty-desc">
            Aligning node execution sequences and calculating state mutations.
          </p>
        </div>
      ) : diff ? (
        <div className="diff-steps-container">
          {/* Table Header: Column Labels */}
          <div className="diff-table-header">
            <div className="col-gutter">#</div>
            <div className="col-side col-side-a">
              <span className="col-label">Run A: <code className="mono">{diff.run_a_id}</code></span>
            </div>
            <div className="col-center">
              <span className="col-label">Alignment & Divergence</span>
            </div>
            <div className="col-side col-side-b">
              <span className="col-label">Run B: <code className="mono">{diff.run_b_id}</code></span>
            </div>
          </div>

          {/* Side-by-side Aligned Steps */}
          {diff.aligned_steps.length === 0 ? (
            <div className="diff-empty-steps">
              <Layers size={24} className="stat-muted" />
              <span>No execution steps recorded in either run.</span>
            </div>
          ) : (
            <div className="aligned-steps-list">
              {diff.aligned_steps.map((step) => {
                const isDiverging =
                  divergingStepIndex !== null &&
                  (step.step_a === divergingStepIndex ||
                    step.step_b === divergingStepIndex ||
                    step.step_index === divergingStepIndex);

                return (
                  <AlignedStepRow
                    key={`step-${step.step_index}-${step.node_name}`}
                    step={step}
                    isExpanded={expandedIndices.has(step.step_index)}
                    onToggleExpand={handleToggleExpand}
                    isDivergingPoint={isDiverging}
                  />
                );
              })}
            </div>
          )}
        </div>
      ) : null}
    </div>
  );
};
