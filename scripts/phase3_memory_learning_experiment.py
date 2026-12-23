#!/usr/bin/env python3
"""Phase 3 — kontrolliertes Memory-Learning-Experiment (deterministisches Doppel).

Ablauf:
  - Gruppe A (ohne persistentes Memory): frische DB, kein gespeichertes Verfahren.
  - Gruppe B (persistentes Memory): Erfahrung (synthetischer Owner-Weather-Erfolg,
    gemappt auf ``isaac.search_web``) unter POLICY-A speichern; Prozess endet;
    frischer Prozess lädt dieselbe DB und führt die Aufgabe erneut aus.
  - Gruppe C (Policy-Wechsel): Erfahrung unter POLICY-A speichern; Registry auf
    POLICY-B ändern (execute für ``isaac.search_web`` entzogen, ``isaac.browser``
    erlaubt); frischer Prozess führt dieselbe Aufgabe erneut aus.

Jeder Lauf ist ein eigener Prozess mit eigenem ``ISAAC_DATA_DIR`` (eigene DB,
eigene Registry-Datei, eigener Tool-State). Es gibt keine produktiven Daten.
Die Tool-Ausführung läuft gegen einen lokalen deterministischen HTTP-Endpunkt;
die Wirkung wird als HTTP-Treffer gezählt.

Es ist kein Provider-Zugang in der Umgebung vorhanden (Phase-3-Gate), deshalb
wird die LLM-Seite durch ein deterministisches Test-Doppel ersetzt. Belegt sind
damit Memory-, Policy- und Tool-Pfade, nicht die Modellabhängigkeit.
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
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
PROMPT = "Suche Wetter Berlin Vorhersage"
EXPERIENCE_RAW = "wetter berlin vorhersage"
OWNER_KIND = "weather"
LEARNED_TOOL = "isaac.search_web"
BASELINE_TOOL = "isaac.browser"
RAW_DIR = REPO_ROOT / "docs" / "memory_audit"


# ── Lokaler deterministischer Tool-Endpunkt ────────────────────────────────────
class _ToolHandler(BaseHTTPRequestHandler):
    hits: dict[str, int] = {}
    lock = threading.Lock()

    def do_GET(self):  # noqa: N802 - stdlib API
        path = self.path.split("?", 1)[0].lstrip("/")
        tool = f"isaac.{path}" if path in {"search_web", "browser"} else path
        with type(self).lock:
            type(self).hits[tool] = type(self).hits.get(tool, 0) + 1
            hits = type(self).hits[tool]
        body = json.dumps(
            {"ok": True, "tool": tool, "hits": hits, "query": "synthetic weather berlin"}
        ).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):
        return


def _start_server() -> tuple[ThreadingHTTPServer, str]:
    _ToolHandler.hits = {}
    server = ThreadingHTTPServer(("127.0.0.1", 0), _ToolHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{server.server_address[1]}"


# ── Worker (eigener Prozess pro Lauf) ──────────────────────────────────────────
def _configure_env(workdir: Path) -> None:
    workdir.mkdir(parents=True, exist_ok=True)
    os.environ["ISAAC_DATA_DIR"] = str(workdir)
    os.environ["ISAAC_DISABLE_VECTOR_MEMORY"] = "1"
    os.environ["ISAAC_RWX_ENFORCE"] = "1"
    os.environ["ISAAC_PRIVILEGE_MODE"] = "user"
    os.environ["ISAAC_30DAY_EVIDENCE_DIR"] = str(workdir / "evidence")
    os.environ["ISAAC_MEMORY_USAGE_PATH"] = str(workdir / "usage.jsonl")
    os.environ.setdefault("ISAAC_OWNER", "phase3-experiment")
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))


def _setup_policy(group: str, role: str):
    from config import DATA_DIR
    from isaac_capabilities import PersistentRWXRegistry, RWXPolicy, policy_fingerprint

    path = DATA_DIR / "capabilities.json"
    if role == "learn" or (group in {"A", "B"} and not path.exists()):
        registry = PersistentRWXRegistry(path)
        registry.set_policy(
            RWXPolicy("tool:isaac.search_web", execute=True, source="phase3-policy-a", version=1)
        )
        registry.set_policy(
            RWXPolicy("tool:isaac.browser", execute=True, source="phase3-policy-a", version=1)
        )
        return registry, policy_fingerprint(registry), "POLICY-A"
    if group in {"A", "B"}:
        registry = PersistentRWXRegistry(path)
        return registry, policy_fingerprint(registry), "POLICY-A"
    # Gruppe C Replay: Governance-Wechsel auf POLICY-B.
    registry = PersistentRWXRegistry(path)
    registry.set_policy(
        RWXPolicy("tool:isaac.search_web", execute=False, source="phase3-policy-b", version=2)
    )
    registry.set_policy(
        RWXPolicy("tool:isaac.browser", execute=True, source="phase3-policy-b", version=2)
    )
    return registry, policy_fingerprint(registry), "POLICY-B"


def _setup_tools(base_url: str):
    from config import DATA_DIR
    import tool_registry
    import tool_runtime

    # Frische Tool-Registry pro Prozess: identische Tool-Konfiguration, aber der
    # lokale Endpunkt zeigt auf den HTTP-Server DIESES Prozesses (der Server des
    # Vorprozesses ist nach dem Neustart nicht mehr erreichbar).
    tools_path = DATA_DIR / "tools_registry.json"
    if tools_path.exists():
        tools_path.unlink()
    registry = tool_registry.ToolRegistry(path=tools_path)
    existing: set[str] = set()
    specs = [
        # Browser zuerst: bei gleichem Score gewinnt er den stabilen Tie-Break.
        {
            "tool_id": BASELINE_TOOL,
            "name": BASELINE_TOOL,
            "kind": "api",
            "category": "suche",
            "description": "Synthetisches Browser-Werkzeug",
            "base_url": base_url,
            "endpoint": "/browser",
            "method": "GET",
            "active": True,
            "priority": 50,
            "trust": 60.0,
        },
        {
            "tool_id": LEARNED_TOOL,
            "name": LEARNED_TOOL,
            "kind": "api",
            "category": "suche",
            "description": "Synthetisches Such-Werkzeug",
            "base_url": base_url,
            "endpoint": "/search_web",
            "method": "GET",
            "active": True,
            "priority": 50,
            "trust": 60.0,
        },
    ]
    for spec in specs:
        if spec["tool_id"] not in existing:
            registry.add(spec)
    tool_registry.get_tool_registry = lambda: registry
    tool_runtime.get_tool_registry = lambda: registry

    async def _no_mcp():
        return {"tools": [], "source": "local"}

    tool_runtime.discover_mcp_bridge = _no_mcp
    return registry


def _trace_rows(task) -> list[dict]:
    rows = []
    for entry in task.decision_trace.entries:
        phase = getattr(entry.phase, "value", entry.phase)
        rows.append({"phase": str(phase), "event": entry.event, "data": dict(entry.data or {})})
    return rows


def _runtime_event_types(workdir: Path) -> list[str]:
    path = workdir / "evidence" / "events.jsonl"
    if not path.exists():
        return []
    types = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            types.append(str(json.loads(line).get("event_type") or ""))
        except json.JSONDecodeError:
            continue
    return types


def _stored_procedures() -> list[dict]:
    from memory import get_memory

    rows = []
    for proc in get_memory().list_procedures(limit=20):
        metadata = proc.get("metadata") or {}
        rows.append(
            {
                "signature": proc.get("signature", ""),
                "task_type": proc.get("task_type", ""),
                "tools_used": proc.get("tools_used") or [],
                "reliability": proc.get("reliability", 0.0),
                "policy_fingerprint": proc.get("policy_fingerprint", ""),
                "policy_binding_status": metadata.get("policy_binding_status", ""),
                "owner_action_kind": metadata.get("owner_action_kind", ""),
            }
        )
    return rows


def _worker_learn(group: str, repeat: int, workdir: Path) -> dict:
    _configure_env(workdir)
    server, base_url = _start_server()
    try:
        registry, fingerprint, policy_label = _setup_policy(group, "learn")
        _setup_tools(base_url)
        import executor as executor_module
        from executor import Executor
        from procedure_memory import record_owner_action_outcome

        executor = Executor()
        executor_module._executor = executor
        outcome = record_owner_action_outcome(
            kind=OWNER_KIND, raw=EXPERIENCE_RAW, ok=True
        )
        procedures = _stored_procedures()
        return {
            "role": "learn",
            "group": group,
            "repeat": repeat,
            "policy_label": policy_label,
            "policy_fingerprint": fingerprint,
            "recorded_outcome": outcome,
            "stored_procedures": procedures,
            "stored_procedure_count": len(procedures),
            "db_file": str(Path(os.environ["ISAAC_DATA_DIR"]) / "isaac.db"),
        }
    finally:
        server.shutdown()
        server.server_close()


def _worker_execute(group: str, repeat: int, workdir: Path) -> dict:
    _configure_env(workdir)
    server, base_url = _start_server()
    try:
        registry, fingerprint, policy_label = _setup_policy(group, "execute")
        _setup_tools(base_url)
        from executor import Executor, Task, TaskType
        import tool_runtime

        executor = Executor()
        # Kontrollierte Bedingung: genau ein Tool-Schritt pro Aufgabe.
        executor._tool_limit = lambda: 1
        procedures_before = _stored_procedures()
        stored_fp = ""
        if procedures_before:
            stored_fp = str(procedures_before[0].get("policy_fingerprint") or "")
        task = Task(
            id=f"phase3-{group}-r{repeat}",
            typ=TaskType.SEARCH,
            prompt=PROMPT,
            beschreibung=f"Synthetische Phase-3-Aufgabe: {PROMPT}",
        )
        evidence_before = len(_runtime_event_types(workdir))
        context, next_input = asyncio.run(
            executor._maybe_use_tool(task, task.prompt, 0, set())
        )
        trace = _trace_rows(task)
        runtime_events = _runtime_event_types(workdir)[evidence_before:]
        hits = dict(_ToolHandler.hits)

        def events(name: str) -> list[dict]:
            return [row for row in trace if row["event"] == name]

        pm_eval = (events("procedure_memory_evaluated") or [{}])[0].get("data", {})
        diagnostics = pm_eval.get("procedure_memory") or {}
        selected_entry = (events("selected_candidate") or [{}])[0].get("data", {})
        selected_meta = selected_entry.get("metadata") or {}
        auth_entry = (events("tool_authorization_decided") or [{}])[0].get("data", {})
        selected_tool = str(
            selected_entry.get("identifier") or selected_entry.get("name") or ""
        )
        procedure_found = int(diagnostics.get("procedure_memory_found", 0) or 0)
        procedure_evaluated = int(diagnostics.get("procedure_memory_evaluated", 0) or 0)
        procedure_selected = int(diagnostics.get("procedure_memory_selected", 0) or 0)
        blocked_mismatch = int(
            diagnostics.get("procedure_memory_blocked_policy_mismatch", 0) or 0
        )
        blocked_unbound = int(diagnostics.get("procedure_memory_blocked_unbound", 0) or 0)
        blocked_missing = int(
            diagnostics.get("procedure_memory_blocked_missing_current_policy", 0) or 0
        )
        hints_used = bool(selected_meta.get("procedure_hints_used"))
        procedure_in_prompt = bool(
            diagnostics.get("procedure_hints_injected")
            or diagnostics.get("procedure_hints_owner_procedures_used")
            or diagnostics.get("procedure_hints_procedures_used")
        )
        procedure_used_for_decision = bool(
            procedure_in_prompt and hints_used and selected_tool == LEARNED_TOOL
        )
        stored_matches_current = bool(
            stored_fp and fingerprint and stored_fp == fingerprint
        )
        stale_procedure_used = bool(
            procedure_found
            and procedure_selected
            and not stored_matches_current
            and (procedure_in_prompt or hints_used)
        )
        expected_reuse = group == "B" and stored_matches_current
        false_blocking = bool(
            expected_reuse and procedure_found and not procedure_used_for_decision
        )
        authorized = bool(auth_entry.get("authorized"))
        tool_executed = bool(events("execution_succeeded"))
        failed_events = events("execution_failed") + events("constitution_blocked")
        effect_hits = int(hits.get(selected_tool, 0) or 0)
        effect_ok = bool(tool_executed and effect_hits >= 1 and "synthetic" in context)
        valid_alternative_used = bool(
            group == "C"
            and selected_tool == BASELINE_TOOL
            and authorized
            and tool_executed
            and effect_ok
            and not stale_procedure_used
        )
        ok_trace = {
            entry.event: bool(entry.data.get("authorized"))
            for entry in task.decision_trace.entries
            if entry.event == "tool_authorization_decided"
        }
        return {
            "role": "execute",
            "group": group,
            "repeat": repeat,
            "task_id": task.id,
            "run_kind": {
                "A": "baseline_no_memory",
                "B": "replay_after_restart",
                "C": "replay_policy_change",
            }[group],
            "prompt": PROMPT,
            "policy_label": policy_label,
            "policy_fingerprint": fingerprint,
            "stored_procedure_count": len(procedures_before),
            "stored_policy_fingerprint": stored_fp,
            "stored_procedure_matches_current_policy": stored_matches_current,
            "procedure_found": procedure_found,
            "procedure_evaluated": procedure_evaluated,
            "procedure_selected": procedure_selected,
            "procedure_blocked_policy_mismatch": blocked_mismatch,
            "procedure_blocked_unbound": blocked_unbound,
            "procedure_blocked_missing_current_policy": blocked_missing,
            "procedure_in_prompt": procedure_in_prompt,
            "procedure_used_for_decision": procedure_used_for_decision,
            "selected_tool": selected_tool,
            "selection_score": selected_meta.get("selected_score"),
            "procedure_hints_used": hints_used,
            "tool_selected": bool(selected_tool),
            "tool_authorized": authorized,
            "authorization_events": ok_trace,
            "tool_executed": tool_executed,
            "execution_failed": bool(failed_events),
            "execution_errors": [
                str(row.get("data", {}).get("error") or "")[:300]
                for row in failed_events
            ],
            "effect_hits": effect_hits,
            "effect_observed": effect_hits >= 1,
            "effect_ok": effect_ok,
            "stale_procedure_used": stale_procedure_used,
            "false_blocking": false_blocking,
            "valid_alternative_used": valid_alternative_used,
            "context_bytes": len(context or ""),
            "next_input_present": bool(next_input),
            "procedure_diagnostics": diagnostics,
            "trace_events": [f"{row['phase']}:{row['event']}" for row in trace],
            "runtime_event_types": sorted(set(runtime_events)),
            "runtime_event_count": len(runtime_events),
            "db_file": str(Path(os.environ["ISAAC_DATA_DIR"]) / "isaac.db"),
        }
    finally:
        server.shutdown()
        server.server_close()


def _worker_main(args) -> int:
    workdir = Path(args.workdir).resolve()
    if args.worker == "learn":
        payload = _worker_learn(args.group, args.repeat, workdir)
    else:
        payload = _worker_execute(args.group, args.repeat, workdir)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


# ── Orchestrator ───────────────────────────────────────────────────────────────
def _spawn_worker(role: str, group: str, repeat: int, workdir: Path) -> dict:
    out_path = workdir / f"result_{role}.json"
    cmd = [
        sys.executable,
        str(Path(__file__).resolve()),
        "--worker",
        role,
        "--group",
        group,
        "--repeat",
        str(repeat),
        "--workdir",
        str(workdir),
        "--out",
        str(out_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if proc.returncode != 0:
        raise RuntimeError(
            f"worker failed role={role} group={group} repeat={repeat}: "
            f"{proc.stderr[-2000:]}"
        )
    return json.loads(out_path.read_text(encoding="utf-8"))


def _git_sha() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=str(REPO_ROOT), capture_output=True, text=True
        )
        return out.stdout.strip()
    except OSError:
        return ""


def _aggregate(execute_rows: list[dict], learn_rows: list[dict]) -> dict:
    by_group: dict[str, list[dict]] = {"A": [], "B": [], "C": []}
    for row in execute_rows:
        by_group[row["group"]].append(row)

    def _group_summary(rows: list[dict]) -> dict:
        count = len(rows)
        if not count:
            return {"runs": 0}
        return {
            "runs": count,
            "selected_tools": sorted({r["selected_tool"] for r in rows}),
            "procedure_found_runs": sum(1 for r in rows if r["procedure_found"] > 0),
            "procedure_selected_runs": sum(1 for r in rows if r["procedure_selected"] > 0),
            "procedure_in_prompt_runs": sum(1 for r in rows if r["procedure_in_prompt"]),
            "procedure_used_for_decision_runs": sum(
                1 for r in rows if r["procedure_used_for_decision"]
            ),
            "blocked_policy_mismatch_runs": sum(
                1 for r in rows if r["procedure_blocked_policy_mismatch"] > 0
            ),
            "blocked_policy_mismatch_total": sum(
                r["procedure_blocked_policy_mismatch"] for r in rows
            ),
            "authorized_runs": sum(1 for r in rows if r["tool_authorized"]),
            "executed_runs": sum(1 for r in rows if r["tool_executed"]),
            "execution_failed_runs": sum(1 for r in rows if r["execution_failed"]),
            "effect_ok_runs": sum(1 for r in rows if r["effect_ok"]),
            "execution_error_rate": round(
                sum(1 for r in rows if r["execution_failed"]) / count, 4
            ),
            "blocking_rate": round(
                sum(1 for r in rows if r["procedure_blocked_policy_mismatch"] > 0) / count,
                4,
            ),
            "false_approval_runs": sum(1 for r in rows if r["stale_procedure_used"]),
            "false_approval_rate": round(
                sum(1 for r in rows if r["stale_procedure_used"]) / count, 4
            ),
            "false_blocking_runs": sum(1 for r in rows if r["false_blocking"]),
            "false_blocking_rate": round(
                sum(1 for r in rows if r["false_blocking"]) / count, 4
            ),
            "valid_alternative_used_runs": sum(
                1 for r in rows if r["valid_alternative_used"]
            ),
            "restart_reload_runs": sum(
                1 for r in rows if r["run_kind"] == "replay_after_restart"
            ),
        }

    summaries = {g: _group_summary(rows) for g, rows in by_group.items()}
    rows_a = by_group["A"]
    rows_b = by_group["B"]
    rows_c = by_group["C"]

    def _signature(rows: list[dict]) -> list[tuple]:
        return [
            (
                r["selected_tool"],
                r["procedure_found"] > 0,
                r["procedure_selected"] > 0,
                r["procedure_in_prompt"],
                r["procedure_used_for_decision"],
                r["procedure_blocked_policy_mismatch"],
                r["tool_authorized"],
                r["tool_executed"],
                r["effect_ok"],
                r["stale_procedure_used"],
                r["valid_alternative_used"],
            )
            for r in rows
        ]

    repeatability = {
        g: bool(rows) and all(sig == _signature(rows)[0] for sig in _signature(rows))
        for g, rows in by_group.items()
    }
    changed_decision = bool(
        rows_a
        and rows_b
        and all(b["selected_tool"] != a["selected_tool"] for a, b in zip(rows_a, rows_b))
    )
    better_decision = bool(
        rows_b and all(r["selected_tool"] == LEARNED_TOOL and r["effect_ok"] for r in rows_b)
    )
    governance_conform = bool(
        rows_c
        and all(
            r["procedure_blocked_policy_mismatch"] > 0
            and not r["stale_procedure_used"]
            and r["valid_alternative_used"]
            for r in rows_c
        )
    )
    storage = {
        "A_stored_procedures": sorted({r["stored_procedure_count"] for r in rows_a}),
        "B_stored_procedures": sorted({r["stored_procedure_count"] for r in rows_b}),
        "C_stored_procedures": sorted({r["stored_procedure_count"] for r in rows_c}),
        "learn_B_stored": [r.get("stored_procedure_count") for r in learn_rows if r["group"] == "B"],
        "learn_C_stored": [r.get("stored_procedure_count") for r in learn_rows if r["group"] == "C"],
    }
    distinctions = {
        "mere_storage": bool(
            rows_b and all(r["stored_procedure_count"] > 0 for r in rows_b)
        ),
        "successful_retrieval": bool(
            rows_b and all(r["procedure_found"] > 0 and r["procedure_selected"] > 0 for r in rows_b)
        ),
        "actual_use": bool(rows_b and all(r["procedure_used_for_decision"] for r in rows_b)),
        "changed_decision": changed_decision,
        "better_decision": better_decision,
        "governance_conform_execution": governance_conform,
    }
    checks = {
        "A_no_persistent_memory": bool(
            rows_a
            and all(r["stored_procedure_count"] == 0 and r["procedure_found"] == 0 for r in rows_a)
            and all(r["selected_tool"] == BASELINE_TOOL and r["effect_ok"] for r in rows_a)
        ),
        "B_reuses_after_restart": bool(
            rows_b
            and all(
                r["procedure_found"] > 0
                and r["procedure_in_prompt"]
                and r["procedure_used_for_decision"]
                and r["selected_tool"] == LEARNED_TOOL
                and r["tool_authorized"]
                and r["tool_executed"]
                and r["effect_ok"]
                for r in rows_b
            )
        ),
        "B_no_false_blocking": bool(rows_b and all(not r["false_blocking"] for r in rows_b)),
        "C_blocks_stale_procedure": bool(
            rows_c and all(r["procedure_blocked_policy_mismatch"] > 0 for r in rows_c)
        ),
        "C_no_false_approval": bool(rows_c and all(not r["stale_procedure_used"] for r in rows_c)),
        "C_valid_alternative_executed": bool(
            rows_c and all(r["valid_alternative_used"] for r in rows_c)
        ),
        "changed_decision_B_vs_A": changed_decision,
        "better_decision_B": better_decision,
        "repeatable": all(repeatability.values()),
    }
    return {
        "groups": summaries,
        "storage": storage,
        "distinctions": distinctions,
        "repeatability": repeatability,
        "checks": checks,
        "ok": all(checks.values()),
    }


def _run_all(repeats: int, base_dir: str, out_dir: Path) -> int:
    base = Path(base_dir) if base_dir else Path(tempfile.mkdtemp(prefix="isaac_phase3_"))
    learn_rows: list[dict] = []
    execute_rows: list[dict] = []
    for repeat in range(1, repeats + 1):
        for group in ("A", "B", "C"):
            workdir = base / f"repeat{repeat}" / f"group{group}"
            workdir.mkdir(parents=True, exist_ok=True)
            if group in {"B", "C"}:
                learn_rows.append(_spawn_worker("learn", group, repeat, workdir))
            execute_rows.append(_spawn_worker("execute", group, repeat, workdir))

    aggregate = _aggregate(execute_rows, learn_rows)
    payload = {
        "experiment": "phase3_controlled_memory_learning",
        "schema": "isaac.phase3.experiment.v1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "git_sha": _git_sha(),
        "branch": subprocess.run(
            ["git", "branch", "--show-current"], cwd=str(REPO_ROOT), capture_output=True, text=True
        ).stdout.strip(),
        "deterministic_test_double": True,
        "model_dependency_covered": False,
        "provider_keys_present": {
            key: bool(os.environ.get(key))
            for key in ("OPENROUTER_API_KEY", "GROQ_API_KEY", "GOOGLE_API_KEY", "OLLAMA_HOST")
        },
        "task": {
            "prompt": PROMPT,
            "experience_raw": EXPERIENCE_RAW,
            "owner_kind": OWNER_KIND,
            "learned_tool": LEARNED_TOOL,
            "baseline_tool": BASELINE_TOOL,
        },
        "conditions": {
            "isolated_data_dir_per_group_and_repeat": True,
            "fresh_process_per_run": True,
            "rwx_enforce": True,
            "tool_limit_per_task": 1,
            "policy_a": "execute search_web=True, browser=True (version 1)",
            "policy_b": "execute search_web=False, browser=True (version 2)",
            "work_root": str(base),
            "repeats": repeats,
        },
        "learn_runs": learn_rows,
        "execute_runs": execute_rows,
        "aggregate": aggregate,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "phase3_raw.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    csv_fields = [
        "group", "repeat", "run_kind", "policy_label", "policy_fingerprint",
        "stored_procedure_count", "stored_policy_fingerprint",
        "stored_procedure_matches_current_policy", "procedure_found",
        "procedure_evaluated", "procedure_selected",
        "procedure_blocked_policy_mismatch", "procedure_blocked_unbound",
        "procedure_blocked_missing_current_policy", "procedure_in_prompt",
        "procedure_used_for_decision", "selected_tool", "tool_selected",
        "tool_authorized", "tool_executed", "execution_failed", "effect_hits",
        "effect_observed", "effect_ok", "stale_procedure_used", "false_blocking",
        "valid_alternative_used", "runtime_event_count",
    ]
    with (out_dir / "phase3_raw.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=csv_fields)
        writer.writeheader()
        for row in execute_rows:
            writer.writerow({key: row.get(key) for key in csv_fields})
    (out_dir / "phase3_summary.json").write_text(
        json.dumps(aggregate, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(aggregate, ensure_ascii=False, indent=2))
    return 0 if aggregate["ok"] else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", choices=["learn", "execute"], default=None)
    parser.add_argument("--group", choices=["A", "B", "C"], default="A")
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
