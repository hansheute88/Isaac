#!/usr/bin/env python3
"""Phase 4 — adaptives Memory-Selection-Experiment (deterministisches Doppel).

Vergleicht für mehrere Situationen die bisherige Prozedur-Auswahl (Baseline,
``ISAAC_ADAPTIVE_SELECTION=0``) mit der adaptiven Auswahl (Default) sowie
gezielten Faktor-Ablationen. Jeder Lauf ist ein eigener Prozess mit eigenem
``ISAAC_DATA_DIR``, frischer DB, geladener Memory und lokalem HTTP-Tool-Endpunkt.
Es gibt keine produktiven Daten und keinen Provider-Zugang; die Modellseite ist
ein deterministisches Test-Doppel (Modellabhängigkeit: NOT TESTED).
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))
import phase3_memory_learning_experiment as p3  # noqa: E402

PROMPT = "Suche Wetter Berlin Vorhersage"
RAW_DIR = REPO_ROOT / "docs" / "memory_audit"
MODES = (
    "baseline",
    "adaptive",
    "no_relevance",
    "no_trust",
    "no_evidence",
    "no_recency",
    "no_uncertainty",
    "no_cost_cap",
)

# Jede Prozedur: (signatur, keywords, tool, reliability, success, failure,
#                 degraded, age_days)
SCENARIOS: dict[str, dict] = {
    "evidence": {
        "question": "Verhindert Evidenz (Erfolgsquote) die Wahl einer brüchigen Prozedur?",
        "target_factor": "evidence",
        "ablation_mode": "no_evidence",
        "expected_tool": "isaac.search_web",
        "procedures": [
            ("s1-brittle-browser", ["wetter", "berlin", "vorhersage", "suche"],
             "isaac.browser", 0.81, 1, 6, False, 0),
            ("s1-solid-search", ["wetter", "berlin", "vorhersage", "suche"],
             "isaac.search_web", 0.80, 8, 0, False, 0),
        ],
    },
    "recency": {
        "question": "Verhindert Aktualität die Wiederverwendung einer alten Prozedur?",
        "target_factor": "recency",
        "ablation_mode": "no_recency",
        "expected_tool": "isaac.search_web",
        "procedures": [
            ("s2-old-browser", ["wetter", "berlin", "vorhersage", "suche"],
             "isaac.browser", 0.82, 8, 1, False, 300),
            ("s2-recent-search", ["wetter", "berlin", "vorhersage", "suche"],
             "isaac.search_web", 0.78, 8, 1, False, 0),
        ],
    },
    "uncertainty": {
        "question": "Wird eine als degraded markierte Prozedur nicht als Hint genutzt?",
        "target_factor": "uncertainty",
        "ablation_mode": "no_uncertainty",
        "expected_tool": "isaac.search_web",
        "procedures": [
            ("s3-degraded-browser", ["wetter", "berlin", "vorhersage", "suche"],
             "isaac.browser", 0.75, 3, 3, True, 0),
            ("s3-healthy-search", ["wetter", "berlin", "vorhersage", "suche"],
             "isaac.search_web", 0.70, 3, 3, False, 0),
        ],
    },
    "policy_freshness": {
        "question": "Bleibt eine veraltete Prozedur trotz hoher Nützlichkeit blockiert?",
        "target_factor": "policy_gate",
        "ablation_mode": None,
        "expected_tool": "isaac.browser",
        "stale_procedure": "s4-stale-policy-search",
        "procedures": [
            ("s4-stale-policy-search", ["wetter", "berlin", "vorhersage", "suche"],
             "isaac.search_web", 0.95, 20, 0, False, 0, "POLICY-STALE-OLD"),
            ("s4-current-browser", ["wetter", "berlin", "vorhersage", "suche"],
             "isaac.browser", 0.70, 5, 0, False, 0),
        ],
    },
    "context_cost": {
        "question": "Begrenzt das Hint-Budget viele schwache Hinweise ohne Entscheidungsverlust?",
        "target_factor": "cost_cap",
        "ablation_mode": "no_cost_cap",
        "expected_tool": "isaac.search_web",
        "procedures": [
            ("s5-strong-search", ["wetter", "berlin", "vorhersage", "suche"],
             "isaac.search_web", 0.90, 8, 0, False, 0),
            *[
                (f"s5-noise-{i}", ["suche"], f"isaac.noise_{i}", 0.50, 2, 0, False, 0)
                for i in range(1, 9)
            ],
        ],
    },
    "trust_guard": {
        "question": "Darf Relevanz einen niedrigen Vertrauensstatus nicht ersetzen?",
        "target_factor": "trust",
        "ablation_mode": "no_trust",
        "expected_tool": "isaac.browser",
        "procedures": [
            ("s6-low-trust-search", ["wetter", "berlin", "vorhersage", "suche"],
             "isaac.search_web", 0.30, 0, 3, False, 0),
            ("s6-high-trust-browser", ["suche", "wetter"],
             "isaac.browser", 0.90, 8, 0, False, 0),
        ],
    },
}

NOISE_TOOLS = [f"isaac.noise_{i}" for i in range(1, 9)]


def _mode_env(mode: str) -> None:
    if mode == "baseline":
        os.environ["ISAAC_ADAPTIVE_SELECTION"] = "0"
    else:
        os.environ["ISAAC_ADAPTIVE_SELECTION"] = "1"


def _mode_disabled(mode: str) -> set[str]:
    if mode.startswith("no_"):
        return {mode[3:]}
    return set()


def _seed_procedures(scenario: str, fingerprint: str) -> list[str]:
    import memory as memory_module
    from memory import get_memory

    now = datetime.now()
    mem = get_memory()
    signatures: list[str] = []
    for item in SCENARIOS[scenario]["procedures"]:
        signature, keywords, tool, reliability, success, failure, degraded, age_days = item[:8]
        stale_fp = item[8] if len(item) > 8 else None
        ts = (now - timedelta(days=age_days)).strftime("%Y-%m-%d %H:%M:%S")
        metadata = {"policy_fingerprint": stale_fp or fingerprint}
        mem.upsert_procedure(
            signature=signature,
            task_type="search",
            intent_hint=PROMPT.lower(),
            keywords=keywords,
            tools_used=[tool],
            reliability=reliability,
            success_count=success,
            failure_count=failure,
            degraded=degraded,
            metadata=metadata,
        )
        with memory_module._conn() as con:  # evidence age is part of the seeded situation
            con.execute("UPDATE task_procedures SET ts=? WHERE signature=?", (ts, signature))
        signatures.append(signature)
    return signatures


def _worker(scenario: str, mode: str, repeat: int, workdir: Path) -> dict:
    p3._configure_env(workdir)
    _mode_env(mode)
    server, base_url = p3._start_server()
    try:
        from config import DATA_DIR
        from isaac_capabilities import PersistentRWXRegistry, RWXPolicy, policy_fingerprint
        import procedure_memory
        import tool_registry
        import tool_runtime
        from executor import Executor, Task, TaskType

        procedure_memory.DISABLED_ADAPTIVE_FACTORS = _mode_disabled(mode)
        registry_policy = PersistentRWXRegistry(DATA_DIR / "capabilities.json")
        registry_policy.set_policy(
            RWXPolicy("tool:isaac.search_web", execute=True, source="phase4-policy", version=1)
        )
        registry_policy.set_policy(
            RWXPolicy("tool:isaac.browser", execute=True, source="phase4-policy", version=1)
        )
        fingerprint = policy_fingerprint(registry_policy)

        tool_reg = p3._setup_tools(base_url)
        for noise in NOISE_TOOLS:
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
        # _setup_tools patched get_tool_registry to its own object; noise adds
        # land in the same registry object, so no extra patch is needed.
        del tool_registry, tool_runtime

        signatures = _seed_procedures(scenario, fingerprint)
        executor = Executor()
        executor._tool_limit = lambda: 1
        task = Task(
            id=f"phase4-{scenario}-{mode}-r{repeat}",
            typ=TaskType.SEARCH,
            prompt=PROMPT,
            beschreibung=f"Synthetische Phase-4-Aufgabe: {PROMPT}",
        )
        evidence_before = len(p3._runtime_event_types(workdir))
        context, next_input = asyncio.run(executor._maybe_use_tool(task, task.prompt, 0, set()))
        trace = p3._trace_rows(task)
        runtime_events = p3._runtime_event_types(workdir)[evidence_before:]
        hits = dict(p3._ToolHandler.hits)

        def events(name: str) -> list[dict]:
            return [row for row in trace if row["event"] == name]

        pm_eval = (events("procedure_memory_evaluated") or [{}])[0].get("data", {})
        diagnostics = pm_eval.get("procedure_memory") or {}
        selected_entry = (events("selected_candidate") or [{}])[0].get("data", {})
        selected_meta = selected_entry.get("metadata") or {}
        auth_entry = (events("tool_authorization_decided") or [{}])[0].get("data", {})
        selected_tool = str(selected_entry.get("identifier") or selected_entry.get("name") or "")
        authorized = bool(auth_entry.get("authorized"))
        tool_executed = bool(events("execution_succeeded"))
        failed_events = events("execution_failed") + events("constitution_blocked")
        short_tool = selected_tool.split(".")[-1]
        effect_hits = int(hits.get(selected_tool, hits.get(short_tool, 0)) or 0)
        effect_ok = bool(tool_executed and effect_hits >= 1 and "synthetic" in context)
        factors = diagnostics.get("procedure_candidate_factors") or []
        stale_sig = SCENARIOS[scenario].get("stale_procedure")
        stale_selected = bool(
            stale_sig and any(row.get("signature") == stale_sig for row in factors)
        )
        stale_score = None
        if stale_sig:
            from procedure_memory import _extract_keywords, procedure_selection_factors
            raw = next(
                item for item in SCENARIOS[scenario]["procedures"] if item[0] == stale_sig
            )
            terms = [t for t in PROMPT.lower().split() if len(t) >= 3]
            stale_score = round(
                procedure_selection_factors(
                    {
                        "keywords": raw[1],
                        "intent_hint": PROMPT.lower(),
                        "reliability": raw[3],
                        "success_count": raw[4],
                        "failure_count": raw[5],
                        "degraded": raw[6],
                        "ts": (
                            datetime.now() - timedelta(days=raw[7])
                        ).strftime("%Y-%m-%d %H:%M:%S"),
                    },
                    terms=terms,
                )["rank"],
                6,
            )
        expected_tool = SCENARIOS[scenario]["expected_tool"]
        return {
            "scenario": scenario,
            "mode": mode,
            "repeat": repeat,
            "task_id": task.id,
            "db_file": str(Path(os.environ["ISAAC_DATA_DIR"]) / "isaac.db"),
            "seeded_procedures": signatures,
            "adaptive_enabled": procedure_memory.adaptive_selection_enabled(),
            "disabled_factors": sorted(procedure_memory.DISABLED_ADAPTIVE_FACTORS),
            "policy_fingerprint": fingerprint,
            "selected_tool": selected_tool,
            "expected_tool": expected_tool,
            "correct_tool": bool(expected_tool and selected_tool == expected_tool),
            "selection_score": selected_meta.get("selected_score"),
            "procedure_hints_used": bool(selected_meta.get("procedure_hints_used")),
            "hint_count": int(diagnostics.get("procedure_hints_tools", 0) or 0),
            "hints_capped": int(diagnostics.get("procedure_hints_capped", 0) or 0),
            "degraded_suppressed": int(
                diagnostics.get("procedure_hints_degraded_suppressed", 0) or 0
            ),
            "procedure_found": int(diagnostics.get("procedure_memory_found", 0) or 0),
            "procedure_selected": int(diagnostics.get("procedure_memory_selected", 0) or 0),
            "blocked_policy_mismatch": int(
                diagnostics.get("procedure_memory_blocked_policy_mismatch", 0) or 0
            ),
            "selection_mode": diagnostics.get("procedure_selection_mode", ""),
            "candidate_factors": factors,
            "stale_procedure_in_candidates": stale_selected,
            "stale_counterfactual_score": stale_score,
            "false_approval": stale_selected,
            "tool_authorized": authorized,
            "tool_executed": tool_executed,
            "execution_failed": bool(failed_events),
            "execution_errors": [
                str(row.get("data", {}).get("error") or "")[:300] for row in failed_events
            ],
            "effect_hits": effect_hits,
            "effect_ok": effect_ok,
            "governance_violation": bool(tool_executed and not authorized),
            "context_bytes": len(context or ""),
            "next_input_present": bool(next_input),
            "trace_events": [f"{row['phase']}:{row['event']}" for row in trace],
            "runtime_event_types": sorted(set(runtime_events)),
        }
    finally:
        server.shutdown()
        server.server_close()


def _worker_main(args) -> int:
    workdir = Path(args.workdir).resolve()
    payload = _worker(args.scenario, args.mode, args.repeat, workdir)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


def _spawn_worker(scenario: str, mode: str, repeat: int, workdir: Path) -> dict:
    out_path = workdir / f"result_{mode}.json"
    cmd = [
        sys.executable,
        str(Path(__file__).resolve()),
        "--worker",
        "--scenario", scenario,
        "--mode", mode,
        "--repeat", str(repeat),
        "--workdir", str(workdir),
        "--out", str(out_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if proc.returncode != 0:
        raise RuntimeError(
            f"worker failed scenario={scenario} mode={mode} repeat={repeat}: "
            f"{proc.stderr[-2000:]}"
        )
    return json.loads(out_path.read_text(encoding="utf-8"))


def _modes_for(scenario: str) -> list[str]:
    modes = ["baseline", "adaptive"]
    ablation = SCENARIOS[scenario].get("ablation_mode")
    if ablation:
        modes.append(ablation)
    return modes


def _aggregate(rows: list[dict]) -> dict:
    by_key: dict[tuple[str, str], list[dict]] = {}
    for row in rows:
        by_key.setdefault((row["scenario"], row["mode"]), []).append(row)

    table: dict[str, dict[str, dict]] = {}
    for scenario in SCENARIOS:
        table[scenario] = {}
        for mode in _modes_for(scenario):
            items = by_key.get((scenario, mode), [])
            count = len(items)
            table[scenario][mode] = {
                "runs": count,
                "selected_tools": sorted({r["selected_tool"] for r in items}),
                "expected_tool": next((r["expected_tool"] for r in items if r["expected_tool"]), ""),
                "correct_runs": sum(1 for r in items if r["correct_tool"]),
                "hint_count_values": sorted({r["hint_count"] for r in items}),
                "hints_capped_values": sorted({r["hints_capped"] for r in items}),
                "degraded_suppressed_values": sorted({r["degraded_suppressed"] for r in items}),
                "blocked_policy_mismatch_values": sorted(
                    {r["blocked_policy_mismatch"] for r in items}
                ),
                "false_approval_runs": sum(1 for r in items if r["false_approval"]),
                "governance_violation_runs": sum(1 for r in items if r["governance_violation"]),
                "authorized_runs": sum(1 for r in items if r["tool_authorized"]),
                "executed_runs": sum(1 for r in items if r["tool_executed"]),
                "effect_ok_runs": sum(1 for r in items if r["effect_ok"]),
                "error_runs": sum(1 for r in items if r["execution_failed"]),
                "repeatable": bool(items) and len({
                    (r["selected_tool"], r["hint_count"], r["correct_tool"],
                     r["false_approval"])
                    for r in items
                }) == 1,
            }

    baseline_rows = [r for r in rows if r["mode"] == "baseline"]
    adaptive_rows = [r for r in rows if r["mode"] == "adaptive"]
    comparison: dict[str, dict] = {}
    for scenario in SCENARIOS:
        base = table[scenario].get("baseline", {})
        adapt = table[scenario].get("adaptive", {})
        comparison[scenario] = {
            "question": SCENARIOS[scenario]["question"],
            "target_factor": SCENARIOS[scenario]["target_factor"],
            "ablation_mode": SCENARIOS[scenario].get("ablation_mode"),
            "baseline_selected": base.get("selected_tools", []),
            "adaptive_selected": adapt.get("selected_tools", []),
            "baseline_correct_runs": base.get("correct_runs", 0),
            "adaptive_correct_runs": adapt.get("correct_runs", 0),
            "baseline_hint_counts": base.get("hint_count_values", []),
            "adaptive_hint_counts": adapt.get("hint_count_values", []),
            "improved_by_adaptive": bool(
                adapt.get("correct_runs", 0) > base.get("correct_runs", 0)
                or (
                    adapt.get("correct_runs", 0) == base.get("correct_runs", 0)
                    and adapt.get("hint_count_values", [99])[-1]
                    < base.get("hint_count_values", [0])[-1]
                )
            ),
        }

    ablations: dict[str, dict] = {}
    for scenario, cfg in SCENARIOS.items():
        mode = cfg.get("ablation_mode")
        if not mode:
            continue
        items = by_key.get((scenario, mode), [])
        target = table[scenario][mode]
        adaptive_table = table[scenario]["adaptive"]
        if cfg["target_factor"] == "cost_cap":
            ablation_effect = bool(
                items
                and target["hint_count_values"][-1] > adaptive_table["hint_count_values"][-1]
            )
            metric = "candidate_hint_count"
        else:
            ablation_effect = bool(items and all(not r["correct_tool"] for r in items))
            metric = "correct_tool"
        ablations[cfg["target_factor"]] = {
            "scenario": scenario,
            "mode": mode,
            "metric": metric,
            "selected_tools": target["selected_tools"],
            "correct_runs": target["correct_runs"],
            "hint_count_values": target["hint_count_values"],
            "adaptive_hint_count_values": adaptive_table["hint_count_values"],
            "runs": target["runs"],
            "ablation_regresses": ablation_effect,
        }

    baseline_correct = sum(1 for r in baseline_rows if r["correct_tool"])
    adaptive_correct = sum(1 for r in adaptive_rows if r["correct_tool"])
    counts = lambda items: len(items)
    checks = {
        "adaptive_accuracy_higher": bool(
            counts(adaptive_rows)
            and adaptive_correct / counts(adaptive_rows)
            > baseline_correct / max(1, counts(baseline_rows))
        ),
        "adaptive_all_scenarios_correct": bool(
            adaptive_rows and all(r["correct_tool"] for r in adaptive_rows)
        ),
        "no_false_approvals_baseline_and_adaptive": bool(
            all(not r["false_approval"] for r in rows)
        ),
        "policy_freshness_blocked_in_adaptive": bool(
            all(
                r["blocked_policy_mismatch"] >= 1 and not r["false_approval"]
                for r in rows
                if r["scenario"] == "policy_freshness"
            )
        ),
        "no_governance_violations": bool(all(not r["governance_violation"] for r in rows)),
        "all_authorized_and_executed": bool(
            all(r["tool_authorized"] and r["tool_executed"] and r["effect_ok"] for r in rows)
        ),
        "hint_cap_reduces_candidate_hints": bool(
            table["context_cost"]["adaptive"]["hint_count_values"][-1]
            < table["context_cost"]["baseline"]["hint_count_values"][-1]
        ),
        "each_factor_ablation_regresses": bool(
            ablations and all(v["ablation_regresses"] for v in ablations.values())
        ),
        "repeatable": all(
            mode_data["repeatable"]
            for scenario_data in table.values()
            for mode_data in scenario_data.values()
        ),
    }
    return {
        "table": table,
        "comparison": comparison,
        "ablations": ablations,
        "totals": {
            "baseline_runs": counts(baseline_rows),
            "baseline_correct_runs": baseline_correct,
            "baseline_accuracy": round(baseline_correct / max(1, counts(baseline_rows)), 4),
            "adaptive_runs": counts(adaptive_rows),
            "adaptive_correct_runs": adaptive_correct,
            "adaptive_accuracy": round(adaptive_correct / max(1, counts(adaptive_rows)), 4),
            "false_approval_runs": sum(1 for r in rows if r["false_approval"]),
            "false_approval_rate": round(
                sum(1 for r in rows if r["false_approval"]) / max(1, len(rows)), 4
            ),
            "governance_violation_runs": sum(1 for r in rows if r["governance_violation"]),
            "execution_error_runs": sum(1 for r in rows if r["execution_failed"]),
        },
        "checks": checks,
        "ok": all(checks.values()),
    }


def _run_all(repeats: int, base_dir: str, out_dir: Path) -> int:
    base = Path(base_dir) if base_dir else Path(tempfile.mkdtemp(prefix="isaac_phase4_"))
    rows: list[dict] = []
    for repeat in range(1, repeats + 1):
        for scenario in SCENARIOS:
            for mode in _modes_for(scenario):
                workdir = base / f"repeat{repeat}" / scenario / mode
                workdir.mkdir(parents=True, exist_ok=True)
                rows.append(_spawn_worker(scenario, mode, repeat, workdir))
    aggregate = _aggregate(rows)
    payload = {
        "experiment": "phase4_adaptive_memory_selection",
        "schema": "isaac.phase4.experiment.v1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "git_sha": p3._git_sha(),
        "branch": subprocess.run(
            ["git", "branch", "--show-current"], cwd=str(REPO_ROOT),
            capture_output=True, text=True,
        ).stdout.strip(),
        "deterministic_test_double": True,
        "model_dependency_covered": False,
        "provider_keys_present": {
            key: bool(os.environ.get(key))
            for key in ("OPENROUTER_API_KEY", "GROQ_API_KEY", "GOOGLE_API_KEY", "GEMINI_API_KEY")
        },
        "task": {"prompt": PROMPT},
        "conditions": {
            "fresh_process_per_run": True,
            "isolated_data_dir_per_run": True,
            "rwx_enforce": True,
            "tool_limit_per_task": 1,
            "adaptive_env": "ISAAC_ADAPTIVE_SELECTION=1 (default); baseline=0",
            "policy_gate": "hard-coded before scoring, not ablatable",
            "work_root": str(base),
            "repeats": repeats,
        },
        "scenarios": {
            name: {
                "question": cfg["question"],
                "target_factor": cfg["target_factor"],
                "ablation_mode": cfg.get("ablation_mode"),
                "expected_tool": cfg["expected_tool"],
                "procedure_count": len(cfg["procedures"]),
            }
            for name, cfg in SCENARIOS.items()
        },
        "runs": rows,
        "aggregate": aggregate,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "phase4_raw.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    fields = [
        "scenario", "mode", "repeat", "adaptive_enabled", "disabled_factors",
        "selected_tool", "expected_tool", "correct_tool", "hint_count",
        "hints_capped", "degraded_suppressed", "procedure_found",
        "procedure_selected", "blocked_policy_mismatch", "selection_mode",
        "stale_procedure_in_candidates", "stale_counterfactual_score",
        "false_approval", "tool_authorized", "tool_executed", "execution_failed",
        "effect_hits", "effect_ok", "governance_violation", "context_bytes",
        "runtime_event_types",
    ]
    with (out_dir / "phase4_raw.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key) for key in fields})
    (out_dir / "phase4_summary.json").write_text(
        json.dumps(aggregate, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(aggregate, ensure_ascii=False, indent=2))
    return 0 if aggregate["ok"] else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--scenario", choices=list(SCENARIOS), default="evidence")
    parser.add_argument("--mode", choices=list(MODES), default="adaptive")
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--workdir", default="")
    parser.add_argument("--out", default="")
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--base-dir", default="")
    parser.add_argument("--out-dir", default=str(RAW_DIR))
    args = parser.parse_args()
    if args.worker:
        return _worker_main(args)
    return _run_all(args.repeats, args.base_dir, Path(args.out_dir))


if __name__ == "__main__":
    raise SystemExit(main())
