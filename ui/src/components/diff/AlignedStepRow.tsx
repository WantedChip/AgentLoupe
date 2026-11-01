import React from 'react';
import { AlignedStep } from '../../types/diff';
import {
  classifyStepStatus,
  formatDurationDelta,
  hasStateChanges,
} from './diffHelpers';
import { StateDiffPanel } from './StateDiffPanel';
import {
  ChevronDown,
  ChevronRight,
  Clock,
  Layers,
  Database,
} from 'lucide-react';

interface AlignedStepRowProps {
  step: AlignedStep;
  isExpanded: boolean;
  onToggleExpand: (stepIndex: number) => void;
  isDivergingPoint?: boolean;
}

export const AlignedStepRow: React.FC<AlignedStepRowProps> = ({
  step,
  isExpanded,
  onToggleExpand,
  isDivergingPoint = false,
}) => {
  const status = classifyStepStatus(step);
  const hasChanges = hasStateChanges(step.state_diff);

  const formatDuration = (ms: number | null | undefined): string => {
    if (ms === null || ms === undefined || isNaN(ms)) return '—';
    if (ms < 1) return '< 1 ms';
    if (ms >= 1000) return `${(ms / 1000).toFixed(2)} s`;
    return `${ms.toFixed(1)} ms`;
  };

  const getStatusBadgeLabel = (s: string): string => {
    switch (s) {
      case 'identical':
        return 'IDENTICAL';
      case 'modified':
        return 'MODIFIED';
      case 'only_a':
        return 'ONLY IN A';
      case 'only_b':
        return 'ONLY IN B';
      default:
        return s.toUpperCase();
    }
  };

  const isOnlyA = status === 'only_a';
  const isOnlyB = status === 'only_b';

  return (
    <div
      id={`diff-step-${step.step_index}`}
      className={`aligned-step-card status-${status} ${
        isDivergingPoint ? 'is-diverging-point' : ''
      } ${isExpanded ? 'is-expanded' : ''}`}
    >
      {/* Main Aligned Step Row */}
      <div className="aligned-step-main">
        {/* Step Index & Indicator */}
        <div className="step-gutter">
          <span className="step-global-index" title={`Aligned sequence step #${step.step_index + 1}`}>
            #{step.step_index + 1}
          </span>
          {isDivergingPoint && (
            <span className="diverging-dot" title="First diverging step" />
          )}
        </div>

        {/* Side A: Run A Column */}
        <div className={`step-side step-side-a ${isOnlyB ? 'step-side-empty' : ''}`}>
          {isOnlyB ? (
            <div className="empty-step-placeholder">
              <span className="placeholder-text">— Not executed in Run A —</span>
            </div>
          ) : (
            <div className="step-node-info">
              <div className="node-title-row">
                <span className="node-step-badge">
                  A#{step.step_a !== null ? step.step_a + 1 : '?'}
                </span>
                <span className="node-name-text mono">{step.node_name}</span>
                {step.subgraph_scope && (
                  <span className="node-scope-tag" title={`Subgraph: ${step.subgraph_scope}`}>
                    <Layers size={11} />
                    <span>{step.subgraph_scope}</span>
                  </span>
                )}
              </div>

              <div className="step-meta-row">
                <span className="step-timing mono" title="Duration in Run A">
                  <Clock size={11} />
                  <span>{formatDuration(step.duration_a_ms)}</span>
                </span>
                {step.checkpoint_id_a && (
                  <span className="step-checkpoint-id mono stat-sub" title={`Checkpoint A: ${step.checkpoint_id_a}`}>
                    <Database size={11} />
                    <span>cp:{step.checkpoint_id_a.slice(0, 8)}…</span>
                  </span>
                )}
              </div>
            </div>
          )}
        </div>

        {/* Center: Status Badge, Timing Delta, & Expand Control */}
        <div className="step-center-divider">
          <div className="status-badge-container">
            <span className={`diff-status-badge badge-${status}`}>
              {getStatusBadgeLabel(status)}
            </span>
          </div>

          <div
            className={`timing-delta mono ${
              step.duration_diff_ms && Math.abs(step.duration_diff_ms) > 10
                ? step.duration_diff_ms > 0
                  ? 'delta-slower'
                  : 'delta-faster'
                : 'delta-neutral'
            }`}
            title="Timing delta (Run B - Run A)"
          >
            {formatDurationDelta(step.duration_diff_ms)}
          </div>

          <button
            type="button"
            className={`diff-expand-btn ${isExpanded ? 'active' : ''} ${
              !hasChanges ? 'no-changes' : ''
            }`}
            onClick={() => onToggleExpand(step.step_index)}
            title={
              hasChanges
                ? isExpanded
                  ? 'Collapse state diff'
                  : 'Expand state mutations'
                : 'View state details (identical)'
            }
            aria-expanded={isExpanded}
          >
            {isExpanded ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
            <span>
              {hasChanges
                ? `State Diff (${(step.state_diff?.keys_added?.length || 0) +
                    (step.state_diff?.keys_removed?.length || 0) +
                    Object.keys(step.state_diff?.keys_modified || {}).length} mutations)`
                : 'State (clean)'}
            </span>
          </button>
        </div>

        {/* Side B: Run B Column */}
        <div className={`step-side step-side-b ${isOnlyA ? 'step-side-empty' : ''}`}>
          {isOnlyA ? (
            <div className="empty-step-placeholder">
              <span className="placeholder-text">— Not executed in Run B —</span>
            </div>
          ) : (
            <div className="step-node-info">
              <div className="node-title-row">
                <span className="node-step-badge">
                  B#{step.step_b !== null ? step.step_b + 1 : '?'}
                </span>
                <span className="node-name-text mono">{step.node_name}</span>
                {step.subgraph_scope && (
                  <span className="node-scope-tag" title={`Subgraph: ${step.subgraph_scope}`}>
                    <Layers size={11} />
                    <span>{step.subgraph_scope}</span>
                  </span>
                )}
              </div>

              <div className="step-meta-row">
                <span className="step-timing mono" title="Duration in Run B">
                  <Clock size={11} />
                  <span>{formatDuration(step.duration_b_ms)}</span>
                </span>
                {step.checkpoint_id_b && (
                  <span className="step-checkpoint-id mono stat-sub" title={`Checkpoint B: ${step.checkpoint_id_b}`}>
                    <Database size={11} />
                    <span>cp:{step.checkpoint_id_b.slice(0, 8)}…</span>
                  </span>
                )}
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Accordion Expand Drawer for State Mutations */}
      {isExpanded && (
        <div className="step-expand-drawer">
          <StateDiffPanel stateDiff={step.state_diff} nodeName={step.node_name} />
        </div>
      )}
    </div>
  );
};
