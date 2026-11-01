"""LangGraph integration for AgentLoupe.

Provides an OpenTelemetry-native callback handler that captures graph runs,
node executions, nested LLM calls, and tool invocations as correctly-nested
OTel spans adhering to OpenTelemetry GenAI semantic conventions.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import logging
import os
import threading
from typing import Any
from uuid import UUID

from langchain_core.callbacks.base import BaseCallbackHandler
from opentelemetry import context, trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.trace import StatusCode

from agentloupe._version import __version__
from agentloupe.otel.provider import get_tracer
from agentloupe.otel.semconv import (
    AGENTLOUPE_NODE_NAME,
    AGENTLOUPE_RUN_ID,
    AGENTLOUPE_SUBGRAPH,
    GEN_AI_CONTENT_COMPLETION,
    GEN_AI_CONTENT_PROMPT,
    GEN_AI_OPERATION_NAME,
    GEN_AI_REQUEST_MAX_TOKENS,
    GEN_AI_REQUEST_MODEL,
    GEN_AI_REQUEST_TEMPERATURE,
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
        self._lock = threading.Lock()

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
        try:
            run_key = str(run_id)
            parent_key = str(parent_run_id) if parent_run_id is not None else None

            # Determine node vs root graph vs generic chain
            node_name = None
            if metadata and "langgraph_node" in metadata:
                node_name = str(metadata["langgraph_node"])
            elif parent_key is not None and kwargs.get("name") and kwargs.get("name") != "LangGraph":
                node_name = str(kwargs.get("name"))

            with self._lock:
                parent_record = self._runs.get(parent_key) if parent_key else None

                if parent_record is not None:
                    parent_ctx = parent_record.context
                    root_run_id = parent_record.root_run_id
                else:
                    parent_ctx = None
                    root_run_id = parent_key or run_key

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
                    span = self.tracer.start_span(span_name)
                    span_ctx = trace.set_span_in_context(span)

                token = None
                try:
                    token = context.attach(span_ctx)
                except Exception:
                    pass

                span.set_attribute(GEN_AI_SYSTEM, GenAiSystem.LANGGRAPH.value)
                span.set_attribute(AGENTLOUPE_RUN_ID, root_run_id)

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
                )
        except Exception as e:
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
                if self.capture_payloads and outputs is not None:
                    record.span.set_attribute("agentloupe.output", _serialize_and_truncate(outputs))
                record.span.set_status(StatusCode.OK)
                record.span.end()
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
            with self._lock:
                record = self._runs.pop(run_key, None)

            if record is not None:
                record.span.set_status(StatusCode.ERROR, description=str(error))
                record.span.record_exception(error)
                record.span.end()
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
                parent_record = self._runs.get(parent_key) if parent_key else None
                if parent_record is not None:
                    parent_ctx = parent_record.context
                    root_run_id = parent_record.root_run_id
                else:
                    parent_ctx = None
                    root_run_id = parent_key or run_key

                if parent_ctx is not None:
                    span = self.tracer.start_span(span_name, context=parent_ctx)
                    span_ctx = trace.set_span_in_context(span, parent_ctx)
                else:
                    span = self.tracer.start_span(span_name)
                    span_ctx = trace.set_span_in_context(span)

                token = None
                try:
                    token = context.attach(span_ctx)
                except Exception:
                    pass

                span.set_attribute(GEN_AI_SYSTEM, system)
                span.set_attribute(GEN_AI_REQUEST_MODEL, model_name)
                op_name = (
                    GenAiOperationName.CHAT.value if messages is not None else GenAiOperationName.COMPLETION.value
                )
                span.set_attribute(GEN_AI_OPERATION_NAME, op_name)
                span.set_attribute(AGENTLOUPE_RUN_ID, root_run_id)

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

                self._runs[run_key] = _RunSpanRecord(
                    span=span,
                    context=span_ctx,
                    parent_run_id=parent_key,
                    token=token,
                    root_run_id=root_run_id,
                )
        except Exception as e:
            logger.debug("Error in AgentLoupeCallbackHandler._handle_llm_start: %s", e)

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
                if response is not None:
                    llm_output = getattr(response, "llm_output", None)
                    if isinstance(llm_output, dict):
                        usage = llm_output.get("token_usage") or llm_output.get("usage")
                        if isinstance(usage, dict):
                            in_tok = usage.get("prompt_tokens") or usage.get("input_tokens")
                            out_tok = usage.get("completion_tokens") or usage.get("output_tokens")
                            tot_tok = usage.get("total_tokens")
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

                    if self.capture_payloads:
                        generations = getattr(response, "generations", None)
                        if generations:
                            texts = []
                            for gen_list in generations:
                                for gen in gen_list:
                                    if hasattr(gen, "text"):
                                        texts.append(gen.text)
                                    elif hasattr(gen, "message") and hasattr(gen.message, "content"):
                                        texts.append(str(gen.message.content))
                            if texts:
                                completion_str = _serialize_and_truncate(texts)
                                record.span.set_attribute("agentloupe.completion", completion_str)
                                record.span.add_event(GEN_AI_CONTENT_COMPLETION, {"content": completion_str})

                record.span.set_status(StatusCode.OK)
                record.span.end()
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
                record.span.set_status(StatusCode.ERROR, description=str(error))
                record.span.record_exception(error)
                record.span.end()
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
                parent_record = self._runs.get(parent_key) if parent_key else None
                if parent_record is not None:
                    parent_ctx = parent_record.context
                    root_run_id = parent_record.root_run_id
                else:
                    parent_ctx = None
                    root_run_id = parent_key or run_key

                if parent_ctx is not None:
                    span = self.tracer.start_span(span_name, context=parent_ctx)
                    span_ctx = trace.set_span_in_context(span, parent_ctx)
                else:
                    span = self.tracer.start_span(span_name)
                    span_ctx = trace.set_span_in_context(span)

                token = None
                try:
                    token = context.attach(span_ctx)
                except Exception:
                    pass

                span.set_attribute(GEN_AI_SYSTEM, GenAiSystem.LANGGRAPH.value)
                span.set_attribute(GEN_AI_OPERATION_NAME, GenAiOperationName.EXECUTE_TOOL.value)
                span.set_attribute(AGENTLOUPE_RUN_ID, root_run_id)
                span.set_attribute("agentloupe.tool.name", tool_name)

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
                if self.capture_payloads and output is not None:
                    record.span.set_attribute("agentloupe.output", _serialize_and_truncate(output))
                record.span.set_status(StatusCode.OK)
                record.span.end()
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
                record.span.set_status(StatusCode.ERROR, description=str(error))
                record.span.record_exception(error)
                record.span.end()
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
) -> Any:
    """Instrument a compiled LangGraph graph with the AgentLoupe callback handler.

    Attaches an AgentLoupeCallbackHandler to the graph configuration so all invocations
    (.invoke, .stream, .batch) are automatically traced without modifying pipeline logic.

    Args:
        graph: A compiled LangGraph graph (CompiledStateGraph / Pregel).
        handler: Optional explicit AgentLoupeCallbackHandler instance.
        tracer: Optional explicit OpenTelemetry Tracer.
        tracer_provider: Optional TracerProvider to obtain tracer from.
        capture_payloads: Optional toggle for full input/output payload capture.

    Returns:
        The instrumented graph.
    """
    if handler is None:
        handler = AgentLoupeCallbackHandler(
            tracer=tracer,
            tracer_provider=tracer_provider,
            capture_payloads=capture_payloads,
        )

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
