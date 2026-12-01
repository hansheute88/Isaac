"""Isaac 2.0 capability model.

R/W/X is an additive capability layer. It does not replace privilege.py,
security_policy.py or constitution.py. Those remain authoritative gates.
"""

from __future__ import annotations

import json
import logging
import threading
from dataclasses import dataclass, replace
from enum import Enum
from pathlib import Path
from typing import Any, Mapping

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
