import React, { useState, useMemo, useCallback } from 'react';
import { ReactFlowProvider, useReactFlow } from '@xyflow/react';
import { Span } from '../../types/span';
import { deriveGraph, LayoutDirection } from './deriveGraph';
import { GraphCanvas } from './GraphCanvas';
import {
  Filter,
  Maximize2,
  ArrowDownUp,
  ArrowLeftRight,
  Radio,
  Layers,
  GitBranch,
  Activity,
  AlertCircle,
} from 'lucide-react';

interface GraphViewProps {
  spans: Span[];
  selectedNodeId?: string | null;
  selectedSpanId?: string | null;
  onSelectNode?: (nodeId: string | null) => void;
  onSelectSpan?: (spanId: string | null) => void;
}

// Inner canvas wrapper component that can consume useReactFlow()
const GraphCanvasContainer: React.FC<{
  spans: Span[];
  direction: LayoutDirection;
  selectedNodeId?: string | null;
  onSelectNode?: (nodeId: string | null) => void;
  onSelectSpan?: (spanId: string | null) => void;
  fitViewTrigger: number;
}> = ({
  spans,
  direction,
  selectedNodeId,
  onSelectNode,
  onSelectSpan,
  fitViewTrigger,
}) => {
  const { fitView } = useReactFlow();

  const { nodes, edges } = useMemo(
    () => deriveGraph(spans, { direction }),
    [spans, direction]
  );

  // Trigger fit view when user clicks fit-view button or direction changes
  React.useEffect(() => {
    if (nodes.length > 0) {
      const timer = setTimeout(() => {
        fitView({ padding: 0.25, duration: 300 });
      }, 50);
      return () => clearTimeout(timer);
    }
  }, [fitView, fitViewTrigger, direction, nodes.length]);

  return (
    <GraphCanvas
      nodes={nodes}
      edges={edges}
      selectedNodeId={selectedNodeId}
      onSelectNode={onSelectNode}
      onSelectSpan={onSelectSpan}
    />
  );
};

export const GraphView: React.FC<GraphViewProps> = ({
  spans,
  selectedNodeId,
  selectedSpanId,
  onSelectNode,
  onSelectSpan,
}) => {
  const [selectedRunId, setSelectedRunId] = useState<string>('all');
  const [direction, setDirection] = useState<LayoutDirection>('TB');
  const [fitViewTrigger, setFitViewTrigger] = useState<number>(0);

  // Extract unique run IDs
  const runs = useMemo(() => {
    return Array.from(new Set(spans.map((s) => s.run_id).filter(Boolean)));
  }, [spans]);

  // Filter spans by selected run
  const filteredSpans = useMemo(() => {
    if (selectedRunId === 'all') return spans;
    return spans.filter((s) => s.run_id === selectedRunId);
  }, [spans, selectedRunId]);

  // Compute graph data for stats
  const { nodes, edges } = useMemo(() => {
    return deriveGraph(filteredSpans, { direction });
  }, [filteredSpans, direction]);

  const totalInvocations = useMemo(() => {
    return nodes.reduce((acc, n) => acc + (n.data?.callCount || 1), 0);
  }, [nodes]);

  const activeNodesCount = useMemo(() => {
    return nodes.filter((n) => n.data?.isActive).length;
  }, [nodes]);

  const errorNodesCount = useMemo(() => {
    return nodes.filter((n) => n.data?.hasError).length;
  }, [nodes]);

  // If selectedSpanId is passed and selectedNodeId is not, highlight the matching node
  const activeSelectedNodeId = useMemo(() => {
    if (selectedNodeId) return selectedNodeId;
    if (selectedSpanId) {
      const match = nodes.find((n) => n.data.spans.some((s) => s.span_id === selectedSpanId));
      return match ? match.id : null;
    }
    return null;
  }, [selectedNodeId, selectedSpanId, nodes]);

  const handleFitView = useCallback(() => {
    setFitViewTrigger((prev) => prev + 1);
  }, []);

  const toggleDirection = useCallback(() => {
    setDirection((prev) => (prev === 'TB' ? 'LR' : 'TB'));
  }, []);

  return (
    <div className="graph-view-container">
      {/* Graph Toolbar */}
      <div className="graph-toolbar">
        {/* Left: Run Filter Dropdown */}
        <div className="graph-toolbar-group">
          {runs.length > 1 && (
            <div className="timeline-run-selector" style={{ margin: 0 }}>
              <Filter size={13} className="timeline-run-icon" />
              <select
                value={selectedRunId}
                onChange={(e) => setSelectedRunId(e.target.value)}
                className="timeline-run-select"
                aria-label="Filter graph by run ID"
              >
                <option value="all">All Runs ({runs.length})</option>
                {runs.map((r) => (
                  <option key={r} value={r}>
                    Run: {r.length > 16 ? `${r.substring(0, 16)}…` : r}
                  </option>
                ))}
              </select>
            </div>
          )}

          {/* Direction Toggle */}
          <button
            type="button"
            className="graph-btn-secondary"
            onClick={toggleDirection}
            title={`Switch layout direction to ${direction === 'TB' ? 'Left-to-Right (LR)' : 'Top-to-Bottom (TB)'}`}
          >
            {direction === 'TB' ? (
              <>
                <ArrowDownUp size={13} />
                <span>Layout: Top-to-Bottom</span>
              </>
            ) : (
              <>
                <ArrowLeftRight size={13} />
                <span>Layout: Left-to-Right</span>
              </>
            )}
          </button>

          {/* Fit View Button */}
          <button
            type="button"
            className="graph-btn-secondary"
            onClick={handleFitView}
            title="Reset pan & zoom to fit entire graph"
          >
            <Maximize2 size={13} />
            <span>Fit View</span>
          </button>
        </div>

        {/* Right: Summary Telemetry Stats */}
        <div className="graph-toolbar-stats">
          <div className="stat-pill" title="Unique components in pipeline graph">
            <Layers size={12} className="stat-pill-icon" />
            <span className="stat-pill-label">Nodes:</span>
            <span className="stat-pill-value">{nodes.length}</span>
          </div>

          <div className="stat-pill" title="Total calls collapsed into graph nodes">
            <span className="stat-pill-label">Invocations:</span>
            <span className="stat-pill-value">{totalInvocations}</span>
          </div>

          <div className="stat-pill" title="Directed caller-to-callee dependencies">
            <GitBranch size={12} className="stat-pill-icon" />
            <span className="stat-pill-label">Edges:</span>
            <span className="stat-pill-value">{edges.length}</span>
          </div>

          {activeNodesCount > 0 && (
            <div className="stat-pill stat-pill-active" title="Nodes currently running">
              <Activity size={12} className="stat-pill-icon animate-pulse" />
              <span className="stat-pill-label">Active:</span>
              <span className="stat-pill-value">{activeNodesCount}</span>
            </div>
          )}

          {errorNodesCount > 0 && (
            <div className="stat-pill stat-pill-error" title="Nodes with failures">
              <AlertCircle size={12} className="stat-pill-icon" />
              <span className="stat-pill-label">Failed:</span>
              <span className="stat-pill-value">{errorNodesCount}</span>
            </div>
          )}
        </div>
      </div>

      {/* Main Graph Canvas Area */}
      <div className="graph-canvas-area">
        {nodes.length === 0 ? (
          <div className="timeline-empty-state">
            <Radio size={44} className="empty-icon animate-pulse" />
            <div className="empty-title">Waiting for pipeline telemetry...</div>
            <p className="empty-desc">
              Run your LangGraph or PydanticAI pipeline to see the live caller graph.
              Repeated loops will collapse into nodes with execution badges.
            </p>
          </div>
        ) : (
          <ReactFlowProvider>
            <GraphCanvasContainer
              spans={filteredSpans}
              direction={direction}
              selectedNodeId={activeSelectedNodeId}
              onSelectNode={onSelectNode}
              onSelectSpan={onSelectSpan}
              fitViewTrigger={fitViewTrigger}
            />
          </ReactFlowProvider>
        )}
      </div>
    </div>
  );
};
