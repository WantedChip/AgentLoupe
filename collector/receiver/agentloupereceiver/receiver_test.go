package agentloupereceiver

import (
	"context"
	"encoding/json"
	"errors"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"sync"
	"sync/atomic"
	"testing"
	"time"

	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
	"go.opentelemetry.io/collector/component"
	"go.opentelemetry.io/collector/component/componenttest"
	"go.opentelemetry.io/collector/consumer/consumertest"
	"go.opentelemetry.io/collector/pdata/pcommon"
	"go.opentelemetry.io/collector/pdata/ptrace"
	"go.opentelemetry.io/collector/receiver/receivertest"
	"go.uber.org/zap"
)

func TestConfig_Validate(t *testing.T) {
	tests := []struct {
		name        string
		cfg         *Config
		expectedErr string
	}{
		{
			name: "valid default config",
			cfg: &Config{
				Endpoint:     DefaultEndpoint,
				PollInterval: DefaultPollInterval,
				BatchSize:    DefaultBatchSize,
				Timeout:      DefaultTimeout,
			},
		},
		{
			name: "valid custom config",
			cfg: &Config{
				Endpoint:     "https://agentloupe.local:8443/api/spans",
				PollInterval: 10 * time.Second,
				BatchSize:    500,
				CursorFile:   "/var/run/agentloupe.cursor",
				APIKey:       "secret-token-123",
				Timeout:      3 * time.Second,
			},
		},
		{
			name: "empty endpoint",
			cfg: &Config{
				Endpoint:     "",
				PollInterval: 5 * time.Second,
				BatchSize:    100,
				Timeout:      5 * time.Second,
			},
			expectedErr: "endpoint cannot be empty",
		},
		{
			name: "invalid endpoint scheme",
			cfg: &Config{
				Endpoint:     "ftp://localhost:8000/api/spans",
				PollInterval: 5 * time.Second,
				BatchSize:    100,
				Timeout:      5 * time.Second,
			},
			expectedErr: "must be a valid http or https URL",
		},
		{
			name: "empty endpoint host",
			cfg: &Config{
				Endpoint:     "http:///api/spans",
				PollInterval: 5 * time.Second,
				BatchSize:    100,
				Timeout:      5 * time.Second,
			},
			expectedErr: "host must not be empty",
		},
		{
			name: "zero poll interval",
			cfg: &Config{
				Endpoint:     "http://localhost:8000/api/spans",
				PollInterval: 0,
				BatchSize:    100,
				Timeout:      5 * time.Second,
			},
			expectedErr: "poll_interval must be greater than 0",
		},
		{
			name: "negative batch size",
			cfg: &Config{
				Endpoint:     "http://localhost:8000/api/spans",
				PollInterval: 5 * time.Second,
				BatchSize:    -5,
				Timeout:      5 * time.Second,
			},
			expectedErr: "batch_size must be greater than 0",
		},
		{
			name: "negative timeout",
			cfg: &Config{
				Endpoint:     "http://localhost:8000/api/spans",
				PollInterval: 5 * time.Second,
				BatchSize:    100,
				Timeout:      -1 * time.Second,
			},
			expectedErr: "timeout must be greater than 0",
		},
	}

	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			err := tt.cfg.Validate()
			if tt.expectedErr != "" {
				require.Error(t, err)
				assert.Contains(t, err.Error(), tt.expectedErr)
			} else {
				require.NoError(t, err)
			}
		})
	}
}

func TestFactory(t *testing.T) {
	f := NewFactory()
	assert.Equal(t, component.MustNewType("agentloupe"), f.Type())

	cfg := f.CreateDefaultConfig()
	require.NotNil(t, cfg)
	oCfg, ok := cfg.(*Config)
	require.True(t, ok)
	assert.Equal(t, DefaultEndpoint, oCfg.Endpoint)
	assert.Equal(t, DefaultPollInterval, oCfg.PollInterval)
	assert.Equal(t, DefaultBatchSize, oCfg.BatchSize)
	assert.Equal(t, DefaultTimeout, oCfg.Timeout)

	set := receivertest.NewNopSettings(f.Type())
	sink := new(consumertest.TracesSink)
	rec, err := f.CreateTraces(context.Background(), set, cfg, sink)
	require.NoError(t, err)
	require.NotNil(t, rec)
}

func TestReceiver_DataMapping(t *testing.T) {
	traceIDHex := "4bf92f3577b34da6a3ce929d0e0e4736"
	spanIDHex := "00f067aa0ba902b7"
	parentSpanIDHex := "5fb397be34d23b0f"
	nextCursor := "1700000000000000000_00f067aa0ba902b7"
	endTime := int64(1700000001000000000)

	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		assert.Equal(t, "/api/spans", r.URL.Path)
		assert.Equal(t, "100", r.URL.Query().Get("limit"))
		assert.Equal(t, "application/json", r.Header.Get("Accept"))

		resp := spansResponse{
			Spans: []spanDTO{
				{
					TraceID:       traceIDHex,
					SpanID:        spanIDHex,
					ParentSpanID:  &parentSpanIDHex,
					Name:          "agent_execution_step",
					Kind:          "INTERNAL",
					StartTime:     1700000000000000000,
					EndTime:       &endTime,
					Status:        "OK",
					StatusMessage: "Completed successfully",
					Resource: map[string]any{
						"service.name": "customer-service-agent",
					},
					Attributes: map[string]any{
						"gen_ai.request.model": "gpt-4o",
						"gen_ai.system":        "openai",
						"agentloupe.run_id":    "run-12345",
						"call_count":           15,
						"confidence":           0.95,
						"is_active":            true,
					},
					Events: []eventDTO{
						{
							Name:      "first_token",
							Timestamp: 1700000000450000000,
							Attributes: map[string]any{
								"ttft_ms": 450,
							},
						},
					},
				},
			},
			NextCursor: &nextCursor,
			HasMore:    false,
		}

		w.Header().Set("Content-Type", "application/json")
		_ = json.NewEncoder(w).Encode(resp)
	}))
	defer server.Close()

	cfg := &Config{
		Endpoint:     server.URL + "/api/spans",
		PollInterval: 100 * time.Millisecond,
		BatchSize:    100,
		Timeout:      2 * time.Second,
	}

	sink := new(consumertest.TracesSink)
	rec, err := newAgentLoupeReceiver(cfg, zap.NewNop(), sink)
	require.NoError(t, err)

	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()

	hasMore, err := rec.fetchAndConsume(ctx)
	require.NoError(t, err)
	assert.False(t, hasMore)

	tracesList := sink.AllTraces()
	require.Len(t, tracesList, 1)
	traces := tracesList[0]
	assert.Equal(t, 1, traces.SpanCount())

	rs := traces.ResourceSpans().At(0)
	svcName, exists := rs.Resource().Attributes().Get("service.name")
	require.True(t, exists)
	assert.Equal(t, "customer-service-agent", svcName.Str())

	span := rs.ScopeSpans().At(0).Spans().At(0)
	assert.Equal(t, traceIDHex, span.TraceID().String())
	assert.Equal(t, spanIDHex, span.SpanID().String())
	assert.Equal(t, parentSpanIDHex, span.ParentSpanID().String())
	assert.Equal(t, "agent_execution_step", span.Name())
	assert.Equal(t, ptrace.SpanKindInternal, span.Kind())
	assert.Equal(t, pcommon.Timestamp(1700000000000000000), span.StartTimestamp())
	assert.Equal(t, pcommon.Timestamp(1700000001000000000), span.EndTimestamp())
	assert.Equal(t, ptrace.StatusCodeOk, span.Status().Code())
	assert.Equal(t, "Completed successfully", span.Status().Message())

	// Validate attributes
	modelVal, ok := span.Attributes().Get("gen_ai.request.model")
	require.True(t, ok)
	assert.Equal(t, "gpt-4o", modelVal.Str())

	countVal, ok := span.Attributes().Get("call_count")
	require.True(t, ok)
	assert.Equal(t, int64(15), countVal.Int())

	confVal, ok := span.Attributes().Get("confidence")
	require.True(t, ok)
	assert.InDelta(t, 0.95, confVal.Double(), 0.0001)

	actVal, ok := span.Attributes().Get("is_active")
	require.True(t, ok)
	assert.True(t, actVal.Bool())

	// Validate events
	require.Equal(t, 1, span.Events().Len())
	event := span.Events().At(0)
	assert.Equal(t, "first_token", event.Name())
	assert.Equal(t, pcommon.Timestamp(1700000000450000000), event.Timestamp())
	ttftVal, ok := event.Attributes().Get("ttft_ms")
	require.True(t, ok)
	assert.Equal(t, int64(450), ttftVal.Int())

	// Validate cursor advanced
	assert.Equal(t, nextCursor, rec.cursor)
}

func TestReceiver_CursorAdvancementAndPagination(t *testing.T) {
	var requestedCursors []string
	var mu sync.Mutex

	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		cursor := r.URL.Query().Get("since_cursor")
		mu.Lock()
		requestedCursors = append(requestedCursors, cursor)
		mu.Unlock()

		w.Header().Set("Content-Type", "application/json")
		switch cursor {
		case "":
			c1 := "page_1_cursor"
			_ = json.NewEncoder(w).Encode(spansResponse{
				Spans: []spanDTO{
					{TraceID: "0102030405060708090a0b0c0d0e0f10", SpanID: "0102030405060708", Name: "span_1", StartTime: 100},
					{TraceID: "0102030405060708090a0b0c0d0e0f10", SpanID: "0102030405060709", Name: "span_2", StartTime: 200},
				},
				NextCursor: &c1,
				HasMore:    true,
			})
		case "page_1_cursor":
			c2 := "page_2_cursor"
			_ = json.NewEncoder(w).Encode(spansResponse{
				Spans: []spanDTO{
					{TraceID: "0102030405060708090a0b0c0d0e0f10", SpanID: "010203040506070a", Name: "span_3", StartTime: 300},
				},
				NextCursor: &c2,
				HasMore:    false,
			})
		case "page_2_cursor":
			_ = json.NewEncoder(w).Encode(spansResponse{
				Spans:      []spanDTO{},
				NextCursor: nil,
				HasMore:    false,
			})
		default:
			http.Error(w, "unknown cursor", http.StatusBadRequest)
		}
	}))
	defer server.Close()

	cfg := &Config{
		Endpoint:     server.URL + "/api/spans",
		PollInterval: 20 * time.Millisecond,
		BatchSize:    2,
		Timeout:      2 * time.Second,
	}

	sink := new(consumertest.TracesSink)
	rec, err := newAgentLoupeReceiver(cfg, zap.NewNop(), sink)
	require.NoError(t, err)

	ctx := context.Background()
	err = rec.Start(ctx, componenttest.NewNopHost())
	require.NoError(t, err)

	// Wait for the receiver to poll and drain all pages
	require.Eventually(t, func() bool {
		return sink.SpanCount() == 3
	}, 2*time.Second, 10*time.Millisecond)

	err = rec.Shutdown(ctx)
	require.NoError(t, err)

	mu.Lock()
	defer mu.Unlock()
	require.True(t, len(requestedCursors) >= 2)
	assert.Equal(t, "", requestedCursors[0])
	assert.Equal(t, "page_1_cursor", requestedCursors[1])
	assert.Equal(t, "page_2_cursor", rec.cursor)
}

func TestReceiver_DuplicatePreventionAcrossPollCycles(t *testing.T) {
	var pollCycle int64
	var requestedCursors []string
	var mu sync.Mutex

	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		cursor := r.URL.Query().Get("since_cursor")
		mu.Lock()
		requestedCursors = append(requestedCursors, cursor)
		mu.Unlock()

		currentCycle := atomic.AddInt64(&pollCycle, 1)

		w.Header().Set("Content-Type", "application/json")
		if currentCycle == 1 {
			c1 := "cursor_cycle_1"
			_ = json.NewEncoder(w).Encode(spansResponse{
				Spans: []spanDTO{
					{TraceID: "0102030405060708090a0b0c0d0e0f10", SpanID: "0102030405060708", Name: "batch1_span", StartTime: 100},
				},
				NextCursor: &c1,
				HasMore:    false,
			})
			return
		}

		if currentCycle == 2 {
			// Second cycle: no new spans, cursor must match previous
			assert.Equal(t, "cursor_cycle_1", cursor)
			_ = json.NewEncoder(w).Encode(spansResponse{
				Spans:      []spanDTO{},
				NextCursor: nil,
				HasMore:    false,
			})
			return
		}

		// Third cycle: new span arrives, verify cursor was preserved
		assert.Equal(t, "cursor_cycle_1", cursor)
		c2 := "cursor_cycle_3"
		_ = json.NewEncoder(w).Encode(spansResponse{
			Spans: []spanDTO{
				{TraceID: "0102030405060708090a0b0c0d0e0f10", SpanID: "0102030405060709", Name: "batch2_span", StartTime: 200},
			},
			NextCursor: &c2,
			HasMore:    false,
		})
	}))
	defer server.Close()

	cfg := &Config{
		Endpoint:     server.URL + "/api/spans",
		PollInterval: 25 * time.Millisecond,
		BatchSize:    10,
		Timeout:      2 * time.Second,
	}

	sink := new(consumertest.TracesSink)
	rec, err := newAgentLoupeReceiver(cfg, zap.NewNop(), sink)
	require.NoError(t, err)

	ctx := context.Background()
	err = rec.Start(ctx, componenttest.NewNopHost())
	require.NoError(t, err)

	require.Eventually(t, func() bool {
		return sink.SpanCount() == 2
	}, 2*time.Second, 10*time.Millisecond)

	err = rec.Shutdown(ctx)
	require.NoError(t, err)

	// Verify only 2 spans received in total (zero duplicates across 3+ poll cycles)
	assert.Equal(t, 2, sink.SpanCount())
	assert.Equal(t, "cursor_cycle_3", rec.cursor)
}

func TestReceiver_FileBasedCursorPersistence(t *testing.T) {
	tmpDir := t.TempDir()
	cursorFile := filepath.Join(tmpDir, "checkpoints", "agentloupe.cursor")

	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		cursor := r.URL.Query().Get("since_cursor")
		w.Header().Set("Content-Type", "application/json")

		if cursor == "" {
			c := "persisted_cursor_v1"
			_ = json.NewEncoder(w).Encode(spansResponse{
				Spans: []spanDTO{
					{TraceID: "0102030405060708090a0b0c0d0e0f10", SpanID: "0102030405060708", Name: "first_span", StartTime: 100},
				},
				NextCursor: &c,
				HasMore:    false,
			})
			return
		}

		if cursor == "persisted_cursor_v1" {
			c := "persisted_cursor_v2"
			_ = json.NewEncoder(w).Encode(spansResponse{
				Spans: []spanDTO{
					{TraceID: "0102030405060708090a0b0c0d0e0f10", SpanID: "0102030405060709", Name: "second_span", StartTime: 200},
				},
				NextCursor: &c,
				HasMore:    false,
			})
			return
		}

		_ = json.NewEncoder(w).Encode(spansResponse{Spans: []spanDTO{}, NextCursor: nil, HasMore: false})
	}))
	defer server.Close()

	cfg := &Config{
		Endpoint:     server.URL + "/api/spans",
		PollInterval: 20 * time.Millisecond,
		BatchSize:    10,
		CursorFile:   cursorFile,
		Timeout:      2 * time.Second,
	}

	sink1 := new(consumertest.TracesSink)
	rec1, err := newAgentLoupeReceiver(cfg, zap.NewNop(), sink1)
	require.NoError(t, err)

	ctx := context.Background()
	err = rec1.Start(ctx, componenttest.NewNopHost())
	require.NoError(t, err)

	require.Eventually(t, func() bool {
		return sink1.SpanCount() == 1
	}, 2*time.Second, 10*time.Millisecond)

	err = rec1.Shutdown(ctx)
	require.NoError(t, err)

	// Verify cursor was written to disk
	data, err := os.ReadFile(cursorFile)
	require.NoError(t, err)
	assert.Equal(t, "persisted_cursor_v1", string(data))

	// Start a NEW receiver instance to simulate Collector process restart
	sink2 := new(consumertest.TracesSink)
	rec2, err := newAgentLoupeReceiver(cfg, zap.NewNop(), sink2)
	require.NoError(t, err)

	err = rec2.Start(ctx, componenttest.NewNopHost())
	require.NoError(t, err)

	// Verify rec2 loaded initial cursor from file
	assert.Equal(t, "persisted_cursor_v1", rec2.cursor)

	// Verify it fetches only spans since the saved cursor
	require.Eventually(t, func() bool {
		return sink2.SpanCount() == 1
	}, 2*time.Second, 10*time.Millisecond)

	err = rec2.Shutdown(ctx)
	require.NoError(t, err)

	data2, err := os.ReadFile(cursorFile)
	require.NoError(t, err)
	assert.Equal(t, "persisted_cursor_v2", string(data2))
}

func TestReceiver_ErrorAndDowntimeTolerance(t *testing.T) {
	var statusCode int64 = http.StatusInternalServerError

	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		code := int(atomic.LoadInt64(&statusCode))
		if code == http.StatusOK {
			c := "cursor_healthy"
			_ = json.NewEncoder(w).Encode(spansResponse{
				Spans: []spanDTO{
					{TraceID: "0102030405060708090a0b0c0d0e0f10", SpanID: "0102030405060708", Name: "healthy_span", StartTime: 100},
				},
				NextCursor: &c,
				HasMore:    false,
			})
			return
		}
		http.Error(w, "server error", code)
	}))
	defer server.Close()

	cfg := &Config{
		Endpoint:     server.URL + "/api/spans",
		PollInterval: 20 * time.Millisecond,
		BatchSize:    10,
		Timeout:      2 * time.Second,
	}

	sink := new(consumertest.TracesSink)
	rec, err := newAgentLoupeReceiver(cfg, zap.NewNop(), sink)
	require.NoError(t, err)

	ctx := context.Background()
	err = rec.Start(ctx, componenttest.NewNopHost())
	require.NoError(t, err)

	// Let it run through multiple failing cycles (500)
	time.Sleep(80 * time.Millisecond)
	assert.Equal(t, 0, sink.SpanCount())

	// Change to 503
	atomic.StoreInt64(&statusCode, http.StatusServiceUnavailable)
	time.Sleep(60 * time.Millisecond)
	assert.Equal(t, 0, sink.SpanCount())

	// Server recovers: return 200 OK
	atomic.StoreInt64(&statusCode, http.StatusOK)
	require.Eventually(t, func() bool {
		return sink.SpanCount() == 1
	}, 2*time.Second, 10*time.Millisecond)

	err = rec.Shutdown(ctx)
	require.NoError(t, err)
}

func TestReceiver_UnreachableServer(t *testing.T) {
	// Point to an unreachable port
	cfg := &Config{
		Endpoint:     "http://127.0.0.1:65530/api/spans",
		PollInterval: 20 * time.Millisecond,
		BatchSize:    10,
		Timeout:      100 * time.Millisecond,
	}

	sink := new(consumertest.TracesSink)
	rec, err := newAgentLoupeReceiver(cfg, zap.NewNop(), sink)
	require.NoError(t, err)

	ctx := context.Background()
	err = rec.Start(ctx, componenttest.NewNopHost())
	require.NoError(t, err)

	// Should not panic or crash
	time.Sleep(80 * time.Millisecond)
	assert.Equal(t, 0, sink.SpanCount())

	err = rec.Shutdown(ctx)
	require.NoError(t, err)
}

func TestReceiver_ConsumerErrorHandling(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		c := "cursor_should_not_advance"
		w.Header().Set("Content-Type", "application/json")
		_ = json.NewEncoder(w).Encode(spansResponse{
			Spans: []spanDTO{
				{TraceID: "0102030405060708090a0b0c0d0e0f10", SpanID: "0102030405060708", Name: "rejected_span", StartTime: 100},
			},
			NextCursor: &c,
			HasMore:    false,
		})
	}))
	defer server.Close()

	cfg := &Config{
		Endpoint:     server.URL + "/api/spans",
		PollInterval: 20 * time.Millisecond,
		BatchSize:    10,
		Timeout:      2 * time.Second,
	}

	// Consumer that returns an error
	errConsumer := consumertest.NewErr(errors.New("downstream pipeline pipeline overflow"))
	rec, err := newAgentLoupeReceiver(cfg, zap.NewNop(), errConsumer)
	require.NoError(t, err)

	ctx := context.Background()
	_, err = rec.fetchAndConsume(ctx)
	require.Error(t, err)
	assert.Contains(t, err.Error(), "downstream pipeline pipeline overflow")

	// Verify cursor was NOT advanced because consumer rejected the batch
	assert.Equal(t, "", rec.cursor)
}

func TestReceiver_AuthHeader(t *testing.T) {
	var authHeader string
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		authHeader = r.Header.Get("Authorization")
		w.Header().Set("Content-Type", "application/json")
		_ = json.NewEncoder(w).Encode(spansResponse{Spans: []spanDTO{}})
	}))
	defer server.Close()

	cfg := &Config{
		Endpoint:     server.URL + "/api/spans",
		PollInterval: 20 * time.Millisecond,
		BatchSize:    10,
		APIKey:       "secret_token_xyz",
		Timeout:      2 * time.Second,
	}

	sink := new(consumertest.TracesSink)
	rec, err := newAgentLoupeReceiver(cfg, zap.NewNop(), sink)
	require.NoError(t, err)

	_, err = rec.fetchAndConsume(context.Background())
	require.NoError(t, err)
	assert.Equal(t, "Bearer secret_token_xyz", authHeader)
}
