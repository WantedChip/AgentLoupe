export type ConnectionStatusType = 'connecting' | 'open' | 'closed' | 'reconnecting';

export interface SpanEvent {
  name: string;
  timestamp: number;
  attributes: Record<string, any>;
}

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
  resource?: Record<string, any>;
  attributes: Record<string, any>;
  run_id: string;
  events?: SpanEvent[];
}

export type ServerMessage =
  | { type: 'hello'; version: string }
  | { type: 'backlog'; data: Span[] }
  | { type: 'span'; data: Span }
  | { type: 'spans'; data: Span[] }
  | { type: 'pong' };
