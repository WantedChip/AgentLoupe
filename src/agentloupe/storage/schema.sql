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
