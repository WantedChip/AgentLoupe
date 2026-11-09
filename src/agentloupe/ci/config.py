"""Configuration loader for AgentLoupe CI (v0.7.3).

Reads optional defaults from `.agentloupe/ci.toml`, `pyproject.toml` ([tool.agentloupe.ci]),
or an explicitly provided config path.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

try:
    import tomllib
except ImportError:
    try:
        import tomli as tomllib  # type: ignore
    except ImportError:
        tomllib = None  # type: ignore


DEFAULT_CONFIG_FILENAME = ".agentloupe/ci.toml"


def load_ci_config(
    config_path: str | Path | None = None,
    root_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Load CI configuration options from TOML file.

    Priority:
    1. Explicit config_path if specified and exists.
    2. `.agentloupe/ci.toml` in root_dir or parent directories.
    3. `[tool.agentloupe.ci]` section in `pyproject.toml` in root_dir or parent directories.

    Returns:
        Dictionary of configuration options, or empty dict if no config found or parser unavailable.
    """
    if tomllib is None:
        logger.debug("TOML parser not available; skipping config file discovery.")
        return {}

    # 1. Explicit path
    if config_path is not None:
        p = Path(config_path)
        if p.is_file():
            try:
                data = tomllib.loads(p.read_text(encoding="utf-8"))
                if "ci" in data and isinstance(data["ci"], dict):
                    return data["ci"]
                return data
            except Exception as e:
                logger.warning(f"Failed to parse config file '{p}': {e}")
                return {}
        else:
            logger.warning(f"Specified config file '{p}' does not exist.")
            return {}

    # 2. Search upwards for .agentloupe/ci.toml or pyproject.toml
    start_dir = Path(root_dir) if root_dir else Path.cwd()
    try:
        start_dir = start_dir.resolve()
    except Exception:
        pass

    search_dirs = [start_dir, *start_dir.parents]

    # First check .agentloupe/ci.toml
    for directory in search_dirs:
        ci_toml = directory / ".agentloupe" / "ci.toml"
        if ci_toml.is_file():
            try:
                data = tomllib.loads(ci_toml.read_text(encoding="utf-8"))
                if "ci" in data and isinstance(data["ci"], dict):
                    return data["ci"]
                return data
            except Exception as e:
                logger.warning(f"Failed to parse config file '{ci_toml}': {e}")

    # Next check pyproject.toml
    for directory in search_dirs:
        pyproject = directory / "pyproject.toml"
        if pyproject.is_file():
            try:
                data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
                ci_cfg = data.get("tool", {}).get("agentloupe", {}).get("ci")
                if isinstance(ci_cfg, dict):
                    return ci_cfg
            except Exception as e:
                logger.warning(f"Failed to parse pyproject.toml at '{pyproject}': {e}")

    return {}
