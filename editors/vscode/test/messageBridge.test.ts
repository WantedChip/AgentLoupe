import assert from 'node:assert/strict';
import { describe, it } from 'node:test';
import { Span } from '../src/types/trace';
import {
  createJumpToLocationMessage,
  createOpenExternalMessage,
  createOpenInBrowserMessage,
  createReadyMessage,
  createSelectNodeMessage,
  createSelectSpanMessage,
  createSetGraphDataMessage,
  createSetRunMessage,
  createSetThemeMessage,
  createUpdateSpansMessage,
  GraphDataPayload,
  isExtensionToWebviewMessage,
  isWebviewToExtensionMessage,
} from '../src/webview/messageBridge';

describe('MessageBridge Protocol & Type Guards', () => {
  describe('Webview to Extension Messages', () => {
    it('validates READY message', () => {
      const msg = createReadyMessage();
      assert.equal(msg.type, 'READY');
      assert.ok(isWebviewToExtensionMessage(msg));
    });

    it('validates JUMP_TO_LOCATION message with file and line', () => {
      const msg = createJumpToLocationMessage({
        filePath: 'src/agent.py',
        line: 42,
        column: 5,
        functionName: 'handle_customer',
      });
      assert.equal(msg.type, 'JUMP_TO_LOCATION');
      assert.equal(msg.payload.filePath, 'src/agent.py');
      assert.equal(msg.payload.line, 42);
      assert.equal(msg.payload.column, 5);
      assert.equal(msg.payload.functionName, 'handle_customer');
      assert.ok(isWebviewToExtensionMessage(msg));
    });

    it('validates OPEN_EXTERNAL and OPEN_IN_BROWSER messages', () => {
      const extMsg = createOpenExternalMessage('http://127.0.0.1:8000/?run_id=run_1');
      assert.equal(extMsg.type, 'OPEN_EXTERNAL');
      assert.equal(extMsg.payload.url, 'http://127.0.0.1:8000/?run_id=run_1');
      assert.ok(isWebviewToExtensionMessage(extMsg));

      const browserMsg = createOpenInBrowserMessage('http://127.0.0.1:8000/?run_id=run_2');
      assert.equal(browserMsg.type, 'OPEN_IN_BROWSER');
      assert.equal(browserMsg.payload.url, 'http://127.0.0.1:8000/?run_id=run_2');
      assert.ok(isWebviewToExtensionMessage(browserMsg));
    });

    it('validates SELECT_SPAN message', () => {
      const msg = createSelectSpanMessage('span_123', 'run_456');
      assert.equal(msg.type, 'SELECT_SPAN');
      assert.equal(msg.payload.spanId, 'span_123');
      assert.equal(msg.payload.runId, 'run_456');
      assert.ok(isWebviewToExtensionMessage(msg));
    });

    it('rejects invalid or malformed messages in isWebviewToExtensionMessage', () => {
      assert.equal(isWebviewToExtensionMessage(null), false);
      assert.equal(isWebviewToExtensionMessage(undefined), false);
      assert.equal(isWebviewToExtensionMessage('READY'), false);
      assert.equal(isWebviewToExtensionMessage(123), false);
      assert.equal(isWebviewToExtensionMessage({}), false);
      assert.equal(isWebviewToExtensionMessage({ type: 'UNKNOWN_ACTION' }), false);
      assert.equal(isWebviewToExtensionMessage({ type: 'JUMP_TO_LOCATION', payload: {} }), false);
      assert.equal(isWebviewToExtensionMessage({ type: 'OPEN_EXTERNAL', payload: {} }), false);
      assert.equal(isWebviewToExtensionMessage({ type: 'SELECT_SPAN', payload: {} }), false);
    });
  });

  describe('Extension to Webview Messages', () => {
    const dummyPayload: GraphDataPayload = {
      runId: 'run_test_01',
      runIds: ['run_test_01'],
      spans: [],
      nodes: [
        {
          id: 'node:test',
          label: 'Test Node',
          category: 'chain',
          status: 'success',
          model: null,
          callCount: 1,
          latestSpanId: 'span_01',
          totalDurationMs: 120,
          avgDurationMs: 120,
          isActive: false,
          hasError: false,
        },
      ],
      edges: [],
      stats: {
        totalSpans: 1,
        totalNodes: 1,
        totalEdges: 0,
        totalDurationMs: 120,
        errorCount: 0,
        activeCount: 0,
      },
    };

    it('validates SET_GRAPH_DATA and SET_RUN messages', () => {
      const graphDataMsg = createSetGraphDataMessage(dummyPayload);
      assert.equal(graphDataMsg.type, 'SET_GRAPH_DATA');
      assert.equal(graphDataMsg.payload.runId, 'run_test_01');
      assert.ok(isExtensionToWebviewMessage(graphDataMsg));

      const runMsg = createSetRunMessage(dummyPayload);
      assert.equal(runMsg.type, 'SET_RUN');
      assert.equal(runMsg.payload.runId, 'run_test_01');
      assert.ok(isExtensionToWebviewMessage(runMsg));
    });

    it('validates UPDATE_SPANS message', () => {
      const dummySpan: Span = {
        trace_id: 'tr_1',
        span_id: 'sp_1',
        name: 'test_span',
        start_time: 1000,
        end_time: 2000,
        status: 'OK',
      };
      const msg = createUpdateSpansMessage({
        spans: [dummySpan],
        nodes: dummyPayload.nodes,
        edges: dummyPayload.edges,
      });
      assert.equal(msg.type, 'UPDATE_SPANS');
      assert.equal(msg.payload.spans.length, 1);
      assert.ok(isExtensionToWebviewMessage(msg));
    });

    it('validates SET_THEME message', () => {
      const darkMsg = createSetThemeMessage('dark');
      assert.equal(darkMsg.type, 'SET_THEME');
      assert.equal(darkMsg.payload.theme, 'dark');
      assert.ok(isExtensionToWebviewMessage(darkMsg));

      const lightMsg = createSetThemeMessage('light');
      assert.equal(lightMsg.payload.theme, 'light');
      assert.ok(isExtensionToWebviewMessage(lightMsg));

      const hcMsg = createSetThemeMessage('high-contrast');
      assert.equal(hcMsg.payload.theme, 'high-contrast');
      assert.ok(isExtensionToWebviewMessage(hcMsg));
    });

    it('validates SELECT_NODE message', () => {
      const msg = createSelectNodeMessage('node:123', 'span:456');
      assert.equal(msg.type, 'SELECT_NODE');
      assert.equal(msg.payload.nodeId, 'node:123');
      assert.equal(msg.payload.spanId, 'span:456');
      assert.ok(isExtensionToWebviewMessage(msg));
    });

    it('rejects invalid or malformed messages in isExtensionToWebviewMessage', () => {
      assert.equal(isExtensionToWebviewMessage(null), false);
      assert.equal(isExtensionToWebviewMessage(undefined), false);
      assert.equal(isExtensionToWebviewMessage({}), false);
      assert.equal(isExtensionToWebviewMessage({ type: 'UNKNOWN_TYPE' }), false);
      assert.equal(isExtensionToWebviewMessage({ type: 'SET_GRAPH_DATA', payload: {} }), false);
      assert.equal(isExtensionToWebviewMessage({ type: 'UPDATE_SPANS', payload: {} }), false);
      assert.equal(isExtensionToWebviewMessage({ type: 'SET_THEME', payload: {} }), false);
      assert.equal(isExtensionToWebviewMessage({ type: 'SELECT_NODE', payload: {} }), false);
    });
  });
});
