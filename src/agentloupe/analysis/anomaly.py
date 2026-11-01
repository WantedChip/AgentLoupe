"""Anomaly detection engine for AgentLoupe.

Detects statistical spikes (latency, tokens, cost) using rolling baselines
and runaway loops using node visit counts.
"""

from __future__ import annotations

import json
import logging
import math
from pathlib import Path
import sqlite3
import time
from typing import Any
import uuid

from agentloupe.analysis.baseline import (
    METRIC_COST_USD,
    METRIC_LATENCY_MS,
    METRIC_TOKEN_COUNT,
    _extract_span_data,
    get_baseline,
)
from agentloupe.analysis.config import AnomalyConfig, get_anomaly_config
from agentloupe.otel.semconv import (
    AGENTLOUPE_NODE_NAME,
    AGENTLOUPE_RUN_ID,
    AGENTLOUPE_SUBGRAPH,
)
from agentloupe.storage.db import (
    AnomalyFlagRecord,
    get_connection,
    init_db,
    insert_anomaly_flag,
)

logger = logging.getLogger(__name__)

FLAG_SPIKE_LATENCY = "spike_latency"
FLAG_SPIKE_COST = "spike_cost"
FLAG_SPIKE_TOKENS = "spike_tokens"
FLAG_RUNAWAY_LOOP = "runaway_loop"

SEVERITY_INFO = "info"
SEVERITY_WARNING = "warning"
SEVERITY_CRITICAL = "critical"


def _normalize_metric_name(metric: str) -> tuple[str, str]:
    """Map arbitrary metric name variants to (canonical_metric, flag_type)."""
    m = metric.lower().strip()
    if m in ("latency_ms", "latency", "duration", "duration_ms"):
        return METRIC_LATENCY_MS, FLAG_SPIKE_LATENCY
    if m in ("cost_usd", "cost", "cost_dollars"):
        return METRIC_COST_USD, FLAG_SPIKE_COST
    if m in ("token_count", "tokens", "total_tokens"):
        return METRIC_TOKEN_COUNT, FLAG_SPIKE_TOKENS
    return m, f"spike_{m}"


def check_spike(
    node_id: str,
    metric: str,
    value: float,
    span_id: str | None = None,
    run_id: str | None = None,
    config: AnomalyConfig | None = None,
    db_path: str | Path | sqlite3.Connection | None = None,
) -> AnomalyFlagRecord | None:
    """Evaluate whether a metric value constitutes a statistical spike.

    Computes Z-score Z = (value - mean) / stddev against the established
    rolling baseline for (node_id, metric). Returns an AnomalyFlagRecord if
    Z >= k and the baseline is established (n >= 5, stddev > 0).
    """
    canonical_metric, flag_type = _normalize_metric_name(metric)
    baseline = get_baseline(node_id, canonical_metric, db_path=db_path)

    if not baseline.is_established or baseline.stddev <= 0.0:
        return None

    val_float = float(value)
    z = (val_float - baseline.mean) / baseline.stddev
    cfg = config or get_anomaly_config()

    if z < cfg.spike_z_threshold:
        return None

    # Determine severity based on how severe the deviation is
    severity = SEVERITY_CRITICAL if z >= (cfg.spike_z_threshold * 2.0) else SEVERITY_WARNING

    cutoff_val = round(baseline.mean + cfg.spike_z_threshold * baseline.stddev, 4)
    flag_id = f"flag_spike_{span_id or uuid.uuid4().hex}_{flag_type}"
    resolved_run_id = str(run_id or "unknown")

    detail = (
        f"Statistical {canonical_metric} spike on node '{node_id}': "
        f"value {val_float:.2f} is {z:.2f}σ above baseline mean {baseline.mean:.2f} "
        f"(stddev {baseline.stddev:.2f}, n={baseline.sample_count}, threshold {cfg.spike_z_threshold:.1f}σ)"
    )

    return AnomalyFlagRecord(
        id=flag_id,
        run_id=resolved_run_id,
        span_id=span_id,
        node_id=node_id,
        flag_type=flag_type,
        severity=severity,
        detail_text=detail,
        metric_value=val_float,
        threshold_value=cutoff_val,
        created_at=int(time.time() * 1000),
    )


def check_runaway_loop(
    run_id: str,
    node_id: str,
    visit_count: int,
    span_id: str | None = None,
    config: AnomalyConfig | None = None,
) -> AnomalyFlagRecord | None:
    """Evaluate whether a node visit count constitutes a runaway execution loop.

    Returns a warning flag for visits >= loop_warning_threshold (default 10)
    and a critical flag for visits >= loop_critical_threshold (default 15).
    """
    cfg = config or get_anomaly_config()
    count = int(visit_count)

    if count >= cfg.loop_critical_threshold:
        severity = SEVERITY_CRITICAL
        threshold = cfg.loop_critical_threshold
        detail = (
            f"Critical runaway loop detected on node '{node_id}': "
            f"executed {count} times in run '{run_id}' "
            f"(exceeds critical recursion threshold of {threshold})"
        )
    elif count >= cfg.loop_warning_threshold:
        severity = SEVERITY_WARNING
        threshold = cfg.loop_warning_threshold
        detail = (
            f"Potential runaway loop warning on node '{node_id}': "
            f"executed {count} times in run '{run_id}' "
            f"(exceeds warning threshold of {threshold})"
        )
    else:
        return None

    flag_id = (
        f"flag_loop_{run_id}_{node_id}"
        if not span_id
        else f"flag_loop_{run_id}_{node_id}_{span_id}"
    )

    return AnomalyFlagRecord(
        id=flag_id,
        run_id=str(run_id),
        span_id=span_id,
        node_id=node_id,
        flag_type=FLAG_RUNAWAY_LOOP,
        severity=severity,
        detail_text=detail,
        metric_value=float(count),
        threshold_value=float(threshold),
        created_at=int(time.time() * 1000),
    )


def evaluate_span_anomalies(
    span: Any,
    db_path: str | Path | sqlite3.Connection | None = None,
    config: AnomalyConfig | None = None,
) -> list[AnomalyFlagRecord]:
    """Extract metrics from completed span, evaluate against baselines, and persist triggered flags.

    Checks:
    - latency_ms: duration in milliseconds against node latency baseline
    - token_count: token totals against node token usage baseline
    - cost_usd: estimated cost against node cost baseline

    Returns list of triggered AnomalyFlagRecord instances.
    """
    node_id, latency_ms, token_count, cost_usd = _extract_span_data(span)
    if not node_id:
        return []

    # Extract span_id and run_id
    span_id: str | None = None
    run_id: str | None = None

    if isinstance(span, tuple):
        trace_id_str = str(span[0]) if len(span) > 0 and span[0] else None
        span_id = str(span[1]) if len(span) > 1 and span[1] else None
        attrs_json = span[10] if len(span) > 10 else "{}"
        try:
            attrs = json.loads(attrs_json) if isinstance(attrs_json, str) else attrs_json
        except Exception:
            attrs = {}
        run_id = str(attrs.get(AGENTLOUPE_RUN_ID) or trace_id_str or "unknown")
    elif isinstance(span, dict):
        span_id = span.get("span_id")
        run_id = str(span.get("run_id") or span.get("trace_id") or "unknown")
    elif hasattr(span, "context"):
        ctx = span.context
        if hasattr(ctx, "span_id") and ctx.span_id:
            span_id = f"{ctx.span_id:016x}"
        trace_id_str = f"{ctx.trace_id:032x}" if hasattr(ctx, "trace_id") and ctx.trace_id else None
        attrs = getattr(span, "attributes", None) or {}
        run_id = str(attrs.get(AGENTLOUPE_RUN_ID) or trace_id_str or "unknown")

    flags: list[AnomalyFlagRecord] = []
    candidates = [
        (METRIC_LATENCY_MS, latency_ms),
        (METRIC_TOKEN_COUNT, token_count),
        (METRIC_COST_USD, cost_usd),
    ]

    for m_name, m_val in candidates:
        if m_val is not None and not math.isnan(m_val):
            flag = check_spike(
                node_id=node_id,
                metric=m_name,
                value=m_val,
                span_id=span_id,
                run_id=run_id,
                config=config,
                db_path=db_path,
            )
            if flag is not None:
                insert_anomaly_flag(flag, db_path=db_path)
                flags.append(flag)

    return flags


def evaluate_run_anomalies(
    run_id: str,
    db_path: str | Path | sqlite3.Connection | None = None,
    config: AnomalyConfig | None = None,
) -> list[AnomalyFlagRecord]:
    """Count visits per node for a run, evaluate runaway loops, and persist triggered flags."""
    should_close = False
    if isinstance(db_path, sqlite3.Connection):
        conn = db_path
    else:
        init_db(db_path)
        conn = get_connection(db_path)
        should_close = True

    try:
        cursor = conn.execute(
            """
            SELECT name, attributes_json
            FROM spans
            WHERE run_id = ?
            """,
            (str(run_id),),
        )
        rows = cursor.fetchall()
        node_counts: dict[str, int] = {}
        for row in rows:
            attrs_json = row["attributes_json"]
            attrs = {}
            if attrs_json:
                try:
                    attrs = json.loads(attrs_json)
                except Exception:
                    pass
            node_name = (
                attrs.get(AGENTLOUPE_NODE_NAME)
                or attrs.get("gen_ai.agent.name")
                or row["name"]
            )
            subgraph = attrs.get(AGENTLOUPE_SUBGRAPH)
            if subgraph and node_name:
                scoped_node_id = f"{subgraph}:{node_name}"
            else:
                scoped_node_id = str(node_name or row["name"])

            node_counts[scoped_node_id] = node_counts.get(scoped_node_id, 0) + 1

        flags: list[AnomalyFlagRecord] = []
        for node_id, count in node_counts.items():
            flag = check_runaway_loop(
                run_id=run_id,
                node_id=node_id,
                visit_count=count,
                config=config,
            )
            if flag is not None:
                insert_anomaly_flag(flag, db_path=conn)
                flags.append(flag)

        return flags
    finally:
        if should_close:
            conn.close()
