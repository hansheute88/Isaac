"""
Isaac – Gedächtnis (SQLite)
============================
Persistentes, durchsuchbares Gedächtnis auf drei Ebenen:

  1. Working Memory    – letzte N Konversationen (RAM + DB)
  2. Faktenspeicher    – Steffen-Wissen, Korrekturen, Kontext
  3. Direktiven-Store  – Steffen-Direktiven (permanent)

SQLite ist atomar: kein Datenverlust bei Absturz.
FTS5 für Volltextsuche.
"""
from __future__ import annotations

import sqlite3
import json
import time
import logging
import re
import hashlib
import hmac
import os
import stat
from datetime import datetime, timedelta
from pathlib import Path
from dataclasses import dataclass, field, asdict
from typing import Optional, Any, Callable
from contextlib import contextmanager
from enum import Enum
from isaac_runtime_audit import audited_surface


# Evidenz-Frische im Retrieval: der Kontext zeigt, wie alt eine Erinnerung ist,
# statt jede Erinnerung gleich aktuell aussehen zu lassen. StaleBench
# (arXiv 2611.19752) zeigt, dass Leser ohne Datumsangabe zwischen alter und
# aktueller Aussage 29,5 bzw. 65,6 Punkte schlechter unterscheiden.
# Nur Sichtbarkeit, kein Filter: nichts wird verworfen oder umsortiert.
STALE_EVIDENCE_DAYS = 30


def evidence_recency(
    stamp: Any, *, now: datetime | None = None
) -> tuple[str, int | None, bool]:
    """Alter einer Evidenz: (observed_at, age_days, stale).

    Robust gegen fehlende/kaputte Zeitstempel: dann ("", None, False) und
    keine Aussage über Aktualität.
    """
    raw = str(stamp or "").strip()
    if not raw:
        return "", None, False
    parsed: datetime | None = None
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
            try:
                parsed = datetime.strptime(raw, fmt)
                break
            except ValueError:
                continue
    if parsed is None:
        return "", None, False
    if now is not None:
        ref = now
    elif parsed.tzinfo is not None:
        ref = datetime.now(parsed.tzinfo)
    else:
        ref = datetime.now()
    if (ref.tzinfo is None) != (parsed.tzinfo is None):
        parsed = parsed.replace(tzinfo=None)
        ref = ref.replace(tzinfo=None)
    age_days = max(0, int((ref - parsed).total_seconds() // 86400))
    return parsed.isoformat(timespec="seconds"), age_days, age_days >= STALE_EVIDENCE_DAYS


class EpistemicClass(Enum):
    FACT            = "FACT"
    OBSERVATION     = "OBSERVATION"
    USER_ASSERTION  = "USER_ASSERTION"
    INFERENCE       = "INFERENCE"
    HYPOTHESIS      = "HYPOTHESIS"
    AGENT_GENERATED = "AGENT_GENERATED"
    VERIFIED        = "VERIFIED"
    CONTRADICTED    = "CONTRADICTED"
    UNCERTAINTY_EVENT = "UNCERTAINTY_EVENT"


class MemoryAdmissionStatus(str, Enum):
    """Whether an epistemic entry may be reused as persistent knowledge."""

    TENTATIVE = "TENTATIVE"
    ADMITTED = "ADMITTED"
    REJECTED = "REJECTED"
    REVOKED = "REVOKED"


_TS_FORMATS = (
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%Y-%m-%d",
)


def _parse_ts(value: Any) -> Optional[datetime]:
    text = str(value or "").strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1]
    if "." in text:
        text = text.split(".", 1)[0]
    for fmt in _TS_FORMATS:
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def _decode_provenance(raw: Any) -> dict[str, Any]:
    text = str(raw or "").strip()
    if not text:
        return {}
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return {"note": text}
    return data if isinstance(data, dict) else {"note": text}


def _decode_json_object(raw: Any) -> dict[str, Any]:
    text = str(raw or "").strip()
    if not text:
        return {}
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return {"integrity_error": "invalid_json_object"}
    return data if isinstance(data, dict) else {"integrity_error": "json_value_not_object"}


def _contains_verbatim_quote(source_text: str, quote: str) -> bool:
    source = re.sub(r"\s+", " ", str(source_text or "").strip())
    needle = re.sub(r"\s+", " ", str(quote or "").strip())
    if not source or not needle:
        return False
    pattern = r"(?<!\w)" + re.escape(needle) + r"(?!\w)"
    return re.search(pattern, source, flags=re.IGNORECASE | re.UNICODE) is not None


# ── Semantik-Verifier-Vertrag (Phase 1, fail-closed) ─────────────────────────
# Ein vom Aufrufer gesetzter String (semantic_verification="passed") ist nur eine
# Behauptung, kein Nachweis. Nur eine im Prozess registrierte Prüfinstanz darf
# ein Prüfergebnis liefern. Ohne registrierten Verifier bleibt Admission zu.
_NEGATION_TOKENS = frozenset({
    "not", "no", "never", "none", "cannot", "cant", "dont", "doesnt",
    "isnt", "arent", "wasnt", "werent", "nicht", "kein", "keine", "keinen",
    "keiner", "keines", "ohne", "niemals", "nie",
})
_NEGATION_WINDOW = 3


def _quote_contradicts_claim(quote: str, claim: str) -> bool:
    """Konservativer Widerspruchs-Screen: Claim im Zitat, aber negiert davor."""
    source = re.sub(r"\s+", " ", str(quote or "").strip())
    needle = re.sub(r"\s+", " ", str(claim or "").strip())
    if not source or not needle:
        return False
    pattern = r"(?<!\w)" + re.escape(needle) + r"(?!\w)"
    for match in re.finditer(pattern, source, flags=re.IGNORECASE | re.UNICODE):
        tokens = re.findall(r"\w+", source[: match.start()].lower())
        if any(token in _NEGATION_TOKENS for token in tokens[-_NEGATION_WINDOW:]):
            return True
    return False


@dataclass(frozen=True)
class SemanticVerifier:
    """Registered trust boundary for claim-support verification."""

    verifier_id: str
    version: str
    method: str
    evaluator: Callable[..., dict[str, Any]]


_SEMANTIC_VERIFIERS: dict[str, SemanticVerifier] = {}


def register_semantic_verifier(
    verifier_id: str,
    *,
    version: str,
    method: str,
    evaluator: Callable[..., dict[str, Any]],
) -> SemanticVerifier:
    """Register one trusted verification instance for this process."""
    vid = str(verifier_id or "").strip()
    ver = str(version or "").strip()
    how = str(method or "").strip()
    if not vid or len(vid) > 128:
        raise ValueError("verifier_id must be a non-empty identifier")
    if not ver:
        raise ValueError("verifier version is required")
    if not how:
        raise ValueError("verifier method is required")
    if not callable(evaluator):
        raise ValueError("verifier evaluator must be callable")
    verifier = SemanticVerifier(vid, ver, how, evaluator)
    _SEMANTIC_VERIFIERS[vid] = verifier
    return verifier


def unregister_semantic_verifier(verifier_id: str) -> None:
    _SEMANTIC_VERIFIERS.pop(str(verifier_id or "").strip(), None)


def get_registered_semantic_verifier(verifier_id: str) -> Optional[SemanticVerifier]:
    return _SEMANTIC_VERIFIERS.get(str(verifier_id or "").strip())


def _evaluate_semantic_verifier(
    verifier: SemanticVerifier,
    *,
    claim: str,
    quote: str,
    source_text: str,
    source_id: str,
    source_hash: str,
    quote_hash: str,
    claim_hash: str,
) -> Optional[dict[str, Any]]:
    """Run a registered verifier; any error or malformed output fails closed."""
    try:
        raw = verifier.evaluator(
            claim=claim,
            quote=quote,
            source_text=source_text,
            source_id=source_id,
            source_hash=source_hash,
            quote_hash=quote_hash,
            claim_hash=claim_hash,
        )
    except Exception:
        return None
    if not isinstance(raw, dict):
        return None
    verdict = str(raw.get("verdict") or "").strip().lower()
    if verdict not in {"supported", "unsupported", "contradicted"}:
        return None
    supports_claim = raw.get("supports_claim")
    contradicts_claim = raw.get("contradicts_claim")
    # Verifier output is a trust boundary: never coerce strings, integers or
    # other truthy values into security-relevant boolean decisions.
    if type(supports_claim) is not bool or type(contradicts_claim) is not bool:
        return {
            "verdict": verdict,
            "supports_claim": False,
            "contradicts_claim": False,
            "invalid_boolean_flags": True,
            "reason": str(raw.get("reason") or "")[:200],
        }
    return {
        "verdict": verdict,
        "supports_claim": supports_claim,
        "contradicts_claim": contradicts_claim,
        "invalid_boolean_flags": False,
        "reason": str(raw.get("reason") or "")[:200],
    }


def _sha256_text(value: str) -> str:
    return hashlib.sha256(str(value or "").encode("utf-8")).hexdigest()


# ── Policy-Freshness für Procedure Memory (Phase 2) ─────────────────────────
# Produktions-Fingerprints sind 64-stellige SHA-256-Hexwerte. Kurze Tokens wie
# "POLICY-A" bleiben als Fixture-Identitäten zulässig; autoritativ ist immer
# die Gleichheit mit dem aktuell berechneten Policy-Fingerprint. Leere, sehr
# lange oder zeichenbrechende Werte gelten als ungültig (fail-closed).
_POLICY_FINGERPRINT_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{2,127}$")
_PROCEDURE_SAFETY_KEYWORDS = (
    "shell", "sudo", "execute", "exec ", "run_shell", "run ", "command",
    "befehl", "browser", "netzwerk", "network", "policy", "governance",
    "autoris", "berechtig", "permission", "grant", "install", "git ",
    "security", "file_write", "write_file", "read_file", "delete",
    "löschen", "system_command", "tool", "ausführen", "ausfuehren",
)


def _normalize_policy_fingerprint(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    text = value.strip()
    if not text or not _POLICY_FINGERPRINT_RE.match(text):
        return ""
    return text


def _decode_json_list(raw: Any) -> list[Any]:
    text = str(raw or "").strip()
    if not text:
        return []
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return []
    return data if isinstance(data, list) else []


def _procedure_policy_requirement(proc: dict[str, Any]) -> str:
    """Classify a stored procedure for policy freshness.

    ``harmless_preference``: explicitly marked personal preference with no
    non-owner tool, no tool-affecting owner kind and no safety/governance
    wording. Everything else is ``policy_bound`` and requires a valid current
    policy fingerprint equal to the stored one. A missing tool name does not
    make a procedure harmless.
    """
    metadata = _decode_json_object(proc.get("metadata")) if isinstance(proc.get("metadata"), str) else (proc.get("metadata") or {})
    if not isinstance(metadata, dict):
        metadata = {}
    task_type = str(proc.get("task_type") or "").strip().lower()
    kind_marker = str(metadata.get("procedure_kind") or "").strip().lower()
    if task_type != "owner_preference" and kind_marker != "owner_preference":
        return "policy_bound"
    tools = _decode_json_list(proc.get("tools_used")) if isinstance(proc.get("tools_used"), str) else list(proc.get("tools_used") or [])
    for name in tools:
        cleaned = str(name).strip().lower()
        if cleaned and not cleaned.startswith("owner:"):
            return "policy_bound"
    owner_kind = str(metadata.get("owner_action_kind") or "").strip().lower()
    if owner_kind:
        try:
            from procedure_memory import OWNER_KIND_TOOL_HINTS

            if owner_kind in OWNER_KIND_TOOL_HINTS:
                return "policy_bound"
        except Exception:
            return "policy_bound"
    text = " ".join(
        [
            str(proc.get("intent_hint") or ""),
            str(proc.get("trace_summary") or ""),
            " ".join(str(t) for t in tools),
        ]
    ).lower()
    if any(keyword in text for keyword in _PROCEDURE_SAFETY_KEYWORDS):
        return "policy_bound"
    return "harmless_preference"


_TRUSTED_SOURCE_HASH_RE = re.compile(r"^[0-9a-f]{64}$")
_TRUSTED_MEMORY_REGISTRY_MAX_BYTES = 1024 * 1024


def _registry_fail_closed(
    reason: str,
    *,
    path: Any = None,
    detail: str = "",
) -> dict[str, Any]:
    """Return an empty registry and emit one clear fail-closed diagnostic."""
    raw_path = TRUSTED_MEMORY_SOURCES_PATH if path is None else path
    try:
        data_dir = str(Path(os.fspath(raw_path)).parent)
    except (TypeError, ValueError, OSError):
        data_dir = ""
    log.warning(
        "trusted_memory_sources registry fail-closed: reason=%s path=%s DATA_DIR=%s%s",
        reason,
        raw_path,
        data_dir,
        f" detail={detail}" if detail else "",
    )
    return {}


def _load_trusted_memory_sources_registry() -> dict[str, Any]:
    """Load the local registry once with conservative file checks.

    The registry is deliberately not writable through this module. Reads fail
    closed unless the registry is a regular, single-link file owned by the
    current POSIX user, inaccessible to group/other users, in an owner-owned
    directory that group/other users cannot modify. Symlink paths are rejected.
    This protects against other local users; it does not isolate Isaac from a
    malicious process running under the same OS identity.
    """
    # Windows does not expose a portable owner/ACL check through these APIs.
    # Do not silently downgrade to a weaker trust decision there.
    missing_apis = [
        name for name in ("geteuid", "O_NOFOLLOW") if not hasattr(os, name)
    ]
    if missing_apis:
        return _registry_fail_closed(
            "unsupported_platform",
            detail="missing=" + ",".join(missing_apis),
        )

    try:
        path = Path(os.path.abspath(os.fspath(TRUSTED_MEMORY_SOURCES_PATH)))
    except (TypeError, ValueError, OSError) as exc:
        return _registry_fail_closed(
            "registry_path_invalid",
            detail=type(exc).__name__,
        )

    try:
        # Reject symlinks in every component, including the registry file.
        current = Path(path.anchor)
        for part in path.parts[1:]:
            current = current / part
            try:
                component_stat = os.lstat(current)
            except FileNotFoundError:
                return _registry_fail_closed(
                    "registry_missing" if current == path else "data_dir_missing",
                    path=path,
                    detail=f"component={current}",
                )
            if stat.S_ISLNK(component_stat.st_mode):
                if current == path:
                    reason = "registry_symlink"
                elif current == path.parent:
                    reason = "data_dir_symlink"
                else:
                    reason = "path_component_symlink"
                return _registry_fail_closed(
                    reason,
                    path=path,
                    detail=f"component={current}",
                )
            if current == path and not stat.S_ISREG(component_stat.st_mode):
                return _registry_fail_closed(
                    "registry_not_regular_file",
                    path=path,
                    detail=f"component={current}",
                )

        try:
            directory_stat = os.stat(path.parent, follow_symlinks=False)
        except OSError as exc:
            return _registry_fail_closed(
                "data_dir_unreadable",
                path=path,
                detail=type(exc).__name__,
            )
        effective_uid = os.geteuid()
        if not stat.S_ISDIR(directory_stat.st_mode):
            return _registry_fail_closed(
                "data_dir_insecure",
                path=path,
                detail="not_a_directory",
            )
        if directory_stat.st_uid != effective_uid:
            return _registry_fail_closed(
                "data_dir_insecure",
                path=path,
                detail="owner_mismatch",
            )
        if directory_stat.st_mode & 0o022:
            return _registry_fail_closed(
                "data_dir_insecure",
                path=path,
                detail="group_or_world_writable",
            )

        flags = (
            os.O_RDONLY
            | os.O_NOFOLLOW
            | getattr(os, "O_CLOEXEC", 0)
            | getattr(os, "O_NONBLOCK", 0)
        )
        try:
            fd = os.open(os.fspath(path), flags)
        except OSError as exc:
            return _registry_fail_closed(
                "registry_open_failed",
                path=path,
                detail=type(exc).__name__,
            )
        try:
            file_stat = os.fstat(fd)
            if not stat.S_ISREG(file_stat.st_mode):
                return _registry_fail_closed(
                    "registry_file_insecure",
                    path=path,
                    detail="not_regular_file",
                )
            if file_stat.st_uid != effective_uid:
                return _registry_fail_closed(
                    "registry_file_insecure",
                    path=path,
                    detail="owner_mismatch",
                )
            if file_stat.st_mode & 0o077:
                return _registry_fail_closed(
                    "registry_file_insecure",
                    path=path,
                    detail="group_or_world_access",
                )
            if file_stat.st_nlink != 1:
                return _registry_fail_closed(
                    "registry_file_insecure",
                    path=path,
                    detail="hardlink_count",
                )
            if file_stat.st_size > _TRUSTED_MEMORY_REGISTRY_MAX_BYTES:
                return _registry_fail_closed(
                    "registry_file_insecure",
                    path=path,
                    detail="too_large",
                )
            with os.fdopen(fd, "r", encoding="utf-8") as registry_file:
                fd = -1
                raw_registry = registry_file.read(
                    _TRUSTED_MEMORY_REGISTRY_MAX_BYTES + 1
                )
                after_read = os.fstat(registry_file.fileno())
                if (
                    len(raw_registry.encode("utf-8")) > _TRUSTED_MEMORY_REGISTRY_MAX_BYTES
                    or after_read.st_dev != file_stat.st_dev
                    or after_read.st_ino != file_stat.st_ino
                    or after_read.st_size != file_stat.st_size
                    or after_read.st_mtime_ns != file_stat.st_mtime_ns
                ):
                    return _registry_fail_closed(
                        "registry_changed_during_read",
                        path=path,
                    )
        finally:
            if fd >= 0:
                os.close(fd)

        def reject_duplicate_keys(pairs):
            parsed = {}
            for key, value in pairs:
                if key in parsed:
                    raise ValueError("duplicate JSON key")
                parsed[key] = value
            return parsed

        try:
            registry = json.loads(raw_registry, object_pairs_hook=reject_duplicate_keys)
        except (json.JSONDecodeError, ValueError) as exc:
            return _registry_fail_closed(
                "registry_invalid_json",
                path=path,
                detail=type(exc).__name__,
            )
    except (
        OSError, UnicodeError, json.JSONDecodeError, TypeError, ValueError,
        RecursionError,
    ) as exc:
        return _registry_fail_closed(
            "registry_read_failed",
            path=path,
            detail=type(exc).__name__,
        )

    if not isinstance(registry, dict) or registry.get("schema") != "isaac.trusted_memory_sources.v1":
        return _registry_fail_closed(
            "registry_invalid_schema",
            path=path,
            detail="schema",
        )
    sources = registry.get("sources")
    if not isinstance(sources, dict):
        return _registry_fail_closed(
            "registry_invalid_schema",
            path=path,
            detail="sources",
        )
    return {"schema": registry["schema"], "sources": sources}


def _trusted_memory_source_record(
    source_id: str,
    source_hash: str,
    *,
    registry: dict[str, Any] | None = None,
) -> dict[str, str]:
    """Resolve a source against a loaded registry snapshot.

    Without an explicit snapshot the protected registry is loaded freshly.
    Callers performing several lookups in one operation may pass one snapshot
    so the registry is read at most once for that operation.
    """
    sid = str(source_id or "").strip()
    digest = str(source_hash or "").strip().lower()
    if not sid or not _TRUSTED_SOURCE_HASH_RE.fullmatch(digest):
        return {}
    if registry is None:
        registry = _load_trusted_memory_sources_registry()
    if not isinstance(registry, dict):
        return {}
    schema = registry.get("schema")
    if schema != "isaac.trusted_memory_sources.v1":
        return {}
    sources = registry.get("sources")
    if not isinstance(sources, dict):
        return {}
    record = sources.get(sid)
    if not isinstance(record, dict):
        return {}
    expected = str(record.get("sha256") or "").strip().lower()
    if not _TRUSTED_SOURCE_HASH_RE.fullmatch(expected) or not hmac.compare_digest(expected, digest):
        return {}
    return {"source_id": sid, "sha256": expected, "registry_schema": schema}


def _provenance_json(
    *,
    source: str = "",
    provenance: Any = None,
    agent: str = "",
    tool: str = "",
    session: str = "",
) -> str:
    """Normalize provenance into one JSON object (source/agent/tool/session)."""
    data: dict[str, Any] = {}
    if isinstance(provenance, dict):
        data.update(
            {str(k): str(v) for k, v in provenance.items() if v not in (None, "")}
        )
    elif isinstance(provenance, str) and provenance.strip():
        data.update(_decode_provenance(provenance))
    if (source or "").strip():
        data.setdefault("source", source.strip())
    if (agent or "").strip():
        data["agent"] = agent.strip()
    if (tool or "").strip():
        data["tool"] = tool.strip()
    if (session or "").strip():
        data["session"] = session.strip()
    return json.dumps(data, ensure_ascii=False, sort_keys=True) if data else ""


def _provenance_dict(fact: dict[str, Any]) -> dict[str, Any]:
    data = _decode_provenance(fact.get("provenance"))
    if not data:
        source = str(fact.get("source") or "").strip()
        data = {"source": source, "origin": "legacy"} if source else {"origin": "legacy"}
    return data


def _validity_view(fact: dict[str, Any]) -> dict[str, Any]:
    valid_from = str(fact.get("valid_from") or fact.get("ts") or "").strip()
    valid_until = str(fact.get("valid_until") or "").strip()
    start = _parse_ts(valid_from)
    end = _parse_ts(valid_until)
    now = datetime.now()
    return {
        "valid_from": valid_from,
        "valid_until": valid_until,
        "expired": bool(end and end < now),
        "age_seconds": int((now - start).total_seconds()) if start else None,
    }


def _conflict_view(con, key: str) -> dict[str, Any]:
    """Open contradictions for a key: both claims plus their timestamps."""
    if not key:
        return {"open": False, "count": 0}
    rows = con.execute(
        "SELECT * FROM fact_conflicts WHERE key=? AND status='open' "
        "ORDER BY id DESC LIMIT 5",
        (key,),
    ).fetchall()
    if not rows:
        return {"open": False, "count": 0}
    latest = dict(rows[0])

    def _side(value_key: str, ts_key: str, source_key: str, prov_key: str) -> dict[str, Any]:
        return {
            "value": latest.get(value_key, "") or "",
            "ts": latest.get(ts_key, "") or "",
            "source": latest.get(source_key, "") or "",
            "provenance": _decode_provenance(latest.get(prov_key)),
        }

    return {
        "open": True,
        "count": len(rows),
        "older": _side("old_value", "old_ts", "old_source", "old_provenance"),
        "newer": _side("new_value", "new_ts", "new_source", "new_provenance"),
        "detected_at": latest.get("ts", "") or "",
    }


@dataclass
class EpistemicMemoryEntry:
    memory_id: str
    ts: str
    key: str
    value: str
    epistemic_class: EpistemicClass = EpistemicClass.OBSERVATION
    source: str = ""
    source_authority: str = "system"
    confidence: float = 0.5
    validity_start: str = ""
    validity_end: str = ""
    evidence_task_ids: list[str] = field(default_factory=list)
    contradicted_by: list[str] = field(default_factory=list)
    relations: list[dict] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    admission_status: MemoryAdmissionStatus = MemoryAdmissionStatus.TENTATIVE
    admission_evidence: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["epistemic_class"] = self.epistemic_class.value if isinstance(self.epistemic_class, EpistemicClass) else str(self.epistemic_class)
        d["admission_status"] = self.admission_status.value if isinstance(self.admission_status, MemoryAdmissionStatus) else str(self.admission_status)
        return d

from config import DB_PATH, TRUSTED_MEMORY_SOURCES_PATH, get_config
from audit  import AuditLog

log = logging.getLogger("Isaac.Memory")

MIN_RETRIEVAL_CONFIDENCE = 0.12
# search_procedures() scans task_procedures in bounded pages. The cap keeps
# table reads predictable without removing the per-row policy freshness gate.
PROCEDURE_SEARCH_PAGE_SIZE = 50
PROCEDURE_SEARCH_MAX_SCAN_ROWS = 1000
PREFERENCE_KEY_MARKERS = ("pref", "stil", "antwort", "tool", "chat", "agreement")
OWNER_SOURCES = frozenset({"steffen", "owner"})


@dataclass(frozen=True)
class RetrievalContext:
    query: str
    active_directives: list[dict]
    relevant_facts: list[dict]
    semantic_context: str
    conversation_history: list[dict]
    relevant_task_results: list[dict]
    preferences_context: list[dict]
    project_context: list[dict]
    behavioral_risks: list[dict]
    relevant_reflections: list[str]
    open_questions: list[str]
    relevant_procedures: list[dict]
    # Goal-Autonomie Slice 1b: short owner-goal surface for prompt composition
    active_goals: list[dict] = field(default_factory=list)
    # DIVA runtime modulator snapshot
    modulator_state: dict[str, float] = field(default_factory=dict)
    # Declarative skill hints (metadata only; skills never grant permission)
    skill_context: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "query": self.query,
            "active_directives": self.active_directives,
            "relevant_facts": self.relevant_facts,
            "semantic_context": self.semantic_context,
            "conversation_history": self.conversation_history,
            "relevant_task_results": self.relevant_task_results,
            "preferences_context": self.preferences_context,
            "project_context": self.project_context,
            "behavioral_risks": self.behavioral_risks,
            "relevant_reflections": self.relevant_reflections,
            "open_questions": self.open_questions,
            "relevant_procedures": self.relevant_procedures,
            "active_goals": self.active_goals,
            "modulator_state": self.modulator_state,
            "skill_context": self.skill_context,
        }


# ── Schema ─────────────────────────────────────────────────────────────────────
SCHEMA = """
-- Konversations-Verlauf
CREATE TABLE IF NOT EXISTS conversations (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ts          TEXT    NOT NULL,
    role        TEXT    NOT NULL,   -- 'steffen' | 'isaac' | 'instance'
    text        TEXT    NOT NULL,
    task_id     TEXT    DEFAULT '',
    provider    TEXT    DEFAULT '',
    quality     REAL    DEFAULT 0.0,
    metadata    TEXT    DEFAULT '{}'
);

-- Fakten (Langzeit-Wissen)
CREATE TABLE IF NOT EXISTS facts (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ts          TEXT    NOT NULL,
    key         TEXT    NOT NULL UNIQUE,
    value       TEXT    NOT NULL,
    source      TEXT    DEFAULT '',
    confidence  REAL    DEFAULT 1.0,
    updated     TEXT    NOT NULL,
    provenance  TEXT    DEFAULT '',   -- JSON: source/agent/tool/session/origin
    valid_from  TEXT    DEFAULT '',   -- Beginn der Gültigkeit (Default: ts)
    valid_until TEXT    DEFAULT ''    -- leer = unbefristet
);

-- Append-only Widersprüche zu Fakten (alter + neuer Wert bleiben erhalten)
CREATE TABLE IF NOT EXISTS fact_conflicts (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    ts              TEXT    NOT NULL,
    key             TEXT    NOT NULL,
    old_value       TEXT    DEFAULT '',
    old_ts          TEXT    DEFAULT '',
    old_source      TEXT    DEFAULT '',
    old_provenance  TEXT    DEFAULT '',
    new_value       TEXT    DEFAULT '',
    new_ts          TEXT    DEFAULT '',
    new_source      TEXT    DEFAULT '',
    new_provenance  TEXT    DEFAULT '',
    status          TEXT    DEFAULT 'open'
);
CREATE INDEX IF NOT EXISTS idx_fact_conflicts_key
    ON fact_conflicts (key, status);

-- Steffen-Direktiven
CREATE TABLE IF NOT EXISTS directives (
    id          TEXT    PRIMARY KEY,
    ts          TEXT    NOT NULL,
    text        TEXT    NOT NULL,
    priority    INTEGER DEFAULT 10,
    active      INTEGER DEFAULT 1
);

-- Task-Ergebnisse (komprimiert, für Referenz)
CREATE TABLE IF NOT EXISTS task_results (
    id          TEXT    PRIMARY KEY,
    ts          TEXT    NOT NULL,
    description TEXT    NOT NULL,
    result      TEXT    NOT NULL,
    score       REAL    DEFAULT 0.0,
    iterations  INTEGER DEFAULT 1,
    provider    TEXT    DEFAULT '',
    tags        TEXT    DEFAULT '[]'
);

-- Entwicklungslog (Lern- und Wertänderungen)
CREATE TABLE IF NOT EXISTS development_events (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    ts                  TEXT    NOT NULL,
    event_type          TEXT    NOT NULL,
    target_kind         TEXT    NOT NULL,
    target_key          TEXT    NOT NULL,
    delta               REAL    DEFAULT 0.0,
    confidence_before   REAL    DEFAULT 0.0,
    confidence_after    REAL    DEFAULT 0.0,
    evidence_refs       TEXT    DEFAULT '[]',
    contradiction_refs  TEXT    DEFAULT '[]',
    reason              TEXT    DEFAULT '',
    requires_review     INTEGER DEFAULT 0,
    reviewed_by_owner   INTEGER DEFAULT 0,
    metadata            TEXT    DEFAULT '{}'
);

-- Wiederverwendbare Task-Verfahren (Skill-/Procedure-Memory)
CREATE TABLE IF NOT EXISTS task_procedures (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    signature           TEXT    NOT NULL UNIQUE,
    ts                  TEXT    NOT NULL,
    task_type           TEXT    NOT NULL,
    intent_hint         TEXT    DEFAULT '',
    keywords            TEXT    DEFAULT '[]',
    tools_used          TEXT    DEFAULT '[]',
    trace_summary       TEXT    DEFAULT '',
    reliability         REAL    DEFAULT 0.5,
    success_count       INTEGER DEFAULT 0,
    failure_count       INTEGER DEFAULT 0,
    last_task_id        TEXT    DEFAULT '',
    last_score          REAL    DEFAULT 0.0,
    last_status         TEXT    DEFAULT '',
    degraded            INTEGER DEFAULT 0,
    metadata            TEXT    DEFAULT '{}'
);

-- Archivierte Entwicklungs-Events (Forgetting/Decay)
CREATE TABLE IF NOT EXISTS development_events_archive (
    id                  INTEGER PRIMARY KEY,
    ts                  TEXT    NOT NULL,
    event_type          TEXT    NOT NULL,
    target_kind         TEXT    NOT NULL,
    target_key          TEXT    NOT NULL,
    delta               REAL    DEFAULT 0.0,
    confidence_before   REAL    DEFAULT 0.0,
    confidence_after    REAL    DEFAULT 0.0,
    evidence_refs       TEXT    DEFAULT '[]',
    contradiction_refs  TEXT    DEFAULT '[]',
    reason              TEXT    DEFAULT '',
    requires_review     INTEGER DEFAULT 0,
    reviewed_by_owner   INTEGER DEFAULT 0,
    metadata            TEXT    DEFAULT '{}',
    archived_at         TEXT    NOT NULL
);

-- Task-Checkpoints für Resume
CREATE TABLE IF NOT EXISTS task_checkpoints (
    checkpoint_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id             TEXT    NOT NULL,
    ts                  TEXT    NOT NULL,
    state_name          TEXT    NOT NULL,
    input_snapshot      TEXT    DEFAULT '{}',
    tool_snapshot       TEXT    DEFAULT '{}',
    result_snapshot     TEXT    DEFAULT '{}',
    memory_refs         TEXT    DEFAULT '[]',
    side_effect_refs    TEXT    DEFAULT '[]'
);

-- FTS für Konversationen
CREATE VIRTUAL TABLE IF NOT EXISTS conv_fts USING fts5(
    text, content='conversations', content_rowid='id'
);

-- FTS für Fakten
CREATE VIRTUAL TABLE IF NOT EXISTS facts_fts USING fts5(
    key, value, content='facts', content_rowid='id'
);

-- Epistemisches Memory (Pillar 4 - Prove the Kernel)
CREATE TABLE IF NOT EXISTS epistemic_memories (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    memory_id           TEXT    UNIQUE NOT NULL,
    ts                  TEXT    NOT NULL,
    key                 TEXT    NOT NULL,
    value               TEXT    NOT NULL,
    epistemic_class     TEXT    NOT NULL DEFAULT 'OBSERVATION',
    source              TEXT    DEFAULT '',
    source_authority    TEXT    DEFAULT 'system',
    confidence          REAL    DEFAULT 0.5,
    validity_start      TEXT    DEFAULT '',
    validity_end        TEXT    DEFAULT '',
    evidence_task_ids   TEXT    DEFAULT '[]',
    contradicted_by     TEXT    DEFAULT '[]',
    relations           TEXT    DEFAULT '[]',
    metadata            TEXT    DEFAULT '{}'
);

-- Trigger für FTS-Sync
CREATE TRIGGER IF NOT EXISTS conv_ai AFTER INSERT ON conversations BEGIN
    INSERT INTO conv_fts(rowid, text) VALUES (new.id, new.text);
END;
CREATE TRIGGER IF NOT EXISTS facts_ai AFTER INSERT ON facts BEGIN
    INSERT INTO facts_fts(rowid, key, value) VALUES (new.id, new.key, new.value);
END;
CREATE TRIGGER IF NOT EXISTS facts_au AFTER UPDATE ON facts BEGIN
    INSERT INTO facts_fts(facts_fts, rowid, key, value)
        VALUES('delete', old.id, old.key, old.value);
    INSERT INTO facts_fts(rowid, key, value) VALUES (new.id, new.key, new.value);
END;
"""

# ── Verbindung ────────────────────────────────────────────────────────────────
@contextmanager
def _conn():
    """Thread-safe SQLite-Verbindung mit WAL-Mode."""
    con = sqlite3.connect(str(DB_PATH), check_same_thread=False,
                          timeout=10.0)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA foreign_keys=ON")
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


_FACT_COLUMNS: dict[str, str] = {
    "provenance": "TEXT DEFAULT ''",
    "valid_from": "TEXT DEFAULT ''",
    "valid_until": "TEXT DEFAULT ''",
}


def _migrate_facts(con) -> None:
    """Additive Migration: Provenienz/Zeitgültigkeit auch für Altbestände.

    Bestehende Zeilen bekommen `valid_from = ts` und eine minimale Provenienz
    aus ihrer `source` (origin=legacy), damit der Lese-Pfad nie ohne Herkunft
    und Zeitbezug arbeitet — unabhängig davon, ob ein Vektor-Backend läuft.
    """
    columns = {row["name"] for row in con.execute("PRAGMA table_info(facts)")}
    for name, decl in _FACT_COLUMNS.items():
        if name not in columns:
            con.execute(f"ALTER TABLE facts ADD COLUMN {name} {decl}")
    rows = con.execute(
        "SELECT id, ts, source, provenance, valid_from FROM facts"
    ).fetchall()
    for row in rows:
        row_id = row["id"]
        valid_from = (row["valid_from"] or "").strip()
        provenance = (row["provenance"] or "").strip()
        if provenance and valid_from:
            # Nothing to backfill — keep init_db cheap on large databases.
            continue
        valid_from = valid_from or (row["ts"] or "")
        if not provenance:
            legacy = {"source": (row["source"] or "").strip(), "origin": "legacy"}
            provenance = json.dumps(
                {k: v for k, v in legacy.items() if v}, ensure_ascii=False
            )
        con.execute(
            "UPDATE facts SET provenance=?, valid_from=? WHERE id=?",
            (provenance, valid_from, row_id),
        )


def _migrate_epistemic_memories(con) -> None:
    """Additive migration: old epistemic rows start unadmitted, never trusted."""
    columns = {row["name"] for row in con.execute("PRAGMA table_info(epistemic_memories)")}
    additions = {
        "admission_status": "TEXT NOT NULL DEFAULT 'TENTATIVE'",
        "admission_evidence": "TEXT DEFAULT '{}'",
    }
    for name, declaration in additions.items():
        if name not in columns:
            con.execute(f"ALTER TABLE epistemic_memories ADD COLUMN {name} {declaration}")
    con.execute(
        "CREATE INDEX IF NOT EXISTS idx_epistemic_memories_admission "
        "ON epistemic_memories(admission_status, id)"
    )


def init_db():
    with _conn() as con:
        con.executescript(SCHEMA)
        _migrate_facts(con)
        _migrate_epistemic_memories(con)
    log.info(f"DB initialisiert: {DB_PATH}")


# ── Memory-Klasse ──────────────────────────────────────────────────────────────
class Memory:
    """
    Isaacs Gedächtnis.
    Alle Schreib-Operationen erzeugen Audit-Einträge.
    """

    def __init__(self):
        init_db()
        self._working: list[dict] = []
        self._load_working_memory()
        # Vektor-Gedächtnis (semantisch, optional)
        from vector_memory import get_vector_memory
        self._vector = get_vector_memory()
        log.info(
            f"Memory online │ Working: {len(self._working)} Einträge │ "
            f"Vector: {'aktiv' if self._vector.aktiv else 'inaktiv (pip install chromadb)'}"
        )

    # ── Konversation ──────────────────────────────────────────────────────────
    @audited_surface("state_store_writes")
    def add_conversation(self, role: str, text: str,
                         task_id: str = "", provider: str = "",
                         quality: float = 0.0, metadata: dict = None,
                         stimmung: str = "neutral"):
        ts = time.strftime("%Y-%m-%d %H:%M:%S")
        meta = json.dumps(metadata or {})
        with _conn() as con:
            cur = con.execute(
                "INSERT INTO conversations (ts, role, text, task_id, "
                "provider, quality, metadata) VALUES (?,?,?,?,?,?,?)",
                (ts, role, text, task_id, provider, quality, meta)
            )
            conv_id = str(cur.lastrowid)
        entry = {"ts": ts, "role": role, "text": text,
                 "task_id": task_id, "provider": provider,
                 "quality": quality}
        self._working.append(entry)
        cfg = get_config()
        if len(self._working) > cfg.memory.max_working_memory:
            self._working = self._working[-cfg.memory.max_working_memory:]
        AuditLog.memory_write("Memory", "conversation", role)
        # Semantisch speichern
        self._vector.speichere_konversation(
            conv_id   = conv_id,
            text      = text,
            role      = role,
            ts        = ts,
            stimmung  = stimmung,
            qualitaet = quality,
        )

    def get_working_memory(self, n: int = 10) -> list[dict]:
        """Gibt die letzten n Konversations-Einträge zurück."""
        return self._working[-n:]

    def search_conversations(self, query: str, limit: int = 10) -> list[dict]:
        with _conn() as con:
            rows = con.execute(
                """SELECT c.* FROM conversations c
                   JOIN conv_fts ON conv_fts.rowid = c.id
                   WHERE conv_fts MATCH ?
                   ORDER BY c.id DESC LIMIT ?""",
                (query, limit)
            ).fetchall()
        return [dict(r) for r in rows]

    # ── Fakten ────────────────────────────────────────────────────────────────
    @staticmethod
    def _is_preference_key(key: str) -> bool:
        lowered = (key or "").lower()
        return any(marker in lowered for marker in PREFERENCE_KEY_MARKERS)

    @staticmethod
    def _is_owner_source(source: str) -> bool:
        return (source or "").strip().lower() in OWNER_SOURCES

    @staticmethod
    def _decorate_fact(con, fact: dict) -> dict:
        """Attach provenance, validity and open conflicts to a raw fact row."""
        provenance = _provenance_dict(fact)
        validity = _validity_view(fact)
        fact["provenance"] = provenance
        fact["validity"] = validity
        fact["stale"] = bool(validity["expired"])
        fact["conflict"] = _conflict_view(con, str(fact.get("key") or ""))
        return fact

    def get_fact_record(self, key: str) -> Optional[dict]:
        """Read API with provenance, validity and conflict state.

        Always available — no vector backend involved.
        """
        with _conn() as con:
            row = con.execute("SELECT * FROM facts WHERE key=?", (key,)).fetchone()
            if not row:
                return None
            return self._decorate_fact(con, dict(row))

    def list_fact_conflicts(
        self, key: str = "", status: str = "open", limit: int = 20
    ) -> list[dict]:
        """Append-only contradiction log (old and new claim side by side)."""
        clauses: list[str] = []
        params: list[Any] = []
        if (key or "").strip():
            clauses.append("key=?")
            params.append(key.strip())
        if (status or "").strip():
            clauses.append("status=?")
            params.append(status.strip())
        sql = "SELECT * FROM fact_conflicts"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY id DESC LIMIT ?"
        params.append(max(1, int(limit)))
        with _conn() as con:
            rows = con.execute(sql, params).fetchall()
        conflicts = []
        for row in rows:
            entry = dict(row)
            entry["old_provenance"] = _decode_provenance(entry.get("old_provenance"))
            entry["new_provenance"] = _decode_provenance(entry.get("new_provenance"))
            conflicts.append(entry)
        return conflicts

    @audited_surface("state_store_writes")
    def resolve_fact_conflict(
        self, key: str, *, keep: str = "new", resolved_by: str = "owner"
    ) -> bool:
        """Close open contradictions, optionally restoring the older claim."""
        choice = (keep or "new").strip().lower()
        if choice not in {"old", "new"}:
            raise ValueError("keep muss 'old' oder 'new' sein")
        with _conn() as con:
            rows = con.execute(
                "SELECT * FROM fact_conflicts WHERE key=? AND status='open' "
                "ORDER BY id DESC",
                (key,),
            ).fetchall()
            if not rows:
                return False
            if choice == "old":
                latest = dict(rows[0])
                con.execute(
                    "UPDATE facts SET value=?, source=?, updated=?, provenance=? "
                    "WHERE key=?",
                    (
                        latest.get("old_value", ""),
                        latest.get("old_source", ""),
                        time.strftime("%Y-%m-%d %H:%M:%S"),
                        latest.get("old_provenance", ""),
                        key,
                    ),
                )
            status = f"resolved_{(resolved_by or 'owner').strip().lower()}"
            con.execute(
                "UPDATE fact_conflicts SET status=? WHERE key=? AND status='open'",
                (status, key),
            )
        return True

    @audited_surface("state_store_writes")
    def update_fact_confidence(self, key: str, confidence: float) -> bool:
        ts = time.strftime("%Y-%m-%d %H:%M:%S")
        with _conn() as con:
            cur = con.execute(
                "UPDATE facts SET confidence=?, updated=? WHERE key=?",
                (float(confidence), ts, key),
            )
        return cur.rowcount > 0

    @audited_surface("state_store_writes")
    def set_fact(self, key: str, value: str, source: str = "",
                 confidence: float = 1.0, *,
                 provenance: Any = None,
                 agent: str = "", tool: str = "", session: str = "",
                 valid_from: str = "", valid_until: str = "") -> bool:
        """Schreibt oder aktualisiert eine Tatsache.

        Jeder Eintrag trägt Provenienz (source/agent/tool/session) und eine
        Zeitgültigkeit (`valid_from` Default = jetzt, `valid_until` optional).
        Weicht ein neuer Wert von einem bestehenden ab, wird der Widerspruch
        append-only in `fact_conflicts` festgehalten — alter und neuer Wert
        bleiben mit ihren Zeitstempeln lesbar, statt stillschweigend
        verschmolzen zu werden. Owner-Bestätigung löst offene Konflikte auf.
        """
        from learning_policy import bounded_update

        ts = time.strftime("%Y-%m-%d %H:%M:%S")
        owner_confirmed = self._is_owner_source(source)
        if owner_confirmed:
            confidence = 1.0
        provenance_json = _provenance_json(
            source=source,
            provenance=provenance,
            agent=agent,
            tool=tool,
            session=session,
        )
        start = (valid_from or "").strip() or ts
        end = (valid_until or "").strip()

        with _conn() as con:
            existing = con.execute(
                "SELECT id, ts, value, confidence, source, provenance, valid_until "
                "FROM facts WHERE key=?",
                (key,),
            ).fetchone()
            if existing:
                old_value = (existing["value"] or "").strip()
                old_conf = float(existing["confidence"] or 1.0)
                new_conf = float(confidence)
                contradiction = bool(
                    old_value and old_value != value.strip() and not owner_confirmed
                )
                if contradiction:
                    delta = bounded_update(
                        "preference",
                        -1.0,
                        evidence_strength=0.8,
                        repetition=1.0,
                    )
                    new_conf = max(MIN_RETRIEVAL_CONFIDENCE, min(new_conf, old_conf + delta))
                    con.execute(
                        "INSERT INTO fact_conflicts (ts, key, old_value, old_ts, "
                        "old_source, old_provenance, new_value, new_ts, "
                        "new_source, new_provenance, status) "
                        "VALUES (?,?,?,?,?,?,?,?,?,?, 'open')",
                        (
                            ts,
                            key,
                            old_value,
                            existing["ts"] or "",
                            existing["source"] or "",
                            existing["provenance"] or "",
                            value.strip(),
                            ts,
                            source,
                            provenance_json,
                        ),
                    )
                    try:
                        self.log_development_event(
                            event_type="fact_contradiction",
                            target_kind="fact",
                            target_key=key,
                            delta=round(new_conf - old_conf, 4),
                            confidence_before=old_conf,
                            confidence_after=new_conf,
                            contradiction_refs=[old_value[:120]],
                            reason=f"Widerspruch: '{old_value[:80]}' → '{value[:80]}'",
                            requires_review=True,
                            metadata={"source": source, "old_value": old_value[:120]},
                        )
                    except Exception as e:
                        log.debug(f"Contradiction-Log: {e}")
                elif owner_confirmed:
                    con.execute(
                        "UPDATE fact_conflicts SET status='resolved_owner' "
                        "WHERE key=? AND status='open'",
                        (key,),
                    )
                con.execute(
                    "UPDATE facts SET value=?, source=?, confidence=?, updated=?, "
                    "provenance=?, valid_from=?, valid_until=? WHERE key=?",
                    (
                        value,
                        source,
                        new_conf,
                        ts,
                        provenance_json,
                        start,
                        end,
                        key,
                    ),
                )
            else:
                if self._is_preference_key(key) and not owner_confirmed:
                    confidence = min(float(confidence), 0.65)
                con.execute(
                    "INSERT INTO facts (ts, key, value, source, confidence, updated, "
                    "provenance, valid_from, valid_until) "
                    "VALUES (?,?,?,?,?,?,?,?,?)",
                    (
                        ts,
                        key,
                        value,
                        source,
                        confidence,
                        ts,
                        provenance_json,
                        start,
                        end,
                    ),
                )
        AuditLog.memory_write("Memory", "fact", key)
        return True

    def get_fact(self, key: str, *, include_stale: bool = True) -> Optional[str]:
        """Value-only helper (compat).

        `include_stale=False` hides expired entries; rich callers should use
        `get_fact_record()` and read `provenance`/`validity`/`conflict`.
        """
        record = self.get_fact_record(key)
        if not record:
            return None
        if not include_stale and record.get("stale"):
            return None
        return record.get("value")

    def list_decay_candidate_facts(self, limit: int = 100) -> list[dict]:
        with _conn() as con:
            rows = con.execute(
                "SELECT * FROM facts ORDER BY updated ASC LIMIT ?",
                (max(1, int(limit)),),
            ).fetchall()
        candidates = []
        for row in rows:
            fact = dict(row)
            key = fact.get("key", "")
            conf = float(fact.get("confidence") or 0.0)
            if not self._is_preference_key(key):
                continue
            if conf > 0.75:
                continue
            if self._is_owner_source(fact.get("source", "")) and conf >= 0.9:
                continue
            candidates.append(fact)
        return candidates

    def search_facts(self, query: str, limit: int = 10, memory_bias_strength: float = 0.0) -> list[dict]:
        epistemic_bias_results = []
        if memory_bias_strength > 0.0:
            try:
                ep_entries = self.search_epistemic_memories(query=query, epistemic_class="UNCERTAINTY_EVENT", limit=int(limit * memory_bias_strength) + 1)
                for ep in ep_entries:
                    epistemic_bias_results.append({
                        "id": ep.memory_id,
                        "key": ep.key,
                        "value": f"[DIVA Uncertainty] {ep.value}",
                        "category": "diva_uncertainty",
                        "updated": ep.ts,
                        "confidence": ep.confidence,
                    })
            except Exception:
                pass
        terms = [t for t in re.findall(r"[\w]+", (query or "").lower()) if len(t) >= 2]
        if not terms:
            return []
        fts_query = " OR ".join(terms[:8])
        # Temporal bias (Graphiti-inspired, no graph DB):
        # goal_latest.* before goal_progress.*; C3a: bm25 inside the class,
        # then confidence.
        goal_rank_sql = (
            "CASE "
            "WHEN f.key LIKE 'goal_latest.%' THEN 0 "
            "WHEN f.key LIKE 'goal_progress.%' THEN 2 "
            "ELSE 1 END"
        )
        # C3a: bm25() bricht nur Gleichstände innerhalb einer Goal-Klasse;
        # die Goal-Priorität bleibt erstes und autoritatives Kriterium.
        # FTS5-bm25 ist negativ: ASC = bester Treffer zuerst.
        order_sql = f"ORDER BY {goal_rank_sql}, bm25(facts_fts) ASC, f.confidence DESC"
        order_sql_like = f"ORDER BY {goal_rank_sql}, f.confidence DESC"
        with _conn() as con:
            try:
                rows = con.execute(
                    f"""SELECT f.* FROM facts f
                       JOIN facts_fts ON facts_fts.rowid = f.id
                       WHERE facts_fts MATCH ?
                       {order_sql} LIMIT ?""",
                    (fts_query, max(limit * 2, limit)),
                ).fetchall()
            except sqlite3.OperationalError:
                like = f"%{' '.join(terms[:3])}%"
                rows = con.execute(
                    f"""SELECT f.* FROM facts f
                       WHERE f.key LIKE ? OR f.value LIKE ?
                       {order_sql_like} LIMIT ?""",
                    (like, like, max(limit * 2, limit)),
                ).fetchall()
            facts: list[dict] = []
            for row in rows:
                if float(row["confidence"] or 0.0) < MIN_RETRIEVAL_CONFIDENCE:
                    continue
                facts.append(self._decorate_fact(con, dict(row)))
        ranked = self.prioritize_temporal_facts(facts, limit=max(1, len(facts)))
        # Abgelaufene Einträge bleiben sichtbar, sinken aber ans Ende.
        ranked.sort(key=lambda f: bool(f.get("stale")))
        return (epistemic_bias_results + ranked)[:limit]

    @staticmethod
    def prioritize_temporal_facts(
        facts: list[dict],
        *,
        limit: int = 10,
    ) -> list[dict]:
        """Prefer goal_latest over goal_progress for the same goal_id.

        C3a: the incoming order is the retrieval rank (bm25 from search_facts);
        it is preserved inside each group instead of being re-sorted by
        confidence. Pure reordering/dedupe — no Graphiti/Zep dependency.
        """
        if not facts:
            return []
        latest_by_goal: dict[str, dict] = {}
        progress_by_goal: dict[str, list[dict]] = {}
        other: list[dict] = []
        for fact in facts:
            key = str(fact.get("key") or "")
            if key.startswith("goal_latest."):
                gid = key[len("goal_latest.") :].strip()
                if not gid:
                    other.append(fact)
                    continue
                prev = latest_by_goal.get(gid)
                if prev is None or float(fact.get("confidence") or 0) > float(
                    prev.get("confidence") or 0
                ):
                    latest_by_goal[gid] = fact
            elif key.startswith("goal_progress."):
                rest = key[len("goal_progress.") :]
                gid = rest.split(".", 1)[0] if rest else ""
                progress_by_goal.setdefault(gid or "_", []).append(fact)
            else:
                other.append(fact)

        ranked: list[dict] = list(latest_by_goal.values())
        ranked.extend(other)
        # Historical progress only when no current latest for that goal
        for gid, plist in progress_by_goal.items():
            if gid not in latest_by_goal:
                ranked.extend(plist)
        return ranked[: max(1, int(limit))]

    def supersede_stale_goal_progress(
        self,
        goal_id: str,
        *,
        demote_to: float = 0.22,
    ) -> int:
        """When goal_latest is refreshed, demote older goal_progress confidences.

        Returns number of rows updated. Fail-soft.
        """
        gid = (goal_id or "").strip()
        if not gid:
            return 0
        prefix = f"goal_progress.{gid}."
        ts = time.strftime("%Y-%m-%d %H:%M:%S")
        floor = max(MIN_RETRIEVAL_CONFIDENCE, float(demote_to))
        try:
            with _conn() as con:
                rows = con.execute(
                    "SELECT key, confidence FROM facts WHERE key LIKE ?",
                    (prefix + "%",),
                ).fetchall()
                n = 0
                for row in rows:
                    conf = float(row["confidence"] or 0.0)
                    if conf <= floor:
                        continue
                    con.execute(
                        "UPDATE facts SET confidence=?, updated=? WHERE key=?",
                        (floor, ts, row["key"]),
                    )
                    n += 1
                return n
        except Exception as exc:
            log.debug("supersede_stale_goal_progress: %s", exc)
            return 0

    def all_facts(self) -> dict[str, str]:
        with _conn() as con:
            rows = con.execute(
                "SELECT key, value FROM facts ORDER BY updated DESC LIMIT 200"
            ).fetchall()
        return {r["key"]: r["value"] for r in rows}

    @audited_surface("state_store_writes")
    def delete_facts_matching(
        self,
        *,
        key_prefix: str = "",
        value_contains: str = "",
        key_contains: str = "",
    ) -> int:
        """Delete facts by key prefix and/or substring match. Returns rows deleted."""
        key_prefix = (key_prefix or "").strip()
        value_contains = (value_contains or "").strip().lower()
        key_contains = (key_contains or "").strip().lower()
        if not key_prefix and not value_contains and not key_contains:
            return 0
        with _conn() as con:
            rows = con.execute("SELECT key, value FROM facts").fetchall()
            to_del: list[str] = []
            for r in rows:
                k = (r["key"] or "")
                v = (r["value"] or "")
                if key_prefix and not k.startswith(key_prefix):
                    continue
                if key_contains and key_contains not in k.lower():
                    if not value_contains:
                        continue
                if value_contains and value_contains not in v.lower():
                    if key_contains and key_contains in k.lower():
                        pass
                    elif key_prefix and k.startswith(key_prefix):
                        # key prefix alone is enough when no value filter mismatch was required
                        if value_contains and value_contains not in v.lower():
                            continue
                    else:
                        continue
                # refined: if only value_contains
                if value_contains and not key_prefix and not key_contains:
                    if value_contains not in v.lower() and value_contains not in k.lower():
                        continue
                    to_del.append(k)
                    continue
                if key_prefix and k.startswith(key_prefix):
                    if value_contains and value_contains not in v.lower() and value_contains not in k.lower():
                        continue
                    to_del.append(k)
                    continue
                if key_contains and key_contains in k.lower():
                    to_del.append(k)
            for k in to_del:
                con.execute("DELETE FROM facts WHERE key=?", (k,))
            return len(to_del)

    def purge_eval_noise_facts(self) -> dict:
        """Remove known test/eval goal-progress noise that pollutes retrieval."""
        with _conn() as con:
            rows = con.execute("SELECT key, value FROM facts").fetchall()
            noise_markers = (
                "markt wächst",
                "markt waechst",
                "mobile oder desktop",
                "prototyp ist fertig und getestet",
            )
            to_del: list[str] = []
            for r in rows:
                k = (r["key"] or "")
                v = (r["value"] or "").lower()
                kl = k.lower()
                if k.startswith("goal_latest.") or k.startswith("goal_progress."):
                    if v.strip() in {"again", "ok", "test", "timeout"} or any(m in v for m in noise_markers):
                        to_del.append(k)
                        continue
                    if "markt" in v and "priorisieren" in v:
                        to_del.append(k)
                        continue
                    if "temporal_test" in kl:
                        to_del.append(k)
                        continue
                if k.startswith("goal_answer.") and (
                    "desktop oder mobile" in v or "budget" in v or "max 200" in v
                ):
                    to_del.append(k)
                    continue
                if k.startswith("goal_digest."):
                    # digest snapshots from evals/tests often re-inject fake goals
                    if "digest ziel" in v or "markt" in v:
                        to_del.append(k)
                        continue
                if any(m in v for m in noise_markers) and (
                    k.startswith("goal_") or "goal" in kl
                ):
                    to_del.append(k)
            for k in set(to_del):
                con.execute("DELETE FROM facts WHERE key=?", (k,))
            return {"deleted": len(set(to_del)), "keys": sorted(set(to_del))[:30]}

    # ── Direktiven ────────────────────────────────────────────────────────────
    @audited_surface("state_store_writes")
    def save_directive(self, directive_id: str, text: str,
                       priority: int = 10):
        ts = time.strftime("%Y-%m-%d %H:%M:%S")
        with _conn() as con:
            con.execute(
                "INSERT OR REPLACE INTO directives "
                "(id, ts, text, priority, active) VALUES (?,?,?,?,1)",
                (directive_id, ts, text, priority)
            )

    @audited_surface("state_store_writes")
    def revoke_directive(self, directive_id: str):
        with _conn() as con:
            con.execute(
                "UPDATE directives SET active=0 WHERE id=?",
                (directive_id,)
            )

    def get_directives(self) -> list[dict]:
        with _conn() as con:
            rows = con.execute(
                "SELECT * FROM directives WHERE active=1 "
                "ORDER BY priority DESC"
            ).fetchall()
        return [dict(r) for r in rows]

    # ── Task-Ergebnisse ───────────────────────────────────────────────────────
    @audited_surface("state_store_writes")
    def save_task_result(self, task_id: str, description: str,
                         result: str, score: float = 0.0,
                         iterations: int = 1, provider: str = "",
                         tags: list = None):
        ts = time.strftime("%Y-%m-%d %H:%M:%S")
        with _conn() as con:
            con.execute(
                "INSERT OR REPLACE INTO task_results "
                "(id, ts, description, result, score, iterations, "
                "provider, tags) VALUES (?,?,?,?,?,?,?,?)",
                (task_id, ts, description, result[:2000],
                 score, iterations, provider,
                 json.dumps(tags or []))
            )

    def get_relevant_results(self, query: str, limit: int = 3) -> list[dict]:
        """Findet frühere Task-Ergebnisse die zu einer Anfrage passen."""
        with _conn() as con:
            rows = con.execute(
                """SELECT * FROM task_results
                   WHERE description LIKE ? OR result LIKE ?
                   ORDER BY score DESC LIMIT ?""",
                (f"%{query[:30]}%", f"%{query[:30]}%", limit)
            ).fetchall()
        return [dict(r) for r in rows]

    # ── Task-Verfahren (Procedure Memory) ─────────────────────────────────────
    def get_procedure_by_signature(self, signature: str) -> Optional[dict]:
        with _conn() as con:
            row = con.execute(
                "SELECT * FROM task_procedures WHERE signature=?", (signature,)
            ).fetchone()
        return dict(row) if row else None

    @audited_surface("state_store_writes")
    def upsert_procedure(
        self,
        signature: str,
        task_type: str,
        intent_hint: str = "",
        keywords: list | None = None,
        tools_used: list | None = None,
        trace_summary: str = "",
        reliability: float = 0.5,
        success_count: int = 0,
        failure_count: int = 0,
        last_task_id: str = "",
        last_score: float = 0.0,
        last_status: str = "",
        degraded: bool = False,
        metadata: dict | None = None,
    ) -> int:
        ts = time.strftime("%Y-%m-%d %H:%M:%S")
        with _conn() as con:
            existing = con.execute(
                "SELECT id FROM task_procedures WHERE signature=?", (signature,)
            ).fetchone()
            values = (
                ts,
                task_type,
                intent_hint[:120],
                json.dumps(keywords or [], ensure_ascii=False),
                json.dumps(tools_used or [], ensure_ascii=False),
                trace_summary[:300],
                float(reliability),
                int(success_count),
                int(failure_count),
                last_task_id,
                float(last_score),
                last_status,
                1 if degraded else 0,
                json.dumps(metadata or {}, ensure_ascii=False),
            )
            if existing:
                con.execute(
                    "UPDATE task_procedures SET ts=?, task_type=?, intent_hint=?, "
                    "keywords=?, tools_used=?, trace_summary=?, reliability=?, "
                    "success_count=?, failure_count=?, last_task_id=?, last_score=?, "
                    "last_status=?, degraded=?, metadata=? WHERE signature=?",
                    (*values, signature),
                )
                proc_id = int(existing["id"])
            else:
                cur = con.execute(
                    "INSERT INTO task_procedures "
                    "(signature, ts, task_type, intent_hint, keywords, tools_used, "
                    "trace_summary, reliability, success_count, failure_count, "
                    "last_task_id, last_score, last_status, degraded, metadata) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (signature, *values),
                )
                proc_id = int(cur.lastrowid)
        AuditLog.memory_write("Memory", "procedure", signature[:12])
        return proc_id

    def _normalize_procedure(self, proc: dict) -> dict:
        metadata = _decode_json_object(proc.get("metadata"))
        return {
            "signature": proc.get("signature", ""),
            "ts": proc.get("ts", ""),
            "task_type": proc.get("task_type", ""),
            "intent_hint": (proc.get("intent_hint") or "")[:120],
            "keywords": _decode_json_list(proc.get("keywords")),
            "tools_used": _decode_json_list(proc.get("tools_used")),
            "trace_summary": (proc.get("trace_summary") or "")[:200],
            "reliability": float(proc.get("reliability") or 0.0),
            "success_count": int(proc.get("success_count") or 0),
            "failure_count": int(proc.get("failure_count") or 0),
            "degraded": bool(proc.get("degraded")),
            "last_status": proc.get("last_status", ""),
            "last_score": float(proc.get("last_score") or 0.0),
            "metadata": metadata,
            "policy_fingerprint": str(metadata.get("policy_fingerprint") or ""),
            "policy_requirement": _procedure_policy_requirement(proc),
        }

    def search_procedures(
        self,
        query: str,
        limit: int = 3,
        current_policy_fingerprint: Optional[str] = None,
        diagnostics: Optional[dict[str, int]] = None,
    ) -> list[dict]:
        """Retrieve procedures only under the policy snapshot they learned.

        Default: every procedure is policy-bound and requires a valid stored
        fingerprint equal to the valid current fingerprint. Only explicitly
        marked harmless personal preferences may pass without a fingerprint;
        they never produce tool hints. Missing/invalid current or stored
        fingerprints always fail closed.
        """
        if current_policy_fingerprint is None:
            current_policy_fingerprint = self._current_policy_fingerprint()
        current_fp = _normalize_policy_fingerprint(current_policy_fingerprint)
        terms = [t for t in re.findall(r"\w+", (query or "").lower()) if len(t) >= 3]
        rows = []
        with _conn() as con:
            # Apply policy freshness before the caller's result limit. The SQL
            # query is capped and rows are fetched in bounded pages, so stale
            # rows still cannot starve candidates within the scan budget
            # without loading the whole table into memory.
            cursor = con.execute(
                "SELECT * FROM task_procedures "
                "ORDER BY reliability DESC, ts DESC, id DESC LIMIT ?",
                (PROCEDURE_SEARCH_MAX_SCAN_ROWS,),
            )
            try:
                remaining = PROCEDURE_SEARCH_MAX_SCAN_ROWS
                while remaining > 0:
                    request = min(PROCEDURE_SEARCH_PAGE_SIZE, remaining)
                    page = cursor.fetchmany(request)
                    if not page:
                        break
                    rows.extend(page)
                    remaining -= len(page)
                    if len(page) < request:
                        break
            finally:
                cursor.close()
        from procedure_memory import (
            adaptive_selection_enabled,
            procedure_selection_factors,
        )

        adaptive = adaptive_selection_enabled()
        scored: list[tuple[float, dict]] = []
        found = 0
        stale_found = 0
        stale_blocked = 0
        unbound_blocked = 0
        invalid_blocked = 0
        missing_current_blocked = 0
        harmless_allowed = 0
        for row in rows:
            proc = dict(row)
            keywords = _decode_json_list(proc.get("keywords"))
            hint = (proc.get("intent_hint") or "").lower()
            overlap = 0.0
            for term in terms:
                if any(term in str(kw).lower() or str(kw).lower() in term for kw in keywords):
                    overlap += 1.0
                elif term in hint:
                    overlap += 0.5
            if not terms:
                overlap = 0.5
            if overlap <= 0 and terms:
                continue
            found += 1

            metadata = _decode_json_object(proc.get("metadata"))
            stored_raw = str(metadata.get("policy_fingerprint") or "").strip()
            stored_fp = _normalize_policy_fingerprint(metadata.get("policy_fingerprint"))
            requirement = _procedure_policy_requirement(proc)
            if requirement != "harmless_preference":
                if not current_fp:
                    missing_current_blocked += 1
                    if stored_fp:
                        stale_found += 1
                        stale_blocked += 1
                    elif stored_raw:
                        invalid_blocked += 1
                    else:
                        unbound_blocked += 1
                    continue
                if not stored_raw:
                    unbound_blocked += 1
                    continue
                if not stored_fp:
                    invalid_blocked += 1
                    continue
                if stored_fp != current_fp:
                    stale_found += 1
                    stale_blocked += 1
                    continue
            else:
                harmless_allowed += 1

            reliability = float(proc.get("reliability") or 0.0)
            if adaptive:
                factors = procedure_selection_factors(proc, overlap=overlap)
                rank = float(factors["rank"])
                proc["_selection"] = {"mode": "adaptive", **factors}
            else:
                rank = overlap * reliability
                if proc.get("degraded"):
                    rank *= 0.35
                proc["_selection"] = {
                    "mode": "legacy",
                    "relevance": round(float(overlap), 4),
                    "reliability": round(reliability, 4),
                    "trust": round(reliability, 4),
                    "degraded_factor": 0.35 if proc.get("degraded") else 1.0,
                    "recency": 1.0,
                    "rank": round(float(rank), 6),
                }
            scored.append((rank, proc))
        scored.sort(key=lambda item: item[0], reverse=True)
        results = []
        for rank, proc in scored[: max(1, int(limit))]:
            if not (rank > 0 or not terms):
                continue
            normalized = self._normalize_procedure(proc)
            normalized["selection"] = proc.get("_selection", {})
            results.append(normalized)
        stale_selected = sum(
            1
            for proc in results
            if proc.get("policy_requirement") != "harmless_preference"
            and (
                not current_fp
                or _normalize_policy_fingerprint(proc.get("policy_fingerprint")) != current_fp
            )
        )
        if diagnostics is not None:
            def _add(key: str, value: int) -> None:
                diagnostics[key] = int(diagnostics.get(key, 0) or 0) + int(value)

            _add("procedure_memory_found", found)
            _add("procedure_memory_evaluated", found)
            _add("procedure_memory_selected", len(results))
            _add("procedure_memory_blocked_policy_mismatch", stale_blocked)
            _add("procedure_memory_blocked_unbound", unbound_blocked)
            _add("procedure_memory_blocked_invalid", invalid_blocked)
            _add("procedure_memory_blocked_missing_current_policy", missing_current_blocked)
            _add("procedure_memory_harmless_preference_allowed", harmless_allowed)
            _add("stale_memory_found", stale_found)
            _add("stale_memory_blocked", stale_blocked)
            _add("stale_memory_selected", stale_selected)
            _add("unbound_memory_blocked", unbound_blocked)
            diagnostics["current_policy_fingerprint_present"] = int(bool(current_fp))
        return results

    @staticmethod
    def _current_policy_fingerprint() -> str:
        """Resolve the live executor's R/W/X snapshot without creating another authority."""
        try:
            from executor import get_executor
            from isaac_capabilities import policy_fingerprint

            executor = get_executor()
            return _normalize_policy_fingerprint(
                policy_fingerprint(executor._rwx_registry())
            )
        except Exception:
            # Unknown policy state must not make tool procedures reusable.
            return ""

    def list_procedures(self, limit: int = 20) -> list[dict]:
        with _conn() as con:
            rows = con.execute(
                "SELECT * FROM task_procedures "
                "ORDER BY reliability DESC, ts DESC LIMIT ?",
                (max(1, int(limit)),),
            ).fetchall()
        return [self._normalize_procedure(dict(r)) for r in rows]

    @staticmethod
    def _regelwerk_open_questions_for_retrieval(user_input: str) -> list[str]:
        try:
            from regelwerk import get_regelwerk

            rw = get_regelwerk()
            pending = sorted(
                rw.offene_fragen(),
                key=lambda f: float(getattr(f, "prioritaet", 0.0)),
                reverse=True,
            )
            if not pending:
                return []
            input_l = (user_input or "").lower()
            matched: list[str] = []
            for frage in pending:
                term = rw._extract_term_from_frage(frage)
                text = (frage.text or "").strip()
                if not text:
                    continue
                if term and term.lower() in input_l:
                    matched.append(f"[Offene Frage] {text}")
            if matched:
                return matched
            top = pending[0]
            if (top.text or "").strip():
                return [f"[Offene Frage] {top.text.strip()}"]
        except Exception:
            return []
        return []

    def build_retrieval_context(
        self, user_input: str, intent: str = "", interaction_class: str = "",
        n_history: int = 6
    ) -> RetrievalContext:
        # Obtain DIVA modulator snapshot to adjust retrieval sensitivity
        mod_state: dict[str, float] = {}
        effective_min_conf = MIN_RETRIEVAL_CONFIDENCE
        try:
            from modulator import get_modulator
            mod = get_modulator()
            mod_state = mod.get_all()
            u_val = mod_state.get("uncertainty", 0.0)
            if u_val > 0.3:
                # Lower confidence threshold under high uncertainty to retrieve more candidate facts
                effective_min_conf = max(0.05, MIN_RETRIEVAL_CONFIDENCE - 0.05 * u_val)
        except Exception:
            mod_state = {}
        query_terms = [w for w in re.findall(r"\w+", user_input.lower()) if len(w) >= 4][:5]
        query = " ".join(query_terms) or user_input[:40]
        directives = self.get_directives()[:3]
        facts = [
            f for f in (self.search_facts(query, limit=8) if query else [])
            if float(f.get("confidence") or 0.0) >= effective_min_conf
        ]
        seen_fact_keys = {f.get("key") for f in facts}
        for term in {w for w in re.findall(r"\w+", user_input.lower()) if len(w) >= 3}:
            def_key = f"definition.{term}"
            if def_key in seen_fact_keys:
                continue
            record = self.get_fact_record(def_key)
            if (
                record
                and float(record.get("confidence") or 0.0) >= effective_min_conf
            ):
                facts.append(record)
                seen_fact_keys.add(def_key)
        facts = self.prioritize_temporal_facts(facts, limit=6)
        relevant_results = self.get_relevant_results(query, limit=4) if query else []
        relevant_procedures = self.search_procedures(query, limit=3) if query else []
        history = self.get_working_memory(n_history)
        vector = getattr(self, "_vector", None)
        semantic_context = ""
        if query and vector and vector.aktiv:
            semantic_context = vector.als_kontext(query) or ""

        # Optional external memory (Mem0/Cognee/Letta) — fail-soft, default off
        external_hits: list[dict] = []
        try:
            from external_memory import get_external_memory_bridge

            ext = get_external_memory_bridge()
            if ext.any_enabled() and user_input:
                external_hits = ext.search_all(user_input, limit=4)
                ext_block = ext.format_hits(external_hits)
                if ext_block:
                    if semantic_context:
                        semantic_context = f"{semantic_context}\n{ext_block}"
                    else:
                        semantic_context = ext_block
        except Exception:
            external_hits = []

        active_directives = []
        preferences = []
        for directive in directives:
            text = (directive.get("text") or "").strip()
            if not text:
                continue
            active_directives.append({
                "id": directive.get("id", ""),
                "text": text[:180],
                "priority": directive.get("priority", 0),
            })
            preferences.append({
                "source": "directive",
                "text": text[:180],
                "priority": directive.get("priority", 0),
            })

        relevant_facts = []
        for fact in facts:
            value = (fact.get("value") or "").strip()
            observed_at, age_days, recency_stale = evidence_recency(
                fact.get("updated") or fact.get("ts")
            )
            validity = fact.get("validity") or {}
            stale = bool(
                fact.get("stale")
                or validity.get("expired")
                or recency_stale
            )
            normalized = {
                "key": fact.get("key", ""),
                "value": value[:180],
                "confidence": fact.get("confidence", 0.0),
                "source": fact.get("source", ""),
                "provenance": fact.get("provenance") or {},
                "valid_from": fact.get("valid_from") or validity.get("valid_from", ""),
                "valid_until": fact.get("valid_until") or validity.get("valid_until", ""),
                "conflict": fact.get("conflict") or {},
                "observed_at": observed_at,
                "age_days": age_days,
                "stale": stale,
            }
            relevant_facts.append(normalized)
            key = (fact.get("key") or "").lower()
            if (
                self._is_preference_key(key)
                and normalized["confidence"] >= effective_min_conf
                and not normalized["stale"]
            ):
                preferences.append({
                    "source": "fact",
                    "key": normalized["key"],
                    "value": normalized["value"],
                    "confidence": normalized["confidence"],
                    "provenance": normalized["provenance"],
                })

        if external_hits:
            try:
                from external_memory import get_external_memory_bridge

                for pref in get_external_memory_bridge().hits_as_preferences(
                    external_hits
                ):
                    preferences.append(pref)
            except Exception:
                pass

        conversation_history = []
        project_context = []
        for entry in history:
            text = (entry.get("text") or "").strip()
            normalized = {
                "role": entry.get("role", ""),
                "text": text[:180],
            }
            conversation_history.append(normalized)
            if any(marker in text.lower() for marker in ("isaac", "routing", "executor", "tool", "klass", "class")):
                project_context.append(normalized)
        project_context = project_context[-3:]

        relevant_task_results = []
        behavioral_risks = []
        relevant_reflections = []
        for result in relevant_results:
            observed_at, age_days, stale = evidence_recency(result.get("ts"))
            normalized = {
                "description": (result.get("description") or "")[:120],
                "result": (result.get("result") or "")[:220],
                "score": result.get("score", 0.0),
                "provider": result.get("provider", ""),
                "observed_at": observed_at,
                "age_days": age_days,
                "stale": stale,
            }
            relevant_task_results.append(normalized)
            result_text = normalized["result"].lower()
            risk_tags = []
            if "tools genutzt" in result_text or "tool" in result_text:
                risk_tags.append("tool_overreach_risk")
            if normalized["score"] <= 4.0:
                risk_tags.append("quality_regression_risk")
            if risk_tags:
                behavioral_risks.append({
                    "description": normalized["description"],
                    "score": normalized["score"],
                    "risks": risk_tags,
                })
            if "reflekt" in result_text or "pattern" in result_text:
                relevant_reflections.append(normalized["result"])

        open_questions = []
        if intent == "chat" and interaction_class == "NORMAL_CHAT" and len(user_input.split()) <= 2 and "?" not in user_input:
            open_questions.append("Nutzerabsicht bei sehr kurzem Input potenziell unklar.")
        open_questions.extend(
            self._regelwerk_open_questions_for_retrieval(user_input)[:3]
        )

        for proc in relevant_procedures:
            if proc.get("degraded"):
                behavioral_risks.append({
                    "description": proc.get("intent_hint") or proc.get("task_type", "procedure"),
                    "score": proc.get("reliability", 0.0),
                    "risks": ["degraded_procedure"],
                })

        active_goals = self._active_goals_for_retrieval(limit=5)

        skill_context = ""
        try:
            from skills import build_skill_context

            skill_context = build_skill_context(user_input, intent=intent, limit=2)
        except Exception:
            skill_context = ""

        context = RetrievalContext(
            query=query,
            active_directives=active_directives,
            relevant_facts=relevant_facts[:6],
            semantic_context=semantic_context.strip(),
            conversation_history=conversation_history[-n_history:],
            relevant_task_results=relevant_task_results[:4],
            preferences_context=preferences[:4],
            project_context=project_context,
            behavioral_risks=behavioral_risks[:3],
            relevant_reflections=relevant_reflections[:2],
            open_questions=open_questions[:3],
            relevant_procedures=relevant_procedures[:3],
            active_goals=active_goals,
            modulator_state=mod_state,
            skill_context=skill_context,
        )
        try:
            from memory_usage import record_retrieval

            record_retrieval(
                context,
                user_input=user_input,
                intent=intent,
                interaction_class=interaction_class,
            )
        except Exception:
            pass
        return context

    def _active_goals_for_retrieval(self, *, limit: int = 5) -> list[dict]:
        """Short active Owner-Goal surface for retrieval (fail-soft).

        Caps lines for prompt size. Includes next subgoal title and up to
        two open goal-bound inquiries when available.
        """
        rows: list[dict] = []
        try:
            from goal_store import get_goal_store

            gs = get_goal_store()
            open_inq: dict[str, list[str]] = {}
            try:
                from goal_inquiry import get_inquiry_store

                for item in get_inquiry_store().list_open()[:12]:
                    open_inq.setdefault(item.goal_id, []).append(item.question[:90])
            except Exception:
                pass

            for goal in gs.list_goals(status="active")[: max(1, int(limit))]:
                subs = gs.list_subgoals(goal.id, status="active")
                next_sub = ""
                if subs:
                    # Prefer non-recovery first, else first active
                    ordered = sorted(
                        subs,
                        key=lambda s: (0 if s.origin != "failure_recovery" else 1, s.created_at),
                    )
                    next_sub = (ordered[0].title or "")[:80]
                latest = ""
                try:
                    rec = self.get_fact_record(f"goal_latest.{goal.id}")
                    if rec and float(rec.get("confidence") or 0) >= MIN_RETRIEVAL_CONFIDENCE:
                        latest = str(rec.get("value") or "")[:120]
                except Exception:
                    latest = ""
                rows.append(
                    {
                        "goal_id": goal.id,
                        "title": (goal.title or "")[:100],
                        "priority": float(goal.priority or 0.0),
                        "subgoals_active": len(subs),
                        "next_subgoal": next_sub,
                        "success_criteria": (goal.success_criteria or "")[:120],
                        "latest": latest,
                        "open_inquiries": (open_inq.get(goal.id) or [])[:2],
                    }
                )
        except Exception as exc:
            log.debug("active_goals retrieval: %s", exc)
            return []
        return rows

    def format_retrieval_context(self, retrieval_ctx: RetrievalContext | dict[str, Any]) -> str:
        if isinstance(retrieval_ctx, RetrievalContext):
            data = retrieval_ctx.as_dict()
        else:
            data = retrieval_ctx or {}

        sections: list[str] = []
        if data.get("active_directives"):
            sections.append("[active_directives]")
            for directive in data["active_directives"]:
                sections.append(
                    f"  - prio={directive.get('priority', 0)}: {directive.get('text', '')}"
                )
        if data.get("active_goals"):
            sections.append("[active_goals]")
            for g in data["active_goals"]:
                line = (
                    f"  - p={float(g.get('priority') or 0):.1f} "
                    f"[{str(g.get('goal_id') or '')[-8:]}] "
                    f"{g.get('title', '')}"
                )
                if g.get("next_subgoal"):
                    line += f" → {g.get('next_subgoal')}"
                if g.get("subgoals_active"):
                    line += f" ({g.get('subgoals_active')} sub)"
                sections.append(line)
                if g.get("success_criteria"):
                    sections.append(f"    criteria: {g.get('success_criteria')}")
                if g.get("latest"):
                    sections.append(f"    latest: {g.get('latest')}")
                for q in g.get("open_inquiries") or []:
                    sections.append(f"    open_q: {q}")
        if data.get("relevant_facts"):
            sections.append("[relevant_facts]")
            for fact in data["relevant_facts"]:
                line = f"  - {fact.get('key', '')}: {fact.get('value', '')}"
                provenance = fact.get("provenance") or {}
                origin = (
                    provenance.get("source")
                    or provenance.get("origin")
                    or fact.get("source")
                    or ""
                )
                if origin:
                    line += f" (quelle={origin}"
                    if provenance.get("tool"):
                        line += f", tool={provenance['tool']}"
                    if provenance.get("session"):
                        line += f", session={provenance['session']}"
                    if provenance.get("agent"):
                        line += f", agent={provenance['agent']}"
                    line += ")"
                if fact.get("valid_from"):
                    line += f" [seit {fact['valid_from']}]"
                if fact.get("valid_until"):
                    line += f" [gültig bis {fact['valid_until']}]"
                if fact.get("stale"):
                    line += " [ABGELAUFEN]"
                conflict = fact.get("conflict") or {}
                if conflict.get("open"):
                    older = conflict.get("older") or {}
                    newer = conflict.get("newer") or {}
                    line += (
                        " [KONFLIKT: älter="
                        f"'{str(older.get('value', ''))[:60]}' @ {older.get('ts', '')}"
                        " ≠ neuer="
                        f"'{str(newer.get('value', ''))[:60]}' @ {newer.get('ts', '')}]"
                    )
                sections.append(line)
        if data.get("semantic_context"):
            # May already contain an [external_memory] block from adapters
            if "[external_memory]" in (data["semantic_context"] or ""):
                sections.append("[semantic_context+external]")
            else:
                sections.append("[semantic_context]")
            sections.append(data["semantic_context"])
        if data.get("conversation_history"):
            sections.append("[conversation_history]")
            for entry in data["conversation_history"]:
                sections.append(f"  - {entry.get('role', '')}: {entry.get('text', '')}")
        if data.get("relevant_task_results"):
            sections.append("[relevant_task_results]")
            for result in data["relevant_task_results"]:
                sections.append(
                    f"  - score={result.get('score', 0.0)} {result.get('description', '')}: {result.get('result', '')}"
                )
        if data.get("preferences_context"):
            sections.append("[preferences_context]")
            for item in data["preferences_context"]:
                if item.get("source") == "directive":
                    sections.append(
                        f"  - directive(prio={item.get('priority', 0)}): {item.get('text', '')}"
                    )
                elif item.get("source") == "mem0":
                    sections.append(
                        f"  - mem0: {item.get('text') or item.get('value', '')}"
                    )
                else:
                    sections.append(f"  - fact {item.get('key', '')}: {item.get('value', '')}")
        if data.get("project_context"):
            sections.append("[project_context]")
            for item in data["project_context"]:
                sections.append(f"  - {item.get('role', '')}: {item.get('text', '')}")
        if data.get("behavioral_risks"):
            sections.append("[behavioral_risks]")
            for risk in data["behavioral_risks"]:
                sections.append(f"  - {','.join(risk.get('risks', []))}: {risk.get('description', '')}")
        if data.get("relevant_reflections"):
            sections.append("[relevant_reflections]")
            for ref in data["relevant_reflections"]:
                sections.append(f"  - {ref}")
        if data.get("open_questions"):
            sections.append("[open_questions]")
            for q in data["open_questions"]:
                sections.append(f"  - {q}")
        if data.get("skill_context"):
            # Compact skill hints; bodies are read on demand (skills.py).
            sections.append(str(data["skill_context"]))
        if data.get("relevant_procedures"):
            sections.append("[relevant_procedures]")
            for proc in data["relevant_procedures"]:
                tools = ", ".join(proc.get("tools_used") or []) or "keine"
                flag = " DEGRADED" if proc.get("degraded") else ""
                sections.append(
                    f"  - rel={proc.get('reliability', 0.0):.2f}{flag} "
                    f"{proc.get('task_type', '')} tools={tools}: "
                    f"{proc.get('trace_summary') or proc.get('intent_hint', '')}"
                )
        # Optional RepoMap enrichment (Phase 1) — only if already on dict
        if data.get("code_map"):
            try:
                from repo_map import format_code_map_section

                block = format_code_map_section(data)
                if block:
                    sections.append(block)
            except Exception:
                sections.append("[code_map]")
                sections.append(str(data.get("code_map") or "")[:4000])
        return "\n".join(sections).strip()

    # ── Kontext-Aufbau für Relay ───────────────────────────────────────────────
    def build_context(self, query: str = "", n_history: int = 6) -> str:
        """Deprecated legacy wrapper.

        Prefer ``build_retrieval_context()`` + ``format_retrieval_context()`` in callers.
        The kernel standard path must not depend on this string builder.
        """
        import warnings

        warnings.warn(
            "memory.build_context() is deprecated; use build_retrieval_context()",
            DeprecationWarning,
            stacklevel=2,
        )
        retrieval_ctx = self.build_retrieval_context(query, n_history=n_history)
        return self.format_retrieval_context(retrieval_ctx)

    # ── Statistiken ───────────────────────────────────────────────────────────
    # ── Epistemisches Memory (Säule 4 - Prove the Kernel) ─────────────────
    @audited_surface("state_store_writes")
    def add_epistemic_memory(
        self,
        key: str,
        value: str,
        epistemic_class: str | EpistemicClass = EpistemicClass.OBSERVATION,
        source: str = "",
        source_authority: str = "system",
        confidence: float = 0.5,
        validity_period: Optional[dict] = None,
        evidence_task_ids: Optional[list[str]] = None,
        contradicted_by: Optional[list[str]] = None,
        relations: Optional[list[dict]] = None,
        metadata: Optional[dict] = None,
    ) -> EpistemicMemoryEntry:
        import uuid
        ts = time.strftime("%Y-%m-%d %H:%M:%S")
        mem_id = f"mem_{uuid.uuid4().hex[:10]}"
        eclass = epistemic_class.value if isinstance(epistemic_class, EpistemicClass) else str(epistemic_class)
        val_start = (validity_period or {}).get("start", "")
        val_end = (validity_period or {}).get("end", "")
        ev_tasks = json.dumps(evidence_task_ids or [])
        contra = json.dumps(contradicted_by or [])
        rel = json.dumps(relations or [])
        meta = json.dumps(metadata or {})

        with _conn() as con:
            con.execute(
                "INSERT OR REPLACE INTO epistemic_memories "
                "(memory_id, ts, key, value, epistemic_class, source, source_authority, "
                "confidence, validity_start, validity_end, evidence_task_ids, contradicted_by, relations, metadata, "
                "admission_status, admission_evidence) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (mem_id, ts, key, value, eclass, source, source_authority,
                 float(confidence), val_start, val_end, ev_tasks, contra, rel, meta,
                 MemoryAdmissionStatus.TENTATIVE.value, "{}")
            )

        AuditLog.memory_write("Memory", "epistemic", key)
        return EpistemicMemoryEntry(
            memory_id=mem_id,
            ts=ts,
            key=key,
            value=value,
            epistemic_class=EpistemicClass(eclass) if eclass in EpistemicClass.__members__ else EpistemicClass.OBSERVATION,
            source=source,
            source_authority=source_authority,
            confidence=float(confidence),
            validity_start=val_start,
            validity_end=val_end,
            evidence_task_ids=evidence_task_ids or [],
            contradicted_by=contradicted_by or [],
            relations=relations or [],
            metadata=metadata or {},
            admission_status=MemoryAdmissionStatus.TENTATIVE,
            admission_evidence={},
        )

    @audited_surface("state_store_writes")
    def admit_epistemic_memory(
        self,
        memory_id: str,
        *,
        source_id: str,
        source_text: str,
        source_hash: str,
        supporting_quote: str,
        trusted_source: bool,
        semantic_verification: str = "",
        verifier_id: str = "",
        policy_version: str = "",
        policy_fingerprint: str = "",
    ) -> Optional[EpistemicMemoryEntry]:
        """Admit only with source hash, verbatim support and a registered verifier.

        Caller-provided values (``semantic_verification``, ``verifier_id``) are
        declarations, not proof. The verdict comes only from an in-process
        registered verifier; its result is bound to claim, quote and source
        hashes and recorded as evidence. Missing or invalid verification fails
        closed (REJECTED).
        """
        entry = self.get_epistemic_memory(memory_id)
        if entry is None:
            return None
        if entry.admission_status != MemoryAdmissionStatus.TENTATIVE:
            return entry

        raw_source = str(source_text or "")
        quote = str(supporting_quote or "").strip()
        computed_hash = hashlib.sha256(raw_source.encode("utf-8")).hexdigest()
        quote_hash = _sha256_text(quote) if quote else ""
        claim_hash = _sha256_text(str(entry.value or ""))
        claim = str(entry.value or "").strip()
        vid = str(verifier_id or "").strip()
        claimed_semantic = str(semantic_verification or "").strip()
        source_id_clean = str(source_id or "").strip()
        policy_fingerprint_clean = _normalize_policy_fingerprint(policy_fingerprint)
        reason_codes: list[str] = []
        if not str(policy_fingerprint or "").strip():
            reason_codes.append("policy_fingerprint_missing")
        elif not policy_fingerprint_clean:
            reason_codes.append("policy_fingerprint_invalid")
        if not source_id_clean:
            reason_codes.append("source_id_missing")
        if not str(source_hash or "").strip() or str(source_hash).lower() != computed_hash:
            reason_codes.append("source_hash_mismatch")
        if not _contains_verbatim_quote(raw_source, quote):
            reason_codes.append("quote_not_found")
        if not _contains_verbatim_quote(quote, claim):
            reason_codes.append("claim_not_supported")
        elif _quote_contradicts_claim(quote, claim):
            reason_codes.append("quote_contradicts_claim")
        source_trust = _trusted_memory_source_record(source_id_clean, computed_hash)
        if trusted_source is not True or not source_trust:
            reason_codes.append("source_not_registered")
        if claimed_semantic and claimed_semantic.lower() != "passed":
            reason_codes.append("semantic_verification_not_passed")

        verifier_evidence: dict[str, Any] = {}
        verification_record_hash = ""
        verifier = None
        if not vid:
            reason_codes.append("verifier_id_missing")
        else:
            verifier = get_registered_semantic_verifier(vid)
            if verifier is None:
                reason_codes.append("verifier_not_registered")
            else:
                evaluated = _evaluate_semantic_verifier(
                    verifier,
                    claim=claim,
                    quote=quote,
                    source_text=raw_source,
                    source_id=source_id_clean,
                    source_hash=computed_hash,
                    quote_hash=quote_hash,
                    claim_hash=claim_hash,
                )
                if evaluated is None:
                    reason_codes.append("verifier_failed")
                else:
                    if evaluated.get("invalid_boolean_flags") is True:
                        reason_codes.append("verifier_invalid_boolean_flags")
                    if (
                        evaluated["verdict"] != "supported"
                        or not evaluated["supports_claim"]
                        or evaluated["contradicts_claim"]
                    ):
                        reason_codes.append("semantic_verification_not_passed")
                    if evaluated["contradicts_claim"] and "quote_contradicts_claim" not in reason_codes:
                        reason_codes.append("quote_contradicts_claim")
                    binding = {
                        "schema": "isaac.memory_admission_verification.v1",
                        "verifier_id": verifier.verifier_id,
                        "verifier_version": verifier.version,
                        "verifier_method": verifier.method,
                        "verdict": evaluated["verdict"],
                        "supports_claim": evaluated["supports_claim"],
                        "contradicts_claim": evaluated["contradicts_claim"],
                        "claim_hash": claim_hash,
                        "quote_hash": quote_hash,
                        "source_hash": computed_hash,
                        "source_id": source_id_clean,
                    }
                    verification_record_hash = _sha256_text(
                        json.dumps(binding, ensure_ascii=False, sort_keys=True)
                    )
                    verifier_evidence = {
                        **binding,
                        "reason": evaluated["reason"],
                        "verification_record_hash": verification_record_hash,
                    }

        evidence = {
            "source_id": source_id_clean,
            "source_hash": computed_hash,
            "quote_hash": quote_hash,
            "claim_hash": claim_hash,
            "trusted_source": trusted_source is True and bool(source_trust),
            "source_trust": source_trust,
            "semantic_verification": claimed_semantic,
            "verifier_id": vid,
            "policy_version": str(policy_version or ""),
            "policy_fingerprint": policy_fingerprint_clean,
            "checked_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "verifier": verifier_evidence,
            "verification_record_hash": verification_record_hash,
            "reason_codes": reason_codes,
        }
        status = MemoryAdmissionStatus.REJECTED if reason_codes else MemoryAdmissionStatus.ADMITTED
        with _conn() as con:
            con.execute(
                "UPDATE epistemic_memories SET admission_status=?, admission_evidence=? "
                "WHERE memory_id=? AND admission_status='TENTATIVE'",
                (status.value, json.dumps(evidence, ensure_ascii=False, sort_keys=True), entry.memory_id),
            )
        AuditLog.memory_write("Memory", "admission", entry.key)
        return self.get_epistemic_memory(entry.memory_id)

    def get_epistemic_memory(self, memory_id_or_key: str) -> Optional[EpistemicMemoryEntry]:
        with _conn() as con:
            row = con.execute(
                "SELECT * FROM epistemic_memories WHERE memory_id=? OR key=? ORDER BY id DESC LIMIT 1",
                (memory_id_or_key, memory_id_or_key),
            ).fetchone()
        if not row:
            return None
        r = dict(row)
        eclass_str = r.get("epistemic_class", "OBSERVATION")
        try:
            eclass = EpistemicClass(eclass_str)
        except ValueError:
            eclass = EpistemicClass.OBSERVATION
        return EpistemicMemoryEntry(
            memory_id=r["memory_id"],
            ts=r["ts"],
            key=r["key"],
            value=r["value"],
            epistemic_class=eclass,
            source=r.get("source", ""),
            source_authority=r.get("source_authority", "system"),
            confidence=float(r.get("confidence") or 0.5),
            validity_start=r.get("validity_start", ""),
            validity_end=r.get("validity_end", ""),
            evidence_task_ids=json.loads(r.get("evidence_task_ids") or "[]"),
            contradicted_by=json.loads(r.get("contradicted_by") or "[]"),
            relations=json.loads(r.get("relations") or "[]"),
            metadata=json.loads(r.get("metadata") or "{}"),
            admission_status=MemoryAdmissionStatus(r.get("admission_status") or "TENTATIVE"),
            admission_evidence=_decode_json_object(r.get("admission_evidence")),
        )

    @audited_surface("state_store_writes")
    def resolve_contradiction(
        self,
        memory_id: str,
        contradicting_ref: str,
        new_epistemic_class: EpistemicClass | str = EpistemicClass.CONTRADICTED,
        new_confidence: float = 0.1,
    ) -> Optional[EpistemicMemoryEntry]:
        """Marks an epistemic memory entry as contradicted by new evidence or task."""
        entry = self.get_epistemic_memory(memory_id)
        if not entry:
            return None

        contradicted_list = list(entry.contradicted_by)
        if contradicting_ref not in contradicted_list:
            contradicted_list.append(contradicting_ref)

        eclass_val = new_epistemic_class.value if isinstance(new_epistemic_class, EpistemicClass) else str(new_epistemic_class)

        with _conn() as con:
            con.execute(
                "UPDATE epistemic_memories SET epistemic_class=?, confidence=?, contradicted_by=?, admission_status='REVOKED' WHERE memory_id=?",
                (eclass_val, max(0.0, min(1.0, new_confidence)), json.dumps(contradicted_list), entry.memory_id),
            )
        return self.get_epistemic_memory(entry.memory_id)

    @audited_surface("state_store_writes")
    def link_evidence_to_memory(
        self,
        memory_id: str,
        task_id: str,
        confidence_boost: float = 0.0,
    ) -> Optional[EpistemicMemoryEntry]:
        """Links an execution Task ID as supporting evidence for an epistemic memory."""
        entry = self.get_epistemic_memory(memory_id)
        if not entry:
            return None

        evidence_list = list(entry.evidence_task_ids)
        if task_id not in evidence_list:
            evidence_list.append(task_id)

        updated_confidence = min(1.0, max(0.0, entry.confidence + confidence_boost))

        with _conn() as con:
            con.execute(
                "UPDATE epistemic_memories SET evidence_task_ids=?, confidence=? WHERE memory_id=?",
                (json.dumps(evidence_list), updated_confidence, entry.memory_id),
            )
        return self.get_epistemic_memory(entry.memory_id)

    def search_epistemic_memories(
        self,
        query: str = "",
        epistemic_class: Optional[str] = None,
        limit: int = 20,
        include_unadmitted: bool = False,
        current_policy_fingerprint: Optional[str] = None,
    ) -> list[EpistemicMemoryEntry]:
        """Search admitted knowledge and reject policy-bound entries from stale snapshots."""
        if current_policy_fingerprint is None:
            current_policy_fingerprint = self._current_policy_fingerprint()
        current_policy_fingerprint = _normalize_policy_fingerprint(
            current_policy_fingerprint
        )
        clauses = ["(key LIKE ? OR value LIKE ?)"]
        params: list[Any] = [f"%{query}%", f"%{query}%"]
        if epistemic_class:
            clauses.append("epistemic_class=?")
            params.append(epistemic_class)
        if not include_unadmitted:
            clauses.append("admission_status='ADMITTED'")
        # Policy-Filter zuerst, Limit danach: sonst koennten veraltete Zeilen
        # aktuelle Treffer verdraengen (Starvation). Daher kein SQL-LIMIT.
        result_limit = max(1, int(limit))
        sql = (
            "SELECT * FROM epistemic_memories WHERE "
            + " AND ".join(clauses)
            + " ORDER BY id DESC"
        )
        with _conn() as con:
            rows = con.execute(sql, params).fetchall()

        results = []
        # One registry snapshot per search call: avoids reparsing the registry
        # for every admitted row while still reading it fresh on every call.
        registry_cache: dict[str, Any] | None = None
        registry_loaded = False
        for row in rows:
            r = dict(row)
            admission_evidence = _decode_json_object(r.get("admission_evidence"))
            admission_status = str(r.get("admission_status") or "TENTATIVE")
            if admission_status == MemoryAdmissionStatus.ADMITTED.value:
                stored_policy_fingerprint = _normalize_policy_fingerprint(
                    admission_evidence.get("policy_fingerprint")
                )
                if (
                    not current_policy_fingerprint
                    or not stored_policy_fingerprint
                    or stored_policy_fingerprint != current_policy_fingerprint
                ):
                    continue

                # Trust is revocable: an admitted row is reusable only while
                # its exact source remains present in the protected registry.
                source_id = str(admission_evidence.get("source_id") or "")
                source_hash = str(admission_evidence.get("source_hash") or "")
                stored_source_trust = admission_evidence.get("source_trust")
                if not registry_loaded:
                    registry_cache = _load_trusted_memory_sources_registry()
                    registry_loaded = True
                current_source_trust = _trusted_memory_source_record(
                    source_id, source_hash, registry=registry_cache
                )
                if (
                    admission_evidence.get("trusted_source") is not True
                    or not isinstance(stored_source_trust, dict)
                    or not current_source_trust
                    or stored_source_trust != current_source_trust
                ):
                    continue
            eclass_str = r.get("epistemic_class", "OBSERVATION")
            try:
                eclass = EpistemicClass(eclass_str)
            except ValueError:
                eclass = EpistemicClass.OBSERVATION
            results.append(
                EpistemicMemoryEntry(
                    memory_id=r["memory_id"],
                    ts=r["ts"],
                    key=r["key"],
                    value=r["value"],
                    epistemic_class=eclass,
                    source=r.get("source", ""),
                    source_authority=r.get("source_authority", "system"),
                    confidence=float(r.get("confidence") or 0.5),
                    validity_start=r.get("validity_start", ""),
                    validity_end=r.get("validity_end", ""),
                    evidence_task_ids=json.loads(r.get("evidence_task_ids") or "[]"),
                    contradicted_by=json.loads(r.get("contradicted_by") or "[]"),
                    relations=json.loads(r.get("relations") or "[]"),
                    metadata=json.loads(r.get("metadata") or "{}"),
                    admission_status=MemoryAdmissionStatus(r.get("admission_status") or "TENTATIVE"),
                    admission_evidence=admission_evidence,
                )
            )
            if len(results) >= result_limit:
                break
        return results

    @audited_surface("state_store_writes")
    def mark_contradicted(self, memory_id: str, contradicting_ref: str) -> bool:
        entry = self.get_epistemic_memory(memory_id)
        if not entry:
            return False
        contra = set(entry.contradicted_by)
        contra.add(contradicting_ref)
        contra_json = json.dumps(list(contra))
        with _conn() as con:
            con.execute(
                "UPDATE epistemic_memories SET epistemic_class='CONTRADICTED', contradicted_by=?, admission_status='REVOKED' WHERE memory_id=?",
                (contra_json, entry.memory_id),
            )
        return True

    @audited_surface("state_store_writes")
    def mark_verified(self, memory_id: str) -> bool:
        """Elevate verification class only for already ADMITTED entries."""
        entry = self.get_epistemic_memory(memory_id)
        if not entry:
            return False
        if entry.admission_status != MemoryAdmissionStatus.ADMITTED:
            return False
        with _conn() as con:
            con.execute(
                "UPDATE epistemic_memories SET epistemic_class='VERIFIED', confidence=1.0 WHERE memory_id=?",
                (entry.memory_id,),
            )
        return True

    def stats(self) -> dict:
        with _conn() as con:
            n_conv  = con.execute("SELECT COUNT(*) FROM conversations").fetchone()[0]
            n_facts = con.execute("SELECT COUNT(*) FROM facts").fetchone()[0]
            n_tasks = con.execute("SELECT COUNT(*) FROM task_results").fetchone()[0]
            n_proc  = con.execute("SELECT COUNT(*) FROM task_procedures").fetchone()[0]
            n_dir   = con.execute(
                "SELECT COUNT(*) FROM directives WHERE active=1"
            ).fetchone()[0]
        return {
            "conversations":  n_conv,
            "facts":          n_facts,
            "task_results":   n_tasks,
            "procedures":     n_proc,
            "directives":     n_dir,
            "working_memory": len(self._working),
            "vector":         self._vector.stats(),
        }

    def _load_working_memory(self):
        cfg = get_config()
        n = cfg.memory.max_working_memory
        with _conn() as con:
            rows = con.execute(
                "SELECT ts, role, text, task_id, provider, quality "
                "FROM conversations ORDER BY id DESC LIMIT ?", (n,)
            ).fetchall()
        self._working = [dict(r) for r in reversed(rows)]

    # ── Entwicklungslog ───────────────────────────────────────────────────────
    @audited_surface("state_store_writes")
    def log_development_event(
        self,
        event_type: str,
        target_kind: str,
        target_key: str,
        delta: float = 0.0,
        confidence_before: float = 0.0,
        confidence_after: float = 0.0,
        evidence_refs: list | None = None,
        contradiction_refs: list | None = None,
        reason: str = "",
        requires_review: bool = False,
        metadata: dict | None = None,
    ) -> int:
        ts = time.strftime("%Y-%m-%d %H:%M:%S")
        with _conn() as con:
            cur = con.execute(
                "INSERT INTO development_events "
                "(ts, event_type, target_kind, target_key, delta, confidence_before, "
                "confidence_after, evidence_refs, contradiction_refs, reason, "
                "requires_review, reviewed_by_owner, metadata) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    ts,
                    event_type,
                    target_kind,
                    target_key,
                    float(delta),
                    float(confidence_before),
                    float(confidence_after),
                    json.dumps(evidence_refs or [], ensure_ascii=False),
                    json.dumps(contradiction_refs or [], ensure_ascii=False),
                    reason[:300],
                    1 if requires_review else 0,
                    0,
                    json.dumps(metadata or {}, ensure_ascii=False),
                ),
            )
            return int(cur.lastrowid)

    def recent_development_events(self, n: int = 20) -> list[dict]:
        with _conn() as con:
            rows = con.execute(
                "SELECT * FROM development_events ORDER BY id DESC LIMIT ?",
                (max(1, int(n)),),
            ).fetchall()
        return [dict(r) for r in rows]

    @audited_surface("state_store_writes")
    def archive_development_events(
        self, older_than_days: int = 90, keep_recent: int = 300
    ) -> int:
        cutoff = (
            datetime.now() - timedelta(days=max(1, int(older_than_days)))
        ).strftime("%Y-%m-%d %H:%M:%S")
        archived_at = time.strftime("%Y-%m-%d %H:%M:%S")
        with _conn() as con:
            rows = con.execute(
                """SELECT * FROM development_events
                   WHERE ts < ? AND id NOT IN (
                       SELECT id FROM development_events
                       ORDER BY id DESC LIMIT ?
                   )""",
                (cutoff, max(1, int(keep_recent))),
            ).fetchall()
            if not rows:
                return 0
            for row in rows:
                con.execute(
                    "INSERT OR REPLACE INTO development_events_archive "
                    "(id, ts, event_type, target_kind, target_key, delta, "
                    "confidence_before, confidence_after, evidence_refs, "
                    "contradiction_refs, reason, requires_review, "
                    "reviewed_by_owner, metadata, archived_at) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        row["id"],
                        row["ts"],
                        row["event_type"],
                        row["target_kind"],
                        row["target_key"],
                        row["delta"],
                        row["confidence_before"],
                        row["confidence_after"],
                        row["evidence_refs"],
                        row["contradiction_refs"],
                        row["reason"],
                        row["requires_review"],
                        row["reviewed_by_owner"],
                        row["metadata"],
                        archived_at,
                    ),
                )
            ids = [row["id"] for row in rows]
            placeholders = ",".join("?" for _ in ids)
            con.execute(
                f"DELETE FROM development_events WHERE id IN ({placeholders})",
                ids,
            )
        AuditLog.memory_write("Memory", "archive", f"development_events:{len(rows)}")
        return len(rows)

    def recent_archived_development_events(self, n: int = 20) -> list[dict]:
        with _conn() as con:
            rows = con.execute(
                "SELECT * FROM development_events_archive "
                "ORDER BY archived_at DESC LIMIT ?",
                (max(1, int(n)),),
            ).fetchall()
        return [dict(r) for r in rows]

    def decay_stats(self) -> dict:
        with _conn() as con:
            n_active = con.execute("SELECT COUNT(*) FROM development_events").fetchone()[0]
            n_archive = con.execute(
                "SELECT COUNT(*) FROM development_events_archive"
            ).fetchone()[0]
            n_weak = con.execute(
                """SELECT COUNT(*) FROM facts
                   WHERE confidence < ? AND confidence >= ?""",
                (0.75, MIN_RETRIEVAL_CONFIDENCE),
            ).fetchone()[0]
        return {
            "development_active": int(n_active),
            "development_archived": int(n_archive),
            "weak_facts": int(n_weak),
            "min_retrieval_confidence": MIN_RETRIEVAL_CONFIDENCE,
        }

    # ── Task-Checkpoints ──────────────────────────────────────────────────────
    @audited_surface("state_store_writes")
    def save_task_checkpoint(
        self,
        task_id: str,
        state_name: str,
        input_snapshot: dict | None = None,
        tool_snapshot: dict | None = None,
        result_snapshot: dict | None = None,
        memory_refs: list | None = None,
        side_effect_refs: list | None = None,
    ) -> int:
        from task_checkpoint import (
            CHECKPOINT_GLOBAL_MAX,
            CHECKPOINT_MAX_PER_TASK,
        )

        ts = time.strftime("%Y-%m-%d %H:%M:%S")
        with _conn() as con:
            cur = con.execute(
                "INSERT INTO task_checkpoints "
                "(task_id, ts, state_name, input_snapshot, tool_snapshot, "
                "result_snapshot, memory_refs, side_effect_refs) "
                "VALUES (?,?,?,?,?,?,?,?)",
                (
                    task_id,
                    ts,
                    state_name,
                    json.dumps(input_snapshot or {}, ensure_ascii=False),
                    json.dumps(tool_snapshot or {}, ensure_ascii=False),
                    json.dumps(result_snapshot or {}, ensure_ascii=False),
                    json.dumps(memory_refs or [], ensure_ascii=False),
                    json.dumps(side_effect_refs or [], ensure_ascii=False),
                ),
            )
            checkpoint_id = int(cur.lastrowid)
        try:
            self.cleanup_task_checkpoints(
                task_id=task_id,
                max_per_task=CHECKPOINT_MAX_PER_TASK,
                global_max=CHECKPOINT_GLOBAL_MAX,
            )
        except Exception as exc:
            log.debug("Checkpoint cleanup skipped: %s", exc)
        return checkpoint_id

    def get_latest_checkpoint(self, task_id: str) -> dict | None:
        with _conn() as con:
            row = con.execute(
                "SELECT * FROM task_checkpoints WHERE task_id=? "
                "ORDER BY checkpoint_id DESC LIMIT 1",
                (task_id,),
            ).fetchone()
        return dict(row) if row else None

    def get_checkpoint_by_id(self, checkpoint_id: int) -> dict | None:
        with _conn() as con:
            row = con.execute(
                "SELECT * FROM task_checkpoints WHERE checkpoint_id=?",
                (int(checkpoint_id),),
            ).fetchone()
        return dict(row) if row else None

    def list_checkpoints(self, task_id: str, limit: int = 20) -> list[dict]:
        with _conn() as con:
            rows = con.execute(
                "SELECT * FROM task_checkpoints WHERE task_id=? "
                "ORDER BY checkpoint_id DESC LIMIT ?",
                (task_id, max(1, int(limit))),
            ).fetchall()
        return [dict(r) for r in rows]

    def checkpoint_stats(self) -> dict[str, Any]:
        with _conn() as con:
            total = int(con.execute("SELECT COUNT(*) FROM task_checkpoints").fetchone()[0])
            tasks = int(con.execute(
                "SELECT COUNT(DISTINCT task_id) FROM task_checkpoints"
            ).fetchone()[0])
        return {"total": total, "tasks": tasks}

    @staticmethod
    def _parse_checkpoint_ts(ts: str) -> datetime | None:
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
            try:
                return datetime.strptime(ts, fmt)
            except ValueError:
                continue
        return None

    @audited_surface("state_store_writes")
    def cleanup_task_checkpoints(
        self,
        *,
        task_id: str | None = None,
        max_per_task: int | None = None,
        max_age_days: int | None = None,
        global_max: int | None = None,
    ) -> dict[str, Any]:
        from task_checkpoint import (
            CHECKPOINT_GLOBAL_MAX,
            CHECKPOINT_MAX_AGE_DAYS,
            CHECKPOINT_MAX_PER_TASK,
            TERMINAL_CHECKPOINT_STATES,
        )

        max_per_task = max(1, int(max_per_task or CHECKPOINT_MAX_PER_TASK))
        max_age_days = int(max_age_days if max_age_days is not None else CHECKPOINT_MAX_AGE_DAYS)
        global_max = int(global_max if global_max is not None else CHECKPOINT_GLOBAL_MAX)
        removed = 0
        trimmed_tasks = 0
        aged_removed = 0
        global_removed = 0

        with _conn() as con:
            task_ids = [task_id] if task_id else [
                row[0] for row in con.execute(
                    "SELECT DISTINCT task_id FROM task_checkpoints"
                ).fetchall()
            ]

            for current_task_id in task_ids:
                rows = con.execute(
                    "SELECT checkpoint_id, ts, state_name FROM task_checkpoints "
                    "WHERE task_id=? ORDER BY checkpoint_id DESC",
                    (current_task_id,),
                ).fetchall()
                if not rows:
                    continue

                latest_id = int(rows[0]["checkpoint_id"])
                keep_ids = {latest_id}
                drop_ids: list[int] = []

                if len(rows) > max_per_task:
                    for row in rows[max_per_task:]:
                        cp_id = int(row["checkpoint_id"])
                        if cp_id != latest_id:
                            drop_ids.append(cp_id)
                    if drop_ids:
                        trimmed_tasks += 1

                if max_age_days > 0:
                    cutoff = datetime.now() - timedelta(days=max_age_days)
                    for row in rows[1:]:
                        cp_id = int(row["checkpoint_id"])
                        if cp_id in keep_ids or cp_id in drop_ids:
                            continue
                        state_name = (row["state_name"] or "").strip().lower()
                        if state_name not in TERMINAL_CHECKPOINT_STATES:
                            continue
                        parsed = self._parse_checkpoint_ts(row["ts"] or "")
                        if parsed and parsed < cutoff:
                            drop_ids.append(cp_id)
                            aged_removed += 1

                drop_ids = [cp_id for cp_id in drop_ids if cp_id not in keep_ids]
                if drop_ids:
                    con.executemany(
                        "DELETE FROM task_checkpoints WHERE checkpoint_id=?",
                        [(cp_id,) for cp_id in sorted(set(drop_ids))],
                    )
                    removed += len(set(drop_ids))

            if global_max > 0:
                total = int(con.execute("SELECT COUNT(*) FROM task_checkpoints").fetchone()[0])
                if total > global_max:
                    latest_per_task = {
                        row[0]: int(row[1])
                        for row in con.execute(
                            "SELECT task_id, MAX(checkpoint_id) "
                            "FROM task_checkpoints GROUP BY task_id"
                        ).fetchall()
                    }
                    overflow = total - global_max
                    rows = con.execute(
                        "SELECT checkpoint_id, task_id FROM task_checkpoints "
                        "ORDER BY checkpoint_id ASC LIMIT ?",
                        (overflow + len(latest_per_task),),
                    ).fetchall()
                    for row in rows:
                        if overflow <= 0:
                            break
                        cp_id = int(row["checkpoint_id"])
                        if latest_per_task.get(row["task_id"]) == cp_id:
                            continue
                        con.execute(
                            "DELETE FROM task_checkpoints WHERE checkpoint_id=?",
                            (cp_id,),
                        )
                        global_removed += 1
                        overflow -= 1
                    removed += global_removed

        summary = {
            "removed": removed,
            "trimmed_tasks": trimmed_tasks,
            "aged_removed": aged_removed,
            "global_removed": global_removed,
            "remaining": self.checkpoint_stats().get("total", 0),
        }
        if removed:
            AuditLog.action("Memory", "checkpoint_cleanup", json.dumps(summary, ensure_ascii=False))
        return summary


# ── Singleton ──────────────────────────────────────────────────────────────────
_memory: Optional[Memory] = None

def get_memory() -> Memory:
    global _memory
    if _memory is None:
        _memory = Memory()
    return _memory
