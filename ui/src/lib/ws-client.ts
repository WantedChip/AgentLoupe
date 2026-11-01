import { ConnectionStatusType, ServerMessage } from '../types/span';

export interface SpanStreamClientOptions {
  url?: string;
  autoReconnect?: boolean;
  baseDelayMs?: number;
  maxDelayMs?: number;
  onMessage?: (message: ServerMessage) => void;
  onStatusChange?: (status: ConnectionStatusType) => void;
  onError?: (error: Event) => void;
}

export class SpanStreamClient {
  private url: string;
  private autoReconnect: boolean;
  private baseDelayMs: number;
  private maxDelayMs: number;
  private reconnectAttempts = 0;
  private reconnectTimer: number | null = null;
  private socket: WebSocket | null = null;
  private isManuallyClosed = false;

  private onMessageCallback?: (message: ServerMessage) => void;
  private onStatusChangeCallback?: (status: ConnectionStatusType) => void;
  private onErrorCallback?: (error: Event) => void;

  constructor(options: SpanStreamClientOptions = {}) {
    this.url = options.url || this.getDefaultUrl();
    this.autoReconnect = options.autoReconnect ?? true;
    this.baseDelayMs = options.baseDelayMs ?? 250;
    this.maxDelayMs = options.maxDelayMs ?? 5000;
    this.onMessageCallback = options.onMessage;
    this.onStatusChangeCallback = options.onStatusChange;
    this.onErrorCallback = options.onError;
  }

  private getDefaultUrl(): string {
    if (typeof window === 'undefined') {
      return 'ws://127.0.0.1:8000/ws/stream';
    }
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const host = window.location.host;
    return `${protocol}//${host}/ws/stream`;
  }

  public setCallbacks(callbacks: {
    onMessage?: (message: ServerMessage) => void;
    onStatusChange?: (status: ConnectionStatusType) => void;
    onError?: (error: Event) => void;
  }): void {
    if (callbacks.onMessage) this.onMessageCallback = callbacks.onMessage;
    if (callbacks.onStatusChange) this.onStatusChangeCallback = callbacks.onStatusChange;
    if (callbacks.onError) this.onErrorCallback = callbacks.onError;
  }

  public connect(): void {
    this.isManuallyClosed = false;
    this.clearReconnectTimer();

    if (
      this.socket &&
      (this.socket.readyState === WebSocket.OPEN ||
        this.socket.readyState === WebSocket.CONNECTING)
    ) {
      return;
    }

    const currentStatus: ConnectionStatusType =
      this.reconnectAttempts > 0 ? 'reconnecting' : 'connecting';
    this.onStatusChangeCallback?.(currentStatus);

    try {
      this.socket = new WebSocket(this.url);

      this.socket.onopen = () => {
        this.reconnectAttempts = 0;
        this.clearReconnectTimer();
        this.onStatusChangeCallback?.('open');
      };

      this.socket.onmessage = (event: MessageEvent) => {
        try {
          const parsed = JSON.parse(event.data) as ServerMessage;
          this.onMessageCallback?.(parsed);
        } catch (err) {
          console.warn('[AgentLoupe WS] Failed to parse WebSocket message:', err, event.data);
        }
      };

      this.socket.onerror = (event: Event) => {
        this.onErrorCallback?.(event);
      };

      this.socket.onclose = () => {
        this.socket = null;
        if (this.isManuallyClosed || !this.autoReconnect) {
          this.onStatusChangeCallback?.('closed');
        } else {
          this.scheduleReconnect();
        }
      };
    } catch (err) {
      console.warn('[AgentLoupe WS] Connection initialization failed:', err);
      this.scheduleReconnect();
    }
  }

  private scheduleReconnect(): void {
    this.clearReconnectTimer();
    this.onStatusChangeCallback?.('reconnecting');

    // Exponential backoff: base * 2^attempts, capped at maxDelayMs, plus 0-100ms jitter
    const backoff = Math.min(
      this.maxDelayMs,
      this.baseDelayMs * Math.pow(2, this.reconnectAttempts)
    );
    const jitter = Math.random() * 100;
    const delay = Math.round(backoff + jitter);

    this.reconnectAttempts++;

    this.reconnectTimer = window.setTimeout(() => {
      this.connect();
    }, delay);
  }

  private clearReconnectTimer(): void {
    if (this.reconnectTimer !== null) {
      clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
  }

  public disconnect(): void {
    this.isManuallyClosed = true;
    this.clearReconnectTimer();

    if (this.socket) {
      try {
        this.socket.close();
      } catch {
        // Ignore close errors
      }
      this.socket = null;
    }
    this.onStatusChangeCallback?.('closed');
  }

  public send(data: unknown): void {
    if (this.socket && this.socket.readyState === WebSocket.OPEN) {
      this.socket.send(typeof data === 'string' ? data : JSON.stringify(data));
    } else {
      console.warn('[AgentLoupe WS] Cannot send message, socket not open');
    }
  }
}
