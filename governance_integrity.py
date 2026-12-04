"""Canonical SHA-256 helpers for persisted governance state.

These helpers provide tamper-evidence, not authentication: an attacker with
write access can recompute unkeyed hashes. Access control and signed/HMAC
custody remain separate concerns.
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows fallback is exercised there
    fcntl = None

try:
    import msvcrt
except ImportError:  # pragma: no cover - POSIX CI does not import this
    msvcrt = None

ALGORITHM = "sha256"
CANONICALIZATION = "json-sort-keys-compact-utf8"
GENESIS = "GENESIS"


class RevisionConflict(RuntimeError):
    """Raised when an in-memory state would overwrite a newer revision."""

    def __init__(self, path: str | Path, expected: int, actual: int):
        self.path = Path(path)
        self.expected = expected
        self.actual = actual
        super().__init__(
            f"governance state revision conflict for {self.path}: "
            f"expected {expected}, found {actual}"
        )


class StateLock:
    """Cross-process advisory lock for one governance-state file.

    The lock file is stable (``<state>.lock``) and deliberately never removed:
    unlinking a lock file while another process is waiting on it creates a new
    inode and defeats the lock. POSIX uses ``flock``; Windows uses
    ``msvcrt.locking`` and therefore always takes an exclusive lock.
    """

    def __init__(
        self,
        path: str | Path,
        *,
        shared: bool = False,
        timeout: float = 30.0,
    ):
        self.path = Path(path)
        self.lock_path = self.path.with_name(self.path.name + ".lock")
        self.shared = shared
        self.timeout = timeout
        self._handle = None

    def __enter__(self):
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.lock_path, os.O_CREAT | os.O_RDWR, 0o600)
        self._handle = os.fdopen(fd, "r+b", buffering=0)
        try:
            self._acquire()
        except BaseException:
            self._handle.close()
            self._handle = None
            raise
        return self

    def _acquire(self) -> None:
        handle = self._handle
        if handle is None:
            raise RuntimeError("lock handle is not open")
        deadline = time.monotonic() + max(0.0, self.timeout)
        if fcntl is not None:
            mode = fcntl.LOCK_SH if self.shared else fcntl.LOCK_EX
            while True:
                try:
                    fcntl.flock(handle.fileno(), mode | fcntl.LOCK_NB)
                    return
                except BlockingIOError:
                    if time.monotonic() >= deadline:
                        raise TimeoutError(f"timeout waiting for lock {self.lock_path}")
                    time.sleep(0.01)
        if msvcrt is not None:
            handle.seek(0, os.SEEK_END)
            if handle.tell() == 0:
                handle.write(b"\0")
                handle.flush()
            while True:
                try:
                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                    return
                except OSError:
                    if time.monotonic() >= deadline:
                        raise TimeoutError(f"timeout waiting for lock {self.lock_path}")
                    time.sleep(0.01)
        raise RuntimeError("no cross-process locking primitive is available")

    def __exit__(self, exc_type, exc, tb):
        handle = self._handle
        if handle is None:
            return False
        try:
            if fcntl is not None:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
            elif msvcrt is not None:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        finally:
            handle.close()
            self._handle = None
        return False


def write_json_atomic(path: str | Path, payload: Any) -> Path:
    """Write JSON under a unique temp file and atomically replace the target."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        dir=target.parent,
        prefix=f".{target.name}.",
        suffix=".tmp",
    )
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, target)
        try:
            target.chmod(0o600)
        except OSError:
            pass
        return target
    except BaseException:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha256_json(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()
