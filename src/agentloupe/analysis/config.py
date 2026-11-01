"""Threshold configuration for anomaly detection in AgentLoupe.

Supports runtime configuration and environment variable overrides for statistical
spikes and runaway loops.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import os
from typing import Any

ENV_SPIKE_Z_THRESHOLD = "AGENTLOUPE_ANOMALY_Z_THRESHOLD"
ENV_LOOP_WARNING_THRESHOLD = "AGENTLOUPE_LOOP_WARNING_THRESHOLD"
ENV_LOOP_CRITICAL_THRESHOLD = "AGENTLOUPE_LOOP_CRITICAL_THRESHOLD"

DEFAULT_SPIKE_Z_THRESHOLD: float = 3.0
DEFAULT_LOOP_WARNING_THRESHOLD: int = 10
DEFAULT_LOOP_CRITICAL_THRESHOLD: int = 15


@dataclass
class AnomalyConfig:
    """Threshold configuration for anomaly detection.

    Attributes:
        spike_z_threshold: Z-score cutoff (number of standard deviations above mean)
            to trigger a statistical spike flag (default: 3.0).
        loop_warning_threshold: Number of node visits within a single run to trigger
            a warning runaway loop flag (default: 10).
        loop_critical_threshold: Number of node visits within a single run to trigger
            a critical runaway loop flag (default: 15).
    """

    spike_z_threshold: float = DEFAULT_SPIKE_Z_THRESHOLD
    loop_warning_threshold: int = DEFAULT_LOOP_WARNING_THRESHOLD
    loop_critical_threshold: int = DEFAULT_LOOP_CRITICAL_THRESHOLD

    def to_dict(self) -> dict[str, Any]:
        """Convert configuration to dictionary."""
        return asdict(self)


def get_anomaly_config() -> AnomalyConfig:
    """Resolve the active AnomalyConfig, incorporating environment variable overrides."""
    z_val = DEFAULT_SPIKE_Z_THRESHOLD
    env_z = os.environ.get(ENV_SPIKE_Z_THRESHOLD)
    if env_z is not None:
        try:
            z_val = float(env_z.strip())
        except (ValueError, TypeError):
            pass

    warn_val = DEFAULT_LOOP_WARNING_THRESHOLD
    env_warn = os.environ.get(ENV_LOOP_WARNING_THRESHOLD)
    if env_warn is not None:
        try:
            warn_val = int(env_warn.strip())
        except (ValueError, TypeError):
            pass

    crit_val = DEFAULT_LOOP_CRITICAL_THRESHOLD
    env_crit = os.environ.get(ENV_LOOP_CRITICAL_THRESHOLD)
    if env_crit is not None:
        try:
            crit_val = int(env_crit.strip())
        except (ValueError, TypeError):
            pass

    return AnomalyConfig(
        spike_z_threshold=z_val,
        loop_warning_threshold=warn_val,
        loop_critical_threshold=crit_val,
    )
