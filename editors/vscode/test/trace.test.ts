import assert from 'node:assert/strict';
import { describe, it } from 'node:test';
import {
  CODE_SEMCONV,
  extractCodeLocation,
  GEN_AI_SEMCONV,
  AGENTLOUPE_SEMCONV,
  isBacklogEvent,
  isHelloEvent,
  isPongEvent,
  isServerMessage,
  isSpan,
  isSpanEventMessage,
  isSpansEventMessage,
  parseServerMessage,
  Span,
} from '../src/types/trace';

describe('Trace & Telemetry Types', () => {
  const sampleSpan: Span = {
    trace_id: '4bf92f3577b34da6a3ce929d0e0e4736',
    span_id: '00f067aa0ba902b7',
    parent_span_id: null,
    name: 'plan_and_solve',
    kind: 'INTERNAL',
    start_time: 1700000000000,
    end_time: 1700000001500,
    status: 'OK',
    status_message: null,
    resource: { 'service.name': 'agentloupe-demo' },
    attributes: {
      [GEN_AI_SEMCONV.SYSTEM]: 'langgraph',
      [AGENTLOUPE_SEMCONV.RUN_ID]: 'run-test-123',
      [CODE_SEMCONV.FILEPATH]: 'src/pipeline/agents.py',
      [CODE_SEMCONV.LINENO]: 42,
      [CODE_SEMCONV.FUNCTION]: 'execute_step',
      [CODE_SEMCONV.NAMESPACE]: 'pipeline.agents',
    },
    run_id: 'run-test-123',
    events: [
      {
        name: 'gen_ai.content.first_chunk',
        timestamp: 1700000000200,
        attributes: { [AGENTLOUPE_SEMCONV.TTFT_MS]: 200.0 },
      },
    ],
  };

  it('validates a well-formed Span via isSpan()', () => {
    assert.equal(isSpan(sampleSpan), true);
  });

  it('rejects invalid or incomplete objects in isSpan()', () => {
    assert.equal(isSpan(null), false);
    assert.equal(isSpan(undefined), false);
    assert.equal(isSpan({}), false);
    assert.equal(isSpan({ ...sampleSpan, trace_id: 12345 }), false);
    assert.equal(isSpan({ ...sampleSpan, attributes: null }), false);
    assert.equal(isSpan({ ...sampleSpan, start_time: 'not-a-number' }), false);
  });

  it('extracts code semantic conventions via extractCodeLocation()', () => {
    const loc = extractCodeLocation(sampleSpan);
    assert.ok(loc);
    assert.equal(loc?.filePath, 'src/pipeline/agents.py');
    assert.equal(loc?.lineNo, 42);
    assert.equal(loc?.functionName, 'execute_step');
    assert.equal(loc?.namespace, 'pipeline.agents');
  });

  it('handles string line numbers in extractCodeLocation()', () => {
    const spanWithStringLine: Span = {
      ...sampleSpan,
      attributes: {
        'code.filepath': 'agent.py',
        'code.lineno': '108',
      },
    };
    const loc = extractCodeLocation(spanWithStringLine);
    assert.ok(loc);
    assert.equal(loc?.filePath, 'agent.py');
    assert.equal(loc?.lineNo, 108);
  });

  it('returns null from extractCodeLocation() when no code attributes exist', () => {
    const bareSpan: Span = {
      ...sampleSpan,
      attributes: { 'custom.attr': 'value' },
    };
    assert.equal(extractCodeLocation(bareSpan), null);
  });

  it('parses hello server message and validates type guards', () => {
    const raw = JSON.stringify({ type: 'hello', version: '0.8.2' });
    const msg = parseServerMessage(raw);
    assert.ok(msg);
    assert.equal(isServerMessage(msg), true);
    assert.equal(isHelloEvent(msg!), true);
    if (msg && isHelloEvent(msg)) {
      assert.equal(msg.version, '0.8.2');
    }
  });

  it('parses backlog server message and validates type guards', () => {
    const raw = JSON.stringify({ type: 'backlog', data: [sampleSpan] });
    const msg = parseServerMessage(raw);
    assert.ok(msg);
    assert.equal(isServerMessage(msg), true);
    assert.equal(isBacklogEvent(msg!), true);
    if (msg && isBacklogEvent(msg)) {
      assert.equal(msg.data.length, 1);
      assert.equal(msg.data[0].span_id, '00f067aa0ba902b7');
    }
  });

  it('parses single span event message and validates type guards', () => {
    const raw = JSON.stringify({ type: 'span', data: sampleSpan });
    const msg = parseServerMessage(raw);
    assert.ok(msg);
    assert.equal(isServerMessage(msg), true);
    assert.equal(isSpanEventMessage(msg!), true);
    if (msg && isSpanEventMessage(msg)) {
      assert.equal(msg.data.name, 'plan_and_solve');
    }
  });

  it('parses batch spans event message and validates type guards', () => {
    const raw = JSON.stringify({ type: 'spans', data: [sampleSpan] });
    const msg = parseServerMessage(raw);
    assert.ok(msg);
    assert.equal(isServerMessage(msg), true);
    assert.equal(isSpansEventMessage(msg!), true);
    if (msg && isSpansEventMessage(msg)) {
      assert.equal(msg.data.length, 1);
    }
  });

  it('parses pong heartbeat message and validates type guards', () => {
    const raw = JSON.stringify({ type: 'pong' });
    const msg = parseServerMessage(raw);
    assert.ok(msg);
    assert.equal(isServerMessage(msg), true);
    assert.equal(isPongEvent(msg!), true);
  });

  it('returns null on invalid JSON or unrecognized message types', () => {
    assert.equal(parseServerMessage('invalid json {['), null);
    assert.equal(parseServerMessage(JSON.stringify({ type: 'unknown_event' })), null);
    assert.equal(parseServerMessage(JSON.stringify({ not_even_typed: true })), null);
    assert.equal(parseServerMessage(JSON.stringify({ type: 'span', data: 'not-a-span-object' })), null);
  });
});
