package agentloupereceiver

import (
	"context"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"net/url"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"sync"
	"time"

	"go.opentelemetry.io/collector/component"
	"go.opentelemetry.io/collector/consumer"
	"go.opentelemetry.io/collector/pdata/pcommon"
	"go.opentelemetry.io/collector/pdata/ptrace"
	"go.uber.org/zap"
)

type agentLoupeReceiver struct {
	cfg          *Config
	logger       *zap.Logger
	nextConsumer consumer.Traces
	httpClient   *http.Client
	cursor       string
	cursorMu     sync.Mutex
	cancelFn     context.CancelFunc
	wg           sync.WaitGroup
}

func newAgentLoupeReceiver(
	cfg *Config,
	logger *zap.Logger,
	nextConsumer consumer.Traces,
) (*agentLoupeReceiver, error) {
	if nextConsumer == nil {
		return nil, errors.New("nil nextConsumer")
	}
	return &agentLoupeReceiver{
		cfg:          cfg,
		logger:       logger,
		nextConsumer: nextConsumer,
		httpClient: &http.Client{
			Timeout: cfg.Timeout,
		},
	}, nil
}

func (r *agentLoupeReceiver) Start(_ context.Context, _ component.Host) error {
	r.cursorMu.Lock()
	if r.cfg.CursorFile != "" {
		if data, err := os.ReadFile(r.cfg.CursorFile); err == nil {
			r.cursor = strings.TrimSpace(string(data))
			r.logger.Info("Loaded checkpoint cursor from file",
				zap.String("file", r.cfg.CursorFile),
				zap.String("cursor", r.cursor),
			)
		}
	}
	r.cursorMu.Unlock()

	bgCtx, cancel := context.WithCancel(context.Background())
	r.cancelFn = cancel

	r.wg.Add(1)
	go r.startPolling(bgCtx)
	return nil
}

func (r *agentLoupeReceiver) Shutdown(_ context.Context) error {
	if r.cancelFn != nil {
		r.cancelFn()
	}
	r.wg.Wait()
	return nil
}

func (r *agentLoupeReceiver) startPolling(ctx context.Context) {
	defer r.wg.Done()

	// Initial poll immediately
	r.pollCycle(ctx)

	ticker := time.NewTicker(r.cfg.PollInterval)
	defer ticker.Stop()

	for {
		select {
		case <-ctx.Done():
			return
		case <-ticker.C:
			r.pollCycle(ctx)
		}
	}
}

func (r *agentLoupeReceiver) pollCycle(ctx context.Context) {
	for {
		if ctx.Err() != nil {
			return
		}
		hasMore, err := r.fetchAndConsume(ctx)
		if err != nil {
			// Error logged in fetchAndConsume; back off until next poll cycle
			return
		}
		if !hasMore {
			return
		}
	}
}

func (r *agentLoupeReceiver) fetchAndConsume(ctx context.Context) (bool, error) {
	r.cursorMu.Lock()
	currentCursor := r.cursor
	r.cursorMu.Unlock()

	u, err := url.Parse(r.cfg.Endpoint)
	if err != nil {
		r.logger.Error("Failed to parse endpoint URL", zap.Error(err), zap.String("endpoint", r.cfg.Endpoint))
		return false, err
	}

	q := u.Query()
	q.Set("limit", strconv.Itoa(r.cfg.BatchSize))
	if currentCursor != "" {
		q.Set("since_cursor", currentCursor)
	}
	u.RawQuery = q.Encode()

	req, err := http.NewRequestWithContext(ctx, http.MethodGet, u.String(), nil)
	if err != nil {
		r.logger.Error("Failed to construct HTTP request", zap.Error(err))
		return false, err
	}

	req.Header.Set("Accept", "application/json")
	if r.cfg.APIKey != "" {
		req.Header.Set("Authorization", "Bearer "+r.cfg.APIKey)
	}

	resp, err := r.httpClient.Do(req)
	if err != nil {
		r.logger.Warn("Failed to fetch spans from AgentLoupe server",
			zap.Error(err),
			zap.String("endpoint", u.String()),
		)
		return false, nil // Graceful downtime handling: do not return fatal error
	}
	defer resp.Body.Close()

	if resp.StatusCode != http.StatusOK {
		r.logger.Warn("AgentLoupe server returned non-200 status code",
			zap.Int("status_code", resp.StatusCode),
			zap.String("endpoint", u.String()),
		)
		return false, nil // Graceful downtime handling
	}

	var payload spansResponse
	decoder := json.NewDecoder(resp.Body)
	decoder.UseNumber()
	if err := decoder.Decode(&payload); err != nil {
		r.logger.Warn("Failed to decode spans response from AgentLoupe server",
			zap.Error(err),
		)
		return false, nil
	}

	if len(payload.Spans) == 0 {
		r.logger.Debug("No new spans received from AgentLoupe server", zap.String("cursor", currentCursor))
		return false, nil
	}

	traces := convertToTraces(payload.Spans, r.logger)
	if err := r.nextConsumer.ConsumeTraces(ctx, traces); err != nil {
		r.logger.Error("Next consumer failed to accept traces",
			zap.Error(err),
			zap.Int("span_count", len(payload.Spans)),
		)
		return false, err // Do not advance cursor if consumer rejected the batch
	}

	// Update cursor on success
	if payload.NextCursor != nil && *payload.NextCursor != "" {
		newCursor := *payload.NextCursor
		r.cursorMu.Lock()
		r.cursor = newCursor
		r.cursorMu.Unlock()

		if r.cfg.CursorFile != "" {
			if err := r.saveCursorToFile(newCursor); err != nil {
				r.logger.Warn("Failed to save cursor to file",
					zap.Error(err),
					zap.String("file", r.cfg.CursorFile),
				)
			}
		}
	}

	r.logger.Debug("Successfully consumed spans from AgentLoupe",
		zap.Int("span_count", len(payload.Spans)),
		zap.Bool("has_more", payload.HasMore),
	)

	return payload.HasMore, nil
}

func (r *agentLoupeReceiver) saveCursorToFile(cursor string) error {
	dir := filepath.Dir(r.cfg.CursorFile)
	if dir != "" && dir != "." {
		if err := os.MkdirAll(dir, 0755); err != nil {
			return err
		}
	}
	return os.WriteFile(r.cfg.CursorFile, []byte(cursor), 0644)
}

type spansResponse struct {
	Spans      []spanDTO `json:"spans"`
	NextCursor *string   `json:"next_cursor"`
	HasMore    bool      `json:"has_more"`
}

type spanDTO struct {
	TraceID       string         `json:"trace_id"`
	SpanID        string         `json:"span_id"`
	ParentSpanID  *string        `json:"parent_span_id"`
	Name          string         `json:"name"`
	Kind          string         `json:"kind"`
	StartTime     int64          `json:"start_time"`
	EndTime       *int64         `json:"end_time"`
	Status        string         `json:"status"`
	StatusMessage string         `json:"status_message"`
	Attributes    map[string]any `json:"attributes"`
	Resource      map[string]any `json:"resource"`
	Events        []eventDTO     `json:"events"`
}

type eventDTO struct {
	Name       string         `json:"name"`
	Timestamp  int64          `json:"timestamp"`
	Attributes map[string]any `json:"attributes"`
}

func convertToTraces(spans []spanDTO, logger *zap.Logger) ptrace.Traces {
	traces := ptrace.NewTraces()

	for _, s := range spans {
		rs := traces.ResourceSpans().AppendEmpty()
		if len(s.Resource) > 0 {
			populateMap(rs.Resource().Attributes(), s.Resource)
		}

		ss := rs.ScopeSpans().AppendEmpty()
		span := ss.Spans().AppendEmpty()

		span.SetTraceID(decodeTraceID(s.TraceID))
		span.SetSpanID(decodeSpanID(s.SpanID))
		if s.ParentSpanID != nil && *s.ParentSpanID != "" {
			span.SetParentSpanID(decodeSpanID(*s.ParentSpanID))
		}

		span.SetName(s.Name)
		span.SetKind(mapSpanKind(s.Kind))
		span.SetStartTimestamp(pcommon.Timestamp(s.StartTime))
		if s.EndTime != nil && *s.EndTime > 0 {
			span.SetEndTimestamp(pcommon.Timestamp(*s.EndTime))
		}

		span.Status().SetCode(mapStatusCode(s.Status))
		if s.StatusMessage != "" {
			span.Status().SetMessage(s.StatusMessage)
		}

		if len(s.Attributes) > 0 {
			populateMap(span.Attributes(), s.Attributes)
		}

		for _, e := range s.Events {
			ev := span.Events().AppendEmpty()
			ev.SetName(e.Name)
			ev.SetTimestamp(pcommon.Timestamp(e.Timestamp))
			if len(e.Attributes) > 0 {
				populateMap(ev.Attributes(), e.Attributes)
			}
		}
	}

	return traces
}

func decodeTraceID(id string) pcommon.TraceID {
	clean := strings.TrimSpace(id)
	if b, err := hex.DecodeString(clean); err == nil && len(b) == 16 {
		var tid [16]byte
		copy(tid[:], b)
		return pcommon.TraceID(tid)
	}
	var tid [16]byte
	copy(tid[:], []byte(clean))
	return pcommon.TraceID(tid)
}

func decodeSpanID(id string) pcommon.SpanID {
	clean := strings.TrimSpace(id)
	if b, err := hex.DecodeString(clean); err == nil && len(b) == 8 {
		var sid [8]byte
		copy(sid[:], b)
		return pcommon.SpanID(sid)
	}
	var sid [8]byte
	copy(sid[:], []byte(clean))
	return pcommon.SpanID(sid)
}

func mapSpanKind(kindStr string) ptrace.SpanKind {
	switch strings.ToUpper(strings.TrimSpace(kindStr)) {
	case "INTERNAL":
		return ptrace.SpanKindInternal
	case "SERVER":
		return ptrace.SpanKindServer
	case "CLIENT":
		return ptrace.SpanKindClient
	case "PRODUCER":
		return ptrace.SpanKindProducer
	case "CONSUMER":
		return ptrace.SpanKindConsumer
	default:
		return ptrace.SpanKindUnspecified
	}
}

func mapStatusCode(statusStr string) ptrace.StatusCode {
	switch strings.ToUpper(strings.TrimSpace(statusStr)) {
	case "OK":
		return ptrace.StatusCodeOk
	case "ERROR":
		return ptrace.StatusCodeError
	default:
		return ptrace.StatusCodeUnset
	}
}

func populateMap(target pcommon.Map, source map[string]any) {
	for k, v := range source {
		setValue(target, k, v)
	}
}

func setValue(target pcommon.Map, k string, val any) {
	if val == nil {
		target.PutEmpty(k)
		return
	}
	switch v := val.(type) {
	case string:
		target.PutStr(k, v)
	case bool:
		target.PutBool(k, v)
	case int:
		target.PutInt(k, int64(v))
	case int64:
		target.PutInt(k, v)
	case int32:
		target.PutInt(k, int64(v))
	case float64:
		target.PutDouble(k, v)
	case json.Number:
		if i, err := v.Int64(); err == nil {
			target.PutInt(k, i)
		} else if f, err := v.Float64(); err == nil {
			target.PutDouble(k, f)
		} else {
			target.PutStr(k, v.String())
		}
	case []any:
		slice := target.PutEmptySlice(k)
		for _, item := range v {
			appendSliceVal(slice, item)
		}
	case map[string]any:
		subMap := target.PutEmptyMap(k)
		populateMap(subMap, v)
	default:
		target.PutStr(k, fmt.Sprintf("%v", v))
	}
}

func appendSliceVal(slice pcommon.Slice, val any) {
	if val == nil {
		slice.AppendEmpty()
		return
	}
	elem := slice.AppendEmpty()
	switch v := val.(type) {
	case string:
		elem.SetStr(v)
	case bool:
		elem.SetBool(v)
	case int:
		elem.SetInt(int64(v))
	case int64:
		elem.SetInt(v)
	case float64:
		elem.SetDouble(v)
	case json.Number:
		if i, err := v.Int64(); err == nil {
			elem.SetInt(i)
		} else if f, err := v.Float64(); err == nil {
			elem.SetDouble(f)
		} else {
			elem.SetStr(v.String())
		}
	default:
		elem.SetStr(fmt.Sprintf("%v", v))
	}
}
