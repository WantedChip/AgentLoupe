import assert from 'node:assert/strict';
import { describe, it } from 'node:test';
import { FunctionSpanMatcher, FunctionTraceSummary } from '../src/matching/functionSpanMatcher';
import {
  formatHoverMarkdown,
  formatTraceTimestamp,
  TraceHoverProvider,
} from '../src/providers/traceHoverProvider';
import { Span } from '../src/types/trace';

describe('TraceHoverProvider & Markdown Formatting', () => {
  describe('formatTraceTimestamp', () => {
    it('formats nanosecond timestamps to human-readable UTC string', () => {
      const tsNs = 1731174523000000000;
      const formatted = formatTraceTimestamp(tsNs);
      assert.match(formatted, /^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} UTC$/);
    });

    it('formats millisecond timestamps to human-readable UTC string', () => {
      const tsMs = 1731174523000;
      const formatted = formatTraceTimestamp(tsMs);
      assert.match(formatted, /^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} UTC$/);
    });

    it('handles 0 or negative timestamps gracefully', () => {
      assert.equal(formatTraceTimestamp(0), 'Unknown');
      assert.equal(formatTraceTimestamp(-1), 'Unknown');
    });
  });

  describe('formatHoverMarkdown', () => {
    const baseSummary: FunctionTraceSummary = {
      span: {} as Span,
      functionName: 'handle_customer_intent',
      filePath: 'src/agent.py',
      lineNo: 20,
      status: 'success',
      startTime: 1731174523000000000,
      endTime: 1731174523145000000,
      durationMs: 145,
      runId: 'run_intent_999',
      traceId: 'tr_intent_999',
      spanId: 'sp_intent_999',
    };

    it('formats successful execution trace summary with metadata and command links', () => {
      const md = formatHoverMarkdown(baseSummary, { host: '127.0.0.1', port: 8000 });

      assert.ok(md.includes('🟢 Success'));
      assert.ok(md.includes('AgentLoupe Trace: `handle_customer_intent`'));
      assert.ok(md.includes('- **Status:** `SUCCESS`'));
      assert.ok(md.includes('- **Duration:** `145ms`'));
      assert.ok(md.includes('- **Run ID:** `run_intent_999`'));
      assert.ok(md.includes('- **Span ID:** `sp_intent_999`'));
      assert.ok(md.includes('command:agentloupe.openTrace?'));
      assert.ok(md.includes('command:agentloupe.copyRunId?'));
    });

    it('formats error status with callout blockquote', () => {
      const errorSummary: FunctionTraceSummary = {
        ...baseSummary,
        status: 'error',
        errorMessage: 'Database connection closed unexpectedly',
      };

      const md = formatHoverMarkdown(errorSummary);
      assert.ok(md.includes('🔴 Error'));
      assert.ok(md.includes('- **Status:** `ERROR`'));
      assert.ok(md.includes('> ⚠️ **Error:** `Database connection closed unexpectedly`'));
    });

    it('formats running status with in-progress note', () => {
      const runningSummary: FunctionTraceSummary = {
        ...baseSummary,
        status: 'running',
        endTime: null,
        durationMs: 0,
      };

      const md = formatHoverMarkdown(runningSummary);
      assert.ok(md.includes('🔵 Running...'));
      assert.ok(md.includes('- **Status:** `RUNNING`'));
      assert.ok(md.includes('*In progress...*'));
    });

    it('includes Decision Rationale section when present', () => {
      const rationaleSummary: FunctionTraceSummary = {
        ...baseSummary,
        decisionRationale: {
          selectedEdge: 'billing_support',
          reason: 'User sentiment indicates billing dispute',
          confidence: 0.94,
        },
      };

      const md = formatHoverMarkdown(rationaleSummary);
      assert.ok(md.includes('#### 🧠 Decision Rationale'));
      assert.ok(md.includes('- **Selected Route:** `-> billing_support`'));
      assert.ok(md.includes('- **Reason:** User sentiment indicates billing dispute'));
      assert.ok(md.includes('- **Confidence:** `94%`'));
    });

    it('includes LLM Metrics section when token usage is present', () => {
      const llmSummary: FunctionTraceSummary = {
        ...baseSummary,
        tokenUsage: {
          input: 512,
          output: 128,
          total: 640,
          model: 'claude-3-7-sonnet',
        },
      };

      const md = formatHoverMarkdown(llmSummary);
      assert.ok(md.includes('#### ⚡ LLM Metrics'));
      assert.ok(md.includes('- **Model:** `claude-3-7-sonnet`'));
      assert.ok(md.includes('- **Tokens:** `640 total` (512 in / 128 out)'));
    });
  });

  describe('TraceHoverProvider provideHover', () => {
    it('returns rich Markdown hover when hovering over a decorated function line', async () => {
      // Create mock vscode module
      let createdMarkdownString: any = null;
      let createdHover: any = null;

      const mockVsc: any = {
        MarkdownString: class {
          public value: string;
          public isTrusted = false;
          public supportHtml = false;
          constructor(val: string) {
            this.value = val;
            createdMarkdownString = this;
          }
        },
        Hover: class {
          public contents: any;
          public range: any;
          constructor(contents: any, range: any) {
            this.contents = contents;
            this.range = range;
            createdHover = this;
          }
        },
      };

      const matcher = new FunctionSpanMatcher({ vscModule: mockVsc });
      const span: Span = {
        trace_id: 'tr_1',
        span_id: 'sp_1',
        parent_span_id: null,
        name: 'validate_user',
        kind: 'INTERNAL',
        start_time: 1000,
        end_time: 1200,
        status: 'OK',
        status_message: null,
        attributes: {
          'code.filepath': 'src/auth.py',
          'code.function': 'validate_user',
        },
        run_id: 'run_auth_1',
      };
      matcher.addSpan(span);

      const fakeDocument: any = {
        fileName: 'c:/app/src/auth.py',
        uri: { fsPath: 'c:/app/src/auth.py' },
        languageId: 'python',
        lineCount: 10,
        getText: () => `
def validate_user(credentials):
    return True
`,
      };

      const provider = new TraceHoverProvider(matcher, {
        host: '127.0.0.1',
        port: 8000,
        vscModule: mockVsc,
      });

      // Hover on line 1 (the def validate_user line)
      const hover = await provider.provideHover(
        fakeDocument,
        { line: 1, character: 5 } as any,
        {} as any
      );

      assert.ok(hover);
      assert.ok(createdMarkdownString);
      assert.equal(createdMarkdownString.isTrusted, true);
      assert.equal(createdMarkdownString.supportHtml, true);
      assert.ok(createdMarkdownString.value.includes('validate_user'));
      assert.ok(createdMarkdownString.value.includes('🟢 Success'));

      // Hover on line 2 (inside body - non-decorated line)
      const nonDecoratedHover = await provider.provideHover(
        fakeDocument,
        { line: 2, character: 4 } as any,
        {} as any
      );
      assert.equal(nonDecoratedHover, null);
    });
  });
});
