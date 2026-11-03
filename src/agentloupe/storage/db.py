"""SQLite database connection and lifecycle management for AgentLoupe."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field
import importlib.resources
import json
import os
from pathlib import Path
import sqlite3
import time
from typing import Any, Generator


DEFAULT_DB_DIR = ".agentloupe"
DEFAULT_DB_NAME = "traces.db"
ENV_DB_PATH = "AGENTLOUPE_DB_PATH"


def get_db_path(custom_path: str | Path | None = None) -> Path | str:
    """Resolve the path to the AgentLoupe SQLite database.

    Resolution order:
    1. Explicit custom_path argument
    2. AGENTLOUPE_DB_PATH environment variable
    3. Project-local .agentloupe/traces.db
    """
    if custom_path is not None:
        if str(custom_path) == ":memory:":
            return ":memory:"
        path = Path(custom_path).resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    env_path = os.environ.get(ENV_DB_PATH)
    if env_path:
        if env_path == ":memory:":
            return ":memory:"
        path = Path(env_path).resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    path = Path.cwd() / DEFAULT_DB_DIR / DEFAULT_NAME_fallback()
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def DEFAULT_NAME_fallback() -> str:
    return DEFAULT_DB_NAME


def get_connection(
    db_path: str | Path | None = None,
    timeout: float = 5.0,
    check_same_thread: bool = False,
) -> sqlite3.Connection:
    """Create and configure a SQLite connection with WAL mode and pragmas.

    Configures:
    - PRAGMA journal_mode=WAL;
    - PRAGMA synchronous=NORMAL;
    - PRAGMA foreign_keys=ON;
    - PRAGMA busy_timeout=5000;
    """
    resolved_path = get_db_path(db_path)
    conn = sqlite3.connect(
        database=str(resolved_path),
        timeout=timeout,
        check_same_thread=check_same_thread,
    )
    conn.row_factory = sqlite3.Row

    # Enable pragmas for high concurrency and safety
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    conn.execute("PRAGMA busy_timeout=5000;")

    return conn


def get_schema_sql() -> str:
    """Load the SQLite schema definition from schema.sql."""
    try:
        ref = importlib.resources.files("agentloupe.storage").joinpath("schema.sql")
        return ref.read_text(encoding="utf-8")
    except Exception:
        # Fallback to direct file path relative to this file
        schema_file = Path(__file__).parent / "schema.sql"
        return schema_file.read_text(encoding="utf-8")


def init_db(db_path: str | Path | None = None) -> sqlite3.Connection:
    """Initialize the database with the AgentLoupe schema and return the connection."""
    conn = get_connection(db_path)
    schema_sql = get_schema_sql()
    conn.executescript(schema_sql)
    conn.commit()

    # Ensure search_index virtual table and triggers exist (Phase v0.6.3)
    from agentloupe.search.indexer import ensure_search_index, reindex_all
    ensure_search_index(conn)

    # Automatically backfill search index if empty and spans exist
    try:
        cur_search = conn.execute("SELECT count(*) FROM search_index;").fetchone()
        cur_spans = conn.execute("SELECT count(*) FROM spans;").fetchone()
        if cur_search and cur_search[0] == 0 and cur_spans and cur_spans[0] > 0:
            reindex_all(db_path=conn)
    except Exception:
        pass

    return conn


@contextmanager
def db_session(db_path: str | Path | None = None) -> Generator[sqlite3.Connection, None, None]:
    """Context manager yielding an initialized connection and ensuring close."""
    conn = get_connection(db_path)
    try:
        yield conn
    finally:
        conn.close()


@dataclass
class CheckpointRecord:
    """Represents a captured state checkpoint record from SQLite storage."""

    checkpoint_id: str
    thread_id: str
    run_id: str
    parent_checkpoint_id: str | None
    checkpoint_ns: str
    superstep_index: int
    state_blob: str
    metadata_json: str
    checkpoint_json: str
    created_at: int
    _state: Any = None
    _metadata: dict[str, Any] | None = None
    _checkpoint: dict[str, Any] | None = None

    @property
    def state(self) -> Any:
        """Parsed state object from state_blob JSON."""
        if self._state is None:
            try:
                self._state = json.loads(self.state_blob)
            except Exception:
                self._state = self.state_blob
        return self._state

    @property
    def metadata(self) -> dict[str, Any]:
        """Parsed metadata dictionary from metadata_json."""
        if self._metadata is None:
            try:
                self._metadata = json.loads(self.metadata_json)
            except Exception:
                self._metadata = {}
        return self._metadata

    @property
    def checkpoint(self) -> dict[str, Any]:
        """Parsed raw checkpoint dictionary from checkpoint_json."""
        if self._checkpoint is None:
            try:
                self._checkpoint = json.loads(self.checkpoint_json)
            except Exception:
                self._checkpoint = {}
        return self._checkpoint

    def __getitem__(self, item: str) -> Any:
        if item == "state":
            return self.state
        if item == "metadata":
            return self.metadata
        if item == "checkpoint":
            return self.checkpoint
        if hasattr(self, item):
            return getattr(self, item)
        raise KeyError(item)

    def get(self, item: str, default: Any = None) -> Any:
        try:
            return self[item]
        except KeyError:
            return default


def insert_checkpoint(
    checkpoint_data: dict[str, Any],
    db_path: str | Path | None = None,
) -> None:
    """Insert or replace a checkpoint record in SQLite storage."""
    conn = get_connection(db_path)
    try:
        conn.execute(
            """
            INSERT OR REPLACE INTO checkpoints (
                checkpoint_id,
                thread_id,
                run_id,
                parent_checkpoint_id,
                checkpoint_ns,
                superstep_index,
                state_blob,
                metadata_json,
                checkpoint_json,
                created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                str(checkpoint_data["checkpoint_id"]),
                str(checkpoint_data["thread_id"]),
                str(checkpoint_data["run_id"]),
                checkpoint_data.get("parent_checkpoint_id"),
                str(checkpoint_data.get("checkpoint_ns", "")),
                int(checkpoint_data.get("superstep_index", 0)),
                str(checkpoint_data.get("state_blob", "{}")),
                str(checkpoint_data.get("metadata_json", "{}")),
                str(checkpoint_data.get("checkpoint_json", "{}")),
                int(checkpoint_data.get("created_at", int(time.time() * 1000))),
            ),
        )

        # Automatically link LangGraph thread_id as session if present
        thread_id = checkpoint_data.get("thread_id")
        run_id = checkpoint_data.get("run_id")
        created_at_val = checkpoint_data.get("created_at")
        if thread_id and run_id:
            try:
                link_session_run(str(thread_id), str(run_id), created_at=created_at_val, db_path=conn)
            except Exception:
                pass

        conn.commit()
    finally:
        conn.close()


def get_checkpoints(
    run_id: str,
    db_path: str | Path | None = None,
) -> list[CheckpointRecord]:
    """Retrieve all checkpoints for a given run_id, ordered by superstep_index and created_at."""
    init_db(db_path)
    conn = get_connection(db_path)
    try:
        cursor = conn.execute(
            """
            SELECT checkpoint_id, thread_id, run_id, parent_checkpoint_id, checkpoint_ns,
                   superstep_index, state_blob, metadata_json, checkpoint_json, created_at
            FROM checkpoints
            WHERE run_id = ?
            ORDER BY superstep_index ASC, created_at ASC;
            """,
            (str(run_id),),
        )
        rows = cursor.fetchall()
        return [
            CheckpointRecord(
                checkpoint_id=r["checkpoint_id"],
                thread_id=r["thread_id"],
                run_id=r["run_id"],
                parent_checkpoint_id=r["parent_checkpoint_id"],
                checkpoint_ns=r["checkpoint_ns"],
                superstep_index=r["superstep_index"],
                state_blob=r["state_blob"],
                metadata_json=r["metadata_json"],
                checkpoint_json=r["checkpoint_json"],
                created_at=r["created_at"],
            )
            for r in rows
        ]
    finally:
        conn.close()


def get_checkpoints_for_thread(
    thread_id: str,
    db_path: str | Path | None = None,
) -> list[CheckpointRecord]:
    """Retrieve all checkpoints for a given thread_id, ordered by superstep_index and created_at."""
    init_db(db_path)
    conn = get_connection(db_path)
    try:
        cursor = conn.execute(
            """
            SELECT checkpoint_id, thread_id, run_id, parent_checkpoint_id, checkpoint_ns,
                   superstep_index, state_blob, metadata_json, checkpoint_json, created_at
            FROM checkpoints
            WHERE thread_id = ?
            ORDER BY superstep_index ASC, created_at ASC;
            """,
            (str(thread_id),),
        )
        rows = cursor.fetchall()
        return [
            CheckpointRecord(
                checkpoint_id=r["checkpoint_id"],
                thread_id=r["thread_id"],
                run_id=r["run_id"],
                parent_checkpoint_id=r["parent_checkpoint_id"],
                checkpoint_ns=r["checkpoint_ns"],
                superstep_index=r["superstep_index"],
                state_blob=r["state_blob"],
                metadata_json=r["metadata_json"],
                checkpoint_json=r["checkpoint_json"],
                created_at=r["created_at"],
            )
            for r in rows
        ]
    finally:
        conn.close()


def get_checkpoint(
    checkpoint_id: str,
    thread_id: str | None = None,
    checkpoint_ns: str = "",
    db_path: str | Path | None = None,
) -> CheckpointRecord | None:
    """Retrieve a single checkpoint record by ID."""
    init_db(db_path)
    conn = get_connection(db_path)
    try:
        if thread_id is not None:
            cursor = conn.execute(
                """
                SELECT checkpoint_id, thread_id, run_id, parent_checkpoint_id, checkpoint_ns,
                       superstep_index, state_blob, metadata_json, checkpoint_json, created_at
                FROM checkpoints
                WHERE checkpoint_id = ? AND thread_id = ? AND checkpoint_ns = ?
                LIMIT 1;
                """,
                (str(checkpoint_id), str(thread_id), str(checkpoint_ns)),
            )
        else:
            cursor = conn.execute(
                """
                SELECT checkpoint_id, thread_id, run_id, parent_checkpoint_id, checkpoint_ns,
                       superstep_index, state_blob, metadata_json, checkpoint_json, created_at
                FROM checkpoints
                WHERE checkpoint_id = ?
                LIMIT 1;
                """,
                (str(checkpoint_id),),
            )
        row = cursor.fetchone()
        if row is None:
            return None
        return CheckpointRecord(
            checkpoint_id=row["checkpoint_id"],
            thread_id=row["thread_id"],
            run_id=row["run_id"],
            parent_checkpoint_id=row["parent_checkpoint_id"],
            checkpoint_ns=row["checkpoint_ns"],
            superstep_index=row["superstep_index"],
            state_blob=row["state_blob"],
            metadata_json=row["metadata_json"],
            checkpoint_json=row["checkpoint_json"],
            created_at=row["created_at"],
        )
    finally:
        conn.close()


@dataclass
class DecisionRationaleRecord:
    """Represents a captured decision rationale record from SQLite storage."""

    span_id: str
    run_id: str
    node_name: str | None = None
    selected_edge: str | None = None
    reason: str | None = None
    confidence: float | None = None
    created_at: int = field(default_factory=lambda: int(time.time() * 1000))

    def __getitem__(self, item: str) -> Any:
        if hasattr(self, item):
            return getattr(self, item)
        raise KeyError(item)

    def get(self, item: str, default: Any = None) -> Any:
        try:
            return self[item]
        except KeyError:
            return default

    def to_dict(self) -> dict[str, Any]:
        return {
            "span_id": self.span_id,
            "run_id": self.run_id,
            "node_name": self.node_name,
            "selected_edge": self.selected_edge,
            "reason": self.reason,
            "confidence": self.confidence,
            "created_at": self.created_at,
        }


def insert_decision_rationale(
    rationale: DecisionRationaleRecord | dict[str, Any],
    db_path: str | Path | None = None,
) -> None:
    """Insert or replace a decision rationale record in SQLite storage."""
    init_db(db_path)
    conn = get_connection(db_path)
    try:
        if isinstance(rationale, dict):
            span_id = str(rationale["span_id"])
            run_id = str(rationale["run_id"])
            node_name = rationale.get("node_name")
            selected_edge = rationale.get("selected_edge")
            reason = rationale.get("reason")
            confidence = rationale.get("confidence")
            created_at = int(rationale.get("created_at") or int(time.time() * 1000))
        else:
            span_id = str(rationale.span_id)
            run_id = str(rationale.run_id)
            node_name = rationale.node_name
            selected_edge = rationale.selected_edge
            reason = rationale.reason
            confidence = rationale.confidence
            created_at = int(rationale.created_at)

        conn.execute(
            """
            INSERT OR REPLACE INTO decision_rationale (
                span_id, run_id, node_name, selected_edge, reason, confidence, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?);
            """,
            (
                span_id,
                run_id,
                str(node_name) if node_name is not None else None,
                str(selected_edge) if selected_edge is not None else None,
                str(reason) if reason is not None else None,
                float(confidence) if confidence is not None else None,
                created_at,
            ),
        )
        conn.commit()
    finally:
        conn.close()


def get_decision_rationale(
    span_id: str,
    db_path: str | Path | sqlite3.Connection | None = None,
) -> DecisionRationaleRecord | None:
    """Retrieve a single decision rationale record by span_id."""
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
            SELECT span_id, run_id, node_name, selected_edge, reason, confidence, created_at
            FROM decision_rationale
            WHERE span_id = ?
            LIMIT 1;
            """,
            (str(span_id),),
        )
        row = cursor.fetchone()
        if row is None:
            return None
        return DecisionRationaleRecord(
            span_id=row["span_id"],
            run_id=row["run_id"],
            node_name=row["node_name"],
            selected_edge=row["selected_edge"],
            reason=row["reason"],
            confidence=row["confidence"],
            created_at=row["created_at"],
        )
    finally:
        if should_close:
            conn.close()


def get_decision_rationales_for_run(
    run_id: str,
    db_path: str | Path | sqlite3.Connection | None = None,
) -> list[DecisionRationaleRecord]:
    """Retrieve all decision rationale records for a given run_id, ordered by created_at."""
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
            SELECT span_id, run_id, node_name, selected_edge, reason, confidence, created_at
            FROM decision_rationale
            WHERE run_id = ?
            ORDER BY created_at ASC;
            """,
            (str(run_id),),
        )
        rows = cursor.fetchall()
        if rows:
            return [
                DecisionRationaleRecord(
                    span_id=r["span_id"],
                    run_id=r["run_id"],
                    node_name=r["node_name"],
                    selected_edge=r["selected_edge"],
                    reason=r["reason"],
                    confidence=r["confidence"],
                    created_at=r["created_at"],
                )
                for r in rows
            ]

        # Fallback: scan spans table for agentloupe.decision.reason attribute if not yet migrated
        cursor = conn.execute(
            """
            SELECT span_id, run_id, name, attributes_json, start_time
            FROM spans
            WHERE run_id = ? AND attributes_json LIKE '%agentloupe.decision.reason%';
            """,
            (str(run_id),),
        )
        span_rows = cursor.fetchall()
        fallback_records: list[DecisionRationaleRecord] = []
        for sr in span_rows:
            try:
                attrs = json.loads(sr["attributes_json"]) if sr["attributes_json"] else {}
            except Exception:
                attrs = {}
            reason = attrs.get("agentloupe.decision.reason")
            if reason:
                fallback_records.append(
                    DecisionRationaleRecord(
                        span_id=sr["span_id"],
                        run_id=sr["run_id"],
                        node_name=attrs.get("agentloupe.node.name") or sr["name"],
                        selected_edge=attrs.get("agentloupe.decision.selected_edge"),
                        reason=reason,
                        confidence=attrs.get("agentloupe.decision.confidence"),
                        created_at=sr["start_time"],
                    )
                )
        return fallback_records
    finally:
        if should_close:
            conn.close()


@dataclass
class NodeBaselineRecord:
    """Represents rolling baseline statistics for a (node_id, metric) pair from SQLite storage."""

    node_id: str
    metric: str
    sample_count: int = 0
    running_mean: float = 0.0
    running_m2: float = 0.0
    updated_at: int = field(default_factory=lambda: int(time.time() * 1000))

    def __getitem__(self, item: str) -> Any:
        if hasattr(self, item):
            return getattr(self, item)
        raise KeyError(item)

    def get(self, item: str, default: Any = None) -> Any:
        try:
            return self[item]
        except KeyError:
            return default


def upsert_node_baseline(
    record: NodeBaselineRecord | dict[str, Any],
    db_path: str | Path | sqlite3.Connection | None = None,
) -> None:
    """Insert or update a node baseline statistics record."""
    should_close = False
    if isinstance(db_path, sqlite3.Connection):
        conn = db_path
    else:
        init_db(db_path)
        conn = get_connection(db_path)
        should_close = True
    try:
        if isinstance(record, dict):
            node_id = str(record["node_id"])
            metric = str(record["metric"])
            sample_count = int(record["sample_count"])
            running_mean = float(record["running_mean"])
            running_m2 = float(record["running_m2"])
            updated_at = int(record.get("updated_at") or int(time.time() * 1000))
        else:
            node_id = str(record.node_id)
            metric = str(record.metric)
            sample_count = int(record.sample_count)
            running_mean = float(record.running_mean)
            running_m2 = float(record.running_m2)
            updated_at = int(record.updated_at)

        conn.execute(
            """
            INSERT OR REPLACE INTO node_baseline_stats (
                node_id, metric, sample_count, running_mean, running_m2, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?);
            """,
            (node_id, metric, sample_count, running_mean, running_m2, updated_at),
        )
        if should_close:
            conn.commit()
    finally:
        if should_close:
            conn.close()



def get_node_baseline(
    node_id: str,
    metric: str,
    db_path: str | Path | sqlite3.Connection | None = None,
) -> NodeBaselineRecord | None:
    """Retrieve a single node baseline record by (node_id, metric)."""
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
            SELECT node_id, metric, sample_count, running_mean, running_m2, updated_at
            FROM node_baseline_stats
            WHERE node_id = ? AND metric = ?
            LIMIT 1;
            """,
            (str(node_id), str(metric)),
        )
        row = cursor.fetchone()
        if row is None:
            return None
        return NodeBaselineRecord(
            node_id=row["node_id"],
            metric=row["metric"],
            sample_count=row["sample_count"],
            running_mean=row["running_mean"],
            running_m2=row["running_m2"],
            updated_at=row["updated_at"],
        )
    finally:
        if should_close:
            conn.close()



def get_all_node_baselines(
    db_path: str | Path | sqlite3.Connection | None = None,
) -> list[NodeBaselineRecord]:
    """Retrieve all node baseline records ordered by node_id and metric."""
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
            SELECT node_id, metric, sample_count, running_mean, running_m2, updated_at
            FROM node_baseline_stats
            ORDER BY node_id ASC, metric ASC;
            """
        )
        rows = cursor.fetchall()
        return [
            NodeBaselineRecord(
                node_id=r["node_id"],
                metric=r["metric"],
                sample_count=r["sample_count"],
                running_mean=r["running_mean"],
                running_m2=r["running_m2"],
                updated_at=r["updated_at"],
            )
            for r in rows
        ]
    finally:
        if should_close:
            conn.close()




@dataclass
class AnomalyFlagRecord:
    """Represents a persisted anomaly flag (statistical spike or runaway loop)."""

    id: str
    run_id: str
    span_id: str | None = None
    node_id: str | None = None
    flag_type: str = "spike_latency"
    severity: str = "warning"
    detail_text: str = ""
    metric_value: float | None = None
    threshold_value: float | None = None
    created_at: int = field(default_factory=lambda: int(time.time() * 1000))

    def __getitem__(self, item: str) -> Any:
        if hasattr(self, item):
            return getattr(self, item)
        raise KeyError(item)

    def get(self, item: str, default: Any = None) -> Any:
        try:
            return self[item]
        except KeyError:
            return default

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "run_id": self.run_id,
            "span_id": self.span_id,
            "node_id": self.node_id,
            "flag_type": self.flag_type,
            "severity": self.severity,
            "detail_text": self.detail_text,
            "metric_value": self.metric_value,
            "threshold_value": self.threshold_value,
            "created_at": self.created_at,
        }


def insert_anomaly_flag(
    flag: AnomalyFlagRecord | dict[str, Any],
    db_path: str | Path | sqlite3.Connection | None = None,
) -> None:
    """Insert or update an anomaly flag record into SQLite."""
    should_close = False
    if isinstance(db_path, sqlite3.Connection):
        conn = db_path
    else:
        init_db(db_path)
        conn = get_connection(db_path)
        should_close = True
    try:
        if isinstance(flag, dict):
            flag_id = str(flag["id"])
            run_id = str(flag["run_id"])
            span_id = flag.get("span_id")
            node_id = flag.get("node_id")
            flag_type = str(flag["flag_type"])
            severity = str(flag["severity"])
            detail_text = str(flag["detail_text"])
            metric_val = flag.get("metric_value")
            metric_value = float(metric_val) if metric_val is not None else None
            threshold_val = flag.get("threshold_value")
            threshold_value = float(threshold_val) if threshold_val is not None else None
            created_at = int(flag.get("created_at") or int(time.time() * 1000))
        else:
            flag_id = str(flag.id)
            run_id = str(flag.run_id)
            span_id = flag.span_id
            node_id = flag.node_id
            flag_type = str(flag.flag_type)
            severity = str(flag.severity)
            detail_text = str(flag.detail_text)
            metric_value = float(flag.metric_value) if flag.metric_value is not None else None
            threshold_value = float(flag.threshold_value) if flag.threshold_value is not None else None
            created_at = int(flag.created_at) if flag.created_at else int(time.time() * 1000)

        conn.execute(
            """
            INSERT OR REPLACE INTO anomaly_flags (
                id, run_id, span_id, node_id, flag_type, severity, detail_text, metric_value, threshold_value, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                flag_id,
                run_id,
                span_id,
                node_id,
                flag_type,
                severity,
                detail_text,
                metric_value,
                threshold_value,
                created_at,
            ),
        )
        if should_close:
            conn.commit()
    finally:
        if should_close:
            conn.close()



def get_anomaly_flags_for_run(
    run_id: str,
    db_path: str | Path | sqlite3.Connection | None = None,
) -> list[AnomalyFlagRecord]:
    """Retrieve all anomaly flag records for a specific run_id ordered by created_at ASC."""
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
            SELECT id, run_id, span_id, node_id, flag_type, severity, detail_text, metric_value, threshold_value, created_at
            FROM anomaly_flags
            WHERE run_id = ?
            ORDER BY created_at ASC;
            """,
            (str(run_id),),
        )
        rows = cursor.fetchall()
        return [
            AnomalyFlagRecord(
                id=r["id"],
                run_id=r["run_id"],
                span_id=r["span_id"],
                node_id=r["node_id"],
                flag_type=r["flag_type"],
                severity=r["severity"],
                detail_text=r["detail_text"],
                metric_value=r["metric_value"],
                threshold_value=r["threshold_value"],
                created_at=r["created_at"],
            )
            for r in rows
        ]
    finally:
        if should_close:
            conn.close()




def get_anomaly_flags_by_type(
    flag_type: str,
    db_path: str | Path | sqlite3.Connection | None = None,
) -> list[AnomalyFlagRecord]:
    """Retrieve all anomaly flags matching a given flag_type ordered by created_at ASC."""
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
            SELECT id, run_id, span_id, node_id, flag_type, severity, detail_text, metric_value, threshold_value, created_at
            FROM anomaly_flags
            WHERE flag_type = ?
            ORDER BY created_at ASC;
            """,
            (str(flag_type),),
        )
        rows = cursor.fetchall()
        return [
            AnomalyFlagRecord(
                id=r["id"],
                run_id=r["run_id"],
                span_id=r["span_id"],
                node_id=r["node_id"],
                flag_type=r["flag_type"],
                severity=r["severity"],
                detail_text=r["detail_text"],
                metric_value=r["metric_value"],
                threshold_value=r["threshold_value"],
                created_at=r["created_at"],
            )
            for r in rows
        ]
    finally:
        if should_close:
            conn.close()




def get_all_anomaly_flags(
    db_path: str | Path | sqlite3.Connection | None = None,
) -> list[AnomalyFlagRecord]:
    """Retrieve all anomaly flags ordered by created_at ASC."""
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
            SELECT id, run_id, span_id, node_id, flag_type, severity, detail_text, metric_value, threshold_value, created_at
            FROM anomaly_flags
            ORDER BY created_at ASC;
            """
        )
        rows = cursor.fetchall()
        return [
            AnomalyFlagRecord(
                id=r["id"],
                run_id=r["run_id"],
                span_id=r["span_id"],
                node_id=r["node_id"],
                flag_type=r["flag_type"],
                severity=r["severity"],
                detail_text=r["detail_text"],
                metric_value=r["metric_value"],
                threshold_value=r["threshold_value"],
                created_at=r["created_at"],
            )
            for r in rows
        ]
    finally:
        if should_close:
            conn.close()




def get_span_details(
    span_id: str,
    db_path: str | Path | sqlite3.Connection | None = None,
) -> dict[str, Any] | None:
    """Retrieve full span details by span_id with attached rationale and anomaly flags."""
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
            SELECT trace_id, span_id, parent_span_id, name, kind,
                   start_time, end_time, status, status_message,
                   resource_json, attributes_json, run_id
            FROM spans
            WHERE span_id = ?
            LIMIT 1;
            """,
            (str(span_id),),
        )
        row = cursor.fetchone()
        if row is None:
            return None

        try:
            resource = json.loads(row["resource_json"]) if row["resource_json"] else {}
        except Exception:
            resource = {}
        try:
            attributes = json.loads(row["attributes_json"]) if row["attributes_json"] else {}
        except Exception:
            attributes = {}

        run_id = row["run_id"] or attributes.get("agentloupe.run_id") or row["trace_id"]
        node_name = (
            attributes.get("agentloupe.node.name")
            or attributes.get("gen_ai.agent.name")
            or row["name"]
        )
        subgraph = attributes.get("agentloupe.subgraph")
        scoped_node_id = f"{subgraph}:{node_name}" if subgraph and node_name else str(node_name)

        # 1. Fetch span events
        cursor = conn.execute(
            """
            SELECT name, timestamp, attributes_json
            FROM span_events
            WHERE span_id = ?
            ORDER BY timestamp ASC;
            """,
            (str(span_id),),
        )
        event_rows = cursor.fetchall()
        events = []
        for er in event_rows:
            try:
                ev_attrs = json.loads(er["attributes_json"]) if er["attributes_json"] else {}
            except Exception:
                ev_attrs = {}
            events.append({
                "name": er["name"],
                "timestamp": er["timestamp"],
                "attributes": ev_attrs,
            })

        # 2. Fetch rationale
        rationale_record = get_decision_rationale(span_id, db_path=conn)
        rationale: dict[str, Any] | None = None
        if rationale_record:
            rationale = rationale_record.to_dict()
        elif attributes.get("agentloupe.decision.reason"):
            rationale = {
                "span_id": span_id,
                "run_id": run_id,
                "node_name": node_name,
                "selected_edge": attributes.get("agentloupe.decision.selected_edge"),
                "reason": attributes.get("agentloupe.decision.reason"),
                "confidence": attributes.get("agentloupe.decision.confidence"),
                "created_at": row["start_time"],
            }

        # 3. Fetch anomalies for this span or its scoped node in this run
        cursor = conn.execute(
            """
            SELECT id, run_id, span_id, node_id, flag_type, severity, detail_text, metric_value, threshold_value, created_at
            FROM anomaly_flags
            WHERE span_id = ? OR (run_id = ? AND (node_id = ? OR node_id = ?))
            ORDER BY created_at ASC;
            """,
            (str(span_id), str(run_id), str(scoped_node_id), str(node_name)),
        )
        flag_rows = cursor.fetchall()
        seen_flag_ids = set()
        anomalies = []
        for fr in flag_rows:
            if fr["id"] not in seen_flag_ids:
                seen_flag_ids.add(fr["id"])
                anomalies.append({
                    "id": fr["id"],
                    "run_id": fr["run_id"],
                    "span_id": fr["span_id"],
                    "node_id": fr["node_id"],
                    "flag_type": fr["flag_type"],
                    "severity": fr["severity"],
                    "detail_text": fr["detail_text"],
                    "metric_value": fr["metric_value"],
                    "threshold_value": fr["threshold_value"],
                    "created_at": fr["created_at"],
                })

        return {
            "trace_id": row["trace_id"],
            "span_id": span_id,
            "parent_span_id": row["parent_span_id"],
            "name": row["name"],
            "kind": row["kind"],
            "start_time": row["start_time"],
            "end_time": row["end_time"],
            "status": row["status"],
            "status_message": row["status_message"],
            "resource": resource,
            "attributes": attributes,
            "run_id": run_id,
            "events": events,
            "rationale": rationale,
            "anomalies": anomalies,
            "anomaly_flags": anomalies,
        }
    finally:
        if should_close:
            conn.close()


@dataclass
class SessionRecord:
    """Represents a conversation session grouping multiple runs."""

    session_id: str
    label: str | None = None
    created_at: int = field(default_factory=lambda: int(time.time() * 1000))
    updated_at: int = field(default_factory=lambda: int(time.time() * 1000))
    turn_count: int = 0
    runs: list[dict[str, Any]] = field(default_factory=list)

    def __getitem__(self, item: str) -> Any:
        if hasattr(self, item):
            return getattr(self, item)
        raise KeyError(item)

    def get(self, item: str, default: Any = None) -> Any:
        try:
            return self[item]
        except KeyError:
            return default

    def to_dict(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "label": self.label,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "turn_count": self.turn_count,
            "runs": self.runs,
        }


def upsert_session(
    session_id: str,
    label: str | None = None,
    created_at: int | None = None,
    updated_at: int | None = None,
    db_path: str | Path | sqlite3.Connection | None = None,
) -> SessionRecord:
    """Insert or update a session record in SQLite storage."""
    should_close = False
    if isinstance(db_path, sqlite3.Connection):
        conn = db_path
    else:
        init_db(db_path)
        conn = get_connection(db_path)
        should_close = True
    try:
        now_ms = int(time.time() * 1000)
        c_at = int(created_at) if created_at is not None else now_ms
        u_at = int(updated_at) if updated_at is not None else c_at

        cursor = conn.execute(
            """
            SELECT session_id, label, created_at, updated_at
            FROM sessions
            WHERE session_id = ?;
            """,
            (str(session_id),),
        )
        row = cursor.fetchone()
        if row is None:
            conn.execute(
                """
                INSERT INTO sessions (session_id, label, created_at, updated_at)
                VALUES (?, ?, ?, ?);
                """,
                (str(session_id), str(label) if label is not None else None, c_at, u_at),
            )
            final_label = label
            final_c_at = c_at
            final_u_at = u_at
        else:
            final_label = str(label) if label is not None else row["label"]
            final_c_at = row["created_at"]
            final_u_at = max(row["updated_at"], u_at)
            conn.execute(
                """
                UPDATE sessions
                SET label = ?, updated_at = ?
                WHERE session_id = ?;
                """,
                (final_label, final_u_at, str(session_id)),
            )

        if should_close:
            conn.commit()

        return SessionRecord(
            session_id=str(session_id),
            label=final_label,
            created_at=final_c_at,
            updated_at=final_u_at,
        )
    finally:
        if should_close:
            conn.close()


def link_session_run(
    session_id: str,
    run_id: str,
    created_at: int | None = None,
    db_path: str | Path | sqlite3.Connection | None = None,
) -> None:
    """Link a pipeline run to a session in SQLite storage."""
    should_close = False
    if isinstance(db_path, sqlite3.Connection):
        conn = db_path
    else:
        init_db(db_path)
        conn = get_connection(db_path)
        should_close = True
    try:
        now_ms = int(time.time() * 1000)
        c_at = int(created_at) if created_at is not None else now_ms

        # Ensure session row exists
        upsert_session(session_id, created_at=c_at, updated_at=c_at, db_path=conn)

        conn.execute(
            """
            INSERT OR IGNORE INTO session_runs (session_id, run_id, created_at)
            VALUES (?, ?, ?);
            """,
            (str(session_id), str(run_id), c_at),
        )
        conn.execute(
            """
            UPDATE sessions
            SET updated_at = MAX(updated_at, ?)
            WHERE session_id = ?;
            """,
            (c_at, str(session_id)),
        )

        if should_close:
            conn.commit()
    finally:
        if should_close:
            conn.close()


def get_session_runs(
    session_id: str,
    db_path: str | Path | sqlite3.Connection | None = None,
) -> list[dict[str, Any]]:
    """Retrieve ordered chronological member runs for a session."""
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
            SELECT 
                sr.run_id,
                sr.created_at,
                MIN(s.start_time) as min_start,
                MAX(s.end_time) as max_end,
                COUNT(s.span_id) as span_count,
                SUM(CASE WHEN s.status = 'ERROR' THEN 1 ELSE 0 END) as error_count
            FROM session_runs sr
            LEFT JOIN spans s ON (s.run_id = sr.run_id OR s.trace_id = sr.run_id)
            WHERE sr.session_id = ?
            GROUP BY sr.run_id, sr.created_at
            ORDER BY sr.created_at ASC, min_start ASC;
            """,
            (str(session_id),),
        )
        rows = cursor.fetchall()
        runs: list[dict[str, Any]] = []
        for r in rows:
            span_count = r["span_count"] or 0
            min_start = r["min_start"]
            max_end = r["max_end"]
            error_count = r["error_count"] or 0

            if span_count > 0 and min_start is not None:
                start_time = min_start
                end_time = max_end
                duration_ms = (
                    round((max_end - min_start) / 1_000_000, 3)
                    if (min_start is not None and max_end is not None and max_end >= min_start)
                    else 0.0
                )
            else:
                start_time = r["created_at"] * 1_000_000
                end_time = None
                duration_ms = 0.0

            status_str = "ERROR" if error_count > 0 else "OK"

            runs.append({
                "run_id": r["run_id"],
                "start_time": start_time,
                "end_time": end_time,
                "duration_ms": duration_ms,
                "status": status_str,
                "span_count": span_count,
                "created_at": r["created_at"],
            })
        return runs
    finally:
        if should_close:
            conn.close()


def get_session(
    session_id: str,
    db_path: str | Path | sqlite3.Connection | None = None,
) -> SessionRecord | None:
    """Retrieve a session by ID including member runs and turn count."""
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
            SELECT session_id, label, created_at, updated_at
            FROM sessions
            WHERE session_id = ?;
            """,
            (str(session_id),),
        )
        row = cursor.fetchone()
        if row is None:
            return None
        runs = get_session_runs(session_id, db_path=conn)
        return SessionRecord(
            session_id=row["session_id"],
            label=row["label"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            turn_count=len(runs),
            runs=runs,
        )
    finally:
        if should_close:
            conn.close()


def list_sessions(
    db_path: str | Path | sqlite3.Connection | None = None,
) -> list[SessionRecord]:
    """Retrieve all sessions ordered by updated_at descending."""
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
            SELECT 
                s.session_id, 
                s.label, 
                s.created_at, 
                s.updated_at,
                COUNT(sr.run_id) as turn_count
            FROM sessions s
            LEFT JOIN session_runs sr ON s.session_id = sr.session_id
            GROUP BY s.session_id, s.label, s.created_at, s.updated_at
            ORDER BY s.updated_at DESC, s.created_at DESC;
            """
        )
        rows = cursor.fetchall()
        return [
            SessionRecord(
                session_id=r["session_id"],
                label=r["label"],
                created_at=r["created_at"],
                updated_at=r["updated_at"],
                turn_count=r["turn_count"] or 0,
                runs=[],
            )
            for r in rows
        ]
    finally:
        if should_close:
            conn.close()


def get_setting(
    key: str,
    default: str | None = None,
    db_path: str | Path | sqlite3.Connection | None = None,
) -> str | None:
    """Retrieve a setting value from SQLite settings table."""
    should_close = False
    if isinstance(db_path, sqlite3.Connection):
        conn = db_path
    else:
        init_db(db_path)
        conn = get_connection(db_path)
        should_close = True
    try:
        cursor = conn.execute(
            "SELECT value FROM settings WHERE key = ?;",
            (str(key),),
        )
        row = cursor.fetchone()
        if row is not None:
            return row["value"]
        return default
    finally:
        if should_close:
            conn.close()


def set_setting(
    key: str,
    value: str,
    db_path: str | Path | sqlite3.Connection | None = None,
) -> None:
    """Upsert a setting key-value pair in SQLite settings table."""
    should_close = False
    if isinstance(db_path, sqlite3.Connection):
        conn = db_path
    else:
        init_db(db_path)
        conn = get_connection(db_path)
        should_close = True
    try:
        now_ms = int(time.time() * 1000)
        with conn:
            conn.execute(
                """
                INSERT INTO settings (key, value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    value = excluded.value,
                    updated_at = excluded.updated_at;
                """,
                (str(key), str(value), now_ms),
            )
    finally:
        if should_close:
            conn.close()


def get_all_settings(
    db_path: str | Path | sqlite3.Connection | None = None,
) -> dict[str, str]:
    """Retrieve all stored settings as a dictionary."""
    should_close = False
    if isinstance(db_path, sqlite3.Connection):
        conn = db_path
    else:
        init_db(db_path)
        conn = get_connection(db_path)
        should_close = True
    try:
        cursor = conn.execute("SELECT key, value FROM settings;")
        rows = cursor.fetchall()
        return {r["key"]: r["value"] for r in rows}
    finally:
        if should_close:
            conn.close()


# --- Full-Text Search Re-exports (Phase v0.6.3) ---
from agentloupe.search.indexer import (
    MAX_TOOL_OUTPUT_LENGTH,
    SearchResponse,
    SearchResult,
    ensure_search_index,
    index_decision_rationale,
    index_span,
    index_span_rows,
    index_spans,
    index_tool_call,
    reindex_all,
    sanitize_fts5_query,
    search,
)






