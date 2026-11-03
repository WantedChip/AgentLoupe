"""Run serialization schema and Pydantic models for AgentLoupe (v0.3.2)."""

from __future__ import annotations

import gzip
import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class SpanEventRecordExport(BaseModel):
    """Represents an OpenTelemetry span event in an exported run bundle."""

    model_config = ConfigDict(extra="allow")

    name: str
    timestamp: int
    attributes: dict[str, Any] = Field(default_factory=dict)


# Alias for convenience
SpanEventExport = SpanEventRecordExport


class SpanRecordExport(BaseModel):
    """Represents a captured OpenTelemetry span in an exported run bundle."""

    model_config = ConfigDict(extra="allow")

    trace_id: str
    span_id: str
    parent_span_id: str | None = None
    name: str
    kind: str = "INTERNAL"
    start_time: int
    end_time: int | None = None
    status: str = "UNSET"
    status_message: str | None = None
    resource: dict[str, Any] = Field(default_factory=dict)
    attributes: dict[str, Any] = Field(default_factory=dict)
    run_id: str
    events: list[SpanEventRecordExport] = Field(default_factory=list)


class CheckpointRecordExport(BaseModel):
    """Represents a state snapshot checkpoint record in an exported run bundle."""

    model_config = ConfigDict(extra="allow")

    checkpoint_id: str
    thread_id: str
    run_id: str
    parent_checkpoint_id: str | None = None
    checkpoint_ns: str = ""
    superstep_index: int = 0
    state_blob: str = "{}"
    metadata_json: str = "{}"
    checkpoint_json: str = "{}"
    created_at: int

    @property
    def state(self) -> Any:
        """Parsed state object from state_blob JSON."""
        try:
            return json.loads(self.state_blob)
        except Exception:
            return self.state_blob

    @property
    def metadata(self) -> dict[str, Any]:
        """Parsed metadata dictionary from metadata_json."""
        try:
            return json.loads(self.metadata_json)
        except Exception:
            return {}

    @property
    def checkpoint(self) -> dict[str, Any]:
        """Parsed raw checkpoint dictionary from checkpoint_json."""
        try:
            return json.loads(self.checkpoint_json)
        except Exception:
            return {}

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

    @classmethod
    def from_record(cls, record: Any) -> CheckpointRecordExport:
        """Construct from a CheckpointRecord, dict, or existing export model."""
        if isinstance(record, CheckpointRecordExport):
            return record

        if isinstance(record, dict):
            return cls(
                checkpoint_id=str(record["checkpoint_id"]),
                thread_id=str(record["thread_id"]),
                run_id=str(record["run_id"]),
                parent_checkpoint_id=record.get("parent_checkpoint_id"),
                checkpoint_ns=str(record.get("checkpoint_ns", "")),
                superstep_index=int(record.get("superstep_index", 0)),
                state_blob=str(record.get("state_blob", "{}")),
                metadata_json=str(record.get("metadata_json", "{}")),
                checkpoint_json=str(record.get("checkpoint_json", "{}")),
                created_at=int(record.get("created_at", 0)),
            )

        return cls(
            checkpoint_id=str(getattr(record, "checkpoint_id")),
            thread_id=str(getattr(record, "thread_id")),
            run_id=str(getattr(record, "run_id")),
            parent_checkpoint_id=getattr(record, "parent_checkpoint_id", None),
            checkpoint_ns=str(getattr(record, "checkpoint_ns", "")),
            superstep_index=int(getattr(record, "superstep_index", 0)),
            state_blob=str(getattr(record, "state_blob", "{}")),
            metadata_json=str(getattr(record, "metadata_json", "{}")),
            checkpoint_json=str(getattr(record, "checkpoint_json", "{}")),
            created_at=int(getattr(record, "created_at", 0)),
        )

    def to_record(self) -> Any:
        """Convert into a CheckpointRecord instance."""
        from agentloupe.storage.db import CheckpointRecord

        return CheckpointRecord(
            checkpoint_id=self.checkpoint_id,
            thread_id=self.thread_id,
            run_id=self.run_id,
            parent_checkpoint_id=self.parent_checkpoint_id,
            checkpoint_ns=self.checkpoint_ns,
            superstep_index=self.superstep_index,
            state_blob=self.state_blob,
            metadata_json=self.metadata_json,
            checkpoint_json=self.checkpoint_json,
            created_at=self.created_at,
        )


class DecisionRationaleRecordExport(BaseModel):
    """Represents a decision rationale record in an exported run bundle."""

    model_config = ConfigDict(extra="allow")

    span_id: str
    run_id: str
    node_name: str | None = None
    selected_edge: str | None = None
    reason: str | None = None
    confidence: float | None = None
    created_at: int = 0

    @classmethod
    def from_record(cls, record: Any) -> DecisionRationaleRecordExport:
        """Construct from a DecisionRationaleRecord, dict, or existing export model."""
        if isinstance(record, DecisionRationaleRecordExport):
            return record

        if isinstance(record, dict):
            return cls(
                span_id=str(record["span_id"]),
                run_id=str(record["run_id"]),
                node_name=record.get("node_name"),
                selected_edge=record.get("selected_edge"),
                reason=record.get("reason"),
                confidence=float(record["confidence"]) if record.get("confidence") is not None else None,
                created_at=int(record.get("created_at", 0)),
            )

        return cls(
            span_id=str(getattr(record, "span_id")),
            run_id=str(getattr(record, "run_id")),
            node_name=getattr(record, "node_name", None),
            selected_edge=getattr(record, "selected_edge", None),
            reason=getattr(record, "reason", None),
            confidence=float(getattr(record, "confidence")) if getattr(record, "confidence", None) is not None else None,
            created_at=int(getattr(record, "created_at", 0)),
        )

    def to_record(self) -> Any:
        """Convert into a DecisionRationaleRecord instance."""
        from agentloupe.storage.db import DecisionRationaleRecord

        return DecisionRationaleRecord(
            span_id=self.span_id,
            run_id=self.run_id,
            node_name=self.node_name,
            selected_edge=self.selected_edge,
            reason=self.reason,
            confidence=self.confidence,
            created_at=self.created_at,
        )


DecisionRationaleExport = DecisionRationaleRecordExport


class AnomalyFlagRecordExport(BaseModel):
    """Represents an anomaly flag record in an exported run bundle."""

    model_config = ConfigDict(extra="allow")

    id: str
    run_id: str
    flag_type: str
    severity: str
    detail_text: str
    span_id: str | None = None
    node_id: str | None = None
    metric_value: float | None = None
    threshold_value: float | None = None
    created_at: int = 0

    @classmethod
    def from_record(cls, record: Any) -> AnomalyFlagRecordExport:
        """Construct from an AnomalyFlagRecord, dict, or existing export model."""
        if isinstance(record, AnomalyFlagRecordExport):
            return record

        if isinstance(record, dict):
            return cls(
                id=str(record["id"]),
                run_id=str(record["run_id"]),
                flag_type=str(record["flag_type"]),
                severity=str(record["severity"]),
                detail_text=str(record["detail_text"]),
                span_id=record.get("span_id"),
                node_id=record.get("node_id"),
                metric_value=float(record["metric_value"]) if record.get("metric_value") is not None else None,
                threshold_value=float(record["threshold_value"]) if record.get("threshold_value") is not None else None,
                created_at=int(record.get("created_at", 0)),
            )

        return cls(
            id=str(getattr(record, "id")),
            run_id=str(getattr(record, "run_id")),
            flag_type=str(getattr(record, "flag_type")),
            severity=str(getattr(record, "severity")),
            detail_text=str(getattr(record, "detail_text")),
            span_id=getattr(record, "span_id", None),
            node_id=getattr(record, "node_id", None),
            metric_value=float(getattr(record, "metric_value")) if getattr(record, "metric_value", None) is not None else None,
            threshold_value=float(getattr(record, "threshold_value")) if getattr(record, "threshold_value", None) is not None else None,
            created_at=int(getattr(record, "created_at", 0)),
        )

    def to_record(self) -> Any:
        """Convert into an AnomalyFlagRecord instance."""
        from agentloupe.storage.db import AnomalyFlagRecord

        return AnomalyFlagRecord(
            id=self.id,
            run_id=self.run_id,
            span_id=self.span_id,
            node_id=self.node_id,
            flag_type=self.flag_type,
            severity=self.severity,
            detail_text=self.detail_text,
            metric_value=self.metric_value,
            threshold_value=self.threshold_value,
            created_at=self.created_at,
        )


AnomalyFlagExport = AnomalyFlagRecordExport


class McpServerExecutionExport(BaseModel):
    """Represents a server-side MCP tool execution span in an exported run bundle."""

    model_config = ConfigDict(extra="allow")

    span_id: str
    parent_span_id: str | None = None
    server_name: str | None = None
    tool_name: str
    arguments: Any = None
    result: Any = None
    status: str = "UNSET"
    status_message: str | None = None
    start_time: int = 0
    end_time: int | None = None
    duration_ms: float | None = None
    attributes: dict[str, Any] = Field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Convert into a JSON-compatible dictionary."""
        return self.model_dump(mode="json")


class McpToolCallExport(BaseModel):
    """Represents a client-side MCP tool call and its nested server execution(s)."""

    model_config = ConfigDict(extra="allow")

    call_id: str | None = None
    span_id: str
    parent_span_id: str | None = None
    server_name: str | None = None
    tool_name: str
    arguments: Any = None
    result: Any = None
    status: str = "UNSET"
    status_message: str | None = None
    start_time: int = 0
    end_time: int | None = None
    duration_ms: float | None = None
    attributes: dict[str, Any] = Field(default_factory=dict)
    server_execution: McpServerExecutionExport | None = None
    server_executions: list[McpServerExecutionExport] = Field(default_factory=list)

    def model_post_init(self, __context: Any) -> None:
        if self.call_id is None:
            self.call_id = self.span_id
        if self.server_execution is None and self.server_executions:
            self.server_execution = self.server_executions[0]
        elif self.server_execution is not None and not self.server_executions:
            self.server_executions = [self.server_execution]

    def to_dict(self) -> dict[str, Any]:
        """Convert into a JSON-compatible dictionary."""
        return self.model_dump(mode="json")


class RunMetadata(BaseModel):
    """Metadata describing a recorded run execution."""

    model_config = ConfigDict(extra="allow")

    run_id: str = ""
    framework: str | None = None
    start_time: int | None = None
    end_time: int | None = None
    duration_ms: float | None = None
    total_spans: int = 0
    total_checkpoints: int = 0
    total_rationales: int = 0
    total_anomalies: int = 0
    total_mcp_calls: int = 0
    bundle_size_bytes: int | None = None
    labels: dict[str, Any] = Field(default_factory=dict)
    thread_id: str | None = None
    agentloupe_version: str | None = None
    timing_statistics: dict[str, Any] = Field(default_factory=dict)


class RunBundle(BaseModel):
    """Portable, self-contained run bundle (.loupe.json / bundle.json).

    Schema Version 1.0 represents a self-contained offline snapshot of a complete
    execution run, carrying everything needed to fully re-render the run offline
    (in timeline, state inspector, and graph views) with zero database queries.

    Payload Content Assumptions:
        The bundle format assumes text-only content for all telemetry payloads
        (prompts, completions, tool arguments, outputs, rationales, checkpoints).
        Binary attachments (images, raw audio/video files) are explicitly out of
        scope for schema version 1.0.
    """

    model_config = ConfigDict(extra="allow")

    export_schema_version: str = "1.0"
    format_version: str = "1.0"
    run_id: str
    exported_at: str
    bundle_size_bytes: int = 0
    run_metadata: RunMetadata = Field(default_factory=RunMetadata)
    spans: list[SpanRecordExport] = Field(default_factory=list)
    checkpoints: list[CheckpointRecordExport] = Field(default_factory=list)
    rationales: list[DecisionRationaleRecordExport] = Field(default_factory=list)
    anomalies: list[AnomalyFlagRecordExport] = Field(default_factory=list)
    mcp_calls: list[McpToolCallExport] = Field(default_factory=list)

    def to_dict(self, deterministic: bool = True) -> dict[str, Any]:
        """Convert RunBundle to a dictionary, optionally deterministically ordered."""
        data = self.model_dump(mode="json")
        if deterministic:
            if "spans" in data and isinstance(data["spans"], list):
                data["spans"] = sorted(
                    data["spans"],
                    key=lambda s: (s.get("start_time", 0) or 0, s.get("span_id", "") or ""),
                )
            if "checkpoints" in data and isinstance(data["checkpoints"], list):
                data["checkpoints"] = sorted(
                    data["checkpoints"],
                    key=lambda c: (
                        c.get("superstep_index", 0) or 0,
                        c.get("created_at", 0) or 0,
                        c.get("checkpoint_id", "") or "",
                    ),
                )
            if "rationales" in data and isinstance(data["rationales"], list):
                data["rationales"] = sorted(
                    data["rationales"],
                    key=lambda r: (
                        r.get("created_at", 0) or 0,
                        r.get("span_id", "") or "",
                    ),
                )
            if "anomalies" in data and isinstance(data["anomalies"], list):
                data["anomalies"] = sorted(
                    data["anomalies"],
                    key=lambda a: (
                        a.get("created_at", 0) or 0,
                        a.get("id", "") or "",
                    ),
                )
            if "mcp_calls" in data and isinstance(data["mcp_calls"], list):
                data["mcp_calls"] = sorted(
                    data["mcp_calls"],
                    key=lambda m: (
                        m.get("start_time", 0) or 0,
                        m.get("span_id", "") or "",
                    ),
                )
        return data

    def to_json(self, deterministic: bool = True, indent: int | None = 2) -> str:
        """Serialize the RunBundle to a JSON string.

        When deterministic is True, dictionary keys are sorted recursively and
        list items are ordered deterministically to guarantee byte-identical
        reproducibility across runs.
        """
        data = self.to_dict(deterministic=deterministic)
        if deterministic:
            return json.dumps(data, indent=indent, sort_keys=True, ensure_ascii=False) + "\n"
        return json.dumps(data, indent=indent, ensure_ascii=False)

    def to_file(
        self,
        dest_path: str | Path,
        compress: bool = False,
        deterministic: bool = True,
        indent: int | None = 2,
    ) -> Path:
        """Write the bundle to a file on disk (.loupe.json or .loupe.json.gz)."""
        path = Path(dest_path)
        should_compress = compress or str(path).endswith(".gz")
        if should_compress and not str(path).endswith(".gz"):
            path = path.with_name(path.name + ".gz")
        path.parent.mkdir(parents=True, exist_ok=True)
        content = self.to_json(deterministic=deterministic, indent=indent)
        if should_compress:
            path.write_bytes(gzip.compress(content.encode("utf-8"), mtime=0.0))
        else:
            path.write_text(content, encoding="utf-8")
        return path

    @classmethod
    def from_file(cls, source_path_or_bytes: str | Path | bytes) -> RunBundle:
        """Load a RunBundle from a file path or raw bytes, auto-detecting gzip compression."""
        from agentloupe.replay.export import load_run_bundle

        return load_run_bundle(source_path_or_bytes)
