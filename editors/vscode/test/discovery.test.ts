import assert from 'node:assert/strict';
import * as http from 'node:http';
import { afterEach, beforeEach, describe, it } from 'node:test';
import {
  checkServerHealth,
  killProcessTree,
  ServerDiscovery,
  ServerHealthData,
} from '../src/server/discovery';

describe('Server Discovery & Health Check', () => {
  let mockServer: http.Server | null = null;
  let serverPort = 0;

  afterEach(async () => {
    if (mockServer) {
      await new Promise<void>((resolve) => mockServer!.close(() => resolve()));
      mockServer = null;
    }
  });

  function startMockHttpServer(routes: Record<string, { status: number; body: unknown }>): Promise<number> {
    return new Promise((resolve) => {
      mockServer = http.createServer((req, res) => {
        const route = routes[req.url ?? ''];
        if (route) {
          res.writeHead(route.status, { 'Content-Type': 'application/json' });
          res.end(JSON.stringify(route.body));
        } else {
          res.writeHead(404, { 'Content-Type': 'application/json' });
          res.end(JSON.stringify({ error: 'not found' }));
        }
      });
      mockServer.listen(0, '127.0.0.1', () => {
        const addr = mockServer!.address() as { port: number };
        serverPort = addr.port;
        resolve(addr.port);
      });
    });
  }

  it('detects healthy server via /api/health', async () => {
    const healthPayload: ServerHealthData = {
      status: 'ok',
      version: '0.8.2',
      pid: 12345,
      uptime_seconds: 120,
      idle_timeout: 1800,
      db_path: '/tmp/traces.db',
    };

    const port = await startMockHttpServer({
      '/api/health': { status: 200, body: healthPayload },
    });

    const result = await checkServerHealth('127.0.0.1', port, 1000);
    assert.equal(result.running, true);
    assert.equal(result.version, '0.8.2');
    assert.equal(result.pid, 12345);
    assert.ok(result.endpoint?.includes('/api/health'));
    assert.equal(result.data?.status, 'ok');
  });

  it('falls back to /health if /api/health returns 404', async () => {
    const healthPayload: ServerHealthData = {
      status: 'ok',
      version: '0.8.2',
      pid: 99999,
      uptime_seconds: 45,
      idle_timeout: 1800,
      db_path: '/tmp/fallback.db',
    };

    const port = await startMockHttpServer({
      '/api/health': { status: 404, body: { error: 'not found' } },
      '/health': { status: 200, body: healthPayload },
    });

    const result = await checkServerHealth('127.0.0.1', port, 1000);
    assert.equal(result.running, true);
    assert.equal(result.version, '0.8.2');
    assert.equal(result.pid, 99999);
    assert.ok(result.endpoint?.includes('/health'));
  });

  it('reports running: false when server is not reachable', async () => {
    // Port 65432 is arbitrary and unlikely to have an active server
    const result = await checkServerHealth('127.0.0.1', 65432, 200);
    assert.equal(result.running, false);
    assert.ok(result.error);
  });

  it('ensureServer returns healthy immediately if already running without spawning', async () => {
    const healthPayload: ServerHealthData = {
      status: 'ok',
      version: '0.8.2',
      pid: 54321,
      uptime_seconds: 10,
      idle_timeout: 1800,
      db_path: '/tmp/traces.db',
    };

    const port = await startMockHttpServer({
      '/api/health': { status: 200, body: healthPayload },
    });

    const discovery = new ServerDiscovery({
      host: '127.0.0.1',
      port,
      autoSpawn: true,
    });

    try {
      const result = await discovery.ensureServer();
      assert.equal(result.running, true);
      assert.equal(result.version, '0.8.2');
      assert.equal(result.pid, 54321);
    } finally {
      discovery.dispose();
    }
  });

  it('ensureServer respects autoSpawn: false and does not spawn when server offline', async () => {
    const discovery = new ServerDiscovery({
      host: '127.0.0.1',
      port: 65433,
      autoSpawn: false,
    });

    try {
      const result = await discovery.ensureServer();
      assert.equal(result.running, false);
    } finally {
      discovery.dispose();
    }
  });

  it('spawns child process daemon and successfully terminates on dispose', async () => {
    // Test daemon spawn using a mock node script that spins up a lightweight HTTP health server
    const mockDaemonScript = `
      const http = require('http');
      const server = http.createServer((req, res) => {
        if (req.url === '/api/health') {
          res.writeHead(200, { 'Content-Type': 'application/json' });
          res.end(JSON.stringify({ status: 'ok', version: '0.8.2-test', pid: process.pid, uptime_seconds: 1, idle_timeout: 0, db_path: 'test.db' }));
        } else {
          res.writeHead(404);
          res.end();
        }
      });
      server.listen(65434, '127.0.0.1');
    `;

    const discovery = new ServerDiscovery({
      host: '127.0.0.1',
      port: 65434,
      autoSpawn: true,
      spawnCommand: `node -e "${mockDaemonScript.replace(/\n/g, ' ')}"`,
      spawnTimeoutMs: 5000,
    });

    try {
      const result = await discovery.ensureServer();
      assert.equal(result.running, true);
      assert.equal(result.version, '0.8.2-test');
      assert.ok(result.pid);
    } finally {
      discovery.dispose();
    }

    // Verify after disposal that the daemon is cleanly killed
    await new Promise((res) => setTimeout(res, 500));
    const postCheck = await checkServerHealth('127.0.0.1', 65434, 300);
    assert.equal(postCheck.running, false);
  });
});
