import assert from 'node:assert/strict';
import { describe, it } from 'node:test';
import { getGutterIconPath, SVG_DATA_URIS, SVG_ICONS } from '../src/decorations/icons';
import { TraceGutterDecorator } from '../src/decorations/traceGutterDecorator';
import {
  FunctionSpanMatcher,
  MatchedFunctionDecoration,
} from '../src/matching/functionSpanMatcher';
import { Span } from '../src/types/trace';

describe('TraceGutterDecorator & Icons', () => {
  describe('Gutter Icon Assets', () => {
    it('provides theme-adaptive SVG icons with proper status colors', () => {
      assert.ok(SVG_ICONS.success.includes('#10b981')); // Green
      assert.ok(SVG_ICONS.error.includes('#ef4444')); // Red
      assert.ok(SVG_ICONS.running.includes('#3b82f6')); // Blue

      assert.ok(SVG_DATA_URIS.success.startsWith('data:image/svg+xml;base64,'));
      assert.ok(SVG_DATA_URIS.error.startsWith('data:image/svg+xml;base64,'));
      assert.ok(SVG_DATA_URIS.running.startsWith('data:image/svg+xml;base64,'));
    });

    it('getGutterIconPath returns data URIs when running without extension host context', () => {
      const successPath = getGutterIconPath('success');
      const errorPath = getGutterIconPath('error');
      const runningPath = getGutterIconPath('running');

      assert.equal(typeof successPath, 'string');
      assert.ok(String(successPath).startsWith('data:image/svg+xml;base64,'));
      assert.ok(String(errorPath).startsWith('data:image/svg+xml;base64,'));
      assert.ok(String(runningPath).startsWith('data:image/svg+xml;base64,'));
    });
  });

  describe('TraceGutterDecorator Decoration Management', () => {
    it('initializes decoration types and applies partitioned status decorations to editor', () => {
      let createdDecorationTypes: any[] = [];
      const setDecorationCalls: { type: any; ranges: any[] }[] = [];

      class MockDecorationType {
        public isDisposed = false;
        public options: any;
        constructor(opts: any) {
          this.options = opts;
          createdDecorationTypes.push(this);
        }
        dispose() {
          this.isDisposed = true;
        }
      }

      const mockVsc: any = {
        window: {
          createTextEditorDecorationType: (opts: any) => new MockDecorationType(opts),
        },
      };

      const matcher = new FunctionSpanMatcher({ vscModule: mockVsc });
      const decorator = new TraceGutterDecorator(matcher, undefined, {
        vscModule: mockVsc,
      });

      assert.equal(createdDecorationTypes.length, 3);
      assert.ok(decorator.successDecorationType);
      assert.ok(decorator.errorDecorationType);
      assert.ok(decorator.runningDecorationType);

      const fakeEditor: any = {
        document: {
          fileName: 'c:/app/src/workflow.py',
          uri: { toString: () => 'c:/app/src/workflow.py' },
        },
        setDecorations: (type: any, ranges: any[]) => {
          setDecorationCalls.push({ type, ranges });
        },
      };

      const decorations: MatchedFunctionDecoration[] = [
        {
          functionName: 'step_one',
          line: 5,
          range: { start: { line: 5, character: 0 }, end: { line: 5, character: 0 } } as any,
          summary: { status: 'success' } as any,
        },
        {
          functionName: 'step_two',
          line: 12,
          range: { start: { line: 12, character: 0 }, end: { line: 12, character: 0 } } as any,
          summary: { status: 'error' } as any,
        },
        {
          functionName: 'step_three',
          line: 20,
          range: { start: { line: 20, character: 0 }, end: { line: 20, character: 0 } } as any,
          summary: { status: 'running' } as any,
        },
      ];

      decorator.applyDecorations(fakeEditor, decorations);

      assert.equal(setDecorationCalls.length, 3);
      // Success call: 1 range (line 5)
      const successCall = setDecorationCalls.find((c) => c.type === decorator.successDecorationType);
      assert.ok(successCall);
      assert.equal(successCall.ranges.length, 1);
      assert.equal(successCall.ranges[0].range.start.line, 5);

      // Error call: 1 range (line 12)
      const errorCall = setDecorationCalls.find((c) => c.type === decorator.errorDecorationType);
      assert.ok(errorCall);
      assert.equal(errorCall.ranges.length, 1);
      assert.equal(errorCall.ranges[0].range.start.line, 12);

      // Running call: 1 range (line 20)
      const runningCall = setDecorationCalls.find((c) => c.type === decorator.runningDecorationType);
      assert.ok(runningCall);
      assert.equal(runningCall.ranges.length, 1);
      assert.equal(runningCall.ranges[0].range.start.line, 20);

      decorator.dispose();
      assert.equal(createdDecorationTypes[0].isDisposed, true);
      assert.equal(createdDecorationTypes[1].isDisposed, true);
      assert.equal(createdDecorationTypes[2].isDisposed, true);
    });

    it('debounces rapid document changes to prevent recompute churn', async () => {
      let updateEditorCallCount = 0;

      const mockVsc: any = {
        window: {
          createTextEditorDecorationType: () => ({ dispose: () => {} }),
          visibleTextEditors: [],
        },
      };

      const matcher = new FunctionSpanMatcher({ vscModule: mockVsc });
      const decorator = new TraceGutterDecorator(matcher, undefined, {
        vscModule: mockVsc,
        debounceMs: 50, // 50ms for fast test execution
      });

      // Stub updateEditor to count calls
      decorator.updateEditor = async () => {
        updateEditorCallCount++;
      };

      const fakeDocument: any = {
        fileName: 'c:/app/src/workflow.py',
        uri: { toString: () => 'c:/app/src/workflow.py' },
      };

      mockVsc.window.visibleTextEditors = [
        {
          document: fakeDocument,
        },
      ];

      // Simulate 5 rapid keystrokes within 20ms
      decorator.onDocumentChanged(fakeDocument);
      decorator.onDocumentChanged(fakeDocument);
      decorator.onDocumentChanged(fakeDocument);
      decorator.onDocumentChanged(fakeDocument);
      decorator.onDocumentChanged(fakeDocument);

      assert.equal(updateEditorCallCount, 0); // Not called synchronously

      // Wait for debounce timeout to fire
      await new Promise((resolve) => setTimeout(resolve, 80));

      assert.equal(updateEditorCallCount, 1); // Called exactly once!

      decorator.dispose();
    });
  });
});
