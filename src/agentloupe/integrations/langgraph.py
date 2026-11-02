"""LangGraph integration for AgentLoupe.

Provides an OpenTelemetry-native callback handler that captures graph runs,
node executions, nested LLM calls, and tool invocations as correctly-nested
OTel spans adhering to OpenTelemetry GenAI semantic conventions.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import logging
import os
from pathlib import Path
import threading
import time
from typing import Any
from uuid import UUID

from langchain_core.callbacks.base import BaseCallbackHandler
from opentelemetry import context, trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.trace import StatusCode

from agentloupe._version import __version__
from agentloupe.capture.rationale import extract_decision_rationale
from agentloupe.otel.provider import get_tracer
from agentloupe.otel.semconv import (
    AGENTLOUPE_DECISION_CONFIDENCE,
    AGENTLOUPE_DECISION_REASON,
    AGENTLOUPE_DECISION_SELECTED_EDGE,
    AGENTLOUPE_NODE_NAME,
    AGENTLOUPE_RUN_ID,
    AGENTLOUPE_SUBGRAPH,
    AGENTLOUPE_TTFT_MS,
    GEN_AI_CONTENT_BATCH,
    GEN_AI_CONTENT_CHUNK_PROGRESS,
    GEN_AI_CONTENT_COMPLETION,
    GEN_AI_CONTENT_FIRST_CHUNK,
    GEN_AI_CONTENT_PROMPT,
    GEN_AI_OPERATION_NAME,
    GEN_AI_REQUEST_MAX_TOKENS,
    GEN_AI_REQUEST_MODEL,
    GEN_AI_REQUEST_TEMPERATURE,
    GEN_AI_RESPONSE_TIME_TO_FIRST_TOKEN_MS,
    GEN_AI_SYSTEM,
    GEN_AI_USAGE_INPUT_TOKENS,
    GEN_AI_USAGE_OUTPUT_TOKENS,
    GEN_AI_USAGE_TOTAL_TOKENS,
    GenAiOperationName,
    GenAiSystem,
)

logger = logging.getLogger(__name__)

MAX_PAYLOAD_SIZE = 64 * 1024  # 64 KB truncation guard per field
ENV_CAPTURE_PAYLOADS = "AGENTLOUPE_CAPTURE_PAYLOADS"

# Global thread_id <-> run_id registry to link LangGraph checkpoints and OTel spans
_THREAD_TO_RUN_MAP: dict[str, str] = {}
_RUN_TO_THREAD_MAP: dict[str, str] = {}
_MAP_LOCK = threading.Lock()


def register_thread_run(thread_id: str, run_id: str) -> None:
    """Register mapping from LangGraph thread_id to AgentLoupe run_id."""
    with _MAP_LOCK:
        _THREAD_TO_RUN_MAP[thread_id] = run_id
        _RUN_TO_THREAD_MAP[run_id] = thread_id


def get_run_id_for_thread(thread_id: str) -> str | None:
    """Retrieve the active AgentLoupe run_id for a given LangGraph thread_id."""
    with _MAP_LOCK:
        return _THREAD_TO_RUN_MAP.get(thread_id)


def get_thread_id_for_run(run_id: str) -> str | None:
    """Retrieve the LangGraph thread_id mapped to an AgentLoupe run_id."""
    with _MAP_LOCK:
        return _RUN_TO_THREAD_MAP.get(run_id)


def clear_thread_run_mappings() -> None:
    """Clear all thread_id <-> run_id mappings."""
    with _MAP_LOCK:
        _THREAD_TO_RUN_MAP.clear()
        _RUN_TO_THREAD_MAP.clear()



def _json_default(obj: Any) -> Any:
    """Safe serializer for non-standard objects, Pydantic models, and messages."""
    if hasattr(obj, "model_dump") and callable(obj.model_dump):
        try:
            return obj.model_dump()
        except Exception:
            pass
    if hasattr(obj, "dict") and callable(obj.dict):
        try:
            return obj.dict()
        except Exception:
            pass
    if hasattr(obj, "to_dict") and callable(obj.to_dict):
        try:
            return obj.to_dict()
        except Exception:
            pass
    if hasattr(obj, "value"):
        return obj.value
    if isinstance(obj, (set, frozenset, tuple)):
        return list(obj)
    if isinstance(obj, (bytes, bytearray)):
        return obj.decode("utf-8", errors="replace")
    return str(obj)


def _serialize_and_truncate(data: Any, max_len: int = MAX_PAYLOAD_SIZE) -> str:
    """Serialize data to JSON with 64 KB truncation guard."""
    try:
        s = json.dumps(data, ensure_ascii=False, default=_json_default)
    except Exception:
        s = str(data)
    if len(s) > max_len:
        return s[:max_len] + "... [TRUNCATED]"
    return s


@dataclass
class _RunSpanRecord:
    span: trace.Span
    context: context.Context
    parent_run_id: str | None
    token: object | None
    root_run_id: str
    node_name: str | None = None
    start_time: float = field(default_factory=time.perf_counter)
    token_count: int = 0
    stream_chunks: list[str] = field(default_factory=list)
    last_batch_time: float = field(default_factory=time.perf_counter)
    last_batch_token_index: int = 0
    first_token_time: float | None = None


class AgentLoupeCallbackHandler(BaseCallbackHandler):
    """OpenTelemetry callback handler for LangGraph and LangChain pipelines.

    Translates Pregel graph executions, node steps, LLM calls, and tool invocations
    into an explicitly nested OpenTelemetry span tree.
    """

    def __init__(
        self,
        tracer: trace.Tracer | None = None,
        tracer_provider: TracerProvider | None = None,
        capture_payloads: bool | None = None,
    ) -> None:
        super().__init__()
        if tracer is not None:
            self.tracer = tracer
        elif tracer_provider is not None:
            self.tracer = tracer_provider.get_tracer("agentloupe.langgraph", __version__)
        else:
            self.tracer = get_tracer("agentloupe.langgraph")

        if capture_payloads is not None:
            self.capture_payloads = capture_payloads
        else:
            env_val = os.environ.get(ENV_CAPTURE_PAYLOADS, "true").strip().lower()
            self.capture_payloads = env_val not in ("0", "false", "no", "off")

        self._runs: dict[str, _RunSpanRecord] = {}
        self._parent_map: dict[str, str] = {}
        self._completed_contexts: dict[str, tuple[context.Context, str, str]] = {}
        self._lock = threading.Lock()

    def _resolve_parent_context(
        self, parent_key: str | None
    ) -> tuple[context.Context | None, str | None]:
        """Recursively resolve parent OTel context and root_run_id across arbitrary nesting depth."""
        if parent_key is None:
            return None, None

        # 1. Direct active run
        if parent_key in self._runs:
            rec = self._runs[parent_key]
            return rec.context, rec.root_run_id

        # 2. Completed run contexts
        if parent_key in self._completed_contexts:
            ctx, root_run_id, _ = self._completed_contexts[parent_key]
            return ctx, root_run_id

        # 3. Walk parent map recursively
        curr = parent_key
        visited: set[str] = set()
        while curr in self._parent_map and curr not in visited:
            visited.add(curr)
            curr = self._parent_map[curr]
            if curr in self._runs:
                rec = self._runs[curr]
                return rec.context, rec.root_run_id
            if curr in self._completed_contexts:
                ctx, root_run_id, _ = self._completed_contexts[curr]
                return ctx, root_run_id

        # 4. Fallback to ambient active OTel span
        ambient_span = trace.get_current_span()
        if ambient_span and ambient_span.get_span_context().is_valid:
            ctx = context.get_current()
            trace_id_hex = format(ambient_span.get_span_context().trace_id, "032x")
            return ctx, trace_id_hex

        return None, None

    def _record_completed_context(self, run_key: str, record: _RunSpanRecord) -> None:
        """Cache completed run context for descendant lookups while bounding memory."""
        try:
            span_id_hex = format(record.span.get_span_context().span_id, "016x")
            self._completed_contexts[run_key] = (record.context, record.root_run_id, span_id_hex)
            if len(self._completed_contexts) > 5000:
                oldest_keys = list(self._completed_contexts.keys())[:1000]
                for k in oldest_keys:
                    self._completed_contexts.pop(k, None)
        except Exception:
            pass

    def close(self, error: BaseException | None = None) -> None:
        """Close all active/unclosed spans managed by this handler.

        Ensures no orphaned spans remain unclosed on pipeline abortion or shutdown.
        """
        with self._lock:
            remaining = list(self._runs.items())
            self._runs.clear()

        for k, rec in remaining:
            try:
                if error is not None:
                    rec.span.set_status(StatusCode.ERROR, description=str(error))
                    rec.span.record_exception(error)
                else:
                    rec.span.set_status(
                        StatusCode.ERROR,
                        description="Unclosed span closed on handler shutdown",
                    )
            finally:
                try:
                    rec.span.end()
                finally:
                    self._record_completed_context(k, rec)
                    if rec.token is not None:
                        try:
                            context.detach(rec.token)
                        except Exception:
                            pass

    def __enter__(self) -> AgentLoupeCallbackHandler:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: Any,
    ) -> None:
        if exc_val is not None:
            self.close(error=exc_val)
        else:
            self.close()

    def on_chain_start(
        self,
        serialized: dict[str, Any] | None,
        inputs: dict[str, Any] | None,
        *,
        run_id: UUID,
        parent_run_id: UUID | None = None,
        tags: list[str] | None = None,
        metadata: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> None:
        """Invoked when a chain, graph, or node starts running."""
        span = None
        token = None
        try:
            run_key = str(run_id)
            parent_key = str(parent_run_id) if parent_run_id is not None else None

            # Determine node vs root graph vs subgraph / generic chain
            node_name = None
            if metadata and "langgraph_node" in metadata and kwargs.get("name") != "LangGraph":
                node_name = str(metadata["langgraph_node"])
            elif parent_key is not None and kwargs.get("name") and kwargs.get("name") != "LangGraph":
                node_name = str(kwargs.get("name"))

            # Determine thread_id if available in metadata or config
            thread_id = None
            if metadata and hasattr(metadata, "get"):
                thread_id = metadata.get("thread_id")
            if thread_id is None:
                cfg = kwargs.get("config")
                if isinstance(cfg, dict):
                    configurable = cfg.get("configurable")
                    if isinstance(configurable, dict):
                        thread_id = configurable.get("thread_id")

            with self._lock:
                if parent_key is not None:
                    self._parent_map[run_key] = parent_key

                # Check explicit run_id from config
                explicit_run_id = None
                cfg = kwargs.get("config")
                if isinstance(cfg, dict):
                    if cfg.get("run_id"):
                        explicit_run_id = str(cfg["run_id"])
                    elif isinstance(cfg.get("configurable"), dict) and cfg["configurable"].get("run_id"):
                        explicit_run_id = str(cfg["configurable"]["run_id"])

                parent_ctx, root_run_id = self._resolve_parent_context(parent_key)
                if root_run_id is None:
                    if explicit_run_id:
                        root_run_id = explicit_run_id
                    else:
                        root_run_id = parent_key or run_key

                if thread_id is not None:
                    thread_id_str = str(thread_id)
                    register_thread_run(thread_id_str, root_run_id)
                else:
                    thread_id_str = get_thread_id_for_run(root_run_id)

                if node_name:
                    span_name = node_name
                elif parent_key is None:
                    span_name = kwargs.get("name") or "LangGraph"
                else:
                    span_name = kwargs.get("name") or (serialized.get("name") if serialized else "chain")

                if parent_ctx is not None:
                    span = self.tracer.start_span(span_name, context=parent_ctx)
                    span_ctx = trace.set_span_in_context(span, parent_ctx)
                else:
                    root_ctx = trace.set_span_in_context(trace.INVALID_SPAN, context.Context())
                    span = self.tracer.start_span(span_name, context=root_ctx)
                    span_ctx = trace.set_span_in_context(span, root_ctx)

                try:
                    token = context.attach(span_ctx)
                except Exception:
                    token = None

                span.set_attribute(GEN_AI_SYSTEM, GenAiSystem.LANGGRAPH.value)
                span.set_attribute(AGENTLOUPE_RUN_ID, root_run_id)
                if thread_id_str:
                    span.set_attribute("agentloupe.thread_id", thread_id_str)

                from agentloupe.otel.semconv import AGENTLOUPE_SESSION_ID, AGENTLOUPE_SESSION_LABEL
                from agentloupe.session import get_current_session_id, get_current_session_label
                curr_sess = get_current_session_id()
                if curr_sess:
                    span.set_attribute(AGENTLOUPE_SESSION_ID, curr_sess)
                    curr_lbl = get_current_session_label()
                    if curr_lbl:
                        span.set_attribute(AGENTLOUPE_SESSION_LABEL, curr_lbl)
                elif thread_id_str:
                    span.set_attribute(AGENTLOUPE_SESSION_ID, thread_id_str)


                if node_name:
                    span.set_attribute(AGENTLOUPE_NODE_NAME, node_name)
                    span.set_attribute(GEN_AI_OPERATION_NAME, "node")
                elif parent_key is None:
                    span.set_attribute(GEN_AI_OPERATION_NAME, "invoke")
                    if kwargs.get("name"):
                        span.set_attribute("agentloupe.graph.name", str(kwargs.get("name")))
                else:
                    span.set_attribute(GEN_AI_OPERATION_NAME, "chain")

                if metadata:
                    if "langgraph_step" in metadata:
                        try:
                            span.set_attribute("agentloupe.step", int(metadata["langgraph_step"]))
                        except (ValueError, TypeError):
                            pass
                    if "langgraph_path" in metadata:
                        path = metadata["langgraph_path"]
                        if isinstance(path, (list, tuple)):
                            span.set_attribute(AGENTLOUPE_SUBGRAPH, "/".join(str(p) for p in path))
                        else:
                            span.set_attribute(AGENTLOUPE_SUBGRAPH, str(path))

                if self.capture_payloads and inputs is not None:
                    span.set_attribute("agentloupe.input", _serialize_and_truncate(inputs))

                self._runs[run_key] = _RunSpanRecord(
                    span=span,
                    context=span_ctx,
                    parent_run_id=parent_key,
                    token=token,
                    root_run_id=root_run_id,
                    node_name=node_name,
                )
        except Exception as e:
            if span is not None:
                try:
                    span.set_status(StatusCode.ERROR, description=str(e))
                    span.record_exception(e)
                finally:
                    span.end()
            if token is not None:
                try:
                    context.detach(token)
                except Exception:
                    pass
            logger.debug("Error in AgentLoupeCallbackHandler.on_chain_start: %s", e)

    def on_chain_end(
        self,
        outputs: dict[str, Any] | None,
        *,
        run_id: UUID,
        parent_run_id: UUID | None = None,
        **kwargs: Any,
    ) -> None:
        """Invoked when a chain, graph, or node finishes running."""
        try:
            run_key = str(run_id)
            with self._lock:
                record = self._runs.pop(run_key, None)

            if record is not None:
                try:
                    if self.capture_payloads and outputs is not None:
                        record.span.set_attribute("agentloupe.output", _serialize_and_truncate(outputs))

                    if outputs is not None:
                        try:
                            rationale = extract_decision_rationale(outputs)
                            if rationale.has_rationale:
                                if rationale.reason is not None:
                                    record.span.set_attribute(AGENTLOUPE_DECISION_REASON, str(rationale.reason))
                                if rationale.selected_edge is not None:
                                    record.span.set_attribute(
                                        AGENTLOUPE_DECISION_SELECTED_EDGE, str(rationale.selected_edge)
                                    )
                                if rationale.confidence is not None:
                                    record.span.set_attribute(
                                        AGENTLOUPE_DECISION_CONFIDENCE, float(rationale.confidence)
                                    )
                        except Exception as exc:
                            logger.debug("Error extracting decision rationale in on_chain_end: %s", exc)

                    record.span.set_status(StatusCode.OK)
                finally:
                    try:
                        record.span.end()
                    finally:
                        self._record_completed_context(run_key, record)
                        if record.token is not None:
                            try:
                                context.detach(record.token)
                            except Exception:
                                pass
        except Exception as e:
            logger.debug("Error in AgentLoupeCallbackHandler.on_chain_end: %s", e)

    def on_chain_error(
        self,
        error: BaseException,
        *,
        run_id: UUID,
        parent_run_id: UUID | None = None,
        **kwargs: Any,
    ) -> None:
        """Invoked when a chain, graph, or node encounters an error."""
        try:
            run_key = str(run_id)
            parent_key = str(parent_run_id) if parent_run_id is not None else None
            with self._lock:
                record = self._runs.pop(run_key, None)

            if record is not None:
                try:
                    record.span.set_status(StatusCode.ERROR, description=str(error))
                    record.span.record_exception(error)

                    # If this is the root span (parent_key is None or record.parent_run_id is None),
                    # clean up any remaining orphaned descendant spans belonging to this run
                    if parent_key is None or record.parent_run_id is None:
                        with self._lock:
                            orphaned = [
                                (k, r)
                                for k, r in list(self._runs.items())
                                if r.root_run_id == record.root_run_id and k != run_key
                            ]
                            for k, _ in orphaned:
                                self._runs.pop(k, None)

                        for k_orph, r_orph in orphaned:
                            try:
                                r_orph.span.set_status(
                                    StatusCode.ERROR,
                                    description=f"Orphaned span closed due to parent run failure: {error}",
                                )
                                r_orph.span.record_exception(error)
                            finally:
                                try:
                                    r_orph.span.end()
                                finally:
                                    self._record_completed_context(k_orph, r_orph)
                                    if r_orph.token is not None:
                                        try:
                                            context.detach(r_orph.token)
                                        except Exception:
                                            pass
                finally:
                    try:
                        record.span.end()
                    finally:
                        self._record_completed_context(run_key, record)
                        if record.token is not None:
                            try:
                                context.detach(record.token)
                            except Exception:
                                pass
        except Exception as e:
            logger.debug("Error in AgentLoupeCallbackHandler.on_chain_error: %s", e)

    def on_llm_start(
        self,
        serialized: dict[str, Any] | None,
        prompts: list[str],
        *,
        run_id: UUID,
        parent_run_id: UUID | None = None,
        tags: list[str] | None = None,
        metadata: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> None:
        """Invoked when an LLM begins running."""
        self._handle_llm_start(
            serialized=serialized,
            prompts=prompts,
            messages=None,
            run_id=run_id,
            parent_run_id=parent_run_id,
            tags=tags,
            metadata=metadata,
            **kwargs,
        )

    def on_chat_model_start(
        self,
        serialized: dict[str, Any] | None,
        messages: list[list[Any]],
        *,
        run_id: UUID,
        parent_run_id: UUID | None = None,
        tags: list[str] | None = None,
        metadata: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> None:
        """Invoked when a Chat Model begins running."""
        self._handle_llm_start(
            serialized=serialized,
            prompts=None,
            messages=messages,
            run_id=run_id,
            parent_run_id=parent_run_id,
            tags=tags,
            metadata=metadata,
            **kwargs,
        )

    def _handle_llm_start(
        self,
        serialized: dict[str, Any] | None,
        prompts: list[str] | None,
        messages: list[list[Any]] | None,
        *,
        run_id: UUID,
        parent_run_id: UUID | None = None,
        tags: list[str] | None = None,
        metadata: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> None:
        span = None
        token = None
        try:
            run_key = str(run_id)
            parent_key = str(parent_run_id) if parent_run_id is not None else None

            model_name = (
                (metadata and (metadata.get("ls_model_name") or metadata.get("model") or metadata.get("model_name")))
                or kwargs.get("invocation_params", {}).get("model_name")
                or kwargs.get("invocation_params", {}).get("model")
                or (serialized and serialized.get("name"))
                or kwargs.get("name")
                or "llm"
            )
            model_name = str(model_name)

            system = "langchain"
            if metadata and "ls_provider" in metadata:
                system = str(metadata["ls_provider"]).lower()
            elif serialized and "id" in serialized and isinstance(serialized["id"], list):
                id_parts = [str(x).lower() for x in serialized["id"]]
                for known in ("openai", "anthropic", "google", "mistral", "groq", "ollama", "cohere", "fake"):
                    if any(known in p for p in id_parts):
                        system = known
                        break
            elif "fake" in model_name.lower():
                system = "fake"

            span_name = kwargs.get("name") or model_name or "llm"

            with self._lock:
                if parent_key is not None:
                    self._parent_map[run_key] = parent_key

                parent_ctx, root_run_id = self._resolve_parent_context(parent_key)
                if root_run_id is None:
                    root_run_id = parent_key or run_key

                if parent_ctx is not None:
                    span = self.tracer.start_span(span_name, context=parent_ctx)
                    span_ctx = trace.set_span_in_context(span, parent_ctx)
                else:
                    root_ctx = trace.set_span_in_context(trace.INVALID_SPAN, context.Context())
                    span = self.tracer.start_span(span_name, context=root_ctx)
                    span_ctx = trace.set_span_in_context(span, root_ctx)

                try:
                    token = context.attach(span_ctx)
                except Exception:
                    token = None

                span.set_attribute(GEN_AI_SYSTEM, system)
                span.set_attribute(GEN_AI_REQUEST_MODEL, model_name)
                op_name = (
                    GenAiOperationName.CHAT.value if messages is not None else GenAiOperationName.COMPLETION.value
                )
                span.set_attribute(GEN_AI_OPERATION_NAME, op_name)
                span.set_attribute(AGENTLOUPE_RUN_ID, root_run_id)
                thread_id_str = get_thread_id_for_run(root_run_id)
                if thread_id_str:
                    span.set_attribute("agentloupe.thread_id", thread_id_str)

                inv_params = kwargs.get("invocation_params")
                if isinstance(inv_params, dict):
                    if "temperature" in inv_params:
                        try:
                            span.set_attribute(GEN_AI_REQUEST_TEMPERATURE, float(inv_params["temperature"]))
                        except (ValueError, TypeError):
                            pass
                    if "max_tokens" in inv_params:
                        try:
                            span.set_attribute(GEN_AI_REQUEST_MAX_TOKENS, int(inv_params["max_tokens"]))
                        except (ValueError, TypeError):
                            pass

                if self.capture_payloads:
                    if prompts:
                        content_str = _serialize_and_truncate(prompts)
                        span.set_attribute("agentloupe.prompts", content_str)
                        span.add_event(GEN_AI_CONTENT_PROMPT, {"content": content_str})
                    elif messages:
                        content_str = _serialize_and_truncate(messages)
                        span.set_attribute("agentloupe.messages", content_str)
                        span.add_event(GEN_AI_CONTENT_PROMPT, {"content": content_str})

                now = time.perf_counter()
                self._runs[run_key] = _RunSpanRecord(
                    span=span,
                    context=span_ctx,
                    parent_run_id=parent_key,
                    token=token,
                    root_run_id=root_run_id,
                    start_time=now,
                    last_batch_time=now,
                )
        except Exception as e:
            if span is not None:
                try:
                    span.set_status(StatusCode.ERROR, description=str(e))
                    span.record_exception(e)
                finally:
                    span.end()
            if token is not None:
                try:
                    context.detach(token)
                except Exception:
                    pass
            logger.debug("Error in AgentLoupeCallbackHandler._handle_llm_start: %s", e)

    def on_llm_new_token(
        self,
        token: str,
        *,
        chunk: Any | None = None,
        run_id: UUID,
        parent_run_id: UUID | None = None,
        **kwargs: Any,
    ) -> None:
        """Invoked when an LLM emits a new streaming chunk/token.

        - On token #1: emits a `gen_ai.content.first_chunk` span event recording TTFT.
        - Buffers chunks and emits progress events (`gen_ai.content.chunk_progress`) every 50 tokens or 500 ms.
        - Exactly ONE span is maintained for the streaming LLM call (never creates a span per token).
        """
        try:
            run_key = str(run_id)
            with self._lock:
                record = self._runs.get(run_key)
                if record is None:
                    return

                record.token_count += 1
                token_text = token
                if not token_text and chunk is not None:
                    if hasattr(chunk, "text") and chunk.text:
                        token_text = str(chunk.text)
                    elif hasattr(chunk, "message") and hasattr(chunk.message, "content"):
                        token_text = str(chunk.message.content)

                record.stream_chunks.append(token_text or "")
                now = time.perf_counter()

                # 1. On token #1: emit gen_ai.content.first_chunk with TTFT
                if record.token_count == 1:
                    record.first_token_time = now
                    ttft_seconds = now - record.start_time
                    ttft_ms = round(ttft_seconds * 1000.0, 3)

                    record.span.set_attribute(GEN_AI_RESPONSE_TIME_TO_FIRST_TOKEN_MS, ttft_ms)
                    record.span.set_attribute(AGENTLOUPE_TTFT_MS, ttft_ms)

                    event_attrs: dict[str, Any] = {
                        GEN_AI_RESPONSE_TIME_TO_FIRST_TOKEN_MS: ttft_ms,
                        "token_index": 1,
                    }
                    if self.capture_payloads and token_text:
                        event_attrs["content"] = _serialize_and_truncate(token_text)

                    record.span.add_event(GEN_AI_CONTENT_FIRST_CHUNK, event_attrs)
                    record.last_batch_time = now
                    record.last_batch_token_index = 1
                    return

                # 2. Progress events: every 50 tokens or 500 ms (0.5 s)
                tokens_since_batch = record.token_count - record.last_batch_token_index
                time_since_batch = now - record.last_batch_time

                if tokens_since_batch >= 50 or (time_since_batch >= 0.5 and tokens_since_batch > 0):
                    elapsed_ms = round((now - record.start_time) * 1000.0, 3)
                    batch_tokens = record.stream_chunks[record.last_batch_token_index : record.token_count]
                    batch_text = "".join(batch_tokens)

                    event_attrs = {
                        "token_count": record.token_count,
                        "batch_size": tokens_since_batch,
                        "elapsed_ms": elapsed_ms,
                    }
                    if self.capture_payloads and batch_text:
                        event_attrs["content"] = _serialize_and_truncate(batch_text)

                    record.span.add_event(GEN_AI_CONTENT_CHUNK_PROGRESS, event_attrs)
                    record.last_batch_time = now
                    record.last_batch_token_index = record.token_count
        except Exception as e:
            logger.debug("Error in AgentLoupeCallbackHandler.on_llm_new_token: %s", e)

    def on_llm_end(
        self,
        response: Any,
        *,
        run_id: UUID,
        parent_run_id: UUID | None = None,
        tags: list[str] | None = None,
        **kwargs: Any,
    ) -> None:
        """Invoked when an LLM finishes running."""
        try:
            run_key = str(run_id)
            with self._lock:
                record = self._runs.pop(run_key, None)

            if record is not None:
                try:
                    in_tok = None
                    out_tok = None
                    tot_tok = None
                    texts: list[str] = []

                    if response is not None:
                        llm_output = getattr(response, "llm_output", None)
                        if isinstance(llm_output, dict):
                            usage = llm_output.get("token_usage") or llm_output.get("usage")
                            if isinstance(usage, dict):
                                in_tok = usage.get("prompt_tokens") or usage.get("input_tokens")
                                out_tok = usage.get("completion_tokens") or usage.get("output_tokens")
                                tot_tok = usage.get("total_tokens")

                        generations = getattr(response, "generations", None)
                        if generations:
                            for gen_list in generations:
                                for gen in gen_list:
                                    if hasattr(gen, "text") and gen.text:
                                        texts.append(gen.text)
                                    elif hasattr(gen, "message") and hasattr(gen.message, "content") and gen.message.content:
                                        texts.append(str(gen.message.content))

                    # If streaming occurred, ensure output token totals and aggregated completion text
                    if record.token_count > 0:
                        if out_tok is None:
                            out_tok = record.token_count
                        if tot_tok is None:
                            tot_tok = (int(in_tok) if in_tok is not None else 0) + record.token_count
                        record.span.set_attribute("agentloupe.output_tokens", record.token_count)

                        if record.first_token_time is not None:
                            ttft_ms = round((record.first_token_time - record.start_time) * 1000.0, 3)
                            record.span.set_attribute(GEN_AI_RESPONSE_TIME_TO_FIRST_TOKEN_MS, ttft_ms)
                            record.span.set_attribute(AGENTLOUPE_TTFT_MS, ttft_ms)

                    if in_tok is not None:
                        try:
                            record.span.set_attribute(GEN_AI_USAGE_INPUT_TOKENS, int(in_tok))
                        except (ValueError, TypeError):
                            pass
                    if out_tok is not None:
                        try:
                            record.span.set_attribute(GEN_AI_USAGE_OUTPUT_TOKENS, int(out_tok))
                        except (ValueError, TypeError):
                            pass
                    if tot_tok is not None:
                        try:
                            record.span.set_attribute(GEN_AI_USAGE_TOTAL_TOKENS, int(tot_tok))
                        except (ValueError, TypeError):
                            pass

                    # Aggregated completion text
                    if not texts and record.stream_chunks:
                        texts = ["".join(record.stream_chunks)]

                    if self.capture_payloads and texts:
                        completion_str = _serialize_and_truncate(texts)
                        record.span.set_attribute("agentloupe.completion", completion_str)
                        record.span.add_event(GEN_AI_CONTENT_COMPLETION, {"content": completion_str})

                    record.span.set_status(StatusCode.OK)
                finally:
                    try:
                        record.span.end()
                    finally:
                        self._record_completed_context(run_key, record)
                        if record.token is not None:
                            try:
                                context.detach(record.token)
                            except Exception:
                                pass
        except Exception as e:
            logger.debug("Error in AgentLoupeCallbackHandler.on_llm_end: %s", e)

    def on_llm_error(
        self,
        error: BaseException,
        *,
        run_id: UUID,
        parent_run_id: UUID | None = None,
        tags: list[str] | None = None,
        **kwargs: Any,
    ) -> None:
        """Invoked when an LLM encounters an error."""
        try:
            run_key = str(run_id)
            with self._lock:
                record = self._runs.pop(run_key, None)

            if record is not None:
                try:
                    record.span.set_status(StatusCode.ERROR, description=str(error))
                    record.span.record_exception(error)
                finally:
                    try:
                        record.span.end()
                    finally:
                        self._record_completed_context(run_key, record)
                        if record.token is not None:
                            try:
                                context.detach(record.token)
                            except Exception:
                                pass
        except Exception as e:
            logger.debug("Error in AgentLoupeCallbackHandler.on_llm_error: %s", e)

    def on_tool_start(
        self,
        serialized: dict[str, Any] | None,
        input_str: str,
        *,
        run_id: UUID,
        parent_run_id: UUID | None = None,
        tags: list[str] | None = None,
        metadata: dict[str, Any] | None = None,
        inputs: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> None:
        """Invoked when a tool begins running."""
        span = None
        token = None
        try:
            run_key = str(run_id)
            parent_key = str(parent_run_id) if parent_run_id is not None else None

            tool_name = (
                (serialized and serialized.get("name"))
                or kwargs.get("name")
                or "tool"
            )
            tool_name = str(tool_name)
            span_name = tool_name

            with self._lock:
                if parent_key is not None:
                    self._parent_map[run_key] = parent_key

                parent_ctx, root_run_id = self._resolve_parent_context(parent_key)
                if root_run_id is None:
                    root_run_id = parent_key or run_key

                if parent_ctx is not None:
                    span = self.tracer.start_span(span_name, context=parent_ctx)
                    span_ctx = trace.set_span_in_context(span, parent_ctx)
                else:
                    root_ctx = trace.set_span_in_context(trace.INVALID_SPAN, context.Context())
                    span = self.tracer.start_span(span_name, context=root_ctx)
                    span_ctx = trace.set_span_in_context(span, root_ctx)

                try:
                    token = context.attach(span_ctx)
                except Exception:
                    token = None

                span.set_attribute(GEN_AI_SYSTEM, GenAiSystem.LANGGRAPH.value)
                span.set_attribute(GEN_AI_OPERATION_NAME, GenAiOperationName.EXECUTE_TOOL.value)
                span.set_attribute(AGENTLOUPE_RUN_ID, root_run_id)
                span.set_attribute("agentloupe.tool.name", tool_name)
                thread_id_str = get_thread_id_for_run(root_run_id)
                if thread_id_str:
                    span.set_attribute("agentloupe.thread_id", thread_id_str)

                if self.capture_payloads:
                    tool_input = inputs if inputs is not None else input_str
                    span.set_attribute("agentloupe.input", _serialize_and_truncate(tool_input))

                self._runs[run_key] = _RunSpanRecord(
                    span=span,
                    context=span_ctx,
                    parent_run_id=parent_key,
                    token=token,
                    root_run_id=root_run_id,
                )
        except Exception as e:
            if span is not None:
                try:
                    span.set_status(StatusCode.ERROR, description=str(e))
                    span.record_exception(e)
                finally:
                    span.end()
            if token is not None:
                try:
                    context.detach(token)
                except Exception:
                    pass
            logger.debug("Error in AgentLoupeCallbackHandler.on_tool_start: %s", e)

    def on_tool_end(
        self,
        output: Any,
        *,
        run_id: UUID,
        parent_run_id: UUID | None = None,
        **kwargs: Any,
    ) -> None:
        """Invoked when a tool finishes running."""
        try:
            run_key = str(run_id)
            with self._lock:
                record = self._runs.pop(run_key, None)

            if record is not None:
                try:
                    if self.capture_payloads and output is not None:
                        record.span.set_attribute("agentloupe.output", _serialize_and_truncate(output))
                    record.span.set_status(StatusCode.OK)
                finally:
                    try:
                        record.span.end()
                    finally:
                        self._record_completed_context(run_key, record)
                        if record.token is not None:
                            try:
                                context.detach(record.token)
                            except Exception:
                                pass
        except Exception as e:
            logger.debug("Error in AgentLoupeCallbackHandler.on_tool_end: %s", e)

    def on_tool_error(
        self,
        error: BaseException,
        *,
        run_id: UUID,
        parent_run_id: UUID | None = None,
        **kwargs: Any,
    ) -> None:
        """Invoked when a tool encounters an error."""
        try:
            run_key = str(run_id)
            with self._lock:
                record = self._runs.pop(run_key, None)

            if record is not None:
                try:
                    record.span.set_status(StatusCode.ERROR, description=str(error))
                    record.span.record_exception(error)
                finally:
                    try:
                        record.span.end()
                    finally:
                        self._record_completed_context(run_key, record)
                        if record.token is not None:
                            try:
                                context.detach(record.token)
                            except Exception:
                                pass
        except Exception as e:
            logger.debug("Error in AgentLoupeCallbackHandler.on_tool_error: %s", e)


def instrument(
    graph: Any,
    handler: AgentLoupeCallbackHandler | None = None,
    tracer: trace.Tracer | None = None,
    tracer_provider: TracerProvider | None = None,
    capture_payloads: bool | None = None,
    checkpointer: Any = None,
    db_path: str | Path | None = None,
) -> Any:
    """Instrument a compiled LangGraph graph with the AgentLoupe callback handler and checkpointer.

    Attaches an AgentLoupeCallbackHandler to the graph configuration so all invocations
    (.invoke, .stream, .batch) are automatically traced without modifying pipeline logic.
    If a checkpointer is provided or already attached on the graph, wraps it with
    AgentLoupeCheckpointer to capture state snapshots into SQLite.

    Args:
        graph: A compiled LangGraph graph (CompiledStateGraph / Pregel).
        handler: Optional explicit AgentLoupeCallbackHandler instance.
        tracer: Optional explicit OpenTelemetry Tracer.
        tracer_provider: Optional TracerProvider to obtain tracer from.
        capture_payloads: Optional toggle for full input/output payload capture.
        checkpointer: Optional checkpointer instance, True to auto-attach, or False to skip.
        db_path: Optional custom path for the AgentLoupe SQLite database.

    Returns:
        The instrumented graph.
    """
    from agentloupe.capture.checkpoint_saver import AgentLoupeCheckpointer
    from agentloupe.replay.breakpoints import sync_breakpoints_to_graph

    if handler is None:
        handler = AgentLoupeCallbackHandler(
            tracer=tracer,
            tracer_provider=tracer_provider,
            capture_payloads=capture_payloads,
        )

    # Synchronize any registered breakpoints to graph
    sync_breakpoints_to_graph(graph)

    # Checkpointer wiring
    if checkpointer is not None and checkpointer is not False:
        if isinstance(checkpointer, AgentLoupeCheckpointer):
            graph.checkpointer = checkpointer
        elif checkpointer is True:
            graph.checkpointer = AgentLoupeCheckpointer(db_path=db_path)
        else:
            graph.checkpointer = AgentLoupeCheckpointer(base_checkpointer=checkpointer, db_path=db_path)
    elif checkpointer is None and getattr(graph, "checkpointer", None) is not None:
        if not isinstance(graph.checkpointer, AgentLoupeCheckpointer):
            graph.checkpointer = AgentLoupeCheckpointer(base_checkpointer=graph.checkpointer, db_path=db_path)

    # If graph has a mutable config dictionary (typical for CompiledStateGraph / Pregel)
    if hasattr(graph, "config"):
        if graph.config is None:
            graph.config = {}
        if isinstance(graph.config, dict):
            callbacks = graph.config.setdefault("callbacks", [])
            if isinstance(callbacks, list):
                if handler not in callbacks:
                    callbacks.append(handler)
            else:
                graph.config["callbacks"] = [callbacks, handler]
            return graph

    # Otherwise fallback to with_config if supported
    if hasattr(graph, "with_config"):
        return graph.with_config(callbacks=[handler])

    return graph
