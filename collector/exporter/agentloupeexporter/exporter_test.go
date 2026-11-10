package agentloupeexporter

import (
	"context"
	"io"
	"net/http"
	"net/http/httptest"
	"sync/atomic"
	"testing"
	"time"

	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
	"go.opentelemetry.io/collector/component"
	"go.opentelemetry.io/collector/exporter"
	"go.opentelemetry.io/collector/pdata/pcommon"
	"go.opentelemetry.io/collector/pdata/ptrace"
	noopmetric "go.opentelemetry.io/otel/metric/noop"
	nooptrace "go.opentelemetry.io/otel/trace/noop"
	"go.uber.org/zap"
)

func newTestSettings() exporter.Settings {
	return exporter.Settings{
		ID: component.MustNewID("agentloupe"),
		TelemetrySettings: component.TelemetrySettings{
			Logger:         zap.NewNop(),
			MeterProvider:  noopmetric.NewMeterProvider(),
			TracerProvider: nooptrace.NewTracerProvider(),
		},
	}
}

func createTestTraces(count int) ptrace.Traces {
	td := ptrace.NewTraces()
	rs := td.ResourceSpans().AppendEmpty()
	rs.Resource().Attributes().PutStr("service.name", "agentloupe-test-service")

	ss := rs.ScopeSpans().AppendEmpty()
	ss.Scope().SetName("agentloupe.test")
	ss.Scope().SetVersion("1.0.0")

	for i := 0; i < count; i++ {
		span := ss.Spans().AppendEmpty()
		span.SetName("llm_call")
		span.SetKind(ptrace.SpanKindInternal)
		span.SetStartTimestamp(pcommon.NewTimestampFromTime(time.Now().Add(-100 * time.Millisecond)))
		span.SetEndTimestamp(pcommon.NewTimestampFromTime(time.Now()))
		span.Attributes().PutStr("gen_ai.system", "openai")
		span.Attributes().PutStr("gen_ai.request.model", "gpt-4o")
		span.Attributes().PutInt("gen_ai.usage.input_tokens", 42)
		span.Attributes().PutInt("gen_ai.usage.output_tokens", 108)

		event := span.Events().AppendEmpty()
		event.SetName("gen_ai.content.first_chunk")
		event.SetTimestamp(pcommon.NewTimestampFromTime(time.Now().Add(-50 * time.Millisecond)))
		event.Attributes().PutStr("token", "Hello")
	}

	return td
}

func TestConfig_Validate(t *testing.T) {
	tests := []struct {
		name        string
		cfg         *Config
		expectedErr string
	}{
		{
			name: "valid default config",
			cfg: &Config{
				Endpoint:      DefaultEndpoint,
				Timeout:       DefaultTimeout,
				QueueSize:     DefaultQueueSize,
				DropOnFailure: DefaultDropOnFailure,
				Encoding:      DefaultEncoding,
			},
			expectedErr: "",
		},
		{
			name: "valid custom config with headers and protobuf",
			cfg: &Config{
				Endpoint:      "https://loupe.internal.net:8443/v1/traces",
				Timeout:       10 * time.Second,
				QueueSize:     5000,
				DropOnFailure: false,
				Encoding:      "protobuf",
				Headers:       map[string]string{"X-Custom": "test"},
			},
			expectedErr: "",
		},
		{
			name: "empty endpoint",
			cfg: &Config{
				Endpoint:  "",
				Timeout:   DefaultTimeout,
				QueueSize: DefaultQueueSize,
			},
			expectedErr: "endpoint cannot be empty",
		},
		{
			name: "invalid endpoint scheme",
			cfg: &Config{
				Endpoint:  "ftp://localhost:8000/v1/traces",
				Timeout:   DefaultTimeout,
				QueueSize: DefaultQueueSize,
			},
			expectedErr: "must be a valid http or https URL",
		},
		{
			name: "empty endpoint host",
			cfg: &Config{
				Endpoint:  "http:///v1/traces",
				Timeout:   DefaultTimeout,
				QueueSize: DefaultQueueSize,
			},
			expectedErr: "host must not be empty",
		},
		{
			name: "zero timeout",
			cfg: &Config{
				Endpoint:  DefaultEndpoint,
				Timeout:   0,
				QueueSize: DefaultQueueSize,
			},
			expectedErr: "timeout must be greater than 0",
		},
		{
			name: "negative queue size",
			cfg: &Config{
				Endpoint:  DefaultEndpoint,
				Timeout:   DefaultTimeout,
				QueueSize: -1,
			},
			expectedErr: "queue_size must be greater than 0",
		},
		{
			name: "invalid encoding",
			cfg: &Config{
				Endpoint:  DefaultEndpoint,
				Timeout:   DefaultTimeout,
				QueueSize: DefaultQueueSize,
				Encoding:  "avro",
			},
			expectedErr: "unsupported encoding \"avro\"",
		},
	}

	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			err := tt.cfg.Validate()
			if tt.expectedErr == "" {
				assert.NoError(t, err)
			} else {
				require.Error(t, err)
				assert.Contains(t, err.Error(), tt.expectedErr)
			}
		})
	}
}

func TestFactory(t *testing.T) {
	factory := NewFactory()
	require.NotNil(t, factory)
	assert.Equal(t, component.MustNewType("agentloupe"), factory.Type())

	defaultCfg := factory.CreateDefaultConfig()
	require.NotNil(t, defaultCfg)
	cfg, ok := defaultCfg.(*Config)
	require.True(t, ok)
	assert.Equal(t, DefaultEndpoint, cfg.Endpoint)
	assert.Equal(t, DefaultTimeout, cfg.Timeout)
	assert.Equal(t, DefaultQueueSize, cfg.QueueSize)
	assert.True(t, cfg.DropOnFailure)
	assert.Equal(t, DefaultEncoding, cfg.Encoding)

	set := newTestSettings()

	tracesExp, err := factory.CreateTraces(context.Background(), set, cfg)
	require.NoError(t, err)
	require.NotNil(t, tracesExp)

	err = tracesExp.Start(context.Background(), nil)
	assert.NoError(t, err)

	err = tracesExp.Shutdown(context.Background())
	assert.NoError(t, err)
}

func TestExporter_SuccessfulForwarding_JSON(t *testing.T) {
	var receivedBody []byte
	var receivedContentType string
	var receivedUserAgent string
	var receivedCustomHeader string
	var requestCount int32

	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		atomic.AddInt32(&requestCount, 1)
		receivedContentType = r.Header.Get("Content-Type")
		receivedUserAgent = r.Header.Get("User-Agent")
		receivedCustomHeader = r.Header.Get("X-AgentLoupe-Test")

		var err error
		receivedBody, err = io.ReadAll(r.Body)
		if err != nil {
			w.WriteHeader(http.StatusInternalServerError)
			return
		}
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(http.StatusOK)
		_, _ = w.Write([]byte(`{}`))
	}))
	defer server.Close()

	cfg := &Config{
		Endpoint:      server.URL + "/v1/traces",
		Timeout:       2 * time.Second,
		QueueSize:     100,
		DropOnFailure: false,
		Encoding:      "json",
		Headers:       map[string]string{"X-AgentLoupe-Test": "unit-test-json"},
	}

	exp, err := newAgentLoupeExporter(cfg, zap.NewNop())
	require.NoError(t, err)
	defer func() { _ = exp.shutdown(context.Background()) }()

	td := createTestTraces(2)
	err = exp.pushTraces(context.Background(), td)
	require.NoError(t, err)

	assert.Equal(t, int32(1), atomic.LoadInt32(&requestCount))
	assert.Equal(t, "application/json", receivedContentType)
	assert.Equal(t, "agentloupe-collector-exporter/0.9.1", receivedUserAgent)
	assert.Equal(t, "unit-test-json", receivedCustomHeader)

	unmarshaler := ptrace.JSONUnmarshaler{}
	parsedTraces, err := unmarshaler.UnmarshalTraces(receivedBody)
	require.NoError(t, err)
	assert.Equal(t, 2, parsedTraces.SpanCount())

	rs := parsedTraces.ResourceSpans().At(0)
	svc, ok := rs.Resource().Attributes().Get("service.name")
	require.True(t, ok)
	assert.Equal(t, "agentloupe-test-service", svc.AsString())

	span := rs.ScopeSpans().At(0).Spans().At(0)
	assert.Equal(t, "llm_call", span.Name())
	model, ok := span.Attributes().Get("gen_ai.request.model")
	require.True(t, ok)
	assert.Equal(t, "gpt-4o", model.AsString())
}

func TestExporter_SuccessfulForwarding_Protobuf(t *testing.T) {
	var receivedBody []byte
	var receivedContentType string
	var requestCount int32

	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		atomic.AddInt32(&requestCount, 1)
		receivedContentType = r.Header.Get("Content-Type")

		var err error
		receivedBody, err = io.ReadAll(r.Body)
		if err != nil {
			w.WriteHeader(http.StatusInternalServerError)
			return
		}
		w.Header().Set("Content-Type", "application/x-protobuf")
		w.WriteHeader(http.StatusOK)
	}))
	defer server.Close()

	cfg := &Config{
		Endpoint:      server.URL + "/v1/traces",
		Timeout:       2 * time.Second,
		QueueSize:     100,
		DropOnFailure: false,
		Encoding:      "protobuf",
	}

	exp, err := newAgentLoupeExporter(cfg, zap.NewNop())
	require.NoError(t, err)
	defer func() { _ = exp.shutdown(context.Background()) }()

	td := createTestTraces(1)
	err = exp.pushTraces(context.Background(), td)
	require.NoError(t, err)

	assert.Equal(t, int32(1), atomic.LoadInt32(&requestCount))
	assert.Equal(t, "application/x-protobuf", receivedContentType)

	unmarshaler := ptrace.ProtoUnmarshaler{}
	parsedTraces, err := unmarshaler.UnmarshalTraces(receivedBody)
	require.NoError(t, err)
	assert.Equal(t, 1, parsedTraces.SpanCount())
	assert.Equal(t, "llm_call", parsedTraces.ResourceSpans().At(0).ScopeSpans().At(0).Spans().At(0).Name())
}

func TestExporter_DropOnFailure_Server500(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusInternalServerError)
		_, _ = w.Write([]byte(`{"error":"database locked"}`))
	}))
	defer server.Close()

	td := createTestTraces(1)

	// 1. DropOnFailure = true (default / Good Citizen Guarantee): should NOT return error
	cfgDrop := &Config{
		Endpoint:      server.URL + "/v1/traces",
		Timeout:       2 * time.Second,
		QueueSize:     100,
		DropOnFailure: true,
		Encoding:      "json",
	}
	expDrop, err := newAgentLoupeExporter(cfgDrop, zap.NewNop())
	require.NoError(t, err)
	err = expDrop.pushTraces(context.Background(), td)
	assert.NoError(t, err, "expected pushTraces to drop and return nil when DropOnFailure is true")

	// 2. DropOnFailure = false: should propagate error
	cfgFail := &Config{
		Endpoint:      server.URL + "/v1/traces",
		Timeout:       2 * time.Second,
		QueueSize:     100,
		DropOnFailure: false,
		Encoding:      "json",
	}
	expFail, err := newAgentLoupeExporter(cfgFail, zap.NewNop())
	require.NoError(t, err)
	err = expFail.pushTraces(context.Background(), td)
	require.Error(t, err)
	assert.Contains(t, err.Error(), "500")
	assert.Contains(t, err.Error(), "database locked")
}

func TestExporter_DropOnFailure_Server400(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusBadRequest)
		_, _ = w.Write([]byte(`{"detail":"malformed payload"}`))
	}))
	defer server.Close()

	td := createTestTraces(1)

	// DropOnFailure = true: returns nil
	cfgDrop := &Config{
		Endpoint:      server.URL + "/v1/traces",
		Timeout:       2 * time.Second,
		QueueSize:     100,
		DropOnFailure: true,
	}
	expDrop, err := newAgentLoupeExporter(cfgDrop, zap.NewNop())
	require.NoError(t, err)
	assert.NoError(t, expDrop.pushTraces(context.Background(), td))

	// DropOnFailure = false: returns error
	cfgFail := &Config{
		Endpoint:      server.URL + "/v1/traces",
		Timeout:       2 * time.Second,
		QueueSize:     100,
		DropOnFailure: false,
	}
	expFail, err := newAgentLoupeExporter(cfgFail, zap.NewNop())
	require.NoError(t, err)
	err = expFail.pushTraces(context.Background(), td)
	require.Error(t, err)
	assert.Contains(t, err.Error(), "400")
}

func TestExporter_DropOnFailure_ServerUnreachable(t *testing.T) {
	td := createTestTraces(1)
	unreachableEndpoint := "http://127.0.0.1:54321/v1/traces"

	// DropOnFailure = true: returns nil
	cfgDrop := &Config{
		Endpoint:      unreachableEndpoint,
		Timeout:       500 * time.Millisecond,
		QueueSize:     100,
		DropOnFailure: true,
	}
	expDrop, err := newAgentLoupeExporter(cfgDrop, zap.NewNop())
	require.NoError(t, err)
	err = expDrop.pushTraces(context.Background(), td)
	assert.NoError(t, err)

	// DropOnFailure = false: returns error
	cfgFail := &Config{
		Endpoint:      unreachableEndpoint,
		Timeout:       500 * time.Millisecond,
		QueueSize:     100,
		DropOnFailure: false,
	}
	expFail, err := newAgentLoupeExporter(cfgFail, zap.NewNop())
	require.NoError(t, err)
	err = expFail.pushTraces(context.Background(), td)
	require.Error(t, err)
}

func TestExporter_DropOnFailure_Timeout(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		time.Sleep(150 * time.Millisecond)
		w.WriteHeader(http.StatusOK)
	}))
	defer server.Close()

	td := createTestTraces(1)

	// DropOnFailure = true: returns nil
	cfgDrop := &Config{
		Endpoint:      server.URL + "/v1/traces",
		Timeout:       20 * time.Millisecond,
		QueueSize:     100,
		DropOnFailure: true,
	}
	expDrop, err := newAgentLoupeExporter(cfgDrop, zap.NewNop())
	require.NoError(t, err)
	err = expDrop.pushTraces(context.Background(), td)
	assert.NoError(t, err)

	// DropOnFailure = false: returns deadline / timeout error
	cfgFail := &Config{
		Endpoint:      server.URL + "/v1/traces",
		Timeout:       20 * time.Millisecond,
		QueueSize:     100,
		DropOnFailure: false,
	}
	expFail, err := newAgentLoupeExporter(cfgFail, zap.NewNop())
	require.NoError(t, err)
	err = expFail.pushTraces(context.Background(), td)
	require.Error(t, err)
}

func TestExporter_EmptyBatch(t *testing.T) {
	cfg := &Config{
		Endpoint:      "http://127.0.0.1:54321/v1/traces", // Unreachable, but should not be called
		Timeout:       1 * time.Second,
		QueueSize:     100,
		DropOnFailure: false,
	}
	exp, err := newAgentLoupeExporter(cfg, zap.NewNop())
	require.NoError(t, err)

	emptyTraces := ptrace.NewTraces()
	err = exp.pushTraces(context.Background(), emptyTraces)
	assert.NoError(t, err)
}
