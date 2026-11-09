import { EventEmitter } from 'events';
import WebSocket from 'ws';
import { ILogger } from './outputChannel';
import {
  ConnectionStatus,
  parseServerMessage,
  ServerMessage,
  Span,
} from '../types/trace';

/** Options for configuring the WebSocket client */
export interface ClientOptions {
  host?: string;
  port?: number;
  path?: string;
  url?: string;
  reconnect?: boolean;
  initialBackoffMs?: number;
  maxBackoffMs?: number;
  backoffMultiplier?: number;
  heartbeatIntervalMs?: number;
  heartbeatTimeoutMs?: number;
  logger?: ILogger;
  /** Optional custom WebSocket factory for testing */
  webSocketFactory?: (url: string) => WebSocket;
}

/** Simple disposable interface compatible with vscode.Disposable */
export interface IDisposable {
  dispose(): void;
}

/**
 * Resilient WebSocket client for the AgentLoupe trace stream.
 *
 * Connects to ws://HOST:PORT/ws/stream (or /ws/traces), handles automatic
 * reconnection with exponential backoff, manages ping/pong heartbeats,
 * and emits typed trace events for downstream views and decorations.
 */
export class AgentLoupeClient implements IDisposable {
  private readonly url: string;
  private readonly reconnectEnabled: boolean;
  private readonly initialBackoffMs: number;
  private readonly maxBackoffMs: number;
  private readonly backoffMultiplier: number;
  private readonly heartbeatIntervalMs: number;
  private readonly heartbeatTimeoutMs: number;
  private readonly logger?: ILogger;
  private readonly wsFactory: (url: string) => WebSocket;

  private ws: WebSocket | null = null;
  private emitter = new EventEmitter();
  private status: ConnectionStatus = 'disconnected';
  private currentBackoffMs: number;
  private reconnectTimer: NodeJS.Timeout | null = null;
  private heartbeatInterval: NodeJS.Timeout | null = null;
  private heartbeatTimeout: NodeJS.Timeout | null = null;
  private isDisposed = false;
  private serverVersion: string | null = null;

  constructor(options: ClientOptions = {}) {
    const host = options.host ?? '127.0.0.1';
    const port = options.port ?? 8000;
    const wsPath = options.path ?? '/ws/stream';
    this.url = options.url ?? `ws://${host}:${port}${wsPath}`;
    this.reconnectEnabled = options.reconnect ?? true;
    this.initialBackoffMs = options.initialBackoffMs ?? 1000;
    this.maxBackoffMs = options.maxBackoffMs ?? 30000;
    this.backoffMultiplier = options.backoffMultiplier ?? 1.5;
    this.heartbeatIntervalMs = options.heartbeatIntervalMs ?? 15000;
    this.heartbeatTimeoutMs = options.heartbeatTimeoutMs ?? 10000;
    this.logger = options.logger;
    this.wsFactory = options.webSocketFactory ?? ((url: string) => new WebSocket(url));

    this.currentBackoffMs = this.initialBackoffMs;

    // Prevent unhandled error event crash when no consumer listener is registered
    this.emitter.on('error', () => {});
  }

  /** Current connection status */
  public get connectionStatus(): ConnectionStatus {
    return this.status;
  }

  /** AgentLoupe server version reported in handshake */
  public get version(): string | null {
    return this.serverVersion;
  }

  /** Target WebSocket URL */
  public get serverUrl(): string {
    return this.url;
  }

  /**
   * Connect to the AgentLoupe WebSocket server.
   */
  public connect(): void {
    if (this.isDisposed) {
      return;
    }

    if (this.ws && (this.ws.readyState === WebSocket.OPEN || this.ws.readyState === WebSocket.CONNECTING)) {
      return;
    }

    this.clearReconnectTimer();
    this.setStatus(this.status === 'disconnected' ? 'connecting' : 'reconnecting');

    if (this.logger) {
      this.logger.info(`Connecting to AgentLoupe WebSocket at ${this.url}...`);
    }

    try {
      this.ws = this.wsFactory(this.url);
      this.setupSocketHandlers(this.ws);
    } catch (err: unknown) {
      const error = err instanceof Error ? err : new Error(String(err));
      if (this.logger) {
        this.logger.error(`Failed to initiate WebSocket connection: ${error.message}`);
      }
      this.handleDisconnect();
    }
  }

  private setupSocketHandlers(socket: WebSocket): void {
    socket.on('open', () => {
      if (this.isDisposed || this.ws !== socket) {
        socket.close();
        return;
      }
      this.currentBackoffMs = this.initialBackoffMs;
      this.setStatus('connected');
      if (this.logger) {
        this.logger.info(`Connected to AgentLoupe WebSocket at ${this.url}`);
      }
      this.startHeartbeat();
    });

    socket.on('message', (data: WebSocket.RawData) => {
      if (this.isDisposed || this.ws !== socket) {
        return;
      }
      this.handleIncomingData(data);
    });

    socket.on('close', (code: number, reason: Buffer) => {
      if (this.ws === socket) {
        this.ws = null;
      }
      const reasonStr = reason ? reason.toString() : 'None';
      if (this.logger && !this.isDisposed) {
        this.logger.info(`AgentLoupe WebSocket closed (code: ${code}, reason: ${reasonStr})`);
      }
      this.handleDisconnect();
    });

    socket.on('error', (err: Error) => {
      if (this.logger && !this.isDisposed) {
        this.logger.warn(`AgentLoupe WebSocket error: ${err.message}`);
      }
      this.emitter.emit('error', err);
    });
  }

  private handleIncomingData(rawData: WebSocket.RawData): void {
    let text: string;
    if (typeof rawData === 'string') {
      text = rawData;
    } else if (Buffer.isBuffer(rawData)) {
      text = rawData.toString('utf8');
    } else if (Array.isArray(rawData)) {
      text = Buffer.concat(rawData).toString('utf8');
    } else {
      text = Buffer.from(rawData).toString('utf8');
    }

    const msg = parseServerMessage(text);
    if (!msg) {
      if (this.logger) {
        this.logger.debug(`Ignored unparsed WebSocket message: ${text.slice(0, 100)}`);
      }
      return;
    }

    this.dispatchMessage(msg);
  }

  private dispatchMessage(msg: ServerMessage): void {
    switch (msg.type) {
      case 'hello':
        this.serverVersion = msg.version;
        if (this.logger) {
          this.logger.info(`Handshake established with AgentLoupe server v${msg.version}`);
        }
        this.emitter.emit('hello', msg.version);
        break;

      case 'backlog':
        if (this.logger) {
          this.logger.debug(`Received trace backlog containing ${msg.data.length} spans`);
        }
        this.emitter.emit('backlog', msg.data);
        break;

      case 'span':
        this.emitter.emit('span', msg.data);
        break;

      case 'spans':
        this.emitter.emit('spans', msg.data);
        break;

      case 'pong':
        this.clearHeartbeatTimeout();
        break;
    }
  }

  private startHeartbeat(): void {
    this.stopHeartbeat();
    this.heartbeatInterval = setInterval(() => {
      this.sendPing();
    }, this.heartbeatIntervalMs);
  }

  private sendPing(): void {
    if (!this.ws || this.ws.readyState !== WebSocket.OPEN) {
      return;
    }

    try {
      this.ws.send(JSON.stringify({ type: 'ping' }));
      this.heartbeatTimeout = setTimeout(() => {
        if (this.logger) {
          this.logger.warn('Heartbeat timed out without receiving pong. Reconnecting...');
        }
        if (this.ws) {
          try {
            this.ws.terminate();
          } catch {}
          this.ws = null;
        }
        this.handleDisconnect();
      }, this.heartbeatTimeoutMs);
    } catch (err: unknown) {
      if (this.logger) {
        this.logger.debug(`Failed to send ping: ${err instanceof Error ? err.message : String(err)}`);
      }
    }
  }

  private clearHeartbeatTimeout(): void {
    if (this.heartbeatTimeout) {
      clearTimeout(this.heartbeatTimeout);
      this.heartbeatTimeout = null;
    }
  }

  private stopHeartbeat(): void {
    if (this.heartbeatInterval) {
      clearInterval(this.heartbeatInterval);
      this.heartbeatInterval = null;
    }
    this.clearHeartbeatTimeout();
  }

  private handleDisconnect(): void {
    this.stopHeartbeat();
    if (this.isDisposed) {
      this.setStatus('disconnected');
      return;
    }

    if (!this.reconnectEnabled) {
      this.setStatus('disconnected');
      return;
    }

    this.setStatus('reconnecting');
    this.scheduleReconnect();
  }

  private scheduleReconnect(): void {
    this.clearReconnectTimer();

    const delay = this.currentBackoffMs;
    if (this.logger) {
      this.logger.info(`Reconnecting in ${Math.round(delay)}ms...`);
    }

    this.reconnectTimer = setTimeout(() => {
      this.reconnectTimer = null;
      this.connect();
    }, delay);

    // Exponential increase capped at maxBackoffMs
    this.currentBackoffMs = Math.min(
      this.currentBackoffMs * this.backoffMultiplier,
      this.maxBackoffMs
    );
  }

  private clearReconnectTimer(): void {
    if (this.reconnectTimer) {
      clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
  }

  private setStatus(status: ConnectionStatus): void {
    if (this.status !== status) {
      this.status = status;
      this.emitter.emit('statusChange', status);
    }
  }

  /**
   * Subscribe to single span ingestion events.
   */
  public onSpan(listener: (span: Span) => void): IDisposable {
    this.emitter.on('span', listener);
    return {
      dispose: () => this.emitter.off('span', listener),
    };
  }

  /**
   * Subscribe to batched span ingestion events.
   */
  public onSpans(listener: (spans: Span[]) => void): IDisposable {
    this.emitter.on('spans', listener);
    return {
      dispose: () => this.emitter.off('spans', listener),
    };
  }

  /**
   * Subscribe to historical backlog spans sent upon connection handshake.
   */
  public onBacklog(listener: (spans: Span[]) => void): IDisposable {
    this.emitter.on('backlog', listener);
    return {
      dispose: () => this.emitter.off('backlog', listener),
    };
  }

  /**
   * Subscribe to connection status transitions.
   */
  public onStatusChange(listener: (status: ConnectionStatus) => void): IDisposable {
    this.emitter.on('statusChange', listener);
    return {
      dispose: () => this.emitter.off('statusChange', listener),
    };
  }

  /**
   * Subscribe to socket errors.
   */
  public onError(listener: (err: Error) => void): IDisposable {
    this.emitter.on('error', listener);
    return {
      dispose: () => this.emitter.off('error', listener),
    };
  }

  /**
   * Subscribe to server handshake hello events.
   */
  public onHello(listener: (version: string) => void): IDisposable {
    this.emitter.on('hello', listener);
    return {
      dispose: () => this.emitter.off('hello', listener),
    };
  }

  /**
   * Disconnect and release all resources.
   */
  public disconnect(): void {
    this.isDisposed = true;
    this.clearReconnectTimer();
    this.stopHeartbeat();

    if (this.ws) {
      const socket = this.ws;
      this.ws = null;
      socket.removeAllListeners();
      // Absorb any close/termination errors (e.g. aborting in CONNECTING state)
      socket.on('error', () => {});
      try {
        if (socket.readyState === WebSocket.OPEN) {
          socket.close(1000, 'AgentLoupe extension disconnected');
        } else {
          socket.terminate();
        }
      } catch {}
    }

    this.setStatus('disconnected');
    this.emitter.removeAllListeners();
  }

  public dispose(): void {
    this.disconnect();
  }
}
