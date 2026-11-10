import assert from 'node:assert/strict';
import { describe, it } from 'node:test';
import {
  computeDurationMs,
  determineSpanStatus,
  extractDecisionRationale,
  extractErrorMessage,
  extractSymbolsFromText,
  extractTokenUsage,
  FunctionSpanMatcher,
  isPathMatch,
  normalizePath,
  spanToSummary,
} from '../src/matching/functionSpanMatcher';
import { Span } from '../src/types/trace';

describe('FunctionSpanMatcher & Code Location Matching', () => {
  describe('Path Normalization & Matching', () => {
    it('normalizes Windows backslashes, drive letters, and trailing slashes', () => {
      assert.equal(
        normalizePath('C:\\Users\\Dev2\\project\\src\\agent.py'),
        'c:/Users/Dev2/project/src/agent.py'
      );
      assert.equal(
        normalizePath('d:/repo/workflow/'),
        'd:/repo/workflow'
      );
      assert.equal(
        normalizePath('file:///C:/Users/Dev2/project/src/agent.py'),
        'c:/Users/Dev2/project/src/agent.py'
      );
      assert.equal(normalizePath(''), '');
    });

    it('matches paths across absolute, relative, and POSIX variations', () => {
      const docPath = 'c:/Users/Dev2/Documents/workspace/agentloupe/src/agentloupe/agent.py';

      // Exact match
      assert.equal(
        isPathMatch(docPath, 'c:/Users/Dev2/Documents/workspace/agentloupe/src/agentloupe/agent.py'),
        true
      );
      // Windows backslashes in span path
      assert.equal(
        isPathMatch(docPath, 'C:\\Users\\Dev2\\Documents\\workspace\\agentloupe\\src\\agentloupe\\agent.py'),
        true
      );
      // Relative path suffix
      assert.equal(isPathMatch(docPath, 'src/agentloupe/agent.py'), true);
      assert.equal(isPathMatch(docPath, 'agentloupe/agent.py'), true);
      assert.equal(isPathMatch(docPath, 'agent.py'), true);

      // Mismatched file names
      assert.equal(isPathMatch(docPath, 'src/agentloupe/router.py'), false);
      assert.equal(isPathMatch(docPath, ''), false);
      assert.equal(isPathMatch('', 'src/agent.py'), false);
    });
  });

  describe('Duration Computation', () => {
    it('computes duration correctly across ns, us, and ms timestamps', () => {
      // Nanoseconds (OTel Python default)
      const startNs = 1731174523000000000;
      const endNs = 1731174523150000000; // +150ms
      assert.equal(computeDurationMs(startNs, endNs), 150);

      // Microseconds
      const startUs = 1731174523000000;
      const endUs = 1731174523250000; // +250ms
      assert.equal(computeDurationMs(startUs, endUs), 250);

      // Milliseconds
      const startMs = 1731174523000;
      const endMs = 1731174523088; // +88ms
      assert.equal(computeDurationMs(startMs, endMs), 88);

      // Open / running span (null or 0 end time)
      assert.equal(computeDurationMs(startNs, null), 0);
      assert.equal(computeDurationMs(startNs, 0), 0);
      assert.equal(computeDurationMs(startNs, startNs - 1000), 0);
    });
  });

  describe('Span Status Determination', () => {
    const baseSpan: Span = {
      trace_id: 'tr_123',
      span_id: 'sp_001',
      parent_span_id: null,
      name: 'execute_step',
      kind: 'INTERNAL',
      start_time: 1731174523000000000,
      end_time: 1731174523100000000,
      status: 'OK',
      status_message: null,
      attributes: {},
      run_id: 'run_abc',
    };

    it('identifies running spans with null end_time or running attribute', () => {
      assert.equal(determineSpanStatus({ ...baseSpan, end_time: null }), 'running');
      assert.equal(determineSpanStatus({ ...baseSpan, end_time: 0 }), 'running');
      assert.equal(
        determineSpanStatus({
          ...baseSpan,
          attributes: { 'agentloupe.status': 'running' },
        }),
        'running'
      );
    });

    it('identifies error spans via status code, messages, or attributes', () => {
      assert.equal(determineSpanStatus({ ...baseSpan, status: 'ERROR' }), 'error');
      assert.equal(determineSpanStatus({ ...baseSpan, status: 'error' }), 'error');
      assert.equal(
        determineSpanStatus({ ...baseSpan, status_message: 'Database query timeout' }),
        'error'
      );
      assert.equal(
        determineSpanStatus({
          ...baseSpan,
          attributes: { 'agentloupe.status': 'error' },
        }),
        'error'
      );
      assert.equal(
        determineSpanStatus({
          ...baseSpan,
          attributes: { error: true },
        }),
        'error'
      );
      assert.equal(
        determineSpanStatus({
          ...baseSpan,
          events: [{ name: 'exception', timestamp: 1731174523050000000 }],
        }),
        'error'
      );
    });

    it('identifies successful finished spans', () => {
      assert.equal(determineSpanStatus(baseSpan), 'success');
      assert.equal(determineSpanStatus({ ...baseSpan, status: 'UNSET' }), 'success');
    });
  });

  describe('Attribute Extraction & Summary Building', () => {
    it('extracts error messages from status_message or exception events', () => {
      const spanWithMsg: Span = {
        trace_id: 'tr_1',
        span_id: 'sp_1',
        parent_span_id: null,
        name: 'step',
        kind: 'INTERNAL',
        start_time: 1000,
        end_time: 2000,
        status: 'ERROR',
        status_message: 'Connection failed',
        attributes: {},
        run_id: 'run_1',
      };
      assert.equal(extractErrorMessage(spanWithMsg), 'Connection failed');

      const spanWithEvent: Span = {
        ...spanWithMsg,
        status_message: null,
        events: [
          {
            name: 'exception',
            timestamp: 1500,
            attributes: { 'exception.message': 'FileNotFoundError: config.json' },
          },
        ],
      };
      assert.equal(extractErrorMessage(spanWithEvent), 'FileNotFoundError: config.json');
    });

    it('extracts decision rationale attributes', () => {
      const spanWithRationale: Span = {
        trace_id: 'tr_1',
        span_id: 'sp_1',
        parent_span_id: null,
        name: 'router',
        kind: 'INTERNAL',
        start_time: 1000,
        end_time: 2000,
        status: 'OK',
        status_message: null,
        attributes: {
          'agentloupe.decision.reason': 'User requested technical refund',
          'agentloupe.decision.selected_edge': 'billing_agent',
          'agentloupe.decision.confidence': 0.95,
        },
        run_id: 'run_1',
      };

      const rat = extractDecisionRationale(spanWithRationale);
      assert.ok(rat);
      assert.equal(rat.reason, 'User requested technical refund');
      assert.equal(rat.selectedEdge, 'billing_agent');
      assert.equal(rat.confidence, 0.95);
    });

    it('extracts LLM token usage and model attributes', () => {
      const spanWithTokens: Span = {
        trace_id: 'tr_1',
        span_id: 'sp_1',
        parent_span_id: null,
        name: 'chat',
        kind: 'INTERNAL',
        start_time: 1000,
        end_time: 2000,
        status: 'OK',
        status_message: null,
        attributes: {
          'gen_ai.usage.input_tokens': 350,
          'gen_ai.usage.output_tokens': 120,
          'gen_ai.usage.total_tokens': 470,
          'gen_ai.response.model': 'gpt-4o',
        },
        run_id: 'run_1',
      };

      const tokens = extractTokenUsage(spanWithTokens);
      assert.ok(tokens);
      assert.equal(tokens.input, 350);
      assert.equal(tokens.output, 120);
      assert.equal(tokens.total, 470);
      assert.equal(tokens.model, 'gpt-4o');
    });

    it('converts Span to FunctionTraceSummary with location metadata', () => {
      const span: Span = {
        trace_id: 'tr_test',
        span_id: 'sp_test',
        parent_span_id: null,
        name: 'generate_plan',
        kind: 'INTERNAL',
        start_time: 1731174523000000000,
        end_time: 1731174523120000000,
        status: 'OK',
        status_message: null,
        attributes: {
          'code.filepath': 'src/agentloupe/planner.py',
          'code.function': 'generate_plan',
          'code.lineno': 42,
        },
        run_id: 'run_test_1',
      };

      const summary = spanToSummary(span);
      assert.equal(summary.functionName, 'generate_plan');
      assert.equal(summary.filePath, 'src/agentloupe/planner.py');
      assert.equal(summary.lineNo, 42);
      assert.equal(summary.durationMs, 120);
      assert.equal(summary.status, 'success');
      assert.equal(summary.runId, 'run_test_1');
      assert.equal(summary.spanId, 'sp_test');
    });
  });

  describe('Regex Function Extraction', () => {
    it('extracts Python sync and async functions with line numbers', () => {
      const pythonCode = `
import os

def simple_function(x):
    return x * 2

class AgentService:
    async def process_task(self, task_id):
        pass

async def standalone_async(data):
    pass
`;
      const symbols = extractSymbolsFromText(pythonCode, 'python');
      assert.equal(symbols.length, 3);
      assert.deepEqual(symbols[0], { name: 'simple_function', line: 3 });
      assert.deepEqual(symbols[1], { name: 'process_task', line: 7 });
      assert.deepEqual(symbols[2], { name: 'standalone_async', line: 10 });
    });

    it('extracts TypeScript/JavaScript functions and arrow expressions', () => {
      const tsCode = `
export function standardFunc(a: number): number {
  return a + 1;
}

export const arrowHandler = async (req: Request) => {
  return null;
};

class Controller {
  handleRequest(data: unknown) {
    return true;
  }
}
`;
      const symbols = extractSymbolsFromText(tsCode, 'typescript');
      assert.equal(symbols.length, 3);
      assert.equal(symbols[0].name, 'standardFunc');
      assert.equal(symbols[0].line, 1);
      assert.equal(symbols[1].name, 'arrowHandler');
      assert.equal(symbols[1].line, 5);
      assert.equal(symbols[2].name, 'handleRequest');
      assert.equal(symbols[2].line, 10);
    });
  });

  describe('FunctionSpanMatcher In-Memory Index & Query', () => {
    it('indexes spans and queries the most recent execution per function', () => {
      const matcher = new FunctionSpanMatcher({ vscModule: null });

      const span1: Span = {
        trace_id: 'tr_1',
        span_id: 'sp_1',
        parent_span_id: null,
        name: 'route_query',
        kind: 'INTERNAL',
        start_time: 1000,
        end_time: 1100,
        status: 'OK',
        status_message: null,
        attributes: {
          'code.filepath': 'src/agentloupe/router.py',
          'code.function': 'route_query',
          'code.lineno': 15,
        },
        run_id: 'run_1',
      };

      const span2Older: Span = {
        trace_id: 'tr_2',
        span_id: 'sp_2',
        parent_span_id: null,
        name: 'route_query',
        kind: 'INTERNAL',
        start_time: 500,
        end_time: 600,
        status: 'ERROR',
        status_message: 'Old error',
        attributes: {
          'code.filepath': 'src/agentloupe/router.py',
          'code.function': 'route_query',
          'code.lineno': 15,
        },
        run_id: 'run_0',
      };

      const spanRunning: Span = {
        trace_id: 'tr_3',
        span_id: 'sp_3',
        parent_span_id: null,
        name: 'active_eval',
        kind: 'INTERNAL',
        start_time: 2000,
        end_time: null,
        status: 'OK',
        status_message: null,
        attributes: {
          'code.filepath': 'src/agentloupe/router.py',
          'code.function': 'active_eval',
          'code.lineno': 30,
        },
        run_id: 'run_3',
      };

      matcher.addSpans([span2Older, span1, spanRunning]);
      assert.equal(matcher.totalSpans, 3);

      const docPath = 'c:/workspace/src/agentloupe/router.py';
      const recentRoute = matcher.getMostRecentExecution(docPath, 'route_query');
      assert.ok(recentRoute);
      assert.equal(recentRoute.runId, 'run_1');
      assert.equal(recentRoute.status, 'success');

      const recentActive = matcher.getMostRecentExecution(docPath, 'active_eval');
      assert.ok(recentActive);
      assert.equal(recentActive.status, 'running');

      // Clear index
      matcher.clear();
      assert.equal(matcher.totalSpans, 0);
      assert.equal(matcher.getMostRecentExecution(docPath, 'route_query'), undefined);
    });

    it('matches document and decorates function lines using regex fallback', async () => {
      const matcher = new FunctionSpanMatcher({ vscModule: null });

      const span: Span = {
        trace_id: 'tr_demo',
        span_id: 'sp_demo',
        parent_span_id: null,
        name: 'calculate_tax',
        kind: 'INTERNAL',
        start_time: 1731174523000000000,
        end_time: 1731174523050000000,
        status: 'OK',
        status_message: null,
        attributes: {
          'code.filepath': 'src/billing.py',
          'code.function': 'calculate_tax',
        },
        run_id: 'run_demo_1',
      };
      matcher.addSpan(span);

      const fakeDocument: any = {
        fileName: 'c:/repo/src/billing.py',
        uri: { fsPath: 'c:/repo/src/billing.py' },
        languageId: 'python',
        lineCount: 10,
        getText: () => `
import math

def calculate_tax(amount):
    return amount * 0.2
`,
      };

      const decorations = await matcher.matchDocument(fakeDocument);
      assert.equal(decorations.length, 1);
      assert.equal(decorations[0].functionName, 'calculate_tax');
      assert.equal(decorations[0].line, 3); // line 3: def calculate_tax
      assert.equal(decorations[0].summary.status, 'success');
      assert.equal(decorations[0].summary.durationMs, 50);
    });

    it('falls back to code.lineno when symbol provider or regex cannot detect declaration', async () => {
      const matcher = new FunctionSpanMatcher({ vscModule: null });

      const span: Span = {
        trace_id: 'tr_dyn',
        span_id: 'sp_dyn',
        parent_span_id: null,
        name: 'dynamic_worker',
        kind: 'INTERNAL',
        start_time: 1000,
        end_time: 1100,
        status: 'ERROR',
        status_message: 'Worker failed',
        attributes: {
          'code.filepath': 'src/workers.py',
          'code.function': 'dynamic_worker',
          'code.lineno': 5, // 1-based line 5 (0-based line 4)
        },
        run_id: 'run_dyn_1',
      };
      matcher.addSpan(span);

      const fakeDocument: any = {
        fileName: 'c:/repo/src/workers.py',
        uri: { fsPath: 'c:/repo/src/workers.py' },
        languageId: 'python',
        lineCount: 10,
        getText: () => `line 1\nline 2\nline 3\nline 4\nworker = create_worker()\nline 6`,
      };

      const decorations = await matcher.matchDocument(fakeDocument);
      assert.equal(decorations.length, 1);
      assert.equal(decorations[0].functionName, 'dynamic_worker');
      assert.equal(decorations[0].line, 4); // 0-based index
      assert.equal(decorations[0].summary.status, 'error');
    });
  });
});
