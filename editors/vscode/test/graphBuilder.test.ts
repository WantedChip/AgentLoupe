import assert from 'node:assert/strict';
import { describe, it } from 'node:test';
import { Span } from '../src/types/trace';
import {
  buildGraphFromSpans,
  deriveNodeIdentity,
  deriveNodeStatus,
  normalizeToMs,
} from '../src/webview/graphBuilder';

describe('GraphBuilder & DAG Construction', () => {
  describe('normalizeToMs', () => {
    it('normalizes nanosecond timestamps (>1e14) to milliseconds', () => {
      const ns = 1731174523000000000;
      assert.equal(normalizeToMs(ns), 1731174523000);
    });

    it('normalizes microsecond timestamps (>1e11) to milliseconds', () => {
      const us = 1731174523000000;
      assert.equal(normalizeToMs(us), 1731174523000);
    });

    it('leaves millisecond timestamps intact', () => {
      const ms = 1731174523000;
      assert.equal(normalizeToMs(ms), 1731174523000);
    });
  });

  describe('deriveNodeIdentity', () => {
    it('uses explicit agentloupe.node.name attribute as chain component', () => {
      const span: Span = {
        trace_id: 'tr_1',
        span_id: 'sp_1',
        name: 'orchestrator_node',
        start_time: 1000,
        status: 'OK',
        attributes: {
          'agentloupe.node.name': 'RouterNode',
        },
      };

      const identity = deriveNodeIdentity(span);
      assert.equal(identity.id, 'node:RouterNode');
      assert.equal(identity.label, 'RouterNode');
      assert.equal(identity.category, 'chain');
    });

    it('identifies LLM completions by model and system attributes', () => {
      const span: Span = {
        trace_id: 'tr_1',
        span_id: 'sp_1',
        name: 'chat_completion',
        start_time: 1000,
        status: 'OK',
        attributes: {
          'gen_ai.system': 'openai',
          'gen_ai.request.model': 'gpt-4o',
        },
      };

      const identity = deriveNodeIdentity(span);
      assert.equal(identity.category, 'llm');
      assert.equal(identity.model, 'gpt-4o');
      assert.ok(identity.id.includes('gpt-4o'));
    });

    it('identifies and cleans tool invocation spans', () => {
      const span: Span = {
        trace_id: 'tr_1',
        span_id: 'sp_1',
        name: 'call tool: web_search',
        start_time: 1000,
        status: 'OK',
        attributes: {
          'agentloupe.tool.name': 'web_search',
        },
      };

      const identity = deriveNodeIdentity(span);
      assert.equal(identity.category, 'tool');
      assert.equal(identity.label, 'web_search');
    });

    it('identifies agent spans and strips prefix', () => {
      const span: Span = {
        trace_id: 'tr_1',
        span_id: 'sp_1',
        name: 'agent run: SupervisorAgent',
        start_time: 1000,
        status: 'OK',
      };

      const identity = deriveNodeIdentity(span);
      assert.equal(identity.category, 'agent');
      assert.equal(identity.label, 'SupervisorAgent');
    });

    it('falls back to custom category for generic spans', () => {
      const span: Span = {
        trace_id: 'tr_1',
        span_id: 'sp_1',
        name: 'custom_data_fetch',
        start_time: 1000,
        status: 'OK',
      };

      const identity = deriveNodeIdentity(span);
      assert.equal(identity.category, 'custom');
      assert.equal(identity.label, 'custom_data_fetch');
    });
  });

  describe('deriveNodeStatus', () => {
    it('returns running if end_time is null or status is UNSET', () => {
      const span: Span = {
        trace_id: 'tr_1',
        span_id: 'sp_1',
        name: 'active_step',
        start_time: 1000,
        end_time: null,
        status: 'UNSET',
      };
      assert.equal(deriveNodeStatus([span]), 'running');
    });

    it('returns error if any span has ERROR status or error attribute', () => {
      const spanOk: Span = {
        trace_id: 'tr_1',
        span_id: 'sp_1',
        name: 'step',
        start_time: 1000,
        end_time: 2000,
        status: 'OK',
      };
      const spanErr: Span = {
        trace_id: 'tr_1',
        span_id: 'sp_2',
        name: 'step',
        start_time: 2100,
        end_time: 2500,
        status: 'ERROR',
        attributes: { error: 'Database timeout' },
      };
      assert.equal(deriveNodeStatus([spanOk, spanErr]), 'error');
    });

    it('returns success when all spans completed cleanly', () => {
      const spanOk: Span = {
        trace_id: 'tr_1',
        span_id: 'sp_1',
        name: 'step',
        start_time: 1000,
        end_time: 2000,
        status: 'OK',
      };
      assert.equal(deriveNodeStatus([spanOk]), 'success');
    });
  });

  describe('buildGraphFromSpans', () => {
    it('returns empty graph on empty spans array', () => {
      const graph = buildGraphFromSpans([]);
      assert.equal(graph.nodes.length, 0);
      assert.equal(graph.edges.length, 0);
      assert.equal(graph.stats?.totalSpans, 0);
    });

    it('builds a single node with codeLocation and duration', () => {
      const span: Span = {
        trace_id: 'tr_single',
        span_id: 'sp_single',
        run_id: 'run_single_01',
        name: 'generate_summary',
        start_time: 1000,
        end_time: 1250,
        status: 'OK',
        attributes: {
          'code.filepath': 'src/generator.py',
          'code.lineno': 55,
          'code.function': 'generate_summary',
          'gen_ai.request.model': 'claude-3-5-sonnet',
        },
      };

      const graph = buildGraphFromSpans([span]);
      assert.equal(graph.runId, 'run_single_01');
      assert.equal(graph.nodes.length, 1);
      assert.equal(graph.edges.length, 0);

      const node = graph.nodes[0];
      assert.equal(node.label, 'generate_summary');
      assert.equal(node.category, 'llm');
      assert.equal(node.model, 'claude-3-5-sonnet');
      assert.equal(node.status, 'success');
      assert.equal(node.callCount, 1);
      assert.equal(node.totalDurationMs, 250);
      assert.deepEqual(node.codeLocation, {
        filePath: 'src/generator.py',
        lineNo: 55,
        function: 'generate_summary',
        namespace: undefined,
      });
      assert.equal(node.layer, 0);
      assert.ok(node.position !== undefined);
      assert.equal(node.position?.x, 20);
      assert.equal(node.position?.y, 24);
    });

    it('builds hierarchical DAG with directed edges from parent-child relationships', () => {
      const rootSpan: Span = {
        trace_id: 'tr_dag',
        span_id: 'sp_root',
        run_id: 'run_dag',
        name: 'agent run: Planner',
        start_time: 1000,
        end_time: 1600,
        status: 'OK',
      };
      const child1Span: Span = {
        trace_id: 'tr_dag',
        span_id: 'sp_child_1',
        parent_span_id: 'sp_root',
        run_id: 'run_dag',
        name: 'call tool: web_search',
        start_time: 1100,
        end_time: 1300,
        status: 'OK',
        attributes: { 'agentloupe.tool.name': 'web_search' },
      };
      const child2Span: Span = {
        trace_id: 'tr_dag',
        span_id: 'sp_child_2',
        parent_span_id: 'sp_root',
        run_id: 'run_dag',
        name: 'chat_completion',
        start_time: 1350,
        end_time: 1550,
        status: 'OK',
        attributes: { 'gen_ai.request.model': 'gpt-4o' },
      };

      const graph = buildGraphFromSpans([rootSpan, child1Span, child2Span]);
      assert.equal(graph.nodes.length, 3);
      assert.equal(graph.edges.length, 2);

      // Verify layers: root is 0, children are 1
      const rootNode = graph.nodes.find((n) => n.id.includes('Planner'));
      const toolNode = graph.nodes.find((n) => n.id.includes('web_search'));
      const llmNode = graph.nodes.find((n) => n.id.includes('chat_completion'));

      assert.ok(rootNode && toolNode && llmNode);
      assert.equal(rootNode.layer, 0);
      assert.equal(toolNode.layer, 1);
      assert.equal(llmNode.layer, 1);

      // Verify edge targets
      const edgeToTool = graph.edges.find((e) => e.target === toolNode.id);
      const edgeToLlm = graph.edges.find((e) => e.target === llmNode.id);
      assert.ok(edgeToTool && edgeToTool.source === rootNode.id);
      assert.ok(edgeToLlm && edgeToLlm.source === rootNode.id);
    });

    it('collapses repeated loop executions and increments callCount', () => {
      const spans: Span[] = [
        {
          trace_id: 'tr_loop',
          span_id: 'sp_tool_1',
          run_id: 'run_loop',
          name: 'call tool: calculator',
          start_time: 1000,
          end_time: 1100,
          status: 'OK',
          attributes: { 'agentloupe.tool.name': 'calculator' },
        },
        {
          trace_id: 'tr_loop',
          span_id: 'sp_tool_2',
          run_id: 'run_loop',
          name: 'call tool: calculator',
          start_time: 1200,
          end_time: 1350,
          status: 'OK',
          attributes: { 'agentloupe.tool.name': 'calculator' },
        },
        {
          trace_id: 'tr_loop',
          span_id: 'sp_tool_3',
          run_id: 'run_loop',
          name: 'call tool: calculator',
          start_time: 1400,
          end_time: 1500,
          status: 'OK',
          attributes: { 'agentloupe.tool.name': 'calculator' },
        },
      ];

      const graph = buildGraphFromSpans(spans);
      assert.equal(graph.nodes.length, 1);
      const toolNode = graph.nodes[0];
      assert.equal(toolNode.label, 'calculator');
      assert.equal(toolNode.callCount, 3);
      assert.equal(toolNode.totalDurationMs, 350);
      assert.equal(toolNode.avgDurationMs, 116.67);
      assert.equal(toolNode.latestSpanId, 'sp_tool_3');
    });

    it('handles multiple runs and allows selecting a specific run', () => {
      const run1Span: Span = {
        trace_id: 'tr_1',
        span_id: 'sp_r1',
        run_id: 'run_alpha',
        name: 'step_alpha',
        start_time: 1000,
        end_time: 1100,
        status: 'OK',
      };
      const run2Span: Span = {
        trace_id: 'tr_2',
        span_id: 'sp_r2',
        run_id: 'run_beta',
        name: 'step_beta',
        start_time: 2000,
        end_time: 2100,
        status: 'OK',
      };

      // Default: picks latest run (run_beta)
      const graphDefault = buildGraphFromSpans([run1Span, run2Span]);
      assert.equal(graphDefault.runId, 'run_beta');
      assert.equal(graphDefault.nodes.length, 1);
      assert.equal(graphDefault.nodes[0].label, 'step_beta');
      assert.deepEqual(graphDefault.runIds, ['run_beta', 'run_alpha']);

      // Explicit run selection
      const graphAlpha = buildGraphFromSpans([run1Span, run2Span], { runId: 'run_alpha' });
      assert.equal(graphAlpha.runId, 'run_alpha');
      assert.equal(graphAlpha.nodes.length, 1);
      assert.equal(graphAlpha.nodes[0].label, 'step_alpha');
    });

    it('safely handles recursive or cyclic span graphs without infinite loop', () => {
      const spanA: Span = {
        trace_id: 'tr_cyc',
        span_id: 'sp_a1',
        parent_span_id: 'sp_b1',
        run_id: 'run_cyc',
        name: 'node_a',
        start_time: 1000,
        end_time: 1100,
        status: 'OK',
      };
      const spanB: Span = {
        trace_id: 'tr_cyc',
        span_id: 'sp_b1',
        parent_span_id: 'sp_a1',
        run_id: 'run_cyc',
        name: 'node_b',
        start_time: 1200,
        end_time: 1300,
        status: 'OK',
      };

      const graph = buildGraphFromSpans([spanA, spanB]);
      assert.equal(graph.nodes.length, 2);
      // Both nodes should have non-null layer and position coordinates
      for (const node of graph.nodes) {
        assert.ok(typeof node.layer === 'number');
        assert.ok(node.position && typeof node.position.x === 'number');
      }
    });
  });
});
