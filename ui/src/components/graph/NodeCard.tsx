import React, { memo } from 'react';
import { Handle, Position, NodeProps } from '@xyflow/react';
import { Bot, Cpu, Wrench, GitFork, Circle, AlertCircle, Clock } from 'lucide-react';
import { GraphNode } from './deriveGraph';
import { SpanCategory } from '../timeline/SpanBadge';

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

  const cardClasses = [
    'graph-node-card',
    selected ? 'graph-node-selected' : '',
    data.isActive ? 'graph-node-active' : '',
    data.hasError ? 'graph-node-error' : '',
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
