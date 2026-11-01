"""Baseline statistics engine using Welford's Online Algorithm.

Tracks rolling mean, standard deviation, and sample counts for latency, tokens,
and cost per node in constant O(1) space and time.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import logging
import math
from pathlib import Path
import sqlite3
import time
from typing import Any, Mapping

from agentloupe.storage.db import (
    NodeBaselineRecord,
    get_all_node_baselines,
    get_connection,
    get_node_baseline,
    init_db,
    upsert_node_baseline,
)

logger = logging.getLogger(__name__)

# Minimum sample count threshold before a baseline is marked as established
MIN_BASELINE_SAMPLES: int = 5

# Supported metric types
METRIC_LATENCY_MS: str = "latency_ms"
METRIC_TOKEN_COUNT: str = "token_count"
METRIC_COST_USD: str = "cost_usd"
SUPPORTED_METRICS: set[str] = {
    METRIC_LATENCY_MS,
    METRIC_TOKEN_COUNT,
    METRIC_COST_USD,
}


def welford_update(
    count: int,
    mean: float,
    m2: float,
    value: float,
) -> tuple[int, float, float]:
    """Perform one online Welford update step in O(1) time and constant space.

    Formula:
        n <- n + 1
        delta <- x - mean
        mean <- mean + delta / n
        delta2 <- x - mean
        M2 <- M2 + delta * delta2
    """
    count += 1
    delta = value - mean
    mean += delta / count
    delta2 = value - mean
    m2 += delta * delta2
    return count, mean, m2


def compute_variance_and_stddev(count: int, m2: float) -> tuple[float, float]:
    """Compute sample variance (ddof=1) and sample standard deviation from M2.

    Returns (0.0, 0.0) when count < 2.
    """
    if count < 2:
        return 0.0, 0.0
    variance = max(0.0, m2 / (count - 1))
    return variance, math.sqrt(variance)


@dataclass
class BaselineResult:
    """Computed baseline statistics for a specific (node_id, metric) pair."""

    node_id: str
    metric: str
    sample_count: int
    mean: float
    stddev: float
    variance: float
    is_established: bool

    def __getitem__(self, item: str) -> Any:
        if hasattr(self, item):
            return getattr(self, item)
        raise KeyError(item)

    def get(self, item: str, default: Any = None) -> Any:
        try:
            return self[item]
        except KeyError:
            return default


def update_baseline(
    node_id: str,
    metric: str,
    value: float,
    db_path: str | Path | sqlite3.Connection | None = None,
) -> BaselineResult:
    """Update running baseline statistics for a (node_id, metric) pair using Welford's algorithm."""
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
            SELECT sample_count, running_mean, running_m2
            FROM node_baseline_stats
            WHERE node_id = ? AND metric = ?
            LIMIT 1;
            """,
            (str(node_id), str(metric)),
        )
        row = cursor.fetchone()
        if row is not None:
            count = int(row["sample_count"])
            mean = float(row["running_mean"])
            m2 = float(row["running_m2"])
        else:
            count = 0
            mean = 0.0
            m2 = 0.0

        count, mean, m2 = welford_update(count, mean, m2, float(value))
        updated_at = int(time.time() * 1000)

        conn.execute(
            """
            INSERT OR REPLACE INTO node_baseline_stats (
                node_id, metric, sample_count, running_mean, running_m2, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?);
            """,
            (str(node_id), str(metric), count, mean, m2, updated_at),
        )
        if should_close:
            conn.commit()
    finally:
        if should_close:
            conn.close()

    variance, stddev = compute_variance_and_stddev(count, m2)
    is_established = count >= MIN_BASELINE_SAMPLES

    return BaselineResult(
        node_id=node_id,
        metric=metric,
        sample_count=count,
        mean=mean,
        stddev=stddev,
        variance=variance,
        is_established=is_established,
    )


def get_baseline(
    node_id: str,
    metric: str,
    db_path: str | Path | sqlite3.Connection | None = None,
) -> BaselineResult:
    """Retrieve baseline statistics for a (node_id, metric) pair.

    Returns default with sample_count=0, is_established=False if not yet recorded.
    """
    record = get_node_baseline(node_id, metric, db_path=db_path)
    if record is None:
        return BaselineResult(
            node_id=str(node_id),
            metric=str(metric),
            sample_count=0,
            mean=0.0,
            stddev=0.0,
            variance=0.0,
            is_established=False,
        )

    variance, stddev = compute_variance_and_stddev(record.sample_count, record.running_m2)
    return BaselineResult(
        node_id=record.node_id,
        metric=record.metric,
        sample_count=record.sample_count,
        mean=record.running_mean,
        stddev=stddev,
        variance=variance,
        is_established=record.sample_count >= MIN_BASELINE_SAMPLES,
    )


def get_all_baselines(
    db_path: str | Path | sqlite3.Connection | None = None,
) -> list[BaselineResult]:
    """Retrieve all stored node baselines."""
    records = get_all_node_baselines(db_path=db_path)
    results: list[BaselineResult] = []
    for r in records:
        variance, stddev = compute_variance_and_stddev(r.sample_count, r.running_m2)
        results.append(
            BaselineResult(
                node_id=r.node_id,
                metric=r.metric,
                sample_count=r.sample_count,
                mean=r.running_mean,
                stddev=stddev,
                variance=variance,
                is_established=r.sample_count >= MIN_BASELINE_SAMPLES,
            )
        )
    return results


def _extract_span_data(
    span: Any,
) -> tuple[str | None, float | None, float | None, float | None]:
    """Extract (node_id, latency_ms, token_count, cost_usd) from span object, dict, or row tuple.

    Returns:
        (node_id, latency_ms, token_count, cost_usd) where each can be None if not found/computable.
    """
    name: str | None = None
    attrs: dict[str, Any] = {}
    start_time: float | int | None = None
    end_time: float | int | None = None

    if isinstance(span, (tuple, list)) and len(span) >= 11:
        # DB span row tuple:
        # (trace_id, span_id, parent_span_id, name, kind, start_time, end_time, status, status_message, resource_json, attributes_json)
        name = str(span[3]) if span[3] is not None else None
        start_time = span[5]
        end_time = span[6]
        raw_attrs = span[10]
        if isinstance(raw_attrs, str) and raw_attrs.strip():
            try:
                attrs = json.loads(raw_attrs)
            except Exception:
                attrs = {}
        elif isinstance(raw_attrs, dict):
            attrs = raw_attrs
    elif isinstance(span, dict):
        name = span.get("name")
        start_time = span.get("start_time")
        end_time = span.get("end_time")
        raw_attrs = span.get("attributes")
        if isinstance(raw_attrs, dict):
            attrs = raw_attrs
        elif isinstance(raw_attrs, str) and raw_attrs.strip():
            try:
                attrs = json.loads(raw_attrs)
            except Exception:
                attrs = {}
        else:
            attrs = span
    else:
        # OpenTelemetry ReadableSpan or custom object
        name = getattr(span, "name", None)
        start_time = getattr(span, "start_time", None)
        end_time = getattr(span, "end_time", None)
        raw_attrs = getattr(span, "attributes", None)
        if isinstance(raw_attrs, Mapping):
            attrs = dict(raw_attrs)
        elif isinstance(raw_attrs, dict):
            attrs = raw_attrs
        else:
            attrs = {}

    # 1. Resolve Node Identity (scoped: subgraph:node or node_name)
    explicit_node_id = attrs.get("node_id") or attrs.get("agentloupe.node_id")
    if explicit_node_id:
        node_id = str(explicit_node_id)
    else:
        raw_node = (
            attrs.get("agentloupe.node.name")
            or attrs.get("node_name")
            or attrs.get("gen_ai.agent.name")
            or name
        )
        subgraph = attrs.get("agentloupe.subgraph") or attrs.get("subgraph")
        if subgraph and str(subgraph).strip() and raw_node:
            node_id = f"{subgraph}:{raw_node}"
        elif raw_node:
            node_id = str(raw_node)
        else:
            node_id = None

    # 2. Extract Latency (ms)
    latency_ms: float | None = None
    if "latency_ms" in attrs and attrs["latency_ms"] is not None:
        try:
            latency_ms = float(attrs["latency_ms"])
        except (ValueError, TypeError):
            pass
    elif "duration_ms" in attrs and attrs["duration_ms"] is not None:
        try:
            latency_ms = float(attrs["duration_ms"])
        except (ValueError, TypeError):
            pass
    elif start_time is not None and end_time is not None:
        try:
            s_val = float(start_time)
            e_val = float(end_time)
            if e_val >= s_val:
                diff = e_val - s_val
                if s_val > 1e14 or diff > 100_000 or (isinstance(start_time, int) and s_val >= 1e9):
                    # Nanoseconds (standard OTel span timestamps)
                    latency_ms = diff / 1_000_000.0
                elif s_val > 1e11:
                    # Milliseconds epoch
                    latency_ms = diff
                elif isinstance(start_time, float) and diff < 100.0:
                    # Float seconds (e.g. time.time() or time.monotonic())
                    latency_ms = diff * 1000.0
                else:
                    latency_ms = diff
        except (ValueError, TypeError):
            pass

    # 3. Extract Token Count
    token_count: float | None = None
    for tok_key in (
        "gen_ai.usage.total_tokens",
        "agentloupe.total_tokens",
        "total_tokens",
        "tokens",
    ):
        if tok_key in attrs and attrs[tok_key] is not None:
            try:
                token_count = float(attrs[tok_key])
                break
            except (ValueError, TypeError):
                pass

    if token_count is None:
        inp: float | None = None
        for in_key in (
            "gen_ai.usage.input_tokens",
            "gen_ai.aggregated_usage.input_tokens",
            "input_tokens",
            "prompt_tokens",
        ):
            if in_key in attrs and attrs[in_key] is not None:
                try:
                    inp = float(attrs[in_key])
                    break
                except (ValueError, TypeError):
                    pass

        out: float | None = None
        for out_key in (
            "gen_ai.usage.output_tokens",
            "gen_ai.aggregated_usage.output_tokens",
            "output_tokens",
            "completion_tokens",
            "agentloupe.output_tokens",
        ):
            if out_key in attrs and attrs[out_key] is not None:
                try:
                    out = float(attrs[out_key])
                    break
                except (ValueError, TypeError):
                    pass

        if inp is not None or out is not None:
            token_count = float((inp or 0.0) + (out or 0.0))

    # 4. Extract Cost (USD)
    cost_usd: float | None = None
    for cost_key in (
        "agentloupe.cost_usd",
        "gen_ai.usage.cost",
        "gen_ai.usage.cost_usd",
        "cost_usd",
        "cost",
        "gen_ai.cost",
    ):
        if cost_key in attrs and attrs[cost_key] is not None:
            try:
                cost_usd = float(attrs[cost_key])
                break
            except (ValueError, TypeError):
                pass

    return node_id, latency_ms, token_count, cost_usd


def record_span_metrics(
    span: Any,
    db_path: str | Path | sqlite3.Connection | None = None,
) -> dict[str, BaselineResult]:
    """Extract metrics from completed span and update running baselines.

    Extracts:
    - latency_ms: from start/end timestamps or duration attributes
    - token_count: from gen_ai.usage.total_tokens or prompt/completion sums
    - cost_usd: from cost attributes if present

    Returns a dict mapping metric name to the updated BaselineResult.
    """
    node_id, latency_ms, token_count, cost_usd = _extract_span_data(span)
    if not node_id:
        return {}

    results: dict[str, BaselineResult] = {}
    if latency_ms is not None and not math.isnan(latency_ms):
        results[METRIC_LATENCY_MS] = update_baseline(
            node_id, METRIC_LATENCY_MS, latency_ms, db_path=db_path
        )
    if token_count is not None and not math.isnan(token_count):
        results[METRIC_TOKEN_COUNT] = update_baseline(
            node_id, METRIC_TOKEN_COUNT, token_count, db_path=db_path
        )
    if cost_usd is not None and not math.isnan(cost_usd):
        results[METRIC_COST_USD] = update_baseline(
            node_id, METRIC_COST_USD, cost_usd, db_path=db_path
        )

    return results
