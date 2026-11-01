"""AgentLoupe statistical analysis and anomaly detection package."""

from agentloupe.analysis.baseline import (
    METRIC_COST_USD,
    METRIC_LATENCY_MS,
    METRIC_TOKEN_COUNT,
    MIN_BASELINE_SAMPLES,
    SUPPORTED_METRICS,
    BaselineResult,
    compute_variance_and_stddev,
    get_all_baselines,
    get_baseline,
    record_span_metrics,
    update_baseline,
    welford_update,
)

__all__ = [
    "BaselineResult",
    "METRIC_COST_USD",
    "METRIC_LATENCY_MS",
    "METRIC_TOKEN_COUNT",
    "MIN_BASELINE_SAMPLES",
    "SUPPORTED_METRICS",
    "compute_variance_and_stddev",
    "get_all_baselines",
    "get_baseline",
    "record_span_metrics",
    "update_baseline",
    "welford_update",
]
