"""SQLite database connection and lifecycle management for AgentLoupe."""

from __future__ import annotations

import os
from pathlib import Path
import sqlite3
from typing import Generator
from contextlib import contextmanager
import importlib.resources


DEFAULT_DB_DIR = ".agentloupe"
DEFAULT_DB_NAME = "traces.db"
ENV_DB_PATH = "AGENTLOUPE_DB_PATH"


def get_db_path(custom_path: str | Path | None = None) -> Path | str:
    """Resolve the path to the AgentLoupe SQLite database.

    Resolution order:
    1. Explicit custom_path argument
    2. AGENTLOUPE_DB_PATH environment variable
    3. Project-local .agentloupe/traces.db
    """
    if custom_path is not None:
        if str(custom_path) == ":memory:":
            return ":memory:"
        path = Path(custom_path).resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    env_path = os.environ.get(ENV_DB_PATH)
    if env_path:
        if env_path == ":memory:":
            return ":memory:"
        path = Path(env_path).resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    path = Path.cwd() / DEFAULT_DB_DIR / DEFAULT_NAME_fallback()
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def DEFAULT_NAME_fallback() -> str:
    return DEFAULT_DB_NAME


def get_connection(
    db_path: str | Path | None = None,
    timeout: float = 5.0,
    check_same_thread: bool = False,
) -> sqlite3.Connection:
    """Create and configure a SQLite connection with WAL mode and pragmas.

    Configures:
    - PRAGMA journal_mode=WAL;
    - PRAGMA synchronous=NORMAL;
    - PRAGMA foreign_keys=ON;
    - PRAGMA busy_timeout=5000;
    """
    resolved_path = get_db_path(db_path)
    conn = sqlite3.connect(
        database=str(resolved_path),
        timeout=timeout,
        check_same_thread=check_same_thread,
    )
    conn.row_factory = sqlite3.Row

    # Enable pragmas for high concurrency and safety
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    conn.execute("PRAGMA busy_timeout=5000;")

    return conn


def get_schema_sql() -> str:
    """Load the SQLite schema definition from schema.sql."""
    try:
        ref = importlib.resources.files("agentloupe.storage").joinpath("schema.sql")
        return ref.read_text(encoding="utf-8")
    except Exception:
        # Fallback to direct file path relative to this file
        schema_file = Path(__file__).parent / "schema.sql"
        return schema_file.read_text(encoding="utf-8")


def init_db(db_path: str | Path | None = None) -> sqlite3.Connection:
    """Initialize the database with the AgentLoupe schema and return the connection."""
    conn = get_connection(db_path)
    schema_sql = get_schema_sql()
    conn.executescript(schema_sql)
    conn.commit()
    return conn


@contextmanager
def db_session(db_path: str | Path | None = None) -> Generator[sqlite3.Connection, None, None]:
    """Context manager yielding an initialized connection and ensuring close."""
    conn = get_connection(db_path)
    try:
        yield conn
    finally:
        conn.close()
