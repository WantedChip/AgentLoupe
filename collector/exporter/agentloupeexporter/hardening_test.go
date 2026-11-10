package agentloupeexporter

import (
	"context"
	"io"
	"net"
	"net/http"
	"net/http/httptest"
	"sync/atomic"
	"testing"
	"time"

	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
	"go.opentelemetry.io/collector/pdata/pcommon"
	"go.opentelemetry.io/collector/pdata/ptrace"
	"go.uber.org/zap"
)

// TestExporterHardening_MassiveSpanBatch verifies that oversized batches (>10,000 spans)
// are serialized and forwarded without memory exhaustion, stack overflow, or panic.
func TestExporterHardening_MassiveSpanBatch(t *testing.T) {
	const massiveCount = 12500
	var receivedSpans int64

	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		assert.Equal(t, "application/json", r.Header.Get("Content-Type"))
		unmarshaler := &ptrace.JSONUnmarshaler{}
		bodyBytes, err := ioReadAllLimit(r.Body, 64*1024*1024)
		assert.NoError(t, err)

		td, err := unmarshaler.UnmarshalTraces(bodyBytes)
		assert.NoError(t, err)
		atomic.AddInt64(&receivedSpans, int64(td.SpanCount()))

		w.WriteHeader(http.StatusOK)
		_, _ = w.Write([]byte(`{"status":"ok"}`))
	}))
	defer server.Close()

	cfg := &Config{
		Endpoint:      server.URL,
		Timeout:       10 * time.Second,
		QueueSize:     5000,
		DropOnFailure: true,
		Encoding:      "json",
	}

	exp, err := newAgentLoupeExporter(cfg, zap.NewNop())
	require.NoError(t, err)
	defer func() { _ = exp.shutdown(context.Background()) }()

	// Generate 12,500 spans
	td := ptrace.NewTraces()
	rs := td.ResourceSpans().AppendEmpty()
	rs.Resource().Attributes().PutStr("service.name", "massive-batch-service")
	ss := rs.ScopeSpans().AppendEmpty()

	now := time.Now()
	for i := 0; i < massiveCount; i++ {
		span := ss.Spans().AppendEmpty()
		span.SetName("massive_agent_node")
		span.SetKind(ptrace.SpanKindInternal)
		span.SetStartTimestamp(pcommon.NewTimestampFromTime(now))
		span.SetEndTimestamp(pcommon.NewTimestampFromTime(now.Add(5 * time.Millisecond)))
		span.Attributes().PutInt("step.index", int64(i))
		span.Attributes().PutStr("agent.status", "active")
	}

	ctx := context.Background()
	err = exp.pushTraces(ctx, td)
	require.NoError(t, err)
	assert.Equal(t, int64(massiveCount), atomic.LoadInt64(&receivedSpans))
}

// TestExporterHardening_ServerNetworkPartition verifies that sudden network drop / connection refused
// drops the batch cleanly per the Good Citizen Guarantee without throwing errors upstream.
func TestExporterHardening_ServerNetworkPartition(t *testing.T) {
	// Find an available port, bind briefly, and immediately close listener
	listener, err := net.Listen("tcp", "127.0.0.1:0")
	require.NoError(t, err)
	deadAddr := listener.Addr().String()
	require.NoError(t, listener.Close())

	cfg := &Config{
		Endpoint:      "http://" + deadAddr + "/v1/traces",
		Timeout:       200 * time.Millisecond,
		QueueSize:     1000,
		DropOnFailure: true, // Non-blocking guarantee
		Encoding:      "json",
	}

	exp, err := newAgentLoupeExporter(cfg, zap.NewNop())
	require.NoError(t, err)
	defer func() { _ = exp.shutdown(context.Background()) }()

	td := createTestTraces(50)
	ctx := context.Background()

	start := time.Now()
	err = exp.pushTraces(ctx, td)
	elapsed := time.Since(start)

	// Must return nil per DropOnFailure policy
	assert.NoError(t, err)
	assert.Less(t, elapsed, 1* time.Second, "network partition should abort quickly")

	// If DropOnFailure is false, the error must be returned
	cfgStrict := &Config{
		Endpoint:      "http://" + deadAddr + "/v1/traces",
		Timeout:       200 * time.Millisecond,
		QueueSize:     1000,
		DropOnFailure: false,
		Encoding:      "json",
	}
	expStrict, err := newAgentLoupeExporter(cfgStrict, zap.NewNop())
	require.NoError(t, err)
	errStrict := expStrict.pushTraces(ctx, td)
	assert.Error(t, errStrict)
}

// TestExporterHardening_HangingServerTimeout verifies that a server hanging past timeout
// aborts promptly and drops the batch rather than stalling the outer collector.
func TestExporterHardening_HangingServerTimeout(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		// Simulate hung backend thread
		time.Sleep(500 * time.Millisecond)
		w.WriteHeader(http.StatusOK)
	}))
	defer server.Close()

	cfg := &Config{
		Endpoint:      server.URL,
		Timeout:       50 * time.Millisecond, // Strict 50ms timeout
		QueueSize:     1000,
		DropOnFailure: true, // Good citizen guarantee
		Encoding:      "json",
	}

	exp, err := newAgentLoupeExporter(cfg, zap.NewNop())
	require.NoError(t, err)
	defer func() { _ = exp.shutdown(context.Background()) }()

	td := createTestTraces(20)
	ctx := context.Background()

	start := time.Now()
	err = exp.pushTraces(ctx, td)
	elapsed := time.Since(start)

	// Must return nil per DropOnFailure policy
	assert.NoError(t, err)
	assert.Less(t, elapsed, 300*time.Millisecond, "hanging server must abort at timeout without stalling collector")
}

// TestExporterHardening_NonBlockingErrorStatusCodes verifies that HTTP 429, 500, 502, 503
// are safely dropped without propagating errors when DropOnFailure is true.
func TestExporterHardening_NonBlockingErrorStatusCodes(t *testing.T) {
	statusCodes := []int{
		http.StatusTooManyRequests,     // 429 Rate Limit
		http.StatusInternalServerError, // 500 Server Error
		http.StatusBadGateway,          // 502 Bad Gateway
		http.StatusServiceUnavailable,  // 503 Service Unavailable
	}

	for _, code := range statusCodes {
		server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			w.WriteHeader(code)
			_, _ = w.Write([]byte(`{"error":"simulated failure"}`))
		}))

		cfg := &Config{
			Endpoint:      server.URL,
			Timeout:       1 * time.Second,
			QueueSize:     1000,
			DropOnFailure: true,
			Encoding:      "json",
		}

		exp, err := newAgentLoupeExporter(cfg, zap.NewNop())
		require.NoError(t, err)

		td := createTestTraces(5)
		err = exp.pushTraces(context.Background(), td)
		assert.NoError(t, err, "HTTP %d must be dropped cleanly without error when DropOnFailure=true", code)

		server.Close()
		_ = exp.shutdown(context.Background())
	}
}

func ioReadAllLimit(r io.Reader, maxBytes int64) ([]byte, error) {
	limited := io.LimitReader(r, maxBytes)
	return io.ReadAll(limited)
}
