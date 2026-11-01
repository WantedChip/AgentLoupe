import React, { memo, useMemo } from 'react';
import { Handle, Position, NodeProps } from '@xyflow/react';
import { Bot, Cpu, Wrench, GitFork, Circle, AlertCircle, Clock, AlertTriangle, GitBranch } from 'lucide-react';
import { GraphNode } from './deriveGraph';
import { SpanCategory } from '../timeline/SpanBadge';
import { useAnomalyStore } from '../../state/anomalyStore';
import {
  getAnomaliesForNode,
  getAnomaliesForSpan,
  getHighestSeverity,
  formatFlagTypeLabel,
  extractRationaleFromSpan,
  AnomalyFlag,
} from '../../types/anomalies';

export function formatNodeDuration(ms: number): string {
  if (!ms || ms < 1) return '< 1 ms';
  if (ms < 1000) return `${Math.round(ms)} ms`;
  return `${(ms / 1000).toFixed(2)} s`;
}

function getCategoryIcon(category: SpanCategory) {
  switch (category) {
    case 'llm':
      return <Cpu size={12} />;
    case 'tool':
      return <Wrench size={12} />;
    case 'agent':
      return <Bot size={12} />;
    case 'chain':
      return <GitFork size={12} />;
    default:
      return <Circle size={12} />;
  }
}

function getCategoryBadgeClass(category: SpanCategory): string {
  switch (category) {
    case 'llm':
      return 'badge-llm';
    case 'tool':
      return 'badge-tool';
    case 'agent':
      return 'badge-agent';
    case 'chain':
      return 'badge-chain';
    default:
      return 'badge-span';
  }
}

export const NodeCardComponent: React.FC<NodeProps<GraphNode>> = ({ data, selected }) => {
  const isHorizontal = data.direction === 'LR';
  const targetPosition = isHorizontal ? Position.Left : Position.Top;
  const sourcePosition = isHorizontal ? Position.Right : Position.Bottom;

  const anomaliesList = useAnomalyStore((state) => state.anomalies);
  const rationalesList = useAnomalyStore((state) => state.rationales);

  const nodeAnomalies = useMemo(() => {
    const directMatches = getAnomaliesForNode(data.id, data.label, anomaliesList);
    const spanMatches = (data.spans || []).flatMap((s) => getAnomaliesForSpan(s, anomaliesList));
    const merged = new Map<string, AnomalyFlag>();
    for (const a of directMatches) merged.set(a.id, a);
    for (const a of spanMatches) merged.set(a.id, a);
    return Array.from(merged.values());
  }, [data.id, data.label, data.spans, anomaliesList]);

  const hasAnomaly = nodeAnomalies.length > 0;
  const highestSeverity = getHighestSeverity(nodeAnomalies);

  const nodeRationale = useMemo(() => {
    for (const s of data.spans || []) {
      const fromStore = rationalesList.find((r) => r.span_id === s.span_id);
      if (fromStore) return fromStore;
      const extracted = extractRationaleFromSpan(s);
      if (extracted) return extracted;
    }
    return null;
  }, [data.spans, rationalesList]);

  const cardClasses = [
    'graph-node-card',
    selected ? 'graph-node-selected' : '',
    data.isActive ? 'graph-node-active' : '',
    data.hasError ? 'graph-node-error' : '',
    hasAnomaly ? (highestSeverity === 'critical' ? 'node-anomaly-critical' : 'node-anomaly-warning') : '',
  ]
    .filter(Boolean)
    .join(' ');

  return (
    <div className={cardClasses} data-node-id={data.id}>
      {/* React Flow Input Handle */}
      <Handle
        type="target"
        position={targetPosition}
        id="target"
        className="node-handle target-handle"
      />

      {/* Card Header: Category Badge + Status Indicators */}
      <div className="node-card-header">
        <div className={`node-category-badge ${getCategoryBadgeClass(data.category)}`}>
          {getCategoryIcon(data.category)}
          <span>{data.category.toUpperCase()}</span>
        </div>

        <div className="node-card-badges">
          {/* Decision Rationale indicator */}
          {nodeRationale && (
            <span
              className="node-rationale-badge"
              title={`Decision: ${nodeRationale.reason}${nodeRationale.selected_edge ? ` -> ${nodeRationale.selected_edge}` : ''}`}
            >
              <GitBranch size={11} />
            </span>
          )}

          {/* Anomaly badge */}
          {hasAnomaly && (
            <span
              className={`node-anomaly-badge anomaly-${highestSeverity || 'warning'}`}
              title={nodeAnomalies.map((a) => `[${a.severity.toUpperCase()}] ${formatFlagTypeLabel(a.flag_type)}: ${a.detail_text}`).join('\n')}
            >
              <AlertTriangle size={11} style={{ marginRight: 2 }} />
              <span>
                {nodeAnomalies[0].flag_type === 'runaway_loop'
                  ? `x${Math.round(nodeAnomalies[0].metric_value ?? data.callCount)}`
                  : 'SPIKE'}
              </span>
            </span>
          )}

          {/* Repeated execution counter badge */}
          {data.callCount > 1 && (
            <span
              className="node-count-badge"
              title={`Invoked ${data.callCount} times in this pipeline`}
            >
              x{data.callCount}
            </span>
          )}

          {/* Active execution pulsing dot */}
          {data.isActive && (
            <span className="node-active-indicator" title="Currently executing">
              <span className="node-active-dot" />
            </span>
          )}

          {/* Error status badge */}
          {data.hasError && (
            <span className="node-error-badge" title="Failed with error">
              <AlertCircle size={13} />
            </span>
          )}
        </div>
      </div>

      {/* Card Body: Label */}
      <div className="node-card-body">
        <div className="node-card-label" title={data.label}>
          {data.label}
        </div>
      </div>

      {/* Card Footer: Model Tag / Duration */}
      <div className="node-card-footer">
        {data.model ? (
          <span className="node-model-tag" title={`Model: ${data.model}`}>
            {data.model}
          </span>
        ) : (
          <span className="node-empty-tag" />
        )}

        <div className="node-duration-tag" title={`Total duration: ${formatNodeDuration(data.totalDurationMs)}`}>
          <Clock size={11} className="node-clock-icon" />
          <span>{formatNodeDuration(data.totalDurationMs)}</span>
        </div>
      </div>

      {/* React Flow Output Handle */}
      <Handle
        type="source"
        position={sourcePosition}
        id="source"
        className="node-handle source-handle"
      />
    </div>
  );
};

export const NodeCard = memo(NodeCardComponent);
