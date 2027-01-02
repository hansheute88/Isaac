from __future__ import annotations

"""Isaac – Procedure Memory
Erfolgreiche und fehlerhafte Task-Pfade als wiederverwendbare Verfahren speichern.
"""

import hashlib
import logging
import os
import re
from datetime import datetime
from typing import Any

from learning_policy import bounded_update

log = logging.getLogger("Isaac.ProcedureMemory")

MIN_SCORE_SUCCESS = 5.0
MAX_SCORE_FAILURE = 4.0

# Fehlerursachen-Gewichte für den Degraded-Faktor der Prozedurauswahl.
# Kleiner Wert = schwerwiegender/struktureller Fehler. Alte Einträge ohne
# Ursache fallen auf "unknown" (0.75) zurück.
FAILURE_CAUSE_WEIGHTS: dict[str, float] = {
    "timeout": 0.25,
    "permission": 0.50,
    "not_found": 0.35,
    "network": 0.40,
    "unknown": 0.75,
}

OWNER_KIND_TOOL_HINTS: dict[str, list[str]] = {
    "web_search": ["isaac.search_web", "search_web", "search", "internet_search"],
    "weather": ["isaac.search_web", "search_web"],
    "shopping_search": ["isaac.run_browser_action", "browser", "isaac.search_web"],
    "photos_search": ["isaac.run_browser_action", "browser"],
    "maps_navigate": ["isaac.run_browser_action", "browser"],
    "open_target": ["isaac.run_browser_action", "browser"],
    "email_search": ["isaac.run_browser_action", "browser"],
    "email_compose": ["isaac.run_browser_action", "browser"],
    "email_open": ["isaac.run_browser_action", "browser"],
    "calendar_open": ["isaac.run_browser_action", "browser"],
    "calendar_create": ["isaac.run_browser_action", "browser"],
    "media_play": ["isaac.run_browser_action", "browser"],
    "translate": ["isaac.run_browser_action", "browser"],
    "router_admin": ["isaac.run_browser_action", "browser"],
    "wlan_status": ["isaac.task_status"],
    "device_status": ["isaac.task_status"],
    "isaac_ops": ["isaac.task_status", "isaac.audit_recent"],
    "network_test": ["isaac.task_status"],
    "find_files": ["isaac.read_file", "isaac.write_file"],
    "file_list": ["isaac.read_file"],
    "file_operation": ["isaac.read_file", "isaac.write_file"],
    "file_write": ["isaac.write_file"],
    "shell": ["isaac.run_shell"],
    "git_command": ["isaac.run_shell"],
    "package_install": ["isaac.run_shell"],
    "security:metasploit": ["isaac.run_shell"],
    "security:aircrack": ["isaac.run_shell"],
    "security:nmap": ["isaac.run_shell"],
    "security:sync": ["isaac.run_shell"],
    "security:security_toolkit": ["isaac.run_shell"],
}

OWNER_KIND_CATEGORY_HINTS: dict[str, str] = {
    "web_search": "suche",
    "weather": "suche",
    "shopping_search": "suche",
    "photos_search": "suche",
    "maps_navigate": "suche",
    "open_target": "suche",
    "email_search": "suche",
    "email_compose": "suche",
    "email_open": "suche",
    "calendar_open": "suche",
    "calendar_create": "suche",
    "media_play": "suche",
    "translate": "suche",
    "router_admin": "suche",
    "find_files": "resource",
    "file_list": "resource",
    "file_operation": "resource",
    "file_write": "resource",
    "filesystem_cleanup": "resource",
    "shell": "code",
    "git_command": "code",
    "package_install": "code",
    "security:metasploit": "code",
    "security:aircrack": "code",
    "security:nmap": "code",
    "security:sync": "code",
    "security:security_toolkit": "code",
}


def _extract_keywords(text: str, limit: int = 6) -> list[str]:
    terms = [w.lower() for w in re.findall(r"\w+", text or "") if len(w) >= 4]
    seen: list[str] = []
    for term in terms:
        if term not in seen:
            seen.append(term)
    return seen[:limit]


def _failure_cause_from_status(code: Any) -> str:
    text = str(code or "").strip()
    if text in {"408", "504"}:
        return "timeout"
    if text in {"401", "403"}:
        return "permission"
    if text in {"404", "410"}:
        return "not_found"
    if text in {"429", "500", "502", "503"}:
        return "network"
    return "unknown"


def _normalize_failure_cause(value: Any) -> str:
    """Normalisiert Executor-/Task-Fehlerdaten auf die fünf Ursachen."""
    if isinstance(value, (int, float)):
        return _failure_cause_from_status(int(value))
    raw = str(value or "").strip().lower()
    if not raw:
        return "unknown"
    if raw in FAILURE_CAUSE_WEIGHTS:
        return raw
    if raw.isdigit():
        return _failure_cause_from_status(raw)
    if any(k in raw for k in (
        "timeout", "timed out", "time out", "deadline", "zeitüberschreitung",
    )):
        return "timeout"
    if any(k in raw for k in (
        "permission", "forbidden", "unauthorized", "privilege", "sudo",
        "berechtigung", "not allowed", "blocked_by", "blocked", "constitution",
        "verfassung", "protect_user", "401", "403",
    )):
        return "permission"
    if any(k in raw for k in (
        "not_found", "not found", "enoent", "nicht gefunden", "404", "missing",
    )):
        return "not_found"
    if any(k in raw for k in (
        "network", "connection", "connect", "dns", "unreachable", "socket",
        "offline", "refused", "resolve", "429", "500", "502", "503",
    )):
        return "network"
    return "unknown"


def _failure_cause(task: Any) -> str:
    """Liest die Fehlerursache aus dem Executor-Ergebnis (Task/DecisionTrace)."""
    if task is None:
        return "unknown"
    candidates: list[Any] = []
    if isinstance(task, dict):
        raw_values = [
            task.get("fehler"), task.get("error"), task.get("last_error"),
            task.get("blocked_by"), task.get("status_code"),
        ]
    else:
        raw_values = [
            getattr(task, "fehler", None), getattr(task, "error", None),
            getattr(task, "last_error", None), getattr(task, "blocked_by", None),
            getattr(task, "status_code", None),
        ]
    for value in raw_values:
        if isinstance(value, (list, tuple, set)):
            candidates.extend(value)
        elif value not in (None, ""):
            candidates.append(value)

    trace = task.get("decision_trace") if isinstance(task, dict) else getattr(task, "decision_trace", None)
    entries = getattr(trace, "entries", None)
    if entries is None and isinstance(trace, (list, tuple)):
        entries = trace
    for entry in entries or []:
        if isinstance(entry, dict):
            event = entry.get("event", "")
            data = entry.get("data") or {}
        else:
            event = getattr(entry, "event", "")
            data = getattr(entry, "data", {}) or {}
        if event in (
            "execution_succeeded", "execution_started", "selected_candidate",
            "procedure_memory_evaluated",
        ):
            continue
        if not isinstance(data, dict):
            continue
        for key in ("error", "fehler", "blocked_by", "status_code", "reason"):
            value = data.get(key)
            if isinstance(value, (list, tuple, set)):
                candidates.extend(value)
            elif value not in (None, ""):
                candidates.append(value)

    for value in candidates:
        cause = _normalize_failure_cause(value)
        if cause != "unknown":
            return cause
    return "unknown"


def procedure_failure_cause(proc: dict) -> str:
    """Liest last_failure_cause aus Metadaten oder Top-Level; Fallback unknown."""
    metadata = proc.get("metadata") if isinstance(proc, dict) else None
    if isinstance(metadata, str):
        try:
            import json

            metadata = json.loads(metadata)
        except (TypeError, ValueError):
            metadata = None
    if isinstance(metadata, dict) and metadata.get("last_failure_cause"):
        return _normalize_failure_cause(metadata.get("last_failure_cause"))
    if isinstance(proc, dict) and proc.get("last_failure_cause"):
        return _normalize_failure_cause(proc.get("last_failure_cause"))
    return "unknown"


# ── Adaptive Memory Selection (Phase 4, Abschnitt 19) ─────────────────────────
# Nur Faktoren, die im Bestand messbar sind und per Regressionstest belegt
# werden. Policy-Freshness bleibt ein hartes Gate VOR dieser Bewertung und ist
# nicht abschaltbar. ``DISABLED_ADAPTIVE_FACTORS`` dient ausschließlich der
# Ablationsmessung in Tests/Experiment, nie dem Produktionspfad.
ADAPTIVE_MIN_RELIABILITY = 0.45
PROCEDURE_HINT_TOP_K = 3
PROCEDURE_RECENCY_HALF_LIFE_DAYS = 90.0
DISABLED_ADAPTIVE_FACTORS: set[str] = set()


def adaptive_selection_enabled() -> bool:
    raw = str(os.environ.get("ISAAC_ADAPTIVE_SELECTION", "1")).strip().lower()
    return raw not in {"0", "false", "off", "no"}


def _clamp01(value: Any) -> float:
    try:
        return max(0.0, min(1.0, float(value)))
    except (TypeError, ValueError):
        return 0.0


def procedure_evidence_ratio(success_count: Any, failure_count: Any) -> float:
    """Laplace-geglättete Erfolgsquote: kleine Stichproben bleiben unsicher."""
    try:
        success = max(0.0, float(success_count or 0))
        failure = max(0.0, float(failure_count or 0))
    except (TypeError, ValueError):
        success, failure = 0.0, 0.0
    return (success + 1.0) / (success + failure + 2.0)


def procedure_recency_factor(ts: Any, *, now: datetime | None = None) -> float:
    """Milder Altersfaktor der letzten Evidenz; fehlender Stempel = neutral."""
    if "recency" in DISABLED_ADAPTIVE_FACTORS:
        return 1.0
    raw = str(ts or "").strip()
    if not raw:
        return 1.0
    parsed: datetime | None = None
    for fmt in (
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d",
    ):
        try:
            parsed = datetime.strptime(raw, fmt)
            break
        except ValueError:
            continue
    if parsed is None:
        return 1.0
    ref = now or datetime.now()
    age_days = max(0.0, (ref - parsed).total_seconds() / 86400.0)
    return 1.0 / (1.0 + age_days / PROCEDURE_RECENCY_HALF_LIFE_DAYS)


def procedure_relevance_overlap(
    keywords: Any, intent_hint: str, terms: list[str]
) -> float:
    """Bestehende Aufgabenrelevanz: Keyword-Treffer voll, Hinweis-Treffer halb."""
    if isinstance(keywords, str):
        try:
            import json

            keywords = json.loads(keywords)
        except (ValueError, TypeError):
            keywords = []
    kw_list = [str(k).lower() for k in (keywords or []) if str(k).strip()]
    hint = str(intent_hint or "").lower()
    overlap = 0.0
    for term in terms:
        if any(term in kw or kw in term for kw in kw_list):
            overlap += 1.0
        elif term in hint:
            overlap += 0.5
    if not terms:
        overlap = 0.5
    return overlap


def procedure_selection_factors(
    proc: dict,
    *,
    overlap: float | None = None,
    terms: list[str] | None = None,
    now: datetime | None = None,
) -> dict[str, float]:
    """Bewertet einen bereits policy-geprüften Prozedur-Kandidaten.

    Faktoren: Relevanz (Aufgabenbezug), Vertrauen (Reliabilität + gewichtete
    Evidenz), Unsicherheit (degraded), Aktualität (Alter der Evidenz).
    """
    disabled = DISABLED_ADAPTIVE_FACTORS
    if overlap is None:
        overlap = procedure_relevance_overlap(
            proc.get("keywords"), proc.get("intent_hint", ""), terms or []
        )
    reliability = _clamp01(proc.get("reliability"))
    evidence = procedure_evidence_ratio(
        proc.get("success_count"), proc.get("failure_count")
    )
    if "evidence" in disabled:
        evidence_component = reliability
    else:
        evidence_component = 0.7 * reliability + 0.3 * evidence
    trust = 1.0 if "trust" in disabled else _clamp01(evidence_component)
    failure_cause = procedure_failure_cause(proc)
    degraded_factor = 1.0
    if proc.get("degraded") and "uncertainty" not in disabled:
        degraded_factor = FAILURE_CAUSE_WEIGHTS.get(
            failure_cause, FAILURE_CAUSE_WEIGHTS["unknown"]
        )
    recency = procedure_recency_factor(proc.get("ts"), now=now)
    relevance = 0.5 if "relevance" in disabled else float(overlap)
    rank = relevance * trust * degraded_factor * recency
    return {
        "relevance": round(float(overlap), 4),
        "reliability": round(reliability, 4),
        "evidence": round(evidence, 4),
        "trust": round(trust, 4),
        "failure_cause": failure_cause,
        "degraded_factor": round(degraded_factor, 4),
        "recency": round(recency, 4),
        "rank": round(rank, 6),
    }


def _tool_names(task: Any) -> list[str]:
    names: list[str] = []
    for entry in getattr(task, "used_tools", None) or []:
        name = entry.get("name") if isinstance(entry, dict) else str(entry)
        if name and name not in names:
            names.append(name)
    return names


def build_signature(task: Any) -> str:
    typ = getattr(getattr(task, "typ", None), "value", str(getattr(task, "typ", "")))
    tools = ",".join(sorted(_tool_names(task))) or "-"
    keywords = "|".join(_extract_keywords(
        getattr(task, "beschreibung", "") or getattr(task, "prompt", ""), 4
    )) or "-"
    raw = f"{typ}::{tools}::{keywords}"
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def _trace_summary(task: Any) -> str:
    trace = getattr(task, "decision_trace", None)
    if not trace or not hasattr(trace, "to_list"):
        return ""
    parts: list[str] = []
    for phase in trace.to_list()[-4:]:
        name = phase.get("phase", "")
        detail = (phase.get("event") or phase.get("detail") or phase.get("reason") or "")[:60]
        parts.append(f"{name}:{detail}")
    return " → ".join(parts)[:300]


def _should_capture(task: Any) -> bool:
    if _tool_names(task):
        return True
    typ = getattr(getattr(task, "typ", None), "value", str(getattr(task, "typ", "")))
    if typ in ("search", "code", "analysis", "file", "plan"):
        return True
    classification = getattr(task, "classification", None)
    if classification:
        ic = getattr(classification, "interaction_class", None)
        ic_val = getattr(ic, "value", str(ic))
        if ic_val in ("EXPLICIT_SEARCH", "EXPLICIT_BROWSER", "EXPLICIT_TOOL"):
            return True
    return False


def _owner_kind_from_procedure(proc: dict) -> str:
    tools = proc.get("tools_used") or []
    for tool_name in tools:
        name = str(tool_name).strip().lower()
        if name.startswith("owner:"):
            return name.split(":", 1)[-1]
    metadata = proc.get("metadata") or {}
    if isinstance(metadata, dict):
        kind = str(metadata.get("owner_action_kind") or "").strip().lower()
        if kind:
            return kind
    if str(proc.get("task_type") or "").strip().lower() == "owner_action":
        hint = str(proc.get("intent_hint") or "").strip().lower()
        for kind in OWNER_KIND_TOOL_HINTS:
            if kind.replace("_", " ") in hint or kind in hint:
                return kind
    return ""


def _owner_hints_from_procedures(
    procedures: list[dict], diagnostics: dict | None = None
) -> tuple[dict[str, float], str]:
    """Tool-Boosts/Kategorie aus bereits policy-gefilterten Owner-Verfahren."""
    hints: dict[str, float] = {}
    category = ""
    used_procedures = 0
    for proc in procedures or []:
        if proc.get("degraded"):
            continue
        owner_kind = _owner_kind_from_procedure(proc)
        if not owner_kind:
            continue
        # Nur explizit tool-zuordenbare Owner-Kategorien dürfen wirken.
        if owner_kind not in OWNER_KIND_TOOL_HINTS:
            continue
        # Owner-Verfahren, die Tool-Auswahl beeinflussen, müssen policy-gebunden
        # sein; search_procedures hat sie bereits gefiltert. Doppelte Sicherung:
        if proc.get("policy_requirement") != "harmless_preference":
            stored = str(proc.get("policy_fingerprint") or "").strip()
            if not stored:
                continue

        rel = float(proc.get("reliability") or 0.0)
        adaptive = adaptive_selection_enabled()
        if adaptive:
            if "trust" not in DISABLED_ADAPTIVE_FACTORS and rel < ADAPTIVE_MIN_RELIABILITY:
                continue
            if proc.get("degraded") and "uncertainty" not in DISABLED_ADAPTIVE_FACTORS:
                if diagnostics is not None:
                    diagnostics["procedure_hints_degraded_suppressed"] = int(
                        diagnostics.get("procedure_hints_degraded_suppressed", 0) or 0
                    ) + 1
                continue
            factors = procedure_selection_factors(proc)
            boost = min(20.0, 14.0 * factors["trust"] * factors["recency"])
        else:
            if rel < 0.45:
                continue
            boost = min(20.0, rel * 14.0)
        injected_any = False
        for tool_name in OWNER_KIND_TOOL_HINTS.get(owner_kind, []):
            key = str(tool_name).strip().lower()
            if key:
                hints[key] = max(hints.get(key, 0.0), boost)
                injected_any = True
        cat = OWNER_KIND_CATEGORY_HINTS.get(owner_kind, "")
        if cat and not category:
            category = cat
        if injected_any:
            used_procedures += 1
    if diagnostics is not None:
        diagnostics["procedure_hints_owner_procedures_used"] = int(
            diagnostics.get("procedure_hints_owner_procedures_used", 0) or 0
        ) + used_procedures
        diagnostics["procedure_hints_owner_tools"] = len(hints)
        diagnostics["procedure_hints_category_from_owner"] = int(bool(category))
    return hints, category


def owner_procedure_hints_for_prompt(
    prompt: str,
    policy_fingerprint: str | None = None,
    diagnostics: dict | None = None,
) -> tuple[dict[str, float], str]:
    """Liefert Tool-Boosts nur aus Owner-Verfahren mit aktueller Policy-Bindung.

    Owner-Herkunft befreit nicht von der Freshness-Prüfung: Tool-beeinflussende
    Owner-Verfahren sind policy-gebunden und werden in search_procedures()
    gegen den aktuellen Fingerprint geprüft. Harmlose Präferenzen (ohne
    Tool-Zuordnung) erzeugen hier bewusst keinen Boost und keine Kategorie.
    """
    from memory import get_memory

    try:
        procedures = get_memory().search_procedures(
            prompt,
            limit=6,
            current_policy_fingerprint=policy_fingerprint,
            diagnostics=diagnostics,
        )
    except Exception:
        return {}, ""
    return _owner_hints_from_procedures(procedures, diagnostics)


def record_owner_action_outcome(
    *,
    kind: str,
    raw: str,
    ok: bool,
    failure_cause: str | None = None,
) -> dict | None:
    """Persistiert erfolgreiche Owner-Befehle als wiederverwendbare Verfahren."""
    action_kind = (kind or "").strip().lower()
    if not action_kind:
        return None

    from memory import get_memory

    mem = get_memory()
    signature = hashlib.sha256(f"owner::{action_kind}".encode()).hexdigest()[:16]
    keywords = _extract_keywords(raw, 4)
    existing = mem.get_procedure_by_signature(signature)
    old_rel = float(existing.get("reliability", 0.5)) if existing else 0.5
    success_count = int(existing.get("success_count", 0)) if existing else 0
    failure_count = int(existing.get("failure_count", 0)) if existing else 0
    degraded = bool(existing.get("degraded")) if existing else False

    cause = "unknown"
    if ok:
        delta = bounded_update(
            "procedure",
            1.0,
            evidence_strength=0.85,
            repetition=min(2.0, 1.0 + success_count * 0.1),
        )
        success_count += 1
        new_rel = min(1.0, old_rel + delta)
        if failure_count == 0:
            degraded = False
        reason = f"Erfolgreicher Owner-Befehl ({action_kind})"
        status = "done"
        score = 8.0
    else:
        delta = bounded_update(
            "procedure",
            -1.0,
            evidence_strength=0.6,
            repetition=min(2.0, 1.0 + failure_count * 0.15),
        )
        failure_count += 1
        new_rel = max(0.05, old_rel + delta)
        if failure_count > success_count:
            degraded = True
        cause = _normalize_failure_cause(failure_cause)
        reason = f"Fehlgeschlagener Owner-Befehl ({action_kind})"
        status = "failed"
        score = 3.0

    from memory import _normalize_policy_fingerprint

    current_fingerprint = _normalize_policy_fingerprint(
        mem._current_policy_fingerprint()
    )
    owner_metadata: dict[str, Any] = {
        "owner_action_kind": action_kind,
        "policy_binding_status": "bound" if current_fingerprint else "unbound",
    }
    if not ok:
        owner_metadata["last_failure_cause"] = cause
    if current_fingerprint:
        owner_metadata["policy_fingerprint"] = current_fingerprint

    proc_id = mem.upsert_procedure(
        signature=signature,
        task_type="owner_action",
        intent_hint=(raw or "")[:120],
        keywords=keywords,
        tools_used=[f"owner:{action_kind}"],
        trace_summary=f"owner_action:{action_kind}",
        reliability=new_rel,
        success_count=success_count,
        failure_count=failure_count,
        last_task_id=f"owner:{action_kind}",
        last_score=score,
        last_status=status,
        degraded=degraded,
        metadata=owner_metadata,
    )

    try:
        mem.log_development_event(
            event_type="procedure_update",
            target_kind="procedure",
            target_key=signature,
            delta=round(new_rel - old_rel, 4),
            confidence_before=old_rel,
            confidence_after=new_rel,
            evidence_refs=[f"owner:{action_kind}"],
            reason=reason,
            requires_review=degraded and failure_count >= 2,
            metadata={"owner_action_kind": action_kind, "degraded": degraded},
        )
    except Exception as exc:
        log.debug("Owner procedure development-log: %s", exc)

    return {
        "id": proc_id,
        "signature": signature,
        "reliability": new_rel,
        "degraded": degraded,
        "success_count": success_count,
        "failure_count": failure_count,
        **({"last_failure_cause": cause} if not ok else {}),
    }


def record_task_outcome(task: Any) -> dict | None:
    """Persistiert oder aktualisiert ein Verfahren aus einem abgeschlossenen Task."""
    if not _should_capture(task):
        return None

    from memory import get_memory

    mem = get_memory()
    signature = build_signature(task)
    keywords = _extract_keywords(getattr(task, "beschreibung", "") or getattr(task, "prompt", ""))
    tools = _tool_names(task)
    trace_summary = _trace_summary(task)
    typ = getattr(getattr(task, "typ", None), "value", str(getattr(task, "typ", "")))
    score = float(task.score.total) if getattr(task, "score", None) else 0.0
    status = getattr(getattr(task, "status", None), "value", str(getattr(task, "status", "")))
    task_id = getattr(task, "id", "")

    intent_hint = ""
    classification = getattr(task, "classification", None)
    if classification:
        intent_hint = (getattr(classification, "normalized_text", "") or "")[:80]

    # Bind reusable procedures only when EVERY selected_candidate entry carries
    # the same valid policy fingerprint. Mixed, missing or invalid selection
    # metadata fails closed (no fingerprint is stored, no old one is kept).
    from memory import _normalize_policy_fingerprint

    policy_fingerprint = ""
    selected_fingerprints: list[str] = []
    selected_candidates = 0
    unbound_selection = False
    decision_trace = getattr(task, "decision_trace", None)
    trace_entries = getattr(decision_trace, "entries", None)
    if trace_entries is None and isinstance(decision_trace, (list, tuple)):
        trace_entries = decision_trace
    for trace_entry in trace_entries or []:
        if isinstance(trace_entry, dict):
            event = trace_entry.get("event", "")
            trace_data = trace_entry.get("data") or {}
        else:
            event = getattr(trace_entry, "event", "")
            trace_data = getattr(trace_entry, "data", {}) or {}
        if event != "selected_candidate":
            continue
        selected_candidates += 1
        if not isinstance(trace_data, dict):
            unbound_selection = True
            continue
        trace_metadata = trace_data.get("metadata")
        if not isinstance(trace_metadata, dict):
            unbound_selection = True
            continue
        fingerprint = _normalize_policy_fingerprint(
            trace_metadata.get("policy_fingerprint")
        )
        if fingerprint:
            selected_fingerprints.append(fingerprint)
        else:
            unbound_selection = True

    distinct_fingerprints = set(selected_fingerprints)
    if (
        selected_candidates > 0
        and not unbound_selection
        and len(distinct_fingerprints) == 1
    ):
        policy_fingerprint = next(iter(distinct_fingerprints))
        policy_binding_status = "bound"
    elif len(distinct_fingerprints) > 1:
        policy_binding_status = "mixed"
    else:
        policy_binding_status = "unbound"

    existing = mem.get_procedure_by_signature(signature)
    old_rel = float(existing.get("reliability", 0.5)) if existing else 0.5
    success_count = int(existing.get("success_count", 0)) if existing else 0
    failure_count = int(existing.get("failure_count", 0)) if existing else 0
    degraded = bool(existing.get("degraded")) if existing else False
    last_failure_cause = ""

    if status == "done" and score >= MIN_SCORE_SUCCESS:
        delta = bounded_update(
            "procedure", 1.0,
            evidence_strength=min(1.0, score / 10.0),
            repetition=min(2.0, 1.0 + success_count * 0.15),
        )
        success_count += 1
        new_rel = min(1.0, old_rel + delta)
        if failure_count == 0:
            degraded = False
        reason = f"Erfolgreicher Task-Pfad (score={score:.1f})"
    elif status == "failed" or score <= MAX_SCORE_FAILURE:
        delta = bounded_update(
            "procedure", -1.0,
            evidence_strength=0.7 if status == "failed" else min(1.0, (MAX_SCORE_FAILURE - score + 1) / 5.0),
            repetition=min(2.0, 1.0 + failure_count * 0.2),
        )
        failure_count += 1
        new_rel = max(0.05, old_rel + delta)
        if failure_count > success_count or status == "failed":
            degraded = True
        last_failure_cause = _failure_cause(task)
        reason = (
            f"Fehlerhafter Task-Pfad (status={status}, score={score:.1f}, "
            f"cause={last_failure_cause})"
        )
    else:
        return None

    proc_id = mem.upsert_procedure(
        signature=signature,
        task_type=typ,
        intent_hint=intent_hint,
        keywords=keywords,
        tools_used=tools,
        trace_summary=trace_summary,
        reliability=new_rel,
        success_count=success_count,
        failure_count=failure_count,
        last_task_id=task_id,
        last_score=score,
        last_status=status,
        degraded=degraded,
        metadata={
            "tools": tools,
            "task_type": typ,
            "degraded": degraded,
            "policy_binding_status": policy_binding_status,
            "selected_candidate_count": selected_candidates,
            "selected_fingerprint_count": len(distinct_fingerprints),
            "missing_selection_fingerprint": bool(unbound_selection),
            **({"last_failure_cause": last_failure_cause} if last_failure_cause else {}),
            **({"policy_fingerprint": policy_fingerprint} if policy_fingerprint else {}),
        },
    )

    try:
        mem.log_development_event(
            event_type="procedure_update",
            target_kind="procedure",
            target_key=signature,
            delta=round(new_rel - old_rel, 4),
            confidence_before=old_rel,
            confidence_after=new_rel,
            evidence_refs=[task_id] if task_id else [],
            reason=reason,
            requires_review=degraded and failure_count >= 2,
            metadata={
                "tools": tools,
                "task_type": typ,
                "degraded": degraded,
                "policy_binding_status": policy_binding_status,
                "selected_candidate_count": selected_candidates,
                "selected_fingerprint_count": len(distinct_fingerprints),
                "missing_selection_fingerprint": bool(unbound_selection),
                **({"last_failure_cause": last_failure_cause} if last_failure_cause else {}),
                **({"policy_fingerprint": policy_fingerprint} if policy_fingerprint else {}),
            },
        )
    except Exception as e:
        log.debug(f"Procedure development-log: {e}")

    log.info(
        f"Procedure {signature[:8]}… rel={new_rel:.2f} "
        f"(+{success_count}/-{failure_count}, degraded={degraded})"
    )
    return {
        "id": proc_id,
        "signature": signature,
        "reliability": new_rel,
        "degraded": degraded,
        "success_count": success_count,
        "failure_count": failure_count,
        **({"last_failure_cause": last_failure_cause} if last_failure_cause else {}),
    }