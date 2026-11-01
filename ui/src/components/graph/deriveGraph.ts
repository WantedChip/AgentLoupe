import dagre from 'dagre';
import { type Node, type Edge } from '@xyflow/react';
import { Span } from '../../types/span';
import { getSpanCategory, SpanCategory } from '../timeline/SpanBadge';

export type LayoutDirection = 'TB' | 'LR';

export const DEFAULT_NODE_WIDTH = 220;
export const DEFAULT_NODE_HEIGHT = 88;

export interface GraphNodeData extends Record<string, unknown> {
  id: string;
  label: string;
  category: SpanCategory;
  model: string | null;
  callCount: number;
  latestSpanId: string;
  totalDurationMs: number;
  avgDurationMs: number;
  isActive: boolean;
  hasError: boolean;
  direction: LayoutDirection;
  spans: Span[];
}

export type GraphNode = Node<GraphNodeData, 'nodeCard'>;

export interface GraphEdgeData extends Record<string, unknown> {
  callCount: number;
  isActive: boolean;
}

export type GraphEdge = Edge<GraphEdgeData>;

export interface DeriveGraphOptions {
  direction?: LayoutDirection;
  nodeWidth?: number;
  nodeHeight?: number;
  nodeSeparation?: number;
  rankSeparation?: number;
}

export interface DerivedGraph {
  nodes: GraphNode[];
  edges: GraphEdge[];
}

/**
 * Normalizes timestamps to milliseconds. Handles nanoseconds (> 1e14) vs ms.
 */
export function toMs(time: number): number {
  if (time > 1e14) {
    return time / 1_000_000;
  }
  return time;
}

/**
 * Extracts stable component identity from an OpenTelemetry span.
 * Collapses repeated invocations in ReAct loops by (span.name, gen_ai.system),
 * model, or explicit agentloupe.node.name.
 */
export function getNodeIdentity(span: Span): {
  id: string;
  label: string;
  category: SpanCategory;
  model: string | null;
} {
  const explicitNodeName = span.attributes?.['agentloupe.node.name'];
  if (explicitNodeName) {
    const nameStr = String(explicitNodeName);
    return {
      id: `node:${nameStr}`,
      label: nameStr,
      category: 'chain',
      model: (span.attributes?.['gen_ai.request.model'] as string) || null,
    };
  }

  const categoryInfo = getSpanCategory(span);
  const system = (span.attributes?.['gen_ai.system'] || '').toString().toLowerCase();
  const model = (span.attributes?.['gen_ai.request.model'] || '').toString();

  if (categoryInfo.category === 'llm') {
    const sysPart = system ? `:${system}` : '';
    const modelPart = model ? `:${model}` : '';
    return {
      id: `llm:${span.name}${sysPart}${modelPart}`,
      label: span.name,
      category: 'llm',
      model: model || null,
    };
  }

  if (categoryInfo.category === 'tool') {
    const cleanLabel = span.name.replace(/^tools\./i, '').replace(/^call tool:\s*/i, '');
    return {
      id: `tool:${span.name}`,
      label: cleanLabel || span.name,
      category: 'tool',
      model: null,
    };
  }

  if (categoryInfo.category === 'agent') {
    const cleanLabel = span.name.replace(/^agent run:\s*/i, '');
    return {
      id: `agent:${span.name}`,
      label: cleanLabel || span.name,
      category: 'agent',
      model: null,
    };
  }

  return {
    id: `${categoryInfo.category}:${span.name}`,
    label: span.name,
    category: categoryInfo.category,
    model: (span.attributes?.['gen_ai.request.model'] as string) || null,
  };
}

/**
 * Pure derivation function: transforms flat OpenTelemetry spans into a
 * collapsed, hierarchical DAG layout using Dagre and React Flow types.
 */
export function deriveGraph(
  spans: Span[],
  options?: DeriveGraphOptions
): DerivedGraph {
  if (!spans || spans.length === 0) {
    return { nodes: [], edges: [] };
  }

  const direction: LayoutDirection = options?.direction ?? 'TB';
  const nodeWidth = options?.nodeWidth ?? DEFAULT_NODE_WIDTH;
  const nodeHeight = options?.nodeHeight ?? DEFAULT_NODE_HEIGHT;

  // 1. Group and collapse spans by component identity
  const nodeMap = new Map<string, {
    identity: ReturnType<typeof getNodeIdentity>;
    spans: Span[];
    callCount: number;
    totalDurationMs: number;
    isActive: boolean;
    hasError: boolean;
  }>();

  // Also maintain span_id -> nodeId lookup for edge resolution
  const spanIdToNodeId = new Map<string, string>();

  for (const span of spans) {
    const identity = getNodeIdentity(span);
    spanIdToNodeId.set(span.span_id, identity.id);

    const isSpanActive = span.end_time === null || (span.status || '').toUpperCase() === 'UNSET';
    const isSpanError = (span.status || '').toUpperCase() === 'ERROR';

    let durationMs = 0;
    if (span.end_time !== null && span.start_time !== undefined) {
      durationMs = Math.max(0, toMs(span.end_time) - toMs(span.start_time));
    }

    const existing = nodeMap.get(identity.id);
    if (existing) {
      existing.spans.push(span);
      existing.callCount += 1;
      existing.totalDurationMs += durationMs;
      if (isSpanActive) existing.isActive = true;
      if (isSpanError) existing.hasError = true;
    } else {
      nodeMap.set(identity.id, {
        identity,
        spans: [span],
        callCount: 1,
        totalDurationMs: durationMs,
        isActive: isSpanActive,
        hasError: isSpanError,
      });
    }
  }

  // 2. Derive directed edges from parent-child span relationships
  const edgeMap = new Map<string, {
    source: string;
    target: string;
    callCount: number;
    isActive: boolean;
  }>();

  for (const span of spans) {
    if (!span.parent_span_id) continue;

    const parentNodeId = spanIdToNodeId.get(span.parent_span_id);
    const childNodeId = spanIdToNodeId.get(span.span_id);

    // Filter out missing parents (orphans) or self-loops (internal recursive steps)
    if (!parentNodeId || !childNodeId || parentNodeId === childNodeId) {
      continue;
    }

    const edgeKey = `${parentNodeId}->${childNodeId}`;
    const isEdgeActive =
      (span.end_time === null || (span.status || '').toUpperCase() === 'UNSET') ||
      (nodeMap.get(parentNodeId)?.isActive ?? false) ||
      (nodeMap.get(childNodeId)?.isActive ?? false);

    const existingEdge = edgeMap.get(edgeKey);
    if (existingEdge) {
      existingEdge.callCount += 1;
      if (isEdgeActive) existingEdge.isActive = true;
    } else {
      edgeMap.set(edgeKey, {
        source: parentNodeId,
        target: childNodeId,
        callCount: 1,
        isActive: isEdgeActive,
      });
    }
  }

  // 3. Build preliminary raw node objects
  interface RawNode {
    id: string;
    data: GraphNodeData;
  }

  const rawNodes: RawNode[] = Array.from(nodeMap.values()).map((entry) => {
    // Sort spans chronologically to find latest span ID
    entry.spans.sort((a, b) => a.start_time - b.start_time);
    const latestSpan = entry.spans[entry.spans.length - 1];

    const avgDurationMs =
      entry.callCount > 0 ? entry.totalDurationMs / entry.callCount : 0;

    const nodeData: GraphNodeData = {
      id: entry.identity.id,
      label: entry.identity.label,
      category: entry.identity.category,
      model: entry.identity.model,
      callCount: entry.callCount,
      latestSpanId: latestSpan.span_id,
      totalDurationMs: entry.totalDurationMs,
      avgDurationMs,
      isActive: entry.isActive,
      hasError: entry.hasError,
      direction,
      spans: entry.spans,
    };

    return {
      id: entry.identity.id,
      data: nodeData,
    };
  });

  // 4. Build React Flow edge objects
  const edges: GraphEdge[] = Array.from(edgeMap.entries()).map(([edgeId, edgeInfo]) => ({
    id: edgeId,
    source: edgeInfo.source,
    target: edgeInfo.target,
    animated: edgeInfo.isActive,
    type: 'smoothstep',
    data: {
      callCount: edgeInfo.callCount,
      isActive: edgeInfo.isActive,
    },
    label: edgeInfo.callCount > 1 ? `x${edgeInfo.callCount}` : undefined,
    style: {
      stroke: edgeInfo.isActive ? '#38bdf8' : '#475569',
      strokeWidth: edgeInfo.isActive ? 2.5 : 1.5,
    },
    labelStyle: {
      fill: '#94a3b8',
      fontSize: 11,
      fontWeight: 600,
    },
    labelBgStyle: {
      fill: '#0f172a',
      fillOpacity: 0.85,
    },
  }));

  // 5. Layout with Dagre
  const dagreGraph = new dagre.graphlib.Graph();
  dagreGraph.setDefaultEdgeLabel(() => ({}));

  const isHorizontal = direction === 'LR';
  dagreGraph.setGraph({
    rankdir: direction,
    nodesep: options?.nodeSeparation ?? (isHorizontal ? 40 : 50),
    ranksep: options?.rankSeparation ?? (isHorizontal ? 80 : 60),
    marginx: 20,
    marginy: 20,
  });

  for (const node of rawNodes) {
    dagreGraph.setNode(node.id, { width: nodeWidth, height: nodeHeight });
  }

  for (const edge of edges) {
    dagreGraph.setEdge(edge.source, edge.target);
  }

  dagre.layout(dagreGraph);

  // 6. Map back to React Flow nodes with top-left positioning
  const nodes: GraphNode[] = rawNodes.map((rawNode) => {
    const nodeWithPos = dagreGraph.node(rawNode.id);
    const x = nodeWithPos ? Math.round(nodeWithPos.x - nodeWidth / 2) : 0;
    const y = nodeWithPos ? Math.round(nodeWithPos.y - nodeHeight / 2) : 0;

    return {
      id: rawNode.id,
      type: 'nodeCard',
      position: { x, y },
      data: rawNode.data,
    };
  });

  return { nodes, edges };
}
