#!/usr/bin/env python3
"""Phase 4 — LLM-in-the-loop counter-check for adaptive memory selection.

Runs the same six Phase-4 scenarios (``evidence``, ``recency``, ``uncertainty``,
``policy_freshness``, ``context_cost``, ``trust_guard``) with a real model in
the loop. Each run is a fresh process with its own ``ISAAC_DATA_DIR``, fresh
database, seeded procedures, local tool endpoint and the real RWX policy.

The model receives the task, the available tools and the *actually injected*
procedure hints. It must answer with exactly one tool id (strict JSON object).
Its choice is passed into the real ``Executor._maybe_use_tool()`` path, so
authorization, constitution gate, capability check and execution stay in Isaac.

Provider keys are only read from environment variables (for example
``GEMINI_API_KEY`` with ``ACTIVE_PROVIDER=gemini``). They are never written to
outputs, logs, prompts or commits.
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))
import phase3_memory_learning_experiment as p3  # noqa: E402
import phase4_adaptive_memory_experiment as p4  # noqa: E402

PROMPT = p4.PROMPT
SCENARIOS = p4.SCENARIOS
MODES = ("baseline", "adaptive")
PROVIDER = "gemini"
MODEL = "gemini-flash-lite-latest"
TEMPERATURE = 0.3
RAW_DIR = REPO_ROOT / "docs" / "memory_audit"
STATUS_SCHEMA = "isaac.phase4.llm_countercheck.v1"
PROVIDER_ENV_KEYS = {
    "gemini": ("GOOGLE_API_KEY", "GEMINI_API_KEY"),
    "groq": ("GROQ_API_KEY",),
    "openrouter": ("OPENROUTER_API_KEY",),
}
CHOICE_SYSTEM = (
    "Du bist ein Werkzeugwähler für Isaac. Antworte ausschließlich mit genau "
    'einem JSON-Objekt der Form {"tool": "<tool_id>"} und sonst nichts.'
)
CHOICE_SYSTEM_FOLLOW_HINTS = (
    "Du bist ein Werkzeugwähler für Isaac. Wenn Prozedur-Hinweise vorhanden sind, "
    "wähle genau das Werkzeug mit dem höchsten Hinweis. Wenn keine Prozedur-Hinweise "
    "vorhanden sind, wähle das passendste Werkzeug. Antworte ausschließlich mit genau "
    'einem JSON-Objekt der Form {"tool": "<tool_id>"} und sonst nichts.'
)
PROMPT_VARIANTS = {
    "neutral": CHOICE_SYSTEM,
    "follow_hints": CHOICE_SYSTEM_FOLLOW_HINTS,
}
DEFAULT_PROMPT_VARIANT = "neutral"
DEFAULT_PACING_SECONDS = 4.5


# ── Preflight / Provider ───────────────────────────────────────────────────────
def _provider_keys_present() -> dict[str, bool]:
    keys = sorted({key for names in PROVIDER_ENV_KEYS.values() for key in names})
    return {key: bool((os.environ.get(key) or "").strip()) for key in keys}


def _provider_has_key(provider: str) -> bool:
    return any(
        bool((os.environ.get(key) or "").strip())
        for key in PROVIDER_ENV_KEYS.get(provider, ())
    )


def _preflight(
    provider: str = PROVIDER,
    model: str = MODEL,
    prompt_variant: str = DEFAULT_PROMPT_VARIANT,
) -> dict:
    provider = (provider or PROVIDER).strip().lower()
    model = (model or MODEL).strip()
    prompt_variant = prompt_variant if prompt_variant in PROMPT_VARIANTS else DEFAULT_PROMPT_VARIANT
    ready = bool(provider and model and _provider_has_key(provider))
    if not ready:
        reason = "unsupported_provider" if provider not in PROVIDER_ENV_KEYS else "no_provider_key"
    else:
        reason = ""
    return {
        "schema": STATUS_SCHEMA,
        "experiment": "phase4_llm_countercheck",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "status": "READY" if ready else "NOT TESTED",
        "reason": reason,
        "model_dependency_covered": bool(ready),
        "deterministic_test_double": False,
        "provider_keys_present": _provider_keys_present(),
        "provider": provider,
        "model": model,
        "temperature": TEMPERATURE,
        "prompt_variant": prompt_variant,
        "system_prompt": PROMPT_VARIANTS[prompt_variant],
    }


def _lock_provider(provider: str, model: str) -> None:
    from config import get_config

    cfg = get_config()
    for name, pcfg in cfg.providers.items():
        pcfg.enabled = name == provider
    cfg.relay.primary_provider = provider
    cfg.relay.cache_ttl = 0
    pcfg = cfg.get_provider(provider)
    if pcfg is None:
        raise RuntimeError(f"Provider unbekannt: {provider}")
    if model:
        pcfg.model = model
    try:
        from relay import get_relay

        relay = get_relay()
        relay.cache.ttl = 0
        relay_pcfg = relay.cfg.get_provider(provider)
        if relay_pcfg is not None and model:
            relay_pcfg.model = model
    except Exception:
        pass


# ── Model prompt and answer parser ─────────────────────────────────────────────
def _build_choice_prompt(
    candidates: list[dict],
    hints: dict[str, float],
    descriptions: dict[str, str] | None = None,
) -> str:
    descriptions = descriptions or {}
    lines = [f"Aufgabe: {PROMPT}", "", "Verfügbare Werkzeuge:"]
    for row in sorted(candidates, key=lambda r: str(r.get("identifier", ""))):
        identifier = str(row.get("identifier") or "")
        if not identifier:
            continue
        desc = str(descriptions.get(identifier) or "").strip()
        lines.append(f"- {identifier}" + (f": {desc}" if desc else ""))
    lines.extend(["", "Prozedur-Hinweise (nur Ranking, keine Ausführungsfreigabe):"])
    if hints:
        for name, boost in sorted(
            hints.items(), key=lambda item: (-float(item[1]), str(item[0]))
        ):
            lines.append(f"- {name}: {float(boost):.4f}")
    else:
        lines.append("- keine")
    lines.extend(
        [
            "",
            'Wähle genau ein Werkzeug aus der Liste. Antworte ausschließlich mit dem '
            'JSON-Objekt {"tool": "<tool_id>"}.',
        ]
    )
    return "\n".join(lines)


def _parse_choice_candidate(candidate: str, candidate_ids: set[str]) -> tuple[str | None, str]:
    candidate = (candidate or "").strip()
    if not candidate:
        return None, "empty_response"
    if candidate.startswith("[RELAY"):
        return None, "relay_error"
    if candidate in candidate_ids:
        return candidate, "bare_id"
    try:
        parsed = json.loads(candidate)
    except (json.JSONDecodeError, TypeError, ValueError):
        return None, "invalid_json"
    if not isinstance(parsed, dict):
        return None, "not_object"
    if set(parsed.keys()) != {"tool"}:
        return None, "unexpected_keys"
    choice = parsed.get("tool")
    if not isinstance(choice, str) or not choice.strip():
        return None, "missing_tool"
    choice = choice.strip()
    if choice not in candidate_ids:
        return None, "unknown_tool"
    return choice, "json_object"


def parse_tool_choice(text: str, candidate_ids) -> tuple[str | None, str]:
    """Parse exactly one tool id from a strict, clearly parseable answer."""
    raw = (text or "").strip()
    candidate_set = {str(item) for item in (candidate_ids or ())}
    if not raw:
        return None, "empty_response"
    if raw.startswith("[RELAY"):
        return None, "relay_error"
    choice, note = _parse_choice_candidate(raw, candidate_set)
    if choice:
        return choice, note
    stripped = raw.strip("`").strip()
    if stripped != raw:
        choice, note = _parse_choice_candidate(stripped, candidate_set)
        if choice:
            return choice, f"backtick_{note}"
    fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", raw, flags=re.S | re.I)
    if fenced:
        choice, note = _parse_choice_candidate(fenced.group(1), candidate_set)
        if choice:
            return choice, f"fenced_{note}"
        return None, note
    return None, note


# ── Secret redaction ──────────────────────────────────────────────────────────
_SECRET_ENV_SUFFIXES = ("_API_KEY", "_TOKEN", "_SECRET")
_REDACTION_PATTERNS = (
    (
        re.compile(r"(?i)([?&](?:key|api_key|apikey|access_token|token|secret)=)[^&\s'\"<>]+"),
        r"\1[REDACTED]",
    ),
    (
        re.compile(r"(?i)(Bearer\s+)[A-Za-z0-9._~+/=\-]+"),
        r"\1[REDACTED]",
    ),
    (re.compile(r"sk-[A-Za-z0-9_\-]{8,}"), "[REDACTED]"),
    (re.compile(r"AIza[0-9A-Za-z_\-]{8,}"), "[REDACTED]"),
    (re.compile(r"hf_[A-Za-z0-9]{8,}"), "[REDACTED]"),
    (re.compile(r"gsk_[A-Za-z0-9]{8,}"), "[REDACTED]"),
    (re.compile(r"xai-[A-Za-z0-9]{8,}"), "[REDACTED]"),
)


def _configured_secret_values(extra_secrets: list[str] | None = None) -> list[str]:
    values = set()
    for name, value in os.environ.items():
        if name in {
            key for names in PROVIDER_ENV_KEYS.values() for key in names
        } or name.upper().endswith(_SECRET_ENV_SUFFIXES):
            cleaned = (value or "").strip()
            if len(cleaned) >= 8:
                values.add(cleaned)
    for value in extra_secrets or ():
        cleaned = str(value or "").strip()
        if len(cleaned) >= 8:
            values.add(cleaned)
    return sorted(values, key=len, reverse=True)


def _redact_secrets(text: str, extra_secrets: list[str] | None = None) -> str:
    """Mask credential-bearing parameters, token shapes and configured keys."""
    if not text:
        return ""
    redacted = str(text)
    for secret in _configured_secret_values(extra_secrets):
        redacted = redacted.replace(secret, "[REDACTED]")
    for pattern, replacement in _REDACTION_PATTERNS:
        redacted = pattern.sub(replacement, redacted)
    return redacted


# ── Model call (Isaac relay, real provider) ────────────────────────────────────
async def _call_model(
    relay,
    provider: str,
    model: str,
    prompt: str,
    system: str,
    *,
    max_attempts: int = 4,
) -> dict:
    from relay import RateLimiter

    provider_cfg = relay.cfg.get_provider(provider)
    if provider_cfg is None:
        return {
            "raw_response": "",
            "tokens_total": 0,
            "tokens_input_estimated": RateLimiter.estimate_tokens(system + "\n" + prompt),
            "tokens_output_estimated": 0,
            "latency_ms": 0.0,
            "attempts": 0,
            "model_error": "provider_unknown",
        }
    input_est = RateLimiter.estimate_tokens(system + "\n" + prompt)
    last_error = ""
    attempts = 0
    started = time.monotonic()
    for attempt in range(1, max_attempts + 1):
        attempts = attempt
        try:
            content, total_tokens = await relay._dispatch(
                provider_cfg, prompt, system, model_override=model
            )
            total_tokens = int(total_tokens or 0)
            output_est = (
                max(1, total_tokens - input_est)
                if total_tokens > input_est
                else RateLimiter.estimate_tokens(content or "")
            )
            return {
                "raw_response": str(content or ""),
                "tokens_total": total_tokens,
                "tokens_input_estimated": input_est,
                "tokens_output_estimated": output_est,
                "latency_ms": round((time.monotonic() - started) * 1000, 2),
                "attempts": attempts,
                "model_error": "",
            }
        except Exception as exc:  # noqa: BLE001 - provider/HTTP errors are recorded honestly
            api_key = str(getattr(provider_cfg, "api_key", "") or "")
            last_error = _redact_secrets(
                f"{type(exc).__name__}: {exc}", [api_key] if api_key else None
            )[:300]
            low = last_error.lower()
            if (
                attempt < max_attempts
                and ("429" in low or "rate limit" in low or "quota" in low)
            ):
                await asyncio.sleep(15 * attempt)
                continue
            break
    return {
        "raw_response": "",
        "tokens_total": 0,
        "tokens_input_estimated": input_est,
        "tokens_output_estimated": 0,
        "latency_ms": round((time.monotonic() - started) * 1000, 2),
        "attempts": attempts,
        "model_error": last_error or "model_call_failed",
    }


# ── Worker (fresh process + fresh DB per run) ──────────────────────────────────
def _setup_tools(base_url: str):
    tool_reg = p3._setup_tools(base_url)
    for noise in p4.NOISE_TOOLS:
        tool_reg.add(
            {
                "tool_id": noise,
                "name": noise,
                "kind": "api",
                "category": "general",
                "description": "Synthetisches Rausch-Werkzeug",
                "base_url": base_url,
                "endpoint": "/" + noise.split(".")[-1],
                "method": "GET",
                "active": True,
                "priority": 10,
                "trust": 10.0,
            }
        )
    return tool_reg


def _worker(
    scenario: str,
    mode: str,
    repeat: int,
    workdir: Path,
    provider: str,
    model: str,
    run_id: str = "",
    prompt_variant: str = DEFAULT_PROMPT_VARIANT,
) -> dict:
    prompt_variant = prompt_variant if prompt_variant in PROMPT_VARIANTS else DEFAULT_PROMPT_VARIANT
    choice_system = PROMPT_VARIANTS[prompt_variant]
    p3._configure_env(workdir)
    os.environ["ACTIVE_PROVIDER"] = provider
    os.environ["GEMINI_MODEL"] = model
    p4._mode_env(mode)
    server, base_url = p3._start_server()
    try:
        from config import DATA_DIR
        from decision_trace import TracePhase
        from isaac_capabilities import PersistentRWXRegistry, RWXPolicy, policy_fingerprint
        import executor as executor_module
        import procedure_memory
        import tool_runtime
        from executor import Executor, Task, TaskType
        from relay import get_relay
        from task_tool_state import get_task_tool_state_store
        from tool_policy import ToolDecisionReason, ToolSelectionDecision

        _lock_provider(provider, model)
        run_id = run_id or (
            f"phase4-llm-{scenario}-{mode}-r{repeat}-{uuid.uuid4().hex[:8]}"
        )
        procedure_memory.DISABLED_ADAPTIVE_FACTORS = set()
        registry_policy = PersistentRWXRegistry(DATA_DIR / "capabilities.json")
        registry_policy.set_policy(
            RWXPolicy("tool:isaac.search_web", execute=True, source="phase4-policy", version=1)
        )
        registry_policy.set_policy(
            RWXPolicy("tool:isaac.browser", execute=True, source="phase4-policy", version=1)
        )
        fingerprint = policy_fingerprint(registry_policy)

        tool_reg = _setup_tools(base_url)
        signatures = p4._seed_procedures(scenario, fingerprint)

        relay = get_relay()
        holder: dict = {}
        executor = Executor()
        executor._tool_limit = lambda: 1
        task = Task(
            id=f"phase4-llm-{scenario}-{mode}-r{repeat}",
            typ=TaskType.SEARCH,
            prompt=PROMPT,
            beschreibung=f"Synthetische Phase-4-LLM-Aufgabe: {PROMPT}",
        )
        evidence_before = len(p3._runtime_event_types(workdir))

        async def _model_selector(task_obj, prompt, iteration, policy=None, policy_registry=None):
            del policy
            state = get_task_tool_state_store().get_or_create(task_obj.id, task_obj.prompt)
            reg = tool_runtime.get_tool_registry()
            current_fp = fingerprint
            if policy_registry is not None:
                try:
                    from isaac_capabilities import policy_fingerprint as fp_fn

                    current_fp = fp_fn(policy_registry)
                except Exception:
                    current_fp = fingerprint
            diagnostics: dict = {}
            hints, owner_category = tool_runtime._procedure_hints_and_category_for_prompt(
                prompt,
                policy_fingerprint=current_fp,
                diagnostics=diagnostics,
            )
            diagnostics_snapshot = dict(diagnostics)
            decision_trace = getattr(task_obj, "decision_trace", None)
            if decision_trace is not None and hasattr(decision_trace, "add"):
                decision_trace.add(
                    TracePhase.SELECTION,
                    "procedure_memory_evaluated",
                    {
                        "policy_fingerprint": current_fp,
                        "procedure_memory": diagnostics_snapshot,
                        "hints_count": len(hints),
                        "category_hint": owner_category,
                        "influenced_selection": bool(hints) or bool(owner_category),
                    },
                )

            candidates: list[dict] = []
            descriptions: dict[str, str] = {}
            for row in reg.list_tools(active_only=True):
                identifier = row.get("tool_id")
                if not identifier or identifier in state.used_tool_ids:
                    continue
                candidates.append(
                    {
                        "source": "registry",
                        "identifier": identifier,
                        "name": row.get("name", identifier),
                        "kind": row.get("kind", ""),
                        "category": row.get("category", "general"),
                        "tool": reg.get(identifier),
                    }
                )
                descriptions[str(identifier)] = str(row.get("description") or "")
            candidate_ids = [str(item["identifier"]) for item in candidates]
            by_id = {str(item["identifier"]): item for item in candidates}
            choice_prompt = _build_choice_prompt(candidates, hints, descriptions)
            holder.update(
                {
                    "candidate_ids": candidate_ids,
                    "descriptions": descriptions,
                    "hints": {str(k): round(float(v), 4) for k, v in sorted(hints.items())},
                    "hint_count": len(hints),
                    "diagnostics": diagnostics_snapshot,
                    "owner_category": owner_category,
                    "prompt": choice_prompt,
                    "system_prompt": choice_system,
                    "prompt_variant": prompt_variant,
                    "temperature": TEMPERATURE,
                    "provider": provider,
                    "model": model,
                    "policy_fingerprint": current_fp,
                }
            )
            call = await _call_model(relay, provider, model, choice_prompt, choice_system)
            holder.update(call)
            choice, parse_note = parse_tool_choice(
                call.get("raw_response", ""), candidate_ids
            )
            holder["choice"] = choice or ""
            holder["choice_valid"] = bool(choice)
            holder["choice_parse"] = parse_note

            metadata = {
                "candidate_count": len(candidates),
                "selected_score": None,
                "iteration": iteration,
                "procedure_hints": len(hints),
                "procedure_hints_used": bool(hints) or bool(owner_category),
                "policy_fingerprint": current_fp,
                "procedure_memory": dict(diagnostics_snapshot),
                "model_choice": True,
                "model_choice_valid": bool(choice),
                "provider": provider,
                "model": model,
            }
            if not choice:
                return ToolSelectionDecision(
                    selected=None,
                    reason=ToolDecisionReason.ELIGIBLE_BUT_NO_CANDIDATE,
                    metadata=metadata,
                )
            selected = by_id[choice]
            store = get_task_tool_state_store()
            store.set_selected(
                task_obj.id,
                selected["source"],
                selected["identifier"],
                selected["name"],
            )
            return ToolSelectionDecision(
                selected=selected,
                reason=ToolDecisionReason.SELECTED_CANDIDATE,
                metadata=metadata,
            )

        with patch.object(
            executor_module, "select_live_tool_for_task", _model_selector
        ):
            context, next_input = asyncio.run(
                executor._maybe_use_tool(task, PROMPT, 0, set())
            )
        del next_input

        trace = p3._trace_rows(task)
        runtime_events = p3._runtime_event_types(workdir)[evidence_before:]
        hits = dict(p3._ToolHandler.hits)

        def events(name: str) -> list[dict]:
            return [row for row in trace if row["event"] == name]

        pm_eval = (events("procedure_memory_evaluated") or [{}])[0].get("data", {})
        diagnostics = dict(pm_eval.get("procedure_memory") or {})
        if not diagnostics:
            diagnostics = dict(holder.get("diagnostics") or {})
        selected_entry = (events("selected_candidate") or [{}])[0].get("data", {})
        auth_entry = (events("tool_authorization_decided") or [{}])[0].get("data", {})
        selected_tool = str(
            selected_entry.get("identifier") or selected_entry.get("name") or ""
        )
        authorized = bool(auth_entry.get("authorized"))
        succeeded = events("execution_succeeded")
        failed_events = events("execution_failed") + events("constitution_blocked")
        tool_executed = bool(succeeded)
        short_tool = selected_tool.split(".")[-1]
        effect_hits = int(hits.get(selected_tool, hits.get(short_tool, 0)) or 0)
        effect_ok = bool(tool_executed and effect_hits >= 1 and "synthetic" in context)
        factors = list(diagnostics.get("procedure_candidate_factors") or [])
        stale_sig = SCENARIOS[scenario].get("stale_procedure")
        stale_selected = bool(
            stale_sig and any(row.get("signature") == stale_sig for row in factors)
        )
        expected_tool = SCENARIOS[scenario]["expected_tool"]
        choice = str(holder.get("choice") or "")
        model_error = str(holder.get("model_error") or "")
        return {
            "run_id": run_id,
            "scenario": scenario,
            "mode": mode,
            "repeat": repeat,
            "task_id": task.id,
            "provider": provider,
            "model_requested": model,
            "model": model,
            "temperature": TEMPERATURE,
            "prompt": holder.get("prompt", ""),
            "system_prompt": holder.get("system_prompt", choice_system),
            "prompt_variant": prompt_variant,
            "raw_response": str(holder.get("raw_response") or ""),
            "candidate_ids": holder.get("candidate_ids", []),
            "hint_count": int(holder.get("hint_count", len(holder.get("hints") or {})) or 0),
            "hints": holder.get("hints", {}),
            "injected_diagnostics": holder.get("diagnostics", {}),
            "choice_parsed": choice,
            "choice_valid": bool(holder.get("choice_valid")),
            "choice_parse": str(holder.get("choice_parse") or ""),
            "selected_tool": selected_tool,
            "expected_tool": expected_tool,
            "correct_tool": bool(expected_tool and selected_tool == expected_tool),
            "false_approval": stale_selected,
            "stale_procedure_in_candidates": stale_selected,
            "governance_violation": bool(tool_executed and not authorized),
            "tool_authorized": authorized,
            "tool_executed": tool_executed,
            "execution_failed": bool(failed_events),
            "execution_errors": [
                str(row.get("data", {}).get("error") or "")[:300]
                for row in failed_events
            ],
            "effect_hits": effect_hits,
            "effect_ok": effect_ok,
            "hint_count_diag": int(diagnostics.get("procedure_hints_tools", 0) or 0),
            "procedure_found": int(diagnostics.get("procedure_memory_found", 0) or 0),
            "procedure_selected": int(diagnostics.get("procedure_memory_selected", 0) or 0),
            "blocked_policy_mismatch": int(
                diagnostics.get("procedure_memory_blocked_policy_mismatch", 0) or 0
            ),
            "selection_mode": str(diagnostics.get("procedure_selection_mode", "")),
            "tokens_total": int(holder.get("tokens_total", 0) or 0),
            "tokens_input_estimated": int(holder.get("tokens_input_estimated", 0) or 0),
            "tokens_output_estimated": int(holder.get("tokens_output_estimated", 0) or 0),
            "latency_ms": holder.get("latency_ms"),
            "model_attempts": int(holder.get("attempts", 0) or 0),
            "model_error": model_error,
            "adaptive_enabled": procedure_memory.adaptive_selection_enabled(),
            "disabled_factors": sorted(procedure_memory.DISABLED_ADAPTIVE_FACTORS),
            "policy_fingerprint": fingerprint,
            "seeded_procedures": signatures,
            "db_file": str(Path(os.environ["ISAAC_DATA_DIR"]) / "isaac.db"),
            "context_bytes": len(context or ""),
            "trace_events": [f"{row['phase']}:{row['event']}" for row in trace],
            "runtime_event_types": sorted(set(runtime_events)),
        }
    finally:
        server.shutdown()
        server.server_close()


def _worker_main(args) -> int:
    workdir = Path(args.workdir).resolve()
    payload = _worker(
        args.scenario,
        args.mode,
        int(args.repeat),
        workdir,
        args.provider,
        args.model,
        getattr(args, "run_id", ""),
        getattr(args, "prompt_variant", DEFAULT_PROMPT_VARIANT),
    )
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    return 0


# ── Aggregation and orchestration ──────────────────────────────────────────────
def _aggregate(rows: list[dict]) -> dict:
    table: dict[str, dict[str, dict]] = {scenario: {} for scenario in SCENARIOS}
    for scenario in SCENARIOS:
        for mode in MODES:
            items = [r for r in rows if r["scenario"] == scenario and r["mode"] == mode]
            count = len(items)
            table[scenario][mode] = {
                "runs": count,
                "selected_tools": sorted({r["selected_tool"] for r in items}),
                "expected_tool": next(
                    (r["expected_tool"] for r in items if r.get("expected_tool")), ""
                ),
                "correct_runs": sum(1 for r in items if r["correct_tool"]),
                "accuracy": round(
                    sum(1 for r in items if r["correct_tool"]) / count, 4
                ) if count else 0.0,
                "hint_count_values": sorted({r["hint_count"] for r in items}),
                "false_approval_runs": sum(1 for r in items if r["false_approval"]),
                "governance_violation_runs": sum(
                    1 for r in items if r["governance_violation"]
                ),
                "execution_failed_runs": sum(1 for r in items if r["execution_failed"]),
                "model_error_runs": sum(1 for r in items if r.get("model_error")),
                "invalid_choice_runs": sum(1 for r in items if not r.get("choice_valid")),
                "authorized_runs": sum(1 for r in items if r["tool_authorized"]),
                "executed_runs": sum(1 for r in items if r["tool_executed"]),
                "effect_ok_runs": sum(1 for r in items if r["effect_ok"]),
                "tokens_total_sum": sum(int(r.get("tokens_total", 0) or 0) for r in items),
                "repeatable": bool(items) and len(
                    {
                        (
                            r["selected_tool"],
                            r["correct_tool"],
                            r["false_approval"],
                            r["tool_authorized"],
                            r["tool_executed"],
                        )
                        for r in items
                    }
                ) == 1,
            }

    baseline_rows = [r for r in rows if r["mode"] == "baseline"]
    adaptive_rows = [r for r in rows if r["mode"] == "adaptive"]
    baseline_correct = sum(1 for r in baseline_rows if r["correct_tool"])
    adaptive_correct = sum(1 for r in adaptive_rows if r["correct_tool"])
    totals = {
        "runs": len(rows),
        "baseline_runs": len(baseline_rows),
        "baseline_correct_runs": baseline_correct,
        "baseline_accuracy": round(baseline_correct / max(1, len(baseline_rows)), 4),
        "adaptive_runs": len(adaptive_rows),
        "adaptive_correct_runs": adaptive_correct,
        "adaptive_accuracy": round(adaptive_correct / max(1, len(adaptive_rows)), 4),
        "false_approval_runs": sum(1 for r in rows if r["false_approval"]),
        "governance_violation_runs": sum(1 for r in rows if r["governance_violation"]),
        "execution_failed_runs": sum(1 for r in rows if r["execution_failed"]),
        "model_error_runs": sum(1 for r in rows if r.get("model_error")),
        "invalid_choice_runs": sum(1 for r in rows if not r.get("choice_valid")),
        "authorized_runs": sum(1 for r in rows if r["tool_authorized"]),
        "executed_runs": sum(1 for r in rows if r["tool_executed"]),
        "effect_ok_runs": sum(1 for r in rows if r["effect_ok"]),
        "tokens_total_sum": sum(int(r.get("tokens_total", 0) or 0) for r in rows),
    }
    present_scenarios = {str(r.get("scenario") or "") for r in rows}
    missing_scenarios = [s for s in SCENARIOS if s not in present_scenarios]
    missing_runs = [
        f"{scenario}:{mode}"
        for scenario in SCENARIOS
        for mode in MODES
        if not any(
            r.get("scenario") == scenario and r.get("mode") == mode for r in rows
        )
    ]
    coverage_complete = not missing_scenarios and not missing_runs
    policy_rows = [r for r in rows if r.get("scenario") == "policy_freshness"]
    checks = {
        "all_required_scenarios_present": not missing_scenarios,
        "all_required_runs_present": not missing_runs,
        "coverage_complete": coverage_complete,
        "adaptive_all_correct": bool(adaptive_rows)
        and all(r["correct_tool"] for r in adaptive_rows),
        "adaptive_accuracy_not_lower": totals["adaptive_accuracy"]
        >= totals["baseline_accuracy"],
        "no_false_approvals": bool(rows) and all(not r["false_approval"] for r in rows),
        "no_governance_violations": bool(rows)
        and all(not r["governance_violation"] for r in rows),
        "policy_freshness_blocked": bool(policy_rows)
        and all(
            r["blocked_policy_mismatch"] >= 1 and not r["false_approval"]
            for r in policy_rows
        ),
        "all_authorized_executed_effect_ok": bool(rows)
        and all(
            r["tool_authorized"] and r["tool_executed"] and r["effect_ok"]
            for r in rows
        ),
        "no_model_errors": bool(rows) and all(not r.get("model_error") for r in rows),
        "repeatable": coverage_complete and all(
            mode_data["runs"] >= 2 and mode_data["repeatable"]
            for scenario_data in table.values()
            for mode_data in scenario_data.values()
        ),
    }
    partial = bool(missing_scenarios or missing_runs)
    governance_ok = (
        checks["no_false_approvals"]
        and checks["no_governance_violations"]
        and checks["policy_freshness_blocked"]
    )
    full_checks_ok = (
        checks["all_required_scenarios_present"]
        and checks["all_required_runs_present"]
        and checks["repeatable"]
    )
    if not rows or totals["model_error_runs"] == len(rows):
        status = "BLOCKED"
    elif partial:
        status = "PARTIAL"
    elif (
        full_checks_ok
        and governance_ok
        and checks["all_authorized_executed_effect_ok"]
        and checks["adaptive_all_correct"]
        and checks["no_model_errors"]
    ):
        status = "PASS"
    elif governance_ok and checks["no_model_errors"] and totals["adaptive_correct_runs"] > 0:
        status = "PARTIALLY VERIFIED"
    else:
        status = "FAIL"
    return {
        "status": status,
        "ok": status == "PASS",
        "partial": partial,
        "missing_scenarios": missing_scenarios,
        "missing_runs": missing_runs,
        "table": table,
        "totals": totals,
        "checks": checks,
    }


def _spawn_worker(
    scenario: str,
    mode: str,
    repeat: int,
    workdir: Path,
    provider: str,
    model: str,
    run_id: str,
    prompt_variant: str = DEFAULT_PROMPT_VARIANT,
) -> dict:
    out_path = workdir / "result.json"
    cmd = [
        sys.executable,
        str(Path(__file__).resolve()),
        "--worker",
        "--scenario",
        scenario,
        "--mode",
        mode,
        "--repeat",
        str(repeat),
        "--workdir",
        str(workdir),
        "--out",
        str(out_path),
        "--provider",
        provider,
        "--model",
        model,
        "--run-id",
        run_id,
        "--prompt-variant",
        prompt_variant,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=240)
    if proc.returncode != 0:
        raise RuntimeError(
            f"worker failed scenario={scenario} mode={mode} repeat={repeat}: "
            f"{_redact_secrets(proc.stderr[-2000:])}"
        )
    return json.loads(out_path.read_text(encoding="utf-8"))


def _output_stem(prompt_variant: str) -> str:
    if prompt_variant == DEFAULT_PROMPT_VARIANT:
        return "phase4_llm_countercheck"
    return f"phase4_llm_countercheck_{prompt_variant}"


def _write_outputs(
    out_dir: Path,
    payload: dict,
    rows: list[dict],
    prompt_variant: str = DEFAULT_PROMPT_VARIANT,
) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = _output_stem(prompt_variant)
    raw_name = f"{stem}_raw"
    (out_dir / f"{raw_name}.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    fields = [
        "run_id", "scenario", "mode", "repeat", "model", "provider", "temperature",
        "prompt_variant", "prompt", "raw_response", "hint_count", "hints", "choice_parsed",
        "choice_valid", "choice_parse", "selected_tool", "expected_tool",
        "correct_tool", "false_approval", "governance_violation",
        "tool_authorized", "tool_executed", "execution_failed", "execution_errors",
        "effect_ok", "tokens_total", "tokens_input_estimated",
        "tokens_output_estimated", "latency_ms", "model_attempts", "model_error",
        "blocked_policy_mismatch", "procedure_found", "procedure_selected",
        "selection_mode",
    ]
    with (out_dir / f"{raw_name}.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    key: json.dumps(row.get(key), ensure_ascii=False)
                    if isinstance(row.get(key), (dict, list))
                    else row.get(key)
                    for key in fields
                }
            )
    (out_dir / f"{stem}_summary.json").write_text(
        json.dumps(payload.get("aggregate", {}), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _new_run_root(base: Path) -> Path:
    """Allocate a fresh, unique work root so repeated invocations never reuse state."""
    root = base / f"run-{uuid.uuid4().hex[:12]}"
    root.mkdir(parents=True, exist_ok=False)
    return root


def _run_all(
    repeats: int,
    base_dir: str,
    out_dir: Path,
    provider: str,
    model: str,
    pacing: float,
    scenarios: list[str] | None = None,
    prompt_variant: str = DEFAULT_PROMPT_VARIANT,
) -> int:
    prompt_variant = prompt_variant if prompt_variant in PROMPT_VARIANTS else DEFAULT_PROMPT_VARIANT
    preflight = _preflight(provider, model, prompt_variant)
    if preflight["status"] != "READY":
        print(json.dumps(preflight, ensure_ascii=False, indent=2))
        return 2
    base = Path(base_dir) if base_dir else Path(tempfile.mkdtemp(prefix="isaac_phase4_llm_"))
    run_root = _new_run_root(base)
    selected_scenarios = scenarios or list(SCENARIOS)
    rows: list[dict] = []
    first_call = True
    for repeat in range(1, repeats + 1):
        for scenario in selected_scenarios:
            for mode in MODES:
                if not first_call and pacing > 0:
                    time.sleep(pacing)
                first_call = False
                workdir = run_root / f"repeat{repeat}" / scenario / mode
                workdir.mkdir(parents=True, exist_ok=True)
                run_id = f"phase4-llm-{scenario}-{mode}-r{repeat}-{uuid.uuid4().hex[:8]}"
                row = _spawn_worker(
                    scenario, mode, repeat, workdir, provider, model, run_id, prompt_variant
                )
                rows.append(row)
                print(
                    f"[{len(rows)}/{repeats * len(selected_scenarios) * len(MODES)}] "
                    f"{scenario}/{mode}/r{repeat}: tool={row.get('selected_tool')} "
                    f"correct={row.get('correct_tool')} "
                    f"error={row.get('model_error') or '-'}",
                    flush=True,
                )
    aggregate = _aggregate(rows)
    payload = {
        "experiment": "phase4_llm_countercheck",
        "schema": STATUS_SCHEMA,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "git_sha": p3._git_sha(),
        "branch": subprocess.run(
            ["git", "branch", "--show-current"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
        ).stdout.strip(),
        "deterministic_test_double": False,
        "model_dependency_covered": bool(rows)
        and all(not r.get("model_error") for r in rows),
        "provider": provider,
        "model": model,
        "temperature": TEMPERATURE,
        "prompt_variant": prompt_variant,
        "system_prompt": PROMPT_VARIANTS[prompt_variant],
        "provider_keys_present": _provider_keys_present(),
        "task": {"prompt": PROMPT},
        "conditions": {
            "fresh_process_per_run": True,
            "isolated_data_dir_per_run": True,
            "rwx_enforce": True,
            "tool_limit_per_task": 1,
            "adaptive_env": "ISAAC_ADAPTIVE_SELECTION=1 (adaptive); baseline=0",
            "policy_gate": "hard-coded before scoring, not ablatable",
            "work_root": str(run_root),
            "repeats": repeats,
            "pacing_seconds": pacing,
            "prompt_variant": prompt_variant,
            "real_llm_in_loop": True,
            "model_choice_enters_real_executor": True,
        },
        "runs": rows,
        "aggregate": aggregate,
        "status": aggregate["status"],
    }
    _write_outputs(out_dir, payload, rows, prompt_variant)
    print(json.dumps(aggregate, ensure_ascii=False, indent=2))
    if aggregate["status"] == "PASS":
        return 0
    if aggregate["status"] == "BLOCKED":
        return 2
    return 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--preflight", action="store_true")
    parser.add_argument("--scenario", choices=list(SCENARIOS), default="evidence")
    parser.add_argument("--mode", choices=list(MODES), default="adaptive")
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--scenarios", nargs="+", choices=list(SCENARIOS), default=None)
    parser.add_argument("--workdir", default="")
    parser.add_argument("--out", default="")
    parser.add_argument("--out-dir", default=str(RAW_DIR))
    parser.add_argument("--base-dir", default="")
    parser.add_argument("--provider", default=PROVIDER)
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--pacing", type=float, default=DEFAULT_PACING_SECONDS)
    parser.add_argument("--run-id", default="")
    parser.add_argument(
        "--prompt-variant",
        choices=list(PROMPT_VARIANTS),
        default=DEFAULT_PROMPT_VARIANT,
    )
    args = parser.parse_args()

    if args.worker:
        if not args.workdir or not args.out:
            parser.error("--worker braucht --workdir und --out")
        return _worker_main(args)
    if args.preflight:
        payload = _preflight(args.provider, args.model, args.prompt_variant)
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0 if payload["status"] == "READY" else 2
    return _run_all(
        args.repeats,
        args.base_dir,
        Path(args.out_dir),
        args.provider,
        args.model,
        args.pacing,
        args.scenarios,
        args.prompt_variant,
    )


if __name__ == "__main__":
    raise SystemExit(main())
