import { extractCodeLocation, Span } from '../types/trace';
import {
  GraphDataPayload,
  GraphEdgeDto,
  GraphNodeDto,
  GraphStatsDto,
  NodeCategory,
  NodeStatus,
} from './messageBridge';

export interface GraphBuildOptions {
  runId?: string;
  nodeWidth?: number;
  nodeHeight?: number;
  gapX?: number;
  gapY?: number;
  marginX?: number;
  marginY?: number;
}

export const DEFAULT_SIDEBAR_NODE_WIDTH = 210;
export const DEFAULT_SIDEBAR_NODE_HEIGHT = 68;
export const DEFAULT_SIDEBAR_GAP_X = 24;
export const DEFAULT_SIDEBAR_GAP_Y = 44;
export const DEFAULT_SIDEBAR_MARGIN_X = 20;
export const DEFAULT_SIDEBAR_MARGIN_Y = 24;

/**
 * Normalizes a timestamp to milliseconds.
 * Handles nanoseconds (> 1e17), microseconds (> 1e14), and milliseconds.
 */
export function normalizeToMs(time: number): number {
  if (time > 1e17) {
    return time / 1_000_000;
  }
  if (time > 1e14) {
    return time / 1_000;
  }
  return time;
}

/**
 * Derives component identity, label, category, and model for a span.
 * Collapses repetitive executions in agent loops into consistent component nodes.
 */
export function deriveNodeIdentity(span: Span): {
  id: string;
  label: string;
  category: NodeCategory;
  model: string | null;
} {
  const attrs = span.attributes || {};
  const explicitNode = attrs['agentloupe.node.name'];
  if (explicitNode) {
    const nodeName = String(explicitNode);
    return {
      id: `node:${nodeName}`,
      label: nodeName,
      category: 'chain',
      model: (attrs['gen_ai.request.model'] as string) || null,
    };
  }

  // LLM category
  const system = (attrs['gen_ai.system'] || '').toString().toLowerCase();
  const model = (attrs['gen_ai.request.model'] || '').toString();
  const spanNameLower = (span.name || '').toLowerCase();

  const isLlm =
    Boolean(model) ||
    Boolean(system) ||
    spanNameLower.includes('llm') ||
    spanNameLower.includes('chat') ||
    spanNameLower.includes('completion') ||
    spanNameLower.includes('generate');

  if (isLlm) {
    const sysPart = system ? `:${system}` : '';
    const modelPart = model ? `:${model}` : '';
    return {
      id: `llm:${span.name}${sysPart}${modelPart}`,
      label: span.name,
      category: 'llm',
      model: model || null,
    };
  }

  // Tool category
  const toolNameAttr = attrs['agentloupe.tool.name'] || attrs['tool.name'];
  const isTool =
    Boolean(toolNameAttr) ||
    spanNameLower.startsWith('tools.') ||
    spanNameLower.startsWith('call tool:') ||
    spanNameLower.includes('tool');

  if (isTool) {
    const rawLabel = toolNameAttr ? String(toolNameAttr) : span.name;
    const cleanLabel = rawLabel.replace(/^tools\./i, '').replace(/^call tool:\s*/i, '');
    return {
      id: `tool:${rawLabel}`,
      label: cleanLabel || rawLabel,
      category: 'tool',
      model: null,
    };
  }

  // Agent category
  const agentNameAttr = attrs['agentloupe.agent.name'] || attrs['agent.name'];
  const isAgent =
    Boolean(agentNameAttr) ||
    spanNameLower.startsWith('agent') ||
    spanNameLower.includes('agent run');

  if (isAgent) {
    const rawLabel = agentNameAttr ? String(agentNameAttr) : span.name;
    const cleanLabel = rawLabel.replace(/^agent run:\s*/i, '');
    return {
      id: `agent:${rawLabel}`,
      label: cleanLabel || rawLabel,
      category: 'agent',
      model: null,
    };
  }

  return {
    id: `custom:${span.name}`,
    label: span.name,
    category: 'custom',
    model: (attrs['gen_ai.request.model'] as string) || null,
  };
}

/**
 * Derives execution status from a set of spans belonging to a component node.
 */
export function deriveNodeStatus(spans: Span[]): NodeStatus {
  let hasError = false;
  let isRunning = false;

  for (const span of spans) {
    const statusUpper = (span.status || '').toUpperCase();
    if (span.end_time === null || statusUpper === 'UNSET') {
      isRunning = true;
    }
    if (statusUpper === 'ERROR' || span.attributes?.['error'] || (span.events && span.events.some(e => e.name === 'exception'))) {
      hasError = true;
    }
  }

  if (hasError) return 'error';
  if (isRunning) return 'running';
  return 'success';
}

/**
 * Pure derivation function: transforms flat OpenTelemetry spans into a
 * collapsed, hierarchical DAG layout tailored for the VS Code sidebar.
 */
export function buildGraphFromSpans(
  allSpans: Span[],
  options?: GraphBuildOptions
): GraphDataPayload {
  if (!allSpans || allSpans.length === 0) {
    return {
      runId: options?.runId || '',
      runIds: [],
      spans: [],
      nodes: [],
      edges: [],
      stats: {
        totalSpans: 0,
        totalNodes: 0,
        totalEdges: 0,
        totalDurationMs: 0,
        errorCount: 0,
        activeCount: 0,
      },
    };
  }

  // Extract all distinct run IDs ordered by latest activity
  const runActivityMap = new Map<string, number>();
  for (const s of allSpans) {
    const rid = s.run_id || 'default_run';
    const currentLatest = runActivityMap.get(rid) || 0;
    if (s.start_time > currentLatest) {
      runActivityMap.set(rid, s.start_time);
    }
  }

  const runIds = Array.from(runActivityMap.entries())
    .sort((a, b) => b[1] - a[1])
    .map(([rid]) => rid);

  const selectedRunId = options?.runId || runIds[0] || '';

  // Filter spans for selected run
  const spans = allSpans.filter((s) => (s.run_id || 'default_run') === selectedRunId);

  const nodeWidth = options?.nodeWidth ?? DEFAULT_SIDEBAR_NODE_WIDTH;
  const nodeHeight = options?.nodeHeight ?? DEFAULT_SIDEBAR_NODE_HEIGHT;
  const gapX = options?.gapX ?? DEFAULT_SIDEBAR_GAP_X;
  const gapY = options?.gapY ?? DEFAULT_SIDEBAR_GAP_Y;
  const marginX = options?.marginX ?? DEFAULT_SIDEBAR_MARGIN_X;
  const marginY = options?.marginY ?? DEFAULT_SIDEBAR_MARGIN_Y;

  // 1. Group spans into component identity nodes
  const nodeMap = new Map<
    string,
    {
      identity: ReturnType<typeof deriveNodeIdentity>;
      spans: Span[];
      callCount: number;
      totalDurationMs: number;
      codeLocation?: {
        filePath?: string;
        lineNo?: number;
        function?: string;
        namespace?: string;
      };
    }
  >();

  const spanIdToNodeId = new Map<string, string>();

  for (const span of spans) {
    const identity = deriveNodeIdentity(span);
    spanIdToNodeId.set(span.span_id, identity.id);

    let durationMs = 0;
    if (span.end_time !== null && span.start_time !== undefined) {
      durationMs = Math.max(0, normalizeToMs(span.end_time) - normalizeToMs(span.start_time));
    }

    const loc = extractCodeLocation(span);

    const existing = nodeMap.get(identity.id);
    if (existing) {
      existing.spans.push(span);
      existing.callCount += 1;
      existing.totalDurationMs += durationMs;
      if (!existing.codeLocation && loc) {
        existing.codeLocation = {
          filePath: loc.filePath,
          lineNo: loc.lineNo,
          function: loc.functionName,
          namespace: loc.namespace,
        };
      }
    } else {
      nodeMap.set(identity.id, {
        identity,
        spans: [span],
        callCount: 1,
        totalDurationMs: durationMs,
        codeLocation: loc
          ? {
              filePath: loc.filePath,
              lineNo: loc.lineNo,
              function: loc.functionName,
              namespace: loc.namespace,
            }
          : undefined,
      });
    }
  }

  // 2. Derive directed edges from parent-child span relationships
  const edgeMap = new Map<
    string,
    {
      source: string;
      target: string;
      callCount: number;
      isActive: boolean;
    }
  >();

  for (const span of spans) {
    if (!span.parent_span_id) continue;

    const parentNodeId = spanIdToNodeId.get(span.parent_span_id);
    const childNodeId = spanIdToNodeId.get(span.span_id);

    if (!parentNodeId || !childNodeId || parentNodeId === childNodeId) {
      continue;
    }

    const edgeKey = `${parentNodeId}->${childNodeId}`;
    const isSpanActive = span.end_time === null || (span.status || '').toUpperCase() === 'UNSET';

    const existingEdge = edgeMap.get(edgeKey);
    if (existingEdge) {
      existingEdge.callCount += 1;
      if (isSpanActive) existingEdge.isActive = true;
    } else {
      edgeMap.set(edgeKey, {
        source: parentNodeId,
        target: childNodeId,
        callCount: 1,
        isActive: isSpanActive,
      });
    }
  }

  // 3. Topological sorting & Layer assignment (Vertical DAG layout)
  const nodeIds = Array.from(nodeMap.keys());
  const inDegree = new Map<string, number>();
  const childrenMap = new Map<string, string[]>();

  for (const id of nodeIds) {
    inDegree.set(id, 0);
    childrenMap.set(id, []);
  }

  for (const edge of edgeMap.values()) {
    inDegree.set(edge.target, (inDegree.get(edge.target) || 0) + 1);
    childrenMap.get(edge.source)?.push(edge.target);
  }

  const layers = new Map<string, number>();
  // Roots are nodes with 0 incoming edges
  const queue: string[] = [];
  for (const id of nodeIds) {
    if ((inDegree.get(id) || 0) === 0) {
      layers.set(id, 0);
      queue.push(id);
    }
  }

  // If graph has cycles and no nodes have inDegree 0, seed with first node
  if (queue.length === 0 && nodeIds.length > 0) {
    layers.set(nodeIds[0], 0);
    queue.push(nodeIds[0]);
  }

  // Assign layers with cycle guard
  const visitedCount = new Map<string, number>();
  while (queue.length > 0) {
    const current = queue.shift()!;
    const currentLayer = layers.get(current) || 0;
    const count = (visitedCount.get(current) || 0) + 1;
    visitedCount.set(current, count);

    if (count > 25) {
      // Prevent infinite loop on cycles
      continue;
    }

    const children = childrenMap.get(current) || [];
    for (const child of children) {
      const prevLayer = layers.get(child) ?? -1;
      const nextLayer = Math.max(prevLayer, currentLayer + 1);
      if (nextLayer !== prevLayer) {
        layers.set(child, nextLayer);
        queue.push(child);
      }
    }
  }

  // Ensure all nodes have an assigned layer
  for (const id of nodeIds) {
    if (!layers.has(id)) {
      layers.set(id, 0);
    }
  }

  // Group nodes by layer for coordinate calculation
  const layerBuckets = new Map<number, string[]>();
  for (const [id, layer] of layers.entries()) {
    if (!layerBuckets.has(layer)) {
      layerBuckets.set(layer, []);
    }
    layerBuckets.get(layer)!.push(id);
  }

  const sortedLayerIndices = Array.from(layerBuckets.keys()).sort((a, b) => a - b);
  const nodePositions = new Map<string, { x: number; y: number }>();

  for (const layerIdx of sortedLayerIndices) {
    const nodesInLayer = layerBuckets.get(layerIdx)!;
    // Calculate vertical offset
    const y = marginY + layerIdx * (nodeHeight + gapY);

    for (let col = 0; col < nodesInLayer.length; col++) {
      const nodeId = nodesInLayer[col];
      const x = marginX + col * (nodeWidth + gapX);
      nodePositions.set(nodeId, { x, y });
    }
  }

  // 4. Construct final GraphNodeDto objects
  let errorCount = 0;
  let activeCount = 0;
  let totalDurationMs = 0;

  const nodes: GraphNodeDto[] = Array.from(nodeMap.values()).map((entry) => {
    // Sort spans chronologically to find latest span ID
    entry.spans.sort((a, b) => a.start_time - b.start_time);
    const latestSpan = entry.spans[entry.spans.length - 1];

    const status = deriveNodeStatus(entry.spans);
    const isActive = status === 'running';
    const hasError = status === 'error';

    if (hasError) errorCount += 1;
    if (isActive) activeCount += 1;
    totalDurationMs += entry.totalDurationMs;

    const avgDurationMs =
      entry.callCount > 0 ? entry.totalDurationMs / entry.callCount : 0;

    const pos = nodePositions.get(entry.identity.id) || { x: marginX, y: marginY };
    const layer = layers.get(entry.identity.id) ?? 0;

    return {
      id: entry.identity.id,
      label: entry.identity.label,
      category: entry.identity.category,
      status,
      model: entry.identity.model,
      callCount: entry.callCount,
      latestSpanId: latestSpan.span_id,
      totalDurationMs: Math.round(entry.totalDurationMs * 100) / 100,
      avgDurationMs: Math.round(avgDurationMs * 100) / 100,
      isActive,
      hasError,
      codeLocation: entry.codeLocation,
      layer,
      position: pos,
      spans: entry.spans,
    };
  });

  // 5. Construct final GraphEdgeDto objects
  const edges: GraphEdgeDto[] = Array.from(edgeMap.entries()).map(([edgeId, edgeInfo]) => {
    const sourceNode = nodeMap.get(edgeInfo.source);
    const targetNode = nodeMap.get(edgeInfo.target);
    const isActive =
      edgeInfo.isActive ||
      (sourceNode ? deriveNodeStatus(sourceNode.spans) === 'running' : false) ||
      (targetNode ? deriveNodeStatus(targetNode.spans) === 'running' : false);

    return {
      id: edgeId,
      source: edgeInfo.source,
      target: edgeInfo.target,
      callCount: edgeInfo.callCount,
      isActive,
    };
  });

  const stats: GraphStatsDto = {
    totalSpans: spans.length,
    totalNodes: nodes.length,
    totalEdges: edges.length,
    totalDurationMs: Math.round(totalDurationMs * 100) / 100,
    errorCount,
    activeCount,
  };

  return {
    runId: selectedRunId,
    runIds,
    spans,
    nodes,
    edges,
    stats,
  };
}
