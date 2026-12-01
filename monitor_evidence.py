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


# ── Manifest und Offline-Prüfung (Zyklus 10) ────────────────────────────────
# Der Kettenkopf deckt genau die Zeilen, die das Blatt als „Läufe mit
# Gate-Event" zeigt. Am Bestand entschieden (2026-12-01): `task_results` liefert
# `id` und `ts`, `audit.jsonl` die Zahl der Prüfungen und Verweigerungen je
# `task_id`, die Herkunft (`live` / `task_results`) steht im Datensatz. Status,
# `mode` und `declared` sind **nicht** gespeichert — sie gehören deshalb nicht
# in den Kopf; ein Kopf über erfundene Felder wäre wertlos.
MANIFEST_SCHEMA = "isaac-evidence-manifest/1"
CHAIN_FORMAT = "sha256(utf8('id|ts|checks|denied|allowed|quelle|prev')) -> hex; genesis prev=''"
CHAIN_FIELDS = ("id", "ts", "checks", "denied", "allowed", "quelle", "prev")


def chain_link(task_id: str, ts: str, checks: int, denied: int, quelle: str, prev: str) -> str:
    """Ein Glied des Kettenkopfs — dieselbe Zeichenkette wie im Browser."""
    checks = int(checks or 0)
    denied = int(denied or 0)
    allowed = max(0, checks - denied)
    raw = "|".join([str(task_id or ""), str(ts or ""), str(checks), str(denied),
                    str(allowed), str(quelle or "live"), str(prev or "")])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def chain_rows(runs) -> tuple[list[dict], str]:
    """Baut die Kette in Manifest-Reihenfolge (ts, id aufsteigend)."""
    ordered = sorted(
        (r for r in (runs or []) if isinstance(r, dict)),
        key=lambda r: (str(r.get("ts") or ""), str(r.get("id") or "")),
    )
    rows: list[dict] = []
    prev = ""
    for r in ordered:
        checks = int(r.get("checks") or 0)
        denied = int(r.get("denied") or 0)
        quelle = str(r.get("quelle") or "live")
        link = chain_link(r.get("id"), r.get("ts"), checks, denied, quelle, prev)
        rows.append({
            "id": str(r.get("id") or ""), "ts": str(r.get("ts") or ""),
            "checks": checks, "denied": denied, "allowed": max(0, checks - denied),
            "quelle": quelle, "prev_hash": prev, "hash": link,
        })
        prev = link
    return rows, prev


def _walk_chain(rows: list[dict]) -> tuple[str, list[str]]:
    """Rechnet die Manifest-Kette in ihrer eigenen Reihenfolge nach."""
    prev = ""
    problems: list[str] = []
    for i, row in enumerate(rows, 1):
        if str(row.get("prev_hash") or "") != prev:
            problems.append(f"Glied {i} ({row.get('id')}): prev_hash passt nicht zur Vorgängerkette")
        expect = chain_link(row.get("id"), row.get("ts"), row.get("checks", 0),
                            row.get("denied", 0), row.get("quelle"), prev)
        if str(row.get("hash") or "") != expect:
            problems.append(f"Glied {i} ({row.get('id')}): hash passt nicht zu den Feldern")
        prev = expect
    return prev, problems


def parse_markdown_numbers(markdown: str) -> dict:
    """Liest die Kennzahlen aus der Zählwerk-Tabelle des Belegblatts."""
    wanted = {
        "Task-Läufe sichtbar": "task_laeufe",
        "Läufe mit Gate-Event": "laeufe_mit_gate",
        "Gate-Prüfungen": "pruefungen",
        "davon verweigert": "verweigert",
        "davon erlaubt": "erlaubt",
    }
    found: dict = {}
    in_section = False
    for line in (markdown or "").splitlines():
        if line.startswith("## "):
            in_section = line[3:].strip() == "Zählwerk"
            continue
        if not in_section or not line.startswith("| "):
            continue
        cells = [c.strip() for c in line.split("|")[1:-1]]
        if len(cells) < 2:
            continue
        key = wanted.get(cells[0])
        if not key:
            continue
        try:
            found[key] = int(cells[1])
        except ValueError:
            found[key] = cells[1]
    return found


def verify_pair(markdown: str, manifest: dict, expected_persisted: int | None = None) -> dict:
    """Prüft Blatt + Manifest ohne Dashboard. Reine Funktion, kein Zustand."""
    checks: list[dict] = []

    def add(name: str, ok: bool, detail: str = "") -> bool:
        checks.append({"check": name, "ok": bool(ok), "detail": detail})
        return bool(ok)

    if not isinstance(manifest, dict):
        return {"ok": False, "checks": [{"check": "manifest", "ok": False,
                                         "detail": "kein Manifest-Objekt"}],
                "numbers": {}, "chain_head": None}

    add("schema", manifest.get("schema") == MANIFEST_SCHEMA, str(manifest.get("schema")))
    raw = (markdown or "").encode("utf-8")
    digest = hashlib.sha256(raw).hexdigest()
    add("md_sha256", digest == manifest.get("md_sha256"),
        f"Datei {digest[:12]}… · Manifest {str(manifest.get('md_sha256'))[:12]}…")
    try:
        size = int(manifest.get("bytes"))
    except (TypeError, ValueError):
        size = -1
    add("bytes", len(raw) == size, f"Datei {len(raw)} B · Manifest {size} B")

    numbers = parse_markdown_numbers(markdown)
    declared = manifest.get("kennzahlen") if isinstance(manifest.get("kennzahlen"), dict) else {}
    diffs = [f"{k}: Blatt {numbers.get(k)} ≠ Manifest {declared.get(k)}"
             for k in ("task_laeufe", "laeufe_mit_gate", "pruefungen", "verweigert", "erlaubt")
             if numbers.get(k) != declared.get(k)]
    add("zahlen_blatt_manifest", not diffs, "; ".join(diffs) or "alle fünf Kennzahlen gleich")

    rows = [r for r in (manifest.get("laeufe") or []) if isinstance(r, dict)]
    head, problems = _walk_chain(rows)
    add("kette", not problems and head == (manifest.get("chain_head") or ""),
        "; ".join(problems[:3]) or f"Kopf {head[:12]}… aus {len(rows)} Gliedern")
    add("kette_gegen_kennzahlen",
        len(rows) == declared.get("laeufe_mit_gate")
        and sum(int(r.get("checks") or 0) for r in rows) == declared.get("pruefungen")
        and sum(int(r.get("denied") or 0) for r in rows) == declared.get("verweigert")
        and sum(int(r.get("allowed") or 0) for r in rows) == declared.get("erlaubt"),
        f"{len(rows)} Glieder · {sum(int(r.get('checks') or 0) for r in rows)} Prüfungen")

    if expected_persisted is not None:
        persisted = sum(1 for r in rows if str(r.get("quelle") or "") == "task_results")
        add("server_abgleich", persisted == expected_persisted,
            f"Manifest nennt {persisted} persistierte Läufe · Server liest {expected_persisted}")

    return {"ok": all(c["ok"] for c in checks), "checks": checks,
            "numbers": numbers, "chain_head": head,
            "rows": len(rows), "bytes": len(raw), "sha256": digest}


def persisted_gate_summary(limit: int = 30) -> dict:
    """Was der Server selbst sieht: Läufe mit Gate im selben Fenster wie das Blatt."""
    runs = [r for r in persisted_runs(200) if r.get("trace_vorhanden")]
    runs = sorted(runs, key=lambda r: str(r.get("erstellt") or ""))[-limit:]
    checks = sum(len(r.get("decision_trace") or []) for r in runs)
    denied = sum(1 for r in runs for g in (r.get("decision_trace") or [])
                 if isinstance(g, dict) and g.get("allowed") is not True)
    return {
        "laeufe_mit_gate": len(runs),
        "pruefungen": checks,
        "verweigert": denied,
        "erlaubt": max(0, checks - denied),
        "ids": [str(r.get("id") or "") for r in runs],
    }


def evidence_dir() -> Path:
    override = os.getenv("ISAAC_EVIDENCE_DIR")
    return Path(override) if override else Path("workspace") / "evidence"


def write_evidence(markdown: str, payload: dict, manifest: dict | None = None,
                   verification: dict | None = None) -> dict:
    """Schreibt Belegblatt, Nutzlast und Manifest; liefert Pfade und Prüfsumme.

    Der Inhalt kommt aus der Ansicht (ein Modell, zwei Ausgaben) — hier wird
    nichts neu gerechnet, damit Datei und Bildschirm nicht auseinanderlaufen.
    Das Manifest wird vor dem Schreiben gegen das Blatt geprüft; das Ergebnis
    steht als `verification` darin, auch wenn es negativ ist.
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
    result = {
        "md": str(md_path),
        "json": str(json_path),
        "md_bytes": md_path.stat().st_size,
        "json_bytes": json_path.stat().st_size,
        "sha256": hashlib.sha256(raw).hexdigest(),
        "erzeugt": time.strftime("%Y-%m-%d %H:%M:%S"),
    }

    if isinstance(manifest, dict):
        if not isinstance(verification, dict):
            verification = verify_pair(markdown, manifest)
        stored = dict(manifest)
        stored["verification"] = {
            "geprueft_am": result["erzeugt"],
            "ok": verification["ok"],
            "checks": verification["checks"],
        }
        manifest_path = target / f"beleg-{stamp}.manifest.json"
        manifest_path.write_text(json.dumps(stored, ensure_ascii=False, indent=2), encoding="utf-8")
        result["manifest"] = str(manifest_path)
        result["manifest_bytes"] = manifest_path.stat().st_size
        result["verification"] = verification
    return result
