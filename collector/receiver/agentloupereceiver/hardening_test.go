package agentloupereceiver

import (
	"context"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"sync/atomic"
	"testing"
	"time"

	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
	"go.opentelemetry.io/collector/consumer/consumertest"
	"go.uber.org/zap"
)

// TestReceiverHardening_CorruptedCursorFileRecovery verifies that unparseable,
// binary, or corrupted cursor files are discarded with a warning and start gracefully
// from scratch without crashing the receiver.
func TestReceiverHardening_CorruptedCursorFileRecovery(t *testing.T) {
	corruptedSamples := []struct {
		name    string
		content []byte
	}{
		{"binary_null_bytes", []byte("\x00\x01\xff\xfe\x00\x00")},
		{"string_null", []byte("null")},
		{"string_undefined", []byte("undefined")},
		{"unprintable_control_chars", []byte("cursor\x07\x08\x1b[31m")},
		{"oversized_content", []byte(string(make([]byte, 1024)))},
	}

	for _, tc := range corruptedSamples {
		t.Run(tc.name, func(t *testing.T) {
			tmpDir := t.TempDir()
			cursorFile := filepath.Join(tmpDir, "corrupted.cursor")
			require.NoError(t, os.WriteFile(cursorFile, tc.content, 0644))

			cfg := &Config{
				Endpoint:     "http://localhost:8000/api/spans",
				PollInterval: 1 * time.Second,
				BatchSize:    100,
				CursorFile:   cursorFile,
				Timeout:      1 * time.Second,
			}

			mockConsumer := new(consumertest.TracesSink)
			rec, err := newAgentLoupeReceiver(cfg, zap.NewNop(), mockConsumer)
			require.NoError(t, err)

			// Start receiver - should recover from corrupted file cleanly
			err = rec.Start(context.Background(), nil)
			require.NoError(t, err)
			defer func() { _ = rec.Shutdown(context.Background()) }()

			rec.cursorMu.Lock()
			cursorVal := rec.cursor
			rec.cursorMu.Unlock()

			assert.Empty(t, cursorVal, "corrupted cursor must be reset to empty string")
		})
	}
}

// TestReceiverHardening_ServerGarbageResponses verifies that malformed, non-JSON,
// or truncated responses from the server are caught and ignored gracefully.
func TestReceiverHardening_ServerGarbageResponses(t *testing.T) {
	garbagePayloads := []struct {
		name        string
		status      int
		contentType string
		body        string
	}{
		{
			name:        "html_502_proxy_error",
			status:      http.StatusOK, // Even if 200 with HTML body
			contentType: "text/html",
			body:        "<html><head><title>502 Bad Gateway</title></head><body><h1>Bad Gateway</h1></body></html>",
		},
		{
			name:        "truncated_json_stream",
			status:      http.StatusOK,
			contentType: "application/json",
			body:        `{"spans": [{"trace_id": "0102030405060708090a0b0c0d0e0f10", "name": "incomplete`,
		},
		{
			name:        "random_binary_garbage",
			status:      http.StatusOK,
			contentType: "application/octet-stream",
			body:        "\x1f\x8b\x08\x00\x00\x00\x00\x00\x02\xff\xca\x48\xcd\xc9\xc9\x07\x00",
		},
		{
			name:        "json_with_negative_timestamps_and_malformed_ids",
			status:      http.StatusOK,
			contentType: "application/json",
			body: `{
				"spans": [{
					"trace_id": "not-valid-hex-trace-id",
					"span_id": "bad-id",
					"name": "malformed_node",
					"kind": "INTERNAL",
					"start_time": -100,
					"end_time": -50,
					"status": "OK",
					"attributes": {"test": "val"},
					"resource": {"service.name": "test"},
					"events": [{"name": "test_event", "timestamp": -10}]
				}],
				"has_more": false,
				"next_cursor": "100_validid"
			}`,
		},
	}

	for _, gp := range garbagePayloads {
		t.Run(gp.name, func(t *testing.T) {
			server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				w.Header().Set("Content-Type", gp.contentType)
				w.WriteHeader(gp.status)
				_, _ = w.Write([]byte(gp.body))
			}))
			defer server.Close()

			cfg := &Config{
				Endpoint:     server.URL,
				PollInterval: 1 * time.Second,
				BatchSize:    50,
				Timeout:      1 * time.Second,
			}

			mockConsumer := new(consumertest.TracesSink)
			rec, err := newAgentLoupeReceiver(cfg, zap.NewNop(), mockConsumer)
			require.NoError(t, err)

			// fetchAndConsume should handle garbage without panicking or failing fatally
			hasMore, err := rec.fetchAndConsume(context.Background())
			assert.NoError(t, err)
			assert.False(t, hasMore)
		})
	}
}

// TestReceiverHardening_HangingServerTimeout verifies that when the server hangs,
// the receiver aborts at timeout without stalling or blocking the collector.
func TestReceiverHardening_HangingServerTimeout(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		time.Sleep(500 * time.Millisecond) // Exceeds timeout
		w.WriteHeader(http.StatusOK)
		_, _ = w.Write([]byte(`{"spans":[],"has_more":false}`))
	}))
	defer server.Close()

	cfg := &Config{
		Endpoint:     server.URL,
		PollInterval: 1 * time.Second,
		BatchSize:    50,
		Timeout:      50 * time.Millisecond, // Strict 50ms timeout
	}

	mockConsumer := new(consumertest.TracesSink)
	rec, err := newAgentLoupeReceiver(cfg, zap.NewNop(), mockConsumer)
	require.NoError(t, err)

	start := time.Now()
	hasMore, err := rec.fetchAndConsume(context.Background())
	elapsed := time.Since(start)

	assert.NoError(t, err, "timeout must be handled gracefully without returning fatal error")
	assert.False(t, hasMore)
	assert.Less(t, elapsed, 300*time.Millisecond, "hanging server must abort promptly at timeout")
}

// TestReceiverHardening_MassiveBatchClamp verifies that configured batch sizes
// exceeding MaxBatchSize (1,000) are clamped to prevent memory overconsumption.
func TestReceiverHardening_MassiveBatchClamp(t *testing.T) {
	var capturedLimit atomic.Value

	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		limitStr := r.URL.Query().Get("limit")
		capturedLimit.Store(limitStr)

		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(http.StatusOK)
		_, _ = w.Write([]byte(`{"spans":[],"has_more":false}`))
	}))
	defer server.Close()

	cfg := &Config{
		Endpoint:     server.URL,
		PollInterval: 1 * time.Second,
		BatchSize:    15000, // Massive batch request!
		Timeout:      1 * time.Second,
	}

	// Validate should clamp BatchSize to MaxBatchSize
	err := cfg.Validate()
	require.NoError(t, err)
	assert.Equal(t, MaxBatchSize, cfg.BatchSize, "BatchSize must be clamped to MaxBatchSize by Validate")

	mockConsumer := new(consumertest.TracesSink)
	rec, err := newAgentLoupeReceiver(cfg, zap.NewNop(), mockConsumer)
	require.NoError(t, err)

	_, err = rec.fetchAndConsume(context.Background())
	require.NoError(t, err)

	assert.Equal(t, "1000", capturedLimit.Load(), "outgoing HTTP request limit parameter must be clamped to 1000")
}
