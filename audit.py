"""
Isaac – Audit Log (Append-Only)
================================
Jede Aktion die Isaac ausführt wird hier unveränderlich gespeichert.
Isaac kann seinen eigenen Audit-Log nicht löschen oder modifizieren.

Format: JSONL (eine JSON-Zeile pro Eintrag)
"""
from __future__ import annotations

import hashlib
import json
import time
import logging
import asyncio
import os
import re
import threading
import uuid
from pathlib import Path
from typing import Any, Mapping, Optional

from config import AUDIT_PATH
from governance_integrity import StateLock, write_json_atomic

log = logging.getLogger("Isaac.Audit")

# Thread-Lock plus cross-process StateLock; RLock allows _record to keep the
# buffer/tail update atomic while _write re-enters for the file append.
_write_lock = threading.RLock()

AUDIT_SEAL_PATH = AUDIT_PATH.with_name(AUDIT_PATH.name + ".seal.json")
AUDIT_SEAL_SCHEMA = "isaac.audit.seal.v1"
AUDIT_HASH_VERSION = 1
AUDIT_GENESIS = "GENESIS"


class AuditIntegrityError(RuntimeError):
    """Raised when the append-only audit log cannot be sealed safely."""


# ── Audit-Eintrag ──────────────────────────────────────────────────────────────
def _make_entry(
    typ: str,
    data: dict,
    *,
    run_id: str = "",
    caused_by_event_id: str = "",
    producer: str = "",
) -> dict:
    entry = {
        "event_id": str(uuid.uuid4()),
        "ts":   time.strftime("%Y-%m-%dT%H:%M:%S"),
        "ms":   int(time.time() * 1000),
        "typ":  typ,
        **data
    }
    if run_id:
        entry["run_id"] = str(run_id)
    if caused_by_event_id:
        entry["caused_by_event_id"] = str(caused_by_event_id)
    if producer:
        entry["producer"] = str(producer)
    return entry


def _canonical_entry(entry: Mapping[str, Any]) -> bytes:
    body = {key: value for key, value in entry.items() if key != "entry_hash"}
    return json.dumps(
        body,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode("utf-8")


def _entry_hash(entry: Mapping[str, Any]) -> str:
    return hashlib.sha256(_canonical_entry(entry)).hexdigest()


def _hash_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _fsync_parent(path: Path) -> None:
    """Persist directory metadata when the platform supports directory fsync."""
    try:
        handle = os.open(str(path), os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(handle)
    except OSError:
        pass
    finally:
        os.close(handle)


def _last_entry_from_handle(handle: Any) -> Optional[dict]:
    """Read the last complete JSONL record from an open binary handle."""
    handle.seek(0, os.SEEK_END)
    end = handle.tell()
    if end == 0:
        return None
    handle.seek(end - 1)
    if handle.read(1) != b"\n":
        raise AuditIntegrityError("audit log does not end with a complete line")

    position = end - 1
    start = 0
    while position > 0:
        position -= 1
        handle.seek(position)
        if handle.read(1) == b"\n":
            start = position + 1
            break
    handle.seek(start)
    raw = handle.read(end - start - 1)
    if not raw.strip():
        return None
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise AuditIntegrityError("audit log tail is not valid JSON") from exc


def _count_entries(data: bytes) -> int:
    return sum(1 for line in data.splitlines() if line.strip())


def _load_seal() -> Optional[dict]:
    if not AUDIT_SEAL_PATH.exists():
        return None
    try:
        seal = json.loads(AUDIT_SEAL_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise AuditIntegrityError("audit seal metadata is unreadable") from exc
    if not isinstance(seal, dict) or seal.get("schema") != AUDIT_SEAL_SCHEMA:
        raise AuditIntegrityError("audit seal metadata has an unknown schema")
    required = ("legacy_bytes", "legacy_hash", "sealed_count", "total_entries", "head_hash")
    if any(key not in seal for key in required):
        raise AuditIntegrityError("audit seal metadata is incomplete")
    return seal


def _seal_context(handle: Any) -> dict:
    """Return the chain context for the next append, or fail closed."""
    seal = _load_seal()
    if seal is not None:
        last = _last_entry_from_handle(handle)
        if not last or last.get("entry_hash") != seal.get("head_hash"):
            raise AuditIntegrityError("audit seal head does not match the log tail")
        return dict(seal)

    handle.seek(0)
    legacy = handle.read()
    if legacy and not legacy.endswith(b"\n"):
        raise AuditIntegrityError("legacy audit log does not end with a complete line")
    for raw_line in legacy.splitlines():
        if not raw_line.strip():
            continue
        try:
            item = json.loads(raw_line.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise AuditIntegrityError("legacy audit log contains invalid JSON") from exc
        if isinstance(item, dict) and (item.get("entry_hash") or item.get("prev_hash")):
            raise AuditIntegrityError("sealed audit entries exist without seal metadata")
    legacy_hash = AUDIT_GENESIS if not legacy else _hash_bytes(legacy)
    return {
        "schema": AUDIT_SEAL_SCHEMA,
        "algorithm": "sha256",
        "hash_version": AUDIT_HASH_VERSION,
        "legacy_bytes": len(legacy),
        "legacy_hash": legacy_hash,
        "sealed_count": 0,
        "total_entries": _count_entries(legacy),
        "head_hash": legacy_hash,
    }


def _write(entry: dict):
    """Schreibt einen Eintrag prozess- und thread-safe in die JSONL-Datei."""
    with _write_lock:
        with StateLock(AUDIT_PATH):
            AUDIT_PATH.parent.mkdir(parents=True, exist_ok=True)
            with open(AUDIT_PATH, "a+b", buffering=0) as f:
                # Byte offset is monotone for an append-only log and stays
                # unique even when two writers would otherwise observe the
                # same end-of-file position.
                f.seek(0, os.SEEK_END)
                entry["audit_revision"] = int(f.tell())
                seal = _seal_context(f)
                entry["prev_hash"] = seal["head_hash"]
                entry["hash_version"] = AUDIT_HASH_VERSION
                entry.pop("entry_hash", None)
                entry["entry_hash"] = _entry_hash(entry)
                line = json.dumps(entry, ensure_ascii=False, default=str)
                f.write((line + "\n").encode("utf-8"))
                f.flush()
                os.fsync(f.fileno())
            _fsync_parent(AUDIT_PATH.parent)

            seal["legacy_bytes"] = int(seal.get("legacy_bytes", 0))
            seal["legacy_hash"] = str(seal.get("legacy_hash") or AUDIT_GENESIS)
            seal["sealed_count"] = int(seal.get("sealed_count", 0)) + 1
            seal["total_entries"] = int(seal.get("total_entries", 0)) + 1
            seal["head_hash"] = entry["entry_hash"]
            seal["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
            write_json_atomic(AUDIT_SEAL_PATH, seal)
            _fsync_parent(AUDIT_PATH.parent)


def verify_audit_file(path: Optional[Path] = None,
                      seal_path: Optional[Path] = None) -> dict:
    """Verify the append-only log, its hash chain and its seal head."""
    audit_path = Path(path or AUDIT_PATH)
    seal_file = Path(seal_path or (audit_path.with_name(audit_path.name + ".seal.json")))
    with StateLock(audit_path, shared=True):
        if not audit_path.exists():
            if seal_file.exists():
                return {
                    "valid": False,
                    "status": "invalid",
                    "reason": "seal_without_log",
                    "entries_checked": 0,
                }
            return {
                "valid": True,
                "status": "empty",
                "reason": "audit_log_missing",
                "entries_checked": 0,
                "sealed_entries": 0,
            }

        data = audit_path.read_bytes()
        if data and not data.endswith(b"\n"):
            return {
                "valid": False,
                "status": "invalid",
                "reason": "truncated_line",
                "entries_checked": 0,
            }

        entries: list[dict] = []
        for line_number, raw_line in enumerate(data.splitlines(), 1):
            if not raw_line.strip():
                continue
            try:
                item = json.loads(raw_line.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                return {
                    "valid": False,
                    "status": "invalid",
                    "reason": "invalid_json",
                    "line_number": line_number,
                    "entries_checked": len(entries),
                }
            if not isinstance(item, dict):
                return {
                    "valid": False,
                    "status": "invalid",
                    "reason": "invalid_entry",
                    "line_number": line_number,
                    "entries_checked": len(entries),
                }
            entries.append(item)

        if not seal_file.exists():
            sealed = [
                item for item in entries
                if item.get("entry_hash") or item.get("prev_hash")
            ]
            if sealed:
                return {
                    "valid": False,
                    "status": "invalid",
                    "reason": "seal_metadata_missing",
                    "entries_checked": len(entries),
                }
            return {
                "valid": True,
                "status": "legacy-unverified",
                "reason": "legacy_log_has_no_seal",
                "entries_checked": len(entries),
                "sealed_entries": 0,
            }

        try:
            seal = json.loads(seal_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {
                "valid": False,
                "status": "invalid",
                "reason": "seal_metadata_unreadable",
                "entries_checked": len(entries),
            }
        if not isinstance(seal, dict) or seal.get("schema") != AUDIT_SEAL_SCHEMA:
            return {
                "valid": False,
                "status": "invalid",
                "reason": "seal_schema_mismatch",
                "entries_checked": len(entries),
            }

        try:
            legacy_bytes = int(seal["legacy_bytes"])
            sealed_count = int(seal["sealed_count"])
            total_entries = int(seal["total_entries"])
        except (KeyError, TypeError, ValueError):
            return {
                "valid": False,
                "status": "invalid",
                "reason": "seal_metadata_incomplete",
                "entries_checked": len(entries),
            }

        if legacy_bytes < 0 or legacy_bytes > len(data):
            return {
                "valid": False,
                "status": "invalid",
                "reason": "legacy_prefix_truncated",
                "entries_checked": len(entries),
            }
        legacy_raw = data[:legacy_bytes]
        expected_legacy = AUDIT_GENESIS if not legacy_raw else _hash_bytes(legacy_raw)
        if str(seal.get("legacy_hash") or "") != expected_legacy:
            return {
                "valid": False,
                "status": "invalid",
                "reason": "legacy_prefix_hash_mismatch",
                "entries_checked": len(entries),
            }

        first_sealed = next(
            (index for index, item in enumerate(entries)
             if item.get("entry_hash") or item.get("prev_hash")),
            None,
        )
        if first_sealed is None:
            return {
                "valid": False,
                "status": "invalid",
                "reason": "seal_without_entries",
                "entries_checked": len(entries),
            }

        expected_previous = expected_legacy
        sealed_entries = 0
        for index, item in enumerate(entries):
            if index < first_sealed:
                if item.get("entry_hash") or item.get("prev_hash"):
                    return {
                        "valid": False,
                        "status": "invalid",
                        "reason": "sealed_entry_before_prefix_end",
                        "entry_index": index,
                        "entries_checked": index,
                    }
                continue
            if not item.get("entry_hash") or not item.get("prev_hash"):
                return {
                    "valid": False,
                    "status": "invalid",
                    "reason": "unsealed_entry_after_seal",
                    "entry_index": index,
                    "entries_checked": index,
                }
            if item.get("hash_version") != AUDIT_HASH_VERSION:
                return {
                    "valid": False,
                    "status": "invalid",
                    "reason": "hash_version_mismatch",
                    "entry_index": index,
                    "entries_checked": index,
                }
            if str(item.get("prev_hash") or "") != expected_previous:
                return {
                    "valid": False,
                    "status": "invalid",
                    "reason": "prev_hash_mismatch",
                    "entry_index": index,
                    "entries_checked": index,
                }
            if str(item.get("entry_hash") or "") != _entry_hash(item):
                return {
                    "valid": False,
                    "status": "invalid",
                    "reason": "entry_hash_mismatch",
                    "entry_index": index,
                    "entries_checked": index,
                }
            expected_previous = str(item["entry_hash"])
            sealed_entries += 1

        if sealed_entries != sealed_count:
            return {
                "valid": False,
                "status": "invalid",
                "reason": "sealed_count_mismatch",
                "entries_checked": len(entries),
                "sealed_entries": sealed_entries,
            }
        if len(entries) != total_entries:
            return {
                "valid": False,
                "status": "invalid",
                "reason": "entry_count_mismatch",
                "entries_checked": len(entries),
                "sealed_entries": sealed_entries,
            }
        if expected_previous != str(seal.get("head_hash") or ""):
            return {
                "valid": False,
                "status": "invalid",
                "reason": "seal_head_mismatch",
                "entries_checked": len(entries),
                "sealed_entries": sealed_entries,
            }

        return {
            "valid": True,
            "status": "verified",
            "algorithm": "sha256",
            "entries_checked": len(entries),
            "legacy_entries": first_sealed,
            "sealed_entries": sealed_entries,
            "head_hash": expected_previous,
        }


# ── Redaktion am Schreibpfad ───────────────────────────────────────────────────
_TOKEN_COUNT_KEYS = frozenset({
    "input_tokens",
    "output_tokens",
    "total_tokens",
    "prompt_tokens",
    "completion_tokens",
    "cached_tokens",
    "cache_write_tokens",
    "reasoning_tokens",
})

_REDACT_KEY_FRAGMENTS = (
    "api_key",
    "apikey",
    "authorization",
    "password",
    "secret",
    "token",
    "credential",
    "cookie",
    "private_key",
)

_EMAIL_RE = re.compile(
    r"(?<![\w.+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}(?![\w.-])"
)
_BEARER_RE = re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]{8,}", re.IGNORECASE)
_PRIVATE_KEY_RE = re.compile(
    r"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----.*?"
    r"-----END (?:[A-Z0-9 ]+ )?PRIVATE KEY-----",
    re.DOTALL,
)
# A field limit can cut the block before its END marker. Once a block has
# started, redact everything that survived the cut instead of leaving the
# header and partial key material in the log.
_PRIVATE_KEY_TRUNCATED_RE = re.compile(
    r"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----.*\Z",
    re.DOTALL,
)
_JWT_RE = re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b")
_API_KEY_RE = re.compile(
    r"\b(?:sk|pk|rk|ghp|gho|ghu|ghs|ghr|xox[baprs]|AKIA|ASIA)[-_A-Za-z0-9]{8,}\b",
    re.IGNORECASE,
)
_KEY_ASSIGN_RE = re.compile(
    r"(?i)\b(api[_-]?key|token|password|secret)\s*[:=]\s*[^\s,;]+"
)
_PHONE_RE = re.compile(
    r"(?<![\w])(?:\+\d{1,3}[\s()./-]?|\b00\d{1,3}[\s()./-]?|\b0|\(\d{2,5}\))"
    r"(?:\d[\s()./-]?){6,14}\d(?![\w])"
)


def _is_token_count(key: str, value: Any) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return key.lower().rsplit(".", 1)[-1] in _TOKEN_COUNT_KEYS


def redact_audit_text(value: str) -> str:
    """Redact common secrets and PII from free text before persistence."""
    if not isinstance(value, str) or not value:
        return value
    redacted = _PRIVATE_KEY_RE.sub("[REDACTED_PRIVATE_KEY]", value)
    redacted = _PRIVATE_KEY_TRUNCATED_RE.sub("[REDACTED_PRIVATE_KEY]", redacted)
    redacted = _BEARER_RE.sub("Bearer [REDACTED]", redacted)
    redacted = _JWT_RE.sub("[REDACTED_JWT]", redacted)
    redacted = _API_KEY_RE.sub("[REDACTED_API_KEY]", redacted)
    redacted = _KEY_ASSIGN_RE.sub(lambda match: f"{match.group(1)}=[REDACTED]", redacted)
    redacted = _EMAIL_RE.sub("[REDACTED_EMAIL]", redacted)
    redacted = _PHONE_RE.sub("[REDACTED_PHONE]", redacted)
    return redacted


def _redact_audit_value(value: Any, *, key: str = "") -> Any:
    lowered = key.lower()
    if (
        any(fragment in lowered for fragment in _REDACT_KEY_FRAGMENTS)
        and not _is_token_count(key, value)
    ):
        return "[REDACTED]"
    if isinstance(value, Mapping):
        return {
            str(item_key): _redact_audit_value(item_value, key=str(item_key))
            for item_key, item_value in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [_redact_audit_value(item, key=key) for item in value]
    if isinstance(value, str):
        return redact_audit_text(value)
    return value


def redact_audit_data(data: Mapping[str, Any]) -> dict:
    """Apply key- and value-based redaction to an audit payload."""
    return {
        str(key): _redact_audit_value(value, key=str(key))
        for key, value in (data or {}).items()
    }


def _audit_raw_mode() -> bool:
    return os.getenv("ISAAC_AUDIT_RAW", "").strip().lower() in {"1", "true", "yes", "on"}


# ── Öffentliche API ────────────────────────────────────────────────────────────
class AuditLog:
    """
    Append-Only Audit Log für Isaac.
    Alle Methoden sind sync und async verfügbar.
    """

    # Puffer für Dashboard (letzten N Einträge im RAM)
    _buffer:     list[dict] = []
    _max_buffer: int        = 1000
    _callbacks:  list       = []   # WebSocket-Callbacks
    _raw_mode_announced: bool = False

    @classmethod
    def _record(
        cls,
        typ: str,
        data: dict,
        *,
        run_id: str = "",
        caused_by_event_id: str = "",
        producer: str = "",
    ) -> dict:
        with _write_lock:
            raw_mode = _audit_raw_mode()
            if raw_mode:
                if not cls._raw_mode_announced:
                    cls._raw_mode_announced = True
                    announcement = _make_entry(
                        "audit",
                        {
                            "aktion": "raw_mode_enabled",
                            "detail": "ISAAC_AUDIT_RAW is active; payload redaction bypassed",
                            "erfolg": True,
                        },
                        producer="audit",
                    )
                    announcement["redaction"] = "system"
                    _write(announcement)
                    cls._buffer.append(announcement)
                payload = dict(data)
                entry = _make_entry(
                    typ,
                    payload,
                    run_id=run_id,
                    caused_by_event_id=caused_by_event_id,
                    producer=producer,
                )
                entry["redaction"] = "raw_owner_mode"
            else:
                entry = _make_entry(
                    typ,
                    redact_audit_data(data),
                    run_id=run_id,
                    caused_by_event_id=caused_by_event_id,
                    producer=producer,
                )
            _write(entry)
            cls._buffer.append(entry)
            if len(cls._buffer) > cls._max_buffer:
                cls._buffer = cls._buffer[-cls._max_buffer:]
        # Callbacks notifizieren (für WebSocket-Push)
        for cb in cls._callbacks:
            try:
                cb(entry)
            except Exception:
                pass
        return entry

    @classmethod
    def verify(cls, path: Optional[Path] = None,
               seal_path: Optional[Path] = None) -> dict:
        """Verify the on-disk hash chain and seal head."""
        return verify_audit_file(path, seal_path)

    @classmethod
    def register_callback(cls, fn):
        """WebSocket-Server registriert sich hier für Live-Push."""
        cls._callbacks.append(fn)

    @classmethod
    def unregister_callback(cls, fn):
        cls._callbacks = [c for c in cls._callbacks if c != fn]

    # ── Log-Typen ──────────────────────────────────────────────────────────────
    @classmethod
    def action(cls, caller: str, aktion: str, detail: str = "",
               level: int = 0, erfolg: bool = True, task_id: str = "",
               data: Optional[dict] = None, run_id: str = "",
               caused_by_event_id: str = "", producer: str = ""):
        payload = {
            "caller": caller, "aktion": aktion,
            "detail": detail[:200], "level": level, "erfolg": erfolg
        }
        if data:
            payload.update(dict(data))
        if task_id:
            payload["task_id"] = str(task_id)
        return cls._record(
            "action",
            payload,
            run_id=run_id,
            caused_by_event_id=caused_by_event_id,
            producer=producer,
        )

    @classmethod
    def task(cls, task_id: str, status: str, detail: str = "",
             score: float = 0.0, iteration: int = 0, run_id: str = "",
             caused_by_event_id: str = "", producer: str = ""):
        return cls._record(
            "task",
            {
                "task_id": task_id, "status": status,
                "detail": detail[:300], "score": score, "iteration": iteration
            },
            run_id=run_id,
            caused_by_event_id=caused_by_event_id,
            producer=producer,
        )

    @classmethod
    def instance(cls, instance_id: str, event: str, provider: str = "",
                 detail: str = ""):
        cls._record("instance", {
            "instance_id": instance_id, "event": event,
            "provider": provider, "detail": detail[:200]
        })

    @classmethod
    def quality(cls, task_id: str, score: float, scores: dict,
                iteration: int, action_taken: str):
        cls._record("quality", {
            "task_id": task_id, "score": score,
            "scores": scores, "iteration": iteration,
            "action_taken": action_taken
        })

    @classmethod
    def privilege(cls, data: dict):
        cls._record("privilege", data)

    @classmethod
    def error(cls, caller: str, fehler: str, detail: str = ""):
        entry = cls._record("error", {
            "caller": caller, "fehler": fehler[:200], "detail": detail[:300]
        })
        log.error(f"[{caller}] {fehler}")
        return entry

    @classmethod
    def steffen_input(cls, text: str):
        cls._record("steffen_input", {"text": text[:500]})

    @classmethod
    def isaac_output(cls, text: str, task_id: str = ""):
        raw = text or ""
        # Keep a short preview for dense dashboards AND enough full text to
        # recover the last answer for owner follow-ups (was 500 — too short).
        cls._record(
            "isaac_output",
            {
                "text": raw[:4000],
                "text_preview": raw[:500],
                "text_len": len(raw),
                "task_id": task_id,
            },
        )

    @classmethod
    def memory_write(cls, caller: str, typ: str, key: str):
        cls._record("memory", {
            "caller": caller, "op": "write", "typ": typ, "key": key[:100]
        })

    @classmethod
    def internet(cls, caller: str, url: str, status: int = 0):
        cls._record("internet", {
            "caller": caller, "url": url[:200], "status": status
        })

    @classmethod
    def system_cmd(cls, caller: str, cmd: str, returncode: int = 0):
        # Systembefehl immer voll loggen
        return cls._record("system_cmd", {
            "caller": caller, "cmd": cmd[:300], "returncode": returncode
        })


    @classmethod
    def capability(cls, decision: dict):
        """Record an Isaac 2.0 R/W/X capability decision."""
        return cls._record("capability", dict(decision or {}))

    @classmethod
    def confirmation(cls, status: str, aktion: str, queue_id: str, reason: str = ""):
        cls._record("confirmation", {
            "status": status, "aktion": aktion, "queue_id": queue_id, "reason": reason[:300]
        })

    @classmethod
    def development(cls, event_type: str, target_kind: str, target_key: str,
                    delta: float = 0.0, reason: str = ""):
        cls._record("development", {
            "event_type": event_type,
            "target_kind": target_kind,
            "target_key": target_key[:100],
            "delta": delta,
            "reason": reason[:300],
        })

    # ── Lesen ──────────────────────────────────────────────────────────────────
    @classmethod
    def recent(cls, n: int = 100, typ: Optional[str] = None) -> list[dict]:
        """Gibt die letzten n Einträge aus dem RAM-Puffer zurück."""
        if typ:
            filtered = [e for e in cls._buffer if e.get("typ") == typ]
            return filtered[-n:]
        return cls._buffer[-n:]

    @classmethod
    def read_from_disk(cls, n: int = 500) -> list[dict]:
        """Liest die letzten n Einträge als konsistenten Snapshot von Disk."""
        with StateLock(AUDIT_PATH, shared=True):
            if not AUDIT_PATH.exists():
                return []
            lines = []
            with open(AUDIT_PATH, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line:
                        try:
                            lines.append(json.loads(line))
                        except json.JSONDecodeError:
                            pass
            return lines[-n:]

    @classmethod
    def stats(cls) -> dict:
        buffer = cls._buffer
        typen: dict[str, int] = {}
        for e in buffer:
            typen[e.get("typ", "?")] = typen.get(e.get("typ", "?"), 0) + 1
        return {
            "total_buffer": len(buffer),
            "by_type":      typen,
            "audit_file_kb": round(AUDIT_PATH.stat().st_size / 1024, 1)
                             if AUDIT_PATH.exists() else 0,
        }


# ── Audit-Verifikation als Modul-CLI ───────────────────────────────────────────
def _main(argv: Optional[list[str]] = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Verify Isaac's append-only audit log.")
    parser.add_argument("--verify", action="store_true", help="Verify hash chain and seal.")
    parser.add_argument("--path", default="", help="Audit JSONL path (default: configured AUDIT_PATH).")
    parser.add_argument("--seal", default="", help="Seal metadata path.")
    args = parser.parse_args(argv)
    if not args.verify:
        parser.error("--verify is required")

    result = verify_audit_file(
        Path(args.path) if args.path else None,
        Path(args.seal) if args.seal else None,
    )
    print(json.dumps({
        "schema": "isaac.audit.verify.v1",
        "path": str(Path(args.path) if args.path else AUDIT_PATH),
        "seal_path": str(
            Path(args.seal) if args.seal else
            (Path(args.path).with_name(Path(args.path).name + ".seal.json")
             if args.path else AUDIT_SEAL_PATH)
        ),
        **result,
    }, ensure_ascii=False, sort_keys=True))
    return 0 if result.get("valid") else 5


# ── Privilege-Hook registrieren ────────────────────────────────────────────────
def _privilege_hook(data: dict):
    AuditLog.privilege(data)

def setup_privilege_audit():
    """Verbindet Privilege-Gate mit Audit-Log."""
    from privilege import get_gate
    get_gate().set_audit_fn(_privilege_hook)


if __name__ == "__main__":
    raise SystemExit(_main())
