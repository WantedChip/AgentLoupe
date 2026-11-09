import { ChildProcess, spawn, spawnSync } from 'child_process';
import * as http from 'http';
import { ILogger } from './outputChannel';

/** Health check response data model matching backend /health and /api/health */
export interface ServerHealthData {
  status: string;
  version: string;
  pid: number;
  uptime_seconds: number;
  idle_timeout: number;
  last_activity?: number;
  db_path: string;
}

/** Result of a server health check */
export interface HealthCheckResult {
  running: boolean;
  version?: string;
  pid?: number;
  data?: ServerHealthData;
  error?: string;
  endpoint?: string;
}

/** Options for server discovery and daemon lifecycle */
export interface DiscoveryOptions {
  host?: string;
  port?: number;
  autoSpawn?: boolean;
  spawnCommand?: string;
  cwd?: string;
  healthTimeoutMs?: number;
  spawnTimeoutMs?: number;
  logger?: ILogger;
}

/**
 * Perform an HTTP GET request with a timeout to verify server health.
 */
function httpGetJson<T>(url: string, timeoutMs: number): Promise<{ statusCode: number; data: T }> {
  return new Promise((resolve, reject) => {
    const parsed = new URL(url);
    const req = http.request(
      {
        hostname: parsed.hostname,
        port: parsed.port,
        path: parsed.pathname + parsed.search,
        method: 'GET',
        timeout: timeoutMs,
        headers: {
          Accept: 'application/json',
        },
      },
      (res) => {
        let raw = '';
        res.setEncoding('utf8');
        res.on('data', (chunk) => {
          raw += chunk;
        });
        res.on('end', () => {
          try {
            const data = JSON.parse(raw);
            resolve({ statusCode: res.statusCode || 200, data });
          } catch {
            reject(new Error(`Invalid JSON response from ${url}: ${raw.slice(0, 100)}`));
          }
        });
      }
    );

    req.on('timeout', () => {
      req.destroy();
      reject(new Error(`Health check request timed out after ${timeoutMs}ms: ${url}`));
    });

    req.on('error', (err) => {
      reject(err);
    });

    req.end();
  });
}

/**
 * Check if the AgentLoupe local server is running by probing /api/health and /health.
 */
export async function checkServerHealth(
  host = '127.0.0.1',
  port = 8000,
  timeoutMs = 2000
): Promise<HealthCheckResult> {
  const endpoints = [
    `http://${host}:${port}/api/health`,
    `http://${host}:${port}/health`,
  ];

  let lastError = 'Unknown error';

  for (const url of endpoints) {
    try {
      const { statusCode, data } = await httpGetJson<ServerHealthData>(url, timeoutMs);
      if (statusCode === 200 && data && data.status === 'ok') {
        return {
          running: true,
          version: data.version,
          pid: data.pid,
          data,
          endpoint: url,
        };
      }
      lastError = `Server returned status code ${statusCode} on ${url}`;
    } catch (err: unknown) {
      lastError = err instanceof Error ? err.message : String(err);
    }
  }

  return {
    running: false,
    error: lastError,
  };
}

/**
 * Cleanly kill a child process and its child tree across platforms (especially Windows).
 */
export function killProcessTree(child: ChildProcess): void {
  if (!child.pid || child.killed) {
    return;
  }

  const pid = child.pid;
  if (process.platform === 'win32') {
    try {
      spawnSync('taskkill', ['/pid', String(pid), '/T', '/F'], {
        stdio: 'ignore',
        windowsHide: true,
      });
    } catch {}
  }

  try {
    child.kill('SIGTERM');
  } catch {}
}

/**
 * Manages discovery, health checks, and daemon auto-spawning for AgentLoupe local server.
 */
export class ServerDiscovery {
  private spawnedProcess: ChildProcess | null = null;
  private isDisposed = false;

  constructor(private readonly defaultOptions: DiscoveryOptions = {}) {}

  /**
   * Spawns the local daemon and polls until the server reports healthy or times out.
   */
  public async spawnDaemon(options?: DiscoveryOptions): Promise<HealthCheckResult> {
    const opts = { ...this.defaultOptions, ...options };
    const host = opts.host ?? '127.0.0.1';
    const port = opts.port ?? 8000;
    const command = opts.spawnCommand ?? 'uv run agentloupe server';
    const cwd = opts.cwd ?? process.cwd();
    const spawnTimeoutMs = opts.spawnTimeoutMs ?? 15000;
    const logger = opts.logger;

    if (logger) {
      logger.info(`Spawning AgentLoupe daemon via: "${command}" (cwd: ${cwd})`);
    }

    const child = spawn(command, {
      shell: true,
      cwd,
      env: {
        ...process.env,
        AGENTLOUPE_HOST: host,
        AGENTLOUPE_PORT: String(port),
      },
      stdio: ['ignore', 'pipe', 'pipe'],
      windowsHide: true,
    });

    this.spawnedProcess = child;

    child.stdout?.on('data', (data: Buffer) => {
      const msg = data.toString().trimEnd();
      if (logger && msg) {
        logger.debug(`[daemon stdout] ${msg}`);
      }
    });

    child.stderr?.on('data', (data: Buffer) => {
      const msg = data.toString().trimEnd();
      if (logger && msg) {
        logger.debug(`[daemon stderr] ${msg}`);
      }
    });

    let earlyExitError: string | null = null;
    child.on('exit', (code, signal) => {
      if (this.spawnedProcess === child) {
        this.spawnedProcess = null;
      }
      if (code !== 0 && code !== null) {
        earlyExitError = `AgentLoupe daemon exited prematurely with code ${code}`;
      } else if (signal) {
        earlyExitError = `AgentLoupe daemon exited prematurely with signal ${signal}`;
      }
      if (logger) {
        logger.info(`AgentLoupe daemon exited (code: ${code}, signal: ${signal})`);
      }
    });

    // Poll health check until healthy or timeout
    const startTime = Date.now();
    const pollIntervalMs = 500;

    while (Date.now() - startTime < spawnTimeoutMs) {
      if (this.isDisposed) {
        killProcessTree(child);
        throw new Error('ServerDiscovery was disposed during daemon spawn');
      }

      if (earlyExitError) {
        throw new Error(earlyExitError);
      }

      const health = await checkServerHealth(host, port, 1000);
      if (health.running) {
        if (logger) {
          logger.info(
            `AgentLoupe daemon successfully started and healthy at ${health.endpoint} (PID: ${health.pid})`
          );
        }
        return health;
      }

      await new Promise((res) => setTimeout(res, pollIntervalMs));
    }

    // Timed out waiting for daemon
    killProcessTree(child);
    throw new Error(
      `AgentLoupe daemon failed to report healthy within ${spawnTimeoutMs}ms`
    );
  }

  /**
   * Ensures the AgentLoupe server is running, auto-spawning if needed and permitted.
   */
  public async ensureServer(options?: DiscoveryOptions): Promise<HealthCheckResult> {
    const opts = { ...this.defaultOptions, ...options };
    const host = opts.host ?? '127.0.0.1';
    const port = opts.port ?? 8000;
    const autoSpawn = opts.autoSpawn ?? true;
    const logger = opts.logger;

    if (logger) {
      logger.info(`Checking AgentLoupe server status on http://${host}:${port}...`);
    }

    const health = await checkServerHealth(host, port, opts.healthTimeoutMs ?? 2000);
    if (health.running) {
      if (logger) {
        logger.info(
          `AgentLoupe server is already running (version: ${health.version}, PID: ${health.pid})`
        );
      }
      return health;
    }

    if (logger) {
      logger.info(`AgentLoupe server is not running: ${health.error}`);
    }

    if (!autoSpawn) {
      if (logger) {
        logger.warn('Auto-spawn is disabled. Please start the server manually via `agentloupe server`.');
      }
      return health;
    }

    return this.spawnDaemon(opts);
  }

  /**
   * Disposes of any spawned child processes cleanly.
   */
  public dispose(): void {
    if (this.isDisposed) {
      return;
    }
    this.isDisposed = true;
    if (this.spawnedProcess) {
      killProcessTree(this.spawnedProcess);
      this.spawnedProcess = null;
    }
  }
}
