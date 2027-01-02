#!/usr/bin/env python3
"""Vier-Arm-Experiment: nutzt die Prozedurauswahl die Fehlerursache wirklich?

Baut auf ``phase3_memory_learning_experiment.py`` (isolierter Worker-Prozess,
eigenes ``ISAAC_DATA_DIR``, deterministisches Test-Doppel, keine Provider-Keys)
und dem neuen ``failure_cause`` in ``procedure_memory.py`` auf.

Arme (gleiche Tasks, gleiche Seeds 1..N, gleiche Outcome-Zufallsströme):
  A  kein Lernen: keine gespeicherten Fehler-Gewichte, Auswahl gleichverteilt
     zufällig über die Kandidaten (separater Selektions-RNG).
  B  opaque: gespeicherte Prozeduren tragen nur "failed", keine Ursache
     (fällt in der Auswahl auf ``unknown`` / 0.75 zurück).
  C  wahre Ursache: gespeichert wird die real protokollierte Ursache.
  D  vertauschte Ursache: bewusst falsche Zuordnung als Kontrolle.

Vorab festgelegte Metriken:
  - Erfolgsquote: Anteil Tasks, die innerhalb von MAX_ATTEMPTS gelingen.
  - Versuche pro Task: mittlere Anzahl Versuche (auch fehlgeschlagene zählen).
  - Reliabilität der gewählten Prozeduren: Mittel der gespeicherten
    ``reliability`` über alle gewählten Prozeduren.

Die Ausführung ist ein synthetisches Test-Doppel: Die Erfolgswahrscheinlichkeit
einer Prozedur hängt von ihrer wahren Fehlerursache ab (ENV_SUCCESS_PROB). Es
wird keine echte Tool-Ausführung und kein LLM gemessen.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import random
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))
import phase3_memory_learning_experiment as p3  # noqa: E402

PROMPT = "Suche Wetter Berlin Vorhersage"
TERMS = ["suche", "wetter", "berlin", "vorhersage"]
RAW_DIR = REPO_ROOT / "docs" / "memory_audit"
ARMS = ("A", "B", "C", "D")
ARM_DESCRIPTIONS = {
    "A": "kein Lernen (Baseline ohne gelernte Fehler-Gewichte)",
    "B": "opaque (nur failed, Ursache faellt auf unknown)",
    "C": "wahre Ursache",
    "D": "vertauschte Ursache (Kontrolle)",
}
DEFAULT_SEEDS = 20
TASKS_PER_SEED = 12
MAX_ATTEMPTS = 4

# Fünf Kandidaten-Prozeduren mit gleicher Relevanz, unterschiedlicher
# gespeicherter Reliabilität und unterschiedlicher wahrer Fehlerursache.
# Die Reliabilität ist absichtlich anti-korreliert zur Ursachenschwere, damit
# die opaque-Bedingung (nur "failed") die schwache Prozedur bevorzugt.
CANDIDATES: list[dict] = [
    {"name": "timeout", "true_cause": "timeout", "reliability": 0.88,
     "success_count": 4, "failure_count": 4},
    {"name": "not_found", "true_cause": "not_found", "reliability": 0.84,
     "success_count": 4, "failure_count": 4},
    {"name": "network", "true_cause": "network", "reliability": 0.80,
     "success_count": 4, "failure_count": 4},
    {"name": "permission", "true_cause": "permission", "reliability": 0.72,
     "success_count": 4, "failure_count": 4},
    {"name": "unknown", "true_cause": "unknown", "reliability": 0.60,
     "success_count": 4, "failure_count": 4},
]

# Synthetische Umgebung: Erfolgswahrscheinlichkeit pro Versuch nach wahrer
# Ursache. Bewusst nicht identisch mit FAILURE_CAUSE_WEIGHTS, aber gleiche
# Ordnung (schwerere Ursache = geringere Erfolgschance).
ENV_SUCCESS_PROB: dict[str, float] = {
    "timeout": 0.20,
    "not_found": 0.35,
    "network": 0.42,
    "permission": 0.55,
    "unknown": 0.72,
}

# Kontrollbedingung D: vertauschte Ursachen (Derangement).
SWAPPED_CAUSE: dict[str, str] = {
    "timeout": "unknown",
    "unknown": "permission",
    "permission": "not_found",
    "not_found": "network",
    "network": "timeout",
}

BY_NAME = {c["name"]: c for c in CANDIDATES}


def _seeded_rng(seed: int, task_index: int, stream: int) -> random.Random:
    """Gleicher Seed + Task + Strom ergibt in jedem Arm dieselben Zufallszahlen."""
    return random.Random(seed * 1_000_003 + task_index * 9_176 + stream)


def _reset_and_seed(arm: str) -> list[dict]:
    """Legt pro Seed die Kandidaten-Prozeduren passend zum Arm in die DB."""
    import memory as memory_module
    from memory import get_memory

    mem = get_memory()
    with memory_module._conn() as con:
        con.execute("DELETE FROM task_procedures")
    if arm == "A":
        return []

    for order, spec in enumerate(CANDIDATES):
        metadata = {
            "candidate_name": spec["name"],
            "candidate_order": order,
            "owner_action_kind": spec["name"],
            "policy_binding_status": "unbound",
        }
        if arm == "C":
            metadata["last_failure_cause"] = spec["true_cause"]
        elif arm == "D":
            metadata["last_failure_cause"] = SWAPPED_CAUSE[spec["true_cause"]]
        # Arm B (opaque): keine last_failure_cause -> Fallback unknown
        mem.upsert_procedure(
            signature=f"cause4-{arm}-{spec['name']}",
            task_type="owner_action",
            intent_hint=PROMPT.lower(),
            keywords=list(TERMS),
            tools_used=[f"owner:{spec['name']}"],
            trace_summary=f"cause4:{spec['name']}",
            reliability=spec["reliability"],
            success_count=spec["success_count"],
            failure_count=spec["failure_count"],
            last_task_id=f"seed:{spec['name']}",
            last_score=3.0,
            last_status="failed",
            degraded=True,
            metadata=metadata,
        )
    return mem.list_procedures(limit=20)


def _rank_procedures(procs: list[dict]) -> list[tuple[dict, dict]]:
    import procedure_memory as pm

    ranked = []
    for proc in procs:
        factors = pm.procedure_selection_factors(proc, terms=TERMS)
        order = int((proc.get("metadata") or {}).get("candidate_order", 99))
        ranked.append((factors["rank"], -order, proc, factors))
    ranked.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [(proc, factors) for _rank, _neg_order, proc, factors in ranked]


def _select_procedure(
    arm: str,
    procs: list[dict],
    seed: int,
    task_index: int,
) -> tuple[dict, str, str]:
    """Wählt eine Prozedur; Rückgabe: (Kandidat, gespeicherte Ursache, Faktor)."""
    import procedure_memory as pm

    if arm == "A":
        rng = _seeded_rng(seed, task_index, stream=99)
        spec = rng.choice(CANDIDATES)
        return spec, "none", "uniform"

    ranked = _rank_procedures(procs)
    if not ranked:
        raise RuntimeError(f"arm {arm}: keine Prozeduren gespeichert")
    proc, factors = ranked[0]
    name = str((proc.get("metadata") or {}).get("candidate_name") or "")
    spec = BY_NAME[name]
    stored_cause = pm.procedure_failure_cause(proc)
    return spec, stored_cause, f"{factors['rank']:.6f}:{factors['degraded_factor']}"


def _run_worker(arm: str, seeds: int, workdir: Path) -> dict:
    p3._configure_env(workdir)
    rows: list[dict] = []
    for seed in range(1, seeds + 1):
        procs = _reset_and_seed(arm)
        for task_index in range(TASKS_PER_SEED):
            outcome_rng = _seeded_rng(seed, task_index, stream=17)
            attempts = 0
            success = False
            chosen: list[str] = []
            chosen_causes: list[str] = []
            chosen_stored: list[str] = []
            chosen_reliability: list[float] = []
            last_factor = ""
            while attempts < MAX_ATTEMPTS and not success:
                attempts += 1
                spec, stored_cause, factor = _select_procedure(
                    arm, procs, seed, task_index
                )
                last_factor = factor
                chosen.append(spec["name"])
                chosen_causes.append(spec["true_cause"])
                chosen_stored.append(stored_cause)
                chosen_reliability.append(float(spec["reliability"]))
                if outcome_rng.random() < ENV_SUCCESS_PROB[spec["true_cause"]]:
                    success = True
            rows.append({
                "arm": arm,
                "seed": seed,
                "task_index": task_index,
                "attempts": attempts,
                "success": success,
                "chosen_procedures": ",".join(chosen),
                "first_choice": chosen[0],
                "chosen_true_causes": ",".join(chosen_causes),
                "chosen_stored_causes": ",".join(chosen_stored),
                "mean_selected_reliability": round(
                    sum(chosen_reliability) / len(chosen_reliability), 6
                ),
                "last_selection_factor": last_factor,
                "db_file": str(Path(os.environ["ISAAC_DATA_DIR"]) / "isaac.db"),
            })
    return {"role": "worker", "arm": arm, "seeds": seeds, "rows": rows}


def _worker_main(args) -> int:
    workdir = Path(args.workdir).resolve()
    payload = _run_worker(args.arm, args.seeds, workdir)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


def _spawn_worker(arm: str, seeds: int, workdir: Path) -> dict:
    out_path = workdir / f"result_{arm}.json"
    cmd = [
        sys.executable,
        str(Path(__file__).resolve()),
        "--worker",
        "--arm",
        arm,
        "--seeds",
        str(seeds),
        "--workdir",
        str(workdir),
        "--out",
        str(out_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if proc.returncode != 0:
        raise RuntimeError(
            f"worker failed arm={arm} seeds={seeds}: {proc.stderr[-2000:]}"
        )
    return json.loads(out_path.read_text(encoding="utf-8"))


def _arm_summary(rows: list[dict]) -> dict:
    count = len(rows)
    if not count:
        return {"tasks": 0}
    successes = [r for r in rows if r["success"]]
    attempt_counts: dict[str, int] = {}
    first_choices: dict[str, int] = {}
    true_causes: dict[str, int] = {}
    stored_causes: dict[str, int] = {}
    for row in rows:
        first_choices[row["first_choice"]] = first_choices.get(row["first_choice"], 0) + 1
        for cause in row["chosen_true_causes"].split(","):
            true_causes[cause] = true_causes.get(cause, 0) + 1
        for cause in row["chosen_stored_causes"].split(","):
            stored_causes[cause] = stored_causes.get(cause, 0) + 1
        for proc in row["chosen_procedures"].split(","):
            attempt_counts[proc] = attempt_counts.get(proc, 0) + 1
    total_attempts = sum(r["attempts"] for r in rows)
    return {
        "tasks": count,
        "seeds": len({r["seed"] for r in rows}),
        "success_count": len(successes),
        "success_rate": round(len(successes) / count, 4),
        "mean_attempts_per_task": round(total_attempts / count, 4),
        "mean_attempts_to_success": (
            round(sum(r["attempts"] for r in successes) / len(successes), 4)
            if successes else None
        ),
        "mean_selected_reliability": round(
            sum(r["mean_selected_reliability"] for r in rows) / count, 4
        ),
        "first_choice_counts": dict(sorted(first_choices.items())),
        "chosen_procedure_counts": dict(sorted(attempt_counts.items())),
        "chosen_true_cause_counts": dict(sorted(true_causes.items())),
        "chosen_stored_cause_counts": dict(sorted(stored_causes.items())),
        "failed_tasks": count - len(successes),
    }


def _aggregate(rows_by_arm: dict[str, list[dict]], seeds: int) -> dict:
    arms = {arm: _arm_summary(rows_by_arm.get(arm, [])) for arm in ARMS}
    expected_tasks = seeds * TASKS_PER_SEED
    structural = {
        "four_arms_present": all(arm in rows_by_arm for arm in ARMS),
        "same_task_count_per_arm": all(
            arms[arm].get("tasks") == expected_tasks for arm in ARMS
        ),
        "same_seed_count_per_arm": all(
            arms[arm].get("seeds") == seeds for arm in ARMS
        ),
        "all_tasks_processed": all(
            arms[arm].get("tasks", 0) > 0 for arm in ARMS
        ),
    }
    expectations = {
        "C_success_rate_gt_B": arms["C"]["success_rate"] > arms["B"]["success_rate"],
        "C_attempts_lt_B": (
            arms["C"]["mean_attempts_per_task"] < arms["B"]["mean_attempts_per_task"]
        ),
        "B_success_rate_gte_D": arms["B"]["success_rate"] >= arms["D"]["success_rate"],
        "B_attempts_lte_D": (
            arms["B"]["mean_attempts_per_task"] <= arms["D"]["mean_attempts_per_task"]
        ),
    }
    return {
        "arms": arms,
        "arm_descriptions": ARM_DESCRIPTIONS,
        "structural_checks": structural,
        "expectation_checks": expectations,
        "ok": all(structural.values()) and all(expectations.values()),
    }


def _run_all(seeds: int, base_dir: str, out_dir: Path) -> int:
    t0 = time.monotonic()
    base = Path(base_dir) if base_dir else Path(tempfile.mkdtemp(prefix="isaac_cause4_"))
    rows_by_arm: dict[str, list[dict]] = {}
    worker_results: dict[str, dict] = {}
    for arm in ARMS:
        workdir = base / f"arm{arm}"
        workdir.mkdir(parents=True, exist_ok=True)
        payload = _spawn_worker(arm, seeds, workdir)
        worker_results[arm] = payload
        rows_by_arm[arm] = payload.get("rows", [])
    aggregate = _aggregate(rows_by_arm, seeds)
    runtime_s = round(time.monotonic() - t0, 3)
    payload = {
        "experiment": "failure_cause_four_arm",
        "schema": "isaac.failure_cause_four_arm.v1",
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
            for key in ("OPENROUTER_API_KEY", "GROQ_API_KEY", "GOOGLE_API_KEY", "OLLAMA_HOST")
        },
        "task": {
            "prompt": PROMPT,
            "terms": TERMS,
            "tasks_per_seed": TASKS_PER_SEED,
            "seeds": list(range(1, seeds + 1)),
            "seed_count": seeds,
            "max_attempts": MAX_ATTEMPTS,
            "candidates": CANDIDATES,
            "env_success_prob": ENV_SUCCESS_PROB,
            "swapped_cause": SWAPPED_CAUSE,
        },
        "controls": {
            "same_tasks_all_arms": True,
            "same_seed_list_all_arms": True,
            "same_outcome_rng_stream_all_arms": True,
            "selection_rng_only_arm_A": True,
            "fresh_isolated_data_dir_per_arm": True,
            "worker_process_per_arm": True,
            "runtime_seconds": runtime_s,
            "work_root": str(base),
        },
        "arms_raw": worker_results,
        "aggregate": aggregate,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "failure_cause_four_arm_raw.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    fields = [
        "arm", "seed", "task_index", "attempts", "success", "first_choice",
        "chosen_procedures", "chosen_true_causes", "chosen_stored_causes",
        "mean_selected_reliability", "last_selection_factor", "db_file",
    ]
    with (out_dir / "failure_cause_four_arm_raw.csv").open(
        "w", encoding="utf-8", newline=""
    ) as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        for arm in ARMS:
            for row in rows_by_arm[arm]:
                writer.writerow({key: row.get(key) for key in fields})
    (out_dir / "failure_cause_four_arm_summary.json").write_text(
        json.dumps(aggregate, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(aggregate, ensure_ascii=False, indent=2))
    return 0 if aggregate["ok"] else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--arm", choices=list(ARMS), default="A")
    parser.add_argument("--seeds", type=int, default=DEFAULT_SEEDS)
    parser.add_argument("--workdir", default="")
    parser.add_argument("--out", default="")
    parser.add_argument("--base-dir", default="")
    parser.add_argument("--out-dir", default=str(RAW_DIR))
    args = parser.parse_args()
    if args.seeds < 1:
        parser.error("--seeds must be >= 1")
    if args.worker:
        return _worker_main(args)
    return _run_all(args.seeds, args.base_dir, Path(args.out_dir))


if __name__ == "__main__":
    raise SystemExit(main())
