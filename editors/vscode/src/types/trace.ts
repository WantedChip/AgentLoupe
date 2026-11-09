/**
 * Shared TypeScript definitions for AgentLoupe spans, traces, checkpoints,
 * decision rationales, and WebSocket events.
 *
 * Mirrors the SQLite schema (schema.sql) and backend Pydantic models.
 */

// ============================================================================
// OpenTelemetry & AgentLoupe Semantic Conventions
// ============================================================================

/** OpenTelemetry standard code semantic convention keys */
export const CODE_SEMCONV = {
  FUNCTION: 'code.function',
  NAMESPACE: 'code.namespace',
  FILEPATH: 'code.filepath',
  LINENO: 'code.lineno',
} as const;

/** OpenTelemetry standard GenAI semantic convention keys */
export const GEN_AI_SEMCONV = {
  SYSTEM: 'gen_ai.system',
  OPERATION_NAME: 'gen_ai.operation.name',
  REQUEST_MODEL: 'gen_ai.request.model',
  REQUEST_TEMPERATURE: 'gen_ai.request.temperature',
  REQUEST_MAX_TOKENS: 'gen_ai.request.max_tokens',
  RESPONSE_MODEL: 'gen_ai.response.model',
  USAGE_INPUT_TOKENS: 'gen_ai.usage.input_tokens',
  USAGE_OUTPUT_TOKENS: 'gen_ai.usage.output_tokens',
  USAGE_TOTAL_TOKENS: 'gen_ai.usage.total_tokens',
} as const;

/** AgentLoupe extended semantic convention keys */
export const AGENTLOUPE_SEMCONV = {
  RUN_ID: 'agentloupe.run_id',
  NODE_NAME: 'agentloupe.node.name',
  SUBGRAPH: 'agentloupe.subgraph',
  SESSION_ID: 'agentloupe.session_id',
  DECISION_REASON: 'agentloupe.decision.reason',
  DECISION_SELECTED_EDGE: 'agentloupe.decision.selected_edge',
  DECISION_CONFIDENCE: 'agentloupe.decision.confidence',
  TTFT_MS: 'agentloupe.ttft_ms',
  MCP_TOOL_NAME: 'agentloupe.mcp.tool_name',
  MCP_SERVER: 'agentloupe.mcp.server',
} as const;

// ============================================================================
// Core Telemetry Types
// ============================================================================

/** Individual timestamped event attached to a span */
export interface SpanEvent {
  name: string;
  timestamp: number;
  attributes?: Record<string, unknown>;
}

/** OpenTelemetry-native span matching AgentLoupe SQLite schema and stream payload */
export interface Span {
  trace_id: string;
  span_id: string;
  parent_span_id: string | null;
  name: string;
  kind: string;
  start_time: number;
  end_time: number | null;
  status: string;
  status_message: string | null;
  resource?: Record<string, unknown>;
  attributes: Record<string, unknown>;
  run_id: string;
  events?: SpanEvent[];
}

/** Code location attributes extracted from a span */
export interface CodeLocation {
  filePath?: string;
  lineNo?: number;
  functionName?: string;
  namespace?: string;
}

/** Group of spans sharing a trace / run identifier */
export interface Trace {
  trace_id: string;
  run_id: string;
  spans: Span[];
  root_span?: Span;
  start_time: number;
  end_time: number | null;
  duration_ms?: number;
}

/** Captured decision rationale matching the SQLite `decision_rationale` table */
export interface DecisionRationale {
  span_id: string;
  run_id: string;
  node_name?: string | null;
  selected_edge?: string | null;
  reason?: string | null;
  confidence?: number | null;
  created_at?: number;
}

/** Captured state checkpoint matching the SQLite `checkpoints` table */
export interface Checkpoint {
  checkpoint_id: string;
  thread_id: string;
  run_id: string;
  parent_checkpoint_id?: string | null;
  checkpoint_ns: string;
  superstep_index: number;
  state_blob?: string;
  state?: unknown;
  metadata_json?: string;
  metadata?: Record<string, unknown>;
  checkpoint_json?: string;
  created_at: number;
}

// ============================================================================
// WebSocket Protocol Events
// ============================================================================

/** Initial handshake event sent by the server upon client connection */
export interface HelloEvent {
  type: 'hello';
  version: string;
}

/** Initial backlog event sent by the server containing recent historical spans */
export interface BacklogEvent {
  type: 'backlog';
  data: Span[];
}

/** Real-time event containing a single newly ingested span */
export interface SpanEventMessage {
  type: 'span';
  data: Span;
}

/** Real-time batch event containing multiple newly ingested spans */
export interface SpansEventMessage {
  type: 'spans';
  data: Span[];
}

/** Heartbeat ping event sent by the client */
export interface PingEvent {
  type: 'ping';
}

/** Heartbeat pong response sent by the server */
export interface PongEvent {
  type: 'pong';
}

/** All valid server-to-client messages */
export type ServerMessage =
  | HelloEvent
  | BacklogEvent
  | SpanEventMessage
  | SpansEventMessage
  | PongEvent;

/** All valid client-to-server messages */
export type ClientMessage = PingEvent;

/** WebSocket connection status */
export type ConnectionStatus =
  | 'disconnected'
  | 'connecting'
  | 'connected'
  | 'reconnecting';

// ============================================================================
// Type Guards & Utility Functions
// ============================================================================

/** Type guard verifying an unknown object has valid Span properties */
export function isSpan(obj: unknown): obj is Span {
  if (!obj || typeof obj !== 'object') {
    return false;
  }
  const candidate = obj as Record<string, unknown>;
  return (
    typeof candidate.trace_id === 'string' &&
    typeof candidate.span_id === 'string' &&
    typeof candidate.name === 'string' &&
    typeof candidate.kind === 'string' &&
    typeof candidate.start_time === 'number' &&
    typeof candidate.status === 'string' &&
    typeof candidate.run_id === 'string' &&
    candidate.attributes !== null &&
    typeof candidate.attributes === 'object'
  );
}

/** Type guard verifying an unknown object is a valid ServerMessage */
export function isServerMessage(obj: unknown): obj is ServerMessage {
  if (!obj || typeof obj !== 'object') {
    return false;
  }
  const candidate = obj as Record<string, unknown>;
  const type = candidate.type;
  if (typeof type !== 'string') {
    return false;
  }

  switch (type) {
    case 'hello':
      return typeof candidate.version === 'string';
    case 'backlog':
      return Array.isArray(candidate.data);
    case 'span':
      return isSpan(candidate.data);
    case 'spans':
      return Array.isArray(candidate.data);
    case 'pong':
      return true;
    default:
      return false;
  }
}

export function isHelloEvent(msg: ServerMessage): msg is HelloEvent {
  return msg.type === 'hello';
}

export function isBacklogEvent(msg: ServerMessage): msg is BacklogEvent {
  return msg.type === 'backlog';
}

export function isSpanEventMessage(msg: ServerMessage): msg is SpanEventMessage {
  return msg.type === 'span';
}

export function isSpansEventMessage(msg: ServerMessage): msg is SpansEventMessage {
  return msg.type === 'spans';
}

export function isPongEvent(msg: ServerMessage): msg is PongEvent {
  return msg.type === 'pong';
}

/**
 * Safely parse a raw string from WebSocket into a typed ServerMessage.
 * Returns null if the JSON is malformed or does not match any recognized ServerMessage type.
 */
export function parseServerMessage(raw: string): ServerMessage | null {
  try {
    const parsed = JSON.parse(raw);
    if (isServerMessage(parsed)) {
      return parsed;
    }
    return null;
  } catch {
    return null;
  }
}

/**
 * Extract code semantic location (file path, line number, function, namespace) from span attributes.
 */
export function extractCodeLocation(span: Span): CodeLocation | null {
  const attrs = span.attributes;
  if (!attrs) {
    return null;
  }

  const filePath = (attrs[CODE_SEMCONV.FILEPATH] ?? attrs['code.filepath']) as string | undefined;
  const rawLineNo = attrs[CODE_SEMCONV.LINENO] ?? attrs['code.lineno'];
  const functionName = (attrs[CODE_SEMCONV.FUNCTION] ?? attrs['code.function']) as string | undefined;
  const namespace = (attrs[CODE_SEMCONV.NAMESPACE] ?? attrs['code.namespace']) as string | undefined;

  let lineNo: number | undefined;
  if (typeof rawLineNo === 'number') {
    lineNo = rawLineNo;
  } else if (typeof rawLineNo === 'string') {
    const parsed = parseInt(rawLineNo, 10);
    if (!isNaN(parsed)) {
      lineNo = parsed;
    }
  }

  if (!filePath && lineNo === undefined && !functionName && !namespace) {
    return null;
  }

  return {
    filePath,
    lineNo,
    functionName,
    namespace,
  };
}
