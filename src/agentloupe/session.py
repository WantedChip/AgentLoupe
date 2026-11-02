"""Session / conversation grouping instrumentation for AgentLoupe.

Provides context manager and decorator helpers to group multiple execution runs
into coherent multi-turn sessions/conversations.
"""

from __future__ import annotations

import contextvars
import functools
import inspect
from typing import Any, Callable, TypeVar

from opentelemetry import baggage, context, trace
from opentelemetry.sdk.trace import SpanProcessor

from agentloupe.otel.semconv import AGENTLOUPE_SESSION_ID, AGENTLOUPE_SESSION_LABEL

_CURRENT_SESSION_ID: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "agentloupe_current_session_id", default=None
)
_CURRENT_SESSION_LABEL: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "agentloupe_current_session_label", default=None
)

F = TypeVar("F", bound=Callable[..., Any])


def get_current_session_id() -> str | None:
    """Retrieve the active session ID from ContextVar or OTel Baggage."""
    val = _CURRENT_SESSION_ID.get()
    if val:
        return val
    bag_val = baggage.get_baggage(AGENTLOUPE_SESSION_ID)
    if bag_val:
        return str(bag_val)
    return None


def set_current_session_id(session_id: str | None) -> contextvars.Token[str | None]:
    """Explicitly set the active session ID in ContextVar."""
    return _CURRENT_SESSION_ID.set(str(session_id) if session_id is not None else None)


def get_current_session_label() -> str | None:
    """Retrieve the active session label from ContextVar or OTel Baggage."""
    val = _CURRENT_SESSION_LABEL.get()
    if val:
        return val
    bag_val = baggage.get_baggage(AGENTLOUPE_SESSION_LABEL)
    if bag_val:
        return str(bag_val)
    return None


def set_current_session_label(label: str | None) -> contextvars.Token[str | None]:
    """Explicitly set the active session label in ContextVar."""
    return _CURRENT_SESSION_LABEL.set(str(label) if label is not None else None)


class SessionSpanProcessor(SpanProcessor):
    """SpanProcessor that stamps active session ID and label onto starting spans."""

    def on_start(self, span: trace.Span, parent_context: context.Context | None = None) -> None:
        if not span.is_recording():
            return

        sess_id = get_current_session_id()
        if not sess_id and parent_context is not None:
            bag_id = baggage.get_baggage(AGENTLOUPE_SESSION_ID, context=parent_context)
            if bag_id:
                sess_id = str(bag_id)

        if sess_id:
            span.set_attribute(AGENTLOUPE_SESSION_ID, str(sess_id))
            lbl = get_current_session_label()
            if not lbl and parent_context is not None:
                bag_lbl = baggage.get_baggage(AGENTLOUPE_SESSION_LABEL, context=parent_context)
                if bag_lbl:
                    lbl = str(bag_lbl)
            if lbl:
                span.set_attribute(AGENTLOUPE_SESSION_LABEL, str(lbl))


class session:
    """Context manager and decorator for grouping pipeline executions under a session ID.

    Usage as context manager:
        with agentloupe.session("chat-session-123", label="Support Ticket 45"):
            pipeline.invoke(...)

    Usage as decorator:
        @agentloupe.session("chat-session-123")
        def run_turn(query: str):
            ...
    """

    def __init__(self, session_id: str, label: str | None = None) -> None:
        if not session_id or not str(session_id).strip():
            raise ValueError("session_id must be a non-empty string")
        self.session_id = str(session_id).strip()
        self.label = str(label).strip() if label is not None else None
        self._tokens: list[tuple[contextvars.Token[str | None], contextvars.Token[str | None], Any]] = []

    def __enter__(self) -> session:
        tok_id = set_current_session_id(self.session_id)
        tok_lbl = set_current_session_label(self.label)

        # Inject into OTel context baggage
        ctx = context.get_current()
        ctx = baggage.set_baggage(AGENTLOUPE_SESSION_ID, self.session_id, context=ctx)
        if self.label:
            ctx = baggage.set_baggage(AGENTLOUPE_SESSION_LABEL, self.label, context=ctx)
        tok_otel = context.attach(ctx)
        self._tokens.append((tok_id, tok_lbl, tok_otel))

        # Tag active recording span if already present
        active_span = trace.get_current_span()
        if active_span and active_span.is_recording():
            active_span.set_attribute(AGENTLOUPE_SESSION_ID, self.session_id)
            if self.label:
                active_span.set_attribute(AGENTLOUPE_SESSION_LABEL, self.label)

        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        if self._tokens:
            tok_id, tok_lbl, tok_otel = self._tokens.pop()
            try:
                context.detach(tok_otel)
            except Exception:
                pass
            try:
                _CURRENT_SESSION_ID.reset(tok_id)
            except Exception:
                pass
            try:
                _CURRENT_SESSION_LABEL.reset(tok_lbl)
            except Exception:
                pass

    def __call__(self, fn: F) -> F:
        if inspect.iscoroutinefunction(fn):
            @functools.wraps(fn)
            async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
                with session(self.session_id, self.label):
                    return await fn(*args, **kwargs)

            return async_wrapper  # type: ignore[return-value]
        else:
            @functools.wraps(fn)
            def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
                with session(self.session_id, self.label):
                    return fn(*args, **kwargs)

            return sync_wrapper  # type: ignore[return-value]
