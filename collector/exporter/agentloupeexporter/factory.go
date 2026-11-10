package agentloupeexporter

import (
	"context"

	"go.opentelemetry.io/collector/component"
	"go.opentelemetry.io/collector/config/configoptional"
	"go.opentelemetry.io/collector/consumer"
	"go.opentelemetry.io/collector/exporter"
	"go.opentelemetry.io/collector/exporter/exporterhelper"
)

const (
	// TypeStr is the component type string for AgentLoupe exporter.
	TypeStr = "agentloupe"

	stability = component.StabilityLevelBeta
)

var (
	// Type is the component type for AgentLoupe exporter.
	Type = component.MustNewType(TypeStr)
)

// NewFactory creates a Factory for the AgentLoupe trace exporter.
func NewFactory() exporter.Factory {
	return exporter.NewFactory(
		Type,
		createDefaultConfig,
		exporter.WithTraces(createTracesExporter, stability),
	)
}

func createDefaultConfig() component.Config {
	return &Config{
		Endpoint:      DefaultEndpoint,
		Timeout:       DefaultTimeout,
		QueueSize:     DefaultQueueSize,
		DropOnFailure: DefaultDropOnFailure,
		Encoding:      DefaultEncoding,
	}
}

func createTracesExporter(
	ctx context.Context,
	set exporter.Settings,
	cfg component.Config,
) (exporter.Traces, error) {
	oCfg := cfg.(*Config)
	exp, err := newAgentLoupeExporter(oCfg, set.Logger)
	if err != nil {
		return nil, err
	}

	queueCfg := exporterhelper.NewDefaultQueueConfig()
	queueCfg.QueueSize = int64(oCfg.QueueSize)
	queueCfg.BlockOnOverflow = false // Good citizen guarantee: do not backpressure upstream

	return exporterhelper.NewTraces(
		ctx,
		set,
		cfg,
		exp.pushTraces,
		exporterhelper.WithCapabilities(consumer.Capabilities{MutatesData: false}),
		exporterhelper.WithTimeout(exporterhelper.TimeoutConfig{Timeout: oCfg.Timeout}),
		exporterhelper.WithQueue(configoptional.Some(queueCfg)),
		exporterhelper.WithShutdown(exp.shutdown),
	)
}
