"""Lazy process launcher and lifecycle management for AgentLoupe local server."""

from __future__ import annotations

from contextlib import contextmanager
import json
import logging
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import time
from typing import Any, Generator

import httpx

from agentloupe.storage.db import get_db_path

logger = logging.getLogger(__name__)

DEFAULT_LOCK_FILE = "server.lock"
HEALTH_CHECK_PATH = "/health"


def get_lock_path(db_path: str | Path | None = None) -> Path:
    """Resolve the path to the server lockfile (.agentloupe/server.lock)."""
    resolved_db = get_db_path(db_path)
    if str(resolved_db) == ":memory:":
        parent = Path.cwd() / ".agentloupe"
    else:
        parent = Path(resolved_db).parent

    parent.mkdir(parents=True, exist_ok=True)
    return parent / DEFAULT_LOCK_FILE


def read_lock(lock_path: Path) -> dict[str, Any] | None:
    """Read and parse the lockfile JSON, returning None if missing or invalid."""
    if not lock_path.exists():
        return None
    try:
        content = lock_path.read_text(encoding="utf-8")
        data = json.loads(content)
        if isinstance(data, dict) and "pid" in data and "port" in data:
            return data
    except Exception:
        pass
    return None


def write_lock(lock_path: Path, data: dict[str, Any]) -> None:
    """Write lockfile atomically."""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = lock_path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    try:
        tmp.replace(lock_path)
    except Exception:
        # Fallback on platforms where replace over existing file may lock
        lock_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        tmp.unlink(missing_ok=True)


def remove_lock(lock_path: Path) -> None:
    """Remove lockfile if present."""
    try:
        lock_path.unlink(missing_ok=True)
    except Exception:
        pass


def is_process_alive(pid: int) -> bool:
    """Check whether a process with the given PID is currently running."""
    if pid <= 0:
        return False

    if os.name == "nt":
        import ctypes

        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        SYNCHRONIZE = 0x00100000
        STILL_ACTIVE = 259

        handle = ctypes.windll.kernel32.OpenProcess(
            PROCESS_QUERY_LIMITED_INFORMATION | SYNCHRONIZE,
            False,
            pid,
        )
        if not handle:
            return False

        exit_code = ctypes.c_ulong()
        success = ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code))
        ctypes.windll.kernel32.CloseHandle(handle)
        if not success:
            return False
        return exit_code.value == STILL_ACTIVE
    else:
        try:
            os.kill(pid, 0)
            return True
        except (OSError, ProcessLookupError, PermissionError):
            return False


def check_health(port: int, timeout: float = 1.0) -> bool:
    """Query GET /health on localhost:port to verify AgentLoupe server is alive and ready."""
    try:
        url = f"http://127.0.0.1:{port}{HEALTH_CHECK_PATH}"
        resp = httpx.get(url, timeout=timeout)
        if resp.status_code == 200:
            data = resp.json()
            return data.get("status") == "ok"
    except Exception:
        pass
    return False


def is_server_running(port: int | None = None, db_path: str | Path | None = None) -> bool:
    """Check if the server is currently running, either at given port or per lockfile."""
    if port is not None:
        return check_health(port)

    lock_path = get_lock_path(db_path)
    lock_info = read_lock(lock_path)
    if not lock_info:
        return False

    pid = lock_info.get("pid")
    lock_port = lock_info.get("port")
    if pid and is_process_alive(pid) and lock_port and check_health(lock_port):
        return True
    return False


def get_running_server_info(db_path: str | Path | None = None) -> dict[str, Any] | None:
    """Retrieve info about the running server from the lockfile if it is currently healthy."""
    lock_path = get_lock_path(db_path)
    lock_info = read_lock(lock_path)
    if not lock_info:
        return None

    pid = lock_info.get("pid")
    port = lock_info.get("port")
    if pid and is_process_alive(pid) and port and check_health(port):
        return {
            "pid": pid,
            "port": port,
            "base_url": f"http://127.0.0.1:{port}",
            "started_at": lock_info.get("started_at"),
            "last_activity": lock_info.get("last_activity"),
            "db_path": lock_info.get("db_path"),
        }
    return None


def find_free_port() -> int:
    """Locate an ephemeral free TCP port on localhost."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        s.listen(1)
        port = s.getsockname()[1]
        return port


@contextmanager
def spawn_file_lock(lock_path: Path, timeout: float = 15.0) -> Generator[None, None, None]:
    """Atomic cross-process file lock preventing concurrent server spawn races."""
    spawn_lock_file = lock_path.parent / (lock_path.name + ".spawn")
    spawn_lock_file.parent.mkdir(parents=True, exist_ok=True)
    start = time.monotonic()
    f = open(spawn_lock_file, "a+")
    locked = False
    try:
        while time.monotonic() - start < timeout:
            try:
                if os.name == "nt":
                    import msvcrt
                    f.seek(0)
                    msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                    locked = True
                    break
                else:
                    import fcntl
                    fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    locked = True
                    break
            except (OSError, IOError, BlockingIOError):
                time.sleep(0.05)

        if not locked:
            raise TimeoutError(f"Could not acquire spawn lock on {spawn_lock_file} within {timeout}s")
        yield
    finally:
        if locked:
            try:
                if os.name == "nt":
                    import msvcrt
                    f.seek(0)
                    msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(f.fileno(), fcntl.LOCK_UN)
            except Exception:
                pass
        try:
            f.close()
        except Exception:
            pass


def ensure_server_running(
    db_path: str | Path | None = None,
    timeout: float = 10.0,
) -> tuple[int, str]:
    """Ensure that the local AgentLoupe server is running, starting it lazily if needed.

    Returns:
        tuple[int, str]: (port, base_url), e.g. (54321, "http://127.0.0.1:54321")
    """
    lock_path = get_lock_path(db_path)

    # Fast path: check existing server
    lock_info = read_lock(lock_path)
    if lock_info:
        port = lock_info.get("port")
        pid = lock_info.get("pid")
        if port and check_health(port):
            return port, f"http://127.0.0.1:{port}"

    # Slow path: acquire atomic spawn lock
    with spawn_file_lock(lock_path, timeout=timeout):
        # Double check inside lock
        lock_info = read_lock(lock_path)
        if lock_info:
            port = lock_info.get("port")
            pid = lock_info.get("pid")
            if port and check_health(port):
                return port, f"http://127.0.0.1:{port}"
            # Stale lock: clean it up
            remove_lock(lock_path)

        port = find_free_port()
        resolved_db = get_db_path(db_path)

        cmd = [
            sys.executable,
            "-m",
            "uvicorn",
            "agentloupe.server.app:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--log-level",
            "warning",
        ]

        env = os.environ.copy()
        if str(resolved_db) != ":memory:":
            env["AGENTLOUPE_DB_PATH"] = str(resolved_db)

        # Ensure src directory is in PYTHONPATH
        src_dir = str(Path(__file__).resolve().parent.parent.parent)
        cur_pp = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = f"{src_dir}{os.pathsep}{cur_pp}" if cur_pp else src_dir

        if os.name == "nt":
            flags = (
                subprocess.DETACHED_PROCESS
                | subprocess.CREATE_NEW_PROCESS_GROUP
                | subprocess.CREATE_NO_WINDOW
            )
            proc = subprocess.Popen(
                cmd,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=flags,
                close_fds=True,
            )
        else:
            proc = subprocess.Popen(
                cmd,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
                close_fds=True,
            )

        start_time = time.monotonic()
        while time.monotonic() - start_time < timeout:
            if proc.poll() is not None:
                raise RuntimeError(
                    f"AgentLoupe server process exited prematurely with return code {proc.returncode}"
                )
            if check_health(port, timeout=0.3):
                lock_data = {
                    "pid": proc.pid,
                    "port": port,
                    "started_at": time.time(),
                    "last_activity": time.time(),
                    "db_path": str(resolved_db),
                }
                write_lock(lock_path, lock_data)
                return port, f"http://127.0.0.1:{port}"
            time.sleep(0.1)

        # Timeout reached: terminate process
        try:
            proc.kill()
        except Exception:
            pass
        raise TimeoutError(f"AgentLoupe server did not respond on port {port} within {timeout}s")


def stop_server(
    db_path: str | Path | None = None,
    timeout: float = 5.0,
) -> bool:
    """Stop the running AgentLoupe server associated with the lockfile.

    Returns:
        bool: True if stopped or already stopped.
    """
    lock_path = get_lock_path(db_path)
    lock_info = read_lock(lock_path)
    if not lock_info:
        remove_lock(lock_path)
        return True

    pid = lock_info.get("pid")
    port = lock_info.get("port")

    # Attempt graceful shutdown via POST /shutdown
    if port:
        try:
            httpx.post(f"http://127.0.0.1:{port}/shutdown", timeout=1.0)
        except Exception:
            pass

    # Wait for process exit
    if pid and is_process_alive(pid):
        deadline = time.monotonic() + 1.5
        while time.monotonic() < deadline:
            if not is_process_alive(pid):
                break
            time.sleep(0.05)

    # Force terminate if still alive
    if pid and is_process_alive(pid):
        try:
            if os.name == "nt":
                subprocess.run(
                    ["taskkill", "/F", "/T", "/PID", str(pid)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                )
            else:
                os.kill(pid, signal.SIGTERM)
                time.sleep(0.1)
                if is_process_alive(pid):
                    os.kill(pid, signal.SIGKILL)
        except Exception:
            pass

    remove_lock(lock_path)
    return True
