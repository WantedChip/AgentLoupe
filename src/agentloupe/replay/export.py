"""Run bundle extraction and file export/import for AgentLoupe (v0.3.2)."""

from __future__ import annotations

from datetime import datetime, timezone
import gzip
import json
import logging
from pathlib import Path
from typing import Any

from agentloupe._version import __version__
from agentloupe.replay.schema import (
    AnomalyFlagRecordExport,
    CheckpointRecordExport,
    DecisionRationaleRecordExport,
    RunBundle,
    RunMetadata,
    SpanEventRecordExport,
    SpanRecordExport,
)
from agentloupe.storage.db import (
    get_anomaly_flags_for_run,
    get_checkpoints,
    get_checkpoints_for_thread,
    get_connection,
    get_decision_rationales_for_run,
    init_db,
)

logger = logging.getLogger(__name__)


def build_run_bundle(
    run_id: str,
    db_path: str | Path | None = None,
    exported_at: str | None = None,
) -> RunBundle:
    """Query SQLite storage and assemble a self-contained RunBundle for run_id.

    Args:
        run_id: Target execution run ID (or root trace ID).
        db_path: Optional custom path to SQLite database.
        exported_at: Optional fixed ISO 8601 timestamp string. If None, derived
            deterministically from the latest timestamp in the run's data.

    Returns:
        Fully populated RunBundle instance.
    """
    from agentloupe.export.bundle import build_export_bundle

    return build_export_bundle(run_id, db_path=db_path, exported_at=exported_at)


def export_run(
    run_id: str,
    dest_path: str | Path,
    compress: bool = False,
    db_path: str | Path | None = None,
    exported_at: str | None = None,
) -> Path:
    """Export a run from SQLite to a deterministic .loupe.json (or .loupe.json.gz) file.

    Args:
        run_id: Execution run ID to export.
        dest_path: Destination file or directory path.
        compress: If True, writes a gzip-compressed (.loupe.json.gz) bundle.
        db_path: Optional custom SQLite database path.
        exported_at: Optional fixed export timestamp for reproducibility.

    Returns:
        The Path of the written export file.
    """
    bundle = build_run_bundle(run_id, db_path=db_path, exported_at=exported_at)
    dest = Path(dest_path)

    if dest.is_dir() or str(dest_path).endswith("/") or str(dest_path).endswith("\\"):
        ext = ".loupe.json.gz" if compress else ".loupe.json"
        dest = dest / f"{run_id}{ext}"

    return bundle.to_file(dest, compress=compress, deterministic=True)


def load_run_bundle(source_path_or_bytes: str | Path | bytes) -> RunBundle:
    """Load and parse a RunBundle from a file path or raw bytes.

    Transparently detects and decompresses gzip format (.loupe.json.gz)
    via magic bytes (0x1f 0x8b) or file extension.

    Args:
        source_path_or_bytes: Path to .loupe.json/.loupe.json.gz or raw bytes.

    Returns:
        Validated RunBundle object.
    """
    if isinstance(source_path_or_bytes, (str, Path)):
        raw_bytes = Path(source_path_or_bytes).read_bytes()
    else:
        raw_bytes = bytes(source_path_or_bytes)

    # Transparent gzip detection via magic header bytes
    if len(raw_bytes) >= 2 and raw_bytes[:2] == b"\x1f\x8b":
        decompressed = gzip.decompress(raw_bytes)
        return RunBundle.model_validate_json(decompressed)

    return RunBundle.model_validate_json(raw_bytes)
