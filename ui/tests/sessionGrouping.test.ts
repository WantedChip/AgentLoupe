import assert from 'node:assert/strict';
import { Session, SessionRun } from '../src/types/session';
import { Span } from '../src/types/span';
import {
  useSessionStore,
  formatSessionLabel,
  formatTurnDuration,
} from '../src/state/sessionStore';

console.log('🧪 Starting Session & Conversation Grouping Unit Tests (v0.5.3)...\n');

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
// 1. Pure formatting helpers
// ---------------------------------------------------------------------------
console.log('Test 1: formatSessionLabel and formatTurnDuration helpers');

const sessWithLabel: Session = {
  session_id: 'session-xyz-1234567890',
  label: 'Customer Support Flow',
  created_at: 1000,
  updated_at: 2000,
  turn_count: 3,
};
assert.equal(formatSessionLabel(sessWithLabel), 'Customer Support Flow');

const sessWithoutLabel: Session = {
  session_id: 'sess-abcdef1234567890-long-id',
  label: null,
  created_at: 1000,
  updated_at: 2000,
  turn_count: 1,
};
assert.equal(formatSessionLabel(sessWithoutLabel), 'sess-abcdef12345…');

const sessShort: Session = {
  session_id: 'short-id',
  label: null,
  created_at: 1000,
  updated_at: 2000,
  turn_count: 1,
};
assert.equal(formatSessionLabel(sessShort), 'short-id');

assert.equal(formatTurnDuration(0), '< 1 ms');
assert.equal(formatTurnDuration(450), '450 ms');
assert.equal(formatTurnDuration(1500), '1.50 s');
assert.equal(formatTurnDuration(10500), '10.50 s');

console.log('✅ Passed Test 1\n');

// ---------------------------------------------------------------------------
// 2. Session store: fetchSessions
// ---------------------------------------------------------------------------
console.log('Test 2: sessionStore fetchSessions');

const mockSessions: Session[] = [
  {
    session_id: 'sess-alpha',
    label: 'Alpha Session',
    created_at: 1000,
    updated_at: 3000,
    turn_count: 2,
  },
  {
    session_id: 'sess-beta',
    label: 'Beta Session',
    created_at: 2000,
    updated_at: 2000,
    turn_count: 1,
  },
];

setupMockFetch((url) => {
  if (url === '/api/sessions') {
    return {
      ok: true,
      json: async () => mockSessions,
    };
  }
  return { ok: false, status: 404 };
});

await useSessionStore.getState().fetchSessions();
const stateAfterFetch = useSessionStore.getState();
assert.equal(stateAfterFetch.sessions.length, 2);
assert.equal(stateAfterFetch.sessions[0].session_id, 'sess-alpha');
assert.equal(stateAfterFetch.sessions[1].session_id, 'sess-beta');
assert.equal(mockFetchCalls.length, 1);
assert.equal(mockFetchCalls[0].url, '/api/sessions');

console.log('✅ Passed Test 2\n');

// ---------------------------------------------------------------------------
// 3. Selecting a session loads details and defaults to Turn 1
// ---------------------------------------------------------------------------
console.log('Test 3: selectSession loads details and defaults active turn');

const mockSessionAlphaDetails: Session = {
  session_id: 'sess-alpha',
  label: 'Alpha Session',
  created_at: 1000,
  updated_at: 3000,
  turn_count: 2,
  runs: [
    {
      run_id: 'run-turn-1',
      start_time: 1000_000_000,
      end_time: 1200_000_000,
      duration_ms: 200.0,
      status: 'OK',
      span_count: 3,
      created_at: 1000,
    },
    {
      run_id: 'run-turn-2',
      start_time: 2000_000_000,
      end_time: 2350_000_000,
      duration_ms: 350.0,
      status: 'OK',
      span_count: 4,
      created_at: 2000,
    },
  ],
};

setupMockFetch((url) => {
  if (url === '/api/sessions/sess-alpha') {
    return {
      ok: true,
      json: async () => mockSessionAlphaDetails,
    };
  }
  return { ok: false, status: 404 };
});

await useSessionStore.getState().selectSession('sess-alpha');
const stateSelected = useSessionStore.getState();
assert.equal(stateSelected.activeSessionId, 'sess-alpha');
assert.equal(stateSelected.activeSession?.session_id, 'sess-alpha');
assert.equal(stateSelected.activeSession?.runs?.length, 2);
assert.equal(stateSelected.selectedTurnRunId, 'run-turn-1');

console.log('✅ Passed Test 3\n');

// ---------------------------------------------------------------------------
// 4. Chronological ordering of runs within a session
// ---------------------------------------------------------------------------
console.log('Test 4: Chronological ordering of member runs');

const runs = stateSelected.activeSession?.runs || [];
assert.equal(runs[0].run_id, 'run-turn-1');
assert.equal(runs[0].created_at, 1000);
assert.equal(runs[1].run_id, 'run-turn-2');
assert.equal(runs[1].created_at, 2000);
assert.ok(runs[0].created_at <= runs[1].created_at);

console.log('✅ Passed Test 4\n');

// ---------------------------------------------------------------------------
// 5. Selecting a specific turn and clearing session
// ---------------------------------------------------------------------------
console.log('Test 5: selectTurn and clearSession');

useSessionStore.getState().selectTurn('run-turn-2');
assert.equal(useSessionStore.getState().selectedTurnRunId, 'run-turn-2');

useSessionStore.getState().clearSession();
const stateCleared = useSessionStore.getState();
assert.equal(stateCleared.activeSessionId, null);
assert.equal(stateCleared.activeSession, null);
assert.equal(stateCleared.selectedTurnRunId, null);

console.log('✅ Passed Test 5\n');

// ---------------------------------------------------------------------------
// 6. Live sync from incoming spans
// ---------------------------------------------------------------------------
console.log('Test 6: syncFromSpans dynamic session discovery');

const sampleSpans: Span[] = [
  {
    trace_id: 't1',
    span_id: 's1',
    parent_span_id: null,
    name: 'agent_turn',
    kind: 'INTERNAL',
    start_time: 1500_000_000,
    end_time: 1600_000_000,
    status: 'OK',
    status_message: null,
    run_id: 'run-live-1',
    attributes: {
      'agentloupe.session_id': 'sess-live-gamma',
      'agentloupe.session.label': 'Live Stream Chat',
    },
  },
  {
    trace_id: 't2',
    span_id: 's2',
    parent_span_id: null,
    name: 'langgraph_turn',
    kind: 'INTERNAL',
    start_time: 2500_000_000,
    end_time: 2600_000_000,
    status: 'OK',
    status_message: null,
    run_id: 'run-live-2',
    attributes: {
      'agentloupe.thread_id': 'thread-live-delta',
    },
  },
];

useSessionStore.getState().syncFromSpans(sampleSpans);
const stateLive = useSessionStore.getState();

const foundGamma = stateLive.sessions.find((s) => s.session_id === 'sess-live-gamma');
assert.ok(foundGamma);
assert.equal(foundGamma.label, 'Live Stream Chat');

const foundDelta = stateLive.sessions.find((s) => s.session_id === 'thread-live-delta');
assert.ok(foundDelta);

restoreFetch();
console.log('✅ Passed Test 6\n');

console.log('🎉 All Session & Conversation Grouping Unit Tests Passed Successfully!\n');
