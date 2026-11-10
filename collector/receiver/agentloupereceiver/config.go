package agentloupereceiver

import (
	"errors"
	"fmt"
	"net/url"
	"strings"
	"time"

	"go.opentelemetry.io/collector/confmap"
)

const (
	// DefaultEndpoint is the default AgentLoupe API spans export URL.
	DefaultEndpoint = "http://localhost:8000/api/spans"

	// DefaultPollInterval is the default duration between polling cycles.
	DefaultPollInterval = 5 * time.Second

	// DefaultBatchSize is the default number of spans to request per poll request.
	DefaultBatchSize = 100

	// MaxBatchSize is the maximum allowed batch size per poll request to enforce resource limits.
	MaxBatchSize = 1000

	// DefaultTimeout is the default HTTP request timeout.
	DefaultTimeout = 5 * time.Second
)

var _ confmap.Validator = (*Config)(nil)

// Config defines configuration options for the AgentLoupe trace receiver.
type Config struct {
	// Endpoint is the target URL of the AgentLoupe /api/spans pagination endpoint.
	// Defaults to "http://localhost:8000/api/spans".
	Endpoint string `mapstructure:"endpoint"`

	// PollInterval defines the duration between consecutive polling cycles.
	// Defaults to 5s.
	PollInterval time.Duration `mapstructure:"poll_interval"`

	// BatchSize specifies the maximum number of spans to fetch in a single HTTP request.
	// Defaults to 100.
	BatchSize int `mapstructure:"batch_size"`

	// CursorFile is an optional path to a local file where the receiver persists
	// its export cursor across Collector process restarts.
	CursorFile string `mapstructure:"cursor_file"`

	// APIKey is an optional token attached to request headers (Authorization: Bearer <APIKey>).
	APIKey string `mapstructure:"api_key"`

	// Timeout defines the maximum duration allowed for each HTTP poll request.
	// Defaults to 5s.
	Timeout time.Duration `mapstructure:"timeout"`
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
	if cfg.PollInterval <= 0 {
		return errors.New("poll_interval must be greater than 0")
	}
	if cfg.BatchSize <= 0 {
		return errors.New("batch_size must be greater than 0")
	}
	if cfg.BatchSize > MaxBatchSize {
		cfg.BatchSize = MaxBatchSize
	}
	if cfg.Timeout <= 0 {
		return errors.New("timeout must be greater than 0")
	}
	return nil
}
