package agentloupeexporter

import (
	"errors"
	"fmt"
	"net/url"
	"strings"
	"time"

	"go.opentelemetry.io/collector/confmap"
)

const (
	// DefaultEndpoint is the default AgentLoupe OTLP/HTTP ingestion URL.
	DefaultEndpoint = "http://localhost:8000/v1/traces"

	// DefaultTimeout is the default HTTP export timeout.
	DefaultTimeout = 5 * time.Second

	// DefaultQueueSize is the default queue size for the bounded in-memory buffer.
	DefaultQueueSize = 1000

	// MaxQueueSize is the maximum allowed queue size for the bounded in-memory buffer.
	MaxQueueSize = 50000

	// DefaultDropOnFailure is the default failure policy: drop failed batches and log
	// a warning rather than backpressuring upstream production pipelines.
	DefaultDropOnFailure = true

	// DefaultEncoding is the default wire format.
	DefaultEncoding = "json"
)

var _ confmap.Validator = (*Config)(nil)

// Config defines the configuration options for the AgentLoupe trace exporter.
type Config struct {
	// Endpoint is the target URL of the AgentLoupe local ingestion endpoint.
	// Defaults to "http://localhost:8000/v1/traces".
	Endpoint string `mapstructure:"endpoint"`

	// Timeout defines the maximum duration allowed for each HTTP export request.
	// Defaults to 5s.
	Timeout time.Duration `mapstructure:"timeout"`

	// QueueSize is the maximum number of requests allowed in the bounded memory queue.
	// Defaults to 1000.
	QueueSize int `mapstructure:"queue_size"`

	// DropOnFailure specifies whether to drop telemetry and log a warning when AgentLoupe
	// is unreachable or returns an error, rather than failing the pipeline.
	// Defaults to true (Good Citizen Guarantee).
	DropOnFailure bool `mapstructure:"drop_on_failure"`

	// Encoding specifies the serialization wire format: "json" or "protobuf" / "proto".
	// Defaults to "json".
	Encoding string `mapstructure:"encoding"`

	// Headers specifies optional HTTP headers to attach to each export request.
	Headers map[string]string `mapstructure:"headers"`
}

// Validate checks that the configuration values are valid.
func (cfg *Config) Validate() error {
	if strings.TrimSpace(cfg.Endpoint) == "" {
		return errors.New("endpoint cannot be empty")
	}
	u, err := url.Parse(cfg.Endpoint)
	if err != nil || (u.Scheme != "http" && u.Scheme != "https") {
		return fmt.Errorf("invalid endpoint URL %q: must be a valid http or https URL", cfg.Endpoint)
	}
	if u.Host == "" {
		return fmt.Errorf("invalid endpoint URL %q: host must not be empty", cfg.Endpoint)
	}
	if cfg.Timeout <= 0 {
		return errors.New("timeout must be greater than 0")
	}
	if cfg.QueueSize <= 0 {
		return errors.New("queue_size must be greater than 0")
	}
	if cfg.QueueSize > MaxQueueSize {
		cfg.QueueSize = MaxQueueSize
	}
	enc := strings.ToLower(strings.TrimSpace(cfg.Encoding))
	if enc != "" && enc != "json" && enc != "protobuf" && enc != "proto" {
		return fmt.Errorf("unsupported encoding %q: must be 'json' or 'protobuf'", cfg.Encoding)
	}
	return nil
}
