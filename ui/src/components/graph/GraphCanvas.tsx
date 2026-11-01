import React, { useCallback, useEffect } from 'react';
import {
  ReactFlow,
  Background,
  Controls,
  MiniMap,
  useNodesState,
  useEdgesState,
  NodeMouseHandler,
  Node,
} from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import { NodeCard } from './NodeCard';
import { GraphNode, GraphEdge } from './deriveGraph';

const nodeTypes = {
  nodeCard: NodeCard,
};

export interface GraphCanvasProps {
  nodes: GraphNode[];
  edges: GraphEdge[];
  selectedNodeId?: string | null;
  onSelectNode?: (nodeId: string | null) => void;
  onSelectSpan?: (spanId: string | null) => void;
}

export const GraphCanvas: React.FC<GraphCanvasProps> = ({
  nodes: initialNodes,
  edges: initialEdges,
  selectedNodeId,
  onSelectNode,
  onSelectSpan,
}) => {
  const [nodes, setNodes, onNodesChange] = useNodesState(initialNodes);
  const [edges, setEdges, onEdgesChange] = useEdgesState(initialEdges);

  // Sync derived nodes from props into React Flow state
  useEffect(() => {
    setNodes((prevNodes) => {
      // Map previous positions to preserve any user-dragged node placements
      const prevPosMap = new Map<string, { x: number; y: number }>();
      for (const p of prevNodes) {
        prevPosMap.set(p.id, p.position);
      }

      return initialNodes.map((n) => {
        const isSelected = n.id === selectedNodeId;
        const prevPos = prevPosMap.get(n.id);

        return {
          ...n,
          selected: isSelected,
          // Preserve dragged position if exists, otherwise use dagre position
          position: prevPos || n.position,
        };
      });
    });
  }, [initialNodes, selectedNodeId, setNodes]);

  // Sync derived edges from props into React Flow state
  useEffect(() => {
    setEdges(initialEdges);
  }, [initialEdges, setEdges]);

  // Handle node click selection
  const handleNodeClick: NodeMouseHandler = useCallback(
    (_event, node: Node) => {
      const graphNode = node as GraphNode;
      onSelectNode?.(graphNode.id);
      if (graphNode.data?.latestSpanId) {
        onSelectSpan?.(graphNode.data.latestSpanId);
      }
    },
    [onSelectNode, onSelectSpan]
  );

  // Handle pane click (empty background click to deselect)
  const handlePaneClick = useCallback(() => {
    onSelectNode?.(null);
    onSelectSpan?.(null);
  }, [onSelectNode, onSelectSpan]);

  // MiniMap node color mapping by category
  const getMiniMapNodeColor = (node: Node) => {
    const graphNode = node as GraphNode;
    const cat = graphNode.data?.category;
    if (cat === 'llm') return '#38bdf8';
    if (cat === 'tool') return '#f59e0b';
    if (cat === 'agent') return '#a855f7';
    if (cat === 'chain') return '#10b981';
    return '#64748b';
  };

  return (
    <div className="graph-canvas-wrapper" style={{ width: '100%', height: '100%' }}>
      <ReactFlow
        nodes={nodes}
        edges={edges}
        nodeTypes={nodeTypes}
        onNodesChange={onNodesChange}
        onEdgesChange={onEdgesChange}
        onNodeClick={handleNodeClick}
        onPaneClick={handlePaneClick}
        colorMode="dark"
        fitView
        fitViewOptions={{ padding: 0.25 }}
        minZoom={0.2}
        maxZoom={2.5}
        proOptions={{ hideAttribution: true }}
      >
        <Background color="#1e293b" gap={20} size={1.5} />
        <Controls className="graph-controls-panel" showInteractive={false} />
        <MiniMap
          nodeColor={getMiniMapNodeColor}
          nodeStrokeWidth={2}
          maskColor="rgba(9, 13, 22, 0.75)"
          className="graph-minimap-panel"
          zoomable
          pannable
        />
      </ReactFlow>
    </div>
  );
};
