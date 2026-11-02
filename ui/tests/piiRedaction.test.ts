import assert from 'node:assert/strict';
import {
  useSettingsStore,
  DEFAULT_CATEGORIES,
  isRedactedToken,
  containsRedactedToken,
  extractRedactedCategories,
  parseRedactedSegments,
} from '../src/state/settingsStore';
import { renderStringWithRedaction } from '../src/components/inspector/AttributeTree';

console.log('🧪 Starting PII Redaction & Settings Unit Tests (v0.5.4)...\n');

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
// 1. Pure Token Helpers
// ---------------------------------------------------------------------------
console.log('Test 1: isRedactedToken and containsRedactedToken pure helpers');

assert.equal(isRedactedToken('[REDACTED:email]'), true);
assert.equal(isRedactedToken('[REDACTED:phone]'), true);
assert.equal(isRedactedToken('[REDACTED:credit_card]'), true);
assert.equal(isRedactedToken('[REDACTED:api_key]'), true);
assert.equal(isRedactedToken('[REDACTED:ip_address]'), true);

assert.equal(isRedactedToken('hello world'), false);
assert.equal(isRedactedToken('[REDACTED:'), false);
assert.equal(isRedactedToken('user@[REDACTED:email]'), false);
assert.equal(isRedactedToken(''), false);

assert.equal(
  containsRedactedToken('Contact user at [REDACTED:email] for details'),
  true
);
assert.equal(containsRedactedToken('Clean text with no masks'), false);

console.log('✅ Passed Test 1\n');

// ---------------------------------------------------------------------------
// 2. Token Extraction & Segment Parsing
// ---------------------------------------------------------------------------
console.log('Test 2: extractRedactedCategories and parseRedactedSegments');

const mixedText =
  'User [REDACTED:email] called [REDACTED:phone] using API key [REDACTED:api_key] from [REDACTED:ip_address]';

const cats = extractRedactedCategories(mixedText);
assert.deepEqual(cats, ['email', 'phone', 'api_key', 'ip_address']);

const segments = parseRedactedSegments(mixedText);
assert.equal(segments.length, 8);
assert.equal(segments[0].text, 'User ');
assert.equal(segments[0].isRedacted, false);
assert.equal(segments[1].text, '[REDACTED:email]');
assert.equal(segments[1].isRedacted, true);
assert.equal(segments[1].category, 'email');
assert.equal(segments[2].text, ' called ');
assert.equal(segments[3].text, '[REDACTED:phone]');
assert.equal(segments[3].isRedacted, true);
assert.equal(segments[3].category, 'phone');

console.log('✅ Passed Test 2\n');

// ---------------------------------------------------------------------------
// 3. Settings Store Initial State & fetchSettings
// ---------------------------------------------------------------------------
console.log('Test 3: useSettingsStore initial state and fetchSettings');

assert.equal(useSettingsStore.getState().redactionEnabled, false);
assert.deepEqual(useSettingsStore.getState().categories, DEFAULT_CATEGORIES);

setupMockFetch(async (url: string) => {
  if (url === '/api/settings') {
    return {
      ok: true,
      status: 200,
      json: async () => ({
        redaction_enabled: true,
        categories: {
          email: true,
          phone: false,
          credit_card: true,
          api_key: true,
          ip_address: true,
        },
      }),
    };
  }
  return { ok: false, status: 404 };
});

await useSettingsStore.getState().fetchSettings();

assert.equal(mockFetchCalls.length, 1);
assert.equal(mockFetchCalls[0].url, '/api/settings');
assert.equal(useSettingsStore.getState().redactionEnabled, true);
assert.equal(useSettingsStore.getState().categories.phone, false);
assert.equal(useSettingsStore.getState().categories.email, true);

console.log('✅ Passed Test 3\n');

// ---------------------------------------------------------------------------
// 4. toggleRedaction and updateSettings
// ---------------------------------------------------------------------------
console.log('Test 4: toggleRedaction and updateSettings synchronization');

setupMockFetch(async (url: string, options?: any) => {
  if (url === '/api/settings' && options?.method === 'PUT') {
    const payload = JSON.parse(options.body);
    return {
      ok: true,
      status: 200,
      json: async () => ({
        redaction_enabled: payload.redaction_enabled,
        categories: payload.categories,
      }),
    };
  }
  return { ok: false, status: 500 };
});

// Toggle from true to false
await useSettingsStore.getState().toggleRedaction();
assert.equal(useSettingsStore.getState().redactionEnabled, false);
assert.equal(mockFetchCalls.length, 1);
const putPayload1 = JSON.parse(mockFetchCalls[0].options.body);
assert.equal(putPayload1.redaction_enabled, false);

// Toggle individual category
await useSettingsStore.getState().toggleCategory('email');
assert.equal(useSettingsStore.getState().categories.email, false);
const putPayload2 = JSON.parse(mockFetchCalls[1].options.body);
assert.equal(putPayload2.categories.email, false);

console.log('✅ Passed Test 4\n');

// ---------------------------------------------------------------------------
// 5. Error Rollback on Server Failure
// ---------------------------------------------------------------------------
console.log('Test 5: Error rollback on server failure');

setupMockFetch(async () => {
  return {
    ok: false,
    status: 500,
    statusText: 'Internal Server Error',
  };
});

// Reset local state to known baseline
useSettingsStore.getState().setRedactionStateLocal(false);
assert.equal(useSettingsStore.getState().redactionEnabled, false);

// Attempt update that fails
await useSettingsStore.getState().updateSettings(true);

// State rolls back to false and sets error
assert.equal(useSettingsStore.getState().redactionEnabled, false);
assert.ok(useSettingsStore.getState().error !== null);

console.log('✅ Passed Test 5\n');

// ---------------------------------------------------------------------------
// 6. renderStringWithRedaction JSX Pill Structure
// ---------------------------------------------------------------------------
console.log('Test 6: renderStringWithRedaction pill node structure');

const renderedClean = renderStringWithRedaction('Normal string');
assert.equal(renderedClean, 'Normal string');

const renderedRedacted = renderStringWithRedaction('Key: [REDACTED:api_key] active');
assert.ok(typeof renderedRedacted === 'object'); // React element / fragment

console.log('✅ Passed Test 6\n');

restoreFetch();
console.log('🎉 All 6 PII Redaction & Settings Unit Tests Passed Successfully!\n');
