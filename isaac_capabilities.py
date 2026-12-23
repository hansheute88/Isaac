"""Isaac 2.0 capability model.

R/W/X is an additive capability layer. It does not replace privilege.py,
security_policy.py or constitution.py. Those remain authoritative gates.
"""

from __future__ import annotations

import json
import logging
import re
import threading
from dataclasses import dataclass, replace
from enum import Enum
from pathlib import Path
from typing import Any, Mapping

from governance_integrity import (
    ALGORITHM,
    CANONICALIZATION,
    RevisionConflict,
    StateLock,
    sha256_json,
    write_json_atomic,
)

log = logging.getLogger("Isaac.Capabilities")

# A1: explizite Policies überleben den Neustart. Eine fehlende oder defekte
# Datei bedeutet "keine Policies" (implicit deny) und weitet nie Rechte aus.
POLICY_STATE_VERSION = 1
POLICY_STATE_FILE = "rwx_policies.json"


class Capability(str, Enum):
    READ = "read"
    WRITE = "write"
    EXECUTE = "execute"


@dataclass(frozen=True)
class RWXPolicy:
    """Explicit capabilities for one resource."""

    resource: str
    read: bool = False
    write: bool = False
    execute: bool = False
    source: str = "default"
    version: int = 1

    def allows(self, capability: Capability | str) -> bool:
        cap = Capability(capability)
        # Match the persistence contract: truthy strings/numbers are not grants.
        return {
            Capability.READ: self.read,
            Capability.WRITE: self.write,
            Capability.EXECUTE: self.execute,
        }[cap] is True

    def as_dict(self) -> dict[str, Any]:
        return {
            "resource": self.resource,
            "read": self.read,
            "write": self.write,
            "execute": self.execute,
            "source": self.source,
            "version": self.version,
        }


@dataclass(frozen=True)
class CapabilityRequest:
    resource: str
    capability: Capability | str
    principal: str = "isaac"
    reason: str = ""
    task_id: str = ""

    def normalized_capability(self) -> Capability:
        return Capability(self.capability)


@dataclass(frozen=True)
class CapabilityDecision:
    allowed: bool
    resource: str
    capability: Capability
    principal: str
    reason: str
    policy_source: str
    policy_version: int
    task_id: str = ""
    audit_event_id: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "allowed": self.allowed,
            "resource": self.resource,
            "capability": self.capability.value,
            "principal": self.principal,
            "reason": self.reason,
            "policy_source": self.policy_source,
            "policy_version": self.policy_version,
            "task_id": self.task_id,
            "audit_event_id": self.audit_event_id,
        }


def policy_state_path() -> Path:
    """Default persistence location (data/ is owned by config.py)."""
    from config import DATA_DIR

    return DATA_DIR / POLICY_STATE_FILE


def load_policies_from_disk(path: Path | str | None = None) -> dict[str, RWXPolicy]:
    """Restore explicitly granted policies. Corrupt state never grants anything."""
    target = Path(path) if path else policy_state_path()
    policies: dict[str, RWXPolicy] = {}
    problems = 0
    payload: Any = None
    if target.exists():
        try:
            with target.open("r", encoding="utf-8") as fh:
                payload = json.load(fh)
        except (json.JSONDecodeError, UnicodeDecodeError, OSError) as exc:
            log.warning(
                "R/W/X-Policy-State unlesbar (%s): %s", target, type(exc).__name__
            )
            problems += 1
    entries = payload.get("policies") if isinstance(payload, dict) else None
    if entries is not None and not isinstance(entries, list):
        problems += 1
        entries = []
    for entry in entries or []:
        if not isinstance(entry, dict):
            problems += 1
            continue
        # Preserve the exact identity accepted by set_policy; stripping here
        # could transfer a persisted grant to a different resource on restart.
        resource = entry.get("resource")
        if not isinstance(resource, str) or not resource.strip():
            problems += 1
            continue
        try:
            version = int(entry.get("version") or 1)
        except (TypeError, ValueError, OverflowError):
            version = 1
        policies[resource] = RWXPolicy(
            resource=resource,
            # Nur ein explizites JSON-true ist eine Erteilung; Strings wie
            # "false" dürfen eine Policy nicht stillschweigend ausweiten.
            read=entry.get("read") is True,
            write=entry.get("write") is True,
            execute=entry.get("execute") is True,
            source=str(entry.get("source") or "persisted")[:80],
            version=max(1, version),
        )
    if policies or problems:
        from audit import AuditLog

        AuditLog.action(
            "Capability",
            "rwx_policies_loaded",
            f"count={len(policies)} problems={problems} path={target}",
            erfolg=not problems,
        )
    return policies


class RWXRegistry:
    """In-memory registry with optional explicit persistence (A1).

    ``path=None`` keeps the registry purely in-memory (tests, ad-hoc use).
    With a path, only explicit grants are persisted; loading never widens
    rights beyond what the file states.
    """

    def __init__(
        self,
        policies: Mapping[str, RWXPolicy] | None = None,
        *,
        path: Path | str | None = None,
    ):
        self._policies: dict[str, RWXPolicy] = dict(policies or {})
        self._path = Path(path) if path else None
        self._lock = threading.RLock()

    @property
    def path(self) -> Path | None:
        return self._path

    def set_policy(self, policy: RWXPolicy, *, persist: bool = True) -> RWXPolicy:
        if not policy.resource.strip():
            raise ValueError("resource must not be empty")
        with self._lock:
            self._policies[policy.resource] = policy
            if persist and self._path is not None:
                self._save()
        return policy

    def _save(self) -> None:
        from state_io import atomic_write_json

        payload = {
            "version": POLICY_STATE_VERSION,
            "policies": [
                self._policies[resource].as_dict()
                for resource in sorted(self._policies)
            ],
        }
        try:
            atomic_write_json(self._path, payload)
        except OSError as exc:
            # Die Policy gilt im Prozess weiter; der Persistenz-Fehler wird
            # sichtbar geloggt statt verschluckt.
            log.warning(
                "R/W/X-Policies konnten nicht gespeichert werden (%s): %s",
                self._path, exc,
            )

    def get_policy(self, resource: str) -> RWXPolicy:
        return self._policies.get(
            resource,
            RWXPolicy(resource=resource, source="implicit-deny"),
        )

    def policies(self) -> tuple[RWXPolicy, ...]:
        return tuple(self._policies[key] for key in sorted(self._policies))

    def evaluate(self, request: CapabilityRequest) -> CapabilityDecision:
        cap = request.normalized_capability()
        policy = self.get_policy(request.resource)
        allowed = policy.allows(cap)
        reason = (
            "capability granted by policy"
            if allowed
            else "capability denied by policy"
        )
        return CapabilityDecision(
            allowed=allowed,
            resource=request.resource,
            capability=cap,
            principal=request.principal,
            reason=reason,
            policy_source=policy.source,
            policy_version=policy.version,
            task_id=request.task_id,
        )


def build_persistent_registry(path: Path | str | None = None) -> RWXRegistry:
    """Registry backed by explicit policy state (missing/corrupt = implicit deny)."""
    target = Path(path) if path else policy_state_path()
    return RWXRegistry(load_policies_from_disk(target), path=target)


def policy_fingerprint(registry: RWXRegistry | None) -> str:
    """Stable fingerprint for the complete current R/W/X policy snapshot.

    The fingerprint is intentionally broader than an individual tool grant:
    any policy-set change invalidates old tool procedures. The complete
    integrity report is included so an unreadable/tampered state cannot
    accidentally share the fingerprint of a legitimate empty registry.

    Fail-closed: a missing registry, a registry whose integrity is not valid,
    or an unserializable policy state returns ``""``. An empty result is never
    a valid match; callers must block policy-bound reuse.
    """
    if registry is None:
        return ""
    try:
        raw_policies = registry.policies()
    except Exception:
        return ""
    try:
        policies = [policy.as_dict() for policy in raw_policies]
    except Exception:
        return ""
    integrity: dict[str, Any] = {}
    report = getattr(registry, "integrity_report", None)
    if callable(report):
        try:
            current = report() or {}
        except Exception:
            return ""
        if not isinstance(current, Mapping):
            return ""
        # Only an integrity state that explicitly says valid=True may yield a
        # usable fingerprint (unreadable/invalid/tampered state fails closed).
        if current.get("valid") is not True:
            return ""
        integrity = {str(key): current.get(key) for key in sorted(current)}
    payload = {
        "schema": "isaac.rwx_policy_snapshot.v1",
        "policies": policies,
        "integrity": integrity,
    }
    try:
        digest = sha256_json(payload)
    except (TypeError, ValueError):
        return ""
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        return ""
    return digest



def _registry_integrity(
    *,
    valid: bool,
    verified: bool,
    status: str,
    policy_count: int,
    policies_hash: str = "",
    revision: int = 0,
    reason: str = "",
) -> dict[str, Any]:
    report: dict[str, Any] = {
        "algorithm": ALGORITHM,
        "canonicalization": CANONICALIZATION,
        "valid": valid,
        "verified": verified,
        "status": status,
        "policy_count": policy_count,
        "policies_hash": policies_hash,
        "revision": revision,
    }
    if reason:
        report["reason"] = reason
    return report


class PersistentRWXRegistry(RWXRegistry):
    """R/W/X registry backed by an atomic JSON file in the state directory.

    Evaluation and authorization semantics are inherited unchanged from
    RWXRegistry; policy persistence adds a canonical SHA-256 checksum. Decisions
    are still audited by evaluate_with_audit and never become a second privilege
    authority.
    """

    SCHEMA = "isaac.rwx_registry.v2"

    @property
    def path(self) -> Path:
        return self._state_path

    def __init__(self, path: str | Path, policies: Mapping[str, RWXPolicy] | None = None):
        self._state_path = Path(path)
        self._revision = 0
        self._fingerprint: tuple[int, int, int] | None = None
        if policies is not None:
            super().__init__(policies)
            self._integrity = _registry_integrity(
                valid=True, verified=True, status="provided",
                policy_count=len(policies), revision=0,
            )
        else:
            self._migrate_legacy_policies_once()
            loaded, self._integrity = self._read()
            super().__init__(loaded)

    def _migrate_legacy_policies_once(self) -> None:
        """Take over explicit A1 grants from ``rwx_policies.json`` exactly once.

        The registry moved its state file from ``rwx_policies.json`` to
        ``capabilities.json``. Existing owner grants must not disappear silently
        on that switch. The legacy sibling file is imported only while the new
        state file does not exist yet; afterwards it is never consulted again,
        so a revoked grant cannot reappear.
        """
        legacy = self._state_path.parent / POLICY_STATE_FILE
        if self._state_path.exists() or not legacy.exists():
            return
        with StateLock(self._state_path):
            # A concurrent start may have migrated while we waited for the lock.
            if self._state_path.exists():
                return
            imported = load_policies_from_disk(legacy)
            if not imported:
                return
            self._integrity = _registry_integrity(
                valid=True, verified=True, status="empty", policy_count=0, revision=0
            )
            super().__init__(imported)
            self._save_locked()
        from audit import AuditLog

        AuditLog.action(
            "Capability",
            "rwx_policies_migrated",
            f"count={len(imported)} from={legacy} to={self._state_path}",
        )

    def _file_fingerprint(self) -> tuple[int, int, int] | None:
        try:
            stat = self._state_path.stat()
        except OSError:
            return None
        return (stat.st_mtime_ns, stat.st_size, stat.st_ino)

    def _read(self) -> tuple[dict[str, RWXPolicy], dict[str, Any]]:
        with StateLock(self._state_path, shared=True):
            return self._read_locked()

    def _read_locked(self) -> tuple[dict[str, RWXPolicy], dict[str, Any]]:
        empty = _registry_integrity(
            valid=True, verified=True, status="empty", policy_count=0, revision=0
        )
        if not self._state_path.exists():
            self._revision = 0
            self._fingerprint = None
            return {}, empty
        self._fingerprint = self._file_fingerprint()
        try:
            raw = json.loads(self._state_path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            # Fail closed: an unreadable registry starts with implicit deny.
            self._revision = 0
            return {}, _registry_integrity(
                valid=False, verified=False, status="unreadable", policy_count=0,
                reason="unreadable",
            )
        if not isinstance(raw, dict):
            self._revision = 0
            return {}, _registry_integrity(
                valid=False, verified=False, status="invalid", policy_count=0,
                reason="document_not_object",
            )
        try:
            revision = int(raw.get("revision", 0))
            if revision < 0:
                raise ValueError("negative revision")
        except (TypeError, ValueError):
            self._revision = 0
            return {}, _registry_integrity(
                valid=False, verified=False, status="invalid", policy_count=0,
                reason="revision_invalid",
            )
        self._revision = revision
        items = raw.get("policies")
        if not isinstance(items, list):
            return {}, _registry_integrity(
                valid=False, verified=False, status="invalid", policy_count=0,
                revision=revision, reason="policies_not_list",
            )
        out: dict[str, RWXPolicy] = {}
        for item in items:
            if not isinstance(item, Mapping) or not item.get("resource"):
                continue
            out[str(item["resource"])] = RWXPolicy(
                resource=str(item["resource"]),
                read=bool(item.get("read", False)),
                write=bool(item.get("write", False)),
                execute=bool(item.get("execute", False)),
                source=str(item.get("source", "persisted")),
                version=int(item.get("version", 1)),
            )
        policy_list = [out[key].as_dict() for key in sorted(out)]
        stored = raw.get("integrity")
        if isinstance(stored, dict):
            if stored.get("algorithm") != ALGORITHM:
                return {}, _registry_integrity(
                    valid=False, verified=False, status="invalid",
                    policy_count=len(out), revision=revision,
                    reason="algorithm_mismatch",
                )
            if stored.get("canonicalization") != CANONICALIZATION:
                return {}, _registry_integrity(
                    valid=False, verified=False, status="invalid",
                    policy_count=len(out), revision=revision,
                    reason="canonicalization_mismatch",
                )
            expected = sha256_json(policy_list)
            if stored.get("policies_hash") != expected:
                return {}, _registry_integrity(
                    valid=False, verified=False, status="invalid",
                    policy_count=len(out), revision=revision,
                    reason="policies_hash_mismatch",
                )
            if stored.get("policy_count") not in (None, len(out)):
                return {}, _registry_integrity(
                    valid=False, verified=False, status="invalid",
                    policy_count=len(out), revision=revision,
                    reason="policy_count_mismatch",
                )
            stored_revision = stored.get("revision")
            if stored_revision is not None:
                try:
                    stored_revision = int(stored_revision)
                except (TypeError, ValueError):
                    stored_revision = -1
                if stored_revision != revision:
                    return {}, _registry_integrity(
                        valid=False, verified=False, status="invalid",
                        policy_count=len(out), revision=revision,
                        reason="revision_mismatch",
                    )
            return out, _registry_integrity(
                valid=True, verified=True, status="verified",
                policy_count=len(out), policies_hash=expected,
                revision=revision,
            )
        return out, _registry_integrity(
            valid=True, verified=False, status="legacy-unverified",
            policy_count=len(out), policies_hash=sha256_json(policy_list),
            revision=revision,
        )

    def _save_locked(self) -> Path:
        if not self._integrity.get("valid", False):
            reason = self._integrity.get("reason", "unknown")
            raise ValueError(f"rwx registry integrity invalid: {reason}")
        policies = [policy.as_dict() for policy in super().policies()]
        policies_hash = sha256_json(policies)
        revision = self._revision + 1
        payload = {
            "schema": self.SCHEMA,
            "revision": revision,
            "policies": policies,
            "integrity": {
                "algorithm": ALGORITHM,
                "canonicalization": CANONICALIZATION,
                "policies_hash": policies_hash,
                "policy_count": len(policies),
                "revision": revision,
            },
        }
        write_json_atomic(self._state_path, payload)
        self._revision = revision
        self._integrity = _registry_integrity(
            valid=True, verified=True, status="verified",
            policy_count=len(policies), policies_hash=policies_hash,
            revision=revision,
        )
        self._fingerprint = self._file_fingerprint()
        return self._state_path

    def save(self) -> Path:
        with StateLock(self._state_path):
            expected = self._revision
            if self._state_path.exists():
                _, integrity = self._read_locked()
                if not integrity.get("valid", False):
                    reason = integrity.get("reason", "unknown")
                    raise ValueError(f"rwx registry integrity invalid: {reason}")
                if integrity.get("revision", 0) != expected:
                    raise RevisionConflict(
                        self._state_path, expected, integrity.get("revision", 0)
                    )
            self._save_locked()
        return self._state_path

    def refresh(self) -> "PersistentRWXRegistry":
        with StateLock(self._state_path, shared=True):
            loaded, integrity = self._read_locked()
        super().__init__(loaded)
        self._integrity = integrity
        return self

    def _refresh_if_changed(self) -> None:
        # Check and reload under the shared lock so a concurrent atomic replace
        # cannot slip between the fingerprint check and the in-memory read.
        with StateLock(self._state_path, shared=True):
            if self._file_fingerprint() == self._fingerprint:
                return
            loaded, integrity = self._read_locked()
        super().__init__(loaded)
        self._integrity = integrity

    def get_policy(self, resource: str) -> RWXPolicy:
        self._refresh_if_changed()
        return super().get_policy(resource)

    def policies(self) -> tuple[RWXPolicy, ...]:
        self._refresh_if_changed()
        return super().policies()

    def integrity_report(self) -> dict[str, Any]:
        self._refresh_if_changed()
        return dict(self._integrity)

    def set_policy(self, policy: RWXPolicy) -> RWXPolicy:
        with StateLock(self._state_path):
            loaded, integrity = self._read_locked()
            if not integrity.get("valid", False):
                reason = integrity.get("reason", "unknown")
                raise ValueError(f"rwx registry integrity invalid: {reason}")
            super().__init__(loaded)
            self._integrity = integrity
            stored = super().set_policy(policy)
            self._save_locked()
            return stored

def evaluate_with_audit(registry: RWXRegistry, request: CapabilityRequest) -> CapabilityDecision:
    """Evaluate R/W/X and emit an immutable audit event; no legacy gate is bypassed."""
    decision = registry.evaluate(request)
    from audit import AuditLog

    audit_entry = AuditLog.capability(decision.as_dict())
    return replace(decision, audit_event_id=str(audit_entry.get("event_id") or ""))


def capability_from_legacy_action(action: str) -> Capability:
    """Map existing privileged actions to R/W/X without changing their gates."""
    normalized = (action or "").strip().lower()
    if normalized in {"read_memory", "read_audit", "file_read"}:
        return Capability.READ
    if normalized in {"write_memory", "file_write"}:
        return Capability.WRITE
    if normalized in {"execute_code", "system_command", "browser_navigate"}:
        return Capability.EXECUTE
    raise ValueError(f"No R/W/X mapping for legacy action: {action!r}")
