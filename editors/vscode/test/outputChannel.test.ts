import assert from 'node:assert/strict';
import { describe, it } from 'node:test';
import { AgentLoupeOutputChannel } from '../src/server/outputChannel';

describe('AgentLoupe Output Channel Logger', () => {
  it('formats info, warn, debug, and error messages with timestamps and level tags', () => {
    const loggedLines: string[] = [];
    const mockChannel = {
      name: 'AgentLoupe',
      append: () => {},
      appendLine: (line: string) => {
        loggedLines.push(line);
      },
      clear: () => {},
      show: () => {},
      hide: () => {},
      dispose: () => {},
      replace: () => {},
    };

    const logger = new AgentLoupeOutputChannel('AgentLoupe', mockChannel as any);

    logger.info('Connection established');
    logger.warn('Server high latency');
    logger.debug('Span received: node_1');
    logger.error('Failed to parse message', new Error('Unexpected token'));

    assert.equal(loggedLines.length, 4);
    assert.match(loggedLines[0], /^\[\d{4}-\d{2}-\d{2}T.*\] \[INFO\] Connection established$/);
    assert.match(loggedLines[1], /^\[\d{4}-\d{2}-\d{2}T.*\] \[WARN\] Server high latency$/);
    assert.match(loggedLines[2], /^\[\d{4}-\d{2}-\d{2}T.*\] \[DEBUG\] Span received: node_1$/);
    assert.match(loggedLines[3], /^\[\d{4}-\d{2}-\d{2}T.*\] \[ERROR\] Failed to parse message - Error: Unexpected token/);

    logger.dispose();
  });

  it('safely serializes non-Error error objects', () => {
    const loggedLines: string[] = [];
    const mockChannel = {
      appendLine: (line: string) => loggedLines.push(line),
      dispose: () => {},
    };

    const logger = new AgentLoupeOutputChannel('AgentLoupe', mockChannel as any);
    logger.error('Object error', { code: 'ECONNREFUSED', port: 8000 });
    logger.error('Primitive error', 'connection refused');

    assert.equal(loggedLines.length, 2);
    assert.match(loggedLines[0], /\[ERROR\] Object error - {"code":"ECONNREFUSED","port":8000}/);
    assert.match(loggedLines[1], /\[ERROR\] Primitive error - connection refused/);

    logger.dispose();
  });

  it('no-ops safely after disposal', () => {
    const loggedLines: string[] = [];
    let disposed = false;
    const mockChannel = {
      appendLine: (line: string) => loggedLines.push(line),
      dispose: () => {
        disposed = true;
      },
    };

    const logger = new AgentLoupeOutputChannel('AgentLoupe', mockChannel as any);
    logger.info('Before dispose');
    logger.dispose();
    logger.info('After dispose');

    assert.equal(disposed, true);
    assert.equal(loggedLines.length, 1);
  });
});
