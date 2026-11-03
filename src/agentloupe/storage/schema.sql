-- AgentLoupe Core SQLite Schema
-- Phase v0.1.1 Foundation

CREATE TABLE IF NOT EXISTS spans (
    trace_id TEXT NOT NULL,
    span_id TEXT NOT NULL PRIMARY KEY,
    parent_span_id TEXT,
    name TEXT NOT NULL,
    kind TEXT NOT NULL,
    start_time INTEGER NOT NULL,
    end_time INTEGER,
    status TEXT NOT NULL,
    status_message TEXT,
    resource_json TEXT NOT NULL DEFAULT '{}',
    attributes_json TEXT NOT NULL DEFAULT '{}',
    -- Generated Virtual Columns for high-frequency GenAI attribute querying
    gen_ai_model TEXT GENERATED ALWAYS AS (json_extract(attributes_json, '$."gen_ai.request.model"')) VIRTUAL,
    gen_ai_operation_name TEXT GENERATED ALWAYS AS (json_extract(attributes_json, '$."gen_ai.operation.name"')) VIRTUAL,
    gen_ai_system TEXT GENERATED ALWAYS AS (json_extract(attributes_json, '$."gen_ai.system"')) VIRTUAL,
    run_id TEXT GENERATED ALWAYS AS (COALESCE(json_extract(attributes_json, '$."agentloupe.run_id"'), trace_id)) VIRTUAL
);

CREATE INDEX IF NOT EXISTS idx_spans_trace_id ON spans(trace_id);
CREATE INDEX IF NOT EXISTS idx_spans_parent_span_id ON spans(parent_span_id);
CREATE INDEX IF NOT EXISTS idx_spans_start_time ON spans(start_time);
CREATE INDEX IF NOT EXISTS idx_spans_gen_ai_model ON spans(gen_ai_model);
CREATE INDEX IF NOT EXISTS idx_spans_gen_ai_operation ON spans(gen_ai_operation_name);
CREATE INDEX IF NOT EXISTS idx_spans_gen_ai_system ON spans(gen_ai_system);
CREATE INDEX IF NOT EXISTS idx_spans_run_id ON spans(run_id);

CREATE TABLE IF NOT EXISTS span_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    span_id TEXT NOT NULL,
    name TEXT NOT NULL,
    timestamp INTEGER NOT NULL,
    attributes_json TEXT NOT NULL DEFAULT '{}',
    FOREIGN KEY (span_id) REFERENCES spans(span_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_span_events_span_id ON span_events(span_id);
CREATE INDEX IF NOT EXISTS idx_span_events_timestamp ON span_events(timestamp);

-- Phase v0.3.1 Foundation: LangGraph State Checkpoint Capture
CREATE TABLE IF NOT EXISTS checkpoints (
    checkpoint_id TEXT NOT NULL,
    thread_id TEXT NOT NULL,
    run_id TEXT NOT NULL,
    parent_checkpoint_id TEXT,
    checkpoint_ns TEXT NOT NULL DEFAULT '',
    superstep_index INTEGER NOT NULL DEFAULT 0,
    state_blob TEXT NOT NULL,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    checkpoint_json TEXT NOT NULL DEFAULT '{}',
    created_at INTEGER NOT NULL,
    PRIMARY KEY (thread_id, checkpoint_ns, checkpoint_id)
);

CREATE INDEX IF NOT EXISTS idx_checkpoints_run_id ON checkpoints(run_id);
CREATE INDEX IF NOT EXISTS idx_checkpoints_thread_id ON checkpoints(thread_id);
CREATE INDEX IF NOT EXISTS idx_checkpoints_superstep ON checkpoints(run_id, superstep_index);
CREATE INDEX IF NOT EXISTS idx_checkpoints_created_at ON checkpoints(created_at);

-- Phase v0.4.1 Foundation: Decision Rationale Capture & Storage
CREATE TABLE IF NOT EXISTS decision_rationale (
    span_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    node_name TEXT,
    selected_edge TEXT,
    reason TEXT,
    confidence REAL,
    created_at INTEGER
);

CREATE INDEX IF NOT EXISTS idx_decision_rationale_run_id ON decision_rationale(run_id);
CREATE INDEX IF NOT EXISTS idx_decision_rationale_created_at ON decision_rationale(created_at);

-- Phase v0.4.2 Foundation: Baseline Statistics Engine (Welford's Online Algorithm)
CREATE TABLE IF NOT EXISTS node_baseline_stats (
    node_id TEXT NOT NULL,
    metric TEXT NOT NULL,
    sample_count INTEGER NOT NULL DEFAULT 0,
    running_mean REAL NOT NULL DEFAULT 0.0,
    running_m2 REAL NOT NULL DEFAULT 0.0,
    updated_at INTEGER NOT NULL,
    PRIMARY KEY (node_id, metric)
);

CREATE INDEX IF NOT EXISTS idx_node_baseline_stats_updated_at ON node_baseline_stats(updated_at);

-- Phase v0.4.3 Foundation: Anomaly Flags (Statistical Spikes & Runaway Loops)
CREATE TABLE IF NOT EXISTS anomaly_flags (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    span_id TEXT,
    node_id TEXT,
    flag_type TEXT NOT NULL,
    severity TEXT NOT NULL,
    detail_text TEXT NOT NULL,
    metric_value REAL,
    threshold_value REAL,
    created_at INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_anomaly_flags_run_id ON anomaly_flags(run_id);
CREATE INDEX IF NOT EXISTS idx_anomaly_flags_flag_type ON anomaly_flags(flag_type);
CREATE INDEX IF NOT EXISTS idx_anomaly_flags_created_at ON anomaly_flags(created_at);

-- Phase v0.5.3 Foundation: Session / Conversation Grouping
CREATE TABLE IF NOT EXISTS sessions (
    session_id TEXT PRIMARY KEY,
    label TEXT,
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_sessions_updated_at ON sessions(updated_at);

CREATE TABLE IF NOT EXISTS session_runs (
    session_id TEXT NOT NULL,
    run_id TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    PRIMARY KEY (session_id, run_id),
    FOREIGN KEY (session_id) REFERENCES sessions(session_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_session_runs_session_id ON session_runs(session_id);
CREATE INDEX IF NOT EXISTS idx_session_runs_created_at ON session_runs(created_at);

-- Phase v0.5.4 Foundation: Settings Storage (PII Redaction & System Preferences)
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at INTEGER NOT NULL
);

-- Phase v0.6.3 Foundation: Full-Text Search (SQLite FTS5 + Okapi BM25)
CREATE VIRTUAL TABLE IF NOT EXISTS search_index USING fts5(
    run_id UNINDEXED,
    span_id UNINDEXED,
    category UNINDEXED,
    name,
    content
);

-- Triggers for real-time synchronization of decision_rationale into search_index
CREATE TRIGGER IF NOT EXISTS trg_decision_rationale_search_insert AFTER INSERT ON decision_rationale
BEGIN
    DELETE FROM search_index WHERE span_id = new.span_id AND category = 'rationale';
    INSERT INTO search_index (run_id, span_id, category, name, content)
    VALUES (new.run_id, new.span_id, 'rationale', coalesce(new.node_name, 'rationale'), coalesce(new.reason, ''));
END;

CREATE TRIGGER IF NOT EXISTS trg_decision_rationale_search_update AFTER UPDATE ON decision_rationale
BEGIN
    DELETE FROM search_index WHERE span_id = old.span_id AND category = 'rationale';
    INSERT INTO search_index (run_id, span_id, category, name, content)
    VALUES (new.run_id, new.span_id, 'rationale', coalesce(new.node_name, 'rationale'), coalesce(new.reason, ''));
END;

CREATE TRIGGER IF NOT EXISTS trg_decision_rationale_search_delete AFTER DELETE ON decision_rationale
BEGIN
    DELETE FROM search_index WHERE span_id = old.span_id AND category = 'rationale';
END;

-- Clean up search index entries when a span is deleted
CREATE TRIGGER IF NOT EXISTS trg_spans_search_delete AFTER DELETE ON spans
BEGIN
    DELETE FROM search_index WHERE span_id = old.span_id;
END;





