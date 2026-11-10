package agentloupeexporter

import (
	"bytes"
	"context"
	"fmt"
	"io"
	"net/http"
	"strings"

	"go.opentelemetry.io/collector/pdata/ptrace"
	"go.uber.org/zap"
)

// agentloupeExporter forwards OTel traces to AgentLoupe's /v1/traces HTTP endpoint.
type agentloupeExporter struct {
	cfg            *Config
	logger         *zap.Logger
	client         *http.Client
	jsonMarshaler  ptrace.JSONMarshaler
	protoMarshaler ptrace.ProtoMarshaler
}

func newAgentLoupeExporter(cfg *Config, logger *zap.Logger) (*agentloupeExporter, error) {
	if err := cfg.Validate(); err != nil {
		return nil, err
	}

	client := &http.Client{
		Timeout: cfg.Timeout,
	}

	return &agentloupeExporter{
		cfg:            cfg,
		logger:         logger,
		client:         client,
		jsonMarshaler:  ptrace.JSONMarshaler{},
		protoMarshaler: ptrace.ProtoMarshaler{},
	}, nil
}

// pushTraces marshals and sends ptrace.Traces to AgentLoupe.
// Implements the Good Citizen Guarantee: if DropOnFailure is true and an export fails,
// it logs a warning and returns nil rather than backpressuring the upstream pipeline.
func (e *agentloupeExporter) pushTraces(ctx context.Context, td ptrace.Traces) error {
	spanCount := td.SpanCount()
	if spanCount == 0 {
		return nil
	}

	enc := strings.ToLower(strings.TrimSpace(e.cfg.Encoding))
	var body []byte
	var contentType string
	var err error

	if enc == "protobuf" || enc == "proto" {
		contentType = "application/x-protobuf"
		body, err = e.protoMarshaler.MarshalTraces(td)
	} else {
		contentType = "application/json"
		body, err = e.jsonMarshaler.MarshalTraces(td)
	}

	if err != nil {
		e.logger.Error("Failed to marshal traces for AgentLoupe", zap.Error(err), zap.Int("spans", spanCount))
		if e.cfg.DropOnFailure {
			e.logger.Warn("Dropping unmarshaled trace batch per drop_on_failure policy", zap.Int("spans", spanCount))
			return nil
		}
		return fmt.Errorf("failed to marshal traces: %w", err)
	}

	req, err := http.NewRequestWithContext(ctx, http.MethodPost, e.cfg.Endpoint, bytes.NewReader(body))
	if err != nil {
		e.logger.Error("Failed to create HTTP request for AgentLoupe", zap.Error(err))
		if e.cfg.DropOnFailure {
			e.logger.Warn("Dropping trace batch per drop_on_failure policy due to request creation error", zap.Int("spans", spanCount))
			return nil
		}
		return fmt.Errorf("failed to create http request: %w", err)
	}

	req.Header.Set("Content-Type", contentType)
	req.Header.Set("User-Agent", "agentloupe-collector-exporter/0.9.1")
	for k, v := range e.cfg.Headers {
		req.Header.Set(k, v)
	}

	resp, err := e.client.Do(req)
	if err != nil {
		if e.cfg.DropOnFailure {
			e.logger.Warn("Failed to export traces to AgentLoupe; dropping batch per drop_on_failure policy (server may be offline)",
				zap.Error(err),
				zap.String("endpoint", e.cfg.Endpoint),
				zap.Int("spans", spanCount),
			)
			return nil
		}
		return fmt.Errorf("failed to send traces to %s: %w", e.cfg.Endpoint, err)
	}
	defer resp.Body.Close()

	if resp.StatusCode < 200 || resp.StatusCode >= 300 {
		respBody, _ := io.ReadAll(io.LimitReader(resp.Body, 4096))
		if e.cfg.DropOnFailure {
			e.logger.Warn("AgentLoupe ingestion endpoint rejected traces; dropping batch per drop_on_failure policy",
				zap.Int("status_code", resp.StatusCode),
				zap.String("response", string(respBody)),
				zap.String("endpoint", e.cfg.Endpoint),
				zap.Int("spans", spanCount),
			)
			return nil
		}
		return fmt.Errorf("agentloupe endpoint %s returned HTTP %d: %s", e.cfg.Endpoint, resp.StatusCode, string(respBody))
	}

	_, _ = io.Copy(io.Discard, io.LimitReader(resp.Body, 64*1024))

	e.logger.Debug("Successfully exported traces to AgentLoupe",
		zap.Int("spans", spanCount),
		zap.String("endpoint", e.cfg.Endpoint),
	)
	return nil
}

func (e *agentloupeExporter) shutdown(context.Context) error {
	if e.client != nil {
		e.client.CloseIdleConnections()
	}
	return nil
}
