"""Unit tests for statistical baselining engine (Welford's algorithm).

Covers:
1. Synthetic sequence matching mathematical reference mean and sample stddev within 1e-6.
2. Minimum sample threshold (is_established=False for <5 samples, True for 5+).
3. Strict isolation per (node_id, metric).
4. Multi-metric tracking on single node (latency_ms, token_count, cost_usd).
5. Span metric extraction (scoped node identity, start/end timestamps, tokens, cost).
6. Automatic ingestion hook in SQLiteSpanExporter.
7. Automatic ingestion hook in save_span_rows.
8. Numerical stability of Welford's algorithm on large offset values.
"""

from __future__ import annotations

import math
from pathlib import Path
import sqlite3
import statistics
import time

import pytest
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor

from agentloupe.analysis.baseline import (
    METRIC_COST_USD,
    METRIC_LATENCY_MS,
    METRIC_TOKEN_COUNT,
    MIN_BASELINE_SAMPLES,
    BaselineResult,
    compute_variance_and_stddev,
    get_all_baselines,
    get_baseline,
    record_span_metrics,
    update_baseline,
    welford_update,
)
from agentloupe.otel.semconv import (
    AGENTLOUPE_NODE_NAME,
    AGENTLOUPE_SUBGRAPH,
    GEN_AI_USAGE_INPUT_TOKENS,
    GEN_AI_USAGE_OUTPUT_TOKENS,
    GEN_AI_USAGE_TOTAL_TOKENS,
)
from agentloupe.otel.sqlite_exporter import SQLiteSpanExporter
from agentloupe.server.app import save_span_rows
from agentloupe.storage.db import (
    NodeBaselineRecord,
    get_all_node_baselines,
    get_connection,
    get_node_baseline,
    init_db,
    upsert_node_baseline,
)


@pytest.fixture
def temp_db(tmp_path: Path) -> Path:
    """Provide a path to a fresh temporary SQLite database."""
    return tmp_path / "baseline_test.db"


def test_welford_synthetic_sequence_matches_math_reference(temp_db: Path) -> None:
    """Verify feeding synthetic sequence [100.0, 200.0, 300.0, 400.0, 500.0] matches math reference.

    Math reference:
        Mean = 300.0
        Sample variance (ddof=1) = 25000.0
        Sample stddev = sqrt(25000) ~ 158.11388300841898
    """
    sequence = [100.0, 200.0, 300.0, 400.0, 500.0]
    node = "test_worker"
    metric = METRIC_LATENCY_MS

    res: BaselineResult | None = None
    for val in sequence:
        res = update_baseline(node, metric, val, db_path=temp_db)

    assert res is not None
    assert res.node_id == node
    assert res.metric == metric
    assert res.sample_count == 5
    assert res.is_established is True

    # Compare against standard library statistics
    ref_mean = statistics.mean(sequence)
    ref_stddev = statistics.stdev(sequence)
    ref_variance = statistics.variance(sequence)

    assert math.isclose(res.mean, ref_mean, abs_tol=1e-6)
    assert math.isclose(res.variance, ref_variance, abs_tol=1e-6)
    assert math.isclose(res.stddev, ref_stddev, abs_tol=1e-6)
    assert math.isclose(res.mean, 300.0, abs_tol=1e-6)
    assert math.isclose(res.variance, 25000.0, abs_tol=1e-6)
    assert math.isclose(res.stddev, math.sqrt(25000.0), abs_tol=1e-6)

    # Re-reading via get_baseline yields identical numbers
    fetched = get_baseline(node, metric, db_path=temp_db)
    assert fetched.sample_count == 5
    assert math.isclose(fetched.mean, 300.0, abs_tol=1e-6)
    assert math.isclose(fetched.stddev, math.sqrt(25000.0), abs_tol=1e-6)
    assert fetched.is_established is True


def test_minimum_sample_threshold_is_established(temp_db: Path) -> None:
    """Verify is_established=False for count < 5, and is_established=True for count >= 5."""
    node = "gate_node"
    metric = METRIC_LATENCY_MS

    # Empty baseline before any samples
    unseen = get_baseline("non_existent", metric, db_path=temp_db)
    assert unseen.sample_count == 0
    assert unseen.mean == 0.0
    assert unseen.stddev == 0.0
    assert unseen.variance == 0.0
    assert unseen.is_established is False

    # Feed samples 1 through 4
    for i in range(1, MIN_BASELINE_SAMPLES):
        res = update_baseline(node, metric, 50.0 * i, db_path=temp_db)
        assert res.sample_count == i
        assert res.is_established is False
        assert get_baseline(node, metric, db_path=temp_db).is_established is False

    # Sample 5 crosses threshold
    res5 = update_baseline(node, metric, 250.0, db_path=temp_db)
    assert res5.sample_count == 5
    assert res5.is_established is True
    assert get_baseline(node, metric, db_path=temp_db).is_established is True

    # Sample 6 remains established
    res6 = update_baseline(node, metric, 300.0, db_path=temp_db)
    assert res6.sample_count == 6
    assert res6.is_established is True


def test_strict_isolation_per_node_and_metric(temp_db: Path) -> None:
    """Verify baseline stats are strictly isolated per (node_id, metric)."""
    # Node A latency
    update_baseline("node_a", METRIC_LATENCY_MS, 100.0, db_path=temp_db)
    update_baseline("node_a", METRIC_LATENCY_MS, 120.0, db_path=temp_db)

    # Node B latency
    update_baseline("node_b", METRIC_LATENCY_MS, 800.0, db_path=temp_db)

    # Node A tokens
    update_baseline("node_a", METRIC_TOKEN_COUNT, 2000.0, db_path=temp_db)

    base_a_lat = get_baseline("node_a", METRIC_LATENCY_MS, db_path=temp_db)
    base_b_lat = get_baseline("node_b", METRIC_LATENCY_MS, db_path=temp_db)
    base_a_tok = get_baseline("node_a", METRIC_TOKEN_COUNT, db_path=temp_db)
    base_b_tok = get_baseline("node_b", METRIC_TOKEN_COUNT, db_path=temp_db)

    assert base_a_lat.sample_count == 2
    assert math.isclose(base_a_lat.mean, 110.0, abs_tol=1e-6)

    assert base_b_lat.sample_count == 1
    assert math.isclose(base_b_lat.mean, 800.0, abs_tol=1e-6)

    assert base_a_tok.sample_count == 1
    assert math.isclose(base_a_tok.mean, 2000.0, abs_tol=1e-6)

    assert base_b_tok.sample_count == 0
    assert base_b_tok.mean == 0.0


def test_multi_metric_tracking_on_single_node(temp_db: Path) -> None:
    """Verify tracking latency_ms, token_count, and cost_usd simultaneously on one node."""
    node = "router_agent"

    latencies = [10.0, 20.0, 30.0, 40.0, 50.0]
    tokens = [100.0, 200.0, 300.0, 400.0, 500.0]
    costs = [0.001, 0.002, 0.003, 0.004, 0.005]

    for val in latencies:
        update_baseline(node, METRIC_LATENCY_MS, val, db_path=temp_db)

    for val in tokens:
        update_baseline(node, METRIC_TOKEN_COUNT, val, db_path=temp_db)

    for val in costs:
        update_baseline(node, METRIC_COST_USD, val, db_path=temp_db)

    lat_res = get_baseline(node, METRIC_LATENCY_MS, db_path=temp_db)
    tok_res = get_baseline(node, METRIC_TOKEN_COUNT, db_path=temp_db)
    cost_res = get_baseline(node, METRIC_COST_USD, db_path=temp_db)

    assert lat_res.sample_count == 5
    assert math.isclose(lat_res.mean, 30.0, abs_tol=1e-6)
    assert lat_res.is_established is True

    assert tok_res.sample_count == 5
    assert math.isclose(tok_res.mean, 300.0, abs_tol=1e-6)
    assert tok_res.is_established is True

    assert cost_res.sample_count == 5
    assert math.isclose(cost_res.mean, 0.003, abs_tol=1e-6)
    assert cost_res.is_established is True

    all_baselines = get_all_baselines(db_path=temp_db)
    assert len(all_baselines) == 3
    metrics = {b.metric for b in all_baselines}
    assert metrics == {METRIC_LATENCY_MS, METRIC_TOKEN_COUNT, METRIC_COST_USD}


def test_span_metric_extraction_scoped_node(temp_db: Path) -> None:
    """Verify record_span_metrics extracts scoped node identity and all metrics from span dict."""
    span_payload = {
        "name": "execute_query",
        "start_time": 1_000_000_000,
        "end_time": 1_150_000_000,  # 150 ms
        "attributes": {
            AGENTLOUPE_SUBGRAPH: "sql_subgraph",
            AGENTLOUPE_NODE_NAME: "db_runner",
            GEN_AI_USAGE_TOTAL_TOKENS: 450,
            "agentloupe.cost_usd": 0.0036,
        },
    }

    results = record_span_metrics(span_payload, db_path=temp_db)
    assert METRIC_LATENCY_MS in results
    assert METRIC_TOKEN_COUNT in results
    assert METRIC_COST_USD in results

    scoped_id = "sql_subgraph:db_runner"
    lat = get_baseline(scoped_id, METRIC_LATENCY_MS, db_path=temp_db)
    tok = get_baseline(scoped_id, METRIC_TOKEN_COUNT, db_path=temp_db)
    cost = get_baseline(scoped_id, METRIC_COST_USD, db_path=temp_db)

    assert lat.sample_count == 1
    assert math.isclose(lat.mean, 150.0, abs_tol=1e-6)

    assert tok.sample_count == 1
    assert math.isclose(tok.mean, 450.0, abs_tol=1e-6)

    assert cost.sample_count == 1
    assert math.isclose(cost.mean, 0.0036, abs_tol=1e-6)


def test_span_metric_extraction_token_sum_fallback(temp_db: Path) -> None:
    """Verify token_count falls back to summing input_tokens + output_tokens."""
    span = {
        "name": "chat_llm",
        "duration_ms": 220.0,
        "attributes": {
            GEN_AI_USAGE_INPUT_TOKENS: 300,
            GEN_AI_USAGE_OUTPUT_TOKENS: 125,
            "agentloupe.cost_usd": 0.0015,
        },
    }

    record_span_metrics(span, db_path=temp_db)
    tok_res = get_baseline("chat_llm", METRIC_TOKEN_COUNT, db_path=temp_db)
    assert tok_res.sample_count == 1
    assert math.isclose(tok_res.mean, 425.0, abs_tol=1e-6)


def test_sqlite_exporter_ingestion_hook(temp_db: Path) -> None:
    """Verify SQLiteSpanExporter automatically feeds completed spans into baseline stats."""
    exporter = SQLiteSpanExporter(db_path=temp_db)
    provider = TracerProvider(resource=Resource.create({"service.name": "test-service"}))
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    tracer = provider.get_tracer("agentloupe.test")

    # Generate 5 spans for worker_node
    for i in range(5):
        with tracer.start_as_current_span("worker_task") as span:
            span.set_attribute(AGENTLOUPE_NODE_NAME, "worker_node")
            span.set_attribute(GEN_AI_USAGE_TOTAL_TOKENS, 200 + i * 50)
            span.set_attribute("agentloupe.cost_usd", 0.001 * (i + 1))
            time.sleep(0.01)  # small positive latency

    exporter.shutdown()

    # Verify baseline stats were updated in SQLite
    lat_baseline = get_baseline("worker_node", METRIC_LATENCY_MS, db_path=temp_db)
    tok_baseline = get_baseline("worker_node", METRIC_TOKEN_COUNT, db_path=temp_db)
    cost_baseline = get_baseline("worker_node", METRIC_COST_USD, db_path=temp_db)

    assert lat_baseline.sample_count == 5
    assert lat_baseline.is_established is True
    assert lat_baseline.mean > 0.0

    assert tok_baseline.sample_count == 5
    assert tok_baseline.is_established is True
    assert math.isclose(tok_baseline.mean, 300.0, abs_tol=1e-6)

    assert cost_baseline.sample_count == 5
    assert cost_baseline.is_established is True
    assert math.isclose(cost_baseline.mean, 0.003, abs_tol=1e-6)


def test_save_span_rows_ingestion_hook(temp_db: Path) -> None:
    """Verify save_span_rows automatically updates baselines from raw span tuples."""
    init_db(temp_db)

    start_ns = 1_700_000_000_000_000_000
    end_ns = 1_700_000_000_200_000_000  # 200 ms
    attrs_json = '{"agentloupe.node.name": "parser", "gen_ai.usage.total_tokens": 150, "agentloupe.cost_usd": 0.0005}'

    span_row = (
        "0123456789abcdef0123456789abcdef",
        "0123456789abcdef",
        None,
        "parser_span",
        "INTERNAL",
        start_ns,
        end_ns,
        "OK",
        None,
        "{}",
        attrs_json,
    )

    save_span_rows(temp_db, [span_row], [])

    lat = get_baseline("parser", METRIC_LATENCY_MS, db_path=temp_db)
    tok = get_baseline("parser", METRIC_TOKEN_COUNT, db_path=temp_db)
    cost = get_baseline("parser", METRIC_COST_USD, db_path=temp_db)

    assert lat.sample_count == 1
    assert math.isclose(lat.mean, 200.0, abs_tol=1e-6)

    assert tok.sample_count == 1
    assert math.isclose(tok.mean, 150.0, abs_tol=1e-6)

    assert cost.sample_count == 1
    assert math.isclose(cost.mean, 0.0005, abs_tol=1e-6)


def test_welford_numerical_stability(temp_db: Path) -> None:
    """Verify Welford's algorithm maintains precision on large base offsets."""
    offset = 1_000_000_000.0
    sequence = [offset + 1.0, offset + 2.0, offset + 3.0, offset + 4.0, offset + 5.0]

    for val in sequence:
        update_baseline("stable_node", METRIC_LATENCY_MS, val, db_path=temp_db)

    res = get_baseline("stable_node", METRIC_LATENCY_MS, db_path=temp_db)
    assert res.sample_count == 5
    assert math.isclose(res.mean, offset + 3.0, abs_tol=1e-6)
    # Variance of [1, 2, 3, 4, 5] is 2.5, stddev is sqrt(2.5) ~ 1.58113883
    assert math.isclose(res.variance, 2.5, abs_tol=1e-6)
    assert math.isclose(res.stddev, math.sqrt(2.5), abs_tol=1e-6)


def test_db_helpers_direct(temp_db: Path) -> None:
    """Verify direct NodeBaselineRecord DB helpers in db.py."""
    rec = NodeBaselineRecord(
        node_id="db_node",
        metric="latency_ms",
        sample_count=3,
        running_mean=123.45,
        running_m2=678.90,
        updated_at=123456789,
    )
    upsert_node_baseline(rec, db_path=temp_db)

    fetched = get_node_baseline("db_node", "latency_ms", db_path=temp_db)
    assert fetched is not None
    assert fetched.node_id == "db_node"
    assert fetched.metric == "latency_ms"
    assert fetched.sample_count == 3
    assert math.isclose(fetched.running_mean, 123.45, abs_tol=1e-6)
    assert math.isclose(fetched.running_m2, 678.90, abs_tol=1e-6)
    assert fetched.updated_at == 123456789

    # Dictionary access
    assert fetched["node_id"] == "db_node"
    assert fetched.get("metric") == "latency_ms"

    all_recs = get_all_node_baselines(db_path=temp_db)
    assert len(all_recs) == 1
    assert all_recs[0].node_id == "db_node"
