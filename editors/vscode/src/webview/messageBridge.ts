import { Span } from '../types/trace';

// ============================================================================
// Graph Data Transfer Objects (DTO)
// ============================================================================

export type NodeCategory = 'llm' | 'tool' | 'agent' | 'chain' | 'custom';
export type NodeStatus = 'success' | 'error' | 'running';

export interface CodeLocationDto {
  filePath?: string;
  lineNo?: number;
  function?: string;
  namespace?: string;
}

export interface GraphNodeDto {
  id: string;
  label: string;
  category: NodeCategory;
  status: NodeStatus;
  model: string | null;
  callCount: number;
  latestSpanId: string;
  totalDurationMs: number;
  avgDurationMs: number;
  isActive: boolean;
  hasError: boolean;
  codeLocation?: CodeLocationDto;
  layer?: number;
  position?: { x: number; y: number };
  spans?: Span[];
}

export interface GraphEdgeDto {
  id: string;
  source: string;
  target: string;
  callCount: number;
  isActive: boolean;
}

export interface GraphStatsDto {
  totalSpans: number;
  totalNodes: number;
  totalEdges: number;
  totalDurationMs: number;
  errorCount: number;
  activeCount: number;
}

export interface GraphDataPayload {
  runId: string;
  runIds?: string[];
  spans: Span[];
  nodes: GraphNodeDto[];
  edges: GraphEdgeDto[];
  stats?: GraphStatsDto;
}

export interface UpdateSpansPayload {
  spans: Span[];
  nodes?: GraphNodeDto[];
  edges?: GraphEdgeDto[];
  stats?: GraphStatsDto;
  runId?: string;
}

export interface SetThemePayload {
  theme: 'dark' | 'light' | 'high-contrast';
}

export interface SelectNodePayload {
  nodeId: string;
  spanId?: string;
}

export interface JumpToLocationPayload {
  filePath: string;
  line?: number;
  column?: number;
  functionName?: string;
}

export interface OpenExternalPayload {
  url: string;
}

export interface SelectSpanPayload {
  spanId: string;
  runId?: string;
}

// ============================================================================
// Message Union Types
// ============================================================================

/** Messages sent from VS Code Extension Host to Webview */
export type ExtensionToWebviewMessage =
  | { type: 'SET_RUN'; payload: GraphDataPayload }
  | { type: 'SET_GRAPH_DATA'; payload: GraphDataPayload }
  | { type: 'UPDATE_SPANS'; payload: UpdateSpansPayload }
  | { type: 'SET_THEME'; payload: SetThemePayload }
  | { type: 'SELECT_NODE'; payload: SelectNodePayload };

/** Messages sent from Webview to VS Code Extension Host */
export type WebviewToExtensionMessage =
  | { type: 'READY' }
  | { type: 'JUMP_TO_LOCATION'; payload: JumpToLocationPayload }
  | { type: 'OPEN_EXTERNAL'; payload: OpenExternalPayload }
  | { type: 'OPEN_IN_BROWSER'; payload: OpenExternalPayload }
  | { type: 'SELECT_SPAN'; payload: SelectSpanPayload };

// ============================================================================
// Runtime Type Guards
// ============================================================================

export function isWebviewToExtensionMessage(msg: unknown): msg is WebviewToExtensionMessage {
  if (!msg || typeof msg !== 'object') return false;
  const m = msg as Record<string, unknown>;
  if (typeof m.type !== 'string') return false;

  switch (m.type) {
    case 'READY':
      return true;
    case 'JUMP_TO_LOCATION':
      return (
        !!m.payload &&
        typeof m.payload === 'object' &&
        typeof (m.payload as Record<string, unknown>).filePath === 'string'
      );
    case 'OPEN_EXTERNAL':
    case 'OPEN_IN_BROWSER':
      return (
        !!m.payload &&
        typeof m.payload === 'object' &&
        typeof (m.payload as Record<string, unknown>).url === 'string'
      );
    case 'SELECT_SPAN':
      return (
        !!m.payload &&
        typeof m.payload === 'object' &&
        typeof (m.payload as Record<string, unknown>).spanId === 'string'
      );
    default:
      return false;
  }
}

export function isExtensionToWebviewMessage(msg: unknown): msg is ExtensionToWebviewMessage {
  if (!msg || typeof msg !== 'object') return false;
  const m = msg as Record<string, unknown>;
  if (typeof m.type !== 'string') return false;

  switch (m.type) {
    case 'SET_RUN':
    case 'SET_GRAPH_DATA':
      return (
        !!m.payload &&
        typeof m.payload === 'object' &&
        typeof (m.payload as Record<string, unknown>).runId === 'string' &&
        Array.isArray((m.payload as Record<string, unknown>).nodes) &&
        Array.isArray((m.payload as Record<string, unknown>).edges)
      );
    case 'UPDATE_SPANS':
      return (
        !!m.payload &&
        typeof m.payload === 'object' &&
        Array.isArray((m.payload as Record<string, unknown>).spans)
      );
    case 'SET_THEME':
      return (
        !!m.payload &&
        typeof m.payload === 'object' &&
        typeof (m.payload as Record<string, unknown>).theme === 'string'
      );
    case 'SELECT_NODE':
      return (
        !!m.payload &&
        typeof m.payload === 'object' &&
        typeof (m.payload as Record<string, unknown>).nodeId === 'string'
      );
    default:
      return false;
  }
}

// ============================================================================
// Message Factory Helpers
// ============================================================================

export function createReadyMessage(): WebviewToExtensionMessage {
  return { type: 'READY' };
}

export function createJumpToLocationMessage(
  payload: JumpToLocationPayload
): WebviewToExtensionMessage {
  return { type: 'JUMP_TO_LOCATION', payload };
}

export function createOpenExternalMessage(url: string): WebviewToExtensionMessage {
  return { type: 'OPEN_EXTERNAL', payload: { url } };
}

export function createOpenInBrowserMessage(url: string): WebviewToExtensionMessage {
  return { type: 'OPEN_IN_BROWSER', payload: { url } };
}

export function createSelectSpanMessage(
  spanId: string,
  runId?: string
): WebviewToExtensionMessage {
  return { type: 'SELECT_SPAN', payload: { spanId, runId } };
}

export function createSetGraphDataMessage(
  payload: GraphDataPayload
): ExtensionToWebviewMessage {
  return { type: 'SET_GRAPH_DATA', payload };
}

export function createSetRunMessage(payload: GraphDataPayload): ExtensionToWebviewMessage {
  return { type: 'SET_RUN', payload };
}

export function createUpdateSpansMessage(
  payload: UpdateSpansPayload
): ExtensionToWebviewMessage {
  return { type: 'UPDATE_SPANS', payload };
}

export function createSetThemeMessage(
  theme: 'dark' | 'light' | 'high-contrast'
): ExtensionToWebviewMessage {
  return { type: 'SET_THEME', payload: { theme } };
}

export function createSelectNodeMessage(
  nodeId: string,
  spanId?: string
): ExtensionToWebviewMessage {
  return { type: 'SELECT_NODE', payload: { nodeId, spanId } };
}
