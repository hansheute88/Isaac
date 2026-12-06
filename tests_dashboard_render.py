"""Dashboard-Render-Contract (Kategorie E — Demo/Simulation, keine Kernel-Logik).

Prüft die Single-File-UI ohne Browser:

1. HTML-Struktur (Tag-Balance) und keine externen Font-Requests
2. Keine Mock-/Zufallsdaten-Marker im UI
3. State-Key-Kontrakt gegen ``MonitorServer._build_state``
4. Inline-JS-Syntax via ``node --check`` (übersprungen ohne node)
5. Alle Ansichten rendern gegen echte State-Shapes (Node-Harness, übersprungen ohne node)

Die Node-Teile überspringen sich selbst, wenn ``node`` fehlt; die Python-Teile
laufen immer. Kein Netzwerkzugriff.
"""
from __future__ import annotations
import tests_isolation  # noqa: F401 — ISAAC_DATA_DIR zeigt auf ein prozess-eigenes Temp-Verzeichnis (Zyklus 17)


import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path

os.environ.setdefault("ISAAC_DISABLE_VECTOR_MEMORY", "1")

DASHBOARD = Path(__file__).parent / "dashboard.html"

VOID_TAGS = {
    "meta", "link", "br", "hr", "img", "input", "source", "area", "base",
    "col", "embed", "param", "track", "wbr",
    "circle", "line", "path", "rect", "stop", "use", "polygon", "polyline",
}

# Keys, die _build_state() tatsächlich liefert.
STATE_KEYS = {
    "ts", "paused", "memory", "executor", "logic", "audit", "providers", "tools",
    "browser_catalog", "provider_configs", "settings", "gate", "running",
    "directives", "open_questions", "regelwerk", "empathie", "watchdog",
    "blacklist", "neural", "governance", "now", "goals", "missions",
    "remote_smoke", "background",
}

NAVS = [
    "cockpit", "tasks", "topology", "structure", "playground",
    "providers", "tools", "neural", "governance", "signals", "settings",
]


def _html() -> str:
    return DASHBOARD.read_text(encoding="utf-8")


def _inline_script(html: str) -> str:
    blocks = re.findall(r"<script>(.*?)</script>", html, re.S)
    if len(blocks) != 1:
        raise AssertionError(f"erwarte genau 1 inline <script>, gefunden {len(blocks)}")
    return blocks[0]


def _node() -> str | None:
    return shutil.which("node")


class _Balance(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[tuple[str, tuple[int, int]]] = []
        self.errors: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag in VOID_TAGS:
            return
        self.stack.append((tag, self.getpos()))

    def handle_endtag(self, tag):
        if tag in VOID_TAGS:
            return
        if not self.stack:
            self.errors.append(f"zusaetzliches </{tag}> bei {self.getpos()}")
            return
        open_tag, pos = self.stack.pop()
        if open_tag != tag:
            self.errors.append(f"</{tag}> schliesst <{open_tag}> von {pos} bei {self.getpos()}")


def _empty_state() -> dict:
    return {
        "ts": "00:00:00", "paused": False, "memory": {}, "executor": {}, "logic": {},
        "audit": {}, "providers": [], "tools": [], "browser_catalog": [],
        "provider_configs": [], "settings": {}, "gate": {}, "running": [],
        "directives": [], "open_questions": [], "regelwerk": {}, "empathie": {},
        "watchdog": {}, "blacklist": [], "neural": {}, "governance": {},
        "goals": {}, "missions": {}, "remote_smoke": {}, "background": {},
        "now": {
            "headline": "Isaac wartet auf Steffen", "subline": "Bereit",
            "pipeline_phase": "idle",
            "phases": {p: {"status": "idle"} for p in (
                "input", "classification", "retrieval", "strategy",
                "task", "execution", "evaluation", "memory",
            )},
            "strategy": {}, "intent": "", "interaction_class": "",
            "active_task_id": None, "provider": "ollama",
            "goals_count": 0, "missions_count": 0, "last_tool": None,
            "constitution": {"blocked": False}, "background": {},
        },
    }


def _full_state() -> dict:
    state = _empty_state()
    state["now"] = {
        "headline": "Task t_abc: Baue ein Dashboard",
        "subline": "CODE · running · tools=on",
        "pipeline_phase": "execution",
        "phases": {
            "input": {"status": "done"}, "classification": {"status": "done"},
            "retrieval": {"status": "done"}, "strategy": {"status": "done"},
            "task": {"status": "done"}, "execution": {"status": "active"},
            "evaluation": {"status": "idle"}, "memory": {"status": "idle"},
        },
        "strategy": {"allow_tools": True, "allow_followup": True, "allow_provider_switch": False},
        "intent": "CODE", "interaction_class": "technical",
        "active_task_id": "t_abc123", "active_task_status": "running",
        "active_task_type": "CODE", "provider": "groq",
        "goals_count": 1, "missions_count": 1,
        "last_tool": {"name": "repo_map", "ok": True, "ms": 42},
        "goal_id": "g_1", "mission_id": "m_1",
        "constitution": {"blocked": False},
        "background": {"zyklen": 12, "remote_smoke": {"wake_count": 3}},
    }
    state["goals"] = {
        "count": 1,
        "active": [{"id": "g_1", "title": "Isaac 2.0", "priority": 9, "status": "active"}],
        "next_motivation": {
            "goal_id": "g_1", "goal_title": "Isaac 2.0",
            "subgoal_title": "Dashboard", "score": 0.812,
        },
    }
    state["missions"] = {
        "count": 1,
        "active": [{"id": "m_1", "title": "Dashboard fertigstellen", "kind": "coding",
                    "status": "active", "steps_done": 3}],
    }
    state["tools"] = [
        {"tool_id": "t1", "name": "search", "kind": "http", "active": True, "trust": 8},
        {"tool_id": "t2", "name": "browser", "kind": "browser", "active": False, "trust": 5},
    ]
    state["provider_configs"] = [{"id": "groq", "enabled": True, "model": "llama-3.3-70b"}]
    state["providers"] = [{"provider": "groq", "status": "available"}]
    state["neural"] = {"activation": 0.72, "regions": {"cortex": 0.9, "memory": 0.4}}
    state["governance"] = {"constitution_version": "1.4", "self_model_phase": "E2",
                           "procedures_total": 12, "development_recent": 3}
    state["directives"] = [{"id": "d1", "text": "Lokal bleiben", "priority": 10}]
    state["open_questions"] = [{"id": "q1", "frage": "Welche Prioritaet?"}]
    state["regelwerk"] = {"open_count": 1}
    state["settings"] = {"owner_name": "Steffen", "browser_automation": False,
                         "dashboard_port": 3004, "monitor_push_interval": 0.5,
                         "ui_theme": "studio-dark"}
    # Anomalie- und Latenzquellen
    state["watchdog"] = {"running": 2, "restarts": 1, "hung_tasks": 1}
    # Echte ProviderStats.to_dict()-Form (Zyklus 3 gegen die laufende Instanz verifiziert)
    state["blacklist"] = [
        {"name": "gemini", "erfolge": 10, "fehler": 3, "timeouts": 1, "fehlerquote": 0.25,
         "blacklisted": False, "avg_latenz": 1.42, "score": 6.5, "verfuegbar": True,
         "guardrail_quarantined": False, "guardrail_reason": "", "guardrail_quarantined_since": ""},
        {"name": "ollama", "erfolge": 4, "fehler": 0, "timeouts": 0, "fehlerquote": 0.0,
         "blacklisted": False, "avg_latenz": 0.31, "score": 10.0, "verfuegbar": True,
         "guardrail_quarantined": False, "guardrail_reason": "", "guardrail_quarantined_since": ""},
    ]
    state["logic"] = {"total_evaluated": 5, "followups_generated": 2, "switches": 1,
                      "decompositions": 0, "cfg": {"min_score": 0.6}}
    state["audit"] = {"total_buffer": 12, "by_type": {"chat": 8, "tool": 4}}
    return state


def _tasks_fixture() -> dict:
    return {
        "t_abc123": {
            "id": "t_abc123", "status": "running", "typ": "CODE",
            "beschreibung": "Baue Dashboard", "erstellt": "2026-11-30T10:00:00",
            "antwort_kurz": "laeuft", "dauer": 18.75, "provider": "groq",
            "decision_trace": [
                {"phase": "classification", "event": "ok", "data": {}},
                {"phase": "retrieval", "event": "hits=3", "data": {
                    "latency_ms": 12, "facts": 5, "procedures": 2,
                    "open_questions": 1, "code_map_files": 0}},
                {"phase": "selection", "event": "selected_candidate", "data": {
                    "identifier": "repo_map", "name": "repo_map", "kind": "local"}},
                {"phase": "execution", "event": "execution_started", "data": {
                    "identifier": "repo_map", "name": "repo_map"}},
                {"phase": "governance", "event": "tool_execution_capability", "data": {
                    "allowed": True, "tool_identifier": "repo_map"}},
                {"phase": "execution", "event": "execution_succeeded", "data": {
                    "identifier": "repo_map", "name": "repo_map"}},
                # Zyklus 6: vom Gate verweigert und ohne status_code beendet.
                {"phase": "selection", "event": "selected_candidate", "data": {
                    "identifier": "bridge_jules", "name": "jules", "kind": "bridge"}},
                {"phase": "governance", "event": "tool_execution_capability", "data": {
                    "allowed": False, "policy_source": "implicit-deny", "tool_identifier": "bridge_jules",
                    "mode": "advisory", "declared": False, "reason": "capability denied by policy"}},
                {"phase": "execution", "event": "execution_failed", "data": {
                    "identifier": "bridge_jules", "name": "jules", "status_code": None,
                    "error": "Jules disabled or JULES_API_KEY missing"}},
                {"phase": "execution", "event": "model_call", "data": {
                    "latency_ms": 830, "input_tokens": 120, "output_tokens": 240,
                    "provider": "groq", "ok": True}},
            ],
        },
        "t_def456": {
            "id": "t_def456", "status": "failed", "typ": "chat",
            "beschreibung": "Was ist 2+2?", "erstellt": "2026-11-30T10:05:00",
            "fehler": "[RELAY] Alle Provider fehlgeschlagen.", "dauer": 0.03, "provider": "none",
            "decision_trace": [
                {"phase": "classification", "event": "classified", "data": {}},
                {"phase": "retrieval", "event": "retrieved", "data": {
                    "facts": 5, "procedures": 0, "open_questions": 0, "code_map_files": 0}},
                {"phase": "strategy", "event": "strategy_selected", "data": {}},
                {"phase": "execution", "event": "model_call_failed", "data": {
                    "latency_ms": 1.75, "input_tokens": 1373, "output_tokens": 9,
                    "provider": "none", "ok": False}},
                {"phase": "learning", "event": "turn_complete", "data": {}},
            ],
        },
        # Zyklus 9: aus task_results hydratisiert, Trace aus audit.jsonl
        # rekonstruiert. Bewusst ohne `typ`, `mode` und `declared` — genau die
        # Felder, die die Persistenz nicht führt (Lücke, keine 0).
        "8ad93051": {
            "id": "8ad93051", "status": "done", "beschreibung": "Suche: audit.jsonl",
            "erstellt": "2026-12-01T16:07:59", "herkunft": "task_results",
            "trace_vorhanden": True, "trace_quelle": "audit.jsonl",
            "decision_trace": [
                {"event": "tool_execution_capability", "ts": "2026-12-01T16:07:59", "data": {
                    "allowed": False, "policy_source": "implicit-deny",
                    "resource": "tool:catalog_public_stackoverflow_search",
                    "reason": "capability denied by policy", "herkunft": "audit.jsonl"}},
            ],
        },
    }


HARNESS_JS = r"""
const fs = require('fs');
const html = fs.readFileSync(process.argv[2], 'utf8');
const payload = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));

function el() {
  return {
    textContent: '', innerHTML: '', value: '', hidden: false, className: '', dataset: {}, style: {},
    scrollTop: 0, scrollHeight: 0, clientHeight: 0, readyState: 0,
    classList: { toggle() {}, contains() { return false; }, add() {}, remove() {} },
    addEventListener() {}, setAttribute() {}, removeAttribute() {}, appendChild() {}, remove() {}, focus() {},
  };
}
const els = {};
globalThis.document = {
  getElementById: (id) => (els[id] = els[id] || el()),
  querySelectorAll: () => [], createElement: () => el(), addEventListener() {},
  documentElement: el(),
  body: { classList: { toggle() {}, contains() { return false; }, add() {}, remove() {} } },
};
globalThis.localStorage = { getItem: () => null, setItem() {} };
globalThis.location = { protocol: 'http:', host: '127.0.0.1:3004', hostname: '127.0.0.1' };
globalThis.fetch = async () => ({ ok: false, status: 0, json: async () => ({}) });
globalThis.WebSocket = function () { this.readyState = 0; };
globalThis.window = {};
globalThis.setInterval = () => 0;
globalThis.AudioContext = function () {};
globalThis.SpeechSynthesisUtterance = function () {};
globalThis.requestAnimationFrame = () => 0;

const block = html.match(/<script>([\s\S]*?)<\/script>/);
if (!block) { console.error('kein inline script'); process.exit(2); }
const code = block[1] + '\nmodule.exports = { STATE, renderStage, handleWSMessage };';
const mod = { exports: {} };
new Function('module', 'exports', code)(mod, mod.exports);
const api = mod.exports;

const result = { views: {}, errors: [] };
api.STATE.systemState = payload.state;
api.STATE.tasks = payload.tasks;
api.STATE.paused = !!payload.state.paused;
api.STATE.lastStateAt = Date.now();
api.STATE.liveLogs = [{ type: 'audit', text: 'task t_abc123 running', ts: '10:00:01' }];

try {
  api.handleWSMessage({ typ: 'state', state: payload.state });
} catch (e) {
  result.errors.push('handleWSMessage(state): ' + e.message);
}

for (const nav of payload.navs) {
  api.STATE.nav = nav;
  try {
    api.renderStage();
    result.views[nav] = (els['stage-content'] && els['stage-content'].innerHTML) || '';
  } catch (e) {
    result.errors.push(nav + ': ' + e.message);
    result.views[nav] = '';
  }
}

// Regression: eintreffende Tasks müssen auch Cockpit/Signale neu rendern.
api.STATE.nav = 'signals';
api.STATE.tasks = {};
try {
  api.handleWSMessage({ typ: 'tasks', tasks: Object.values(payload.tasks) });
  result.afterTasks = (els['stage-content'] && els['stage-content'].innerHTML) || '';
} catch (e) {
  result.errors.push('tasks: ' + e.message);
}

for (const msg of [
  { typ: 'task_update', task: { id: 't_x', status: 'done' } },
  { typ: 'audit_event', entry: { text: 'x' } },
  { typ: 'system', event: 'paused' },
  { typ: 'ok', msg: 'gespeichert' },
  { typ: 'fehler', msg: 'kaputt' },
  { typ: 'chat_response', text: 'Hallo' },
]) {
  try { api.handleWSMessage(msg); } catch (e) { result.errors.push(msg.typ + ': ' + e.message); }
}

// Zyklus 16: der Herkunftsbericht kommt aus einer Server-Antwort, nicht aus dem
// State — deshalb wird er dem Harness ausdrücklich übergeben.
if (payload.herkunft) {
  api.STATE.herkunft = payload.herkunft;
  api.STATE.nav = 'evidence';
  try {
    api.renderStage();
    result.views.evidenceHerkunft = (els['stage-content'] && els['stage-content'].innerHTML) || '';
  } catch (e) {
    result.errors.push('herkunft: ' + e.message);
  }
}

// Zyklus 21: der Prüfstand bekommt Paar-Liste und Prüfergebnis ebenfalls aus
// einer Server-Antwort — der Harness übergibt beides ausdrücklich.
if (payload.pruefstand) {
  api.STATE.paare = payload.pruefstand.paare || null;
  api.STATE.pruefung = payload.pruefstand.pruefung || null;
  api.STATE.abdeckung = payload.pruefstand.abdeckung || null;
  // Zyklus 27: Aufbewahrungsfenster kommt aus derselben Server-Antwort.
  api.STATE.aufbewahrung = payload.pruefstand.aufbewahrung || null;
  // Zyklus 28: Behauptung je Lauf gegen Beleg.
  api.STATE.behauptung = payload.pruefstand.behauptung || null;
  // Zyklus 29: maschinenlesbarer Belegbericht mit unknown-Liste.
  api.STATE.report = payload.pruefstand.report || null;
  api.STATE.nav = 'evidence';
  try {
    api.renderStage();
    result.views.evidencePruefstand = (els['stage-content'] && els['stage-content'].innerHTML) || '';
  } catch (e) {
    result.errors.push('pruefstand: ' + e.message);
  }
}

process.stdout.write(JSON.stringify(result));
"""


class TestDashboardStructure(unittest.TestCase):
    def test_tag_balance(self):
        parser = _Balance()
        parser.feed(_html())
        self.assertEqual(parser.errors, [])
        self.assertEqual(parser.stack, [], f"nicht geschlossen: {parser.stack[:3]}")

    def test_no_external_font_requests(self):
        html = _html()
        self.assertNotIn("fonts.googleapis.com", html)
        self.assertNotIn("fonts.gstatic.com", html)
        self.assertNotIn("cdnjs.cloudflare.com", html)
        self.assertIn("@font-face", html)
        # lokale Dateien müssen auch existieren
        for match in re.findall(r"url\((assets/fonts/[^)]+)\)", html):
            self.assertTrue((Path(__file__).parent / match).is_file(), f"fehlt: {match}")

    def test_no_mock_data_markers(self):
        script = _inline_script(_html())
        for marker in ("Math.random", "THREE", "Dynamic tool registered", "main-662"):
            self.assertNotIn(marker, script, f"Mock-Marker im UI: {marker}")

    def test_state_key_contract(self):
        used = set(re.findall(r"STATE\.systemState\.([a-z_]+)", _html()))
        self.assertTrue(used, "keine State-Zugriffe gefunden")
        self.assertEqual(sorted(used - STATE_KEYS), [], "UI liest Keys, die _build_state nicht liefert")


CSS_THEME_RE = re.compile(r'(?::root,\s*)?html\[data-theme="([a-z0-9-]+)"\]\s*\{(.*?)\}', re.S)

# WCAG-2.1-Kontrakt des Farbsystems. Wird für JEDES Theme gerechnet, nicht behauptet.
CONTRAST_CONTRACT = [
    ("--text-main", "--bg-app", 7.0),
    ("--text-main", "--bg-panel", 7.0),
    ("--text-main", "--bg-card", 7.0),
    ("--text-muted", "--bg-panel", 4.5),
    ("--text-muted", "--bg-card", 4.5),
    ("--text-dim", "--bg-panel", 3.0),
    ("--text-dim", "--bg-card", 3.0),
    ("--accent-cyan", "--bg-card", 4.5),
    ("--accent-amber", "--bg-card", 4.5),
    ("--accent-emerald", "--bg-card", 4.5),
    ("--accent-rose", "--bg-card", 4.5),
]


def _theme_tokens() -> dict:
    themes: dict[str, dict[str, str]] = {}
    for name, body in CSS_THEME_RE.findall(_html()):
        themes[name] = {"--" + token: value
                        for token, value in re.findall(r"--([a-z0-9-]+):\s*(#[0-9a-fA-F]{6})", body)}
    return themes


def _luminance(hex_value: str) -> float:
    raw = hex_value.lstrip("#")
    channels = [int(raw[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _ratio(fg: str, bg: str) -> float:
    a, b = _luminance(fg), _luminance(bg)
    hi, lo = max(a, b), min(a, b)
    return (hi + 0.05) / (lo + 0.05)


class TestThemeContrast(unittest.TestCase):
    """Jedes Theme muss den WCAG-Kontrakt rechnerisch erfüllen."""

    def test_all_themes_meet_wcag_contract(self):
        themes = _theme_tokens()
        self.assertGreaterEqual(len(themes), 4, f"erwarte >= 4 Themes, gefunden {sorted(themes)}")
        self.assertIn("studio-light", themes, "Light-Theme fehlt")

        problems = []
        for name, tokens in sorted(themes.items()):
            for fg, bg, minimum in CONTRAST_CONTRACT:
                if fg not in tokens or bg not in tokens:
                    problems.append(f"{name}: Token {fg}/{bg} fehlt")
                    continue
                ratio = _ratio(tokens[fg], tokens[bg])
                if ratio < minimum:
                    problems.append(f"{name}: {fg} auf {bg} = {ratio:.2f}:1 < {minimum}:1")
        self.assertEqual(problems, [], "WCAG-Kontrakt verletzt:\n" + "\n".join(problems))

    def test_light_theme_selectable(self):
        self.assertIn('<option value="studio-light">', _html(), "Light-Theme nicht auswählbar")
        self.assertIn('html[data-theme="studio-light"]', _html(), "Light-Theme-CSS fehlt")

    def test_contrast_math_matches_reference(self):
        # Referenzwerte aus WCAG 2.1 (Schwarz/Weiß = 21:1, gleiche Farbe = 1:1)
        self.assertAlmostEqual(_ratio("#000000", "#ffffff"), 21.0, places=2)
        self.assertAlmostEqual(_ratio("#ffffff", "#ffffff"), 1.0, places=2)


class TestDashboardRender(unittest.TestCase):
    def test_inline_js_syntax(self):
        node = _node()
        if not node:
            self.skipTest("node nicht verfuegbar")
        with tempfile.TemporaryDirectory() as tmp:
            js = Path(tmp) / "dashboard.js"
            js.write_text(_inline_script(_html()), encoding="utf-8")
            proc = subprocess.run([node, "--check", str(js)], capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_all_views_render_without_placeholders(self):
        node = _node()
        if not node:
            self.skipTest("node nicht verfuegbar")

        with tempfile.TemporaryDirectory() as tmp:
            harness = Path(tmp) / "harness.js"
            harness.write_text(HARNESS_JS, encoding="utf-8")
            banned = ("undefined", "NaN", "[object Object]")
            ran = 0
            for label, state in (("empty", _empty_state()), ("full", _full_state())):
                payload = Path(tmp) / f"payload_{label}.json"
                payload.write_text(json.dumps({
                    "state": state, "tasks": _tasks_fixture(), "navs": NAVS,
                }), encoding="utf-8")
                proc = subprocess.run(
                    [node, str(harness), str(DASHBOARD), str(payload)],
                    capture_output=True, text=True, timeout=120,
                )
                self.assertEqual(proc.returncode, 0, f"harness {label}: {proc.stderr[:800]}")
                data = json.loads(proc.stdout)
                self.assertEqual(data["errors"], [], f"Render-Fehler ({label})")
                for nav in NAVS:
                    html = data["views"].get(nav, "")
                    self.assertTrue(html.strip(), f"Ansicht {nav} rendert leer ({label})")
                    for bad in banned:
                        self.assertNotIn(bad, html, f"{nav}/{label} enthaelt {bad}")
                ran += 1

            self.assertEqual(ran, 2)

            # Latenz muss aus echten Trace-Feldern (latency_ms) kommen
            payload = Path(tmp) / "payload_signals.json"
            payload.write_text(json.dumps({
                "state": _full_state(), "tasks": _tasks_fixture(), "navs": ["signals"],
            }), encoding="utf-8")
            proc = subprocess.run(
                [node, str(harness), str(DASHBOARD), str(payload)],
                capture_output=True, text=True, timeout=120,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr[:800])
            signals_data = json.loads(proc.stdout)
            signals = signals_data["views"]["signals"]
            self.assertIn("fehlgeschlagen", signals_data.get("afterTasks", ""),
                          "Tasks-Nachricht rendert die Signale-Ansicht nicht neu")
            self.assertIn("p50 / p95", signals, "Latenz-Panel nutzt latency_ms nicht")
            self.assertIn("· n=2", signals, "Stichprobengröße fehlt")
            self.assertIn("830", signals, "Latenz-Wert aus dem Trace fehlt")
            # Anomalie aus watchdog.hung_tasks muss sichtbar sein (echter Signaltext).
            self.assertIn("ohne Fortschritt", signals, "Anomalie aus hung_tasks nicht sichtbar")
            self.assertIn("Neustart(s)", signals, "Restart-Anomalie nicht sichtbar")
            self.assertIn("gemini", signals, "Provider-Anomalie nicht sichtbar")
            self.assertIn("Fehler", signals, "Provider-Fehlertext fehlt")
            self.assertIn("fehlgeschlagen", signals, "Fehlgeschlagene Tasks nicht als Signal sichtbar")
            # Zyklus 3: Provider-Latenz und Recall-Herkunft aus echten Feldern
            self.assertIn("1.42s", signals, "Provider-avg_latenz nicht angezeigt")
            self.assertIn("Retrieval-Herkunft", signals, "Recall-Herkunft fehlt")
            self.assertIn("Fakten", signals, "Recall-Zähler fehlt")
            # Zyklus 6: Policy-Verweigerungen als eigenes Signal
            self.assertIn("Policy-Gate", signals, "Policy-Karte fehlt")
            self.assertIn("implicit-deny", signals, "Policy-Quelle aus dem Trace fehlt")
            self.assertIn("Verweigerungsquote", signals, "Verweigerungsquote fehlt")
            self.assertIn("verweigert", signals, "Verweigerungs-Zähler fehlt")
            # Zyklus 7: Verweigerungs-Verlauf als Sparkline je Lauf
            self.assertIn("Verweigerungs-Verlauf", signals, "Verweigerungs-Verlauf fehlt")
            self.assertIn("Läufe mit Gate", signals, "Lauf-Zähler des Verlaufs fehlt")
            self.assertIn("spark-bar", signals, "Sparkline-Balken fehlen")
            self.assertIn("Spitze", signals, "Spitzenwert des Verlaufs fehlt")
            # Kopfzeile mit zwei Badges muss umbrechen dürfen (bei 390 px sonst Überlauf).
            self.assertIn('<h3 class="wrap">Verweigerungs-Verlauf', signals, "Kopfzeile ohne Umbruch-Klasse")

            # Trace-Vergleich zweier echter Tasks (Tasks-Ansicht)
            payload = Path(tmp) / "payload_diff.json"
            payload.write_text(json.dumps({
                "state": _full_state(), "tasks": _tasks_fixture(), "navs": ["tasks"],
            }), encoding="utf-8")
            proc = subprocess.run(
                [node, str(harness), str(DASHBOARD), str(payload)],
                capture_output=True, text=True, timeout=120,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr[:800])
            tasks_view = json.loads(proc.stdout)["views"]["tasks"]
            self.assertIn("Trace-Vergleich", tasks_view, "Trace-Vergleich fehlt")
            self.assertIn("retrieval", tasks_view, "Phasen-Vergleich fehlt")
            self.assertIn("Δ", tasks_view, "Delta-Spalte fehlt")
            # Zyklus 5: Tool-Kette je Task im Vergleich
            self.assertIn("Tool-Kette A", tasks_view, "Tool-Kette fehlt")
            self.assertIn("repo_map", tasks_view, "Tool-Name aus dem Trace fehlt")
            self.assertIn("nur in A", tasks_view, "Werkzeug-Differenz fehlt")
            # Zyklus 6: Prüfsumme je Task, unklarer Ausgang im Detail
            self.assertIn("Trace-Prüfsumme", tasks_view, "Trace-Prüfsumme fehlt")
            self.assertIn("unklar → Mensch", tasks_view, "Unklarer Ausgang nicht markiert")
            self.assertIn("ohne status_code", tasks_view, "Fehlender status_code nicht benannt")
            self.assertIn("Prüfsumme A", tasks_view, "Prüfsummen-Vergleich im Diff fehlt")
            # Zyklus 7: Prüfsumme als Kette mit benanntem Divergenzpunkt
            self.assertIn("Prüfsumme als Kette", tasks_view, "Ketten-Prüfsumme fehlt")
            self.assertIn("Glieder", tasks_view, "Glieder-Zähler fehlt")
            self.assertIn("Kette A", tasks_view, "Ketten-Vergleich im Diff fehlt")
            self.assertIn("gemeinsames Präfix", tasks_view, "Präfix-Vergleich fehlt")
            self.assertIn("trennt sich bei Schritt 1", tasks_view, "Divergenzpunkt nicht benannt")
            self.assertIn("chain-link", tasks_view, "Kettenglieder nicht gerendert")

            # Zyklus 4: Latenz je Lauf aus echten Trace-Feldern + Task-Dauer
            self.assertIn("Latenz je Lauf", signals, "Latenz-Verlauf fehlt")
            self.assertIn("Modellaufrufe", signals, "Modellaufruf-Zähler fehlt")
            self.assertIn("p50 ", signals, "p50 aus latency_ms fehlt")
            self.assertIn("830", signals, "Modellaufruf-Dauer aus dem Trace fehlt")
            self.assertIn("Task-Dauer je Lauf", signals, "Task-Dauer-Verlauf fehlt")

            # Zyklus 4: Kontrast-Panel rendert (im Harness ohne Layout als Hinweis)
            payload = Path(tmp) / "payload_settings.json"
            payload.write_text(json.dumps({
                "state": _full_state(), "tasks": _tasks_fixture(), "navs": ["settings"],
            }), encoding="utf-8")
            proc = subprocess.run(
                [node, str(harness), str(DASHBOARD), str(payload)],
                capture_output=True, text=True, timeout=120,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr[:800])
            settings_view = json.loads(proc.stdout)["views"]["settings"]
            self.assertIn("Kontrast (WCAG 2.1)", settings_view, "Kontrast-Panel fehlt")
            self.assertIn("WCAG", settings_view, "WCAG-Hinweis fehlt")

            # Zyklus 8: druckbares Belegblatt, ausschließlich aus geladenen Feldern
            payload = Path(tmp) / "payload_evidence.json"
            payload.write_text(json.dumps({
                "state": _full_state(), "tasks": _tasks_fixture(), "navs": ["evidence"],
            }), encoding="utf-8")
            proc = subprocess.run(
                [node, str(harness), str(DASHBOARD), str(payload)],
                capture_output=True, text=True, timeout=120,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr[:800])
            evidence = json.loads(proc.stdout)["views"]["evidence"]
            self.assertIn("Belegblatt", evidence, "Belegblatt-View fehlt")
            self.assertIn("Zählwerk", evidence, "Zählwerk-Tabelle fehlt")
            self.assertIn("Policy-Gate nach Quelle", evidence, "Quellen-Tabelle fehlt")
            self.assertIn("Verlauf je Tag", evidence, "Tages-Tabelle fehlt")
            self.assertIn("Läufe mit Gate-Event", evidence, "Lauf-Tabelle fehlt")
            # Das Blatt muss seine Grenzen selbst benennen, nicht nur Zahlen zeigen.
            self.assertIn("Nicht in diesem Blatt", evidence, "Grenzen-Abschnitt fehlt")
            self.assertIn("Gezählt, nicht geschätzt", evidence, "Herkunftshinweis fehlt")
            self.assertIn("Drucken / PDF", evidence, "Druck-Aktion fehlt")
            self.assertIn("tool_execution_capability", evidence, "Quellenangabe im Blatt fehlt")
            # Zyklus 9: Herkunft und Lücken stehen im Blatt, nicht nur Zahlen.
            self.assertIn("aus der Datenbank", evidence, "Herkunft task_results fehlt")
            self.assertIn("ohne gespeicherten Trace", evidence, "Trace-Lücke nicht benannt")
            self.assertIn("Als Datei exportieren", evidence, "Export-Aktion fehlt")
            self.assertIn("audit.jsonl", evidence, "Trace-Quelle fehlt im Blatt")
            self.assertIn("8ad93051", evidence, "persistierter Lauf fehlt in den Läufen")
            # Zyklus 13: Herkunft als eigener, gestalteter Block — im Harness ohne
            # fetch ehrlich im Leerzustand, nicht als Tabellen-Attrappe.
            self.assertIn("evidence-herkunft", evidence, "Herkunftsbereich fehlt")
            self.assertIn("origin-card", evidence, "Herkunftsbereich nicht gestaltet")
            self.assertIn("Noch kein Beleg geprüft", evidence, "Leerzustand der Herkunft fehlt")


class TestPersistedEvidence(unittest.TestCase):
    """Zyklus 9: Persistenz und Export (Kategorie E, rein lesend geprüft).

    Baut einen echten Minibestand (`isaac.db` + `audit.jsonl`) im Tempordner
    und prüft, dass ausschließlich gespeicherte Felder gezählt werden.
    """

    def setUp(self):
        import monitor_evidence as me
        self.me = me
        self.tmp = tempfile.mkdtemp(prefix="isaac_evidence_")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self._saved = {k: os.environ.get(k) for k in ("ISAAC_DATA_DIR", "ISAAC_EVIDENCE_DIR")}
        os.environ["ISAAC_DATA_DIR"] = self.tmp
        os.environ["ISAAC_EVIDENCE_DIR"] = str(Path(self.tmp) / "evidenz")
        self.addCleanup(self._restore_env)
        me._CACHE.update({"key": None, "at": 0.0, "runs": []})

    def _restore_env(self):
        for key, value in self._saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        self.me._CACHE.update({"key": None, "at": 0.0, "runs": []})

    def _write_fixture(self, with_audit=True):
        con = sqlite3.connect(Path(self.tmp) / "isaac.db")
        con.execute(
            "CREATE TABLE task_results (id TEXT PRIMARY KEY, ts TEXT NOT NULL,"
            " description TEXT NOT NULL, result TEXT NOT NULL, score REAL DEFAULT 0.0,"
            " iterations INTEGER DEFAULT 1, provider TEXT DEFAULT '', tags TEXT DEFAULT '[]')"
        )
        con.executemany(
            "INSERT INTO task_results VALUES (?,?,?,?,?,?,?,?)",
            [
                ("8ad93051", "2026-12-01 16:07:59", "Suche: audit", "ok", 7.5, 1, "groq", "[]"),
                ("5b5d3fed", "2026-12-01 16:06:26", "Suche: politik", "ok", 6.0, 1, "groq", "[]"),
                ("3662b7f2", "2026-12-01 16:05:00", "Suche: gate", "ok", 5.0, 1, "groq", "[]"),
            ],
        )
        con.commit()
        con.close()
        if not with_audit:
            return
        events = [
            {"typ": "task", "task_id": "8ad93051", "status": "created", "ts": "2026-12-01T16:07:59"},
            {"typ": "task", "task_id": "8ad93051", "status": "done", "ts": "2026-12-01T16:08:04"},
            {"typ": "task", "task_id": "5b5d3fed", "status": "failed", "ts": "2026-12-01T16:06:30"},
            # Nur created/running: kein Abschluss-Event, also kein Status.
            {"typ": "task", "task_id": "3662b7f2", "status": "created", "ts": "2026-12-01T16:05:00"},
            {"typ": "task", "task_id": "3662b7f2", "status": "running", "ts": "2026-12-01T16:05:01"},
            {"typ": "capability", "task_id": "8ad93051", "allowed": False,
             "policy_source": "implicit-deny", "resource": "tool:catalog_public_stackoverflow_search",
             "reason": "capability denied by policy", "ts": "2026-12-01T16:08:00"},
            {"typ": "capability", "task_id": "8ad93051", "allowed": False,
             "policy_source": "implicit-deny", "resource": "tool:bridge_jules",
             "reason": "capability denied by policy", "ts": "2026-12-01T16:08:01"},
        ]
        (Path(self.tmp) / "audit.jsonl").write_text(
            "\n".join(json.dumps(e) for e in events) + "\n", encoding="utf-8")

    def test_runs_status_and_trace_come_from_stored_events(self):
        self._write_fixture()
        runs = {r["id"]: r for r in self.me.persisted_runs()}
        self.assertEqual(set(runs), {"8ad93051", "5b5d3fed", "3662b7f2"})
        first = runs["8ad93051"]
        self.assertEqual(first["status"], "done", "letzter task-Status gilt")
        self.assertEqual(first["herkunft"], "task_results")
        self.assertTrue(first["trace_vorhanden"])
        self.assertEqual(len(first["decision_trace"]), 2)
        entry = first["decision_trace"][0]
        self.assertEqual(entry["event"], "tool_execution_capability")
        self.assertFalse(entry["data"]["allowed"])
        self.assertEqual(entry["data"]["policy_source"], "implicit-deny")
        self.assertNotIn("mode", entry["data"], "mode ist nicht gespeichert — nicht erfunden")
        self.assertNotIn("declared", entry["data"], "declared ist nicht gespeichert")
        second = runs["5b5d3fed"]
        self.assertEqual(second["status"], "failed")
        self.assertFalse(second["trace_vorhanden"])
        self.assertEqual(second["decision_trace"], [], "ohne Events kein erfundener Trace")
        third = runs["3662b7f2"]
        self.assertIsNone(third["status"], "running ist kein Abschluss — nicht als Status ausgeben")
        self.assertEqual(third["status_letzter"], "running")
        self.assertFalse(third["status_final"])

    def test_live_runs_win_and_gaps_are_counted(self):
        self._write_fixture()
        live = [{"id": "8ad93051", "erstellt": "2026-12-01T16:07:59", "decision_trace": []}]
        merged, meta = self.me.merge_runs(live)
        ids = [t["id"] for t in merged]
        self.assertEqual(ids.count("8ad93051"), 1, "kein Duplikat aus der DB")
        self.assertEqual(meta["live"], 1)
        self.assertEqual(meta["persistiert"], 2)
        self.assertEqual(meta["persistiert_mit_trace"], 0)
        self.assertEqual(meta["persistiert_ohne_trace"], 2)

    def test_missing_audit_leaves_status_unknown(self):
        self._write_fixture(with_audit=False)
        runs = self.me.persisted_runs()
        self.assertEqual(len(runs), 3)
        self.assertTrue(all(r["status"] is None for r in runs), "kein Status erfunden")
        self.assertTrue(all(not r["trace_vorhanden"] for r in runs))

    def test_export_writes_file_with_matching_checksum(self):
        self._write_fixture()
        markdown = "# Isaac · Belegblatt\n\n| Kennzahl | Wert |\n|---|---:|\n| Test | 1 |\n"
        result = self.me.write_evidence(markdown, {"kennzahlen": [{"k": "Test", "v": 1}]})
        md_path = Path(result["md"])
        json_path = Path(result["json"])
        self.assertTrue(md_path.exists() and json_path.exists())
        text = md_path.read_text(encoding="utf-8")
        # Seit Zyklus 15 hängt der Server den Herkunftsabschnitt an; der Text des
        # Blattes bleibt unverändert davor.
        self.assertTrue(text.startswith(markdown))
        self.assertIn("## Herkunft der Belege", text)
        self.assertEqual(result["md_bytes"], len(text.encode("utf-8")))
        self.assertEqual(result["sha256"], hashlib.sha256(text.encode("utf-8")).hexdigest())
        self.assertEqual(json.loads(json_path.read_text(encoding="utf-8"))["kennzahlen"][0]["v"], 1)

    def test_export_rejects_empty_markdown(self):
        with self.assertRaises(ValueError):
            self.me.write_evidence("   ", {})


if __name__ == "__main__":
    unittest.main()


class TestEvidenceManifest(unittest.TestCase):
    """Zyklus 10: Manifest, Kettenkopf und Offline-Prüfung.

    Der Prüfpfad muss ohne Dashboard, ohne Server und ohne Datenbank
    funktionieren — deshalb prüfen die Tests nur Blatt und Manifest.
    """

    def setUp(self):
        import evidence_signing as es
        import monitor_evidence as me
        self.me = me
        self.es = es
        self.tmp = Path(tempfile.mkdtemp(prefix="isaac_manifest_"))
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.saved_dir = os.environ.get("ISAAC_EVIDENCE_DIR")
        self.saved_key_dir = os.environ.get("ISAAC_EVIDENCE_KEY_DIR")
        os.environ["ISAAC_EVIDENCE_DIR"] = str(self.tmp / "evidenz")
        os.environ["ISAAC_EVIDENCE_KEY_DIR"] = str(self.tmp / "keys")
        self.keys = es.ensure_keypair()
        self.addCleanup(self._restore)

    def _restore(self):
        if self.saved_dir is None:
            os.environ.pop("ISAAC_EVIDENCE_DIR", None)
        else:
            os.environ["ISAAC_EVIDENCE_DIR"] = self.saved_dir
        if self.saved_key_dir is None:
            os.environ.pop("ISAAC_EVIDENCE_KEY_DIR", None)
        else:
            os.environ["ISAAC_EVIDENCE_KEY_DIR"] = self.saved_key_dir

    def _markdown(self, laeufe=3, pruefungen=9, verweigert=7, erlaubt=2):
        return (
            "# Isaac · Belegblatt\n\n"
            "Erzeugt 2026-12-01 17:00:00 · Telemetrie jetzt\n\n"
            "## Zählwerk\n\n"
            "| Kennzahl | Wert | Quelle im Datensatz |\n"
            "|---|---|---|\n"
            "| Task-Läufe sichtbar | 90 | tasks[] |\n"
            "| Läufe mit Gate-Event | %d | decision_trace |\n"
            "| Gate-Prüfungen | %d | Summe |\n"
            "| davon verweigert | %d | allowed !== true |\n"
            "| davon erlaubt | %d | allowed === true |\n\n"
            "## Läufe mit Gate-Event\n\n"
            "| Lauf | Status | Zeit | Verweigert | Quote |\n"
            "|---|---|---|---|---|\n"
        ) % (laeufe, pruefungen, verweigert, erlaubt)

    def _pair(self, runs=None):
        runs = runs or [
            {"id": "8ad93051", "ts": "2026-12-01 16:07:59", "checks": 3, "denied": 3, "quelle": "task_results"},
            {"id": "3662b7f2", "ts": "2026-11-30 04:22:57", "checks": 3, "denied": 2, "quelle": "task_results"},
            {"id": "087b5aa2", "ts": "2026-12-01 16:30:28", "checks": 3, "denied": 2, "quelle": "live"},
        ]
        rows, head = self.me.chain_rows(runs)
        checks = sum(r["checks"] for r in rows)
        denied = sum(r["denied"] for r in rows)
        markdown = self._markdown(len(rows), checks, denied, checks - denied)
        raw = markdown.encode("utf-8")
        manifest = {
            "schema": self.me.MANIFEST_SCHEMA,
            "datei": "beleg-test.md",
            "bytes": len(raw),
            "md_sha256": hashlib.sha256(raw).hexdigest(),
            "kennzahlen": {
                "task_laeufe": 90, "laeufe_mit_gate": len(rows), "pruefungen": checks,
                "verweigert": denied, "erlaubt": checks - denied,
            },
            "chain_format": self.me.CHAIN_FORMAT,
            "chain_head": head,
            "laeufe": rows,
        }
        # Signatur und echter RFC-3161-Token von einer lokalen Test-TSA —
        # dieselbe Prüfkette wie im Betrieb, nur ohne Netz.
        manifest = self.es.sign_manifest(manifest, *self.keys)
        manifest["zeitanker"] = _local_tsa_anchor(self.tmp / ("tsa_" + head[:8]), head)
        return markdown, manifest

    def test_chain_link_is_pinned_to_one_canonical_string(self):
        # Festgenagelt, damit Browser (crypto.subtle) und Python (hashlib)
        # nicht unbemerkt auseinanderlaufen.
        expect = hashlib.sha256(b"abc|2026-12-01 16:07:59|3|3|0|task_results|").hexdigest()
        self.assertEqual(self.me.chain_link("abc", "2026-12-01 16:07:59", 3, 3, "task_results", ""), expect)
        self.assertEqual(self.me.CHAIN_FORMAT,
                         "sha256(utf8('id|ts|checks|denied|allowed|quelle|prev')) -> hex; genesis prev=''")

    def test_good_pair_verifies_and_reports_the_same_numbers(self):
        markdown, manifest = self._pair()
        result = self.me.verify_pair(markdown, manifest, expected_persisted=2)
        self.assertTrue(result["ok"], [c for c in result["checks"] if not c["ok"]])
        self.assertEqual(result["numbers"]["laeufe_mit_gate"], 3)
        self.assertEqual(result["numbers"]["pruefungen"], 9)
        self.assertEqual(result["chain_head"], manifest["chain_head"])
        self.assertEqual(result["rows"], 3)

    def test_changed_byte_in_the_sheet_fails(self):
        markdown, manifest = self._pair()
        tampered = markdown.replace("| Gate-Prüfungen | 9 |", "| Gate-Prüfungen | 8 |")
        result = self.me.verify_pair(tampered, manifest)
        self.assertFalse(result["ok"])
        failed = {c["check"] for c in result["checks"] if not c["ok"]}
        self.assertIn("md_sha256", failed, "geänderte Bytes müssen am Hash auffallen")
        self.assertIn("zahlen_blatt_manifest", failed, "und an der Zahl")

    def test_changed_manifest_number_fails(self):
        markdown, manifest = self._pair()
        manifest["kennzahlen"]["verweigert"] = 6
        result = self.me.verify_pair(markdown, manifest)
        self.assertFalse(result["ok"])
        checks = {c["check"]: c for c in result["checks"]}
        self.assertFalse(checks["zahlen_blatt_manifest"]["ok"])
        self.assertIn("verweigert", checks["zahlen_blatt_manifest"]["detail"])

    def test_reordered_chain_fails(self):
        markdown, manifest = self._pair()
        manifest["laeufe"] = list(reversed(manifest["laeufe"]))
        result = self.me.verify_pair(markdown, manifest)
        self.assertFalse(result["ok"])
        checks = {c["check"]: c for c in result["checks"]}
        self.assertFalse(checks["kette"]["ok"])
        self.assertIn("prev_hash", checks["kette"]["detail"])

    def test_cli_passes_on_intact_files_and_fails_on_a_tampered_copy(self):
        import verify_evidence
        markdown, manifest = self._pair()
        md_path = self.tmp / "beleg-test.md"
        manifest_path = self.tmp / "beleg-test.manifest.json"
        md_path.write_text(markdown, encoding="utf-8")
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

        self.assertEqual(verify_evidence.main([str(md_path)]), 0, "unveränderte Datei muss durchgehen")

        tampered = self.tmp / "kopie.md"
        tampered.write_text(markdown.replace("| 90 |", "| 91 |"), encoding="utf-8")
        self.assertEqual(verify_evidence.main([str(tampered), "--manifest", str(manifest_path)]), 1,
                         "manipulierte Kopie muss durchfallen")
        self.assertEqual(verify_evidence.main([str(self.tmp / "fehlt.md")]), 2)

    def test_write_evidence_stores_manifest_with_verification(self):
        markdown, manifest = self._pair()
        result = self.me.write_evidence(markdown, {}, manifest=manifest)
        self.assertIn("manifest", result)
        stored = json.loads(Path(result["manifest"]).read_text(encoding="utf-8"))
        self.assertTrue(stored["verification"]["ok"])
        self.assertEqual(stored["chain_head"], manifest["chain_head"])
        self.assertEqual(Path(result["manifest"]).name,
                         Path(result["md"]).with_suffix(".manifest.json").name)
        # Seit Zyklus 15 hängt der Server den Herkunftsabschnitt an und rechnet
        # die Prüfsumme neu; maßgeblich ist die geschriebene Datei.
        self.assertEqual(result["sha256"], stored["md_sha256"])
        self.assertEqual(stored["bytes"], len(result["markdown"].encode("utf-8")))


def _openssl(*args, cwd):
    """openssl-CLI im Test — dieselbe Prüfkette wie im Betrieb, ohne Netz."""
    exe = shutil.which("openssl")
    if not exe:
        raise unittest.SkipTest("openssl fehlt")
    proc = subprocess.run([exe, *args], cwd=str(cwd), capture_output=True, timeout=90)
    if proc.returncode != 0:
        raise AssertionError("openssl %s: %s" % (" ".join(args),
                                                 proc.stderr.decode("utf-8", "replace")[-400:]))
    return proc


def _local_tsa_anchor(work: Path, chain_head: str):
    """Echter RFC-3161-Token einer lokalen Test-TSA (selbstsigniert, kein Netz).

    Geprüft wird damit die Mechanik: Query → Antwort → Token → `openssl ts
    -verify`. Dass die Test-TSA kein unabhängiger Zeitzeuge ist, steht als
    `tsa_ca_quelle: "test"` im Anker — im Betrieb kommt derselbe Block von
    einer öffentlichen TSA mit deren CA.
    """
    import evidence_signing as es

    work.mkdir(parents=True, exist_ok=True)
    (work / "serial").write_text("01\n", encoding="utf-8")
    (work / "tsa.cnf").write_text(
        "[ tsa ]\ndefault_tsa = tsa_config1\n"
        "[ tsa_config1 ]\nserial = ./serial\ncrypto_device = builtin\n"
        "signer_cert = ./tsa.crt\ncerts = ./tsa.crt\nsigner_key = ./tsa.key\n"
        "signer_digest = sha256\ndefault_policy = 1.2.3.4.1\ndigests = sha256\n"
        "accuracy = secs:1\nordering = yes\ntsa_name = yes\ness_cert_id_alg = sha256\n"
        "other_policies = 1.2.3.4.1\n",
        encoding="utf-8",
    )
    _openssl("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", "tsa.key",
             "-out", "tsa.crt", "-subj", "/CN=Isaac Test TSA/O=Isaac Evidence",
             "-days", "2", "-addext", "extendedKeyUsage=critical,timeStamping",
             "-addext", "keyUsage=critical,digitalSignature",
             "-addext", "basicConstraints=critical,CA:FALSE", cwd=work)
    (work / "head.txt").write_text(chain_head, encoding="utf-8")
    _openssl("ts", "-query", "-data", "head.txt", "-sha256", "-cert",
             "-out", "req.tsq", cwd=work)
    _openssl("ts", "-reply", "-config", "tsa.cnf", "-queryfile", "req.tsq",
             "-out", "resp.tsr", cwd=work)
    return es.anchor_from_reply(
        chain_head, (work / "req.tsq").read_bytes(), (work / "resp.tsr").read_bytes(),
        "Isaac Test-TSA", (work / "tsa.crt").read_text(encoding="utf-8"), "test")


class TestEvidenceOrigin(unittest.TestCase):
    """Zyklus 11: Herkunft — Ed25519-Signatur und RFC-3161-Zeitanker.

    Die Tests prüfen beide Richtungen: ein gutes Paar geht durch, ein Manifest
    ohne Signatur, mit geänderter Zahl oder mit fremdem Kettenkopf fällt durch.
    """

    def setUp(self):
        from tests_dashboard_render import TestEvidenceManifest
        self._pair_builder = TestEvidenceManifest("test_good_pair_verifies_and_reports_the_same_numbers")
        self._pair_builder.setUp()
        self.me = self._pair_builder.me
        self.es = self._pair_builder.es
        self.tmp = self._pair_builder.tmp
        self.addCleanup(shutil.rmtree, str(self.tmp), True)

    def tearDown(self):
        self._pair_builder._restore()

    def _pair(self):
        return self._pair_builder._pair()

    def test_signed_and_anchored_pair_is_ok(self):
        markdown, manifest = self._pair()
        result = self.me.verify_pair(markdown, manifest)
        self.assertTrue(result["ok"], [c for c in result["checks"] if not c["ok"]])
        self.assertTrue(result["herkunft"]["signatur"]["ok"])
        self.assertTrue(result["herkunft"]["zeitanker"]["ok"])
        self.assertEqual(result["herkunft"]["zeitanker"]["gen_time"],
                         manifest["zeitanker"]["gen_time"])

    def test_unsigned_manifest_is_not_ok(self):
        markdown, manifest = self._pair()
        unsigned = {k: v for k, v in manifest.items() if k != "signatur"}
        result = self.me.verify_pair(markdown, unsigned)
        self.assertFalse(result["ok"], "Integrität ohne Herkunft darf nicht 'ok' sein")
        failed = {c["check"] for c in result["checks"] if not c["ok"]}
        self.assertIn("signatur", failed)
        detail = {c["check"]: c["detail"] for c in result["checks"]}["signatur"]
        self.assertIn("keine Signatur", detail)

    def test_changed_field_breaks_the_signature(self):
        markdown, manifest = self._pair()
        manifest["fenster"] = "letzte 3 Läufe"   # nicht Teil der Kette, nur signiert
        result = self.me.verify_pair(markdown, manifest)
        self.assertFalse(result["ok"])
        failed = {c["check"] for c in result["checks"] if not c["ok"]}
        self.assertEqual(failed, {"signatur"}, "nur die Signatur darf brechen")

    def test_timestamp_is_bound_to_the_chain_head(self):
        markdown, manifest = self._pair()
        manifest["zeitanker"] = dict(manifest["zeitanker"])
        manifest["zeitanker"]["imprint"] = "sha256:" + ("0" * 64)
        result = self.me.verify_pair(markdown, manifest)
        self.assertFalse(result["ok"])
        failed = {c["check"] for c in result["checks"] if not c["ok"]}
        self.assertIn("zeitanker", failed)

    def test_pinned_key_id_rejects_a_foreign_key(self):
        markdown, manifest = self._pair()
        result = self.me.verify_pair(markdown, manifest, pinned_key_id="0000000000000000")
        self.assertFalse(result["ok"])
        failed = {c["check"] for c in result["checks"] if not c["ok"]}
        self.assertEqual(failed, {"signatur", "identitaet"},
                         "ein fremder Schlüssel ist ein eigener Identitätsbefund")
        detail = {c["check"]: c["detail"] for c in result["checks"]}["identitaet"]
        self.assertIn("erwartet 0000000000000000", detail)
        self.assertIn(str(manifest["signatur"]["key_id"]), detail)
        self.assertTrue(result["herkunft"]["identitaet"]["wechsel"])

    def test_pin_file_is_the_default_expectation(self):
        markdown, manifest = self._pair()
        result = self.me.verify_pair(markdown, manifest)
        ident = result["herkunft"]["identitaet"]
        self.assertTrue(ident["gepinnt"], "der beim Signieren gesetzte Pin muss gelten")
        self.assertEqual(ident["erwartet"], manifest["signatur"]["key_id"])
        self.assertEqual(ident["gefunden"], manifest["signatur"]["key_id"])
        self.assertFalse(ident["wechsel"])

    def test_manifest_key_id_must_match_the_public_key(self):
        markdown, manifest = self._pair()
        kid = str(manifest["signatur"]["key_id"])
        manifest["signatur"] = dict(manifest["signatur"])
        manifest["signatur"]["key_id"] = "deadbeefdeadbeef"
        result = self.me.verify_pair(markdown, manifest)
        self.assertFalse(result["ok"])
        detail = {c["check"]: c["detail"] for c in result["checks"]}["signatur"]
        self.assertIn("deadbeefdeadbeef", detail)
        self.assertIn(kid, detail, "die Meldung muss den echten Schlüssel nennen")

    def test_cli_names_expected_and_found_key_ids(self):
        import contextlib
        import io
        import verify_evidence
        markdown, manifest = self._pair()
        md_path = self.tmp / "beleg-ident.md"
        manifest_path = self.tmp / "beleg-ident.manifest.json"
        md_path.write_text(markdown, encoding="utf-8")
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = verify_evidence.main([str(md_path), "--key-id", "0123456789abcdef"])
        out = buf.getvalue()
        self.assertEqual(code, 1, "fremde Identität darf nicht durchgehen")
        self.assertIn("IDENTITÄT ABWEICHEND", out)
        self.assertIn("erwartet 0123456789abcdef", out)
        self.assertIn(str(manifest["signatur"]["key_id"]), out)
        self.assertIn("identitaet", out.split("ERGEBNIS")[-1])

    def test_cli_without_pin_says_identity_is_not_proven(self):
        import contextlib
        import io
        import verify_evidence
        markdown, manifest = self._pair()
        md_path = self.tmp / "beleg-unpin.md"
        md_path.write_text(markdown, encoding="utf-8")
        (self.tmp / "beleg-unpin.manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = verify_evidence.main([str(md_path), "--no-pin"])
        out = buf.getvalue()
        self.assertEqual(code, 0, "ohne Pin ist der Beleg unversehrt — das ist ehrlich, nicht grün")
        self.assertIn("ungepinnt", out)
        self.assertIn("Urheberschaft", out)

    def test_cli_requires_origin_but_legacy_allows_old_sheets(self):
        import verify_evidence
        markdown, manifest = self._pair()
        md_path = self.tmp / "beleg-origin.md"
        manifest_path = self.tmp / "beleg-origin.manifest.json"
        md_path.write_text(markdown, encoding="utf-8")
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
        self.assertEqual(verify_evidence.main([str(md_path)]), 0)

        stripped = {k: v for k, v in manifest.items() if k not in ("signatur", "zeitanker")}
        manifest_path.write_text(json.dumps(stripped, ensure_ascii=False), encoding="utf-8")
        self.assertEqual(verify_evidence.main([str(md_path)]), 1,
                         "ohne Signatur/Anker muss der Prüfer durchfallen")
        self.assertEqual(verify_evidence.main([str(md_path), "--legacy"]), 0,
                         "--legacy prüft nur die Integrität alter Belege")

    def test_write_evidence_keeps_signature_and_anchor(self):
        markdown, manifest = self._pair()
        result = self.me.write_evidence(markdown, {}, manifest=manifest)
        stored = json.loads(Path(result["manifest"]).read_text(encoding="utf-8"))
        self.assertTrue(stored["verification"]["ok"])
        self.assertEqual(stored["signatur"]["key_id"], manifest["signatur"]["key_id"])
        self.assertEqual(stored["zeitanker"]["imprint"], manifest["zeitanker"]["imprint"])
        self.assertEqual(stored["herkunft"]["signatur"]["alg"], "Ed25519")
        # Das geschriebene Manifest muss sich erneut prüfen lassen.
        again = self.me.verify_pair(result["markdown"], stored)
        self.assertTrue(again["ok"], [c for c in again["checks"] if not c["ok"]])


class TestKeyBackupAndIdentity(unittest.TestCase):
    """Zyklus 12: zwei Ablagen, byte-gleicher Restore, laute Identitätsprüfung."""

    def setUp(self):
        import evidence_signing as es
        self.es = es
        self.tmp = Path(tempfile.mkdtemp(prefix="isaac_keybackup_"))
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.work = self.tmp / "work"
        self.backup = self.tmp / "backup"
        self.pin = self.tmp / "pin" / "evidence_key_id.pin"
        self._saved = {k: os.environ.get(k) for k in
                       ("ISAAC_EVIDENCE_KEY_DIR", "ISAAC_EVIDENCE_BACKUP_DIR", "ISAAC_EVIDENCE_PIN")}
        os.environ["ISAAC_EVIDENCE_KEY_DIR"] = str(self.work)
        os.environ["ISAAC_EVIDENCE_BACKUP_DIR"] = str(self.backup)
        os.environ["ISAAC_EVIDENCE_PIN"] = str(self.pin)
        self.addCleanup(self._restore_env)

    def _restore_env(self):
        for key, value in self._saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def _keypair(self):
        priv, pub = self.es.ensure_keypair()
        return priv, pub, self.es.key_identity(priv, pub)["key_id"]

    def test_backup_and_restore_reproduce_the_same_key(self):
        priv, pub, kid = self._keypair()
        priv_bytes, pub_bytes = priv.read_bytes(), pub.read_bytes()
        info = self.es.backup_key()
        self.assertEqual(info["key_id"], kid)
        priv.unlink()
        pub.unlink()
        restored = self.es.restore_key()
        self.assertEqual(restored["key_id"], kid, "Restore muss dieselbe Identität liefern")
        self.assertTrue(restored["byte_gleich"])
        self.assertFalse(restored["wechsel"])
        self.assertEqual(priv.read_bytes(), priv_bytes)
        self.assertEqual(pub.read_bytes(), pub_bytes)
        self.assertEqual(priv.stat().st_mode & 0o777, 0o600)

    def test_restore_detects_a_corrupted_backup(self):
        priv, _, _ = self._keypair()
        self.es.backup_key()
        target = self.backup / priv.name
        data = bytearray(target.read_bytes())
        data[-1] ^= 0xFF
        target.write_bytes(bytes(data))
        with self.assertRaises(Exception) as ctx:
            self.es.restore_key()
        self.assertIn("beschädigt", str(ctx.exception))

    def test_restore_without_a_backup_fails_loudly(self):
        self._keypair()
        with self.assertRaises(Exception) as ctx:
            self.es.restore_key()
        self.assertIn("Kein Backup-Manifest", str(ctx.exception))

    def test_restore_rejects_an_unexpected_identity(self):
        self._keypair()
        self.es.backup_key()
        with self.assertRaises(Exception) as ctx:
            self.es.restore_key(erwartet="0000000000000000")
        self.assertIn("0000000000000000", str(ctx.exception))

    def test_backup_into_the_key_directory_is_refused(self):
        self._keypair()
        with self.assertRaises(Exception) as ctx:
            self.es.backup_key(self.work)
        self.assertIn("keine zweite Ablage", str(ctx.exception))

    def test_signing_sets_the_pin_once_and_never_overwrites_it(self):
        priv, pub, kid = self._keypair()
        self.es.sign_manifest({"probe": 1})
        self.assertEqual(self.es.read_pin(), kid)
        self.es.write_pin("0123456789abcdef")
        self.es.sign_manifest({"probe": 2})
        self.assertEqual(self.es.read_pin(), "0123456789abcdef",
                         "ein Signieren darf den Pin nicht still zurücksetzen")


class TestHerkunftReport(unittest.TestCase):
    """Zyklus 13: der Herkunftsbereich liest dieselbe Prüfung wie der CLI-Prüfer."""

    def setUp(self):
        from tests_dashboard_render import TestEvidenceManifest
        self.builder = TestEvidenceManifest("test_good_pair_verifies_and_reports_the_same_numbers")
        self.builder.setUp()
        self.addCleanup(self.builder._restore)
        self.me = self.builder.me
        self.es = self.builder.es
        self.tmp = self.builder.tmp
        self.dir = self.tmp / "evidence"
        self.dir.mkdir()
        self._env = {k: os.environ.get(k) for k in
                     ("ISAAC_EVIDENCE_DIR", "ISAAC_EVIDENCE_BACKUP_DIR")}
        os.environ["ISAAC_EVIDENCE_DIR"] = str(self.dir)
        os.environ["ISAAC_EVIDENCE_BACKUP_DIR"] = str(self.tmp / "backup")
        self.addCleanup(self._restore_env)
        markdown, manifest = self.builder._pair()
        self.markdown, self.manifest = markdown, manifest
        (self.dir / "beleg-probe.md").write_text(markdown, encoding="utf-8")
        (self.dir / "beleg-probe.manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
        self.kid = str(manifest["signatur"]["key_id"])

    def _restore_env(self):
        for key, value in self._env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def test_report_is_ok_with_pin_and_valid_backup(self):
        self.es.backup_key()
        rep = self.me.herkunft_report()
        self.assertEqual(rep["zustand"], "ok")
        self.assertTrue(rep["identitaet"]["gepinnt"])
        self.assertEqual(rep["identitaet"]["erwartet"], self.kid)
        self.assertEqual(rep["identitaet"]["gefunden"], self.kid)
        self.assertTrue(rep["backup"]["ok"])
        self.assertEqual(rep["backup"]["dateien"], 2)
        self.assertEqual(rep["backup"]["key_id"], self.kid)
        self.assertEqual(rep["beleg"]["md"], "beleg-probe.md")
        self.assertEqual(rep["pruefungen"]["ok"], rep["pruefungen"]["gesamt"])
        self.assertIn("verify_pair", rep["quelle"])

    def test_foreign_key_against_pin_is_a_warning(self):
        self.es.write_pin("0123456789abcdef")
        self.es.backup_key()
        rep = self.me.herkunft_report()
        self.assertEqual(rep["zustand"], "warn")
        self.assertEqual(rep["identitaet"]["erwartet"], "0123456789abcdef")
        self.assertEqual(rep["identitaet"]["gefunden"], self.kid)
        self.assertTrue(rep["identitaet"]["wechsel"])
        self.assertIn("identitaet", rep["pruefungen"]["fehlend"])

    def test_without_pin_it_says_unpinned(self):
        self.es.pin_path().unlink()
        rep = self.me.herkunft_report()
        self.assertEqual(rep["zustand"], "unpin")
        self.assertFalse(rep["identitaet"]["gepinnt"])
        self.assertEqual(rep["identitaet"]["gefunden"], self.kid)

    def test_missing_backup_is_reported_as_missing(self):
        rep = self.me.herkunft_report()
        self.assertFalse(rep["backup"]["ok"])
        self.assertIn("Kein Backup-Manifest", rep["backup"]["fehler"])

    def test_without_a_sheet_it_stays_empty(self):
        for path in self.dir.iterdir():
            path.unlink()
        rep = self.me.herkunft_report()
        self.assertEqual(rep["zustand"], "leer")
        self.assertIsNone(rep["beleg"])


class TestHerkunftHistory(unittest.TestCase):
    """Zyklus 14: die Historie ist eine Reihe von `herkunft_report()`-Ergebnissen."""

    def setUp(self):
        from tests_dashboard_render import TestEvidenceManifest
        self.builder = TestEvidenceManifest("test_good_pair_verifies_and_reports_the_same_numbers")
        self.builder.setUp()
        self.addCleanup(self.builder._restore)
        self.me = self.builder.me
        self.es = self.builder.es
        self.tmp = self.builder.tmp
        self.dir = self.tmp / "evidence"
        self.dir.mkdir()
        self._env = {k: os.environ.get(k) for k in
                     ("ISAAC_EVIDENCE_DIR", "ISAAC_EVIDENCE_BACKUP_DIR", "ISAAC_EVIDENCE_KEY_DIR")}
        os.environ["ISAAC_EVIDENCE_DIR"] = str(self.dir)
        os.environ["ISAAC_EVIDENCE_BACKUP_DIR"] = str(self.tmp / "backup")
        self.addCleanup(self._restore_env)
        markdown, manifest = self.builder._pair()
        self.markdown, self.manifest = markdown, manifest
        self.kid = str(manifest["signatur"]["key_id"])
        self._schreibe("beleg-20261201-210000", markdown, manifest)

    def _restore_env(self):
        for key, value in self._env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def _schreibe(self, stamm: str, markdown: str, manifest: dict) -> tuple:
        md = self.dir / (stamm + ".md")
        man = self.dir / (stamm + ".manifest.json")
        md.write_text(markdown, encoding="utf-8")
        man.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
        return md, man

    def _fremd_signiert(self) -> dict:
        """Dasselbe Manifest, aber mit einem zweiten Schlüssel signiert."""
        eigentlich = os.environ.get("ISAAC_EVIDENCE_KEY_DIR")
        os.environ["ISAAC_EVIDENCE_KEY_DIR"] = str(self.tmp / "altkeys")
        try:
            return self.es.sign_manifest(dict(self.manifest))
        finally:
            if eigentlich is None:
                os.environ.pop("ISAAC_EVIDENCE_KEY_DIR", None)
            else:
                os.environ["ISAAC_EVIDENCE_KEY_DIR"] = eigentlich

    def test_history_lists_the_newest_pairs_first(self):
        self._schreibe("beleg-20261201-210500", self.markdown, self.manifest)
        hist = self.me.herkunft_history(5)
        self.assertEqual(hist["anzahl"], 2)
        self.assertEqual(hist["zustand"], "ok")
        self.assertEqual([e["md"] for e in hist["eintraege"]],
                         ["beleg-20261201-210500.md", "beleg-20261201-210000.md"])
        self.assertEqual(hist["eintraege"][0]["zeit"], "2026-12-01 21:05:00")
        for e in hist["eintraege"]:
            self.assertEqual(e["erwartet"], self.kid)
            self.assertEqual(e["gefunden"], self.kid)
            self.assertTrue(e["gepinnt"])
            self.assertEqual(e["pruefungen"]["ok"], e["pruefungen"]["gesamt"])

    def test_limit_keeps_the_history_short(self):
        for stunde in ("210100", "210200", "210300"):
            self._schreibe("beleg-20261201-" + stunde, self.markdown, self.manifest)
        hist = self.me.herkunft_history(2)
        self.assertEqual(hist["anzahl"], 2)
        self.assertEqual(hist["limit"], 2)

    def test_a_foreign_key_entry_is_a_warning_and_agrees_with_the_cli(self):
        md, man = self._schreibe("beleg-20261201-211000", self.markdown,
                                 self._fremd_signiert())
        hist = self.me.herkunft_history(5)
        self.assertEqual(hist["zustand"], "warn", "ein fremder Schlüssel darf den Gesamtstand warnen")
        warn = hist["eintraege"][0]
        self.assertEqual(warn["zustand"], "warn")
        self.assertEqual(warn["erwartet"], self.kid)
        self.assertNotEqual(warn["gefunden"], self.kid)
        self.assertIn("identitaet", warn["pruefungen"]["fehlend"])

        # Dieselbe Aussage über den CLI-Prüfer: gleiche erwarteten/gefundenen Werte.
        import contextlib
        import io
        import verify_evidence
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = verify_evidence.main([str(md), "--manifest", str(man)])
        out = buf.getvalue()
        self.assertEqual(code, 1)
        self.assertIn(str(warn["erwartet"]), out)
        self.assertIn(str(warn["gefunden"]), out)

    def test_without_pin_every_entry_says_unpinned(self):
        self._schreibe("beleg-20261201-210500", self.markdown, self.manifest)
        self.es.pin_path().unlink()
        hist = self.me.herkunft_history(5)
        self.assertEqual(hist["zustand"], "unpin")
        for e in hist["eintraege"]:
            self.assertFalse(e["gepinnt"])
            self.assertEqual(e["gefunden"], self.kid)

    def test_no_pairs_means_an_empty_history(self):
        for path in self.dir.iterdir():
            path.unlink()
        hist = self.me.herkunft_history(5)
        self.assertEqual(hist["anzahl"], 0)
        self.assertEqual(hist["zustand"], "leer")
        self.assertEqual(hist["eintraege"], [])


class TestSmokeArtefacts(unittest.TestCase):
    """Zyklus 11: Smoke-/Test-Zeilen werden markiert, nicht als Lauf gezählt."""

    def setUp(self):
        import monitor_evidence as me
        self.me = me
        self.tmp = Path(tempfile.mkdtemp(prefix="isaac_smoke_"))
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.saved = os.environ.get("ISAAC_DATA_DIR")
        os.environ["ISAAC_DATA_DIR"] = str(self.tmp)
        self.addCleanup(self._restore)
        me._CACHE.update({"key": None, "at": 0.0, "runs": []})

    def _restore(self):
        if self.saved is None:
            os.environ.pop("ISAAC_DATA_DIR", None)
        else:
            os.environ["ISAAC_DATA_DIR"] = self.saved
        self.me._CACHE.update({"key": None, "at": 0.0, "runs": []})

    def _fixture(self):
        con = sqlite3.connect(self.tmp / "isaac.db")
        con.execute(
            "CREATE TABLE task_results (id TEXT PRIMARY KEY, ts TEXT NOT NULL,"
            " description TEXT NOT NULL, result TEXT NOT NULL, score REAL DEFAULT 0.0,"
            " iterations INTEGER DEFAULT 1, provider TEXT DEFAULT '', tags TEXT DEFAULT '[]')"
        )
        con.executemany(
            "INSERT INTO task_results VALUES (?,?,?,?,?,?,?,?)",
            [
                # echter Lauf
                ("8ad93051", "2026-12-01 16:07:59", "Suche: Isaac Belegblatt", "[RELAY] ok", 7.5, 1, "groq", "[]"),
                # Smoke: Code/Suche mit stub
                ("45254e1e", "2026-12-01 16:56:41", "code: sortiere eine Liste", "stub", 0.0, 1, "stub", "[]"),
                ("bce7fb2a", "2026-12-01 16:56:41", "Suche: Wetter Berlin", "stub", 0.0, 1, "stub", "[]"),
                # Smoke: unterbrochener Test-CHAT
                ("cp_chat_full_123", "2026-12-01 16:56:41", "unterbrochener CHAT",
                 "Isaac ist ein lokaler kognitiver Kernel.", 8.5, 1, "mock-provider", "[]"),
            ],
        )
        con.commit()
        con.close()
        events = [
            {"typ": "capability", "task_id": "8ad93051", "allowed": False,
             "policy_source": "implicit-deny", "resource": "tool:search", "reason": "deny",
             "ts": "2026-12-01T16:08:00"},
            # Auch ein Smoke-Lauf kann ein Gate-Event haben — es zählt trotzdem nicht.
            {"typ": "capability", "task_id": "bce7fb2a", "allowed": False,
             "policy_source": "implicit-deny", "resource": "tool:search", "reason": "deny",
             "ts": "2026-12-01T16:56:42"},
        ]
        (self.tmp / "audit.jsonl").write_text(
            "\n".join(json.dumps(e) for e in events) + "\n", encoding="utf-8")

    def test_smoke_rows_carry_a_reason(self):
        self._fixture()
        runs = {r["id"]: r for r in self.me.persisted_runs()}
        self.assertFalse(runs["8ad93051"]["smoke"])
        self.assertEqual(runs["45254e1e"]["smoke_grund"], "provider:stub")
        self.assertEqual(runs["bce7fb2a"]["smoke_grund"], "provider:stub")
        self.assertEqual(runs["cp_chat_full_123"]["smoke_grund"], "provider:mock-provider")
        self.assertTrue(all(r["smoke"] for k, r in runs.items() if k != "8ad93051"))

    def test_smoke_rows_do_not_enter_the_gate_summary(self):
        self._fixture()
        summary = self.me.persisted_gate_summary()
        self.assertEqual(summary["ids"], ["8ad93051"], "nur echte Läufe zählen")
        self.assertEqual(summary["pruefungen"], 1)
        self.assertEqual(summary["verweigert"], 1)

    def test_merge_reports_smoke_count_without_listing_them(self):
        self._fixture()
        merged, meta = self.me.merge_runs([])
        self.assertEqual(meta["smoke"], 3, "markiert")
        self.assertEqual(meta["gescannt"], 4)
        self.assertEqual([t["id"] for t in merged], ["8ad93051"],
                         "nur echte Läufe werden als Läufe gelistet")
        self.assertIn("provider", meta["smoke_regel"])

    def test_benchmark_rows_are_marked_too(self):
        self._fixture()
        # Nach einem Testlauf schreibt das Eval-Harness hunderte Zeilen mit
        # provider="benchmark-provider" in dieselbe Datenbank.
        self.assertEqual(self.me.smoke_reason("x1", "Hallo Isaac", "benchmark-provider"),
                         "provider:benchmark-provider")
        self.assertIsNone(self.me.smoke_reason("8ad93051", "Suche: Isaac", "groq"))

    def test_smoke_rows_do_not_push_real_runs_out_of_the_window(self):
        self._fixture()
        con = sqlite3.connect(self.tmp / "isaac.db")
        con.executemany(
            "INSERT INTO task_results VALUES (?,?,?,?,?,?,?,?)",
            [("bench%03d" % i, "2026-12-01 21:%02d:%02d" % (i // 60, i % 60),
              "Hallo Isaac", "ok", 1.0, 1, "benchmark-provider", "[]") for i in range(260)],
        )
        con.commit()
        con.close()
        self.me._CACHE.update({"key": None, "at": 0.0, "runs": [], "scan": 0})
        runs = self.me.persisted_runs(200)
        self.assertIn("8ad93051", [r["id"] for r in runs],
                      "echte Läufe bleiben trotz 260 Benchmark-Zeilen im Fenster")
        merged, meta = self.me.merge_runs([])
        self.assertEqual(meta["smoke"], 263)
        self.assertEqual([t["id"] for t in merged], ["8ad93051"])

    def test_browser_uses_the_same_rule(self):
        html = DASHBOARD.read_text(encoding="utf-8")
        self.assertIn("function smokeReason(t)", html)
        self.assertIn("prov.indexOf(token)", html)
        self.assertIn("'benchmark'", html)
        self.assertIn("'mock'", html)
        self.assertIn("cp_", html)
        self.assertIn("Smoke-/Test-Artefakte", html)
        self.assertIn("isaac-evidence-manifest/2", html)


class TestExportCarriesOrigin(unittest.TestCase):
    """Zyklus 15: die exportierte Datei trägt ihre Herkunft mit."""

    def setUp(self):
        from tests_dashboard_render import TestEvidenceManifest
        self.builder = TestEvidenceManifest("test_good_pair_verifies_and_reports_the_same_numbers")
        self.builder.setUp()
        self.addCleanup(self.builder._restore)
        self.me = self.builder.me
        self.es = self.builder.es
        self.tmp = self.builder.tmp
        self.dir = self.tmp / "evidence"
        self.dir.mkdir()
        self._env = {k: os.environ.get(k) for k in
                     ("ISAAC_EVIDENCE_DIR", "ISAAC_EVIDENCE_BACKUP_DIR", "ISAAC_EVIDENCE_KEY_DIR")}
        os.environ["ISAAC_EVIDENCE_DIR"] = str(self.dir)
        os.environ["ISAAC_EVIDENCE_BACKUP_DIR"] = str(self.tmp / "backup")
        self.addCleanup(self._restore_env)
        markdown, manifest = self.builder._pair()
        self.markdown, self.manifest = markdown, manifest
        self.kid = str(manifest["signatur"]["key_id"])
        self._schreibe("beleg-20261201-210000", markdown, manifest)

    def _restore_env(self):
        for key, value in self._env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def _schreibe(self, stamm: str, markdown: str, manifest: dict) -> tuple:
        md = self.dir / (stamm + ".md")
        man = self.dir / (stamm + ".manifest.json")
        md.write_text(markdown, encoding="utf-8")
        man.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
        return md, man

    def _fremd_signiert(self) -> dict:
        eigentlich = os.environ.get("ISAAC_EVIDENCE_KEY_DIR")
        os.environ["ISAAC_EVIDENCE_KEY_DIR"] = str(self.tmp / "altkeys")
        try:
            return self.es.sign_manifest(dict(self.manifest))
        finally:
            if eigentlich is None:
                os.environ.pop("ISAAC_EVIDENCE_KEY_DIR", None)
            else:
                os.environ["ISAAC_EVIDENCE_KEY_DIR"] = eigentlich

    def _export(self) -> dict:
        return self.me.write_evidence(self.markdown,
                                      {"kennzahlen": [{"k": "Test", "v": 1}]},
                                      manifest=self.manifest)

    def test_markdown_section_matches_the_report_and_the_digest(self):
        result = self._export()
        text = Path(result["md"]).read_text(encoding="utf-8")
        self.assertEqual(text, result["markdown"], "die Antwort muss die geschriebene Fassung liefern")
        self.assertIn("## Herkunft der Belege", text)
        self.assertIn("beleg-20261201-210000", text)
        self.assertIn(self.kid, text)
        self.assertIn("· ok ·", text)
        stored = json.loads(Path(result["manifest"]).read_text(encoding="utf-8"))
        self.assertEqual(stored["md_sha256"], result["sha256"])
        self.assertEqual(stored["bytes"], len(text.encode("utf-8")))
        again = self.me.verify_pair(text, stored)
        self.assertTrue(again["ok"], [c for c in again["checks"] if not c["ok"]])

    def test_json_payload_carries_the_server_field_names(self):
        result = self._export()
        data = json.loads(Path(result["json"]).read_text(encoding="utf-8"))
        hist = data["herkunft"]["historie"]
        self.assertEqual(hist["limit"], 5)
        entry = hist["eintraege"][0]
        for feld in ("md", "zustand", "erwartet", "gefunden", "zeit", "gepinnt"):
            self.assertIn(feld, entry)
        self.assertEqual(entry["gefunden"], self.kid)

    def test_foreign_key_is_warned_in_the_export(self):
        fremd = self._fremd_signiert()
        self._schreibe("beleg-20261201-220000", self.markdown, fremd)
        result = self._export()
        text = Path(result["md"]).read_text(encoding="utf-8")
        self.assertIn("**Warnung:** 1 von 2", text)
        self.assertIn(self.kid, text)
        self.assertIn(str(fremd["signatur"]["key_id"]), text)
        self.assertIn("· warn ·", text)
        self.assertIn("nicht weiterreichen", text)

    def test_client_section_with_the_same_heading_is_replaced_not_trusted(self):
        """Ein Client kann den Abschnitt nicht ersetzen, nur auslösen, dass er ersetzt wird."""
        client = (self.markdown
                  + "\n\n## Herkunft der Belege\n\n"
                    "- `beleg-99999999-999999.md` · ok · erwartet 0000000000000000 · "
                    "gefunden 0000000000000000\n\n"
                    "## Grenzen\n\nNur ein Client-Absatz.\n")
        result = self.me.write_evidence(client, {}, manifest=dict(self.manifest))
        text = Path(result["md"]).read_text(encoding="utf-8")
        self.assertNotIn("beleg-99999999-999999", text, "Client-Text darf nicht im Beleg stehen")
        self.assertEqual(text.count("## Herkunft der Belege"), 1, "genau ein Abschnitt, vom Server")
        self.assertIn("dieser Abschnitt stammt vom Server", text)
        self.assertIn(self.kid, text)
        self.assertLess(text.index("## Grenzen"), text.index("## Herkunft der Belege"),
                        "der Server-Abschnitt steht am Ende")
        self.assertEqual(result["herkunft_abschnitt"],
                         {"quelle": "server", "client_teile_ersetzt": 1})
        # Die Datei ist die maßgebliche Fassung — Prüfsumme und Manifest folgen ihr.
        stored = json.loads(Path(result["manifest"]).read_text(encoding="utf-8"))
        self.assertEqual(stored["md_sha256"], result["sha256"])
        self.assertEqual(stored["bytes"], len(text.encode("utf-8")))
        again = self.me.verify_pair(text, stored)
        self.assertTrue(again["ok"], [c for c in again["checks"] if not c["ok"]])

    def test_quoted_section_inside_a_code_fence_stays_and_is_not_mistaken_for_one(self):
        client = self.markdown + "\n\n```\n## Herkunft der Belege\n- `zitat.md` · ok\n```\n"
        result = self.me.write_evidence(client, {}, manifest=dict(self.manifest))
        text = Path(result["md"]).read_text(encoding="utf-8")
        self.assertEqual(result["herkunft_abschnitt"]["client_teile_ersetzt"], 0,
                         "ein Zitat im Codeblock ist keine Überschrift")
        self.assertIn("- `zitat.md` · ok", text, "zitierter Text bleibt erhalten")
        self.assertEqual(text.count("## Herkunft der Belege"), 2)
        self.assertIn(self.kid, text)

    def test_manifest_carries_the_series_and_the_signature_covers_it(self):
        result = self._export()
        stored = json.loads(Path(result["manifest"]).read_text(encoding="utf-8"))
        reihe = stored["herkunft_reihe"]
        self.assertEqual(reihe["limit"], 5)
        self.assertEqual(reihe["anzahl"], 1)
        self.assertEqual(reihe["zustand"], "ok")
        eintrag = reihe["eintraege"][0]
        for feld in ("md", "manifest", "zeit", "zustand", "erwartet", "gefunden",
                     "gepinnt", "pruefungen"):
            self.assertIn(feld, eintrag, f"Feld {feld} fehlt in der Manifest-Reihe")
        self.assertEqual(eintrag["gefunden"], self.kid)
        self.assertEqual(eintrag["pruefungen"]["fehlend"], [])
        self.assertEqual(result["herkunft_reihe"]["anzahl"], 1)
        self.assertTrue(self.me.verify_pair(result["markdown"], stored)["ok"])

        stored["herkunft_reihe"]["eintraege"][0]["zustand"] = "ok"
        stored["herkunft_reihe"]["eintraege"][0]["gefunden"] = "0000000000000000"
        after = self.me.verify_pair(result["markdown"], stored)
        self.assertFalse(after["ok"], "eine geänderte Reihe muss auffallen")
        self.assertIn("signatur", {c["check"] for c in after["checks"] if not c["ok"]},
                      "die Reihe liegt in der signierten Form")

    def test_changed_series_is_reported_as_its_own_check(self):
        result = self._export()
        stored = json.loads(Path(result["manifest"]).read_text(encoding="utf-8"))
        baseline = {c["check"]: c for c in
                    self.me.verify_pair(result["markdown"], stored)["checks"]}
        self.assertIn("herkunft_reihe", baseline, "die Reihe wird geprüft")
        self.assertTrue(baseline["herkunft_reihe"]["ok"],
                        baseline["herkunft_reihe"]["detail"])

        # Gültig signiert, aber die Reihe widerspricht sich selbst: die Zählung
        # passt nicht zur Liste. Das muss ohne Signaturbruch auffallen.
        stored["herkunft_reihe"]["anzahl"] = 9
        neu = self.es.sign_manifest(stored)
        again = {c["check"]: c for c in self.me.verify_pair(result["markdown"], neu)["checks"]}
        self.assertFalse(again["herkunft_reihe"]["ok"])
        self.assertIn("anzahl", again["herkunft_reihe"]["detail"])
        self.assertEqual({c["check"] for c in self.me.verify_pair(result["markdown"], neu)["checks"]
                          if not c["ok"]}, {"herkunft_reihe"},
                         "nur dieser Befund darf anschlagen")

        # Und die Bedeutung von „ok" wird geprüft, nicht nur die Form: ein
        # Eintrag mit „ok" ohne Pin ist ein Widerspruch in sich.
        flip = json.loads(Path(result["manifest"]).read_text(encoding="utf-8"))
        flip["herkunft_reihe"]["eintraege"][0]["zustand"] = "ok"
        flip["herkunft_reihe"]["eintraege"][0]["gepinnt"] = False
        flip["herkunft_reihe"]["zustand"] = "unpin"
        again = {c["check"]: c for c in
                 self.me.verify_pair(result["markdown"],
                                     self.es.sign_manifest(flip))["checks"]}
        self.assertFalse(again["herkunft_reihe"]["ok"])
        self.assertIn("Pin", again["herkunft_reihe"]["detail"])


class TestHerkunftChecks(unittest.TestCase):
    """Zyklus 16: `7/9` beantwortet nicht, welcher Check fehlt — er steht dabei.

    Gerendert wird die echte Funktion aus `dashboard.html` im Node-Harness: kein
    zweiter Prüfpfad, dieselben `fehlend[]` aus `verify_pair()`.
    """

    HERKUNFT = {
        "zustand": "warn",
        "arbeits_key": "972f371d59edf0d4",
        "pin": {"gesetzt": True, "datei": "data/evidence_key_id.pin"},
        "backup": {"ok": True, "dateien": 2, "pfad": "/tmp/backup", "key_id": "972f371d59edf0d4"},
        "beleg": {"md": "beleg-20261203-031734.md",
                  "manifest": "beleg-20261203-031734.manifest.json"},
        "identitaet": {"erwartet": "972f371d59edf0d4", "gefunden": "2509b57380482020",
                       "gepinnt": True, "wechsel": True},
        "signatur": {"ok": False, "alg": "Ed25519", "key_id": "2509b57380482020"},
        "zeitanker": {"ok": False, "gen_time": None, "tsa": None},
        "pruefungen": {"ok": 7, "gesamt": 9, "fehlend": ["signatur", "zeitanker"]},
        "historie": {
            "limit": 5, "anzahl": 2, "zustand": "warn",
            "eintraege": [
                {"md": "beleg-20261203-031734.md", "manifest": "beleg-20261203-031734.manifest.json",
                 "zustand": "warn", "erwartet": "972f371d59edf0d4",
                 "gefunden": "2509b57380482020", "zeit": "2026-12-03 03:17:34", "gepinnt": True,
                 "pruefungen": {"ok": 7, "gesamt": 9, "fehlend": ["signatur", "zeitanker"]}},
                {"md": "beleg-20261203-031724.md", "manifest": "beleg-20261203-031724.manifest.json",
                 "zustand": "ok", "erwartet": "972f371d59edf0d4",
                 "gefunden": "972f371d59edf0d4", "zeit": "2026-12-03 03:17:24", "gepinnt": True,
                 "pruefungen": {"ok": 9, "gesamt": 9, "fehlend": []}},
            ],
        },
    }

    def test_each_entry_names_the_checks_that_failed(self):
        node = _node()
        if not node:
            self.skipTest("node nicht verfuegbar")
        with tempfile.TemporaryDirectory() as tmp:
            harness = Path(tmp) / "harness.js"
            harness.write_text(HARNESS_JS, encoding="utf-8")
            payload = Path(tmp) / "payload_herkunft.json"
            payload.write_text(json.dumps({
                "state": _full_state(), "tasks": _tasks_fixture(), "navs": ["evidence"],
                "herkunft": self.HERKUNFT,
            }), encoding="utf-8")
            proc = subprocess.run([node, str(harness), str(DASHBOARD), str(payload)],
                                  capture_output=True, text=True, timeout=120)
            self.assertEqual(proc.returncode, 0, proc.stderr[:800])
            data = json.loads(proc.stdout)
            self.assertEqual(data["errors"], [])
            view = data["views"]["evidenceHerkunft"]
            self.assertIn("origin-checks", view, "fehlende Checks nicht aufklappbar")
            self.assertIn("7/9 · 2 fehlt", view, "Quote ohne Zahl der fehlenden Checks")
            self.assertIn("signatur", view)
            self.assertIn("zeitanker", view)
            self.assertIn("9/9 · alle bestanden", view, "bestandener Eintrag ohne Aussage")
            self.assertNotIn("undefined", view)
            self.assertNotIn("NaN", view)


class TestDataIsolation(unittest.TestCase):
    """Zyklus 17: die Suite läuft nie gegen den echten Bestand unter `data/`.

    Der Beweis läuft extern über `tracked_tree.py --baum data` (vor/nach der
    Suite). Dieser Test hält den Zustand fest, auf dem er beruht: die Laufzeit
    schreibt in ein prozess-eigenes Temp-Verzeichnis, nicht ins Repo.
    """

    def test_runtime_writes_outside_the_repository(self):
        import config
        import tests_isolation

        repo_data = (Path(__file__).parent / "data").resolve()
        env = (os.environ.get("ISAAC_DATA_DIR") or "").strip()
        self.assertTrue(env, "ISAAC_DATA_DIR fehlt — die Suite würde gegen data/ laufen")
        lauf = Path(config.DATA_DIR).resolve()
        self.assertTrue(lauf.is_dir(), f"Laufzeitverzeichnis fehlt: {lauf}")
        self.assertNotEqual(lauf, repo_data, "Laufzeit zeigt auf den echten Bestand")
        self.assertNotIn(str(repo_data), str(lauf), "Laufzeit liegt unter data/")
        self.assertEqual(str(Path(tests_isolation.aktueller_pfad()).resolve()), str(lauf))

        probe = lauf / "isolation-probe.txt"
        probe.write_text("probe", encoding="utf-8")
        self.assertTrue(probe.is_file())
        self.assertFalse((repo_data / "isolation-probe.txt").exists(),
                         "Schreibprobe ist im echten Bestand gelandet")

    def test_every_test_module_binds_the_isolation_before_the_first_project_import(self):
        import tests_isolation

        befunde = tests_isolation.ungebundene_module()
        self.assertEqual(befunde, [],
                         "Testmodul ohne Bindung an die Isolation: "
                         + "; ".join(f"{b['datei']} — {b['grund']}" for b in befunde))

    def test_the_guard_itself_recognises_a_missing_or_late_binding(self):
        # Ein Wächter, der nie anschlägt, schützt nichts — deshalb hier der
        # Gegenbeweis an drei erfundenen Kopfzeilen in einem Temp-Verzeichnis.
        import tests_isolation

        with tempfile.TemporaryDirectory() as tmp:
            ordner = Path(tmp)
            (ordner / "config.py").write_text("DATA_DIR = 'data'\n", encoding="utf-8")
            (ordner / "tests_ohne.py").write_text(
                '"""x"""\nimport config\n', encoding="utf-8")
            (ordner / "tests_spaet.py").write_text(
                '"""x"""\nimport config\nimport tests_isolation  # noqa: F401\n',
                encoding="utf-8")
            (ordner / "tests_richtig.py").write_text(
                '"""x"""\nfrom __future__ import annotations\n'
                'import tests_isolation  # noqa: F401\nimport config\n', encoding="utf-8")
            befunde = {b["datei"]: b["grund"]
                       for b in tests_isolation.ungebundene_module(ordner)}
        self.assertEqual(sorted(befunde), ["tests_ohne.py", "tests_spaet.py"])
        self.assertIn("kein", befunde["tests_ohne.py"])
        self.assertIn("Projekt-Import", befunde["tests_spaet.py"])


class TestTrackedTreeOutsideData(unittest.TestCase):
    """Zyklus 19: kein Testlauf verändert eine getrackte Datei außerhalb `data/`.

    Der Beweis für den ganzen Lauf steht außerhalb der Suite (`tracked_tree.py`
    vor und nach beiden Blöcken). Hier steht, dass der Wächter selbst anschlägt:
    ein Testfall fasst eine getrackte Datei an — und genau diese Datei wird als
    Befund benannt, statt als stiller Seiteneffekt durchzugehen.

    Zyklus 20: derselbe Wächter misst auch `data/` (`--baum data`); der separate
    `scripts/data_fingerprint.py` ist in diesem Modul aufgegangen.
    """

    def _repo(self, ordner: Path) -> Path:
        ordner.mkdir(parents=True, exist_ok=True)
        (ordner / "snapshot.json").write_text('{"stand": 1}\n', encoding="utf-8")
        (ordner / "beleg.md").write_text("# Beleg\n", encoding="utf-8")
        for args in (("init", "-q"),
                     ("add", "snapshot.json", "beleg.md"),
                     ("-c", "user.email=t@example.invalid", "-c", "user.name=Test",
                      "commit", "-q", "-m", "init")):
            subprocess.run(["git", *args], cwd=ordner, check=True,
                           capture_output=True, text=True, timeout=60)
        return ordner

    def test_guard_names_the_tracked_file_a_test_touched(self):
        import tracked_tree

        with tempfile.TemporaryDirectory() as tmp:
            repo = self._repo(Path(tmp))
            basis = tracked_tree.fingerprint(repo)
            self.assertEqual(tracked_tree.vergleiche(basis, tracked_tree.fingerprint(repo)), [],
                             "ein unberührter Baum darf keinen Befund erzeugen")

            # Der „Testfall“: eine getrackte Datei wird angefasst.
            (repo / "snapshot.json").write_text('{"stand": 2}\n', encoding="utf-8")
            befunde = tracked_tree.vergleiche(basis, tracked_tree.fingerprint(repo))
        self.assertEqual([(b["art"], b["pfad"]) for b in befunde],
                         [("geaendert", "snapshot.json")],
                         "der Befund muss die Datei benennen, nicht nur 'etwas ist anders'")
        self.assertIn("→", befunde[0]["detail"])

    def test_new_and_removed_tracked_files_are_named_too(self):
        import tracked_tree

        with tempfile.TemporaryDirectory() as tmp:
            repo = self._repo(Path(tmp))
            basis = tracked_tree.fingerprint(repo)
            (repo / "beleg.md").unlink()
            subprocess.run(["git", "rm", "-q", "--cached", "beleg.md"], cwd=repo,
                           check=True, capture_output=True, text=True, timeout=60)
            (repo / "neu.py").write_text("x = 1\n", encoding="utf-8")
            subprocess.run(["git", "add", "neu.py"], cwd=repo,
                           check=True, capture_output=True, text=True, timeout=60)
            befunde = tracked_tree.vergleiche(basis, tracked_tree.fingerprint(repo))
        arten = {b["art"]: b["pfad"] for b in befunde}
        self.assertEqual(arten.get("entfernt"), "beleg.md")
        self.assertEqual(arten.get("neu"), "neu.py")

    def test_data_tree_is_measured_and_compared_by_the_same_tool(self):
        """Zyklus 20: `data/` braucht kein zweites Werkzeug — ein Vergleich für beides."""
        import tracked_tree

        with tempfile.TemporaryDirectory() as tmp:
            lauf = Path(tmp) / "data"
            lauf.mkdir()
            (lauf / "isaac.db").write_text("zeile\n", encoding="utf-8")
            vorher = tracked_tree.data_fingerprint(tmp)
            self.assertEqual(vorher["art"], "verzeichnis")
            self.assertEqual(vorher["dateien"], 1)
            self.assertEqual(tracked_tree.vergleiche(
                vorher, tracked_tree.data_fingerprint(tmp)), [],
                "ein unberührtes data/ darf keinen Befund erzeugen")

            (lauf / "isaac.db").write_text("zeile\nzeile\n", encoding="utf-8")
            befunde = tracked_tree.vergleiche(vorher, tracked_tree.data_fingerprint(tmp))
        self.assertEqual([(b["art"], b["pfad"]) for b in befunde],
                         [("geaendert", "isaac.db")],
                         "eine Änderung unter data/ muss benannt werden")

    def test_real_tree_comes_from_git_and_excludes_data(self):
        import tracked_tree

        pfade = tracked_tree.getrackte_dateien()
        self.assertTrue(pfade, "git ls-files liefert nichts")
        self.assertEqual([p for p in pfade if p.startswith("data/")], [],
                         "data/ gehört nicht in diesen Vergleich")
        self.assertIn("evals/kernel_benchmark.py", pfade)
        stand = tracked_tree.fingerprint()
        self.assertEqual(len(stand["baum_sha256"]), 64)
        self.assertEqual(stand["dateien"], len(stand["eintraege"]))


class TestPruefstandBackend(unittest.TestCase):
    """Zyklus 21: jedes gespeicherte Paar ist auf Zuruf prüfbar — nicht nur das jüngste.

    Der Prüfstand im Dashboard ruft `pruefe_beleg()`, und das ruft `verify_pair()`
    — denselben Pfad wie `verify_evidence.py`. Hier steht, dass die Funktion
    wirklich prüft, den Fehlfall benennt und keinen Pfad außerhalb des
    Belegverzeichnisses liest.
    """

    def setUp(self):
        from tests_dashboard_render import TestEvidenceManifest
        self.builder = TestEvidenceManifest("test_good_pair_verifies_and_reports_the_same_numbers")
        self.builder.setUp()
        self.addCleanup(self.builder._restore)
        self.me = self.builder.me
        self.tmp = self.builder.tmp
        self.dir = self.tmp / "evidence"
        self.dir.mkdir()
        self._env = {k: os.environ.get(k) for k in
                     ("ISAAC_EVIDENCE_DIR", "ISAAC_EVIDENCE_BACKUP_DIR", "ISAAC_EVIDENCE_KEY_DIR")}
        os.environ["ISAAC_EVIDENCE_DIR"] = str(self.dir)
        os.environ["ISAAC_EVIDENCE_BACKUP_DIR"] = str(self.tmp / "backup")
        self.addCleanup(self._restore_env)
        markdown, manifest = self.builder._pair()
        self.markdown, self.manifest = markdown, manifest
        self._schreibe("beleg-20261201-210000", markdown, manifest)

    def _restore_env(self):
        for key, value in self._env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def _schreibe(self, stamm: str, markdown: str, manifest: dict) -> tuple:
        md = self.dir / (stamm + ".md")
        man = self.dir / (stamm + ".manifest.json")
        md.write_text(markdown, encoding="utf-8")
        man.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
        return md, man

    def test_every_check_is_named_for_a_chosen_pair(self):
        res = self.me.pruefe_beleg("beleg-20261201-210000.md")
        self.assertEqual(res["zustand"], "ok", res.get("fehler"))
        self.assertIn("verify_pair", res["quelle"])
        namen = [c["check"] for c in res["checks"]]
        for check in ("schema", "md_sha256", "bytes", "zahlen_blatt_manifest", "kette",
                      "kette_gegen_kennzahlen", "signatur", "zeitanker", "identitaet",
                      "herkunft_reihe"):
            self.assertIn(check, namen, f"Check {check} fehlt im Prüfstand")
        self.assertEqual(res["pruefungen"]["fehlend"], [])
        self.assertEqual(res["pruefungen"]["ok"], res["pruefungen"]["gesamt"])
        self.assertEqual(res["rows"], len(self.manifest.get("laeufe") or []))
        self.assertEqual(res["chain_head"], self.manifest.get("chain_head"))

    def test_a_changed_leaf_names_exactly_the_hash_check(self):
        tampered = self.markdown[:-1] + ("z" if self.markdown[-1] != "z" else "y")
        self._schreibe("beleg-20261201-210001", tampered, self.manifest)
        res = self.me.pruefe_beleg("beleg-20261201-210001.md")
        self.assertFalse(res["ok"])
        self.assertEqual(res["zustand"], "warn")
        self.assertEqual(res["pruefungen"]["fehlend"], ["md_sha256"],
                         "genau der geänderte Inhalt muss als Befund erscheinen")

    def test_the_selector_lists_the_newest_pair_first(self):
        self._schreibe("beleg-20261201-220000", self.markdown, self.manifest)
        stand = self.me.beleg_paare()
        self.assertEqual(stand["anzahl"], 2)
        self.assertEqual([e["md"] for e in stand["eintraege"]],
                         ["beleg-20261201-220000.md", "beleg-20261201-210000.md"])
        self.assertEqual(stand["verzeichnis"], str(self.dir))
        self.assertTrue(stand["vorhanden"])

    def test_a_name_outside_the_evidence_directory_is_refused(self):
        for name in ("../../etc/passwd", "/etc/passwd", "beleg-20261201-210000.txt",
                     "beleg-../../x.md", "", "beleg-probe.md"):
            with self.assertRaises(ValueError, msg=repr(name)):
                self.me.pruefe_beleg(name)

    def test_a_missing_pair_says_which_file_is_missing(self):
        res = self.me.pruefe_beleg("beleg-20260101-000000.md")
        self.assertFalse(res["ok"])
        self.assertEqual(res["zustand"], "fehler")
        self.assertIn("Beleg nicht gefunden", res["fehler"])
        (self.dir / "beleg-20261201-230000.md").write_text(self.markdown, encoding="utf-8")
        res = self.me.pruefe_beleg("beleg-20261201-230000.md")
        self.assertIn("Manifest fehlt", res["fehler"])

    def test_an_unreadable_manifest_is_a_finding_not_an_empty_result(self):
        (self.dir / "beleg-20261201-235959.md").write_text(self.markdown, encoding="utf-8")
        (self.dir / "beleg-20261201-235959.manifest.json").write_text("{kaputt", encoding="utf-8")
        res = self.me.pruefe_beleg("beleg-20261201-235959.md")
        self.assertEqual(res["zustand"], "fehler")
        self.assertIn("nicht lesbar", res["fehler"])
        self.assertEqual(res["checks"], [])

    def test_an_empty_directory_selects_nothing(self):
        for path in self.dir.iterdir():
            path.unlink()
        stand = self.me.beleg_paare()
        self.assertEqual(stand["anzahl"], 0)
        self.assertEqual(stand["eintraege"], [])
        self.assertTrue(stand["vorhanden"], "das Verzeichnis existiert, es ist nur leer")


class TestPruefstandPanel(unittest.TestCase):
    """Zyklus 21: der Prüfstand steht im Belegblatt — Auswahl, Befund je Check,
    Leerzustand und Fehlermeldung. Geprüft wird das gerenderte Markup, nicht die
    Optik im Browser (der Preview-Host verlangt weiter „Sign-in required“)."""

    PAARE = {
        "verzeichnis": "workspace/evidence", "vorhanden": True, "anzahl": 2, "limit": 20,
        "eintraege": [
            {"md": "beleg-20261203-042131.md", "manifest": "beleg-20261203-042131.manifest.json",
             "zeit": "2026-12-03 04:21:31", "bytes": 4015},
            {"md": "beleg-20261201-211218.md", "manifest": "beleg-20261201-211218.manifest.json",
             "zeit": "2026-12-01 21:12:18", "bytes": 3618},
        ],
    }
    PRUEFUNG = {
        "quelle": "verify_pair() — dieselbe Prüfung wie verify_evidence.py",
        "md": "beleg-20261203-042131.md", "manifest": "beleg-20261203-042131.manifest.json",
        "zeit": "2026-12-03 04:21:31", "ok": False, "zustand": "warn", "fehler": None,
        "rows": 5, "chain_head": "5d10ab57a1232712", "sha256": "b101f7019cf3",
        "pruefungen": {"ok": 9, "gesamt": 10, "fehlend": ["server_abgleich"]},
        "checks": [
            {"check": "md_sha256", "ok": True, "detail": "Datei b101f7019cf3… · Manifest b101f7019cf3…"},
            {"check": "server_abgleich", "ok": False,
             "detail": "Manifest nennt 5 persistierte Läufe · Server liest 0"},
        ],
    }

    def _run(self, pruefstand: dict) -> str:
        node = _node()
        if not node:
            self.skipTest("node fehlt")
        with tempfile.TemporaryDirectory() as tmp:
            harness = Path(tmp) / "harness.js"
            harness.write_text(HARNESS_JS, encoding="utf-8")
            payload = Path(tmp) / "payload_pruefstand.json"
            payload.write_text(json.dumps({
                "state": _full_state(), "tasks": _tasks_fixture(), "navs": ["evidence"],
                "pruefstand": pruefstand,
            }), encoding="utf-8")
            proc = subprocess.run([node, str(harness), str(DASHBOARD), str(payload)],
                                  capture_output=True, text=True, timeout=120)
            self.assertEqual(proc.returncode, 0, proc.stderr[:800])
            data = json.loads(proc.stdout)
        self.assertEqual(data["errors"], [])
        return data["views"]["evidencePruefstand"]

    def test_every_check_of_the_chosen_pair_is_visible(self):
        view = self._run({"paare": self.PAARE, "pruefung": self.PRUEFUNG})
        self.assertIn("Prüfstand", view)
        self.assertIn('id="pruef-beleg"', view)
        self.assertIn("beleg-20261203-042131.md", view)
        self.assertIn("beleg-20261201-211218.md", view, "beide Paare stehen zur Auswahl")
        self.assertIn("md_sha256", view)
        self.assertIn("server_abgleich", view)
        self.assertIn("Server liest 0", view, "der Befund steht im Klartext, nicht nur die Quote")
        self.assertIn("9/10", view)
        self.assertIn("Abweichung", view)
        self.assertIn("verify_pair", view)
        self.assertNotIn("undefined", view)
        self.assertNotIn("NaN", view)

    def test_an_all_green_pair_says_so(self):
        gruen = dict(self.PRUEFUNG, ok=True, zustand="ok",
                     pruefungen={"ok": 10, "gesamt": 10, "fehlend": []})
        view = self._run({"paare": self.PAARE, "pruefung": gruen})
        self.assertIn("alle Checks bestanden", view)
        self.assertNotIn("Abweichung", view)

    def test_empty_directory_and_error_are_spoken_out(self):
        view = self._run({
            "paare": {"verzeichnis": "/tmp/leer/evidenz", "vorhanden": False,
                      "anzahl": 0, "eintraege": []},
            "pruefung": {"ok": False, "zustand": "fehler",
                         "fehler": "Beleg nicht gefunden: beleg-20260101-000000.md"},
        })
        self.assertIn("Kein Blatt/Manifest-Paar gefunden", view)
        self.assertIn("/tmp/leer/evidenz", view)
        self.assertIn("nicht prüfbar", view)
        self.assertIn("Beleg nicht gefunden", view)
        self.assertNotIn("undefined", view)

    def test_coverage_of_a_complete_evidence_is_reported(self):
        view = self._run({"paare": self.PAARE, "pruefung": self.PRUEFUNG,
                          "abdeckung": {"quelle": "manifest.laeufe vs. task_results + audit.jsonl",
                                        "md": "beleg-20261203-042131.md", "ok": True,
                                        "vollstaendig": True, "beleg_laeufe": 5,
                                        "bestand_laeufe": 5, "abgedeckt": 5, "fehlt": [],
                                        "fehlt_anzahl": 0, "nicht_im_bestand": [],
                                        "gescannt": 1090, "smoke": 1070, "echt": 20}})
        self.assertIn("Beleg deckt den Bestand", view)
        self.assertIn("Kein Lauf mit Gate-Event fehlt", view)
        self.assertIn("Bestand 5 mit Gate", view)
        self.assertIn("1070 Smoke-/Testartefakte", view)
        self.assertNotIn("undefined", view)

    def test_a_run_missing_from_the_evidence_is_listed(self):
        view = self._run({
            "paare": self.PAARE, "pruefung": self.PRUEFUNG,
            "abdeckung": {"quelle": "manifest.laeufe vs. task_results + audit.jsonl",
                          "md": "beleg-20261203-042131.md", "ok": False,
                          "vollstaendig": False, "beleg_laeufe": 5,
                          "bestand_laeufe": 6, "abgedeckt": 5,
                          "fehlt": [{"id": "abc12345", "erstellt": "2026-12-01T21:29:59",
                                     "status": "done", "pruefungen": 3, "verweigert": 3}],
                          "fehlt_anzahl": 1, "nicht_im_bestand": [],
                          "gescannt": 1090, "smoke": 1070, "echt": 20},
        })
        self.assertIn("1 Lauf/Läufe fehlen im Beleg", view)
        self.assertIn("abc12345", view)
        self.assertIn("2026-12-01T21:29:59", view)
        self.assertIn("3/3", view)
        self.assertNotIn("undefined", view)

    def test_the_retention_card_names_the_old_leaf(self):
        view = self._run({"paare": self.PAARE, "abdeckung": None, "pruefung": None,
                          "aufbewahrung": {
                              "ok": True, "fenster_tage": 30, "vorgabe": 30,
                              "vorgabe_ist_setzung": True,
                              "quelle": "Belegverzeichnis, Dateiname beleg-YYYYMMDD-HHMMSS",
                              "geprueft": 2, "scan": 10000, "gekuerzt": False,
                              "hinweis": None, "im_fenster": 1, "ausserhalb": 1,
                              "ohne_datum": 0, "aeltester_tage": 338, "juengster_tage": 2,
                              "eintraege": [{"md": "beleg-20261203-042131.md", "zeit": "2026-12-03 04:21:31",
                                             "alter_tage": 2, "im_fenster": True},
                                            {"md": "beleg-20250101-000000.md", "zeit": "2025-01-01 00:00:00",
                                             "alter_tage": 338, "im_fenster": False}],
                              "liste_obergrenze": 50, "liste_gekuerzt": False,
                              "gemessen_um": "2026-12-04 06:21:31"}})
        self.assertIn("pruef-aufbewahrung", view)
        self.assertIn("1 Beleg(e) älter als das Fenster", view)
        self.assertIn("Fenster 30 Tage (Vorgabe 30, Setzung dieses Repos)", view)
        self.assertIn("gelesen bis zur Obergrenze 10000, nicht gekürzt", view)
        self.assertIn("beleg-20250101-000000.md (338 Tage)", view)
        self.assertNotIn("undefined", view)

    def test_a_retention_card_without_old_leaves_says_so(self):
        view = self._run({"paare": self.PAARE, "abdeckung": None, "pruefung": None,
                          "aufbewahrung": {
                              "ok": True, "fenster_tage": 30, "vorgabe": 30,
                              "vorgabe_ist_setzung": True,
                              "quelle": "Belegverzeichnis, Dateiname beleg-YYYYMMDD-HHMMSS",
                              "geprueft": 1, "scan": 10000, "gekuerzt": True,
                              "hinweis": "Obergrenze 10000 Belege …", "im_fenster": 1,
                              "ausserhalb": 0, "ohne_datum": 0, "aeltester_tage": 2,
                              "juengster_tage": 2, "eintraege": [], "liste_obergrenze": 50,
                              "liste_gekuerzt": True, "gemessen_um": "2026-12-04 06:21:31"}})
        self.assertIn("alle Belege im Fenster", view)
        self.assertIn("GEKÜRZT", view)
        self.assertIn("Liste auf 50 Einträge begrenzt — die Zahlen oben sind vollständig", view)
        self.assertNotIn("undefined", view)

    def test_the_weakest_check_is_named_in_the_panel(self):
        kaputt = [{"check": "signatur", "ok": False, "detail": "fehlt", "schwere": 5},
                  {"check": "md_sha256", "ok": True, "detail": "gleich", "schwere": 5},
                  {"check": "schema", "ok": True, "detail": "v1", "schwere": 2}]
        view = self._run({"paare": self.PAARE, "abdeckung": None,
                          "pruefung": {"quelle": "verify_pair()", "md": "beleg-20261203-042131.md",
                                       "manifest": "beleg-20261203-042131.manifest.json",
                                       "ok": False, "zustand": "warn", "fehler": None,
                                       "checks": kaputt, "rangfolge": kaputt,
                                       "schwaechste": "signatur", "schwaechste_schwere": 5,
                                       "anzahl_geprueft": 3, "anzahl_offen": 1,
                                       "pruefungen": {"ok": 2, "gesamt": 3, "fehlend": ["signatur"]},
                                       "chain_head": "5d10ab57a123", "rows": 5, "sha256": "b101f7019cf3"}})
        self.assertIn("pruef-schwaechste", view)
        self.assertIn("Schwächste Prüfung: signatur (Schwere 5)", view)
        self.assertIn("1 von 3 Prüfungen offen", view)
        self.assertLess(view.index("signatur"), view.index("md_sha256"))
        self.assertNotIn("undefined", view)

    def test_a_clean_pair_says_no_check_is_open(self):
        sauber = [{"check": "md_sha256", "ok": True, "detail": "gleich", "schwere": 5},
                  {"check": "schema", "ok": True, "detail": "v1", "schwere": 2}]
        view = self._run({"paare": self.PAARE, "abdeckung": None,
                          "pruefung": {"quelle": "verify_pair()", "md": "beleg-20261203-042131.md",
                                       "manifest": "beleg-20261203-042131.manifest.json",
                                       "ok": True, "zustand": "ok", "fehler": None,
                                       "checks": sauber, "rangfolge": sauber,
                                       "schwaechste": None, "schwaechste_schwere": None,
                                       "anzahl_geprueft": 2, "anzahl_offen": 0,
                                       "pruefungen": {"ok": 2, "gesamt": 2, "fehlend": []},
                                       "chain_head": "5d10ab57a123", "rows": 5, "sha256": "b101f7019cf3"}})
        self.assertIn("Keine Abweichung — alle 2 Prüfungen bestanden", view)
        self.assertNotIn("Schwächste Prüfung", view)
        self.assertNotIn("undefined", view)

    def test_the_claim_card_puts_the_doubtful_run_first(self):
        """Zyklus 28: die Karte zeigt das Unbequeme zuerst und nennt die Regel mit."""
        view = self._run({
            "paare": self.PAARE, "pruefung": None, "abdeckung": None,
            "behauptung": {
                "ok": True,
                "quelle": "task_results + audit.jsonl (ganzer Bestand: 1090 von 1090 "
                          "Zeilen, kein 200-Zeilen-Fenster)",
                "regeln_sind_setzung": True,
                "laeufe": 20, "mit_behauptung": 20, "belegt": 0, "fraglich": 5,
                "nicht_belegbar": 15, "ohne_behauptung": 0, "offen": 0,
                "quote_belegt": 0.0, "quote_nenner": "Läufe mit Behauptung — nicht alle Läufe",
                "widerspruch_anzahl": 20,
                "widerspruch_bedeutung": "Ergebniszeile in task_results vorhanden, aber "
                                         "kein abschließender Status in audit.jsonl",
                "behauptung_quellen": {"audit": 0, "task_results": 20},
                "liste": [{"id": "f74bee3e", "erstellt": "2026-12-01T21:04:58",
                           "status": "done", "behauptet": True, "pruefungen": 3,
                           "erlaubt": 0, "verweigert": 3, "urteil": "fraglich",
                           "regel": "R2", "satz": "Abschluss behauptet, aber jede "
                           "gespeicherte Prüfung wurde verweigert"},
                          {"id": "abc12345", "erstellt": "2026-12-01T20:00:00",
                           "status": "done", "behauptet": True, "pruefungen": 0,
                           "erlaubt": 0, "verweigert": 0, "urteil": "nicht_belegbar",
                           "regel": "R3", "satz": "kein Gate-Event gespeichert",
                           "widerspruch": True,
                           "behauptung_quelle": "task_results-Zeile (Audit-Status: running)"}],
                "liste_obergrenze": 50, "liste_gekuerzt": True,
                "abgleich": {"stimmig": True, "geprueft": 3, "gleichungen": [
                    {"name": "belegt + fraglich + nicht_belegbar = mit Behauptung",
                     "formel": "5 = 5", "ok": True},
                    {"name": "mit Behauptung + ohne Behauptung + offen = Läufe",
                     "formel": "5 + 0 + 0 = 5", "ok": True},
                    {"name": "len(Liste) = min(Anzahl, Obergrenze)",
                     "formel": "2 = 2", "ok": True}]},
                "gelesen": 1090, "db_zeilen": 1090, "cap": 50000,
                "gekuerzt": False, "hinweis": None,
                "bestand_von": "2026-11-30 04:22:24",
                "bestand_bis": "2026-12-01 21:04:58",
                "gemessen_um": "2026-12-04 07:10:00"},
        })
        self.assertIn("pruef-behauptung", view)
        self.assertIn("5 fraglich · 15 nicht belegbar", view)
        self.assertIn("20 von 20 Läufen behaupten einen Abschluss", view)
        self.assertIn("pruef-behauptung-widerspruch", view)
        self.assertIn("20 Lauf/Läufe mit Widerspruch", view)
        self.assertIn("20 × Ergebniszeile", view)
        self.assertIn("R2", view)
        self.assertIn("Setzung dieses Repos", view)
        self.assertIn("Liste auf 50 Einträge begrenzt", view)
        self.assertIn("Abgleich ✓", view)
        self.assertLess(view.index("f74bee3e"), view.index("abc12345"))
        self.assertNotIn("undefined", view)

    def test_the_report_card_names_the_row_contract(self):
        """Zyklus 48: die Karte sagt, was eine Berichtszeile trägt — und rechnet es nach."""
        view = self._run({
            "paare": self.PAARE, "pruefung": None, "abdeckung": None, "behauptung": None,
            "report": {
                "schema": "isaac-evidence-report/1", "version": 1, "ok": True,
                "schema_regel": "Leser prüfen `schema`/`version` zuerst",
                "generiert_um": "2026-12-04 10:30:00",
                "generiert_um_iso": "2026-12-04T10:30:00+00:00",
                "zeitzone": "UTC", "utc_offset": "+0000",
                "quelle": "task_results + audit.jsonl (ganzer Bestand: 3 von 3 Zeilen)",
                "bestand": {"laeufe": 3, "gelesen": 3, "db_zeilen": 3, "cap": 50000,
                            "gekuerzt": False, "hinweis": None, "smoke": 0, "echt": 3,
                            "bestand_von": "2026-12-01 10:00:00",
                            "bestand_bis": "2026-12-01 12:00:00"},
                "urteile": {"unbekannt": 0, "fraglich": 1, "nicht_belegbar": 0,
                            "belegt": 0, "ohne_behauptung": 2},
                "mit_behauptung": 1, "mit_regel": 1, "ohne_regel": 0,
                "quote_belegt": 0.0, "quote_nenner": "Läufe mit Behauptung",
                "widerspruch_anzahl": 0, "widerspruch": [], "widerspruch_gezeigt": 0,
                "widerspruch_obergrenze": 20, "widerspruch_gekuerzt": False,
                "unknown": {"anzahl": 0, "bedeutung": "keine Regel", "laeufe": [],
                            "liste_obergrenze": 50, "liste_gekuerzt": False},
                "seite": {"cursor_ist_position": True, "position": 0, "von": 3,
                          "zeilen": 1, "naechster_cursor": None, "hat_mehr": False,
                          "cursor_regel": "Cursor = Position", "stimmig": True},
                "zeilen": [{"id": "7c2624d4", "erstellt": "2026-12-01 11:00:00",
                            "status": "running", "behauptung": True,
                            "behauptung_quelle": "task_results-Zeile", "urteil": "fraglich",
                            "regel": "R2", "satz": "jede Prüfung wurde verweigert",
                            "erlaubt": 0, "pruefungen": 3, "verweigert": 3,
                            "widerspruch": True, "provider": "none",
                            "quelle": "task_results+audit.jsonl", "trace_quelle": "audit.jsonl"}],
                "zeilen_felder": ["id", "erstellt", "status", "behauptung", "behauptung_quelle",
                                  "urteil", "regel", "satz", "erlaubt", "pruefungen",
                                  "verweigert", "widerspruch", "provider", "quelle",
                                  "trace_quelle"],
                "zeilen_regel": "Jede Zeile nennt Id, Zeit, Status, Urteil, Regel und den Satz",
                "zeilen_pruefungen": [{"name": "jede Zeile mit Regel trägt den Satz",
                                       "formel": "1 = 1", "ok": True}],
                "zeilen_stimmig": True,
                "liste_obergrenze": 50, "liste_gekuerzt": False,
                "gleichungen": [{"name": "x", "formel": "1 = 1", "ok": True}],
                "abgleich": {"stimmig": True, "geprueft": 4},
            }})
        self.assertIn('id="pruef-report-zeilen"', view)
        self.assertIn("dieselbe Id trägt hier dieselben Werte", view)
        self.assertIn("<strong>Satz</strong>", view)
        self.assertIn("1 = 1 ✓", view)
        self.assertNotIn("undefined", view)

    def test_the_schema_card_names_contract_and_inventory(self):
        """Zyklus 49: die Karte nennt Schema-Kennung und Feldbestand — beide Endpunkte."""
        view = self._run({
            "paare": self.PAARE, "pruefung": None, "abdeckung": None, "behauptung": None,
            "report": {
                "schema": "isaac-evidence-report/1", "version": 1, "ok": True,
                "schema_regel": "Leser prüfen `schema`/`version` zuerst",
                "schema_felder": ["schema", "version", "zeilen", "zeilen_felder"],
                "schema_pruefungen": [
                    {"name": "Feldbestand = Schlüssel dieser Antwort",
                     "formel": "4 = 4", "ok": True}],
                "schema_stimmig": True,
                "generiert_um": "2026-12-04 10:30:00",
                "generiert_um_iso": "2026-12-04T10:30:00+00:00",
                "zeitzone": "UTC", "utc_offset": "+0000",
                "quelle": "task_results + audit.jsonl (ganzer Bestand: 3 von 3 Zeilen)",
                "bestand": {"laeufe": 3, "gelesen": 3, "db_zeilen": 3, "cap": 50000,
                            "gekuerzt": False, "hinweis": None, "smoke": 0, "echt": 3,
                            "bestand_von": "2026-12-01 10:00:00",
                            "bestand_bis": "2026-12-01 12:00:00"},
                "urteile": {"unbekannt": 0, "fraglich": 1, "nicht_belegbar": 0,
                            "belegt": 0, "ohne_behauptung": 2},
                "mit_behauptung": 1, "mit_regel": 1, "ohne_regel": 0,
                "quote_belegt": 0.0, "quote_nenner": "Läufe mit Behauptung",
                "widerspruch_anzahl": 0, "widerspruch": [], "widerspruch_gezeigt": 0,
                "widerspruch_obergrenze": 20, "widerspruch_gekuerzt": False,
                "unknown": {"anzahl": 0, "bedeutung": "keine Regel", "laeufe": [],
                            "liste_obergrenze": 50, "liste_gekuerzt": False},
                "seite": {"cursor_ist_position": True, "position": 0, "von": 3,
                          "zeilen": 1, "naechster_cursor": None, "hat_mehr": False,
                          "cursor_regel": "Cursor = Position", "stimmig": True},
                "zeilen": [{"id": "7c2624d4", "erstellt": "2026-12-01 11:00:00",
                            "status": "running", "behauptung": True,
                            "behauptung_quelle": "task_results-Zeile", "urteil": "fraglich",
                            "regel": "R2", "satz": "jede Prüfung wurde verweigert",
                            "erlaubt": 0, "pruefungen": 3, "verweigert": 3,
                            "widerspruch": True, "provider": "none",
                            "quelle": "task_results+audit.jsonl", "trace_quelle": "audit.jsonl"}],
                "zeilen_felder": ["id", "erstellt", "status", "behauptung", "behauptung_quelle",
                                  "urteil", "regel", "satz", "erlaubt", "pruefungen",
                                  "verweigert", "widerspruch", "provider", "quelle",
                                  "trace_quelle"],
                "zeilen_regel": "Jede Zeile nennt Id, Zeit, Status, Urteil, Regel und den Satz",
                "zeilen_pruefungen": [{"name": "jede Zeile mit Regel trägt den Satz",
                                       "formel": "1 = 1", "ok": True}],
                "zeilen_stimmig": True,
                "liste_obergrenze": 50, "liste_gekuerzt": False,
                "gleichungen": [{"name": "x", "formel": "1 = 1", "ok": True}],
                "abgleich": {"stimmig": True, "geprueft": 4},
            }})
        self.assertIn('id="pruef-schema-kopf"', view)
        self.assertIn("isaac-evidence-report/1", view)
        self.assertIn("Version 1", view)
        self.assertIn("4 Felder im Feldbestand", view)
        self.assertIn("4 = 4 ✓", view)
        self.assertIn("isaac-evidence-behauptung/1", view)
        self.assertNotIn("undefined", view)

    def test_the_widerspruch_card_names_the_row_fields(self):
        """Zyklus 50: die Karte nennt, was eine Widerspruchszeile trägt."""
        view = self._run({
            "paare": self.PAARE, "pruefung": None, "abdeckung": None, "behauptung": None,
            "report": {
                "schema": "isaac-evidence-report/1", "version": 1, "ok": True,
                "schema_regel": "Leser prüfen `schema`/`version` zuerst",
                "generiert_um": "2026-12-04 10:30:00",
                "generiert_um_iso": "2026-12-04T10:30:00+00:00",
                "zeitzone": "UTC", "utc_offset": "+0000",
                "quelle": "task_results + audit.jsonl (ganzer Bestand: 3 von 3 Zeilen)",
                "bestand": {"laeufe": 3, "gelesen": 3, "db_zeilen": 3, "cap": 50000,
                            "gekuerzt": False, "hinweis": None, "smoke": 0, "echt": 3,
                            "bestand_von": "2026-12-01 10:00:00",
                            "bestand_bis": "2026-12-01 12:00:00"},
                "urteile": {"unbekannt": 0, "fraglich": 1, "nicht_belegbar": 0,
                            "belegt": 0, "ohne_behauptung": 2},
                "mit_behauptung": 1, "mit_regel": 1, "ohne_regel": 0,
                "quote_belegt": 0.0, "quote_nenner": "Läufe mit Behauptung",
                "widerspruch_anzahl": 1, "widerspruch_gezeigt": 1,
                "widerspruch_obergrenze": 20, "widerspruch_gekuerzt": False,
                "widerspruch_bedeutung": "Ergebniszeile ohne Abschlussstatus",
                "widerspruch_liste_stimmig": True,
                "widerspruch": [{"id": "7c2624d4", "erstellt": "2026-12-01 11:00:00",
                                 "audit_status": "running", "behauptung": True,
                                 "behauptung_quelle": "task_results-Zeile",
                                 "urteil": "fraglich", "regel": "R2",
                                 "satz": "jede Prüfung wurde verweigert", "provider": "none"}],
                "widerspruch_felder": ["id", "erstellt", "audit_status", "behauptung",
                                       "behauptung_quelle", "urteil", "regel", "satz",
                                       "provider"],
                "widerspruch_zeilen_regel": "Jede gezeigte Widerspruchszeile nennt den Satz",
                "widerspruch_zeilen_pruefungen": [
                    {"name": "jede gezeigte Widerspruchszeile trägt Regel und Satz",
                     "formel": "1 = 1", "ok": True}],
                "widerspruch_zeilen_stimmig": True,
                "unknown": {"anzahl": 0, "bedeutung": "keine Regel", "laeufe": [],
                            "liste_obergrenze": 50, "liste_gekuerzt": False},
                "seite": {"cursor_ist_position": True, "position": 0, "von": 3,
                          "zeilen": 1, "naechster_cursor": None, "hat_mehr": False,
                          "cursor_regel": "Cursor = Position", "stimmig": True},
                "zeilen": [], "zeilen_felder": [], "zeilen_regel": "x",
                "zeilen_pruefungen": [], "zeilen_stimmig": True,
                "liste_obergrenze": 50, "liste_gekuerzt": False,
                "gleichungen": [{"name": "x", "formel": "1 = 1", "ok": True}],
                "abgleich": {"stimmig": True, "geprueft": 4},
            }})
        self.assertIn('id="pruef-widerspruch-zeilen"', view)
        self.assertIn("Widerspruchszeile =", view)
        self.assertIn("behauptung_quelle", view)
        self.assertIn("dieselbe Id trägt hier denselben Satz", view)
        self.assertIn("1 = 1 ✓", view)
        self.assertNotIn("undefined", view)

    def test_the_order_card_names_the_shared_sort_key(self):
        """Zyklus 51: die Karte nennt den gemeinsamen Schlüssel und rechnet ihn nach."""
        view = self._run({
            "paare": self.PAARE, "pruefung": None, "abdeckung": None, "behauptung": None,
            "report": {
                "schema": "isaac-evidence-report/1", "version": 1, "ok": True,
                "schema_regel": "Leser prüfen `schema`/`version` zuerst",
                "reihenfolge_schluessel": ["Rang aufsteigend", "Zeit absteigend",
                                           "Id aufsteigend"],
                "reihenfolge_regel": "Beide Antworten sortieren mit demselben Schlüssel",
                "reihenfolge_pruefungen": [
                    {"name": "Reihenfolge ist total", "formel": "3 = 3", "ok": True}],
                "reihenfolge_stimmig": True,
                "generiert_um": "2026-12-04 11:10:00",
                "generiert_um_iso": "2026-12-04T11:10:00+00:00",
                "zeitzone": "UTC", "utc_offset": "+0000",
                "quelle": "task_results + audit.jsonl (ganzer Bestand: 3 von 3 Zeilen)",
                "bestand": {"laeufe": 3, "gelesen": 3, "db_zeilen": 3, "cap": 50000,
                            "gekuerzt": False, "hinweis": None, "smoke": 0, "echt": 3,
                            "bestand_von": "2026-12-01 10:00:00",
                            "bestand_bis": "2026-12-01 12:00:00"},
                "urteile": {"unbekannt": 0, "fraglich": 1, "nicht_belegbar": 0,
                            "belegt": 0, "ohne_behauptung": 2},
                "mit_behauptung": 1, "mit_regel": 1, "ohne_regel": 0,
                "quote_belegt": 0.0, "quote_nenner": "Läufe mit Behauptung",
                "widerspruch_anzahl": 0, "widerspruch": [], "widerspruch_gezeigt": 0,
                "widerspruch_obergrenze": 20, "widerspruch_gekuerzt": False,
                "unknown": {"anzahl": 0, "bedeutung": "keine Regel", "laeufe": [],
                            "liste_obergrenze": 50, "liste_gekuerzt": False},
                "seite": {"cursor_ist_position": True, "position": 0, "von": 3,
                          "zeilen": 1, "naechster_cursor": None, "hat_mehr": False,
                          "cursor_regel": "Cursor = Position", "stimmig": True},
                "zeilen": [], "zeilen_felder": [], "zeilen_regel": "x",
                "zeilen_pruefungen": [], "zeilen_stimmig": True,
                "liste_obergrenze": 50, "liste_gekuerzt": False,
                "gleichungen": [{"name": "x", "formel": "1 = 1", "ok": True}],
                "abgleich": {"stimmig": True, "geprueft": 4},
            }})
        self.assertIn('id="pruef-reihenfolge"', view)
        self.assertIn("Rang aufsteigend → Zeit absteigend → Id aufsteigend", view)
        self.assertIn("dieselben Zeilen wie die Liste", view)
        self.assertIn("3 = 3 ✓", view)
        self.assertNotIn("undefined", view)

    def test_the_etag_card_names_the_representation(self):
        """Zyklus 53: die Karte sagt, wozu der Tag gehört — und rechnet ihn nach."""
        view = self._run({
            "paare": self.PAARE, "pruefung": None, "abdeckung": None, "behauptung": None,
            "report": {
                "schema": "isaac-evidence-report/1", "version": 1, "ok": True,
                "schema_regel": "Leser prüfen `schema`/`version` zuerst",
                "generiert_um": "2026-12-04 11:50:00",
                "generiert_um_iso": "2026-12-04T11:50:00+00:00",
                "zeitzone": "UTC", "utc_offset": "+0000",
                "quelle": "task_results + audit.jsonl (ganzer Bestand: 3 von 3 Zeilen)",
                "snapshot": {"id": "a" * 64, "regel": "snapshot.id = SHA-256 …",
                             "etag": 'W/"0123456789abcdef"',
                             "etag_id": "0123456789abcdef",
                             "etag_bestand": 'W/"' + "a" * 64 + '"',
                             "etag_stimmig": True,
                             "etag_gehoert_zu": {"endpunkt": "report", "snapshot": "a" * 64,
                                                 "limit": 50, "position": 0,
                                                 "nur": None, "run": None},
                             "etag_regel": "`etag` benennt die ausgelieferte Darstellung",
                             "etag_pruefungen": [
                                 {"name": "derselbe Ausschnitt ergibt denselben Tag",
                                  "formel": "0123456789abcdef = 0123456789abcdef", "ok": True}],
                             "bedeutung": "Der Bestand, über den diese Antwort gerechnet wurde"},
                "bestand": {"laeufe": 3, "gelesen": 3, "db_zeilen": 3, "cap": 50000,
                            "gekuerzt": False, "hinweis": None, "smoke": 0, "echt": 3,
                            "bestand_von": "2026-12-04 10:00:00",
                            "bestand_bis": "2026-12-04 12:00:00"},
                "urteile": {"unbekannt": 0, "fraglich": 1, "nicht_belegbar": 0,
                            "belegt": 0, "ohne_behauptung": 2},
                "mit_behauptung": 1, "mit_regel": 1, "ohne_regel": 0,
                "quote_belegt": 0.0, "quote_nenner": "Läufe mit Behauptung",
                "widerspruch_anzahl": 0, "widerspruch": [], "widerspruch_gezeigt": 0,
                "widerspruch_obergrenze": 20, "widerspruch_gekuerzt": False,
                "unknown": {"anzahl": 0, "bedeutung": "keine Regel", "laeufe": [],
                            "liste_obergrenze": 50, "liste_gekuerzt": False},
                "seite": {"cursor_ist_position": True, "position": 0, "von": 3,
                          "zeilen": 1, "naechster_cursor": None, "hat_mehr": False,
                          "cursor_regel": "Cursor = Position", "stimmig": True},
                "zeilen": [], "zeilen_felder": [], "zeilen_regel": "x",
                "zeilen_pruefungen": [], "zeilen_stimmig": True,
                "liste_obergrenze": 50, "liste_gekuerzt": False,
                "gleichungen": [{"name": "x", "formel": "1 = 1", "ok": True}],
                "abgleich": {"stimmig": True, "geprueft": 4},
            }})
        self.assertIn('id="pruef-etag-darstellung"', view)
        self.assertIn("Der Tag gehört zu: report", view)
        self.assertIn("Limit 50", view)
        self.assertIn("Filter —", view)
        self.assertIn("0123456789abcdef = 0123456789abcdef ✓", view)
        self.assertIn("nicht für den ganzen Bestand", view)
        self.assertNotIn("undefined", view)

    def test_the_snapshot_basis_card_names_count_and_range(self):
        """Zyklus 52: die Karte nennt die Basis der Snapshot-Id und rechnet sie nach."""
        view = self._run({
            "paare": self.PAARE, "pruefung": None, "abdeckung": None, "behauptung": None,
            "report": {
                "schema": "isaac-evidence-report/1", "version": 1, "ok": True,
                "schema_regel": "Leser prüfen `schema`/`version` zuerst",
                "generiert_um": "2026-12-04 11:30:00",
                "generiert_um_iso": "2026-12-04T11:30:00+00:00",
                "zeitzone": "UTC", "utc_offset": "+0000",
                "quelle": "task_results + audit.jsonl (ganzer Bestand: 3 von 3 Zeilen)",
                "snapshot": {"id": "a" * 64, "regel": "snapshot.id = SHA-256 …",
                             "etag": 'W/"' + "a" * 64 + '"',
                             "bedeutung": "Der Bestand, über den diese Antwort gerechnet wurde",
                             "basis_stimmig": True,
                             "basis": {"laeufe": 3, "gelesen": 3, "db_zeilen": 3, "cap": 50000,
                                       "von": "2026-12-04 10:00:00",
                                       "bis": "2026-12-04 12:00:00",
                                       "felder": ["id", "erstellt", "status"],
                                       "regel": "`snapshot.basis` nennt, worüber die Id gebildet wurde",
                                       "pruefungen": [
                                           {"name": "Basis nennt so viele Läufe wie die Antwort",
                                            "formel": "3 = 3", "ok": True}]}},
                "bestand": {"laeufe": 3, "gelesen": 3, "db_zeilen": 3, "cap": 50000,
                            "gekuerzt": False, "hinweis": None, "smoke": 0, "echt": 3,
                            "bestand_von": "2026-12-04 10:00:00",
                            "bestand_bis": "2026-12-04 12:00:00"},
                "urteile": {"unbekannt": 0, "fraglich": 1, "nicht_belegbar": 0,
                            "belegt": 0, "ohne_behauptung": 2},
                "mit_behauptung": 1, "mit_regel": 1, "ohne_regel": 0,
                "quote_belegt": 0.0, "quote_nenner": "Läufe mit Behauptung",
                "widerspruch_anzahl": 0, "widerspruch": [], "widerspruch_gezeigt": 0,
                "widerspruch_obergrenze": 20, "widerspruch_gekuerzt": False,
                "unknown": {"anzahl": 0, "bedeutung": "keine Regel", "laeufe": [],
                            "liste_obergrenze": 50, "liste_gekuerzt": False},
                "seite": {"cursor_ist_position": True, "position": 0, "von": 3,
                          "zeilen": 1, "naechster_cursor": None, "hat_mehr": False,
                          "cursor_regel": "Cursor = Position", "stimmig": True},
                "zeilen": [], "zeilen_felder": [], "zeilen_regel": "x",
                "zeilen_pruefungen": [], "zeilen_stimmig": True,
                "liste_obergrenze": 50, "liste_gekuerzt": False,
                "gleichungen": [{"name": "x", "formel": "1 = 1", "ok": True}],
                "abgleich": {"stimmig": True, "geprueft": 4},
            }})
        self.assertIn('id="pruef-snapshot-basis"', view)
        self.assertIn("Snapshot-Basis: 3 Läufe aus 3 gelesenen Zeilen", view)
        self.assertIn("2026-12-04 10:00:00 bis 2026-12-04 12:00:00", view)
        self.assertIn("3 Felder im Rezept", view)
        self.assertIn("3 = 3 ✓", view)
        self.assertNotIn("undefined", view)

    def test_the_cut_claim_list_names_count_and_place(self):
        """Zyklus 47: die Karte nennt die Zahl der gezeigten und der fehlenden Läufe."""
        view = self._run({
            "paare": self.PAARE, "pruefung": None, "abdeckung": None,
            "report": None, "behauptung": {
                "laeufe": [{"id": "f74bee3e", "erstellt": "2026-12-01T21:04:58",
                            "status": "done", "behauptet": True, "pruefungen": 3,
                            "erlaubt": 0, "verweigert": 3, "urteil": "fraglich",
                            "regel": "R2", "satz": "x"}],
                "belegt": 0, "fraglich": 1, "nicht_belegbar": 0, "unbekannt": 0,
                "mit_behauptung": 1, "ohne_behauptung": 0, "laeufe": 81,
                "widerspruch_anzahl": 0, "widerspruch": [],
                "liste": [{"id": "f74bee3e", "erstellt": "2026-12-01T21:04:58",
                           "status": "done", "behauptet": True, "pruefungen": 3,
                           "erlaubt": 0, "verweigert": 3, "urteil": "fraglich",
                           "regel": "R2", "satz": "x"}],
                "liste_obergrenze": 50, "liste_gekuerzt": True,
                "liste_gezeigt": 50, "liste_nicht_gezeigt": 31,
                "liste_stimmig": True,
                "liste_pruefungen": [{"name": "gezeigt + nicht gezeigte = laeufe",
                                      "formel": "50 + 31 = 81", "ok": True}],
                "liste_regel": "Die Liste `liste` ist begrenzt; die übrigen Zeilen stehen "
                               "seitenweise im Bericht",
                "abgleich": {"stimmig": True, "geprueft": 1, "gleichungen": [
                    {"name": "x", "formel": "1 = 1", "ok": True}]},
                "gelesen": 1151, "db_zeilen": 1151, "cap": 50000, "gekuerzt": False,
                "bestand_von": "2026-11-30 04:22:24",
                "bestand_bis": "2026-12-04 09:53:38",
                "gemessen_um": "2026-12-04 10:02:14"},
        })
        self.assertIn("id=\"pruef-behauptung-liste\"", view)
        self.assertIn("Liste: 50 von 81 Läufen gezeigt, 31 fehlen hier", view)
        self.assertIn("seitenweise im Bericht", view)
        self.assertIn("nachgerechnet", view)
        self.assertNotIn("undefined", view)

    def test_the_claim_card_names_the_same_bestand_as_the_report(self):
        """Zyklus 39: die Behauptungs-Karte nennt die Snapshot-Id, die der Bericht nennt."""
        view = self._run({
            "paare": self.PAARE, "pruefung": None, "abdeckung": None,
            "behauptung": {
                "ok": True, "regeln_sind_setzung": True,
                "quelle": "task_results + audit.jsonl (ganzer Bestand: 3 von 3 Zeilen)",
                "laeufe": 3, "mit_behauptung": 1, "belegt": 0, "fraglich": 1,
                "nicht_belegbar": 0, "ohne_behauptung": 2,
                "quote_belegt": 0.0, "quote_nenner": "Läufe mit Behauptung — nicht alle Läufe",
                "widerspruch_anzahl": 0,
                "widerspruch_bedeutung": "Ergebniszeile in task_results vorhanden",
                "behauptung_quellen": {"audit": 0, "task_results": 1},
                "liste": [], "liste_obergrenze": 50, "liste_gekuerzt": False,
                "abgleich": {"stimmig": True, "geprueft": 4, "gleichungen": []},
                "gelesen": 3, "db_zeilen": 3, "cap": 50000, "gekuerzt": False,
                "hinweis": None, "smoke": 0, "echt": 3, "smoke_gruende": {},
                "snapshot": {"id": "e" * 64, "regel": "snapshot.id = SHA-256 …",
                             "etag": 'W/"' + "e" * 64 + '"',
                             "rezept": {"felder": ["id"]},
                             "bedeutung": "Derselbe Bestand, derselbe Name wie im Bericht"},
                "bestand_von": "2026-12-01 10:00:00",
                "bestand_bis": "2026-12-01 12:00:00",
                "gemessen_um": "2026-12-04 08:40:00"},
        })
        self.assertIn("pruef-behauptung-snapshot", view)
        self.assertIn("eeeeeeeeeeee…", view)
        self.assertIn("derselbe Name wie im Bericht", view)
        self.assertIn("W/&quot;", view)
        self.assertNotIn("undefined", view)

    def test_the_claim_card_reconciles_rows_and_runs(self):
        """Zyklus 38: auch die Behauptungs-Karte nennt die Zeilen ohne Lauf."""
        view = self._run({
            "paare": self.PAARE, "pruefung": None, "abdeckung": None,
            "behauptung": {
                "ok": True, "regeln_sind_setzung": True,
                "quelle": "task_results + audit.jsonl (ganzer Bestand: 1118 von 1118 "
                          "Zeilen; 48 echte Läufe + 1070 Smoke-Zeilen, kein "
                          "200-Zeilen-Fenster)",
                "laeufe": 48, "mit_behauptung": 27, "belegt": 0, "fraglich": 27,
                "nicht_belegbar": 0, "ohne_behauptung": 21,
                "quote_belegt": 0.0, "quote_nenner": "Läufe mit Behauptung — nicht alle Läufe",
                "widerspruch_anzahl": 27,
                "widerspruch_bedeutung": "Ergebniszeile in task_results vorhanden",
                "behauptung_quellen": {"audit": 0, "task_results": 27},
                "liste": [], "liste_obergrenze": 50, "liste_gekuerzt": False,
                "abgleich": {"stimmig": True, "geprueft": 4, "gleichungen": [
                    {"name": "Läufe + Smoke-Zeilen = gelesene Zeilen",
                     "formel": "1118 = 1118", "ok": True}]},
                "gelesen": 1118, "db_zeilen": 1118, "cap": 50000, "gekuerzt": False,
                "hinweis": None,
                "smoke": 1070, "echt": 48,
                "smoke_gruende": {"provider:benchmark-provider": 949,
                                  "testbeschreibung": 83},
                "smoke_regel": "provider enthält stub/mock/benchmark/fake/dummy",
                "bestand_von": "2026-11-30 04:22:24",
                "bestand_bis": "2026-12-04 07:40:00",
                "gemessen_um": "2026-12-04 08:10:00"},
        })
        self.assertIn("pruef-behauptung-smoke", view)
        self.assertIn("1118 Zeilen gelesen = 48 echte L\u00e4ufe + 1070 Smoke-Zeilen", view)
        self.assertIn("provider:benchmark-provider: 949", view)
        self.assertIn("4 Gleichungen", view)
        self.assertNotIn("undefined", view)

    def test_a_claim_check_error_is_spoken_out(self):
        view = self._run({"paare": self.PAARE, "pruefung": None, "abdeckung": None,
                          "behauptung": {"ok": False,
                                         "fehler": "Liste muss zwischen 1 und 500 "
                                                   "Einträgen liegen: 0"}})
        self.assertIn("Behauptung nicht prüfbar", view)
        self.assertIn("zwischen 1 und 500", view)
        self.assertNotIn("undefined", view)

    def test_the_report_card_offers_the_next_page_with_the_cursor(self):
        """Zyklus 31: die Karte nennt die Position und blättert über den Cursor."""
        view = self._run({
            "paare": self.PAARE, "pruefung": None, "abdeckung": None,
            "report": {
                "schema": "isaac-evidence-report/1", "version": 1, "ok": True,
                "schema_regel": "Leser prüfen `schema`/`version` zuerst",
                "generiert_um": "2026-12-04 10:02:00",
                "quelle": "task_results + audit.jsonl (ganzer Bestand: 3 von 3 Zeilen)",
                "bestand": {"laeufe": 5, "gelesen": 5, "db_zeilen": 5, "cap": 50000,
                            "gekuerzt": False, "hinweis": None,
                            "bestand_von": "2026-12-01 10:00:00",
                            "bestand_bis": "2026-12-01 14:00:00"},
                "urteile": {"unbekannt": 0, "fraglich": 5, "nicht_belegbar": 0,
                            "belegt": 0, "ohne_behauptung": 0},
                "mit_behauptung": 5, "mit_regel": 5, "ohne_regel": 0,
                "quote_belegt": 0.0, "quote_nenner": "Läufe mit Behauptung — nicht alle Läufe",
                "widerspruch_anzahl": 0,
                "widerspruch_bedeutung": "Ergebniszeile in task_results, aber kein "
                                         "abschließender Status in audit.jsonl",
                "unknown": {"anzahl": 0, "bedeutung": "Behauptung ohne deckende Regel",
                            "laeufe": [], "liste_obergrenze": 50, "liste_gekuerzt": False},
                "seite": {"cursor_ist_position": True, "position": 0, "von": 5,
                          "zeilen": 3, "naechster_cursor": "eyJ2IjoxfQ",
                          "hat_mehr": True,
                          "cursor_regel": "Cursor = Position (Rang, Zeit, Id der letzten Zeile)",
                          "stimmig": True},
                "zeilen": [], "liste_obergrenze": 3, "liste_gekuerzt": True,
                "gleichungen": [
                    {"name": "belegt + fraglich + nicht_belegbar = mit Behauptung",
                     "formel": "5 = 5", "ok": True}],
                "abgleich": {"stimmig": True, "geprueft": 3},
            }})
        self.assertIn("pruef-report-seite", view)
        self.assertIn("Seite ab Position 0 von 5", view)
        self.assertIn("weitere Seiten vorhanden", view)
        self.assertIn("Cursor ist eine Position, kein Zeilenindex", view)
        self.assertIn("Seitenprüfung ✓", view)
        self.assertIn("pruef-report-weiter", view)
        self.assertIn("Nächste Seite", view)
        self.assertIn("Liste auf 3 Läufe begrenzt", view)
        self.assertNotIn("undefined", view)

    def test_the_report_card_has_no_next_page_button_on_the_last_page(self):
        view = self._run({
            "paare": self.PAARE, "pruefung": None, "abdeckung": None,
            "report": {
                "schema": "isaac-evidence-report/1", "version": 1, "ok": True,
                "schema_regel": "Leser prüfen `schema`/`version` zuerst",
                "generiert_um": "2026-12-04 10:03:00",
                "quelle": "task_results + audit.jsonl (ganzer Bestand: 1 von 1 Zeilen)",
                "bestand": {"laeufe": 1, "gelesen": 1, "db_zeilen": 1, "cap": 50000,
                            "gekuerzt": False, "hinweis": None,
                            "bestand_von": "2026-12-01 10:00:00",
                            "bestand_bis": "2026-12-01 10:00:00"},
                "urteile": {"unbekannt": 0, "fraglich": 1, "nicht_belegbar": 0,
                            "belegt": 0, "ohne_behauptung": 0},
                "mit_behauptung": 1, "mit_regel": 1, "ohne_regel": 0,
                "quote_belegt": 0.0, "quote_nenner": "Läufe mit Behauptung — nicht alle Läufe",
                "widerspruch_anzahl": 0,
                "widerspruch_bedeutung": "Ergebniszeile in task_results, aber kein "
                                         "abschließender Status in audit.jsonl",
                "unknown": {"anzahl": 0, "bedeutung": "Behauptung ohne deckende Regel",
                            "laeufe": [], "liste_obergrenze": 50, "liste_gekuerzt": False},
                "seite": {"cursor_ist_position": True, "position": 0, "von": 1,
                          "zeilen": 1, "naechster_cursor": None, "hat_mehr": False,
                          "cursor_regel": "Cursor = Position", "stimmig": True},
                "zeilen": [], "liste_obergrenze": 50, "liste_gekuerzt": False,
                "gleichungen": [
                    {"name": "belegt + fraglich + nicht_belegbar = mit Behauptung",
                     "formel": "1 = 1", "ok": True}],
                "abgleich": {"stimmig": True, "geprueft": 3},
            }})
        self.assertIn("letzte Seite", view)
        self.assertNotIn("pruef-report-weiter", view)
        self.assertNotIn("undefined", view)

    def test_the_report_card_shows_the_repeatable_tag(self):
        """Zyklus 33: die Karte nennt den Tag — und behauptet keinen 304, den sie nicht sah."""
        basis = {
            "schema": "isaac-evidence-report/1", "version": 1, "ok": True,
            "schema_regel": "Leser prüfen `schema`/`version` zuerst",
            "generiert_um": "2026-12-04 12:05:00",
            "quelle": "task_results + audit.jsonl (ganzer Bestand: 2 von 2 Zeilen)",
            "bestand": {"laeufe": 2, "gelesen": 2, "db_zeilen": 2, "cap": 50000,
                        "gekuerzt": False, "hinweis": None,
                        "bestand_von": "2026-12-01 10:00:00",
                        "bestand_bis": "2026-12-01 12:00:00"},
            "urteile": {"unbekannt": 0, "fraglich": 2, "nicht_belegbar": 0,
                        "belegt": 0, "ohne_behauptung": 0},
            "mit_behauptung": 2, "mit_regel": 2, "ohne_regel": 0,
            "quote_belegt": 0.0, "quote_nenner": "Läufe mit Behauptung",
            "widerspruch_anzahl": 0, "widerspruch_bedeutung": "kein Abschlussstatus",
            "unknown": {"anzahl": 0, "bedeutung": "Behauptung ohne Regel",
                        "laeufe": [], "liste_obergrenze": 50, "liste_gekuerzt": False},
            "zeilen": [], "liste_obergrenze": 2, "liste_gekuerzt": False,
            "gleichungen": [{"name": "belegt + fraglich + nicht_belegbar = mit Behauptung",
                             "formel": "2 = 2", "ok": True}],
            "abgleich": {"stimmig": True, "geprueft": 3},
        }
        mit_tag = dict(basis)
        mit_tag["snapshot"] = {"id": "c" * 64, "bei_cursor": None, "gleich": None,
                               "regel": "snapshot.id = SHA-256 …",
                               "bedeutung": "Der Bestand … benannt, nicht eingefroren",
                               "etag": 'W/"' + "c" * 64 + '"', "etag_id": "c" * 16, "etag_bestand": 'W/"' + "c" * 64 + '"',
                               "wiederholung": "Ein 304 belegt nur, dass der Tag beim Lesen passte"}
        view = self._run({"paare": self.PAARE, "pruefung": None, "abdeckung": None,
                          "report": mit_tag})
        self.assertIn("pruef-report-wiederholung", view)
        self.assertIn("cccccccccccc", view)
        self.assertIn("304", view)
        self.assertIn("der Tag gilt für die ausgelieferte Darstellung", view)
        self.assertIn("nicht für den ganzen Bestand", view)
        self.assertNotIn("undefined", view)

        ohne = dict(basis)
        ohne["snapshot"] = {"id": "d" * 64, "bei_cursor": None, "gleich": None,
                            "regel": "snapshot.id = SHA-256 …",
                            "bedeutung": "Der Bestand … benannt, nicht eingefroren"}
        view = self._run({"paare": self.PAARE, "pruefung": None, "abdeckung": None,
                          "report": ohne})
        self.assertNotIn("pruef-report-wiederholung", view)
        self.assertNotIn("undefined", view)

    def test_the_report_card_names_a_truncated_contradiction_list(self):
        """Zyklus 34: die Karte sagt „20 von 25" und „gekürzt" — oder „vollständig"."""
        basis = {
            "schema": "isaac-evidence-report/1", "version": 1, "ok": True,
            "schema_regel": "Leser prüfen `schema`/`version` zuerst",
            "generiert_um": "2026-12-04 13:10:00",
            "quelle": "task_results + audit.jsonl (ganzer Bestand: 25 von 25 Zeilen)",
            "bestand": {"laeufe": 25, "gelesen": 25, "db_zeilen": 25, "cap": 50000,
                        "gekuerzt": False, "hinweis": None,
                        "bestand_von": "2026-12-01 10:00:00",
                        "bestand_bis": "2026-12-01 12:00:00"},
            "urteile": {"unbekannt": 0, "fraglich": 25, "nicht_belegbar": 0,
                        "belegt": 0, "ohne_behauptung": 0},
            "mit_behauptung": 25, "mit_regel": 25, "ohne_regel": 0,
            "quote_belegt": 0.0, "quote_nenner": "Läufe mit Behauptung",
            "widerspruch_anzahl": 25, "widerspruch": [],
            "widerspruch_gezeigt": 20, "widerspruch_obergrenze": 20,
            "widerspruch_in_liste": 20, "widerspruch_in_seite": 15,
            "widerspruch_nicht_geliefert": 5,
            "widerspruch_gekuerzt": True, "widerspruch_liste_stimmig": True,
            "widerspruch_bedeutung": "kein Abschlussstatus",
            "unknown": {"anzahl": 0, "bedeutung": "Behauptung ohne Regel",
                        "laeufe": [], "liste_obergrenze": 50, "liste_gekuerzt": False},
            "zeilen": [], "liste_obergrenze": 25, "liste_gekuerzt": False,
            "gleichungen": [{"name": "belegt + fraglich + nicht_belegbar = mit Behauptung",
                             "formel": "25 = 25", "ok": True}],
            "abgleich": {"stimmig": True, "geprueft": 3},
        }
        view = self._run({"paare": self.PAARE, "pruefung": None, "abdeckung": None,
                          "report": basis})
        self.assertIn("pruef-report-widerspruch", view)
        self.assertIn("In dieser Antwort: 20 von 25", view)
        self.assertIn("20 in der Liste, 15 in den Seitenzeilen", view)
        self.assertIn("gekürzt", view)
        self.assertIn("5 stehen weder in der Liste noch in dieser Seite", view)
        self.assertIn("?nur=widerspruch", view)
        self.assertIn("Listenprüfung ✓", view)
        self.assertNotIn("undefined", view)

        voll = dict(basis)
        voll["widerspruch_anzahl"] = 20
        voll["widerspruch_gezeigt"] = 20
        voll["widerspruch_in_liste"] = 20
        voll["widerspruch_in_seite"] = 20
        voll["widerspruch_nicht_geliefert"] = 0
        voll["widerspruch_gekuerzt"] = False
        view = self._run({"paare": self.PAARE, "pruefung": None, "abdeckung": None,
                          "report": voll})
        self.assertIn("In dieser Antwort: 20 von 20", view)
        self.assertIn("— vollständig", view)
        self.assertNotIn("gekürzt</strong>", view, "genau an der Grenze: keine Kürzung behaupten")
        self.assertNotIn("widerspruch: true", view)
        self.assertNotIn("undefined", view)

    def test_the_report_card_names_the_snapshot_and_a_changed_bestand(self):
        """Zyklus 32: die Karte sagt, welcher Bestand gerechnet wurde — und ob er sich änderte."""
        basis = {
            "schema": "isaac-evidence-report/1", "version": 1, "ok": True,
            "schema_regel": "Leser prüfen `schema`/`version` zuerst",
            "generiert_um": "2026-12-04 11:02:00",
            "quelle": "task_results + audit.jsonl (ganzer Bestand: 3 von 3 Zeilen)",
            "bestand": {"laeufe": 3, "gelesen": 3, "db_zeilen": 3, "cap": 50000,
                        "gekuerzt": False, "hinweis": None,
                        "bestand_von": "2026-12-01 10:00:00",
                        "bestand_bis": "2026-12-01 12:00:00"},
            "urteile": {"unbekannt": 0, "fraglich": 3, "nicht_belegbar": 0,
                        "belegt": 0, "ohne_behauptung": 0},
            "mit_behauptung": 3, "mit_regel": 3, "ohne_regel": 0,
            "quote_belegt": 0.0, "quote_nenner": "Läufe mit Behauptung — nicht alle Läufe",
            "widerspruch_anzahl": 0,
            "widerspruch_bedeutung": "Ergebniszeile in task_results, aber kein "
                                     "abschließender Status in audit.jsonl",
            "unknown": {"anzahl": 0, "bedeutung": "Behauptung ohne deckende Regel",
                        "laeufe": [], "liste_obergrenze": 50, "liste_gekuerzt": False},
            "zeilen": [], "liste_obergrenze": 3, "liste_gekuerzt": False,
            "gleichungen": [{"name": "belegt + fraglich + nicht_belegbar = mit Behauptung",
                             "formel": "3 = 3", "ok": True}],
            "abgleich": {"stimmig": True, "geprueft": 3},
        }
        erster = dict(basis)
        erster["snapshot"] = {"id": "a" * 64, "bei_cursor": None, "gleich": None,
                             "regel": "snapshot.id = SHA-256 …",
                             "bedeutung": "Der Bestand … benannt, nicht eingefroren",
                             "rezept": {"felder": ["id", "erstellt", "status"],
                                        "feld_trenner": "|",
                                        "status_regel": "status = letzter gespeicherter Status"}}
        erster["seite"] = {"cursor_ist_position": True, "position": 0, "von": 3,
                          "zeilen": 3, "naechster_cursor": None, "hat_mehr": False,
                          "cursor_regel": "Cursor = Position", "stimmig": True}
        view = self._run({"paare": self.PAARE, "pruefung": None, "abdeckung": None,
                          "report": erster})
        self.assertIn("pruef-report-snapshot", view)
        self.assertIn("aaaaaaaaaaaa…", view)
        self.assertIn("erster Abruf, kein Vergleich", view)
        self.assertIn("benannt, nicht eingefroren", view)
        self.assertIn("Rezept: id|erstellt|status", view)
        self.assertIn("letzter gespeicherter Status", view)
        self.assertNotIn("undefined", view)

        geaendert = dict(erster)
        geaendert["snapshot"] = {"id": "b" * 64, "bei_cursor": "a" * 64,
                                 "gleich": False, "regel": "snapshot.id = SHA-256 …",
                                 "bedeutung": "Der Bestand … benannt, nicht eingefroren"}
        view = self._run({"paare": self.PAARE, "pruefung": None, "abdeckung": None,
                          "report": geaendert})
        self.assertIn("geändert seit der letzten Seite", view)
        self.assertIn("die Zahlen dieser Seite gelten für den Bestand von jetzt", view)
        self.assertNotIn("undefined", view)

    def test_the_report_card_reconciles_rows_and_runs(self):
        """Zyklus 37: die Karte nennt die Zeilen, die kein Lauf sind — mit Grund und Regel."""
        report = {
            "schema": "isaac-evidence-report/1", "version": 1, "ok": True,
            "schema_regel": "Leser prüfen `schema`/`version` zuerst",
            "generiert_um": "2026-12-04 13:20:00",
            "quelle": "task_results + audit.jsonl (ganzer Bestand: 1118 von 1118 Zeilen; "
                      "48 echte Läufe + 1070 Smoke-Zeilen, kein 200-Zeilen-Fenster)",
            "bestand": {"laeufe": 48, "gelesen": 1118, "db_zeilen": 1118, "cap": 50000,
                        "gekuerzt": False, "hinweis": None, "smoke": 1070, "echt": 48,
                        "smoke_gruende": {"provider:benchmark-provider": 949,
                                          "provider:mock-provider": 38,
                                          "testbeschreibung": 83},
                        "smoke_regel": "provider enthält stub/mock/benchmark/fake/dummy · "
                                       "id beginnt mit cp_ · Testbeschreibung",
                        "smoke_bedeutung": "Gelesene Zeilen, die kein echter Lauf sind",
                        "bestand_von": "2026-11-30 04:22:24",
                        "bestand_bis": "2026-12-04 07:40:00"},
            "urteile": {"unbekannt": 0, "fraglich": 27, "nicht_belegbar": 0,
                        "belegt": 0, "ohne_behauptung": 21},
            "mit_behauptung": 27, "mit_regel": 27, "ohne_regel": 0,
            "quote_belegt": 0.0, "quote_nenner": "Läufe mit Behauptung — nicht alle Läufe",
            "widerspruch_anzahl": 27,
            "widerspruch_bedeutung": "Ergebniszeile in task_results, aber kein "
                                     "abschließender Status in audit.jsonl",
            "unknown": {"anzahl": 0, "bedeutung": "Behauptung ohne deckende Regel",
                        "laeufe": [], "liste_obergrenze": 50, "liste_gekuerzt": False},
            "zeilen": [], "liste_obergrenze": 50, "liste_gekuerzt": False,
            "gleichungen": [{"name": "Läufe + Smoke-Zeilen = gelesene Zeilen",
                             "formel": "1118 = 1118", "ok": True}],
            "abgleich": {"stimmig": True, "geprueft": 4},
            "snapshot": {"id": "d" * 64, "bei_cursor": None, "gleich": None,
                         "regel": "snapshot.id = SHA-256 …", "bedeutung": "Der Bestand …"},
        }
        view = self._run({"paare": self.PAARE, "pruefung": None, "abdeckung": None,
                          "report": report})
        self.assertIn("pruef-report-smoke", view)
        self.assertIn("1118 Zeilen gelesen = 48 echte Läufe + 1070 Smoke-Zeilen", view)
        self.assertIn("provider:benchmark-provider: 949", view)
        self.assertIn("provider:mock-provider: 38", view)
        self.assertIn("testbeschreibung: 83", view)
        self.assertIn("Regel: provider enthält stub/mock/benchmark/fake/dummy", view)
        self.assertNotIn("undefined", view)

    def test_the_report_card_names_the_focused_run(self):
        """Zyklus 36: die Karte zeigt den nachgeschlagenen Lauf und bietet die Suche an."""
        report = {
            "schema": "isaac-evidence-report/1", "version": 1, "ok": True,
            "schema_regel": "Leser prüfen `schema`/`version` zuerst",
            "generiert_um": "2026-12-04 12:10:00",
            "quelle": "task_results + audit.jsonl (ganzer Bestand: 3 von 3 Zeilen)",
            "bestand": {"laeufe": 3, "gelesen": 3, "db_zeilen": 3, "cap": 50000,
                        "gekuerzt": False, "hinweis": None,
                        "bestand_von": "2026-12-01 10:00:00",
                        "bestand_bis": "2026-12-01 12:00:00"},
            "urteile": {"unbekannt": 0, "fraglich": 3, "nicht_belegbar": 0,
                        "belegt": 0, "ohne_behauptung": 0},
            "mit_behauptung": 3, "mit_regel": 3, "ohne_regel": 0,
            "quote_belegt": 0.0, "quote_nenner": "Läufe mit Behauptung — nicht alle Läufe",
            "widerspruch_anzahl": 0,
            "widerspruch_bedeutung": "Ergebniszeile in task_results, aber kein "
                                     "abschließender Status in audit.jsonl",
            "unknown": {"anzahl": 0, "bedeutung": "Behauptung ohne deckende Regel",
                        "laeufe": [], "liste_obergrenze": 50, "liste_gekuerzt": False},
            "zeilen": [], "liste_obergrenze": 3, "liste_gekuerzt": False,
            "gleichungen": [{"name": "belegt + fraglich + nicht_belegbar = mit Behauptung",
                             "formel": "3 = 3", "ok": True}],
            "abgleich": {"stimmig": True, "geprueft": 3},
            "snapshot": {"id": "c" * 64, "bei_cursor": None, "gleich": None,
                         "regel": "snapshot.id = SHA-256 …", "etag": 'W/"' + "c" * 64 + '"', "etag_id": "c" * 16, "etag_bestand": 'W/"' + "c" * 64 + '"',
                         "bedeutung": "Der Bestand … benannt, nicht eingefroren"},
            "seite": {"cursor_ist_position": True, "position": 1, "von": 3,
                      "zeilen": 1, "naechster_cursor": None, "hat_mehr": False,
                      "cursor_regel": "Cursor = Position", "fokus": True,
                      "fokus_regel": "`run=<id>` wählt genau einen Lauf", "stimmig": True},
            "fokus": {"id": "7c2624d4-abc", "im_bestand": True, "position": 1,
                      "von": 3, "regel": "`run=<id>` wählt genau einen Lauf",
                      "bedeutung": "Ein Lauf, über seine Id nachgeschlagen"},
        }
        view = self._run({"paare": self.PAARE, "pruefung": None, "abdeckung": None,
                          "report": report})
        self.assertIn("pruef-report-fokus", view)
        self.assertIn("7c2624d4-abc", view)
        self.assertIn("Position 1 von 3", view)
        self.assertIn("genau diese Zeile, Zahlen für den ganzen Bestand", view)
        self.assertIn("Fokusprüfung ✓", view)
        self.assertIn('id="pruef-run-id"', view)
        self.assertIn("ladeReportRun", view)
        self.assertNotIn("undefined", view)

    def test_the_error_card_names_why_the_id_is_not_a_run(self):
        """Zyklus 40: „gibt es nicht" und „ist eine Smoke-Zeile" sind zwei Antworten.

        Die Karte zeigt den Grund neben dem Satz — samt der zwei Tatsachen, die
        den Unterschied ausmachen: Zeile in der Datenbank ja/nein und im
        geurteilten Bestand ja/nein.
        """
        report = {
            "schema": "isaac-evidence-report/1", "ok": False,
            "fehler": "Lauf ist eine Smoke-Zeile, kein echter Lauf: 23393acc "
                      "(Grund: provider:benchmark-provider) — er wird nicht geurteilt",
            "grund": "smoke", "smoke_grund": "provider:benchmark-provider",
            "im_bestand": False, "db_zeile": True,
        }
        view = self._run({"paare": self.PAARE, "pruefung": None,
                          "abdeckung": None, "report": report})
        self.assertIn("pruef-report-grund", view)
        self.assertIn("Grund <code>smoke</code>", view)
        self.assertIn("Zeile in der Datenbank: ja", view)
        self.assertIn("im geurteilten Bestand: nein", view)
        self.assertIn("provider:benchmark-provider", view)
        self.assertIn("zählt nicht als Lauf", view)

        unbekannt = dict(report, fehler="Lauf nicht im Bestand: gibtsnicht",
                         grund="unbekannt", im_bestand=False, db_zeile=False)
        unbekannt.pop("smoke_grund")
        view2 = self._run({"paare": self.PAARE, "pruefung": None,
                           "abdeckung": None, "report": unbekannt})
        self.assertIn("Grund <code>unbekannt</code>", view2)
        self.assertIn("Zeile in der Datenbank: nein", view2)
        self.assertIn("weder als Lauf noch als Smoke-Zeile", view2)
        self.assertNotIn("undefined", view + view2)

    def test_the_error_card_names_an_unknown_parameter(self):
        """Zyklus 41: der Prüfstand nennt den Parameter und die erlaubten."""
        report = {
            "schema": "isaac-evidence-report/1", "ok": False,
            "fehler": "unbekannte Parameter: cap — dieser Endpunkt liest limit, "
                      "cursor, run; ein Parameter, den er nicht liest, wird nicht "
                      "still als „kein Filter“ gedeutet",
            "unbekannt": ["cap"], "erlaubt": ["limit", "cursor", "run"],
        }
        view = self._run({"paare": self.PAARE, "pruefung": None,
                          "abdeckung": None, "report": report})
        self.assertIn("pruef-report-parameter", view)
        self.assertIn("Unbekannter Parameter <code>cap</code>", view)
        self.assertIn("liest limit, cursor, run", view)
        self.assertIn("nicht</strong> still", view)
        self.assertNotIn("undefined", view)

    def test_the_error_card_names_a_parameter_given_twice(self):
        """Zyklus 42: der Prüfstand nennt den doppelten Parameter."""
        report = {
            "schema": "isaac-evidence-report/1", "ok": False,
            "fehler": "Parameter mehrfach angegeben: limit — dieser Endpunkt liest "
                      "jeden Parameter höchstens einmal (limit, cursor, run); welche "
                      "Angabe gelten soll, entscheidet nicht die Reihenfolge im Query-String",
            "doppelt": ["limit"], "erlaubt": ["limit", "cursor", "run"],
        }
        view = self._run({"paare": self.PAARE, "pruefung": None,
                          "abdeckung": None, "report": report})
        self.assertIn("pruef-report-doppelt", view)
        self.assertIn("Parameter mehrfach angegeben: <code>limit</code>", view)
        self.assertIn("höchstens einmal gelesen", view)
        self.assertIn("nicht</strong> die Reihenfolge", view)
        self.assertNotIn("undefined", view)

    def test_the_error_card_names_the_missing_format(self):
        """Zyklus 43: der Prüfstand nennt das verlangte und das angebotene Format."""
        report = {
            "schema": "isaac-evidence-report/1", "ok": False,
            "fehler": "kein passendes Format für Accept: application/xml — dieser "
                      "Endpunkt liefert application/json; ein anderes Format wird "
                      "nicht still geliefert",
            "accept": "application/xml", "angeboten": ["application/json"],
        }
        view = self._run({"paare": self.PAARE, "pruefung": None,
                          "abdeckung": None, "report": report})
        self.assertIn("pruef-report-accept", view)
        self.assertIn("Accept: application/xml", view)
        self.assertIn("liefert application/json", view)
        self.assertIn("nicht</strong> still", view)
        self.assertIn("406 statt JSON", view)
        self.assertNotIn("undefined", view)

    def test_the_report_card_states_the_time_with_its_offset(self):
        """Zyklus 44: „2026-12-04 08:47:33“ nennt keine Zone — die Karte nennt sie."""
        report = {
            "schema": "isaac-evidence-report/1", "version": 1, "ok": True,
            "generiert_um": "2026-12-04 08:47:33",
            "generiert_um_iso": "2026-12-04T08:47:33+00:00",
            "zeitzone": "UTC", "utc_offset": "+0000",
            "quelle": "task_results + audit.jsonl (ganzer Bestand: 5 von 5 Zeilen)",
            "bestand": {"laeufe": 5, "gelesen": 5, "db_zeilen": 5, "cap": 50000,
                        "gekuerzt": False, "hinweis": None},
        }
        view = self._run({"paare": self.PAARE, "pruefung": None,
                          "abdeckung": None, "report": report})
        self.assertIn("pruef-report-zeit", view)
        self.assertIn("2026-12-04T08:47:33+00:00", view)
        self.assertIn("Zone UTC", view)
        self.assertIn("Offset +0000", view)
        self.assertIn("nennt keine Zone", view)
        self.assertNotIn("undefined", view)

    def test_the_claimment_card_states_the_time_with_its_offset(self):
        """Zyklus 44: auch die Behauptungs-Karte nennt den Zeitbezug."""
        view = self._run({"paare": self.PAARE, "pruefung": None, "abdeckung": None,
                          "behauptung": {
                              "schema": "isaac-evidence-behauptung/1", "version": 1,
                              "ok": True, "cap": 50000, "limit": 20,
                              "laeufe": 2, "mit_behauptung": 2, "belegt": 0,
                              "fraglich": 1, "nicht_belegbar": 1, "ohne_behauptung": 0,
                              "offen": 0, "gelesen": 2, "db_zeilen": 2, "gekuerzt": False,
                              "hinweis": None, "echt": 2, "smoke": 0,
                              "behauptung_quellen": {"audit": 0, "task_results": 2},
                              "bestand_von": "2026-12-01 10:00:00",
                              "bestand_bis": "2026-12-01 12:00:00",
                              "gemessen_um": "2026-12-04 08:47:33",
                              "gemessen_um_iso": "2026-12-04T08:47:33+02:00",
                              "zeitzone": "CET", "utc_offset": "+0200",
                              "liste": [], "liste_obergrenze": 20,
                              "liste_gekuerzt": False, "abgleich": None}})
        self.assertIn("pruef-behauptung-zeit", view)
        self.assertIn("2026-12-04T08:47:33+02:00", view)
        self.assertIn("Zone CET", view)
        self.assertIn("Offset +0200", view)
        self.assertNotIn("undefined", view)

    def test_the_report_card_names_the_filter_and_its_scope(self):
        """Zyklus 45: die Karte sagt, dass nur die Liste gefiltert ist."""
        report = {
            "schema": "isaac-evidence-report/1", "version": 1, "ok": True,
            "generiert_um": "2026-12-04 09:12:00",
            "quelle": "task_results + audit.jsonl (ganzer Bestand: 3 von 3 Zeilen)",
            "bestand": {"laeufe": 3, "gelesen": 3, "db_zeilen": 3, "cap": 50000,
                        "gekuerzt": False, "hinweis": None},
            "filter": {"nur": "widerspruch", "erlaubt": ["widerspruch"], "anzahl": 2,
                       "von": 3, "regel": "`nur` filtert ausschließlich die Liste der Zeilen",
                       "bedeutung": "Zahlen gelten für den ganzen Bestand"},
        }
        view = self._run({"paare": self.PAARE, "pruefung": None,
                          "abdeckung": None, "report": report})
        self.assertIn("pruef-report-filter", view)
        self.assertIn("nur=widerspruch", view)
        self.assertIn("2 von 3", view)
        self.assertIn("gelten für den ganzen Bestand", view)
        self.assertNotIn("undefined", view)

    def test_the_report_card_shows_schema_and_unknown_queue(self):
        view = self._run({
            "paare": self.PAARE, "pruefung": None, "abdeckung": None,
            "report": {
                "schema": "isaac-evidence-report/1", "version": 1, "ok": True,
                "schema_regel": "Leser prüfen `schema`/`version` zuerst",
                "generiert_um": "2026-12-04 09:12:00",
                "quelle": "task_results + audit.jsonl (ganzer Bestand: 3 von 3 Zeilen)",
                "bestand": {"laeufe": 3, "gelesen": 3, "db_zeilen": 3, "cap": 50000,
                            "gekuerzt": False, "hinweis": None,
                            "bestand_von": "2026-12-01 10:00:00",
                            "bestand_bis": "2026-12-01 12:00:00"},
                "urteile": {"unbekannt": 1, "fraglich": 1, "nicht_belegbar": 0,
                            "belegt": 1, "ohne_behauptung": 0},
                "mit_behauptung": 2, "mit_regel": 2, "ohne_regel": 1,
                "quote_belegt": 0.5, "quote_nenner": "Läufe mit Behauptung — nicht alle Läufe",
                "widerspruch_anzahl": 0,
                "widerspruch_bedeutung": "Ergebniszeile in task_results, aber kein "
                                         "abschließender Status in audit.jsonl",
                "unknown": {"anzahl": 1,
                            "bedeutung": "Behauptung ohne deckende Regel",
                            "laeufe": [{"id": "fremd-1", "erstellt": "2026-12-01T12:00:00",
                                        "status": "partial",
                                        "behauptung_quelle": "audit: partial (Status ohne Regel)",
                                        "urteil": "unbekannt", "regel": None,
                                        "pruefungen": 1}],
                            "liste_obergrenze": 50, "liste_gekuerzt": False},
                "zeilen": [], "liste_obergrenze": 50, "liste_gekuerzt": False,
                "gleichungen": [
                    {"name": "belegt + fraglich + nicht_belegbar = mit Behauptung",
                     "formel": "2 = 2", "ok": True},
                    {"name": "unknown_anzahl = Zeilen ohne Regel",
                     "formel": "1 = 1", "ok": True},
                    {"name": "belegt + fraglich + nicht_belegbar + unbekannt + ohne "
                             "Behauptung = Läufe", "formel": "3 = 3", "ok": True}],
                "abgleich": {"stimmig": True, "geprueft": 3},
            }})
        self.assertIn("pruef-report", view)
        self.assertIn("isaac-evidence-report/1", view)
        self.assertIn("1 in der unknown-Warteschlange", view)
        self.assertIn("fremd-1", view)
        self.assertIn("partial", view)
        self.assertIn("Gleichungen ✓", view)
        self.assertIn("3 aus den Zahlen des Berichts nachgerechnet", view)
        self.assertIn("Quote 50 %", view)
        self.assertNotIn("undefined", view)

    def test_an_empty_unknown_queue_says_why_it_is_empty(self):
        view = self._run({
            "paare": self.PAARE, "pruefung": None, "abdeckung": None,
            "report": {
                "schema": "isaac-evidence-report/1", "version": 1, "ok": True,
                "schema_regel": "Leser prüfen `schema`/`version` zuerst",
                "generiert_um": "2026-12-04 09:12:00",
                "quelle": "task_results + audit.jsonl (ganzer Bestand: 20 von 1090 Zeilen)",
                "bestand": {"laeufe": 20, "gelesen": 1090, "db_zeilen": 1090,
                            "cap": 50000, "gekuerzt": False, "hinweis": None},
                "urteile": {"unbekannt": 0, "fraglich": 5, "nicht_belegbar": 15,
                            "belegt": 0, "ohne_behauptung": 0},
                "mit_behauptung": 20, "mit_regel": 20, "ohne_regel": 0,
                "quote_belegt": 0.0, "quote_nenner": "Läufe mit Behauptung — nicht alle Läufe",
                "widerspruch_anzahl": 0, "widerspruch_bedeutung": "…",
                "unknown": {"anzahl": 0, "bedeutung": "…", "laeufe": [],
                            "liste_obergrenze": 50, "liste_gekuerzt": False},
                "zeilen": [], "liste_obergrenze": 50, "liste_gekuerzt": False,
                "gleichungen": [{"name": "x", "formel": "20 = 20", "ok": True}],
                "abgleich": {"stimmig": True, "geprueft": 3},
            }})
        self.assertIn("keine unknown-Behauptung", view)
        self.assertIn("nicht, weil sie nicht geprüft würde", view)
        self.assertIn("1090", view)
        self.assertNotIn("undefined", view)

    def test_the_counting_works_is_shown_in_the_card(self):
        base = {"quelle": "manifest.laeufe vs. task_results + audit.jsonl "
                           "(ganzer Bestand: 1090 von 1090 Zeilen, kein 200-Zeilen-Fenster)",
                "md": "beleg-20261203-042131.md", "ok": True, "vollstaendig": True,
                "beleg_laeufe": 5, "bestand_laeufe": 5, "abgedeckt": 5, "fehlt": [],
                "fehlt_anzahl": 0, "nicht_im_bestand": [], "gelesen": 1090,
                "db_zeilen": 1090, "cap": 50000, "gekuerzt": False, "smoke": 1070,
                "echt": 20, "ohne_gate_anzahl": 15, "ohne_gate": [],
                "beleg_bis": "2026-12-03 04:21:31",
                "bestand_von": "2026-11-30 22:41:28", "bestand_bis": "2026-12-04 01:13:59",
                "nach_beleg_anzahl": 0, "nach_beleg": [], "veraltet": False, "alter_s": 7200,
                "gemessen_um": "2026-12-04 06:21:31"}
        import monitor_evidence as me
        gut = dict(base, zaehlwerk=me._zaehlwerk(dict(base, echt=20)))
        view = self._run({"paare": self.PAARE, "pruefung": self.PRUEFUNG, "abdeckung": gut})
        self.assertIn("pruef-zaehlwerk", view)
        self.assertIn("Zählwerk ✓", view)
        self.assertIn("4 Gleichungen aus den angezeigten Zahlen", view)
        self.assertNotIn("Nicht stimmig", view)
        self.assertNotIn("undefined", view)

    def test_a_broken_counting_works_is_spoken_out_in_the_card(self):
        base = {"quelle": "manifest.laeufe vs. task_results + audit.jsonl "
                           "(ganzer Bestand: 1090 von 1090 Zeilen, kein 200-Zeilen-Fenster)",
                "md": "beleg-20261203-042131.md", "ok": True, "vollstaendig": True,
                "beleg_laeufe": 5, "bestand_laeufe": 5, "abgedeckt": 5, "fehlt": [],
                "fehlt_anzahl": 2, "nicht_im_bestand": [], "gelesen": 1090,
                "db_zeilen": 1090, "cap": 50000, "gekuerzt": False, "smoke": 1070,
                "echt": 20, "ohne_gate_anzahl": 15, "ohne_gate": [],
                "beleg_bis": "2026-12-03 04:21:31",
                "bestand_von": "2026-11-30 22:41:28", "bestand_bis": "2026-12-04 01:13:59",
                "nach_beleg_anzahl": 0, "nach_beleg": [], "veraltet": False, "alter_s": 7200,
                "gemessen_um": "2026-12-04 06:21:31"}
        import monitor_evidence as me
        kaputt = dict(base, zaehlwerk=me._zaehlwerk(base))
        view = self._run({"paare": self.PAARE, "pruefung": self.PRUEFUNG, "abdeckung": kaputt})
        self.assertIn("Zählwerk stimmt nicht", view)
        self.assertIn("Nicht stimmig: abgedeckt + fehlt = mit Gate", view)
        self.assertNotIn("Zählwerk ✓", view)
        self.assertNotIn("undefined", view)

    def test_the_window_after_the_leaf_is_shown_in_the_card(self):
        view = self._run({
            "paare": self.PAARE, "pruefung": self.PRUEFUNG,
            "abdeckung": {"quelle": "manifest.laeufe vs. task_results + audit.jsonl "
                                     "(ganzer Bestand: 1090 von 1090 Zeilen, kein 200-Zeilen-Fenster)",
                          "md": "beleg-20261203-042131.md", "ok": True,
                          "vollstaendig": True, "beleg_laeufe": 5,
                          "bestand_laeufe": 5, "abgedeckt": 5, "fehlt": [],
                          "fehlt_anzahl": 0, "nicht_im_bestand": [],
                          "gelesen": 1090, "db_zeilen": 1090, "cap": 50000,
                          "gekuerzt": False, "smoke": 1070, "echt": 20,
                          "ohne_gate_anzahl": 15, "ohne_gate": [],
                          "beleg_bis": "2026-12-03 04:21:31",
                          "bestand_von": "2026-11-30 22:41:28",
                          "bestand_bis": "2026-12-04 01:13:59",
                          "nach_beleg_anzahl": 3, "nach_beleg": [],
                          "veraltet": True, "alter_s": 7200,
                          "gemessen_um": "2026-12-04 06:21:31"},
        })
        self.assertIn("pruef-fenster", view)
        self.assertIn("Beleg endet 2026-12-03 04:21:31", view)
        self.assertIn("vor 2.0 Std", view)
        self.assertIn("2026-11-30 22:41:28", view)
        self.assertIn("3 Lauf/Läufe nach dem Beleg", view)
        self.assertIn("Schnappschuss", view)
        self.assertNotIn("keine Läufe nach dem Beleg", view)
        self.assertNotIn("undefined", view)

    def test_a_leaf_without_newer_runs_is_not_called_stale(self):
        view = self._run({
            "paare": self.PAARE, "pruefung": self.PRUEFUNG,
            "abdeckung": {"quelle": "manifest.laeufe vs. task_results + audit.jsonl "
                                     "(ganzer Bestand: 1090 von 1090 Zeilen, kein 200-Zeilen-Fenster)",
                          "md": "beleg-20261203-042131.md", "ok": True,
                          "vollstaendig": True, "beleg_laeufe": 5,
                          "bestand_laeufe": 5, "abgedeckt": 5, "fehlt": [],
                          "fehlt_anzahl": 0, "nicht_im_bestand": [],
                          "gelesen": 1090, "db_zeilen": 1090, "cap": 50000,
                          "gekuerzt": False, "smoke": 1070, "echt": 5,
                          "ohne_gate_anzahl": 0, "ohne_gate": [],
                          "beleg_bis": "2026-12-03 04:21:31",
                          "bestand_von": "2026-11-30 22:41:28",
                          "bestand_bis": "2026-12-03 04:21:31",
                          "nach_beleg_anzahl": 0, "nach_beleg": [],
                          "veraltet": False, "alter_s": 7200,
                          "gemessen_um": "2026-12-04 06:21:31"},
        })
        self.assertIn("keine Läufe nach dem Beleg", view)
        self.assertNotIn("Schnappschuss", view)
        self.assertNotIn("undefined", view)

    def test_a_blind_spot_is_named_in_the_card(self):
        view = self._run({
            "paare": self.PAARE, "pruefung": self.PRUEFUNG,
            "abdeckung": {"quelle": "manifest.laeufe vs. task_results + audit.jsonl "
                                     "(ganzer Bestand: 1090 von 1090 Zeilen, kein 200-Zeilen-Fenster)",
                          "md": "beleg-20261203-042131.md", "ok": True,
                          "vollstaendig": True, "beleg_laeufe": 5,
                          "bestand_laeufe": 5, "abgedeckt": 5, "fehlt": [],
                          "fehlt_anzahl": 0, "nicht_im_bestand": [],
                          "gelesen": 1090, "db_zeilen": 1090, "cap": 50000,
                          "gekuerzt": False, "smoke": 1070, "echt": 20,
                          "ohne_gate_anzahl": 15,
                          "ohne_gate": [{"id": "run-1", "erstellt": "2026-12-01T10:00:00",
                                         "status": "done", "provider": "groq"}]},
        })
        self.assertIn("15 echte(r) Lauf/Läufe ohne Gate-Event", view)
        self.assertIn("strukturell nicht belegbar", view)
        self.assertIn("diese 15 von 20 echten Läufen", view)
        self.assertNotIn("keine strukturelle Blindstelle", view)
        self.assertNotIn("undefined", view)

    def test_no_blind_spot_is_stated_as_such_in_the_card(self):
        view = self._run({
            "paare": self.PAARE, "pruefung": self.PRUEFUNG,
            "abdeckung": {"quelle": "manifest.laeufe vs. task_results + audit.jsonl "
                                     "(ganzer Bestand: 1090 von 1090 Zeilen, kein 200-Zeilen-Fenster)",
                          "md": "beleg-20261203-042131.md", "ok": True,
                          "vollstaendig": True, "beleg_laeufe": 5,
                          "bestand_laeufe": 5, "abgedeckt": 5, "fehlt": [],
                          "fehlt_anzahl": 0, "nicht_im_bestand": [],
                          "gelesen": 1090, "db_zeilen": 1090, "cap": 50000,
                          "gekuerzt": False, "smoke": 1070, "echt": 5,
                          "ohne_gate_anzahl": 0, "ohne_gate": []},
        })
        self.assertIn("keine strukturelle Blindstelle", view)
        self.assertIn("Alle 5 echten Läufe", view)
        self.assertNotIn("undefined", view)

    def test_a_truncated_bestand_is_marked_in_the_card(self):
        view = self._run({
            "paare": self.PAARE, "pruefung": self.PRUEFUNG,
            "abdeckung": {"quelle": "manifest.laeufe vs. task_results + audit.jsonl "
                                     "(GEKÜRZT: 1000 von 1200 Zeilen, Obergrenze 1000)",
                          "md": "beleg-20261203-042131.md", "ok": True,
                          "vollstaendig": True, "beleg_laeufe": 5,
                          "bestand_laeufe": 5, "abgedeckt": 5, "fehlt": [],
                          "fehlt_anzahl": 0, "nicht_im_bestand": [],
                          "gelesen": 1000, "db_zeilen": 1200, "cap": 1000,
                          "gekuerzt": True, "smoke": 950, "echt": 50},
        })
        self.assertIn("Ausschnitt", view)
        self.assertIn("1000 von 1200 Zeilen", view)
        self.assertIn("Obergrenze 1000", view)
        self.assertIn("nur für diesen Ausschnitt", view)
        self.assertNotIn("nichts abgeschnitten", view)
        self.assertNotIn("undefined", view)

    def test_coverage_error_is_spoken_out(self):
        view = self._run({"paare": self.PAARE, "pruefung": self.PRUEFUNG,
                          "abdeckung": {"ok": False, "fehler": "Manifest fehlt: beleg-x.manifest.json"}})
        self.assertIn("Abdeckung nicht prüfbar", view)
        self.assertIn("Manifest fehlt", view)

    def test_route_and_panel_use_the_same_path(self):
        quelle = (Path(__file__).parent / "monitor_server.py").read_text(encoding="utf-8")
        self.assertIn('"/api/evidence/pruefen"', quelle)
        self.assertIn('"/api/evidence/paare"', quelle)
        self.assertIn('"/api/evidence/abdeckung"', quelle)
        self.assertIn('"/api/evidence/behauptung"', quelle)
        self.assertIn('"/api/evidence/report"', quelle)
        html = _html()
        self.assertIn("/api/evidence/pruefen", html)
        self.assertIn("/api/evidence/paare", html)
        self.assertIn("/api/evidence/abdeckung", html)
        self.assertIn("/api/evidence/behauptung", html)
        self.assertIn("/api/evidence/report", html)


class TestBelegAbdeckung(unittest.TestCase):
    """Zyklus 22: ein Beleg ist ein Ausschnitt — der Bestand sagt, was fehlt.

    Geprüft mit einer echten (kleinen) SQLite-Datenbank und einer echten
    `audit.jsonl` im Temp-Verzeichnis: die Funktion liest wie im Betrieb, nur
    gegen einen Bestand, den der Test kennt.
    """

    def setUp(self):
        from tests_dashboard_render import TestEvidenceManifest
        self.builder = TestEvidenceManifest("test_good_pair_verifies_and_reports_the_same_numbers")
        self.builder.setUp()
        self.addCleanup(self.builder._restore)
        self.me = self.builder.me
        self.tmp = self.builder.tmp
        self.dir = self.tmp / "evidence"
        self.dir.mkdir()
        self.data = self.tmp / "bestand"
        self.data.mkdir()
        self._env = {k: os.environ.get(k) for k in
                     ("ISAAC_EVIDENCE_DIR", "ISAAC_EVIDENCE_BACKUP_DIR", "ISAAC_DATA_DIR")}
        os.environ["ISAAC_EVIDENCE_DIR"] = str(self.dir)
        os.environ["ISAAC_EVIDENCE_BACKUP_DIR"] = str(self.tmp / "backup")
        os.environ["ISAAC_DATA_DIR"] = str(self.data)
        self.addCleanup(self._restore_env)
        markdown, manifest = self.builder._pair()
        self.markdown = markdown
        self.manifest = manifest
        self.ids = [str(r["id"]) for r in manifest["laeufe"]]
        (self.dir / "beleg-20261201-210000.md").write_text(markdown, encoding="utf-8")
        (self.dir / "beleg-20261201-210000.manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False), encoding="utf-8")

    def _restore_env(self):
        for key, value in self._env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def _bestand(self, eintraege: list[tuple[str, str]], ohne_gate=(), erlaubt=(),
                 offen=(), fehlgeschlagen=(), unbekannt=()) -> None:
        """Schreibt task_results + audit.jsonl neu: je Zeile (id, ts) mit Gate-Event.

        `ohne_gate` nennt IDs, die **kein** Gate-Event bekommen — die Blindstelle
        aus Zyklus 23. `erlaubt` nennt IDs, deren Gate-Entscheidung `allowed`
        ist (Zyklus 28); `offen` nennt IDs ohne Abschlussstatus (`running`).
        """
        db = self.data / "isaac.db"
        if db.exists():
            db.unlink()
        con = sqlite3.connect(db)
        try:
            con.execute("CREATE TABLE task_results (id TEXT, ts TEXT, description TEXT, "
                        "result TEXT, score REAL, iterations INTEGER, provider TEXT)")
            con.executemany("INSERT INTO task_results VALUES (?,?,?,?,?,?,?)",
                            [(tid, ts, "Testlauf", "", 1.0, 1, "groq")
                             for tid, ts in eintraege])
            con.commit()
        finally:
            con.close()
        zeilen = []
        for tid, ts in eintraege:
            status = ("partial" if tid in unbekannt else
                      "failed" if tid in fehlgeschlagen else
                      "running" if tid in offen else "done")
            zeilen.append({"typ": "task", "task_id": tid, "status": status, "ts": ts})
            if tid in ohne_gate or tid in offen:
                continue
            zeilen.append({"typ": "capability", "task_id": tid,
                           "allowed": tid in erlaubt,
                           "resource": "tool:x", "policy_source": "implicit-deny",
                           "reason": "test", "ts": ts})
        (self.data / "audit.jsonl").write_text(
            "\n".join(json.dumps(z) for z in zeilen) + "\n", encoding="utf-8")

    def test_a_run_missing_from_the_evidence_is_named(self):
        self._bestand([(self.ids[0], "2026-12-01T10:00:00"),
                       (self.ids[1], "2026-12-01T11:00:00"),
                       ("fehlt999", "2026-12-01T12:00:00")])
        res = self.me.beleg_abdeckung("beleg-20261201-210000.md")
        self.assertFalse(res["vollstaendig"])
        self.assertFalse(res["ok"])
        self.assertEqual(res["fehlt_anzahl"], 1)
        self.assertEqual(res["fehlt"][0]["id"], "fehlt999")
        self.assertEqual(res["fehlt"][0]["pruefungen"], 1)
        self.assertEqual(res["abgedeckt"], 2)
        self.assertEqual(res["bestand_laeufe"], 3)

    def test_a_run_that_left_the_bestand_is_named_too(self):
        self._bestand([(self.ids[0], "2026-12-01T10:00:00")])
        res = self.me.beleg_abdeckung("beleg-20261201-210000.md")
        self.assertIn(self.ids[1], res["nicht_im_bestand"])
        self.assertFalse(res["ok"])
        self.assertTrue(res["vollstaendig"], "es fehlt keiner im Beleg — nur der Beleg ist älter")

    def test_a_complete_evidence_is_reported_as_complete(self):
        self._bestand([(tid, f"2026-12-01T1{i}:00:00") for i, tid in enumerate(self.ids)])
        res = self.me.beleg_abdeckung("beleg-20261201-210000.md")
        self.assertTrue(res["vollstaendig"])
        self.assertTrue(res["ok"])
        self.assertEqual(res["fehlt_anzahl"], 0)
        self.assertEqual(res["abgedeckt"], len(self.ids))
        self.assertEqual(res["bestand_laeufe"], len(self.ids))
        self.assertIn("kein 200-Zeilen-Fenster", res["quelle"])
        # Zyklus 22b: „ganzer Bestand" ist nur wahr, wenn nichts abgeschnitten wurde.
        self.assertFalse(res["gekuerzt"])
        self.assertEqual(res["db_zeilen"], len(self.ids))
        self.assertEqual(res["gelesen"], len(self.ids))
        self.assertIn("ganzer Bestand", res["quelle"])
        self.assertIsNone(res["hinweis"])

    def test_a_truncated_bestand_is_named_instead_of_silently_cut(self):
        self._bestand([(tid, f"2026-12-01T1{i}:00:00") for i, tid in enumerate(self.ids)])
        res = self.me.beleg_abdeckung("beleg-20261201-210000.md", cap=2)
        self.assertTrue(res["gekuerzt"])
        self.assertEqual(res["db_zeilen"], len(self.ids))
        self.assertEqual(res["gelesen"], 2)
        self.assertIn("Obergrenze 2", res["hinweis"])
        self.assertIn("GEKÜRZT", res["quelle"])
        self.assertIn("2 von 3", res["quelle"])

    def test_the_failed_check_comes_first_and_is_named(self):
        """Zyklus 26: schwächste Prüfung zuerst — die Reihenfolge folgt der Schwere."""
        res = self.me.pruefe_beleg("beleg-20261201-210000.md")
        # Die Zahl kommt aus der Prüfung selbst — kein fest verdrahteter Wert.
        self.assertEqual(res["anzahl_geprueft"], len(res["checks"]))
        self.assertGreaterEqual(len(res["checks"]), 10)
        self.assertEqual(res["anzahl_offen"], 0)
        self.assertIsNone(res["schwaechste"])
        self.assertEqual(len(res["rangfolge"]), len(res["checks"]))
        schweren = [c["schwere"] for c in res["rangfolge"]]
        self.assertEqual(schweren, sorted(schweren, reverse=True))
        self.assertEqual({c["check"] for c in res["rangfolge"]},
                         {c["check"] for c in res["checks"]})

    def test_a_broken_check_moves_to_the_top_with_its_severity(self):
        rang, schwaechste = self.me._rangfolge([
            {"check": "schema", "ok": False, "detail": "alt"},
            {"check": "md_sha256", "ok": True, "detail": "gleich"},
            {"check": "signatur", "ok": False, "detail": "fehlt"},
            {"check": "neue_pruefung", "ok": False, "detail": "unbekannt"},
        ])
        self.assertEqual([c["check"] for c in rang], ["signatur", "schema", "neue_pruefung", "md_sha256"])
        self.assertEqual(schwaechste, "signatur")
        self.assertEqual(rang[0]["schwere"], 5)
        self.assertEqual(rang[1]["check"], "schema")
        self.assertEqual(rang[1]["schwere"], 2)
        self.assertEqual(rang[2]["schwere"], 1)
        self.assertEqual(len(rang), 4)

    def test_the_retention_window_counts_the_pairs(self):
        """Zyklus 27: wie alt sind die Belege — mit gelesener Zahl neben der Liste."""
        res = self.me.aufbewahrung()
        self.assertTrue(res["ok"])
        self.assertEqual(res["geprueft"], 1)
        self.assertEqual(res["im_fenster"] + res["ausserhalb"] + res["ohne_datum"], 1)
        self.assertEqual(res["vorgabe"], 30)
        self.assertTrue(res["vorgabe_ist_setzung"])
        self.assertFalse(res["gekuerzt"])
        self.assertIsNone(res["hinweis"])
        self.assertGreaterEqual(res["aeltester_tage"], 1)
        self.assertEqual(res["liste_obergrenze"], 50)

    def test_an_old_leaf_falls_out_of_the_window(self):
        alt = self.dir / "beleg-20250101-000000.md"
        alt.write_text(self.markdown, encoding="utf-8")
        alt.with_suffix(".manifest.json").write_text(
            json.dumps(self.manifest, ensure_ascii=False), encoding="utf-8")
        res = self.me.aufbewahrung()
        self.assertEqual(res["geprueft"], 2)
        self.assertEqual(res["ausserhalb"], 1)
        self.assertEqual(res["im_fenster"], 1)
        raus = [e for e in res["eintraege"] if e["im_fenster"] is False]
        self.assertEqual(len(raus), 1)
        self.assertEqual(raus[0]["md"], "beleg-20250101-000000.md")
        self.assertGreater(raus[0]["alter_tage"], 30)

    def test_a_bad_window_is_refused_instead_of_corrected(self):
        with self.assertRaises(ValueError):
            self.me.aufbewahrung(0)
        with self.assertRaises(ValueError):
            self.me.aufbewahrung(3651)

    def test_a_small_scan_is_named_as_cut(self):
        alt = self.dir / "beleg-20250101-000000.md"
        alt.write_text(self.markdown, encoding="utf-8")
        alt.with_suffix(".manifest.json").write_text(
            json.dumps(self.manifest, ensure_ascii=False), encoding="utf-8")
        res = self.me.aufbewahrung(scan=1)
        self.assertTrue(res["gekuerzt"])
        self.assertEqual(res["geprueft"], 1)
        self.assertIn("Obergrenze 1", res["hinweis"])

    def test_every_done_run_is_judged_against_its_own_evidence(self):
        """Zyklus 28: `done` ist eine Behauptung — jeder Lauf wird an seinem Beleg geprüft."""
        self._bestand([(self.ids[0], "2026-12-01T10:00:00"),
                       (self.ids[1], "2026-12-01T11:00:00"),
                       ("ohne-1", "2026-12-01T12:00:00")],
                      ohne_gate=("ohne-1",), erlaubt=(self.ids[0],))
        res = self.me.behauptung()
        self.assertTrue(res["ok"])
        self.assertEqual(res["laeufe"], 3)
        self.assertEqual(res["mit_behauptung"], 3)
        self.assertEqual(res["belegt"], 1)
        self.assertEqual(res["fraglich"], 1)
        self.assertEqual(res["nicht_belegbar"], 1)
        urteil = {e["id"]: e for e in res["liste"]}
        self.assertEqual(urteil[self.ids[0]]["urteil"], "belegt")
        self.assertEqual(urteil[self.ids[0]]["regel"], "R1")
        self.assertEqual(urteil[self.ids[0]]["erlaubt"], 1)
        self.assertEqual(urteil[self.ids[1]]["urteil"], "fraglich")
        self.assertEqual(urteil[self.ids[1]]["regel"], "R2")
        self.assertEqual(urteil[self.ids[1]]["erlaubt"], 0)
        self.assertEqual(urteil["ohne-1"]["urteil"], "nicht_belegbar")
        self.assertEqual(urteil["ohne-1"]["regel"], "R3")
        self.assertEqual(urteil["ohne-1"]["pruefungen"], 0)
        self.assertEqual(res["quote_belegt"], round(1 / 3, 3))
        self.assertEqual(res["quote_nenner"], "Läufe mit Behauptung — nicht alle Läufe")
        self.assertEqual(res["behauptung_quellen"], {"audit": 3, "task_results": 0})
        self.assertEqual(res["widerspruch_anzahl"], 0)
        self.assertTrue(res["regeln_sind_setzung"])
        self.assertEqual({r["regel"] for r in res["regeln"]},
                         {"R1", "R2", "R3", "R4"})
        self.assertTrue(res["abgleich"]["stimmig"])
        # Das Unbequeme steht oben — ebenfalls eine Setzung, die die Antwort nennt.
        self.assertEqual([e["urteil"] for e in res["liste"]],
                         ["fraglich", "nicht_belegbar", "belegt"])
        self.assertTrue(res["reihenfolge_ist_setzung"])

    def test_a_result_row_without_closed_status_is_a_claim_and_a_contradiction(self):
        """Die Ergebniszeile behauptet einen Abschluss, den der Status nicht bestätigt."""
        self._bestand([(self.ids[0], "2026-12-01T10:00:00")], offen=(self.ids[0],))
        res = self.me.behauptung()
        eintrag = res["liste"][0]
        self.assertTrue(eintrag["behauptet"])
        self.assertEqual(eintrag["urteil"], "nicht_belegbar")
        self.assertTrue(eintrag["widerspruch"])
        self.assertIn("task_results-Zeile", eintrag["behauptung_quelle"])
        self.assertEqual(res["mit_behauptung"], 1)
        self.assertEqual(res["widerspruch_anzahl"], 1)
        self.assertEqual(res["widerspruch"][0]["id"], self.ids[0])
        self.assertEqual(res["behauptung_quellen"], {"audit": 0, "task_results": 1})
        self.assertEqual(res["quote_belegt"], 0.0)

    def test_a_failed_run_makes_no_success_claim(self):
        self._bestand([(self.ids[0], "2026-12-01T10:00:00")],
                      fehlgeschlagen=(self.ids[0],))
        res = self.me.behauptung()
        eintrag = res["liste"][0]
        self.assertFalse(eintrag["behauptet"])
        self.assertEqual(eintrag["urteil"], "ohne_behauptung")
        self.assertEqual(eintrag["regel"], "R4")
        self.assertIn("kein Erfolg", eintrag["behauptung_quelle"])
        self.assertEqual(res["mit_behauptung"], 0)
        self.assertIsNone(res["quote_belegt"], "kein Nenner → keine Quote, keine 0")

    def test_a_cut_claim_list_names_the_complete_numbers(self):
        self._bestand([(tid, f"2026-12-01T{i:02d}:00:00")
                       for i, tid in enumerate(self.ids)])
        res = self.me.behauptung(limit=1)
        self.assertTrue(res["liste_gekuerzt"])
        self.assertEqual(res["liste_obergrenze"], 1)
        self.assertEqual(len(res["liste"]), 1)
        self.assertEqual(res["laeufe"], len(self.ids))
        self.assertEqual(res["fraglich"], len(self.ids))
        self.assertTrue(res["abgleich"]["stimmig"])

    def test_a_bad_list_size_is_refused_instead_of_corrected(self):
        with self.assertRaises(ValueError):
            self.me.behauptung(limit=0)
        with self.assertRaises(ValueError):
            self.me.behauptung(limit=501)

    def test_both_answers_name_the_same_bestand(self):
        """Zyklus 39: Bericht und Behauptung nennen dieselbe Snapshot-Id — nachrechenbar."""
        import hashlib
        db = self.data / "isaac.db"
        if db.exists():
            db.unlink()
        con = sqlite3.connect(db)
        try:
            con.execute("CREATE TABLE task_results (id TEXT, ts TEXT, description TEXT, "
                        "result TEXT, score REAL, iterations INTEGER, provider TEXT)")
            con.executemany("INSERT INTO task_results VALUES (?,?,?,?,?,?,?)", [
                ("r-1", "2026-12-01T10:00:00", "Testlauf", "", 1.0, 1, "groq"),
                ("r-2", "2026-12-01T11:00:00", "Testlauf", "", 1.0, 1, "groq"),
                ("stub-1", "2026-12-01T12:00:00", "Testlauf", "", 1.0, 1, "stub")])
            con.commit()
        finally:
            con.close()
        (self.data / "audit.jsonl").write_text(
            json.dumps({"typ": "task", "task_id": "r-1", "status": "done",
                        "ts": "2026-12-01T10:00:00"}) + "\n", encoding="utf-8")
        self.me._CACHE.update({"key": None, "at": 0.0, "runs": [], "scan": 0})

        bericht = self.me.report(limit=50)
        behauptung = self.me.behauptung()
        self.assertEqual(behauptung["snapshot"]["id"], bericht["snapshot"]["id"],
                         "zwei Antworten über denselben Bestand tragen denselben Namen")
        # Zyklus 53: der Bestands-Tag bleibt gemeinsam, der ETag benennt die Darstellung.
        self.assertEqual(behauptung["snapshot"]["etag_bestand"],
                         f'W/"{bericht["snapshot"]["id"]}"')
        self.assertNotEqual(behauptung["snapshot"]["etag"], bericht["snapshot"]["etag"],
                            "zwei Endpunkte sind zwei Darstellungen")
        self.assertEqual(behauptung["snapshot"]["rezept"], bericht["snapshot"]["rezept"])
        self.assertEqual(behauptung["laeufe"], bericht["bestand"]["laeufe"])
        self.assertEqual(behauptung["smoke"], bericht["bestand"]["smoke"])
        self.assertIn("derselbe Name wie im Bericht", behauptung["snapshot"]["bedeutung"])

        # Nachrechnen nur aus Rezept und Zeilen — kein Wissen über den Code.
        rez = behauptung["snapshot"]["rezept"]
        zeilen = []
        for z in sorted(bericht["zeilen"], key=lambda x: str(x[rez["sortierung_feld"]] or "")):
            teile = []
            for feld in rez["felder"]:
                wert = z.get(feld)
                if feld == "widerspruch":
                    wert = rez["widerspruch_wahr"] if wert else rez["widerspruch_falsch"]
                elif wert is None:
                    wert = rez["status_leer"]
                teile.append(str(wert))
            zeilen.append(rez["feld_trenner"].join(teile))
        roh = rez["praefix"] + rez["zeilen_trenner"].join(zeilen)
        nachgerechnet = hashlib.sha256(roh.encode(rez["kodierung"])).hexdigest()
        self.assertEqual(nachgerechnet, behauptung["snapshot"]["id"])

    def test_the_claim_answer_names_the_rows_it_did_not_count(self):
        """Zyklus 38: `behauptung()` nennt die Smoke-Zeilen genauso wie der Bericht."""
        db = self.data / "isaac.db"
        if db.exists():
            db.unlink()
        con = sqlite3.connect(db)
        try:
            con.execute("CREATE TABLE task_results (id TEXT, ts TEXT, description TEXT, "
                        "result TEXT, score REAL, iterations INTEGER, provider TEXT)")
            con.executemany("INSERT INTO task_results VALUES (?,?,?,?,?,?,?)", [
                ("echt-1", "2026-12-01T10:00:00", "Testlauf", "", 1.0, 1, "groq"),
                ("echt-2", "2026-12-01T11:00:00", "Testlauf", "", 1.0, 1, "groq"),
                ("cp_0001", "2026-12-01T12:00:00", "Testlauf", "", 1.0, 1, "groq"),
                ("stub-1", "2026-12-01T13:00:00", "Testlauf", "", 1.0, 1, "stub")])
            con.commit()
        finally:
            con.close()
        (self.data / "audit.jsonl").write_text("", encoding="utf-8")
        self.me._CACHE.update({"key": None, "at": 0.0, "runs": [], "scan": 0})

        res = self.me.behauptung()
        self.assertEqual(res["gelesen"], 4)
        self.assertEqual(res["laeufe"], 2)
        self.assertEqual(res["smoke"], 2)
        self.assertEqual(res["echt"], 2)
        self.assertEqual(res["smoke_gruende"], {"provider:stub": 1, "test-id": 1})
        self.assertIn("2 echte Läufe + 2 Smoke-Zeilen", res["quelle"])
        letzte = res["abgleich"]["gleichungen"][-1]
        self.assertEqual(letzte["name"], "Läufe + Smoke-Zeilen = gelesene Zeilen")
        self.assertEqual(letzte["formel"], "4 = 4")
        self.assertTrue(letzte["ok"])
        self.assertEqual(res["abgleich"]["geprueft"], 4)
        self.assertTrue(res["abgleich"]["stimmig"], res["abgleich"]["gleichungen"])
        self.assertNotIn("smoke-1", [r["id"] for r in res["liste"]])

    def test_a_truncated_bestand_is_named_in_the_claim_check(self):
        self._bestand([(tid, f"2026-12-01T{i:02d}:00:00")
                       for i, tid in enumerate(self.ids)])
        res = self.me.behauptung(cap=2)
        self.assertTrue(res["gekuerzt"])
        self.assertEqual(res["gelesen"], 2)
        self.assertEqual(res["db_zeilen"], len(self.ids))
        self.assertIn("Obergrenze 2", res["hinweis"])
        self.assertIn("GEKÜRZT", res["quelle"])

    def test_the_report_carries_schema_verdicts_and_an_unknown_queue(self):
        """Zyklus 29: maschinenlesbar — je Lauf Behauptung, Urteil, Regel, Quelle."""
        self._bestand([(self.ids[0], "2026-12-01T10:00:00"),
                       (self.ids[1], "2026-12-01T11:00:00"),
                       ("fremd-1", "2026-12-01T12:00:00")],
                      erlaubt=(self.ids[0],), unbekannt=("fremd-1",))
        res = self.me.report()
        self.assertEqual(res["schema"], "isaac-evidence-report/1")
        self.assertEqual(res["version"], 1)
        self.assertTrue(res["regeln_sind_setzung"])
        self.assertIn("zuerst", res["schema_regel"])
        self.assertEqual(res["bestand"]["laeufe"], 3)
        self.assertEqual(res["bestand"]["gelesen"], 3)
        self.assertEqual(res["bestand"]["db_zeilen"], 3)
        self.assertFalse(res["bestand"]["gekuerzt"])
        self.assertEqual(res["urteile"]["belegt"], 1)
        self.assertEqual(res["urteile"]["fraglich"], 1)
        self.assertEqual(res["urteile"]["unbekannt"], 1)
        self.assertEqual(res["urteile"]["ohne_behauptung"], 0)
        self.assertEqual(res["mit_behauptung"], 2)
        self.assertEqual(res["quote_belegt"], 0.5)
        self.assertEqual(res["unknown"]["anzahl"], 1)
        self.assertEqual(res["unknown"]["laeufe"][0]["id"], "fremd-1")
        self.assertEqual(res["unknown"]["laeufe"][0]["status"], "partial")
        self.assertIsNone(res["unknown"]["laeufe"][0]["regel"])
        self.assertFalse(res["unknown"]["liste_gekuerzt"])
        self.assertTrue(res["abgleich"]["stimmig"])
        self.assertEqual(res["abgleich"]["geprueft"], 5,
                         "drei Urteils-Gleichungen, mit Regel + ohne Regel = Läufe, "
                         "Läufe + Smoke = gelesen")
        for g in res["gleichungen"]:
            self.assertTrue(g["ok"], g["name"])
            self.assertIn("nenner", g)
            self.assertIn("zeitraum", g)
        zeile = {z["id"]: z for z in res["zeilen"]}
        self.assertEqual(zeile[self.ids[0]]["urteil"], "belegt")
        self.assertEqual(zeile[self.ids[0]]["regel"], "R1")
        self.assertEqual(zeile[self.ids[0]]["quelle"], "task_results+audit.jsonl")
        self.assertEqual(zeile[self.ids[0]]["trace_quelle"], "audit.jsonl")
        self.assertIs(zeile[self.ids[0]]["behauptung"], True)
        self.assertIsNone(zeile["fremd-1"]["behauptung"], "null, nicht false")
        self.assertIsNone(zeile["fremd-1"]["regel"])
        self.assertIn("Status ohne Regel", zeile["fremd-1"]["behauptung_quelle"])
        self.assertEqual(res["zeilen"][0]["id"], "fremd-1", "unknown steht oben")

    def test_a_cut_report_names_the_complete_numbers(self):
        self._bestand([(tid, f"2026-12-01T{i:02d}:00:00")
                       for i, tid in enumerate(self.ids)])
        res = self.me.report(limit=1)
        self.assertTrue(res["liste_gekuerzt"])
        self.assertEqual(res["liste_obergrenze"], 1)
        self.assertEqual(len(res["zeilen"]), 1)
        self.assertEqual(res["bestand"]["laeufe"], len(self.ids))
        self.assertEqual(res["unknown"]["anzahl"], 0)
        self.assertTrue(res["abgleich"]["stimmig"])
        for bad in (0, 501):
            with self.assertRaises(ValueError):
                self.me.report(limit=bad)

    def test_the_report_walks_the_bestand_page_by_page(self):
        """Zyklus 31: Seiten über eine Position — jede Zeile genau einmal."""
        ids = [f"lauf-{i}" for i in range(7)]
        self._bestand([(tid, f"2026-12-01T{i:02d}:00:00") for i, tid in enumerate(ids)])
        gesehen: list[str] = []
        cursor, seiten = None, 0
        while True:
            res = self.me.report(limit=3, after=cursor)
            seiten += 1
            self.assertTrue(res["seite"]["stimmig"], res["seite"]["pruefungen"])
            self.assertEqual(res["seite"]["position"], len(gesehen))
            self.assertEqual(res["seite"]["von"], 7)
            self.assertTrue(res["abgleich"]["stimmig"], "Zahlen gelten je Seite für den Bestand")
            self.assertEqual(res["bestand"]["laeufe"], 7)
            gesehen += [z["id"] for z in res["zeilen"]]
            cursor = res["seite"]["naechster_cursor"]
            self.assertEqual(res["liste_gekuerzt"], cursor is not None)
            if cursor is None:
                break
            self.assertLess(seiten, 10, "die Schleife muss terminieren")
        self.assertEqual(seiten, 3)
        self.assertEqual(sorted(gesehen), sorted(ids))
        self.assertEqual(len(gesehen), len(set(gesehen)), "keine Zeile über die Seitengrenze doppelt")

    def test_an_invalid_cursor_is_refused_and_not_read_as_the_start(self):
        import base64 as b64
        self._bestand([(self.ids[0], "2026-12-01T10:00:00")])
        falsch = [
            "abc", "!!!", "",
            b64.urlsafe_b64encode(b'{"v":1}').decode().rstrip("="),
            b64.urlsafe_b64encode(b'{"v":2,"rang":0,"erstellt":"","id":"x"}').decode().rstrip("="),
            b64.urlsafe_b64encode(b'{"v":1,"rang":-1,"erstellt":"","id":"x"}').decode().rstrip("="),
        ]
        for token in falsch:
            with self.assertRaises(ValueError, msg=repr(token)):
                self.me.report(after=token)

    def test_a_new_run_appears_before_the_position_not_inside_the_walk(self):
        """Der Cursor ist eine Position: ein neuer Lauf verschiebt die nächste Seite nicht."""
        ids = [f"alt-{i}" for i in range(5)]
        eintraege = [(tid, f"2026-12-01T{i:02d}:00:00") for i, tid in enumerate(ids)]
        self._bestand(eintraege)
        p1 = self.me.report(limit=2)
        self.assertEqual(p1["bestand"]["laeufe"], 5)
        self._bestand(eintraege + [("neu-9", "2026-12-02T09:00:00")])
        p2 = self.me.report(limit=2, after=p1["seite"]["naechster_cursor"])
        self.assertEqual(p2["bestand"]["laeufe"], 6, "die Zahlen gelten für den Bestand von jetzt")
        seite1 = [z["id"] for z in p1["zeilen"]]
        seite2 = [z["id"] for z in p2["zeilen"]]
        self.assertFalse(set(seite1) & set(seite2), "keine Zeile doppelt")
        self.assertNotIn("neu-9", seite2, "der neue Lauf liegt vor der Position, nicht darin")
        self.assertTrue(p2["seite"]["stimmig"])

    def test_the_contradiction_list_names_its_bound(self):
        """Zyklus 34/55: die Liste ist begrenzt — `gezeigt` sagt, was die Antwort liefert."""
        ids = [f"w-{i:02d}" for i in range(25)]
        self._bestand([(tid, f"2026-12-01T{i:02d}:00:00") for i, tid in enumerate(ids)],
                      offen=ids)
        res = self.me.report(limit=50)
        self.assertEqual(res["widerspruch_anzahl"], 25)
        self.assertEqual(len(res["widerspruch"]), 20, "die Liste bleibt begrenzt")
        # Zyklus 55: alle 25 stehen als Seitenzeilen in derselben Antwort — es fehlt
        # keiner, auch wenn die Liste nur 20 Zeilen trägt.
        self.assertEqual(res["widerspruch_gezeigt"], 25)
        self.assertEqual(res["widerspruch_in_liste"], 20)
        self.assertEqual(res["widerspruch_in_seite"], 25)
        self.assertEqual(res["widerspruch_nicht_geliefert"], 0)
        self.assertEqual(res["widerspruch_obergrenze"], 20)
        self.assertIs(res["widerspruch_gekuerzt"], False)
        self.assertTrue(res["widerspruch_liste_stimmig"], res["widerspruch_liste_pruefungen"])
        self.assertIn("Widerspruch: true", "Widerspruch: true")
        self.assertIn("genau an der Grenze", res["widerspruch_liste_regel"])
        self.assertIn("nur=widerspruch", res["widerspruch_liste_regel"])
        # Die gezeigten Ids stammen aus dem Bestand und kommen nicht doppelt vor.
        gezeigt = [e["id"] for e in res["widerspruch"]]
        self.assertEqual(len(gezeigt), len(set(gezeigt)))
        self.assertTrue(set(gezeigt).issubset(set(ids)), gezeigt)
        # Eine Seite, die fünf Widersprüche nicht enthält, meldet die Kürzung.
        eng = self.me.report(limit=10)
        self.assertEqual(eng["widerspruch_gezeigt"], 20)
        self.assertEqual(eng["widerspruch_nicht_geliefert"], 5)
        self.assertIs(eng["widerspruch_gekuerzt"], True)
        self.assertTrue(eng["widerspruch_liste_stimmig"], eng["widerspruch_liste_pruefungen"])

    def test_exactly_at_the_bound_is_not_reported_as_truncated(self):
        """20 Widersprüche bei Obergrenze 20 sind vollständig — kein stilles „gekürzt"."""
        ids = [f"x-{i:02d}" for i in range(20)]
        self._bestand([(tid, f"2026-12-01T{i:02d}:00:00") for i, tid in enumerate(ids)],
                      offen=ids)
        res = self.me.report(limit=50)
        self.assertEqual(res["widerspruch_anzahl"], 20)
        self.assertEqual(res["widerspruch_gezeigt"], 20)
        self.assertIs(res["widerspruch_gekuerzt"], False, "genau an der Grenze wird nichts gekürzt")
        self.assertTrue(res["widerspruch_liste_stimmig"])

    def test_the_behauptung_view_names_the_bound_too(self):
        ids = [f"b-{i:02d}" for i in range(23)]
        self._bestand([(tid, f"2026-12-01T{i:02d}:00:00") for i, tid in enumerate(ids)],
                      offen=ids)
        res = self.me.behauptung()
        self.assertEqual(res["widerspruch_anzahl"], 23)
        # Zyklus 55: die Liste dieser Antwort trägt alle 23 — also fehlt keiner.
        self.assertEqual(res["widerspruch_gezeigt"], 23)
        self.assertEqual(res["widerspruch_in_liste"], 20)
        self.assertEqual(res["widerspruch_in_seite"], 23)
        self.assertEqual(res["widerspruch_nicht_geliefert"], 0)
        self.assertIs(res["widerspruch_gekuerzt"], False)
        self.assertTrue(res["widerspruch_liste_stimmig"], res["widerspruch_liste_pruefungen"])
        # Eine Liste, die drei Widersprüche abschneidet, sagt es.
        eng = self.me.behauptung(limit=10)
        self.assertEqual(eng["widerspruch_gezeigt"], 20)
        self.assertEqual(eng["widerspruch_nicht_geliefert"], 3)
        self.assertIs(eng["widerspruch_gekuerzt"], True)
        self.assertTrue(eng["widerspruch_liste_stimmig"], eng["widerspruch_liste_pruefungen"])

    def test_the_filtered_report_delivers_every_contradiction_and_says_so(self):
        """Zyklus 55: `nur=widerspruch` liefert alle — `gezeigt` darf nicht die Liste zählen.

        Vorher stand in derselben Antwort „gezeigt 20 von 23 — gekürzt", während
        `zeilen` alle 23 Widersprüche trug: der Leser wurde auf andere Seiten
        verwiesen für Zeilen, die vor ihm lagen.
        """
        ids = [f"f-{i:02d}" for i in range(23)]
        self._bestand([(tid, f"2026-12-01T{i:02d}:00:00") for i, tid in enumerate(ids)],
                      offen=ids)
        res = self.me.report(nur="widerspruch")
        self.assertEqual(len(res["zeilen"]), 23)
        self.assertTrue(all(z["widerspruch"] for z in res["zeilen"]))
        self.assertEqual(res["widerspruch_gezeigt"], 23)
        self.assertEqual(res["widerspruch_in_seite"], 23)
        self.assertEqual(res["widerspruch_nicht_geliefert"], 0)
        self.assertIs(res["widerspruch_gekuerzt"], False)
        self.assertTrue(res["widerspruch_liste_stimmig"], res["widerspruch_liste_pruefungen"])
        # Die Einzelprüfung: geliefert + nicht geliefert = Widersprüche.
        formeln = [p["formel"] for p in res["widerspruch_liste_pruefungen"]]
        self.assertIn("23 + 0 = 23", formeln)

    def test_the_snapshot_names_the_bestand_and_is_recomputable(self):
        """Zyklus 32: die Snapshot-Id ist aus der Antwort selbst nachrechenbar."""
        import hashlib
        import monitor_evidence as me
        ids = [f"lauf-{i}" for i in range(4)]
        self._bestand([(tid, f"2026-12-01T{i:02d}:00:00") for i, tid in enumerate(ids)])
        res = me.report(limit=50)
        snap = res["snapshot"]["id"]
        self.assertEqual(len(snap), 64)
        self.assertEqual(snap, me.snapshot_id([
            {"id": z["id"], "erstellt": z["erstellt"], "status": z["status"],
             "urteil": z["urteil"], "erlaubt": z["erlaubt"],
             "pruefungen": z["pruefungen"], "widerspruch": z["widerspruch"]}
            for z in res["zeilen"]]), "die Id folgt aus den gelieferten Zeilen")
        # Dieselbe Rezeptur von Hand, ohne die Funktion: beweist die Regel im Feld.
        zeilen = []
        for z in sorted(res["zeilen"], key=lambda x: (x["id"] or "")):
            status = z["status"]
            zeilen.append("|".join([
                str(z["id"] or ""), str(z["erstellt"] or ""),
                "" if status is None else str(status), str(z["urteil"] or ""),
                str(int(z["erlaubt"] or 0)), str(int(z["pruefungen"] or 0)),
                "1" if z["widerspruch"] else "0"]))
        hand = hashlib.sha256(("isaac-evidence-snapshot/1\n" + "\n".join(zeilen)).encode()).hexdigest()
        self.assertEqual(snap, hand)
        self.assertIsNone(res["snapshot"]["gleich"], "erster Abruf: kein Vergleich, kein Urteil")
        self.assertIsNone(res["snapshot"]["bei_cursor"])
        self.assertIn("nicht eingefroren", res["snapshot"]["bedeutung"])

    def test_the_snapshot_changes_when_the_bestand_changes(self):
        self._bestand([(self.ids[0], "2026-12-01T10:00:00")])
        eins = self.me.report()["snapshot"]["id"]
        self._bestand([(self.ids[0], "2026-12-01T10:00:00"),
                       (self.ids[1], "2026-12-01T11:00:00")])
        zwei = self.me.report()["snapshot"]["id"]
        self.assertNotEqual(eins, zwei, "ein neuer Lauf ändert den Bestand, also die Id")
        self._bestand([(self.ids[0], "2026-12-01T10:00:00")])
        self.assertEqual(self.me.report()["snapshot"]["id"], eins,
                         "gleicher Bestand → gleiche Id, keine Zufallskomponente")

    def test_the_snapshot_recipe_alone_reproduces_the_id(self):
        """Zyklus 35: nur `snapshot.rezept` + die Zeilen — kein Wissen über den Code."""
        import hashlib
        ids = [f"r-{i}" for i in range(3)]
        self._bestand([(tid, f"2026-12-01T{10 + i}:00:00") for i, tid in enumerate(ids)],
                      offen=(ids[0],), erlaubt=(ids[1],))
        res = self.me.report(limit=50)
        rez = res["snapshot"]["rezept"]
        self.assertEqual(rez["felder"], ["id", "erstellt", "status", "urteil", "erlaubt",
                                         "pruefungen", "widerspruch"])
        self.assertIn("letzter gespeicherter Status", rez["status_regel"])
        self.assertIn("nicht null", res["snapshot"]["regel"])
        zeilen = []
        for z in sorted(res["zeilen"], key=lambda x: str(x[rez["sortierung_feld"]] or "")):
            teile = []
            for feld in rez["felder"]:
                wert = z.get(feld)
                if feld == "widerspruch":
                    wert = rez["widerspruch_wahr"] if wert else rez["widerspruch_falsch"]
                elif wert is None:
                    wert = rez["status_leer"]
                teile.append(str(wert))
            zeilen.append(rez["feld_trenner"].join(teile))
        roh = rez["praefix"] + rez["zeilen_trenner"].join(zeilen)
        nachgerechnet = hashlib.sha256(roh.encode(rez["kodierung"])).hexdigest()
        self.assertEqual(nachgerechnet, res["snapshot"]["id"],
                         "das Rezept allein muss die Id ergeben")
        self.assertEqual(res["snapshot"]["etag_bestand"], f'W/"{nachgerechnet}"')

    def test_the_unnamed_rows_are_named_and_reconcile(self):
        """Zyklus 37: `laeufe + smoke = gelesen` — die Differenz hat einen Grund, aus Rohdaten."""
        db = self.data / "isaac.db"
        if db.exists():
            db.unlink()
        con = sqlite3.connect(db)
        try:
            con.execute("CREATE TABLE task_results (id TEXT, ts TEXT, description TEXT, "
                        "result TEXT, score REAL, iterations INTEGER, provider TEXT)")
            con.executemany("INSERT INTO task_results VALUES (?,?,?,?,?,?,?)", [
                ("echt-1", "2026-12-01T10:00:00", "Testlauf", "", 1.0, 1, "groq"),
                ("echt-2", "2026-12-01T11:00:00", "Testlauf", "", 1.0, 1, "groq"),
                ("cp_0001", "2026-12-01T12:00:00", "Testlauf", "", 1.0, 1, "groq"),
                ("stub-1", "2026-12-01T13:00:00", "Testlauf", "", 1.0, 1, "stub")])
            con.commit()
        finally:
            con.close()
        (self.data / "audit.jsonl").write_text("", encoding="utf-8")
        self.me._CACHE.update({"key": None, "at": 0.0, "runs": [], "scan": 0})

        res = self.me.report(limit=50)
        bestand = res["bestand"]
        self.assertEqual(bestand["gelesen"], 4)
        self.assertEqual(bestand["laeufe"], 2)
        self.assertEqual(bestand["smoke"], 2)
        self.assertEqual(bestand["echt"], 2)
        self.assertEqual(bestand["smoke_gruende"], {"provider:stub": 1, "test-id": 1})
        self.assertEqual(bestand["laeufe"] + bestand["smoke"], bestand["gelesen"])
        self.assertEqual(sum(bestand["smoke_gruende"].values()), bestand["smoke"])
        self.assertIn("2 echte Läufe + 2 Smoke-Zeilen", res["quelle"])
        letzte = res["gleichungen"][-1]
        self.assertEqual(letzte["formel"], "4 = 4")
        self.assertTrue(letzte["ok"])
        self.assertTrue(res["abgleich"]["stimmig"], res["gleichungen"])
        self.assertEqual([z["id"] for z in res["zeilen"]], ["echt-2", "echt-1"])

    def test_one_run_can_be_looked_up_by_its_id(self):
        """Zyklus 36: `run=<id>` liefert genau diese Zeile — dieselbe Lesung, kein neuer Pfad."""
        ids = [f"r-{i}" for i in range(3)]
        self._bestand([(tid, f"2026-12-01T{10 + i}:00:00") for i, tid in enumerate(ids)],
                      offen=(ids[0],), erlaubt=(ids[1],))
        voll = self.me.report(limit=50)
        ziel = str(voll["zeilen"][1]["id"])
        einer = self.me.report(run=ziel)
        self.assertEqual(len(einer["zeilen"]), 1)
        self.assertEqual(einer["zeilen"][0], voll["zeilen"][1],
                         "die Fokus-Zeile ist die Zeile aus dem vollen Bericht")
        self.assertEqual(einer["fokus"]["id"], ziel)
        self.assertEqual(einer["fokus"]["position"], 1)
        self.assertEqual(einer["fokus"]["von"], len(voll["zeilen"]))
        self.assertTrue(einer["fokus"]["im_bestand"])
        self.assertIn("ganzen** Bestand", einer["fokus"]["regel"])
        self.assertEqual(einer["snapshot"]["id"], voll["snapshot"]["id"],
                         "derselbe Bestand, dieselbe Snapshot-Id")
        self.assertEqual(einer["bestand"]["laeufe"], voll["bestand"]["laeufe"],
                         "die Zahlen gelten für den ganzen Bestand")
        self.assertEqual(einer["urteile"], voll["urteile"])
        self.assertTrue(einer["seite"]["fokus"])
        self.assertFalse(einer["seite"]["hat_mehr"])
        self.assertIsNone(einer["seite"]["naechster_cursor"])
        self.assertTrue(einer["seite"]["stimmig"], einer["seite"]["pruefungen"])
        self.assertFalse(einer["liste_gekuerzt"])
        self.assertTrue(einer["abgleich"]["stimmig"])

        for kaputt in ("gibtsnicht", "   ", ziel.upper() + "x"):
            with self.assertRaises(ValueError):
                self.me.report(run=kaputt)
        with self.assertRaises(ValueError):
            self.me.report(run=ziel, after="egal")

    def test_a_page_after_a_new_run_names_the_changed_bestand(self):
        ids = [f"alt-{i}" for i in range(4)]
        eintraege = [(tid, f"2026-12-01T{i:02d}:00:00") for i, tid in enumerate(ids)]
        self._bestand(eintraege)
        p1 = self.me.report(limit=2)
        self.assertIsNone(p1["snapshot"]["gleich"])
        p1b = self.me.report(limit=2, after=p1["seite"]["naechster_cursor"])
        self.assertIs(p1b["snapshot"]["gleich"], True, "unveränderter Bestand: gleich true")
        self._bestand(eintraege + [("neu-7", "2026-12-02T08:00:00")])
        p2 = self.me.report(limit=2, after=p1["seite"]["naechster_cursor"])
        self.assertIs(p2["snapshot"]["gleich"], False)
        self.assertEqual(p2["snapshot"]["bei_cursor"], p1["snapshot"]["id"])
        self.assertNotEqual(p2["snapshot"]["id"], p1["snapshot"]["id"])
        self.assertEqual(p2["bestand"]["laeufe"], 5, "die Zahlen gelten für den Bestand von jetzt")
        self.assertTrue(p2["seite"]["stimmig"], p2["seite"]["pruefungen"])

    def test_a_cursor_of_the_old_version_is_refused(self):
        import base64 as b64
        self._bestand([(self.ids[0], "2026-12-01T10:00:00")])
        alt = b64.urlsafe_b64encode(json.dumps(
            {"v": 1, "rang": 0, "erstellt": "", "id": "x"}).encode()).decode().rstrip("=")
        with self.assertRaises(ValueError) as err:
            self.me.report(after=alt)
        self.assertIn("Version", str(err.exception))
        # Seit Zyklus 46 ist Version 3 die aktuelle (Filter im Cursor): Version 2
        # ist damit eine unbekannte Version — abgelehnt, nicht umgedeutet.
        alt2 = b64.urlsafe_b64encode(json.dumps(
            {"v": 2, "rang": 0, "erstellt": "", "id": "x"}).encode()).decode().rstrip("=")
        with self.assertRaises(ValueError) as err:
            self.me.report(after=alt2)
        self.assertIn("unbekannte Version", str(err.exception))
        # Die aktuelle Version ohne Snapshot-Id bleibt ein Fehler.
        ohne = b64.urlsafe_b64encode(json.dumps(
            {"v": 3, "rang": 0, "erstellt": "", "id": "x", "nur": None}
        ).encode()).decode().rstrip("=")
        with self.assertRaises(ValueError) as err:
            self.me.report(after=ohne)
        self.assertIn("Snapshot", str(err.exception))

    def test_a_report_without_claims_has_no_quote(self):
        """Kein Nenner → keine Quote; die Gleichungen bleiben stimmig."""
        self._bestand([(self.ids[0], "2026-12-01T10:00:00")],
                      fehlgeschlagen=(self.ids[0],))
        res = self.me.report()
        self.assertEqual(res["mit_behauptung"], 0)
        self.assertIsNone(res["quote_belegt"])
        self.assertEqual(res["quote_nenner"], "Läufe mit Behauptung — nicht alle Läufe")
        self.assertTrue(res["abgleich"]["stimmig"])

    def test_mit_regel_counts_the_bestand_not_the_page(self):
        """Zyklus 54: `mit_regel` war die Seitenschleife — bei `limit=1` stand dort 1.

        Die Zahl stand neben `behauptung`, `ohne_regel` und `laeufe`, die alle über
        den ganzen Bestand gelten; sie allein zählte die ausgelieferten Zeilen.
        """
        self._bestand([(tid, f"2026-12-01T1{i}:00:00") for i, tid in enumerate(self.ids)])
        einer = self.me.report(limit=1)
        viele = self.me.report(limit=50)
        self.assertEqual(einer["seite"]["zeilen"], 1)
        self.assertEqual(viele["seite"]["zeilen"], len(self.ids))
        self.assertEqual(einer["mit_regel"], viele["mit_regel"],
                         "die Zahl gilt für den Bestand, nicht für die Seite")
        self.assertEqual(viele["mit_regel"], viele["bestand"]["laeufe"] - viele["ohne_regel"])
        treffer = [g for g in viele["gleichungen"]
                   if g["name"] == "mit Regel + ohne Regel = Läufe"]
        self.assertEqual(len(treffer), 1, "die Gleichung, die den Fehler gemeldet hätte")
        self.assertTrue(treffer[0]["ok"], treffer[0])
        self.assertTrue(viele["abgleich"]["stimmig"], viele["gleichungen"])

    def test_the_repeat_note_names_the_representation_tag(self):
        """Zyklus 54 (Reparatur): `wiederholung` sagte noch das Gegenteil von `etag`."""
        self._bestand([(self.ids[0], "2026-12-01T10:00:00")])
        snap = self.me.report()["snapshot"]
        text = snap["wiederholung"]
        self.assertIn("etag_bestand", text, "der Satz nennt beide Tags")
        self.assertIn("Darstellung", text)
        self.assertNotIn("er ändert sich nicht mit `limit`", text,
                         "der alte Satz widersprach `etag_regel`")
        self.assertIn(snap["etag_id"], snap["etag"])

    def test_the_counting_works_reconciles_the_tiles(self):
        """Zyklus 25: die Kacheln müssen sich aus den angezeigten Zahlen addieren."""
        self._bestand([(tid, f"2026-12-01T1{i}:00:00") for i, tid in enumerate(self.ids)])
        res = self.me.beleg_abdeckung("beleg-20261201-210000.md")
        z = res["zaehlwerk"]
        self.assertTrue(z["stimmig"])
        self.assertEqual(z["geprueft"], 4)
        self.assertEqual(len(z["gleichungen"]), 4)
        for g in z["gleichungen"]:
            self.assertTrue(g["ok"], g["name"])
            self.assertIn("nenner", g)
            self.assertIn("zeitraum", g)
        self.assertEqual(z["quelle"], "angezeigte Zahlen dieses Blattes")

    def test_a_broken_count_is_caught_by_the_works_check(self):
        """Der Abgleich darf nicht vakuum-grün sein: eine falsche Kachel fällt auf."""
        z = self.me._zaehlwerk({"abgedeckt": 5, "fehlt_anzahl": 2, "bestand_laeufe": 5,
                                "ohne_gate_anzahl": 15, "echt": 20, "beleg_laeufe": 5,
                                "nicht_im_bestand": [], "fehlt": [{"id": "a"}, {"id": "b"}],
                                "bestand_von": "2026-11-30 04:22:24",
                                "bestand_bis": "2026-12-01 21:04:58"})
        self.assertFalse(z["stimmig"])
        kaputt = [g["name"] for g in z["gleichungen"] if not g["ok"]]
        self.assertEqual(kaputt, ["abgedeckt + fehlt = mit Gate"])
        self.assertEqual(z["gleichungen"][0]["links"], 7)
        self.assertEqual(z["gleichungen"][0]["rechts"], 5)

    def test_the_leaf_ends_before_newer_runs_and_says_so(self):
        """Zyklus 24: ein grüner Beleg ist ein Schnappschuss, kein Stand von jetzt."""
        spaet = "2026-12-09 23:00:00"
        self._bestand([(tid, f"2026-12-01T1{i}:00:00") for i, tid in enumerate(self.ids)]
                      + [("neu-1", spaet)])
        res = self.me.beleg_abdeckung("beleg-20261201-210000.md")
        self.assertEqual(res["bestand_bis"], spaet)
        self.assertEqual(res["nach_beleg_anzahl"], 1)
        self.assertTrue(res["veraltet"])
        self.assertEqual(res["nach_beleg"][0]["id"], "neu-1")
        self.assertTrue(res["beleg_bis"])
        self.assertIsNotNone(res["alter_s"])
        self.assertIsNotNone(res["gemessen_um"])

    def test_a_leaf_that_reaches_the_newest_run_is_not_stale(self):
        self._bestand([(tid, "2026-11-01T10:00:00") for tid in self.ids])
        res = self.me.beleg_abdeckung("beleg-20261201-210000.md")
        self.assertEqual(res["nach_beleg_anzahl"], 0)
        self.assertFalse(res["veraltet"])
        self.assertEqual(res["nach_beleg"], [])
        self.assertEqual(res["bestand_bis"], "2026-11-01 10:00:00")

    def test_a_run_without_a_gate_event_is_named_as_not_provable(self):
        """Zyklus 23: „vollständig" heißt nur „für belegbare Läufe vollständig"."""
        extra = "blind-run-1"
        self._bestand([(tid, f"2026-12-01T1{i}:00:00") for i, tid in enumerate(self.ids)]
                      + [(extra, "2026-12-01T23:00:00")], ohne_gate={extra})
        res = self.me.beleg_abdeckung("beleg-20261201-210000.md")
        self.assertTrue(res["vollstaendig"])
        self.assertEqual(res["fehlt_anzahl"], 0)
        self.assertEqual(res["echt"], len(self.ids) + 1)
        self.assertEqual(res["bestand_laeufe"], len(self.ids))
        self.assertEqual(res["ohne_gate_anzahl"], 1)
        self.assertEqual(res["ohne_gate"][0]["id"], extra)
        self.assertEqual(res["ohne_gate"][0]["provider"], "groq")

    def test_no_blind_spot_is_reported_as_none(self):
        self._bestand([(tid, f"2026-12-01T1{i}:00:00") for i, tid in enumerate(self.ids)])
        res = self.me.beleg_abdeckung("beleg-20261201-210000.md")
        self.assertEqual(res["ohne_gate_anzahl"], 0)
        self.assertEqual(res["ohne_gate"], [])
        self.assertEqual(res["echt"], len(self.ids))

    def test_the_full_read_names_its_own_cap(self):
        self._bestand([(tid, f"2026-12-01T1{i}:00:00") for i, tid in enumerate(self.ids)])
        alle, meta = self.me.alle_persisted_runs()
        self.assertFalse(meta["gekuerzt"])
        self.assertEqual(meta["gelesen"], len(self.ids))
        self.assertEqual(len(alle), len(self.ids))
        wenig, knapp = self.me.alle_persisted_runs(cap=1)
        self.assertTrue(knapp["gekuerzt"])
        self.assertEqual(len(wenig), 1)
        self.assertEqual(knapp["db_zeilen"], len(self.ids))

    def test_targeted_summary_finds_the_runs_by_id(self):
        self._bestand([(tid, f"2026-12-01T1{i}:00:00") for i, tid in enumerate(self.ids)])
        gezielt = self.me.persisted_gate_summary(ids=self.ids)
        self.assertTrue(gezielt["gezielt"])
        self.assertEqual(gezielt["laeufe_mit_gate"], len(self.ids))
        self.assertEqual(gezielt["ids_fehlen"], [])
        self.assertEqual(gezielt["verweigert"], len(self.ids))
        fehlt = self.me.persisted_gate_summary(ids=self.ids + ["gibtsnicht"])
        self.assertEqual(fehlt["ids_fehlen"], ["gibtsnicht"])
        self.assertEqual(fehlt["laeufe_mit_gate"], len(self.ids))

    def test_missing_manifest_is_a_named_error(self):
        res = self.me.beleg_abdeckung("beleg-20260101-000000.md")
        self.assertFalse(res["ok"])
        self.assertFalse(res["vollstaendig"])
        self.assertIn("Manifest fehlt", res["fehler"])

    def test_a_bad_name_is_refused(self):
        with self.assertRaises(ValueError):
            self.me.beleg_abdeckung("../../etc/passwd")


class TestReportHTTP(unittest.TestCase):
    """Zyklus 29: der Bericht über **echtes** HTTP — derselbe Handler wie im Betrieb.

    Der Server läuft auf 127.0.0.1 mit Port 0 (vom Betriebssystem vergeben), die
    Anfragen gehen über eine echte TCP-Verbindung. Kein Test-Doppel: benutzt wird
    `monitor_server.evidence_report_handler`, also genau die Funktion, die der
    laufende Kernel als `/api/evidence/report` registriert.
    """

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="report29_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.env = {k: os.environ.get(k) for k in ("ISAAC_DATA_DIR",)}
        os.environ["ISAAC_DATA_DIR"] = str(self.tmp)
        self.addCleanup(self._restore_env)

    def _restore_env(self):
        for key, value in self.env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def _bestand(self):
        """Zwei Läufe: einer belegt (`done` + erlaubte Entscheidung), einer fremd
        (`partial` — ein Status, den dieses Repo nicht deutet)."""
        con = sqlite3.connect(self.tmp / "isaac.db")
        try:
            con.execute("CREATE TABLE task_results (id TEXT, ts TEXT, description TEXT, "
                        "result TEXT, score REAL, iterations INTEGER, provider TEXT)")
            con.executemany("INSERT INTO task_results VALUES (?,?,?,?,?,?,?)", [
                ("lauf-gut", "2026-12-01T10:00:00", "Testlauf", "", 1.0, 1, "groq"),
                ("lauf-fremd", "2026-12-01T12:00:00", "Testlauf", "", 1.0, 1, "groq")])
            con.commit()
        finally:
            con.close()
        zeilen = [
            {"typ": "task", "task_id": "lauf-gut", "status": "done",
             "ts": "2026-12-01T10:00:00"},
            {"typ": "capability", "task_id": "lauf-gut", "allowed": True,
             "resource": "tool:x", "policy_source": "declared", "reason": "test",
             "ts": "2026-12-01T10:00:01"},
            {"typ": "task", "task_id": "lauf-fremd", "status": "partial",
             "ts": "2026-12-01T12:00:00"},
            {"typ": "capability", "task_id": "lauf-fremd", "allowed": False,
             "resource": "tool:y", "policy_source": "implicit-deny", "reason": "test",
             "ts": "2026-12-01T12:00:01"},
        ]
        (self.tmp / "audit.jsonl").write_text(
            "\n".join(json.dumps(z) for z in zeilen) + "\n", encoding="utf-8")

    async def _probe(self) -> dict:
        from aiohttp import ClientSession, web
        import monitor_server as ms
        app = web.Application()
        app.router.add_get("/api/evidence/report", ms.evidence_report_handler)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]
        base = f"http://127.0.0.1:{port}/api/evidence/report"
        aus: dict = {}
        try:
            async with ClientSession() as session:
                for name, query in (("voll", ""), ("klein", "?limit=1"),
                                    ("null", "?limit=0"), ("abc", "?limit=abc"),
                                    ("gross", "?limit=1000"), ("kaputt", "?cursor=abc"),
                                    ("leer", "?cursor=")):
                    async with session.get(base + query) as res:
                        aus[name] = (res.status, await res.json())
                # Zyklus 36: einen Lauf über seine Id nachschlagen.
                async with session.get(base + "?run=lauf-fremd") as res:
                    aus["fokus"] = (res.status, res.headers.get("ETag"), await res.json())
                fokus_tag = aus["fokus"][1]
                async with session.get(base + "?run=lauf-fremd",
                                       headers={"If-None-Match": fokus_tag}) as res:
                    aus["fokus_wiederholt"] = (res.status, await res.read())
                async with session.get(base + "?run=gibtsnicht") as res:
                    aus["fokus_unbekannt"] = (res.status, await res.json())
                async with session.get(base + "?run=lauf-gut&limit=1") as res:
                    aus["fokus_limit"] = (res.status, await res.json())
                async with session.get(base + "?run=") as res:
                    aus["fokus_leer"] = (res.status, await res.json())
                # Zyklus 33: Wiederholbarkeit — derselbe Bestand → 304 ohne Body.
                async with session.get(base) as res:
                    aus["etag_vor"] = (res.status, res.headers.get("ETag"),
                                       res.headers.get("Cache-Control"), await res.json())
                tag = aus["etag_vor"][1]
                async with session.get(base, headers={"If-None-Match": tag}) as res:
                    aus["wiederholt"] = (res.status, res.headers.get("ETag"),
                                         res.headers.get("Cache-Control"), await res.read())
                async with session.get(base + "?limit=1",
                                       headers={"If-None-Match": tag}) as res:
                    aus["wiederholt_limit"] = (res.status, await res.read())
                async with session.get(base, headers={"If-None-Match": 'W/"0000"'}) as res:
                    aus["fremd"] = (res.status, await res.json())
                async with session.get(base, headers={
                        "If-None-Match": '"x", ' + tag[3:-1]}) as res:
                    aus["liste"] = (res.status, await res.read())
                token = (aus["klein"][1].get("seite") or {}).get("naechster_cursor")
                if token:
                    async with session.get(base + f"?limit=1&cursor={token}") as res:
                        aus["seite2"] = (res.status, await res.json())
                    # Zyklus 32: den Bestand zwischen zwei Seiten verändern — wie ein
                    # echter neuer Lauf, nur direkt in der Test-DB.
                    con = sqlite3.connect(self.tmp / "isaac.db")
                    con.execute("INSERT INTO task_results VALUES (?,?,?,?,?,?,?)",
                                ("lauf-neu", "2026-12-01T13:00:00", "Testlauf", "",
                                 1.0, 1, "groq"))
                    con.commit()
                    con.close()
                    async with session.get(base + f"?limit=1&cursor={token}") as res:
                        aus["drift"] = (res.status, await res.json())
                # Nach dem neuen Lauf: neuer Bestand, also neuer Tag — der alte trifft nicht mehr.
                async with session.get(base) as res:
                    aus["etag_nach"] = (res.status, res.headers.get("ETag"), await res.json())
                async with session.get(base, headers={"If-None-Match": tag}) as res:
                    aus["alt_nach_drift"] = (res.status, await res.json())
        finally:
            await runner.cleanup()
        return aus

    def test_the_report_states_its_time_with_a_real_offset(self):
        """Zyklus 44: die Zeit trägt ihren Bezug — über echtes HTTP am Bericht,
        und in `behauptung()` für den zweiten Endpunkt derselben Bestandslesung."""
        import asyncio
        from datetime import datetime as _dt, timezone as _tz
        import monitor_evidence as me
        self._bestand()
        aus = asyncio.run(self._probe())
        body = aus["voll"][1]

        iso = body["generiert_um_iso"]
        geparst = _dt.fromisoformat(iso)
        self.assertIsNotNone(geparst.tzinfo, "ohne Offset ist die Zeit nicht vergleichbar")
        self.assertEqual(geparst.strftime("%Y-%m-%d %H:%M:%S"), body["generiert_um"],
                         "ISO und lesbare Form nennen dieselbe Wanduhr")
        abstand = abs((_dt.now(_tz.utc) - geparst.astimezone(_tz.utc)).total_seconds())
        self.assertLess(abstand, 120, "mit Offset gerechnet ergibt die Antwort die echte Uhr")
        self.assertRegex(body["utc_offset"], r"^[+-]\d{4}$")
        self.assertEqual(geparst.strftime("%z"), body["utc_offset"])
        self.assertTrue(body["zeitzone"])
        self.assertIn("audit.jsonl", body["zeit_regel"])

        b = me.behauptung()
        b_iso = _dt.fromisoformat(b["gemessen_um_iso"])
        self.assertIsNotNone(b_iso.tzinfo)
        self.assertEqual(b_iso.strftime("%Y-%m-%d %H:%M:%S"), b["gemessen_um"])
        self.assertEqual(b_iso.strftime("%z"), b["utc_offset"])
        self.assertEqual(b["zeitzone"], body["zeitzone"], "ein Rechner, eine Zone")

    def test_the_report_is_repeatable_over_real_http(self):
        """Zyklus 33: unveränderter Bestand → 304 ohne Body; geänderter → 200 + neuer Tag."""
        import asyncio
        self._bestand()
        aus = asyncio.run(self._probe())

        status, tag, cache, body = aus["etag_vor"]
        self.assertEqual(status, 200)
        # Zyklus 53: der Header nennt die Darstellung, `etag_bestand` den Bestand.
        self.assertEqual(tag, 'W/"' + body["snapshot"]["etag_id"] + '"')
        self.assertEqual(body["snapshot"]["etag_bestand"],
                         'W/"' + body["snapshot"]["id"] + '"')
        self.assertEqual(body["snapshot"]["etag"], tag, "Header und Bericht nennen denselben Tag")
        self.assertEqual(cache, "no-store", "Browser fragen nicht selbst bedingt an")
        self.assertIn("nicht, dass der Bestand unverändert bleibt", body["snapshot"]["wiederholung"])

        status, tag2, cache2, roh = aus["wiederholt"]
        self.assertEqual(status, 304)
        self.assertEqual(roh, b"", "ein 304 hat keinen Body")
        self.assertEqual(tag2, tag)
        self.assertEqual(cache2, "no-store")

        # Zyklus 53: derselbe Bestand, andere Seitengröße — das ist eine andere
        # Darstellung. Vorher kam hier 304 ohne Body, obwohl der Client 1 Zeile wollte.
        self.assertEqual(aus["wiederholt_limit"][0], 200,
                         "eine andere Seitengröße ist eine andere Darstellung")
        self.assertIn(b'"zeilen"', aus["wiederholt_limit"][1])
        self.assertEqual(aus["liste"][0], 304, "Weak comparison: Id ohne W/ trifft ebenfalls")
        status, fremd = aus["fremd"]
        self.assertEqual(status, 200)
        self.assertIn("zeilen", fremd)

        status, tag_nach, nach = aus["etag_nach"]
        self.assertEqual(status, 200)
        self.assertNotEqual(tag_nach, tag, "ein neuer Lauf ergibt einen neuen Tag")
        self.assertEqual(nach["bestand"]["laeufe"], 3)
        self.assertEqual(aus["alt_nach_drift"][0], 200,
                         "der alte Tag trifft den neuen Bestand nicht")
        self.assertIn("zeilen", aus["alt_nach_drift"][1])

    def test_the_if_none_match_reader_accepts_weak_and_strong_forms(self):
        import monitor_server as ms
        ident = "a" * 64
        for header in (f'W/"{ident}"', f'"{ident}"', ident, f'"x", W/"{ident}"'):
            self.assertEqual(ms._etag_wert(header), ident, header)
        self.assertEqual(ms._etag_wert("*"), "*")
        for header in ("", None, 'W/"zu-kurz"', '"b" * 64', "kein-tag"):
            self.assertIsNone(ms._etag_wert(header), header)
        self.assertEqual(ms._etag_fuer(ident), f'W/"{ident}"')

    def test_the_report_names_the_rows_it_did_not_count(self):
        """Zyklus 37: gelesene Zeilen ≠ Läufe — die Differenz steht mit Grund in der Antwort."""
        import asyncio
        con = sqlite3.connect(self.tmp / "isaac.db")
        try:
            con.execute("CREATE TABLE task_results (id TEXT, ts TEXT, description TEXT, "
                        "result TEXT, score REAL, iterations INTEGER, provider TEXT)")
            con.executemany("INSERT INTO task_results VALUES (?,?,?,?,?,?,?)", [
                ("lauf-gut", "2026-12-01T10:00:00", "Testlauf", "", 1.0, 1, "groq"),
                ("lauf-fremd", "2026-12-01T12:00:00", "Testlauf", "", 1.0, 1, "groq"),
                ("smoke-1", "2026-12-01T14:00:00", "Testlauf", "", 1.0, 1, "stub")])
            con.commit()
        finally:
            con.close()
        zeilen = [
            {"typ": "task", "task_id": "lauf-gut", "status": "done",
             "ts": "2026-12-01T10:00:00"},
            {"typ": "capability", "task_id": "lauf-gut", "allowed": True,
             "resource": "tool:x", "policy_source": "declared", "reason": "test",
             "ts": "2026-12-01T10:00:01"},
            {"typ": "task", "task_id": "lauf-fremd", "status": "partial",
             "ts": "2026-12-01T12:00:00"},
        ]
        (self.tmp / "audit.jsonl").write_text(
            "\n".join(json.dumps(z, ensure_ascii=False) for z in zeilen) + "\n",
            encoding="utf-8")
        aus = asyncio.run(self._probe())

        status, body = aus["voll"]
        self.assertEqual(status, 200)
        bestand = body["bestand"]
        self.assertEqual(bestand["gelesen"], 3)
        self.assertEqual(bestand["laeufe"], 2)
        self.assertEqual(bestand["smoke"], 1)
        self.assertEqual(bestand["echt"], 2)
        self.assertEqual(bestand["smoke_gruende"], {"provider:stub": 1})
        self.assertIn("provider", bestand["smoke_regel"])
        self.assertIn("laeufe + smoke = gelesen", bestand["smoke_bedeutung"])
        self.assertIn("2 echte Läufe + 1 Smoke-Zeilen", body["quelle"])
        letzte = body["gleichungen"][-1]
        self.assertEqual(letzte["name"], "Läufe + Smoke-Zeilen = gelesene Zeilen")
        self.assertEqual(letzte["formel"], "3 = 3")
        self.assertTrue(letzte["ok"])
        self.assertEqual(body["abgleich"]["geprueft"], 5)
        self.assertTrue(body["abgleich"]["stimmig"])
        # Die Smoke-Zeile wird nicht geurteilt: kein Urteil für sie in den Zeilen.
        self.assertNotIn("smoke-1", [z["id"] for z in body["zeilen"]])

    def test_the_claim_answer_carries_the_same_tag_over_real_http(self):
        """Zyklus 39: `behauptung` über echtes HTTP — gleicher ETag wie der Bericht, 304."""
        import asyncio
        self._bestand()

        async def probe():
            from aiohttp import ClientSession, web
            import monitor_server as ms
            app = web.Application()
            app.router.add_get("/api/evidence/report", ms.evidence_report_handler)
            app.router.add_get("/api/evidence/behauptung", ms.evidence_behauptung_handler)
            runner = web.AppRunner(app)
            await runner.setup()
            site = web.TCPSite(runner, "127.0.0.1", 0)
            await site.start()
            port = site._server.sockets[0].getsockname()[1]
            aus = {}
            try:
                async with ClientSession() as session:
                    async with session.get(f"http://127.0.0.1:{port}/api/evidence/report") as res:
                        aus["report"] = (res.status, res.headers.get("ETag"), await res.json())
                    async with session.get(f"http://127.0.0.1:{port}/api/evidence/behauptung") as res:
                        aus["behauptung"] = (res.status, res.headers.get("ETag"),
                                             res.headers.get("Cache-Control"), await res.json())
                    async with session.get(f"http://127.0.0.1:{port}/api/evidence/behauptung",
                                           headers={"If-None-Match": aus["behauptung"][1]}) as res:
                        aus["wiederholt"] = (res.status, await res.read())
                    async with session.get(f"http://127.0.0.1:{port}/api/evidence/behauptung",
                                           headers={"If-None-Match": 'W/"0000"'}) as res:
                        aus["fremd"] = (res.status, await res.json())
            finally:
                await runner.cleanup()
            return aus

        aus = asyncio.run(probe())
        status, tag, cache, body = aus["behauptung"]
        self.assertEqual(status, 200)
        self.assertEqual(tag, 'W/"' + body["snapshot"]["etag_id"] + '"')
        self.assertEqual(body["snapshot"]["etag"], tag, "Header und Antwort nennen denselben Tag")
        self.assertEqual(cache, "no-store")
        # Zyklus 53: zwei Endpunkte sind zwei Darstellungen — der Bestands-Tag bleibt gleich.
        self.assertNotEqual(tag, aus["report"][1],
                            "Bericht und Behauptung sind nicht dieselbe Darstellung")
        self.assertEqual(body["snapshot"]["etag_bestand"],
                         aus["report"][2]["snapshot"]["etag_bestand"],
                         "beide Antworten nennen denselben Bestand")
        self.assertEqual(body["snapshot"]["id"], aus["report"][2]["snapshot"]["id"])
        self.assertEqual(aus["wiederholt"][0], 304)
        self.assertEqual(aus["wiederholt"][1], b"")
        self.assertEqual(aus["fremd"][0], 200)

    def test_one_run_over_real_http_is_the_same_row(self):
        """Zyklus 36: echte HTTP-Antwort für `run=<id>`, 400 für Unbekanntes, kein 304."""
        import asyncio
        self._bestand()
        aus = asyncio.run(self._probe())

        status, tag, body = aus["fokus"]
        self.assertEqual(status, 200)
        self.assertEqual(len(body["zeilen"]), 1)
        self.assertEqual(body["zeilen"][0]["id"], "lauf-fremd")
        self.assertTrue(body["fokus"]["im_bestand"])
        self.assertEqual(body["fokus"]["id"], "lauf-fremd")
        self.assertTrue(body["seite"]["fokus"])
        self.assertTrue(body["seite"]["stimmig"], body["seite"]["pruefungen"])
        self.assertFalse(body["seite"]["hat_mehr"])
        self.assertEqual(body["bestand"]["laeufe"], 2)
        self.assertEqual(tag, 'W/"' + body["snapshot"]["etag_id"] + '"')

        status, roh = aus["fokus_wiederholt"]
        # Zyklus 53: genau diese Fokus-Zeile zweimal → 304 ohne Body, denn der
        # Client hält sie schon; eine andere Seite hat einen anderen Tag.
        self.assertEqual(status, 304, "dieselbe Darstellung, kein neuer Body")
        self.assertEqual(roh, b"")

        status, fehler = aus["fokus_unbekannt"]
        self.assertEqual(status, 400)
        self.assertIn("nicht im Bestand", fehler["fehler"])
        status, fehler = aus["fokus_limit"]
        self.assertEqual(status, 400)
        self.assertIn("run und limit", fehler["fehler"])
        status, fehler = aus["fokus_leer"]
        self.assertEqual(status, 400)
        self.assertIn("run ist leer", fehler["fehler"])

    def test_the_running_handler_answers_over_real_http(self):
        import asyncio
        self._bestand()
        aus = asyncio.run(self._probe())

        status, body = aus["voll"]
        self.assertEqual(status, 200)
        self.assertEqual(body["schema"], "isaac-evidence-report/1")
        self.assertEqual(body["version"], 1)
        self.assertTrue(body["regeln_sind_setzung"])
        self.assertEqual(body["bestand"]["laeufe"], 2)
        self.assertEqual(body["bestand"]["gelesen"], 2)
        self.assertEqual(body["bestand"]["db_zeilen"], 2)
        self.assertFalse(body["bestand"]["gekuerzt"])
        self.assertEqual(body["urteile"]["belegt"], 1)
        self.assertEqual(body["urteile"]["unbekannt"], 1)
        self.assertEqual(body["mit_behauptung"], 1)
        self.assertEqual(body["quote_belegt"], 1.0)
        self.assertEqual(body["unknown"]["anzahl"], 1)
        self.assertEqual(body["unknown"]["laeufe"][0]["id"], "lauf-fremd")
        self.assertEqual(body["unknown"]["laeufe"][0]["status"], "partial")
        self.assertIsNone(body["unknown"]["laeufe"][0]["regel"])
        self.assertIsNone(body["unknown"]["laeufe"][0]["behauptung"])
        self.assertEqual(body["abgleich"]["stimmig"], True)
        self.assertEqual(body["abgleich"]["geprueft"], 5)
        for gleichung in body["gleichungen"]:
            self.assertTrue(gleichung["ok"], gleichung["name"])
        self.assertEqual(len(body["zeilen"]), 2)
        self.assertEqual(body["zeilen"][0]["id"], "lauf-fremd")
        gut = [z for z in body["zeilen"] if z["id"] == "lauf-gut"][0]
        self.assertEqual(gut["urteil"], "belegt")
        self.assertEqual(gut["regel"], "R1")
        self.assertEqual(gut["behauptung"], True)
        self.assertEqual(gut["behauptung_quelle"], "audit: done")
        self.assertEqual(gut["quelle"], "task_results+audit.jsonl")
        self.assertEqual((gut["erlaubt"], gut["pruefungen"]), (1, 1))

        status, klein = aus["klein"]
        self.assertEqual(status, 200)
        self.assertTrue(klein["liste_gekuerzt"])
        self.assertEqual(len(klein["zeilen"]), 1)
        self.assertEqual(klein["bestand"]["laeufe"], 2)
        self.assertEqual(klein["unknown"]["anzahl"], 1)

        for name in ("null", "abc", "gross", "kaputt", "leer"):
            status, body = aus[name]
            self.assertEqual(status, 400, name)
            self.assertFalse(body["ok"], name)
            self.assertIn("fehler", body)

        # Zyklus 31: weiterblättern über echtes HTTP, derselbe Handler.
        self.assertTrue(klein["seite"]["cursor_ist_position"])
        self.assertEqual(klein["seite"]["position"], 0)
        self.assertTrue(klein["seite"]["hat_mehr"])
        self.assertTrue(klein["seite"]["stimmig"])
        status, seite2 = aus["seite2"]
        self.assertEqual(status, 200)
        self.assertEqual(seite2["seite"]["position"], 1)
        self.assertEqual([z["id"] for z in seite2["zeilen"]], ["lauf-gut"])
        self.assertIsNone(seite2["seite"]["naechster_cursor"])
        self.assertFalse(seite2["seite"]["hat_mehr"])
        self.assertTrue(seite2["seite"]["stimmig"])
        self.assertEqual(seite2["bestand"]["laeufe"], 2, "die Zahlen gelten für den ganzen Bestand")
        # Snapshot-Id: benannt, nicht eingefroren.
        self.assertIsNone(klein["snapshot"]["gleich"])
        self.assertIsNone(klein["snapshot"]["bei_cursor"])
        self.assertEqual(len(klein["snapshot"]["id"]), 64)
        self.assertEqual(seite2["snapshot"]["gleich"], True)
        self.assertEqual(seite2["snapshot"]["id"], klein["snapshot"]["id"])

        status, drift = aus["drift"]
        self.assertEqual(status, 200, "eine geänderte Bestandslage ist kein Fehler")
        self.assertEqual(drift["snapshot"]["gleich"], False)
        self.assertEqual(drift["snapshot"]["bei_cursor"], klein["snapshot"]["id"])
        self.assertNotEqual(drift["snapshot"]["id"], klein["snapshot"]["id"])
        self.assertEqual(drift["bestand"]["laeufe"], 3, "jetzt drei Läufe, nicht zwei")
        self.assertTrue(drift["seite"]["stimmig"], drift["seite"]["pruefungen"])


class TestFokusGrund(unittest.TestCase):
    """Zyklus 40: eine Id, die es nicht gibt, ist nicht dasselbe wie eine Smoke-Zeile.

    Beide bleiben Aufruffehler (400) — aber „nicht im Bestand“ wäre für die
    Smoke-Zeile falsch: die Zeile steht in `task_results`, sie wird nur nicht
    geurteilt. Geprüft über den echten Handler (echtes HTTP) und über `report()`
    direkt, mit einem eigenen Bestand aus einer Smoke-Zeile und einem echten Lauf.
    """

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="report40_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.env = {k: os.environ.get(k) for k in ("ISAAC_DATA_DIR",)}
        os.environ["ISAAC_DATA_DIR"] = str(self.tmp)
        self.addCleanup(self._restore_env)
        import monitor_evidence as me
        self.me = me

    def _restore_env(self):
        for key, value in self.env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def _bestand(self):
        """Eine Smoke-Zeile (Benchmark-Provider) und ein echter Lauf (`done`)."""
        con = sqlite3.connect(self.tmp / "isaac.db")
        try:
            con.execute("CREATE TABLE task_results (id TEXT, ts TEXT, description TEXT, "
                        "result TEXT, score REAL, iterations INTEGER, provider TEXT)")
            con.executemany("INSERT INTO task_results VALUES (?,?,?,?,?,?,?)", [
                ("lauf-smoke", "2026-12-04T09:00:00", "Testlauf", "", 1.0, 1,
                 "benchmark-provider"),
                ("lauf-echt", "2026-12-04T09:10:00", "Auftrag", "", 1.0, 1, "groq")])
            con.commit()
        finally:
            con.close()
        zeilen = [
            {"typ": "task", "task_id": "lauf-echt", "status": "done",
             "ts": "2026-12-04T09:10:00"},
            {"typ": "capability", "task_id": "lauf-echt", "allowed": True,
             "resource": "tool:x", "policy_source": "declared", "reason": "test",
             "ts": "2026-12-04T09:10:01"},
        ]
        (self.tmp / "audit.jsonl").write_text(
            "\n".join(json.dumps(z) for z in zeilen) + "\n", encoding="utf-8")

    async def _probe(self) -> dict:
        from aiohttp import ClientSession, web
        import monitor_server as ms
        app = web.Application()
        app.router.add_get("/api/evidence/report", ms.evidence_report_handler)
        app.router.add_get("/api/evidence/behauptung", ms.evidence_behauptung_handler)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]
        base = f"http://127.0.0.1:{port}/api/evidence/report"
        bh = f"http://127.0.0.1:{port}/api/evidence/behauptung"
        aus: dict = {}
        try:
            async with ClientSession() as session:
                for name, query in (("smoke", "?run=lauf-smoke"),
                                    ("unbekannt", "?run=gibtsnicht"),
                                    ("echt", "?run=lauf-echt"),
                                    # Zyklus 41: was der Endpunkt nicht liest.
                                    ("p_cap", "?cap=1"), ("p_limt", "?limt=5"),
                                    ("p_limit", "?limit=1"),
                                    # Zyklus 42: derselbe Parameter zweimal.
                                    ("p_doppelt_limit", "?limit=1&limit=50"),
                                    ("p_doppelt_run", "?run=lauf-echt&run=lauf-smoke")):
                    async with session.get(base + query) as res:
                        aus[name] = (res.status, res.headers.get("ETag"), await res.json())
                # Zyklus 43: welche Formate der Client verlangt.
                for name, accept in (("a_xml", "application/xml"),
                                     ("a_csv", "text/csv"),
                                     ("a_null", "application/xml, */*;q=0"),
                                     ("a_star", "*/*"),
                                     ("a_json", "application/json")):
                    async with session.get(base, headers={"Accept": accept}) as res:
                        aus[name] = (res.status, res.headers.get("Vary"), await res.json())
                async with session.get(bh, headers={"Accept": "application/xml"}) as res:
                    aus["b_xml"] = (res.status, res.headers.get("Vary"), await res.json())
                for name, query in (("b_cap", "?cap=1"), ("b_limit", "?limit=1"),
                                    ("b_doppelt", "?limit=1&limit=5")):
                    async with session.get(bh + query) as res:
                        aus[name] = (res.status, res.headers.get("ETag"), await res.json())
        finally:
            await runner.cleanup()
        return aus

    def test_a_smoke_row_is_not_reported_as_missing(self):
        """Der Grund steht in der Antwort — 400 bleibt 400, aber nicht stumm."""
        import asyncio
        self._bestand()
        aus = asyncio.run(self._probe())

        status, tag, body = aus["smoke"]
        self.assertEqual(status, 400)
        self.assertEqual(body["grund"], "smoke")
        self.assertEqual(body["smoke_grund"], "provider:benchmark-provider")
        self.assertFalse(body["im_bestand"])
        self.assertTrue(body["db_zeile"], "die Zeile steht in der Datenbank")
        self.assertIn("Smoke-Zeile, kein echter Lauf", body["fehler"])
        self.assertIn("provider:benchmark-provider", body["fehler"])
        self.assertNotIn("nicht im Bestand", body["fehler"])
        self.assertIsNone(tag)

        status, _, body = aus["unbekannt"]
        self.assertEqual(status, 400)
        self.assertEqual(body["grund"], "unbekannt")
        self.assertFalse(body["db_zeile"])
        self.assertNotIn("smoke_grund", body)
        self.assertIn("nicht im Bestand", body["fehler"])

        status, tag, body = aus["echt"]
        self.assertEqual(status, 200, "ein echter Lauf bleibt 200")
        self.assertEqual(body["fokus"]["id"], "lauf-echt")
        self.assertTrue(body["fokus"]["im_bestand"])
        self.assertEqual(tag, 'W/"' + body["snapshot"]["etag_id"] + '"')

    def test_a_parameter_this_endpoint_does_not_read_is_refused_by_name(self):
        """Zyklus 41: `?cap=1` war 200 mit 50 Zeilen — still verworfen.

        Ein Tippfehler sah aus wie ein gültiger, ungefilterter Aufruf. Jetzt
        nennt der 400 die unbekannten Namen und die, die der Endpunkt liest.
        """
        import asyncio
        self._bestand()
        aus = asyncio.run(self._probe())

        status, _, body = aus["p_cap"]
        self.assertEqual(status, 400, "`cap` liest der Endpunkt nicht — kein 200")
        self.assertEqual(body["unbekannt"], ["cap"])
        self.assertEqual(body["erlaubt"], ["limit", "cursor", "run", "nur"])
        self.assertIn("unbekannte Parameter: cap", body["fehler"])
        self.assertIn("nicht still", body["fehler"])
        self.assertNotIn("zeilen", body, "kein Bericht unter einem abgelehnten Aufruf")

        status, _, body = aus["p_limt"]
        self.assertEqual(status, 400)
        self.assertEqual(body["unbekannt"], ["limt"], "der Tippfehler wird benannt")

        status, tag, body = aus["p_limit"]
        self.assertEqual(status, 200, "ein gelesener Parameter bleibt gültig")
        self.assertEqual(len(body["zeilen"]), 1)
        self.assertFalse(body["liste_gekuerzt"], "ein Lauf, eine Zeile — nichts gekürzt")
        self.assertEqual(tag, 'W/"' + body["snapshot"]["etag_id"] + '"')

        status, _, body = aus["b_cap"]
        self.assertEqual(status, 400, "auch die Behauptung lehnt Ungelesenes ab")
        self.assertEqual(body["unbekannt"], ["cap"])
        self.assertEqual(body["erlaubt"], ["limit"])

        status, _, body = aus["b_limit"]
        self.assertEqual(status, 200)
        self.assertEqual(body["laeufe"], 1)
        self.assertIn("snapshot", body)

    def test_an_accept_header_this_endpoint_cannot_satisfy_is_a_406(self):
        """Zyklus 43: `Accept: application/xml` bekam 200 mit JSON.

        Der Client sagte, was er lesen kann; bekommen hat er etwas anderes. Jetzt:
        406 mit dem Angebot — und `Vary: Accept` auf den 200-Antworten, weil die
        Antwort von diesem Header abhängt.
        """
        import asyncio
        self._bestand()
        aus = asyncio.run(self._probe())

        for name in ("a_xml", "a_csv", "a_null"):
            status, vary, body = aus[name]
            self.assertEqual(status, 406, name)
            self.assertEqual(body["angeboten"], ["application/json"], name)
            self.assertIn("kein passendes Format", body["fehler"])
            self.assertIn("nicht still", body["fehler"])
            self.assertNotIn("zeilen", body, "kein Bericht unter 406")
            self.assertEqual(vary, "Accept")
        self.assertEqual(aus["a_null"][2]["accept"], "application/xml, */*;q=0",
                         "q=0 schliesst den Platzhalter aus")

        status, vary, body = aus["a_star"]
        self.assertEqual(status, 200, "*/* ist keine Ablehnung")
        self.assertEqual(len(body["zeilen"]), 1)
        self.assertEqual(vary, "Accept")
        status, vary, body = aus["a_json"]
        self.assertEqual(status, 200)
        self.assertEqual(vary, "Accept")

        status, vary, body = aus["b_xml"]
        self.assertEqual(status, 406, "auch die Behauptung liefert nur JSON")
        self.assertEqual(body["angeboten"], ["application/json"])

    def test_a_parameter_given_twice_is_refused_instead_of_resolved(self):
        """Zyklus 42: `?limit=1&limit=50` war 200 mit *einer* Zeile.

        Die erste Angabe gewann still; dieselbe Anfrage hätte mit demselben
        Recht 50 Zeilen bedeuten können. Jetzt: 400, mit den doppelten Namen.
        """
        import asyncio
        self._bestand()
        aus = asyncio.run(self._probe())

        status, _, body = aus["p_doppelt_limit"]
        self.assertEqual(status, 400, "zwei Grenzen sind keine Grenze")
        self.assertEqual(body["doppelt"], ["limit"])
        self.assertEqual(body["erlaubt"], ["limit", "cursor", "run", "nur"])
        self.assertIn("Parameter mehrfach angegeben: limit", body["fehler"])
        self.assertIn("nicht die Reihenfolge", body["fehler"])
        self.assertNotIn("zeilen", body)

        status, _, body = aus["p_doppelt_run"]
        self.assertEqual(status, 400, "zwei Läufe sind kein Fokus")
        self.assertEqual(body["doppelt"], ["run"])
        self.assertNotIn("zeilen", body)

        status, _, body = aus["b_doppelt"]
        self.assertEqual(status, 400)
        self.assertEqual(body["doppelt"], ["limit"])
        self.assertEqual(body["erlaubt"], ["limit"])

        # Eine Angabe bleibt gültig — die Ablehnung trifft nur die Dopplung.
        self.assertEqual(aus["p_limit"][0], 200)
        self.assertEqual(len(aus["p_limit"][2]["zeilen"]), 1)

    def test_the_claim_of_the_error_is_recountable_from_the_rows(self):
        """Unabhängig von der Antwort: Smoke-Grund und Fehlen aus den Rohdaten."""
        self._bestand()
        con = sqlite3.connect(f"file:{self.tmp / 'isaac.db'}?mode=ro", uri=True)
        try:
            zeilen = con.execute("SELECT id, description, provider FROM task_results").fetchall()
        finally:
            con.close()
        roh = {i: (d, p) for i, d, p in zeilen}
        self.assertIn("lauf-smoke", roh, "die Smoke-Id existiert wirklich")
        self.assertIn("benchmark-provider", roh["lauf-smoke"][1])
        self.assertNotIn("gibtsnicht", roh)

        with self.assertRaises(self.me.LaufNichtImBestand) as ctx:
            self.me.report(run="lauf-smoke")
        self.assertEqual(ctx.exception.grund, "smoke")
        self.assertEqual(ctx.exception.details()["smoke_grund"], "provider:benchmark-provider")
        self.assertTrue(ctx.exception.details()["db_zeile"])

        with self.assertRaises(self.me.LaufNichtImBestand) as ctx:
            self.me.report(run="gibtsnicht")
        self.assertEqual(ctx.exception.grund, "unbekannt")
        self.assertFalse(ctx.exception.details()["db_zeile"])

        bericht = self.me.report(run="lauf-echt")
        self.assertEqual(bericht["fokus"]["id"], "lauf-echt")
        self.assertEqual(bericht["bestand"]["smoke"], 1)
        self.assertEqual(bericht["bestand"]["laeufe"], 1)


class TestBerichtFilter(unittest.TestCase):
    """Zyklus 45: `nur=widerspruch` filtert die **Liste**, nicht den Bestand.

    Der Bericht nennt 27 Widersprüche, zeigt aber nur 20 und verweist für die
    übrigen auf die Seiten. Der Filter macht sie erreichbar — und er darf die
    Zahlen nicht mitverändern: sie gelten weiter für den ganzen Bestand.
    """

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="filter45_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.env = {k: os.environ.get(k) for k in ("ISAAC_DATA_DIR",)}
        os.environ["ISAAC_DATA_DIR"] = str(self.tmp)
        self.addCleanup(self._restore_env)
        self._bestand()

    def _restore_env(self):
        for key, value in self.env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def _bestand(self):
        """Drei echte Läufe: zwei mit Audit-Status, **zwei ohne** — die sind Widersprüche."""
        con = sqlite3.connect(self.tmp / "isaac.db")
        try:
            con.execute("CREATE TABLE task_results (id TEXT, ts TEXT, description TEXT, "
                        "result TEXT, score REAL, iterations INTEGER, provider TEXT)")
            con.executemany("INSERT INTO task_results VALUES (?,?,?,?,?,?,?)", [
                ("lauf-gut", "2026-12-01T10:00:00", "Testlauf", "", 1.0, 1, "groq"),
                ("lauf-offen-a", "2026-12-01T11:00:00", "Testlauf", "", 1.0, 1, "groq"),
                ("lauf-offen-b", "2026-12-01T12:00:00", "Testlauf", "", 1.0, 1, "groq")])
            con.commit()
        finally:
            con.close()
        zeilen = [
            {"typ": "task", "task_id": "lauf-gut", "status": "done",
             "ts": "2026-12-01T10:00:00"},
            {"typ": "capability", "task_id": "lauf-gut", "allowed": True,
             "resource": "tool:x", "policy_source": "declared", "reason": "test",
             "ts": "2026-12-01T10:00:01"},
        ]
        (self.tmp / "audit.jsonl").write_text(
            "\n".join(json.dumps(z) for z in zeilen) + "\n", encoding="utf-8")

    async def _probe(self) -> dict:
        from aiohttp import ClientSession, web
        import monitor_server as ms
        app = web.Application()
        app.router.add_get("/api/evidence/report", ms.evidence_report_handler)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]
        base = f"http://127.0.0.1:{port}/api/evidence/report"
        aus: dict = {}
        try:
            async with ClientSession() as session:
                for name, query in (("voll", ""), ("gefiltert", "?nur=widerspruch"),
                                    ("seite1", "?nur=widerspruch&limit=1"),
                                    ("quatsch", "?nur=quatsch"), ("leer", "?nur="),
                                    ("mit_run", "?nur=widerspruch&run=lauf-gut")):
                    async with session.get(base + query) as res:
                        aus[name] = (res.status, await res.json())
                token = (aus["seite1"][1].get("seite") or {}).get("naechster_cursor")
                if token:
                    async with session.get(base + f"?nur=widerspruch&limit=1&cursor={token}") as res:
                        aus["seite2"] = (res.status, await res.json())
        finally:
            await runner.cleanup()
        return aus

    def test_the_filter_shows_only_contradictions_and_keeps_the_numbers(self):
        import asyncio
        aus = asyncio.run(self._probe())
        voll = aus["voll"][1]
        status, gefiltert = aus["gefiltert"]
        self.assertEqual(status, 200)
        self.assertEqual(voll["widerspruch_anzahl"], 2, "zwei Läufe ohne gespeicherten Status")
        self.assertEqual(gefiltert["filter"]["nur"], "widerspruch")
        self.assertEqual(gefiltert["filter"]["anzahl"], 2)
        self.assertEqual(gefiltert["filter"]["von"], 3)
        self.assertEqual([z["id"] for z in gefiltert["zeilen"]],
                         [z["id"] for z in gefiltert["zeilen"] if z["widerspruch"]],
                         "jede gezeigte Zeile ist ein Widerspruch")
        self.assertEqual(gefiltert["seite"]["von"], 2, "die Seite zählt die gefilterte Liste")
        self.assertEqual(gefiltert["bestand"]["laeufe"], 3, "der Bestand bleibt der ganze")
        self.assertEqual(gefiltert["gleichungen"][-1]["formel"], "3 = 3",
                         "die Gleichungen rechnen weiter über den ganzen Bestand")
        self.assertEqual(gefiltert["snapshot"]["id"], voll["snapshot"]["id"],
                         "ein Filter ändert den Bestand nicht")
        self.assertIn("ganzen Bestand", gefiltert["filter"]["bedeutung"])

    def test_the_filter_pages_with_the_same_cursor(self):
        import asyncio
        aus = asyncio.run(self._probe())
        erste = aus["seite1"][1]
        self.assertEqual(erste["bestand"]["laeufe"], 3)
        self.assertEqual(len(erste["zeilen"]), 1)
        self.assertTrue(erste["seite"]["hat_mehr"], "zwei Treffer, eine Zeile gezeigt")
        zweite = aus["seite2"][1]
        self.assertEqual(len(zweite["zeilen"]), 1)
        self.assertNotEqual(zweite["zeilen"][0]["id"], erste["zeilen"][0]["id"])
        self.assertFalse(zweite["seite"]["hat_mehr"])
        self.assertTrue(erste["seite"]["stimmig"] and zweite["seite"]["stimmig"])

    def test_an_unknown_filter_is_refused_with_the_allowed_list(self):
        import asyncio
        aus = asyncio.run(self._probe())
        status, body = aus["quatsch"]
        self.assertEqual(status, 400)
        self.assertIn("unbekannter Filter: quatsch", body["fehler"])
        self.assertIn("erlaubt: widerspruch", body["fehler"])
        self.assertIn("nicht still", body["fehler"])
        self.assertEqual(aus["leer"][0], 400)
        self.assertIn("nur ist leer", aus["leer"][1]["fehler"])
        self.assertEqual(aus["mit_run"][0], 400)
        self.assertIn("run und nur schließen sich aus", aus["mit_run"][1]["fehler"])


class TestCursorGehoertZurListe(unittest.TestCase):
    """Zyklus 46: Ein Cursor ist eine Position **in einer Liste**.

    Zyklus 45 gab der Liste einen Filter, dem Cursor aber nichts davon mit: ein
    Cursor aus der gefilterten Liste ließ sich ohne Filter weiterreichen (und
    umgekehrt) und lieferte **200** mit einer Seite aus dem anderen Bestand —
    gültig aussehende Zeilen, die niemand angefordert hat. Der Cursor trägt
    deshalb den Filter, und ein Wechsel ist ein Fehler (400), kein stiller
    Listenwechsel.
    """

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="cursor46_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.env = {k: os.environ.get(k) for k in ("ISAAC_DATA_DIR",)}
        os.environ["ISAAC_DATA_DIR"] = str(self.tmp)
        self.addCleanup(self._restore_env)
        con = sqlite3.connect(self.tmp / "isaac.db")
        try:
            con.execute("CREATE TABLE task_results (id TEXT, ts TEXT, description TEXT, "
                        "result TEXT, score REAL, iterations INTEGER, provider TEXT)")
            con.executemany("INSERT INTO task_results VALUES (?,?,?,?,?,?,?)", [
                ("l-gut", "2026-12-02T10:00:00", "Testlauf", "", 1.0, 1, "groq"),
                ("l-offen-a", "2026-12-02T11:00:00", "Testlauf", "", 1.0, 1, "groq"),
                ("l-offen-b", "2026-12-02T12:00:00", "Testlauf", "", 1.0, 1, "groq")])
            con.commit()
        finally:
            con.close()
        (self.tmp / "audit.jsonl").write_text(json.dumps(
            {"typ": "task", "task_id": "l-gut", "status": "done",
             "ts": "2026-12-02T10:00:00"}) + "\n", encoding="utf-8")

    def _restore_env(self):
        for key, value in self.env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    async def _probe(self) -> dict:
        from aiohttp import ClientSession, web
        import monitor_server as ms
        app = web.Application()
        app.router.add_get("/api/evidence/report", ms.evidence_report_handler)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]
        base = f"http://127.0.0.1:{port}/api/evidence/report"
        aus: dict = {}
        try:
            async with ClientSession() as session:
                async def hole(name, query):
                    async with session.get(base + query) as res:
                        aus[name] = (res.status, await res.json())
                await hole("gefiltert1", "?nur=widerspruch&limit=1")
                await hole("voll1", "?limit=1")
                gefiltert = (aus["gefiltert1"][1].get("seite") or {}).get("naechster_cursor")
                voll = (aus["voll1"][1].get("seite") or {}).get("naechster_cursor")
                # derselbe Filter: die zweite Seite der gefilterten Liste
                await hole("gefiltert2", f"?nur=widerspruch&limit=1&cursor={gefiltert}")
                # Filter verloren: derselbe Cursor ohne Filter
                await hole("filter_verloren", f"?limit=1&cursor={gefiltert}")
                # Filter dazuerfunden: Cursor der vollen Liste mit Filter
                await hole("filter_dazu", f"?nur=widerspruch&limit=1&cursor={voll}")
                await hole("voll2", f"?limit=1&cursor={voll}")
        finally:
            await runner.cleanup()
        return aus

    def test_a_cursor_travels_only_inside_its_own_list(self):
        import asyncio
        aus = asyncio.run(self._probe())
        self.assertEqual(aus["gefiltert2"][0], 200, "gleicher Filter: die Seite wird geliefert")
        zweite = aus["gefiltert2"][1]
        self.assertEqual(zweite["seite"]["von"], 2, "die Seite zählt die gefilterte Liste")
        self.assertTrue(all(z["widerspruch"] for z in zweite["zeilen"]))
        for name in ("filter_verloren", "filter_dazu"):
            status, body = aus[name]
            self.assertEqual(status, 400, f"{name}: kein stiller Listenwechsel")
            self.assertIn("cursor gehört zu einer anderen Liste", body["fehler"])
        self.assertIn("er stammt aus nur=widerspruch, angefragt ist ohne Filter",
                      aus["filter_verloren"][1]["fehler"])
        self.assertIn("er stammt aus ohne Filter, angefragt ist nur=widerspruch",
                      aus["filter_dazu"][1]["fehler"])
        self.assertEqual(aus["voll2"][0], 200, "die ungefilterte Liste blättert weiter")
        self.assertEqual(aus["voll2"][1]["seite"]["von"], 3)

    def test_the_cursor_rule_names_the_list_and_the_snapshot(self):
        import asyncio
        aus = asyncio.run(self._probe())
        regel = aus["gefiltert2"][1]["seite"]["cursor_regel"]
        self.assertIn("Filter", regel)
        self.assertIn("Snapshot-Id", regel)
        self.assertIn("andere Liste", regel)
        import base64, json as _json
        roh = (aus["gefiltert2"][1]["seite"].get("naechster_cursor") or "")
        # letzte Seite hat keinen Cursor — den Token der ersten Seite selbst lesen
        self.assertEqual(roh, "")
        token = (aus["gefiltert1"][1]["seite"] or {}).get("naechster_cursor")
        daten = _json.loads(base64.urlsafe_b64decode(token + "=" * (-len(token) % 4)))
        self.assertEqual(daten["v"], 3, "Version 3 trägt den Filter")
        self.assertEqual(daten["nur"], "widerspruch")
        self.assertEqual(len(daten["snapshot"]), 64)
        voll_token = (aus["voll1"][1]["seite"] or {}).get("naechster_cursor")
        voll = _json.loads(base64.urlsafe_b64decode(voll_token + "=" * (-len(voll_token) % 4)))
        self.assertIsNone(voll["nur"], "die ungefilterte Liste trägt keinen Filter im Cursor")


class TestBehauptungListeIstGekuerztUndSagtEs(unittest.TestCase):
    """Zyklus 47: Die Behauptungsliste kürzt — und nennt jetzt Anzahl, Rest und Ort.

    Vorher stand nur `liste_gekuerzt: true` da: wer `/behauptung` allein liest, sah
    50 von 81 Zeilen und erfuhr weder wie viele fehlen noch wo sie vollständig
    stehen. Die Kürzung wird in der Antwort selbst nachgerechnet (`stimmig`).
    """

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="liste47_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.env = {k: os.environ.get(k) for k in ("ISAAC_DATA_DIR",)}
        os.environ["ISAAC_DATA_DIR"] = str(self.tmp)
        self.addCleanup(self._restore_env)

    def _restore_env(self):
        for key, value in self.env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def _bestand(self, n: int):
        con = sqlite3.connect(self.tmp / "isaac.db")
        try:
            con.execute("CREATE TABLE task_results (id TEXT, ts TEXT, description TEXT, "
                        "result TEXT, score REAL, iterations INTEGER, provider TEXT)")
            con.executemany("INSERT INTO task_results VALUES (?,?,?,?,?,?,?)",
                            [(f"l-{i}", f"2026-12-0{1 + i % 3}T1{i}:00:00", "Testlauf",
                              "", 1.0, 1, "groq") for i in range(n)])
            con.commit()
        finally:
            con.close()
        (self.tmp / "audit.jsonl").write_text("", encoding="utf-8")

    def test_a_cut_list_names_the_count_the_rest_and_the_place(self):
        import monitor_evidence as me
        self._bestand(3)
        ohne = me.behauptung(limit=5)
        self.assertFalse(ohne["liste_gekuerzt"], "3 Läufe, Grenze 5: nichts verschwiegen")
        self.assertEqual(ohne["liste_gezeigt"], 3)
        self.assertEqual(ohne["liste_nicht_gezeigt"], 0)
        self.assertTrue(ohne["liste_stimmig"])
        mit = me.behauptung(limit=2)
        self.assertTrue(mit["liste_gekuerzt"])
        self.assertEqual(mit["laeufe"], 3)
        self.assertEqual(mit["liste_gezeigt"], 2)
        self.assertEqual(mit["liste_nicht_gezeigt"], 1)
        self.assertTrue(mit["liste_stimmig"], "die Kürzung rechnet in der Antwort auf")
        self.assertEqual(len(mit["liste"]), 2)
        self.assertIn("seitenweise im Bericht", mit["liste_regel"])
        self.assertIn("gekürzt = laeufe > obergrenze, nicht >= — genau an der Grenze",
                      mit["liste_regel"])
        formeln = [p["formel"] for p in mit["liste_pruefungen"]]
        self.assertIn("2 + 1 = 3", formeln)
        self.assertIn("1 = 1", formeln, "gekuerzt = (laeufe > Obergrenze)")

    def test_exactly_at_the_limit_nothing_is_hidden(self):
        import monitor_evidence as me
        self._bestand(3)
        genau = me.behauptung(limit=3)
        self.assertFalse(genau["liste_gekuerzt"], "genau an der Grenze ist nicht gekürzt")
        self.assertEqual(genau["liste_gezeigt"], 3)
        self.assertEqual(genau["liste_nicht_gezeigt"], 0)
        self.assertTrue(genau["liste_stimmig"])
        self.assertEqual(len(genau["liste"]), 3)


class TestBerichtszeileTraegtDasUrteilMitSatz(unittest.TestCase):
    """Zyklus 48: Eine Zeile des Berichts sagt dasselbe wie dieselbe Id in der Liste.

    Zyklus 47 verweist für die gekürzten Zeilen auf den Bericht. Dort standen Urteil
    und Regel, aber nicht der Satz, warum das Urteil gilt (`satz`) und nicht der
    Provider — die Behauptungsliste hatte beides. Zwei Darstellungen desselben Laufs
    müssen denselben Lauf beschreiben.
    """

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="zeile48_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.env = {k: os.environ.get(k) for k in ("ISAAC_DATA_DIR",)}
        os.environ["ISAAC_DATA_DIR"] = str(self.tmp)
        self.addCleanup(self._restore_env)
        con = sqlite3.connect(self.tmp / "isaac.db")
        try:
            con.execute("CREATE TABLE task_results (id TEXT, ts TEXT, description TEXT, "
                        "result TEXT, score REAL, iterations INTEGER, provider TEXT)")
            con.executemany("INSERT INTO task_results VALUES (?,?,?,?,?,?,?)", [
                ("z-done", "2026-12-03T10:00:00", "Testlauf", "", 1.0, 1, "groq"),
                ("z-fail", "2026-12-03T11:00:00", "Testlauf", "", 1.0, 1, "groq"),
                ("z-offen", "2026-12-03T12:00:00", "Testlauf", "", 1.0, 1, "weather_api")])
            con.commit()
        finally:
            con.close()
        zeilen = [
            {"typ": "task", "task_id": "z-done", "status": "done", "ts": "2026-12-03T10:00:00"},
            {"typ": "capability", "task_id": "z-done", "allowed": True, "resource": "tool:x",
             "policy_source": "declared", "reason": "test", "ts": "2026-12-03T10:00:01"},
            {"typ": "task", "task_id": "z-fail", "status": "failed", "ts": "2026-12-03T11:00:00"},
        ]
        (self.tmp / "audit.jsonl").write_text(
            "\n".join(json.dumps(z) for z in zeilen) + "\n", encoding="utf-8")

    def _restore_env(self):
        for key, value in self.env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def test_a_report_row_carries_judgement_rule_and_reason(self):
        import monitor_evidence as me
        rpt = me.report(limit=10)
        self.assertTrue(rpt["zeilen_stimmig"])
        self.assertEqual(len(rpt["gleichungen"]), 5, "die fünf Zahlen-Gleichungen bleiben")
        for z in rpt["zeilen"]:
            self.assertIn("satz", z, "jede Zeile nennt den Satz der Regel")
            self.assertIn("provider", z)
            if z["regel"] is not None:
                self.assertTrue(str(z["satz"] or "").strip(),
                                f"{z['id']}: Regel ohne Satz")
            self.assertIn(z["id"], [u["id"] for u in me.behauptung(limit=10)["liste"]])
        self.assertEqual(rpt["zeilen_felder"], sorted(rpt["zeilen"][0].keys()),
                         "die Feldliste beschreibt genau die Zeile")

    def test_the_same_id_says_the_same_in_both_endpoints(self):
        import monitor_evidence as me
        rpt = {z["id"]: z for z in me.report(limit=10)["zeilen"]}
        lst = {z["id"]: z for z in me.behauptung(limit=10)["liste"]}
        gemeinsam = set(rpt) & set(lst)
        self.assertTrue(gemeinsam)
        for i in gemeinsam:
            self.assertEqual((rpt[i]["urteil"], rpt[i]["regel"], rpt[i]["satz"]),
                             (lst[i]["urteil"], lst[i]["regel"], lst[i]["satz"]),
                             f"{i}: Bericht und Liste widersprechen sich")
            self.assertEqual(rpt[i]["provider"], lst[i]["provider"])
            self.assertEqual(rpt[i]["behauptung"], lst[i]["behauptet"])


class TestBeideAntwortenNennenIhrSchema(unittest.TestCase):
    """Zyklus 49: Die Behauptungsliste antwortete ohne Schema-Kennung.

    Der Bericht nennt seit Zyklus 39 `schema`/`version` und eine Leseregel; die
    Liste antwortete mit 57 Feldern **ohne** jede Kennung. Ein Leser konnte damit
    weder sagen, welchen Vertrag er in der Hand hat, noch ob ein unerwartetes Feld
    neu (also additiv erlaubt) oder ein Tippfehler ist. Beide Antworten tragen jetzt
    Schema, Version und den Feldbestand genau dieser Antwort — zwei Prüfungen rechnen
    den Bestand gegen die tatsächlichen Schlüssel nach.
    """

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="schema49_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.env = {k: os.environ.get(k) for k in ("ISAAC_DATA_DIR",)}
        os.environ["ISAAC_DATA_DIR"] = str(self.tmp)
        self.addCleanup(self._restore_env)
        con = sqlite3.connect(self.tmp / "isaac.db")
        try:
            con.execute("CREATE TABLE task_results (id TEXT, ts TEXT, description TEXT, "
                        "result TEXT, score REAL, iterations INTEGER, provider TEXT)")
            con.executemany("INSERT INTO task_results VALUES (?,?,?,?,?,?,?)", [
                ("s-done", "2026-12-04T10:00:00", "Testlauf", "", 1.0, 1, "groq"),
                ("s-fail", "2026-12-04T11:00:00", "Testlauf", "", 1.0, 1, "groq"),
                ("s-offen", "2026-12-04T12:00:00", "Testlauf", "", 1.0, 1, "weather_api")])
            con.commit()
        finally:
            con.close()
        zeilen = [
            {"typ": "task", "task_id": "s-done", "status": "done", "ts": "2026-12-04T10:00:00"},
            {"typ": "task", "task_id": "s-fail", "status": "failed", "ts": "2026-12-04T11:00:00"},
        ]
        (self.tmp / "audit.jsonl").write_text(
            "\n".join(json.dumps(z) for z in zeilen) + "\n", encoding="utf-8")

    def _restore_env(self):
        for key, value in self.env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def test_both_answers_name_their_schema_and_their_field_inventory(self):
        import monitor_evidence as me
        rpt = me.report(limit=10)
        lst = me.behauptung(limit=10)
        self.assertEqual(rpt["schema"], "isaac-evidence-report/1")
        self.assertEqual(lst["schema"], "isaac-evidence-behauptung/1")
        self.assertNotEqual(rpt["schema"], lst["schema"],
                            "zwei Antworten, zwei Verträge — nicht ein Name für beides")
        for name, antwort in (("report", rpt), ("behauptung", lst)):
            self.assertEqual(antwort["version"], 1, name)
            self.assertTrue(antwort["schema_stimmig"], name)
            self.assertEqual(len(antwort["schema_pruefungen"]), 2, name)
            for p in antwort["schema_pruefungen"]:
                self.assertTrue(p["ok"], f"{name}: {p['name']} — {p['formel']}")
                self.assertIn("=", p["formel"])
            self.assertTrue(antwort["schema_regel"].strip(), name)
            self.assertTrue(antwort["schema_felder"], name)
            for pflicht in me.SCHEMA_KOPF:
                self.assertIn(pflicht, antwort["schema_felder"],
                              f"{name}: Pflichtfeld {pflicht} fehlt im Feldbestand")
        self.assertIn("liste", lst["schema_felder"])
        self.assertIn("gemessen_um", lst["schema_felder"])
        self.assertIn("zeilen", rpt["schema_felder"])
        self.assertIn("gleichungen", rpt["schema_felder"])

    def test_the_field_inventory_is_the_answers_own_keys(self):
        import monitor_evidence as me
        for name, antwort in (("report", me.report(limit=10)),
                              ("behauptung", me.behauptung(limit=10))):
            self.assertEqual(antwort["schema_felder"], sorted(antwort.keys()), name)
            self.assertEqual(len(antwort["schema_felder"]), len(set(antwort.keys())), name)


class TestWiderspruchszeileNenntIhrenGrund(unittest.TestCase):
    """Zyklus 50: Die Widerspruchsliste lieferte ihre Ids ohne Grund.

    `widerspruch` trug in beiden Antworten nur `id`, `erstellt`, `audit_status` und
    `urteil` — nicht die Regel, den Satz und den Provider, die dieselbe Id in
    `zeilen` trägt. Zyklus 48 hat den Anspruch „eine Zeile erklärt sich" für die
    Berichtszeilen aufgestellt; hier gilt er für die Liste, auf die der Bericht
    selbst als Ort der Erklärung zeigt. Zwei Prüfungen rechnen das in der Antwort
    nach.
    """

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="wid50_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.env = {k: os.environ.get(k) for k in ("ISAAC_DATA_DIR",)}
        os.environ["ISAAC_DATA_DIR"] = str(self.tmp)
        self.addCleanup(self._restore_env)
        con = sqlite3.connect(self.tmp / "isaac.db")
        try:
            con.execute("CREATE TABLE task_results (id TEXT, ts TEXT, description TEXT, "
                        "result TEXT, score REAL, iterations INTEGER, provider TEXT)")
            con.executemany("INSERT INTO task_results VALUES (?,?,?,?,?,?,?)", [
                ("w-done", "2026-12-04T10:00:00", "Testlauf", "", 1.0, 1, "groq"),
                ("w-lauf", "2026-12-04T11:00:00", "Testlauf", "", 1.0, 1, "weather_api"),
                ("w-fail", "2026-12-04T12:00:00", "Testlauf", "", 1.0, 1, "groq")])
            con.commit()
        finally:
            con.close()
        zeilen = [
            {"typ": "task", "task_id": "w-done", "status": "done", "ts": "2026-12-04T10:00:00"},
            {"typ": "capability", "task_id": "w-done", "allowed": True, "resource": "tool:x",
             "policy_source": "declared", "reason": "test", "ts": "2026-12-04T10:00:01"},
            {"typ": "task", "task_id": "w-fail", "status": "failed", "ts": "2026-12-04T12:00:00"},
        ]
        (self.tmp / "audit.jsonl").write_text(
            "\n".join(json.dumps(z) for z in zeilen) + "\n", encoding="utf-8")

    def _restore_env(self):
        for key, value in self.env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def test_a_widerspruch_row_carries_rule_reason_and_provider(self):
        import monitor_evidence as me
        rpt = me.report(limit=10)
        lst = me.behauptung(limit=10)
        self.assertEqual(rpt["widerspruch_anzahl"], 1, "genau der Lauf ohne Abschluss")
        for name, antwort in (("report", rpt), ("behauptung", lst)):
            zeilen = antwort["widerspruch"]
            self.assertEqual(len(zeilen), 1, name)
            z = zeilen[0]
            for feld in ("id", "erstellt", "audit_status", "behauptung",
                         "behauptung_quelle", "urteil", "regel", "satz", "provider"):
                self.assertIn(feld, z, f"{name}: {feld} fehlt")
            self.assertTrue(str(z["satz"] or "").strip(), f"{name}: Widerspruch ohne Satz")
            self.assertTrue(str(z["regel"] or "").strip(), f"{name}: Widerspruch ohne Regel")
            self.assertEqual(antwort["widerspruch_felder"], sorted(z.keys()), name)
            self.assertTrue(antwort["widerspruch_zeilen_stimmig"], name)
            self.assertEqual(len(antwort["widerspruch_zeilen_pruefungen"]), 2, name)
            for p in antwort["widerspruch_zeilen_pruefungen"]:
                self.assertTrue(p["ok"], f"{name}: {p['name']} — {p['formel']}")
                self.assertEqual(p["formel"], "1 = 1", name)

    def test_the_same_id_says_the_same_in_the_list_and_in_the_report_pages(self):
        import monitor_evidence as me
        rpt = me.report(limit=10)
        lst = me.behauptung(limit=10)
        seiten = {z["id"]: z for z in rpt["zeilen"]}
        liste = {z["id"]: z for z in lst["liste"]}
        for z in rpt["widerspruch"]:
            self.assertIn(z["id"], seiten, "Widerspruch muss auch als Berichtszeile stehen")
            self.assertEqual((z["urteil"], z["regel"], z["satz"], z["provider"]),
                             (seiten[z["id"]]["urteil"], seiten[z["id"]]["regel"],
                              seiten[z["id"]]["satz"], seiten[z["id"]]["provider"]))
            self.assertEqual((z["satz"], z["provider"]),
                             (liste[z["id"]]["satz"], liste[z["id"]]["provider"]))


class TestBeideAntwortenSortierenGleich(unittest.TestCase):
    """Zyklus 51: Bericht und Liste zeigten bei Gleichstand nicht dieselben Zeilen.

    Beide Antworten sortierten nach Rang und Zeit; bei identischem Rang **und**
    identischer Sekunde löste nur der Bericht den Vergleich über die Id auf, die
    Liste behielt die Lesereihenfolge. Bei 50 gezeigten von 93 Läufen fiel dadurch
    genau eine Zeile anders aus — zwei Antworten auf denselben Bestand zählten
    nicht dieselben 50 auf. Jetzt sortieren beide über einen Schlüssel, und beide
    rechnen nach, dass die Reihenfolge total ist.
    """

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ord51_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.env = {k: os.environ.get(k) for k in ("ISAAC_DATA_DIR",)}
        os.environ["ISAAC_DATA_DIR"] = str(self.tmp)
        self.addCleanup(self._restore_env)
        con = sqlite3.connect(self.tmp / "isaac.db")
        try:
            con.execute("CREATE TABLE task_results (id TEXT, ts TEXT, description TEXT, "
                        "result TEXT, score REAL, iterations INTEGER, provider TEXT)")
            # Zwei Zeilen mit **derselben** Sekunde und demselben Rang (kein
            # Abschluss gespeichert), dazu eine davor und eine danach.
            con.executemany("INSERT INTO task_results VALUES (?,?,?,?,?,?,?)", [
                ("o-aa", "2026-12-04T09:00:00", "Testlauf", "", 1.0, 1, "groq"),
                ("o-zz", "2026-12-04T11:00:00", "Testlauf", "", 1.0, 1, "groq"),
                ("o-mm", "2026-12-04T11:00:00", "Testlauf", "", 1.0, 1, "groq"),
                ("o-11", "2026-12-04T12:00:00", "Testlauf", "", 1.0, 1, "groq")])
            con.commit()
        finally:
            con.close()
        (self.tmp / "audit.jsonl").write_text("", encoding="utf-8")

    def _restore_env(self):
        for key, value in self.env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def test_page_and_list_show_the_same_rows_in_the_same_order(self):
        import monitor_evidence as me
        rpt = me.report(limit=10)
        lst = me.behauptung(limit=10)
        seite = [z["id"] for z in rpt["zeilen"]]
        liste = [z["id"] for z in lst["liste"]]
        self.assertEqual(len(seite), 4)
        self.assertEqual(seite, liste, "beide Antworten müssen dieselbe Reihenfolge zeigen")
        # Gleichstand in Rang und Sekunde wird über die Id aufgelöst.
        self.assertLess(seite.index("o-mm"), seite.index("o-zz"),
                        "o-mm vor o-zz: Id aufsteigend bei gleicher Sekunde")
        for name, antwort in (("report", rpt), ("behauptung", lst)):
            self.assertEqual(antwort["reihenfolge_schluessel"],
                             list(me.REIHENFOLGE_SCHLUESSEL), name)
            self.assertTrue(antwort["reihenfolge_stimmig"], name)
            pruefungen = antwort["reihenfolge_pruefungen"]
            self.assertEqual(len(pruefungen), 2, name)
            self.assertEqual(pruefungen[0]["formel"], "4 = 4", name)
            # derselbe Rang für alle vier, also drei aufeinanderfolgende Paare
            self.assertEqual(pruefungen[1]["rechts"], 3, name)
            self.assertTrue(pruefungen[1]["ok"], f"{name}: {pruefungen[1]}")

    def test_the_same_order_survives_a_cut_at_the_same_limit(self):
        import monitor_evidence as me
        rpt = me.report(limit=2)
        lst = me.behauptung(limit=2)
        self.assertEqual([z["id"] for z in rpt["zeilen"]],
                         [z["id"] for z in lst["liste"]],
                         "auch bei gleicher Grenze dieselben Läufe")


class TestSnapshotNenntSeineBasis(unittest.TestCase):
    """Zyklus 52: Die Snapshot-Id nannte nicht, worüber sie gebildet wurde.

    Die Antwort trug Id, Rezept und ETag, aber weder die Zahl der Läufe noch den
    Zeitraum. Nachrechnen konnte die Id nur, wer den vollständigen Bestand selbst
    las. `snapshot.basis` nennt jetzt Anzahl, gelesene und rohe Zeilen, Obergrenze,
    ersten und letzten Zeitstempel und die Rezeptfelder — und hält das in zwei
    Prüfungen gegen die Zahlen derselben Antwort. Von außen ist die Basis gegen
    `task_results` prüfbar (Zeilen, min(ts), max(ts)).
    """

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="basis52_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.env = {k: os.environ.get(k) for k in ("ISAAC_DATA_DIR",)}
        os.environ["ISAAC_DATA_DIR"] = str(self.tmp)
        self.addCleanup(self._restore_env)
        con = sqlite3.connect(self.tmp / "isaac.db")
        try:
            con.execute("CREATE TABLE task_results (id TEXT, ts TEXT, description TEXT, "
                        "result TEXT, score REAL, iterations INTEGER, provider TEXT)")
            con.executemany("INSERT INTO task_results VALUES (?,?,?,?,?,?,?)", [
                ("b-1", "2026-12-04T10:00:00", "Testlauf", "", 1.0, 1, "groq"),
                ("b-2", "2026-12-04T11:00:00", "Testlauf", "", 1.0, 1, "groq"),
                ("b-3", "2026-12-04T12:00:00", "Testlauf", "", 1.0, 1, "groq")])
            con.commit()
        finally:
            con.close()
        (self.tmp / "audit.jsonl").write_text("", encoding="utf-8")

    def _restore_env(self):
        for key, value in self.env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def test_the_basis_names_count_and_time_range_of_the_id(self):
        import monitor_evidence as me
        for name, antwort in (("report", me.report(limit=10)),
                              ("behauptung", me.behauptung(limit=10))):
            basis = antwort["snapshot"]["basis"]
            self.assertEqual(basis["laeufe"], 3, name)
            self.assertEqual(basis["gelesen"], 3, name)
            rahmen = antwort.get("bestand") or antwort
            self.assertEqual(basis["von"], rahmen.get("bestand_von", antwort.get("bestand_von")), name)
            self.assertEqual(basis["bis"], rahmen.get("bestand_bis", antwort.get("bestand_bis")), name)
            self.assertEqual(basis["felder"], list(me.SNAPSHOT_FELDER), name)
            self.assertTrue(basis["stimmig"], name)
            self.assertTrue(antwort["snapshot"]["basis_stimmig"], name)
            self.assertEqual([p["formel"] for p in basis["pruefungen"]],
                             ["3 = 3", "3 = 3"], name)

    def test_both_answers_name_the_same_basis(self):
        import monitor_evidence as me
        rpt = me.report(limit=10)
        lst = me.behauptung(limit=10)
        self.assertEqual(rpt["snapshot"]["id"], lst["snapshot"]["id"])
        for feld in ("laeufe", "gelesen", "db_zeilen", "von", "bis", "felder"):
            self.assertEqual(rpt["snapshot"]["basis"][feld],
                             lst["snapshot"]["basis"][feld], feld)

class TestEtagNenntDieDarstellung(unittest.TestCase):
    """Zyklus 53: Der ETag benannte den Bestand, nicht die ausgelieferte Darstellung.

    Gemessen: `?limit=5` antwortete mit demselben Tag wie der volle Bericht und gab
    auf `If-None-Match: <Bestands-Tag>` **304 ohne Body** — ein Client mit 50 Zeilen
    hörte „unverändert" auf eine Anfrage nach 5, und Seite 1 und Seite 2 trugen
    denselben Tag. `etag` ist jetzt der Tag der Darstellung (Endpunkt, Bestand,
    `limit`, Position, `nur`, `run`); `etag_bestand` bleibt der Bestands-Tag.
    """

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="etag53_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.env = {k: os.environ.get(k) for k in ("ISAAC_DATA_DIR",)}
        os.environ["ISAAC_DATA_DIR"] = str(self.tmp)
        self.addCleanup(self._restore_env)
        con = sqlite3.connect(self.tmp / "isaac.db")
        try:
            con.execute("CREATE TABLE task_results (id TEXT, ts TEXT, description TEXT, "
                        "result TEXT, score REAL, iterations INTEGER, provider TEXT)")
            con.executemany("INSERT INTO task_results VALUES (?,?,?,?,?,?,?)", [
                (f"e-{i}", f"2026-12-04T1{i}:00:00", f"Aufgabe {i}", "", 1.0, 1, "groq")
                for i in range(6)])
            con.commit()
        finally:
            con.close()
        (self.tmp / "audit.jsonl").write_text("", encoding="utf-8")

    def _restore_env(self):
        for key, value in self.env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def test_a_smaller_page_gets_its_own_tag(self):
        import monitor_evidence as me
        voll = me.report(limit=50)
        klein = me.report(limit=2)
        self.assertEqual(voll["snapshot"]["id"], klein["snapshot"]["id"],
                         "derselbe Bestand, derselbe Name")
        self.assertEqual(voll["snapshot"]["etag_bestand"], klein["snapshot"]["etag_bestand"])
        self.assertNotEqual(voll["snapshot"]["etag"], klein["snapshot"]["etag"],
                            "50 Zeilen und 2 Zeilen sind nicht dieselbe Darstellung")
        self.assertTrue(voll["snapshot"]["etag_stimmig"])
        self.assertTrue(klein["snapshot"]["etag_stimmig"])
        # Bei 6 Läufen und limit=50 ist die Darstellung der ganze Bestand — der Tag
        # bleibt trotzdem ein Darstellungs-Tag, nie der Bestands-Tag.
        self.assertTrue(voll["snapshot"]["etag_darstellung_ist_ganzer_bestand"])
        self.assertNotEqual(voll["snapshot"]["etag"], voll["snapshot"]["etag_bestand"])
        self.assertEqual([p["formel"] for p in klein["snapshot"]["etag_pruefungen"]],
                         [f"{klein['snapshot']['etag_id']} = {klein['snapshot']['etag_id']}",
                          "False = False"])

    def test_same_page_twice_is_the_same_tag_and_page_two_differs(self):
        import monitor_evidence as me
        a = me.report(limit=2)
        b = me.report(limit=2)
        self.assertEqual(a["snapshot"]["etag"], b["snapshot"]["etag"])
        seite2 = me.report(limit=2, after=a["seite"]["naechster_cursor"])
        self.assertNotEqual(a["snapshot"]["etag"], seite2["snapshot"]["etag"])
        self.assertEqual(a["snapshot"]["etag_bestand"], seite2["snapshot"]["etag_bestand"])
        gefiltert = me.report(limit=2, nur="widerspruch")
        self.assertNotEqual(a["snapshot"]["etag"], gefiltert["snapshot"]["etag"])
        fokus = me.report(run=a["zeilen"][0]["id"])
        self.assertNotEqual(a["snapshot"]["etag"], fokus["snapshot"]["etag"])

    def test_the_tag_names_what_it_was_built_from(self):
        import monitor_evidence as me
        res = me.report(limit=2)
        zu = res["snapshot"]["etag_gehoert_zu"]
        self.assertEqual(zu["endpunkt"], "report")
        self.assertEqual(zu["snapshot"], res["snapshot"]["id"])
        self.assertEqual(zu["limit"], 2)
        self.assertEqual(zu["position"], 0)
        self.assertIsNone(zu["nur"])
        self.assertIsNone(zu["run"])
        self.assertEqual(res["snapshot"]["etag_id"],
                         me._darstellung_id("report", res["snapshot"]["id"], 2, 0, None, None))
        self.assertIn("ausgelieferte Darstellung", res["snapshot"]["etag_regel"])

    def test_the_conditional_request_helpers_accept_the_representation_tag(self):
        import monitor_server as ms
        tag = 'W/"0123456789abcdef"'
        self.assertEqual(ms._etag_wert(tag), "0123456789abcdef")
        self.assertIsNone(ms._etag_wert('W/"nicht-hex"'))
