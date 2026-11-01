"""Lazy-starting local server SpanExporter for AgentLoupe."""

from __future__ import annotations

import logging
from pathlib import Path
import threading
from typing import Sequence

from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.sdk.trace.export import SpanExporter, SpanExportResult

from agentloupe.server.launcher import ensure_server_running

logger = logging.getLogger(__name__)


class LazyServerSpanExporter(SpanExporter):
    """OpenTelemetry SpanExporter that ensures the AgentLoupe local server is running and exports via OTLP/HTTP."""

    def __init__(
        self,
        endpoint: str | None = None,
        db_path: str | Path | None = None,
        timeout: float = 10.0,
    ) -> None:
        self.endpoint = endpoint
        self.db_path = db_path
        self.timeout = timeout
        self._exporter: OTLPSpanExporter | None = None
        self._lock = threading.Lock()
        self._is_shutdown = False

    def _get_or_create_exporter(self) -> OTLPSpanExporter:
        if self._exporter is not None:
            return self._exporter

        with self._lock:
            if self._exporter is not None:
                return self._exporter

            if self.endpoint:
                url = self.endpoint
            else:
                port, base_url = ensure_server_running(
                    db_path=self.db_path,
                    timeout=self.timeout,
                )
                url = f"{base_url}/v1/traces"

            self._exporter = OTLPSpanExporter(endpoint=url)
            return self._exporter

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        """Export finished spans via OTLP/HTTP to the local AgentLoupe server."""
        if self._is_shutdown:
            logger.warning("Attempted to export spans after LazyServerSpanExporter shutdown.")
            return SpanExportResult.FAILURE

        if not spans:
            return SpanExportResult.SUCCESS

        try:
            exporter = self._get_or_create_exporter()
            res = exporter.export(spans)
            if res == SpanExportResult.SUCCESS:
                return res
            # Attempt one re-connect if export failed
            self._reset_exporter()
            exporter = self._get_or_create_exporter()
            return exporter.export(spans)
        except Exception as exc:
            logger.warning("Error exporting spans over OTLP/HTTP (%s). Retrying once...", exc)
            try:
                self._reset_exporter()
                exporter = self._get_or_create_exporter()
                return exporter.export(spans)
            except Exception as retry_exc:
                logger.exception("Retry exporting spans failed: %s", retry_exc)
                return SpanExportResult.FAILURE

    def _reset_exporter(self) -> None:
        with self._lock:
            if self._exporter is not None:
                try:
                    self._exporter.shutdown()
                except Exception:
                    pass
                self._exporter = None

    def shutdown(self) -> None:
        """Shutdown underlying OTLP HTTP exporter."""
        with self._lock:
            if not self._is_shutdown:
                self._is_shutdown = True
                if self._exporter is not None:
                    try:
                        self._exporter.shutdown()
                    except Exception:
                        pass
                    self._exporter = None

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        """Flush any pending spans."""
        if self._exporter is not None:
            return self._exporter.force_flush(timeout_millis)
        return True
