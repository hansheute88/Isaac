#!/usr/bin/env python3
"""Live-Beleg: R/W/X-Enforcement am Tool-Boundary (kein Unit-Test).

Der Lauf benutzt den echten Executor-Tool-Loop ``Executor._maybe_use_tool``,
die echte Kandidatenauswahl ``select_live_tool_for_task`` und einen echten
Registry-Kandidaten, der gegen einen lokalen HTTP-Server läuft.

Drei Szenarien, alle mit ``ISAAC_RWX_ENFORCE=1``:

A  Kein R/W/X-Grant fuer ``tool:live_http_probe`` -> implizites Deny blockiert
   den Aufruf, der Kandidat wird nie ausgefuehrt (0 HTTP-Treffer).
B  Expliziter execute-Grant (persistiert) -> derselbe Kandidat wird wirklich
   ausgefuehrt (>=1 HTTP-Treffer), der Grant hebt die Blockade also auf.
C  Execute-Grant vorhanden, aber ``ToolPolicy(allow_tools=False)`` -> die
   Tool-Eligibility blockiert vor Auswahl und R/W/X-Gate; 0 weitere Treffer.

Damit ist belegt: R/W/X blockiert ohne Grant, und ein ``tool_policy``-Deny
behaelt Vorrang (R/W/X kann ihn nicht ausweiten).

Alle Laufzeitpfade (Policies, Task-State, Audit, Tool-Registry) liegen in einem
temporaeren Verzeichnis; ``data/`` im Repo bleibt unberuehrt und es werden keine
Defaults geaendert. Exit-Code 0 nur, wenn alle Erwartungen halten.
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

TMP_DIR = Path(tempfile.mkdtemp(prefix="isaac_rwx_live_"))
os.environ["ISAAC_DATA_DIR"] = str(TMP_DIR)
os.environ["ISAAC_RWX_ENFORCE"] = "1"
os.environ["ISAAC_DISABLE_VECTOR_MEMORY"] = "1"
os.environ["ISAAC_PRIVILEGE_MODE"] = "user"
os.environ.setdefault("ISAAC_30DAY_EVIDENCE_DIR", str(TMP_DIR / "evidence"))

TOOL_ID = "live_http_probe"
RESOURCE = f"tool:{TOOL_ID}"


class _PingHandler(BaseHTTPRequestHandler):
    hits = 0
    lock = threading.Lock()

    def do_GET(self):  # noqa: N802 - stdlib API
        with type(self).lock:
            type(self).hits += 1
            current = type(self).hits
        body = json.dumps({"ok": True, "pong": current}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):  # Server-Log unterdruecken
        return


def _start_server() -> tuple[ThreadingHTTPServer, int]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _PingHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, server.server_address[1]


def _trace(task) -> list[dict]:
    rows = []
    for entry in task.decision_trace.entries:
        phase = getattr(entry.phase, "value", entry.phase)
        rows.append({"phase": str(phase), "event": entry.event, "data": dict(entry.data or {})})
    return rows


def _capability_decisions(rows: list[dict]) -> list[dict]:
    return [
        row
        for row in rows
        if row["event"] in {"tool_execution_capability", "capability_decision"}
    ]


def _authorizations(rows: list[dict]) -> list[dict]:
    return [row for row in rows if row["event"] == "execution_started"]


def _runtime_events() -> list[dict]:
    path = TMP_DIR / "evidence" / "events.jsonl"
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        record = json.loads(line)
        if record.get("event_type") not in {"tool_authorization_decision", "tool_execution_result"}:
            continue
        payload = record.get("payload") or {}
        rows.append(
            {
                "type": record["event_type"],
                "tool": payload.get("tool_identifier"),
                "allowed": payload.get("allowed"),
                "invoked": payload.get("invoked"),
                "ok": payload.get("ok"),
            }
        )
    return rows


def _make_task(prompt: str, *, allow_tools: bool = True, policy=None):
    from executor import Strategy, Task, TaskType

    task = Task(
        id=f"live-{uuid.uuid4().hex[:8]}",
        typ=TaskType.SEARCH,
        prompt=prompt,
        beschreibung="Live-Beleg R/W/X-Enforcement",
        strategy=Strategy(allow_tools=allow_tools),
    )
    if policy is not None:
        task.tool_policy = policy
    return task


async def _run_scenario(executor, label: str, *, allow_tools: bool = True, policy=None) -> dict:
    task = _make_task("live rwx enforcement probe ping", allow_tools=allow_tools, policy=policy)
    before = _PingHandler.hits
    evidence_before = _runtime_events()
    await executor._maybe_use_tool(task, task.prompt, 0, set())
    rows = _trace(task)
    return {
        "runtime_events": _runtime_events()[len(evidence_before):],
        "selected_tools": [
            row["data"].get("identifier") for row in rows if row["event"] == "selected_candidate"
        ],
        "scenario": label,
        "task_id": task.id,
        "eligibility_reason": task.tool_decision_reason,
        "last_selection_reason": task.tool_selection_reason,
        "http_hits": _PingHandler.hits - before,
        "used_tools": [item.get("tool_id") for item in task.used_tools],
        "capability_decisions": [
            {
                "event": row["event"],
                "allowed": row["data"].get("allowed"),
                "reason": row["data"].get("reason"),
                "policy_source": row["data"].get("policy_source"),
                "mode": row["data"].get("mode"),
                "declared": row["data"].get("declared"),
                "event_id": row["data"].get("event_id"),
            }
            for row in _capability_decisions(rows)
        ],
        "executions_started": [row["data"].get("identifier") for row in _authorizations(rows)],
        "trace_events": [f"{row['phase']}:{row['event']}" for row in rows],
    }


async def _main() -> int:
    import tool_registry
    import tool_runtime
    from isaac_capabilities import CapabilityRequest, RWXPolicy

    registry = tool_registry.ToolRegistry(path=TMP_DIR / "tools_registry.json")
    tool_registry.get_tool_registry = lambda: registry
    tool_runtime.get_tool_registry = lambda: registry

    server, port = _start_server()
    registry.add(
        {
            "tool_id": TOOL_ID,
            "name": TOOL_ID,
            "kind": "api",
            "category": "integration",
            "description": "lokaler HTTP-Ping fuer den R/W/X-Live-Beleg",
            "base_url": f"http://127.0.0.1:{port}",
            "endpoint": "/ping",
            "method": "GET",
            "active": True,
            "priority": 100,
            "trust": 100.0,
        }
    )

    from executor import Executor
    from tool_policy import ToolPolicy

    results: list[dict] = []
    checks: list[tuple[str, bool]] = []

    # A: kein Grant, keine Deklaration -> implizites Deny unter ISAAC_RWX_ENFORCE=1
    executor_a = Executor()
    result_a = await _run_scenario(executor_a, "A: kein R/W/X-Grant")
    results.append(result_a)
    decisions_a = [d for d in result_a["capability_decisions"] if d["event"] == "tool_execution_capability"]
    checks.append(("A blockiert", bool(decisions_a) and all(d["allowed"] is False for d in decisions_a)))
    checks.append(("A implicit-deny", bool(decisions_a) and all(d["policy_source"] == "implicit-deny" for d in decisions_a)))
    checks.append(("A enforce-Modus", bool(decisions_a) and all(d["mode"] == "enforced" for d in decisions_a)))
    checks.append(("A nie ausgefuehrt", result_a["http_hits"] == 0 and result_a["used_tools"] == []))
    checks.append(
        (
            "A Evidenz allowed=false/invoked=false",
            any(e["type"] == "tool_authorization_decision" and e["allowed"] is False for e in result_a["runtime_events"])
            and any(e["type"] == "tool_execution_result" and e["invoked"] is False for e in result_a["runtime_events"]),
        )
    )

    # B: expliziter execute-Grant -> derselbe Kandidat laeuft wirklich
    executor_b = Executor()
    executor_b.set_capability_policy(
        RWXPolicy(resource=RESOURCE, read=False, write=False, execute=True, source="live-check")
    )
    result_b = await _run_scenario(executor_b, "B: execute-Grant")
    results.append(result_b)
    decisions_b = [d for d in result_b["capability_decisions"] if d["event"] == "tool_execution_capability"]
    checks.append(("B Grant erlaubt", bool(decisions_b) and all(d["allowed"] is True for d in decisions_b)))
    checks.append(("B wirklich ausgefuehrt", result_b["http_hits"] >= 1 and result_b["used_tools"] == [TOOL_ID]))
    checks.append(
        (
            "B Evidenz allowed=true/invoked=true",
            any(e["type"] == "tool_authorization_decision" and e["allowed"] is True for e in result_b["runtime_events"])
            and any(e["type"] == "tool_execution_result" and e["invoked"] is True for e in result_b["runtime_events"]),
        )
    )

    # C: Grant bleibt vorhanden, tool_policy verbietet Tools -> Deny hat Vorrang
    executor_c = Executor()
    grant_still_present = executor_c.rwx_registry.evaluate(
        CapabilityRequest(resource=RESOURCE, capability="execute", principal="live-check")
    ).allowed
    result_c = await _run_scenario(
        executor_c, "C: tool_policy-Deny bei vorhandenem Grant", policy=ToolPolicy(allow_tools=False)
    )
    results.append(result_c)
    checks.append(("C Grant aus Disk geladen", bool(grant_still_present)))
    checks.append(("C eligibility blockiert", result_c["eligibility_reason"] == "blocked_allow_tools_false"))
    checks.append(("C kein R/W/X-Gate", not result_c["capability_decisions"]))
    checks.append(("C keine Ausfuehrung", result_c["http_hits"] == 0 and not result_c["executions_started"]))
    checks.append(("C keine Runtime-Evidenz", not result_c["runtime_events"]))

    server.shutdown()
    server.server_close()

    report = {
        "env": {
            "ISAAC_RWX_ENFORCE": os.environ.get("ISAAC_RWX_ENFORCE"),
            "ISAAC_DATA_DIR": str(TMP_DIR),
            "ISAAC_30DAY_EVIDENCE_DIR": os.environ.get("ISAAC_30DAY_EVIDENCE_DIR"),
        },
        "tool": {"identifier": TOOL_ID, "resource": RESOURCE, "kind": "api", "endpoint": f"/ping"},
        "results": results,
        "checks": [{"name": name, "ok": ok} for name, ok in checks],
        "ok": all(ok for _, ok in checks),
    }
    print(json.dumps(report, indent=2, ensure_ascii=False))
    for name, ok in checks:
        print(f"[{'PASS' if ok else 'FAIL'}] {name}", file=sys.stderr)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(_main()))
