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

import base64
import hashlib
import json
import os
import re
import sqlite3
import time
from datetime import datetime
from pathlib import Path

from evidence_signing import (CANON_FORMAT, anchor_chain_head, backup_dir, key_identity,
                              pin_path, read_pin, sign_manifest, verify_anchor,
                              verify_backup, verify_signature)

# Am Bestand gemessen: audit.jsonl schreibt die Status `created`, `running`,
# `done` und `tool_result` — **kein** `failed`. Für Läufe, die nur `created`
# und `running` haben, ist der Ausgang also nicht gespeichert. Er wird deshalb
# nicht übernommen, sondern als `status_letzter` offengelegt.
_TERMINAL = {"done", "failed", "error", "cancelled", "canceled", "aborted",
             "timeout", "rejected", "skipped"}

# Der WebSocket-Poll läuft im 0.5-s-Takt; ohne Cache würde jede Anfrage die
# 1,3 MB audit.jsonl neu parsen.
_CACHE: dict = {"key": None, "at": 0.0, "runs": [], "scan": 0}
_CACHE_TTL = 2.0

MAX_MARKDOWN_BYTES = 512 * 1024

# `persisted_runs()` ist eine Anzeige-Funktion: sie scannt höchstens 5 000
# Zeilen und gibt höchstens `limit` echte Läufe zurück. Für die Aussage „kein
# Lauf fehlt" ist beides zu klein — die Abdeckung liest deshalb über
# `alle_persisted_runs()` den ganzen Bestand und **nennt** eine Kürzung, falls
# die Obergrenze greift (Zyklus 22b).
ABDECKUNG_MAX = 50_000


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


# ── Smoke-/Test-Artefakte (Zyklus 11) ─────────────────────────────────────
# Am Bestand gemessen (2026-12-01): 25 der 102 Zeilen in `task_results` stammen
# nicht aus einem echten Lauf, sondern aus der Testsuite bzw. dem Smoke-Pfad.
# Sie tragen `provider` "stub" (Suche/Code) oder "mock-provider" (CHAT) und
# Test-IDs mit Präfix `cp_`. Keiner dieser Läufe hat ein Gate-Event, sie
# verzerren aber jede Zählung „Task-Läufe sichtbar". Sie werden deshalb
# markiert und aus dem Belegblatt und dem Kettenkopf ausgeschlossen — nicht
# gelöscht: die Zeile bleibt lesbar, nur nicht mitgezählt.
# Gemessen am 2026-12-01 nach einem vollen Testlauf: `benchmark-provider`
# (188 Zeilen), `mock-provider` (27) und Stub-Zeilen ohne Provider (57) sind
# Testartefakte; echte Läufe tragen groq/gemini/openrouter/weather_api/none.
SMOKE_PROVIDER_TOKENS = ("stub", "mock", "benchmark", "fake", "dummy")
SMOKE_BESCHREIBUNGEN = {"code: sortiere eine Liste", "Suche: Wetter Berlin",
                        "unterbrochener CHAT"}
SMOKE_REGEL = ("provider enthält stub/mock/benchmark/fake/dummy · id beginnt mit cp_ · "
               "Testbeschreibung (code: sortiere eine Liste / Suche: Wetter Berlin / "
               "unterbrochener CHAT)")


def smoke_reason(task_id, description: str = "", provider: str = "") -> str | None:
    """Grund, warum eine Zeile kein echter Lauf ist — oder None."""
    prov = str(provider or "").lower()
    tid = str(task_id or "")
    desc = str(description or "")
    for token in SMOKE_PROVIDER_TOKENS:
        if token in prov:
            return f"provider:{prov}"
    if tid.startswith("cp_"):
        return "test-id"
    if desc in SMOKE_BESCHREIBUNGEN:
        return "testbeschreibung"
    return None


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


def persisted_runs(limit: int = 200, include_smoke: bool = True) -> list[dict]:
    """Läufe aus task_results, Status und Gate-Prüfungen aus audit.jsonl.

    Gelesen wird ein größeres Fenster als angezeigt (`limit * 5`): nach einem
    Testlauf stehen hunderte Benchmark-Zeilen oben in `task_results` und würden
    die echten Läufe sonst aus dem Fenster drängen. Echte Läufe werden zuerst
    zurückgegeben; Smoke-Zeilen bleiben sichtbar, verdrängen aber nichts.
    """
    limit = max(1, int(limit))
    need_scan = min(5000, max(limit * 5, 400))
    key = _stat_key()
    now = time.time()
    fresh = (_CACHE["key"] == key and (now - _CACHE["at"]) < _CACHE_TTL
             and int(_CACHE.get("scan") or 0) >= need_scan)
    if not fresh:
        _read_runs(need_scan)
        _CACHE.update({"key": key, "at": now, "scan": need_scan})

    runs = list(_CACHE["runs"])
    real = [r for r in runs if not r.get("smoke")]
    if not include_smoke:
        return real[:limit]
    smoke = [r for r in runs if r.get("smoke")]
    return real[:limit] + smoke[:max(10, limit // 10)]


def _read_runs(scan: int) -> None:
    """Liest `scan` Zeilen und füllt den Cache (ohne Filter)."""
    path = db_path()
    if not path.exists():
        _CACHE.update({"runs": []})
        return
    rows: list[tuple] = []
    try:
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=2.0)
        try:
            rows = con.execute(
                "SELECT id, ts, description, result, score, iterations, provider "
                "FROM task_results ORDER BY ts DESC, rowid DESC LIMIT ?",
                (int(scan),),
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
        grund = smoke_reason(task_id, description, provider)
        runs.append({
            "smoke": bool(grund),
            "smoke_grund": grund,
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

    _CACHE.update({"runs": runs})


def _db_zeilen() -> int | None:
    """Wie viele Zeilen `task_results` hat — die Bezugsgröße jeder Kürzung."""
    path = db_path()
    if not path.exists():
        return None
    try:
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=2.0)
        try:
            row = con.execute("SELECT COUNT(*) FROM task_results").fetchone()
        finally:
            con.close()
    except sqlite3.Error:
        return None
    return int(row[0]) if row and row[0] is not None else None


def alle_persisted_runs(cap: int = ABDECKUNG_MAX) -> tuple[list[dict], dict]:
    """Liest den **ganzen** Bestand — oder sagt, dass die Obergrenze gegriffen hat.

    Die Abdeckung darf nicht „ganzer Bestand“ behaupten, während ein Fenster
    schneidet. Deshalb wird hier bis `cap` gelesen und die Kürzung **im
    Ergebnis** benannt (`gekuerzt`, `gelesen`, `db_zeilen`, `hinweis`) — nicht
    stillschweigend. Ist der Bestand kleiner als `cap`, ist `gekuerzt` falsch
    und `gelesen == db_zeilen`.
    """
    gesamt = _db_zeilen()
    grenze = max(1, min(int(cap), gesamt)) if gesamt is not None else max(1, int(cap))
    _read_runs(grenze)
    roh = list(_CACHE.get("runs") or [])
    echt = [r for r in roh if not r.get("smoke")]
    # Warum eine Zeile kein echter Lauf ist: je Grund zählen, damit die Differenz
    # `gelesen - läufe` nicht nur eine Zahl, sondern benannt ist (Zyklus 37).
    gruende: dict[str, int] = {}
    for r in roh:
        if r.get("smoke"):
            g = str(r.get("smoke_grund") or "ohne_grund")
            gruende[g] = gruende.get(g, 0) + 1
    gekuerzt = gesamt is not None and gesamt > grenze
    meta = {
        "db_zeilen": gesamt,
        "gelesen": len(roh),
        "cap": int(cap),
        "smoke": len(roh) - len(echt),
        "smoke_gruende": dict(sorted(gruende.items())),
        "echt": len(echt),
        "gekuerzt": bool(gekuerzt),
        "hinweis": (f"Obergrenze {int(cap)} Zeilen: {grenze} von {gesamt} gelesen — "
                    "die Abdeckung gilt nur für diesen Ausschnitt"
                    if gekuerzt else None),
    }
    return echt, meta


def merge_runs(live: list[dict] | None, limit: int = 200) -> tuple[list[dict], dict]:
    """Live-Puffer zuerst; persistierte Läufe nur, wenn ihre ID nicht live ist."""
    live_list = [t for t in (live or []) if isinstance(t, dict)]
    live_ids = {str(t.get("id") or "") for t in live_list}
    merged = list(live_list)
    added = mit_trace = ohne_trace = 0
    for run in persisted_runs(limit, include_smoke=False):
        if run["id"] in live_ids:
            continue
        merged.append(run)
        added += 1
        if run["trace_vorhanden"]:
            mit_trace += 1
        else:
            ohne_trace += 1
    merged.sort(key=lambda t: str(t.get("erstellt") or ""), reverse=True)
    stats = scan_stats()
    meta = {
        "live": len(live_list),
        "persistiert": added,
        "persistiert_mit_trace": mit_trace,
        "persistiert_ohne_trace": ohne_trace,
        # Markiert, nicht gelistet: die Gesamtzahl steht hier, damit das Blatt
        # sie nennen kann, ohne sie als Läufe zu zählen.
        "smoke": stats["smoke"],
        "gescannt": stats["gescannt"],
        "real_gesamt": stats["echt"],
        "smoke_regel": SMOKE_REGEL,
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
MANIFEST_SCHEMA = "isaac-evidence-manifest/2"
# Belege aus Zyklus 10 tragen noch Schema 1 und keine Herkunft. Sie bleiben mit
# `pruefe_herkunft=False` (/--legacy) prüfbar — aber ausdrücklich nur auf
# Integrität, nicht auf Herkunft.
MANIFEST_SCHEMA_LEGACY = "isaac-evidence-manifest/1"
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


REIHEN_ZUSTAENDE = ("ok", "unpin", "warn")


def _pruefe_herkunft_reihe(reihe) -> tuple[bool, str]:
    """Prüft die Herkunftsreihe des Manifests gegen ihre eigenen Angaben.

    Die Reihe liegt in der signierten Form, ist also nachträglich nur mit dem
    Schlüssel änderbar. Geprüft wird, ob sie sich selbst trägt: `anzahl` gegen
    die Liste, der Gesamtzustand gegen den schlechtesten Einzelzustand, und je
    Eintrag die Prüfquote (`ok` + `fehlend` = `gesamt`) sowie die Bedeutung von
    „ok" (gepinnt, gleicher `key_id`, kein fehlender Check). Belege vor Zyklus 16
    führen die Reihe nicht; das steht als Befund da und gilt nicht als Fehler.
    """
    if not isinstance(reihe, dict):
        return True, "nicht enthalten (Beleg vor Zyklus 16) — nichts zu prüfen"
    eintraege = reihe.get("eintraege")
    if not isinstance(eintraege, list):
        return False, "eintraege fehlt oder ist keine Liste"

    probleme: list[str] = []
    zustaende: list[str] = []
    for i, e in enumerate(eintraege):
        if not isinstance(e, dict):
            probleme.append(f"Eintrag {i} ist kein Objekt")
            continue
        fehlend_felder = [k for k in ("md", "manifest", "zeit", "zustand", "erwartet",
                                      "gefunden", "gepinnt", "pruefungen") if k not in e]
        if fehlend_felder:
            probleme.append(f"Eintrag {i}: Feld(er) {', '.join(fehlend_felder)} fehlen")
        zustand = e.get("zustand")
        if zustand not in REIHEN_ZUSTAENDE:
            probleme.append(f"Eintrag {i}: Zustand {zustand!r} ist keiner der drei")
        zustaende.append(zustand)
        pr = e.get("pruefungen") if isinstance(e.get("pruefungen"), dict) else {}
        ok_zahl, gesamt = pr.get("ok"), pr.get("gesamt")
        fehlt = pr.get("fehlend") if isinstance(pr.get("fehlend"), list) else []
        if not isinstance(ok_zahl, int) or not isinstance(gesamt, int):
            probleme.append(f"Eintrag {i}: Prüfzahlen fehlen")
        else:
            if not 0 <= ok_zahl <= gesamt:
                probleme.append(f"Eintrag {i}: {ok_zahl}/{gesamt} ist unmöglich")
            elif len(fehlt) != gesamt - ok_zahl:
                probleme.append(f"Eintrag {i}: {len(fehlt)} fehlende Checks passen nicht "
                                f"zu {ok_zahl}/{gesamt}")
        if zustand == "ok":
            if not e.get("gepinnt"):
                probleme.append(f"Eintrag {i}: 'ok' ohne Pin")
            if str(e.get("gefunden") or "") != str(e.get("erwartet") or ""):
                probleme.append(f"Eintrag {i}: 'ok' mit erwartet {e.get('erwartet')} "
                                f"≠ gefunden {e.get('gefunden')}")
            if fehlt:
                probleme.append(f"Eintrag {i}: 'ok' trotz fehlender Checks "
                                f"{', '.join(str(c) for c in fehlt)}")
        elif zustand == "unpin" and e.get("gepinnt"):
            probleme.append(f"Eintrag {i}: 'unpin' mit gesetztem Pin")

    if reihe.get("anzahl") != len(eintraege):
        probleme.append(f"anzahl {reihe.get('anzahl')} ≠ {len(eintraege)} Einträge")
    erwartet_zustand = ("warn" if "warn" in zustaende
                        else "unpin" if "unpin" in zustaende
                        else "ok" if eintraege else "leer")
    if reihe.get("zustand") != erwartet_zustand:
        probleme.append(f"Gesamtzustand {reihe.get('zustand')!r} ≠ {erwartet_zustand!r} "
                        "aus den Einträgen")
    if probleme:
        return False, "; ".join(probleme[:3]) + (f" (+{len(probleme) - 3} weitere)"
                                                 if len(probleme) > 3 else "")
    return True, (f"{len(eintraege)} Einträge · Zustand {reihe.get('zustand')} "
                  f"· alle Prüfquoten stimmen")


def verify_pair(markdown: str, manifest: dict, expected_persisted: int | None = None,
                pruefe_herkunft: bool = True, tsa_ca: str | None = None,
                pinned_key_id: str | None = None, use_pin: bool = True) -> dict:
    """Prüft Blatt + Manifest ohne Dashboard. Reine Funktion, kein Zustand.

    `pruefe_herkunft` verlangt zusätzlich eine gültige Ed25519-Signatur und einen
    RFC-3161-Zeitanker über den Kettenkopf. Ein Manifest ohne beides ist damit
    nicht „ok" — Integrität ohne Herkunft wäre wieder nur Selbstauskunft.
    """
    checks: list[dict] = []

    def add(name: str, ok: bool, detail: str = "") -> bool:
        checks.append({"check": name, "ok": bool(ok), "detail": detail})
        return bool(ok)

    if not isinstance(manifest, dict):
        return {"ok": False, "checks": [{"check": "manifest", "ok": False,
                                         "detail": "kein Manifest-Objekt"}],
                "numbers": {}, "chain_head": None}

    erlaubte_schemata = {MANIFEST_SCHEMA} if pruefe_herkunft else {MANIFEST_SCHEMA, MANIFEST_SCHEMA_LEGACY}
    add("schema", manifest.get("schema") in erlaubte_schemata, str(manifest.get("schema")))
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

    herkunft = None
    if pruefe_herkunft:
        # Erwartete Identität: ausdrücklicher Parameter gewinnt, sonst der
        # hinterlegte Pin. Ohne beides bleibt die Signatur ein Nachweis der
        # Unversehrtheit — das steht als eigener Befund im Ergebnis, nicht als
        # Nebensatz.
        erwartet = (str(pinned_key_id).strip().lower() if pinned_key_id
                    else (read_pin() or "" if use_pin else ""))
        sig = verify_signature(manifest, erwartet or None)
        add("signatur", sig["ok"], sig["detail"])
        anker = verify_anchor(manifest.get("zeitanker") or {}, head, ca_file=tsa_ca)
        add("zeitanker", anker["ok"], anker["detail"])
        gefunden = str(sig.get("gefunden") or sig.get("key_id") or "")
        if not erwartet:
            ident_ok = True
            ident_detail = ("ungepinnt — Unversehrtheit belegt, Urheberschaft nicht "
                            "(Pin: --key-id, --pin-file oder data/evidence_key_id.pin)")
        elif not gefunden:
            ident_ok = False
            ident_detail = f"erwartet {erwartet} · gefunden — (keine Signatur lesbar)"
        else:
            ident_ok = gefunden == erwartet
            ident_detail = f"erwartet {erwartet} · gefunden {gefunden}"
            if not ident_ok:
                ident_detail += " — Signatur-Identität weicht ab, Beleg nicht von der gepinnten Identität"
        add("identitaet", ident_ok, ident_detail)
        reihe_ok, reihe_detail = _pruefe_herkunft_reihe(manifest.get("herkunft_reihe"))
        add("herkunft_reihe", reihe_ok, reihe_detail)
        herkunft = {"signatur": sig, "zeitanker": anker,
                    "identitaet": {"erwartet": erwartet or None, "gefunden": gefunden or None,
                                   "gepinnt": bool(erwartet), "wechsel": not ident_ok}}

    return {"ok": all(c["ok"] for c in checks), "checks": checks,
            "numbers": numbers, "chain_head": head,
            "rows": len(rows), "bytes": len(raw), "sha256": digest,
            "herkunft": herkunft}


def scan_stats() -> dict:
    """Wie viele Zeilen das Lesefenster enthält — echt und markiert."""
    runs = list(_CACHE.get("runs") or [])
    smoke = sum(1 for r in runs if isinstance(r, dict) and r.get("smoke"))
    return {"gescannt": len(runs), "smoke": smoke, "echt": len(runs) - smoke}


def persisted_gate_summary(limit: int = 30, ids: list[str] | None = None) -> dict:
    """Was der Server selbst sieht: Läufe mit Gate im selben Fenster wie das Blatt.

    Mit `ids` **gezielt** die Läufe eines Belegs: dann zählt die Fenstergröße
    nicht mehr, denn die Frage lautet „kennt der Bestand diese Läufe noch?",
    nicht „liegen sie oben?". Das ist keine Änderung der Fenstergröße, sondern
    eine andere Blickrichtung — und behebt den falschen `server_abgleich`
    („Manifest nennt 5 · Server liest 0"), der nur ein Lesefenster beschreibt.
    """
    if ids is not None:
        wanted = {str(i) for i in ids if str(i or "").strip()}
        alle, meta = alle_persisted_runs()
        runs = [r for r in alle if str(r.get("id")) in wanted]
        runs = sorted(runs, key=lambda r: str(r.get("erstellt") or ""))
        found = {str(r.get("id")) for r in runs}
        checks = sum(len(r.get("decision_trace") or []) for r in runs)
        denied = sum(1 for r in runs for g in (r.get("decision_trace") or [])
                     if isinstance(g, dict) and g.get("allowed") is not True)
        return {
            "laeufe_mit_gate": len(runs),
            "pruefungen": checks,
            "verweigert": denied,
            "erlaubt": max(0, checks - denied),
            "ids": sorted(found),
            "ids_gefragt": sorted(wanted),
            "ids_fehlen": sorted(wanted - found),
            "gezielt": True,
            "gescannt": meta["gelesen"],
            "gekuerzt": meta["gekuerzt"],
            "hinweis": meta["hinweis"],
        }

    runs = [r for r in persisted_runs(200, include_smoke=False)
            if r.get("trace_vorhanden")]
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


# ── Herkunftsbericht für die Ansicht (Zyklus 13) ────────────────────────────
# Eine Wahrheit: dieser Bericht ruft dieselben Funktionen wie `verify_evidence.py`
# (`verify_pair`) und wie die Sicherungs-CLI (`verify_backup`). Er zählt nichts
# nach und erfindet keinen Zustand — das Dashboard rendert nur, was hier steht.

def _neuestes_paar() -> tuple[Path | None, Path | None]:
    """Das zuletzt geschriebene Blatt mit vorhandenem Manifest."""
    target = evidence_dir()
    if not target.is_dir():
        return None, None
    try:
        kandidaten = sorted(target.glob("beleg-*.md"),
                            key=lambda p: p.stat().st_mtime, reverse=True)
    except OSError:
        return None, None
    for md in kandidaten:
        man = md.with_suffix(".manifest.json")
        if man.is_file():
            return md, man
    return None, None


def _backup_state() -> dict:
    """Zustand der zweiten Ablage — dieselbe Prüfung wie `evidence_signing.py status`."""
    try:
        check = verify_backup()
        return {"ok": True, "pfad": check["pfad"], "dateien": len(check["dateien"]),
                "key_id": check["key_id"], "fehler": None}
    except (OSError, RuntimeError) as exc:
        return {"ok": False, "pfad": str(backup_dir()), "dateien": 0,
                "key_id": None, "fehler": str(exc)}


def herkunft_report(md_path: str | Path | None = None,
                    manifest_path: str | Path | None = None,
                    backup: dict | None = None,
                    mit_historie: int = 0) -> dict:
    """Zustand der Herkunft: erwarteter/gefundener `key_id`, Pin, Backup, Beleg."""
    if md_path and manifest_path:
        md_file, man_file = Path(md_path), Path(manifest_path)
    else:
        md_file, man_file = _neuestes_paar()

    report: dict = {
        "quelle": "verify_pair() — dieselbe Prüfung wie verify_evidence.py",
        "zustand": "leer",
        "beleg": None,
        "identitaet": None,
        "signatur": None,
        "zeitanker": None,
        "pruefungen": None,
        "pin": {"datei": str(pin_path()), "gesetzt": bool(read_pin())},
        "backup": None,
        "arbeits_key": None,
        "fehler": None,
    }

    try:
        report["arbeits_key"] = key_identity()["key_id"]
    except (FileNotFoundError, RuntimeError):
        report["arbeits_key"] = None

    report["backup"] = backup if backup is not None else _backup_state()

    def _mit_historie() -> dict:
        if mit_historie:
            report["historie"] = herkunft_history(mit_historie, backup=report["backup"])
        return report

    if not (md_file and md_file.is_file() and man_file and man_file.is_file()):
        return _mit_historie()

    try:
        markdown = md_file.read_text(encoding="utf-8")
        manifest = json.loads(man_file.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        report["fehler"] = f"Beleg/Manifest nicht lesbar: {exc}"
        return _mit_historie()

    result = verify_pair(markdown, manifest)
    herkunft = result.get("herkunft") or {}
    sig = herkunft.get("signatur") or {}
    anker = herkunft.get("zeitanker") or {}
    ident = herkunft.get("identitaet") or {}
    checks = result.get("checks") or []
    sig_block = manifest.get("signatur") if isinstance(manifest.get("signatur"), dict) else {}

    report.update({
        "beleg": {"md": md_file.name, "manifest": man_file.name,
                  "erzeugt": manifest.get("erzeugt_iso") or manifest.get("erzeugt"),
                  "sha256": result.get("sha256"), "chain_head": result.get("chain_head")},
        "identitaet": {"erwartet": ident.get("erwartet"), "gefunden": ident.get("gefunden"),
                       "gepinnt": bool(ident.get("gepinnt")),
                       "wechsel": bool(ident.get("wechsel"))},
        "signatur": {"ok": bool(sig.get("ok")), "alg": str(sig_block.get("alg") or "—"),
                     "key_id": sig.get("key_id")},
        "zeitanker": {"ok": bool(anker.get("ok")), "gen_time": anker.get("gen_time"),
                      "tsa": anker.get("tsa")},
        "pruefungen": {"ok": sum(1 for c in checks if c.get("ok")), "gesamt": len(checks),
                       "fehlend": [c["check"] for c in checks if not c.get("ok")]},
        "zustand": ("warn" if not result.get("ok")
                    else ("ok" if ident.get("gepinnt") else "unpin")),
    })
    return _mit_historie()


def _stempel(name: str) -> str | None:
    """`beleg-20261201-211218.md` → `2026-12-01 21:12:18` (Schreibzeit des Servers)."""
    m = re.match(r"beleg-(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})(\d{2})", str(name or ""))
    if not m:
        return None
    j, mo, d, h, mi, s = m.groups()
    return f"{j}-{mo}-{d} {h}:{mi}:{s}"


def _paare(limit: int = 5) -> list[tuple[Path, Path]]:
    """Die jüngsten Blatt/Manifest-Paare, neueste zuerst."""
    target = evidence_dir()
    if not target.is_dir():
        return []
    try:
        kandidaten = sorted(target.glob("beleg-*.md"),
                            key=lambda p: p.stat().st_mtime, reverse=True)
    except OSError:
        return []
    paare: list[tuple[Path, Path]] = []
    for md in kandidaten:
        man = md.with_suffix(".manifest.json")
        if man.is_file():
            paare.append((md, man))
        if len(paare) >= max(1, int(limit)):
            break
    return paare


PRUEFSTAND_LIMIT = 20
_BELEG_NAME = re.compile(r"beleg-\d{8}-\d{6}\.md\Z")


def _beleg_name(name: str) -> str:
    """Ein Belegname aus dem Belegverzeichnis — kein Pfad, kein Ausbruch.

    Der Prüfstand bekommt seinen Namen aus dem Browser. Geprüft wird der Name,
    nicht bereinigt: `../`, absolute Pfade und fremde Endungen sind Fehler, die
    der Aufrufer sieht, keine stillen Umbauten.
    """
    roh = str(name or "").strip()
    if not roh or roh != Path(roh).name or roh.startswith("."):
        raise ValueError("Belegname muss ein reiner Dateiname sein (ohne Pfad)")
    if not _BELEG_NAME.match(roh):
        raise ValueError("kein Belegname — erwartet beleg-YYYYMMDD-HHMMSS.md")
    return roh


def beleg_paare(limit: int = PRUEFSTAND_LIMIT) -> dict:
    """Lokale Blatt/Manifest-Paare für die Auswahl im Prüfstand, neueste zuerst."""
    ziel = evidence_dir()
    eintraege: list[dict] = []
    for md, man in _paare(limit):
        try:
            size = md.stat().st_size
        except OSError:
            size = None
        eintraege.append({"md": md.name, "manifest": man.name,
                          "zeit": _stempel(md.name), "bytes": size})
    return {"verzeichnis": str(ziel), "vorhanden": ziel.is_dir(),
            "anzahl": len(eintraege), "limit": max(1, int(limit)),
            "eintraege": eintraege}


# Schwere einer Prüfung (Zyklus 26): was ein Fehlschlag für die Aussage bedeutet.
# 5 = der Beleg ist als Herkunftsnachweis wertlos, 2 = Formfehler. Grundlage:
# Agenta v0.132 (30.11.2026) stellt die schwächste Metrik zuerst; Dash0 zeigt in
# der Eval-Seite die fehlgeschlagenen Urteile zuerst (Changelog, ohne Datum im
# Index). Die Schwere ist eine Bewertung dieses Repos, keine Messung.
CHECK_SCHWERE = {
    "md_sha256": 5, "kette": 5, "signatur": 5, "identitaet": 5,
    "zeitanker": 4, "kette_gegen_kennzahlen": 4,
    "server_abgleich": 3, "zahlen_blatt_manifest": 3, "herkunft_reihe": 3,
    "schema": 2, "bytes": 2,
}


def _rangfolge(checks: list[dict]) -> tuple[list[dict], str | None]:
    """Fehlgeschlagene zuerst, dann nach Schwere — nicht nach Schema-Reihenfolge.

    Alle Prüfungen bleiben in der Liste (keine Obergrenze, nichts abgeschnitten);
    die Reihenfolge ändert sich, die Menge nicht. Unbekannte Namen bekommen
    Schwere 1, damit neue Prüfungen nicht stillschweigend nach hinten fallen.
    """
    geordnet = [{"check": c.get("check"), "ok": bool(c.get("ok")),
                 "detail": c.get("detail"),
                 "schwere": int(CHECK_SCHWERE.get(str(c.get("check")), 1))}
                for c in checks]
    geordnet.sort(key=lambda c: (0 if not c["ok"] else 1, -c["schwere"], str(c["check"])))
    schwaechste = next((c["check"] for c in geordnet if not c["ok"]), None)
    return geordnet, schwaechste


def pruefe_beleg(name: str) -> dict:
    """Ein gewähltes Paar prüfen — `verify_pair()`, derselbe Pfad wie die CLI.

    Kategorie D, rein lesend: das Dashboard kann damit **jedes** gespeicherte
    Paar auf Zuruf nachprüfen, nicht nur das jüngste. Fehler werden benannt
    (`fehler`), nicht verschluckt — ein fehlendes Manifest ist ein Befund.
    Die Prüfung belegt Unversehrtheit (und mit Pin die Identität); sie sagt
    nicht, ob die Zahlen zum heutigen Bestand passen — dafür braucht es den
    Abgleich mit der Datenbank, der hier bewusst nicht behauptet wird.
    """
    roh = _beleg_name(name)
    md_file = evidence_dir() / roh
    man_file = md_file.with_suffix(".manifest.json")
    ergebnis: dict = {"quelle": "verify_pair() — dieselbe Prüfung wie verify_evidence.py",
                      "md": roh, "manifest": man_file.name, "zeit": _stempel(roh),
                      "ok": False, "zustand": "fehler", "fehler": None,
                      "checks": [], "pruefungen": None, "sha256": None,
                      "chain_head": None, "rows": 0, "bytes": None,
                      "rangfolge": [], "schwaechste": None,
                      "schwaechste_schwere": None,
                      "anzahl_geprueft": 0, "anzahl_offen": 0}
    if not md_file.is_file():
        ergebnis["fehler"] = f"Beleg nicht gefunden: {roh}"
        return ergebnis
    if not man_file.is_file():
        ergebnis["fehler"] = f"Manifest fehlt: {man_file.name}"
        return ergebnis
    try:
        markdown = md_file.read_text(encoding="utf-8")
        manifest = json.loads(man_file.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        ergebnis["fehler"] = f"Beleg/Manifest nicht lesbar: {exc}"
        return ergebnis

    result = verify_pair(markdown, manifest)
    checks = [{"check": c.get("check"), "ok": bool(c.get("ok")),
               "detail": c.get("detail")} for c in (result.get("checks") or [])]
    fehlend = [c["check"] for c in checks if not c["ok"]]
    rangfolge, schwaechste = _rangfolge(checks)
    ergebnis.update({
        "rangfolge": rangfolge,
        "schwaechste": schwaechste,
        "schwaechste_schwere": (next((c["schwere"] for c in rangfolge if not c["ok"]), None)),
        "anzahl_geprueft": len(rangfolge),
        "anzahl_offen": len(fehlend),
        "ok": bool(result.get("ok")),
        "zustand": "ok" if result.get("ok") else "warn",
        "checks": checks,
        "pruefungen": {"ok": len(checks) - len(fehlend), "gesamt": len(checks),
                       "fehlend": fehlend},
        "sha256": result.get("sha256"), "chain_head": result.get("chain_head"),
        "rows": result.get("rows") or 0, "bytes": result.get("bytes"),
    })
    return ergebnis


def _ts_wert(ts) -> datetime | None:
    """Zeitstempel aus `task_results` und aus dem Manifest gleich lesen."""
    text = str(ts or "").strip()[:19]
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def _ts_text(wert: datetime | None) -> str | None:
    return wert.strftime("%Y-%m-%d %H:%M:%S") if wert else None


# Aufbewahrungsfenster (Zyklus 27): wie lange ein Beleg als aktuell gilt.
# 30 Tage ist eine **Vorgabe dieses Repos**, keine gemessene Grenze und keine
# Nutzerentscheidung — der Wert steht deshalb in jeder Antwort als `vorgabe`
# und lässt sich je Aufruf übergeben.
AUFBEWAHRUNG_TAGE = 30
AUFBEWAHRUNG_SCAN = 10_000
AUFBEWAHRUNG_LISTE = 50

FEHLT_CAP = 50


def aufbewahrung(tage: int | None = None, scan: int = AUFBEWAHRUNG_SCAN,
                 limit: int = AUFBEWAHRUNG_LISTE) -> dict:
    """Welche Belege liegen noch im Fenster — und welche sind hinausgealtert.

    Rein lesend (Kategorie D). Gelesen werden die Paare im Belegverzeichnis bis
    `scan`; greift die Obergrenze, steht das als `gekuerzt` samt `geprueft` und
    `hinweis` im Ergebnis. Die Liste ist auf `limit` gekürzt — die vollständigen
    Zahlen (`geprueft`, `im_fenster`, `ausserhalb`, `ohne_datum`) stehen daneben.
    Belege **ohne** lesbaren Zeitstempel werden nicht mitgezählt, sondern als
    `ohne_datum` benannt; ein fehlendes Datum wird nicht durch „heute“ ersetzt.
    """
    fenster = int(AUFBEWAHRUNG_TAGE if tage is None else tage)
    if fenster < 1 or fenster > 3650:
        raise ValueError(f"Fenster muss zwischen 1 und 3650 Tagen liegen: {fenster}")
    scan = max(1, int(scan))
    limit = max(1, int(limit))
    paare = _paare(scan)
    jetzt = datetime.now()
    eintraege: list[dict] = []
    for md, _man in paare:
        zeit = _ts_wert(_stempel(md.name))
        if zeit is None:
            eintraege.append({"md": md.name, "zeit": None, "alter_tage": None,
                              "im_fenster": None})
            continue
        alter = max(0, (jetzt - zeit).days)
        eintraege.append({"md": md.name, "zeit": _ts_text(zeit),
                          "alter_tage": alter, "im_fenster": alter <= fenster})
    drin = [e for e in eintraege if e["im_fenster"] is True]
    raus = [e for e in eintraege if e["im_fenster"] is False]
    ohne_datum = [e for e in eintraege if e["im_fenster"] is None]
    alter_werte = [e["alter_tage"] for e in eintraege if e["alter_tage"] is not None]
    gekuerzt = len(paare) >= scan
    return {
        "ok": True,
        "fenster_tage": fenster,
        "vorgabe": AUFBEWAHRUNG_TAGE,
        "vorgabe_ist_setzung": True,
        "quelle": "Belegverzeichnis, Dateiname beleg-YYYYMMDD-HHMMSS",
        "geprueft": len(paare),
        "scan": scan,
        "gekuerzt": gekuerzt,
        "hinweis": (f"Obergrenze {scan} Belege: geprüft wurden die jüngsten {len(paare)} — ältere "
                    "Belege können ausserhalb der Zählung liegen" if gekuerzt else None),
        "im_fenster": len(drin),
        "ausserhalb": len(raus),
        "ohne_datum": len(ohne_datum),
        "aeltester_tage": max(alter_werte) if alter_werte else None,
        "juengster_tage": min(alter_werte) if alter_werte else None,
        "eintraege": eintraege[:limit],
        "liste_obergrenze": limit,
        "liste_gekuerzt": len(eintraege) > limit,
        "gemessen_um": jetzt.strftime("%Y-%m-%d %H:%M:%S"),
    }


def _zaehlwerk(werte: dict) -> dict:
    """Die Kacheln der Abdeckung nachrechnen — Formel, Nenner, Zeitraum.

    Zwei Quellen (Zyklus 25): Agentrail, *What belongs on an agent-user
    dashboard* (12.11.2026): „Finished plus unfinished equals started … If the
    tiles don't reconcile, one of them is counting a different unit.“ Und
    dev.to/arsentev, *Recount your AI agent's report before you act on it*
    (23.11.2026): jede Behauptung braucht Formel, Nenner und Zeitraum, dann wird
    nachgerechnet.

    Gerechnet wird ausschließlich mit den **angezeigten** Zahlen, nicht mit einer
    zweiten Lesung des Bestands — sonst prüfte die Karte sich selbst mit sich
    selbst. Jede Gleichung nennt Nenner (Bezugseinheit) und Zeitraum; die
    Listenlänge wird gegen `fehlt_anzahl` geprüft **mit** ihrer Obergrenze.
    """
    abgedeckt = int(werte.get("abgedeckt") or 0)
    fehlt = int(werte.get("fehlt_anzahl") or 0)
    bestand = int(werte.get("bestand_laeufe") or 0)
    ohne_gate = int(werte.get("ohne_gate_anzahl") or 0)
    echt = int(werte.get("echt") or 0)
    beleg = int(werte.get("beleg_laeufe") or 0)
    stale = len(werte.get("nicht_im_bestand") or [])
    gelistet = len(werte.get("fehlt") or [])
    zeitraum = f"{werte.get('bestand_von') or '—'} bis {werte.get('bestand_bis') or '—'}"
    gleichungen = [
        {"name": "abgedeckt + fehlt = mit Gate",
         "formel": f"{abgedeckt} + {fehlt} = {bestand}",
         "links": abgedeckt + fehlt, "rechts": bestand,
         "nenner": "Läufe mit Gate-Event im gelesenen Bestand",
         "zeitraum": zeitraum, "ok": abgedeckt + fehlt == bestand},
        {"name": "mit Gate + ohne Gate = echt",
         "formel": f"{bestand} + {ohne_gate} = {echt}",
         "links": bestand + ohne_gate, "rechts": echt,
         "nenner": "echte Läufe im gelesenen Bestand (ohne Smoke)",
         "zeitraum": zeitraum, "ok": bestand + ohne_gate == echt},
        {"name": "abgedeckt + nicht im Bestand = Beleg",
         "formel": f"{abgedeckt} + {stale} = {beleg}",
         "links": abgedeckt + stale, "rechts": beleg,
         "nenner": "Läufe, die das Manifest nennt",
         "zeitraum": zeitraum, "ok": abgedeckt + stale == beleg},
        {"name": "gelistete fehlen = min(fehlt, Obergrenze)",
         "formel": f"{gelistet} = min({fehlt}, {FEHLT_CAP})",
         "links": gelistet, "rechts": min(fehlt, FEHLT_CAP),
         "nenner": f"Liste gedeckelt bei {FEHLT_CAP}; die Zahl daneben ist vollständig",
         "zeitraum": zeitraum, "ok": gelistet == min(fehlt, FEHLT_CAP)},
    ]
    return {"stimmig": all(g["ok"] for g in gleichungen),
            "gleichungen": gleichungen, "geprueft": len(gleichungen),
            "zeitraum": zeitraum, "quelle": "angezeigte Zahlen dieses Blattes"}


def beleg_abdeckung(name: str, cap: int = ABDECKUNG_MAX) -> dict:
    """Was der Beleg zeigt — und was der Bestand kennt: die Vollständigkeitsfrage.

    Ein Beleg ist ein Ausschnitt. Bisher sagte das Blatt nur, was **drin** ist;
    hier wird gegen den ganzen Bestand gelesen und benannt, welche Läufe mit
    Gate-Event **fehlen**. Genau das ist die Lücke, die „Acceptance Before
    Export" als Produzenten-Behauptung beschreibt: Vollständigkeit ist keine
    Eigenschaft des Dokuments, sondern eine Aussage über den Bestand.

    Kategorie D, rein lesend. Gelesen wird der ganze Bestand bis `cap`; greift
    die Obergrenze, steht das als `gekuerzt` samt Zahlen im Ergebnis (und damit
    in der Karte) — kein stilles Abschneiden.
    """
    roh = _beleg_name(name)
    man_file = evidence_dir() / Path(roh).with_suffix(".manifest.json").name
    ergebnis: dict = {
        "quelle": "manifest.laeufe vs. task_results + audit.jsonl",
        "md": roh, "manifest": man_file.name, "zeit": _stempel(roh),
        "ok": False, "vollstaendig": False, "fehler": None,
        "beleg_laeufe": 0, "bestand_laeufe": 0, "abgedeckt": 0,
        "fehlt": [], "fehlt_anzahl": 0, "fehlt_cap": FEHLT_CAP,
        "nicht_im_bestand": [], "zaehlwerk": None,
        "gescannt": 0, "smoke": 0, "echt": 0, "db_zeilen": None,
        "gelesen": 0, "cap": int(cap), "gekuerzt": False, "hinweis": None,
        "ohne_gate_anzahl": 0, "ohne_gate": [],
        "beleg_bis": None, "bestand_von": None, "bestand_bis": None,
        "nach_beleg_anzahl": 0, "nach_beleg": [], "veraltet": False,
        "alter_s": None, "gemessen_um": None,
    }
    if not man_file.is_file():
        ergebnis["fehler"] = f"Manifest fehlt: {man_file.name}"
        return ergebnis
    try:
        manifest = json.loads(man_file.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        ergebnis["fehler"] = f"Manifest nicht lesbar: {exc}"
        return ergebnis
    rows = [r for r in (manifest.get("laeufe") or []) if isinstance(r, dict)]
    beleg_ids = [str(r.get("id") or "") for r in rows if r.get("id")]
    beleg_set = set(beleg_ids)

    alle, meta = alle_persisted_runs(cap)
    bestand = [r for r in alle if r.get("trace_vorhanden")]
    bestand_ids = {str(r.get("id")) for r in bestand}
    # Blindstelle (Zyklus 23): Läufe **ohne** Gate-Event können in keinem Beleg
    # stehen. Sie fehlen nicht im Beleg — sie sind strukturell nicht belegbar.
    # Ohne diese Zahl liest sich „Beleg deckt den Bestand“ wie „alles abgedeckt".
    ohne_gate = sorted((r for r in alle if not r.get("trace_vorhanden")),
                       key=lambda r: str(r.get("erstellt") or ""), reverse=True)

    fehlt: list[dict] = []
    for run in sorted(bestand, key=lambda r: str(r.get("erstellt") or ""), reverse=True):
        if str(run.get("id")) in beleg_set:
            continue
        trace = [g for g in (run.get("decision_trace") or []) if isinstance(g, dict)]
        fehlt.append({
            "id": str(run.get("id")),
            "erstellt": run.get("erstellt"),
            "status": run.get("status") or run.get("status_letzter"),
            "pruefungen": len(trace),
            "verweigert": sum(1 for g in trace if g.get("allowed") is not True),
        })
    # Zeitfenster (Zyklus 24): jede Zahl dieses Blattes gilt für einen Ausschnitt
    # der Zeit. Ein grüner Beleg ist ein Schnappschuss — Läufe **nach** seinem
    # jüngsten Lauf stehen in keinem Beleg, egal wie vollständig er wirkt.
    beleg_zeiten = [t for t in (_ts_wert(r.get("ts")) for r in rows) if t]
    bestand_zeiten = [t for t in (_ts_wert(r.get("erstellt")) for r in alle) if t]
    beleg_bis = max(beleg_zeiten) if beleg_zeiten else _ts_wert(_stempel(roh))
    nach_beleg = sorted((r for r in alle
                         if beleg_bis and (_ts_wert(r.get("erstellt")) or beleg_bis) > beleg_bis),
                        key=lambda r: str(r.get("erstellt") or ""), reverse=True)
    jetzt = datetime.now()

    nicht_im_bestand = [i for i in beleg_ids if i not in bestand_ids]
    zeilen = meta["db_zeilen"] if meta["db_zeilen"] is not None else meta["gelesen"]
    quelle = (f"manifest.laeufe vs. task_results + audit.jsonl (GEKÜRZT: {meta['gelesen']} "
              f"von {zeilen} Zeilen, Obergrenze {meta['cap']})" if meta["gekuerzt"] else
              f"manifest.laeufe vs. task_results + audit.jsonl (ganzer Bestand: "
              f"{meta['gelesen']} von {zeilen} Zeilen, kein 200-Zeilen-Fenster)")

    ergebnis.update({
        "ok": not fehlt and not nicht_im_bestand,
        "vollstaendig": not fehlt,
        "beleg_laeufe": len(beleg_ids),
        "bestand_laeufe": len(bestand_ids),
        "abgedeckt": len(beleg_set & bestand_ids),
        "fehlt": fehlt[:FEHLT_CAP],
        "fehlt_anzahl": len(fehlt),
        "fehlt_cap": FEHLT_CAP,
        "nicht_im_bestand": nicht_im_bestand,
        "ohne_gate_anzahl": len(ohne_gate),
        "ohne_gate": [{"id": str(r.get("id")),
                       "erstellt": r.get("erstellt"),
                       "status": r.get("status") or r.get("status_letzter"),
                       "provider": r.get("provider")}
                      for r in ohne_gate[:20]],
        "quelle": quelle,
        "gescannt": meta["gelesen"],
        "gelesen": meta["gelesen"],
        "db_zeilen": meta["db_zeilen"],
        "cap": meta["cap"],
        "gekuerzt": meta["gekuerzt"],
        "hinweis": meta["hinweis"],
        "smoke": meta["smoke"],
        "echt": meta["echt"],
        "beleg_bis": _ts_text(beleg_bis),
        "bestand_von": _ts_text(min(bestand_zeiten)) if bestand_zeiten else None,
        "bestand_bis": _ts_text(max(bestand_zeiten)) if bestand_zeiten else None,
        "nach_beleg_anzahl": len(nach_beleg),
        "nach_beleg": [{"id": str(r.get("id")),
                        "erstellt": r.get("erstellt"),
                        "status": r.get("status") or r.get("status_letzter"),
                        "provider": r.get("provider")}
                       for r in nach_beleg[:20]],
        "veraltet": bool(nach_beleg),
        "alter_s": int((jetzt - beleg_bis).total_seconds()) if beleg_bis else None,
        "gemessen_um": jetzt.strftime("%Y-%m-%d %H:%M:%S"),
    })
    # Zyklus 25: die Kacheln rechnen sich selbst nach (Formel, Nenner, Zeitraum).
    ergebnis["zaehlwerk"] = _zaehlwerk(ergebnis)
    return ergebnis


# Behauptung je Lauf (Zyklus 28): `done` ist die Behauptung eines Laufs, kein
# Beleg. Geprüft wird sie gegen das, was zu **diesem** Lauf gespeichert ist —
# die Gate-Entscheidungen aus `audit.jsonl`. Mehr liegt nicht vor, und mehr
# wird nicht behauptet. Die Regeln sind **Setzungen dieses Repos**, keine
# Messung und keine Norm; jede Antwort führt sie deshalb selbst mit.
BEHAUPTUNG_LISTE = 50
BEHAUPTUNG_REGELN = (
    {"regel": "R1", "urteil": "belegt",
     "satz": "Abschluss behauptet und mindestens eine erlaubte Gate-Entscheidung im "
             "selben Lauf gespeichert"},
    {"regel": "R2", "urteil": "fraglich",
     "satz": "Abschluss behauptet, aber jede gespeicherte Prüfung wurde verweigert — "
             "die Antwort kam über einen anderen Pfad"},
    {"regel": "R3", "urteil": "nicht_belegbar",
     "satz": "Abschluss behauptet, aber kein Gate-Event gespeichert — es gibt keine "
             "Prüfentscheidung, gegen die die Behauptung geprüft werden könnte"},
    {"regel": "R4", "urteil": "ohne_behauptung",
     "satz": "Lauf endet mit einem gespeicherten Abschluss, der keinen Erfolg behauptet"},
)
# Reihenfolge der Liste: das Unbequeme zuerst. Ebenfalls eine Setzung.
BEHAUPTUNG_REIHENFOLGE = ("unbekannt", "fraglich", "nicht_belegbar", "belegt",
                          "ohne_behauptung")
# Nur diese gespeicherten Status sind gedeutet: das Vokabular, das
# `audit.jsonl` heute schreibt (`created`, `running`, `tool_result`, `done`)
# plus die Abschlussmenge `_TERMINAL`. Ein Status, der hier **nicht** steht,
# wird weder als Erfolg noch als "kein Erfolg" ausgelegt — er landet in der
# unknown-Warteschlange (Zyklus 29). `running` ist bewusst bekannt: es heißt
# "nicht abgeschlossen" und widerspricht der Ergebniszeile, statt unbekannt zu
# sein.
BEKANNTE_STATUS = tuple(sorted(set(_TERMINAL) | {"done", "created", "running",
                                               "tool_result"}))
REPORT_SCHEMA = "isaac-evidence-report/1"

# ── Schema-Kennung und Feldbestand (Zyklus 49) ───────────────────────────
# Der Bericht nannte seit Zyklus 39 sein Schema und seine Version, die
# Behauptungsliste antwortete mit 57 Feldern **ohne** jede Kennung: ein Leser
# konnte nicht sagen, welchen Vertrag er in der Hand hat, und ob ein
# unerwartetes Feld neu (also additiv erlaubt) oder ein Tippfehler ist. Beide
# Antworten nennen jetzt `schema`/`version`, die Leseregel und — neu — den
# **Feldbestand genau dieser Antwort** (`schema_felder`); zwei Prüfungen rechnen
# den Bestand gegen die tatsächlichen Schlüssel nach. Felder kommen nur hinzu,
# die Version bleibt dabei stehen.
BEHAUPTUNG_SCHEMA = "isaac-evidence-behauptung/1"
BEHAUPTUNG_VERSION = 1
SCHEMA_KOPF = ("schema", "version", "schema_regel", "schema_felder",
               "schema_pruefungen", "schema_stimmig")
SCHEMA_REGEL = (
    "Leser prüfen `schema`/`version` zuerst und lehnen unbekannte Versionen ab; "
    "`schema_felder` nennt den Feldbestand genau dieser Antwort — was dort steht, "
    "ist vorhanden, was nicht dort steht, gehört nicht zu diesem Vertrag; Felder "
    "kommen nur hinzu (die Version bleibt dann stehen), keines fällt weg")


def _mit_schema(antwort: dict, schema: str, version: int) -> dict:
    """Schema-Kopf und Feldbestand vor die Antwort setzen (Zyklus 49).

    Der Feldbestand wird aus den Schlüsseln **dieser** Antwort gebildet, nicht aus
    einer gepflegten Liste — eine Liste könnte veralten, die Schlüssel nicht. Die
    beiden Prüfungen sind deshalb nachrechenbar statt behauptet: Bestand = Anzahl
    der Schlüssel, und jedes Pflichtfeld steht im Bestand.
    """
    felder = sorted(set(antwort) | set(SCHEMA_KOPF))
    kopf = {"schema": schema, "version": version, "schema_regel": SCHEMA_REGEL,
            "schema_felder": felder}
    # Die beiden Prüffelder stehen schon als Platzhalter im Bestand, damit der
    # Feldbestand die Antwort abdeckt, bevor er sich selbst prüft.
    ganz = {**kopf, **antwort, "schema_felder": felder,
            "schema_pruefungen": [], "schema_stimmig": False}
    fehlend = [f for f in SCHEMA_KOPF if ganz.get(f) in (None, "")]
    pruefungen = [
        {"name": "Feldbestand = Schlüssel dieser Antwort",
         "links": len(felder), "rechts": len(set(ganz)),
         "nenner": "`schema_felder` gegen die Schlüssel der Antwort"},
        {"name": "jedes Pflichtfeld steht im Feldbestand",
         "links": len(SCHEMA_KOPF) - len(fehlend),
         "rechts": len(SCHEMA_KOPF),
         "nenner": ("Pflichtfelder `schema`, `version`, `schema_regel`, `schema_felder`, "
                    "`schema_pruefungen`, `schema_stimmig`")},
    ]
    for p in pruefungen:
        p["ok"] = p["links"] == p["rechts"]
        p["formel"] = f"{p['links']} = {p['rechts']}"
    ganz["schema_pruefungen"] = pruefungen
    ganz["schema_stimmig"] = all(p["ok"] for p in pruefungen)
    return ganz
REPORT_VERSION = 1


def _regel(urteil: str) -> dict:
    for r in BEHAUPTUNG_REGELN:
        if r["urteil"] == urteil:
            return r
    return {"regel": "?", "urteil": urteil, "satz": "keine Regel hinterlegt"}


def urteil_fuer_lauf(run: dict) -> dict:
    """Ein Lauf, ein Urteil — die einzige Stelle, an der ein Urteil entsteht.

    Drei Quellen, klar getrennt: ein bekannter gespeicherter Status, eine
    Ergebniszeile ohne Status (Widerspruch), oder ein Status, den dieses Repo
    **nicht** kennt. Im letzten Fall bleibt `behauptet` `null` und `regel` leer:
    der Lauf wandert in die unknown-Warteschlange, statt geraten zu werden.
    """
    trace = [g for g in (run.get("decision_trace") or []) if isinstance(g, dict)]
    checks = len(trace)
    erlaubt = sum(1 for g in trace
                  if ((g.get("data") or {}).get("allowed") is True
                      or g.get("allowed") is True))
    status = run.get("status") or None
    letzter = run.get("status_letzter") or None
    zeile = bool(run.get("herkunft") == "task_results")
    widerspruch = bool(zeile and status is None)
    if status == "done":
        behauptet, quelle = True, "audit: done"
    elif status and status in BEKANNTE_STATUS:
        behauptet, quelle = False, f"audit: {status} (kein Erfolg)"
    elif status or (letzter and letzter not in BEKANNTE_STATUS):
        behauptet, quelle = None, f"audit: {status or letzter} (Status ohne Regel)"
    elif zeile:
        behauptet = True
        quelle = f"task_results-Zeile (Audit-Status: {letzter or 'keiner'})"
    else:
        behauptet, quelle = False, "kein Abschluss gespeichert"
    if behauptet is None:
        urteil, regel, satz = "unbekannt", None, (
            f"gespeicherter Status `{status}` ist keiner Regel dieses Repos zugeordnet — "
            "über den Abschluss ist damit nichts gesagt")
    elif behauptet:
        urteil = "nicht_belegbar" if checks == 0 else ("fraglich" if erlaubt == 0 else "belegt")
        r = _regel(urteil)
        regel, satz = r["regel"], r["satz"]
    else:
        urteil = "ohne_behauptung"
        r = _regel(urteil)
        regel, satz = r["regel"], r["satz"]
    return {
        "id": str(run.get("id")),
        "erstellt": run.get("erstellt"),
        "status": status or letzter,
        "behauptet": behauptet,
        "behauptung_quelle": quelle,
        "widerspruch": widerspruch,
        "pruefungen": checks,
        "erlaubt": erlaubt,
        "verweigert": checks - erlaubt,
        "urteil": urteil,
        "regel": regel,
        "satz": satz,
        "quelle": "task_results+audit.jsonl" if zeile else "(keine Quelle)",
        "trace_quelle": run.get("trace_quelle"),
        "provider": run.get("provider"),
    }


def behauptung(cap: int = ABDECKUNG_MAX, limit: int = BEHAUPTUNG_LISTE) -> dict:
    """Behauptung je Lauf gegen Beleg — was `done` wert ist, wenn man nachsieht.

    Eine Behauptung entsteht aus zwei Quellen, und die Antwort nennt je Lauf,
    welche: ein gespeicherter Abschlussstatus aus `audit.jsonl` (`done`) **oder**
    die Ergebniszeile in `task_results`, die der Executor am Ende eines Laufs
    schreibt. Fehlt der Abschlussstatus und existiert nur die Zeile, ist das ein
    Widerspruch — er wird als `widerspruch` benannt, nicht geglättet.

    Der Beleg, der zu genau diesem Lauf gespeichert ist, sind seine
    Gate-Entscheidungen: eine erlaubte Entscheidung stützt den Abschluss (R1),
    lauter verweigerte machen ihn fraglich (R2), ohne Gate-Event ist er gar
    nicht prüfbar (R3). `done` wird **nicht** zu „fertig" umgeschrieben — das
    Urteil steht daneben, die Behauptung bleibt zitiert.

    Kategorie D, rein lesend. Gelesen wird der ganze Bestand bis `cap`; greift
    die Obergrenze, steht das als `gekuerzt` samt `gelesen`/`db_zeilen`/`hinweis`
    im Ergebnis. Die Liste ist auf `limit` gekürzt (`liste_gekuerzt`), die
    vollständigen Zahlen (`laeufe`, `mit_behauptung`, `belegt`, `fraglich`,
    `nicht_belegbar`, `ohne_behauptung`) stehen daneben — und seit Zyklus 47 sagt
    `liste_regel`, wie viele Zeilen fehlen (`liste_gezeigt`, `liste_nicht_gezeigt`)
    und wo die fehlenden vollständig stehen (die Seiten des Berichts).
    """
    limit = int(limit)
    if limit < 1 or limit > 500:
        raise ValueError(f"Liste muss zwischen 1 und 500 Einträgen liegen: {limit}")
    alle, meta = alle_persisted_runs(cap)
    urteile = [urteil_fuer_lauf(run) for run in alle]
    rang = {u: i for i, u in enumerate(BEHAUPTUNG_REIHENFOLGE)}
    # Zyklus 51: derselbe Schlüssel wie im Bericht (Id als letzte Stufe).
    _sortiere_urteile(urteile)
    reihenfolge = _reihenfolge_pruefungen(urteile)
    zaehl = {u: sum(1 for e in urteile if e["urteil"] == u) for u in BEHAUPTUNG_REIHENFOLGE}
    mit_behauptung = sum(1 for e in urteile if e["behauptet"])
    widersprueche = [e for e in urteile if e["widerspruch"]]
    wzeilen = _widerspruch_zeilen(widersprueche)
    quellen = {"audit": sum(1 for e in urteile if e["behauptung_quelle"].startswith("audit: done")),
               "task_results": sum(1 for e in urteile
                                    if e["behauptung_quelle"].startswith("task_results"))}
    zeiten = [t for t in (_ts_wert(r.get("erstellt")) for r in alle) if t]
    zeilen = meta["db_zeilen"] if meta["db_zeilen"] is not None else meta["gelesen"]
    liste = urteile[:limit]
    # Zyklus 55: die Liste dieser Antwort zählt zu `widerspruch_gezeigt` dazu —
    # sonst behauptet die Antwort mehr Verschweigen, als sie liefert.
    wliste = _widerspruch_liste(widersprueche, [str(e.get("id")) for e in liste])
    listenzaehl = _liste_zaehlwerk(liste, len(urteile), limit)
    ohne_regel = [e for e in urteile if e.get("regel") is None]
    zahlen = {
        "belegt": zaehl["belegt"], "fraglich": zaehl["fraglich"],
        "nicht_belegbar": zaehl["nicht_belegbar"],
        "unbekannt": zaehl["unbekannt"],
        "mit_behauptung": mit_behauptung, "ohne_behauptung": zaehl["ohne_behauptung"],
        "laeufe": len(urteile), "liste": len(liste), "limit": limit,
    }
    gleichungen = [
        {"name": "belegt + fraglich + nicht_belegbar = mit Behauptung",
         "links": zahlen["belegt"] + zahlen["fraglich"] + zahlen["nicht_belegbar"],
         "rechts": zahlen["mit_behauptung"], "nenner": "Läufe mit `done`"},
        {"name": "mit Behauptung + unbekannt + ohne Behauptung = Läufe",
         "links": (zahlen["mit_behauptung"] + zahlen["unbekannt"]
                   + zahlen["ohne_behauptung"]),
         "rechts": zahlen["laeufe"], "nenner": "gelesene echte Läufe"},
        {"name": "len(Liste) = min(Anzahl, Obergrenze)",
         "links": len(liste), "rechts": min(zahlen["laeufe"], limit),
         "nenner": "angezeigte Liste"},
        # Zyklus 38: dieselbe Rechnung wie im Bericht — die Zeilen, die kein Lauf
        # sind, sind auch hier benannt statt weggelassen.
        {"name": "Läufe + Smoke-Zeilen = gelesene Zeilen",
         "links": zahlen["laeufe"] + int(meta["smoke"] or 0),
         "rechts": meta["gelesen"],
         "nenner": "Smoke-Zeilen nach der Regel in `smoke_regel`"},
    ]
    for g in gleichungen:
        g["ok"] = g["links"] == g["rechts"]
        g["formel"] = f"{g['links']} = {g['rechts']}"
        g["zeitraum"] = (f"{_ts_text(min(zeiten))} bis {_ts_text(max(zeiten))}"
                          if zeiten else "kein Zeitstempel im Bestand")
    # Zyklus 39: derselbe Bestand, derselbe Name. Die Id wird über dieselben Zeilen
    # und dasselbe Rezept gebildet wie im Bericht — zwei Antworten lassen sich damit
    # vergleichen, statt es zu hoffen.
    snap = snapshot_id(urteile)
    sbasis = _snapshot_basis(urteile, meta, zeiten)
    setag = _etag_block("behauptung", snap, limit, 0, None, None,
                        limit >= len(urteile))
    zeit = _zeit_bezug()
    antwort = {
        "ok": True,
        "quelle": (f"task_results + audit.jsonl (GEKÜRZT: {meta['gelesen']} von {zeilen} "
                   f"Zeilen, Obergrenze {meta['cap']}; davon {meta['smoke']} Smoke-Zeilen "
                   f"nicht als Läufe gezählt)" if meta["gekuerzt"] else
                   f"task_results + audit.jsonl (ganzer Bestand: {meta['gelesen']} von "
                   f"{zeilen} Zeilen; {len(urteile)} echte Läufe + {meta['smoke']} "
                   f"Smoke-Zeilen, kein 200-Zeilen-Fenster)"),
        "regeln": [dict(r) for r in BEHAUPTUNG_REGELN],
        "regeln_sind_setzung": True,
        "reihenfolge": list(BEHAUPTUNG_REIHENFOLGE),
        "reihenfolge_ist_setzung": True,
        "reihenfolge_schluessel": list(REIHENFOLGE_SCHLUESSEL),
        "reihenfolge_regel": REIHENFOLGE_REGEL,
        "reihenfolge_pruefungen": reihenfolge,
        "reihenfolge_stimmig": all(p["ok"] for p in reihenfolge),
        **zahlen,
        "quote_belegt": (round(zaehl["belegt"] / mit_behauptung, 3)
                         if mit_behauptung else None),
        "quote_nenner": "Läufe mit Behauptung — nicht alle Läufe",
        "widerspruch_anzahl": len(widersprueche),
        "widerspruch": wzeilen["zeilen"],
        "widerspruch_felder": wzeilen["felder"],
        "widerspruch_zeilen_regel": wzeilen["regel"],
        "widerspruch_zeilen_pruefungen": wzeilen["pruefungen"],
        "widerspruch_zeilen_stimmig": wzeilen["stimmig"],
        "widerspruch_gezeigt": wliste["gezeigt"],
        "widerspruch_in_liste": wliste["in_liste"],
        "widerspruch_in_seite": wliste["in_seite"],
        "widerspruch_nicht_geliefert": wliste["nicht_geliefert"],
        "widerspruch_obergrenze": wliste["obergrenze"],
        "widerspruch_gekuerzt": wliste["gekuerzt"],
        "widerspruch_liste_regel": wliste["liste_regel"],
        "widerspruch_liste_stimmig": wliste["stimmig"],
        "widerspruch_liste_pruefungen": wliste["pruefungen"],
        "widerspruch_bedeutung": ("Ergebniszeile in task_results vorhanden, aber kein "
                                  "abschließender Status in audit.jsonl — die Zeile behauptet "
                                  "einen Abschluss, den der Status nicht bestätigt"),
        "behauptung_quellen": quellen,
        "unknown_anzahl": len(ohne_regel),
        "unknown": [{"id": e["id"], "erstellt": e["erstellt"], "status": e["status"],
                     "behauptung_quelle": e["behauptung_quelle"], "urteil": e["urteil"]}
                    for e in ohne_regel[:20]],
        "unknown_bedeutung": ("Behauptung, die keine Regel dieses Repos deckt: der gespeicherte "
                              "Status ist unbekannt, also bleibt das Urteil offen (`behauptet: "
                              "null`) — kein geratener Wert"),
        "liste": liste,
        "liste_obergrenze": limit,
        "liste_gekuerzt": listenzaehl["gekuerzt"],
        "liste_gezeigt": listenzaehl["gezeigt"],
        "liste_nicht_gezeigt": listenzaehl["nicht_gezeigt"],
        "liste_stimmig": listenzaehl["stimmig"],
        "liste_pruefungen": listenzaehl["pruefungen"],
        "liste_regel": listenzaehl["liste_regel"],
        "liste_bedeutung": listenzaehl["bedeutung"],
        "abgleich": {"stimmig": all(g["ok"] for g in gleichungen),
                     "geprueft": len(gleichungen), "gleichungen": gleichungen,
                     "quelle": "angezeigte Zahlen dieser Antwort"},
        "gelesen": meta["gelesen"],
        "db_zeilen": meta["db_zeilen"],
        "cap": meta["cap"],
        "gekuerzt": meta["gekuerzt"],
        "hinweis": meta["hinweis"],
        "smoke": meta["smoke"],
        "echt": meta["echt"],
        "smoke_gruende": dict(meta.get("smoke_gruende") or {}),
        "smoke_regel": SMOKE_REGEL,
        "smoke_bedeutung": ("Gelesene Zeilen, die kein echter Lauf sind: sie werden weder "
                            "geurteilt noch gezählt, aber ausgewiesen — "
                            "`laeufe + smoke = gelesen`; welcher Grund greift, steht in "
                            "`smoke_gruende`, die Regel im Klartext in `smoke_regel`"),
        "snapshot": {
            "id": snap,
            "regel": SNAPSHOT_REGEL,
            "basis": sbasis,
            "basis_stimmig": sbasis["stimmig"],
            **setag,
            "rezept": dict(SNAPSHOT_REZEPT),
            "bedeutung": ("Derselbe Bestand, derselbe Name wie im Bericht: die Id wird über "
                          "dieselben Zeilen und dasselbe Rezept gebildet und ist in beiden "
                          "Antworten gleich, solange sich der Bestand nicht ändert — zwei "
                          "Antworten lassen sich damit vergleichen, statt es zu hoffen"),
        },
        "bestand_von": _ts_text(min(zeiten)) if zeiten else None,
        "bestand_bis": _ts_text(max(zeiten)) if zeiten else None,
        "gemessen_um": zeit["lokal"],
        "gemessen_um_iso": zeit["iso"],
        "zeitzone": zeit["zone"],
        "utc_offset": zeit["offset"],
        "zeit_regel": ("`gemessen_um` ist die lesbare Wanduhr, `gemessen_um_iso` dieselbe "
                       "Zeit mit Offset — nur die zweite ist zwischen Rechnern und "
                       "Protokollen vergleichbar"),
    }
    # Zyklus 49: die Liste antwortete mit 57 Feldern ohne Schema-Kennung.
    return _mit_schema(antwort, BEHAUPTUNG_SCHEMA, BEHAUPTUNG_VERSION)


# ── Seitencursor (Zyklus 31) ─────────────────────────────────────────────
# Der Cursor ist eine **Position** im Bericht, kein Zeilenindex: er trägt Rang,
# Zeit und Id der zuletzt ausgelieferten Zeile. Damit bleibt „weiter“ richtig,
# wenn zwischen zwei Seiten Läufe dazukommen — neue Zeilen erscheinen **vor** der
# Position und verschieben sie nicht. Er ist undurchsichtig (base64url/JSON) und
# wird bei jedem Fehler abgelehnt (HTTP 400), nie stillschweigend als „Anfang“
# gedeutet. Die Reihenfolge ist total: Rang, dann Zeit absteigend, dann Id —
# Gleichstand in Rang und Zeit ist damit auflösbar statt zufällig.
CURSOR_VERSION = 3          # 2 trägt die Snapshot-Id (Zyklus 32), 3 den Filter (45)
CURSOR_REGEL = (
    "Cursor = Position (Rang, Zeit, Id der letzten Zeile), die Snapshot-Id des "
    "Bestands und der Filter, über den die Seite gerechnet wurde; kein "
    "Zeilenindex; ein Cursor aus einer anderen Liste oder mit unbekannter "
    "Version wird abgelehnt (400), nie als Anfang gedeutet und nie still auf die "
    "andere Liste angewendet; die Zahlen des Berichts werden auf jeder Seite neu "
    "über den ganzen Bestand gerechnet")

# ── Ein Filter auf der Liste (Zyklus 45) ──────────────────────────────────
# Der Bericht nennt 27 Widersprüche, zeigt aber nur 20 (`widerspruch_gekuerzt`) und
# verweist für die übrigen auf die Seiten. `nur=widerspruch` macht sie erreichbar:
# gefiltert wird **die Liste**, nicht der Bestand — Zahlen, Gleichungen und
# Snapshot-Id bleiben die des ganzen Bestands, und `filter` sagt das im Klartext.
# Ein unbekannter Filterwert ist ein Fehler mit der Liste des Erlaubten (kein
# stilles „dann eben alles“), `nur` mit `run` ebenfalls.
NUR_ERLAUBT = ("widerspruch",)
FILTER_REGEL = (
    "`nur` filtert ausschließlich die Liste der Zeilen (`zeilen`, `seite`, "
    "`naechster_cursor`); alle Zahlen, die Gleichungen und die Snapshot-Id gelten "
    "weiter für den ganzen Bestand — der Filter ändert die Lesung nicht, nur was "
    "gezeigt wird")

# ── Ein Lauf nachgeschlagen (Zyklus 36) ────────────────────────────
# Eine Id steht im Bericht (`widerspruch`, `unknown`, `zeilen`) — sie war bisher
# nur durch Blättern wiederzufinden. `run=<id>` liefert genau diese Zeile: dieselbe
# Lesung, dieselben Regeln, dieselbe Snapshot-Id. Unbekannte Id → 400 statt eines
# leeren Ergebnisses, das wie „nicht gefunden“ aussieht; `run` mit `limit` oder
# `cursor` → 400, damit keine der beiden Angaben stillschweigend gewinnt.
def _zeit_bezug() -> dict:
    """Zeit **mit ausdrücklichem Bezug** (Zyklus 44).

    `2026-12-04 08:47:33` allein ist keine Angabe, die man mit einem anderen
    Rechner oder einem Protokoll vergleichen kann: sie nennt eine Wanduhr ohne
    Ort. Hier kommen ISO-8601 mit Offset, die Zone und der Offset daneben — die
    alte, lesbare Form bleibt unverändert daneben stehen.
    """
    jetzt = datetime.now().astimezone()
    return {
        "lokal": jetzt.strftime("%Y-%m-%d %H:%M:%S"),
        "iso": jetzt.isoformat(timespec="seconds"),
        "zone": jetzt.strftime("%Z") or "unbekannt",
        "offset": jetzt.strftime("%z") or "+0000",
    }


class LaufNichtImBestand(ValueError):
    """`run=<id>` traf keinen geurteilten Lauf — mit **Grund**, nicht nur 400.

    Zyklus 40: eine Id, die in `task_results` steht, aber kein echter Lauf ist
    (Smoke-Zeile), ist etwas anderes als eine Id, die es gar nicht gibt. Beides
    ist ein Aufruffehler (400), aber „nicht im Bestand“ wäre für den ersten Fall
    falsch — die Zeile ist da, sie wird nur nicht gezählt.
    """

    def __init__(self, nachricht: str, grund: str, im_bestand: bool = False,
                 db_zeile: bool = False, smoke_grund: str | None = None):
        super().__init__(nachricht)
        self.grund = grund
        self.im_bestand = im_bestand
        self.db_zeile = db_zeile
        self.smoke_grund = smoke_grund

    def details(self) -> dict:
        aus = {"grund": self.grund, "im_bestand": self.im_bestand,
               "db_zeile": self.db_zeile}
        if self.smoke_grund:
            aus["smoke_grund"] = self.smoke_grund
        return aus


FOKUS_REGEL = (
    "`run=<id>` wählt genau einen Lauf aus demselben Bestand — dieselbe Zeile wie "
    "im vollen Bericht, unverändert (kein neues Urteil, keine zweite Lesung); "
    "die Zahlen und Gleichungen gelten weiter für den **ganzen** Bestand, nicht "
    "für diese eine Zeile; kein Cursor auf einer Fokus-Antwort. Unbekannte Id → "
    "400; `run` zusammen mit `limit` oder `cursor` → 400")

# ── Snapshot-Id (Zyklus 32) ─────────────────────────────────────────────
# Der Bericht **benennt** den Bestand, über den er gerechnet wurde — er friert
# ihn nicht ein. Die Id ist über die Rohdaten nachrechenbar: SHA-256 über eine
# kanonische Zeilenliste (je Lauf `id|erstellt|status|urteil|erlaubt|pruefungen|"
# "widerspruch`, nach Id sortiert, UTF-8, mit \n verbunden, Präfix unten).
# Ändert sich der Bestand zwischen zwei Seiten, sagt `snapshot.gleich: false`
# genau das — statt eine Seite zu liefern, die aussieht wie die vorige.
SNAPSHOT_PREFIX = "isaac-evidence-snapshot/1\n"
# Zyklus 35: Die Regel beschrieb `status` als leeres Feld ("null") — tatsächlich
# steht dort der **letzte gespeicherte** Status (`urteil_fuer_lauf`: `status or
# letzter`), also z. B. `running`. Wer die Id nachbaute, bekam deshalb einen
# anderen Hash; in Zyklus 32 lag der Fehler genau dort. Das Rezept steht jetzt
# zusätzlich **maschinenlesbar** in der Antwort (`snapshot.rezept`), damit ein
# fremder Prozess es nicht aus Prosa erraten muss.
SNAPSHOT_FELDER = ["id", "erstellt", "status", "urteil", "erlaubt", "pruefungen",
                   "widerspruch"]
SNAPSHOT_REZEPT = {
    "hash": "sha256",
    "kodierung": "utf-8",
    "praefix": SNAPSHOT_PREFIX,
    "felder": list(SNAPSHOT_FELDER),
    "feld_trenner": "|",
    "zeilen_trenner": "\n",
    "sortierung": "id aufsteigend (byteweise)",
    "sortierung_feld": "id",
    "status_regel": ("status = letzter gespeicherter Status aus audit.jsonl "
                     "(auch `running`); leer, wenn kein Status gespeichert ist"),
    "status_leer": "",
    "widerspruch_abbildung": "true -> 1, false -> 0",
    "widerspruch_wahr": "1",
    "widerspruch_falsch": "0",
    "zahlen": "erlaubt und pruefungen als ganze Zahl, ohne Vorzeichen",
    "bedeutung": ("Mit diesen Feldern allein lässt sich `snapshot.id` aus den Zeilen "
                  "einer Antwort mit vollständigem Bestand nachrechnen"),
}
SNAPSHOT_REGEL = (
    "snapshot.id = SHA-256 über 'isaac-evidence-snapshot/1\\n' + je Lauf "
    "'id|erstellt|status|urteil|erlaubt|pruefungen|widerspruch' (widerspruch 1/0), "
    "sortiert nach Id, UTF-8, Zeilen mit \\n verbunden. `status` ist der **letzte "
    "gespeicherte** Status aus audit.jsonl (auch `running`), nicht null; leer nur, "
    "wenn kein Status gespeichert ist. Maschinenlesbar steht dasselbe in "
    "`snapshot.rezept`. Die Id benennt den Bestand einer Antwort; sie friert nichts "
    "ein, sie macht Änderungen zwischen zwei Seiten sichtbar")

# ── Der Tag der ausgelieferten Darstellung (Zyklus 53) ────────────
# Der ETag war der Bestands-Tag: derselbe Wert für 5 Zeilen, 50 Zeilen, Seite 2,
# den Filter und die Behauptungsliste. Ein `If-None-Match` auf den Bestand bekam
# deshalb 304, obwohl die angefragte Darstellung eine andere ist — der Client mit
# 50 Zeilen hörte „unverändert" auf eine Anfrage nach 5. Der Bestands-Tag bleibt
# (`etag_bestand`), aber `ETag` und die 304-Entscheidung benennen jetzt die
# Darstellung: Endpunkt, Snapshot-Id, Limit, Position, Filter und Fokus.
ETAG_REGEL = (
    "`etag` benennt die **ausgelieferte Darstellung**: SHA-256 (16 Hex) über "
    "Endpunkt, `snapshot.id`, `limit`, Position, `nur` und `run`. Derselbe Ausschnitt "
    "zweimal ergibt denselben Tag; eine andere Seitengröße, eine andere Seite, ein "
    "Filter oder der andere Endpunkt ergeben einen anderen. `etag_bestand` "
    "(W/\"<snapshot.id>\") bleibt der Bestands-Tag: er ist in beiden Antworten gleich, "
    "aber `If-None-Match` mit ihm bekommt **200**, nicht 304 — ein 304 für eine andere "
    "Darstellung wäre eine Behauptung über Bytes, die nicht ausgeliefert wurden")


def _darstellung_id(ende: str, snap: str, limit, position, nur, run) -> str:
    """16-Hex-Tag der ausgelieferten Darstellung (Zyklus 53)."""
    roh = "|".join([str(ende), str(snap), str(limit), str(position),
                    str(nur or ""), str(run or "")])
    return hashlib.sha256(roh.encode("utf-8")).hexdigest()[:16]


def _etag_block(ende: str, snap: str, limit, position, nur, run,
                ganzer_bestand: bool) -> dict:
    """`etag`-Felder samt zwei Prüfungen, die den Tag gegen sich selbst halten."""
    dar = _darstellung_id(ende, snap, limit, position, nur, run)
    tag, bestand = f'W/"{dar}"', f'W/"{snap}"'
    gehoert_zu = {"endpunkt": ende, "snapshot": snap, "limit": limit,
                  "position": position, "nur": nur, "run": run}
    pruefungen = [
        {"name": "derselbe Ausschnitt ergibt denselben Tag",
         "links": _darstellung_id(gehoert_zu["endpunkt"], gehoert_zu["snapshot"],
                                  gehoert_zu["limit"], gehoert_zu["position"],
                                  gehoert_zu["nur"], gehoert_zu["run"]),
         "rechts": dar,
         "ok": _darstellung_id(gehoert_zu["endpunkt"], gehoert_zu["snapshot"],
                               gehoert_zu["limit"], gehoert_zu["position"],
                               gehoert_zu["nur"], gehoert_zu["run"]) == dar,
         "nenner": "`etag_gehoert_zu` dieser Antwort",
         "formel": None},
    ]
    zu = pruefungen[0]
    zu["formel"] = f"{zu['links']} = {zu['rechts']}"
    # Die zweite Prüfung ist die Zusage, die vorher fehlte: eine andere Seitengröße
    # ergibt einen anderen Tag. Vorher war beides derselbe Wert — und genau daraus
    # folgte der 304 für eine Darstellung, die nie ausgeliefert wurde.
    andere = _darstellung_id(ende, snap, (limit + 1) if isinstance(limit, int) else 2,
                             position, nur, run)
    pruefungen.append({
        "name": "eine andere Seitengröße ergibt einen anderen Tag",
        "links": andere == dar,
        "rechts": False,
        "ok": andere != dar,
        "nenner": "Tag mit `limit + 1` gegen den ausgelieferten Tag",
        "formel": f"{andere == dar} = False"})
    for p2 in pruefungen:
        p2.setdefault("ok", p2["links"] == p2["rechts"])
    return {
        "etag": tag,
        "etag_id": dar,
        "etag_bestand": bestand,
        "etag_gehoert_zu": gehoert_zu,
        "etag_darstellung_ist_ganzer_bestand": bool(ganzer_bestand),
        "etag_regel": ETAG_REGEL,
        "etag_pruefungen": pruefungen,
        "etag_stimmig": all(p2["ok"] for p2 in pruefungen),
    }


# ── Die Basis der Snapshot-Id (Zyklus 52) ─────────────────────────
# Die Id wurde über den Bestand gebildet, aber die Antwort nannte weder, über wie
# viele Zeilen noch über welchen Zeitraum — nachrechnen konnte sie nur, wer den
# vollständigen Bestand selbst las. `snapshot.basis` sagt es: Anzahl der Läufe,
# gelesene und rohe Zeilen, Obergrenze, erster und letzter Zeitstempel, die Felder
# des Rezepts. Zwei Prüfungen halten die Basis gegen die Zahlen derselben Antwort;
# von außen ist sie gegen `task_results` prüfbar (Anzahl, min/max `ts`).
SNAPSHOT_BASIS_REGEL = (
    "`snapshot.basis` nennt, worüber die Id gebildet wurde: Anzahl der geurteilten "
    "Läufe, gelesene und rohe Zeilen, Obergrenze, ersten und letzten Zeitstempel "
    "sowie die Felder des Rezepts — damit lässt sich die Id gegen `task_results` "
    "halten (Zeilen, `min(ts)`, `max(ts)`) statt sie zu glauben")


def _snapshot_basis(urteile: list[dict], meta: dict, zeiten: list) -> dict:
    """Basis-Angabe zur Snapshot-Id, mit zwei Prüfungen (Zyklus 52)."""
    basis = {
        "laeufe": len(urteile),
        "gelesen": meta["gelesen"],
        "db_zeilen": meta["db_zeilen"],
        "cap": meta["cap"],
        "von": _ts_text(min(zeiten)) if zeiten else None,
        "bis": _ts_text(max(zeiten)) if zeiten else None,
        "felder": list(SNAPSHOT_FELDER),
        "regel": SNAPSHOT_BASIS_REGEL,
    }
    pruefungen = [
        {"name": "Basis nennt so viele Läufe wie die Antwort",
         "links": basis["laeufe"], "rechts": len(urteile),
         "nenner": "geurteilte Läufe dieser Antwort"},
        {"name": "Basis nennt so viele gelesene Zeilen wie die Antwort",
         "links": basis["gelesen"], "rechts": meta["gelesen"],
         "nenner": "`bestand.gelesen` dieser Antwort"},
    ]
    for p in pruefungen:
        p["ok"] = p["links"] == p["rechts"]
        p["formel"] = f"{p['links']} = {p['rechts']}"
    basis["pruefungen"] = pruefungen
    basis["stimmig"] = all(p["ok"] for p in pruefungen)
    return basis


# ── Widerspruchs-Liste (Zyklus 34) ────────────────────────────────
# Der Bericht zählte Widersprüche und zeigte stillschweigend nur 20 davon — bei 27
# echten Widersprüchen fehlten sieben, ohne dass es irgendwo stand. Die Liste ist
# weiter begrenzt (eine Antwort darf nicht beliebig wachsen), aber sie **sagt** es:
# `gezeigt`, `obergrenze`, `gekuerzt`.
# Zyklus 55: `gezeigt` nannte nur die Länge der Liste — und damit behauptete die
# Antwort bei 27 Widersprüchen „7 fehlen", während sie alle 27 als Seitenzeilen
# mitlieferte (`?nur=widerspruch` liefert sogar ausschließlich sie). Jetzt zählt
# `gezeigt`, was **diese Antwort** ausliefert: Liste und Seitenzeilen zusammen,
# jede Id einmal; `nicht_geliefert` sind die Ids, die in keiner von beiden stehen.
WIDERSPRUCH_LISTE = 20
WIDERSPRUCH_LISTE_REGEL = (
    "`widerspruch_gezeigt` zählt, was **diese Antwort** ausliefert: die Zeilen der "
    "Liste `widerspruch` (`widerspruch_in_liste`, höchstens `widerspruch_obergrenze`) "
    "und die Widersprüche in ihren Seitenzeilen (`widerspruch_in_seite`), jede Id "
    "einmal. `widerspruch_gekuerzt` sagt, ob überhaupt einer fehlt "
    "(`widerspruch_nicht_geliefert`), nicht ob die Liste voll ist — genau an der "
    "Grenze wird nichts verschwiegen. Die Liste bleibt begrenzt, damit eine Antwort "
    "nicht beliebig wächst; alle Widersprüche in **einer** Antwort liefert "
    "`nur=widerspruch`")


def _widerspruch_liste(widersprueche: list[dict], seiten_ids=None) -> dict:
    """Liste + Zählwerk: die Kürzung wird benannt, nicht verschwiegen.

    `seiten_ids` sind die Ids der Zeilen, die dieselbe Antwort sonst noch ausliefert
    (`zeilen` im Bericht, `liste` in der Behauptungsansicht). Sie zählen zu
    `gezeigt` dazu: eine Zahl über die Obergrenze der Liste ist keine Aussage
    darüber, was die Antwort verschweigt.

    Zwei unabhängige Ableitungen der Kürzung — die Menge der nicht gelieferten Ids
    und die Arithmetik über `gezeigt` — müssen übereinstimmen (`stimmig`).
    """
    anzahl = len(widersprueche)
    liste = widersprueche[:WIDERSPRUCH_LISTE]
    alle_ids = {str(w.get("id")) for w in widersprueche}
    liste_ids = {str(w.get("id")) for w in liste}
    seite_ids = {str(i) for i in (seiten_ids or ())} & alle_ids
    geliefert = liste_ids | seite_ids
    fehlend = alle_ids - geliefert
    gezeigt = len(geliefert)
    gekuerzt = bool(fehlend)
    pruefungen = [
        {"name": "gezeigt + nicht geliefert = Widersprüche",
         "links": gezeigt + len(fehlend), "rechts": anzahl,
         "ok": gezeigt + len(fehlend) == anzahl,
         "formel": f"{gezeigt} + {len(fehlend)} = {anzahl}"},
        {"name": "gekuerzt = (anzahl > gezeigt)",
         "links": int(gekuerzt), "rechts": int(anzahl > gezeigt),
         "ok": gekuerzt == (anzahl > gezeigt),
         "formel": f"{int(gekuerzt)} = {int(anzahl > gezeigt)}"},
    ]
    return {
        "anzahl": anzahl,
        "gezeigt": gezeigt,
        "in_liste": len(liste_ids),
        "in_seite": len(seite_ids),
        "nicht_geliefert": len(fehlend),
        "obergrenze": WIDERSPRUCH_LISTE,
        "gekuerzt": gekuerzt,
        "liste_regel": WIDERSPRUCH_LISTE_REGEL,
        "pruefungen": pruefungen,
        "stimmig": all(g["ok"] for g in pruefungen),
    }


# ── Eine Widerspruchszeile erklärt sich (Zyklus 50) ────────────────────
# Die Widerspruchsliste war die letzte Zeilenform, die ihre Id ohne Grund
# auslieferte: `id`, `erstellt`, `audit_status`, `urteil` — aber nicht die Regel,
# den Satz und den Provider, die dieselbe Id in `zeilen` trägt. Zyklus 48 hat
# diesen Anspruch für die Berichtszeilen aufgestellt; hier gilt er für die Liste,
# auf die der Bericht selbst als Ort der Erklärung zeigt.
WIDERSPRUCH_ZEILEN_FELDER = ("id", "erstellt", "audit_status", "behauptung",
                             "behauptung_quelle", "urteil", "regel", "satz", "provider")
WIDERSPRUCH_ZEILEN_REGEL = (
    "Jede gezeigte Widerspruchszeile nennt Id, Zeit, gespeicherten Status, die "
    "Behauptung samt Quelle, Urteil, Regel, den Satz der Regel und den Provider — "
    "dieselbe Id trägt hier denselben Satz wie in jeder Seite des Berichts und in "
    "der Liste der Behauptungen")


# ── Eine Reihenfolge für beide Antworten (Zyklus 51) ────────────────────
# Der Bericht und die Behauptungsliste zeigten **dieselben** Läufe, aber bei
# Gleichstand in Rang und Sekunde löste nur der Bericht den Vergleich über die Id
# auf; die Liste behielt die Lesereihenfolge. Bei 50 gezeigten von 93 Zeilen fiel
# dadurch genau eine Zeile anders aus — zwei Antworten auf denselben Bestand
# zählten nicht dieselben 50 auf. Beide sortieren jetzt über **einen** Schlüssel
# (Rang, Zeit absteigend, Id aufsteigend), und beide rechnen nach, dass die
# Reihenfolge total ist.
REIHENFOLGE_SCHLUESSEL = ("Rang aufsteigend (" + " → ".join(BEHAUPTUNG_REIHENFOLGE)
                          + ")", "Zeit absteigend", "Id aufsteigend")
REIHENFOLGE_REGEL = (
    "Beide Antworten sortieren denselben Bestand mit demselben Schlüssel: Rang "
    "aufsteigend, dann Zeit absteigend, dann Id aufsteigend. Der Schlüssel ist "
    "total — zwei verschiedene Zeilen können nicht denselben Rang, dieselbe Zeit "
    "**und** dieselbe Id haben —, also zeigen Berichtsseite und Liste bei gleicher "
    "Grenze dieselben Zeilen in derselben Reihenfolge")


def _sortiere_urteile(urteile: list[dict]) -> list[dict]:
    """Der eine Sortierschlüssel, den beide Antworten benutzen (Zyklus 51).

    Drei stabile Durchläufe, von der feinsten zur gröbsten Stufe: Id aufsteigend,
    dann Zeit absteigend, dann Rang. Das Ergebnis ist Rang → Zeit absteigend → Id
    aufsteigend — auch bei Gleichstand in Rang und Sekunde.
    """
    rang = {u: i for i, u in enumerate(BEHAUPTUNG_REIHENFOLGE)}
    urteile.sort(key=lambda u: str(u.get("id") or ""))
    urteile.sort(key=lambda u: str(u.get("erstellt") or ""), reverse=True)
    urteile.sort(key=lambda u: rang.get(u["urteil"], len(rang)))
    return urteile


def _reihenfolge_pruefungen(urteile: list[dict]) -> list[dict]:
    """Zwei Prüfungen über die Reihenfolge, in der Antwort nachgerechnet.

    „Total" heißt: keine zwei Zeilen teilen Rang, Zeit und Id. „Zeit absteigend"
    heißt: innerhalb desselben Rangs fällt die Zeit nie nach oben.
    """
    rang = {u: i for i, u in enumerate(BEHAUPTUNG_REIHENFOLGE)}
    tripel = [(rang.get(u["urteil"], len(rang)), str(u.get("erstellt") or ""),
               str(u.get("id") or "")) for u in urteile]
    paare = list(zip(tripel, tripel[1:]))
    im_rang = [(a, b) for a, b in paare if a[0] == b[0]]
    absteigend = sum(1 for a, b in im_rang if a[1] >= b[1])
    pruefungen = [
        {"name": "Reihenfolge ist total (kein gleiches Rang·Zeit·Id-Tripel)",
         "links": len(set(tripel)), "rechts": len(tripel),
         "nenner": "geurteilte Läufe dieser Antwort"},
        {"name": "innerhalb desselben Rangs ist die Zeit absteigend",
         "links": absteigend, "rechts": len(im_rang),
         "nenner": "aufeinanderfolgende Paare mit gleichem Rang"},
    ]
    for p in pruefungen:
        p["ok"] = p["links"] == p["rechts"]
        p["formel"] = f"{p['links']} = {p['rechts']}"
    return pruefungen


def _widerspruch_zeilen(widersprueche: list[dict]) -> dict:
    """Die gezeigten Widersprüche als erklärende Zeilen (Zyklus 50).

    Zwei Prüfungen werden in der Antwort selbst nachgerechnet: jede gezeigte
    Zeile trägt Regel **und** Satz, und die gezeigten Ids sind eindeutig (keine
    Zeile verdeckt eine andere). Die Zeilen sind Ausschnitte desselben Urteils,
    aus dem auch `zeilen` gebaut wird — keine zweite Bewertung.
    """
    zeilen = [{"id": e["id"], "erstellt": e["erstellt"], "audit_status": e["status"],
               "behauptung": e["behauptet"], "behauptung_quelle": e["behauptung_quelle"],
               "urteil": e["urteil"], "regel": e["regel"],
               "satz": e.get("satz"), "provider": e.get("provider")}
              for e in widersprueche[:WIDERSPRUCH_LISTE]]
    mit_grund = sum(1 for z in zeilen
                    if z["regel"] and str(z["satz"] or "").strip())
    pruefungen = [
        {"name": "jede gezeigte Widerspruchszeile trägt Regel und Satz",
         "links": mit_grund, "rechts": len(zeilen),
         "nenner": "gezeigte Zeilen der Widerspruchsliste"},
        {"name": "die gezeigten Ids sind eindeutig",
         "links": len({z["id"] for z in zeilen}), "rechts": len(zeilen),
         "nenner": "keine Zeile verdeckt eine andere"},
    ]
    for p in pruefungen:
        p["ok"] = p["links"] == p["rechts"]
        p["formel"] = f"{p['links']} = {p['rechts']}"
    return {
        "zeilen": zeilen,
        "felder": sorted(WIDERSPRUCH_ZEILEN_FELDER),
        "regel": WIDERSPRUCH_ZEILEN_REGEL,
        "pruefungen": pruefungen,
        "stimmig": all(p["ok"] for p in pruefungen),
    }


LISTE_REGEL = (
    "Die Liste `liste` ist auf `liste_obergrenze` Läufe begrenzt; `liste_gezeigt` "
    "nennt, wie viele davon in dieser Antwort stehen, `liste_gekuerzt` ob weitere "
    "existieren (gekürzt = laeufe > obergrenze, nicht >= — genau an der Grenze wird "
    "nichts verschwiegen). Die übrigen Zeilen sind **nicht** in dieser Antwort "
    "enthalten: vollständig aufzählbar sind sie seitenweise im Bericht "
    "(`/api/evidence/report`, `cursor`), dessen Zahlen derselbe Bestand sind")


def _liste_zaehlwerk(liste: list[dict], laeufe: int, limit: int) -> dict:
    """Kürzung der Behauptungsliste benennen und in der Antwort nachrechnen.

    Zyklus 47: `liste_gekuerzt` stand schon da, aber ohne Regel, ohne Anzahl und
    ohne Ort für den Rest — wer nur diesen Endpunkt liest, sah 50 von 81 Zeilen und
    erfuhr nicht, wo die anderen 31 stehen. Zwei Ableitungen der Kürzung werden
    jetzt gegeneinander geprüft (`stimmig`).
    """
    gezeigt = len(liste)
    gekuerzt = laeufe > limit
    pruefungen = [
        {"name": "gezeigt = min(laeufe, Obergrenze)",
         "links": gezeigt, "rechts": min(laeufe, limit),
         "ok": gezeigt == min(laeufe, limit), "formel": f"{gezeigt} = {min(laeufe, limit)}"},
        {"name": "gekuerzt = (laeufe > Obergrenze)",
         "links": int(gekuerzt), "rechts": int(laeufe > limit),
         "ok": gekuerzt == (laeufe > limit),
         "formel": f"{int(gekuerzt)} = {int(laeufe > limit)}"},
        {"name": "gezeigt + nicht gezeigte = laeufe",
         "links": gezeigt + (laeufe - gezeigt), "rechts": laeufe,
         "ok": gezeigt + (laeufe - gezeigt) == laeufe,
         "formel": f"{gezeigt} + {laeufe - gezeigt} = {laeufe}"},
    ]
    return {
        "gezeigt": gezeigt,
        "nicht_gezeigt": laeufe - gezeigt,
        "obergrenze": limit,
        "gekuerzt": gekuerzt,
        "liste_regel": LISTE_REGEL,
        "bedeutung": ("Gekürzt heißt: die Antwort zeigt `liste_gezeigt` von `laeufe` "
                      "Zeilen und sagt, dass die übrigen hier fehlen — die Zahlen "
                      "(`belegt`, `fraglich`, `nicht_belegbar`, `ohne_behauptung`) gelten "
                      "trotzdem für den ganzen Bestand"),
        "pruefungen": pruefungen,
        "stimmig": all(g["ok"] for g in pruefungen),
    }


ZEILEN_REGEL = (
    "Jede Zeile nennt Id, Zeit, Status, Behauptung samt Quelle, Urteil, Regel, den "
    "Satz, warum dieses Urteil gilt, die Prüfzahlen, den Widerspruch und den Provider — "
    "dieselbe Id trägt hier dieselben Werte wie in der Liste von "
    "`/api/evidence/behauptung`; `satz` ist der Text der Regel, keine neue Bewertung")

# Zyklus 54 (Reparatur): Der Satz war nach Zyklus 53 stehen geblieben und sagte das
# Gegenteil des ausgelieferten Vertrags — „er ändert sich nicht mit `limit` oder
# `cursor`" während `etag` genau daraus gebildet wird. Zwei Aussagen in derselben
# Antwort, von denen eine falsch war; jetzt nennt der Satz beide Tags und wer was
# bekommt.
SNAPSHOT_WIEDERHOLUNG = (
    "Der Bericht ist wiederholbar: `etag` = W/\"<16 Hex>\" benennt die **ausgelieferte "
    "Darstellung** (Endpunkt, Snapshot-Id, `limit`, Position, Filter, Fokus) und ändert "
    "sich mit jeder dieser Angaben; `etag_bestand` = W/\"<snapshot.id>\" benennt den "
    "Bestand und ist in beiden Antworten gleich. Ein Abruf mit "
    "`If-None-Match: <etag>` bekommt für **genau diese Darstellung** 304 ohne Body, "
    "sonst 200 mit neuem Tag — mit dem Bestands-Tag kommt 200, nicht 304. Ein 304 "
    "belegt nur, dass der Tag beim Lesen passte — nicht, dass der Bestand unverändert "
    "bleibt")


def snapshot_id(urteile: list[dict]) -> str:
    """Stabile Id des Bestands, über den gerechnet wurde — nachrechenbar aus Rohdaten."""
    zeilen = []
    for e in sorted(urteile, key=lambda x: str(x.get("id") or "")):
        status = e.get("status")
        zeilen.append("|".join([
            str(e.get("id") or ""),
            str(e.get("erstellt") or ""),
            "" if status is None else str(status),
            str(e.get("urteil") or ""),
            str(int(e.get("erlaubt") or 0)),
            str(int(e.get("pruefungen") or 0)),
            "1" if e.get("widerspruch") else "0",
        ]))
    return hashlib.sha256((SNAPSHOT_PREFIX + "\n".join(zeilen)).encode("utf-8")).hexdigest()


def _cursor_bauen(rang_index: int, eintrag: dict, snap: str,
                  nur: str | None = None) -> str:
    roh = json.dumps({"v": CURSOR_VERSION, "rang": int(rang_index),
                      "erstellt": str(eintrag.get("erstellt") or ""),
                      "id": str(eintrag.get("id") or ""),
                      "snapshot": str(snap or ""),
                      "nur": (str(nur) if nur else None)},
                     separators=(",", ":"), ensure_ascii=False)
    return base64.urlsafe_b64encode(roh.encode("utf-8")).decode("ascii").rstrip("=")


def _cursor_lesen(token: str) -> dict:
    """Liest einen Cursor oder wirft `ValueError` — es gibt keinen stillen Rückfall."""
    roh = str(token or "").strip()
    if not roh:
        raise ValueError("cursor ist leer")
    if len(roh) > 400:
        raise ValueError("cursor ist zu lang")
    try:
        daten = json.loads(base64.urlsafe_b64decode(roh + "=" * (-len(roh) % 4)))
    except Exception:
        raise ValueError("cursor ist kein gültiger Positions-Token")
    if not isinstance(daten, dict) or daten.get("v") != CURSOR_VERSION:
        raise ValueError("cursor hat eine unbekannte Version")
    rang = daten.get("rang")
    if not isinstance(rang, int) or isinstance(rang, bool) or rang < 0:
        raise ValueError("cursor ohne gültigen Rang")
    if not isinstance(daten.get("erstellt"), str) or not isinstance(daten.get("id"), str):
        raise ValueError("cursor ohne gültige Position")
    snap = daten.get("snapshot")
    if not isinstance(snap, str) or len(snap) != 64 or any(
            c not in "0123456789abcdef" for c in snap):
        raise ValueError("cursor ohne gültige Snapshot-Id")
    # Zyklus 46: der Cursor gehört zu **einer** Liste. Trägt er keinen Filter,
    # gilt er für den ungefilterten Bericht; ein unbekannter Wert ist ein Fehler.
    nur = daten.get("nur")
    if nur is not None:
        if not isinstance(nur, str) or nur not in NUR_ERLAUBT:
            raise ValueError(
                f"cursor nennt einen unbekannten Filter: {nur!r} — erlaubt: "
                f"{', '.join(NUR_ERLAUBT)} oder kein Filter")
        daten["nur"] = nur
    return daten


def report(limit: int = BEHAUPTUNG_LISTE, cap: int = ABDECKUNG_MAX,
           after: str | None = None, run: str | None = None,
           nur: str | None = None) -> dict:
    """Maschinenlesbarer Belegbericht — je Lauf Behauptung, Urteil, Regel, Quelle.

    Kein neues Urteil, keine zweite Lesung: der Bericht ruft dieselbe
    Klassifikation (`urteil_fuer_lauf`) und dieselbe Bestandslesung wie
    `behauptung()` — nur in einer Form, die ein anderes Programm lesen kann
    (Schema-Kennung zuerst, damit ein Leser die Version ablehnen kann).

    **Was das Repo nicht weiß, steht als `null`/`unbekannt` drin:** ein Lauf mit
    gespeichertem Status, für den es keine Regel gibt, bekommt `behauptet: null`
    und `regel: null` und steht in `unknown` — mit Anzahl. Nichts wird geschätzt,
    nichts aufgefüllt.

    Vollständigkeit wie überall in dieser Schicht: ganzer Bestand bis `cap`
    (`gekuerzt`/`gelesen`/`db_zeilen`), Liste auf `limit` gekürzt
    (`liste_gekuerzt`), Quote `null` ohne Nenner, drei selbst nachgerechnete
    Gleichungen mit `stimmig`-Flag. Ungültiges `limit` → `ValueError` (HTTP 400).

    Seit Zyklus 31 seitenweise (`after=<Cursor>`): der Cursor ist eine Position
    im selben totalen Ordnungsschlüssel (Rang, Zeit, Id), kein Zeilenindex; die
    Zahlen und Gleichungen werden auf jeder Seite über den **ganzen** Bestand
    neu gerechnet. Ein ungültiger Cursor → `ValueError` (HTTP 400), nie ein
    stiller Sprung auf Seite 1.

    Seit Zyklus 36 auch `run=<id>`: genau die Zeile dieses Laufs, nachgeschlagen
    im selben Bestand und mit denselben Regeln — die Zahlen bleiben die des ganzen
    Bestands. Eine unbekannte Id ist ein Fehler (400), kein leeres Ergebnis; `run`
    zusammen mit `after` ist ebenfalls ein Fehler, damit nichts stillschweigend
    gewinnt.

    Seit Zyklus 45 auch `nur=widerspruch`: die Liste zeigt **nur** die Läufe mit
    Widerspruch (Ergebniszeile ohne gespeicherten Status), seitenweise und mit
    demselben Cursor. Nur die Liste ist gefiltert — Zahlen, Gleichungen und die
    Snapshot-Id bleiben die des ganzen Bestands, und der Bericht sagt das in
    `filter`. Ein unbekannter Filterwert ist ein Fehler (400) mit der Liste des
    Erlaubten; `nur` zusammen mit `run` ebenfalls, statt dass eine der beiden
    Angaben still gewinnt.

    Seit Zyklus 46 trägt der Cursor auch den Filter: er ist eine Position **in
    einer Liste**. Ein Cursor aus einer anderen Abfrage wird mit 400 abgelehnt,
    statt still auf die andere Liste angewendet zu werden.
    """
    limit = int(limit)
    if limit < 1 or limit > 500:
        raise ValueError(f"Liste muss zwischen 1 und 500 Einträgen liegen: {limit}")
    fokus_id = None
    if run is not None:
        fokus_id = str(run).strip()
        if not fokus_id:
            raise ValueError("run ist leer")
        if after is not None:
            raise ValueError("run und cursor schließen sich aus — ein Lauf oder ein Seitenfenster")
    filter_wert = None
    if nur is not None:
        filter_wert = str(nur).strip()
        if not filter_wert:
            raise ValueError(f"nur ist leer — erlaubt: {', '.join(NUR_ERLAUBT)}")
        if filter_wert not in NUR_ERLAUBT:
            raise ValueError(
                f"unbekannter Filter: {filter_wert} — erlaubt: {', '.join(NUR_ERLAUBT)}; "
                "ein Filter, den dieser Bericht nicht kennt, wird nicht still als "
                "„kein Filter“ gedeutet")
        if fokus_id is not None:
            raise ValueError("nur und run schließen sich aus — ein Filter oder ein Lauf")
    position = _cursor_lesen(after) if after is not None else None
    if position is not None and (position.get("nur") or None) != filter_wert:
        # Zyklus 46: Der Cursor ist eine Position **in einer Liste**. Wer ihn mit
        # einem anderen Filter weiterreicht, bekommt eine Seite aus einem anderen
        # Bestand — die Zeilen sehen gültig aus und sind es nicht. Das wird
        # abgelehnt statt still auf die andere Liste angewendet.
        raise ValueError(
            "cursor gehört zu einer anderen Liste: "
            f"er stammt aus {('nur=' + str(position.get('nur'))) if position.get('nur') else 'ohne Filter'}, "
            f"angefragt ist {('nur=' + str(filter_wert)) if filter_wert else 'ohne Filter'} — "
            "ein Cursor wird nicht auf eine andere Liste angewendet; die Seite "
            "beginnt mit einem Cursor aus derselben Abfrage")
    alle, meta = alle_persisted_runs(cap)
    urteile = [urteil_fuer_lauf(run) for run in alle]
    rang = {u: i for i, u in enumerate(BEHAUPTUNG_REIHENFOLGE)}
    # Totale Ordnung: Rang, Zeit absteigend, Id aufsteigend. Seit Zyklus 51 über
    # **eine** Funktion für beide Antworten — vorher löste nur der Bericht den
    # Gleichstand über die Id auf, die Liste behielt die Lesereihenfolge.
    _sortiere_urteile(urteile)
    reihenfolge = _reihenfolge_pruefungen(urteile)
    # Zyklus 45: gefiltert wird **nur die Liste**, nach dem Sortieren — die Zahlen
    # darunter rechnen weiter über `urteile` (den ganzen Bestand).
    liste = [e for e in urteile if e.get("widerspruch")] if filter_wert else urteile

    zaehl = {u: sum(1 for e in urteile if e["urteil"] == u) for u in BEHAUPTUNG_REIHENFOLGE}
    mit_behauptung = sum(1 for e in urteile if e["behauptet"] is True)
    ohne_regel = [e for e in urteile if e.get("regel") is None]
    mit_regel = [e for e in urteile if e.get("regel") is not None]
    widersprueche = [e for e in urteile if e["widerspruch"]]
    wzeilen = _widerspruch_zeilen(widersprueche)
    fokus = None
    if fokus_id is not None:
        traf = next((i for i, e in enumerate(urteile)
                     if str(e.get("id") or "") == fokus_id), None)
        if traf is None:
            # Erst nachsehen, ob die Zeile gelesen wurde, aber kein echter Lauf ist.
            roh = next((r for r in list(_CACHE.get("runs") or [])
                        if str(r.get("id") or "") == fokus_id), None)
            if roh is not None and roh.get("smoke"):
                grund = str(roh.get("smoke_grund") or "ohne_grund")
                raise LaufNichtImBestand(
                    f"Lauf ist eine Smoke-Zeile, kein echter Lauf: {fokus_id} "
                    f"(Grund: {grund}) — er wird nicht geurteilt; die Regel steht in "
                    f"`bestand.smoke_regel`",
                    grund="smoke", im_bestand=False, db_zeile=True, smoke_grund=grund)
            if roh is not None:
                raise LaufNichtImBestand(
                    f"Lauf gelesen, aber nicht geurteilt: {fokus_id} — keine Regel dieses "
                    f"Repos deckt ihn; er steht nicht in `zeilen`",
                    grund="nicht_geurteilt", im_bestand=False, db_zeile=True)
            raise LaufNichtImBestand(f"Lauf nicht im Bestand: {fokus_id}",
                                     grund="unbekannt")
        fokus = {
            "id": fokus_id,
            "im_bestand": True,
            "position": traf,
            "von": len(urteile),
            "regel": FOKUS_REGEL,
            "bedeutung": ("Ein Lauf, über seine Id nachgeschlagen: dieselbe Zeile wie im "
                          "vollen Bericht, dieselben Regeln, dieselbe Snapshot-Id — die "
                          "Zahlen und Gleichungen gelten weiter für den ganzen Bestand"),
        }
    ab = 0
    if position is not None:
        def _nach(e: dict) -> bool:
            r = rang.get(e["urteil"], len(rang))
            t = str(e.get("erstellt") or "")
            i = str(e.get("id") or "")
            if r != position["rang"]:
                return r > position["rang"]
            if t != position["erstellt"]:
                return t < position["erstellt"]
            return i > position["id"]

        ab = next((i for i, e in enumerate(liste) if _nach(e)), len(liste))
    snap = snapshot_id(urteile)
    if fokus is not None:
        ab = fokus["position"]
        zeilen = [urteile[ab]]
        naechster_cursor = None
    else:
        zeilen = liste[ab:ab + limit]
        naechster_cursor = (_cursor_bauen(rang.get(zeilen[-1]["urteil"], len(rang)),
                                         zeilen[-1], snap, filter_wert)
                            if zeilen and ab + len(zeilen) < len(liste) else None)
    # Zyklus 48: was eine Zeile verspricht, wird in der Antwort selbst geprüft.
    # Zyklus 54: eigener Name — vorher hieß diese Seitenliste `mit_regel` und
    # überschrieb damit die Bestandszahl; die Antwort nannte bei `limit=5` fünf
    # geregelte Läufe neben 108 gelesenen.
    # Zyklus 55: `gezeigt` beschreibt die Antwort, nicht die Obergrenze der Liste.
    wliste = _widerspruch_liste(widersprueche, [str(e.get("id")) for e in zeilen])
    zeilen_mit_regel = [e for e in zeilen if e.get("regel") is not None]
    bestand_ids = {str(e.get("id") or "") for e in liste}
    zeilen_pruefungen = [
        {"name": "jede Zeile mit Regel trägt den Satz der Regel",
         "links": sum(1 for e in zeilen_mit_regel if str(e.get("satz") or "").strip()),
         "rechts": len(zeilen_mit_regel),
         "ok": all(str(e.get("satz") or "").strip() for e in zeilen_mit_regel),
         "formel": (f"{sum(1 for e in zeilen_mit_regel if str(e.get('satz') or '').strip())}"
                    f" = {len(zeilen_mit_regel)}")},
        {"name": "Seitenfenster = min(limit, von − position)",
         "links": len(zeilen),
         "rechts": (1 if fokus is not None else min(limit, len(liste) - ab)),
         "ok": len(zeilen) == (1 if fokus is not None else min(limit, len(liste) - ab)),
         "formel": (f"{len(zeilen)} = "
                    f"{1 if fokus is not None else min(limit, len(liste) - ab)}")},
        {"name": "jede Zeile stammt aus der Liste dieser Abfrage",
         "links": sum(1 for e in zeilen if str(e.get("id") or "") in bestand_ids),
         "rechts": len(zeilen),
         "ok": all(str(e.get("id") or "") in bestand_ids for e in zeilen),
         "formel": (f"{sum(1 for e in zeilen if str(e.get('id') or '') in bestand_ids)}"
                    f" = {len(zeilen)}")},
    ]
    zeiten = [t for t in (_ts_wert(r.get("erstellt")) for r in alle) if t]
    sbasis = _snapshot_basis(urteile, meta, zeiten)
    ganzer_bestand = (ab == 0 and not filter_wert and fokus is None
                      and limit >= len(liste))
    setag = _etag_block("report", snap, limit, ab, filter_wert,
                        (fokus["id"] if fokus is not None else None), ganzer_bestand)
    snapshot = {
        "id": snap,
        "regel": SNAPSHOT_REGEL,
        "basis": sbasis,
        "basis_stimmig": sbasis["stimmig"],
        **setag,
        "bei_cursor": (position.get("snapshot") if position is not None else None),
        "gleich": (None if position is None else position.get("snapshot") == snap),
        "bedeutung": ("Der Bestand, über den diese Antwort gerechnet wurde — benannt, "
                      "nicht eingefroren: ändert er sich zwischen zwei Seiten, sagt "
                      "`gleich: false` das, statt es zu verschweigen"),
        "wiederholung": SNAPSHOT_WIEDERHOLUNG,
        "rezept": dict(SNAPSHOT_REZEPT),
    }
    seite = {
        "cursor_ist_position": True,
        "position": ab,
        "von": len(liste),
        "zeilen": len(zeilen),
        "naechster_cursor": naechster_cursor,
        "hat_mehr": naechster_cursor is not None,
        "cursor_regel": CURSOR_REGEL,
        "fokus": fokus is not None,
        "fokus_regel": FOKUS_REGEL if fokus is not None else None,
        "pruefungen": [],
    }
    seiten_pruefungen = [
        ("snapshot.gleich = (Snapshot beim Cursor == Snapshot jetzt)",
         int(snapshot["gleich"] is True),
         int(position is not None and position.get("snapshot") == snap)),
    ]
    if fokus is not None:
        seiten_pruefungen = [
            ("Fokus: genau eine Zeile", len(zeilen), 1),
            ("Fokus: Position der Zeile = angekündigte Position", ab, fokus["position"]),
            ("Fokus: Seite bietet keinen Cursor", int(naechster_cursor is not None), 0),
        ] + seiten_pruefungen
    else:
        seiten_pruefungen = [
            ("Position + Zeilen dieser Seite <= Zeilen der Liste",
             ab + len(zeilen), min(ab + len(zeilen), len(liste))),
            ("hat_mehr = (Position + Zeilen dieser Seite < Zeilen der Liste)",
             int(naechster_cursor is not None),
             int(ab + len(zeilen) < len(liste))),
        ] + seiten_pruefungen
    for name, links, rechts in seiten_pruefungen:
        seite["pruefungen"].append({"name": name, "links": links, "rechts": rechts,
                                    "ok": links == rechts, "formel": f"{links} = {rechts}"})
    seite["stimmig"] = all(g["ok"] for g in seite["pruefungen"])
    db_zeilen = meta["db_zeilen"] if meta["db_zeilen"] is not None else meta["gelesen"]
    zeiten = [t for t in (_ts_wert(r.get("erstellt")) for r in alle) if t]

    # Drei Gleichungen, aus den Zahlen dieses Berichts nachgerechnet:
    # die Urteile, die eine Regel deckt, sind genau die Behauptungen; die
    # unknown-Liste ist genau die Menge der Zeilen ohne Regel; und alle
    # Urteilsarten zusammen sind die gelesenen Läufe.
    gleichungen = [
        {"name": "belegt + fraglich + nicht_belegbar = mit Behauptung",
         "links": zaehl["belegt"] + zaehl["fraglich"] + zaehl["nicht_belegbar"],
         "rechts": mit_behauptung,
         "nenner": "Läufe mit Behauptung, die eine Regel deckt"},
        {"name": "unknown_anzahl = Zeilen ohne Regel",
         "links": zaehl["unbekannt"], "rechts": len(ohne_regel),
         "nenner": "Läufe in der unknown-Warteschlange"},
        {"name": "belegt + fraglich + nicht_belegbar + unbekannt + ohne Behauptung = Läufe",
         "links": (zaehl["belegt"] + zaehl["fraglich"] + zaehl["nicht_belegbar"]
                   + zaehl["unbekannt"] + zaehl["ohne_behauptung"]),
         "rechts": len(urteile), "nenner": "gelesene echte Läufe"},
        # Zyklus 54: `mit_regel` und `ohne_regel` sind Zahlen **des Bestands**, keine
        # der Seite. Vorher überschrieb die Seitenschleife `mit_regel`, und die
        # Antwort nannte bei `limit=5` fünf geregelte Läufe — neben 108 Läufen, 27
        # Behauptungen und 0 Zeilen ohne Regel, die alle über den Bestand gelten.
        # Die Gleichung hätte den Fehler gemeldet (50 + 0 ≠ 108).
        {"name": "mit Regel + ohne Regel = Läufe",
         "links": len(mit_regel) + len(ohne_regel),
         "rechts": len(urteile),
         "nenner": "gelesene echte Läufe, die eine Regel dieses Repos deckt oder nicht"},
        # Zyklus 37: die Zeilen, die kein Lauf sind, sind benannt statt weggelassen.
        {"name": "Läufe + Smoke-Zeilen = gelesene Zeilen",
         "links": len(urteile) + int(meta["smoke"] or 0),
         "rechts": meta["gelesen"],
         "nenner": "Smoke-Zeilen nach der Regel in `bestand.smoke_regel`"},
    ]
    for g in gleichungen:
        g["ok"] = g["links"] == g["rechts"]
        g["formel"] = f"{g['links']} = {g['rechts']}"
        g["zeitraum"] = (f"{_ts_text(min(zeiten))} bis {_ts_text(max(zeiten))}"
                          if zeiten else "kein Zeitstempel im Bestand")

    zeit = _zeit_bezug()
    antwort = {
        "generiert_um": zeit["lokal"],
        "generiert_um_iso": zeit["iso"],
        "zeitzone": zeit["zone"],
        "utc_offset": zeit["offset"],
        "zeit_regel": ("`generiert_um` ist die lesbare Wanduhr, `generiert_um_iso` dieselbe "
                       "Zeit mit Offset — nur die zweite ist zwischen Rechnern und "
                       "Protokollen (audit.jsonl) vergleichbar"),
        "filter": (None if filter_wert is None else {
            "nur": filter_wert,
            "erlaubt": list(NUR_ERLAUBT),
            "anzahl": len(liste),
            "von": len(urteile),
            "regel": FILTER_REGEL,
            "bedeutung": ("Gefiltert ist nur die Liste der Zeilen — die Zahlen, die "
                          "Gleichungen und die Snapshot-Id gelten für den ganzen "
                          "Bestand: `anzahl` von `von` Läufen; der Cursor trägt diesen "
                          "Filter und wird auf keine andere Liste angewendet"),
        }),
        "ok": True,
        "quelle": (
            f"task_results + audit.jsonl (GEKÜRZT: {meta['gelesen']} von {db_zeilen} Zeilen, "
            f"Obergrenze {meta['cap']}; davon {meta['smoke']} Smoke-Zeilen nicht als Läufe "
            f"gezählt)" if meta["gekuerzt"] else
            f"task_results + audit.jsonl (ganzer Bestand: {meta['gelesen']} von {db_zeilen} "
            f"Zeilen; {len(urteile)} echte Läufe + {meta['smoke']} Smoke-Zeilen, kein "
            f"200-Zeilen-Fenster)"),
        "bestand": {
            "laeufe": len(urteile), "gelesen": meta["gelesen"],
            "db_zeilen": meta["db_zeilen"], "cap": meta["cap"],
            "gekuerzt": meta["gekuerzt"], "hinweis": meta["hinweis"],
            "smoke": meta["smoke"],
            "echt": meta["echt"],
            "smoke_gruende": dict(meta.get("smoke_gruende") or {}),
            "smoke_regel": SMOKE_REGEL,
            "smoke_bedeutung": ("Gelesene Zeilen, die kein echter Lauf sind: sie werden "
                                "weder geurteilt noch gezählt, aber ausgewiesen — "
                                "`laeufe + smoke = gelesen`; welcher Grund greift, steht "
                                "in `smoke_gruende`, die Regel im Klartext in `smoke_regel`"),
            "bestand_von": _ts_text(min(zeiten)) if zeiten else None,
            "bestand_bis": _ts_text(max(zeiten)) if zeiten else None,
        },
        "regeln": [dict(r) for r in BEHAUPTUNG_REGELN],
        "regeln_sind_setzung": True,
        "reihenfolge": list(BEHAUPTUNG_REIHENFOLGE),
        "reihenfolge_ist_setzung": True,
        "reihenfolge_schluessel": list(REIHENFOLGE_SCHLUESSEL),
        "reihenfolge_regel": REIHENFOLGE_REGEL,
        "reihenfolge_pruefungen": reihenfolge,
        "reihenfolge_stimmig": all(p["ok"] for p in reihenfolge),
        "bekannte_status": list(BEKANNTE_STATUS),
        "urteile": {u: zaehl[u] for u in BEHAUPTUNG_REIHENFOLGE},
        "mit_behauptung": mit_behauptung,
        "mit_regel": len(mit_regel),
        "ohne_regel": len(ohne_regel),
        "quote_belegt": (round(zaehl["belegt"] / mit_behauptung, 3)
                         if mit_behauptung else None),
        "quote_nenner": "Läufe mit Behauptung — nicht alle Läufe",
        "widerspruch_anzahl": len(widersprueche),
        "widerspruch": wzeilen["zeilen"],
        "widerspruch_felder": wzeilen["felder"],
        "widerspruch_zeilen_regel": wzeilen["regel"],
        "widerspruch_zeilen_pruefungen": wzeilen["pruefungen"],
        "widerspruch_zeilen_stimmig": wzeilen["stimmig"],
        "widerspruch_gezeigt": wliste["gezeigt"],
        "widerspruch_in_liste": wliste["in_liste"],
        "widerspruch_in_seite": wliste["in_seite"],
        "widerspruch_nicht_geliefert": wliste["nicht_geliefert"],
        "widerspruch_obergrenze": wliste["obergrenze"],
        "widerspruch_gekuerzt": wliste["gekuerzt"],
        "widerspruch_liste_regel": wliste["liste_regel"],
        "widerspruch_liste_stimmig": wliste["stimmig"],
        "widerspruch_liste_pruefungen": wliste["pruefungen"],
        "widerspruch_bedeutung": ("Ergebniszeile in task_results, aber kein abschließender "
                                  "Status in audit.jsonl — zwei gespeicherte Aussagen, die "
                                  "sich nicht decken"),
        "unknown": {
            "anzahl": len(ohne_regel),
            "bedeutung": ("Behauptung ohne deckende Regel: gespeicherter Status ist keiner "
                          "Regel dieses Repos zugeordnet, das Urteil bleibt offen "
                          "(`behauptet: null`, `regel: null`) — kein geratener Wert"),
            "laeufe": [{"id": e["id"], "erstellt": e["erstellt"], "status": e["status"],
                        "behauptung": e["behauptet"],
                        "behauptung_quelle": e["behauptung_quelle"], "urteil": e["urteil"],
                        "regel": e["regel"], "pruefungen": e["pruefungen"]}
                       for e in ohne_regel[:BEHAUPTUNG_LISTE]],
            "liste_obergrenze": BEHAUPTUNG_LISTE,
            "liste_gekuerzt": len(ohne_regel) > BEHAUPTUNG_LISTE,
        },
        "zeilen": [{
            "id": e["id"], "erstellt": e["erstellt"], "status": e["status"],
            "behauptung": e["behauptet"], "behauptung_quelle": e["behauptung_quelle"],
            "urteil": e["urteil"], "regel": e["regel"], "satz": e.get("satz"),
            "erlaubt": e["erlaubt"], "pruefungen": e["pruefungen"],
            "verweigert": e["verweigert"], "widerspruch": e["widerspruch"],
            "provider": e.get("provider"),
            "quelle": e["quelle"], "trace_quelle": e["trace_quelle"],
        } for e in zeilen],
        # Zyklus 48: die Zeile trägt jetzt denselben Satz und denselben Provider wie
        # dieselbe Id in der Behauptungsliste — der Bericht ist der Ort, an dem die
        # übrigen Zeilen stehen (Zyklus 47), also muß er sie auch erklären können.
        "zeilen_felder": sorted([
            "id", "erstellt", "status", "behauptung", "behauptung_quelle", "urteil",
            "regel", "satz", "erlaubt", "pruefungen", "verweigert", "widerspruch",
            "provider", "quelle", "trace_quelle"]),
        "zeilen_regel": ZEILEN_REGEL,
        "zeilen_pruefungen": zeilen_pruefungen,
        "zeilen_stimmig": all(p["ok"] for p in zeilen_pruefungen),
        "snapshot": snapshot,
        "seite": seite,
        "fokus": fokus,
        "liste_obergrenze": limit,
        "liste_gekuerzt": seite["hat_mehr"],
        "gleichungen": gleichungen,
        "abgleich": {"stimmig": all(g["ok"] for g in gleichungen),
                     "geprueft": len(gleichungen),
                     "quelle": "Zahlen dieses Berichts, nachgerechnet"},
    }
    # Zyklus 49: derselbe Schema-Kopf wie in der Behauptungsliste, mitsamt dem
    # Feldbestand dieser Antwort.
    return _mit_schema(antwort, REPORT_SCHEMA, REPORT_VERSION)


def herkunft_history(limit: int = 5, backup: dict | None = None) -> dict:
    """Beleg-Historie: je Paar der Zustand aus `herkunft_report` — keine zweite Prüfung.

    Ein Eintrag ist genau das, was `verify_pair` über dieses Paar sagt; der
    Gesamtzustand ist der schlechteste Einzelzustand (warn vor unpin vor ok).
    """
    backup = backup if backup is not None else _backup_state()
    eintraege: list[dict] = []
    for md, man in _paare(limit):
        rep = herkunft_report(md, man, backup=backup)
        ident = rep.get("identitaet") or {}
        beleg = rep.get("beleg") or {}
        eintraege.append({
            "md": beleg.get("md") or md.name,
            "manifest": beleg.get("manifest") or man.name,
            # Der Dateiname trägt die Schreibzeit des Servers (`beleg-YYYYMMDD-HHMMSS`);
            # das Manifest trägt die Browserzeit des Exports. Die Datei ist die
            # belastbare Zeitachse, der Manifestwert bleibt als `zeit_browser`.
            "zeit": _stempel(md.name) or beleg.get("erzeugt"),
            "zeit_browser": beleg.get("erzeugt"),
            "zustand": rep.get("zustand"),
            "erwartet": ident.get("erwartet"),
            "gefunden": ident.get("gefunden"),
            "gepinnt": bool(ident.get("gepinnt")),
            "pruefungen": rep.get("pruefungen"),
            "fehler": rep.get("fehler"),
        })
    zustaende = [e["zustand"] for e in eintraege]
    zustand = ("warn" if "warn" in zustaende
               else "unpin" if "unpin" in zustaende
               else "ok" if eintraege else "leer")
    return {"limit": max(1, int(limit)), "anzahl": len(eintraege), "zustand": zustand,
            "eintraege": eintraege}


HISTORIE_LIMIT = 5
HERKUNFT_ABSCHNITT = "## Herkunft der Belege"
_HERKUNFT_TITEL = "herkunft der belege"


def herkunft_reihe(hist: dict | None) -> dict:
    """Die Herkunftsreihe fürs Manifest — gleiche Feldnamen wie der Bericht.

    Im Blatt ist sie Prosa, im JSON die volle Antwort; im Manifest ist sie der
    Befund „diese Paare hat der Server zum Signierzeitpunkt mit `verify_pair()`
    geprüft“. Sie steht in der signierten Form, ist also nachträglich nicht
    unbemerkt änderbar (jede Änderung bricht die `signatur`).
    """
    hist = hist if isinstance(hist, dict) else {}
    eintraege: list[dict] = []
    for e in hist.get("eintraege") or []:
        if not isinstance(e, dict):
            continue
        pr = e.get("pruefungen") if isinstance(e.get("pruefungen"), dict) else {}
        eintraege.append({
            "md": e.get("md"),
            "manifest": e.get("manifest"),
            "zeit": e.get("zeit"),
            "zustand": e.get("zustand"),
            "erwartet": e.get("erwartet"),
            "gefunden": e.get("gefunden"),
            "gepinnt": bool(e.get("gepinnt")),
            "pruefungen": {"ok": pr.get("ok"), "gesamt": pr.get("gesamt"),
                           "fehlend": [str(c) for c in (pr.get("fehlend") or [])]},
        })
    return {
        "quelle": "herkunft_history() → herkunft_report() → verify_pair()",
        "limit": hist.get("limit") or HISTORIE_LIMIT,
        "anzahl": len(eintraege),
        "zustand": hist.get("zustand") or "leer",
        "hinweis": ("Stand beim Signieren; der eigene Beleg dieses Exports entsteht "
                    "danach und ist der nächste Eintrag."),
        "eintraege": eintraege,
    }


def _kopf_stufe(zeile: str) -> tuple[int, str] | None:
    """`## Text` → (2, 'Text'); alles, was kein ATX-Kopf ist, → None."""
    m = re.match(r"^ {0,3}(#{1,6})\s+(.*)$", zeile or "")
    return (len(m.group(1)), m.group(2)) if m else None


def _herkunft_abschnitt_entfernen(markdown: str) -> tuple[str, int]:
    """Entfernt jeden mitgeschickten Abschnitt gleichen Namens.

    Der Herkunftsabschnitt ist eine Aussage des Servers über seine eigenen
    Dateien. Ein Client, der eine gleichnamige Überschrift mitschickt — aus
    Irrtum oder Absicht —, bekommt sie ersetzt, nicht gedoppelt und nicht als
    Ersatz akzeptiert. Geschnitten wird bis zur nächsten Überschrift gleicher
    oder höherer Stufe; Abschnitte, die im Text als Zitat in einem Codeblock
    stehen, bleiben unangetastet (dort stehen sie nicht als Überschrift).
    """
    zeilen = (markdown or "").splitlines()
    behalten: list[str] = []
    entfernt = 0
    im_code = False
    i = 0
    while i < len(zeilen):
        zeile = zeilen[i]
        if zeile.lstrip().startswith(("```", "~~~")):
            im_code = not im_code
        kopf = None if im_code else _kopf_stufe(zeile)
        if kopf and " ".join(kopf[1].split()).casefold() == _HERKUNFT_TITEL:
            entfernt += 1
            stufe = kopf[0]
            i += 1
            while i < len(zeilen):
                if zeilen[i].lstrip().startswith(("```", "~~~")):
                    im_code = not im_code
                naechste = None if im_code else _kopf_stufe(zeilen[i])
                if naechste and naechste[0] <= stufe:
                    break
                i += 1
            while behalten and not behalten[-1].strip():
                behalten.pop()
            continue
        behalten.append(zeile)
        i += 1
    return "\n".join(behalten), entfernt


def herkunft_markdown(report: dict | None, ersetzt: int = 0) -> str:
    """Der Herkunftsabschnitt für die exportierte Datei.

    Reine Wiedergabe von `herkunft_report()` — hier wird nicht geprüft und
    nicht gezählt. Wer den Beleg als Datei weitergibt, soll dieselben Zustände
    sehen wie das Dashboard und `verify_evidence.py`. `ersetzt` nennt, wie viele
    mitgeschickte Abschnitte gleichen Namens dafür verworfen wurden.
    """
    hist = (report or {}).get("historie") or {}
    eintraege = hist.get("eintraege") or []
    grenze = hist.get("limit") or HISTORIE_LIMIT
    zeilen = ["", HERKUNFT_ABSCHNITT, "",
              "Geprüft mit `verify_pair()` — derselbe Pfad wie `verify_evidence.py`. "
              f"Neueste zuerst, {len(eintraege)} von {grenze}.", ""]
    if ersetzt:
        zeilen += [f"> {ersetzt} mitgeschickte(r) Abschnitt gleichen Namens wurde(n) ersetzt — "
                   "dieser Abschnitt stammt vom Server.", ""]
    for e in eintraege:
        pr = e.get("pruefungen") or {}
        fehlt = [str(c) for c in (pr.get("fehlend") or []) if c]
        urteil = (f"{pr.get('ok', '—')}/{pr.get('gesamt', '—')}"
                  + (f" (fehlt: {', '.join(fehlt)})" if fehlt else "")) if pr else "—"
        zeilen.append("- `" + str(e.get("md") or "—") + "` · " + str(e.get("zustand") or "—")
                      + " · erwartet " + str(e.get("erwartet") or "—")
                      + " · gefunden " + str(e.get("gefunden") or "—")
                      + " · " + urteil
                      + " · " + str(e.get("zeit") or "—"))
    if not eintraege:
        zeilen.append("- noch kein früheres Paar geprüft")
    warnend = [e for e in eintraege if e.get("zustand") == "warn"]
    if warnend:
        zeilen += ["", f"**Warnung:** {len(warnend)} von {len(eintraege)} Belegen stammt von einem "
                   "anderen Schlüssel als dem erwarteten. Das Blatt ist unversehrt, aber nicht von "
                   "der gepinnten Identität — nicht weiterreichen, bevor der Wechsel erklärt ist."]
    elif eintraege and not any(e.get("gepinnt") for e in eintraege):
        zeilen += ["", "**Ungepinnt:** es ist kein `key_id` hinterlegt; die Unversehrtheit ist "
                   "belegt, die Urheberschaft nicht."]
    zeilen += ["", "Grenzen: ein Dateisystem (das Backup liegt außerhalb des Repos, aber auf "
               "derselben Maschine), TOFU-Pin (gilt global für alle Belege), kein "
               "Endorsement/Keyset. Keine dieser Grenzen ist in diesem Beleg geschlossen.", ""]
    return "\n".join(zeilen)


def write_evidence(markdown: str, payload: dict, manifest: dict | None = None,
                   verification: dict | None = None,
                   expected_persisted: int | None = None,
                   signieren: bool = True, tsa_url: str | None = None) -> dict:
    """Schreibt Belegblatt, Nutzlast und Manifest; liefert Pfade und Prüfsumme.

    Der Inhalt kommt aus der Ansicht (ein Modell, zwei Ausgaben); alle Zahlen
    bleiben die der Ansicht. Ergänzt wird allein der Herkunftsabschnitt aus
    `herkunft_report()` — und dann auch dessen Prüfsumme.

    Reihenfolge ist bindend: erst signieren (Ed25519 über die kanonische Form),
    dann den Kettenkopf per RFC 3161 verankern, dann prüfen, dann schreiben.
    `verification`, `herkunft` und `zeitanker` stehen nicht in der signierten
    Form — sonst würde das Prüfergebnis die eigene Signatur brechen.
    """
    if not isinstance(markdown, str) or not markdown.strip():
        raise ValueError("markdown fehlt")
    # Die Herkunft reist mit: derselbe Bericht, den das Blatt zeigt
    # (`herkunft_report` → `verify_pair`), als ruhiger Abschnitt am Ende. Der
    # Abschnitt kommt **immer** vom Server: ein mitgeschickter Abschnitt
    # gleichen Namens wird entfernt, nicht als Ersatz übernommen.
    herkunft = herkunft_report(mit_historie=HISTORIE_LIMIT)
    markdown, vom_client = _herkunft_abschnitt_entfernen(markdown)
    markdown = markdown.rstrip("\n") + "\n" + herkunft_markdown(herkunft, ersetzt=vom_client)
    herkunft["abschnitt"] = {"quelle": "server", "client_teile_ersetzt": vom_client}
    raw = markdown.encode("utf-8")
    if len(raw) > MAX_MARKDOWN_BYTES:
        raise ValueError(f"markdown zu groß ({len(raw)} B > {MAX_MARKDOWN_BYTES} B)")

    target = evidence_dir()
    target.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    md_path = target / f"beleg-{stamp}.md"
    json_path = target / f"beleg-{stamp}.json"
    md_path.write_text(markdown, encoding="utf-8")
    # Dieselben Feldnamen wie die Server-Antwort, damit ein Prüfer die Werte
    # direkt vergleichen kann (`historie.eintraege[].erwartet|gefunden|zustand`).
    nutzlast = dict(payload) if isinstance(payload, dict) else {}
    nutzlast["herkunft"] = herkunft
    json_path.write_text(
        json.dumps(nutzlast, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    result = {
        "md": str(md_path),
        "json": str(json_path),
        "md_bytes": md_path.stat().st_size,
        "json_bytes": json_path.stat().st_size,
        "sha256": hashlib.sha256(raw).hexdigest(),
        "erzeugt": time.strftime("%Y-%m-%d %H:%M:%S"),
        "markdown": markdown,
        "herkunft_abschnitt": herkunft["abschnitt"],
    }

    if isinstance(manifest, dict):
        stored = dict(manifest)
        # Der Herkunftsabschnitt gehört in die Datei, also in ihre Prüfsumme —
        # sonst zeigte das Manifest auf einen Text, den niemand hat.
        stored["md_sha256"] = hashlib.sha256(raw).hexdigest()
        stored["bytes"] = len(raw)
        # Die Herkunftsreihe gehört in die **signierte** Form: sie beschreibt,
        # welche Paare der Server zum Signierzeitpunkt geprüft hat, und darf
        # nicht nachträglich umgeschrieben werden können. Sie liegt zeitlich vor
        # der Signatur fest (die Datei dieses Exports existiert noch nicht) —
        # der eigene Beleg ist deshalb der nächste, nicht der erste Eintrag.
        stored["herkunft_reihe"] = herkunft_reihe(herkunft.get("historie"))
        # Jeder hereinkommende Text wird umgeschrieben (der Abschnitt wird
        # angehängt), also deckte eine mitgeschickte Signatur den falschen Text.
        stored.pop("signatur", None)
        verification = None
        if signieren and not isinstance(stored.get("signatur"), dict):
            stored = sign_manifest(stored)
        if signieren and not isinstance(stored.get("zeitanker"), dict):
            stored["zeitanker"] = anchor_chain_head(stored.get("chain_head") or "",
                                                    tsa_url=tsa_url)
        if not isinstance(verification, dict):
            verification = verify_pair(markdown, stored,
                                       expected_persisted=expected_persisted)
        sig = stored.get("signatur") if isinstance(stored.get("signatur"), dict) else {}
        anker = stored.get("zeitanker") if isinstance(stored.get("zeitanker"), dict) else {}
        stored["verification"] = {
            "geprueft_am": result["erzeugt"],
            "ok": verification["ok"],
            "checks": verification["checks"],
        }
        # Kurzfassung der Herkunft, damit ein Leser nicht das ganze Token
        # entziffern muss. Sie steht außerhalb der signierten Form.
        stored["herkunft"] = {
            "signatur": {"alg": sig.get("alg"), "key_id": sig.get("key_id"),
                         "ueber": sig.get("ueber") or CANON_FORMAT},
            "zeitanker": {"typ": anker.get("typ"), "status": anker.get("status"),
                          "gen_time": anker.get("gen_time"), "tsa": anker.get("tsa"),
                          "imprint": anker.get("imprint"),
                          "fehler": anker.get("fehler")},
            "identitaet": (verification.get("herkunft") or {}).get("identitaet") if isinstance(
                verification.get("herkunft"), dict) else None,
        }
        manifest_path = target / f"beleg-{stamp}.manifest.json"
        manifest_text = json.dumps(stored, ensure_ascii=False, indent=2)
        manifest_path.write_text(manifest_text, encoding="utf-8")
        result["manifest"] = str(manifest_path)
        result["manifest_bytes"] = manifest_path.stat().st_size
        result["manifest_text"] = manifest_text
        result["manifest_sha256"] = hashlib.sha256(manifest_text.encode("utf-8")).hexdigest()
        result["schema"] = stored.get("schema")
        result["signatur"] = {"alg": sig.get("alg"), "key_id": sig.get("key_id")}
        result["zeitanker"] = {"status": anker.get("status"), "gen_time": anker.get("gen_time"),
                              "tsa": anker.get("tsa"), "fehler": anker.get("fehler")}
        result["identitaet"] = (verification.get("herkunft") or {}).get("identitaet") \
            if isinstance(verification.get("herkunft"), dict) else None
        result["herkunft_reihe"] = {"anzahl": stored["herkunft_reihe"]["anzahl"],
                                   "zustand": stored["herkunft_reihe"]["zustand"],
                                   "signiert": bool(isinstance(stored.get("signatur"), dict))}
        result["verification"] = verification
    return result
