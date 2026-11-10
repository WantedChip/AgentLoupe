import assert from 'node:assert/strict';
import { describe, it } from 'node:test';
import { Span } from '../src/types/trace';
import { GraphViewProvider } from '../src/webview/graphViewProvider';
import {
  createJumpToLocationMessage,
  createOpenExternalMessage,
  createReadyMessage,
} from '../src/webview/messageBridge';

describe('GraphViewProvider & Sidebar Webview', () => {
  function createMockEnvironment() {
    const showTextDocCalls: any[] = [];
    const revealRangeCalls: any[] = [];
    const openDocCalls: any[] = [];
    const openExternalCalls: any[] = [];
    const postedMessages: any[] = [];
    let webviewMsgListener: ((msg: any) => Promise<void>) | null = null;
    let visibilityListener: (() => void) | null = null;

    const mockVsc: any = {
      Uri: {
        file: (p: string) => ({
          path: p,
          fsPath: p,
          scheme: 'file',
          toString: () => `file://${p}`,
        }),
        joinPath: (base: any, ...segs: string[]) => {
          const joined = [base.path || '', ...segs].join('/').replace(/\/+/g, '/');
          return {
            path: joined,
            fsPath: joined,
            scheme: 'file',
            toString: () => joined,
          };
        },
        parse: (url: string) => ({
          toString: () => url,
        }),
      },
      Position: class {
        constructor(public line: number, public character: number) {}
      },
      Range: class {
        constructor(public start: any, public end: any) {}
      },
      ViewColumn: {
        One: 1,
        Two: 2,
      },
      TextEditorRevealType: {
        InCenter: 2,
      },
      ColorThemeKind: {
        Light: 1,
        Dark: 2,
        HighContrast: 3,
        HighContrastLight: 4,
      },
      window: {
        onDidChangeActiveColorTheme: () => ({ dispose: () => {} }),
        showTextDocument: async (doc: any, options: any) => {
          showTextDocCalls.push({ doc, options });
          return {
            revealRange: (range: any, revealType: any) => {
              revealRangeCalls.push({ range, revealType });
            },
          };
        },
      },
      workspace: {
        workspaceFolders: [
          {
            uri: {
              path: 'c:/project',
              fsPath: 'c:/project',
              toString: () => 'file:///c:/project',
            },
          },
        ],
        openTextDocument: async (uri: any) => {
          openDocCalls.push(uri);
          return {
            uri,
            getText: () => 'def generate_report():\n    return "done"\n',
          };
        },
        findFiles: async () => [],
      },
      env: {
        openExternal: async (uri: any) => {
          openExternalCalls.push(uri);
        },
      },
    };

    const mockWebview: any = {
      cspSource: 'vscode-webview-resource:',
      asWebviewUri: (uri: any) => ({
        toString: () => `vscode-webview-resource://${uri.path || uri.fsPath || ''}`,
      }),
      onDidReceiveMessage: (fn: any) => {
        webviewMsgListener = fn;
        return { dispose: () => {} };
      },
      postMessage: async (msg: any) => {
        postedMessages.push(msg);
        return true;
      },
      options: {},
      html: '',
    };

    const mockWebviewView: any = {
      webview: mockWebview,
      visible: true,
      onDidChangeVisibility: (fn: any) => {
        visibilityListener = fn;
        return { dispose: () => {} };
      },
      onDidDispose: () => ({ dispose: () => {} }),
    };

    const extensionUri: any = {
      path: 'c:/extension',
      fsPath: 'c:/extension',
      toString: () => 'file:///c:/extension',
    };

    return {
      mockVsc,
      mockWebview,
      mockWebviewView,
      extensionUri,
      showTextDocCalls,
      revealRangeCalls,
      openDocCalls,
      openExternalCalls,
      postedMessages,
      getWebviewMsgListener: () => webviewMsgListener,
      triggerVisibility: () => visibilityListener?.(),
    };
  }

  describe('CSP & HTML Shell Generation', () => {
    it('generates random 32-character hex nonce', () => {
      const { extensionUri, mockVsc } = createMockEnvironment();
      const provider = new GraphViewProvider(extensionUri, { vscModule: mockVsc });

      const n1 = provider.generateNonce();
      const n2 = provider.generateNonce();

      assert.equal(typeof n1, 'string');
      assert.equal(n1.length, 32);
      assert.match(n1, /^[0-9a-f]{32}$/);
      assert.notEqual(n1, n2);
    });

    it('generates strict Content Security Policy matching required directives', () => {
      const { extensionUri, mockVsc } = createMockEnvironment();
      const provider = new GraphViewProvider(extensionUri, { vscModule: mockVsc });
      const csp = provider.generateCsp('vscode-webview-resource:', 'testnonce123');

      assert.ok(csp.includes("default-src 'none'"));
      assert.ok(csp.includes("script-src 'nonce-testnonce123' vscode-webview-resource:"));
      assert.ok(csp.includes("style-src vscode-webview-resource: 'unsafe-inline'"));
      assert.ok(csp.includes('img-src vscode-webview-resource: https: data:'));
      assert.ok(csp.includes('font-src vscode-webview-resource:'));
    });

    it('renders HTML shell with CSP meta tag, nonce, and UI containers', () => {
      const { extensionUri, mockVsc, mockWebview } = createMockEnvironment();
      const provider = new GraphViewProvider(extensionUri, { vscModule: mockVsc });
      const html = provider.getHtmlForWebview(mockWebview);

      assert.ok(html.includes('<!DOCTYPE html>'));
      assert.ok(html.includes('<meta http-equiv="Content-Security-Policy"'));
      assert.ok(html.includes("default-src 'none'"));
      assert.ok(html.includes('class="graph-header"'));
      assert.ok(html.includes('id="graph-viewport-container"'));
      assert.ok(html.includes('id="graph-svg"'));
      assert.ok(html.includes('id="empty-state"'));
      assert.ok(html.includes('id="inspector-panel"'));
      assert.ok(html.includes('graphView.css'));
      assert.ok(html.includes('graphView.js'));
    });
  });

  describe('Webview Resolution and Lifecycle', () => {
    it('resolves webview view, configures options, and sets html', () => {
      const env = createMockEnvironment();
      const provider = new GraphViewProvider(env.extensionUri, { vscModule: env.mockVsc });

      provider.resolveWebviewView(env.mockWebviewView, {} as any, {} as any);

      assert.equal(env.mockWebview.options.enableScripts, true);
      assert.ok(Array.isArray(env.mockWebview.options.localResourceRoots));
      assert.ok(env.mockWebview.html.includes('AgentLoupe Execution Graph'));
    });

    it('responds to READY message by sending current graph data', async () => {
      const env = createMockEnvironment();
      const provider = new GraphViewProvider(env.extensionUri, { vscModule: env.mockVsc });

      const testSpan: Span = {
        trace_id: 'tr_init',
        span_id: 'sp_init',
        run_id: 'run_init',
        name: 'initial_step',
        start_time: 1000,
        end_time: 1100,
        status: 'OK',
      };
      provider.addSpan(testSpan);

      provider.resolveWebviewView(env.mockWebviewView, {} as any, {} as any);

      // Simulate Webview sending READY
      const listener = env.getWebviewMsgListener();
      assert.ok(listener);

      await listener(createReadyMessage());

      // Should have posted SET_GRAPH_DATA
      assert.ok(env.postedMessages.length >= 1);
      const lastMsg = env.postedMessages[env.postedMessages.length - 1];
      assert.equal(lastMsg.type, 'SET_GRAPH_DATA');
      assert.equal(lastMsg.payload.runId, 'run_init');
      assert.equal(lastMsg.payload.nodes.length, 1);
    });
  });

  describe('Jump to Location in ViewColumn.One', () => {
    it('resolves relative file path and opens text document in ViewColumn.One', async () => {
      const env = createMockEnvironment();
      const provider = new GraphViewProvider(env.extensionUri, { vscModule: env.mockVsc });

      const jumpMsg = createJumpToLocationMessage({
        filePath: 'src/report.py',
        line: 12,
        column: 1,
        functionName: 'generate_report',
      });

      const success = await provider.handleJumpToLocation(jumpMsg.payload);
      assert.equal(success, true);

      // Verify openTextDocument called with candidate path
      assert.equal(env.openDocCalls.length, 1);
      assert.ok(env.openDocCalls[0].path.includes('src/report.py'));

      // Verify showTextDocument called with ViewColumn.One
      assert.equal(env.showTextDocCalls.length, 1);
      const call = env.showTextDocCalls[0];
      assert.equal(call.options.viewColumn, 1); // ViewColumn.One
      assert.equal(call.options.preserveFocus, false);
      assert.equal(call.options.selection.start.line, 11); // 0-based
    });

    it('falls back to regex function search when line is not provided', async () => {
      const env = createMockEnvironment();
      const provider = new GraphViewProvider(env.extensionUri, { vscModule: env.mockVsc });

      const jumpMsg = createJumpToLocationMessage({
        filePath: 'src/report.py',
        functionName: 'generate_report',
      });

      const success = await provider.handleJumpToLocation(jumpMsg.payload);
      assert.equal(success, true);
      assert.equal(env.showTextDocCalls.length, 1);
      const call = env.showTextDocCalls[0];
      assert.equal(call.options.selection.start.line, 0); // Found at line 0 in mock document
    });

    it('returns false when neither filePath nor functionName is given', async () => {
      const env = createMockEnvironment();
      const provider = new GraphViewProvider(env.extensionUri, { vscModule: env.mockVsc });

      const success = await provider.handleJumpToLocation({ filePath: '' });
      assert.equal(success, false);
    });
  });

  describe('External URLs and Span Selection', () => {
    it('handles OPEN_EXTERNAL and OPEN_IN_BROWSER by invoking env.openExternal', async () => {
      const env = createMockEnvironment();
      const provider = new GraphViewProvider(env.extensionUri, { vscModule: env.mockVsc });

      const extMsg = createOpenExternalMessage('http://127.0.0.1:8000/?run_id=test');
      await provider.handleWebviewMessage(extMsg);

      assert.equal(env.openExternalCalls.length, 1);
      assert.ok(env.openExternalCalls[0].toString().includes('run_id=test'));
    });
  });

  describe('Live Streaming Span Updates & Buffer Management', () => {
    it('buffers spans and pushes UPDATE_SPANS when view is visible', () => {
      const env = createMockEnvironment();
      const provider = new GraphViewProvider(env.extensionUri, { vscModule: env.mockVsc });
      provider.resolveWebviewView(env.mockWebviewView, {} as any, {} as any);

      // Make provider ready
      const listener = env.getWebviewMsgListener();
      listener?.(createReadyMessage());
      env.postedMessages.length = 0;

      // Ingest live span
      const liveSpan: Span = {
        trace_id: 'tr_live',
        span_id: 'sp_live_1',
        run_id: 'run_live',
        name: 'live_llm_step',
        start_time: 1000,
        end_time: null,
        status: 'UNSET',
      };
      provider.addSpan(liveSpan);

      assert.equal(env.postedMessages.length, 1);
      const updateMsg = env.postedMessages[0];
      assert.equal(updateMsg.type, 'UPDATE_SPANS');
      assert.equal(updateMsg.payload.spans.length, 1);
      assert.equal(updateMsg.payload.nodes?.[0].status, 'running');
    });

    it('caps span buffer to maxBufferSpans to prevent memory leaks', () => {
      const env = createMockEnvironment();
      const provider = new GraphViewProvider(env.extensionUri, {
        vscModule: env.mockVsc,
        maxBufferSpans: 5,
      });

      for (let i = 0; i < 10; i++) {
        provider.addSpan({
          trace_id: 'tr_leak',
          span_id: `sp_${i}`,
          run_id: 'run_leak',
          name: `step_${i}`,
          start_time: 1000 + i,
          status: 'OK',
        });
      }

      const current = provider.computeCurrentGraphData();
      assert.ok(current.spans.length <= 5);
    });

    it('cleans up on dispose()', () => {
      const env = createMockEnvironment();
      const provider = new GraphViewProvider(env.extensionUri, { vscModule: env.mockVsc });
      provider.resolveWebviewView(env.mockWebviewView, {} as any, {} as any);

      provider.dispose();
      // Should not throw and clean state
      assert.equal(provider.computeCurrentGraphData().spans.length, 0);
    });
  });
});
