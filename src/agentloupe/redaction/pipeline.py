"""PII Redaction pipeline, configuration, and recursive value masking."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import logging
import os
from pathlib import Path
import sqlite3
import threading
from typing import Any, Mapping

from agentloupe.redaction.rules import CATEGORIES, mask_pii

logger = logging.getLogger(__name__)

ENV_REDACTION_ENABLED = "AGENTLOUPE_REDACTION_ENABLED"

DEFAULT_CATEGORIES: dict[str, bool] = {
    "email": True,
    "phone": True,
    "credit_card": True,
    "api_key": True,
    "ip_address": True,
}


@dataclass
class RedactionConfig:
    """Configuration for PII redaction rules and enabled categories."""

    enabled: bool = False
    categories: dict[str, bool] = field(
        default_factory=lambda: dict(DEFAULT_CATEGORIES)
    )

    def to_dict(self) -> dict[str, Any]:
        """Convert configuration to dictionary."""
        return {
            "enabled": self.enabled,
            "categories": dict(self.categories),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> RedactionConfig:
        """Create configuration from dictionary with safe fallbacks."""
        enabled = bool(data.get("enabled", data.get("redaction_enabled", False)))
        categories = dict(DEFAULT_CATEGORIES)
        raw_cats = data.get("categories")
        if isinstance(raw_cats, Mapping):
            for k in CATEGORIES:
                if k in raw_cats:
                    categories[k] = bool(raw_cats[k])
        return cls(enabled=enabled, categories=categories)


_CONFIG_LOCK = threading.Lock()
_ACTIVE_CONFIG: RedactionConfig | None = None


def get_redaction_config(
    db_path: str | Path | sqlite3.Connection | None = None,
) -> RedactionConfig:
    """Retrieve active redaction configuration.

    Resolution precedence:
    1. In-memory active configuration (if explicitly set)
    2. Persisted settings table in SQLite (if initialized)
    3. AGENTLOUPE_REDACTION_ENABLED environment variable override
    4. Default (disabled)
    """
    global _ACTIVE_CONFIG

    with _CONFIG_LOCK:
        if _ACTIVE_CONFIG is not None:
            return _ACTIVE_CONFIG

    # Check database persistence if db_path or default db is accessible
    if db_path is not None:
        try:
            from agentloupe.storage.db import get_setting

            raw_cfg = get_setting("redaction_config", db_path=db_path)
            if raw_cfg:
                cfg_dict = json.loads(raw_cfg)
                cfg = RedactionConfig.from_dict(cfg_dict)
                with _CONFIG_LOCK:
                    _ACTIVE_CONFIG = cfg
                return cfg

            raw_enabled = get_setting("redaction_enabled", db_path=db_path)
            if raw_enabled is not None:
                en = raw_enabled.strip().lower() in ("1", "true", "yes", "on")
                cfg = RedactionConfig(enabled=en)
                with _CONFIG_LOCK:
                    _ACTIVE_CONFIG = cfg
                return cfg
        except Exception as exc:
            logger.debug("Could not read redaction setting from db_path %s: %s", db_path, exc)

    # Check environment variable
    env_val = os.environ.get(ENV_REDACTION_ENABLED)
    if env_val is not None:
        en = env_val.strip().lower() in ("1", "true", "yes", "on")
        return RedactionConfig(enabled=en)

    return RedactionConfig(enabled=False)


def set_redaction_config(
    config: RedactionConfig,
    persist: bool = True,
    db_path: str | Path | sqlite3.Connection | None = None,
) -> None:
    """Set active redaction configuration and optionally persist to SQLite settings."""
    global _ACTIVE_CONFIG

    with _CONFIG_LOCK:
        _ACTIVE_CONFIG = config

    if persist:
        try:
            from agentloupe.storage.db import set_setting

            set_setting(
                "redaction_config",
                json.dumps(config.to_dict()),
                db_path=db_path,
            )
            set_setting(
                "redaction_enabled",
                "true" if config.enabled else "false",
                db_path=db_path,
            )
        except Exception as exc:
            logger.debug("Failed to persist redaction setting to DB: %s", exc)


def reset_redaction_config() -> None:
    """Reset in-memory redaction configuration to uninitialized state."""
    global _ACTIVE_CONFIG
    with _CONFIG_LOCK:
        _ACTIVE_CONFIG = None


def redact_text(text: str, config: RedactionConfig | None = None) -> str:
    """Redact sensitive PII tokens from a string.

    Returns the string unchanged if redaction is disabled or text is empty.
    """
    if not text:
        return text

    cfg = config if config is not None else get_redaction_config()
    if not cfg.enabled:
        return text

    return mask_pii(text, categories=cfg.categories)


def redact_value(val: Any, config: RedactionConfig | None = None) -> Any:
    """Recursively redact strings, dictionaries, lists, sets, and tuples."""
    if val is None:
        return None

    cfg = config if config is not None else get_redaction_config()
    if not cfg.enabled:
        return val

    if isinstance(val, str):
        return redact_text(val, cfg)
    if isinstance(val, dict):
        return {k: redact_value(v, cfg) for k, v in val.items()}
    if isinstance(val, list):
        return [redact_value(item, cfg) for item in val]
    if isinstance(val, tuple):
        return tuple(redact_value(item, cfg) for item in val)
    if isinstance(val, set):
        return {redact_value(item, cfg) for item in val}

    return val


def redact_attributes(
    attrs: Mapping[str, Any] | None,
    config: RedactionConfig | None = None,
) -> dict[str, Any]:
    """Redact all string values and nested structures within a span attributes dict."""
    if not attrs:
        return {}

    cfg = config if config is not None else get_redaction_config()
    if not cfg.enabled:
        return dict(attrs)

    return {k: redact_value(v, cfg) for k, v in attrs.items()}
