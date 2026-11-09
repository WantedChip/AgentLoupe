import assert from 'node:assert/strict';
import { afterEach, beforeEach, describe, it } from 'node:test';
import { WebSocketServer, WebSocket as WsClient } from 'ws';
import { AgentLoupeClient } from '../src/server/client';
import { Span } from '../src/types/trace';

describe('AgentLoupe WebSocket Client', () => {
  let wss: WebSocketServer | null = null;
  let serverPort = 0;
  let lastServerWs: WsClient | null = null;

  beforeEach(async () => {
    await new Promise<void>((resolve) => {
      wss = new WebSocketServer({ port: 0, host: '127.0.0.1' }, () => {
        const addr = wss!.address() as { port: number };
        serverPort = addr.port;
        resolve();
      });

      wss.on('connection', (ws) => {
        lastServerWs = ws;
      });
    });
  });

  afterEach(async () => {
    if (wss) {
      await new Promise<void>((resolve) => wss!.close(() => resolve()));
      wss = null;
      lastServerWs = null;
    }
  });

  const dummySpan: Span = {
    trace_id: '11111111111111112222222222222222',
    span_id: '3333333344444444',
    parent_span_id: null,
    name: 'agent_step',
    kind: 'INTERNAL',
    start_time: 1700000000000,
    end_time: 1700000001000,
    status: 'OK',
    status_message: null,
    attributes: { 'agentloupe.run_id': 'run-1' },
    run_id: 'run-1',
  };

  it('connects, receives hello handshake, and updates connection status', async () => {
    const client = new AgentLoupeClient({
      host: '127.0.0.1',
      port: serverPort,
      path: '/ws/stream',
      reconnect: false,
    });

    try {
      const helloPromise = new Promise<string>((resolve) => {
        client.onHello((version) => resolve(version));
      });

      const connectedPromise = new Promise<void>((resolve) => {
        client.onStatusChange((status) => {
          if (status === 'connected') resolve();
        });
      });

      client.connect();

      // Wait for server to receive connection and send hello handshake
      await new Promise<void>((resolve) => {
        const interval = setInterval(() => {
          if (lastServerWs && lastServerWs.readyState === WsClient.OPEN) {
            clearInterval(interval);
            lastServerWs.send(JSON.stringify({ type: 'hello', version: '0.8.2' }));
            resolve();
          }
        }, 20);
      });

      await connectedPromise;
      const version = await helloPromise;

      assert.equal(version, '0.8.2');
      assert.equal(client.version, '0.8.2');
      assert.equal(client.connectionStatus, 'connected');
    } finally {
      client.disconnect();
    }
  });

  it('receives and emits backlog, single span, and batched spans events', async () => {
    const client = new AgentLoupeClient({
      host: '127.0.0.1',
      port: serverPort,
      path: '/ws/stream',
      reconnect: false,
    });

    try {
      const backlogPromise = new Promise<Span[]>((resolve) => {
        client.onBacklog((spans) => resolve(spans));
      });
      const spanPromise = new Promise<Span>((resolve) => {
        client.onSpan((span) => resolve(span));
      });
      const spansPromise = new Promise<Span[]>((resolve) => {
        client.onSpans((spans) => resolve(spans));
      });

      client.connect();

      await new Promise<void>((resolve) => {
        const interval = setInterval(() => {
          if (lastServerWs && lastServerWs.readyState === WsClient.OPEN) {
            clearInterval(interval);
            // 1. Send backlog
            lastServerWs.send(JSON.stringify({ type: 'backlog', data: [dummySpan] }));
            // 2. Send single span
            lastServerWs.send(JSON.stringify({ type: 'span', data: dummySpan }));
            // 3. Send batched spans
            lastServerWs.send(JSON.stringify({ type: 'spans', data: [dummySpan, dummySpan] }));
            resolve();
          }
        }, 20);
      });

      const backlog = await backlogPromise;
      assert.equal(backlog.length, 1);
      assert.equal(backlog[0].span_id, dummySpan.span_id);

      const span = await spanPromise;
      assert.equal(span.name, 'agent_step');

      const spans = await spansPromise;
      assert.equal(spans.length, 2);
    } finally {
      client.disconnect();
    }
  });

  it('sends ping heartbeat and handles pong response', async () => {
    const client = new AgentLoupeClient({
      host: '127.0.0.1',
      port: serverPort,
      path: '/ws/stream',
      heartbeatIntervalMs: 100, // rapid heartbeat for testing
      heartbeatTimeoutMs: 500,
      reconnect: false,
    });

    try {
      const pingReceivedPromise = new Promise<void>((resolve) => {
        const interval = setInterval(() => {
          if (lastServerWs) {
            clearInterval(interval);
            lastServerWs.on('message', (raw) => {
              const msg = JSON.parse(raw.toString());
              if (msg.type === 'ping') {
                lastServerWs!.send(JSON.stringify({ type: 'pong' }));
                resolve();
              }
            });
          }
        }, 20);
      });

      client.connect();
      await pingReceivedPromise;
      assert.equal(client.connectionStatus, 'connected');
    } finally {
      client.disconnect();
    }
  });

  it('triggers reconnect status when server abruptly terminates', async () => {
    const client = new AgentLoupeClient({
      host: '127.0.0.1',
      port: serverPort,
      path: '/ws/stream',
      reconnect: true,
      initialBackoffMs: 100,
      maxBackoffMs: 500,
      backoffMultiplier: 2.0,
    });

    try {
      const reconnectingPromise = new Promise<void>((resolve) => {
        client.onStatusChange((status) => {
          if (status === 'reconnecting') resolve();
        });
      });

      client.connect();

      // Wait until connection is open, then close from server side
      await new Promise<void>((resolve) => {
        const interval = setInterval(() => {
          if (lastServerWs && lastServerWs.readyState === WsClient.OPEN) {
            clearInterval(interval);
            lastServerWs.close(1001, 'Server shutting down');
            resolve();
          }
        }, 20);
      });

      await reconnectingPromise;
      assert.equal(client.connectionStatus, 'reconnecting');
    } finally {
      client.disconnect();
    }
  });

  it('disconnects and cleans up cleanly when dispose() is called', () => {
    const client = new AgentLoupeClient({
      host: '127.0.0.1',
      port: serverPort,
      path: '/ws/stream',
    });

    client.connect();
    client.dispose();

    assert.equal(client.connectionStatus, 'disconnected');
  });
});
