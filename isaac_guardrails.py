"""Isaac 2.0 cybernetic guardrail primitives.

This module is deliberately additive. It does not replace privilege,
constitution, sudo, tool policy, or R/W/X authorization.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, replace
from enum import Enum
from pathlib import Path
from typing import Any, Optional

from audit import AuditLog
from governance_integrity import (
    ALGORITHM,
    CANONICALIZATION,
    GENESIS,
    RevisionConflict,
    StateLock,
    sha256_json,
    write_json_atomic,
)


class GuardrailState(str, Enum):
    NOMINAL = "nominal"
    DEGRADED = "degraded"
    QUARANTINED = "quarantined"
    RECOVERING = "recovering"
    VERIFIED = "verified"
    FAILED = "failed"


class InterventionType(str, Enum):
    OBSERVE = "observe"
    BLOCK = "block"
    QUARANTINE = "quarantine"
    RECOVER = "recover"
    VERIFY = "verify"


@dataclass(frozen=True)
class GuardrailDecision:
    state: GuardrailState
    intervention: InterventionType
    reason: str
    source_event_id: str = ""
    requires_verification: bool = True

    def as_dict(self) -> dict:
        return {
            "state": self.state.value,
            "intervention": self.intervention.value,
            "reason": self.reason,
            "source_event_id": self.source_event_id,
            "requires_verification": self.requires_verification,
        }


def evaluate_failure(
    *,
    failed_event_id: str,
    error: str,
    safety_critical: bool = False,
) -> GuardrailDecision:
    """Choose a conservative intervention; never auto-escalate privileges."""
    if safety_critical:
        return GuardrailDecision(
            GuardrailState.QUARANTINED,
            InterventionType.QUARANTINE,
            "safety_critical_failure",
            failed_event_id,
            True,
        )
    return GuardrailDecision(
        GuardrailState.DEGRADED,
        InterventionType.RECOVER,
        (error or "runtime_failure")[:200],
        failed_event_id,
        True,
    )


def verification_result(
    *,
    intervention_event_id: str,
    verified: bool,
    reason: str = "",
) -> GuardrailDecision:
    # A probe payload (e.g. {"ok": False}) or "false" is not a positive verdict.
    if not isinstance(verified, bool):
        reason = "invalid_verification_result"
    verified = verified is True
    return GuardrailDecision(
        GuardrailState.VERIFIED if verified else GuardrailState.FAILED,
        InterventionType.VERIFY,
        reason or ("verification_passed" if verified else "verification_failed"),
        intervention_event_id,
        False,
    )


class GuardrailController:
    """Runtime bridge to existing enforcement authorities.

    ProviderBlacklist remains the single provider availability authority.
    Guardrails add intervention evidence and explicit verification semantics.
    """
    def __init__(self, provider_blacklist=None):
        self._provider_blacklist = provider_blacklist
        self._states: dict[str, GuardrailState] = {}
        self._last_intervention: dict[str, str] = {}

    def _blacklist(self):
        if self._provider_blacklist is None:
            from watchdog import get_blacklist
            self._provider_blacklist = get_blacklist()
        return self._provider_blacklist

    def state(self, resource: str) -> GuardrailState:
        return self._states.get(resource, GuardrailState.NOMINAL)

    def intervene_provider(self, *, provider: str, failed_event_id: str, error: str,
                           safety_critical: bool = False, task_id: str = "") -> GuardrailDecision:
        decision = evaluate_failure(
            failed_event_id=failed_event_id, error=error,
            safety_critical=safety_critical,
        )
        resource = f"provider:{provider}"
        self._states[resource] = decision.state
        if decision.intervention is InterventionType.QUARANTINE:
            self._blacklist().quarantine(
                provider, reason=decision.reason, source_event_id=failed_event_id
            )
        entry = AuditLog.action(
            "Guardrail", decision.intervention.value,
            f"resource={resource} reason={decision.reason} task={task_id}",
            erfolg=False,
        )
        event_id = entry.get("event_id", "") if isinstance(entry, dict) else ""
        if event_id:
            self._last_intervention[resource] = event_id
        return decision

    def begin_recovery(self, *, resource: str, source_event_id: str,
                       reason: str, task_id: str = "") -> str:
        self._states[resource] = GuardrailState.RECOVERING
        entry = AuditLog.action(
            "Guardrail", InterventionType.RECOVER.value,
            f"resource={resource} source={source_event_id} reason={reason} task={task_id}",
            erfolg=True,
        )
        return entry.get("event_id", "") if isinstance(entry, dict) else ""

    def verify_provider(self, *, provider: str, intervention_event_id: str,
                        verified: bool, reason: str = "", task_id: str = "",
                        causal_refs: Optional[dict] = None,
                        quarantine_generation: Optional[str] = None) -> GuardrailDecision:
        """Record controlled verification; release quarantine only on success."""
        decision = verification_result(
            intervention_event_id=intervention_event_id,
            verified=verified, reason=reason,
        )
        # Release only the generation observed before probing. A new failure
        # can quarantine the provider while the probe is still running.
        if decision.state is GuardrailState.VERIFIED:
            blacklist = self._blacklist()
            if quarantine_generation is None:
                released = blacklist.verify_quarantine(provider)
            else:
                released = blacklist.verify_quarantine(
                    provider, expected_generation=quarantine_generation
                )
            if released is not True:
                decision = verification_result(
                    intervention_event_id=intervention_event_id,
                    verified=False,
                    reason="quarantine_changed_during_verification",
                )
        # Audit must report the actual release verdict, not just probe success.
        verified = decision.state is GuardrailState.VERIFIED
        resource = f"provider:{provider}"
        self._states[resource] = decision.state

        entry = AuditLog.action(
            "Guardrail", InterventionType.VERIFY.value,
            f"resource={resource} source={intervention_event_id} "
            f"verified={verified} reason={decision.reason} task={task_id}",
            erfolg=verified,
        )
        event_id = entry.get("event_id", "") if isinstance(entry, dict) else ""
        if event_id:
            self._last_intervention[resource] = event_id

        if causal_refs is not None:
            causal_refs["guardrail_verification_event_id"] = event_id
            causal_refs["guardrail_verification_source_event_id"] = intervention_event_id

        return decision

    def recover_and_verify_provider(
        self,
        *,
        provider: str,
        source_event_id: str,
        reason: str,
        recovery_action,
        verification_probe,
        task_id: str = "",
        causal_refs: Optional[dict] = None,
    ) -> GuardrailDecision:
        """Execute one explicit recovery action and one controlled verification probe.

        Recovery itself never restores provider availability. The provider is
        released only when the probe returns the boolean True. Exceptions or a
        failed probe leave an existing quarantine in force and produce an
        explicit FAILED state.
        """
        resource = f"provider:{provider}"
        blacklist = self._blacklist()
        generation_getter = getattr(blacklist, "quarantine_generation", None)
        quarantine_generation = generation_getter(provider) if generation_getter else None
        recovery_event_id = self.begin_recovery(
            resource=resource,
            source_event_id=source_event_id,
            reason=reason,
            task_id=task_id,
        )
        if causal_refs is not None:
            causal_refs["guardrail_recovery_event_id"] = recovery_event_id
            causal_refs["guardrail_recovery_source_event_id"] = source_event_id

        try:
            recovery_action()
        except Exception as exc:
            failure_reason = f"recovery_failed:{type(exc).__name__}:{exc}"[:250]
            return self.verify_provider(
                provider=provider,
                intervention_event_id=recovery_event_id,
                verified=False,
                reason=failure_reason,
                task_id=task_id,
                causal_refs=causal_refs,
                quarantine_generation=quarantine_generation,
            )

        try:
            verified = verification_probe()
        except Exception as exc:
            verified = False
            probe_reason = f"verification_probe_failed:{type(exc).__name__}:{exc}"[:250]
        else:
            probe_reason = "controlled_probe_passed" if verified is True else "controlled_probe_failed"

        return self.verify_provider(
            provider=provider,
            intervention_event_id=recovery_event_id,
            verified=verified,
            reason=probe_reason,
            task_id=task_id,
            causal_refs=causal_refs,
            quarantine_generation=quarantine_generation,
        )

    def last_intervention_event_id(self, resource: str) -> str:
        return self._last_intervention.get(resource, "")

    def snapshot(self) -> dict:
        return {
            "states": {k: v.value for k, v in self._states.items()},
            "last_intervention": dict(self._last_intervention),
        }


def _ledger_integrity(
    *,
    valid: bool,
    verified: bool,
    status: str,
    records: int,
    chain_head: str = "",
    revision: int = 0,
    reason: str = "",
    at_sequence: int | None = None,
) -> dict[str, Any]:
    report: dict[str, Any] = {
        "algorithm": ALGORITHM,
        "canonicalization": CANONICALIZATION,
        "valid": valid,
        "verified": verified,
        "status": status,
        "records": records,
        "chain_head": chain_head,
        "revision": revision,
    }
    if reason:
        report["reason"] = reason
    if at_sequence is not None:
        report["at_sequence"] = at_sequence
    return report


@dataclass(frozen=True)
class QuarantineRecord:
    provider: str
    state: str
    reason: str
    approved_by: str
    task_id: str
    audit_event_id: str
    timestamp: str
    sequence: int = 0
    prev_hash: str = ""
    record_hash: str = ""

    def chain_payload(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "state": self.state,
            "reason": self.reason,
            "approved_by": self.approved_by,
            "task_id": self.task_id,
            "audit_event_id": self.audit_event_id,
            "timestamp": self.timestamp,
            "sequence": self.sequence,
            "prev_hash": self.prev_hash,
        }

    def as_dict(self) -> dict:
        return {
            **self.chain_payload(),
            "record_hash": self.record_hash,
        }


class QuarantineLedger:
    """Persisted, explicitly approved quarantine decisions for the CLI.

    Provider availability remains owned by ProviderBlacklist. This ledger adds
    durable operator evidence (append-only history, audited event IDs) and never
    grants capabilities or bypasses an existing gate. Release is reversible:
    both decisions stay in the history.
    """

    SCHEMA = "isaac.quarantine_ledger.v2"

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._revision = 0
        self._fingerprint: tuple[int, int, int] | None = None
        self._records, self._integrity = self._read()

    def _file_fingerprint(self) -> tuple[int, int, int] | None:
        try:
            stat = self.path.stat()
        except OSError:
            return None
        return (stat.st_mtime_ns, stat.st_size, stat.st_ino)

    def _read(self) -> tuple[list[QuarantineRecord], dict[str, Any]]:
        with StateLock(self.path, shared=True):
            return self._read_locked()

    def _read_locked(self) -> tuple[list[QuarantineRecord], dict[str, Any]]:
        if not self.path.exists():
            self._revision = 0
            self._fingerprint = None
            return [], _ledger_integrity(
                valid=True, verified=True, status="empty", records=0, revision=0
            )
        self._fingerprint = self._file_fingerprint()
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            self._revision = 0
            return [], _ledger_integrity(
                valid=False, verified=False, status="unreadable", records=0,
                reason="unreadable",
            )
        if not isinstance(raw, dict):
            self._revision = 0
            return [], _ledger_integrity(
                valid=False, verified=False, status="invalid", records=0,
                reason="document_not_object",
            )
        try:
            revision = int(raw.get("revision", 0))
            if revision < 0:
                raise ValueError("negative revision")
        except (TypeError, ValueError):
            self._revision = 0
            return [], _ledger_integrity(
                valid=False, verified=False, status="invalid", records=0,
                reason="revision_invalid",
            )
        self._revision = revision
        items = raw.get("records")
        if not isinstance(items, list):
            return [], _ledger_integrity(
                valid=False, verified=False, status="invalid", records=0,
                revision=revision, reason="records_not_list",
            )
        records: list[QuarantineRecord] = []
        for item in items:
            if not isinstance(item, dict) or not item.get("provider"):
                continue
            try:
                sequence = int(item.get("sequence", 0))
            except (TypeError, ValueError):
                sequence = 0
            records.append(
                QuarantineRecord(
                    provider=str(item.get("provider", "")),
                    state=str(item.get("state", "")),
                    reason=str(item.get("reason", "")),
                    approved_by=str(item.get("approved_by", "")),
                    task_id=str(item.get("task_id", "")),
                    audit_event_id=str(item.get("audit_event_id", "")),
                    timestamp=str(item.get("timestamp", "")),
                    sequence=sequence,
                    prev_hash=str(item.get("prev_hash", "")),
                    record_hash=str(item.get("record_hash", "")),
                )
            )
        if not records:
            return [], _ledger_integrity(
                valid=True, verified=True, status="empty", records=0,
                revision=revision,
            )
        if not any(record.record_hash for record in records):
            return records, _ledger_integrity(
                valid=True, verified=False, status="legacy-unverified",
                records=len(records), revision=revision,
            )

        previous = GENESIS
        for index, record in enumerate(records):
            if record.sequence != index:
                return records, _ledger_integrity(
                    valid=False, verified=False, status="invalid",
                    records=len(records), revision=revision,
                    reason="sequence_mismatch", at_sequence=index,
                )
            if record.prev_hash != previous:
                return records, _ledger_integrity(
                    valid=False, verified=False, status="invalid",
                    records=len(records), revision=revision,
                    reason="previous_hash_mismatch", at_sequence=index,
                )
            expected = sha256_json(record.chain_payload())
            if record.record_hash != expected:
                return records, _ledger_integrity(
                    valid=False, verified=False, status="invalid",
                    records=len(records), revision=revision,
                    reason="record_hash_mismatch", at_sequence=index,
                )
            previous = record.record_hash

        stored = raw.get("integrity")
        if isinstance(stored, dict):
            if stored.get("algorithm") != ALGORITHM:
                return records, _ledger_integrity(
                    valid=False, verified=False, status="invalid",
                    records=len(records), revision=revision,
                    reason="algorithm_mismatch",
                )
            if stored.get("canonicalization") != CANONICALIZATION:
                return records, _ledger_integrity(
                    valid=False, verified=False, status="invalid",
                    records=len(records), revision=revision,
                    reason="canonicalization_mismatch",
                )
            if str(stored.get("chain_head", "")) != previous:
                return records, _ledger_integrity(
                    valid=False, verified=False, status="invalid",
                    records=len(records), revision=revision,
                    reason="chain_head_mismatch",
                )
            stored_revision = stored.get("revision")
            if stored_revision is not None:
                try:
                    stored_revision = int(stored_revision)
                except (TypeError, ValueError):
                    stored_revision = -1
                if stored_revision != revision:
                    return records, _ledger_integrity(
                        valid=False, verified=False, status="invalid",
                        records=len(records), revision=revision,
                        reason="revision_mismatch",
                    )

        return records, _ledger_integrity(
            valid=True, verified=True, status="verified",
            records=len(records), chain_head=previous, revision=revision,
        )

    def _seal(self) -> str:
        previous = GENESIS
        sealed: list[QuarantineRecord] = []
        for index, record in enumerate(self._records):
            body = record.chain_payload()
            body["sequence"] = index
            body["prev_hash"] = previous
            digest = sha256_json(body)
            sealed.append(
                replace(
                    record, sequence=index, prev_hash=previous,
                    record_hash=digest,
                )
            )
            previous = digest
        self._records = sealed
        return previous

    def _save_locked(self) -> Path:
        if not self._integrity.get("valid", False):
            reason = self._integrity.get("reason", "unknown")
            raise ValueError(f"quarantine ledger integrity invalid: {reason}")
        chain_head = self._seal()
        revision = self._revision + 1
        payload = {
            "schema": self.SCHEMA,
            "revision": revision,
            "records": [record.as_dict() for record in self._records],
            "integrity": {
                "algorithm": ALGORITHM,
                "canonicalization": CANONICALIZATION,
                "chain_head": chain_head,
                "record_count": len(self._records),
                "revision": revision,
            },
        }
        write_json_atomic(self.path, payload)
        self._revision = revision
        self._integrity = _ledger_integrity(
            valid=True, verified=True, status="verified",
            records=len(self._records), chain_head=chain_head,
            revision=revision,
        )
        self._fingerprint = self._file_fingerprint()
        return self.path

    def save(self) -> Path:
        with StateLock(self.path):
            expected = self._revision
            if self.path.exists():
                _, integrity = self._read_locked()
                if not integrity.get("valid", False):
                    reason = integrity.get("reason", "unknown")
                    raise ValueError(f"quarantine ledger integrity invalid: {reason}")
                if integrity.get("revision", 0) != expected:
                    raise RevisionConflict(
                        self.path, expected, integrity.get("revision", 0)
                    )
            self._save_locked()
        return self.path

    def refresh(self) -> "QuarantineLedger":
        with StateLock(self.path, shared=True):
            records, integrity = self._read_locked()
        self._records = records
        self._integrity = integrity
        return self

    def _refresh_if_changed(self) -> None:
        # Check and reload under the shared lock so a concurrent atomic replace
        # cannot slip between the fingerprint check and the in-memory read.
        with StateLock(self.path, shared=True):
            if self._file_fingerprint() == self._fingerprint:
                return
            records, integrity = self._read_locked()
        self._records = records
        self._integrity = integrity

    def integrity_report(self) -> dict[str, Any]:
        self._refresh_if_changed()
        return dict(self._integrity)

    def _append(self, *, provider: str, state: str, reason: str,
                approved_by: str, task_id: str, audit_event_id: str) -> QuarantineRecord:
        with StateLock(self.path):
            records, integrity = self._read_locked()
            if not integrity.get("valid", False):
                reason_text = integrity.get("reason", "unknown")
                raise ValueError(f"quarantine ledger integrity invalid: {reason_text}")
            self._records = records
            self._integrity = integrity
            self._records.append(QuarantineRecord(
                provider=provider,
                state=state,
                reason=reason,
                approved_by=approved_by,
                task_id=task_id,
                audit_event_id=audit_event_id,
                timestamp=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            ))
            self._save_locked()
            # _seal replaces the list with sealed records; return the stored one.
            return self._records[-1]

    def quarantine(self, provider: str, *, reason: str = "",
                   approved_by: str = "owner", task_id: str = "") -> QuarantineRecord:
        provider = (provider or "").strip()
        if not provider:
            raise ValueError("provider must not be empty")
        entry = AuditLog.action(
            "Guardrail",
            "provider_quarantine",
            f"provider={provider} reason={reason} approved_by={approved_by}",
            erfolg=False,
            task_id=task_id,
            data={"provider": provider, "approved_by": approved_by},
        )
        return self._append(
            provider=provider,
            state="quarantined",
            reason=reason[:250],
            approved_by=approved_by,
            task_id=task_id,
            audit_event_id=str(entry.get("event_id") or ""),
        )

    def release(self, provider: str, *, reason: str = "",
                approved_by: str = "owner", task_id: str = "") -> QuarantineRecord:
        provider = (provider or "").strip()
        if not provider:
            raise ValueError("provider must not be empty")
        entry = AuditLog.action(
            "Guardrail",
            "provider_quarantine_released",
            f"provider={provider} reason={reason} approved_by={approved_by}",
            erfolg=True,
            task_id=task_id,
            data={"provider": provider, "approved_by": approved_by},
        )
        return self._append(
            provider=provider,
            state="released",
            reason=reason[:250],
            approved_by=approved_by,
            task_id=task_id,
            audit_event_id=str(entry.get("event_id") or ""),
        )

    def entries(self, provider: str = "") -> list[dict]:
        self._refresh_if_changed()
        selected = [
            record for record in self._records
            if not provider or record.provider == provider
        ]
        return [record.as_dict() for record in selected]

    def status(self, provider: str) -> dict:
        self._refresh_if_changed()
        latest = next(
            (record for record in reversed(self._records) if record.provider == provider),
            None,
        )
        return {
            "provider": provider,
            "state": latest.state if latest else "nominal",
            "quarantined": bool(latest and latest.state == "quarantined"),
            "record": latest.as_dict() if latest else None,
            "integrity": self.integrity_report(),
        }

    def is_quarantined(self, provider: str) -> bool:
        return bool(self.status(provider)["quarantined"])


_guardrails: Optional[GuardrailController] = None

def get_guardrail_controller() -> GuardrailController:
    global _guardrails
    if _guardrails is None:
        _guardrails = GuardrailController()
    return _guardrails
