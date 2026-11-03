import assert from 'node:assert/strict';
import {
  isPlaygroundEligible,
  extractSpanMessages,
  extractSpanParameters,
  extractSpanCompletion,
  extractSpanLatency,
  extractSpanUsage,
  inferProviderFromModel,
  parseMessagesPayload,
  PlaygroundMessage,
  PlaygroundResponse,
} from '../src/types/playground';
import { usePlaygroundStore } from '../src/state/playgroundStore';
import { refirePlayground } from '../src/components/playground/api';
import { Span } from '../src/types/span';

console.log('🧪 Starting Playground Frontend Unit Tests (v0.6.2)...\n');

// Mock fetch for client store testing
const originalFetch = globalThis.fetch;
let mockFetchCalls: Array<{ url: string; options?: any }> = [];

function setupMockFetch(handler: (url: string, options?: any) => any) {
  mockFetchCalls = [];
  globalThis.fetch = (async (url: string, options?: any) => {
    mockFetchCalls.push({ url, options });
    return handler(url, options);
  }) as any;
}

function restoreFetch() {
  globalThis.fetch = originalFetch;
}

// ---------------------------------------------------------------------------
// 1. isPlaygroundEligible Scope & Qualification Guard
// ---------------------------------------------------------------------------
console.log('Test 1: isPlaygroundEligible qualifies only chat spans');

const chatSpan: Span = {
  trace_id: 'trace-123',
  span_id: 'span-chat-1',
  parent_span_id: null,
  name: 'chat gpt-4o',
  kind: 'INTERNAL',
  start_time: 1700000000000000000,
  end_time: 1700000000250000000,
  status: 'OK',
  status_message: null,
  attributes: {
    'gen_ai.operation.name': 'chat',
    'gen_ai.system': 'openai',
    'gen_ai.request.model': 'gpt-4o',
  },
  run_id: 'run-1',
};

const toolSpan: Span = {
  trace_id: 'trace-123',
  span_id: 'span-tool-1',
  parent_span_id: 'span-chat-1',
  name: 'execute_tool sql_query',
  kind: 'CLIENT',
  start_time: 1700000000100000000,
  end_time: 1700000000200000000,
  status: 'OK',
  status_message: null,
  attributes: {
    'gen_ai.operation.name': 'execute_tool',
    'gen_ai.tool.name': 'sql_query',
  },
  run_id: 'run-1',
};

const nodeSpan: Span = {
  trace_id: 'trace-123',
  span_id: 'span-node-1',
  parent_span_id: null,
  name: 'agent_node',
  kind: 'INTERNAL',
  start_time: 1700000000000000000,
  end_time: 1700000000300000000,
  status: 'OK',
  status_message: null,
  attributes: {
    'agentloupe.node.name': 'planner',
    'gen_ai.operation.name': 'node',
  },
  run_id: 'run-1',
};

const emptySpan: Span = {
  trace_id: 'trace-123',
  span_id: 'span-empty',
  parent_span_id: null,
  name: 'generic',
  kind: 'INTERNAL',
  start_time: 1700000000000000000,
  end_time: 1700000000100000000,
  status: 'UNSET',
  status_message: null,
  attributes: {},
  run_id: 'run-1',
};

assert.equal(isPlaygroundEligible(chatSpan), true, 'Chat span must be eligible');
assert.equal(isPlaygroundEligible(toolSpan), false, 'Tool execution span must NOT be eligible');
assert.equal(isPlaygroundEligible(nodeSpan), false, 'Pipeline node span must NOT be eligible');
assert.equal(isPlaygroundEligible(emptySpan), false, 'Span with no operation name must NOT be eligible');
assert.equal(isPlaygroundEligible(null), false, 'null span must NOT be eligible');
assert.equal(isPlaygroundEligible(undefined), false, 'undefined span must NOT be eligible');

console.log('✅ Passed Test 1\n');

// ---------------------------------------------------------------------------
// 2. Span Extraction Helpers (Messages across frameworks)
// ---------------------------------------------------------------------------
console.log('Test 2: Span message extraction across formats (OpenAI, LangChain, PydanticAI, events)');

// OpenAI standard array
const openAiSpan: Span = {
  ...chatSpan,
  span_id: 'span-openai',
  attributes: {
    'gen_ai.operation.name': 'chat',
    'gen_ai.input.messages': JSON.stringify([
      { role: 'system', content: 'You are an AI research assistant.' },
      { role: 'user', content: 'Explain quantum computing in one sentence.' },
    ]),
  },
};
const openAiMsgs = extractSpanMessages(openAiSpan);
assert.equal(openAiMsgs.length, 2);
assert.equal(openAiMsgs[0].role, 'system');
assert.equal(openAiMsgs[0].content, 'You are an AI research assistant.');
assert.equal(openAiMsgs[1].role, 'user');
assert.equal(openAiMsgs[1].content, 'Explain quantum computing in one sentence.');

// LangChain kwargs and human/ai types
const langChainSpan: Span = {
  ...chatSpan,
  span_id: 'span-langchain',
  attributes: {
    'gen_ai.operation.name': 'chat',
    'agentloupe.messages': [
      { lc: 1, type: 'constructor', id: ['langchain', 'schema', 'SystemMessage'], kwargs: { content: 'Act as a coder' } },
      { type: 'human', content: 'Write hello world in Rust' },
    ],
  },
};
const lcMsgs = extractSpanMessages(langChainSpan);
assert.equal(lcMsgs.length, 2);
assert.equal(lcMsgs[0].role, 'system');
assert.equal(lcMsgs[0].content, 'Act as a coder');
assert.equal(lcMsgs[1].role, 'user');
assert.equal(lcMsgs[1].content, 'Write hello world in Rust');

// PydanticAI parts format
const pydanticSpan: Span = {
  ...chatSpan,
  span_id: 'span-pydantic',
  attributes: {
    'gen_ai.operation.name': 'chat',
    'pydantic_ai.all_messages': [
      { role: 'user', parts: [{ content: 'Solve x^2 = 16' }] },
    ],
  },
};
const pydanticMsgs = extractSpanMessages(pydanticSpan);
assert.equal(pydanticMsgs.length, 1);
assert.equal(pydanticMsgs[0].role, 'user');
assert.equal(pydanticMsgs[0].content, 'Solve x^2 = 16');

// Span Events format
const eventSpan: Span = {
  ...chatSpan,
  span_id: 'span-event',
  attributes: {
    'gen_ai.operation.name': 'chat',
  },
  events: [
    {
      name: 'gen_ai.content.prompt',
      timestamp: 1700000000050000000,
      attributes: {
        content: JSON.stringify([{ role: 'user', content: 'From event payload' }]),
      },
    },
  ],
};
const eventMsgs = extractSpanMessages(eventSpan);
assert.equal(eventMsgs.length, 1);
assert.equal(eventMsgs[0].content, 'From event payload');

console.log('✅ Passed Test 2\n');

// ---------------------------------------------------------------------------
// 3. Parameter, Provider, Latency & Usage Extraction
// ---------------------------------------------------------------------------
console.log('Test 3: Extract parameters, provider, latency and usage from span');

const detailedSpan: Span = {
  ...chatSpan,
  span_id: 'span-detailed',
  start_time: 1700000000000000000,
  end_time: 1700000000345000000, // 345 ms
  attributes: {
    'gen_ai.operation.name': 'chat',
    'gen_ai.system': 'anthropic',
    'gen_ai.request.model': 'claude-3-5-sonnet',
    'gen_ai.request.temperature': 0.7,
    'gen_ai.request.max_tokens': 2048,
    'gen_ai.request.top_p': 0.95,
    'agentloupe.completion': 'Here is the detailed response...',
    'gen_ai.usage.input_tokens': 120,
    'gen_ai.usage.output_tokens': 45,
    'gen_ai.usage.total_tokens': 165,
  },
};

const params = extractSpanParameters(detailedSpan);
assert.equal(params.model, 'claude-3-5-sonnet');
assert.equal(params.provider, 'anthropic');
assert.equal(params.temperature, 0.7);
assert.equal(params.max_tokens, 2048);
assert.equal(params.top_p, 0.95);

const completion = extractSpanCompletion(detailedSpan);
assert.equal(completion, 'Here is the detailed response...');

const latency = extractSpanLatency(detailedSpan);
assert.equal(latency, 345);

const usage = extractSpanUsage(detailedSpan);
assert.notEqual(usage, null);
assert.equal(usage?.input_tokens, 120);
assert.equal(usage?.output_tokens, 45);
assert.equal(usage?.total_tokens, 165);

// Provider inference
assert.equal(inferProviderFromModel('gpt-4o'), 'openai');
assert.equal(inferProviderFromModel('o3-mini'), 'openai');
assert.equal(inferProviderFromModel('claude-3-7-sonnet'), 'anthropic');
assert.equal(inferProviderFromModel('llama3.2'), 'ollama');
assert.equal(inferProviderFromModel('deepseek-r1'), 'ollama');
assert.equal(inferProviderFromModel('gemini-2.0-flash'), 'google');

console.log('✅ Passed Test 3\n');

// ---------------------------------------------------------------------------
// 4. usePlaygroundStore openPlayground & Immutability Guarantee
// ---------------------------------------------------------------------------
console.log('Test 4: openPlayground initializes store and guarantees trace immutability');

const originalMessagesJson = JSON.stringify(detailedSpan.attributes['agentloupe.messages']);
usePlaygroundStore.getState().openPlayground(detailedSpan, 'run-test-1');

const state1 = usePlaygroundStore.getState();
assert.equal(state1.isOpen, true);
assert.equal(state1.runId, 'run-test-1');
assert.equal(state1.selectedSpan?.span_id, 'span-detailed');
assert.equal(state1.model, 'claude-3-5-sonnet');
assert.equal(state1.provider, 'anthropic');
assert.equal(state1.temperature, 0.7);
assert.equal(state1.maxTokens, 2048);
assert.equal(state1.topP, 0.95);
assert.equal(state1.originalCompletion, 'Here is the detailed response...');
assert.equal(state1.originalLatencyMs, 345);
assert.equal(state1.response, null);
assert.equal(state1.error, null);

// Mutate draft messages in store
usePlaygroundStore.getState().updateMessage(0, { content: 'MODIFIED MESSAGE PROMPT' });
usePlaygroundStore.getState().addMessage('user', 'Second question');

const state2 = usePlaygroundStore.getState();
assert.equal(state2.messages[0].content, 'MODIFIED MESSAGE PROMPT');
assert.equal(state2.messages.length, 2);

// Assert original snapshot remains completely untouched!
assert.notEqual(state2.originalMessages[0].content, 'MODIFIED MESSAGE PROMPT');
// Assert original span object remains completely untouched!
assert.equal(detailedSpan.attributes['gen_ai.request.model'], 'claude-3-5-sonnet');

console.log('✅ Passed Test 4\n');

// ---------------------------------------------------------------------------
// 5. Message List Operations (Add, Edit, Reorder, Remove)
// ---------------------------------------------------------------------------
console.log('Test 5: Message list operations: add, edit, reorder (move up/down), and remove');

usePlaygroundStore.getState().setMessages([
  { role: 'system', content: 'Message 1' },
  { role: 'user', content: 'Message 2' },
  { role: 'assistant', content: 'Message 3' },
]);

assert.equal(usePlaygroundStore.getState().messages.length, 3);

// Move down: swap index 0 and 1
usePlaygroundStore.getState().moveMessage(0, 'down');
const movedDown = usePlaygroundStore.getState().messages;
assert.equal(movedDown[0].content, 'Message 2');
assert.equal(movedDown[1].content, 'Message 1');

// Move up: swap index 1 back to 0
usePlaygroundStore.getState().moveMessage(1, 'up');
const movedUp = usePlaygroundStore.getState().messages;
assert.equal(movedUp[0].content, 'Message 1');
assert.equal(movedUp[1].content, 'Message 2');

// Remove message index 1
usePlaygroundStore.getState().removeMessage(1);
assert.equal(usePlaygroundStore.getState().messages.length, 2);
assert.equal(usePlaygroundStore.getState().messages[1].content, 'Message 3');

// Reset to original
usePlaygroundStore.getState().resetToOriginal();
const resetState = usePlaygroundStore.getState();
assert.equal(resetState.model, 'claude-3-5-sonnet');
assert.equal(resetState.temperature, 0.7);

console.log('✅ Passed Test 5\n');

// ---------------------------------------------------------------------------
// 6. API Client (refirePlayground)
// ---------------------------------------------------------------------------
console.log('Test 6: refirePlayground API client request dispatch and error parsing');

setupMockFetch(async (url: string, options: any) => {
  if (url === '/api/runs/run-test-1/spans/span-detailed/playground') {
    const body = JSON.parse(options.body);
    assert.equal(body.model, 'claude-3-5-sonnet');
    assert.equal(options.method, 'POST');

    return {
      ok: true,
      status: 200,
      json: async () => ({
        span_id: 'span-detailed',
        run_id: 'run-test-1',
        provider: 'anthropic',
        model: 'claude-3-5-sonnet',
        messages: body.messages || [],
        completion: {
          content: 'Replayed response from Anthropic API',
          role: 'assistant',
          finish_reason: 'stop',
        },
        usage: {
          input_tokens: 110,
          output_tokens: 30,
          total_tokens: 140,
        },
        latency_ms: 280.5,
        original_completion: 'Here is the detailed response...',
        original_latency_ms: 345,
        original_model: 'claude-3-5-sonnet',
      }),
    };
  }

  if (url === '/api/runs/run-test-1/spans/span-error/playground') {
    return {
      ok: false,
      status: 400,
      statusText: 'Bad Request',
      json: async () => ({
        detail: "Missing API key for provider 'anthropic'. Please set ANTHROPIC_API_KEY environment variable.",
      }),
    };
  }

  throw new Error(`Unexpected URL: ${url}`);
});

const successResp = await refirePlayground('run-test-1', 'span-detailed', {
  model: 'claude-3-5-sonnet',
  messages: [{ role: 'user', content: 'Test prompt' }],
});

assert.equal(successResp.span_id, 'span-detailed');
assert.equal(successResp.completion.content, 'Replayed response from Anthropic API');
assert.equal(successResp.latency_ms, 280.5);
assert.equal(successResp.original_latency_ms, 345);

// Verify error handling
await assert.rejects(
  async () => {
    await refirePlayground('run-test-1', 'span-error', {});
  },
  {
    name: 'Error',
    message: "Missing API key for provider 'anthropic'. Please set ANTHROPIC_API_KEY environment variable.",
  }
);

console.log('✅ Passed Test 6\n');

// ---------------------------------------------------------------------------
// 7. Store refire Execution Flow
// ---------------------------------------------------------------------------
console.log('Test 7: Store refire updates response, latency, and tokens');

usePlaygroundStore.getState().openPlayground(detailedSpan, 'run-test-1');
assert.equal(usePlaygroundStore.getState().response, null);

const refireResult = await usePlaygroundStore.getState().refire();
assert.notEqual(refireResult, null);

const finalState = usePlaygroundStore.getState();
assert.equal(finalState.isSubmitting, false);
assert.equal(finalState.error, null);
assert.notEqual(finalState.response, null);
assert.equal(finalState.response?.completion.content, 'Replayed response from Anthropic API');
assert.equal(finalState.response?.latency_ms, 280.5);
assert.equal(finalState.response?.usage.total_tokens, 140);

// Close modal
usePlaygroundStore.getState().closePlayground();
assert.equal(usePlaygroundStore.getState().isOpen, false);

restoreFetch();

console.log('✅ Passed Test 7\n');
console.log('🎉 All 7 Playground Frontend Unit Tests Passed Successfully!\n');
