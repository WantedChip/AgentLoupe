"""AgentLoupe checkpointer for LangGraph.

Implements a Delegating Composite Checkpointer (AgentLoupeCheckpointer) that wraps
any user-configured BaseCheckpointSaver (e.g. MemorySaver, PostgresSaver) while
persisting state snapshots into AgentLoupe's SQLite storage, or acts as the primary
checkpointer if none is configured.
"""

from __future__ import annotations

from contextlib import AbstractAsyncContextManager, AbstractContextManager
from datetime import datetime
import json
import logging
import os
from pathlib import Path
import time
from typing import Any, AsyncIterator, Iterator, Mapping, Sequence, TypeVar

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import (
    BaseCheckpointSaver,
    ChannelVersions,
    Checkpoint,
    CheckpointMetadata,
    CheckpointTuple,
    SerializerProtocol,
)
from langgraph.checkpoint.memory import MemorySaver
from opentelemetry import trace

from agentloupe.storage.db import get_db_path, init_db, insert_checkpoint

logger = logging.getLogger(__name__)

V = TypeVar("V")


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


def extract_state_snapshot_values(channel_values: dict[str, Any], step: int | None = None) -> Any:
    """Extract clean user-visible state values from raw channel values dictionary.

    Excludes internal LangGraph routing/control channels (e.g. branch:to:*, __start__).
    Handles single-value root channels (__root__).
    """
    if not channel_values:
        return {}
    if "__root__" in channel_values:
        return channel_values["__root__"]
    if step == -1:
        start_val = channel_values.get("__start__")
        if start_val is not None and not isinstance(start_val, dict):
            return None
        return {}
    return {
        k: v
        for k, v in channel_values.items()
        if not k.startswith("branch:") and not k.startswith("__")
    }


class AgentLoupeCheckpointer(
    BaseCheckpointSaver[V],
    AbstractContextManager,
    AbstractAsyncContextManager,
):
    """Delegating Composite Checkpointer for AgentLoupe.

    Wraps an underlying checkpointer (e.g. MemorySaver, PostgresSaver) while copying
    checkpoint snapshots into AgentLoupe's SQLite database. If no base checkpointer is
    provided, delegates to an internal MemorySaver instance.
    """

    def __init__(
        self,
        base_checkpointer: BaseCheckpointSaver | None = None,
        db_path: str | Path | None = None,
        serde: SerializerProtocol | None = None,
    ) -> None:
        if base_checkpointer is not None:
            self.delegate: BaseCheckpointSaver = base_checkpointer
        else:
            self.delegate = MemorySaver(serde=serde)

        self.db_path = get_db_path(db_path)
        init_db(self.db_path)

        super().__init__(serde=serde or getattr(self.delegate, "serde", None))

    @property
    def config_specs(self) -> list:
        return getattr(self.delegate, "config_specs", [])

    def __enter__(self) -> AgentLoupeCheckpointer:
        if isinstance(self.delegate, AbstractContextManager):
            self.delegate.__enter__()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: Any,
    ) -> bool | None:
        if isinstance(self.delegate, AbstractContextManager):
            return self.delegate.__exit__(exc_type, exc_value, traceback)
        return None

    async def __aenter__(self) -> AgentLoupeCheckpointer:
        if isinstance(self.delegate, AbstractAsyncContextManager):
            await self.delegate.__aenter__()
        elif isinstance(self.delegate, AbstractContextManager):
            self.delegate.__enter__()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: Any,
    ) -> bool | None:
        if isinstance(self.delegate, AbstractAsyncContextManager):
            return await self.delegate.__aexit__(exc_type, exc_value, traceback)
        elif isinstance(self.delegate, AbstractContextManager):
            return self.delegate.__exit__(exc_type, exc_value, traceback)
        return None

    def get(self, config: RunnableConfig) -> Checkpoint | None:
        return self.delegate.get(config)

    def get_tuple(self, config: RunnableConfig) -> CheckpointTuple | None:
        return self.delegate.get_tuple(config)

    def list(
        self,
        config: RunnableConfig | None,
        *,
        filter: dict[str, Any] | None = None,
        before: RunnableConfig | None = None,
        limit: int | None = None,
    ) -> Iterator[CheckpointTuple]:
        return self.delegate.list(config, filter=filter, before=before, limit=limit)

    def put_writes(
        self,
        config: RunnableConfig,
        writes: Sequence[tuple[str, Any]],
        task_id: str,
        task_path: str = "",
    ) -> None:
        return self.delegate.put_writes(config, writes, task_id, task_path)

    def put(
        self,
        config: RunnableConfig,
        checkpoint: Checkpoint,
        metadata: CheckpointMetadata,
        new_versions: ChannelVersions,
    ) -> RunnableConfig:
        if "configurable" in config and isinstance(config["configurable"], dict):
            if "checkpoint_ns" not in config["configurable"]:
                config["configurable"]["checkpoint_ns"] = ""
        updated_config = self.delegate.put(config, checkpoint, metadata, new_versions)
        self._record_checkpoint(config, checkpoint, metadata, updated_config)
        return updated_config

    async def aget(self, config: RunnableConfig) -> Checkpoint | None:
        return await self.delegate.aget(config)

    async def aget_tuple(self, config: RunnableConfig) -> CheckpointTuple | None:
        return await self.delegate.aget_tuple(config)

    async def alist(
        self,
        config: RunnableConfig | None,
        *,
        filter: dict[str, Any] | None = None,
        before: RunnableConfig | None = None,
        limit: int | None = None,
    ) -> AsyncIterator[CheckpointTuple]:
        async for item in self.delegate.alist(config, filter=filter, before=before, limit=limit):
            yield item

    async def aput_writes(
        self,
        config: RunnableConfig,
        writes: Sequence[tuple[str, Any]],
        task_id: str,
        task_path: str = "",
    ) -> None:
        return await self.delegate.aput_writes(config, writes, task_id, task_path)

    async def aput(
        self,
        config: RunnableConfig,
        checkpoint: Checkpoint,
        metadata: CheckpointMetadata,
        new_versions: ChannelVersions,
    ) -> RunnableConfig:
        if "configurable" in config and isinstance(config["configurable"], dict):
            if "checkpoint_ns" not in config["configurable"]:
                config["configurable"]["checkpoint_ns"] = ""
        updated_config = await self.delegate.aput(config, checkpoint, metadata, new_versions)
        self._record_checkpoint(config, checkpoint, metadata, updated_config)
        return updated_config

    def delete_thread(self, thread_id: str) -> None:
        if hasattr(self.delegate, "delete_thread"):
            self.delegate.delete_thread(thread_id)

    async def adelete_thread(self, thread_id: str) -> None:
        if hasattr(self.delegate, "adelete_thread"):
            await self.delegate.adelete_thread(thread_id)
        elif hasattr(self.delegate, "delete_thread"):
            self.delegate.delete_thread(thread_id)

    def delete_for_runs(self, thread_id: str, run_ids: Sequence[str]) -> None:
        if hasattr(self.delegate, "delete_for_runs"):
            self.delegate.delete_for_runs(thread_id, run_ids)

    async def adelete_for_runs(self, thread_id: str, run_ids: Sequence[str]) -> None:
        if hasattr(self.delegate, "adelete_for_runs"):
            await self.delegate.adelete_for_runs(thread_id, run_ids)
        elif hasattr(self.delegate, "delete_for_runs"):
            self.delegate.delete_for_runs(thread_id, run_ids)

    def copy_thread(
        self,
        source_thread_id: str,
        target_thread_id: str,
        checkpoint_id: str | None = None,
    ) -> None:
        import copy as _pycopy

        # 1. Handle in-memory storage (e.g. MemorySaver)
        if hasattr(self.delegate, "storage") and hasattr(self.delegate, "blobs"):
            storage = getattr(self.delegate, "storage", {})
            if source_thread_id in storage:
                storage[target_thread_id] = _pycopy.deepcopy(storage[source_thread_id])
                if checkpoint_id is not None:
                    for ns, ns_checkpoints in storage[target_thread_id].items():
                        if checkpoint_id in ns_checkpoints:
                            keys = list(ns_checkpoints.keys())
                            idx = keys.index(checkpoint_id)
                            for k in keys[idx + 1 :]:
                                ns_checkpoints.pop(k, None)
            blobs = getattr(self.delegate, "blobs", {})
            for (tid, ns, ch, ver), val in list(blobs.items()):
                if tid == source_thread_id:
                    blobs[(target_thread_id, ns, ch, ver)] = val
            writes = getattr(self.delegate, "writes", {})
            for (tid, ns, cid), val in list(writes.items()):
                if tid == source_thread_id:
                    writes[(target_thread_id, ns, cid)] = _pycopy.deepcopy(val)
            return

        # 2. Try delegate's native copy_thread
        if hasattr(self.delegate, "copy_thread"):
            try:
                self.delegate.copy_thread(source_thread_id, target_thread_id)
                return
            except NotImplementedError:
                pass

    async def acopy_thread(
        self,
        source_thread_id: str,
        target_thread_id: str,
        checkpoint_id: str | None = None,
    ) -> None:
        self.copy_thread(source_thread_id, target_thread_id, checkpoint_id)

    def prune(self, thread_id: str, *, strategy: str = "keep_latest", limit: int = 1) -> None:
        if hasattr(self.delegate, "prune"):
            self.delegate.prune(thread_id, strategy=strategy, limit=limit)

    async def aprune(self, thread_id: str, *, strategy: str = "keep_latest", limit: int = 1) -> None:
        if hasattr(self.delegate, "aprune"):
            await self.delegate.aprune(thread_id, strategy=strategy, limit=limit)
        elif hasattr(self.delegate, "prune"):
            self.delegate.prune(thread_id, strategy=strategy, limit=limit)

    def get_next_version(self, current: V | None, channel: None) -> V:
        return self.delegate.get_next_version(current, channel)

    def get_delta_channel_history(
        self, *, config: RunnableConfig, channels: Sequence[str]
    ) -> Mapping[str, Any]:
        if hasattr(self.delegate, "get_delta_channel_history"):
            return self.delegate.get_delta_channel_history(config=config, channels=channels)
        return super().get_delta_channel_history(config=config, channels=channels)

    async def aget_delta_channel_history(
        self, *, config: RunnableConfig, channels: Sequence[str]
    ) -> Mapping[str, Any]:
        if hasattr(self.delegate, "aget_delta_channel_history"):
            return await self.delegate.aget_delta_channel_history(config=config, channels=channels)
        return await super().aget_delta_channel_history(config=config, channels=channels)

    def _record_checkpoint(
        self,
        config: RunnableConfig,
        checkpoint: Checkpoint,
        metadata: CheckpointMetadata,
        updated_config: RunnableConfig,
    ) -> None:
        try:
            configurable = config.get("configurable", {})
            thread_id = str(configurable.get("thread_id", ""))
            checkpoint_ns = str(configurable.get("checkpoint_ns", ""))
            checkpoint_id = str(
                checkpoint.get("id")
                or updated_config.get("configurable", {}).get("checkpoint_id", "")
            )
            parent_checkpoint_id = configurable.get("checkpoint_id")
            if parent_checkpoint_id is not None:
                parent_checkpoint_id = str(parent_checkpoint_id)

            superstep_index = int(metadata.get("step", 0))

            # Resolve run_id
            run_id = self._resolve_run_id(config, thread_id)

            # Retrieve resolved channel values from delegate
            resolved_tuple = self.delegate.get_tuple(updated_config)
            if resolved_tuple and resolved_tuple.checkpoint:
                channel_values = resolved_tuple.checkpoint.get("channel_values", {})
            else:
                channel_values = checkpoint.get("channel_values", {})

            clean_state = extract_state_snapshot_values(channel_values, step=superstep_index)
            state_blob = json.dumps(clean_state, default=_json_default, ensure_ascii=False)
            metadata_json = json.dumps(metadata, default=_json_default, ensure_ascii=False)
            checkpoint_json = json.dumps(checkpoint, default=_json_default, ensure_ascii=False)

            created_at = self._parse_created_at(checkpoint.get("ts"))

            insert_checkpoint(
                {
                    "checkpoint_id": checkpoint_id,
                    "thread_id": thread_id,
                    "run_id": run_id,
                    "parent_checkpoint_id": parent_checkpoint_id,
                    "checkpoint_ns": checkpoint_ns,
                    "superstep_index": superstep_index,
                    "state_blob": state_blob,
                    "metadata_json": metadata_json,
                    "checkpoint_json": checkpoint_json,
                    "created_at": created_at,
                },
                db_path=self.db_path,
            )
        except Exception as e:
            logger.error("Failed to persist checkpoint to AgentLoupe storage: %s", e, exc_info=True)
            if os.environ.get("AGENTLOUPE_STRICT"):
                raise

    def _resolve_run_id(self, config: RunnableConfig, thread_id: str) -> str:
        # 1. Explicit run_id in config
        if config.get("run_id"):
            return str(config["run_id"])
        configurable = config.get("configurable", {})
        if configurable.get("run_id"):
            return str(configurable["run_id"])
        meta = config.get("metadata", {})
        if hasattr(meta, "get"):
            if meta.get("run_id"):
                return str(meta.get("run_id"))
            if meta.get("agentloupe_run_id"):
                return str(meta.get("agentloupe_run_id"))

        # 2. Registered mapping from AgentLoupeCallbackHandler
        from agentloupe.integrations.langgraph import get_run_id_for_thread

        if thread_id:
            reg_run = get_run_id_for_thread(thread_id)
            if reg_run:
                return str(reg_run)

        # 3. Ambient active OTel span
        span = trace.get_current_span()
        if span and span.get_span_context().is_valid:
            return format(span.get_span_context().trace_id, "032x")

        # 4. Fallback
        return thread_id or "default_run"

    def _parse_created_at(self, ts: Any) -> int:
        if isinstance(ts, (int, float)):
            return int(ts)
        if isinstance(ts, str):
            try:
                dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
                return int(dt.timestamp() * 1000)
            except Exception:
                pass
        return int(time.time() * 1000)
