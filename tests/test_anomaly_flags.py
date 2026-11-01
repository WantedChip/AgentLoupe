"""Unit tests for AgentLoupe anomaly detection engine (sub-phase v0.4.3).

Covers:
1. Statistical spike detection on latency, cost, and tokens with Z >= 3.0 against established baseline (n >= 5).
2. Runaway loop detection (warning at 10 visits, critical at 15 visits).
3. Normal runs within baseline produce zero flags.
4. Querying anomaly flags by run_id and flag_type.
5. Modifying AnomalyConfig changes detection thresholds dynamically without code changes.
6. Automatic persistence during span ingestion (both SQLiteSpanExporter and save_span_rows).
7. FastAPI endpoints: GET /api/runs/{run_id}/anomalies and GET /api/anomalies/config.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import sqlite3
import time

from fastapi.testclient import TestClient
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
import pytest

from agentloupe.analysis.anomaly import (
    FLAG_RUNAWAY_LOOP,
    FLAG_SPIKE_COST,
    FLAG_SPIKE_LATENCY,
    FLAG_SPIKE_TOKENS,
    SEVERITY_CRITICAL,
    SEVERITY_WARNING,
    check_runaway_loop,
    check_spike,
    evaluate_run_anomalies,
    evaluate_span_anomalies,
)
from agentloupe.analysis.baseline import (
    METRIC_COST_USD,
    METRIC_LATENCY_MS,
    METRIC_TOKEN_COUNT,
    update_baseline,
)
from agentloupe.analysis.config import (
    ENV_LOOP_CRITICAL_THRESHOLD,
    ENV_LOOP_WARNING_THRESHOLD,
    ENV_SPIKE_Z_THRESHOLD,
    AnomalyConfig,
    get_anomaly_config,
)
from agentloupe.otel.semconv import (
    AGENTLOUPE_NODE_NAME,
    AGENTLOUPE_RUN_ID,
    GEN_AI_USAGE_TOTAL_TOKENS,
)
from agentloupe.otel.sqlite_exporter import SQLiteSpanExporter
from agentloupe.server.app import create_app, save_span_rows
from agentloupe.storage.db import (
    AnomalyFlagRecord,
    get_all_anomaly_flags,
    get_anomaly_flags_by_type,
    get_anomaly_flags_for_run,
    init_db,
    insert_anomaly_flag,
)


@pytest.fixture
def temp_db(tmp_path: Path) -> Path:
    """Provide a fresh temporary SQLite database path."""
    return tmp_path / "anomaly_test.db"


def test_statistical_spike_detection_latency_tokens_cost(temp_db: Path) -> None:
    """Test spike detection for latency, token counts, and cost with Z >= 3.0."""
    node = "classifier_node"

    # 1. Establish baseline for latency (5 samples: [100, 110, 90, 105, 95] -> mean=100.0, stddev=7.9057)
    for val in [100.0, 110.0, 90.0, 105.0, 95.0]:
        update_baseline(node, METRIC_LATENCY_MS, val, db_path=temp_db)

    # 2. Establish baseline for token_count (5 samples: [500, 520, 480, 510, 490] -> mean=500.0, stddev=15.8114)
    for val in [500.0, 520.0, 480.0, 510.0, 490.0]:
        update_baseline(node, METRIC_TOKEN_COUNT, val, db_path=temp_db)

    # 3. Establish baseline for cost_usd (5 samples: [0.010, 0.012, 0.008, 0.011, 0.009] -> mean=0.010, stddev=0.001581)
    for val in [0.010, 0.012, 0.008, 0.011, 0.009]:
        update_baseline(node, METRIC_COST_USD, val, db_path=temp_db)

    # Test Latency Spike: value 150.0 is Z = (150 - 100) / 7.9057 = 6.32 >= 3.0
    lat_flag = check_spike(
        node_id=node,
        metric=METRIC_LATENCY_MS,
        value=150.0,
        span_id="span_lat_1",
        run_id="run_100",
        db_path=temp_db,
    )
    assert lat_flag is not None
    assert lat_flag.flag_type == FLAG_SPIKE_LATENCY
    assert lat_flag.node_id == node
    assert lat_flag.run_id == "run_100"
    assert lat_flag.span_id == "span_lat_1"
    assert lat_flag.metric_value == 150.0
    assert lat_flag.threshold_value is not None
    assert "latency_ms spike" in lat_flag.detail_text.lower() or "statistical latency_ms spike" in lat_flag.detail_text.lower()

    # Test Token Count Spike: value 700.0 is Z = (700 - 500) / 15.8114 = 12.65 >= 3.0
    tok_flag = check_spike(
        node_id=node,
        metric=METRIC_TOKEN_COUNT,
        value=700.0,
        span_id="span_tok_1",
        run_id="run_100",
        db_path=temp_db,
    )
    assert tok_flag is not None
    assert tok_flag.flag_type == FLAG_SPIKE_TOKENS
    assert tok_flag.metric_value == 700.0

    # Test Cost USD Spike: value 0.020 is Z = (0.020 - 0.010) / 0.001581 = 6.32 >= 3.0
    cost_flag = check_spike(
        node_id=node,
        metric=METRIC_COST_USD,
        value=0.020,
        span_id="span_cost_1",
        run_id="run_100",
        db_path=temp_db,
    )
    assert cost_flag is not None
    assert cost_flag.flag_type == FLAG_SPIKE_COST
    assert cost_flag.metric_value == 0.020

    # Test unestablished baseline gate: node with only 4 samples should NEVER trigger a spike
    unestablished_node = "new_node"
    for val in [100.0, 100.0, 100.0, 100.0]:
        update_baseline(unestablished_node, METRIC_LATENCY_MS, val, db_path=temp_db)

    gate_flag = check_spike(
        node_id=unestablished_node,
        metric=METRIC_LATENCY_MS,
        value=10000.0,  # Extreme value
        db_path=temp_db,
    )
    assert gate_flag is None


def test_runaway_loop_detection_warning_and_critical() -> None:
    """Test runaway loop flags: warning at 10 visits, critical at 15 visits."""
    run_id = "test_run_loop"
    node_id = "router_agent"

    # Visits < 10: No flag
    assert check_runaway_loop(run_id, node_id, 0) is None
    assert check_runaway_loop(run_id, node_id, 5) is None
    assert check_runaway_loop(run_id, node_id, 9) is None

    # Visits == 10: Warning flag
    flag_10 = check_runaway_loop(run_id, node_id, 10)
    assert flag_10 is not None
    assert flag_10.flag_type == FLAG_RUNAWAY_LOOP
    assert flag_10.severity == SEVERITY_WARNING
    assert flag_10.metric_value == 10.0
    assert flag_10.threshold_value == 10.0
    assert "warning" in flag_10.detail_text.lower()

    # Visits == 14: Warning flag
    flag_14 = check_runaway_loop(run_id, node_id, 14)
    assert flag_14 is not None
    assert flag_14.severity == SEVERITY_WARNING
    assert flag_14.metric_value == 14.0

    # Visits == 15: Critical trigger
    flag_15 = check_runaway_loop(run_id, node_id, 15)
    assert flag_15 is not None
    assert flag_15.flag_type == FLAG_RUNAWAY_LOOP
    assert flag_15.severity == SEVERITY_CRITICAL
    assert flag_15.metric_value == 15.0
    assert flag_15.threshold_value == 15.0
    assert "critical" in flag_15.detail_text.lower()

    # Visits == 50: Critical trigger
    flag_50 = check_runaway_loop(run_id, node_id, 50)
    assert flag_50 is not None
    assert flag_50.severity == SEVERITY_CRITICAL
    assert flag_50.metric_value == 50.0


def test_normal_run_within_baseline_produces_zero_flags(temp_db: Path) -> None:
    """Test that normal executions within baseline thresholds trigger zero flags."""
    node = "stable_node"
    for val in [100.0, 105.0, 95.0, 102.0, 98.0]:
        update_baseline(node, METRIC_LATENCY_MS, val, db_path=temp_db)

    # Latency within 1 stddev (Z ~ 0.77 < 3.0)
    flag_lat = check_spike(
        node_id=node,
        metric=METRIC_LATENCY_MS,
        value=103.0,
        db_path=temp_db,
    )
    assert flag_lat is None

    # Loop with 3 visits (< 10)
    flag_loop = check_runaway_loop("run_normal", node, 3)
    assert flag_loop is None


def test_querying_anomaly_flags_by_run_id_and_flag_type(temp_db: Path) -> None:
    """Test persisting and querying anomaly flags by run_id, flag_type, and all."""
    init_db(temp_db)

    flags = [
        AnomalyFlagRecord(
            id="flag_1",
            run_id="run_alpha",
            span_id="s1",
            node_id="node_a",
            flag_type=FLAG_SPIKE_LATENCY,
            severity=SEVERITY_WARNING,
            detail_text="Latency spike",
            metric_value=250.0,
            threshold_value=200.0,
            created_at=1000,
        ),
        AnomalyFlagRecord(
            id="flag_2",
            run_id="run_alpha",
            span_id=None,
            node_id="node_b",
            flag_type=FLAG_RUNAWAY_LOOP,
            severity=SEVERITY_CRITICAL,
            detail_text="Runaway loop",
            metric_value=16.0,
            threshold_value=15.0,
            created_at=2000,
        ),
        AnomalyFlagRecord(
            id="flag_3",
            run_id="run_beta",
            span_id="s3",
            node_id="node_c",
            flag_type=FLAG_SPIKE_COST,
            severity=SEVERITY_WARNING,
            detail_text="Cost spike",
            metric_value=0.50,
            threshold_value=0.30,
            created_at=3000,
        ),
        AnomalyFlagRecord(
            id="flag_4",
            run_id="run_beta",
            span_id="s4",
            node_id="node_d",
            flag_type=FLAG_SPIKE_TOKENS,
            severity=SEVERITY_CRITICAL,
            detail_text="Tokens spike",
            metric_value=4000.0,
            threshold_value=3000.0,
            created_at=4000,
        ),
    ]

    for f in flags:
        insert_anomaly_flag(f, db_path=temp_db)

    # Query by run_id
    alpha_flags = get_anomaly_flags_for_run("run_alpha", db_path=temp_db)
    assert len(alpha_flags) == 2
    assert {f.id for f in alpha_flags} == {"flag_1", "flag_2"}

    beta_flags = get_anomaly_flags_for_run("run_beta", db_path=temp_db)
    assert len(beta_flags) == 2
    assert {f.id for f in beta_flags} == {"flag_3", "flag_4"}

    empty_flags = get_anomaly_flags_for_run("non_existent_run", db_path=temp_db)
    assert empty_flags == []

    # Query by flag_type
    lat_flags = get_anomaly_flags_by_type(FLAG_SPIKE_LATENCY, db_path=temp_db)
    assert len(lat_flags) == 1
    assert lat_flags[0].id == "flag_1"

    loop_flags = get_anomaly_flags_by_type(FLAG_RUNAWAY_LOOP, db_path=temp_db)
    assert len(loop_flags) == 1
    assert loop_flags[0].id == "flag_2"

    cost_flags = get_anomaly_flags_by_type(FLAG_SPIKE_COST, db_path=temp_db)
    assert len(cost_flags) == 1
    assert cost_flags[0].id == "flag_3"

    tok_flags = get_anomaly_flags_by_type(FLAG_SPIKE_TOKENS, db_path=temp_db)
    assert len(tok_flags) == 1
    assert tok_flags[0].id == "flag_4"

    # Query all
    all_flags = get_all_anomaly_flags(db_path=temp_db)
    assert len(all_flags) == 4


def test_modifying_anomaly_config_changes_thresholds_dynamically(temp_db: Path) -> None:
    """Test that modifying AnomalyConfig or setting env vars changes detection thresholds dynamically."""
    node = "dynamic_node"
    # Establish baseline: mean = 100.0, stddev = 10.0
    for val in [90.0, 95.0, 100.0, 105.0, 110.0]:
        update_baseline(node, METRIC_LATENCY_MS, val, db_path=temp_db)

    # Value 119.0 has Z = (119 - 100) / 7.9057 = 2.40
    # Default threshold (k = 3.0): Not flagged (2.40 < 3.0)
    default_cfg = AnomalyConfig()
    assert check_spike(node, METRIC_LATENCY_MS, 119.0, config=default_cfg, db_path=temp_db) is None

    # Tuned config (k = 2.0): Flagged! (2.40 >= 2.0)
    tuned_cfg = AnomalyConfig(spike_z_threshold=2.0)
    flag = check_spike(node, METRIC_LATENCY_MS, 119.0, config=tuned_cfg, db_path=temp_db)
    assert flag is not None
    assert flag.metric_value == 119.0

    # Runaway loop config override: 7 visits
    # Default (warn=10): Not flagged
    assert check_runaway_loop("run_dyn", node, 7, config=default_cfg) is None
    # Tuned (warn=5, crit=8): Warning flagged!
    loop_cfg = AnomalyConfig(loop_warning_threshold=5, loop_critical_threshold=8)
    warn_flag = check_runaway_loop("run_dyn", node, 7, config=loop_cfg)
    assert warn_flag is not None
    assert warn_flag.severity == SEVERITY_WARNING

    # Environment variables override test
    old_env = {
        ENV_SPIKE_Z_THRESHOLD: os.environ.get(ENV_SPIKE_Z_THRESHOLD),
        ENV_LOOP_WARNING_THRESHOLD: os.environ.get(ENV_LOOP_WARNING_THRESHOLD),
        ENV_LOOP_CRITICAL_THRESHOLD: os.environ.get(ENV_LOOP_CRITICAL_THRESHOLD),
    }
    try:
        os.environ[ENV_SPIKE_Z_THRESHOLD] = "2.5"
        os.environ[ENV_LOOP_WARNING_THRESHOLD] = "7"
        os.environ[ENV_LOOP_CRITICAL_THRESHOLD] = "12"

        env_cfg = get_anomaly_config()
        assert env_cfg.spike_z_threshold == 2.5
        assert env_cfg.loop_warning_threshold == 7
        assert env_cfg.loop_critical_threshold == 12
    finally:
        for k, v in old_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def test_automatic_persistence_during_span_ingestion(temp_db: Path) -> None:
    """Test automatic anomaly detection and persistence during SQLiteSpanExporter and save_span_rows."""
    # 1. Establish baseline via SQLiteSpanExporter
    exporter = SQLiteSpanExporter(db_path=temp_db)
    provider = TracerProvider(resource=Resource.create({"service.name": "anomaly-test"}))
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    tracer = provider.get_tracer("test-tracer")

    run_id = "test_ingestion_run"
    node_name = "llm_evaluator"

    # Export 5 baseline spans (duration: 100 ms)
    for i in range(5):
        s_time = (1000 + i * 200) * 1_000_000_000
        e_time = s_time + 100_000_000  # 100ms
        span = tracer.start_span(
            name=f"call_{i}",
            start_time=s_time,
            attributes={
                AGENTLOUPE_RUN_ID: run_id,
                AGENTLOUPE_NODE_NAME: node_name,
                "duration_ms": 100.0 + (i % 2) * 5.0,  # slight variance: 100, 105, 100, 105, 100
                GEN_AI_USAGE_TOTAL_TOKENS: 50,
            },
        )
        span.end(end_time=e_time)

    # Initially, no flags should be present
    flags_before = get_anomaly_flags_for_run(run_id, db_path=temp_db)
    assert len(flags_before) == 0

    # 6th span: massive latency spike (e.g. 5000 ms)
    s_time = 2000 * 1_000_000_000
    e_time = s_time + 5000 * 1_000_000
    spike_span = tracer.start_span(
        name="call_spike",
        start_time=s_time,
        attributes={
            AGENTLOUPE_RUN_ID: run_id,
            AGENTLOUPE_NODE_NAME: node_name,
            "duration_ms": 5000.0,
            GEN_AI_USAGE_TOTAL_TOKENS: 50,
        },
    )
    spike_span.end(end_time=e_time)

    flags_after = get_anomaly_flags_for_run(run_id, db_path=temp_db)
    spike_flags = [f for f in flags_after if f.flag_type == FLAG_SPIKE_LATENCY]
    assert len(spike_flags) >= 1
    assert spike_flags[0].metric_value == 5000.0

    # 2. Test save_span_rows ingestion hook for runaway loops
    loop_run_id = "runaway_loop_run"
    span_rows = []
    for i in range(12):  # 12 visits >= warning threshold 10
        span_rows.append((
            f"trace_loop_{i:04x}".ljust(32, "0"),
            f"span_loop_{i:04x}".ljust(16, "0"),
            None,
            "loop_step",
            "INTERNAL",
            1000000000 + i * 1000,
            1000000000 + i * 1000 + 50,
            "OK",
            None,
            "{}",
            json.dumps({
                AGENTLOUPE_RUN_ID: loop_run_id,
                AGENTLOUPE_NODE_NAME: "loop_worker",
            }),
        ))

    save_span_rows(temp_db, span_rows, [])

    loop_flags = get_anomaly_flags_for_run(loop_run_id, db_path=temp_db)
    assert len(loop_flags) >= 1
    assert loop_flags[0].flag_type == FLAG_RUNAWAY_LOOP
    assert loop_flags[0].severity == SEVERITY_WARNING
    assert loop_flags[0].metric_value == 12.0


def test_fastapi_endpoints_anomalies_and_config(temp_db: Path) -> None:
    """Test GET /api/runs/{run_id}/anomalies and GET /api/anomalies/config endpoints."""
    init_db(temp_db)
    app = create_app(db_path=temp_db)
    client = TestClient(app)

    # 1. Test GET /api/anomalies/config
    cfg_resp = client.get("/api/anomalies/config")
    assert cfg_resp.status_code == 200
    cfg_json = cfg_resp.json()
    assert "spike_z_threshold" in cfg_json
    assert "loop_warning_threshold" in cfg_json
    assert "loop_critical_threshold" in cfg_json
    assert cfg_json["spike_z_threshold"] == 3.0
    assert cfg_json["loop_warning_threshold"] == 10
    assert cfg_json["loop_critical_threshold"] == 15

    # 2. Test GET /api/runs/{run_id}/anomalies on empty run
    empty_resp = client.get("/api/runs/empty_run_xyz/anomalies")
    assert empty_resp.status_code == 200
    assert empty_resp.json() == []

    # 3. Insert anomaly flag and verify query
    test_run = "api_test_run_1"
    flag = AnomalyFlagRecord(
        id="api_flag_1",
        run_id=test_run,
        span_id="span_api",
        node_id="api_node",
        flag_type=FLAG_SPIKE_COST,
        severity=SEVERITY_CRITICAL,
        detail_text="API Cost Spike",
        metric_value=1.50,
        threshold_value=0.50,
        created_at=int(time.time() * 1000),
    )
    insert_anomaly_flag(flag, db_path=temp_db)

    resp = client.get(f"/api/runs/{test_run}/anomalies")
    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data, list)
    assert len(data) == 1
    assert data[0]["id"] == "api_flag_1"
    assert data[0]["run_id"] == test_run
    assert data[0]["flag_type"] == FLAG_SPIKE_COST
    assert data[0]["severity"] == SEVERITY_CRITICAL
    assert data[0]["metric_value"] == 1.50
    assert data[0]["threshold_value"] == 0.50
