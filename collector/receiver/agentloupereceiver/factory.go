package agentloupereceiver

import (
	"context"

	"go.opentelemetry.io/collector/component"
	"go.opentelemetry.io/collector/consumer"
	"go.opentelemetry.io/collector/receiver"
)

const (
	// TypeStr is the component type string for AgentLoupe receiver.
	TypeStr = "agentloupe"

	stability = component.StabilityLevelBeta
)

var (
	// Type is the component type for AgentLoupe receiver.
	Type = component.MustNewType(TypeStr)
)

// NewFactory creates a Factory for the AgentLoupe trace receiver.
func NewFactory() receiver.Factory {
	return receiver.NewFactory(
		Type,
		createDefaultConfig,
		receiver.WithTraces(createTracesReceiver, stability),
	)
}

func createDefaultConfig() component.Config {
	return &Config{
		Endpoint:     DefaultEndpoint,
		PollInterval: DefaultPollInterval,
		BatchSize:    DefaultBatchSize,
		Timeout:      DefaultTimeout,
	}
}

func createTracesReceiver(
	_ context.Context,
	set receiver.Settings,
	cfg component.Config,
	nextConsumer consumer.Traces,
) (receiver.Traces, error) {
	rCfg := cfg.(*Config)
	return newAgentLoupeReceiver(rCfg, set.Logger, nextConsumer)
}
