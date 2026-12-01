"""Persistierte Läufe und Beleg-Export für das Dashboard (Kategorie D).

Am realen Bestand geprüft (2026-12-01, `data/isaac.db` und `data/audit.jsonl`):

  task_results(id, ts, description, result, score, iterations, provider, tags)
      89 Zeilen — **keine** Spalte für den Decision Trace.

  audit.jsonl  typ="task"        (task_id, status, score, detail, ts)
               typ="capability"  (task_id, allowed, resource, policy_source,
                                  reason, ts)
      344 task-Events, 105 capability-Events, 9 Task-IDs mit Gate-Prüfung;
      alle 89 task_results-IDs kommen in den task-Events vor.

Daraus folgt der Vertrag dieser Schicht: der Lauf kommt aus `task_results`, der
Status aus dem letzten `task`-Event, die Gate-Prüfungen aus den
`capability`-Events. Es wird **nichts** ergänzt, was nicht gespeichert ist —
fehlt ein Trace, steht `trace_vorhanden: False` im Datensatz und die UI nennt
die Lücke, statt eine 0 zu zählen.

Lesend, ohne Kernel-Import: keine Abhängigkeit zu `executor.py`, `tool_policy.py`
oder `memory.py`. Fehler beim Lesen werden als leere Liste behandelt, nie als
erfundener Zustand.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import time
from pathlib import Path

# Am Bestand gemessen: audit.jsonl schreibt die Status `created`, `running`,
# `done` und `tool_result` — **kein** `failed`. Für Läufe, die nur `created`
# und `running` haben, ist der Ausgang also nicht gespeichert. Er wird deshalb
# nicht übernommen, sondern als `status_letzter` offengelegt.
_TERMINAL = {"done", "failed", "error", "cancelled", "canceled", "aborted",
             "timeout", "rejected", "skipped"}

# Der WebSocket-Poll läuft im 0.5-s-Takt; ohne Cache würde jede Anfrage die
# 1,3 MB audit.jsonl neu parsen.
_CACHE: dict = {"key": None, "at": 0.0, "runs": []}
_CACHE_TTL = 2.0

MAX_MARKDOWN_BYTES = 512 * 1024


def _data_dir() -> Path:
    return Path(os.getenv("ISAAC_DATA_DIR") or "data")


def db_path() -> Path:
    return _data_dir() / "isaac.db"


def audit_path() -> Path:
    return _data_dir() / "audit.jsonl"


def _stat_key() -> tuple:
    key = []
    for p in (db_path(), audit_path()):
        try:
            st = p.stat()
            key.append((str(p), st.st_mtime_ns, st.st_size))
        except OSError:
            key.append((str(p), None, None))
    return tuple(key)


def _read_audit() -> tuple[dict, dict]:
    """Liest audit.jsonl einmal und liefert (status_je_task, gate_je_task)."""
    status: dict = {}
    gates: dict = {}
    path = audit_path()
    if not path.exists():
        return status, gates
    try:
        fh = path.open("r", encoding="utf-8", errors="replace")
    except OSError:
        return status, gates
    with fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
            except Exception:
                continue
            if not isinstance(event, dict):
                continue
            typ = event.get("typ")
            task_id = str(event.get("task_id") or "")
            if not task_id:
                continue
            if typ == "task":
                # Audit ist append-only und chronologisch: der letzte Status gilt.
                status[task_id] = {
                    "status": str(event.get("status") or ""),
                    "ts": str(event.get("ts") or ""),
                    "detail": str(event.get("detail") or ""),
                }
            elif typ == "capability":
                gates.setdefault(task_id, []).append({
                    "allowed": event.get("allowed") is True,
                    "policy_source": str(event.get("policy_source") or ""),
                    "resource": str(event.get("resource") or ""),
                    "reason": str(event.get("reason") or ""),
                    "ts": str(event.get("ts") or ""),
                })
    return status, gates


def _gate_trace(gates: list[dict]) -> list[dict]:
    """Baut Trace-Einträge, die das Dashboard wie echte Gate-Events liest.

    Nur die im Audit-Event vorhandenen Felder werden gesetzt. `mode` und
    `declared` fehlen dort — die UI zeigt sie damit als „unbekannt", nicht als 0.
    """
    return [
        {
            "event": "tool_execution_capability",
            "ts": g["ts"],
            "data": {
                "allowed": g["allowed"],
                "policy_source": g["policy_source"],
                "resource": g["resource"],
                "reason": g["reason"],
                "herkunft": "audit.jsonl",
            },
        }
        for g in gates
    ]


def persisted_runs(limit: int = 200) -> list[dict]:
    """Läufe aus task_results, Status und Gate-Prüfungen aus audit.jsonl."""
    key = _stat_key()
    now = time.time()
    if _CACHE["key"] == key and (now - _CACHE["at"]) < _CACHE_TTL:
        return list(_CACHE["runs"])[:limit]

    path = db_path()
    if not path.exists():
        return []
    rows: list[tuple] = []
    try:
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=2.0)
        try:
            rows = con.execute(
                "SELECT id, ts, description, result, score, iterations, provider "
                "FROM task_results ORDER BY ts DESC, rowid DESC LIMIT ?",
                (int(limit),),
            ).fetchall()
        finally:
            con.close()
    except sqlite3.Error:
        rows = []

    status_map, gate_map = _read_audit()
    runs: list[dict] = []
    for task_id, ts, description, result, score, iterations, provider in rows:
        task_id = str(task_id or "")
        if not task_id:
            continue
        audit_status = status_map.get(task_id) or {}
        gates = gate_map.get(task_id) or []
        letzter = str(audit_status.get("status") or "")
        status_final = letzter.lower() in _TERMINAL
        runs.append({
            "id": task_id,
            "erstellt": str(ts or ""),
            "status": letzter if status_final else None,
            "status_final": status_final,
            "status_letzter": letzter or None,
            "beschreibung": str(description or ""),
            "ergebnis": str(result or ""),
            "score": score,
            "iterationen": iterations,
            "provider": str(provider or ""),
            "herkunft": "task_results",
            "trace_vorhanden": bool(gates),
            "trace_quelle": "audit.jsonl" if gates else None,
            "decision_trace": _gate_trace(gates),
        })

    _CACHE.update({"key": key, "at": now, "runs": runs})
    return list(runs)[:limit]


def merge_runs(live: list[dict] | None, limit: int = 200) -> tuple[list[dict], dict]:
    """Live-Puffer zuerst; persistierte Läufe nur, wenn ihre ID nicht live ist."""
    live_list = [t for t in (live or []) if isinstance(t, dict)]
    live_ids = {str(t.get("id") or "") for t in live_list}
    merged = list(live_list)
    added = mit_trace = ohne_trace = 0
    for run in persisted_runs(limit):
        if run["id"] in live_ids:
            continue
        merged.append(run)
        added += 1
        if run["trace_vorhanden"]:
            mit_trace += 1
        else:
            ohne_trace += 1
    merged.sort(key=lambda t: str(t.get("erstellt") or ""), reverse=True)
    meta = {
        "live": len(live_list),
        "persistiert": added,
        "persistiert_mit_trace": mit_trace,
        "persistiert_ohne_trace": ohne_trace,
        "quelle": "task_results + audit.jsonl",
    }
    return merged[:limit], meta


def evidence_dir() -> Path:
    override = os.getenv("ISAAC_EVIDENCE_DIR")
    return Path(override) if override else Path("workspace") / "evidence"


def write_evidence(markdown: str, payload: dict) -> dict:
    """Schreibt das Belegblatt als .md und .json; liefert Pfade und Prüfsumme.

    Der Inhalt kommt aus der Ansicht (ein Modell, zwei Ausgaben) — hier wird
    nichts neu gerechnet, damit Datei und Bildschirm nicht auseinanderlaufen.
    """
    if not isinstance(markdown, str) or not markdown.strip():
        raise ValueError("markdown fehlt")
    raw = markdown.encode("utf-8")
    if len(raw) > MAX_MARKDOWN_BYTES:
        raise ValueError(f"markdown zu groß ({len(raw)} B > {MAX_MARKDOWN_BYTES} B)")

    target = evidence_dir()
    target.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    md_path = target / f"beleg-{stamp}.md"
    json_path = target / f"beleg-{stamp}.json"
    md_path.write_text(markdown, encoding="utf-8")
    json_path.write_text(
        json.dumps(payload if isinstance(payload, dict) else {}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return {
        "md": str(md_path),
        "json": str(json_path),
        "md_bytes": md_path.stat().st_size,
        "json_bytes": json_path.stat().st_size,
        "sha256": hashlib.sha256(raw).hexdigest(),
        "erzeugt": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
