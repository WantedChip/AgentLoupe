"""GitHub Actions integration module for AgentLoupe CI (v0.7.5).

Re-exports comment formatting and sticky PR comment posting utilities.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
from typing import Any

_COMMENT_SCRIPT = (
    Path(__file__).resolve().parents[3] / ".github" / "actions" / "agentloupe-ci" / "comment.py"
)

if _COMMENT_SCRIPT.is_file():
    _spec = importlib.util.spec_from_file_location("agentloupe_ci_comment", _COMMENT_SCRIPT)
    if _spec and _spec.loader:
        _mod = importlib.util.module_from_spec(_spec)
        _spec.loader.exec_module(_mod)
        format_pr_comment = _mod.format_pr_comment
        post_or_update_comment = _mod.post_or_update_comment
        main = _mod.main
else:
    def format_pr_comment(*args: Any, **kwargs: Any) -> str:  # type: ignore
        raise ImportError(f"Cannot locate comment script at {_COMMENT_SCRIPT}")

    def post_or_update_comment(*args: Any, **kwargs: Any) -> dict[str, Any]:  # type: ignore
        raise ImportError(f"Cannot locate comment script at {_COMMENT_SCRIPT}")

    def main(*args: Any, **kwargs: Any) -> int:  # type: ignore
        raise ImportError(f"Cannot locate comment script at {_COMMENT_SCRIPT}")

__all__ = [
    "format_pr_comment",
    "main",
    "post_or_update_comment",
]
