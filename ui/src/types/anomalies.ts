import { Span } from './span';

export type AnomalySeverity = 'warning' | 'critical' | 'info';

export type AnomalyFlagType =
  | 'spike_latency'
  | 'spike_cost'
  | 'spike_tokens'
  | 'runaway_loop'
  | string;

export interface AnomalyFlag {
  id: string;
  run_id: string;
  span_id: string | null;
  node_id: string | null;
  flag_type: AnomalyFlagType;
  severity: AnomalySeverity;
  detail_text: string;
  metric_value: number | null;
  threshold_value: number | null;
  created_at: number;
}

export interface DecisionRationale {
  span_id: string;
  run_id: string;
  node_name?: string | null;
  selected_edge?: string | null;
  reason?: string | null;
  confidence?: number | null;
  created_at?: number;
}

export interface SpanDetailsResponse {
  trace_id: string;
  span_id: string;
  parent_span_id: string | null;
  name: string;
  kind: string;
  start_time: number;
  end_time: number | null;
  status: string;
  status_message: string | null;
  resource?: Record<string, any>;
  attributes: Record<string, any>;
  run_id: string;
  events?: Array<{
    name: string;
    timestamp: number;
    attributes: Record<string, any>;
  }>;
  rationale?: DecisionRationale | null;
  anomalies?: AnomalyFlag[];
  anomaly_flags?: AnomalyFlag[];
}

/**
 * Extracts a DecisionRationale from span attributes if present.
 */
export function extractRationaleFromSpan(span: Span | null | undefined): DecisionRationale | null {
  if (!span || !span.attributes) return null;

  const reason = span.attributes['agentloupe.decision.reason'];
  if (!reason || typeof reason !== 'string') return null;

  const selectedEdge = span.attributes['agentloupe.decision.selected_edge'];
  const confidence = span.attributes['agentloupe.decision.confidence'];
  const nodeName =
    (span.attributes['agentloupe.node.name'] as string) ||
    (span.attributes['gen_ai.agent.name'] as string) ||
    span.name;

  return {
    span_id: span.span_id,
    run_id: span.run_id,
    node_name: nodeName,
    selected_edge: selectedEdge !== undefined && selectedEdge !== null ? String(selectedEdge) : null,
    reason,
    confidence: typeof confidence === 'number' ? confidence : null,
    created_at: span.start_time,
  };
}

/**
 * Resolves node identifier variants for a span (e.g. node_name, scoped subgraph:node, node:node_name).
 */
export function getSpanNodeNames(span: Span): string[] {
  const names: string[] = [];
  const explicit = span.attributes?.['agentloupe.node.name'];
  const agent = span.attributes?.['gen_ai.agent.name'];
  const subgraph = span.attributes?.['agentloupe.subgraph'];

  if (explicit) {
    names.push(String(explicit));
    if (subgraph) names.push(`${subgraph}:${explicit}`);
  }
  if (agent) {
    names.push(String(agent));
    if (subgraph) names.push(`${subgraph}:${agent}`);
  }
  if (span.name) {
    names.push(span.name);
    if (subgraph) names.push(`${subgraph}:${span.name}`);
  }
  return Array.from(new Set(names));
}

/**
 * Filters anomaly flags relevant to a specific span (by direct span_id or matching node).
 */
export function getAnomaliesForSpan(
  span: Span | null | undefined,
  flags: AnomalyFlag[]
): AnomalyFlag[] {
  if (!span || !flags || flags.length === 0) return [];

  const nodeNames = getSpanNodeNames(span);

  return flags.filter((f) => {
    // 1. Direct span ID match
    if (f.span_id && f.span_id === span.span_id) {
      return true;
    }
    // 2. Node match for runaway loops in the same run
    if (f.flag_type === 'runaway_loop' && f.node_id) {
      if (f.run_id && span.run_id && f.run_id !== span.run_id) {
        return false;
      }
      return nodeNames.includes(f.node_id);
    }
    // 3. Fallback: match by node_id if span has matching identity and run
    if (f.node_id && nodeNames.includes(f.node_id)) {
      if (!f.run_id || !span.run_id || f.run_id === span.run_id) {
        return true;
      }
    }
    return false;
  });
}

/**
 * Filters anomaly flags relevant to a graph node component.
 */
export function getAnomaliesForNode(
  nodeId: string,
  nodeLabel: string | null | undefined,
  flags: AnomalyFlag[]
): AnomalyFlag[] {
  if (!flags || flags.length === 0) return [];

  const cleanNodeId = nodeId.replace(/^node:/, '').replace(/^span:/, '');
  const cleanLabel = (nodeLabel || '').trim();

  return flags.filter((f) => {
    if (!f.node_id) return false;
    if (f.node_id === nodeId || f.node_id === cleanNodeId) return true;
    if (cleanLabel && f.node_id === cleanLabel) return true;
    if (nodeId.endsWith(`:${f.node_id}`)) return true;
    if (f.node_id.endsWith(`:${cleanNodeId}`)) return true;
    return false;
  });
}

/**
 * Determines the highest severity level across a set of anomaly flags.
 */
export function getHighestSeverity(flags: AnomalyFlag[]): AnomalySeverity | null {
  if (!flags || flags.length === 0) return null;
  if (flags.some((f) => f.severity === 'critical')) return 'critical';
  if (flags.some((f) => f.severity === 'warning')) return 'warning';
  return 'info';
}

/**
 * Maps a flag_type string to a human-readable title label.
 */
export function formatFlagTypeLabel(flagType: string): string {
  switch (flagType) {
    case 'spike_latency':
      return 'Latency Spike';
    case 'spike_cost':
      return 'Cost Spike';
    case 'spike_tokens':
      return 'Token Spike';
    case 'runaway_loop':
      return 'Runaway Loop';
    default:
      return flagType
        .split('_')
        .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
        .join(' ');
  }
}

/**
 * Formats metric value vs threshold description for an anomaly flag.
 */
export function formatMetricDetail(flag: AnomalyFlag): string {
  if (flag.detail_text) return flag.detail_text;

  const type = flag.flag_type;
  const val = flag.metric_value;
  const thresh = flag.threshold_value;

  if (type === 'runaway_loop') {
    return `Executed ${val ?? '?'} times (threshold: ${thresh ?? '?'})`;
  }
  if (type === 'spike_latency') {
    return `Observed ${val !== null ? `${val.toFixed(0)} ms` : '?'} (cutoff: ${thresh !== null ? `${thresh.toFixed(0)} ms` : '?'})`;
  }
  if (type === 'spike_cost') {
    return `Observed $${val !== null ? val.toFixed(4) : '?'} (cutoff: $${thresh !== null ? thresh.toFixed(4) : '?'})`;
  }
  if (type === 'spike_tokens') {
    return `Observed ${val !== null ? Math.round(val) : '?'} tokens (cutoff: ${thresh !== null ? Math.round(thresh) : '?'})`;
  }
  return `Value ${val} vs threshold ${thresh}`;
}
