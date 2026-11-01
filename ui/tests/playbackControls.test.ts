import assert from 'node:assert/strict';
import { Span } from '../src/types/span';
import {
  useReplayStore,
  clampCursor,
  getVisibleSpans,
  isReplayedRun,
  PlaybackSpeed,
} from '../src/state/replayStore';

console.log('🧪 Starting Replay Engine & Playback Controls Unit Tests (v0.3.3)...\n');

// ---------------------------------------------------------------------------
// 1. Cursor Clamping Helper
// ---------------------------------------------------------------------------
console.log('Test 1: clampCursor boundaries');

assert.equal(clampCursor(0, 10), 1, 'Cursor <= 0 should clamp to 1');
assert.equal(clampCursor(5, 10), 5, 'Cursor within range should remain unchanged');
assert.equal(clampCursor(12, 10), 10, 'Cursor > total should clamp to total');
assert.equal(clampCursor(5, 0), 0, 'Total <= 0 should clamp to 0');
assert.equal(clampCursor(-3, -1), 0, 'Negative total should clamp to 0');

console.log('✅ Passed Test 1\n');

// ---------------------------------------------------------------------------
// 2. getVisibleSpans Derivation
// ---------------------------------------------------------------------------
console.log('Test 2: getVisibleSpans chronological reveal');

const mockSpans: Span[] = [
  {
    trace_id: 't1',
    span_id: 's1',
    parent_span_id: null,
    name: 'step_1',
    kind: 'INTERNAL',
    start_time: 100,
    end_time: 200,
    status: 'OK',
    status_message: null,
    attributes: { 'agentloupe.run_id': 'run-1' },
    run_id: 'run-1',
  },
  {
    trace_id: 't1',
    span_id: 's2',
    parent_span_id: 's1',
    name: 'step_2',
    kind: 'INTERNAL',
    start_time: 200,
    end_time: 300,
    status: 'OK',
    status_message: null,
    attributes: { 'agentloupe.run_id': 'run-1' },
    run_id: 'run-1',
  },
  {
    trace_id: 't1',
    span_id: 's3',
    parent_span_id: 's2',
    name: 'step_3',
    kind: 'INTERNAL',
    start_time: 300,
    end_time: 400,
    status: 'OK',
    status_message: null,
    attributes: { 'agentloupe.run_id': 'run-1' },
    run_id: 'run-1',
  },
];

// Frame 1 reveals only step_1
const frame1 = getVisibleSpans(mockSpans, 1);
assert.equal(frame1.length, 1);
assert.equal(frame1[0].name, 'step_1');

// Frame 2 reveals step_1 and step_2
const frame2 = getVisibleSpans(mockSpans, 2);
assert.equal(frame2.length, 2);
assert.equal(frame2[1].name, 'step_2');

// Frame 3 reveals all 3 spans
const frame3 = getVisibleSpans(mockSpans, 3);
assert.equal(frame3.length, 3);
assert.equal(frame3[2].name, 'step_3');

// Cursor beyond total returns full list
const frameBeyond = getVisibleSpans(mockSpans, 10);
assert.equal(frameBeyond.length, 3);

// Uninitialized cursor (0) safely defaults to all spans to prevent render flash
const frameUninit = getVisibleSpans(mockSpans, 0);
assert.equal(frameUninit.length, 3);

// Empty spans array returns empty array
assert.equal(getVisibleSpans([], 5).length, 0);

console.log('✅ Passed Test 2\n');

// ---------------------------------------------------------------------------
// 3. isReplayedRun Detection
// ---------------------------------------------------------------------------
console.log('Test 3: isReplayedRun detection from span attributes');

const liveSpans: Span[] = [
  {
    trace_id: 't1',
    span_id: 's1',
    parent_span_id: null,
    name: 'live_node',
    kind: 'INTERNAL',
    start_time: 100,
    end_time: 200,
    status: 'OK',
    status_message: null,
    attributes: { 'gen_ai.system': 'langgraph' },
    run_id: 'live-run-10',
  },
];

assert.equal(isReplayedRun(liveSpans), false, 'Live spans should not be marked replayed');
assert.equal(isReplayedRun(liveSpans, 'live-run-10'), false);

const replayedSpans: Span[] = [
  {
    trace_id: 't2',
    span_id: 's2',
    parent_span_id: null,
    name: 'replayed_node',
    kind: 'INTERNAL',
    start_time: 100,
    end_time: 200,
    status: 'OK',
    status_message: null,
    attributes: {
      'agentloupe.source': 'replayed',
      'agentloupe.run_id': 'replayed-run-20',
    },
    run_id: 'replayed-run-20',
  },
];

assert.equal(isReplayedRun(replayedSpans), true, 'Replayed span should be detected');
assert.equal(isReplayedRun(replayedSpans, 'replayed-run-20'), true);
assert.equal(isReplayedRun(replayedSpans, 'other-run'), false, 'Non-matching runId should be false');

console.log('✅ Passed Test 3\n');

// ---------------------------------------------------------------------------
// 4. Replay Store: Step Forward, Step Backward, and Scrubbing
// ---------------------------------------------------------------------------
console.log('Test 4: Replay store step controls and scrubbing');

const store = useReplayStore.getState();

// Initialize with 5 spans
store.setTotalSpans(5);
assert.equal(useReplayStore.getState().totalSpans, 5);
assert.equal(useReplayStore.getState().cursorIndex, 5, 'Initial setTotalSpans should point to latest span');

// Reset to start
store.resetToStart();
assert.equal(useReplayStore.getState().cursorIndex, 1);
assert.equal(useReplayStore.getState().isPlaying, false);

// Step forward
store.stepForward();
assert.equal(useReplayStore.getState().cursorIndex, 2);

store.stepForward();
assert.equal(useReplayStore.getState().cursorIndex, 3);

// Step backward
store.stepBackward();
assert.equal(useReplayStore.getState().cursorIndex, 2);

// Scrub slider directly to frame 4
store.setCursorIndex(4);
assert.equal(useReplayStore.getState().cursorIndex, 4);

// Jump to end
store.jumpToEnd();
assert.equal(useReplayStore.getState().cursorIndex, 5);

// Step forward at end clamps and doesn't exceed total
store.stepForward();
assert.equal(useReplayStore.getState().cursorIndex, 5);

// Step backward from end
store.stepBackward();
assert.equal(useReplayStore.getState().cursorIndex, 4);

console.log('✅ Passed Test 4\n');

// ---------------------------------------------------------------------------
// 5. Replay Store: Play / Pause Lifecycle & Speed Multipliers
// ---------------------------------------------------------------------------
console.log('Test 5: Play/Pause toggling and speed selector');

// Starting at frame 4, clicking play starts playback
store.play();
assert.equal(useReplayStore.getState().isPlaying, true);

// Pause
store.pause();
assert.equal(useReplayStore.getState().isPlaying, false);

// When at the very end, clicking play restarts from frame 1
store.jumpToEnd();
assert.equal(useReplayStore.getState().cursorIndex, 5);
store.play();
assert.equal(useReplayStore.getState().cursorIndex, 1, 'Playing from end should loop to frame 1');
assert.equal(useReplayStore.getState().isPlaying, true);

// Toggle play pauses
store.togglePlay();
assert.equal(useReplayStore.getState().isPlaying, false);

// Speed multiplier settings
store.setSpeed(2);
assert.equal(useReplayStore.getState().speed, 2);

store.setSpeed(5);
assert.equal(useReplayStore.getState().speed, 5);

store.setSpeed(1);
assert.equal(useReplayStore.getState().speed, 1);

console.log('✅ Passed Test 5\n');

console.log('🎉 All 5 Replay Engine & Playback Controls Unit Tests Passed Successfully!\n');
