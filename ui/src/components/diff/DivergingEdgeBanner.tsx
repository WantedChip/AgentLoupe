import React from 'react';
import { DivergingEdge } from '../../types/diff';
import { formatDivergingEdge } from './diffHelpers';
import { GitFork, CornerDownRight } from 'lucide-react';

interface DivergingEdgeBannerProps {
  edge: DivergingEdge | null;
  onJumpToStep?: (stepIndex: number) => void;
}

export const DivergingEdgeBanner: React.FC<DivergingEdgeBannerProps> = ({
  edge,
  onJumpToStep,
}) => {
  if (!edge) return null;

  const desc = formatDivergingEdge(edge);
  const targetStep = edge.step_index_a ?? edge.step_index_b ?? 0;

  return (
    <div className="diverging-edge-banner" role="alert">
      <div className="banner-icon-container">
        <GitFork size={20} className="banner-fork-icon" />
      </div>

      <div className="banner-content">
        <div className="banner-header-row">
          <span className="banner-badge">FIRST DIVERGING EDGE</span>
          <span className="banner-source-node">
            Branch source: <code>{edge.source_node || 'START'}</code>
          </span>
        </div>

        <p className="banner-description">{desc}</p>

        <div className="banner-branches">
          <div className="banner-branch-item branch-a">
            <span className="branch-label">Run A branched to:</span>
            <span className="branch-target mono">
              {edge.target_node_a || 'END'}
            </span>
            {edge.step_index_a !== null && (
              <span className="branch-step-tag">Step #{edge.step_index_a + 1}</span>
            )}
          </div>

          <div className="banner-branch-item branch-b">
            <span className="branch-label">Run B branched to:</span>
            <span className="branch-target mono">
              {edge.target_node_b || 'END'}
            </span>
            {edge.step_index_b !== null && (
              <span className="branch-step-tag">Step #{edge.step_index_b + 1}</span>
            )}
          </div>
        </div>
      </div>

      {onJumpToStep && (
        <button
          type="button"
          className="banner-jump-btn"
          onClick={() => onJumpToStep(targetStep)}
          title={`Scroll to diverging step`}
        >
          <span>View step</span>
          <CornerDownRight size={14} />
        </button>
      )}
    </div>
  );
};
