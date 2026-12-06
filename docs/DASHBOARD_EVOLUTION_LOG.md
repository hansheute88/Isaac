# Isaac Dashboard — Evolutions-Log (append-only)

**Zweck:** Fortlaufende, datierte Liste aller Befunde, externen Referenzen und
Dashboard-Änderungen. Jeder 30-Minuten-Zyklus hängt unten einen neuen Abschnitt an,
statt ältere Einträge zu überschreiben.

**Taxonomie:** Alle Einträge hier sind Kategorie **D (UI)** nach
[`docs/SYSTEM_TAXONOMY.md`](SYSTEM_TAXONOMY.md). Sie verbessern Zugänglichkeit und
Beobachtbarkeit — **nicht** die kognitive Kernel-Fähigkeit (Kategorie A).

**Scope-Hinweis:** `AGENTS.md` führt Dashboard/UI unter „Do NOT start or expand" und
„Explicit Non-Touch Regions". Dieses Log dokumentiert eine **explizite
Owner-Anweisung** (Mission „Dashboard in Funktion und Optik verbessern") als
Ausnahme. Die Ausnahme ist bewusst eng: keine Kernel-, Routing-, Memory- oder
Privilege-Änderung, kein Backend-Umbau.

**Zwei Regeln für dieses Log:**

1. **Keine erfundenen Zahlen.** Fehlt Telemetrie, zeigt das Dashboard das — nie `0` als Ersatz für „unbekannt".
2. **Jede Aussage ist prüfbar.** Befunde nennen Datei/Funktion, Änderungen nennen die Validierung.

---

## Zyklus 1 — 2026-11-30

### 1. Befund am Ist-Stand (vorher)

| # | Befund | Ort |
|---|--------|-----|
| B1 | Backend liefert bereits `now.headline`, `now.phases` (8 Phasen), `now.strategy`, `now.goals_count`, `now.missions_count`, `now.last_tool` — das Dashboard nutzte davon 4 Kacheln und eine Textzeile | `monitor_now.py:build_now_snapshot`, `dashboard.html:renderLiveOS` |
| B2 | „3D Memory Graph" zeichnete 20 **Zufallsknoten** ohne jeden Bezug zu Memory-Daten | `dashboard.html:init3DGraph` (`Math.random()`) |
| B3 | „Swarm Topology" war eine **hardcodierte** Hierarchie („main-662"), keine echten Goals/Missions | `dashboard.html:renderSwarmStage` |
| B4 | „Code Playground" meldete `Dynamic tool registered!` **ohne** API-Aufruf — eine Falschaussage in der UI | `dashboard.html:runPlaygroundCode` |
| B5 | „Neural Matrix" zeigte Platzhalter-Gewichte (0.95, 0.88, …), wenn `neural` leer war | `dashboard.html:renderNeuralStage` |
| B6 | WS-Nachrichten `audit`, `audit_event`, `system`, `ok`, `fehler`, `pong`, `directives` wurden empfangen und **verworfen** | `dashboard.html:handleWSMessage` |
| B7 | WS-Verbindung immer `location.host + '/ws'` — im lokalen Betrieb liegt der WS auf einem **eigenen Port**, die Verbindung konnte nie aufgehen; `/monitor_config` war ungenutzt | `dashboard.html:connect`, `monitor_server.py:monitor_config` |
| B8 | Ein Re-Render im 0.5 s-Push-Takt hätte Eingabefelder, Auswahl und Scrollposition zerstört | `monitor_server.py:_metric_pusher` |
| B9 | Externe Abhängigkeiten im UI: Google Fonts **und** three.js von cdnjs (ca. 600 KB) — Netzwerkzugriff aus einem local-first Dashboard | `dashboard.html:<head>` |
| B10 | Keine Tastaturbedienung, kein `prefers-reduced-motion`, keine `aria`-Auszeichnung | gesamtes UI |

### 2. Umgesetzt

| # | Änderung | Funktion |
|---|----------|----------|
| U1 | **Pipeline-Spine** im Cockpit: 8 Phasen (`Eingabe → Klassifikation → Retrieval → Strategie → Task → Ausführung → Bewertung → Gedächtnis`) mit echtem `done`/`active`/`idle` aus `now.phases` | Isaacs Signatur-Element — kein vergleichbares Projekt zeigt seine Kognitions-Pipeline |
| U2 | **KPI-Leiste** aus echten Werten (Phase, Intent, Interaktion, Tasks, Ziele, Missionen, Tools aktiv/gesamt, Provider) | Überblick ohne Klick |
| U3 | **Event-Stream** an echte `audit`/`audit_event`/`task_update`/`system`-Nachrichten (max. 250 Zeilen, Auto-Scroll nur wenn unten) | Beobachtbarkeit |
| U4 | **Trace-Waterfall** + Scrubber: Phasen als Balken, `ms` nur wenn im Trace vorhanden, sonst `—` | Trace-Replay ohne erfundene Dauer |
| U5 | **Topologie** ersetzt den Zufallsgraphen: konzentrische Ringe aus echten Tasks/Missionen/Zielen, klickbare Knoten mit Detailpanel; three.js-CDN entfernt | Ehrlichkeit + 600 KB weniger |
| U6 | **Ziele & Missionen** als eigene Ansicht inkl. `next_motivation` (Ziel, Subgoal, Score) | Bisher unsichtbare Goal-Autonomie |
| U7 | **Tool-Payload** statt Fake-Ausführung: erzeugt JSON für `POST /api/tools/add`, sendet nichts, führt nichts aus | Integrität |
| U8 | **Command Palette** (`Strg/Cmd + K`), Pfeiltasten/Enter/Esc, 10 Ansichten + 9 Aktionen | Tastatur-first |
| U9 | **Frische-Indikator**: `LIVE 0.4s` / `TRÄGE` / `STILL` / `KEINE DATEN` | unterscheidet „kein Problem" von „keine Daten" |
| U10 | **WS-Auflösung über `/monitor_config`** (same-origin im unified mode, sonst `ws_host:ws_port`) mit Fallback | lokaler Betrieb funktioniert wieder |
| U11 | **Signatur-basiertes Rendering**: Cockpit rendert nur bei echter Zustandsänderung, Header/Frische immer | 0.5 s-Push zerstört keine Eingaben mehr |
| U12 | **A11y**: `:focus-visible`, `aria-current`/`aria-live`/`role="log"`, Tastatur-Expand von Task-Karten, `prefers-reduced-motion` | Bedienbarkeit |
| U13 | **Optik**: Hairline-Messraster, Instrumentennaht an Panels, nummerierte Navigation, technische Mikro-Labels, Interface grau / Farbe nur für Daten | Eigenständigkeit statt generischem Neon-Dashboard |

### 3. Validierung (Zyklus 1)

```
py_compile (8 Kernmodule)                       OK
sanity_check.py                                 OK (nach `pip install flask` — monitor_api braucht Flask, steht nicht in requirements.txt)
unittest tests_phase_a_stabilization ...        267 Tests OK
HTML-Parser: Tag-Balance                        keine offenen Tags, keine Fehler
node --check (inline JS)                        OK
State-Key-Kontrakt gegen _build_state()         11 genutzte Keys, 0 unbekannt
Render-Harness (Node, leerer + voller State)    10 Renderer × 2 States, 0 Exception, 0 `undefined`/`NaN`
Server 0.0.0.0:3004                            HTTP 200, /monitor_config same-origin, /healthz ok
WebSocket-Payload                              8 Phasen, headline, strategy, goals/missions, 12 provider_configs
```

**Nicht geprüft:** visuelle Darstellung im Browser (kein Screenshot, kein Klick-Durchlauf).
Das Render-Harness prüft Markup-Erzeugung, nicht Layout oder Kontrast.

### 4. Externe Open-Source-Projekte (Recherche)

| Projekt | Nähe zu Isaac | Übernehmbares Muster | Nicht übernehmen |
|---------|---------------|----------------------|------------------|
| [PersonalClaw](https://github.com/PersonalClaw/PersonalClaw) | Sehr hoch: „agentic OS for one person", local-first, Goal-Loops, mehrschichtiges Gedächtnis, ein Dashboard | „Agent-Orb", der den aktuellen Zustand zeigt; „Needs you"-Liste; Tool-Schritt sagt, ob er liest/ändert/ausführt; Turn überlebt Gateway-Restart | Gesamtruntime (zweiter Kernel) |
| [Octopoda-OS](https://github.com/RyjoxTechnologies/Octopoda-OS) | Hoch: Memory + Observability, Loop-Erkennung, hash-chained Audit, Live-Dashboard | Loop-Detection als sichtbarer Alarm; Audit-Kette als UI-Beweis | pip-Paket als Abhängigkeit |
| [Incept5/mission-control](https://github.com/Incept5/mission-control) | Hoch (Form): lokales Dashboard für Agenten-Instanzen | Agent = Definition, Instanz = Lauf; Karte zeigt „was macht er JETZT" + Laufzeit + Kosten | Node/Express-Stack |
| [cortex-memory](https://github.com/jacobycoffin/cortex-memory) | Hoch: 2D-Physik-Karte + orbitierbare 3D-Konstellation, Timeline, Cognition-Lab, „plain-language health guidance" | „Cognition Lab" für Recall-Modi/Latenz/Abstention; Health-Hinweise in Klartext | Eigener Speicher als Quelle der Wahrheit |
| [localmem](https://github.com/jordanaftermidnight/localmem) | Mittel: 10-Panel-Dashboard (Health, Entries, Metrics, Alerts, Graph, Triples, Logs, Admin), localhost-only | Panel-Zuschnitt + „Alerts"-Tab; Bearer-Auth für Remote | Vite/React/dockview-Neubau |
| [OpenMemory](https://github.com/OpenTech-Lab/openmemory) | Mittel: Memory + Projekte + Entscheidungs-Historie + Kostenprognose, local-first | Entscheidungs-Checkpoints als eigene Ansicht | Feature-Breite |
| [prometheus-memory](https://github.com/hofstatter/prometheus-memory) | Mittel: Wissensgraph (d3-force, Glow, Hover-Aktivierung), Mermaid-Canvas des Agenten-Zustands | Agent-State-Diagramm automatisch aus Telemetrie | Eigener Speicher-Stack |
| [Friday](https://pypi.org/project/friday-ai-agent-harness/) | Hoch (Form): lokales Dashboard :7777 für Chat, Memory, Traces, Kosten; „Overview: clickable architecture map", „Graph: live triage topology … the door each turn took" | „the door each turn took" — pro Turn sichtbar, welchen Pfad er nahm | Eigenes Harness |
| [Token Meter](https://github.com/splunk/token-meter) | Hoch (Prinzip): local-first Kosten-/Nutzungs-Dashboard | **„Honest numbers": Schätzungen sind markiert, fehlende Evidenz bleibt „unavailable", nie `0`** | Coding-Agent-Fokus |
| [Agent-Otel-Kit](https://emergent.sh/news/agent-otel-kit-launches-otel-dashboards-ai) (16.11.2026) | Mittel: OTel + Grafana-Templates für Coding-Agenten | Token/Latenz/Fehlerrate in einer Ansicht | OTel-Doppeltyp (siehe Anti-Liste) |
| [Observal](http://dev.to/spanobserver/observal-ai-coding-agent-observability-sessions-and-traces-56j5) (15.11.2026) | Mittel: Sessions & Traces als „ground" | „Der Agent lief eine Stunde und lieferte nichts" als eigener Zustand | Session-Store als zweite Wahrheit |
| [TMA1](https://tma1.ai/) | Mittel: local-first Observability, die der Agent zurückliest | **Anomalie-Tab** (Retry-Loop = Kostenbremse), p50/p95 je Tool | Cloud-Bindung |
| [use-agent-os](https://github.com/use-agent-os/agent-os) | Niedrig (Domäne), hoch (Bauart): local-first, Keys lokal, Guardrails | Guardrail-Anzeige pro Aktion | Trading-Domäne |

**Bewertung:** Keines der Projekte zeigt eine **Kognitions-Pipeline** als
Hauptvisualisierung. Genau dort liegt Isaacs Alleinstellung — und die war bisher
unsichtbar. Alle anderen sind Session-/Trace-/Memory-Dashboards.

### 5. Übernommene UI-Muster (mit Quelle)

| Muster | Quelle | Umsetzung |
|--------|--------|-----------|
| Drei Schichten: Headline → Investigation → Detail | [autolearningagents](https://www.autolearningagents.com/ai-agent-observability/dashboards.php) | KPI-Leiste → Pipeline/Flags → Task-Trace |
| „Telemetry Freshness", um „kein Problem" von „keine Daten" zu trennen | [Microsoft Tech Community](https://techcommunity.microsoft.com/blog/appsonazureblog/dashboards-are-for-ai-agents-too-not-just-humans/4556383) | `#fresh`-Pill |
| Trace als Waterfall-Baum, messbar nach Dauer oder Kosten | [Microsoft Foundry Trace Replay](https://learn.microsoft.com/en-us/azure/foundry/observability/how-to/trace-agent-replay) | `traceRows()` |
| Karte sagt, was der Agent **jetzt** tut + Dauer | [agent-swarm.dev](https://www.agent-swarm.dev/blog/agent-dashboard-design) | Cockpit-Hero + „Laufender Task" |
| Graue Oberfläche, Farbe nur für Daten | [Artelier Design System](https://artelier.agency/design-system) | Tokens: Interface neutral, Akzente semantisch |
| Instrumentenbrett statt Cyberpunk: Haarlinien, technische Labels, reduzierte Bewegung | [cassette-ui](https://github.com/flxn/cassette-ui/blob/main/docs/design-system.md) | Messraster, `.eyebrow`, `prefers-reduced-motion` |
| 12-Spalten-Raster, dichte Panels, klare Gruppierung | [mission-control DESIGN.md](https://github.com/nexu-io/open-design/blob/main/design-systems/mission-control/DESIGN.md) | KPI-/Card-Grids |
| Zahlen brauchen eigene Typografie (Mono, tabellarisch) | [pixel-show](https://pixel-show.com/blog/designing-data-dense-dashboards) | JetBrains Mono für alle Werte |

### 6. Offene Punkte (priorisiert, nicht umgesetzt)

| Prio | Punkt | Warum |
|------|-------|-------|
| P1 | **Fonts selbst hosten** (`dashboard.html` lädt Google Fonts) | Ein local-first-Dashboard sollte beim Öffnen keine externe Anfrage auslösen. three.js ist bereits raus. |
| P1 | **Render-Harness als echten Test committen** (`tests_dashboard_render.py`, Node-Aufruf) | Das UI hat aktuell keine Testabdeckung; das Harness existiert nur temporär. |
| P1 | **Kosten/Latenz-Spalte** aus `audit`/`logic`-Stats | Token-Meter-Prinzip; `logic.stats()` liefert Daten, das UI zeigt sie nicht. |
| P2 | **Anomalie-Hinweis** (Task hängt, Retry-Schleife) | Aus `watchdog`-Status ableitbar; TMA1-Muster. |
| P2 | **„Needs you"-Liste** (offene Fragen + Direktiven + blockierte Aktionen) | PersonalClaw-Muster; `open_questions` ist bereits im State. |
| P2 | **Session-Replay-Diff** (zwei Traces nebeneinander) | agent-swarm-Empfehlung; braucht mehr Trace-Daten. |
| P3 | **Light-/High-Contrast-Theme** | Kontrast bei Sonnenlicht; Farbsystem ist darauf vorbereitet. |
| P3 | **AGENTS.md-Ausnahme dokumentieren**, falls Dashboard-Arbeit weiterläuft | Sonst widerspricht das Log der kanonischen Instruktion. |

### 7. Nicht angefasst

`isaac_core.py`, `executor.py`, `low_complexity.py`, `memory.py`, `relay.py`,
`constitution.py`, `privilege.py`, `tool_policy.py`, `monitor_server.py`, `monitor_now.py`
sowie alle Kernel-/Routing-/Persistenzpfade. **Null Backend-Änderungen.**

> Diese Aussage gilt für Zyklus 1. Zyklus 2 ergänzt **eine** additive Backend-Route
> (siehe Zyklus 2, Abschnitt 4) — keine Logikänderung.

---

## Zyklus 2 — 2026-11-30

**Ausgangslage:** Zyklus 1 hat das Cockpit auf echte Telemetrie umgestellt. Dieser
Zyklus arbeitet die Prioritätenliste aus Zyklus 1 Abschnitt 6 ab.

### 1. Abgearbeitete Punkte

| Prio | Punkt aus Zyklus 1 | Status | Umsetzung |
|------|--------------------|--------|-----------|
| P1 | Fonts selbst hosten | **umgesetzt** | 7 WOFF2 (latin) + OFL-Lizenzen unter `assets/fonts/`, `@font-face` lokal, Google-Fonts-`<link>` entfernt |
| P1 | Render-Harness als echter Test | **umgesetzt** | `tests_dashboard_render.py`: 6 Tests (Tag-Balance, keine externen Fonts/CDNs, keine Mock-Marker, State-Key-Kontrakt, `node --check`, Render aller 11 Ansichten gegen 2 State-Shapes). Node-Tests skippen sich ohne `node` |
| P1 | Kosten/Latenz-Spalte | **teilweise — Kosten verworfen** | Latenz je Phase aus echten `latency_ms`, Token-Summe aus `input_tokens`/`output_tokens`, Qualitätszähler aus `logic.stats()`, Audit-Volumen aus `audit.by_type`. Kosten: siehe Abschnitt 2 |
| P2 | Anomalie-Hinweis | **umgesetzt** | `watchdog.hung_tasks` / `watchdog.restarts` + auffällige `blacklist`-Einträge; Banner im Cockpit und Karte in „Signale“ |
| P2 | „Needs you"-Liste | **umgesetzt** | Pause, `now.constitution.blocked`, `open_questions`, `directives`, hängende Tasks — im Cockpit (Top 3) und vollständig in „Signale“ |
| P2 | Session-Replay-Diff | **offen** | siehe Abschnitt 2 |
| P3 | Light-/High-Contrast-Theme | **offen** | — |
| P3 | AGENTS.md-Ausnahme dokumentieren | **umgesetzt (Log-Ebene)** | Scope-Hinweis oben in dieser Datei. `AGENTS.md` selbst bleibt unverändert — das ist eine Owner-Entscheidung, kein Agenten-Edit |

**Neue Ansicht:** `Signale` (Nav 10) bündelt Anomalien, „Wartet auf dich“, Latenz pro
Phase, Qualitäts-Pipeline und Audit-Volumen. Cockpit zeigt zusätzlich KPI „Qualität“
und eine „Wartet auf dich“-Karte.

### 2. Bewusst verworfen (mit Begründung)

| Punkt | Warum nicht umgesetzt |
|-------|------------------------|
| **Kosten in €/$** | `_build_state()` liefert **keine Preisdaten**. Token-Zahlen sind vorhanden, Preise nicht. Eine Preistabelle im UI wäre erfunden und bei Provider-/Modellwechsel sofort falsch. Genau das ist das Muster, das eine KPMG-Auswertung vom 29.11.2026 beschreibt: 66 % der Unternehmen haben Kosten-Dashboards, aber nur 26 % volle Kostentransparenz. Ein Dashboard ohne echte Kostenquelle erzeugt Scheingenauigkeit. Stattdessen: Latenz (gemessen), Tokens (gezählt), plus sichtbarer Hinweis „Kosten: keine Preisdaten im State — bewusst nicht geschätzt“. |
| **Bestätigungswarteschlange in „Needs you“** | Es gibt in `_build_state()` keine Queue. `gate.status_dict()` liefert nur `paused`/`directives`/`owner`; `owner_action.py` enthält keine Warteschlange. „Needs you“ nutzt deshalb die tatsächlich vorhandenen Signale. Eine additive State-Erweiterung wäre möglich, aber für den Punkt nicht zwingend. |
| **Session-Replay-Diff** | Setzt zwei Tasks mit vergleichbaren Traces voraus. Im geprüften Lauf gab es 0 Tasks — die Abnahme wäre nicht belegbar gewesen. Verschoben auf Zyklus 3, wenn echte Task-Daten vorliegen. |

### 3. Neue Befunde

| # | Befund | Ort |
|---|--------|-----|
| B11 | Traces schreiben die Dauer als `latency_ms` (teils `model_call_ms`), der Waterfall las nur `data.ms` → **jede Dauer erschien als „—“**, obwohl Messwerte existierten | `dashboard.html:traceRows` vs. `decision_trace.py:281-311` |
| B12 | Ohne statische Route hätte Self-Hosting der Fonts zu 404 geführt; `DashboardHTTPServer` lieferte nur `/` und APIs | `monitor_server.py` |
| B13 | aiohttp liefert `.woff2` als `application/octet-stream` (Python-`mimetypes` kennt den Typ nicht) | `monitor_server.py` |
| B14 | Bei 1024 px war die Spine abgeschnitten („BEWERTU…“ + Scrollbalken), „KLASSIFIKATION“ brach mitten im Wort um, der schmale Rail zeigte Fragmente („C“, „WS“, „SYSTEM“), „⌘K Befehl“ brach um | `dashboard.html` (CSS) |
| B15 | `watchdog.stats()["running"]` ist ein **Bool**, kein Zähler — UI darf daraus keine Zahl ableiten | `watchdog.py:642` |
| B16 | Kein Favicon → 404 in jeder Browser-Konsole | `dashboard.html` |

### 4. Additive Backend-Änderung (begründet)

`monitor_server.py`, **+7 Zeilen**, ausschließlich in `DashboardHTTPServer.start()`:

```python
mimetypes.add_type("font/woff2", ".woff2")
app.router.add_static("/assets", assets_dir, show_index=False, follow_symlinks=False)
```

**Grund:** P1 („Fonts selbst hosten“) ist ohne Auslieferung nicht erfüllbar. Die
Alternative wäre ~245 KB Base64 im HTML gewesen. Die Route ist auf das
Projektverzeichnis `assets/` beschränkt, ohne Symlink-Verfolgung, und ersetzt keine
bestehende Route. **Keine** Änderung an Routing, Kernel, Privilege, Persistenz oder
`_build_state()`. `sanity_check.py` und die Suite sind danach grün (Abschnitt 5).

### 5. Validierung

| Prüfung | Ergebnis |
|---------|----------|
| `py_compile` (inkl. geändertem `monitor_server.py`) | OK |
| `sanity_check.py` | OK |
| `unittest` Kernmodule (3) | OK |
| `unittest tests_dashboard_render` (neu) | 6 Tests OK |
| Volle Suite (4 Module) | **273 Tests OK** |
| HTML-Tag-Balance | keine offenen Tags, keine Fehler |
| `node --check` (inline JS) | OK |
| State-Key-Kontrakt | 11 genutzte Keys, 0 unbekannt |
| Render-Harness (11 Ansichten × 2 States) | 0 Exception, 0 `undefined`/`NaN`/`[object Object]`, Latenz aus `latency_ms` belegt (830 ms) |
| Server | HTTP 200 auf `/`, `/monitor_config`, `/healthz`, Preview-Host-Header |
| Assets | `space-grotesk-400.woff2` 200 (22 288 B), `jetbrains-mono-400.woff2` 200 (31 432 B), OFL 200 |
| WebSocket | `init`-Payload mit **8 echten Phasen** (`input…memory`), `watchdog`, `logic`, `audit.by_type` |

### 6. Darstellungs-Check (erstmals echt, im Browser)

Cloud-Browser, 1024 × 768, gegen den laufenden Server:

- `document.fonts.status = loaded`; Space Grotesk und JetBrains Mono von `/assets` geladen (6 Faces aktiv, 700er ungenutzt → lazy)
- `WS ONLINE`, Frische-Pill `LIVE 0.1s`, 8 Spine-Steps, 9 KPIs, 11 Nav-Einträge
- `spine.scrollWidth == spine.clientWidth` (573/573) → keine abgeschnittene Phase
- `header.scrollWidth == header.clientWidth` (1024/1024), `documentElement` ohne Überlauf
- Nach dem Favicon-Fix: **0 fehlgeschlagene Ressourcen** im Ladevorgang
- Screenshots: `artifacts/zyklus2-cockpit.png`, `artifacts/zyklus2-signale.png`

**Grenzen dieses Checks:** nur eine Auflösung (1024 × 768); kein mobiler Breakpoint
(< 700 px), kein Kontrast-/WCAG-Audit, kein Klick-Durchlauf aller 11 Ansichten im
Browser (die anderen 9 deckt das Node-Harness ab). Der Zustand war `idle` — ein
Cockpit mit laufendem Task und gefülltem Waterfall ist **nicht** visuell belegt.

### 7. Fortgeschriebene Recherche

**Neue Open-Source-Nachbarn** (Ergänzung, kein Ersatz für Zyklus 1 Abschnitt 4):

| Projekt | Stand | Übernehmbares Muster |
|---------|-------|----------------------|
| [MT3K-AGENT-OS](https://github.com/MondoBoricua/MT3K-AGENT-OS) | angelegt 11.11.2026, MIT | „Mission-Control-Wall“ je Agent-CLI + Wissensgraph mit „map confidence“ und Token-Ersparnis |
| [MemexOS](https://github.com/liushengyu/memexos) | 02.11.2026, MIT | Quelle einmal lesen, in geprüfte Wiki-Seiten kompilieren (`ingest/query/lint`) — Muster für Isaacs `procedure_memory` |
| [dreamd](https://dreamd.dev/) | v1.3.2, 18.11.2026, Apache-2.0 | „Every recall can be traced to the memory that drove it“ — **Herkunftsnachweis pro Erinnerung**; direkt übertragbar auf Isaacs Retrieval-Trace |
| [kumard3/agent-memory](https://github.com/kumard3/agent-memory) | 24.11.2026 | „Master context“ + Session-Handoffs (in progress / next steps / blockers) |
| [Token Telemetry](https://tokentelemetry.com/) | MIT, lokal | Sessions über Agenten hinweg, Kosten **aus vorhandenen Logs** statt Schätzung — bestätigt die Entscheidung, Kosten nur mit echter Quelle zu zeigen |
| [CoWork-OS](https://github.com/cowork-os/cowork-os) | MIT | „Every action is visible and approvable before it runs“ — Freigabe vor Ausführung als UI-Primitive |
| [AgentTeams](https://github.com/agentscope-ai/AgentTeams) | v1.2.8, 20.11.2026 | Dashboard v1.4.3: klarer Tool-Call-Fortschritt, Task-Boards |
| [traceroot](https://github.com/traceroot-ai/traceroot) | Update 30.11.2026, 1.5k★ | „Find where your agents fail, dispatch your coding agent to fix it“ — Fehler → Fix als Schleife |
| [logfire](https://github.com/pydantic/logfire) | Update 27.11.2026, 4.6k★ | Offene Telemetrie auf OTel-Basis |

**Neue Online-Einträge** (mit Datum):

| Datum | Eintrag | Relevanz für Isaac |
|-------|---------|--------------------|
| 2026-11-30 | OpenAI schaltet Agent Builder, Evals und `/v1/prompts` ab ([dev.to](https://dev.to/suraj_khaitan_f893c243958/openai-is-shutting-down-agent-builder-your-agents-should-outlive-their-platform-228p)) | Bestätigt local-first/portable Telemetrie: Plattform-Dashboards verschwinden, eigene Daten bleiben |
| 2026-11-29 | „Agent Briefing“: KPMG — 66 % haben Kosten-Dashboards, nur 26 % volle Kostensicht ([undisconnected.blog](https://www.undisconnected.blog/p/agent-briefing-29-november-2026)) | **Grundlage der Kosten-Entscheidung** in Abschnitt 2 |
| 2026-11-29 | WebBrain: Open-Source-Browser-Agent für lokale LLMs ([emergent.sh](https://emergent.sh/news/webbrain-open-source-browser-agent-launches)) | Browser-Pfad ohne Cloud — passt zu `browser.py` |
| 2026-11-29 | Evolving Profile: local-first Memory-OS ([emergent.sh](https://emergent.sh/news/evolving-profile-local-first-ai-memory-os)) | Persistenz über Sessions, ohne Server |
| 2026-11-28 | Marktbericht „AI Agent Observability“ ([newmarketpitch](https://newmarketpitch.com/pages/ai-agent-observability)) | Kategorien-Benchmark |
| 2026-11-27 | GitHub-Topic `agent-observability`: traceroot 1.5k★, logfire 4.6k★, Laminar ([GitHub](http://github.itlym.cn/topics/agent-observability?o=desc&s=forks)) | Wettbewerbsbild |
| 2026-11-26 | Coralogix: MCP-Server-Katalog mit **P50/P95/P99-Latenz** je Server ([Coralogix Docs](https://coralogix.com/docs/user-guides/release-notes/ai-observability/)) | Vorlage für Perzentile je Tool/Phase (Zyklus 3) |
| 2026-11-26 | New Relic/Domino’s: „Top-Level-Dashboard behauptet, alles sei okay“ ([New Relic](https://newrelic.com/blog/observability/dominos-ai-incident-response)) | Genau das verhindert der Frische-Indikator + Anomalie-Banner |
| 2026-11-20 | AgentTeams v1.2.8 / Dashboard v1.4.3 ([GitHub](https://github.com/agentscope-ai/AgentTeams)) | Tool-Call-Fortschritt als UI-Element |
| 2026-11-18 | dreamd v1.3.2 ([dreamd.dev](https://dreamd.dev/)) | Recall-Herkunft |
| 2026-11-16 | Agent-Otel-Kit: OTel-Dashboards für Coding-Agenten ([emergent.sh](https://emergent.sh/news/agent-otel-kit-launches-otel-dashboards-ai)) | Token/Latenz/Fehler in einer Ansicht |
| 2026-11-14 | Google Cloud: Agent-Observability über BigQuery/Looker ([Google Cloud Blog](https://cloud.google.com/blog/products/data-analytics/enterprise-ai-agent-observability-with-bigquery-and-looker)) | Telemetrie in eigenen Tabellen |

**Muster, das sich bestätigt:** Kein Projekt zeigt eine Kognitions-Pipeline als
Hauptvisualisierung. Der Strich, den Isaac ziehen kann, bleibt die **sichtbare
Kausalität** (Phase → Trace → Herkunft), nicht ein weiteres Trace-Backend.

### 8. Offene Prioritäten Zyklus 3

| Prio | Punkt | Anmerkung |
|------|-------|-----------|
| P1 | **Dashboard im echten Task-Lauf prüfen** | Bisher nur `idle` verifiziert; Waterfall, Anomalie-Banner und Latenz brauchen einen laufenden Task |
| P1 | **Perzentile (P50/P95) je Phase/Tool** | Coralogix-Muster; aus `latency_ms` berechenbar, sobald genug Traces da sind |
| P2 | **Session-Replay-Diff** | wartet auf zwei vergleichbare Tasks |
| P2 | **Recall-Herkunft anzeigen** (dreamd-Muster) | welche Memory-/Procedure-Einträge den Antwortpfad getragen haben |
| P2 | **Bestätigungswarteschlange in „Needs you“** | erst wenn `owner_action`/`_build_state()` sie liefert |
| P3 | Light-/High-Contrast-Theme | Farbsystem ist darauf vorbereitet |
| P3 | Mobiler Breakpoint < 700 px + Kontrast-Audit | visuell ungeprüft |
| P3 | `AGENTS.md`-Ausnahme formalisieren | Owner-Entscheidung |

### 9. Nicht angefasst

`isaac_core.py`, `executor.py`, `low_complexity.py`, `memory.py`, `relay.py`,
`constitution.py`, `privilege.py`, `tool_policy.py`, `monitor_now.py`, `_build_state()`.
Einzige Backend-Änderung: die statische `/assets`-Route (Abschnitt 4).

---

## Zyklus 3 — 2026-11-30 (dritter 30-Minuten-Takt)

### 1. Auftrag und Ausgangslage

Zyklus 2 hinterließ zwei P1-Punkte: (a) das Dashboard war nur im Zustand `idle`
visuell belegt, (b) Perzentile je Phase fehlten. Genau dort setzt dieser Zyklus
an — die Liste wurde nicht neu erfunden, sondern abgearbeitet.

### 2. Umgesetzte Punkte

| Prio | Punkt | Umsetzung | Echte Datenquelle |
|------|-------|-----------|-------------------|
| P1 | Dashboard im echten Task-Lauf prüfen | `isaac_core.py` statt `monitor_server.py` gestartet, 4 echte Tasks über den echten Kernel-Pfad erzeugt (3× `failed`, 1× `done` mit 25 Trace-Einträgen). Dabei drei echte Bugs gefunden und behoben (B17–B19) | `task_update`/`tasks` des Executors |
| P1 | Perzentile P50/P95 je Phase | Nearest-Rank-Perzentil über alle `latency_ms` je Phase; Anzeige `p50 / p95 · n=`; bei `n<5` sichtbarer Hinweis „Perzentile sind Hinweise, keine Statistik"; Phasen ohne Messung werden zusammengefasst statt als `n/a`-Rauschen gelistet | `decision_trace[].data.latency_ms` |
| P2 | Session-Replay-Diff | „Trace-Vergleich" in *Tasks & Trace*: zwei Tasks per Auswahl, Zeile je Phase mit A-, B-Wert, Δ (B−A) und Token-Summen; nur Zeilen mit Messung oder Struktur-Unterschied, Rest als Zähler ausgewiesen | `decision_trace` zweier Tasks |
| P2 | Recall-Herkunft | Karte in *Signale* (Summe über alle Traces) und Chips im Task-Detail: Fakten, Prozeduren, offene Fragen, Code-Dateien — mit explizitem Hinweis „Typ-Ebene, keine Eintrags-IDs" | `decision_trace[].data` der `retrieval`-Phase |
| P2 | Provider-Latenz | Karte mit `avg_latenz`, Fehlern, Timeouts, Blacklist-/Quarantäne-Status je Provider | `blacklist[]` (`ProviderStats.to_dict`) |
| P3 | Mobiler Breakpoint < 700 px | Nav wird zur horizontalen Leiste (Tap-Target ≥ 44 px), Spine als 4×2-Raster ohne Linienverbinder, KPI-Grid 2-spaltig, Diff-Grid kompakt; `width:100%`-Vererbung der Nav-Items korrigiert (sonst unsichtbare Leiste) | — |

### 3. Verworfene Punkte (mit Begründung)

| Punkt | Begründung |
|-------|-----------|
| **Bestätigungswarteschlange in „Needs you"** | Erneut geprüft: `gate.status_dict()` liefert `paused`, `directives`, `owner_action`-Flags — es gibt keine Queue mit Einträgen. Eine Liste ohne Datenquelle wäre ein Platzhalter. Bleibt verworfen, bis der Gate eine Queue führt. |
| **Light-/High-Contrast-Theme** | Auf Zyklus 4 verschoben, nicht stillgelegt: ein viertes Theme ohne gemessene Kontrastwerte wäre eine Optik-Behauptung. Zyklus 4 rechnet WCAG-Kontraste im Render-Harness und entscheidet dann. |
| **Perzentile je Tool** | Der Trace zeichnet Tool-Latenz nicht als `latency_ms` je Tool auf (nur `tool_calls` mit `ms` im Tool-Log). Phase-Ebene ist die belastbare Grenze; Tool-Perzentile bräuchten eine additive Trace-Erweiterung — als offener Punkt notiert, nicht heimlich weggelassen. |

### 4. Additive Backend-Änderungen

**Keine.** Dieser Zyklus ändert ausschließlich `dashboard.html` und
`tests_dashboard_render.py`. `isaac_core.py`, `executor.py`, `decision_trace.py`,
`memory.py`, `relay.py`, `_build_state()` bleiben unangetastet. Die Tasks im
Lauf sind echte Laufzeitdaten aus dem normalen Kernel-Pfad, keine injizierten
Fixtures.

### 5. Befunde

| ID | Befund | Wirkung |
|----|--------|---------|
| B17 | Die `tasks`-WebSocket-Nachricht rendert nur bei `nav in ('tasks','structure')` neu. Cockpit und *Signale* blieben dauerhaft leer, obwohl der Payload 4 Tasks (51 KB) enthielt — **das war die eigentliche Ursache der „nur idle"-Lücke aus Zyklus 2** | `renderIfTasksChanged()` mit `taskSignature()`; Cockpit/Tasks/Structure/Signale rendern bei Task-Änderung; Regressionstest im Harness |
| B18 | `blacklistRows()` filterte auf Keys `fail|error|block|denied` — die echte `ProviderStats`-Form heißt `fehler`, `timeouts`, `blacklisted`, `guardrail_quarantined`. Der Filter konnte **nie** feuern | Auf echte Keys umgestellt, generischer Fallback entfernt |
| B19 | Fehlgeschlagene Tasks tauchten in keiner Anomalie auf, obwohl `executor.by_status.failed` sie zählt | Anomaliequelle „Task" mit Anzahl, ID und Fehlertext (real: 3 fehlgeschlagene Tasks sichtbar) |
| B20 | `avg_latenz` ist in **Sekunden** und `0.0` ohne Messung — eine Anzeige als „ms" hätte um Faktor 1000 gelogen | Anzeige mit `s` und zwei Dezimalstellen; Provider ohne Messung werden ausgeblendet |
| B21 | Task-Detail zeigte den Antwortpfad ohne Herkunft der Erinnerung | Recall-Chips im Detail, Summenkarte in *Signale* |

### 6. Validierung (alles nach den letzten Edits ausgeführt)

| Prüfung | Ergebnis |
|---------|----------|
| `node --check` auf dem Inline-Skript | OK |
| `.venv/bin/python -m unittest tests_phase_a_stabilization tests_state_io tests_provider_configuration tests_dashboard_render` | **273 Tests OK** (inkl. 6 Dashboard-Contract-Tests) |
| `sanity_check.py` | `Ergebnis: OK` |
| HTML-Tag-Balance (`tests_dashboard_render`) | OK |
| State-Key-Kontrakt gegen `_build_state()` | OK |
| Node-Render-Harness (leer + voll, 11 Ansichten) | OK, keine `undefined`/`NaN`/`[object Object]` |
| Neue Contract-Asserts | Blacklist in echter `ProviderStats`-Form, Provider-Latenz `1.42s`, Recall-Zähler, Trace-Vergleich, Tasks-Nachricht rendert Signale neu |
| `GET /` | 200 |
| `GET /monitor_config` | 200 |
| WS `init` | 8 Phasen `input … memory` |
| WS `tasks` | 4 Tasks, 51 508 B |
| Browser (Cloud, 1440×900) | 0 Konsolenfehler, 0 fehlgeschlagene Requests, `overflowX = 0` |
| Browser (390×844) | `overflowX = 0`, Nav-Leiste 44-px-Targets, Spine 4 Spalten, KPI 2 Spalten |

### 7. Browser-Beleg für den nicht-leeren Zustand

Erzeugt über den echten Kernel, nicht über Fixtures:

```
2d729789 failed chat  trace=7   "Was ist 2+2?"        → [RELAY] Alle Provider fehlgeschlagen.
6a4ef72e failed chat  trace=7   "Und?"
7a0b72a6 failed chat  trace=7   "Erkläre mir das Wetter als sprachliches Motiv …"
3662b7f2 done   search trace=25 "Suche: Wetter Berlin"
```

Gemessen im Browser nach dem Fix von B17:

* Cockpit: Banner „2 Signal(e) · 1 Task(s) seit über 300s ohne Fortschritt ·
  3 Task(s) fehlgeschlagen · zuletzt 6a4ef72e — [RELAY] Alle Provider fehlgeschlagen.",
  9 KPIs, 8 Spine-Schritte, `TASKS 4`.
* *Signale*: Latenz `execution 2ms / 3ms · n=3`, „10 weitere Phase(n) im Trace
  ohne Zeitmessung", Hinweis auf kleine Stichprobe, Herkunft `11 Fakten /
  6 Prozeduren / 0 Fragen / 0 Code-Dateien`.
* *Tasks & Trace*: Vergleich `7a0b72a6 ↔ 6a4ef72e`, `execution 3ms / 1ms / −2ms`,
  `1360 / 1429 T`.
* Screenshots: `artifacts/zyklus3-cockpit.png`, `artifacts/zyklus3-signale.png`,
  `artifacts/zyklus3-trace-diff.png`, `artifacts/zyklus3-mobil-390.png`.

Die drei fehlgeschlagenen Tasks sind echt: in dieser Umgebung ist kein
Provider-Schlüssel gesetzt (`active_provider: null`, Relay-Primary `ollama`
ohne laufenden Ollama-Dienst). Der Fehlerpfad ist damit belegt, der
Erfolgspfad nur über den einen `search`-Task — das bleibt eine Grenze dieser
Abnahme und steht in den offenen Punkten.

### 8. Recherche (Fortschreibung, kein Ersatz)

**Neue Open-Source-Nachbarn:**

| Projekt | Stand | Relevanz |
|---------|-------|----------|
| [agenttrail](https://github.com/sodiumsun/agenttrail) | 998★, Momentum 71/100 (Observability Index, 03.11.2026) | „Live map of what each agent is working on" — nächster Verwandter zur Topologie-Ansicht |
| [agentplay](https://github.com/Entelligence-AI/agentplay) | 356★, Momentum 71/100 | „Replay coding agent sessions as a map and a timeline" — bestätigt den Trace-Vergleich |
| [AgentTrace](https://github.com/FishRaposo/agenttrace) | 2026-05-31, offline-first | **Run-Diffing** + Replay + Kostenzuordnung — deckt sich mit dem Zyklus-3-Diff |
| [TokenTelemetry](https://tokentelemetry.com/) | 108★, 100 % lokal, MIT | Tokens/Kosten aus lokalen Logs, kein SDK — local-first wie Isaac |
| [Agents Trail](https://camtrik.github.io/agent-trail) | npm, lokal | Session-Replay, Subagent-Bäume, Tool-Call-Inspektor |
| [awesome-agent-observability](https://github.com/anhermon/awesome-agent-observability) | Tabelle verifiziert 2026-11-16 | Lizenz-/Self-host-/OTLP-Vergleich als Referenz |

**Neue Online-Einträge:**

| Datum | Eintrag | Relevanz für Isaac |
|-------|---------|--------------------|
| 2026-11-16 | PostHog: Vergleich offener LLM-Observability-Tools ([posthog.com](https://posthog.com/compare/best-open-source-llm-observability-tools)) | Opik 2.0 fokussiert Agenten + Coding-Costs — Benchmark für die Kostenlücke |
| 2026-11-16 | awesome-agent-observability: Vergleichstabelle ([GitHub](https://github.com/anhermon/awesome-agent-observability)) | Zeigt: alle Nachbarn sind Trace-Backends, keiner zeigt Kognition als Hauptbild |
| 2026-11-15 | Observal: „sessions and traces" ([dev.to](https://dev.to/spanobserver/observal-ai-coding-agent-observability-sessions-and-traces-56j5)) | 4,3k★, Session als kleinste Einheit — passt zum Trace-Vergleich |
| 2026-11-15 | arXiv 2611.19982: ITOps Observability Studio (IBM) ([arXiv](https://arxiv.org/html/2611.19982v1)) | Agenten mit „agent analytics" instrumentiert; Evaluierung per Model-Judge — Muster für Qualitäts-KPI |
| 2026-11-03 | Observability Index: Ranking nach Momentum ([kymatalabs](https://observability.kymatalabs.com/)) | langwatch 5,0k★, latitude 4,7k★, logfire 4,5k★, helicone 6,3k★ |
| 2026-11-16 | Agent-Otel-Kit gestartet ([emergent.sh](https://emergent.sh/news/agent-otel-kit-launches-otel-dashboards-ai)) | OTel + Grafana für Coding-Agenten (bereits in Zyklus 2 gelistet, hier als Bestätigung) |
| 2026-08-14 | AIDiveForge: Open-Source-LLM-Observability ([aidiveforge](https://aidiveforge.com/open-source-llm-observability)) | TokenTelemetry/AgentMeter: Kosten-Anomalien statt Kosten-Schätzung |

**Muster, das sich bestätigt:** Die Nachbarn liefern Sessions, Spans und Kosten.
Kein Projekt zeigt die Kognitions-Pipeline als Hauptvisualisierung und keines
vergleicht zwei Läufe entlang der Entscheidungsphasen. Der Diff auf
Phasen-Ebene bleibt Isaacs Alleinstellung — und ist jetzt sichtbar.

### 9. Offene Prioritäten Zyklus 4

| Prio | Punkt | Anmerkung |
|------|-------|-----------|
| P1 | Erfolgspfad im Browser belegen | Der `done`-Task lief ohne Provider-Modell; ein echter Modellaufruf braucht einen Schlüssel (Owner) |
| P1 | Light-/High-Contrast-Theme **mit gemessenem Kontrast** | WCAG-Rechnung im Harness, dann entscheiden (Zyklus 3 bewusst verworfen) |
| P2 | Perzentile je Tool | Braucht `latency_ms` je Tool-Call im Trace (additive Backend-Erweiterung) |
| P2 | Recall-Herkunft bis auf Eintrags-IDs | `retrieval`-Trace müsste IDs statt nur Zähler aufnehmen |
| P2 | Provider-Latenz als Zeitreihe | `avg_latenz` ist ein laufender Durchschnitt ohne Historie |
| P3 | Diff um Tool-Calls erweitern | agentplay/AgentTrace-Muster |
| P3 | `AGENTS.md`-Ausnahme formalisieren | Owner-Entscheidung |

---

## Zyklus 4 — 2026-11-30 (vierter 30-Minuten-Takt)

### 1. Auftrag und Ausgangslage

Zyklus 3 hinterließ sieben Punkte. Dieser Zyklus nimmt die beiden P1-Punkte:
Light-Theme mit **gerechneten** WCAG-Kontrasten und Provider-Latenz als Verlauf.
Vor dem Bauen wurde geprüft, welche Daten der Zustand tatsächlich hergibt —
mit einem unbequemen Ergebnis (B22).

### 2. Umgesetzte Punkte

| Prio | Punkt | Umsetzung | Echte Datenquelle |
|------|-------|-----------|-------------------|
| P1 | **Light-Theme mit gerechneten Kontrasten** | Viertes Theme `studio-light` (Papier-Palette, `color-scheme: light`). Neues Panel *Runtime → Kontrast (WCAG 2.1)* rechnet für das aktive Theme `(L1 + 0.05) / (L2 + 0.05)` aus den **aktiven CSS-Variablen** und zeigt je Paar Verhältnis + Stufe (AAA/AA/AA groß/zu niedrig). Zusätzlich prüft `TestThemeContrast` rechnerisch **alle vier Themes** gegen einen festen Kontrakt | CSS-Variablen des Themes, WCAG-2.1-Formel |
| P1 | **Latenz als Verlauf** | Neue Karte *Latenz je Lauf* in *Signale*: Sparkline der Modellaufrufe (`model_call` / `model_call_failed`) chronologisch, p50/p95/max, Aufschlüsselung je Provider inkl. Fehlschlägen, zweite Sparkline der `task.dauer` je Lauf. Balken rot = fehlgeschlagen | `decision_trace[].data.latency_ms/provider/ok`, `task.dauer` |
| P2 | **Track-Farbe als Token** | `--track` ersetzt zwei hartkodierte `rgba(255,255,255,…)`-Hintergründe; im Light-Theme sonst unsichtbar | — |
| P2 | **Dark-Themes nachgezogen** | `--text-dim` in allen drei Dark-Themes angehoben (lagen bei 2,85–3,25:1 auf Karten), `cyber-emerald --accent-rose` von 4,40:1 auf 5,41:1 | WCAG-Rechnung |

### 3. Verworfen, blockiert, offen

| Punkt | Status | Begründung |
|-------|--------|-----------|
| **Erfolgspfad im Browser** | **blockiert** | Braucht einen Provider-Schlüssel des Owners. In dieser Umgebung: `active_provider: null`, Relay-Primary `ollama` ohne Dienst. Der Schlüssel wird nicht erfunden und der Pfad nicht umgangen — die drei Fehlläufe bleiben echte Fehlläufe. |
| **Provider-Zeitreihe aus `ProviderStats`** | **verworfen** | Der Zustand gibt keine Historie her **und** die Statistik wird nie befüllt: `record_success()` / `record_failure()` haben im ganzen Repo keinen Aufrufer (B22). Eine Backend-Historie zu bauen, die nie einen Wert sieht, wäre toter Code. Stattdessen Verlauf aus den Decision Traces — dort steht pro Lauf der Provider und die Dauer. |
| **Recall-Herkunft bis Eintrags-IDs** | offen | `retrieval`-Trace entsteht in `memory.py` (BLAU-Kern). Zähler→IDs ist keine additive Ergänzung am Rand, sondern ein Eingriff in den Retrieval-Pfad; ohne Freigabe nicht in diesem Zyklus. |
| **Perzentile je Tool** | erneut verworfen | Zweiter Beleg: `execution_succeeded` trägt `identifier/name/via`, aber **keine** Dauer. Tool-Latenz existiert im Trace nicht. |
| **`AGENTS.md`-Ausnahme** | offen | Owner-Entscheidung, unverändert. |

### 4. Additive Backend-Änderungen

**Keine.** Geändert wurden ausschließlich `dashboard.html` und
`tests_dashboard_render.py`. `watchdog.py` wurde nur **gelesen** — die Tatsache,
dass dort Statistik-Methoden ohne Aufrufer liegen, ist ein Befund, kein Auftrag
zum Umbau: eine Verdrahtung würde adaptives Blacklisting aktivieren und damit
Laufzeitverhalten ändern.

### 5. Befunde

| ID | Befund | Wirkung |
|----|--------|---------|
| B22 | `ProviderStats.record_success()` und `record_failure()` haben **keinen Aufrufer** im Repository. `avg_latenz`, `fehler`, `timeouts`, `blacklisted` können deshalb nie einen Wert annehmen — die Provider-Karte konnte strukturell nie Daten zeigen | Verlauf aus `decision_trace` gebaut; Karte sagt jetzt offen, warum `avg_latenz` leer ist |
| B23 | `--text-dim` lag in allen Dark-Themes unter 3:1 auf Karten (2,85 / 2,85 / 3,25) — Mikro-Labels waren zu blass für AA | Angehoben auf 3,33 / 3,32 / 3,86 |
| B24 | `cyber-emerald --accent-rose` = 4,40:1 auf Karte, knapp unter 4,5 | Auf `#ff5d80` (5,41:1) korrigiert |
| B25 | `.meter-track` / `.wf-track` nutzten hartkodiertes Weiß-Alpha — im Light-Theme unsichtbar | Token `--track`, im Light-Theme dunkles Alpha |
| B26 | Light-Theme braucht `color-scheme: light`, sonst rendern Selects/Scrollbars dunkel | Gesetzt, Theme-Auswahl um `Studio Light` erweitert |

### 6. Validierung (alles nach den letzten Edits ausgeführt)

| Prüfung | Ergebnis |
|---------|----------|
| `node --check` (Inline-Skript) | OK |
| `unittest` gesamt (4 Module) | **276 Tests OK** (9 Dashboard-Contract-Tests) |
| `TestThemeContrast` (neu) | 4 Themes × 11 Paare gerechnet, 0 Verstöße; Referenz Schwarz/Weiß = 21,00:1 |
| `sanity_check.py` | `Ergebnis: OK` |
| Tag-Balance / State-Key-Kontrakt / Render-Harness | OK (11 Ansichten × 2 States, keine `undefined`/`NaN`) |
| Browser (Light, 1440×900) | 0 Konsolenfehler, 0 fehlgeschlagene Requests, `overflowX = 0` |
| Browser (Light, 390×844) | `overflowX = 0`, Verlauf sichtbar (7 Spark-Balken), Kontrast-Panel 10 Zeilen |
| Kontrast-Panel im Browser | Panel 17,82 · Karte 15,86 · Sekundär 7,28/6,48 · Mikro 5,54/4,93 · Cyan 4,97 · Amber 4,83 · Emerald 5,83 · Rose 6,08 |

### 7. Browser-Beleg (neue Zustände, echte Task-Daten)

Alle Werte stammen aus den vier echten Tasks aus Zyklus 3 (3× `failed`, 1× `done`):

* **Light Cockpit**: `data-theme=studio-light`, Body-Hintergrund `rgb(244,246,250)`,
  9 KPIs, 8 Spine-Schritte, Banner „3 Task(s) fehlgeschlagen".
* **Light Signale**: *Latenz je Lauf* zeigt `3 Modellaufrufe · 4 Task-Dauern`,
  Balken `2ms / 3ms` (rot = fehlgeschlagen), p50 2ms · p95 3ms · max 3ms,
  Provider-Aufschlüsselung „ohne Provider · 3 Aufrufe · 3 fehlgeschlagen",
  Task-Dauer-Sparkline mit dem 18,75-s-`search`-Lauf.
* **Light Runtime**: Kontrast-Panel mit 10 gerechneten Paaren (siehe Tabelle).
* **390 px**: dieselben Karten, `overflowX = 0`, keine Überlappung.

Screenshots: `artifacts/zyklus4-light-cockpit.png`,
`artifacts/zyklus4-light-signale.png`, `artifacts/zyklus4-light-kontrast.png`,
`artifacts/zyklus4-light-mobil-390.png`.

Ehrliche Grenze: Modellaufrufe sind in diesem Lauf **alle fehlgeschlagen**
(Provider `none`). Der Verlauf zeigt damit reale Fehlpfad-Latenz, nicht die
Latenz eines erfolgreichen Modells — dafür fehlt der Schlüssel (blockiert).

### 8. Recherche (Fortschreibung, kein Ersatz)

**Neue Open-Source-Nachbarn:**

| Projekt | Stand | Relevanz |
|---------|-------|----------|
| [agent-trace-viewer](https://github.com/kallist/agent-trace-viewer) | lokal, Browser-only | Klassifiziert `run/llm/retrieval/tool/memory`-Events — dieselbe Phasen-Idee wie Isaacs Trace, aber ohne Pipeline-Sicht |
| [session-lens](https://hermes-agent.nousresearch.com/marketplace/session-lens) | Hermes-Plugin | Read-only: Kosten je Session/Turn, Provider-Quotas, Prompt-Cache-Gesundheit — Vorbild für die Provider-Karte, die bei Isaac noch keine Daten hat (B22) |
| [Sessions Viewer](https://sessions-viewer.js-bridge.com/) | Open Source | Sieben Coding-CLIs in einer Ansicht — Session-Replay über Werkzeuggrenzen |

**Neue Online-Einträge:**

| Datum | Eintrag | Relevanz für Isaac |
|-------|---------|--------------------|
| 2026-11-24 | MLflow: Datadog vs. Open Source ([mlflow.org](https://mlflow.org/articles/datadog-llm-observability-vs-open-source-tools)) | Retention/Hosting als Entscheidungskriterium — Isaacs Antwort bleibt „lokal" |
| 2026-11-20 | Arize Alyx: Dashboards per Sprache, „p95 latency by model" ([arize.com](https://arize.com/blog/alyx-gets-better-at-doing-thingss/)) | Bestätigt p95 je Modell als Standardfrage — Isaacs Verlauf liefert sie jetzt |
| 2026-11-02 | MLflow: Ranking offener Tracing-Tools ([mlflow.org](https://mlflow.org/articles/best-open-source-llm-tracing-tools-2026)) | Lizenz-Realität (Phoenix = Elastic License) — für Isaac irrelevant, weil alles lokal bleibt |
| W3C | WCAG 2.2 SC 1.4.3 Contrast (Minimum) ([w3.org](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html)) | **Referenz der Zyklus-4-Messung**: 4,5:1 Text, 3:1 große Schrift |

**Muster, das sich hält:** Kein Nachbar zeigt Kognition als Hauptbild; keiner
rechnet seine eigenen Kontraste. Beides bleibt Isaacs Unterscheidung.

### 9. Offene Prioritäten Zyklus 5

| Prio | Punkt | Anmerkung |
|------|-------|-----------|
| P1 | Erfolgspfad im Browser | **blockiert** bis ein Provider-Schlüssel gesetzt ist |
| P1 | Provider-Statistik entscheiden | `record_*` anbinden würde Blacklisting aktivieren = Verhaltensänderung, braucht Owner-Freigabe |
| P2 | Recall bis auf Eintrags-IDs | Eingriff in `memory.py` (BLAU), nur mit Freigabe |
| P2 | Theme-Wahl serverseitig persistieren | aktuell `localStorage`; `runtime_settings.json` wäre die kanonische Ablage |
| P3 | Tool-Latenz im Trace | additive `decision_trace`-Erweiterung, danach Tool-Perzentile |
| P3 | Diff um Tool-Calls erweitern | agentplay/AgentTrace-Muster |

---

## Zyklus 5 — 2026-11-30 (fünfter 30-Minuten-Takt)

### 1. Auftrag und Ausgangslage

Zyklus 4 hinterließ sieben Punkte. Die Rückfrage aus Zyklus 4 — Verdrahtung von
`record_success()` / `record_failure()` im Relay, die adaptives Blacklisting
scharf schalten würde — ist **nicht freigegeben** und wurde in diesem Zyklus
weder angefasst noch umgangen noch implementiert; sie steht unverändert als
offene Owner-Entscheidung (Abschnitt 3).

Dieser Zyklus nimmt die beiden machbaren Punkte: **Theme-Präferenz serverseitig
persistieren** (P2) und **Diff um Tool-Calls erweitern** (P3). Vor dem Bauen
wurde wieder geprüft, welche Daten und welche API-Fläche wirklich existieren —
Ergebnis: `POST /api/runtime/settings` schreibt nur von `127.0.0.1/::1/localhost`
(`_ensure_local_owner_request`, sonst 403), und `update_runtime_settings()`
akzeptiert nur Attribute, die die Config schon hat.

### 2. Umgesetzte Punkte

| Prio | Punkt | Umsetzung | Echte Datenquelle |
|------|-------|-----------|-------------------|
| P2 | **Theme serverseitig persistieren** | `ui_theme` in `runtime_settings()`; in `update_runtime_settings()` ein eigener Zweig **vor** dem `hasattr`-Guard mit Whitelist der vier Themes (unbekannter Wert wird still verworfen, wie `style_mode`). Dashboard liest die Präferenz beim Laden aus dem State (`applyServerTheme`), `localStorage` bleibt Instant-Fallback, die Nutzerwahl schreibt zusätzlich per `POST /api/runtime/settings`. Anzeige der Server-Wahl in *Runtime → Verbindung* als Zeile „Theme (Server)" | `data/runtime_settings.json` → `state.settings.ui_theme`, im Browser belegt: Server `tactile-amber` schlägt `localStorage` `studio-dark` |
| P3 | **Tool-Kette im Trace-Vergleich** | Neue Zeile *Tool-Kette A / B* unter dem Phasen-Grid: je Aufruf ein Chip aus `selected_candidate` (Name, Art), eingefärbt nach `tool_execution_capability.allowed` und Ergebnis (`execution_succeeded` = cyan, `execution_failed`/`constitution_blocked` = rose, ohne Capability = dim), dazu „nur in A / nur in B" und die Zahl verweigerter Aufrufe. Voreinstellung des Vergleichs paart den neuesten Task mit dem neuesten Task **mit** Tool-Kette | `decision_trace[]`: `selected_candidate`, `tool_execution_capability`, `execution_succeeded`/`execution_failed`, `constitution_blocked` |

Beide Punkte sind rein additiv: kein bestehender Pfad ändert sein Verhalten,
keine neue Abhängigkeit, keine Kernel-Datei angefasst.

### 3. Verworfen, blockiert, offen

| Punkt | Status | Begründung |
|-------|--------|-----------|
| **Verdrahtung `record_success()` / `record_failure()`** | **offen — Owner-Entscheidung, ausdrücklich nicht freigegeben** | Würde adaptives Blacklisting aktivieren, also Laufzeitverhalten ändern. In diesem Zyklus nicht angefasst. Unverändert B22: beide Methoden haben keinen Aufrufer. |
| **Recall bis auf Eintrags-IDs** | **verworfen (Zyklus 5)** | Der `retrieval`-Trace entsteht in `memory.py` — BLAU-Kern. Zähler→IDs ist kein Rand-Zusatz, sondern ein Eingriff in den Retrieval-Pfad. Bleibt für Zyklus 6 nur mit Owner-Freigabe. |
| **Tool-Latenz im Trace** | **verworfen (Zyklus 5)** | Dritter Beleg: `execution_succeeded` trägt `name/identifier/via`, aber keine Dauer. Die Ergänzung läge in `executor.py` (Kern), nicht im Dashboard. Ohne Kernel-Freigabe keine Tool-Perzentile. |
| **Erfolgspfad mit echtem Modellaufruf** | **blockiert** | Kein Provider-Schlüssel: `active_provider: null`, Relay-Primary `ollama` ohne Dienst. Schlüssel wird nicht erfunden, Pfad nicht umgangen. |
| **Kosten je Task** | **verworfen** | Keine Preistabelle im State; Token stehen, Preise nicht. Isaacs Karte sagt das offen, statt zu schätzen. |
| **`AGENTS.md`-Ausnahme** | offen | Owner-Entscheidung, unverändert. |

### 4. Additive Backend-Änderungen

| Datei | Änderung | Begründung |
|-------|----------|------------|
| `config.py` | `"ui_theme"` in `runtime_settings()` (Default `studio-dark` via `getattr`), eigener Whitelist-Zweig in `update_runtime_settings()` | Ohne diese Zeile könnte `update_runtime_settings` den Schlüssel nicht annehmen (`hasattr`-Guard) und die Präferenz ginge beim Neustart verloren. Additiv: kein bestehender Schlüssel ändert Semantik. |
| `monitor_server.py` | `"ui_theme"` im `settings`-Dict von `_build_state()` | Damit der State die Präferenz überhaupt ausliefert. |
| `tests_provider_configuration.py` | `TestRuntimeThemePreference` (3 Tests): Round-Trip + Datei, unbekannter Wert wird verworfen, Theme-Update stört andere Settings nicht | Testdeckung der neuen Fläche. |

`dashboard.html` und `tests_dashboard_render.py` sind Kategorie D (UI) und
ohne Backend-Anspruch geändert.

### 5. Befunde

| ID | Befund | Wirkung |
|----|--------|---------|
| B23 | Ein Task mit Status `done` kann **alle** Tool-Aufrufe verweigert haben: der Lauf `8251d526` (Suche „Wetter Berlin", Score 6,66) wählte `copilot_agent`, `jules`, `grok_agent`, jeweils `tool_execution_capability.allowed = false` (`implicit-deny`), jeweils `execution_failed` — die Antwort kam über einen anderen Pfad. | Die Tool-Kette zeigt deshalb **Policy-Zustand und Ergebnis getrennt** (Chip-Farbe vs. „n verweigert"). `done` wird bewusst nicht als „Tools liefen" gelesen. |
| B24 | `setTheme(STATE.theme)` in der Startsequenz nahm den Persistenz-Pfad: sie markierte die localStorage-Wahl als Nutzerwahl und schrieb sie zum Server. Folge: die serverseitige Präferenz war beim Laden unsichtbar, und im Cloud-Preview entstand ein 403 im Netzwerk-Log. | Start ruft jetzt `setTheme(..., { persist: false })`; der Schreibpfad wird auf `127.0.0.1`/`localhost` begrenzt (Remote-Host: „nur lokal", ohne Request). |
| B25 | Die Token-Spalte des Diffs wurde bei 390 px gequetscht; der erste CSS-Fix zielte auf `.diff-head:last-child` und traf nie, weil das letzte Grid-Kind die Notiz-Zelle ist. | Token-Header hat eine eigene Klasse (`diff-tokens`) und wird unter 700 px ausgeblendet. |

### 6. Validierung (ausgeführt)

| Prüfung | Ergebnis |
|---------|----------|
| Volle Unittest-Suite (`tests_phase_a_stabilization`, `tests_state_io`, `tests_provider_configuration`, `tests_dashboard_render`) | **279 Tests OK** (Zyklus 4: 276; +3 Theme-Tests) |
| `tests_dashboard_render.py` inkl. WCAG-Kontrast (11 Paare × 4 Themes), Tag-Balance, State-Key-Kontrakt, Render-Harness | OK, inkl. neuer Assertions „Tool-Kette A" und Tool-Name aus dem Trace |
| `sanity_check.py` | `Ergebnis: OK` |
| `node --check` auf dem Inline-Skript | OK |
| HTTP | `/` 200, `/monitor_config` 200, `/healthz` 200 |
| WebSocket | `init`: `pipeline_phase = idle`, **8 echte Phasen** (`input, classification, retrieval, strategy, task, execution, evaluation, memory`); `tasks`-Message: 3 Tasks (`31aa1fe1`, `498b1485`, `8251d526`) |

### 7. Visuelle Abnahme (echter Browser, echte Tasks)

Frisch erzeugte Tasks nach Kernel-Neustart: `8251d526` **done** (Suche, 3,96 s,
3 Tool-Aufrufe, alle Policy-verweigert), `31aa1fe1` und `498b1485` **failed**
(je 1 Modellaufruf, Provider `none` — ehrlicher Fehlpfad).

| Zustand | Beleg | Befund |
|---------|-------|--------|
| Theme kommt vom Server | `artifacts/zyklus5-theme-server-cockpit.png` | Server `tactile-amber`, `localStorage` bewusst auf `studio-dark` gesetzt → nach Reload `data-theme="tactile-amber"`, `body` `rgb(12,10,7)`. Die Präferenz überlebt also den Browser, nicht nur die Sitzung. |
| Theme-Zeile in Runtime | `artifacts/zyklus5-runtime-theme-server.png` | „Theme (Server): tactile-amber"; Kontrast-Panel rechnet für dieses Theme (15,43 / 14,27 / 6,85 / 6,34 / 9,41 / 7,20 / 10,11 / 5,16) |
| Tool-Kette Desktop 1440 | `artifacts/zyklus5-tool-kette.png` | A = 0 Aufrufe, B = 3 Aufrufe „3 verweigert", Chips `copilot_agent`, `jules`, `grok_agent`, „nur in B: …"; Phasen einseitig als `fehlt` markiert |
| Mobil 390 px | `artifacts/zyklus5-mobil-390.png` | Tool-Kette stapelt einspaltig, Token-Spalte ausgeblendet, `overflowX = 0` |
| Regression Light-Theme + Latenz-Verlauf | `artifacts/zyklus5-light-regression.png` | Light-Theme rendert, 5 Spark-Balken im Latenz-Verlauf, Kontrastzeilen unverändert |
| Konsole/Netzwerk | — | **0 Konsolenfehler, 0 fehlgeschlagene Requests** in allen Läufen (der 403 aus B24 ist verschwunden) |

### 8. Recherche (Fortschreibung, kein Ersatz)

**Neue Open-Source-Nachbarn:**

| Projekt | Stand | Relevanz für Isaac |
|---------|-------|--------------------|
| [hermes-synapse](https://github.com/pauloberezini/hermes-synapse) | MIT, Docker, DAG-Canvas | Runtime-Governance + Human-Approval: Kinder erben nur Tools des Parents, risikoreiche Aufrufe warten auf Freigabe per Payload-Hash, **append-only, hash-chained Decision Log** offline prüfbar. Nächster sinnvoller Schritt für Isaacs Audit: Prüfsumme je Trace-Eintrag. |
| [tracepath](https://github.com/nujovich/tracepath) | Rust-Gateway + Python-SDK | Ed25519-signierte Audit-Trail je Tool-Aufruf, **Incident-Erkennung auf „denial spikes"** — genau die Größe, die Isaacs Trace jetzt zählt (3 verweigerte Aufrufe), aber noch nicht als Signal auswertet. |
| [SreAgentHarness](https://github.com/rainyZhou2/SreAgentHarness) | Go, erstellt 2026-11-06 | „Die DB ist die einzige Wahrheit, Push ist Beschleuniger"; unklarer Ausgang geht an einen Menschen statt in einen Retry; Plugins dürfen Policy nur verschärfen. Vorbild für Isaacs `implicit-deny`-Darstellung. |
| [mission-control](https://github.com/Incept5/mission-control) | Apache-2.0, lokal | Lokales Agenten-Dashboard mit Instanzen, Run-Clock, Queue, Spend über WebSockets — nächster Verwandter von Isaacs Cockpit, aber ohne Kognitionsebene. |
| [dagentos](https://pypi.org/project/dagentos) | PyPI 0.18.0, 2026-11-18 | Durable DAG-Workflows mit **Approvals-Inbox**, Trace und Kostenaufschlüsselung je Lauf; Operator-UI serverseitig gerendert. |
| [governed-agent-runtime](https://github.com/Anton-Trofimov/governed-agent-runtime) | Apache-2.0, 2026-08-21 | Deterministische Runtime, die Policy, Tools und State kontrolliert; Evals + Evidence-Ordner als Belegform. |
| [AgentOps (yosrikhiari)](https://github.com/yosrikhiari/AgentOps) | Apache-2.0, 2026-09-15 | Ein Go-Binary: Router, Task-Tracker, Faithfulness-Evals, OTel-Traces, Konsole — Namensvetter, inhaltlich näher an Gateway als an Cockpit. |
| [tracepath]/[agentmetry](https://github.com/blitzcrieg1/agentmetry) | Apache-2.0, 2026-07-02 | Security am Tool-Rand: Events aufzeichnen, riskante Sequenzen blocken, Trail an SIEM weiterreichen. |
| [agent-os](https://github.com/earthwalker17/agent-os) | lokal-first, 2026-04-30 | Permission-Gates, sandboxed execution, **replaybares Event-Log** je Task-Karte. |
| [AgentTeams](https://github.com/agentscope-ai/AgentTeams) | v1.2.8, 2026-11-20 | Multi-Agent-OS mit Task-Boards, Tracing über Agenten/Teams und nativen Approvals. |

**Neue Online-Einträge:**

| Datum | Eintrag | Relevanz für Isaac |
|-------|---------|--------------------|
| 2026-11-20 | AgentTeams v1.2.8: Task-Boards, Tracing über Agenten/Teams, native Approvals ([github.com](https://github.com/agentscope-ai/AgentTeams)) | Bestätigt Task-Board + Trace als Standardkombination — Isaacs Differenz bleibt die Kognition (Phasen, Gates) |
| 2026-11-18 | dagentos 0.18.0: Approvals-Inbox, Trace + Kosten je Lauf ([pypi.org](https://pypi.org/project/dagentos)) | Kosten je Lauf ist bei Isaac ohne Preistabelle nicht ehrlich darstellbar (verworfen) |
| 2026-11-06 | SreAgentHarness: „unknown outcome goes to a human" ([github.com](https://github.com/rainyZhou2/SreAgentHarness)) | Direkt übertragbar: Isaacs `execution_failed` ohne `status_code` ist genau so ein unklarer Ausgang |
| 2026-11-20 | Agent-Otel-Kit (bereits Zyklus 2 gelistet) | unverändert: OTel-Doppeltyp bleibt Anti-Liste |

**Muster, das sich hält:** Die neuen Nachbarn investieren stark in
**Nachweisbarkeit** (Signaturen, Hash-Ketten, Export) und in **Freigabe-Gates**.
Isaac hat beides als Laufzeitkonzept, aber noch ohne kryptografischen Beleg und
ohne Freigabe-Inbox. Genau dort liegt der nächste echte Unterschied — nicht in
mehr Diagrammen.

### 9. Offene Prioritäten Zyklus 6

| Prio | Punkt | Anmerkung |
|------|-------|-----------|
| P1 | Policy-Verweigerungen als Signal | Daten liegen im Trace (`allowed=false`); Zähler + Anomalie „Denial-Spike" (tracepath-Muster), rein additiv in der UI |
| P1 | Erfolgspfad im Browser | **blockiert** bis ein Provider-Schlüssel gesetzt ist |
| P1 | `record_*`-Verdrahtung | **offene Owner-Entscheidung**, unverändert nicht freigegeben |
| P2 | Unklarer Ausgang markieren | `execution_failed` mit `status_code: null` als „unklar → Mensch" kennzeichnen (SreAgentHarness) |
| P2 | Trace-Prüfsumme je Task | Hash über die Trace-Einträge, rein lesend berechnet; echter Tamper-Schutz bräuchte `audit.py` (Kern) |
| P3 | Freigabe-Inbox | Braucht eine Approval-Queue im State — Kernel-Änderung, nur mit Freigabe |
| P3 | Recall bis Eintrags-IDs | weiterhin `memory.py`, nur mit Freigabe |

---

## Zyklus 6 — 2026-11-30 (sechster 30-Minuten-Takt)

### 1. Auftrag und Ausgangslage

Zyklus 5 hinterließ drei machbare Punkte: Policy-Verweigerungen als Signal,
unklarer Task-Ausgang, Trace-Prüfsumme. Die Rückfrage aus Zyklus 4
(`record_success()` / `record_failure()` verdrahten, was adaptives Blacklisting
scharf schalten würde) ist **weiterhin nicht freigegeben** und blieb in diesem
Zyklus unangetastet — sie steht unverändert als offene Owner-Entscheidung.

Vor dem Bauen wurde der laufende Zustand gelesen, nicht angenommen:
`8251d526` trägt **3** `tool_execution_capability`-Events mit `allowed: false`,
`policy_source: "implicit-deny"`, `mode: "advisory"`, `declared: false` — und
**3** `execution_failed` mit `status_code: null` plus echtem `error`-Text. Genau
diese Felder sind die Datenquelle der drei Punkte; erfunden wurde nichts.

### 2. Umgesetzte Punkte

| Prio | Punkt | Umsetzung | Echte Datenquelle |
|------|-------|-----------|-------------------|
| P1 | **Policy-Verweigerungen als Signal** | Neue Karte *Policy-Gate* in *Signale*: Verweigerungsquote, Spike-Erkennung (≥3 Verweigerungen in einem Lauf), Quellen, verweigerte Werkzeuge, Anteil nicht deklarierter Capabilities, Modus. Zusätzlich als Zeile in *Anomalien* und damit im Cockpit-Banner. Farbe: rose bei Spike, amber sonst | `decision_trace[]`: `tool_execution_capability.allowed / policy_source / tool_identifier / mode / declared` |
| P2 | **Unklarer Ausgang → Mensch** | `execution_failed` ohne `status_code` wird im Task-Detail als *„unklar → Mensch"* mit dem echten `error`-Text geführt und in *Wartet auf dich* gezählt. Im Tool-Chip erscheint ein `?` mit gestricheltem Rahmen und Tooltip „ohne status_code — unklar" | `decision_trace[]`: `execution_failed.status_code / error / via` |
| P2 | **Trace-Prüfsumme je Task** | FNV-1a-32 über `phase|event|JSON(data)` je Eintrag, angezeigt im Task-Detail (z. B. `46e9fe18 · 26 Einträge`) und im Trace-Vergleich als `Prüfsumme A … · B … · verschieden/identisch`. Rein lesend berechnet, ausdrücklich als Fingerabdruck bezeichnet — **keine** Signatur | `decision_trace[]` vollständig |

### 3. Verworfen, blockiert, offen

| Punkt | Status | Begründung |
|-------|--------|-----------|
| **Verdrahtung `record_success()` / `record_failure()`** | **offen — Owner-Entscheidung, weiterhin nicht freigegeben** | Würde adaptives Blacklisting aktivieren. Nicht angefasst. |
| **Erfolgspfad mit echtem Modellaufruf** | **blockiert** | Kein Provider-Schlüssel (`active_provider: null`, Relay-Primary `ollama` ohne Dienst). |
| **Freigabe-Inbox** | **verworfen (Zyklus 6)** | Braucht eine Approval-Queue im State. `_build_state()` exponiert keine; ein UI-Eingriff wäre Attrappe oder Kernel-Änderung. Die Nachbarn (CAGE, Guardana, ACS) zeigen, wie so etwas aussieht — Isaacs Gate kennt nur allow/deny, kein „hold". |
| **Kryptografischer Audit-Beleg** | **verworfen (Zyklus 6)** | Echte Hash-Kette/Signatur gehört in `audit.py` (Kern), nicht ins Dashboard. Die UI liefert bewusst nur einen Vergleichs-Fingerabdruck. |
| **Recall bis auf Eintrags-IDs** | **verworfen (dritter Beleg)** | Kein additiver Rand: `retrieval`-Trace entsteht in `memory.py`, und der Trace zeichnet Zähler, keine IDs. |
| **Tool-Latenz im Trace** | **verworfen (vierter Beleg)** | `execution_succeeded`/`execution_failed` tragen keine Dauer; Ergänzung läge in `executor.py`. |
| **Kosten je Task** | **verworfen** | Keine Preistabelle im State. |

### 4. Additive Backend-Änderungen

**Keine.** Geändert wurden ausschließlich `dashboard.html` (Kategorie D) und
`tests_dashboard_render.py`. `config.py` und `monitor_server.py` blieben
unangetastet; jedes Kernel-Modul ebenfalls (`git diff` auf `memory.py`,
`executor.py`, `watchdog.py`, `audit.py` ist leer).

### 5. Befunde

| ID | Befund | Wirkung |
|----|--------|---------|
| B26 | Die Trace-Vergleichskarte kollabierte auf **21,6 px**, sobald ein Task aufgeklappt war: `.panel-body.scroll-y` ist eine Flex-Spalte, und die Karte ist ihr direktes Flex-Kind mit `flex-shrink: 1`. Ihre Kinder malten außerhalb der Box über die Task-Liste. | `.panel-body.scroll-y > * { flex-shrink: 0; }` — Karten behalten ihre natürliche Höhe, die Spalte scrollt. Nachgemessen: 21,6 px → 312 px, `overlap: false`. |
| B27 | „Unklarer Ausgang" ist präzise definierbar: `execution_failed` mit `status_code: null`, aber vorhandenem `error` („Jules disabled or JULES_API_KEY missing"). Der Fehler ist also bekannt, der Protokoll-Status nicht. | UI sagt „ohne status_code" und zeigt den `error`-Text — sie erfindet keinen Statuscode und behauptet nicht „unbekannt". |
| B28 | Das Gate zeichnet Verweigerungen auf, führt sie aber nicht durch: alle drei Events tragen `mode: "advisory"`, `declared: false`. Der Task endete trotzdem `done` (Score 6,66). | Die Karte nennt Modus und den Anteil nicht deklarierter Capabilities; sie behauptet keine Durchsetzung. Genau das unterscheidet den Befund von den Nachbarn mit fail-closed-Gate. |

### 6. Validierung (ausgeführt)

| Prüfung | Ergebnis |
|---------|----------|
| Volle Unittest-Suite (`tests_phase_a_stabilization`, `tests_state_io`, `tests_provider_configuration`, `tests_dashboard_render`) | **279 Tests OK** |
| `tests_dashboard_render.py` (Tag-Balance, WCAG-Kontrast 11 Paare × 4 Themes, State-Key-Kontrakt, Render-Harness) | OK, inkl. neuer Assertions für *Policy-Gate*, `implicit-deny`, *Trace-Prüfsumme*, *unklar → Mensch*, `ohne status_code` |
| `sanity_check.py` | `Ergebnis: OK` |
| `node --check` (Inline-Skript) | OK |
| HTTP | `/` 200, `/monitor_config` 200, `/healthz` 200 |
| WebSocket | `init`: 8 echte Phasen (`input, classification, retrieval, strategy, task, execution, evaluation, memory`), `pipeline_phase = idle`, `settings.ui_theme = studio-dark` |

### 7. Visuelle Abnahme (echter Browser, echte Tasks)

| Zustand | Beleg | Befund |
|---------|-------|--------|
| Policy-Gate mit echten Zahlen | `artifacts/zyklus6-policy-signal.png` | „3 verweigert · 3 Prüfungen", Quote **100 %**, Spike `8251d526` (Status `done`), Quellen `implicit-deny 3`, Werkzeuge `bridge_copilot_agent / bridge_jules / bridge_grok_agent`, „Capability nicht deklariert 3 von 3", Modus `advisory 3` |
| Anomalie + „Wartet auf dich" | derselbe Screenshot | Anomalien: *Task 2 fehlgeschlagen* und *Policy 3 von 3 verweigert · Spike in 8251d526*; „Wartet auf dich": *Ausgang 3 Tool-Ausführungen ohne status_code in 1 Task* |
| Prüfsumme und unklarer Ausgang im Task | `artifacts/zyklus6-trace-pruefsumme.png` | `Trace-Prüfsumme 46e9fe18 · 26 Einträge`; darunter drei Zeilen „unklar → Mensch" mit echtem Fehlertext; im Diff `Prüfsumme A 30f258ef · B 46e9fe18 · verschiedene Verläufe` |
| Tool-Chips | derselbe Screenshot | Drei Chips mit `?` und gestricheltem Amber-Rahmen, Tooltip „Policy: verweigert · ohne status_code — unklar" |
| Mobil 390 px | `artifacts/zyklus6-mobil-tasks.png`, `-mobil-signale.png` | Karten stapeln, Diff ohne Token-Spalte, Policy-Karte lesbar, `overflowX = 0` |
| Regression Light-Theme + Latenz | `artifacts/zyklus6-light-regression.png` | Light-Theme rendert, 5 Spark-Balken, Policy-Karte vorhanden |
| Regression Server-Theme | Laufzeit-Text | *Runtime → Verbindung*: „Theme (Server) studio-dark · nur lokal" (Cloud-Host schreibt nicht, wie in Zyklus 5 festgelegt) |
| Konsole/Netzwerk | — | **0 Konsolenfehler, 0 fehlgeschlagene Requests** in allen Läufen |

### 8. Recherche (Fortschreibung, kein Ersatz)

**Neue Open-Source-Nachbarn:**

| Projekt | Stand | Relevanz für Isaac |
|---------|-------|--------------------|
| [CAGE — Cybernetic Agent Governance Engine](https://github.com/google/cybernetic-agent-governance-engine) | Google, nicht offiziell unterstützt | Deterministische Policy-Pipeline zwischen Agent und Tool; **jede** Entscheidung (clear oder refuse) erzeugt ein signiertes, manipulationsfestes Receipt. Isaacs Gate schreibt Events, aber kein Receipt. |
| [Guardana Control](https://control.guardana.dev/) | Apache-2.0, Alpha | Drei Ausgänge statt zwei: **allowed / blocked / held for a person**. Jede Entscheidung mit Policy-Version protokolliert. Das ist die fehlende dritte Option, die Isaacs Gate nicht hat (Befund für die Freigabe-Inbox). |
| [AgentLens](https://dev.to/spanobserver/agentlens-ai-agent-audit-trail-hash-chaining-opentelemetry-and-mcp-33i) | MIT, 15.11.2026 | Hash-chained Journal vor OTel/MCP: erst manipulationsfest, dann angebunden. Direkte Vorlage für die Prüfsumme — dort mit Kette statt Einzel-Hash. |
| [agent-control-standard (OWASP ACS)](https://github.com/GenAI-Security-Project/agent-control-standard) | Apache-2.0 / CC BY-SA | Wire-Spezifikation: ein Guardian Agent sieht vor der Ausführung, was der Agent tun will, und erlaubt/verweigert/ändert — mit rekonstruierbarem Audit-Trail. |
| [agent-guard](https://github.com/tomjose-bv/agent-guard) | MIT, 2026-10-09 | MCP-Proxy mit Policy, PII-Redaktion, Human Approval, tamper-evidentem Audit. |
| [Agentic Integrity Ledger (AIL)](https://github.com/banji-007/compliance-ail) | 2026-03-07 | Fail-closed-Gateway: SPIFFE-Identität, Pydantic-Schema, OPA-Policy, ImmuDB-Ledger — jede Stufe Pflicht. |
| [agentfence](https://github.com/dgenio/agentfence) | 2026-05-18 | Policy-Firewall mit allow/deny/**ask**, Secret-Redaktion, Argument-Constraints, `explain` für Einzelaufrufe. |

**Neue Online-Einträge:**

| Datum | Eintrag | Relevanz für Isaac |
|-------|---------|--------------------|
| 2026-11-15 | AgentLens: Hash-Ketten für Agent-Audit ([dev.to](https://dev.to/spanobserver/agentlens-ai-agent-audit-trail-hash-chaining-opentelemetry-and-mcp-33i)) | Prüfsumme ist der ehrliche erste Schritt; Kette braucht `audit.py` |
| 2026-11-13 | Fail-closed-Autorisierung für Tool-Calls (Preprint) ([dev.to](https://dev.to/justrunme/fail-closed-authorization-for-ai-agent-tool-calls-and-the-audit-record-behind-it-5f0g)) | Isaacs Realität ist das Gegenteil: `mode: advisory`, `implicit-deny`, Task läuft weiter (B28) |
| 2026-11-13 | Audit-Trail je Tool-Call: Identität, Policy-Version, Verdict, Approval, Kosten ([justrunme.com](https://justrunme.com/guides/ai-agent-audit-trail)) | Genau die Felder, die Isaacs `tool_execution_capability` schon trägt — außer Kosten und Approval |

**Muster, das sich hält:** Die Nachbarschaft hat sich 2026 geschlossen um
**fail-closed Gates mit Receipt** versammelt (CAGE, ACS, AIL, Guardana,
agentfence, agent-guard). Isaac hat den Trace, aber weder Receipt noch
„held"-Zustand. Der nächste ehrliche Schritt ist deshalb kein neues Diagramm,
sondern die dritte Entscheidung im Gate — und die bleibt Kernel-Arbeit.

### 9. Offene Prioritäten Zyklus 7

| Prio | Punkt | Anmerkung |
|------|-------|-----------|
| P1 | Gate-Zustand „held" sichtbar machen | Setzt eine dritte Entscheidung im Gate voraus (`tool_policy.py`) — **nur mit Owner-Freigabe**, sonst bleibt es beim Lesen der zwei Zustände |
| P1 | Erfolgspfad im Browser | **blockiert** bis ein Provider-Schlüssel gesetzt ist |
| P1 | `record_*`-Verdrahtung | **offene Owner-Entscheidung**, unverändert |
| P2 | Prüfsumme als Kette | Hash des Vorgängers einbeziehen — rein lesend möglich, aber ohne Persistenz nur pro Lauf gültig |
| P2 | Verweigerungs-Verlauf | Quote je Tag aus den Traces, sobald mehrere Läufe existieren (Sparkline wie Latenz) |
| P3 | Recall bis Eintrags-IDs / Tool-Latenz | weiterhin Kernel-nah, nicht ohne Freigabe |

---

## Zyklus 7 — 2026-11-30 (siebter 30-Minuten-Takt)

### 1. Auftrag und Ausgangslage

Zyklus 6 hinterließ zwei machbare UI-Punkte: **Prüfsumme als Kette** und
**Verweigerungs-Verlauf als Sparkline**. Beide sollten an echte Trace-Daten
gebunden werden. `tool_policy.py` und die `record_success()` /
`record_failure()`-Verdrahtung aus der Zyklus-4-Rückfrage blieben unangetastet —
sie stehen unverändert als offene Owner-Entscheidung.

Die Umgebung kam nicht so vor, wie Zyklus 6 sie hinterließ: die Sandbox war
zurückgesetzt, `.venv` und der laufende Kernel-Prozess fehlten (Abhängigkeiten
werden beim Checkpoint nicht mitgesichert). Neu aufgebaut: `python3 -m venv
.venv` plus `aiohttp`, `websockets`, `python-dotenv`, `Flask`, `sentry-sdk`;
Server wie zuvor auf `0.0.0.0:3004`. Die Datensätze in `data/` waren erhalten.

Danach wurden **echte** Läufe erzeugt (12 Tasks im State, Traces mit 7–8
Einträgen) — keine erfundenen Zahlen.

### 2. Umgesetzte Punkte

| Prio | Punkt | Umsetzung | Echte Datenquelle |
|------|-------|-----------|-------------------|
| P2 | **Prüfsumme als Kette** | `traceChain()` bindet jedes Glied an den Hash des Vorgängers (`h_n = FNV-1a(h_{n-1} + Eintrag)`, Startwert `811c9dc5`). Im Task-Detail: `Prüfsumme als Kette · Kopf … · N Glieder` plus Glieder-Streifen (ein Segment je Trace-Eintrag, Farbe: cyan normal, violett `governance`, rose `fail/denied/blocked`, amber = Kopf). Im Trace-Vergleich: `Kette A … · B … · gemeinsames Präfix X von Y Gliedern · trennt sich bei Schritt N (Phase/Event …)` | `decision_trace[]` vollständig, rein lesend |
| P2 | **Verweigerungs-Verlauf** | `denialRuns()` zählt je Lauf `tool_execution_capability`-Events und Verweigerungen, chronologisch (max. 30). Karte *Verweigerungs-Verlauf* in *Signale*: Sparkline je Lauf (cyan = ohne Verweigerung, rose = mit), Quote, Spitze, betroffene Läufe, die letzten vier Läufe im Klartext; `denialDays()` ergänzt eine **Tagesquote**, sobald Traces mehr als einen Tag tragen | `decision_trace[]`: `tool_execution_capability.allowed`; Datum aus `task.erstellt` |

Der Ketten-Vergleich liefert echte Information, die eine Einzel-Prüfsumme nicht
hat: **wo** zwei Läufe auseinanderlaufen. Gemessen mit den beiden neuesten
Traces: `Kette A 3b73377c · B 27986e67 · gemeinsames Präfix 0 von 7 Gliedern ·
trennt sich bei Schritt 1 (governance/constitution_allowed ≠
classification/classified)` — Lauf A beginnt mit dem Governance-Event, Lauf B
mit der Klassifikation. Das ist der reale Unterschied der beiden Pfade, nicht
ein Hashwert ohne Aussage.

### 3. Verworfen, blockiert, offen

| Punkt | Status | Begründung |
|-------|--------|-----------|
| **Freigabe-Inbox / Gate-Zustand „held"** | **offen — Owner-Freigabe** | Braucht eine dritte Entscheidung in `tool_policy.py` (Kern). Unangetastet. |
| **Verdrahtung `record_success()` / `record_failure()`** | **offen — Owner-Entscheidung, weiterhin nicht freigegeben** | Würde adaptives Blacklisting aktivieren. Nicht angefasst, nicht umgangen. |
| **Erfolgspfad mit echtem Modellaufruf** | **blockiert** | Kein Provider-Schlüssel; Relay-Primary `ollama` ohne Dienst, `local` nicht erreichbar. |
| **Kette mit gespeichertem Kopf (Manipulationsnachweis)** | **verworfen** | Ohne Persistenz ist die Kette bei jedem Rendern neu berechnet und damit kein Beweis. Ein gespeicherter Kopf gehört in `audit.py` (Kern). Die UI nennt sie deshalb ausdrücklich „präfix-vergleichbar, keine Signatur". |
| **Recall-IDs / Tool-Latenz / Kosten** | **verworfen (dritter bis fünfter Beleg)** | Entstehen in `memory.py` bzw. `executor.py`; keine Preisdaten im State. |

### 4. Additive Backend-Änderungen

**Keine.** Geändert wurden ausschließlich `dashboard.html` (Kategorie D) und
`tests_dashboard_render.py`. `config.py`, `monitor_server.py`, `tool_policy.py`
und jedes andere Kernel-Modul blieben unberührt.

### 5. Befunde

| ID | Befund | Wirkung |
|----|--------|---------|
| B29 | **Die Tool-Freigabe hängt an gelernten Neural-Gewichten.** Wiederholte Chat-Läufe senken `integration:strategy` (gemessen: 0,78 → 0,564); unter der Schwelle setzt `neural_core.modulate_strategy()` `allow_tools = False` — noch **vor** dem Gate. Danach entstehen keine `tool_execution_capability`-Events mehr (12 von 12 Läufen `allow_tools = false`, 0 Gate-Events). | Die neue Karte behauptet in diesem Zustand nichts: sie nennt die Zahl der Läufe, die Zahl mit `allow_tools = false` und den Grund. Ein leerer Verlauf ist ein Befund, kein Platzhalter. |
| B30 | **Der Test `TestRwxCapabilityContract` hängt an `data/neural_weights.json`** (gitignored, nicht in `HEAD`). Mit den von den echten Läufen gelernten Gewichten (0,564) war er rot (`capability_declaration_skipped` fehlt), mit dem Ausgangsstand (0,78) grün. Ursache ist die Zustandskopplung des Tests, nicht die UI-Änderung (kein `.py`-Diff). | Gewichte auf den Suite-Stand zurückgesetzt, Kernel neu gestartet; die Kopplung ist hier dokumentiert, damit der nächste Zyklus sie nicht für einen UI-Fehler hält. |
| B31 | **`0` Verweigerungen heißt nicht `0` Risiko.** Genau das beschreibt ein Beitrag vom 11.09.2026: *„a sandbox produces one kind of record: the deny … the runs that should worry you are the ones where every action was allowed"*. | Die Karte zählt deshalb nur, was im Trace steht, und sagt offen, dass ein Balken erst entsteht, wenn ein Lauf das Gate erreicht. |

### 6. Validierung (ausgeführt)

| Prüfung | Ergebnis |
|---------|----------|
| Volle Suite (`tests_phase_a_stabilization`, `tests_state_io`, `tests_provider_configuration`, `tests_dashboard_render`) | **279 Tests OK** |
| Neue Assertions | `Prüfsumme als Kette`, `Glieder`, `Kette A`, `gemeinsames Präfix`, `trennt sich bei Schritt 1`, `chain-link`, `Verweigerungs-Verlauf`, `Läufe mit Gate`, `spark-bar`, `Spitze` |
| `sanity_check.py` | `Ergebnis: OK` |
| `node --check` (Inline-Skript, 104 009 Bytes) | OK |
| HTTP | `/` 200, `/monitor_config` 200, `/healthz` 200 |
| WebSocket | `init`: 8 echte Phasen, `pipeline_phase = idle`, `settings.ui_theme = studio-dark` |

### 7. Visuelle Abnahme (echter Browser, echte Tasks)

| Zustand | Beleg | Befund |
|---------|-------|--------|
| Kette im Task-Detail, 1440 px | `artifacts/zyklus7-kette-1440.png` | `Trace-Prüfsumme 8cb74438 · 7 Einträge`, darunter `Prüfsumme als Kette · Kopf 3b73377c · 7 Glieder`, Streifen mit 7 Segmenten (rose = `model_call_failed`/Timeout, violett = `governance`) |
| Divergenzpunkt im Vergleich | `artifacts/zyklus7-kette-diff.png` | `Kette A 3b73377c · B 27986e67 · gemeinsames Präfix 0 von 7 Gliedern · trennt sich bei Schritt 1 (governance/constitution_allowed ≠ classification/classified)` |
| Kette, 390 px | `artifacts/zyklus7-kette-390.png` | Streifen 37–355 px in einem 390-px-Viewport, 16 px hoch, `scrollWidth == clientWidth == 390`, `overflowX 0` |
| Verweigerungs-Verlauf, 1440 px | `artifacts/zyklus7-verlauf-1440.png` | `0 Gate-Events · Kein Lauf hat das Gate erreicht · 12 Task-Läufe im State, davon 12 mit allow_tools = false` — echter Befund statt leerer Karte |
| Konsole/Netzwerk | — | **0 Konsolenfehler, 0 fehlgeschlagene Requests** in allen Läufen |

Nicht belegt: der Verweigerungs-Verlauf **mit Balken** ist im laufenden Zustand
nicht zu sehen, weil kein Lauf das Gate erreicht (B29). Der Pfad ist über den
Render-Harness abgedeckt (Fixture mit `allowed: false`, `implicit-deny`,
`status_code: null` — Feldformen aus den echten Zyklus-6-Traces).

### 8. Recherche (Fortschreibung, kein Ersatz)

**Neue Open-Source-Nachbarn:**

| Projekt | Stand | Relevanz für Isaac |
|---------|-------|--------------------|
| [halo-record](https://github.com/bkuan001/halo-record) | Apache-2.0, seit 11.06.2026, ~300 Commits | Hash-verkettete „Runtime Records"; der HTML-Report **rechnet die Kette im Browser des Lesers nach**. Genau die Trennung, die Isaacs UI ehrlich zieht: nachrechnen ja, beweisen nein. |
| [Agentmetry](https://github.com/blitzcrieg1/agentmetry) | Apache-2.0, Alpha, 02.07.2026 | Aufzeichnen, gefährliche Sequenzen erkennen, am Tool-Rand blockieren, Trail in die bestehende SIEM leiten. Isaac hat den Rand, aber kein Blockieren (Modus `advisory`). |
| [Agent Flight Recorder](https://arxiv.org/html/2609.01931) | arXiv 2609.01931, 01.09.2026 | Hash-Kette + Merkle-Batching + On-Chain-Anker für Long-Horizon-Agenten; nennt den IETF-Entwurf eines hash-verketteten Agent-Audit-Formats. Der akademische Beleg für die Ketten-Richtung. |
| [approval-gate](https://github.com/vibeclauder/approval-gate) | MIT, 22.07.2026 | Menschliche Freigabe als Checkpoint (deny-by-default) plus hash-verketteter Trail — die Kombination, die Isaacs Gate fehlt. |
| [chainproof](https://github.com/vajramatt/chainproof) | MIT, Go, SQLite | Lokale Provenienz: ein Binary, eine DB, Chains, die ohne Vertrauen in das Werkzeug prüfbar sind. Vorbild für eine persistierte Kette. |
| [awesome-auditable-ai](https://github.com/yzhao062/awesome-auditable-ai) | kuratierte Liste, 2026 | Sammelt u. a. **ZTAC** (Ed25519-signierte Hash-Chain), **HOL Guard** (Decision Receipts), **centrol** (SHA-256-Ledger + Policy-Gates), **MakerChecker** (Rollen + Approval-Gates). |
| [Microsoft agent-governance-toolkit](https://github.com/microsoft/agent-governance-toolkit) | Tutorial 04, 2026 | `AuditLog` mit **Merkle**-Kette und OWASP-ASI-2026-Mapping — Ketten sind dort Standard, nicht Zusatz. |

**Neue Online-Einträge:**

| Datum | Eintrag | Relevanz für Isaac |
|-------|---------|--------------------|
| 2026-11-29 | Skillware v0.6.3: hash-verkettetes Dispatch-Audit (SHA-256, `verify_audit_log()`) plus Redaktion von Secrets/PII ([dev.to](https://dev.to/arpa/skillware-v063-tamper-evident-audit-trails-multi-jurisdiction-tax-forms-bundle-integrity--5a3b)) | Kette **und** Redaktion vor dem Schreiben — beides fehlt Isaac; Letzteres wäre `audit.py`. |
| 2026-09-11 | AuroraIQ: *„the denies are not the record"* ([auroraiq.cloud](https://auroraiq.cloud/en/blog/ai-agent-audit-trail-evidence-plane)) | Stützt B31: die sichtbaren Verweigerungen sind nicht die gefährlichen Läufe. Ein Verlauf ohne Verweigerungen ist kein Entlastungsbeweis. |
| 2026-09-01 | Agent Flight Recorder, arXiv 2609.01931 | Kette mit Anker; ohne Anker bleibt Isaacs Kette ein Fingerabdruck — bewusst so benannt. |

**Muster, das sich hält:** Die Nachbarschaft behandelt die Hash-Kette inzwischen
als **Grundausstattung** (Microsoft, Skillware, halo-record, chainproof) und
legt den Schwerpunkt auf **Verifikation durch Dritte** (Browser-Nachrechnung,
Offline-Verifier, Anker). Isaacs UI kann nur den ersten Schritt leisten: eine
Kette, die den Divergenzpunkt zweier Läufe zeigt. Der zweite Schritt —
persistierter Kopf und Verifier — bleibt Kernel-Arbeit an `audit.py`.

### 9. Offene Prioritäten Zyklus 8

| Prio | Punkt | Anmerkung |
|------|-------|-----------|
| P1 | Gate-Zustand „held" sichtbar machen | Setzt die dritte Entscheidung in `tool_policy.py` voraus — **nur mit Owner-Freigabe** |
| P1 | Erfolgspfad im Browser | **blockiert** bis ein Provider-Schlüssel gesetzt ist |
| P1 | `record_*`-Verdrahtung | **offene Owner-Entscheidung**, unverändert |
| P2 | Kette persistieren (Kopf je Lauf) | `audit.py`-Arbeit; erst damit ist ein gebrochenes Glied nachweisbar |
| P2 | Verweigerungs-Verlauf mit echten Balken | Braucht Läufe, die das Gate erreichen — aktuell durch B29 verhindert |
| P3 | Recall-IDs, Tool-Latenz, Freigabe-Inbox | weiterhin Kernel-nah |

---

## Zyklus 7b — 2026-11-30 (Nachprüfung, Vereinfachung, echter Verlaufs-Beleg)

### 1. Auftrag

Kein neuer 30-Minuten-Takt, sondern eine **Nachprüfung von Zyklus 7 mit frischem
Blick**: vereinfachen, wo es ohne Verhaltensänderung geht; danach den
Verweigerungs-Verlauf **mit echten Balken** im Browser belegen, ohne Live-Daten
zu erfinden. `tool_policy.py` und die `record_*`-Verdrahtung blieben erneut
unangetastet.

### 2. Vereinfachungen (ohne Verhaltensänderung)

| Stelle | Vorher | Nachher | Beleg der Gleichheit |
|--------|--------|---------|----------------------|
| FNV-1a | Die Hash-Schleife stand zweimal im File (`traceChecksum` als `feed()`, `traceChain` inline) | Ein Schritt `fnv1a(h, s)` plus `hex8(h)`; beide Funktionen nutzen ihn. Der Kopf der Kette ruft ihn mit dem Vorgänger-Hash als Startwert auf | Prüfsumme **und** alle Glieder-Hashes je Task vor/nach der Änderung verglichen: `diff` leer — `t_abc123` Prüfsumme `a1cf6b19`, Kopf `ad54613f`, 10 Glieder; `t_def456` Prüfsumme `ae723fcf`, Kopf `2f690485`, 5 Glieder |
| Gate-Events | `policyStats()` filterte `tool_execution_capability` selbst, `denialRuns()` ein zweites Mal | Ein Helfer `gateEvents(t)` liefert die Daten aller Gate-Prüfungen eines Laufs; beide lesen ihn | Inline-Skript **104 009 → 103 953 Zeichen** (−56), `node --check` OK, Suite unverändert 279 OK |

Nicht vereinfacht (bewusst): die beiden unterschiedlichen Default-Werte für
`phase` (`''` in der Prüfsumme, `'event'` in der Kette). Sie zu vereinheitlichen
hätte die angezeigten Hashes verändert — genau keine Verhaltensänderung wäre das
nicht gewesen.

### 3. Fehler gefunden und behoben (Zyklus-7-Regression)

| Befund | Messung | Fix |
|--------|---------|-----|
| **B32 — Kartenkopf lief bei 390 px aus der Karte.** Die Überschrift *Verweigerungs-Verlauf* trägt seit Zyklus 7 **zwei** Badges; `.info-card h3` ist `display:flex` ohne `flex-wrap`. | 390 px: `h3` 323 px Platz, Inhalt **397 px**; zweites Badge endete bei **431 px**, Karte bei **368 px**. `documentElement.scrollWidth` blieb trotzdem 390 — die Zyklus-7-Prüfung „`overflowX 0`" war also richtig und trotzdem nicht ausreichend, weil der Body den Überlauf abschneidet statt zu scrollen. Nur diese eine Karte war betroffen (`clipped`-Zählung: 1). | Eine Regel `.info-card h3.wrap { flex-wrap: wrap; row-gap: 4px; }` und `class="wrap"` an genau dieser Kopfzeile. Danach: `h3` 323 == 323 px, Badges enden bei 357 und 170 px, **0** abgeschnittene Kartenköpfe. Eine Assertion im Render-Harness hält die Umbruch-Klasse fest. |

### 4. Beleg: Verweigerungs-Verlauf mit echten Balken

Der Verlaufs-Pfad war in Zyklus 7 nur über den Harness belegt, weil B29 alle
Läufe vor dem Gate abfing. Für diesen Beleg wurde **kein Datensatz geschrieben
und keine Zahl gesetzt**, sondern der Kernel selbst befragt: drei echte
Chat-Aufträge über den WebSocket (`Suche: Wetter Berlin`, `Suche: Python 3.13
Release Notes`, `Browser auf GitHub` / `Suche: Isaac Dashboard`) — die Strategie
erlaubte diesmal Werkzeuge (`integration:strategy 0.76`), also erreichten die
Läufe das Gate.

| Lauf | Status | Gate-Events | Verweigerungen | Quelle |
|------|--------|-------------|----------------|--------|
| `f7ac7aa1` | done | 3 | 3 | `implicit-deny` (`catalog_public_stackoverflow_search`, `bridge_copilot_agent`, `bridge_jules`) |
| `9213e809` | done | 3 | 3 | `implicit-deny` (`catalog_public_stackoverflow_search`, `bridge_grok_agent`, `catalog_public_github_repo_search`) |
| `9468fe11` | done | 3 | 3 | `implicit-deny` (`catalog_public_stackoverflow_search`, `catalog_public_github_repo_search`, `bridge_copilot_agent`) |

Gemessen im Browser (1440 px, Theme `studio-dark`): Karte *Verweigerungs-Verlauf*
mit Kopf `9 von 9 verweigert · 3 Läufe mit Gate`, **drei** Balken à 22 × 49 px,
`Quote 100% · Spitze 3 · 3 von 3 Läufen betroffen`, darunter die drei Läufe im
Klartext mit Uhrzeit und `3 von 3 · 100%`. Bei 390 px: Balken bei x = 34/59/84,
`scrollWidth == clientWidth == 390`.

| Zustand | Beleg |
|---------|-------|
| Karte 1440 px | `artifacts/zyklus7b-verlauf-karte-1440.png` |
| Signale 1440 px (Kontext) | `artifacts/zyklus7b-signale-1440.png` |
| Karte 390 px (nach dem Umbruch-Fix) | `artifacts/zyklus7b-verlauf-balken-390.png` |

### 5. Was der Beleg nicht sagt

Alle drei Läufe enden bei **100 % Verweigerung** und alle Verweigerungen kommen
aus `implicit-deny` — die Werkzeuge sind im Katalog nicht als Capability
deklariert. Ein Balken mit `allowed = true` existiert weiterhin nicht; der
Verlauf zeigt also die **eine** Hälfte des Gates. Das ist die reale Verteilung,
nicht die erwartete, und die Karte behauptet nichts darüber hinaus.

### 6. Validierung (ausgeführt)

| Prüfung | Ergebnis |
|---------|----------|
| Volle Suite (`tests_phase_a_stabilization`, `tests_state_io`, `tests_provider_configuration`, `tests_dashboard_render`) | **279 Tests OK** |
| `tests_dashboard_render` nach der letzten Änderung | **9 Tests OK** |
| Hash-Gleichheit vor/nach der Vereinfachung | `diff` leer (Prüfsummen + alle Glieder) |
| `node --check` (Inline-Skript, 103 953 Zeichen) | OK |
| `sanity_check.py` | `Ergebnis: OK` |
| HTTP | `/` 200, `/healthz` 200 |
| Browser | Theme `studio-dark`, 3 Balken, 0 abgeschnittene Kartenköpfe, 0 Konsolen-/Request-Fehler |

### 7. Umfang

Geändert: `dashboard.html` (Kategorie D) und `tests_dashboard_render.py`
(Kategorie E, eine Assertion). **Kein** Kernel-Modul, `tool_policy.py`
unverändert, `record_success()`/`record_failure()` weiterhin **nicht**
verdrahtet. Die Gewichte in `data/neural_weights.json` blieben auf dem
Suite-Stand (0,76) — die Läufe kamen ohne Eingriff am State durch das Gate.

### 8. Recherche

In diesem Nachprüfungs-Abschnitt **keine neue Recherche** — die Nachbarschafts-
und Online-Liste aus Zyklus 7 (§8, sieben Projekte, drei datierte Einträge)
bleibt unverändert gültig. Der nächste reguläre Takt setzt sie fort.

### 9. Offene Prioritäten (unverändert gegenüber Zyklus 7, §9)

| Prio | Punkt | Anmerkung |
|------|-------|-----------|
| P1 | Gate-Zustand „held" sichtbar machen | Setzt die dritte Entscheidung in `tool_policy.py` voraus — **nur mit Owner-Freigabe** |
| P1 | Erfolgspfad im Browser | **blockiert** bis ein Provider-Schlüssel gesetzt ist |
| P1 | `record_*`-Verdrahtung | **offene Owner-Entscheidung**, unverändert |
| P2 | Capability-Deklaration der Katalog-Werkzeuge | Erst dann entsteht ein Balken mit `allowed = true`; `tool_policy.py`/Katalog, also Kernel |
| P2 | Kette persistieren (Kopf je Lauf) | `audit.py`-Arbeit |
| P3 | Recall-IDs, Tool-Latenz, Freigabe-Inbox | weiterhin Kernel-nah |

## Zyklus 8 — 2026-12-01

### 1. Auftrag

Regulärer 30-Minuten-Takt. §9 aus Zyklus 7 führt vier Punkte, alle kernel- oder
owner-blockiert (Gate-Zustand „held", Erfolgspfad ohne Provider-Schlüssel,
`record_*`-Verdrahtung ohne Freigabe, Capability-Deklaration in `tool_policy.py`).
Für diesen Takt war damit kein P1-Punkt machbar — also ein reiner Kategorie-D-Punkt.

### 2. Befund (gemessen, nicht vermutet)

`grep -c '@media print' dashboard.html` ergab **0**. Das Cockpit hatte elf Ansichten,
eine Befehlspalette, vier Themes und einen Druckknopf-freien Verweigerungs-Verlauf:
Alles, was das Dashboard belegt, war nur auf dem Bildschirm lesbar. Für ein System,
dessen Kernaussage „auditierbare Evidenz" ist, ist das eine funktionale Lücke, keine
Optik-Kosmetik: Wer einen Lauf belegen will, konnte ihn nicht mitnehmen.

### 3. Umsetzung: Belegblatt (Ansicht 11)

Neue Ansicht `evidence` — `renderEvidenceStage()` — mit fünf Abschnitten:

| Abschnitt | Inhalt | Quelle |
|-----------|--------|--------|
| Zählwerk | Task-Läufe, Läufe mit Gate, Prüfungen, verweigert, erlaubt, Quote, unklare Ausführungen, Audit-Puffer | `tasks[]`, `audit.total_buffer` |
| Policy-Gate nach Quelle | Prüfungen je Quelle, verweigerte Werkzeuge, Modus, nicht deklarierte Capability | `policyStats()` |
| Verlauf je Tag | Läufe / Prüfungen / Verweigert / Quote je Tag | `denialDays()` |
| Läufe mit Gate-Event | je Lauf: Status, Zeit, Verweigert/Prüfungen, Quote | `denialRuns()` |
| **Nicht in diesem Blatt** | vier bis fünf Sätze darüber, was der Beleg *nicht* sagt | abgeleitet aus den Zählern |

Der letzte Abschnitt ist der eigentliche Unterschied: Das Blatt nennt seine Grenzen
selbst — keine Antwortqualität, kein Blick über den Puffer hinaus, und ob ein
erlaubter Balken existiert, wird **gezählt** (`allowed = checks - denied`) und nicht
behauptet. Fehlt eine Quelle, steht die Lücke als Lücke da („Ohne Gate-Event entsteht
kein Tag"), niemals eine 0 mit Bedeutung.

Ergänzt: Nav-Eintrag 11, Befehlspalette („Belegblatt" und „Belegblatt drucken"),
Titel `BELEG · WAS MESSBAR IST`, und ein `@media print`, das Header, beide
Seitenleisten, Panel-Kopf, Palette und Toasts ausblendet und das Blatt schwarz auf
weiß setzt (Theme-Variablen sind auf Papier unbrauchbar).

### 4. B33 — der Verlauf überlebt keinen Neustart (Befund, nicht behoben)

Beim Aufbau des Belegs fiel auf: `data/isaac.db` enthält **81** Zeilen in
`task_results`, die Live-Task-Liste meldete nach dem Neustart aber **0**. Der
Verweigerungs-Verlauf und das Belegblatt lesen ausschließlich den Live-Puffer —
nach einem Neustart ist die Evidenz im UI weg, obwohl sie in der Datenbank steht.
Das ist eine Herkunftsfrage der Daten (Hydration im Monitor/Task-Store), also
Kategorie B/C, **nicht** in diesem Takt angefasst. Festgehalten als offener Punkt.

### 5. B34 — Mobil-Überlauf des Blatts (behoben)

Erste Messung bei 390 px: Blatt **393 px** breit, **64** Knoten über dem Viewport
(`docOverflow` blieb 0, weil der Scroll-Container den Überlauf aufnahm — der Fehler
war also unsichtbar, aber vorhanden). Fünf Spalten mit ISO-Zeitstempeln sprengten
die Breite. Fix scoped auf `max-width: 520px`: Blatt-Padding 12/10 px, Tabellen
0,62 rem, Zellen 3/4 px, plus `overflow-wrap: anywhere` an den Zellen.
Nachher: Blatt **345 px** bei 390 px Fenster, **0** auslaufende Knoten.

### 6. Validierung (ausgeführt)

| Prüfung | Ergebnis |
|---------|----------|
| Volle Suite (`tests_phase_a_stabilization`, `tests_state_io`, `tests_provider_configuration`, `tests_dashboard_render`) | **279 Tests OK** |
| Neue Assertions (Belegblatt, Zählwerk, Quellen, Tag, Läufe, Grenzen, Herkunft, Druck-Aktion) | grün, im bestehenden Render-Test |
| `node --check` (Inline-Skript, 110 504 Zeichen) | OK |
| `sanity_check.py` | `Ergebnis: OK` |
| HTTP `/` und `/healthz` | 200 / 200 |
| WS (`ws://…:3004/ws`) | `init`-Frame, `tasks_request` → `tasks` |
| Browser 1440 px (Theme `studio-dark`) | Blatt 815 px, `docOverflow` 0, kein `undefined`/`NaN` |
| Druck-Emulation (Chromium `media: print`) | `body` #fff / Text #000, Blattrahmen 0 px, Header und beide `aside` `display: none` |
| Browser 390 px | Blatt 345 px, 0 auslaufende Knoten |

Die Zahlen im Screenshot sind echte Läufe dieses Takts: `22479fbc` (16:06:26) und
`8ad93051` (16:07:59), je **3 Gate-Events**, alle `implicit-deny` — 6 von 6
verweigert, Quote 100 %, 91 Audit-Einträge im Puffer. Keine Zahl wurde gesetzt.

### 7. Umfang

Geändert: `dashboard.html` (Kategorie D, ~120 Zeilen JS + CSS) und
`tests_dashboard_render.py` (Kategorie E, neun Assertions). **Kein** Kernel-Modul,
`tool_policy.py` unverändert, `record_success()`/`record_failure()` weiterhin nicht
verdrahtet, `data/neural_weights.json` unverändert (0,7141 auf `integration:strategy`).

### 8. Recherche (Stand 2026-12-01)

Der Begriff „Beleg" ist in der Nachbarschaft angekommen — belastbar belegt:

| Fund | Datum | Was es zeigt | Delta zu Isaac |
|------|-------|--------------|----------------|
| [agentmetry](https://github.com/blitzcrieg1/agentmetry) (Apache 2.0, public alpha) | 2026-07-02 | `agentmetry export --evidence` / `--compliance-digest`, `verify` rechnet den Evidence-Pack-Hash nach, `prove` liefert einen Inclusion-Proof, JSONL-Kette | Isaac hat die Kette, aber **keinen Export**: das Blatt ist Ansicht, keine Datei |
| [AgentLens](https://new.benhalpern.com/spanobserver/agentlens-ai-agent-audit-trail-hash-chaining-opentelemetry-and-mcp-33i) | 2026-11-15 | SHA-256-Kette über jedes Event, Bruch genau an der manipulierten Zeile; Hinweis, dass es **keine Signatur** ist | Isaac sagt das schon („gleiche Bauart, nicht gleiche Gewähr"); ein Signaturnachweis fehlt beiden |
| [agentlighthouse](https://github.com/neural-nomad1709/agentlighthouse) | 2026 | explizites Deny schlägt Allow, ungelistet = `default` deny-all; Evidence-Dashboard mit „blocked-or-held rate", p50/p95, Farbdisziplin: `unverified` amber, **nie** rot „BROKEN" | Isaac hat die Farbdisziplin („unklar → Mensch"), aber keine p95 und keinen Held-Zustand |
| [AgenTrust Telemetry v2](https://agentrust-io.com/research/agentrust-telemetry/v2/paper.pdf) + [Acceptance Before Export](https://agentrust-io.com/research/telemetry-evidence-acceptance/v3/paper.pdf) | 2026-10-01 | „sampled operational telemetry is complete audit evidence" ist ein **Fehlschluss**; Vollständigkeit ist eine Produzenten-Behauptung, die der Akkumulator protokolliert, nicht misst | genau die Haltung von „Nicht in diesem Blatt" — Isaac formuliert sie nur, jene formalisieren sie |
| [OTel GenAI + Weaver live-check](https://opentelemetry.io/blog/2026/agent-harness-genai-instrumentation) | 2026 | SemConv-Verstöße als `violation`/`improvement`/`information`, Nonzero-Exit bei Verstoß | Isaac prüft seine Traces nicht gegen ein Schema — offener Punkt |
| AIM (OpenA2A) Observability | 2026 | Authorization-Spans mit `agent.id`, Capability, Outcome über OTLP | Isaacs Gate-Events sind trace-lokal, nicht OTLP-fähig |

Damit ist die Einordnung ehrlich: **das Belegblatt ist keine Erfindung**, es ist der
Anschluss an einen Trend (agentmetry, agentlighthouse, AgenTrust) — mit einer
Eigenheit, die dort so nicht steht: der ausdrückliche Negativ-Abschnitt als Teil des
Dokuments. Nächster sinnvoller Schritt wäre kein neues Panel, sondern `--evidence`:
das Blatt als JSON/Markdown-Datei mit denselben Zählern, damit es den Puffer überlebt
(B33). Das braucht einen Schreibpfad — also Owner-Entscheidung, nicht UI.

### 9. Offene Prioritäten

| Prio | Punkt | Anmerkung |
|------|-------|-----------|
| P1 | **B33** Verlauf nach Neustart aus `task_results` hydratisieren | Kategorie B/C; ohne das ist jede Evidenz nur bis zum nächsten Restart sichtbar |
| P1 | Gate-Zustand „held" sichtbar machen | dritte Entscheidung in `tool_policy.py`, nur mit Owner-Freigabe |
| P1 | Erfolgspfad im Browser | blockiert ohne Provider-Schlüssel |
| P1 | `record_*`-Verdrahtung | offene Owner-Entscheidung, unverändert |
| P2 | Beleg als Datei (`--evidence`-Äquivalent) | braucht Schreibpfad; würde B33 entschärfen |
| P2 | Capability-Deklaration der Katalog-Werkzeuge | erst dann entsteht ein erlaubter Balken |
| P3 | p95 und Held-Quote im Verlauf | Vorbild agentlighthouse; reine UI, sobald der Zustand existiert |

## Zyklus 9 — 2026-12-01

### 1. Auftrag

Leitthema: **Evidenz überlebt den Neustart.** Nach Zyklus 8 stand der Beleg nur im
Live-Puffer: nach einem Serverstart zeigte der Verlauf 0 Läufe, obwohl 81 Zeilen in
`task_results` lagen. Dazu der selbst benannte nächste Schritt `--evidence`
(dasselbe Blatt als Datei).

### 2. Befund am realen Bestand (nicht angenommen)

Vor jeder Zeile Code wurde geprüft, was tatsächlich gespeichert ist:

| Quelle | Was drin steht | Was **nicht** drin steht |
|---|---|---|
| `task_results` (89 Zeilen) | `id, ts, description, result, score, iterations, provider, tags` | **keine Spalte für den Decision Trace**, kein Status |
| `audit.jsonl` · `typ="task"` (344) | `task_id, status, score, detail, ts` | Status nur `created`/`running`/`done`/`tool_result` — **kein `failed`** |
| `audit.jsonl` · `typ="capability"` (105) | `task_id, allowed, resource, policy_source, reason, ts` | kein `mode`, kein `declared` |
| Identitäten | alle **89** `task_results`-IDs kommen in den `task`-Events vor; **7** Läufe haben `capability`-Events | zwei weitere `capability`-IDs (`t-trace-*`) stammen aus Tests |

Daraus folgt: der **Lauf** kommt aus `task_results`, der **Status** aus dem letzten
`task`-Event, die **Gate-Prüfungen** aus den `capability`-Events. Alles andere bleibt
Lücke. Ein Trace lässt sich nicht rekonstruieren, weil er nie geschrieben wurde.

### 3. Umsetzung

**Neu: `monitor_evidence.py`** (Kategorie D, rein lesend, kein Kernel-Import):
`persisted_runs()` liest `task_results` (read-only SQLite-URI) und `audit.jsonl`
einmal je Änderung (Cache 2 s, weil der WS-Poll im 0,5-s-Takt läuft) und baut
Läufe im Format der Live-Tasks. `merge_runs()` legt Live-Läufe zuerst und ergänzt
nur, was nicht live ist — nie überschreiben, nie duplizieren.

**Status als Lücke:** `done` ist final, `running` nicht. Ein Lauf mit letztem
Audit-Stand `running` bekommt `status: null`, `status_letzter: "running"`,
`status_final: false`. Die UI zeigt `— (audit: running, kein Abschluss)`. Vorher
hätte sie „running" behauptet — also einen laufenden Task, der seit Stunden fertig ist.

**`monitor_server.py`:** `_tasks_payload()` liefert live + persistiert plus
`herkunft_meta` (live / persistiert / mit Trace / ohne Trace). Alle drei
`tasks`-Sendestellen nutzen ihn.

**`dashboard.html`:** `persistedStats()`; Verlaufskarte und Belegblatt zeigen
„davon aus der Datenbank", „davon ohne gespeicherten Trace"; das Blatt nennt die
drei neuen Lücken (Status, `mode`/`declared`, Ausführungsereignisse).

**Export (zwei Wege, ein Text):** `evidenceModel()` ist die einzige Zählquelle;
`renderEvidenceStage()` und `evidenceMarkdown()` lesen dasselbe Modell, damit
Bildschirm und Datei nicht auseinanderlaufen können. `exportEvidence()` schreibt
per `POST /api/evidence/export` eine Serverkopie (`workspace/evidence/beleg-*.md`
+ `.json`, nur von localhost) **und** lädt dieselbe Datei herunter; beide tragen
denselben SHA-256, den der Browser vor dem Senden berechnet.

### 4. Der Beleg: Vorher → Neustart → Nachher

Echter Lauf über den WebSocket (`087b5aa2`), dann Server beendet (PID 11876) und
neu gestartet (PID 12751). Vorher: 1 live + 89 aus der DB. Nachher: 0 live, 90 aus
der DB — dieselben Gate-Läufe, dieselben Zahlen.

| Kennzahl | vor dem Neustart | nach dem Neustart |
|---|---|---|
| Task-Läufe sichtbar | 90 (1 live / 89 DB) | 90 (0 live / 90 DB) |
| Läufe mit Gate-Event | 8 | **8** (identische IDs) |
| Gate-Prüfungen | 24 | **24** |
| davon verweigert / erlaubt | 24 / 0 | **24 / 0** |
| Verlauf je Tag | 30.11.: 5/15 · 01.12.: 3/9 | **unverändert** |
| Läufe ohne Trace (Lücke) | 82 | 82 |

Der Dateidiff der beiden Exporte zeigt **nur** die ehrlichen Verschiebungen:
live 1→0 / DB 89→90, `unklar` 1→0 und Audit-Puffer 72→44 (beides live-only Zähler),
`mode`/`declared` unbekannt statt aus dem Live-Trace, und der Status von `087b5aa2`
von `done` auf `— (audit: running, kein Abschluss)` — sein Abschluss wurde nie
persistiert. Die Gate-Zahlen und alle Laufzeilen sind im Diff **nicht** enthalten.

### 5. Datei = Ansicht (nachgewiesen, nicht behauptet)

| Prüfung | Ergebnis |
|---|---|
| Download (`beleg-20261201-113554.md`) | 3390 B, `sha256 3d114f81…` — identisch mit dem im Browser berechneten Hash |
| Serverkopie aus genau dieser Datei (`POST`, localhost) | `workspace/evidence/beleg-20261201-163612.md`, 3390 B, gleicher Hash, `cmp` leer |
| DOM ↔ Markdown (im Browser verglichen) | `equal: true`, 0 Abweichungen in Zählwerk, Tages- und Lauf-Tabelle |
| Nach dem Neustart erneut | Export 3408 B, `sha256 5f581aae…`, DOM ↔ Datei wieder `equal: true` |
| Nach den Text-Ergänzungen | Export 3589 B, `sha256 e8449374…`, DOM ↔ Datei `equal: true` |

Der Preview-Tunnel kommt **nicht** von localhost; die Serverkopie antwortet dort
ehrlich mit 403 („Beleg-Export nur von localhost"), der Download funktioniert
trotzdem — die Statuszeile nennt beides. Die Serverkopie wurde deshalb vom
Workspace aus mit genau der heruntergeladenen Datei geschrieben.

### 6. B35 — Mobil-Layout des Blatts (behoben)

Der 390-px-Screenshot zeigte die Tabelle dreispaltig zusammengequetscht
(„davon ohne gespeichert en Trace"). Gemessen: 0 auslaufende Knoten, aber unlesbar.
Fix scoped auf `max-width: 520px`: die Spalte „Quelle im Datensatz" wird
ausgeblendet (sie steht im Export), der Blattkopf stapelt. Nachher 390 px:
Blatt **345 px**, 0 auslaufende Knoten, `td.src` → `display: none`,
`.sheet-head` → `column`. Bei 1440 px bleibt die Spalte sichtbar (Blatt 815 px).

### 7. Validierung (ausgeführt)

| Prüfung | Ergebnis |
|---|---|
| Volle Suite | **284 Tests OK** (279 + 5 neue Persistenz-/Export-Tests) |
| `tests_dashboard_render` | **14 Tests OK** |
| `node --check` (Inline-Skript, 119 100 Zeichen) | OK |
| `sanity_check.py` | `Ergebnis: OK` |
| HTTP `/`, `/healthz` | 200 / 200 |
| WS `:3004/ws` | `init`, `tasks_request` → 90 Tasks, `herkunft_meta` korrekt |
| Server-Neustart | Live 0 → 90 persistierte Läufe, 8 Gate-Läufe mit identischen IDs |
| Druck-Emulation | `body` #fff / #000, Blattrahmen 0, Header und `aside` `display: none` |
| 1440 / 390 px | Overflow 0 / 0, 0 auslaufende Knoten |

### 8. Umfang

Geändert: `monitor_evidence.py` (neu, D), `monitor_server.py` (D, Payload + Route),
`dashboard.html` (D), `tests_dashboard_render.py` (E, 5+2 Tests, 3 Assertions).
`tool_policy.py`, `executor.py`, `memory.py` und `data/neural_weights.json`
unverändert; `record_*` weiterhin nicht verdrahtet.

### 9. Recherche (Stand 2026-12-01)

Die Nachbarschaft löst genau diese Lücke — mit einem Muster, das Isaac noch fehlt:

| Fund | Datum / Lizenz | Wie es die Persistenz-/Export-Lücke löst |
|---|---|---|
| [chainproof](https://github.com/vajramatt/chainproof) | 2026-08-16, MIT | durable missions, append-only Checkpoints; `chainproof export RUN_ID proof.json` + `verify-file` prüft Kette, Sequenz, Kopf **ohne** Datenbank |
| [halo-record](https://github.com/bkuan001/halo-record) | MIT | `halo export … -o evidence.csv` **plus** `evidence.csv.manifest.json` mit `csv_sha256` — nachträgliche Bearbeitung bricht den Manifest-Bezug |
| [agent-receipts/dashboard](https://github.com/agent-receipts/dashboard) | Go, lokal | reiner Leser auf der SQLite-Receipt-DB; Verify strukturell (ohne Schlüssel) oder vollständig (Ed25519) |
| [agent-runner](https://github.com/Codagent-AI/agent-runner/blob/main/docs/run-state-and-audit.md) | — | Run-State **außerhalb** der Session: `state.json`, `audit.log` (JSONL), `run-metrics.json` — „inspected, resumed, debugged, audited after the CLI exits" |
| [agentlog](https://github.com/rutts29/agentlog) | — | normalisiert on-device-Artefakte in ein **SQLite-Evidence-Ledger**; Dashboard und MCP lesen nur |
| [agentpaas audit-export](https://github.com/AgentPaaS-ai/agentpaas/blob/main/docs/audit-export.md) | — | `audit export --output audit.jsonl`, `audit verify --file` prüft `seq`/`prev_hash`/`record_hash` auf einer zweiten Maschine |
| [agentlens](https://github.com/agentkitai/agentlens) | MIT | flugschreiberartige Hash-Kette, explizit für EU-AI-Act-Art.-12-Rechenschaft |
| [pushary](https://pushary.com/docs/agents/audit-log) | — | „Verifiable export" als JSON mit Kette + signierten Checkpoints, Prüfung ohne Konto/Schlüssel/Netz |
| [durable-agents](https://github.com/AleBrito124356/durable-agents) | — | SQLite-Job-Store + JSONL-Logs sind die Quelle; das Dashboard ist ein statischer Leser davon |
| [agent-replay](https://github.com/clay-good/agent-replay) | — | `export --format json/jsonl/golden` aus SQLite-Traces |

**Was das für Isaac heißt:** Alle zehn trennen *Aufzeichnung* (per Run persistiert)
von *Anzeige* (reiner Leser) — Isaac hat beides vermischt: der Trace lebt nur im
Executor-Speicher, `task_results` hält nur das Ergebnis. Solange das so ist, kann
kein Export die Gate-Zahl eines Laufs belegen, außer sie steht zufällig im Audit.
Konkret offen: (a) Trace je Lauf persistieren (Kernel, Owner-Freigabe),
(b) Manifest mit `md_sha256` + Kettenkopf (UI/Monitor, klein), (c) portables
`verify` über die Kette (braucht (a)).

### 10. Offene Prioritäten

| Prio | Punkt | Anmerkung |
|------|-------|-----------|
| P1 | **Trace je Lauf persistieren** (B33-Rest) | `executor.py`/`audit.py`; ohne das bleibt die Gate-Zahl persistierter Läufe eine Rekonstruktion aus dem Audit |
| P1 | Manifest + Kettenkopf beim Export | Vorbild halo-record/chainproof; klein, aber ohne (P1) nur über Live-Traces ehrlich |
| P1 | Gate-Zustand „held" | `tool_policy.py`, Owner-Freigabe, unverändert |
| P1 | `record_*`-Verdrahtung | offene Owner-Entscheidung, unverändert |
| P2 | Erfolgspfad | blockiert ohne Provider-Schlüssel |
| P2 | Capability-Deklaration der Katalog-Werkzeuge | erst dann entsteht ein erlaubter Balken |
| P3 | Ausführungsereignisse persistieren | würde `unklar`/`status_code` auch nach dem Neustart zeigen |

## Zyklus 10 — 2026-12-01

**Leitthema: Ein Beleg, den man ohne Dashboard prüfen kann — und der erkennt, wenn jemand ihn verändert hat.**

Zyklus 9 endete mit einer ehrlichen Lücke: das Belegblatt überlebt den Neustart, aber die Datei war nur ein Markdown-Blatt — ihre Herkunft musste man glauben. Zyklus 10 liefert das Manifest und einen Prüfpfad, der ohne Isaac läuft.

### Erst der Bestand, dann der Kettenkopf

Read-only gelesen (`data/isaac.db` → `task_results`, 99 Zeilen; `audit.jsonl`), bevor eine Zeile Code entstand:

| Feld | Woher | Im Kopf? | Warum |
|---|---|---|---|
| `id` | `task_results.id` | ja | Identität des Laufs |
| `ts` | `task_results.ts`, auf 19 Zeichen gekürzt wie im Blatt | ja | Reihenfolge, im Blatt sichtbar |
| `checks` | Anzahl `capability`-Events je `task_id` | ja | genau die Zahl der Spalte |
| `denied` | davon `allowed !== true` | ja | genau die Zahl der Spalte |
| `allowed` | `checks − denied` | ja, abgeleitet | im Blatt als Zeile |
| `quelle` | `herkunft` (`live` / `task_results`) | ja | Provenienz, im Blatt benannt |
| Status | letztes `task`-Event | **nein** | Audit kennt kein `failed`, viele Läufe haben keinen Abschluss |
| `mode`, `declared` | in keinem Event vorhanden | **nein** | nicht erfindbar |
| Ausführungsereignisse | nur im Speicher des Executors | **nein** | nicht persistiert |

Ein Kopf über Felder, die es nicht gibt, wäre Zierde. Der Kopf deckt genau die Zeilen, die das Blatt zeigt — und die drei Lücken stehen als `luecken[]` im Manifest.

### Eine Formel, zwei Sprachen

```
sha256(utf8('id|ts|checks|denied|allowed|quelle|prev')) -> hex; genesis prev=''
```

Python: `monitor_evidence.chain_link()` (hashlib). Browser: `chainLink()` (crypto.subtle). Ein Test nagelt die Zeichenkette auf einen festen Hash fest (`chain_link_is_pinned_to_one_canonical_string`), damit beide Seiten nicht unbemerkt auseinanderlaufen.

### Das Manifest

`beleg-<stamp>.manifest.json`, Schema `isaac-evidence-manifest/1`:

| Feld | Inhalt |
|---|---|
| `schema` | `isaac-evidence-manifest/1` |
| `erzeugt` / `erzeugt_iso` | Blattzeit + vollständiger UTC-Zeitpunkt (ISO 8601) |
| `datei`, `bytes`, `md_sha256` | Name, Größe und SHA-256 des Blatts |
| `kennzahlen` | `task_laeufe`, `laeufe_mit_gate`, `pruefungen`, `verweigert`, `erlaubt` — aus demselben `evidenceModel()`, das das Blatt rendert |
| `fenster` | „letzte 30 Läufe mit Gate-Event, aufsteigend nach ts" |
| `quellen`, `herkunft` | woher die Felder stammen, live/DB-Zahl |
| `chain_format`, `chain_head`, `laeufe[]` | Kette mit `prev_hash`/`hash` je Glied |
| `luecken[]` | die drei nicht ableitbaren Punkte, ausdrücklich benannt |
| `verification` | Urteil des Servers beim Schreiben (nur in der Serverkopie) |

Beim Schreiben prüft der Server **unabhängig**: `persisted_gate_summary()` liest `task_results`/`audit.jsonl` selbst, `verify_pair()` prüft Blatt + Manifest, das Ergebnis steht als `verification` im Manifest, `close.stimmig` in der Antwort.

### Der Prüfpfad

`python verify_evidence.py <blatt.md> [--manifest …] [--json]` — kein Dashboard, keine Datenbank, kein Schlüssel, nur zwei Dateien. Fünf Prüfungen: `md_sha256`, `bytes`, `zahlen_blatt_manifest`, `kette` (jedes Glied neu gerechnet, in Manifest-Reihenfolge), `kette_gegen_kennzahlen` (Summen). Exit-Codes: **0** unverändert, **1** Abweichung, **2** Datei nicht lesbar.

### Beide Richtungen, echte Läufe

**Erfolg** (Download 16:54, `beleg-20261201-115424.md`, 3589 B, `sha256 d0644a55…`, Manifest 3691 B):

```
[OK] schema · md_sha256 · bytes · zahlen_blatt_manifest · kette · kette_gegen_kennzahlen
Kettenkopf 306994490deb… aus 8 Gliedern
ERGEBNIS  Beleg unverändert  (Exit 0)
```

**Negativ 1 — ein Zeichen im Blatt** („Task-Läufe sichtbar 99 → 98"), gleiche Größe, gleiche Zahlenbreite:

```
[FEHL] md_sha256: Datei 8462caf7743d… · Manifest d0644a55227c…
[FEHL] zahlen_blatt_manifest: task_laeufe: Blatt 98 ≠ Manifest 99
ERGEBNIS  Abweichung: md_sha256, zahlen_blatt_manifest.   (Exit 1)
```

**Negativ 2 — Manifest-Zahl** (`verweigert 24 → 23`): Exit 1, `zahlen_blatt_manifest` und `kette_gegen_kennzahlen`.
**Negativ 3 — Kettenglied** (`checks 3 → 4`): Exit 1, `kette: Glied 3 (f7ac7aa1): hash passt nicht zu den Feldern; Glied 4 (9468fe11): prev_hash passt nicht zur Vorgängerkette` — ein Eingriff in ein Glied bricht alle folgenden.
**Negativ 4 — Aufruffehler** (Manifest fehlt): Exit 2 mit klarer Meldung, nicht als „bestanden" getarnt.

### Ansicht, Datei, Manifest und Prüfausgabe zeigen dasselbe

| Ort | SHA-256 | Kettenkopf | Zahlen |
|---|---|---|---|
| Browser (Blattkopf) | `d0644a55227c…` | `306994490deb0090…`, 8 Läufe | 99 · 8 · 24 · 24 · 0 |
| Datei (sha256sum) | `d0644a55…` | – | 99 · 8 · 24 · 24 · 0 |
| Manifest | `md_sha256 = d0644a55…`, 3589 B | `306994490deb…`, 8 Glieder | identisch |
| `verify_evidence.py` | `d0644a55…` | `306994490deb…` | identisch |

Der Browser prüft seine eigene Ausgabe mit denselben fünf Regeln (`verifyLocal()`): **5/5**. Die Serverkopie (localhost) prüft zusätzlich gegen den eigenen DB-Lesestand: **7/7** inklusive `server_abgleich: Manifest nennt 8 persistierte Läufe · Server liest 8`.

### Neustart

Server 12751 → beendet → neu gestartet (PID 15237), HTTP 200/200. Gate-Zahlen und Kettenkopf **identisch**: 8 Läufe, 24 Prüfungen, 24 verweigert, 0 erlaubt, Kopf `306994490deb…`. Das heruntergeladene Paar wurde nach dem Neustart erneut offline geprüft: Exit 0.

**Befund am Rande:** `Task-Läufe sichtbar` stieg 93 → 99, weil jeder Serverstart seine eigenen Smoke-Tasks schreibt (`code: sortiere eine Liste`, `Suche: Wetter Berlin`, `unterbrochener CHAT`, 16:51:31 und 16:52:32). Das Blatt zählt sie wahrheitsgemäß mit; die Gate-Zahlen bleiben unberührt. Neuer Punkt P2: Boot-Tasks markieren oder ausschließen.

### Optik/Funktion: Verifikationszeile im Blattkopf

Sichtbarer Status direkt im Blatt: `✓ Verifikation: Browser 5/5 · Server nicht erreichbar · Manifest … (3691 B)` plus SHA-256 und Kettenkopf, jeweils mit vollem Wert im `title`.

Der erste Einbau **brach** die 1440-px-Ansicht: die Zeile stand in der linken Kopfspalte, der unbrechbare Dateiname lief in die Export-Spalte. Gemessen, dann behoben — eigene Zeile unter dem Kopf, `overflow-wrap:anywhere`, `flex-wrap:wrap`, `min-width:0`:

| Messung | 1440 px | 390 px | Druck |
|---|---|---|---|
| Überlappung Verifikation ↔ Export | **0 px²** | – | – |
| Text über den Viewport | 0 Knoten | 0 Knoten | – |
| `scrollWidth` | 815 (Blatt) | **390** bei `innerWidth 390` | – |
| auslaufende Knoten | 0 | **0** | – |
| Schrift/Hintergrund | – | – | `#000` auf `#fff`, Header + `aside` aus, Verifikationszeile sichtbar |

### Recherche: Offline-Verifikation von Audit-Paketen (datiert)

| Projekt | Datum | Lizenz | Was es lehrt |
|---|---|---|---|
| kobe-finance/provance-verify | 23.10.2026 | Apache-2.0 | Exit 0/1/2 = verifiziert / Prüfung fehlgeschlagen / Eingabe unlesbar — dieselbe Konvention, die hier unabhängig entstand; `--json`; jede Datei gegen SHA-256, Hashes über RFC 8785 (JCS) |
| policygate-ai/evidence-verifier | 22.11.2026 | Apache-2.0 | ein einzelnes Python-Skript **im Pack**; `SPEC.md` so präzise, dass ein Dritter einen eigenen Verifier schreiben kann; Roots im Pack werden nie vertraut |
| substrateagnostic/agentledger | 25.12.2025 | MIT | `produce` schreibt `hash_manifest.json` + `entries.ndjson`; Kette + Merkle-Root + Ed25519, Kanonisierung nach RFC 8785 |
| b7n0de/proofbundle | 16.11.2026 | MIT | Exit 0/1/2/3 (verifiziert / fehlgeschlagen / malformed / Policy); eine Datei, kein Server, kein Netz |
| FiniumAI/evidence-verify | 27.09.2026 | Apache-2.0 | stdlib-only, re-hasht jedes File, aggregierter Root-Hash, RFC-3161 optional |
| audit-labs/evidence-seal | – | GPL-3.0 | Manifest mit SHA-256 je Datei + Merkle-Fingerprint; `verify` **nennt jede geänderte Datei** |
| bkuan001/halo-record | 01.11.2026 | MIT | `evidence.csv.manifest.json` mit `csv_sha256` + Kettenkopf; `halo verify` Exit 1 (kaputt) / 3 (leere Kette) |
| praesidia.ai (Leitfaden) | 17.10.2026 | Verifier Apache-2.0 | sechs Proof-Zeilen, eine `RESULT`-Zeile, eigener Exit-Code; sagt ausdrücklich, was ein „Pass" **nicht** beweist |
| deepsweep.ai Evidence Kit | – | – | „zwei kurze Python-Dateien, nichts zu installieren"; Trennung von Beweis und Nicht-Beweis |
| Compliance-AIops | 12.07.2026 | – | `hash = SHA-256(prev_hash ‖ canonical_json(record))`, Genesis `prev` = 64 Nullen, `chainHead` reproduzierbar |
| mrpkk/attest | – | Apache-2.0 | Konformitätskorpus mit Vektoren, die **abgelehnt** werden müssen |

Isaac liegt mit diesem Zyklus auf derselben Linie wie provance-verify und halo-record — mit einer bewussten Bescheidenheit: kein Signaturschlüssel, keine externe Zeitankerung, also **Integrität ohne Herkunftsbeweis**. Wer die Datei weiterreicht, kann prüfen, dass sie unverändert ist; nicht, dass Isaac sie erzeugt hat.

### Prüfungen dieses Zyklus

- volle Suite: **291 Tests OK** (284 + 7 neue in `TestEvidenceManifest`)
- `node --check` OK (128 270 Zeichen Inline-JS)
- `sanity_check.py`: OK
- Serverstart, HTTP `/` + `/healthz`: 200/200; WS-Init + `tasks_request` im Browserdurchlauf
- Export, Download beider Dateien, Offline-Prüfung, drei Negativtests, Serverkopie mit Gegencheck, Neustart, 1440/390/Druck — alles selbst ausgeführt

### Offen

| Prio | Punkt | Warum |
|---|---|---|
| P1 | Trace je Lauf persistieren | der Kopf belegt die Zeilen; die Ausführung selbst bleibt ungespeichert |
| P1 | Signatur + Zeitanker (Ed25519, RFC 3161) | heute Integrität ohne Herkunft (Vorbild agentledger/evidence-verifier) |
| P1 | Gate-Zustand „held" | `tool_policy.py`, Owner-Freigabe, unverändert |
| P1 | `record_*`-Verdrahtung | offene Owner-Entscheidung, unverändert |
| P2 | Boot-Smoke-Tasks markieren | zählen sonst als echte Läufe (93 → 99 nach zwei Starts) |
| P2 | Erfolgspfad | blockiert ohne Provider-Schlüssel |
| P2 | Capability-Deklaration der Katalog-Werkzeuge | erst dann entsteht ein erlaubter Balken |
| P3 | Ausführungsereignisse persistieren | würde `unklar`/`status_code` auch nach dem Neustart zeigen |

---

## Zyklus 11 — 2026-12-01 · „Ein Beleg, der seine Herkunft beweist"

**Auftrag:** Manifest mit Ed25519 signieren, den Kettenkopf per RFC 3161 verankern, damit
`verify_evidence.py` auch die Herkunft prüft — und die Smoke-Tasks der Serverstarts markieren,
damit sie nicht als echte Läufe im Belegblatt zählen.

### Befund vor dem Bau (am Bestand gemessen, nicht angenommen)

Der Auftrag nannte „Smoke-Tasks der Serverstarts". Die Datenbank sagt etwas anderes:
`data/isaac.db` hatte zum Start **102 Zeilen**, davon 25 mit `provider` `stub`/`mock-provider`
und Test-IDs `cp_chat_full_*`. Nach einem vollen Testlauf waren es **296**, nach einem zweiten
**393** — mit **282** Zeilen `benchmark-provider` aus `evals/` und 64 Zeilen der drei
Standard-Smokes (`code: sortiere eine Liste`, `Suche: Wetter Berlin`, `unterbrochener CHAT`).
`tests_phase_a_stabilization.py` und das Eval-Harness schreiben über den echten Executor in
die **echte** `task_results`-Tabelle. Zwei Folgen:

1. Die Zählung „Task-Läufe sichtbar" war überwiegend Testrauschen: von 102 Zeilen waren 25
   schon Smoke — die Kennzahl zeigte trotzdem 99, weil sie die Zeilen mitzählte.
2. Die Benchmark-Zeilen sind **neuer** als die echten Läufe und drängen sie aus dem
   Lesefenster (`ORDER BY ts DESC LIMIT 200`) — das Blatt hätte nach einem Testlauf
   „0 Läufe mit Gate-Event" gezeigt, obwohl fünf existieren.

Beides ist mit diesem Zyklus behoben, ohne die Testsuite anzufassen: markiert wird beim Lesen.
Ursache bleibt offen (siehe „Offen"): Tests sollten `ISAAC_DATA_DIR` auf ein Tempverzeichnis
setzen, statt in die Alltagsdatenbank zu schreiben.

### Was gebaut wurde

| Baustein | Datei | Inhalt |
|---|---|---|
| Signatur + Zeitanker | `evidence_signing.py` (neu, ~330 Zeilen) | Ed25519 über die kanonische Manifestform; RFC-3161-Anfrage/-Antwort mit `openssl ts`; Schlüssel unter `data/` (gitignored, 0600) |
| Prüfung | `monitor_evidence.verify_pair` | zwei neue Checks `signatur` und `zeitanker`; `ok` nur, wenn beide stimmen |
| Offline-Prüfer | `verify_evidence.py` | `--legacy` (nur Integrität alter Belege), `--tsa-ca`, `--key-id` zum Pinnen |
| Server | `write_evidence` + `/api/evidence/export` | signiert **vor** dem Schreiben, holt den Zeitstempel, gibt die signierte Fassung an den Browser zurück |
| Smoke-Markierung | `monitor_evidence.persisted_runs` | `smoke`/`smoke_grund` je Zeile; echte Läufe zuerst, Lesefenster 5×; Gesamtzahl im `herkunft_meta` |
| Blatt | `dashboard.html` | Kennzahl „davon Smoke-/Test-Artefakte", Grenze im Text, Herkunftszeile mit Schlüssel-ID und TSA-Zeit |

**Kanonik (zeichengleich in Python und JS, wie der Kettenkopf):**
`json.dumps(manifest ohne signatur/zeitanker/verification/herkunft, sort_keys=True,
separators=(',', ':'), ensure_ascii=False)`. Signiert wird also der Inhalt, nicht das
Prüfergebnis — sonst würde das Ergebnis die eigene Signatur brechen. `key_id` ist der
16-Hex-Anfang von `SHA-256(DER-Public-Key)`.

**Zeitanker:** `openssl ts -query -data <kettenkopf> -sha256 -cert` → POST an
`https://freetsa.org/tsr` (überschreibbar per `ISAAC_EVIDENCE_TSA_URL`). Gespeichert werden
Anfrage, Antwort und TSA-CA, damit `verify_evidence.py` **ohne Netz** prüfen kann. Die Prüfung
macht `openssl ts -verify` (Signatur + Message-Imprint) und vergleicht die gespeicherte
`gen_time` mit der im Token.

### Messungen (echt ausgeführt, 2026-12-01)

| Größe | Wert |
|---|---|
| Belegblatt | 3618 B · `sha256 807d9d9be170…` |
| Manifest (signiert + verankert) | **14 587 B** · `sha256 2276a5be3d8b…` |
| Signatur | Ed25519 · `key_id 972f371d59edf0d4` (Schlüssel 119 B, Modus 0600) |
| Zeitanker | `Dec 1 20:38:05 2026 GMT` · freetsa.org/tsr · CA `2151b61137ffa86b…` · Token 6192 B Base64 |
| Kettenkopf | `5d10ab57a1232712…` über 5 echte Läufe · 15 Prüfungen, 15 verweigert |
| Belegzahlen | 19 echte Läufe sichtbar · 277 Smoke-/Test-Artefakte markiert (nicht gezählt) |
| `verify_evidence.py` | **8/8 Checks OK**, Exit 0 |
| Serverantwort | `close.stimmig: true`, `eigene_werte` 5/5/15/15 identisch |
| Suite | **410 Tests OK** (vorher 291 + 20 neue in `TestEvidenceManifest`/`TestEvidenceOrigin`/`TestSmokeArtefacts`, Rest aus den Isaacs-2.0-Modulen) |
| `node --check` | OK (132 457 Zeichen Inline-JS) · `sanity_check.py`: OK |

### Negativfälle (alle real ausgeführt, jeweils Exit-Code geprüft)

| Fall | Exit | anschlagende Checks |
|---|---|---|
| unverändertes Paar | 0 | — |
| ein Zeichen im Blatt geändert | 1 | `md_sha256`, `zahlen_blatt_manifest` |
| Zahl im Manifest geändert | 1 | `zahlen_blatt_manifest`, `kette_gegen_kennzahlen`, `signatur` |
| Signatur entfernt | 1 | `signatur` |
| Zeitanker entfernt | 1 | `zeitanker` |
| `gen_time` im Anker gefälscht | 1 | `zeitanker` |
| Imprint auf fremden Kopf gesetzt | 1 | `zeitanker` |
| fremder Schlüssel, gültig signiert | 0 | — (Identität braucht Pinning: so gewollt, wird benannt) |
| fremder Schlüssel + `--key-id` des Originals | 1 | `signatur` |
| falsches TSA-CA per `--tsa-ca` | 1 | `zeitanker` |
| alter Beleg (Schema 1) ohne `--legacy` | 1 | `schema`, `signatur`, `zeitanker` |
| alter Beleg mit `--legacy` | 0 | — (nur Integrität, ausdrücklich benannt) |

### Optik

- Zählwerk hat eine Zeile mehr („davon Smoke-/Test-Artefakte") — die Zahl steht da, zählt aber nicht.
- Herkunftszeile unter dem Blattkopf: `Signatur Ed25519 <key_id> · Zeitanker <gen_time> (TSA)`.
  Fehlt eins, steht es als Lücke da (kein grüner Haken).
- 1440 px: 0 überstehende Elemente, Blatt 815 px, `scrollWidth` 813. 390 px: `scrollWidth` 390,
  Blatt 345 px, 0 Ausreißer — auch mit der langen Herkunftszeile. Druck: `#000` auf `#fff`,
  `aside` aus, Verifikationszeile sichtbar.

### Grenzen dieses Zyklus (bewusst, nicht versteckt)

- **Signatur ≠ Identität.** Ohne gepinnten `--key-id` belegt sie Unversehrtheit, nicht Urheberschaft.
  Der Prüfer sagt das im Klartext.
- **Der Zeitanker ist nur so gut wie der TSA.** freetsa ist unabhängig, aber nicht eIDAS-qualifiziert,
  ohne SLA und mit „max. 1 Anfrage/s/IP". Fällt die TSA aus, schreibt der Export trotzdem — das
  Manifest trägt dann `status: "fehlgeschlagen"` mit Grund, und `verify` fällt durch.
- **Der Browser-Export über den Preview-Tunnel ist nicht lokal** und wird vom Server mit 403
  abgelehnt (bestehende Regel: Schreiben nur von `127.0.0.1`). Die Browser-Datei bleibt dann
  unversiegelt, und die Zeile sagt genau das. Die signierte Fassung entsteht auf dem lokalen Pfad.
- **Die Testsuite schreibt weiter in `data/isaac.db`.** Markiert wird beim Lesen; die Zeilen
  bleiben in der Datenbank. Ein voller Suite-Lauf fügt ~94 Benchmark-Zeilen hinzu.

### Recherche (online, 2026-12-01)

| Quelle | Datum | Lizenz/Art | Was Isaac daraus übernimmt |
|---|---|---|---|
| freetsa.org | Zertifikat erneuert 03/2026, gültig bis 02/2040 | freier Dienst, P-384-TSA | Default-TSA; `cacert.pem`-SHA256 `2151b611…` geprüft |
| open-tsa.eu / tsr.open-tsa.eu | 04.04.2026 | freier RFC-3161-Dienst, Nürnberg, „offline prüfbar" | Alternative per `ISAAC_EVIDENCE_TSA_URL` |
| sigstore (docs) | – | Apache-2.0 | „countersign the signature, not the artifact" — hier: Anker über den Kettenkopf, Signatur separat |
| BenchCI · `docs/evidence-integrity.md` | – | – | `SIGNATURE.json` über exakte Manifest-Bytes + `key_id` + `PUBLIC_KEY.pem`; offline verifizierbar |
| toolkit-ml-provenance | – | – | Ed25519 über **canonical JSON (sorted keys, compact separators)**, PKCS#8 0600 — deckungsgleich mit dieser Umsetzung |
| agent-bom · `COMPLIANCE_SIGNING.md` | – | – | `key_id` = 16-Hex-Präfix des SHA-256(DER) — dieselbe Konvention |
| CASTÚO `e3bundle` | 21.08.2026 | MIT | Exit-Zustände `VERIFIED` / `TRUST_NOT_CHECKED` / `INTEGRITY_ONLY` — Vorbild für `--legacy` und den Pin-Hinweis |
| dillingerstaffing/trust | – | – | RFC 8785 JCS als Kanonik; hier bewusst einfacher (`sort_keys` reicht, keine Float-Werte) |
| dev.to · „nine free RFC 3161 endpoints" | 16.10.2026 | Artikel | keine der freien TSAs ist „qualified" — genau so steht es in der Grenze |

### Offen

| Prio | Punkt | Warum |
|---|---|---|
| P1 | Tests von `data/` isolieren (`ISAAC_DATA_DIR`) | sonst wächst die Alltagsdatenbank mit jedem Suite-Lauf (102 → 393 an einem Abend) |
| P1 | Trace je Lauf persistieren | der Kopf belegt Zeilen; die Ausführung selbst bleibt ungespeichert |
| P1 | Gate-Zustand „held\" / `record_*`-Verdrahtung | `tool_policy.py`, Owner-Freigabe, unverändert |
| P2 | Schlüssel-Backup + Rotation | `data/evidence_signing_key.pem` ist der einzige Ursprung der Herkunft; geht er verloren, sind alte Belege nicht mehr „von Isaac" |
| P2 | Zweiter Zeitanker (OpenTimestamps) | ein TSA-Ausfall würde sonst die Zeitfrage offen lassen |
| P2 | Erfolgspfad / Capability-Deklaration | ohne Provider-Schlüssel bleibt `erlaubt` bei 0 |

---

## Zyklus 12 — 2026-12-01 · „Eine Herkunft, die einen Verlust überlebt“

**Auftrag:** Der Beleg soll auch gegen Verlust und Austausch der Signatur-Identität
selbst geschützt sein — Schlüssel in zwei Ablagen, wiederherstellbar, und ein
Identitätswechsel muss laut scheitern, nicht still durchgehen.

### Befund vor dem Bau (am Bestand gemessen)

`evidence_signing.py` erzeugte den Schlüssel bei Bedarf und verließ sich darauf,
dass er bleibt. Es gab weder eine Kopie noch einen hinterlegten Erwartungswert:

| Zustand vorher | Konsequenz |
|---|---|
| genau eine Datei `data/evidence_signing_key.pem`, gitignored | ein `rm`, ein Laufwerksverlust, ein neuer Rechner → **neue Identität** |
| kein Backup-Manifest, keine Hashes | eine Kopie hätte niemand prüfen können |
| `--key-id` nur als Kommandozeilen-Argument | im Alltag ungepinnt; ein fremder Schlüssel ging durch |
| Meldung „Schlüssel X ist nicht der gepinnte Y“ **innerhalb** des `signatur`-Checks | ein Identitätswechsel war ein Nebensatz, kein eigener Befund |

Der Nachbarfall, der die Richtung bestätigt: `oracles/docs/key-management`
beschreibt einen Vorfall vom 27.08.2026 — ein Seed in `.env` veröffentlichte
dieselbe Instanz unter **neuer Identität**, beide Hubs mit altem Pin wiesen alles
ab und lieferten fünf Tage einen Katalog ohne Capability, „with nothing red
anywhere“. Genau dieser stille Zustand ist der Schaden.

### Was gebaut wurde

| Baustein | Inhalt |
|---|---|
| **`backup_key()`** | byte-gleiche Kopie an einen zweiten Ort, mit `key-backup.json`: `key_id`, SHA-256 und Größe je Datei, Zeitpunkt, Quelle |
| **`verify_backup()`** | liest zurück, prüft jede Datei gegen ihren Hash **und** beweist mit `openssl pkey -pubout`, dass der Public Key aus dem Private Key stammt |
| **`restore_key()`** | atomar (`os.replace`), `0600`, danach Gegenprobe: gleicher `key_id`, gleiche Bytes; optional `--erwartet` |
| **Pin** | `data/evidence_key_id.pin`, beim ersten Signieren gesetzt (TOFU), **nie** still überschrieben; `pin --key-id` ist die ausdrückliche Rotation |
| **Check `identitaet`** | eigener Befund in `verify_pair`: `erwartet … · gefunden …`; mit Pin und Abweichung rot, ohne Pin ausdrücklich „ungepinnt — Urheberschaft nicht belegt“ |
| **`verify_evidence.py`** | Pin aus `--key-id`, `--pin-file` oder `data/evidence_key_id.pin`, `--no-pin` zum bewussten Ignorieren; `!! IDENTITÄT ABWEICHEND` plus `ACHTUNG`-Block, Exit 1 |
| **CLI `evidence_signing.py`** | `status`, `backup [--to]`, `verify-backup`, `restore [--from] [--erwartet]`, `pin` — ohne Dashboard, ohne Server |
| **Belegblatt** | zwei Grenzen mehr: wo der Schlüssel liegt, wie man ihn wiederherstellt, was ein Verlust bedeutet; Verifikationszeile zeigt den Identitätsbefund |

Die Reihenfolge bleibt: signieren → ankeren → prüfen → schreiben. Der Pin wird
beim Signieren gesetzt, aber die Prüfung liest ihn nur.

### Beweis: echter Roundtrip

| Schritt | Ergebnis |
|---|---|
| Arbeitsschlüssel | `key_id 972f371d59edf0d4` · priv `sha256 7ceb7227b97a490d…` · pub `c9feedf624ec58e4…` |
| Backup | `~/.isaac/evidence-backup` (außerhalb des Repos) · 2 Dateien, Hashes ok |
| Verlust simuliert | `rm data/evidence_signing_key*.pem data/evidence_key_id.pin` → `status`: „Arbeitsschlüssel keiner“, Backup weiter gültig |
| Restore | `restore` → **derselbe `key_id`**, `cmp` byte-gleich für priv **und** pub, Modus `0600`, Pin neu gesetzt |
| Export nach Restore | `beleg-20261201-205926.md` (4015 B, `sha256 e14022272361…`) · Server `ok`, `identitaet {erwartet 972f…, gefunden 972f…}` · **10/10 Checks** |
| `verify_evidence.py` | **Exit 0**, Signatur gültig (gepinnt), Zeitanker `Dec 1 20:59:27 2026 GMT`, `identitaet` OK |

### Negativfälle (alle echt, alle Exit 1)

| Fall | Meldung |
|---|---|
| fremder Schlüssel `f4efb5016a140fd6`, Pin erwartet `972f…` | `!! IDENTITÄT ABWEICHEND erwartet 972f371d59edf0d4 · gefunden f4efb5016a140fd6` + `ACHTUNG … nicht von der gepinnten Identität` |
| `--key-id 0000000000000000` auf echtes Paar | `erwartet 0000000000000000 · gefunden 972f371d59edf0d4`, Checks `signatur, identitaet` |
| `--pin-file /tmp/falscher.pin` | dieselbe Meldung mit `0123456789abcdef` |
| Backup fehlt (`/tmp/leer`) | `FEHLER Kein Backup-Manifest: /tmp/leer/key-backup.json` |
| Backup ein Byte gekippt | `FEHLER Backup beschädigt: evidence_signing_key.pem hat nicht den Hash aus dem Manifest` (auch für `restore`) |
| `restore --erwartet 0000…` | `FEHLER Backup-Identität weicht ab: erwartet 0000000000000000 · gefunden 972f371d59edf0d4` |
| `--no-pin` auf echtes Paar | Exit 0, aber `Identität: ungepinnt — Unversehrtheit belegt, Urheberschaft nicht` |

### Optik und Prüfstand

Belegblatt 1440 px: 815 px breit, **0** überstehende Knoten. 390 px: Blatt 345 px,
`scrollWidth == clientWidth == 390`, **0** Ausreißer; die Herkunftszeile bleibt
sichtbar. Druck: `#000` auf `#fff`, `aside` `display: none`, Verifikationszeile
sichtbar. Elf Grenzen im Blatt, darunter die beiden neuen zum Schlüssel.

`node --check` OK (133 308 Zeichen), `sanity_check.py` OK, Server neu gestartet
(PID 14946), `/` und `/healthz` je 200. Volle Suite in Etappen (die 5-Minuten-Grenze
der Sandbox erzwingt Teilung): **467 Tests OK** — 314 + 53 + 44 + 9 + 16 + 31,
keine Fehlschläge. Neu: `TestKeyBackupAndIdentity` (6) und vier Identitätsfälle in
`TestEvidenceOrigin`.

### Grenzen dieses Zyklus (bewusst, nicht versteckt)

- **Zwei Ablagen, ein Dateisystem.** Das Backup liegt außerhalb des Repos, aber auf
derselben Maschine. Ein echter zweiter Ort (USB, NAS, Cloud) braucht `backup --to`
und eine Entscheidung des Besitzers; ein Plattenverlust trifft sonst beide.
- **Der Pin ist TOFU.** Wer zuerst signiert, setzt ihn. Das schützt gegen
späteren Austausch, nicht gegen einen von Anfang an falschen Schlüssel.
- **Kein Rotationsverfahren mit Endorsement.** `pin --key-id` setzt den Erwartungswert
um, aber der alte Schlüssel signiert den neuen nicht (opentine/warden tun das).
- **Preview-Tunnel:** der Export-POST ist dort kein localhost (403), die Zeile sagt
dann ehrlich `Identität ungeprüft`; belegt ist der Identitätsbefund über die
Serverantwort.

### Nachbarn (datiert, Lizenz)

| Projekt | Datum | Lizenz | Lehre |
|---|---|---|---|
| [trustdex](https://github.com/grigent/trustdex) `RUNTIME_EVIDENCE.md` | 2026 | – | Pin **außerhalb** des Kanals; `producer-key-changed` ist ein Review-Event; Keysets für Rotation/Revocation |
| [Lians-ai](https://github.com/Lians-ai/Lians) `evidence-signing-key-custody.md` | 2026 | – | neuer Schlüssel `preactive` eintragen, verteilen, erst dann signieren; alte Public Keys mindestens bis zur Aufbewahrungsfrist behalten |
| [warden](https://github.com/ethosagent/warden) `admin-audit-key.md` | 2026 | – | Key-Wechsel als **neues Segment**, das den alten Kopf verlinkt und den alten `key_id` nennt; Prüfung ohne Schlüsseldatei |
| [sparc](https://github.com/ruvnet/sparc) `EVIDENCE_ATTESTATION.md` | 2026 | – | alte Public Keys behalten, sonst werden archivierte Läufe unlesbar; Signatur ≠ Beweis, dass ein Test lief |
| [opentine](https://opentine.com/docs/keys) (tine 0.41) | 2026 | – | `key rotate`: alter Schlüssel **endorsed** den neuen (`tine-key-rotation/1`), `not_after`/`not_before` |
| [fluxdyne-verify](https://github.com/Fluxdyne/fluxdyne-verify) | 09.06.2026 | – | `key_id` = SHA-256-Fingerprint; Lifecycle-Registry; „live“ akzeptiert nur den aktiven Schlüssel, retired nur historisch |
| [oracles](https://github.com/alexar76/oracles) `key-management` | 2026 | – | der ATLAS-Vorfall (27.08.2026): stille Neu-Identität, fünf Tage Ablehnung, „nothing red anywhere“ |
| [bide](https://github.com/bide-ai/bide) `key-custody.md` | 2026 | – | Public Key so lange behalten, wie Köpfe darunter verifizieren müssen |

Isaacs Eigenheit bleibt: der Prüfer nennt die Identität als **eigenen Check** und
ohne Pin ausdrücklich die Lücke — die Nachbarn haben Registry oder Keyset, aber
keine so kurze, offline laufende Kette aus Blatt → Manifest → Pin.

### Offen

| Prio | Punkt | Warum |
|---|---|---|
| P1 | Tests von `data/` isolieren (`ISAAC_DATA_DIR`) | unverändert P1; jede Suite schreibt Smoke-Zeilen |
| P1 | Backup auf ein **zweites Medium** | `backup --to` existiert, die Ortswahl ist eine Besitzerentscheidung |
| P2 | Rotation mit Endorsement + Keyset | `pin --key-id` allein lässt alte Belege ohne Übergang |
| P2 | Trace je Lauf, Gate-Zustand „held“, `record_*` | unverändert kernel-/owner-blockiert |
| P3 | Zweiter Zeitanker (OpenTimestamps) | ein TSA-Ausfall ließe die Zeitfrage offen |

---

## Zyklus 13 — 2026-12-01 · „Die Herkunft bekommt ein Gesicht“

**Auftrag:** Die Herkunft des Belegs als eigenen, sichtbaren Bereich im Dashboard
zeigen — erwarteter/gefundener `key_id`, Pin- und Backup-Zustand, und ein
unübersehbarer Warnzustand statt stiller Normalanzeige. Eine Wahrheit: dieselbe
Prüfung wie `verify_evidence.py`.

### Befund vor dem Bau

Zyklus 12 hatte Signatur, Pin und Backup — sichtbar war davon **eine Textzeile**
unter dem Blattkopf, und die zeigte nur den `key_id` der Signatur. Der Pin-Zustand
war im Browser gar nicht bekannt, der Backup-Zustand nirgends. Wer das Dashboard
öffnete, sah „Herkunft: Signatur Ed25519 972f…“ und musste glauben, dass Pin und
Backup stimmen. Genau die Lücke, die `policygate-ai/evidence-verifier` in seiner
Ausgabe benennt: `KEY NOT PINNED: verified against the key inside this pack`.

### Was gebaut wurde

| Baustein | Inhalt |
|---|---|
| **`herkunft_report()`** (`monitor_evidence.py`) | ruft `verify_pair()` auf dem jüngsten Blatt/Manifest und `verify_backup()`; liefert `zustand` (`ok`/`unpin`/`warn`/`leer`), `identitaet {erwartet, gefunden, gepinnt, wechsel}`, `pin`, `backup {ok, pfad, dateien, key_id, fehler}`, `beleg`, `pruefungen {ok, gesamt, fehlend}` |
| **`GET /api/evidence/herkunft`** | Kategorie D, rein lesend; gibt genau diesen Bericht aus, ohne zweite Zählung |
| **Panel `#evidence-herkunft`** | eigener Abschnitt „Herkunft & Signatur“ im Belegblatt: Zustands-Badge, ein Satz Klartext, sieben Zeilen (`Wirksam`, `Erwartet`, `Gefunden`, `Signatur`, `Zeitanker`, `Beleg`, `Backup`), Pfad- und Quellenzeile |
| **Warnzustand** | `role="alert"`, Badge `badge-rose`, roter Rahmen `rgba(255,51,102,0.55)`, Satz in `#ff3366`: „nicht weiterreichen, bevor der Wechsel erklärt ist“ |
| **Unpin-Zustand** | Badge `badge-amber` mit „Unversehrt · ungepinnt“ und dem Satz „Unversehrtheit ist belegt, Urheberschaft nicht“ |
| **Ladepfad** | `loadHerkunft()` beim Rendern des Blatts und nach jedem Export; 15 s Cache, damit kein Poll-Loop entsteht; im Node-Harness ohne `fetch` bleibt der ehrliche Leerzustand |

### Echte Läufe

| Lauf | Was real passierte | Ergebnis im Dashboard |
|---|---|---|
| Normal | Export `beleg-20261201-211218.md` über `POST /api/evidence/export`, Pin `972f…` | `data-zustand="ok"`, Badge „Identität gepinnt und bestätigt“, `ERWARTET 972f371d59edf0d4 · Pin gesetzt`, `GEFUNDEN 972f371d59edf0d4`, `BACKUP gültig · 2 Dateien · key_id 972f…`, `BELEG … · 9/9 Prüfungen` |
| Falscher Pin, echter Export | `pin --key-id 0123456789abcdef`, dann derselbe Export (`beleg-20261201-211145.md`) | Server: `close.stimmig false`, fehlende Checks `signatur, identitaet`; Dashboard: `role="alert"`, `IDENTITÄT WEICHT AB`, `ERWARTET 0123456789abcdef · Pin gesetzt`, `GEFUNDEN 972f371d59edf0d4`, `SIGNATUR nicht bestätigt`, `7/9` |
| Fremder Schlüssel | Pin zurück auf `972f…`, fremdsigniertes Manifest (`f4efb5016a140fd6`) als jüngstes Paar | `ERWARTET 972f371d59edf0d4 · Pin gesetzt`, `GEFUNDEN f4efb5016a140fd6`, `warn` |
| Zurück zum Normalzustand | neuen Export geschrieben | `zustand ok`, CLI `verify_evidence.py` **Exit 0**, 9/9 Checks, `identitaet` OK |

Die Werte im Panel sind die Serverantwort; `verify_evidence.py` prüft dasselbe Paar mit
`verify_pair()` und zeigt dieselben Zahlen (`9/9`), weil beide dieselbe Funktion rufen.

### Optik (gemessen)

| Größe | 1440 px | 390 px |
|---|---|---|
| Blattbreite | 815 px | 345 px |
| Panelbreite | 815 px | 323 px |
| `scrollWidth` / `clientWidth` | 1440 / 1440 | 390 / 390 |
| überstehende Knoten im Blatt | **0** | **0** |
| Zeilenraster | 118 px + Rest | einspaltig gestapelt |

Druck: `body` `#fff`/`#000`, Panel `background: rgba(0,0,0,0)` (transparent), Rahmen
`rgb(153,153,153)`, alle Texte inkl. `h4` `rgb(0,0,0)`, `aside` `display: none`. Der
Warnzustand druckt mit denselben `!important`-Regeln (`.sheet *`), also ebenfalls
schwarz auf weiß — nur der Rahmen bleibt grau, nicht rose.

Screenshots: `artifacts/zyklus13-herkunft-1440.png`,
`zyklus13-herkunft-warnung-1440.png`, `zyklus13-herkunft-fremdschluessel-1440.png`
(aufgenommen, **nicht** visuell nachgesehen — die Aussagen oben stammen aus DOM- und
`getComputedStyle`-Messungen).

### Prüfstand

Server neu gestartet (PID 17980), `/` und `/healthz` je 200,
`GET /api/evidence/herkunft` liefert den Bericht. `node --check` OK (137 320 Zeichen),
`sanity_check.py` OK, Suite in zwei Blöcken **472 Tests OK** (363 + 109), keine
Fehlschläge. Neu: `TestHerkunftReport` (5) und drei Harness-Assertions für den Block.

### Grenzen — unverändert, im Panel sichtbar statt geglättet

- **Ein Dateisystem:** das Backup liegt außerhalb des Repos, aber auf derselben
  Maschine. Das Panel zeigt den Pfad; ein echter zweiter Ort bleibt `backup --to`.
- **TOFU-Pin:** der Pin wurde beim ersten Signieren gesetzt. Das Panel sagt
  „Pin gesetzt“, nicht „Pin verifiziert“.
- **Kein Endorsement/Keyset:** ein Wechsel ist laut, aber nicht überbrückt — genau
  das, was `marina` als „later phases“ bezeichnet.

In diesem Zyklus wurde **keine** dieser Grenzen geschlossen; geschlossen wurde die
vorherige Sichtbarkeitslücke.

### Recherche (tatsächlich geöffnet, Auszüge)

| Quelle | Datum | Was dort steht |
|---|---|---|
| [botzrDev/aegis · ADR 0004](https://github.com/botzrDev/aegis/blob/main/docs/adr/0004-embedded-key-with-labelled-trust.md) | accepted 2026-08-10 | zwei Erfolgszustände: `Verified (pinned to <fp>)` und `Verified (unpinned)` — letzteres „internal consistency only, explicitly not a claim about provenance“; fremder `key_id` → **Tampered**. Deckungsgleich mit `ok`/`unpin`/`warn` |
| [policygate-ai/evidence-verifier](https://github.com/policygate-ai/evidence-verifier) | 22.11.2026 | `KEY NOT PINNED: verified against the key inside this pack (kid …)`, `--expect-kid`; warnt, dass der Kid im selben Repo wie der Pack steht |
| [vesmot74-code/evident-ledger · SIGNING_KEY_OPERATIONS](https://github.com/vesmot74-code/evident-ledger/blob/main/docs/SIGNING_KEY_OPERATIONS.md) | Restore-Drill 23.07.2026 | dokumentierter Drill: `sha256 active == backup PASS`, „no new-key WARNING“; Schlüsselverlust = „Severity Critical“, neue Identität, alte Proofs ungültig |
| [Stellar-Agent-Guard dashboard · PR #564](https://github.com/Stellar-Agent-Guard/stellar-agent-guard-dashboard/pull/564) | 19.11.2026 | Provenienz **vor** der Aktion im UI: „Provenance is part of the verified identity“; ein abgeschnittener Hash genügt nicht, die Quelle muss benannt sein |
| [Microsoft waza · Execution provenance](https://microsoft.github.io/waza/guides/execution-provenance/) | – | Lab-UI: vertrauenswürdigen Public Key einfügen, dann „verification state, signer, statement … and failure reasons“ |
| [PyPI Security-Tab + depsignal](https://dev.to/techdevfun/pypi-added-a-security-tab-to-every-package-i-built-a-one-command-ci-gate-that-reads-it-50bd) | 15.11.2026 (PyPI 06.11.2026) | vier Provenienz-Warnungen `Incomplete · Inconsistent · Change · Loss` — Zustände, nicht nur ein grüner Haken |
| [h2oai marina · learned bundles](https://h2oai.github.io/marina/docs/guides/learned-bundles/) | – | eingebetteter Public Key „is never trusted on its own“; Rotation mit Endorsement ausdrücklich „later phases“ |

Unsicher: Lizenzen und genaue Versionen standen in den Auszügen nicht; die Datumsangaben
sind die der jeweiligen Seite (Commit-/PR-Datum), nicht unabhängig geprüft. Nicht geöffnet:
die vollständigen Repositories, nur die genannten Dateien/Auszüge.

### Offen

| Prio | Punkt | Warum |
|---|---|---|
| P1 | Tests von `data/` isolieren (`ISAAC_DATA_DIR`) | unverändert; jede Suite schreibt Smoke-Zeilen |
| P1 | Backup auf ein zweites Medium | `backup --to` vorhanden, Ortswahl ist Besitzerentscheidung |
| P2 | Rotation mit Endorsement + Keyset | Wechsel bleibt sonst ein Bruch statt eines Übergangs (marina, opentine) |
| P2 | Herkunft je Lauf, nicht nur je Blatt | das Panel prüft das jüngste Paar; ein alter Beleg braucht einen eigenen Aufruf |
| P3 | Zustand im Cockpit spiegeln | der Warnzustand ist nur auf Ansicht 11 sichtbar |
| P3 | Zweiter Zeitanker (OpenTimestamps) | TSA-Ausfall ließe die Zeitfrage offen |

---

## Zyklus 14 — 2026-12-01 · „Eine Herkunft mit Gedächtnis“

**Auftrag:** Herkunft nicht nur für das jüngste Blatt, sondern als knappe Historie der
letzten Belege — je Eintrag Zustand, `key_id` erwartet/gefunden, Zeitpunkt — und
derselbe Warnzustand im Cockpit. Eine Wahrheit: `verify_pair`.

### Befund vor dem Bau

Zyklus 13 prüfte genau **ein** Paar (das jüngste). Wer wissen wollte, ob der Beleg von
vorgestern noch zur gepinnten Identität passt, musste den Prüfer von Hand aufrufen. Und
der Warnzustand war nur auf Ansicht 11 sichtbar — im Cockpit, wo man täglich hinsieht,
stand nichts. Der Nachbarvergleich zeigt, dass beide Lücken typisch sind: `qwed-dashboard`
merkt sich im Browser, welche Signaturschlüssel er je gesehen hat, und meldet einen
verschwundenen Schlüssel so lange, bis man ihn wegklickt; `KiCI` speichert je Attestation
ein Urteil (`verified` / `failed` / `unverifiable` / `pending`) und zeigt „a real badge per
row“.

### Was gebaut wurde

| Baustein | Inhalt |
|---|---|
| **`herkunft_history(limit=5)`** | iteriert die jüngsten Blatt/Manifest-Paare (neueste zuerst) und ruft für jedes `herkunft_report()` — also `verify_pair()`. Keine zweite Prüfung, keine zweite Zählung. |
| **Zeitachse** | `zeit` kommt aus dem Dateinamen `beleg-YYYYMMDD-HHMMSS` (Schreibzeit des Servers), nicht aus der Browserzeit; die Browserzeit bleibt als `zeit_browser` erhalten |
| **`herkunft_report(mit_historie=5)`** | hängt die Historie an dieselbe Antwort; das Backup wird **einmal** geprüft und an alle Einträge weitergereicht |
| **`GET /api/evidence/herkunft?limit=5`** | liefert Bericht + Historie (1–20 Einträge), weiterhin rein lesend |
| **`#evidence-historie`** | im Herkunfts-Panel: Kopfzeile `BELEG-HISTORIE 5/5 · NEUESTE ZUERST`, je Eintrag eine Zeile mit Badge (`ok`/`unpin`/`warn`), Dateiname, Zeit und `erwartet … · gefunden … · 7/9`; Warnzeilen mit `role="alert"` und roter linker Kante — nicht wegklickbar |
| **Cockpit** | `#cockpit-herkunft` mit demselben Zustand: bei `warn` ein `notice notice-rose` mit `role="alert"`, beiden `key_id` und der Zahl betroffener Einträge; sonst eine ruhige Zeile („gepinnt bestätigt · 972f…“ bzw. „ungepinnt …“) |
| **Laden** | `loadHerkunft()` läuft jetzt für Cockpit **und** Belegblatt, 15 s Cache |

### Echte Läufe

| Lauf | Ergebnis |
|---|---|
| Normal | zwei Exporte (`212039`, `212041`) → Historie `ok, ok, ok, ok, ok`, `zeit` aus den Dateinamen |
| Falscher Pin, echter Export (`212047`) | dieser Eintrag `warn` (`erwartet 0123456789abcdef · gefunden 972f…`), Server `close.stimmig false`, fehlend `signatur, identitaet`; weil der Pin für **alle** Einträge gilt, kippten alle fünf auf `warn` — das ist die korrekte Aussage, nicht ein Fehler |
| Fremder Schlüssel (`212100`, signiert mit `becc423f0a7863e5`) | genau **ein** Eintrag `warn`, vier `ok`; Gesamtzustand `warn`; Cockpit: `notice notice-rose`, `role="alert"`, „erwartet 972f371d59edf0d4 · gefunden becc423f0a7863e5 · 1 Eintrag/Einträge der Historie betroffen“ |
| Zurück zum Normalzustand (`212132`) | Historie 5× `ok`, Cockpit `notice` ohne Rose, „gepinnt bestätigt · 972f371d59edf0d4“; `verify_evidence.py` **Exit 0** |

DOM-Auszug (1440 px, gemischt):

```
BELEG-HISTORIE 5/5 · NEUESTE ZUERST
warn  beleg-20261201-212100.md  2026-12-01 21:21:00  erwartet 972f371d59edf0d4 · gefunden becc423f0a7863e5 · 7/9
ok    beleg-20261201-212047.md  2026-12-01 21:20:47  erwartet 972f371d59edf0d4 · gefunden 972f371d59edf0d4 · 9/9
ok    beleg-20261201-212041.md  2026-12-01 21:20:41  …
```

### Optik (gemessen)

| Größe | 1440 px | 390 px |
|---|---|---|
| Blatt | 815 px | 345 px |
| Historie | 815 px | 323 px |
| `scrollWidth` / `clientWidth` | 1440 / 1440 | 390 / 390 |
| überstehende Knoten | **0** | **0** |
| Warnzeilen mit `role=alert` | 1 | 1 |

Druck (Warnzustand): `body` `#fff` / `#000`, Warnzeile `background: rgba(0,0,0,0)`,
linke Kante `rgb(153,153,153)`, Dateiname und Schlüsselzeile `rgb(0,0,0)`, Panel
`rgba(0,0,0,0)`, `aside` `display: none`. Die rote Kante wird also bewusst zu Grau —
auf Papier zählt der Text, nicht die Farbe.

Screenshots: `artifacts/zyklus14-historie-1440.png` (ganze Seite),
`zyklus14-historie-390.png`, `zyklus14-cockpit-warnung-1440.png`,
`zyklus14-cockpit-normal-1440.png` — aufgenommen, **nicht** visuell nachgesehen; die
Aussagen stammen aus DOM- und `getComputedStyle`-Messungen.

### Prüfstand

Server neu gestartet (PID 20378), `/` und `/healthz` je 200,
`/api/evidence/herkunft` liefert Bericht + Historie. `node --check` OK (140 714 Zeichen),
`sanity_check.py` OK, Suite **477 Tests OK** (368 + 109), keine Fehlschläge. Neu:
`TestHerkunftHistory` (5) — darunter der Beweis, dass ein fremder Eintrag im Dashboard
denselben `erwartet`/`gefunden`-Wert trägt wie `verify_evidence.py`.

### Grenzen — keine davon geschlossen

- **Ein Dateisystem** — Backup außerhalb des Repos, aber auf derselben Maschine.
- **TOFU-Pin** — der Pin gilt global; ein falscher Pin warnt deshalb *alle* Einträge,
auch die korrekt signierten. Das ist ehrlich, aber keine Rotation.
- **Kein Endorsement/Keyset** — die Historie macht einen Wechsel sichtbar, aber
überbrückt ihn nicht. `laravel-chronicle` zeigt, wie das aussieht: ein Keyring, in dem
alle Schlüssel (auch pensionierte) prüfen und jedes Artefakt `alg` + `key_id` trägt.

### Recherche (tatsächlich geöffnete Auszüge)

| Quelle | Datum | Was dort steht |
|---|---|---|
| [QWED-AI/qwed-dashboard](https://github.masuit.org/QWED-AI/qwed-dashboard) | WIP (kein Datum im Auszug) | Browser merkt sich, **wann er welchen Signaturschlüssel zuerst sah**; ein verschwundener Schlüssel wird gemeldet, „until you dismiss it“ — Rotation oder Neustart ohne Key-Datei |
| [KiCI · Build provenance](https://docs.kici.dev/architecture/security/provenance) | – | Urteil je Attestation beim Ingest: `verified` / `failed` / `unverifiable` / `pending`; „a real badge per row“; `unverifiable` heißt „we could not check“, nicht Fälschung |
| [laravel-chronicle/core](https://github.com/laravel-chronicle/core) | – | Keyring: ein aktiver Schlüssel signiert, **alle** prüfen; jedes Artefakt trägt `alg` + `key_id`; Rotation invalidiert alte Checkpoints nicht |
| [mrpkk/attest](https://github.com/mrpkk/attest) | 04.10.2026 | Urteile `ok` / `tampered` / `unsigned` / `wrong_key` / `expired`; der Schlüssel liegt **absichtlich nicht** im Report |
| [PasskeyBridge · Supply-Chain-Provenienz](https://docs.passkeybridge.io/guides/supply-chain-provenance) | – | Liste der 50 neuesten Attestierungen, je Zeile Badge + Log-Index + relative Zeit; Aufklappen zeigt `verification_errors` |
| [Weaverlab vm-dashboard · audit-log](https://github.com/Weaverlab-xyz/vm-dashboard-community/blob/main/docs/admin/audit-log.md) | – | Einträge neueste zuerst; „Verify chain“ sagt das Ergebnis **in beide Richtungen** an, ein intakter Stand wird ausgesprochen, nicht angenommen |
| [Clear-Capabilities · artifact-provenance](https://github.com/Clear-Capabilities/agentic-security/blob/main/docs/guides/artifact-provenance.md) | – | `state ∈ verified, invalid, missing, unavailable`; das Attest sagt selbst, was es nicht beweist |

Unsicher: Lizenzen und Versionen standen in diesen Auszügen nicht (außer `attest`:
Apache-2.0, dort genannt); Datumsangaben sind die der Seiten, nicht unabhängig geprüft.
Geöffnet wurden nur diese Seiten/Auszüge, nicht die vollständigen Repositories.

### Offen

| Prio | Punkt | Warum |
|---|---|---|
| P1 | Tests von `data/` isolieren (`ISAAC_DATA_DIR`) | unverändert; jede Suite schreibt Smoke-Zeilen |
| P1 | Backup auf ein zweites Medium | `backup --to` vorhanden, Ortswahl ist Besitzerentscheidung |
| P2 | Keyset/Rotation mit Endorsement | `laravel-chronicle` und `opentine` zeigen den Weg; heute warnt ein Wechsel nur |
| P2 | Historie exportieren | die Datei enthält die Historie noch nicht, nur das Manifest |
| P3 | Eintrag anklickbar → Detail | heute zeigt die Zeile nur `7/9`; die fehlenden Checks stehen nur im Panel |
| P3 | Zweiter Zeitanker (OpenTimestamps) | TSA-Ausfall ließe die Zeitfrage offen |

---

## Zyklus 15 — 2026-12-01 · „Die Herkunft reist mit“

**Auftrag:** Der exportierte Beleg soll seine Herkunft selbst tragen — nicht nur das
Dashboard. Wer die Datei weitergibt, sieht sonst keine Historie.

### Befund

Die Historie aus Zyklus 14 lebte im Browser: `herkunft_history()` wurde gerendert, aber
nie geschrieben. Die Datei enthielt Beleg und Manifest, das Manifest eine Kurzfassung
*einer* Signatur — nicht die Reihe der letzten fünf Paare. Nachbarn lösen das anders:
`openartifact` wickelt einen SBOM-Download mit `?attest=true` in eine signierte DSSE-Hülle
(„the document itself is the predicate“), `in-toto` hängt Provenienz-Statements an eine
`.intoto.jsonl` neben dem Artefakt.

### Was gebaut wurde

| Baustein | Inhalt |
|---|---|
| **`herkunft_markdown(report)`** | gibt `herkunft_report()` als ruhigen Abschnitt wieder — keine Prüfung, keine Zählung, reine Wiedergabe |
| **`write_evidence()`** | hängt den Abschnitt an die Markdown-Datei, **bevor** Prüfsumme, Signatur und Anker entstehen; ein bereits vorhandener Abschnitt wird nicht verdoppelt |
| **Neue Signatur** | weil der Text sich ändert, wird `md_sha256` neu gesetzt und die alte Signatur verworfen und neu gesetzt (der Anker hängt nur am Kettenkopf und bleibt gültig) |
| **`beleg-*.json`** | trägt `herkunft` mit denselben Feldnamen wie die Server-Antwort: `historie.limit`, `historie.anzahl`, `historie.zustand`, `historie.eintraege[].{md,zustand,erwartet,gefunden,zeit,gepinnt}` |
| **Antwort** | `markdown` enthält die **geschriebene** Fassung; das Dashboard lädt genau diese herunter und prüft lokal auf ihr |

### Echter Lauf — Normal (Datei `beleg-20261201-212959.md`, 4 935 B)

```
## Herkunft der Belege

Geprüft mit `verify_pair()` — derselbe Pfad wie `verify_evidence.py`. Neueste zuerst, 5 von 5.

- `beleg-20261201-212132.md` · ok · erwartet 972f371d59edf0d4 · gefunden 972f371d59edf0d4 · 2026-12-01 21:21:32
- `beleg-20261201-212047.md` · ok · erwartet 972f371d59edf0d4 · gefunden 972f371d59edf0d4 · 2026-12-01 21:20:47
- `beleg-20261201-212041.md` · ok · erwartet 972f371d59edf0d4 · gefunden 972f371d59edf0d4 · 2026-12-01 21:20:41
- `beleg-20261201-212039.md` · ok · erwartet 972f371d59edf0d4 · gefunden 972f371d59edf0d4 · 2026-12-01 21:20:39
- `beleg-20261201-211218.md` · ok · erwartet 972f371d59edf0d4 · gefunden 972f371d59edf0d4 · 2026-12-01 21:12:18

Grenzen: ein Dateisystem (das Backup liegt außerhalb des Repos, aber auf derselben Maschine), TOFU-Pin (gilt global für alle Belege), kein Endorsement/Keyset. Keine dieser Grenzen ist in diesem Beleg geschlossen.
```

Signatur `Ed25519 · 972f371d59edf0d4`, Anker `ok`, `close.stimmig true`,
`verify_evidence.py` **Exit 0**.

### Echter Lauf — Fremdschlüssel (`beleg-20261201-213010.md`)

Ein zweites Paar (`beleg-20261201-213100`) wurde mit einem **anderen** Schlüssel
(`2509b57380482020`) signiert und echt exportiert. Der Abschnitt der neuen Datei:

```
- `beleg-20261201-213100.md` · warn · erwartet 972f371d59edf0d4 · gefunden 2509b57380482020 · 2026-12-01 21:31:00
- `beleg-20261201-212959.md` · ok · erwartet 972f371d59edf0d4 · gefunden 972f371d59edf0d4 · 2026-12-01 21:29:59

**Warnung:** 1 von 5 Belegen stammt von einem anderen Schlüssel als dem erwarteten. Das Blatt ist unversehrt, aber nicht von der gepinnten Identität — nicht weiterreichen, bevor der Wechsel erklärt ist.
```

Der Prüfer auf dem fremden Paar: `verify_evidence.py` **Exit 1**,
`[FEHL] signatur: Signatur-Identität weicht ab: erwartet 972f371d59edf0d4 · gefunden 2509b57380482020`.
Danach Datei entfernt, erneut exportiert (`beleg-20261201-213022.md`): 5× `ok`, CLI **Exit 0**.

### Optik (gemessen)

Die App rendert keine `.md`-Ansicht; gemessen wurde (a) der Abschnitt in der Typografie des
Blattes (temporär in `#evidence-sheet` eingesetzt, danach entfernt) und (b) das Blatt selbst.

| Größe | 1440 px | 390 px |
|---|---|---|
| Blattbreite | 815 px | 345 px |
| Messfläche des Abschnitts | 773 px | 323 px |
| Grenzen-Absatz (212 Zeichen) | 36 px hoch = 2 Zeilen | 70 px = 4 Zeilen |
| Belegzeile (109 Zeichen) | 19 px = 1 Zeile | 54 px = 3 Zeilen |
| `scrollWidth / clientWidth` der Fläche | 773 / 773 | 323 / 323 |
| überstehende Knoten | **0** | **0** |
| Seite `scrollWidth / clientWidth` | 1440 / 1440 | 390 / 390 |

Schrift 11,2 px (1440) bzw. 10,88 px (390) `Space Grotesk`. Druck: `body` `rgb(255,255,255)` /
`rgb(0,0,0)`, Blatt 1420 px. Der Abschnitt hat 8 Zeilen, 919 B, längste Zeile 212 Zeichen —
reiner Fließtext und eine Liste, keine Tabelle, also umbruchfest.

### Prüfstand

Server neu gestartet (PID 23851), `/` und `/healthz` je **200**. `node --check` OK
(187 033 Zeichen), `sanity_check.py` OK, Suite **480 Tests OK** (371 + 109), keine Fehlschläge.
Neu: `TestExportCarriesOrigin` (3) — Abschnitt im Markdown, gleiche Feldnamen im JSON,
Warnung bei fremdem Schlüssel. Zwei alte Zusicherungen wurden bewusst nachgezogen: die
Datei ist nicht mehr byte-gleich dem Browser-Text (der Server ergänzt den Abschnitt), und
die Signatur wird deshalb neu gesetzt.

### Grenzen — keine geschlossen

- **Ein Dateisystem** — Backup außerhalb des Repos, aber auf derselben Maschine; der Abschnitt sagt das jetzt in der Datei selbst.
- **TOFU-Pin global** — ein falscher Pin warnt alle Einträge; keine Rotation.
- **Kein Endorsement/Keyset** — der Export zeigt den Wechsel, überbrückt ihn nicht.

### Recherche (tatsächlich geöffnete Auszüge)

| Quelle | Datum | Was dort steht |
|---|---|---|
| [openartifact · sbom.md](https://github.com/openartifact/openartifact/blob/main/docs/security/sbom.md) | – | `?attest=true` wickelt den SBOM-Download in ein signiertes DSSE/in-toto-Statement — „the document itself is the predicate“ |
| [in-toto · bundle spec](https://github.com/in-toto/attestation/blob/main/spec/v1/bundle.md) | – | Provenienz- und SBOM-Statements werden an eine `.intoto.jsonl` **neben** dem Artefakt angehängt |
| [Docker · SBOM attestations](https://docs.docker.com/build/metadata/attestations/sbom) | 08.10.2026 | BuildKit erzeugt SPDX-SBOMs als in-toto-Statement (`spdx.dev/Document`) am Image-Digest |
| [Infrahub · SBOM](https://docs.infrahub.app/development-resources/sbom) | – | SPDX und CycloneDX, per `cosign` keyless als Attestierung signiert; `cosign verify-attestation` prüft und liefert den SBOM in einem Schritt |
| [Safeguard · CDXA vs in-toto/SLSA](https://safeguard.sh/resources/blog/cyclonedx-attestations-cdxa-vs-in-toto-slsa-provenance-and-sigstore-bundles) | 23.10.2026 | Trennt die Schichten: CDXA = Aussagen gegen einen Standard, in-toto = Bindung an den Digest, Sigstore = wer signiert hat |
| [CycloneDX · Overview](https://cyclonedx.org/specification/overview) | Release 21.10.2025, publiziert 10.12.2025 | 1.7, ECMA-424; Komponenten tragen „complete pedigree and provenance“ |

Unsicher: Lizenzen standen in keinem dieser Auszüge; Docker und Infrahub sind Herstellerdokus,
ihre Aussagen sind nicht unabhängig geprüft. Geöffnet wurden nur diese Seiten.

### Offen

| Prio | Punkt | Warum |
|---|---|---|
| P1 | Tests von `data/` isolieren (`ISAAC_DATA_DIR`) | unverändert |
| P1 | Backup auf ein zweites Medium | `backup --to` vorhanden, Ortswahl ist Besitzerentscheidung |
| P2 | Keyset/Rotation mit Endorsement | Export zeigt den Wechsel, überbrückt ihn nicht |
| P2 | Herkunft auch im Manifest als vollständige Reihe | heute steht sie im Markdown und in `beleg-*.json`, das Manifest trägt nur die Kurzfassung |
| P3 | Eintrag anklickbar → fehlende Checks | im Dashboard weiterhin nur `7/9` |
| P3 | Zweiter Zeitanker (OpenTimestamps) | TSA-Ausfall ließe die Zeitfrage offen |

---

## Zyklus 16 · 03.12.2026

Leitthema: **Die Herkunft ist Server-Aussage — und sie steht im Manifest.** Zyklus 15 hängte den
Abschnitt an, aber nur wenn er noch nicht im Text stand; ein Client konnte ihn damit *ersetzen*.
Und im Manifest stand nur die Kurzfassung einer Signatur, nicht die Reihe.

### Der Defekt

`write_evidence()` fragte `if HERKUNFT_ABSCHNITT not in markdown`. Wer die Datei exportierte und
den Abschnitt schon mitschickte, bekam ihn **nicht** ergänzt — der Client-Text galt. Das ist genau
die Umkehrung der Zusage „der Abschnitt stammt vom Server": nicht Dopplung wurde verhindert,
sondern Ersetzung erlaubt.

### Umgesetzt

| Baustein | Inhalt |
|---|---|
| `_herkunft_abschnitt_entfernen()` | schneidet jeden mitgeschickten Abschnitt gleichen Namens (jede ATX-Stufe, Groß-/Kleinschreibung egal) bis zur nächsten Überschrift gleicher oder höherer Stufe heraus — vor dem Anhängen |
| `write_evidence()` | hängt den Server-Abschnitt **immer** an; die Prüfsumme, die Signatur und der Anker folgen der geschriebenen Fassung |
| Antwort + Nutzlast | `herkunft_abschnitt: {quelle: "server", client_teile_ersetzt: n}`, im Blatt als Satz: „n mitgeschickte(r) Abschnitt gleichen Namens wurde(n) ersetzt" |
| `herkunft_reihe()` | die volle Reihe (`limit`, `anzahl`, `zustand`, `eintraege[]` mit `md/manifest/zeit/zustand/erwartet/gefunden/gepinnt/pruefungen`) liegt als `herkunft_reihe` **in der signierten Manifestform** |
| `herkunft_markdown()` | nennt je Eintrag jetzt `ok/gesamt (fehlt: …)` statt nur den Zustand |
| Dashboard | je Historienzeile ein `<details>`: `7/9 · 2 fehlt` → `signatur · zeitanker` (P3 aus Zyklus 15) |
| Tests | `TestExportCarriesOrigin` +3 (Ersetzen, Zitat im Codeblock, signierte Reihe inkl. Manipulationsprobe), `TestHerkunftChecks` +1 (Render der echten Funktion im Node-Harness) |

Ein Zitat im Codeblock bleibt stehen: dort steht der Text nicht als Überschrift, und der
Server-Abschnitt kommt trotzdem. Entfernt wird nur, was den Abschnitt *als Abschnitt* beansprucht.

### Echte Läufe (Server PID 6032, `/` und `/healthz` je 200)

| Lauf | Ergebnis |
|---|---|
| Export mit unterschobenem Abschnitt (`beleg-20261203-031724.md`, 5 132 B) | `client_teile_ersetzt: 2` (eigener Beleg + Unterschiebung), **eine** Überschrift, `0000000000000000` nicht in der Datei, Satz „2 mitgeschickte(r) … ersetzt" im Blatt, `verification.ok true`, `close.stimmig true` |
| Normaler Export aus dem Blattentext (`beleg-20261203-031734.md`, 4 970 B) | `client_teile_ersetzt: 0`, eine Überschrift, Reihe `anzahl 5`, `zustand ok`, `signatur Ed25519 · 972f371d59edf0d4` |

Manifest des Normal-Exports: `herkunft_reihe` mit 5 Einträgen, erster Eintrag
`beleg-20261203-031724.md · ok · 9/9 · 2026-12-03 03:17:24` — der eigene Beleg ist der nächste,
weil die Reihe vor dem Signieren feststeht.

Beide Richtungen des Prüfers, echt gemessen:

| Fall | Exit |
|---|---|
| unverändertes Paar (`verify_evidence.py`) | **0** — `signatur`, `zeitanker`, `identitaet` je OK |
| `herkunft_reihe.eintraege[0].gefunden` verändert | **1** — `[FEHL] signatur: Signatur ungültig`, `ERGEBNIS Abweichung: signatur` |

Die Reihe liegt damit **in** der signierten Form: sie lässt sich nicht unbemerkt kürzen oder
umschreiben. Genau die Lücke, die in-toto für Bundles offen benennt (siehe Recherche).

### Optik — gemessen am gerenderten Markup

Die App rendert keine `.md`-Ansicht; gemessen wurde die echte Renderfunktion im Node-Harness:

```
… gefunden 2509b57380482020 · <details class="origin-checks"><summary>7/9 · 2 fehlt</summary><div>signatur · zeitanker</div></details>
```

History-View 9 115 Zeichen, 2 × `origin-checks`, **0** `undefined`/`NaN`, Harness-Fehlerliste leer.
**Nicht im Browser nachgesehen:** der Cloud-Browser antwortet auf den Preview-Host mit
„Sign-in required" (`typeof setNav === "undefined"`); die Aussage stützt sich auf das gerenderte
Markup, nicht auf Pixel.

### Prüfstand

Server neu gestartet (PID 6032), `/` und `/healthz` **200/200**. `node --check` OK (141 828
Zeichen), `sanity_check.py` OK, Suite **484 Tests OK** (375 + 109), keine Fehlschläge.
Das `.venv` musste neu angelegt werden (Checkpoint lässt Abhängigkeiten fallen): `flask`,
`pyyaml`, `requests`, `aiohttp`, `websockets`, `python-dotenv`.

### Grenzen — keine geschlossen

- **Ein Dateisystem** (Backup auf derselben Maschine), **TOFU-Pin global**, **kein Endorsement/Keyset**.
- **Die Reihe im Manifest ist ein Stand, keine Prüfung**: sie sagt, welche Paare der Server beim
  Signieren geprüft hat — nicht, dass sie heute noch so aussehen. Wer das wissen will, ruft
  `verify_evidence.py` je Paar auf.
- **Tests schreiben weiter in `data/`** (`ISAAC_DATA_DIR` ist vorhanden, aber nicht in allen
  Testmodulen gesetzt) — unverändert P1.

### Recherche (tatsächlich geöffnete Auszüge)

| Quelle | Datum | Lehre |
|---|---|---|
| [in-toto · bundle spec](https://github.com/in-toto/attestation/blob/main/spec/v1/bundle.md) | – | „The Bundle is not authenticated as a whole … an attacker might be able to delete valid attestations, replay obsolete attestations, and/or inject invalid … without being detected" — die Lücke, die Isaacs signierte Reihe schließt |
| [Sigstore · Bundle Format](https://docs.sigstore.dev/about/bundle) | – | Content = Signatur über Artefakt-Hash **oder** DSSE-Envelope; Zeitstempel (RFC 3161) liegt im Verification Material |
| [HashiCorp · Packer v1.16.0](https://www.hashicorp.com/en/blog/packer-v1160-brings-verifiable-provenance-to-machine-images) | 13.08.2026 | „provenance attestation … bound to the SHA-256 digest of the artifact file" — Digest-Bindung als Normalfall |
| [Nesbitt · Signing and Attestations Across Package Registries](https://nesbitt.io/2026/10/30/signing-and-attestations-across-package-registries.html) | 30.10.2026 | Registry liefert je Version **mehrere** Bundles (Provenance + Publish-Attestation); Signatur bindet Bytes an Schlüssel, Attestierung sagt Herkunft |
| [Safeguard · CDXA vs in-toto/SLSA](https://safeguard.sh/resources/blog/cyclonedx-attestations-cdxa-vs-in-toto-slsa-provenance-and-sigstore-bundles) | 23.10.2026 | „Provenance says how a build ran, not that its inputs were safe" — Herkunft ist keine Freigabe |

Unsicher: Lizenzen standen in keinem Auszug; die in-toto-Seite ist eine Spezifikation, keine
Erprobung. Geöffnet wurden nur diese Seiten.

### Offen

| Prio | Punkt | Warum |
|---|---|---|
| P1 | Tests von `data/` isolieren | `ISAAC_DATA_DIR` existiert, die Mehrheit der Module setzt es nicht |
| P1 | Backup auf ein zweites Medium | `backup --to` vorhanden, Ortswahl ist Besitzerentscheidung |
| P2 | Keyset/Rotation mit Endorsement | Export zeigt den Wechsel, überbrückt ihn nicht |
| P2 | Zweiter Zeitanker (OpenTimestamps) | TSA-Ausfall ließe die Zeitfrage offen |
| P3 | Reihe im Manifest gegen `verify_evidence.py` prüfen | heute deckt die Signatur sie, der Prüfer liest sie nicht |

---

## Zyklus 17 · 03.12.2026

Leitthema: **Die Suite fasst den echten Bestand nicht mehr an.** Seit Zyklus 11 stand „Tests
schreiben weiter in `data/`" als P1 in jeder Liste. Jetzt ist es gemessen, behoben und mit
Fingerabdrücken belegt.

### Der Befund, vor dem Umbau gemessen

Fingerabdruck über Pfade **und** Inhalte von `data/` (`scripts/data_fingerprint.py`), Block A
der Suite dazwischen, Server lief:

| | Dateien | Baum-SHA-256 |
|---|---|---|
| vorher | 31 | `322ca51e0692f0d6…` |
| nachher | 31 | `33d1c4b6d6fa4847…` |

Zehn Dateien hatten anderen Inhalt: `audit.jsonl`, `decay_state.json`, `empathie_modell.json`,
`goal_digest_state.json`, `isaac.db`, `learning_events.jsonl`, `meaning.json`,
`memory_usage.jsonl`, `neural_weights.json`, `owner_blockers.jsonl` — keine neuen Pfade.
Zwei davon (`empathie_modell.json`, `background_state.json`) schrieb der laufende Kernel selbst;
nach der Isolation blieben genau diese beiden übrig, solange der Server lief, und **keine** mehr,
sobald er für die Messung stand.

### Was der Vorher-Lauf gekostet hat (Nebenbefund, echt)

`data/isaac.db` wuchs durch die Testläufe von ~390 auf **1 090** Zeilen. Die fünf echten
Gate-Läufe stehen jetzt auf Position **1000 / 1015 / 1016 / 1017 / 1054** (0 = neuester) und
liegen damit außerhalb des 200-Zeilen-Lesefensters. Folge, gemessen: ein Export gegen den
laufenden Kernel meldet `server_abgleich: FEHL — Manifest nennt 5 persistierte Läufe · Server
liest 0`, während das Manifest vom 01.12. noch `Server liest 5` festhält. Das ist genau der in
Zyklus 11 beschriebene Fehlermodus — hier von der Testsuite ausgelöst. Die Zeilen selbst sind
unversehrt; nur das Fenster sieht sie nicht mehr.

### Umgesetzt

| Baustein | Inhalt |
|---|---|
| `tests_isolation.py` (neu) | legt beim Import ein prozess-eigenes Temp-Verzeichnis an und setzt `ISAAC_DATA_DIR`, `ISAAC_EVIDENCE_DIR`, `ISAAC_EVIDENCE_KEY_DIR`, `ISAAC_EVIDENCE_BACKUP_DIR`; `atexit` räumt auf; eine von außen gesetzte Vorgabe (CI, `evals/eval_runner.py`) wird respektiert, nicht überschrieben |
| 59 Testmodule | binden die Isolation mit einer Zeile ganz oben ein (vor dem ersten Projekt-Import) |
| `evidence_signing.key_dir()` | fällt ohne Override auf `config.DATA_DIR` zurück statt auf ein relatives `"data"` am cwd — Schlüssel und Pin folgen derselben Autorität wie der übrige Zustand |
| `tool_registry.py`, `updater.py`, `credential_access.py`, `empathie.py` | vier hartkodierte `data/`-Pfade auf `config.DATA_DIR` umgestellt (Default unverändert: `<repo>/data`) |
| `scripts/data_fingerprint.py` (neu) | Pfad + Größe + SHA-256 je Datei, Baum-Hash; `--kurz` für den Vergleich in einer Zeile |
| `TestDataIsolation` | hält fest, dass `config.DATA_DIR` außerhalb des Repos liegt und eine Schreibprobe dort landet, nicht in `data/` |

`config.DATA_DIR` war die Autorität schon immer — vier Module hatten sie umgangen. Diese vier sind
jetzt angeglichen, nicht neu erfunden.

### Beweise (alle echt, in dieser Reihenfolge)

| Lauf | Tests | Fingerabdruck vorher → nachher |
|---|---|---|
| Block A, Fix, Server **aus** | 376 OK | `84da7c3710cd3813…` → **identisch**, 0 neue Pfade |
| Block A, Fix, Server **an**, mit Testresten in `data/` | 376 OK | `1582e9462eac78b3…` → **identisch** |
| Block B, Fix, Server an, dieselben Testreste | 109 OK | `1582e9462eac78b3…` → **identisch** |
| Block A, alle 59 Module gepatcht | 376 OK | `dc6e9ea0d3ca108a…` → **identisch** |
| Block B, alle 59 Module gepatcht, Server aus | 109 OK | `dc6e9ea0d3ca108a…` → **identisch** |

Testreste für den Härtefall waren echte Dateien im Bestand
(`data/testrest-zyklus17.json` 35 B, `data/beleg-00000000-000000.md` 71 B). Nach den Läufen:
beide unverändert (gleiche Größe), keine neuen Pfade, danach wieder entfernt — der Baum hatte
wieder 31 Dateien, keine neuen, keine verschwundenen; einzig `tools_registry.json` trägt noch
die Änderung des **Vorher**-Laufs.

Testzahl: **485** (376 + 109) gegen 484 im Zyklus davor — der Zuwachs ist genau der neue
Wächter-Test, kein stiller Drop-out. `sanity_check.py` OK. Server neu gestartet (PID 30497),
`/` und `/healthz` **200/200**. Echter Export nach dem Umbau (`beleg-20261203-042126.md`,
4 970 B): `signatur`, `zeitanker`, `identitaet`, `md_sha256`, `bytes`, `kette`,
`kette_gegen_kennzahlen` je OK — **9 von 10 Prüfungen** des Servers, offen bleibt allein
`server_abgleich` (der Fenster-Befund oben). `verify_evidence.py` **Exit 0**; die Signatur
identifiziert weiterhin `972f371d59edf0d4`.

### Punktliste — Stand nach Zyklus 17

**Erledigt (mit Beleg)**

| Punkt | Beleg |
|---|---|
| P1 · Tests von `data/` isolieren | Fingerabdrücke oben; `tests_isolation.py`, `TestDataIsolation`, `scripts/data_fingerprint.py` |
| P3 · Eintrag anklickbar → fehlende Checks | Zyklus 16, `TestHerkunftChecks` |
| P2 · Herkunft als vollständige Reihe im Manifest | Zyklus 16, `herkunft_reihe` in der signierten Form, Manipulationsprobe Exit 1 |

**Bewusst offen (machbar, nicht in diesem Zyklus)**

| Punkt | Grund |
|---|---|
| P3 · `verify_evidence.py` liest die Manifest-Reihe nicht | die Signatur deckt sie, der Prüfer nennt sie nicht; eigener kleiner Schritt |
| P2 · `data/` ist bereits aufgebläht (1 090 Zeilen) | das ist echter Bestand, kein Testmüll — Aufräumen ist eine Besitzerentscheidung, keine Agentenaktion |

**Nur der Nutzer entscheidet**

| Punkt | Warum nicht von mir |
|---|---|
| Backup auf ein zweites Medium (`backup --to`) | Ortswahl und Medium sind Besitzerentscheidung |
| Keyset/Rotation mit Endorsement | ändert die Vertrauensarchitektur, nicht additiv |
| Zweiter Zeitanker (OpenTimestamps) | zusätzliche Abhängigkeit von einem fremden Dienst |
| Optik-Prüfung im Browser | der Preview-Host antwortet mit „Sign-in required" — nur der Nutzer kann die Sitzung öffnen oder einen Host freigeben |

**Kernel-/owner-blockiert (unverändert)**

Trace je Lauf, Gate-Zustand „held", `record_*`-Verdrahtung — alle drei brauchen Änderungen an
`executor.py`, `tool_policy.py` bzw. Freigaben, die dieser Zyklus nicht hat.

### Grenzen — keine geschlossen

- **Ein Dateisystem**, **TOFU-Pin global**, **kein Endorsement/Keyset** — unverändert.
- **Die Isolation endet mit dem Prozess**: `atexit` räumt auf, ein `kill -9` hinterlässt ein
  Temp-Verzeichnis, das das Betriebssystem später einsammelt. Belege in `workspace/evidence/`
  sind davon nicht betroffen (eigene Variable).
- **Der laufende Kernel schreibt weiter in `data/`** — das ist Betrieb, nicht Test. Für den
  sauberen Beweis wurde er für zwei Messungen gestoppt.

### Recherche

Keine neue Außenrecherche in diesem Zyklus: der Auftrag war ein messbarer Umbau im eigenen
Bestand, und die einschlägigen Muster (isolierte Fixtures, `tmp_path`) sind seit Zyklus 1 in
`docs/OPEN_SOURCE_PATTERNS.md` referenziert. Was hier steht, ist gemessen, nicht zitiert.

---

## Zyklus 18 · 03.12.2026

Zwei kleine Schließungen: die Isolation bekommt einen Wächter, und `verify_evidence.py` liest
endlich die Herkunftsreihe, die seit Zyklus 16 in der signierten Manifestform liegt.

### Der Wächter über die Kopfzeilen

`tests_isolation.ungebundene_module()` liest jede `tests_*.py`, parst sie mit `ast` und
verlangt zwei Dinge: `import tests_isolation` muss vorkommen **und** vor dem ersten Import
eines Moduls aus diesem Repo stehen. „Projektmodul“ ist dabei nicht geraten, sondern
abgeleitet: eine `*.py` oder ein Paket mit `__init__.py` im Wurzelverzeichnis. Damit ist die
Regel prüfbar, ohne eine Liste zu pflegen, die veraltet.

Der Wächter läuft in **beiden** Blöcken (`TestDataIsolation` in `tests_dashboard_render.py`,
`TestIsolationBinding` in `tests_isaac_runtime_audit.py`) — sonst sähe ihn nur Block A.
Dazu der Gegenbeweis in `test_the_guard_itself_recognises_a_missing_or_late_binding`:
drei erfundene Kopfzeilen in einem Temp-Verzeichnis, eine ohne Import, eine mit Import
*nach* `import config`, eine korrekte. Erwartet werden genau die zwei Verstöße — ein
Wächter, der nie anschlägt, schützt nichts.

Gemessen am echten Bestand: **58 Module geprüft, 0 Befunde**.

### Die Herkunftsreihe als eigener Befund

`verify_pair()` prüft jetzt `herkunft_reihe` gegen ihre eigenen Angaben: `anzahl` gegen die
Liste, den Gesamtzustand gegen den schlechtesten Einzelzustand (`warn` vor `unpin` vor `ok`),
je Eintrag die Prüfquote (`ok` + `fehlend` = `gesamt`) und die Bedeutung von „ok“ — nur
gepinnt, nur mit gleichem `key_id`, nur ohne fehlenden Check. Belege vor Zyklus 16 führen die
Reihe nicht; dort steht „nicht enthalten … nichts zu prüfen“ als Befund, statt einen alten,
völlig unversehrten Beleg zum Fehlfall zu machen.

Weil die Prüfung in `verify_pair()` sitzt, sehen sie alle drei: `verify_evidence.py`, der
Herkunftsbericht des Dashboards und die Prüfung beim Schreiben.

### Beweise (gemessen)

| Prüfung | Ergebnis |
|---|---|
| Fingerabdruck `data/`, vor und nach beiden Blöcken | `36feaab5…` → `36feaab5…` |
| dito nach dem Merge des entfernten Stands (`a244410`) | `5a0f5a6b…` → `5a0f5a6b…`, 379 + 110 OK |
| Block A | **379 Tests OK** in 109,0 s |
| Block B | **110 Tests OK** in 83,5 s |
| `verify_evidence.py workspace/evidence/beleg-20261203-042131.md` | **Exit 0**, 10 Prüfungen OK, `herkunft_reihe: 5 Einträge · Zustand ok · alle Prüfquoten stimmen` |
| `GET /api/evidence/herkunft?limit=5` (Server, neu gestartet) | 5 Paare, jedes **10/10 · fehlend []** — vorher waren es 9 Prüfungen je Paar |
| Abweichung mit **gültiger** Signatur (Test) | `anzahl` verstellt, neu signiert → genau **ein** Fehlbefund: `herkunft_reihe` |

Testzahl **489** statt 485: drei neue Tests in Block A (Wächter, Wächter-Gegenbeweis,
Reihen-Prüfung), einer in Block B. Kein Drop-out.

### Punktliste — Stand nach Zyklus 18

**Erledigt (mit Beleg)**

| Punkt | Beleg |
|---|---|
| P1 · Tests von `data/` isolieren | Zyklus 17, Fingerabdrücke; jetzt zusätzlich bewacht |
| P1b · eine neue Testdatei kann die Isolation nicht mehr still vergessen | `ungebundene_module()`, Wächter in beiden Blöcken, Gegenbeweis im Test |
| P3 · `verify_evidence.py` liest die Manifest-Reihe | neuer Befund `herkunft_reihe`, Deviationstest, 10/10 auf fünf echten Belegen |
| P3b · Eintrag anklickbar → fehlende Checks | Zyklus 16, `TestHerkunftChecks` |
| P2 · Herkunft als vollständige Reihe im Manifest | Zyklus 16 |

**Bewusst offen (machbar, nicht in diesem Zyklus)**

| Punkt | Grund |
|---|---|
| `data/` ist aufgebläht (1 090 Zeilen) | echter Bestand, Aufräumen ist Besitzerentscheidung |
| `server_abgleich` meldet 0 statt 5 | Folge des Vor-Fix-Laufs; die Zeilen liegen außerhalb des 200-Zeilen-Fensters — Fenstergröße ist eine Designentscheidung, kein Testfehler |
| Suite schreibt `evals/kernel_benchmark_snapshot.json` | dieselbe Fehlerklasse wie P1, aber außerhalb von `data/`: der Snapshot ist ein Messartefakt, kein Beweisbestand — eigener Schritt, nicht in diesem Zyklus |

**Nur der Nutzer entscheidet** (unverändert): Backup auf ein zweites Medium · Keyset/Rotation
mit Endorsement · zweiter Zeitanker · Optik-Prüfung im Browser (Preview verlangt
„Sign-in required“).

**Kernel-/owner-blockiert** (unverändert): Trace je Lauf, Gate-Zustand „held“, `record_*`.

### Grenzen

- Der Wächter prüft die **Kopfzeile**, nicht das Verhalten: ein Modul, das die Isolation
  korrekt importiert und danach `config.DATA_DIR` überschreibt, fängt er nicht. Das bleibt
  Aufgabe von `TestDataIsolation` und des Fingerabdrucks.
- Die Reihen-Prüfung erkennt **Widersprüche in der Reihe**, nicht ihre Vollständigkeit: ob
  der Server wirklich die fünf jüngsten Paare geprüft hat, kann sie nicht wissen — nur, dass
  die signierte Aussage in sich stimmt.
- Fünf echte Belege geprüft; ein Beleg **ohne** Reihe existiert im Bestand nicht (alle fünf
  jüngsten tragen sie), der Zweig ist nur durch Testdaten belegt.

### Recherche

Keine neue Außenrecherche: der Auftrag war eine Lücke im eigenen Prüfpfad, und die Muster
(AST-basierte Kopfzeilen-Prüfung, Invariantenprüfung signierter Felder) stehen seit Zyklus 1
in `docs/OPEN_SOURCE_PATTERNS.md`. Alles oben ist gemessen, nicht zitiert.

---

## Zyklus 19 · 03.12.2026

Anlass war derselbe Fehler wie in Zyklus 17, nur eine Ebene weiter: der Lauf schrieb eine
**getrackte** Datei, `evals/kernel_benchmark_snapshot.json`. Die Isolation deckte bis dahin
nur `data/` ab — der Snapshot lag außerhalb ihres Blicks und wurde deshalb unbemerkt
überschrieben.

### (a) Der Benchmark schreibt nicht mehr ins Repo

`evals/kernel_benchmark.py` liest sein Ziel jetzt aus `ISAAC_BENCHMARK_SNAPSHOT`; ohne
Variable bleibt es beim bisherigen Pfad (der eingecheckte Stand bleibt also gültig und
benutzbar). `tests_isolation.py` setzt die Variable beim Import auf ein prozess-eigenes
Temp-Verzeichnis — **immer**, auch wenn `ISAAC_DATA_DIR` von außen vorgegeben ist (CI). Damit
gilt die Regel unabhängig davon, wer den Prozess startet, und nicht nur für den einen Test,
der den Benchmark heute aufruft.

### (b) Der Vergleich wächst über `data/` hinaus

`tracked_tree.py` nimmt die Dateiliste aus `git ls-files` (keine gepflegte Liste, eine neue
Datei ist automatisch dabei), lässt `data/` aus und rechnet über Pfad + Größe + SHA-256 einen
Baum-Hash. `--basis` schreibt den Stand, `--vergleich` prüft dagegen und **benennt** jede
Abweichung als `geaendert`, `neu`, `entfernt` oder `status`; Exit 1 bei Befund. Eine geänderte
Datei erzeugt genau einen Eintrag, nicht zwei (Inhalt ist der Beweis, `git status` nur die
Sicht des Repos).

### (c) Der Wächter löst beweisbar aus

`TestTrackedTreeOutsideData` baut ein echtes Mini-Repo (git init, zwei Dateien, ein Commit),
nimmt den Stand und lässt dann einen „Testfall“ eine getrackte Datei anfassen. Erwartet wird
genau `('geaendert', 'snapshot.json')` — kein Sammelbefund. Zwei weitere Tests zeigen, dass
auch `neu` (per `git add`) und `entfernt` (per `git rm --cached`) benannt werden, und dass die
echte Liste aus git kommt und `data/` nicht enthält.

### Weitere Schreiber — geprüft, nicht vermutet

Über beide Blöcke hinweg: **0 Befunde**. Kein anderes Testmodul verändert eine getrackte Datei.
Vor dem Umbau war genau eine betroffen (`evals/kernel_benchmark_snapshot.json`, als `M` im
Status nach dem Lauf) — dieselbe Datei, die der Wächter jetzt benennt.

### Beweise (gemessen, Server gestoppt für den `data/`-Vergleich)

| Prüfung | Ergebnis |
|---|---|
| getrackter Baum (823 Dateien, ohne `data/`) vor/nach beiden Blöcken | `1f8f647b…` → `1f8f647b…`, `--vergleich` Exit 0 |
| `data/`-Fingerabdruck vor/nach beiden Blöcken | `d6c669c9…` → `d6c669c9…` |
| `git status --porcelain` vor/nach | identisch: nur `?? artifacts/`, `?? workspace/` (echte Belege, keine Reste des Laufs) |
| Block A | **382 Tests OK** in 109,4 s |
| Block B | **111 Tests OK** in 122,7 s |
| `verify_evidence.py` auf dem jüngsten Beleg | **Exit 0**, `signatur`, `zeitanker`, `herkunft_reihe` (5 Einträge, Zustand ok) OK |

Testzahl **493** statt 489 (+3 in Block A, +1 in Block B), kein Drop-out. Der Wächter in Block B
kostet einen zweiten Benchmark-Lauf — Block B braucht dadurch rund 40 s länger als vorher.

### Punktliste — Stand nach Zyklus 19

**Erledigt (mit Beleg)**

| Punkt | Beleg |
|---|---|
| P1 · Tests von `data/` isolieren | Zyklus 17, Fingerabdruck; Zyklus 18 Wächter über die Kopfzeilen |
| P1c · **keine getrackte Datei** mehr vom Lauf verändert | `ISAAC_BENCHMARK_SNAPSHOT` + `tracked_tree.py`, 823 Dateien vor/nach identisch |
| P1d · Rückfall schlägt laut fehl | `TestTrackedTreeOutsideData` (geaendert/neu/entfernt) + `tracked_tree.py --vergleich` Exit 1 |
| P3 · `verify_evidence.py` liest die Manifest-Reihe | Zyklus 18, hier erneut Exit 0 auf dem jüngsten Beleg |

**Bewusst offen**

| Punkt | Grund |
|---|---|
| `data/` ist aufgebläht (1 090 Zeilen) | echter Bestand, Aufräumen ist Besitzerentscheidung |
| `server_abgleich` meldet 0 statt 5 | Zeilen liegen außerhalb des 200-Zeilen-Fensters; Fenstergröße ist eine Designentscheidung |
| unversionierte Schreiber außerhalb `data/` | `tracked_tree.py` sieht nur getrackte Pfade — was ein Lauf nach `workspace/` schreibt, deckt der Vergleich nicht ab |
| Benchmark doppelt in Block B | der Wächter prüft den echten Lauf, nicht eine Attrappe — kostet ~40 s |

**Nur der Nutzer entscheidet** (unverändert): Backup auf ein zweites Medium · Keyset/Rotation
mit Endorsement · zweiter Zeitanker · Optik-Prüfung im Browser.

**Kernel-/owner-blockiert** (unverändert): Trace je Lauf, Gate-Zustand „held“, `record_*`.

### Grenzen

- Der Vergleich ist ein **externer Schritt** (wie der `data/`-Fingerabdruck): ein Test kann den
  Lauf, zu dem er gehört, nicht von innen beobachten. Bewacht wird die Mechanik (der Wächter
  schlägt nachweislich an), nicht der Lauf selbst.
- `git ls-files` liest den **Index**, nicht das Dateisystem: eine Datei, die ein Lauf löscht und
  neu schreibt, fällt über den Inhalt auf — eine Datei, die nur ihre mtime ändert, nicht (so
  gewollt, Zeitstempel sind kein Inhalt).
- Die Messung von `data/` gilt nur bei **gestopptem Kernel**; mit laufendem Server schreibt
  dieser selbst dorthin. Der getrackte Baum ist davon unberührt (auch mit laufendem Server
  identisch gemessen).

## Zyklus 20 · 04.12.2026 · „Ein Werkzeug, ein Lauf“

Zyklus 19 hat zwei Werkzeuge hinterlassen, die dasselbe tun: `tracked_tree.py` (getrackter
Baum ohne `data/`) und `scripts/data_fingerprint.py` (nur `data/`). Beide rechnen Pfad + Größe
+ SHA-256 zu einem Baum-Hash, beide vergleichen zwei Stände — nur eben getrennt, mit zwei
Kopien derselben Rechnung und zwei Aufrufen pro Messung. Dazu lief der 100-Task-Benchmark in
Block B **zweimal** (einmal für den Beweis, einmal für die Snapshot-Prüfung).

### Was jetzt anders ist

| Vorher | Jetzt |
|---|---|
| `tracked_tree.py` **und** `scripts/data_fingerprint.py` | ein Modul `tracked_tree.py`: Default = getrackter Baum, `--baum data` = `data/` |
| zwei Vergleichsfunktionen, zwei Ausgabeformen | ein `vergleiche()`, eine Form (`art`, `vorhanden`, `dateien`, `baum_sha256`, `eintraege`) |
| `data_fingerprint.py` immer Exit 0, Vergleich per `diff` | `--basis` / `--vergleich` für beide Bäume, Exit 1 bei benanntem Befund |
| Snapshot-Prüfung startete den 100-Task-Lauf ein zweites Mal | Prüfung hängt am bestehenden `test_pillar1_e2e_100_task_benchmark` — **ein** Lauf |

Die Schnittstelle bleibt: `fingerprint()`, `getrackte_dateien()`, `status()`, `vergleiche()`
heißen wie vorher, damit die Wächter aus Zyklus 19 unverändert gelten. Neu sind
`verzeichnis_fingerprint()`, `data_fingerprint()` und die CLI-Option `--baum`. Beim getrackten
Baum steht zusätzlich `art: "getrackt"` im Kopf; `--vergleich` sagt jetzt auch, *was* es
verglichen hat („getrackter Baum“ bzw. den Pfad), statt nur „OK“.

### Ein Lauf statt zwei

`test_benchmark_writes_only_its_temporary_snapshot` (Zyklus 19) rief `run_kernel_benchmark()`
ein zweites Mal auf, nur um die eingecheckte Snapshot-Datei zu prüfen. Diese Prüfung steht
jetzt **vor und nach** dem einen Lauf in `test_pillar1_e2e_100_task_benchmark`: Snapshot-Hash
vorher, Ziel außerhalb des Repos, ein Lauf, Ergebnis (100/100, Autonomie-Metrik), Zieldatei
geschrieben, Hash unverändert. Der gelöschte Test hat damit keinen Beweis verloren — nur
seinen zweiten Lauf.

### Beweise (gemessen)

| Prüfung | Ergebnis |
|---|---|
| getrackter Baum (822 Dateien, ohne `data/`) vor/nach beiden Blöcken | `c9e1d210…` → `c9e1d210…`, `--vergleich` Exit 0 |
| `data/` (31 Dateien) vor/nach beiden Blöcken | `b591ff7d…` → `b591ff7d…`, `--baum data --vergleich` Exit 0 |
| `git status --porcelain` vor/nach | identisch: die offenen Änderungen dieses Zyklus, kein Eintrag kam durch den Lauf dazu |
| Block A | **383 Tests OK** in 105,5 s |
| Block B | **110 Tests OK** in 73,6 s |
| Summe | **493** Tests, kein Drop-out (vorher 382 + 111) |

Die 822 statt 823 Dateien sind die gelöschte `scripts/data_fingerprint.py`; der eine Test
weniger in Block B ist der zusammengelegte Benchmark-Test, der eine mehr in Block A ist der
neue Beweis für den `data/`-Modus. Block B ist rund **49 s** kürzer (122,7 s → 73,6 s), weil
der zweite 100-Task-Lauf entfällt.

### Punktliste — Stand nach Zyklus 20

Erledigt in diesem Zyklus:

| Punkt | Beleg |
|---|---|
| P1e · ein Werkzeug für beide Bäume | `tracked_tree.py --baum data`; `test_data_tree_is_measured_and_compared_by_the_same_tool` |
| P1f · kein doppelter Benchmark-Lauf | `test_pillar1_e2e_100_task_benchmark` prüft Lauf **und** Snapshot; Block B 110 Tests in 73,6 s |

Weiter offen (unverändert):

| Punkt | Grund |
|---|---|
| `data/` ist aufgebläht | echter Bestand, Aufräumen ist Besitzerentscheidung |
| `server_abgleich` meldet 0 statt 5 | Fenstergröße ist eine Designentscheidung |
| unversionierte Schreiber außerhalb `data/` | der getrackte Baum sieht nur getrackte Pfade; was ein Lauf nach `workspace/` schreibt, deckt der Vergleich nicht ab |

### Grenzen

- `--baum data` misst nur bei **gestopptem Kernel** aussagekräftig; mit laufendem Server
  schreibt dieser selbst dorthin. Der getrackte Baum ist davon unberührt.
- Die Messung belegt, dass **diese** Suite in beiden Blöcken nichts verändert hat — nicht,
  dass jeder denkbare Lauf das täte. Bewacht wird die Mechanik, nicht die Zukunft.
- Der gelöschte `scripts/data_fingerprint.py` wird in den Abschnitten zu Zyklus 17 historisch
  weiter genannt; sein Verhalten lebt in `tracked_tree.py --baum data` weiter.

## Zyklus 21 · 04.12.2026 · „Der Beleg lässt sich im Dashboard nachprüfen“

Der offene Punkt aus Zyklus 7/10, der nie geschlossen wurde: **die Prüfung eines Belegs
gab es nur in der Shell.** Das Dashboard zeigte vom jüngsten Paar die Quote (`9/10`) und von
den fünf jüngsten die fehlenden Check-Namen — aber es konnte kein Beleg auf Zuruf geprüft
werden, und schon gar nicht einer von gestern. Wer wissen wollte, *warum* ein altes Paar
warn ist, musste `verify_evidence.py` aufrufen. Genau das können die Referenzprojekte auch
nicht besser (provance-verify, proofbundle, halo-record sind CLIs) — und genau da kann Isaac
sich unterscheiden: prüfen, wo der Beleg entsteht.

### Was gebaut wurde (Kategorie D, rein lesend)

| Baustein | Inhalt |
|---|---|
| `monitor_evidence.pruefe_beleg(name)` | liest ein gewähltes Blatt/Manifest-Paar, ruft `verify_pair()` — **denselben** Pfad wie `verify_evidence.py` — und gibt jeden Check einzeln zurück (`check`, `ok`, `detail`) plus `sha256`, `chain_head`, `rows` |
| `monitor_evidence.beleg_paare(limit)` | die lokalen Paare (neueste zuerst) mit Zeit und Größe für die Auswahl |
| `_beleg_name(name)` | Namensprüfung statt ‹irgendwie bereinigen›: `../`, absolute Pfade, fremde Endungen sind ein Fehler (400), kein stiller Umbau |
| `GET /api/evidence/paare` | die Auswahl; ohne Verzeichnis eine leere Liste, kein erfundenes Paar |
| `POST /api/evidence/pruefen` | die Prüfung; `ValueError` → 400 mit Grund, alles andere → 500 mit Grund |
| Belegblatt · Abschnitt „Prüfstand: Beleg nachprüfen“ | Auswahlfeld + Knopf „Nachprüfen“, darunter je Check eine Zeile mit ✓/✗ und dem Befund im Klartext (z. B. „Manifest nennt 5 persistierte Läufe · Server liest 0“), Kettenkopf, sha256 und die Quelle (`verify_pair()`) |

Der Prüfstand rechnet **nichts** nach: er rendert, was der Server aus `verify_pair()` liefert.
Leerzustand („Kein Blatt/Manifest-Paar gefunden in …“), Fehlerfall („nicht prüfbar“ mit Grund)
und der grüne Fall („geprüft · alle Checks bestanden“) sind eigene Zustände, keine Platzhalter.
Die Bedienelemente tragen `no-print`, der Befund bleibt im Ausdruck — der Prüfstand ist Teil
des Belegblatts, kein separates Fenster.

### Echt gemessen (laufender Kernel, echte Belege)

| Prüfung | Ergebnis |
|---|---|
| `GET /api/evidence/paare?limit=3` | 3 Paare, neuestes `beleg-20261203-042131.md` · 4 970 B · 2026-12-03 04:21:31 |
| `POST /api/evidence/pruefen` mit diesem Paar | **10/10 Checks OK**, `zustand: ok`, Schlüssel `972f371d59edf0d4` gepinnt, Anker `Dec 1 21:30:22 2026 GMT`, Reihe 5 Einträge |
| `{"md":"../../etc/passwd"}` | **HTTP 400**, „Belegname muss ein reiner Dateiname sein (ohne Pfad)“ |
| `{"md":"beleg-20260101-000000.md"}` | `zustand: fehler`, „Beleg nicht gefunden: …“, keine erfundenen Checks |
| getrackter Baum (822 Dateien) vor/nach beiden Blöcken | `a0961903…` → `a0961903…`, `--vergleich` Exit 0 |
| `data/` (31 Dateien) vor/nach beiden Blöcken | `6938df79…` → `6938df79…`, `--baum data --vergleich` Exit 0 |
| `git status --porcelain` vor/nach | identisch: die vier geänderten Dateien dieses Zyklus, kein Eintrag kam durch die Läufe dazu |
| Block A / Block B | **394 OK** (125,7 s) / **110 OK** (72,6 s) → zusammen **504**, kein Drop-out |

Neu in Block A: `TestPruefstandBackend` (7 Tests — jeder Check benannt, geänderter Blattinhalt
erzeugt **genau** `md_sha256`, Auswahl sortiert, Pfad-Ausbruch abgelehnt, fehlendes Manifest und
unlesbares Manifest als Befund, leeres Verzeichnis) und `TestPruefstandPanel` (4 Tests — Auswahl
und Befund je Check im gerenderten Markup, grüner Fall, Leerzustand + Fehlermeldung, gleicher
Pfad in Route und UI). Die 11 neuen Tests sind der ganze Zuwachs: 394 + 110 statt 383 + 110.

### Welcher Listenpunkt damit geschlossen ist

**P2 · Beleg-Prüfstand im UI** (seit Zyklus 7 offen: „Verifikation durch Dritte — genau der
Schritt, den Isaacs UI nicht leisten kann“; seit Zyklus 10 zusätzlich als „Prüfung nur per CLI“
geführt): geschlossen. Jedes gespeicherte Paar ist im laufenden UI auswählbar, prüfbar und in
seine Einzelbefunde auflösbar — ohne Shell, ohne Dashboard-fremde Werkzeuge.

### Bewusst nicht geprüft / nicht behauptet

- **Browser-Optik:** der Preview-Host verlangt weiter „Sign-in required“. Geprüft ist das
  gerenderte Markup (Node-Harness) und die echten HTTP-Antworten, **nicht** das Aussehen im
  Browser. Layout, Kontrast und Klickverhalten des Auswahlfelds sind ungeprüft.
- **`server_abgleich` 0 statt 5:** der Prüfstand ruft `verify_pair()` ohne `expected_persisted`
  und behauptet deshalb keinen Abgleich mit dem heutigen Bestand. Der Panel-Text sagt das
  ausdrücklich. Der Fenster-Befund bleibt offen (Designentscheidung).
- **Kein Schreibpfad:** der Prüfstand liest nur; er repariert, löscht und signiert nichts.

### Punktliste — Stand nach Zyklus 21

**Erledigt:** P2 Beleg-Prüfstand im UI (dieser Zyklus) · P1/P1c/P1d/P1e/P1f (17–20) ·
P2/P3 Manifest-Herkunft und fehlende Checks (16–18).

**Bewusst offen (unverändert):** aufgeblähter `data/`-Bestand (Besitzerentscheidung) ·
`server_abgleich` 0 statt 5 (Fenstergröße) · unversionierte Schreiber außerhalb `data/`.

**Nur du entscheidest:** Backup auf ein zweites Medium · Keyset/Rotation mit Endorsement ·
zweiter Zeitanker (OpenTimestamps) · Optik-Prüfung im Browser.

**Kernel-/owner-blockiert:** Trace je Lauf, Gate-Zustand „held“, `record_*`.

## Zyklus 22 · 04.12.2026 · „Der Beleg sagt, was in ihm fehlt“

Zwei offene Punkte hingen an derselben Frage, die ein Dokument nicht über sich selbst
beantworten kann: **Vollständigkeit**. Zyklus 8 hatte sie als Nachbar-Muster notiert
(„Acceptance Before Export: Vollständigkeit ist eine Produzenten-Behauptung“), und seit
Zyklus 17 stand der Befund `server_abgleich: FEHL — Manifest nennt 5 persistierte Läufe ·
Server liest 0` in der Liste. Beides ist jetzt gemessen statt behauptet.

### Der Befund hinter dem Befund

`persisted_gate_summary()` las `persisted_runs(200)` — das sind 1 000 Zeilen Scan. Nach den
Testläufen steht die echte Evidenz auf Zeile ~1 000–1 054 von **1 090**, also genau am Rand
des Fensters: der Server „las 0“. Der Beleg war nie falsch, der Blick war es. Die Prüfung
fragte „liegen die Läufe oben?“, nicht „kennt der Bestand diese Läufe?“.

### Was gebaut wurde (Kategorie D, rein lesend)

| Baustein | Inhalt |
|---|---|
| `beleg_abdeckung(name)` | liest das Manifest eines gewählten Belegs und den **ganzen** Bestand (`ABDECKUNG_SCAN = 1000` → 5 000 Zeilen Scan) und benennt: `beleg_laeufe`, `bestand_laeufe`, `abgedeckt`, `fehlt[]` (je ID: Zeit, Status, Prüfungen, verweigert), `nicht_im_bestand[]`, `gescannt`/`smoke`/`echt` |
| `persisted_gate_summary(ids=…)` | zählt **gezielt** die Läufe dieses Belegs statt eines Fensters; ohne `ids` bleibt das bisherige Verhalten unverändert (ein Test hält es fest) |
| `GET /api/evidence/abdeckung?md=…` | die Abfrage; ungültiger Name → 400 mit Grund, fehlendes Manifest → benannter Befund |
| Belegblatt · Knopf „Abdeckung prüfen“ und Abdeckungskarte | „Beleg N Läufe · Bestand M mit Gate · abgedeckt K“, Tabelle der **fehlenden** Läufe (ID, Zeit, Status, Verweigert) oder der Satz „Kein Lauf mit Gate-Event fehlt“, plus die gelesene Bestandsgröße und die Quelle. Eigenfarbe: grün = vollständig, rose = Lücke |
| Export-Pfad | `POST /api/evidence/export` gibt `expected_persisted` jetzt gezielt über die IDs des Manifests — der `server_abgleich` beschreibt damit den Bestand, nicht das Lesefenster |

Die Karte ist die Umkehrung des Belegs: sie zeigt nicht, was bewiesen ist, sondern **was
fehlt**. Genau das können die Referenzprojekte nicht — ihre Verifier prüfen ein Bundle gegen
sich selbst; ob der Bestand mehr enthält, sagt keiner von ihnen.

### Echt gemessen (laufender Kernel, echte Belege)

| Prüfung | Ergebnis |
|---|---|
| `GET /api/evidence/abdeckung?md=beleg-20261203-042131.md` | `ok: true`, `beleg_laeufe: 5`, `bestand_laeufe: 5`, `abgedeckt: 5`, `fehlt_anzahl: 0`, `nicht_im_bestand: []` — gelesen **1 090 Zeilen** (1 070 Smoke-/Testartefakte, 20 echte Läufe) |
| `?md=beleg-20260101-000000.md` | `ok: false`, „Manifest fehlt: …“, keine erfundene Zahl |
| `?md=../../etc/passwd` | **HTTP 400**, „Belegname muss ein reiner Dateiname sein (ohne Pfad)“ |
| `POST /api/evidence/export` mit dem echten Paar | **11/11 Prüfungen OK**, `server_abgleich: True — Manifest nennt 5 persistierte Läufe · Server liest 5`; `close.stimmig: true`, eigene Werte 5/15/15/0 |
| derselbe `server_abgleich` vor dem Fix (gemessen) | `persisted_gate_summary()` → `laeufe_mit_gate: 0` und im Export **FEHL** — der Unterschied ist die Blickrichtung, nicht die Datenbank |
| getrackter Baum (822 Dateien) vor/nach beiden Blöcken | `86b7c69e…` → `86b7c69e…`, `--vergleich` Exit 0 |
| `data/` (33 Dateien) vor/nach beiden Blöcken | `614a0386…` → `614a0386…`, `--baum data --vergleich` Exit 0 |
| `git status --porcelain` vor/nach | identisch: die vier geänderten Dateien dieses Zyklus, kein Eintrag kam durch die Läufe dazu |
| Block A / Block B | **403 OK** (144,5 s) / **110 OK** (72,6 s) → zusammen **513**, kein Drop-out |

Neu in Block A: `TestBelegAbdeckung` (6 Tests gegen eine echte kleine SQLite-Datenbank +
`audit.jsonl`: fehlender Lauf wird benannt, Lauf außerhalb des Bestands wird benannt,
vollständiger Beleg ist vollständig, gezielte Zusammenfassung findet per ID, fehlendes
Manifest ist ein Befund, Pfad-Ausbruch wird abgelehnt) und drei Panel-Tests (vollständig,
Lücke, Fehlerfall). 403 + 110 statt 394 + 110: **+9 Tests**.

### Welche Listenpunkte damit geschlossen sind

| Punkt | Status |
|---|---|
| **P4 · Beleg-Abdeckung** („Vollständigkeit ist eine Produzenten-Behauptung“, seit Zyklus 8 offen) | ✅ geschlossen — die Lücke wird gegen den Bestand berechnet und im Blatt benannt |
| **`server_abgleich` 0 statt 5** (seit Zyklus 17 offen) | ✅ geschlossen — gezielte ID-Abfrage statt Lesefenster; im echten Export 5 = 5 |

### Bewusst nicht geprüft / nicht behauptet

- **Browser-Optik:** der Preview-Host verlangt weiter „Sign-in required“. Geprüft ist das
  gerenderte Markup (Node-Harness) und die echten HTTP-Antworten — **nicht** das Aussehen der
  neuen Karte im Browser (Layout, Kontrast, Klickverhalten).
- **Abdeckung gilt für den gelesenen Bestand** (1 000 Zeilen / 5 000 Scan, 1 090 vorhanden):
  bei einem deutlich größeren Bestand wäre die Aussage „nichts fehlt“ wieder fensterabhängig.
  Das steht in der Karte als gelesene Zeilenzahl, nicht als Freibrief.
- **Smoke-/Testartefakte** werden ausgeschlossen (1 070 von 1 090 Zeilen); die Abdeckung
  bezieht sich auf echte Läufe mit Gate-Event, nicht auf Testrauschen.
- **Kein Schreibpfad:** Abdeckung und Prüfstand lesen nur.

### Punktliste — Stand nach Zyklus 22

**Offen (unverändert):** aufgeblähter `data/`-Bestand (Besitzerentscheidung) · unversionierte
Schreiber außerhalb `data/`.

**Nur du entscheidest:** Backup auf ein zweites Medium · Keyset/Rotation mit Endorsement ·
zweiter Zeitanker (OpenTimestamps) · Optik-Prüfung im Browser.

**Kernel-/owner-blockiert:** Trace je Lauf, Gate-Zustand „held“, `record_*`.

### Zyklus 22b · 04.12.2026 · „Ganzer Bestand“ heißt ganzer Bestand

Der Einwand war berechtigt: die Abdeckung aus Zyklus 22 schrieb „ganzer Bestand“, las aber
`persisted_runs(1000)` — das sind höchstens 1 000 echte Läufe aus höchstens 5 000 gescannten
Zeilen. Bei 1 090 Zeilen fiel das nicht auf; bei größerem Bestand wäre die Aussage „kein Lauf
fehlt“ still falsch geworden.

**Was geändert wurde**

| Vorher | Jetzt |
|---|---|
| `persisted_runs(ABDECKUNG_SCAN)` → `real[:1000]`, Scan max. 5 000 Zeilen | `alle_persisted_runs(cap=ABDECKUNG_MAX)` liest `task_results` **vollständig** (Obergrenze 50 000 Zeilen) |
| Kürzung unsichtbar | `gekuerzt`, `gelesen`, `db_zeilen`, `cap`, `hinweis` stehen im Ergebnis; `quelle` sagt „ganzer Bestand: N von N Zeilen“ **oder** „GEKÜRZT: N von M Zeilen“ |
| Karte: „N Zeilen gelesen — kein 200-Zeilen-Fenster“ | Karte: „N Zeilen gelesen, nichts abgeschnitten“ — bei Kürzung ein rotes „Ausschnitt: N von M Zeilen (Obergrenze C) — die Aussage gilt nur für diesen Ausschnitt“ plus Badge |
| `persisted_gate_summary(ids=…)` (Export) las dasselbe 1 000er-Fenster | liest ebenfalls vollständig und trägt `gekuerzt`/`hinweis` |

`_db_zeilen()` liefert die Bezugsgröße (`SELECT COUNT(*) FROM task_results`), damit „gelesen“
gegen etwas Echtes verglichen wird und nicht gegen sich selbst.

**Echt gemessen (laufender Kernel)**

| Prüfung | Ergebnis |
|---|---|
| `GET /api/evidence/abdeckung?md=beleg-20261203-042131.md` | `gelesen: 1090`, `db_zeilen: 1090`, `gekuerzt: false`, `hinweis: null`, `cap: 50000`; Quelle: „ganzer Bestand: 1090 von 1090 Zeilen, kein 200-Zeilen-Fenster“ |
| derselbe Aufruf mit gedrosselter Grenze (Test) | `cap=2` → `gekuerzt: true`, `gelesen: 2`, `db_zeilen: 3`, Hinweis „Obergrenze 2 Zeilen: 2 von 3 gelesen…“, Quelle mit „GEKÜRZT“ |
| Karte mit `gekuerzt` (Harness) | Badge „Ausschnitt“, „1000 von 1200 Zeilen (Obergrenze 1000)“, „nur für diesen Ausschnitt“ — und **nicht** „nichts abgeschnitten“ |
| getrackter Baum (822 Dateien) vor/nach | `a980edfc…` → `a980edfc…`, Exit 0 |
| `data/` (33 Dateien) vor/nach | `db5e9baa…` → `db5e9baa…`, Exit 0 |
| Block A / Block B | **406 OK** (163,0 s) / **110 OK** (76,1 s) = **516**, kein Drop-out (+3 Tests) |

Neu: `test_a_truncated_bestand_is_named_instead_of_silently_cut`,
`test_the_full_read_names_its_own_cap`, `test_a_truncated_bestand_is_marked_in_the_card`;
`test_a_complete_evidence_is_reported_as_complete` prüft zusätzlich `gekuerzt: false`,
`gelesen == db_zeilen` und „ganzer Bestand“ in der Quelle.

**Bewusst nicht geprüft:** die Browser-Optik (Preview verlangt weiter „Sign-in required“);
die Abdeckung gilt für den **gelesenen** Bestand — bei mehr als 50 000 Zeilen greift die
Obergrenze, und dann steht das als `gekuerzt` samt Zahlen in Ergebnis und Karte.

### Zyklus 23 · 04.12.2026 · Die Blindstelle, die kein Beleg schließen kann

**Recherche (neu seit Liste Rev 30, alle mit Datum und URL)**

| Eintrag | Datum | Kern | Für Isaac |
|---|---|---|---|
| MLflow, *Agent Observability Patterns for Production AI Agents* — https://mlflow.org/articles/agent-observability-patterns | 12.11.2026 | „a green dashboard can still hide a wrong answer“; Span-Baum, vier Telemetrieströme, Drift-Alarme | Grün ist kein Beweis — die Blindstelle muss im Bild stehen |
| Future Interfaces Lab, *Answerable* (Lab-Record) — https://www.tcules.com/insights/research/answerable-ai-agent-oversight-experiment | 17.11.2026 | eigene Fehlerliste: Zählung stimmt nicht mit den Kacheln überein, Zahlen ohne Quelle **und Zeitfenster**, Audit-Sätze außer der Reihe | Zählwerk-Abgleich und Zeitfenster je Zahl bleiben offene Punkte |
| agent-claimcheck 0.1.2 (Apache-2.0) — https://pypi.org/project/agent-claimcheck | 21.11.2026 | „an agent's final message is a claim, not evidence“; `verified`/`false_success`/`unverifiable`, nicht abgedeckte Claims gehen in eine menschliche Warteschlange | Nächster großer Punkt: Behauptung je Lauf gegen Beleg prüfen |
| OWASP/Agentic-Evidence (Apache-2.0, `schemas/evidence/v0.1`) — https://github.com/OWASP/Agentic-Evidence | angelegt 18.10.2026 | Ausführung, Identität, Tool-Calls, Authorization-Entscheidungen korrelieren; Evidenzintegrität bewerten | Schema-Export als späterer Punkt |
| FAFO — *Agent Status Is Evidence, Not Truth* — https://chiefgyk3d.com/posts/fafo-agent-observability/ | 29.11.2026 | rein lesender Beobachter über mehrere Sessions; Status ist Behauptung, nicht Wahrheit | Deckt sich mit Isaacs Kategorie D — Grenze gehört ins UI |
| checkergate 0.1.0 — https://pypi.org/project/checkergate | 13.11.2026 | Behauptung gegen Logs; „unknown“ statt Schuldzuweisung, wenn die Werkzeuge fehlen | Vorbild für den Ton der Blindstelle |
| agent-auditor 0.14.0 — https://pypi.org/project/agent-auditor | 11.11.2026 | Fehler → Regressionstest, Canary, Freigabe, Audit-Log | Später: Beleg als Regressionsfall |
| Agenta v0.132.0, *Redesigned evaluation and tracing views* — https://agenta.ai/docs/changelog/v0-132-0-evaluation-views | 30.11.2026 | schwächste Metrik zuerst, Lauf-Vergleich grün/rot | Offener UI-Punkt: schwächste Prüfung oben |
| GitHub Agentic Workflows, *Agent of the Day* — https://github.github.com/gh-aw/blog/2026-12-02-agent-of-the-day/ | 02.12.2026 | Audit-Workflow liest den Trail der ganzen Flotte | Erzählform, kein Bauauftrag |
| Rustrak, *Agent observability* — https://www.greptile.com/grepository/rustrak/rustrak/docs/agent-observability | ohne Datum im Index | Spans über gemeinsame trace-ID, normalisierte Attribute vor dem Speichern | Bestätigt Isaacs Trace-Spalten |

**Gebaut: die Blindstelle.** Die Abdeckung aus Zyklus 22 sagte „Beleg deckt den Bestand“ — und
meinte damit nur die Läufe **mit** Gate-Event. Im echten Bestand sind das 5 von 20; die anderen
15 können in keinem Beleg stehen, weil die Gate-Evidenz fehlt. Das ist keine Lücke des Belegs,
sondern eine Grenze der Belegbarkeit — und sie stand nirgends.

`beleg_abdeckung()` liefert jetzt zusätzlich `ohne_gate_anzahl` und `ohne_gate` (max. 20 Läufe mit
ID, Zeit, Status, Provider), gezogen aus **demselben** Voll-Lesen (`gelesen`/`db_zeilen`/
`gekuerzt` unverändert daneben). Die Karte nennt in der Kopfzeile „Bestand 5 mit Gate (von 20
echten)“ und darunter entweder „15 echte(r) Lauf/Läufe ohne Gate-Event — strukturell nicht
belegbar … diese 15 von 20 echten Läufen fehlen nicht, sie sind nicht abdeckbar“ oder, wenn es
keine gibt, „Alle N echten Läufe … tragen ein Gate-Event — keine strukturelle Blindstelle“.

**Echt gemessen (laufender Kernel)**

| Prüfung | Ergebnis |
|---|---|
| `GET /api/evidence/abdeckung?md=beleg-20261203-042131.md` | `ok: true`, `vollstaendig: true`, Beleg 5 · Bestand 5 mit Gate · abgedeckt 5 · `fehlt_anzahl: 0` — **und** `echt: 20`, `ohne_gate_anzahl: 15`; gelesen 1 090 von 1 090 Zeilen, `gekuerzt: false` |
| Blindstellen-Beispiele | `f74bee3e…` (running), `667fb57f…` (running, provider none), `7cb91c4c…`, `634db4e2…` (weather_api) |
| `?md=../../etc/passwd` | HTTP 400 (unverändert) |
| getrackter Baum (822 Dateien) vor/nach | `6071227a…` → `6071227a…`, Exit 0 |
| `data/` (33 Dateien) vor/nach | `48e98d2e…` → `48e98d2e…`, Exit 0 |
| Block A / Block B | **410 OK** (164,6 s) / **110 OK** (73,3 s) = **520**, kein Drop-out (+4 Tests) |

Neu: `test_a_run_without_a_gate_event_is_named_as_not_provable`,
`test_no_blind_spot_is_reported_as_none`, `test_a_blind_spot_is_named_in_the_card`,
`test_no_blind_spot_is_stated_as_such_in_the_card`. Der Test hält ausdrücklich fest, dass
`vollstaendig: true` und `fehlt_anzahl: 0` **gleichzeitig** mit einer Blindstelle gelten dürfen —
genau die Verwechslung, die die Karte jetzt auflöst.

**Nebenbefund (Hygiene):** beim Aufräumen standen zwei `isaac_core`-Prozesse im Arbeitsbaum
(1254/1256, aus einem früheren Zyklus übrig); beide beendet, Port 3004 danach frei (`000`), und die
`data/`-Baseline **nach** dem Stoppen neu genommen.

**Bewusst nicht geprüft:** Browser-Optik (Preview verlangt weiter „Sign-in required“) — geprüft
sind Markup im Node-Harness und echte HTTP-Antworten. Die Blindstellenliste ist auf 20 Einträge
begrenzt (`ohne_gate[:20]`), die **Zahl** daneben ist vollständig — die Kürzung der Liste ist
keine Kürzung der Aussage.

### Zyklus 24 · 04.12.2026 · Jede Zahl hat ein Zeitfenster — und der Beleg einen Rand

**Recherche (neu seit Liste Rev 31, Datum = Veröffentlichung im Index; ohne Datum wird das gesagt)**

| Eintrag | Datum | Kern | Für Isaac |
|---|---|---|---|
| Tacavar, *The Beautiful Dashboard That Hid a Dead Agent Stack* — https://tacavar.com/blog/empty-dashboard-observability-trap/ | 29.11.2026 | 59 von 59 Traces waren derselbe Heartbeat; leere Panels rendern schön statt rot; Disziplin: die Abfrage hinter jedem Panel prüfen, Zeilen zählen, leeres Ergebnis = Fehler | Genau die Linie: Zahlen ohne Bezugsgröße sind Deko |
| Softprobe, *How Softprobe lists AI agent runs without scanning every trace* — https://www.softprobe.ai/blog/how-softprobe-lists-ai-agent-runs-without-scanning-every-trace | 30.11.2026 | Verzeichnis statt Trace-Scan; Preis ist Frische: Einträge können veralten, „stale oder fehlend“ wird benannt statt still | Vorbild für benannte Kürzung/Frische |
| PDQ, *Endpoint inventory data freshness: Measure it field by field* — https://www.pdq.com/blog/endpoint-inventory-data-freshness/ | 03.12.2026 | Frische je Feld, `field age = report time − last successful collection`; eine junge Prüfmarke macht eine alte Softwareliste nicht frisch | Zeitachse gehört an die einzelne Zahl |
| TheThings, *IoT Data Freshness: How to Avoid Decisions Based on Stale Readings* — https://thethings.io/uncategorised/iot-data-freshness/ | 03.12.2026 | Wert + Messzeit + Alter + Status zusammen zeigen: „58 °C · gemessen 10:02 · vor 18 min · Stale“ | Muster für die Abdeckungskarte |
| dev.to, *A stale label needs its last reading* — https://dev.to/ilya_mozerov_867dbdd91feb/a-stale-label-needs-its-last-reading-2op2 | 02.12.2026 | „letzte Beobachtung“ und „Zusammenfassung geschrieben“ sind nicht dasselbe; kein Alter raten | Beleg-Zeit ≠ Bestands-Zeit |
| dev.to, *The week the hidden periods stopped being hidden* — https://dev.to/ilya_mozerov_867dbdd91feb/the-week-the-hidden-periods-stopped-being-hidden-2mbk | 27.11.2026 | übersprungene Zeilen tragen jetzt letzten echten Wert **und** Alter; „UNKNOWN“ für den einen Client statt grün für alle | Lücke sichtbar als Lücke |
| MLflow, *Datadog LLM Observability vs Open-Source Tools: MLflow, Langfuse, Phoenix* — https://mlflow.org/articles/datadog-llm-observability-vs-open-source-tools | 24.11.2026 | Vergleich nach Hosting, Aufbewahrung, Preis; Datadog 15 Tage Standard-Retention | Aufbewahrungsfenster ist eine Aussage, kein Detail |
| Rustrak, *Agent traces and conversations* — https://www.greptile.com/grepository/rustrak/rustrak/docs/agent-traces-and-conversations | **ohne Datum im Index** | Guard-Tabelle: Widgets mit verschiedenen Zeitfenstern widersprechen sich; „nur die erste Trace-Seite“ zeigt einen plausiblen, unvollständigen Lauf | Zwei Karten mit verschiedenen Fenstern dürfen sich nicht widersprechen |

**Gebaut: Zeitfenster und Rand des Belegs.** Die Abdeckung sagte bisher *ob* etwas fehlt, aber nicht
*seit wann* sie gilt. Neu in `beleg_abdeckung()` — aus **demselben** Voll-Lesen, `gelesen`/
`db_zeilen`/`gekuerzt` stehen unverändert daneben:

- `beleg_bis` — jüngster Lauf **im Beleg** (aus `manifest.laeufe[].ts`, sonst aus dem Dateinamen),
- `bestand_von` / `bestand_bis` — Spannweite der gelesenen echten Läufe,
- `nach_beleg_anzahl` / `nach_beleg` (max. 20 mit ID, Zeit, Status, Provider) — Läufe **nach** dem Beleg; die Zahl ist vollständig,
- `veraltet`, `alter_s`, `gemessen_um`.

Die Karte zeigt: „Zeitfenster: Beleg endet … (vor 2.4 Std) · gelesener Bestand … bis … · **1 Lauf/Läufe nach dem Beleg** — nicht in ihm enthalten; seine Zahlen sind ein Schnappschuss, kein Stand von jetzt.“ Ohne Nachläufer: „keine Läufe nach dem Beleg — die Zahlen reichen bis zum jüngsten Lauf.“

**Echt gemessen (laufender Kernel)**

| Prüfung | Ergebnis |
|---|---|
| `GET /api/evidence/abdeckung?md=beleg-20261203-042131.md` | `beleg_bis: 2026-12-01 16:30:28`, `bestand_von: 2026-11-30 04:22:24`, `bestand_bis: 2026-12-01 21:04:58`, `nach_beleg_anzahl: 1`, `veraltet: true`, `alter_s: 206396`, `gemessen_um: 2026-12-04 01:50:24`; Nachläufer `f74bee3e…` (running, 21:04:58) |
| unverändert daneben | `gelesen: 1090`, `db_zeilen: 1090`, `gekuerzt: false`, `echt: 20`, `ohne_gate_anzahl: 15`, `bestand_laeufe: 5`, `abgedeckt: 5` |
| `?md=../../etc/passwd` | HTTP 400 |
| getrackter Baum (822 Dateien) vor/nach | `3862526c…` → `3862526c…`, Exit 0 |
| `data/` (33 Dateien) vor/nach | `567770b3…` → `567770b3…`, Exit 0 |
| Block A / Block B | **414 OK** (177,5 s) / **110 OK** (74,4 s) = **524**, kein Drop-out (+4 Tests) |

Neu: `test_the_leaf_ends_before_newer_runs_and_says_so`,
`test_a_leaf_that_reaches_the_newest_run_is_not_stale`,
`test_the_window_after_the_leaf_is_shown_in_the_card`,
`test_a_leaf_without_newer_runs_is_not_called_stale`.

**Nebenbefund (Hygiene, wichtig):** ein Aufräum-`pgrep -f "isaac_core.py"` traf die eigene
Shell-Zeile und beendete die Kommando-Shell (Exit −1). Seither nur noch das enge Muster
`\.venv/bin/python isaac_core\.py` plus `readlink /proc/<pid>/cwd`; der Zombie `31264` (leeres
`cwd`, Parent bereits tot) ist kein laufender Kernel, Port 3004 meldet `000`.

**Bewusst nicht geprüft:** Browser-Optik (Preview verlangt weiter „Sign-in required“) — geprüft
sind Markup im Node-Harness und echte HTTP-Antworten. Die Zeitangaben beziehen sich auf die
**gespeicherten** Zeitstempel (`task_results.ts`, `manifest.laeufe[].ts`), nicht auf
Empfangszeiten; `alter_s` ist die Differenz zur Serveruhr, keine garantierte Wanduhr-Genauigkeit.

### Zyklus 25 · 04.12.2026 · Die Kacheln rechnen sich selbst nach

**Recherche (neu seit Liste Rev 32; Datum = Veröffentlichung im Index, „kein Datum im Index“ heißt genau das)**

| Eintrag | Datum | Kern | Für Isaac |
|---|---|---|---|
| Agentrail, *What belongs on an agent-user dashboard* — https://www.agentrail.co/blog/agent-user-analytics | 12.11.2026 | „Finished plus unfinished equals started … If the tiles don't reconcile, one of them is counting a different unit. Fix that unit before you talk about a trend.“ | Bauauftrag für diesen Zyklus |
| dev.to/arsentev, *Recount your AI agent's report before you act on it* — https://dev.to/arsentev/recount-your-ai-agents-report-before-you-act-on-it-153d | 23.11.2026 | drei Fragen je Behauptung: Formel, Nenner, Zeitraum — dann selbst nachrechnen; vier Urteile; Tool `agentrecount` (MIT) | Form der Gleichungen (Nenner + Zeitraum) |
| Neens, *Eval scores pass, KPI stays flat* — https://neens.ai/learn/agent-kpis-business-outcomes/ | 11.11.2026 | Score und Ergebnis sind verschiedene Messungen; „the coverage behind every number“ und ein Vorher/Nachher je Fix | Abdeckung je Zahl bleibt Pflicht |
| orbytlabs, *Agent Observability: Tracing Actions to Verifiable Outcomes* — https://www.orbytlabs.ai/research/agent-observability | 14.11.2026 | Neun-Achsen-Puls, vier Achsen rot (u. a. „Did the org produce anything“, „Does the record still reproduce“) | Rot muss sichtbar sein, nicht nur grün |
| dsstream, *AI Agent Observability: Traces, Evals and Production Alerts* — https://www.dsstream.com/post/ai-agent-observability | 23.11.2026 | Aufbewahrung ist auch Rechtsfrage: EU AI Act Art. 26(6) sechs Monate für Hochrisiko-Logs (Art. 113: ab 02.12.2027) | Aufbewahrungsfenster bleibt offener Punkt |
| decentralised.news, *AI Agent Observability 2027* — https://decentralised.news/ai-agent-observability-logs-traces-alerts-2027 | 16.11.2026 | Dashboard von Outcomes/Risiko her, Drilldown Metrik → Workflow → Trace → Span → Receipt; Retention-Matrix | Reihenfolge der Karten, später |
| Microsoft waza, *Explore the Dashboard* — https://microsoft.github.io/waza/guides/dashboard-explore | **kein Datum im Index** | sechs KPI-Karten über einer sortierbaren Lauf-Tabelle | Vergleichsbild, kein Bauauftrag |

**Gebaut: `zaehlwerk` — der Abgleich der Kacheln gegen sich selbst.** Die Karte zeigte fünf Zahlen,
deren Zusammenhang der Leser selbst prüfen musste. Neu rechnet `_zaehlwerk()` vier Gleichungen
**aus den angezeigten Zahlen** (keine zweite Lesung des Bestands) und nennt je Gleichung Formel,
Nenner (Bezugseinheit) und Zeitraum:

1. `abgedeckt + fehlt_anzahl = bestand_laeufe` — Nenner: Läufe mit Gate-Event im gelesenen Bestand
2. `bestand_laeufe + ohne_gate_anzahl = echt` — Nenner: echte Läufe ohne Smoke
3. `abgedeckt + nicht_im_bestand = beleg_laeufe` — Nenner: Läufe, die das Manifest nennt
4. `len(fehlt) = min(fehlt_anzahl, 50)` — Nenner: Liste gedeckelt bei `FEHLT_CAP = 50`, die Zahl daneben ist vollständig

`zaehlwerk.stimmig` ist nur wahr, wenn alle vier stimmen; die Karte schreibt „Zählwerk ✓: 5 + 0 = 5 ✓
· 5 + 15 = 20 ✓ · 5 + 0 = 5 ✓ · 0 = min(0, 50) ✓ — 4 Gleichungen aus den angezeigten Zahlen, Zeitraum
…“, bei Abweichung „Zählwerk stimmt nicht ✗“ plus „Nicht stimmig: <Gleichung> — eine Kachel zählt
eine andere Einheit.“ Die Ehrlichkeitszahlen (`gelesen`, `db_zeilen`, `gekuerzt`, `cap`) und das
Zeitfenster bleiben unverändert daneben stehen.

**Echt gemessen (laufender Kernel)**

| Prüfung | Ergebnis |
|---|---|
| `GET /api/evidence/abdeckung?md=beleg-20261203-042131.md` | `zaehlwerk.stimmig: true`, `geprueft: 4`, `quelle: "angezeigte Zahlen dieses Blattes"`; Gleichungen `5 + 0 = 5 ✓`, `5 + 15 = 20 ✓`, `5 + 0 = 5 ✓`, `0 = min(0, 50) ✓` |
| Kacheln unverändert | `gelesen: 1090`, `db_zeilen: 1090`, `gekuerzt: false`, `echt: 20`, `ohne_gate_anzahl: 15`, `bestand_laeufe: 5`, `abgedeckt: 5`, `fehlt_cap: 50`, `beleg_bis: 2026-12-01 16:30:28`, `bestand_bis: 2026-12-01 21:04:58`, `nach_beleg_anzahl: 1`, `veraltet: true` |
| `?md=../../etc/passwd` | HTTP 400 |
| getrackter Baum (822 Dateien) vor/nach | `e4046355…` → `e4046355…`, Exit 0 |
| `data/` (33 Dateien) vor/nach | `694ec605…` → `694ec605…`, Exit 0 |
| Block A / Block B | **418 OK** (190,8 s) / **110 OK** (78,2 s) = **528**, kein Drop-out (+4 Tests) |

Neu: `test_the_counting_works_reconciles_the_tiles`,
`test_a_broken_count_is_caught_by_the_works_check` (beweist, dass der Abgleich **nicht** vakuum-grün
ist: eine falsche Kachel liefert `stimmig: false` und nennt genau die eine gebrochene Gleichung),
`test_the_counting_works_is_shown_in_the_card`,
`test_a_broken_counting_works_is_spoken_out_in_the_card`.

**Bewusst nicht geprüft:** Browser-Optik (Preview verlangt weiter „Sign-in required“) — geprüft sind
Markup im Node-Harness und echte HTTP-Antworten. Das Zählwerk prüft die **Arithmetik der Karte**,
nicht die Wahrheit der Daten: stimmt die Lesung falsch, stimmen die Gleichungen trotzdem — genau
deshalb bleiben `gelesen`, `db_zeilen` und `gekuerzt` daneben stehen.

### Zyklus 26 · 04.12.2026 · Die schwächste Prüfung steht oben

**Recherche (neu seit Liste Rev 34; Datum = Veröffentlichung im Index, „kein Datum im Index“ heißt genau das)**

| Eintrag | Datum | Kern | Für Isaac |
|---|---|---|---|
| Dash0, *Analyze Eval Results* (Docs) — https://www.dash0.com/docs/dash0/ai/observability/evals/analyze-eval-results | **kein Datum im Index** | im Span-Sidebar „one card per eval, with failing evals first“; Filter in der URL, leerer Zustand je Zeitfenster | Bauauftrag dieses Zyklus (Reihenfolge) |
| Dash0, *Get alerted when your evals get worse* — https://www.dash0.com/changelog/get-alerted-when-your-evals-get-worse | 19.11.2026 | Eval-Ergebnisse als Metriken, Alarm erst ab 20 Urteilen im 1-h-Fenster („so a few early verdicts don't page you“) | Schwellen statt Einzelbefund — später |
| Kuaray Tech, *AI Agent Observability: What to Log in Production* — https://www.kuaray.tech/en/articles/ai-agent-observability-in-production | 30.11.2026 | Feldtabelle je Frage (`guardrail_outcome`, `tool_result_shape`, `terminal_status`, `human_override`); „steps per completed task“ neben Erfolgsrate | Feldnamen als Prüfliste, kein Bau |
| ericmjl, *Agent observability is a lifecycle, not a dashboard* — https://ericmjl.github.io/autolearn-knowledge-graph/Evergreen-Notes/agent-observability-is-a-lifecycle-not-a-dashboard | 27.11.2026 | „Read the component metrics, not the average“; Sampling/Redaktion/Aufbewahrung vor dem Start entscheiden | bestätigt Komponenten- statt Durchschnittssicht |
| evalship, *LLM observability and evaluation tools, sorted by the job they do* — https://evalship.com/articles/llm-observability-and-evaluation-tools | 26.11.2026 | 19 Tools vor dem Merge; in fünf öffentlichen Repos fiel ein bestandener Eval im nächsten Lauf ~1 zu 40 durch | Rauschen ist normal — ein Lauf beweist wenig |
| revos.ai, *AI Agent Evaluation: How Teams Write Evals in 2026* — https://www.revos.ai/blog/ai-agent-evaluation | 25.11.2026 | drei Versuche je Fall, `pass^k`; Regressionsset blockiert, Fähigkeitsset nicht | später: Wiederholungen im Beleg |
| IoT Digital Twin PLM, *How to Gate AI Agent Releases with Eval Checks* — https://iotdigitaltwinplm.com/how-to-gate-ai-agent-releases-with-evals-cloudwatch-omni-agent-experiments-2026 | 02.12.2026 | Gate-Matrix: Wilson-Untergrenze, McNemar, `pass^k`, Judge-Kalibrierung | Vergleichsbild für ein späteres Gate |
| theagenticcpo, *AI Agent Observability Stack* — https://theagenticcpo.ai/essays/the-agent-observability-stack/ | 23.11.2026 | sechs Schichten, „observability agent, read-only with nightly findings“, jeder bestätigte Befund wird ein Eval-Fall | read-only + Befund → Fall |
| ClawSweeper, *Agent operational metrics* (Docs) — https://clawsweeper.bot/agent-performance-metrics.html | **kein Datum im Index** | Seiten-Eigentümerschaft je Diagramm, „observer-only and never changes queue admission“ | bestätigt die read-only-Grenze |

**Gebaut: Rangfolge der Prüfungen — fehlgeschlagene zuerst, nach Schwere.** `pruefe_beleg()` gab die
elf Prüfungen in Schema-Reihenfolge zurück; ein Leser musste die eine rote Zeile zwischen zehn
grünen suchen. Neu:

- `CHECK_SCHWERE` — Gewicht 1–5 je Prüfung (5: `md_sha256`, `kette`, `signatur`, `identitaet`;
  4: `zeitanker`, `kette_gegen_kennzahlen`; 3: `server_abgleich`, `zahlen_blatt_manifest`,
  `herkunft_reihe`; 2: `schema`, `bytes`). **Die Schwere ist eine Bewertung dieses Repos, keine
  Messung** — unbekannte Prüfungen bekommen 1 und fallen nicht stillschweigend nach hinten.
- `_rangfolge()` liefert alle Prüfungen (keine Obergrenze, nichts abgeschnitten), sortiert
  fehlgeschlagene zuerst, dann nach Schwere; dazu `schwaechste`, `schwaechste_schwere`,
  `anzahl_geprueft`, `anzahl_offen`.
- Die Prüfstand-Karte zeigt „Schwächste Prüfung: md_sha256 (Schwere 5) — 2 von 10 Prüfungen offen,
  fehlgeschlagene zuerst“ bzw. „Keine Abweichung — alle N Prüfungen bestanden, nach Schwere
  sortiert“ und stellt die Tabelle in dieser Reihenfolge dar.

**Echt gemessen (laufender Kernel)**

| Prüfung | Ergebnis |
|---|---|
| `POST /api/evidence/pruefen` mit `beleg-20261203-042131.md` | `ok: true`, `anzahl_geprueft: 10`, `anzahl_offen: 0`, `schwaechste: null`; erste Zeilen: `identitaet` (5), `kette` (5), `md_sha256` (5), `signatur` (5) — nach Schwere, alle ✓ |
| zweiter Kernel mit `ISAAC_EVIDENCE_DIR=/tmp/ev26` und **einem angehängten Leerzeichen** im Blatt | `ok: false`, `anzahl_offen: 2`, `schwaechste: md_sha256` (Schwere 5); Reihenfolge `md_sha256` ✗ (Datei `0a6f2444…` · Manifest `b101f701…`), `bytes` ✗ (4 971 B vs. 4 970 B), dann die bestandenen nach Schwere |
| `GET /api/evidence/abdeckung?md=beleg-20261203-042131.md` (unverändert) | `gelesen: 1090`, `db_zeilen: 1090`, `gekuerzt: false`, `bestand_laeufe: 5`, `abgedeckt: 5`, `echt: 20`, `ohne_gate_anzahl: 15`, `beleg_bis: 2026-12-01 16:30:28`, `bestand_bis: 2026-12-01 21:04:58`, `nach_beleg_anzahl: 1`; `zaehlwerk.stimmig: true` |
| Pfad-Ausbruch | `GET …?md=../../etc/passwd` → **400**, `POST /api/evidence/pruefen` mit `../../etc/passwd` → **400** |
| getrackter Baum (822 Dateien) vor/nach | `a3a4fc63…` → `a3a4fc63…`, Exit 0 |
| `data/` vor/nach (in diesem Zyklus) | `5c41f8ef…` → `5c41f8ef…` (31 Dateien; zwei Dateien weniger als in Zyklus 25 — der Kernel hat beim Lauf aufgeräumt, nicht dieser Commit: `git status` führt `data/` nicht) |
| Block A / Block B | **422 OK** (202,2 s) / **110 OK** (74,8 s) = **532**, kein Drop-out (+4 Tests) |

Neu: `test_the_failed_check_comes_first_and_is_named`,
`test_a_broken_check_moves_to_the_top_with_its_severity` (die Schwere-Ordnung wird direkt gegen
`_rangfolge` geprüft, inkl. unbekannter Prüfung mit Schwere 1),
`test_the_weakest_check_is_named_in_the_panel`, `test_a_clean_pair_says_no_check_is_open`.
Zwei eigene Testerwartungen waren zuerst falsch (Sortierung bei Gleichstand alphabetisch; das
Testpaar hat 10 statt 11 Prüfungen, weil `server_abgleich` nur mit `expected_persisted` läuft) —
korrigiert wurden die Erwartungen, nicht der Code.

**Bewusst nicht geprüft:** Browser-Optik (Preview verlangt weiter „Sign-in required“) — geprüft sind
Markup im Node-Harness und echte HTTP-Antworten. Die Schwere-Gewichte sind eine Setzung dieses
Repos; sie ändern die Reihenfolge, nicht das Urteil (`ok` bleibt `verify_pair()`).

**Nebenbefund (Hygiene):** ein `pgrep -f` mit dem Muster traf erneut die eigene Kommando-Zeile
(Exit −1, kein Schaden). Ab jetzt ausschließlich `pgrep -f "^\.venv/bin/python isaac_core\.py$"`
(verankert) plus `readlink /proc/<pid>/cwd`.

### Zyklus 27 · 04.12.2026 · Wie lange ein Beleg gilt

**Recherche (neu seit Liste Rev 35; Datum = Veröffentlichung im Index, „kein Datum im Index“ heißt genau das)**

| Eintrag | Datum | Kern | Für Isaac |
|---|---|---|---|
| Grafana Cloud, *Data handling and privacy — Agent Observability* — https://grafana.com/docs/grafana-cloud/observe-and-act/agent-observability/privacy-and-access/privacy | **kein Datum im Index** | 30 Tage Standard, min. 14, länger in 30-Tage-Schritten bis 1 Jahr; „Retention changes aren't retroactive“ | Fenster ist eine Zahl mit Grenzen, nicht „unbegrenzt“ |
| Laminar, *AI Agent Audit Trail* — https://laminar.sh/article/ai-agent-audit-trail | 19.11.2026 | 7 Tage Free / 30 Tage Starter / 6 Monate Pro; das Audit-Log **protokolliert Löschung**, bewahrt den Trace nicht | Löschen ist ein Ereignis, das sichtbar bleiben muss |
| Google Cloud, *Observability overview — Gemini Enterprise Agent Platform* — https://docs.cloud.google.com/gemini-enterprise-agent-platform/optimize/observability/overview | 01.12.2026 | Audit-Logs unveränderlich; `_Required`-Bucket 400 Tage fest, Standard-Bucket 30 Tage | zwei Klassen: unveränderlich vs. rollierend |
| dev.to/windwhisperboren33, *Nightly Pipeline Evidence* — https://dev.to/windwhisperboren33/nightly-pipeline-evidence-a-guide-to-metrics-dashboard-creation-tradeoffs-3nf9 | 02.12.2026 | Erfolgsdetails nach drei Nächten unvollständig, nach dreißig abgelaufen; „Accept that investigative limit“ | genau Isaacs Fall: der Beleg ist ein Ausschnitt mit Verfallsdatum |
| nimitsolanki, *Observability and tracing for AI agents* — https://nimitsolanki.com/skills/observability-and-tracing.html | 02.12.2026 | „delete them on a schedule“, Redaktion vor dem Speichern, Traces über Business-IDs auffindbar | Plan statt Zufall |
| OpenObserve, *Open-Source SIEM vs Log Management* — https://openobserve.ai/blog/open-source-siem | 01.12.2026 | Aufbewahrung **je Stream**: Audit/Auth ein Jahr, Debug eine Woche | ein Fenster für alle ist zu grob |
| uvik.net, *AI Agent Observability for Production Tool Calls* — https://uvik.net/blog/ai-agent-observability/ | 21.11.2026 (Stand 02.12.2026) | „A tracing dashboard by itself is not proof that a task completed“; ausgewählte Diagnose-Traces unter Zugriffskontrolle behalten | bestätigt die Linie |
| vdf.ai, *AI Agent Audit Trail: What to Log and How Long to Keep It* — https://vdf.ai/blog/ai-agent-audit-trail | 06.11.2026 | EU AI Act Art. 19/26(6): mindestens sechs Monate, Annex III ab 02.12.2027 | später: Rechtsfenster ≠ Standardfenster |
| gravity.fast, *AI Agent Audit Trails 2026* — https://gravity.fast/blog/ai-agent-audit-trails/ | 21.05.2026 | Aufbewahrung folgt der strengsten Regel; Manipulationsschutz braucht append-only plus Hash-Kette | Isaacs Kette erfüllt den zweiten Teil |

**Gebaut: Aufbewahrungsfenster je Beleg.** Der Prüfstand sagte, *ob* ein Beleg unversehrt ist, aber nie,
*wie alt* er ist und ob er noch als aktuell gilt. Neu `aufbewahrung()` plus Route
`GET /api/evidence/aufbewahrung?tage=`:

- Fenster-Vorgabe `AUFBEWAHRUNG_TAGE = 30` — **Setzung dieses Repos**, keine Messung und keine
  Nutzerentscheidung; jeder Aufruf kann `tage` übergeben (1…3650), ungültige Werte sind **400**,
  keine stille Korrektur.
- Gelesen wird das Belegverzeichnis bis `AUFBEWAHRUNG_SCAN = 10 000` Paare; greift die Obergrenze,
  steht `gekuerzt: true` samt `geprueft` und `hinweis` in der Antwort.
- Vollständige Zahlen: `geprueft`, `im_fenster`, `ausserhalb`, `ohne_datum`, `aeltester_tage`,
  `juengster_tage`; die Liste ist auf `AUFBEWAHRUNG_LISTE = 50` gekürzt und sagt das
  (`liste_gekuerzt`), die Zahlen daneben bleiben vollständig.
- Belege ohne lesbaren Zeitstempel werden als `ohne_datum` gezählt, **nicht** mit „heute“ ersetzt.
- Karte im Prüfstand: Knopf „Aufbewahrung prüfen“, Badge „N Beleg(e) älter als das Fenster“ bzw.
  „alle Belege im Fenster“, darunter „Geprüft: N Belege — gelesen bis zur Obergrenze 10 000, nicht
  gekürzt; ältester … Tag(e), jüngster … Tag(e)“ und die Namen der hinausgealterten Belege.

**Echt gemessen (laufender Kernel)**

| Prüfung | Ergebnis |
|---|---|
| `GET /api/evidence/aufbewahrung` | `ok: true`, `fenster_tage: 30`, `vorgabe: 30`, `vorgabe_ist_setzung: true`, `geprueft: 20`, `scan: 10000`, `gekuerzt: false`, `hinweis: null`, `im_fenster: 20`, `ausserhalb: 0`, `ohne_datum: 0`, `aeltester_tage: 2`, `juengster_tage: 0`, `liste_obergrenze: 50`, `liste_gekuerzt: false`; 20 Einträge mit Namen und Alter |
| `?tage=1` (Fenster greift wirklich) | `im_fenster: 5`, `ausserhalb: 15`, `geprueft: 20` — dieselben 20 Belege, andere Grenze |
| `?tage=0` / `?tage=abc` | **400** / **400** |
| Zusagen unverändert | `abdeckung`: `gelesen: 1090`, `db_zeilen: 1090`, `gekuerzt: false`, `beleg_bis: 2026-12-01 16:30:28`, `bestand_bis: 2026-12-01 21:04:58`, `nach_beleg_anzahl: 1`, `ohne_gate_anzahl: 15`, `echt: 20`, `zaehlwerk.stimmig: true`; `pruefen`: `ok: true`, `anzahl_geprueft: 10`, `anzahl_offen: 0`, `schwaechste: null`; `?md=../../etc/passwd` → **400** |
| getrackter Baum (822 Dateien) vor/nach | `72ba641f…` → `72ba641f…`, Exit 0 |
| `data/` (33 Dateien) vor/nach | `44671c18…` → `44671c18…`, Exit 0 |
| Block A / Block B | **428 OK** (217,2 s) / **110 OK** (77,7 s) = **538**, kein Drop-out (+6 Tests) |

Neu: `test_the_retention_window_counts_the_pairs`, `test_an_old_leaf_falls_out_of_the_window`,
`test_a_bad_window_is_refused_instead_of_corrected`, `test_a_small_scan_is_named_as_cut`,
`test_the_retention_card_names_the_old_leaf`, `test_a_retention_card_without_old_leaves_says_so`.
Ein Fehlversuch war echt: die Karte wurde im Harness nicht gerendert, weil `HARNESS_JS` den neuen
Payload-Schlüssel nicht kannte — der Harness übergibt jetzt `aufbewahrung` wie `abdeckung`.

**Bewusst nicht geprüft:** Browser-Optik (Preview verlangt weiter „Sign-in required“) — geprüft sind
Markup im Node-Harness und echte HTTP-Antworten. Die 30 Tage sind eine Vorgabe, kein Rechtsfenster;
die EU-AI-Act-Sechs-Monats-Regel (Art. 26(6), ab 02.12.2027 für Annex III) ist bewusst **nicht**
eingebaut, weil sie vom Risikoregime abhängt — das ist eine Nutzerentscheidung.

### Zyklus 28 · 04.12.2026 · `done` ist eine Behauptung, kein Beleg

**Recherche (neu seit Liste Rev 36; Datum = Veröffentlichung im Index, „kein Datum im Index“ heißt genau das)**

| Eintrag | Datum | Kern | Für Isaac |
|---|---|---|---|
| Gritsa, *How to catch an AI agent that says it did work it didn't do* — https://gritsa.com/blog/2026/11/25/check-the-agents-claim-against-its-tool-log | 25.11.2026 | „Treat an agent’s report as a claim, and check it against the record of what the agent actually did.“ Der Bericht war flüssig, die Arbeit fand nicht statt | Bauauftrag dieses Zyklus |
| Sentrial, *How to detect false completion in AI agents* — https://www.sentrial.com/blog/false-completion-action-evidence | 01.11.2026 (aktualisiert 09.11.2026) | „A successful model response, tool invocation, or HTTP status does not by itself prove that the user’s task was completed.“ | Abschluss ≠ Erfolgsbeleg |
| arXiv 2610.29609, *Who Verifies the Agent’s Success Claim?* — https://arxiv.org/html/2610.29609 | 21.10.2026 | `report–trace auditing`: Behauptung gegen unabhängig aufgezeichneten Trace; „dangerous misreport“ = Erfolgsaussage, die der Trace nicht stützt; ohne Selbstbericht steigt die Trefferquote um 43,4 pp | Die eigene Aussage ist kein Beleg, auch nicht als Text |
| arXiv 2611.10063v1, *Done Is Not Correct* — https://arxiv.org/html/2611.10063v1 | 06.11.2026 | „unverified claiming“ 18,3 % stille Fehlerrate gegenüber 4,0 % / 4,5 % bei verifizierten Konfigurationen | Der Unterschied ist die Prüfung, nicht das Modell |
| Cygnux Labs, *Done Is a Claim, Not a Fact* — https://cygnuxlabs.com/research/done-is-a-claim | 03.11.2026 | Nach Host-Aufzeichnung ist das „done“ falsch; unterschieden wird *wrong* von *lying* | Urteil ohne Absichtszuschreibung |
| dev.to/solokitstudio, *Your agent said it sent the email. Did it?* — https://dev.to/solokitstudio/your-agent-said-it-sent-the-email-did-it-checking-claims-against-tool-receipts-4o0b | 29.10.2026 | Claims gegen Receipts diffen, Evidenz **benoten**; HTTP 202 heißt „accepted“, nicht „sent“ | Notenstufen statt Ja/Nein |
| Antigravity Lab, *When an Agent Says the Integration Is Done* — https://antigravitylab.net/en/articles/integrations/agent-integration-claims-manifest-independent-verifier | 19.11.2026 | `claims.json` plus ein **getrenntes** Prüfskript für Dateien, Commits, Kommandos, Endpunkte | Prüfer getrennt vom Behauptenden |
| Agnost, *How to catch an AI agent saying it completed a task when the tool call actually failed* — https://agnost.ai/blog/detect-ai-agent-false-success | 07.10.2026 | „Missing telemetry means unknown“; Alarm auf die Quote nicht gestützter Behauptungen, Abdeckung daneben | „unknown“ ist ein eigener Zustand, keine 0 |
| Jon Roosevelt, *Claims Are Not Evidence* — https://jonroosevelt.com/blog/claims-are-not-evidence-building-a-supervisor-that-disbelieves-its-workers | 22.09.2026 | Definition of Done als deterministische Empfänge; ein fehlgeschlagener Check heißt nicht fertig, „no matter how eloquent“ | Prüfliste statt Erzählung |
| Martinelli, *Hooks That Stop the Agent From Claiming „Done“* — https://martinelli.ch/hooks-that-stop-the-agent-from-claiming-done | 08.10.2026 | „Done“ sind **zwei** Behauptungen: die Checks liefen grün (Eigenschaft der Sitzung) und die Spezifikation ist erfüllt | Zwei Behauptungen, zwei Belege |

**Gebaut: Behauptung je Lauf gegen Beleg.** Der Prüfstand sagte bisher, ob ein *Beleg* vollständig,
frisch und unversehrt ist — nie, ob der einzelne *Lauf* das, was er behauptet, auch belegen kann.
Neu `behauptung()` plus Route `GET /api/evidence/behauptung?limit=`:

- **Zwei Quellen für eine Behauptung, und jede Antwort nennt sie:** ein gespeicherter Abschlussstatus
  `done` aus `audit.jsonl`, **oder** die Ergebniszeile in `task_results`, die der Executor am Ende
  eines Laufs schreibt (`save_task_result`). Fehlt der Abschlussstatus und existiert nur die Zeile,
  ist das ein **Widerspruch** — er wird als `widerspruch` benannt, nicht zu „fertig“ geglättet.
- **Urteile R1–R4, ausdrücklich als Setzung markiert** (`regeln_sind_setzung`): R1 `belegt` (Behauptung
  + mindestens eine erlaubte Gate-Entscheidung im selben Lauf), R2 `fraglich` (Behauptung, aber jede
  gespeicherte Prüfung verweigert), R3 `nicht_belegbar` (Behauptung ohne Gate-Event), R4
  `ohne_behauptung` (gespeicherter Abschluss, der keinen Erfolg behauptet). Die Reihenfolge der Liste
  — das Unbequeme zuerst — ist ebenfalls eine Setzung (`reihenfolge_ist_setzung`).
- **Vollständigkeit:** gelesen wird der ganze Bestand bis `ABDECKUNG_MAX = 50 000`; greift die Grenze,
  steht `gekuerzt` samt `gelesen`/`db_zeilen`/`hinweis` da. Die Liste ist auf `limit` gekürzt
  (`liste_gekuerzt`, Vorgabe 50), die vollständigen Zahlen (`laeufe`, `mit_behauptung`, `belegt`,
  `fraglich`, `nicht_belegbar`, `ohne_behauptung`) stehen daneben.
- **Kein Nenner, keine Quote:** ohne Behauptung ist `quote_belegt` `null`, nicht `0,0`; `quote_nenner`
  sagt, worauf sich die Quote bezieht („Läufe mit Behauptung — nicht alle Läufe“).
- **Abgleich der eigenen Zahlen** (3 Gleichungen: `belegt + fraglich + nicht_belegbar = mit Behauptung`,
  `mit + ohne = Läufe`, `len(Liste) = min(Anzahl, Obergrenze)`), `abgleich.stimmig`.
- Karte im Prüfstand: Knopf „Behauptungen prüfen“, Badge „N fraglich · M nicht belegbar“, Tabelle je
  Lauf (Urteil, `erlaubt/prüfungen`, Regel **und** Behauptungsquelle, Widerspruch fett), darunter die
  Widerspruchszeile mit beiden Quellenzahlen. Ungültige `limit`-Werte sind **400**, keine stille
  Korrektur.

**Echt gemessen (laufender Kernel, PID 31038, `/` und `/healthz` je 200)**

| Prüfung | Ergebnis |
|---|---|
| `GET /api/evidence/behauptung` | `laeufe: 20`, `mit_behauptung: 20`, `belegt: 0`, `fraglich: 5`, `nicht_belegbar: 15`, `ohne_behauptung: 0`, `quote_belegt: 0.0`, `quote_nenner: „Läufe mit Behauptung — nicht alle Läufe“`, `widerspruch_anzahl: 20`, `behauptung_quellen: {"audit": 0, "task_results": 20}`, `gelesen: 1090`, `db_zeilen: 1090`, `gekuerzt: false`, `bestand_von: 2026-11-30 04:22:24`, `bestand_bis: 2026-12-01 21:04:58`, `abgleich.stimmig: true` (`20 = 20`, `20 = 20`, `20 = 20`) |
| je Lauf | 5 × `fraglich` R2 mit `0/3` (`087b5aa2`, `8ad93051`, `22479fbc`, `9468fe11`, `9213e809`), 15 × `nicht_belegbar` R3 mit `0/0`; **alle 20** mit `widerspruch: true` und `behauptung_quelle: „task_results-Zeile (Audit-Status: running)“` |
| `?limit=3` (Kürzung greift) | `liste_gekuerzt: true`, `liste_obergrenze: 3`, 3 Einträge, `laeufe: 20` unverändert; Abgleich `3 = 3` ✓ |
| `?limit=0` / `?limit=abc` / `?limit=1000` | **400** / **400** / **400** („Liste muss zwischen 1 und 500 Einträgen liegen“) |
| Zusagen unverändert | `abdeckung`: `echt: 20`, `bestand_laeufe: 5`, `abgedeckt: 5`, `ohne_gate_anzahl: 15`, `gelesen: 1090`, `db_zeilen: 1090`, `gekuerzt: false`, `beleg_bis: 2026-12-01 16:30:28`, `bestand_bis: 2026-12-01 21:04:58`, `nach_beleg_anzahl: 1`, `zaehlwerk.stimmig: true`; `aufbewahrung`: `geprueft: 20`, `im_fenster: 20`, `ausserhalb: 0`, `aeltester_tage: 2`, `vorgabe: 30`; `pruefen`: `ok: true`, `anzahl_geprueft: 10`, `anzahl_offen: 0`, `schwaechste: null`; `?md=../../etc/passwd` → **400** |
| `node --check` (Inline-Skript) | OK, 158 489 Zeichen |
| getrackter Baum (822 Dateien) | **Reihenfolge-Fehler in diesem Zyklus:** der Vorher-Stand wurde erst **nach** den Code-Änderungen erfasst (`0c4167ac…`), nicht davor — ein Hash „vor diesem Zyklus“ existiert deshalb nicht. Verglichen wurde `0c4167ac…` gegen jetzt `b502a8e7…`: 4 Befunde, alle gewollt — `dashboard.html`, `monitor_evidence.py`, `tests_dashboard_render.py`, dieses Log. `monitor_server.py` (Route + Import) lag schon im Basisstand |
| `data/` (33 Dateien) | vor dem Start `44671c18…` → nach dem Kernelstart `da66e0c5…` (nur `audit.jsonl`, `background_state.json`, `decay_state.json` — Boot-Schreibvorgänge des Kernels, kein Test-, kein Code-Effekt) → nach **beiden** Blöcken unverändert `da66e0c5…`, Exit 0 |
| Block A / Block B | **436 OK** (245,2 s) / **110 OK** (91,1 s) = **546**, kein Drop-out (+8 Tests) |

Neu: `test_every_done_run_is_judged_against_its_own_evidence`,
`test_a_result_row_without_closed_status_is_a_claim_and_a_contradiction`,
`test_a_failed_run_makes_no_success_claim`, `test_a_cut_claim_list_names_the_complete_numbers`,
`test_a_bad_list_size_is_refused_instead_of_corrected`,
`test_a_truncated_bestand_is_named_in_the_claim_check`,
`test_the_claim_card_puts_the_doubtful_run_first`, `test_a_claim_check_error_is_spoken_out`.
Zwei eigene Fehler dabei: eine Ersetzung ohne Zeilenumbruch zog den Rumpf von
`test_a_small_scan_is_named_as_cut` in die `def`-Zeile (`IndentationError`, sofort gesehen), und die
Regel R5 („kein Abschluss gespeichert“) war unerreichbar, weil jede Zeile dieser Schicht aus
`task_results` kommt — R5 wurde entfernt, statt einen toten Zweig zu führen.

**Der Befund ist unangenehmer als der Bauauftrag.** Der Bauauftrag lautete „`done` heißt nicht belegt“.
Der laufende Kernel antwortet: **für die 20 echten Läufe ist nicht einmal `done` gespeichert.** Der
letzte `task`-Status lautet bei allen 20 `running`, obwohl die Ergebniszeile in `task_results` steht —
also 20 von 20 Widersprüche. Deshalb kommt keine Behauptung aus `audit` (`behauptung_quellen.audit: 0`).
Die fünf Läufe, die das Gate erreicht haben, wurden **dreimal von dreimal** verweigert und sind damit
`fraglich`, nicht `belegt`; die übrigen 15 sind ohne Gate-Event strukturell `nicht_belegbar`. In
Summe: **0 von 20 Behauptungen belegt, Quote 0,0 %** — nicht weil die Prüfung streng wäre, sondern
weil kein Lauf eine erlaubte Gate-Entscheidung besitzt.

**Bewusst nicht geprüft:** Browser-Optik (Preview verlangt weiter „Sign-in required“) — geprüft sind
Markup im Node-Harness und echte HTTP-Antworten. **R1 (`belegt`) ist im echten Bestand nicht belegt,
nur im Test** (dort mit einer erlaubten Entscheidung geprüft) — das steht hier, statt die Regel als
erledigt zu führen. Die Regeln R1–R4 sind eine Setzung dieses Repos, keine Messung und keine Norm;
`widerspruch` behauptet keinen Betrug, sondern nur, dass zwei gespeicherte Aussagen nicht
zusammenpassen. Der Status je Lauf (`running` trotz Ergebniszeile) ist Kernel-/Owner-Thema
(Trace je Lauf, Abschlussstatus persistieren) und wurde **nicht** angefasst.

### Zyklus 29 · 04.12.2026 · Ein Bericht, den ein anderes Programm lesen kann

**Recherche (neu seit Liste Rev 38; Datum = Veröffentlichung im Index, „kein Datum im Index“ heißt genau das)**

| Eintrag | Datum | Kern | Für Isaac |
|---|---|---|---|
| eunomia AgentSight, *Report export snapshot schema* — https://eunomia.dev/agentsight/snapshot-schema/ | 05.08.2026 | `schema_version` steht **vor** allem anderen, Leser lehnen unbekannte Versionen ab und ignorieren unbekannte Felder; nullable Felder werden als `null` **ausgegeben**, Arrays als leere Arrays; `generated_at` in RFC 3339 | Schema-Kennung zuerst — direkt übernommen |
| ss-global-group, *Agent Decision Trace Schema* — https://ss-global-group.com/materials/agent-decision-trace-schema/ | 30.10.2026 | „A null value means UNKNOWN for the nullable fields. The literal value ’unknown’ serves that purpose in status fields. A populated field remains a claim until its referenced evidence is checked.“ | `behauptung: null` statt `false`; „Behauptung“ bleibt zitiert |
| microsoft/waza, *EVIDENCE-STATES.md* — https://github.com/microsoft/waza/blob/main/docs/EVIDENCE-STATES.md | **kein Datum im Index** | Zustände `present` / `unavailable` / `incomplete` / `redacted` / `conflicting`; „A passing grader verdict is independent of evidence completeness“ | `nicht_belegbar` ≠ „schlecht“, `conflicting` = Widerspruch |
| sciagent-ai/sciagent-cli, *provenance_log_schema.md* — https://github.com/sciagent-ai/sciagent-cli/blob/main/docs/provenance_log_schema.md | **kein Datum im Index** | JSONL je Session: `claim`-Objekt, `verdict` ∈ `verified`/`refuted`/`insufficient`/`warning`, `evidence` | `insufficient` ist die Vorlage für `nicht_belegbar` |
| arXiv 2608.18398, *LEDGER: Claim-to-Evidence Trace Graphs* — https://arxiv.org/html/2608.18398 | 19.08.2026 | Claims werden mit `support`-Kanten an Aktionen, Artefakte und Checks gebunden; „visibility alone still leaves reviewers to reconstruct“ | je Lauf Behauptung **und** Regel/Quelle, nicht nur Ereignisse |
| wasmagent, *AEP Schema Contract* — https://wasmagent.github.io/wasmagent-js/aep-contract | **kein Datum im Index** | Notengrade mit `unknown` als eigener Wert; „floor … MUST NOT round up“ | nicht aufrunden: `belegt` nur mit erlaubter Entscheidung |
| shakacode/agent-workflows, *execution-provenance-schema* — https://github.com/shakacode/agent-workflows/blob/main/docs/execution-provenance-schema.md | **kein Datum im Index** | schmaler Receipt mit `schema: execution-provenance-v0`, fehlende Werte als `UNKNOWN` statt geschätzt | Version im Namen, nichts auffüllen |
| fireflyframework/firefly-forge, *run-evidence.md* — https://github.com/fireflyframework/firefly-forge/blob/main/docs/run-evidence.md | **kein Datum im Index** | „Unknown fields, invalid types … return a fixed invalid_query tool result … must not be treated as an empty page.“ | `limit=abc` ist ein Fehler, keine leere Liste |
| Agent Evidence (limecloud), *Specification* — https://limecloud.github.io/agentevidence/en/specification | **kein Datum im Index** | Evidence-Pack mit `claims`, `sources`, `support_edges`, `verification_results`, `completeness` | Bericht trägt Urteile **und** Abdeckung |
| GitHub Agentic Workflows, *ledger replay* — https://github.github.io/gh-aw/reference/ledger-replay/ | **kein Datum im Index** | „Notes are reusable hints, not authoritative facts“; jede Stimme ist ein unveränderlicher Datensatz | Urteile sind Aussagen über Daten, kein Ersatz für sie |

**Gebaut: `GET /api/evidence/report` — ein Bericht mit Schema-Kennung und unknown-Warteschlange.**

- **Schema zuerst, ablehnbar:** `schema: "isaac-evidence-report/1"`, `version: 1`, dazu `schema_regel` („Leser prüfen `schema`/`version` zuerst und lehnen unbekannte Versionen ab; unbekannte Felder ignorieren sie“).
- **Je Lauf** (`zeilen[]`): `id`, `erstellt`, `status`, `behauptung` (`true`/`false`/`null`), `behauptung_quelle`, `urteil`, `regel`, `erlaubt`/`pruefungen`/`verweigert`, `widerspruch`, `quelle` (Datensatz) und `trace_quelle` (`audit.jsonl` oder `null`). Kein Feld wird erfunden: was nicht gespeichert ist, steht als `null`.
- **Ausdrückliche unknown-Warteschlange** (`unknown`): `anzahl`, `bedeutung`, `laeufe[]` mit `id`, `status`, `behauptung` (`null`), `regel` (`null`), `behauptung_quelle`. Ein gespeicherter Status, den dieses Repo nicht deutet (Vokabular: `created`/`running`/`tool_result`/`done` plus die Abschlussmenge), erzeugt **kein** Urteil, sondern einen Eintrag hier — samt eigenem Satz und ohne Obergrenze in der Zahl.
- **Drei selbst nachgerechnete Gleichungen** mit `stimmig`-Flag: `belegt + fraglich + nicht_belegbar = mit Behauptung`, `unknown_anzahl = Zeilen ohne Regel`, `belegt + fraglich + nicht_belegbar + unbekannt + ohne Behauptung = Läufe`. Jede nennt Nenner und Zeitraum.
- **Vollständigkeit:** `bestand {laeufe, gelesen, db_zeilen, cap, gekuerzt, hinweis, bestand_von, bestand_bis}`, Liste auf `limit` gekürzt (`liste_gekuerzt`), Quote `null` ohne Nenner (`quote_nenner` benennt den Bezug), `?limit=0|abc|1000` → **400** mit Grund, keine stille Korrektur.
- **Im Betrieb und im Test derselbe Handler:** `evidence_report_handler` steht auf Modulebene, die Route registriert ihn; kein zweiter Prüfpfad.
- Karte im Prüfstand: Knopf „Bericht laden“, Badge mit Schema-Kennung, Kennzahlen je Urteil, unknown-Tabelle, Gleichungen mit ✓/✗, Widerspruchszeile, Bestandszeile. Ist die Warteschlange leer, sagt die Karte **warum** („nicht, weil sie nicht geprüft würde“).

**Echt gemessen (laufender Kernel, PID 8144, `/` und `/healthz` je 200)**

| Prüfung | Ergebnis |
|---|---|
| `GET /api/evidence/report` | **HTTP 200**, `schema isaac-evidence-report/1`, `version 1`, `bestand {laeufe 23, gelesen 1093, db_zeilen 1093, cap 50000, gekuerzt false, bestand_von 2026-11-30 04:22:24, bestand_bis 2026-12-04 04:32:57}` |
| Urteile | `fraglich 5`, `nicht_belegbar 18`, `belegt 0`, `unbekannt 0`, `ohne_behauptung 0`; `mit_behauptung 23`, `quote_belegt 0.0`; `widerspruch_anzahl 23`; `unknown.anzahl 0`; 23 Zeilen |
| Gleichungen | `23 = 23` ✓ · `0 = 0` ✓ · `23 = 23` ✓ — `abgleich.stimmig true`, 3 Gleichungen |
| **Nachrechnung aus den Rohdaten** (eigener Prozess, `data/isaac.db` + `data/audit.jsonl`, dokumentierte Smoke-Regel) | `db_zeilen 1093`, echt `23`, Urteile `{nicht_belegbar 18, fraglich 5}`, Behauptungen `23`, ohne Regel `0`, Widerspruch `23` → **GLEICH** mit der HTTP-Antwort. Erster Versuch war falsch (Smoke-Regel zu grob, `belegt` ohne `allowed` gezählt) — korrigiert wurde die Nachrechnung, nicht der Bericht |
| `?limit=3` | 200, `zeilen 3`, `liste_gekuerzt true`, `bestand.laeufe 23`, `unknown.anzahl 0`, `stimmig true` |
| `?limit=0` / `?limit=abc` / `?limit=1000` | **400** / **400** / **400** („Liste muss zwischen 1 und 500 Einträgen liegen“, „limit muss eine Zahl sein“) |
| **unknown-Warteschlange über echtes HTTP** — zweiter Kernel, synthetischer Bestand `/tmp/bestand29` (Ports 3006/3007, `/healthz` 200) | `laeufe 2`, `urteile {unbekannt 1, belegt 1}`, `unknown.anzahl 1` mit `lauf-fremd` · `status partial` · `regel null` · `behauptung null` · `audit: partial (Status ohne Regel)`; Gleichungen `1 = 1`, `1 = 1`, `2 = 2` ✓; `quote_belegt 1.0`. Damit sind **unknown-Liste und R1** über echtes HTTP belegt — auf einem **synthetischen** Bestand, nicht im echten |
| Zusagen unverändert | `abdeckung`: `echt 23`, `bestand_laeufe 5`, `abgedeckt 5`, `ohne_gate_anzahl 18`, `gelesen 1093`, `db_zeilen 1093`, `gekuerzt false`, `beleg_bis 2026-12-01 16:30:28`, `nach_beleg_anzahl 4`, `zaehlwerk.stimmig true`; `aufbewahrung`: `geprueft 20`, `im_fenster 20`, `ausserhalb 0`, `aeltester_tage 2`; `behauptung`: `23 / 23 / belegt 0 / fraglich 5 / nicht_belegbar 18 / unknown 0 / widerspruch 23`, `abgleich true`; `pruefen`: `ok true`, `10`, `0`, `schwaechste null`; `?md=../../etc/passwd` → **400** (auch auf `report`) |
| `node --check` (Inline-Skript) | OK, 163 089 Zeichen |
| Block A / Block B | **442 OK** (249,8 s) / **110 OK** (74,3 s) = **552**, kein Drop-out (+6 Tests) |
| `data/` (33 Dateien) | vor dem Start `da66e0c5…` → **nach dem Kernelstart** `072fefa9…` (8 Dateien: `audit.jsonl`, `isaac.db` mit drei Boot-Task-Zeilen, `background_state.json`, `decay_state.json`, `goal_digest_state.json`, `instincts.json`, `owner_goals.json`, `task_tool_states.json` — Boot-Schreibvorgänge des Kernels, **nicht** diese Änderung) → nach **beiden** Blöcken unverändert `072fefa9…`, Exit 0 |
| getrackter Baum | Basisstand `6f3411e4…` **wurde erst nach den Code-Änderungen erfasst** (Reihenfolge-Fehler wie in Zyklus 28, hier benannt); nach beiden Blöcken unverändert `6f3411e4…`, Exit 0. Der Änderungsumfang steht in `git status`/`git diff`: `dashboard.html`, `monitor_evidence.py`, `monitor_server.py`, `tests_dashboard_render.py` (+597/−70) |

Neu: `test_the_report_carries_schema_verdicts_and_an_unknown_queue`, `test_a_cut_report_names_the_complete_numbers`,
`test_a_report_without_claims_has_no_quote`, `test_the_report_card_shows_schema_and_unknown_queue`,
`test_an_empty_unknown_queue_says_why_it_is_empty`, `TestReportHTTP.test_the_running_handler_answers_over_real_http`
(echter aiohttp-Server auf 127.0.0.1:0, echter Handler, echte TCP-Antworten; 200/400, Felder, Gleichungen, unknown).
Zwei echte Fehlschläge unterwegs: der unbekannte Status wurde zuerst **nicht** als unbekannt erkannt, weil nur der
abschließende `status` geprüft wurde, nicht `status_letzter` — behoben, ohne `running` (bekannt: „nicht abgeschlossen“)
in unknown zu schieben; und `unknown.laeufe[]` trug `behauptung` nicht, obwohl genau `null` dort die Aussage ist.

**Was der Bericht im echten Bestand *nicht* zeigt.** `unknown.anzahl 0` heißt hier: kein gespeicherter Status liegt
außerhalb des gedeuteten Vokabulars — **nicht**, dass alles gedeutet wäre. `belegt` bleibt **0**, weil kein Lauf eine
erlaubte Gate-Entscheidung besitzt; R1 ist im echten Bestand weiterhin **nicht** erreicht (nur im synthetischen Bestand
und im Test). Alle 23 echten Läufe tragen als letzten Status `running`/`created` und widersprechen damit ihrer
Ergebniszeile (23 Widersprüche) — der persistierte Abschlussstatus je Lauf bleibt der offene Kernel-Punkt.
Der Bestand ist gegenüber Zyklus 28 von 1 090 auf 1 093 Zeilen und von 20 auf 23 echte Läufe gewachsen: die drei
zusätzlichen Zeilen stammen aus dem Boot des Kernels in diesem Takt, nicht aus dieser Änderung.

**Bewusst nicht geprüft:** Browser-Optik (Preview verlangt weiter „Sign-in required“) — geprüft sind Markup im
Node-Harness und echte HTTP-Antworten. Der Bericht ist **nicht signiert**: Signatur, Zeitanker und Kette gelten je
Belegblatt/Manifest, nicht für diese Abfrage. `limit` ist auf 500 begrenzt; wer mehr braucht, liest `bestand` und
fragt seitenweise — dafür gibt es keinen Cursor, das ist offen benannt und nicht gebaut.

### Zyklus 30 · 04.12.2026 · Der Abschluss eines Laufs wird jetzt geschrieben — und R1 bleibt zu

**Recherche (neu seit Liste Rev 39; Datum = Veröffentlichung im Index, „kein Datum im Index“ ist wörtlich)**

| Eintrag | Datum | Kern | Für Isaac |
|---|---|---|---|
| Marmot, *OpenLineage* — https://marmotdata.io/docs/open-lineage/ | 30.11.2026 | „A run that sent COMPLETE succeeded, and a run that sent FAIL or ABORT failed. A failure stands even when the producer sends COMPLETE after it … A run that has sent only START, RUNNING or OTHER is still running.“ | Genau der Isaac-Defekt: `running` ist kein Abschluss, und ein Abschluss muss **geschrieben** werden |
| GitHub Agentic Workflows, *Unified Agent Session Specification* v2.17.0 (Draft) — https://github.github.com/gh-aw/specs/unified-agent-session-specification/ | 29.11.2026 | „progress and task notifications do not imply a tool completion“; Accounting trägt „observed terminal status“ | Fortschritt ≠ Abschluss; der Abschluss ist ein eigenes Feld |
| GitHub gh-aw, *OpenTelemetry Observability Specification* v0.10.0 — https://github.com/github/gh-aw/blob/main/specs/otel-observability-spec.md | 28.11.2026 | `cicd.pipeline.task.run.result` — „RECOMMENDED when known“, am Job-Span beim Abschluss | Ergebnis am Ende des Laufs, nicht am Anfang |
| CRAN, *openlineage* 0.2.0 — https://cran.r-project.org/web/packages/openlineage/openlineage.pdf | 19.11.2026 | `RunState` ∈ START/RUNNING/COMPLETE/ABORT/FAIL/OTHER, `event_time` RFC 3339 | Abschluss als eigener Zustand mit eigener Zeit |
| OpenLineage, *The Run Cycle* — https://openlineage.io/docs/spec/run-cycle | **kein Datum im Index** | COMPLETE/ABORT/FAIL sind terminal; danach kommt kein weiteres Event | Terminal ist eine Zusage, kein Zustand neben anderen |
| bitol-io, *open-observability-results-standard / run-lifecycle.md* — https://github.com/bitol-io/open-observability-results-standard/blob/main/docs/run-lifecycle.md | **kein Datum im Index** | `run.state`: `running` = Zwischenstand, `completed`/`aborted` = terminal; fehlendes `run`-Objekt = terminal | Ein Lauf ohne terminales Dokument ist nicht fertig |
| paperclipai/paperclip, *run-log-events.md* — https://github.com/paperclipai/paperclip/blob/master/doc/run-log-events.md | **kein Datum im Index** | `task.run.measured` mit „persisted terminal run status“ | Der Abschluss wird persistiert, nicht nur angezeigt |
| AWF CLI, *Audit Trail Schema* — https://awf-project.ai/cli/docs/reference/audit-trail-schema | **kein Datum im Index** | `workflow.completed` trägt `status` + `exit_code`; bei `failure` ein `error`, bei `success` **kein** leeres Feld | Fehlgrund mitschreiben, Erfolg nicht mit leerem Feld |
| constellation-works/orbit, *audit-trail runbook* — https://github.com/constellation-works/orbit/blob/agent-main/docs/runbooks/audit-trail.md | **kein Datum im Index** | jede CLI-/MCP-Invocation bekommt eine Zeile, auch bei Crash (RAII-Guard); `audit list --status failure` | Auch der Absturz braucht eine Zeile |
| jpolec/herdr-plugin-odysseus, *AUDIT.md* — https://github.com/jpolec/herdr-plugin-odysseus/blob/main/docs/AUDIT.md | **kein Datum im Index** | `run_completed` / `run_failed` / `run_blocked` / `run_needs_human` / `run_cancelled` als eigene Ereignisse | Abbruch ist ein eigener Abschluss, nicht „läuft noch“ |

**Der Befund, am echten Kernel reproduziert (vor der Korrektur).** Ein echter Chat-Lauf über den WebSocket des
laufenden Kernels (`{"typ":"chat","text":"Erkläre mir Photosynthese in einem Satz"}`, PID 13334, Port 3004) ergab
den Task `7c2624d4`. Der Kernel meldete dem Dashboard `queued → running → failed`, die Antwort war
`[RELAY] Alle Provider fehlgeschlagen.`, `task_results` hatte die Zeile — `audit.jsonl` aber nur
`created` (04:51:35) und `running` (04:51:35). **Kein Abschluss-Event.** Derselbe Befund bei den drei
Goal-Recovery-Läufen, die der Kernel beim Start selbst anlegt (`cd421536`, `7bd3ebcd`, `f65e4920`, 04:49:04/14):
`created` + `running`, danach nichts.

**Welche Schreibstelle fehlte (Datei/Zeile).** `executor._finalize_execute` (`executor.py:903`) ist die eine Stelle,
die **jeder** beendete Task durchläuft: sie setzt Checkpoints, exportiert den Trace und ruft `_persist_task`
(`executor.py:2134`, schreibt die `task_results`-Zeile) — sie schrieb aber **kein** `AuditLog.task`. Der einzige
terminale Schreiber lag im Erfolgs-Schwanz von `_execute_ai` (`executor.py:1512`, früher), also: nur `done`, nur im
KI-Pfad, nur bei Erfolg. `failed`, `cancelled` und alle anderen Task-Typen (SEARCH/FILE/CODE/RESEARCH/MULTI_KI)
hatten damit **nie** einen Abschlussstatus, und ein Lauf, der vor dem Schwanz abbrach, blieb für immer `running`.

**Die Korrektur (eine Stelle, ein Schreiber).** Neu `_audit_abschluss` (`executor.py:968`), aufgerufen aus
`_finalize_execute` für `DONE`/`FAILED` und — vor dem frühen `return` — für `CANCELLED`; `RESUMABLE` bekommt
bewusst **keine** Zeile (nicht fertig). Der Status kommt aus `task.status`, nicht aus dem Antworttext: `done` nur bei
`TaskStatus.DONE`. Das Detail trägt `iter=`/`score=`, bei Misserfolg zusätzlich `fehler=<Grund>`. Ein Audit-Fehler
loggt und kippt den Lauf nicht. Das zweite `AuditLog.task` in `_execute_ai` ist **entfernt** — sonst gäbe es zwei
Schreiber und doppelte `done`-Events.

**Nach der Korrektur, echter Lauf, echter Abschluss.** Neustart (PID 14216, `/` und `/healthz` je 200), dann derselbe
echte Weg mit anderem Prompt („Fasse in einem Satz zusammen, was ein Audit-Trail ist“): Task `e742e250`,
`audit.jsonl` = `created` (04:52:10) → `running` (04:52:10) → **`failed`** (04:52:11) mit
`iter=1 fehler=[RELAY] Alle Provider fehlgeschlagen.` — geschrieben vom laufenden Kernel, nicht von Hand.

**Echt gemessen (`GET /api/evidence/report`, HTTP 200, Schema `isaac-evidence-report/1`)**

| Größe | Zyklus 29 | Zyklus 30 | Grund |
|---|---|---|---|
| `bestand.laeufe` | 23 | **28** | +3 Goal-Recovery-Läufe des Boots (04:49), +`7c2624d4` (vor der Korrektur), +`e742e250` (nach der Korrektur) |
| `bestand.gelesen` / `db_zeilen` | 1093 / 1093 | **1098 / 1098** | dieselben fünf Läufe, je eine `task_results`-Zeile |
| `urteile` | fraglich 5, nicht_belegbar 18 | **fraglich 5, nicht_belegbar 22, ohne_behauptung 1** | `e742e250` ist mit `failed` abgeschlossen: kein Erfolg → keine Behauptung |
| `mit_behauptung` | 23 | **27** | 28 Läufe minus den einen abgeschlossenen Fehlschlag |
| `widerspruch_anzahl` | 23 | **27** | von 28 Läufen tragen 27 keinen Abschlussstatus — der eine neue ist es los, die vier neuen nicht |
| `quote_belegt` | 0.0 | **0.0** | `belegt` weiter **0** |
| `unknown.anzahl` | 0 | **0** | kein Status außerhalb des Vokabulars |
| Gleichungen | 23=23 · 0=0 · 23=23 | **27=27 · 0=0 · 28=28**, `stimmig true` | selbst nachgerechnet im Bericht |
| unabhängige Nachrechnung (eigener Prozess, `isaac.db` + `audit.jsonl`) | GLEICH | **GLEICH** (1098 / 28 / `{nicht_belegbar 22, fraglich 5, ohne_behauptung 1}` / 27 Behauptungen / 0 ohne Regel / 27 Widersprüche) | Statusverteilung echt: `running` 27, `failed` 1 |

**R1 ist im echten Bestand nicht erreicht — und warum (Datei/Zeile).** `belegt` verlangt einen Lauf mit
abschließendem `done` **und** einer erlaubten Gate-Entscheidung. Die Erlaubnis kann heute nicht entstehen:
`RWXRegistry.get_policy` (`isaac_capabilities.py:213`) liefert für jedes nicht gesetzte Recht
`RWXPolicy(resource, source="implicit-deny")` (Zeile 216, alle Rechte `False`); die Registry lädt ihren Bestand aus
`policy_state_path()` (`isaac_capabilities.py:100`) = `data/rwx_policies.json` — **diese Datei existiert nicht**
(`ls` → „No such file or directory“). Geschrieben würde sie nur von `set_policy`
(`isaac_capabilities.py:184`), also durch eine ausdrückliche Erteilung. Die drei Gate-Aufrufe im Lauf
(`executor.py:670`, `738`, `778`/`790`) laufen alle gegen diese Registry. Im ganzen `audit.jsonl` stehen 67
Entscheidungen mit `allowed: true` — sie gehören ausschließlich Test-Task-IDs (`audit-test`, `rwx-test`,
`tool-rwx-allow`, `e2e-1`, …) und **keine** davon hat eine Zeile in `task_results`: kein echter Lauf hat je eine
erlaubte Entscheidung erzeugt. Eine Policy zu setzen wäre eine Privilegien-Erweiterung — **das ist eine
Nutzerentscheidung**, keine Agentenentscheidung. Deshalb bleibt `belegt 0`, und der eine abgeschlossene Lauf steht
als `ohne_behauptung` (Fehlschlag), nicht als Beleg.

**Was offen bleibt und ehrlich benannt ist.** `7c2624d4` und die drei Boot-Läufe bleiben dauerhaft `running` — die
Korrektur wirkt nur vorwärts; historische Zeilen werden **nicht** nachträglich erfunden. Ohne konfigurierten Provider
(Ollama und LM Studio sind offline, `[RELAY] Alle Provider fehlgeschlagen.`) kann kein Lauf `done` erreichen; das ist
der zweite Grund, warum R1 im echten Bestand nicht erreichbar ist. Der Bericht ist weiterhin nicht signiert.

**Prüfungen.** Block A **442 OK** (245,1 s), Block B **114 OK** (73,0 s, +4 neue Tests) = **556**, kein Verlust.
`sanity_check.py` → `Ergebnis: OK`. `node --check` der Inline-Skripte → OK (163 089 Zeichen). `data/` mit
**gestopptem** Kernel als Basis `ba357e9b…` (33 Dateien) → nach Block A **und** nach Block B unverändert, Exit 0.
Boot-Schreibvorgänge des Kernels separat: `data/` war zu Zyklus-29-Ende `072fefa9…` und ist jetzt `ba357e9b…`;
geändert haben sich in den beiden Kernel-Läufen `audit.jsonl`, `isaac.db` (+5 Läufe), `background_state.json`,
`decay_state.json`, `empathie_modell.json`, `goal_digest_state.json`, `instincts.json`, `learning_events.jsonl`,
`meaning.json`, `memory_usage.jsonl`, `neural_weights.json`, `owner_goals.json`, `self_model.json`,
`task_tool_states.json`, `values.json` (15 Dateien). Getrackter Baum: nur `executor.py` und
`tests_isaac_runtime_audit.py` geändert.

Neu: `TestTerminalStatusIsPersisted` mit `test_a_failed_run_persists_failed_and_its_reason`,
`test_a_done_run_persists_done_exactly_once`, `test_a_cancelled_run_is_terminal_too`,
`test_a_resumable_run_writes_no_terminal_status`.

**Bewusst nicht geprüft:** Browser-Optik (Preview verlangt weiter „Sign-in required“) — geprüft sind Markup im
Node-Harness und echte HTTP-Antworten; ein realer Lauf mit `done` und erlaubter Entscheidung (kein Provider, keine
Policy — beides Nutzerentscheidung); Signatur des Berichts; das Verhalten unter `ISAAC_RWX_ENFORCE=1` in einem echten
Lauf (nur im Test bestanden).

**Commit dieses Zyklus:** `f83f3d2` — Code (`executor.py`), Tests (`tests_isaac_runtime_audit.py`) und dieser Log-Abschnitt; gepusht auf `fix/kernel-rwx-contract-and-guardrail-recovery`. Der Hash-Nachtrag selbst ist ein eigener, zweiter Commit.

### Zyklus 31 · 04.12.2026 · Der Bericht lässt sich blättern — mit einer Position, nicht mit einem Index

**Recherche (neu seit Liste Rev 40, keine Dublette; Datum = Veröffentlichung/Stand im Index)**

| Eintrag | Datum | Kern | Für Isaac |
|---|---|---|---|
| Photon, *ADS-0006: List Pagination* — https://photon.codes/docs/beta/api-reference/ads/ads-0006 | 28.11.2026 („Updated“) | `pageSize`/`pageToken`/`nextPageToken` als **undurchsichtiger** Token, strenge Grenzprüfung, `nextPageToken` fehlt auf der letzten Seite, einheitliche Fehler | Der Cursor ist ein Token, kein Index — und die letzte Seite sagt es durch Weglassen |
| MCP Ruby SDK, *Pagination (Server)* — https://ruby.sdk.modelcontextprotocol.io/server/pagination/ | 28.11.2026 | `nextCursor` nur wenn es weitergeht; ungültige Cursor → `-32602 Invalid params` | Ungültiger Cursor ist ein Fehler, keine leere Seite |
| MCP Ruby SDK, *Pagination (Client)* — https://ruby.sdk.modelcontextprotocol.io/client/pagination/ | 28.11.2026 | jede Anfrage liefert **genau eine** Seite; der Client folgt `nextCursor`, bis er fehlt | Eine Seite ist eine Seite — der Client blättert, nicht der Server |
| runkora/kora, *ADR 2026-11-25: Runs List Live Stream* — https://github.com/runkora/kora/blob/main/docs/adr/2026-11-25-runs-list-live-stream.md | 25.11.2026 (geändert 26.11.2026) | die Konsole zeichnet eine **vorläufige erste Seite**, bevor sie die gelesene Seite öffnet | Lauf-Listen brauchen eine Position, die auch bei neuen Läufen hält |
| google-deepmind/amplio, *Dashboard and Run Management UI* — https://deepwiki.com/google-deepmind/amplio/6.2-dashboard-and-run-management-ui | 23.11.2026 | Pagination über einen **absoluten Cursor** (`nextCursor`), `PAGE_SIZE` 25, SSE-Refresh bis `MAX_RUNS_PAGE` 200, ohne auf Seite 1 zurückzuspringen | Neue Läufe dürfen die Ansicht nicht zurücksetzen |
| Solaris AI Flow, *Execution History* — https://flow.solarisai.io/docs/executions/history | 22.11.2026 („Docs updated“) | „Results are paginated. Scroll down or click Load more to see older runs.“ | Weiterblättern ist ein Knopf, kein Neuladen |
| DEV, *Freshness-Aware Chunk Windows … Dashboard Pagination* — https://dev.to/rainerbarrett4745/freshness-aware-chunk-windows-for-financial-analyst-search-dashboard-pagination-lda | 22.11.2026 | Cursor über `(score, document_id, chunk_version)`; Offset-Pagination über eine lebende Rangliste „shifts rows, so pages repeat or skip“; Snapshot für Audits | Genau die Begründung gegen Offset |
| DEV, *… Semantic Pagination Under Alert Pressure* — https://dev.to/ellsworthpierce7528/research-dashboard-retrieval-architecture-for-semantic-pagination-under-alert-pressure-16an | 20.11.2026 | „snapshot-bound cursor … attach the snapshot ID to every page“; sonst jagt der Leser Belegen nach, die sich zwischen Seiten bewegt haben | Seiten brauchen eine benannte Position |
| Software Patterns Lexicon, *Keyset pagination and result bounds* — https://softwarepatternslexicon.com/rust-systems-design/query-paths/keyset-pagination-and-result-bounds | 15.11.2026 | Ordnung über ein **vollständiges Tupel**, definierte Regel für gleichzeitige Änderungen, Cursor an die Bedeutung der Anfrage gebunden | Rang + Zeit + Id ist so ein Tupel; Gleichstand braucht eine Regel |

**Der geschlossene Punkt: „Cursor für große Bestände — `limit` endet bei 500“ (Rev 40, Punkt 5).**
Die anderen Kandidaten aus Rev 40 sind heute **nicht** schließbar und deshalb nicht gewählt: R/W/X-Erteilung und
Provider sind Nutzerentscheidungen; „Bericht signieren“ hängt an Schlüssel/Zeitanker-Politik; „Alarm ab Schwelle“
braucht einen Zustellweg (Owner); „Aufbewahrung je Klasse“ ist eine Policy-Entscheidung; „historische `running`-Läufe
kennzeichnen“ ist in Rev 40 ausdrücklich als **nicht** zu bauen vermerkt (wäre erfunden). Punkt 5 dagegen braucht nur
den vorhandenen Bestand, den vorhandenen Handler und eine ehrliche Positionsrechnung.

**Gebaut.** `report(limit=…, after=<Cursor>)` in `monitor_evidence.py`: ein Cursor aus Rang, Zeit und Id der zuletzt
ausgelieferten Zeile (base64url/JSON, Version 1), gelesen von `_cursor_lesen`; jeder Fehler → `ValueError` → **400**.
Der Bericht hat jetzt einen `seite`-Block: `cursor_ist_position`, `position`, `von`, `zeilen`, `naechster_cursor`
(`null` auf der letzten Seite), `hat_mehr`, `cursor_regel` und **zwei eigene, nachgerechnete Seitenprüfungen**
(`Position + Zeilen ≤ Läufe`, `hat_mehr = (Position + Zeilen < Läufe)`) mit `stimmig`. Die drei Berichtsgleichungen
bleiben unverändert bei drei (`abgleich.geprueft 3`) — die Seitenprüfung ist additiv, kein Leser von Rev 39/40
verliert eine Zusage. Die Ordnung ist jetzt **total**: Rang, dann Zeit absteigend, dann Id aufsteigend; vorher galt bei
gleichem Rang **und** gleicher Sekunde die Lesereihenfolge. Das betrifft nur Gleichstände (heute: die drei
Goal-Läufe mit identischem Zeitstempel) und ändert **keine Zahl**. `GET /api/evidence/report?cursor=…` reicht den
Token unverändert an dieselbe Funktion; ein **leerer** Cursor (`?cursor=`) ist ein Fehler (400 „cursor ist leer“),
kein stiller Sprung auf Seite 1. Die Prüfstand-Karte nennt Position/von, „weitere Seiten vorhanden“ bzw. „letzte
Seite“, die Seitenprüfung ✓ und blättert über den Knopf „Nächste Seite“ (`ladeReportWeiter()`), ohne etwas
nachzurechnen.

**Echt gemessen am laufenden Kernel (PID 21950, `GET /` und `/healthz` je 200)**

| Prüfung | Ergebnis |
|---|---|
| Seitenlauf `?limit=10` über echtes HTTP | **4 Seiten**: Position 0/10/20/30 von 31, Zeilen 10/10/10/1, `hat_mehr` true/true/true/**false**, `seite.stimmig` je Seite true — **31 Zeilen, 31 eindeutig, keine Doppelte** |
| Seiten-Ids gegen Rohdaten | die Menge der 31 gelieferten Ids ist **identisch** mit der unabhängig aus `task_results`/`audit.jsonl` nachgerechneten Menge echter Läufe |
| Vollbericht `GET /api/evidence/report` | **HTTP 200**, `bestand {laeufe 31, gelesen 1101, db_zeilen 1101, gekuerzt false}`; `urteile {fraglich 5, nicht_belegbar 22, ohne_behauptung 4, belegt 0}`; `mit_behauptung 27`; `quote_belegt 0.0`; `unknown.anzahl 0`; `widerspruch_anzahl 27` |
| Gleichungen | `27 = 27` · `0 = 0` · `31 = 31` — `abgleich.stimmig true`, 3 Gleichungen (unverändert) |
| unabhängige Nachrechnung (separater Prozess) | `db 1101 · echt 31 · {nicht_belegbar 22, fraglich 5, ohne_behauptung 4} · 0 ohne Regel · 27 Widersprüche` → **GLEICH** |
| ungültige Parameter | `?cursor=abc` **400** („kein gültiger Positions-Token“) · `?cursor=` **400** („cursor ist leer“) · `?cursor=AAAAAAAA` **400** · `?limit=0` **400** · `?limit=1000` **400** · `?limit=500` **200** |
| Zusagen unverändert | `behauptung`: `31 / 27 / belegt 0 / fraglich 5 / nicht_belegbar 22 / unknown 0 / widerspruch 27`, `abgleich true`; `pruef-behauptung`-Karte und Berichtskarte im Harness grün |

**Was sich gegenüber Zyklus 30 geändert hat — und warum.** Der Bestand ist von 28 auf **31** Läufe und von 1098 auf
**1101** Zeilen gewachsen: der Boot legte drei echte Goal-Läufe an (`7c20e59d`, `605dbb58`, `fdb0a120`,
„Ersten Arbeitsplan für: Systemstabilität“, 05:15:52/53), und **alle drei enden jetzt `failed`** — geschrieben von
der Zyklus-30-Korrektur, nicht von Hand. Deshalb `ohne_behauptung 1 → 4`; `widerspruch_anzahl` bleibt **27**, weil
die vier vor der Korrektur entstandenen Läufe (`7c2624d4`, `cd421536`, `7bd3ebcd`, `f65e4920`) unverändert
`running` bleiben — die Korrektur wirkt nur vorwärts. `belegt` bleibt **0** und R1 ist im echten Bestand weiter nicht
erreicht (kein Provider, keine `data/rwx_policies.json` → implicit-deny); daran hat dieser Takt nichts behauptet.

**Prüfungen.** Block A **447 OK** (260,3 s, +5 neue Tests), Block B **114 OK** (76,4 s) = **561**, kein Verlust.
`sanity_check.py` → `Ergebnis: OK`; `node --check` → OK (164 290 Zeichen). `data/` mit **gestopptem** Kernel als
Basis `938aeab3…` (33 Dateien) → nach Block A **und** nach Block B unverändert, Exit 0. Boot-Schreibvorgänge des
Kernels separat: `data/` war `ba357e9b…` (Zyklus-30-Ende) und ist jetzt `938aeab3…`; geändert haben sich
`audit.jsonl`, `isaac.db` (+3 Läufe), `background_state.json`, `decay_state.json`, `goal_digest_state.json`,
`instincts.json`, `owner_goals.json`, `task_tool_states.json` (8 Dateien). Getrackter Baum: `monitor_evidence.py`,
`monitor_server.py`, `dashboard.html`, `tests_dashboard_render.py`; die Baum-Basis `/tmp/tree31_vor.json` wurde
**nach** den ersten beiden dieser Änderungen erfasst (Reihenfolge-Fehler wie in Zyklus 29/30, hier benannt), sie zeigt
deshalb nur die letzten zwei — der volle Umfang steht in `git status`.

Neu: `test_the_report_card_offers_the_next_page_with_the_cursor`,
`test_the_report_card_has_no_next_page_button_on_the_last_page`,
`test_the_report_walks_the_bestand_page_by_page`,
`test_an_invalid_cursor_is_refused_and_not_read_as_the_start`,
`test_a_new_run_appears_before_the_position_not_inside_the_walk`; `TestReportHTTP` prüft zusätzlich Seite 2 und
`?cursor=abc`/`?cursor=` als 400 über echtes HTTP.

**Bewusst nicht geprüft:** Browser-Optik (Preview verlangt weiter „Sign-in required“) — geprüft sind Markup im
Node-Harness und echte HTTP-Antworten; ein Blättern, das *während* eines Seitenwechsels neue Läufe einsammelt, ist nur
im Test (mit echtem Zwischenstand) belegt, nicht am laufenden Kernel; Signatur des Berichts; `belegt`/R1.

**Commit dieses Zyklus:** `eb136a4` — Code (`monitor_evidence.py`, `monitor_server.py`, `dashboard.html`), Tests (`tests_dashboard_render.py`) und dieser Log-Abschnitt. Der Hash-Nachtrag ist ein eigener, zweiter Commit.

### Zyklus 32 · 04.12.2026 · Der Bericht nennt seinen Bestand — und sagt, wenn er sich zwischen zwei Seiten geändert hat

**Recherche (neu seit Liste Rev 41, keine Dublette; Datum = Veröffentlichung/Stand im Index)**

| Eintrag | Datum | Kern | Für Isaac |
|---|---|---|---|
| GISCollab, *Audit Paginated Feature Exports Before Sharing a GIS Snapshot* — https://giscollab.com/blog/paginated-feature-export-completeness-audit-tutorial/ | 15.11.2026 | „Establish what snapshot consistency can be claimed“: gibt die Quelle einen Snapshot-Token, ihn mitführen; gibt sie keinen, **das Abrufintervall und die Grenze der Konsistenz notieren**; gleiche Endsumme beweist nichts | Genau Isaacs Fall: kein Snapshot-Token vom Kernel → die Grenze benennen, nicht behaupten. „Do not replace an unknown total with the number already downloaded“ |
| machinoai, *How can dataset snapshots be made reproducible across training runs* — https://www.machinoai.in/concepts/mlops/how-can-dataset-snapshots-be-made-reproducible-across-training-runs | 01.11.2026 | unveränderliche Snapshot-Id statt Pfad `latest`; Manifest mit Zeilenzahl/Digests; **„a timestamp alone is useful context but not proof of content identity“** | Die Id muss aus dem Inhalt folgen, nicht aus der Uhr |
| DEV, *Versioned Scoring Rules for a Reproducible Published Index* — https://dev.to/jeremy_longshore/versioned-scoring-rules-for-a-reproducible-published-index-2ngm | 23.11.2026 | privater Roh-Snapshot als **kanonisches JSON** (sortierte Schlüssel, keine Leerzeichen) je Datum, veröffentlicht wird nur dessen **SHA-256**; Regelwerk über den Hash seiner Fassung gepinnt | Isaacs Rezeptur: kanonische Zeilenliste, sortiert, SHA-256 — nachrechenbar ohne die Datei zu teilen |
| rdrr.io, *DSIR: vignettes/data-snapshots.Rmd* — https://rdrr.io/cran/DSIR/f/vignettes/data-snapshots.Rmd | 23.11.2026 | zwei Snapshots sind nur vergleichbar, wenn Quell-, Backend-, Indikator- und **Identitätsspezifikation** übereinstimmen; doppelte Schlüssel sind ein Fehler, keine Zeilennummer als Krücke | Eine Snapshot-Id ohne genannte Identitätsregel ist nicht vergleichbar — die Regel muss im Feld stehen |
| Dapr Docs, *How-To: Build a stateful service* — https://docs.dapr.io/developing-applications/building-blocks/state-management/howto-stateful-service | 24.11.2026 („Last modified“) | ETag kommt mit der Antwort; stimmt er beim Schreiben nicht, **Fehler statt stiller Überschreiben**; danach neu lesen | Ein mitgelieferter Bestands-Token gehört in die Antwort, nicht in die Doku |
| Google Cloud, *Use entity tags for optimistic concurrency control* — https://docs.cloud.google.com/secret-manager/docs/etags | 10.11.2026 („Last updated“) | ETag ist die Inhaltsidentität eines Objekts; `If-Match`/`If-None-Match` machen Änderungen sichtbar, ohne sie zu verhindern | „Geändert“ ist eine Aussage über Inhalt, nicht über Zeit |

Nicht aufgenommen, weil **kein Datum im Index** belegbar war: `ncecere/grounded` *signed-daily-audit-export*,
`poppycoderr/grounded-access` *ADR 0013*, `open-mcp-portal` *audit-streaming v2* (zwei Fassungen),
Braintrust *List dataset snapshots*, OpenLineage *Version Facet*, `ericflo/durable-db` *api.md*,
`Paca-AI/paca` *doc-change-feed*, `open-agentic-catalog` *api*. Sie sind inhaltlich nah dran (Repeatable-Read,
Manifest mit SHA-256, Seiten-Cursor), aber ohne belegbares Datum gilt die Regel aus Zyklus 31: nicht eintragen.

**Der geschlossene Punkt: „Snapshot-Id je Seite — damit ein Export wiederholbar wird“ (Rev 41, Punkt 5).**
Die anderen offenen Punkte aus Rev 41 sind heute **nicht** schließbar und deshalb nicht gewählt: R/W/X-Erteilung und
Provider sind Nutzerentscheidungen; „Bericht signieren“ hängt an Schlüssel- **und** Zeitanker-Politik (der Zeitanker
ist ausdrücklich eine Nutzerentscheidung, eine Signatur ohne ihn wäre die Hälfte einer Zusage); „Alarm ab Schwelle“
braucht einen Zustellweg (Owner); „Evidenz-Schema-Export nach OWASP evidence/v0.1“ braucht eine externe Spec, die ich
heute nicht belegen kann, und würde eine Zuordnung behaupten, die das Repo nicht weiß; „Aufbewahrung je Klasse“ ist
Policy. Punkt 5 braucht nur den vorhandenen Bestand und eine Rechnung, die ein anderer Prozess wiederholen kann.

**Gebaut.** `monitor_evidence.snapshot_id(urteile)` und der neue Antwortblock `snapshot` mit `id`, `regel`,
`bei_cursor`, `gleich` und `bedeutung`. Die Id ist **aus den Rohdaten nachrechenbar**: SHA-256 über
`isaac-evidence-snapshot/1\n` + je Lauf `id|erstellt|status|urteil|erlaubt|pruefungen|widerspruch`, sortiert nach Id,
UTF-8, Zeilen mit `\n` verbunden. `status` ist dabei der **letzte gespeicherte** Status (bei den vier alten Läufen
also `running`), `widerspruch` als 1/0. Der Cursor trägt die Id jetzt mit (`CURSOR_VERSION = 2`); ein Cursor der alten
Version 1 wird **abgelehnt** (400 „cursor hat eine unbekannte Version“), ebenso einer ohne gültige Snapshot-Id —
kein stiller Rückfall. Die Seite hat eine **dritte** Seitenprüfung: `snapshot.gleich = (Snapshot beim Cursor ==
Snapshot jetzt)`; `abgleich.geprueft` bleibt **3**, die Berichtsgleichungen sind unverändert. Die Prüfstand-Karte
zeigt die ersten 12 Zeichen der Id und den Satz „erster Abruf, kein Vergleich“ / „unverändert seit der letzten
Seite“ / **„geändert seit der letzten Seite … die Zahlen dieser Seite gelten für den Bestand von jetzt“**.
Was die Id **nicht** ist: eine Einfrierung. Der Bericht rechnet weiter über den ganzen Bestand von jetzt; die Id
macht eine Änderung sichtbar, statt eine Seite zu liefern, die aussieht wie die vorige.

**Echt gemessen am laufenden Kernel (PID 25917, `GET /` und `/healthz` je 200)**

| Prüfung | Ergebnis |
|---|---|
| Seite 1 `?limit=10` | **HTTP 200**, `bestand.laeufe 31`, `snapshot.id 2fe73f5d…`, `gleich null`, `bei_cursor null`, Cursor `eyJ2Ijoy…` |
| echter Lauf dazwischen | WS-Chat → Task `4de277ba` `running` → **`failed`** („[RELAY] Alle Provider fehlgeschlagen.“), also ein echter neuer Bestand, **keine** Zeile von Hand |
| Seite 2 mit dem Cursor von Seite 1 | **HTTP 200**, `bestand.laeufe 32`, `snapshot.bei_cursor 2fe73f5d…`, `snapshot.id 96c9d4f9…`, **`gleich false`**; Seitenprüfungen `20 = 20` · `1 = 1` · `0 = 0`, `stimmig true` |
| Zahlen auf Seite 2 (Bestand von jetzt) | `urteile {fraglich 5, nicht_belegbar 22, ohne_behauptung 5, belegt 0}`, `widerspruch_anzahl 27`, `unknown 0`; Gleichungen `27 = 27` · `0 = 0` · **`32 = 32`**, `abgleich.stimmig true` |
| unabhängige Nachrechnung (separater Prozess, `isaac.db` + `audit.jsonl` ro) | `db 1102 · echt 32 · {nicht_belegbar 22, fraglich 5, ohne_behauptung 5} · 0 ohne Regel · 27 Widersprüche`; eigener SHA-256 mit derselben Rezeptur → **`96c9d4f9…` = HTTP-Wert**, `laeufe`, `db_zeilen`, `urteile`, `widerspruch`, **snapshot** je **GLEICH** |
| ungültige Parameter | `?cursor=abc` **400** („kein gültiger Positions-Token“) · `?cursor=` **400** („cursor ist leer“) · Cursor der **Version 1** **400** („unbekannte Version“) · `?limit=0` **400** · `?limit=1000` **400** · `?limit=500` **200** |

**Eine ehrliche Korrektur an meiner eigenen Nachrechnung.** Der erste Nachrechen-Lauf meldete `ABWEICHUNG`: die
Zahlen stimmten (`32`, `1102`, `27`, Urteile), aber mein Nachbau setzte `status` für die vier alten `running`-Läufe
auf ein leeres Feld. Der Bericht führt dort den **letzten gespeicherten** Status (`running`) — `urteil_fuer_lauf` gibt
`status or letzter` zurück. Der Fehler lag im Nachbau, nicht im Bericht; mit dem richtigen Feld ist die Id gleich.
Genau dafür ist die Rezeptur im Feld `snapshot.regel` abgelegt: sie muss ohne den Code reproduzierbar sein.

**Was sich gegenüber Zyklus 31 geändert hat — und warum.** Der Bestand ist von 31 auf **32** Läufe und von 1101 auf
**1102** Zeilen gewachsen: der WS-Chat dieses Takts legte **einen echten Lauf** an (`4de277ba`), der `failed` endet —
geschrieben vom Kernel, nicht von Hand. Deshalb `ohne_behauptung 4 → 5`; `widerspruch_anzahl` bleibt **27**, weil die
vier Läufe von vor der Zyklus-30-Korrektur (`7c2624d4`, `cd421536`, `7bd3ebcd`, `f65e4920`) unverändert `running`
bleiben. `belegt` bleibt **0**, R1 ist im echten Bestand weiter **nicht** erreicht (kein Provider, keine
`data/rwx_policies.json` → implicit-deny). Der Sprung der Seitenprüfungen von **2 auf 3** ist additiv; die Zusage
`abgleich.geprueft 3` und die drei Berichtsgleichungen sind unverändert. **Bruch:** Cursor der Version 1 werden
abgelehnt — der Token ist undurchsichtig und kurzlebig, ein stiller Rückfall wäre die schlechtere Wahl.

**Prüfungen.** Block A **452 OK** (273,0 s, +5 neue Tests), Block B **114 OK** (92,3 s) = **566**, kein Verlust
(447/114 → 452/114). `sanity_check.py` → `Ergebnis: OK` (weiter mit dem bekannten `[WARN] .env fehlt`);
`node --check` → OK (1 Scriptblock, 165 561 Zeichen). `data/`-Basis `/tmp/data32_vor.json` wurde **vor** dem
Kernelstart genommen (`938aeab3…`, 33 Dateien) — Reihenfolge diesmal richtig; nach dem Stopp `48025b73…` und nach
Block A **und** B unverändert (Exit 0). Boot-/Lauf-Schreibvorgänge des Kernels separat: 13 Dateien — `audit.jsonl`,
`isaac.db` (+1 Lauf), `background_state.json`, `decay_state.json`, `empathie_modell.json`, `instincts.json`,
`learning_events.jsonl`, `meaning.json`, `memory_usage.jsonl`, `neural_weights.json`, `self_model.json`,
`task_tool_states.json`, `values.json`. Getrackter Baum (`/tmp/tree32_vor.json`, ebenfalls vor dem Kernelstart):
`dashboard.html`, `monitor_evidence.py`, `tests_dashboard_render.py` — nach den Blöcken unverändert
(`c828dd2e…`, 822 Dateien); `git status` zeigt genau diese drei plus die untracked `artifacts/`, `workspace/`.

Neu: `test_the_snapshot_names_the_bestand_and_is_recomputable` (Id 64 Hex, gleich der Funktion **und** von Hand
nachgebaut), `test_the_snapshot_changes_when_the_bestand_changes` (gleicher Bestand → gleiche Id, neuer Lauf → andere),
`test_a_page_after_a_new_run_names_the_changed_bestand` (`gleich true` ohne Änderung, `gleich false` mit, Zahlen für
den Bestand von jetzt, `stimmig`), `test_a_cursor_of_the_old_version_is_refused` (v1 → „Version“, v2 ohne Id →
„Snapshot“), `test_the_report_card_names_the_snapshot_and_a_changed_bestand`; `TestReportHTTP` prüft zusätzlich
`gleich` auf Seite 2 (**true**) und nach einem **echten Zwischenstand** in der Test-DB (**false**, `laeufe 3`,
`stimmig`).

**Bewusst nicht geprüft:** Browser-Optik (Preview verlangt weiter „Sign-in required“) — geprüft sind Markup im
Node-Harness und echte HTTP-Antworten; das Blättern *über* eine Änderung am laufenden Kernel ist **einmal** belegt
(Seite 1 → echter Lauf → Seite 2), nicht als Dauerbetrieb; Signatur des Berichts und Zeitanker (Nutzerentscheidung);
`belegt`/R1; Provider; R/W/X-Erteilung; zweites Backup-Medium; Keyset/Rotation; EU-AI-Act-Fenster.

**Commit dieses Zyklus:** `e35ee51` — Code (`monitor_evidence.py`, `dashboard.html`), Tests
(`tests_dashboard_render.py`) und dieser Log-Abschnitt; gepusht als `e03a30e..e35ee51`. Der Hash-Nachtrag ist ein
eigener, zweiter Commit. Listenrevision **42** steht im Artifact (6 neue datierte Fundstellen, 8 verworfene ohne Datum).

### Zyklus 33 · 04.12.2026 · Der Bericht ist wiederholbar — gleicher Bestand, 304 statt identischer Antwort

**Prüfung des Ist-Stands aus Zyklus 32 (zuerst, vor jeder Arbeit)**

| Prüfung | Befund |
|---|---|
| Commits im Verlauf | `e35ee51` (Code) und `2e1803e` (Hash-Nachtrag) vorhanden, `HEAD = 2e1803e` |
| Remote-Verweis | `git ls-remote --heads origin fix/kernel-rwx-contract-and-guardrail-recovery` → **`2e1803e80bde…`**, identisch mit `HEAD` — der Push aus Zyklus 32 ist da |
| Kernel | lief **nicht** (`/healthz` → `000`); nur der fremde Prozess `8633` mit leerem `cwd` war sichtbar. Kein Defekt, sondern der Normalfall am Taktbeginn — der Kernel wird für die Messung gestartet (unten `PID 31480`) |

Nichts musste repariert werden; der Stand aus Zyklus 32 stimmt.

**Recherche (neu seit Liste Rev 42, keine Dublette; Datum = Veröffentlichung/Stand in der Quelle)**

| Eintrag | Datum | Kern | Für Isaac |
|---|---|---|---|
| Software Patterns Lexicon, *Polling for completion in Java* — https://softwarepatternslexicon.com/java-systems-design/http-contracts-for-asynchronous-work/polling-status-and-completion | 23.11.2026 | letzte vollständige Darstellung **mit ihrem ETag** behalten, beim nächsten Poll `If-None-Match` senden; 304 hat keinen Body; „a 304 is evidence that the validator matched at the server's read" | Genau die Grenze, die Isaacs 304 auch hat — und sie muss im Feld stehen |
| Software Patterns Lexicon, *Separate representation validation from observation age* — https://softwarepatternslexicon.com/js-systems-design/network-caching-and-freshness/freshness-and-http-validators | 23.11.2026 | 304 trägt cache-relevante Header (`Date`, `ETag`, `Cache-Control`), keinen Inhalt; `fetch(url, {cache: "no-cache"})` unterscheidet Wire-Status und Response-Status | Ein 304 muss seine Header mitbringen — Isaacs 304 trägt `ETag` + `Cache-Control` |
| QwenLM/qwen-code, *2026-11-09 GitHub channel conditional requests* — https://github.com/QwenLM/qwen-code/blob/main/docs/design/2026-11-09-github-channel-conditional-requests.md | 09.11.2026 | 304 liefert **keine** `Link`-Header → `paginate` bricht nach Seite 1 ab und verliert 297 Seiten | Ein 304 hat keinen Body, also auch keinen Cursor — der Client darf ihn nicht erwarten |
| provos/tasklease, *create.idempotency.md* — https://github.com/provos/tasklease/blob/main/docs/create-idempotency.md | 15.11.2026 („Implementation design") | optionaler `idempotency_key`, „the first accepted request wins", 7 Tage, Namespace je Identität | Wiederholung braucht eine benannte Identität der Anfrage — hier der Bestand-Tag |
| Verlintas/VerlinPark, *ADR-0155: Durable run journal and crash resume* — https://github.com/Verlintas/VerlinPark/blob/main/docs/adr/0155-durable-run-journal.md | 11.11.2026 | ein Lauf hat einen **präzisen** Datensatz; Status `running, completed, failed, interrupted, resumed` | Ein Abschluss ist ein Zustand, kein Zeitpunkt — passt zu `ohne_behauptung` statt geratenem Urteil |
| Relayer Docs, *HTTP Caching & ETag* — https://relayer.polidog.jp/en/docs/http-cache | 19.05.2026 | `etagWeak` (`W/"…"`) als eigener Schalter; bei Treffer 304 **ohne** Seite und ohne DB-Zugriff | Der weak-Tag ist die richtige Form, wenn die Antwort einen Zeitstempel trägt |

Nicht aufgenommen (kein Datum in der Quelle belegbar): GitLab *Polling with ETag caching* · GitHub REST *Best practices*
(API-Version statt Dokumentdatum) · fmidev/smartmet-server *HTTP-Client-Guide* · autumn-foundation *conditional-get* ·
chanl-ai/ops-ai *durability-failure-and-audit* · stateracloud/koinon *ADR-0089* · constellation-works/orbit *audit-trail* ·
durable-workflow *execution-guarantees* · elsa-foundation *job-workers* · realkarych/kora *run-list* · trigger.dev
*Runs*/*Idempotency* · NetScaler *polling*. Inhaltlich nah, aber ohne belegbares Datum → nach der Regel aus Zyklus 31
nicht eingetragen.

**Der geschlossene Punkt: „Wiederholbarkeit des Berichts" (Rev 42, Punkt „Dauerbetrieb/Export wiederholen").**
Die anderen offenen Punkte aus Rev 42 sind heute **nicht** schließbar: R/W/X-Erteilung und Provider sind
Nutzerentscheidungen; „Bericht signieren" braucht Schlüssel **und** zweiten Zeitanker (beides Nutzerentscheidung);
Alarm ab Schwelle braucht einen Zustellweg (Owner); Aufbewahrung je Klasse ist Policy; ein OWASP-`evidence/v0.1`-Export
hätte eine externe Spec zur Grundlage, die ich nicht belegen kann; die historischen `running`-Läufe sind ausdrücklich
nicht zu ändern; „Trace je Lauf", Gate-Zustand „held" und `record_*` sind kernel-/owner-blockiert. Punkt
„Wiederholbarkeit" dagegen braucht nur den vorhandenen Handler und den vorhandenen Bestand.

**Gebaut.** `monitor_evidence`: der `snapshot`-Block trägt jetzt `etag` (`W/"<snapshot.id>"`) und `wiederholung`
(die Regel im Klartext, inklusive dessen, was ein 304 **nicht** belegt). `monitor_server`: `_etag_fuer` und
`_etag_wert` (Weak-Comparison: `W/"x"`, `"x"`, `x`, Listen und `*`; alles, was keine 64-stellige Hex-Id ist, wird
ignoriert — kein Vergleich ganzer Header-Zeichenketten), der Handler setzt `ETag` und `Cache-Control: no-store` und
antwortet bei passendem `If-None-Match` mit **304 ohne Body**. Der Tag beschreibt den **Bestand**, nicht die Seite:
`?limit=` und `?cursor=` ändern ihn nicht. `no-store` hält Browser davon ab, selbst bedingt anzufragen — das Dashboard
bleibt bei einem normalen 200; die 304-Semantik ist ein Angebot an ausdrückliche Clients. Die Prüfstand-Karte zeigt
den Tag und den Satz „der Tag gilt für den Bestand, nicht für die Seite" — sie behauptet **keinen** 304, den sie nicht
selbst gesehen hat.

**Echt gemessen am laufenden Kernel (PID 31480, `GET /` und `/healthz` je 200)**

| Prüfung | Ergebnis |
|---|---|
| `GET /api/evidence/report` | **200** · `ETag W/"336f17fcce1beaf6…"` · `Cache-Control no-store` · `snapshot.etag` identisch · `laeufe 35`, `db_zeilen 1105` |
| derselbe Abruf mit `If-None-Match: W/"336f17fc…"` | **304**, **0 Body-Bytes**, derselbe `ETag`, `no-store` |
| `?limit=5` mit demselben Tag | **304**, 0 Bytes (") der Tag gilt für den Bestand, nicht für die Seite") |
| fremder Tag (`W/"000…"`) | **200** mit vollem Bericht |
| unabhängige Nachrechnung (separater Prozess, `isaac.db`+`audit.jsonl` ro) | `db 1105 · echt 35 · {nicht_belegbar 22, fraglich 5, ohne_behauptung 8} · 27 Widersprüche` und eigener **SHA-256 = `336f17fc…`** → **GLEICH** mit `ETag` **und** `snapshot.id`; Gleichungen `27 = 27` · `0 = 0` · **`35 = 35`**, `abgleich.geprueft 3` |
| echter Lauf dazwischen | WS-Chat → `2bc1fbd0` `created → running → **failed**` (05:47:42/43, „Alle Provider fehlgeschlagen") |
| alter Tag nach dem Lauf | **200** (kein 304) · neuer Tag `W/"d348c4f8…"` · `laeufe 36`, `db_zeilen 1106`, `ohne_behauptung 9` |
| neuer Tag bedingt | **304**, 0 Bytes |
| `?cursor=abc` | **400** (unverändert) |

**Was sich gegenüber Zyklus 32 geändert hat — und warum.** Der Bestand ist von 32 auf **36** Läufe und von 1102 auf
**1106** Zeilen gewachsen: der Boot legte **drei echte Goal-Läufe** an (32 → 35), der WS-Chat dieses Takts **einen**
(`2bc1fbd0`, `failed`). Deshalb `ohne_behauptung 5 → 9`; `widerspruch_anzahl` bleibt **27** (die vier Läufe von vor der
Zyklus-30-Korrektur bleiben `running`). `belegt` bleibt **0**, R1 bleibt **nicht** erreicht (kein Provider, keine
`data/rwx_policies.json` → implicit-deny). Seitenprüfungen und Berichtsgleichungen unverändert (3 + 3); neu sind nur
zwei Felder im `snapshot`-Block und zwei HTTP-Header.

**Prüfungen.** Block A **455 OK** (290,7 s, +3 neue Tests), Block B **114 OK** (91,9 s) = **569**, kein Verlust
(452/114 → 455/114). `sanity_check.py` → `Ergebnis: OK`; `node --check` → OK (1 Scriptblock, 211 899 Zeichen).
`data/`-Basis `/tmp/data33_vor.json` **vor** dem Kernelstart (`48025b73…`, 33 Dateien) → nach dem Stopp `6724a832…`,
nach Block A **und** B unverändert (Exit 0). Kernel-Schreibvorgänge separat, **15 Dateien**: `audit.jsonl`,
`isaac.db` (+4 Läufe), `background_state.json`, `decay_state.json`, `empathie_modell.json`, `goal_digest_state.json`,
`instincts.json`, `learning_events.jsonl`, `meaning.json`, `memory_usage.jsonl`, `neural_weights.json`,
`owner_goals.json`, `self_model.json`, `task_tool_states.json`, `values.json`. Getrackter Baum (`796d17b5…`, 822
Dateien, ebenfalls vor dem Kernelstart): `monitor_evidence.py`, `monitor_server.py`, `dashboard.html`,
`tests_dashboard_render.py` — nach den Blöcken unverändert; `git status` zeigt genau diese vier plus die untracked
`artifacts/`, `workspace/`.

Neu: `test_the_report_is_repeatable_over_real_http` (Header + Bericht nennen denselben Tag, 304 mit 0 Bytes, Tag
unabhängig von `limit`, fremder Tag → 200, neuer Lauf → neuer Tag und alter Tag trifft nicht mehr),
`test_the_if_none_match_reader_accepts_weak_and_strong_forms` (weak/stark/Liste/`*`, ungültige Werte → `None`),
`test_the_report_card_shows_the_repeatable_tag` (Zeile mit Tag und Regel; ohne `etag` keine Zeile).

**Bewusst nicht geprüft:** Browser-Optik (die Preview verlangt weiter „Sign-in required") — geprüft sind Markup im
Node-Harness und echte HTTP-Antworten; die 304-Semantik **im Browser** (HTTP-Cache, `fetch`) ist nicht gemessen,
nur serverseitig über echte Clients; Signatur des Berichts und zweiter Zeitanker; `belegt`/R1; Provider; R/W/X-Erteilung;
zweites Backup-Medium; Keyset/Rotation; EU-AI-Act-Fenster.

**Commit dieses Zyklus:** `3a0e66b` — Code (`monitor_evidence.py`, `monitor_server.py`, `dashboard.html`), Tests
(`tests_dashboard_render.py`) und dieser Log-Abschnitt; Listenrevision **43** im Artifact (6 neue datierte Fundstellen,
12 verworfene ohne belegbares Datum). Der Hash-Nachtrag ist ein eigener, zweiter Commit.

### Zyklus 34 · 04.12.2026 · Die 27 Widersprüche sind vollständig auffindbar — die Liste sagt jetzt, dass sie gekürzt ist

**Prüfung des Ist-Stands aus Zyklus 33 (zuerst, vor jeder Arbeit)**

| Prüfung | Befund |
|---|---|
| Commits im Verlauf | `3a0e66b` und `303c71f` vorhanden, `HEAD = 303c71f` |
| Remote-Verweis | `git ls-remote --heads origin fix/kernel-rwx-contract-and-guardrail-recovery` → **`303c71f762a3…`**, identisch mit `HEAD` |
| Kernel | lief **nicht** (`/healthz` → `000`); sichtbar nur der fremde Prozess `2289` mit leerem `cwd`. Kein Defekt, sondern Taktbeginn — gestartet als **PID 6991** (`/` und `/healthz` je 200) |

Nichts zu reparieren; der Stand aus Zyklus 33 stimmt.

**Recherche (neu seit Liste Rev 43, keine Dublette; Datum = Veröffentlichung/Stand in der Quelle)**

| Eintrag | Datum | Kern | Für Isaac |
|---|---|---|---|
| TusharPardhe/quaxar, *2026-11-09 pruned-store-leak* — https://github.com/TusharPardhe/quaxar/blob/main/docs/design/2026-11-09-pruned-store-leak.md | 09.11.2026 | read-only Zensus: „only 444 of the 513 window sequences had owned records, so 69 validated ledgers (13%) were never claimed, in 57 gaps of 1-4" | Eine Zahl ohne ihre Lücken ist keine Messung — die 69 waren die eigentliche Erkenntnis |
| OpenCoven/coven-threads, *2026-11-10 audit census evidence* — https://github.com/OpenCoven/coven-threads/blob/main/docs/reviews/2026-11-10-audit-census-evidence.md | 10.11.2026 | „artifact presence is insufficient"; jede Zeile mit ihrer Herkunft (owner-IPC, Scheduler, fixture), keine direkt eingefügte Terminal-Zeile | Ein Widerspruch ist eine Aussage über *fehlende* Belege, nicht über vorhandene |
| fstamatelopoulos/cerefox, *Iteration 51: a complete and accurate audit log* — https://github.com/fstamatelopoulos/cerefox/blob/main/docs/plans/iteration-51-audit-completeness.md | 07.11.2026 („implemented") | Inventur aller Schreibpfade: „some changes leave no entry"; ein Audit-Trail muss das überleben, was er beschreibt | Genau Isaacs Lücke: Ergebniszeile ohne Abschluss-Event — jetzt benannt, nicht gezählt |
| hoidn/agent-orchestration, *2026-11-13 design corpus rule ledger* — https://github.com/hoidn/agent-orchestration/blob/main/docs/reports/2026-11-13-design-corpus-rule-ledger.md | 13.11.2026 | jede Zeile mit Klasse (`written`/`history`/`open`) und Eigentümer; „the cited report exists" als eigener Prüfpunkt | Ein Befund ohne Eigentümer und Prüfpunkt bleibt eine Meinung |
| PowerDuck, *When an MCP Tool Returns Too Much: Pagination and Truncation* — https://www.powerduck.com/blog/mcp-tool-result-too-large-pagination-truncation | 02.11.2026 | „an oversized payload either gets truncated silently or pushes the model into a confused state where it acts on an incomplete list" | Stille Kürzung ist der Schaden — die Antwort muss es sagen |
| AimTune/converger, *ADR-0018: Keyset pagination* — https://github.com/AimTune/converger/blob/main/docs/adr/0018-keyset-pagination.md | 08.10.2026 | „Every user-facing list query is bounded"; `cursor, limit -> next_cursor, has_more` | Begrenzen ist Pflicht, Verschweigen nicht |
| agent-frontier/wgm, *2026-11-03 telemetry lessons* — https://github.com/agent-frontier/wgm/blob/main/docs/audit/2026-11-03T0540Z_w3-telemetry-lessons-f1-f7.md | 03.11.2026 | „Required ledger fields are not validated; missing unit IDs … can enter figures without missing-field warnings" | Fehlende Felder gehören in die Ausgabe, nicht ins Schweigen |

Nicht aufgenommen: `goern/forgejo-mcp` *output-bounding* (zwei Refs, kein Datum) · `randomparity/kdive` *ADR-0192* ·
`Parcel-Protocol/utix` *RECONCILIATION* · `openclaw` *cli/audit* · `symphos-ai/orcho-core` *ADR-0191* ·
`constellation-works/orbit` *audit-trail* · `ristik/bft-core` *f1-acceptance-ledger* · `Escherbridge/fractalengine`
*doneness-ledger* · `Cygnux-Labs/Tracekit` *capture-and-completeness* · der DEV-Nachdruck des PowerDuck-Beitrags
(gleicher Text, andere Domain = Dublette). **Bereits vergeben:** Software Patterns Lexicon *Keyset pagination and
result bounds* (15.11.2026) stand schon in Liste 41 und wurde deshalb **nicht** erneut eingetragen.

**Der geschlossene Punkt: „Widerspruchs-Liste ohne Grenze bekanntgeben" (Liste 43, offener Befund `widerspruch`).**
Der Bericht zählte **27** Widersprüche und lieferte stillschweigend nur **20** — sieben fehlten, und weder Antwort noch
Karte sagten das. Die anderen offenen Punkte aus Rev 42/43 sind heute nicht schließbar: R/W/X und Provider
(Nutzerentscheidung), Berichtssignatur (Schlüssel **und** zweiter Zeitanker), Alarm-Zustellweg (Owner), Aufbewahrung
je Klasse (Policy), OWASP-Export (Spec nicht belegbar), Browser-Optik (Preview verlangt „Sign-in required"), Trace je
Lauf / „held" / `record_*` (kernel-blockiert), die vier alten `running`-Läufe (nicht anzufassen).

**Gebaut.** `monitor_evidence._widerspruch_liste()` und `WIDERSPRUCH_LISTE_REGEL`; die Liste bleibt bei
`WIDERSPRUCH_LISTE = 20`, aber `report()` **und** `behauptung()` tragen jetzt `widerspruch_gezeigt`,
`widerspruch_obergrenze`, `widerspruch_gekuerzt`, `widerspruch_liste_regel`, `widerspruch_liste_stimmig` und
`widerspruch_liste_pruefungen`. `gekuerzt` wird aus dem **Rest** abgeleitet (`bool(widersprueche[20:])`), nicht aus
`anzahl >= obergrenze` — genau an der Grenze (20 von 20) wird also **nichts** behauptet, was nicht stimmt. Zwei
Prüfungen (`gezeigt = anzahl − Rest`, `gekuerzt = (anzahl > Obergrenze)`) stehen als `formel` in der Antwort. Die
Prüfstand-Karte nennt „Gezeigt: 20 von 27 — gekürzt (Obergrenze 20); die übrigen 7 stehen als `widerspruch: true`
in den Seiten des Berichts". Die Zahl der Übrigen ist eine Subtraktion aus zwei Feldern der Antwort, keine Schätzung.

**Echt gemessen am laufenden Kernel (PID 6991, `GET /` und `/healthz` je 200)**

| Prüfung | Ergebnis |
|---|---|
| `GET /api/evidence/report` | **200** · `bestand.laeufe 39`, `db_zeilen 1109` · `widerspruch_anzahl **27**`, `gezeigt **20**`, `obergrenze 20`, **`gekuerzt true`**, `stimmig true` |
| Listenprüfungen | `gezeigt = anzahl − Rest` → **`20 = 20` ✓** · `gekuerzt = (anzahl > Obergrenze)` → **`1 = 1` ✓** |
| `GET /api/evidence/behauptung` | **200** · `anzahl 27`, `gezeigt 20`, `gekuerzt true`, `stimmig true` (dieselbe Grenze, zweiter Endpunkt) |
| vollständige Aufzählung über die Seiten | **4 Seiten** `?limit=10` → **27** Zeilen mit `widerspruch: true`, **27 eindeutig**; `anzahl == 27` und die 20 gezeigten Ids sind **exakt die ersten 20** dieser Seitenordnung |
| unabhängige Nachrechnung (separater Prozess, `isaac.db`+`audit.jsonl` ro) | `db 1109 · echt 39`; Widerspruch = Ergebniszeile ohne terminalen Status → **27** Ids; **Set-Vergleich mit den 27 der Seiten: GLEICH**; die 20 gezeigten sind Teilmenge (Schnitt 20); `anzahl = gezeigt + 7` |
| alte Läufe unverändert | `7c2624d4`, `cd421536`, `7bd3ebcd`, `f65e4920` stehen weiter `running` und sind in den 27 enthalten; terminale Status im Bestand sind nur `failed` und `running` |
| `belegt`/R1 | **0** bzw. **nicht erreicht** — unverändert, nichts behauptet |

**Was sich gegenüber Zyklus 33 geändert hat — und warum.** Der Bestand ist von 36 auf **39** Läufe und von 1106 auf
**1109** Zeilen gewachsen: der Boot legte **drei echte Goal-Läufe** an; **einen Chat-Lauf gab es in diesem Takt nicht**
(bewusst, um die Zahlen nicht doppelt zu verschieben). `widerspruch_anzahl` bleibt **27** — die drei Goal-Läufe enden
`failed`, sind also `ohne_behauptung` und keine Widersprüche. `belegt 0`, R1 offen; die vier alten `running`-Läufe
unangetastet. Unverändert: 3 Berichtsgleichungen, 3 Seitenprüfungen, `snapshot`/`etag` aus Zyklus 32/33.

**Prüfungen.** Block A **459 OK** (293,8 s, +4 neue Tests), Block B **114 OK** (73,7 s) = **573**, kein Verlust
(455/114 → 459/114). `sanity_check.py` → `Ergebnis: OK`; `node --check` → OK (1 Scriptblock, 212 497 Zeichen).
`data/`-Basis **vor** dem Kernelstart (`6724a832…`, 33 Dateien) → nach dem Stopp `db8acce2…`, nach Block A **und** B
unverändert (Exit 0). Kernel-Schreibvorgänge separat, **8 Dateien**: `audit.jsonl`, `isaac.db` (+3 Goal-Läufe),
`background_state.json`, `decay_state.json`, `goal_digest_state.json`, `instincts.json`, `owner_goals.json`,
`task_tool_states.json`. Getrackter Baum (`9035c2a8…`, 822 Dateien, ebenfalls vor dem Kernelstart):
`monitor_evidence.py`, `dashboard.html`, `tests_dashboard_render.py` — nach den Blöcken unverändert.

Neu: `test_the_contradiction_list_names_its_bound` (25 Widersprüche → 20 gezeigt, `gekuerzt`, `stimmig`, Ids
überschneidungsfrei aus dem Bestand), `test_exactly_at_the_bound_is_not_reported_as_truncated` (20 von 20 → **kein**
`gekuerzt`), `test_the_behauptung_view_names_the_bound_too` (23 → 20, zweiter Endpunkt),
`test_the_report_card_names_a_truncated_contradiction_list` (Karte: „20 von 25", „die übrigen 5", „Listenprüfung ✓";
Grenzfall: „die Liste ist vollständig").

**Bewusst nicht geprüft:** Browser-Optik (die Preview verlangt weiter „Sign-in required") — geprüft sind Markup im
Node-Harness und echte HTTP-Antworten; kein Chat-Lauf in diesem Takt (die Zahlen stammen aus Boot + Bestand);
Signatur des Berichts und zweiter Zeitanker; `belegt`/R1; Provider; R/W/X-Erteilung; zweites Backup-Medium;
Keyset/Rotation; EU-AI-Act-Fenster.

**Commit dieses Zyklus:** `313a8b4` — Code (`monitor_evidence.py`, `dashboard.html`), Tests
(`tests_dashboard_render.py`) und dieser Log-Abschnitt; Listenrevision **44** im Artifact (7 neue datierte Fundstellen,
10 verworfene ohne belegbares Datum, 1 Dublette zu Liste 41 ausdrücklich nicht erneut eingetragen). Der Hash-Nachtrag
ist ein eigener, zweiter Commit.

### Zyklus 35 · 04.12.2026 · Das Snapshot-Rezept steht maschinenlesbar da — und `status` heißt jetzt, was es ist

**Prüfung des Ist-Stands aus Zyklus 34 (zuerst, vor jeder Arbeit)**

| Prüfung | Befund |
|---|---|
| Commits im Verlauf | `313a8b4` und `9778103` vorhanden, `HEAD = 9778103` |
| Remote-Verweis | `git ls-remote --heads origin fix/kernel-rwx-contract-and-guardrail-recovery` → **`9778103ea7fd…`**, identisch mit `HEAD` |
| Kernel | lief **nicht** (`/healthz` → `000`). Die zwei zusätzlich sichtbaren PIDs mit Projekt-`cwd` waren die prüfende Shell selbst (ihre Kommandozeile enthält das Suchmuster), kein Kernel — nach dem Start blieb nur der fremde Prozess `11884` mit leerem `cwd`, unangetastet |
| Bericht | nach dem Start: `laeufe **42**`, `db_zeilen **1112**`, `widerspruch 27`, `gezeigt 20`, `gekuerzt true`, `belegt 0` |
| Abweichung zur Vorgabe (39 Läufe / 1109 Zeilen) | **erklärt, kein Defekt:** die Datenbank hatte vor dem Boot **1109** Zeilen (`SELECT COUNT(*)`, ro) und 39 echte Läufe; der Boot legte wie in jedem Takt **drei echte Goal-Läufe** an → 42/1112. `widerspruch 27`, `gezeigt 20`, `gekuerzt true` sind unverändert |

Nichts zu reparieren; der Push und die Zahlen aus Zyklus 34 stimmen. **Zwei Kernelstarts** in diesem Takt (der erste für diese Prüfung mit dem alten Stand, der zweite nach der Änderung für die Messung) — der zweite fügte **keine** weiteren Läufe hinzu (`goal_digest_state` erkennt die Goal-Läufe wieder), der Bestand blieb bei 42/1112.

**Recherche (neu seit Liste Rev 44, keine Dublette; Datum = Veröffentlichung/Stand in der Quelle)**

| Eintrag | Datum | Kern | Für Isaac |
|---|---|---|---|
| GautamTalksDev/mcp-pin, *Tool definition hash v1* — https://github.com/GautamTalksDev/mcp-pin/blob/main/docs/TOOL_DEFINITION_HASH.md | 05.10.2026 („Status: draft … 5 October 2026") | „one recipe, with test vectors, so that independent implementations get the same hash"; zwei Implementierungen stimmen über 20 000 Zufallswerte überein | Genau der Punkt: ein Rezept, das ein fremder Prozess nachbauen kann |
| agenticworkflowprotocol AEP-0010, *Digest canonicalization* — https://github.com/agenticworkflowprotocol/agenticworkflowprotocol.org/blob/main/aep/0010-digest-canonicalization.md | 09.10.2026 („Created") | fünf konkrete Gründe, warum zwei Implementierungen für **dieselbe** Datei verschiedene Digests rechnen (YAML-Skalare, Zahlen, Surrogate, Erweiterungsfelder, Wrapper) | Prosa allein reicht nicht — die Feldliste muss dastehen |
| joeyvictorino/assay, *ADR 0002 Canonical JSON* — https://github.com/joeyvictorino/assay/blob/main/docs/adr/0002-canonical-json-in-repo.md | 07.10.2026 („Accepted") | „A hash is only useful if every party computes it over the same bytes"; library output ist keine Spezifikation | Bibliotheks-Verhalten ist keine Zusage |
| AbdelStark/tessera, *RFC-0003 Canonical Encoding* — https://github.com/AbdelStark/tessera/blob/main/docs/rfcs/RFC-0003-canonical-encoding.md | 15.10.2026 („Created") | Format so einfach, dass man es **zweimal ohne gemeinsamen Code** implementieren kann; each value has exactly one encoding | Das ist der Maßstab für Isaacs Rezept |
| AbdelStark/tessera, *RFC-0060 Log Manifeste* — https://github.com/AbdelStark/tessera/blob/main/docs/rfcs/RFC-0060-log-manifests.md | 24.10.2026 | Testvektoren für Inclusion-Proofs, plus Verifikation durch einen **unabhängigen** Hash-Baum | Prüfung durch zweiten Pfad, nicht durch sich selbst |
| redact-secret/pii-eval, *ADR 0003 Canonical Serialization* — https://github.com/redact-secret/pii-eval/blob/main/docs/adr/0003-canonical-serialization-and-semantic-digest.md | 02.10.2026 | Sortierung und Escaping **explizit** festgelegt, Sets in kanonischer Ordnung, sonst `non-canonical-order` statt Normalisierung | Nicht normalisieren, ablehnen — dieselbe Haltung wie Isaacs 400er |
| luff-llc/colophon, *Conformance 0.5* — https://github.com/luff-llc/colophon/blob/main/conformance/0.5/README.md | 16.11.2026 („frozen") | „Every expected outcome is the spec author's reading of the text" — und keine zweite Sprache hat es nachgerechnet | Ehrlich: ein Vektor ohne Nachbau ist eine Lesart, kein Beweis |
| Mayur021, *signature-key test vectors* — https://github.com/Mayur021/signature-key-test-vectors | 13.10.2026 | „A published Signature value proves only that some verifier agrees with it" — deshalb wird die Signatur-Basis mitveröffentlicht | Ein Hash ohne sein Rezept beweist nur Übereinstimmung mit sich selbst |
| MarkovianProtocol/canoncheck — https://github.com/MarkovianProtocol/canoncheck | 02.07.2026 | „two independent implementations … must produce byte-identical canonical bytes"; sonst bedeutet „recomputable" nichts | Derselbe Maßstab, werkzeugseitig |

Nicht aufgenommen (kein Datum in der Quelle belegbar): `gateway-fm/oz-policy-builder` *CANONICAL-HASHING* (inhaltlich der
beste Treffer — „a hash is only evidence if someone other than its author can recompute it" —, aber ohne Datum) ·
`chiragrajputuss-code/deposition` *008-canonical-json* · `InterCooperative-Network/icn` *CANONICAL_ENCODING* ·
`bartytime4life/Kansas-Frontier-Matrix` *CANONICALIZATION* (nur Inhaltsdaten) · `usebag/bag` *SPEC* (Datumsangaben
nur im Text) · `bsv-blockchain/dpp` *fixtures* · `OpenAgentsInc/openagents` *ch093* · IETF-127-Hackathon-Folien
(Datum nur als Veranstaltungstag) · protobuf.dev *Serialization is not canonical*.

**Der geschlossene Punkt: „Snapshot-Rezept maschinenlesbar und `status` korrekt benannt" (Liste 44, Befund am `snapshot`-Block).**
`SNAPSHOT_REGEL` behauptete „status null als leeres Feld" — tatsächlich schreibt der Bericht dort den **letzten
gespeicherten** Status (`urteil_fuer_lauf`: `status or letzter`), also bei den alten Läufen `running`. Genau daran
scheiterte meine eigene Nachrechnung in Zyklus 32; die Prosa wurde damals nicht korrigiert. Jetzt gilt:

- `snapshot.regel` sagt, was gilt (`status` = letzter gespeicherter Status, **nicht** null).
- Neu `snapshot.rezept` als **maschinenlesbare** Fassung: `hash`, `kodierung`, `praefix`, `felder`,
  `feld_trenner`, `zeilen_trenner`, `sortierung(_feld)`, `status_regel`, `status_leer`,
  `widerspruch_abbildung/-wahr/-falsch`, `zahlen`. Wer diese Felder befolgt, kommt ohne den Code aus.
- Ein Test baut die Id **nur** aus diesem Rezept plus den Zeilen der Antwort nach.
- Die Prüfstand-Karte nennt das Rezept neben der Snapshot-Id.

Die anderen offenen Punkte aus Liste 44 sind heute nicht schließbar: R/W/X und Provider (Nutzerentscheidung),
Berichtssignatur (Schlüssel **und** zweiter Zeitanker), Alarm-Zustellweg (Owner), Aufbewahrung je Klasse (Policy),
OWASP-Export (Spec nicht belegbar), Browser-Optik (Preview verlangt „Sign-in required"), Trace je Lauf / „held" /
`record_*` (kernel-blockiert), die vier alten `running`-Läufe (nicht anzufassen).

**Echt gemessen am laufenden Kernel (PID 14337, `GET /` und `/healthz` je 200)**

| Prüfung | Ergebnis |
|---|---|
| `GET /api/evidence/report?limit=500` | **200** · `laeufe 42`, `db_zeilen 1112`, `zeilen 42` (keine Kürzung) · `urteile {nicht_belegbar 22, fraglich 5, ohne_behauptung 15}`, `belegt 0` · `widerspruch 27 / gezeigt 20 / gekuert true` |
| Snapshot | `snapshot.id 3fc36ce4…f453e` · `etag W/"3fc36ce4…"` · `regel` enthält „**nicht null**" · `rezept.felder = [id, erstellt, status, urteil, erlaubt, pruefungen, widerspruch]` |
| unabhängige Nachrechnung (separater Prozess, `isaac.db`+`audit.jsonl` ro, **nur** vom HTTP-Rezept gesteuert) | `db 1112 · echt 42 · {nicht_belegbar 22, fraglich 5, ohne_behauptung 15} · 27 Widersprüche`; SHA-256 mit dem **Rezept** = **`3fc36ce4…`** → **GLEICH** mit `snapshot.id` **und** `ETag` |
| Gegenprobe mit der **alten** Prosa (`status` leer, wenn kein terminaler Status) | `19f50684…` — **≠ HTTP**. Der Fehler war real; das korrigierte Rezept trifft exakt |
| Zahlenabgleich | `laeufe`, `db_zeilen`, `urteile`, `widerspruch` je **GLEICH** |
| unverändert offen | `belegt 0`; R1 nicht erreicht; die vier alten Läufe `7c2624d4`, `cd421536`, `7bd3ebcd`, `f65e4920` weiter `running` und in den 27 Widersprüchen |

**Was sich gegenüber Zyklus 34 geändert hat — und warum.** Lauszahl **39 → 42**, Zeilen **1109 → 1112**, `ohne_behauptung`
**12 → 15**: der erste Boot legte drei echte Goal-Läufe an, die `failed` enden (also `ohne_behauptung`, keine
Widersprüche). `widerspruch_anzahl` bleibt **27**, `gezeigt 20`, `gekuerzt true`. `belegt 0`, R1 offen. Unverändert:
3 Berichtsgleichungen, 3 Seitenprüfungen, ETag/304 aus Zyklus 33, Grenzangabe der Widerspruchs-Liste aus Zyklus 34.

**Prüfungen.** Block A **460 OK** (292,9 s, +1 neuer Test) im Hintergrundlauf mit eigener Statusdatei
(`A_STATUS=0`), Block B **114 OK** (72,4 s) = **574**, kein Verlust (459/114 → 460/114). `sanity_check.py` →
`Ergebnis: OK`; `node --check` → OK (1 Scriptblock, 212 669 Zeichen). `data/`-Basis **vor** dem ersten Kernelstart
(`db8acce2…`, 33 Dateien) → nach dem Stopp `484d844e…`, nach Block A **und** B unverändert (Exit 0).
Kernel-Schreibvorgänge separat, **8 Dateien** (beide Starts zusammen; der zweite änderte nur Zustandsdateien, keine
Läufe): `audit.jsonl`, `isaac.db` (+3 Goal-Läufe), `background_state.json`, `decay_state.json`,
`goal_digest_state.json`, `instincts.json`, `owner_goals.json`, `task_tool_states.json`. Getrackter Baum
(`072ab8f1…`, 822 Dateien, vor dem ersten Start): `monitor_evidence.py`, `dashboard.html`,
`tests_dashboard_render.py` — nach den Blöcken unverändert bis auf diese drei.

Neu: `test_the_snapshot_recipe_alone_reproduces_the_id` (baut die Id ausschließlich aus `snapshot.rezept` nach,
prüft Feldliste, `status_regel` = „letzter gespeicherter Status", „nicht null" in der Prosa und `etag`);
`test_the_report_card_names_the_snapshot_and_a_changed_bestand` prüft zusätzlich „Rezept: id|erstellt|status" in der
Karte.

**Bewusst nicht geprüft:** Browser-Optik (die Preview verlangt weiter „Sign-in required") — geprüft sind Markup im
Node-Harness und echte HTTP-Antworten; kein Chat-Lauf in diesem Takt (die Zahlen stammen aus Boot + Bestand);
Signatur des Berichts und zweiter Zeitanker; `belegt`/R1; Provider; R/W/X-Erteilung; zweites Backup-Medium;
Keyset/Rotation; EU-AI-Act-Fenster.

**Commit dieses Zyklus:** `7251c9b` — Code (`monitor_evidence.py`, `dashboard.html`), Tests
(`tests_dashboard_render.py`) und dieser Log-Abschnitt; Listenrevision **45** im Artifact (9 neue datierte Fundstellen,
10 verworfene ohne belegbares Datum). Der Hash-Nachtrag ist ein eigener, zweiter Commit.

### Zyklus 36 · 04.12.2026 · Eine Id aus dem Bericht ist wieder auffindbar — ohne Blättern

**Prüfung des Ist-Stands aus Zyklus 35 (zuerst, vor jeder Arbeit)**

| Prüfung | Befund |
|---|---|
| Commits | `7251c9b` und `f48d358` im Verlauf, `HEAD = f48d358` |
| Remote-Verweis | `git ls-remote --heads origin …` → **`f48d358a8f60…`**, identisch mit `HEAD` |
| Kernel | lief **nicht** (`/healthz` → `000`); nur der fremde Prozess `11884` mit leerem `cwd` war da — unangetastet |
| Bestand vor dem Boot | `SELECT COUNT(*) FROM task_results` → **1112** Zeilen (42 echte Läufe) — deckt sich mit der Vorgabe |
| nach dem Boot (#1) | `laeufe **45**`, `db_zeilen **1115**`, `widerspruch 27 / gezeigt 20 / gekuerzt true`, `belegt 0`, `ohne_behauptung 18`, `snapshot ad28be8d…` |
| Abweichung zur Vorgabe (42/1112, `snapshot 3fc36ce4…`) | **erklärt, kein Defekt:** der Boot legte drei echte Goal-Läufe an (1112 → 1115). `widerspruch`, `gezeigt`, `gekuerzt` und `belegt 0` sind unverändert; nur Laufzahl, Zeilenzahl, `ohne_behauptung` (15 → 18) und damit die Snapshot-Id folgen daraus. Sonst wich **nichts** ab |

Kein fehlender Push, kein rotes Testband, keine unerklärte Zahl. Drei Kernelstarts in diesem Takt: #1 für diese Prüfung
(alter Code), #2 für die Messung nach der Änderung, #3 nach den Testblöcken (Endzustand). #2 legte **keine** weiteren
Läufe an, #3 wieder **drei** — benannt, nicht geglättet (siehe Ende).

**Recherche (neu seit Liste Rev 45, keine Dublette; Datum = Veröffentlichung/Stand in der Quelle)**

| Eintrag | Datum | Kern | Für Isaac |
|---|---|---|---|
| Squirrelscan, *Get an audit run's report* — https://docs.squirrelscan.com/api/audits/get-report | 23.11.2026 | 404 bedeutet dort **zwei** Dinge („gibt es nicht" und „noch nicht fertig"); der Ausweg ist ein Feld `runStatus` in der Fehlerantwort | Ein Detail-Abruf, der Unbekanntes nicht von „noch nichts" trennt, ist nicht belegbar |
| Squirrelscan, *Get an audit run* — https://docs.squirrelscan.com/api/audits/get | 26.11.2026 | `reportAvailability: ready\|pending\|none` — „so a client stops guessing from a missing report" | Der Zustand gehört in die Antwort, nicht in die Vermutung des Lesers |
| github/rest-api-description, Issue #7369 — https://github.com/github/rest-api-description/issues/7369 | 24.10.2026 | 404, obwohl die Id direkt aus der API stammte; erst am 12.11. behoben | Genau die Falle, die `run=<id>` nicht haben darf |
| Cross Mini App, *The Cheapest Version Is the One Nobody Ships* — https://crossminiapp.com/en/blog/mini-program-api-versioning | 23.11.2026 | „Change an opaque ID's format → Stop parsing IDs by shape"; toleranter Leser statt Versionsbump | Ids werden verglichen, nicht gedeutet |
| voxgig, *How to choose the HTTP status for each error* — https://voxgig.com/howto/choose-the-http-status-for-each-error | 30.11.2026 („Verified") | „no status means two things" — je Fehlerklasse genau ein Status, aufgeschrieben | 400 nur für Aufruffehler, nie für „nicht gefunden" verkleidet |
| API Evangelist, *The API Design Guide* — https://papers.apievangelist.com/api-design-guide | November 2026 (Version 1.0, Stand 26.11.2026) | Erhebungen über 1 029 Dokumente: Version im Pfad ist meist still, `cursor`/`offset` gemischt | Eine Semantik pro Endpunkt, nicht zwei |
| md.eknath.dev, *NoCodeREST: The Small Decisions…* — https://md.eknath.dev/posts/software-development/nocoderest-the-small-decisions-that-make-a-backend-usable/ | 03.12.2026 | „IDs are for the machine"; Ids bleiben stabile Locators, Namen sind für Menschen | Der Nachschlageweg führt über die Id, nicht über eine Anzeige |
| SukramJ/openccu-loom, *ADR 0028 Contract digest* — https://github.com/SukramJ/openccu-loom/blob/main/docs/adr/0028-contract-digest-and-version-guard.md | 11.06.2026 | Kanonischer Digest „trivially reproducible in any language"; Vertragsänderung ohne Versionssprung merged nicht mehr | Rezept + Versionssprung gehören zusammen |

Bewusst ausgelassen (kein Datum in der Quelle): AxonFlow *Audit API* · Vanta *Get an audit evidence item by ID* ·
LangSmith *Get a single run* · phuongnse/axis *record-audit* und *record-api* · Campfire *Get one audit log entry* ·
chr33s/iso *iso-audit* · Control Plane *Get an audit event by ID* · Brok3nnn/world-api *recipes* · octomind
*api-design* · webdev.cloud *OpenAPI Workflow* (Publish-Datum und Seitendatum widersprechen sich).

**Der geschlossene Punkt: „Eine Id aus dem Bericht ist wieder auffindbar" (Befund an Liste 45).**
Liste 45 führt als offen: Browser-Optik (Preview „Sign-in required"), R/W/X und Provider (Nutzerentscheidung),
Berichtssignatur mit zweitem Zeitanker, Alarm-Zustellweg, Aufbewahrungspolicy, OWASP-Export, Trace je Lauf/„held"/
`record_*` (kernel-blockiert), die vier alten `running`-Läufe (nicht anzufassen) und `belegt 0`/R1. **Keiner davon ist
heute ohne Nutzerentscheidung schließbar** — deshalb der nächste belegbare Mangel im Bericht selbst: der Bericht nennt
Ids (`widerspruch`, `unknown`, `zeilen`), aber es gab keinen Weg, eine einzelne Id nachzuschlagen, ohne Seiten zu
blättern. Neu:

- `GET /api/evidence/report?run=<id>` liefert **genau diese Zeile** — dieselbe Lesung (`urteil_fuer_lauf`), dieselben
  Regeln, dieselbe Snapshot-Id; die Zahlen und Gleichungen gelten weiter für den **ganzen** Bestand.
- `seite.fokus`, `seite.fokus_regel`, `fokus{id, im_bestand, position, von, regel, bedeutung}`; drei eigene
  Seitenprüfungen (genau eine Zeile, Position = angekündigte Position, kein Cursor).
- Unbekannte Id → **400** `Lauf nicht im Bestand: …`; `run` leer → **400**; `run` mit `limit` oder `cursor` → **400**
  (keine stille Bevorzugung). Kein **304** auf eine Fokus-Antwort — der Client will die Zeile, nicht „unverändert".
- Prüfstand-Karte: Feld + Knopf „Lauf holen" und die Zeile `Fokus <id> · Position n von m · genau diese Zeile,
  Zahlen für den ganzen Bestand · Fokusprüfung ✓`.

**Echt gemessen am laufenden Kernel (Boot #2, PID 19305, `GET /` und `/healthz` je 200)**

| Prüfung | Ergebnis |
|---|---|
| `?run=<id>` (Id aus `widerspruch`, `087b5aa2…`) | **200** · `zeilen 1` · `fokus.position 0 von 45` · Zeile **identisch** mit der Zeile im vollen Bericht · `snapshot` **gleich** · `ETag` **gleich** · `seite.fokus true`, `hat_mehr false`, `stimmig true` |
| Seitenprüfungen der Fokus-Antwort | `1 = 1`, `0 = 0`, `0 = 0`, `0 = 0` — alle `ok` |
| `?run=7c2624d4…` (alter `running`-Lauf) | **200** · `status running`, `urteil nicht_belegbar` · `position 5 von 45` · Zeile **identisch** |
| `?run=gibtsnicht` | **400** `Lauf nicht im Bestand: gibtsnicht` |
| `?run=<id>&limit=5` | **400** `run und limit schließen sich aus — ein Lauf oder ein Seitenfenster` |
| `?run=` | **400** `run ist leer` |
| unabhängige Nachrechnung (separater Prozess, `isaac.db` ro + `audit.jsonl`, **kein** Berichts-Code) | Zeile vorhanden · `status running` · `erlaubt 0` · `pruefungen 3` · `widerspruch true` → **alle vier gleich** der HTTP-Zeile; `db_zeilen 1115 = COUNT(*)` ✓; `laeufe 45` = echte Läufe nach der aus dem `SMOKE_REGEL`-Text **nachgebauten** Regel (provider 987 + testbeschreibung 83 = 1070 Smoke) ✓ |

**Neuer Befund aus dieser Nachrechnung (offen, absichtlich nicht dieser Takt).** Der Bericht nennt `smoke` **nicht**:
`laeufe 45` neben `gelesen 1115` ist innerhalb der Antwort nicht auflösbar (die 1 070 Smoke-Zeilen stehen weder in
`bestand` noch in einer Regel). Nachrechenbar ist es nur über den Regeltext im Code. Das ist ein eigener Punkt
(Berichts-Transparenz) und steht ab jetzt als **oberster Kandidat für Zyklus 37** in Liste 46 — nicht halb mitgemacht.

**Was sich gegenüber Zyklus 35 geändert hat — und warum.** Laufzahl **42 → 45** (drei Goal-Läufe des Boots #1),
Zeilen **1112 → 1115**, `ohne_behauptung` **15 → 18** (die drei neuen Läufe enden `failed`, also ohne Behauptung).
`widerspruch` bleibt **27** / gezeigt **20** / `gekuerzt true`; `belegt 0`; R1 offen. Snapshot **`3fc36ce4… → ad28be8d…`**: neue
Zeilen ändern den Bestand, also die Id — genau die Zusage aus Zyklus 32. Nach dem dritten Start (Endzustand) steht der
Bericht bei **48 Läufen / 1118 Zeilen**, `snapshot c44bdab1…`, `widerspruch` **27**, `belegt 0`; `?run=7c2624d4` liegt dort
weiter auf `position 5 von 48`, `stimmig true`. Dass Start #2 **keine** und Start #3 **drei** Goal-Läufe anlegte, ist
Kernel-Verhalten über Starts hinweg (Goal-Digest-Dedupe), keine Wirkung dieser Änderung — benannt, nicht korrigiert.

**Prüfungen.** Block A **463 OK** (298,1 s; 460 + 3 neue Tests), Block B **114 OK** (76,0 s) = **577**, kein Verlust
(460/114 → 463/114). Beide Blöcke **zweimal** grün: einmal mit laufendem Kernel (463/114) und einmal mit **gestopptem**
Kernel (463/114), damit die `data/`-Aussage nicht von Kernel-Schreibvorgängen verdeckt wird. `sanity_check.py` →
`Ergebnis: OK`; `node --check` → OK (1 Scriptblock, 213 917 Zeichen). `data/`-Basis vor dem ersten Start
**`484d844e…`** (33 Dateien); nach den Boots `5d30a068…`, nach dem Stopp `c6c40eb6…`, nach **beiden Blöcken unverändert
`c6c40eb6…`** (Exit 0). Kernel-Schreibvorgänge einzeln: **8 Dateien** durch die Starts (`audit.jsonl`,
`isaac.db` +3 Goal-Läufe je Start #1 und #3, `background_state.json`, `decay_state.json`, `goal_digest_state.json`,
`instincts.json`, `owner_goals.json`, `task_tool_states.json`); während der Tests mit laufendem Kernel zusätzlich
`audit.jsonl` und `instincts.json` (Herzschlag/Instinkt-Zustand des Kernels — deshalb die Gegenprobe mit gestopptem
Kernel). Getrackter Baum (`49f36b0f…`, 822 Dateien): `dashboard.html`, `monitor_evidence.py`, `monitor_server.py`,
`tests_dashboard_render.py` — nichts sonst.

Neu: `test_one_run_can_be_looked_up_by_its_id` (Zeile identisch, Position, Snapshot gleich, `400`-Fälle `run` leer /
unbekannt / mit `cursor`), `test_one_run_over_real_http_is_the_same_row` (200 + gleicher `ETag`, **kein** 304,
400 für unbekannt/`limit`/leer), `test_the_report_card_names_the_focused_run` (Karte: Fokuszeile, Feld, Knopf).

**Bewusst nicht geprüft:** Browser-Optik (die Preview verlangt weiter „Sign-in required") — geprüft sind Markup im
Node-Harness und echte HTTP-Antworten; kein Chat-Lauf in diesem Takt; keine Signatur, kein zweiter Zeitanker; kein
`belegt`/R1; Provider, R/W/X-Erteilung, Backup auf ein zweites Medium, Keyset/Rotation, EU-AI-Act-Fenster bleiben
Nutzerentscheidung. Die vier alten `running`-Läufe (`7c2624d4`, `cd421536`, `7bd3ebcd`, `f65e4920`) sind unangetastet —
`7c2624d4` wurde nur gelesen.

**Commit dieses Zyklus:** `33b70f7` — Code (`monitor_evidence.py`, `monitor_server.py`, `dashboard.html`), Tests
(`tests_dashboard_render.py`) und dieser Log-Abschnitt; Listenrevision **46** im Artifact (9 neue datierte Fundstellen,
11 verworfene ohne belegbares Datum, 1 neuer offener Punkt). Der Hash-Nachtrag ist ein eigener, zweiter Commit.

### Zyklus 37 · 04.12.2026 · Die Zeilen, die keine Läufe sind, stehen jetzt in der Antwort

**Prüfung des Ist-Stands aus Zyklus 36 (zuerst, vor jeder Arbeit)**

| Prüfung | Befund |
|---|---|
| Commits | `33b70f7` und `0b96b0c` im Verlauf, `HEAD = 0b96b0c` |
| Remote-Verweis | `git ls-remote --heads origin …` → **`0b96b0c6c9e0…`**, identisch mit `HEAD` |
| Kernel | lief (PID 23194, `cwd` = Projekt), `GET /` **200**, `/healthz` **200** — kein Neustart nötig |
| Bericht | `laeufe **48**`, `db_zeilen **1118**`, `gelesen 1118`, `widerspruch 27 / gezeigt 20 / gekuerzt true`, `belegt 0`, `ohne_behauptung 21`, `snapshot **c44bdab1**…`, `?run=7c2624d4` → `position 5 von 48`, `stimmig true` |
| Abweichung zur Vorgabe | **keine** — die Vorgabezahlen passen Zahl für Zahl. Der Boot legte diesmal **keine** Goal-Läufe an (Goal-Digest-Dedupe), der Bestand blieb bei 48/1118 |

Kein fehlender Push, kein rotes Band, keine unerklärte Zahl. Der Kernel wurde nur für die Messung und die `data/`-Gegenprobe
gestoppt und am Ende neu gestartet (PID 26628) — auch dieser Start fügte **keine** Läufe hinzu.

**Recherche (neu seit Liste Rev 46, keine Dublette; Datum = Veröffentlichung/Stand in der Quelle)**

| Eintrag | Datum | Kern | Für Isaac |
|---|---|---|---|
| OpenAgentSkill, *Count Rows or Measured Values? Define Your Data Agent's Denominator* — https://www.openagentskill.com/blog/data-agent-row-count-measured-value-denominator | 18.10.2026 | „Group totals must reconcile to the eligible source population"; Row-Zahl, gemessene Werte und fehlende Labels sind **drei** Größen | Genau die 1118-vs-48-Frage: Zeilen, gemessene Läufe, Ausschlüsse getrennt nennen |
| NoxOrigin, *The Filter That Silently Excludes Money* — https://noxorigin.com/blog/the-filter-that-silently-excludes-money | 04.10.2026 | ein Filter „einmal gesetzt und von allen geerbt" senkt stillschweigend den Nenner; eine 46 020-Lücke in vier Dokumente zerlegt | Die Lücke muss in der Antwort stehen, nicht im Kopf des Lesers |
| matomo-org/matomo, Issue #25588 — https://github.com/matomo-org/matomo/issues/25588 | 25.10.2026 | „Filtered total" summiert die falsche Menge: 279 806 statt 15 760 | Eine Summe über die falsche Teilmenge ist der klassische Berichtsfehler |
| openobserve/openobserve, Issue #15266 — https://github.com/openobserve/openobserve/issues/15266 | 12.10.2026 | Trace-Filter zählt Spans unter; die Auswahl soll Treffer wählen, die Zusammenfassung aber **alle** Spans umfassen | Auswählen ≠ Zählen — beides getrennt ausweisen |
| cirra.ai, *Salesforce Report Count Changes When You Hide Details* — https://cirra.ai/articles/salesforce-report-count-changes-hide-details | 09.11.2026 (aktualisiert 30.11.2026) | „Step 1: Define the intended denominator" — versteckte Details ändern die gezählte Population | Erst den Nenner schreiben, dann zählen |
| daily.dev, *Your list endpoint filters the rows. Does the total count?* — https://daily.dev/posts/your-list-endpoint-filters-the-rows-does-the-total-count--xpbxxbdsy | 24.11.2026 | Total und Liste können auseinanderlaufen; wenn ein exaktes Total zu teuer ist, Total weglassen statt lügen | Lieber ein benanntes Total als ein falsches |
| dev.to, *A CSV cleanup is incomplete until its row counts reconcile* — https://dev.to/tihmlo_90/a-csv-cleanup-is-incomplete-until-its-row-counts-reconcile-2j6g | 23.11.2026 | „input rows = clean rows + excluded rows + unresolved review rows" — jede Klasse benannt, sonst hält die Gleichung nicht | Das Muster der neuen vierten Gleichung |
| Stackmatix, *Dimension Filter Expression Review* — https://www.stackmatix.com/blog/ga4-data-api-reporting-control-dimension-filter-expression-review | 24.11.2026 | „List known exclusions beside the included population. An exclusion is not a discarded row: it needs a reason, an owner, and a next check" | Ausschluss mit Grund, nicht nur als Zahl |
| TestMu AI, *Test a Filtered Report and What It Leaves Out* — https://www.testmuai.com/use-cases/kane-cli/report-run-and-filter/ | 30.09.2026 | „Naming the excluded record and the reason is what turns this from a row check into a filter check" | Die Smoke-Gründe gehören in die Antwort |

Bewusst ausgelassen (kein Datum in der Quelle belegbar): Rightmark *Dataset Subset Filter Evidence* (die Quelle nennt
nur Prüfdaten vom 22.10.2026, keine eigenen Daten) · W3C *Data on the Web Best Practices* / PROV-O (undatiert).

**Der geschlossene Punkt: „Der Bericht nennt die Zeilen, die keine Läufe sind" (Liste 46, Befund aus Zyklus 36).**
Der Bericht las 1 118 Zeilen und zählte 48 Läufe — die 1 070 übrigen Zeilen standen in keinem Feld, also war
`laeufe` neben `gelesen` innerhalb der Antwort nicht auflösbar. Jetzt gilt:

- `bestand.smoke` (nicht gezählte Zeilen), `bestand.echt` (gezählte), `bestand.smoke_gruende` (je Grund: `provider:…`,
  `test-id`, `testbeschreibung`), `bestand.smoke_regel` (die Regel im Klartext) und `bestand.smoke_bedeutung`
  („`laeufe + smoke = gelesen`").
- `quelle` nennt die Aufteilung: „… 1118 von 1118 Zeilen; **48 echte Läufe + 1070 Smoke-Zeilen**, kein 200-Zeilen-Fenster".
- **Vierte Gleichung** im Bericht: `Läufe + Smoke-Zeilen = gelesene Zeilen` (Nenner: Smoke-Zeilen nach der Regel in
  `bestand.smoke_regel`); `abgleich.geprueft` geht damit **3 → 4**.
- Prüfstand-Karte: `#pruef-report-smoke` — „1118 Zeilen gelesen = 48 echte Läufe + 1070 Smoke-Zeilen
  (provider:benchmark-provider: 949 · provider:mock-provider: 38 · testbeschreibung: 83) · Regel: …".
- Die geurteilte Menge ändert sich **nicht**: `snapshot.id` und `ETag` bleiben `c44bdab1…`, weil die Id über die
  geurteilten Zeilen gebildet wird. Die neue Angabe ist eine Sicht auf dieselben Rohzeilen, kein neues Urteil.

Die anderen Punkte aus Liste 46 fielen weg: Browser-Optik (Preview „Sign-in required"), R/W/X und Provider
(Nutzerentscheidung), Berichtssignatur mit zweitem Zeitanker, Alarm-Zustellweg, Aufbewahrungspolicy, OWASP-Export,
Trace je Lauf/„held"/`record_*` (kernel-blockiert), die vier alten `running`-Läufe (nicht anzufassen), `belegt 0`/R1.

**Echt gemessen am laufenden Kernel (PID 24714, `GET /` und `/healthz` je 200)**

| Prüfung | Ergebnis |
|---|---|
| `GET /api/evidence/report` | **200** · `laeufe 48` · `gelesen 1118` · `db_zeilen 1118` · `smoke **1070**` · `echt 48` · `smoke_gruende {provider:benchmark-provider 949, provider:mock-provider 38, testbeschreibung 83}` |
| vierte Gleichung | `Läufe + Smoke-Zeilen = gelesene Zeilen` → **`1118 = 1118`**, `ok true`; `abgleich {stimmig true, geprueft 4}` |
| `quelle` | „… (ganzer Bestand: 1118 von 1118 Zeilen; **48 echte Läufe + 1070 Smoke-Zeilen**, kein 200-Zeilen-Fenster)" |
| unverändert | `widerspruch 27 / gezeigt 20 / gekuerzt true`, `belegt 0`, `ohne_behauptung 21`, `snapshot c44bdab1…`, `?run=7c2624d4` → `position 5 von 48`, `stimmig true` |
| unabhängige Nachrechnung (separater Prozess, `isaac.db` ro, Regel **aus dem Text neu gebaut**, kein Berichts-Code) | 1 118 Zeilen → `echt **48**`, `smoke **1070**`, Gründe `{provider:benchmark-provider 949, provider:mock-provider 38, testbeschreibung 83}` — **alle sechs Werte gleich** (`gelesen`, `laeufe`, `smoke`, `smoke_gruende`, `db_zeilen`, Gleichung) |

**Was sich gegenüber Zyklus 36 geändert hat — und warum.** Laufzahl **48 = 48**, Zeilen **1118 = 1118**, `widerspruch` **27**
(20 gezeigt, gekuerzt), `belegt 0`, `ohne_behauptung` **21**, `snapshot`/`ETag` **c44bdab1** — alle unverändert, weil dieser
Takt nur Felder hinzufügt und kein Urteil ändert. Geändert hat sich `gleichungen 3 → 4` und `abgleich.geprueft 3 → 4`
(die neue Gleichung) sowie `bestand` um fünf Felder.

**Prüfungen.** Block A **466 OK** (304,1 s; 463 + 3 neue Tests), Block B **114 OK** (74,7 s) = **580**, kein Verlust
(463/114 → 466/114). Beide Blöcke mit **gestopptem** Kernel gelaufen, damit die `data/`-Aussage nicht von
Kernel-Schreibvorgängen verdeckt wird. `sanity_check.py` → `Ergebnis: OK`; `node --check` → OK (1 Scriptblock,
214 416 Zeichen). `data/`-Basis nach dem Stopp **`bc377fe0…`** (33 Dateien) → nach **beiden Blöcken unverändert
`bc377fe0…`**. Kernel-Schreibvorgänge des abschließenden Starts **einzeln benannt**: `audit.jsonl`,
`background_state.json`, `decay_state.json`, `instincts.json` — `isaac.db` **unverändert** (dieser Start legte keine
Goal-Läufe an). Getrackter Baum (`83895cba…`, 822 Dateien) vor den Blöcken → unverändert bis auf `dashboard.html`,
`monitor_evidence.py`, `tests_dashboard_render.py`.

Neu: `test_the_unnamed_rows_are_named_and_reconcile` (2 echte + 1 `cp_` + 1 `stub` → `smoke 2`, Gründe
`{provider:stub, test-id}`, Gleichung `4 = 4`, `stimmig`), `test_the_report_names_the_rows_it_did_not_count` (echtes HTTP:
`gelesen 3 = laeufe 2 + smoke 1`, `smoke_gruende {provider:stub: 1}`, `quelle`, letzte Gleichung, `geprueft 4`, Smoke-Zeile
nicht in `zeilen`), `test_the_report_card_reconciles_rows_and_runs` (Karte: Aufteilung, Gründe, Regel).

**Einordnung nach `AGENTS.md` / `docs/SYSTEM_TAXONOMY.md`:** Kategorie **C (Observability)** mit Anzeige in **D (UI)** —
ausdrücklich **kein** Fortschritt der kognitiven Kernel-Fähigkeit (A). Geändert wurden nur `monitor_evidence.py`
(Bericht/Cache-Meta), `dashboard.html` (Karte) und `tests_dashboard_render.py`; Kernel, Executor, Memory, Governance
nicht angefasst.

**Bewusst nicht geprüft:** Browser-Optik (die Preview verlangt weiter „Sign-in required") — geprüft sind Markup im
Node-Harness und echte HTTP-Antworten; kein Chat-Lauf in diesem Takt; keine Signatur, kein zweiter Zeitanker; kein
`belegt`/R1; Provider, R/W/X-Erteilung, Backup auf ein zweites Medium, Keyset/Rotation, EU-AI-Act-Fenster bleiben
Nutzerentscheidung. Die vier alten `running`-Läufe (`7c2624d4`, `cd421536`, `7bd3ebcd`, `f65e4920`) sind unangetastet.

**Commit dieses Zyklus:** `e7866b1` — Code (`monitor_evidence.py`, `dashboard.html`), Tests
(`tests_dashboard_render.py`) und dieser Log-Abschnitt; Listenrevision **47** im Artifact (9 neue datierte Fundstellen,
2 verworfene ohne belegbares Datum). Der Hash-Nachtrag ist ein eigener, zweiter Commit.

### Zyklus 38 · 04.12.2026 · Beide Antworten nennen jetzt denselben Nenner

**Prüfung des Ist-Stands aus Zyklus 37 (zuerst, vor jeder Arbeit)**

| Prüfung | Befund |
|---|---|
| Commits | `e7866b1` und `59f1bf7` im Verlauf, `HEAD = 59f1bf7` |
| Remote-Verweis | `git ls-remote --heads origin …` → **`59f1bf7949bd…`**, identisch mit `HEAD` |
| Kernel | lief (PID 26628), `GET /` **200**, `/healthz` **200** |
| Bericht | `laeufe **48**`, `gelesen 1118`, `smoke **1070**` mit den drei Gründen, `widerspruch 27 / gezeigt 20 / gekuerzt true`, `belegt 0`, vierte Gleichung **`1118 = 1118`**, `abgleich {stimmig true, geprueft 4}`, `snapshot **c44bdab1**…`, `?run=7c2624d4` → `position 5 von 48`, `stimmig true` |
| Abweichung zur Vorgabe | **keine** — alle Vorgabezahlen stimmen |

**Der Befund, der den Punkt bestimmt hat:** derselbe Bestand wird von **zwei** Endpunkten beantwortet. `/api/evidence/report`
war seit Zyklus 37 vollständig; `/api/evidence/behauptung` meldete `laeufe 48` neben `gelesen 1118` **ohne** `smoke`,
ohne Gründe und mit **drei** statt vier Gleichungen — also genau der Mangel, der im Bericht schon geschlossen war,
stand in der zweiten Antwort noch offen. Zwei Antworten über denselben Bestand, die verschiedene Nenner nennen, sind
der klassische Widerspruch.

**Recherche (neu seit Liste Rev 47, keine Dublette; Datum = Veröffentlichung/Stand in der Quelle)**

| Eintrag | Datum | Kern | Für Isaac |
|---|---|---|---|
| icommunix, *Building contact-centre reporting pipelines with explicit metric definitions* — https://icommunix.com/insights/contact-centre-data-pipelines | 01.11.2026 | „Capture source/mapping/metric versions, permitted coverage markers, accepted/exception populations and the measure's numerator and denominator" | Nenner und Ausnahmen gehören zum Vertrag jeder Antwort |
| DataKitchen, *Why do two dashboards show different numbers?* — https://datakitchen.io/answers/why-do-two-dashboards-show-different-numbers/ | 20.10.2026 | beide können „funktionieren" und trotzdem abweichen; der Ausweg ist **eine** autoritative Definition, getestet | Zwei Endpunkte dürfen nicht zwei Definitionen haben |
| ones.com, *Why Do Data Analysis Results Seem Inconsistent Across Reports?* — https://ones.com/blog/why-do-data-analysis-results-seem-inconsistent-across-reports | 22.10.2026 | „A percentage does not match the underlying count"; „One report includes … test records" | Genau die Smoke-Zeilen-Frage |
| oneuptime, *Write Prometheus Ratio Alerts When Labels Differ* — https://oneuptime.com/blog/post/2026-11-21-prometheus-ratio-alert-label-matching/view | 21.11.2026 | Zähler und Nenner mit verschiedenen Labels ergeben „nichts" — die Populationen müssen zusammenpassen | Gleiche Population auf beiden Seiten |
| oneuptime, *Span-Metric Counter Collisions* — https://oneuptime.com/blog/post/2026-11-28-alloy-spanmetrics-multiple-instance-collisions/view | 28.11.2026 | zwei Schreiber mit identischen Labels vermischen Werte (100, 40, 105, 43) | Herkunft der Zahl muss unterscheidbar bleiben |
| credibledata, *One number for each metric* — https://www.credibledata.com/guides/conflicting-metric-definitions | 29.11.2026 | eine geschriebene Definition pro Metrik, die jeder Report liest | Eine Quelle, zwei Ansichten — nicht zwei Rechnungen |
| diacto, *Single Source of Truth Data* — https://www.diacto.com/feeds/blog/single-source-of-truth-data | 25.11.2026 | „A direct answer starts by pulling the actual query or measure behind each dashboard and comparing them line by line" | Definitionen nebeneinanderlegen, nicht diskutieren |
| dev.to (FluxH91), *EU SaaS Metrics Dashboard* — https://dev.to/fluxh91/eu-saas-metrics-dashboard-privacy-friendly-product-kpis-and-backend-counter-reconstruction-396d | 03.10.2026 | „Can it reproduce a historical answer, expose provenance …?" | Nachrechenbarkeit als Auswahlkriterium |
| Databricks, *Advanced techniques for metric views* — https://docs.databricks.com/gcp/en/uc-semantics/metric-views/advanced-techniques | Stand 25.11.2026 | Maße referenzieren bestehende Maße statt Logik zu kopieren („composability") | Der zweite Endpunkt soll dieselbe Rechnung benutzen |

Bewusst ausgelassen (kein belegbares Datum in der Quelle): keine Kandidaten in diesem Takt — alle neun Treffer
waren datiert; undatierte Treffer wurden gar nicht erst aufgenommen.

**Der geschlossene Punkt: die Behauptungs-Antwort nennt die Zeilen ohne Lauf genauso.**

- `behauptung()` trägt jetzt `smoke` (**1070**), `echt` (**54**), `smoke_gruende`, `smoke_regel`, `smoke_bedeutung`.
- `quelle` schreibt die Aufteilung aus: „… 1124 von 1124 Zeilen; **54 echte Läufe + 1070 Smoke-Zeilen**".
- **Vierte Gleichung** auch hier: `Läufe + Smoke-Zeilen = gelesene Zeilen` (`1124 = 1124`); `abgleich.geprueft` **3 → 4**.
- Prüfstand-Karte: `#pruef-behauptung-smoke` — „1124 Zeilen gelesen = 54 echte Läufe + 1070 Smoke-Zeilen
  (provider:benchmark-provider: 949 · provider:mock-provider: 38 · testbeschreibung: 83) · Regel: …".
- Keine neue Zählung: beide Endpunkte rufen dieselbe Bestandslesung (`alle_persisted_runs`) und dieselbe Regel.

Die Punkte aus Liste 47 fielen weg: Browser-Optik (Preview „Sign-in required"), R/W/X und Provider (Nutzerentscheidung),
Berichtssignatur mit zweitem Zeitanker, Alarm-Zustellweg, Aufbewahrungspolicy, OWASP-Export (Spec nicht belegbar),
Trace je Lauf/„held"/`record_*` (kernel-blockiert), die vier alten `running`-Läufe (nicht anzufassen), `belegt 0`/R1.

**Echt gemessen am laufenden Kernel (PID 27787, `GET /` und `/healthz` je 200)**

| Prüfung | Ergebnis |
|---|---|
| `/api/evidence/report` | **200** · `54 / 1124` · `smoke 1070` · `widerspruch 27 / gezeigt 20 / gekuerzt true` · `belegt 0` · `snapshot d9370f5b…` · 4 Gleichungen, `stimmig true`, `geprueft 4` |
| `/api/evidence/behauptung` | **200** · `laeufe 54` · `gelesen 1124` · `smoke 1070` · `echt 54` · `smoke_gruende {provider:benchmark-provider 949, provider:mock-provider 38, testbeschreibung 83}` · `widerspruch 27 / 20 / true` · `belegt 0` · `ohne_behauptung 27` · **4 Gleichungen**, `stimmig true`, letzte `1124 = 1124` |
| `quelle` der Behauptungs-Antwort | „… (ganzer Bestand: 1124 von 1124 Zeilen; **54 echte Läufe + 1070 Smoke-Zeilen**, kein 200-Zeilen-Fenster)" |
| unabhängige Nachrechnung (separater Prozess, `isaac.db` ro, Regel **aus dem Text neu gebaut**, kein Berichts-Code) | 1 124 Zeilen → `echt 54`, `smoke 1070`, gleiche Gründe; **beide** Endpunkte stimmen in `laeufe`, `gelesen`, `smoke`, `smoke_gruende` und in der Gleichung überein |

**Was sich gegenüber Zyklus 37 geändert hat — und warum.** Laufzahl **48 → 54**, Zeilen **1118 → 1124**,
`ohne_behauptung` **21 → 27**: der Boot dieses Takts legte **sechs** echte Goal-Läufe an (zwei Dreier-Gruppen; Zyklus 37
hatte keine), die `failed` enden und damit ohne Behauptung zählen. `smoke` bleibt **1070** (die neuen Zeilen sind keine
Smoke-Zeilen), `widerspruch` bleibt **27 / 20 / true**, `belegt 0`, `snapshot c44bdab1… → **d9370f5b…**` (neue Zeilen
ändern den Bestand). Der Endstart (PID 29776) legte **keine** weiteren Läufe an: 54/1124 stehen.

**Prüfungen.** Block A **468 OK** (313,5 s; 466 + 2 neue Tests), Block B **114 OK** (76,2 s) = **582**, kein Verlust
(466/114 → 468/114). Beide Blöcke mit **gestopptem** Kernel; `data/` danach **unverändert `ecad8c62…`** (33 Dateien).
Kernel-Schreibvorgänge des Endstarts einzeln benannt: `audit.jsonl`, `background_state.json`, `decay_state.json`,
`instincts.json` — `isaac.db` **unverändert** (keine Goal-Läufe). `sanity_check.py` → `Ergebnis: OK`;
`node --check` → OK (1 Scriptblock, 214 834 Zeichen). Getrackter Baum (`ec99b9e4…`, 822 Dateien) unverändert bis auf
`dashboard.html`, `monitor_evidence.py`, `tests_dashboard_render.py`.

Neu: `test_the_claim_answer_names_the_rows_it_did_not_count` (2 echte + `cp_` + `stub` → `smoke 2`, Gründe
`{provider:stub, test-id}`, vierte Gleichung `4 = 4`, `stimmig`, `geprueft 4`) und
`test_the_claim_card_reconciles_rows_and_runs` (Karte: Aufteilung, Gründe, „4 Gleichungen").

**Einordnung nach `AGENTS.md` / Taxonomie:** Kategorie **C (Observability)** mit Anzeige in **D (UI)** — kein
Fortschritt der kognitiven Kernel-Fähigkeit (A). Geändert: `monitor_evidence.py` (`behauptung`), `dashboard.html`
(Karte), `tests_dashboard_render.py`; Kernel, Executor, Memory, Governance nicht angefasst.

**Bewusst nicht geprüft:** Browser-Optik (die Preview verlangt weiter „Sign-in required") — geprüft sind Markup im
Node-Harness und echte HTTP-Antworten; kein Chat-Lauf in diesem Takt; keine Signatur, kein zweiter Zeitanker; kein
`belegt`/R1; Provider, R/W/X-Erteilung, Backup auf ein zweites Medium, Keyset/Rotation, EU-AI-Act-Fenster bleiben
Nutzerentscheidung. Die vier alten `running`-Läufe (`7c2624d4`, `cd421536`, `7bd3ebcd`, `f65e4920`) sind unangetastet.

**Commit dieses Zyklus:** `02d3bba` — Code (`monitor_evidence.py`, `dashboard.html`), Tests
(`tests_dashboard_render.py`) und dieser Log-Abschnitt; Listenrevision **48** im Artifact (9 neue datierte Fundstellen,
keine undatierten Kandidaten). Der Hash-Nachtrag ist ein eigener, zweiter Commit.

### Zyklus 39 · 04.12.2026 · Beide Antworten tragen denselben Namen

**Prüfung des Ist-Stands aus Zyklus 38 (zuerst, vor jeder Arbeit)**

| Prüfung | Befund |
|---|---|
| Commits | `02d3bba` und `534d923` im Verlauf, `HEAD = 534d923` |
| Remote-Verweis | `git ls-remote --heads origin …` → **`534d923df283…`**, identisch mit `HEAD` |
| Kernel | lief (PID 29776), `GET /` **200**, `/healthz` **200** |
| `/api/evidence/report` | `54 / 1124`, `smoke 1070` mit den drei Gründen, `widerspruch 27 / gezeigt 20 / gekuerzt true`, `belegt 0`, `ohne_behauptung 27`, vierte Gleichung `1124 = 1124`, `abgleich {stimmig true, geprueft 4}`, `snapshot **d9370f5b**…`, `?run=7c2624d4` → `position 5 von 54`, `stimmig true` |
| `/api/evidence/behauptung` | `54 / 1124`, `smoke 1070`, `echt 54`, dieselben Gründe, `widerspruch 27 / 20 / true`, `belegt 0`, `ohne_behauptung 27`, **4 Gleichungen**, `geprueft 4`, letzte `1124 = 1124` |
| Divergenz zwischen den Endpunkten | **keine** in den Zahlen — aber `behauptung()` trug **kein** `snapshot` und **keinen** `ETag`-Header. Gleiche Zahlen, kein Beweis, dass beide Antworten denselben Bestand beschreiben |

Das ist der Punkt: solange der zweite Endpunkt den Bestand nicht **benennt**, kann ein Leser zwei Antworten nicht
vergleichen, sondern nur hoffen, dass zwischen den Abrufen kein Lauf dazukam. Alle übrigen Punkte aus Liste 48 fielen
weg: Browser-Optik (Preview „Sign-in required"), R/W/X und Provider (Nutzerentscheidung), Berichtssignatur mit zweitem
Zeitanker, Alarm-Zustellweg, Aufbewahrungspolicy, OWASP-Export (Spec nicht belegbar), Trace je Lauf/„held"/`record_*`
(kernel-blockiert), die vier alten `running`-Läufe (nicht anzufassen), `belegt 0`/R1.

**Recherche (neu seit Liste Rev 48, keine Dublette; Datum = Veröffentlichung/Stand in der Quelle)**

| Eintrag | Datum | Kern | Für Isaac |
|---|---|---|---|
| eosrio/hyperion-tools, *ADR 0027 Declare snapshot consistency per endpoint* — https://github.com/eosrio/hyperion-tools/blob/1a38d018cbc25aef3ac35636e11761ef8c9863f3/docs/adr/0027-declare-snapshot-consistency-per-endpoint.md | 17.10.2026 („status: accepted date: 2026-10-17") | Konsistenz gehört zum Vertrag **je Endpunkt**; „Do not silently downgrade a declared consistency guarantee" | Was ein Endpunkt zusagt, muss er ausweisen — nicht der Leser erraten |
| javatask.dev, *Agents at the Data Boundary, Part 4: Pinning the Snapshot* — https://javatask.dev/blog/agents-at-the-data-boundary-part-4-pinning-the-snapshot/ | 18.11.2026 | „record a snapshot id in the tool result" — der Prüfer braucht die Id dort, wo er ohnehin hinsieht | Die Id gehört in **jede** Antwort, nicht nur in eine |
| softwarepatternslexicon, *Derived read models and freshness* — https://softwarepatternslexicon.com/python-systems-design/queries-projections-and-capacity/derived-read-models-and-freshness | 23.11.2026 | „When an operator sees v4 on the primary and v3 in the overview, compare the version … for that same tenant" | Zwei Ansichten brauchen eine vergleichbare Version |
| asyaofficial, *API Pagination Consistency* — https://www.asyaofficial.com/research/api-pagination-consistency | 16.10.2026 (akt. 29.11.2026) | Snapshot-Token statt „live walk"; die API muss sagen, ob sie live, begrenzt oder snapshot-gebunden liest | Derselbe Bestand, benannt — nicht bloss „aktuell" |
| blog.duy.dev, *Pagination Needs a Consistency Contract* — https://blog.duy.dev/pagination-consistency-contract | 07.11.2026 | „A cursor does not create a snapshot" | Cursor ≠ Bestand; die Id ist der Bestand |
| yehudabriskman.com, *One transaction, two different snapshots* — https://yehudabriskman.com/blog/postgresql-mvcc-and-statement-snapshots | 18.11.2026 | zwei Queries in einer Transaktion können zwei Snapshots sehen — „not a dirty read", trotzdem inkonsistent | Genau die Lage zweier Endpunkte auf denselben Zeilen |
| Magpie-Tools, *ADR 0017 generation-stamped snapshots* — https://github.com/Magpie-Tools/magpie-backend/blob/main/docs/adr/0017-serve-dashboards-from-shared-generation-stamped-snapshots.md | 14.11.2026 (Owner decisions) | Dashboards lesen aus einem **generation-stamped** Snapshot; „Absent parts are null, never fabricated zeros" | Ein Stempel für alle Teile eines Blattes |
| milanjovanovic.tech, *Eventual Consistency Explained* — http://milanjovanovic.tech/blog/eventual-consistency-dotnet | 27.10.2026 | „an authoritative per-entity version lets the consumer ignore duplicates and older versions" | Eine autoritative Version statt mehrerer Wahrheiten |
| softwarepatternslexicon, *Cache and view versioning (TypeScript)* — https://softwarepatternslexicon.com/ts-systems-design/replay-and-projections/cache-and-view-versioning | 24.11.2026 | Cache-Einträge versionieren, Validator vor Darstellung prüfen | ETag = Validator der Antwort |

Bewusst ausgelassen (kein im Quelltext belegbares Datum): arXiv **2611.19264** *Read Boundaries in Agent Memory*
(inhaltlich nah — „sharing one PostgreSQL snapshot" —, aber die Seite nennt kein Veröffentlichungsdatum, nur die Id).

**Der geschlossene Punkt: der zweite Endpunkt trägt denselben Snapshot-Namen (und Tag).**

- `behauptung()` liefert `snapshot {id, regel, etag, rezept, bedeutung}` — dieselbe `snapshot_id` über dieselben Zeilen,
  dieselbe `regel`, dasselbe `rezept` wie der Bericht.
- Der Handler setzt `ETag: W/"<snapshot.id>"` und `Cache-Control: no-store`; ein `If-None-Match` auf den unveränderten
  Bestand bekommt **304 ohne Body**.
- Prüfstand-Karte: `#pruef-behauptung-snapshot` — „Bestand `<id>`… — derselbe Name wie im Bericht: gleiche Id heißt
  gleicher Bestand; die Id ist aus den Zeilen nachrechenbar · `W/"…"`".

**Echt gemessen am laufenden Kernel (PID 30983, `GET /` und `/healthz` je 200)**

| Prüfung | Ergebnis |
|---|---|
| `/api/evidence/report` | **200** · `54 / 1124` · `smoke 1070` · `snapshot d9370f5b…` · `ETag W/"d9370f5b…"` |
| `/api/evidence/behauptung` | **200** · `54 / 1124` · `smoke 1070` · `snapshot d9370f5b…` · **derselbe `ETag`** · `no-store` |
| `snapshot.id` / `ETag` / `rezept` beider Antworten | **gleich** (`True`, `True`, `True`) |
| `If-None-Match` auf `behauptung` | **304**, kein Body, `ETag` unverändert |
| Id nur aus `snapshot.rezept` + den Zeilen der Antwort (kein Berichts-Code) | `d9370f5b…` = Bericht = Behauptung — **alle gleich**. (Der erste Versuch über die **Seite** mit `limit=50` ergab `fd8fd4d2…`; eine Seite ist nicht der Bestand — mit `limit=500` und allen 54 Zeilen stimmt es. Das ist die Zusage „Snapshot = Bestand, Seite = Ausschnitt", nicht ein Fehler.) |
| Rohzahlen unabhängig (separater Prozess, `isaac.db` ro) | 1 124 Zeilen → `echt 54`, `smoke 1070`, gleiche Gründe; `laeufe`, `gelesen`, `smoke` in **beiden** Endpunkten gleich |

**Was sich gegenüber Zyklus 38 geändert hat — und warum.** Bei der Messung (Boot #1) alles unverändert: **54 / 1124**,
`smoke 1070`, `widerspruch 27 / 20 / true`, `belegt 0`, `ohne_behauptung 27`, `snapshot d9370f5b…` — dieser Start legte
**keine** Goal-Läufe an. Der Endstart (PID 569) legte **drei** an: **57 / 1127**, `ohne_behauptung 30`, `snapshot
c9292b12…`; `smoke` bleibt **1070**, `widerspruch` **27**, `belegt 0`, und beide Endpunkte tragen auch dort denselben
Namen und `ETag`.

**Prüfungen.** Block A **471 OK** (317,8 s; 468 + 3 neue Tests), Block B **114 OK** (75,0 s) = **585**, kein Verlust
(468/114 → 471/114). Beide Blöcke mit **gestopptem** Kernel; `data/` danach **unverändert `a2f6fb06…`** (33 Dateien).
Kernel-Schreibvorgänge des Endstarts einzeln: **8 Dateien** (`audit.jsonl`, `isaac.db` +3 Goal-Läufe,
`background_state.json`, `decay_state.json`, `goal_digest_state.json`, `instincts.json`, `owner_goals.json`,
`task_tool_states.json`). `sanity_check.py` → `Ergebnis: OK`; `node --check` → OK (1 Scriptblock, 215 155 Zeichen).
Getrackter Baum (`c9b1ed9c…`, 822 Dateien) unverändert bis auf `dashboard.html`, `monitor_evidence.py`,
`monitor_server.py`, `tests_dashboard_render.py`.

Neu: `test_both_answers_name_the_same_bestand` (gleiche Id/Tag/Rezept, Id aus Rezept + Zeilen nachgerechnet),
`test_the_claim_answer_carries_the_same_tag_over_real_http` (200 + gleicher `ETag` wie der Bericht, `no-store`, 304
ohne Body, fremder Tag → 200) und `test_the_claim_card_names_the_same_bestand_as_the_report` (Karte).

**Einordnung nach `AGENTS.md` / Taxonomie:** Kategorie **C (Observability)** mit Anzeige in **D (UI)** — kein
Fortschritt der kognitiven Kernel-Fähigkeit (A). Geändert: `monitor_evidence.py` (`behauptung`), `monitor_server.py`
(Handler-Kopf), `dashboard.html` (Karte), `tests_dashboard_render.py`; Kernel, Executor, Memory, Governance nicht angefasst.

**Bewusst nicht geprüft:** Browser-Optik (die Preview verlangt weiter „Sign-in required") — geprüft sind Markup im
Node-Harness und echte HTTP-Antworten; kein Chat-Lauf in diesem Takt; keine Signatur, kein zweiter Zeitanker; kein
`belegt`/R1; Provider, R/W/X-Erteilung, Backup auf ein zweites Medium, Keyset/Rotation, EU-AI-Act-Fenster bleiben
Nutzerentscheidung. Die vier alten `running`-Läufe (`7c2624d4`, `cd421536`, `7bd3ebcd`, `f65e4920`) sind unangetastet.

**Commit dieses Zyklus:** `6f4c9d2` — Code (`monitor_evidence.py`, `monitor_server.py`, `dashboard.html`), Tests
(`tests_dashboard_render.py`) und dieser Log-Abschnitt; Listenrevision **49** im Artifact (9 neue datierte Fundstellen,
1 verworfene ohne belegbares Datum). Der Hash-Nachtrag ist ein eigener, zweiter Commit.

### Zyklus 40 · 04.12.2026 · Eine Smoke-Zeile ist nicht „nicht im Bestand"

**Prüfung des Ist-Stands aus Zyklus 39 (zuerst, vor jeder Arbeit)**

| Prüfung | Befund |
|---|---|
| Commits | `6f4c9d2` und `50137ab` im Verlauf, `HEAD = 50137ab` |
| Remote-Verweis | identisch mit `HEAD` (`50137abe52a7…`) |
| Kernel | lief (PID 569), `GET /` **200**, `/healthz` **200** |
| `/api/evidence/report` | **57 / 1127**, `smoke 1070`, `widerspruch 27 / 20 / true`, `belegt 0`, `ohne_behauptung 30`, 4 Gleichungen, `abgleich {geprueft 4, stimmig true}`, letzte `1127 = 1127`, `snapshot **c9292b12**…` |
| `/api/evidence/behauptung` | **57 / 1127**, `smoke 1070`, **dieselbe** `snapshot_id`, **derselbe** `ETag`, `no-store` |
| `If-None-Match` | **304** ohne Body — auf beiden Endpunkten |
| Abweichung | **keine.** Die Vorgabezahlen stimmten Zeile für Zeile (57/1127 = 54/1124 + die drei Goal-Läufe des Endstarts aus Zyklus 39; `ohne_behauptung 30` = 27 + 3) |

**Kandidatenprüfung — was zuerst geprüft und verworfen wurde** (in dieser Reihenfolge)

1. **Browser-Optik** („einzigartige Optik"): die Preview verlangt weiter „Sign-in required" — ohne Browser kein Beleg, also heute nicht schließbar.
2. **Provider, R/W/X-Erteilung, Aufbewahrungspolicy, Berichtssignatur mit zweitem Zeitanker, Backup-Medium, Keyset/Rotation, EU-AI-Act-Fenster:** Nutzerentscheidung.
3. **`belegt 0` / R1:** im echten Bestand nicht erreichbar (implicit-deny); „belegen" hiesse hier erfinden.
4. **Die vier alten `running`-Läufe** (`7c2624d4`, `cd421536`, `7bd3ebcd`, `f65e4920`): ausdrücklich unangetastet.
5. **Trace je Lauf / Gate-Zustand „held" / `record_*`:** kernel-blockiert, ohne Änderung an Kernel-Code nicht belegbar.
6. **OWASP-Export / Spec-Behauptung:** Spec nicht belegbar — keine Quelle mit Datum im Quelltext.
7. **`unknown`-Listenobergrenze sichtbar machen:** im echten Bestand stehen **0** Läufe in der unknown-Warteschlange — eine Kürzung wäre nur synthetisch vorführbar, also nicht belegbar. Verworfen.
8. **Snapshot-/ETag-Punkt:** in Zyklus 39 geschlossen — nicht erneut bearbeitet.

**Gefunden und geschlossen: der Fokus-Fehler nennt den falschen Grund.**

`?run=<id>` antwortete für **jede** Id, die nicht geurteilt wird, mit „Lauf nicht im Bestand: <id>" und `400`.
Am laufenden Kernel nachgemessen: die Id `23393acc` steht in `task_results` (provider `benchmark-provider`) — sie
**existiert**, sie wird nur nach der Smoke-Regel nicht als Lauf gezählt. Die Antwort sagte trotzdem „nicht im Bestand".
Bei **1 070 Smoke-Zeilen** im Bestand ist das kein Randfall: wer eine Id aus dem Protokoll nachschlägt, bekommt eine
falsche Auskunft über die Datenbank.

- `LaufNichtImBestand` trägt jetzt `grund` (`smoke` / `nicht_geurteilt` / `unbekannt`), `db_zeile`, `im_bestand` und bei
  Smoke zusätzlich `smoke_grund` (die Regel, die gegriffen hat).
- Der Handler liefert diese Felder im 400-Body mit; **400 bleibt 400** — eine abgelehnte Anfrage wird nicht still zur
  leeren Liste. `unbekannt` heisst weiter „nicht im Bestand", `smoke` heisst „Zeile da, kein echter Lauf, Grund X".
- Prüfstand-Karte `#pruef-report-grund`: „Grund `smoke` · Zeile in der Datenbank: ja · im geurteilten Bestand: nein —
  Die Id steht in der Datenbank, ist aber eine Smoke-Zeile (Grund: …) — sie wird nicht geurteilt und zählt nicht als Lauf."

**Am laufenden Kernel gemessen (PID 2089, `GET /` und `/healthz` je 200)**

| Anfrage | Antwort |
|---|---|
| `?run=087b5aa2` (echter Lauf aus `zeilen`) | **200**, genau 1 Zeile, `fokus.id = 087b5aa2` |
| `?run=23393acc` (Benchmark-Zeile) | **400** · `grund: smoke` · `smoke_grund: provider:benchmark-provider` · `db_zeile: true` · `im_bestand: false` · Satz: „Lauf ist eine Smoke-Zeile, kein echter Lauf: 23393acc (Grund: provider:benchmark-provider) — er wird nicht geurteilt; die Regel steht in `bestand.smoke_regel`" |
| `?run=gibtsnicht` | **400** · `grund: unbekannt` · `db_zeile: false` · „Lauf nicht im Bestand: gibtsnicht" |
| `report` / `behauptung` (unverändert) | 200 / 200 · **57 / 1127** · `smoke 1070` · `snapshot c9292b12…` · derselbe `ETag` |

**Unabhängige Nachrechnung (separater Prozess, `isaac.db` ro, ohne Berichts-Code)**

`1127` Zeilen; `23393acc` **existiert** dort mit provider `benchmark-provider`; `gibtsnicht` **existiert nicht** (0 Treffer);
`1127 − 57 = 1070` = `smoke` des Berichts; Benchmark-Provider-Zeilen 949, mock 38 (die Gründe aus Zyklus 38 bleiben
unverändert). Die Aussage „Zeile in der Datenbank: ja/nein" ist damit aus den Rohdaten reproduzierbar, nicht aus der Antwort.

**Recherche (neu seit Liste Rev 49, keine Dublette; Datum = im Quelltext genannt)**

| Eintrag | Datum | Kern |
|---|---|---|
| quantaintelligence.ai, *What an Agent Sees When a Query Returns Null* — https://quantaintelligence.ai/blog/what-an-agent-sees-when-a-query-returns-null | 20.10.2026 | Ein Agent, der „absence" und „out of reach" nicht unterscheiden kann, meldet „nothing found" für Daten, die es gibt |
| restfulapi.net, *HTTP Status 404 (Not Found)* — https://restfulapi.net/http-status-404-not-found/ | 01.10.2026 („Last Updated") | 404 sagt nicht, ob das Fehlen vorübergehend oder endgültig ist — der Grund gehört in die Antwort |
| habil.mx, *HTTP status codes in a business API* — https://www.habil.mx/en/blog/http-status-codes-business-api | 20.10.2026 | 404 vs. 410: „existed and was permanently withdrawn" — Status allein trägt den Grund nicht |
| ones.com, *How Teams Should Document HTTP Status-Code Behavior* — https://ones.com/blog/how-teams-should-document-http-status-code-behavior-in-multi-team-api-specifications | 28.10.2026 | „Be precise about tradeoffs … rather than implying every 404 has one cause" |
| safeguard.sh, *Should an API return 403 or 404 for another tenant's object?* — https://safeguard.sh/resources/blog/should-an-api-return-403-or-404-for-another-tenants-object | 19.10.2026 | Eine Regel, überall gleich, und die Antworten unterscheidbar halten |
| safeguard.sh, *What should an API error response include and hide?* — http://safeguard.sh/resources/blog/api-error-responses-what-to-return-and-what-to-hide | 18.10.2026 („Last reviewed: 19 October 2026") | Feldgenaue Gründe helfen echten Clients; nur Interna bleiben draussen |
| axonbuild.com, *API Error Handling Best Practices: One Shape, Right Codes* — https://axonbuild.com/blog/api-error-handling-best-practices | 04.10.2026 | „The single resource the URL names does not exist" ist **ein** Fall — nicht der einzige |
| dev.to/davidrewrites, *I pulled 4 real error messages from live APIs today* — https://dev.to/davidrewrites/i-pulled-4-real-error-messages-from-live-apis-today-here-is-what-each-one-gets-wrong-2o9j | 17.10.2026 | GitHub: „two different problems, one identical message" — genau unser Fehler |

Bewusst ausgelassen (kein Datum im Quelltext): quantaintelligence.ai, *Writing API Error Responses That Clients Can Act On*
(Text ohne Veröffentlichungsdatum). Ebenfalls nicht eingetragen, weil **Dublette**: voxgig.com, *How to choose the HTTP
status for each error* (30.11.2026) — steht bereits in Liste 36.

**Prüfungen.** Block A **474 OK** (328,7 s; 471 + 3 neue Tests), Block B **114 OK** (72,2 s) = **588**, kein Verlust
(471/114 → 474/114). Beide mit **gestopptem** Kernel; `data/` danach **unverändert `56474e60…`** (33 Dateien).
Der Endstart (PID 4218) schrieb **3 Dateien**: `audit.jsonl`, `background_state.json`, `decay_state.json` —
**kein** `isaac.db`, also keine neuen Läufe (57/1127 bleibt). `sanity_check.py` → `Ergebnis: OK`; `node --check` → OK
(1 Scriptblock, 216 158 Zeichen). Baum (`c0f6a57a…`, 822 Dateien) unverändert bis auf `dashboard.html`,
`monitor_evidence.py`, `monitor_server.py`, `tests_dashboard_render.py`.

Neu: `test_a_smoke_row_is_not_reported_as_missing` (HTTP: 400 mit `grund`/`smoke_grund`/`db_zeile`, echter Lauf
weiter 200 mit `ETag`), `test_the_claim_of_the_error_is_recountable_from_the_rows` (Grund und Fehlen aus den Rohzeilen,
`report(run=…)` direkt) und `test_the_error_card_names_why_the_id_is_not_a_run` (Karte).

**Einordnung nach `AGENTS.md` / Taxonomie:** Kategorie **C (Observability)** mit Anzeige in **D (UI)** — kein
Kernel-Fortschritt (A). Geändert: `monitor_evidence.py` (Ausnahme + Grund), `monitor_server.py` (400-Body),
`dashboard.html` (Karte), `tests_dashboard_render.py`; Kernel, Executor, Memory, Governance nicht angefasst.

**Bewusst nicht geprüft:** Browser-Optik (Preview verlangt „Sign-in required") — geprüft sind Node-Harness und echte
HTTP-Antworten; kein Chat-Lauf; keine Signatur, kein zweiter Zeitanker; kein `belegt`/R1. Die vier alten `running`-Läufe
(`7c2624d4`, `cd421536`, `7bd3ebcd`, `f65e4920`) sind unangetastet.

**Weiter offen (Nutzerentscheidung):** Provider, R/W/X-Erteilung, Berichtssignatur mit zweitem Zeitanker,
Backup auf ein zweites Medium, Keyset/Rotation, EU-AI-Act-Fenster; `belegt 0` und R1 bleiben offen; Trace je Lauf und
Gate-Zustand „held" sind kernel-blockiert.

**Nachmessung nach dem Abschluss (Boot-Abweichung, vorgerechnet statt verbucht).** Zwischen dem Endstart und dem
letzten Abruf legte PID 4218 noch **drei** Goal-Läufe an: **60 / 1130**, `smoke 1070` (unverändert), `ohne_behauptung
33` (30 + 3), `fraglich 5`, `nicht_belegbar 22`, `belegt 0`, `snapshot c9292b12… → **e8a22ddd…**`, `abgleich
{geprueft 4, stimmig true}`. Beide Endpunkte tragen auch dort **dieselbe** `snapshot_id` und **denselben** `ETag`
(`W/"e8a22ddd…"`); der Smoke-Fokus (`?run=23393acc`) antwortet unverändert **400** mit `grund: smoke`. Das ist die in
jedem Takt erwartete Boot-Abweichung von drei echten Goal-Läufen je Start — kein Defekt, und der Grund, warum die
Zahlen im Log den Messzeitpunkt nennen.

**Commit dieses Zyklus:** `3e94ec4` — Code (`monitor_evidence.py`, `monitor_server.py`, `dashboard.html`), Tests
(`tests_dashboard_render.py`) und dieser Log-Abschnitt; Listenrevision **50** im Artifact (8 neue datierte Fundstellen,
1 verworfene ohne Datum, 1 Dublette zu Liste 36). Der Hash-Nachtrag ist ein eigener, zweiter Commit.

### Zyklus 41 · 04.12.2026 · Ein Parameter, den der Endpunkt nicht liest, wird benannt

**Prüfung des Ist-Stands aus Zyklus 40 (zuerst, vor jeder Arbeit)**

| Prüfung | Befund |
|---|---|
| Commits | `3e94ec4`, `0b44bdc`, `18549b2` im Verlauf, `HEAD = 18549b2` |
| Remote-Verweis | identisch mit `HEAD` (`18549b2…`) |
| Kernel | lief (PID 4218), `GET /` und `/healthz` je **200** |
| `report` / `behauptung` | **60 / 1130**, `smoke 1070`, `widerspruch 27 / 20 / true`, `belegt 0`, `ohne_behauptung 33`, letzte Gleichung `1130 = 1130`, `abgleich {geprueft 4, stimmig true}`, `snapshot **e8a22ddd**…` — in **beiden** Endpunkten derselbe Name, derselbe `ETag` |
| `If-None-Match` | **304** ohne Body auf beiden Endpunkten |
| Abweichung | **keine.** 60/1130 = die 57/1127 der Abschlussmessung + die drei Goal-Läufe des Endstarts (Boot-Abweichung, wie in Zyklus 40 vorgerechnet: `ohne_behauptung 30 → 33`) |

**Kandidatenprüfung — in dieser Reihenfolge verworfen**

1. **Browser-Optik** — Preview verlangt „Sign-in required"; ohne Browser kein Beleg.
2. **Provider, R/W/X, Aufbewahrungspolicy, Signatur mit zweitem Zeitanker, Backup-Medium, Keyset/Rotation, EU-AI-Act** — Nutzerentscheidung.
3. **`belegt 0` / R1** — im echten Bestand nicht erreichbar (implicit-deny); „belegen" hiesse erfinden.
4. **Die vier alten `running`-Läufe** — unangetastet.
5. **Trace je Lauf / „held" / `record_*`** — kernel-blockiert.
6. **OWASP-Export** — Spec nicht belegbar.
7. **`unknown`-Obergrenze** — 0 Einträge im echten Bestand, nur synthetisch vorführbar.
8. **Snapshot-/ETag (Zyklus 39) und Grund im Fokus-Fehler (Zyklus 40)** — geschlossen, nicht erneut bearbeitet.

**Gefunden und geschlossen: stumm verworfene Query-Parameter.**

Am laufenden Kernel gemessen: `GET /api/evidence/report?cap=1` antwortete **200** mit **50 Zeilen**. Der Endpunkt liest
`cap` nicht — der Parameter wurde still verworfen, und ein Tippfehler (`?limt=5`) lieferte dieselbe volle Seite. Ein
Leser konnte „habe ich eingeschränkt?" nicht von „nein" unterscheiden; `run`+`limit` wurden dagegen seit Zyklus 36 mit
400 abgewiesen. Diese Ungleichbehandlung ist behoben:

- `UnbekannterParameter(ValueError)` trägt `unbekannt` (die Namen) und `erlaubt` (was der Endpunkt liest).
- Beide Handler prüfen **vor** dem Lesen: `report` erlaubt `limit, cursor, run`, `behauptung` erlaubt `limit`. Alles
  andere → **400** mit Satz und Feldern; kein Bericht unter einem abgelehnten Aufruf.
- Prüfstand-Karte `#pruef-report-parameter`: „Unbekannter Parameter `cap` — dieser Endpunkt liest limit, cursor, run.
  Er wird **nicht** still als „kein Filter" gedeutet …".
- Das Dashboard selbst baut nur `cursor` und `run` (`grep` im Quelltext) — die Erlaubnisliste deckt die UI ab.

**Am laufenden Kernel gemessen (PID 5820, `GET /` und `/healthz` je 200)**

| Anfrage | Antwort |
|---|---|
| `/report?cap=1` | **400** · `unbekannt: ["cap"]` · `erlaubt: ["limit","cursor","run"]` · „… wird nicht still als „kein Filter" gedeutet" |
| `/report?limt=5` | **400** · `unbekannt: ["limt"]` — der Tippfehler wird benannt |
| `/report?limit=1` | **200** · 1 Zeile · `Position 0 von 63` · id `087b5aa2` · `ETag` = Snapshot |
| `/behauptung?cap=1` | **400** · `unbekannt: ["cap"]` · `erlaubt: ["limit"]` |
| `/behauptung?limit=1` | **200** · `63` Läufe (Zahlen über den ganzen Bestand) · `liste` 1 · `liste_gekuerzt true` |
| `report` / `behauptung` unverändert | 200 / 200 · **63 / 1133** · `snapshot dd72ff98…` · derselbe `ETag` · beide **304** |

**Unabhängige Nachrechnung (separater Prozess, `isaac.db` ro, eigenes SQL, kein Berichts-Code)**

| Größe | Eigene Zählung | Bericht |
|---|---|---|
| Zeilen in `task_results` | **1133** | 1133 |
| Smoke: provider-Gruppe (stub/mock/benchmark/fake/dummy) | **987** (949 benchmark + 38 mock) | — |
| Smoke: `cp_`-Präfix | **0** | — |
| Smoke: Testbeschreibung (drei wörtliche Werte der Regel) | **83** | 83 |
| Smoke gesamt | **1070** | 1070 |
| echte Läufe | **63** | 63 |

Die drei Gruppen sind aus den Rohzeilen nachgezählt (Regel wörtlich aus `bestand.smoke_regel` entnommen, Zählung im
eigenen SQL). Die Zeile `087b5aa2` existiert in der DB (`2026-12-01 16:30:28`, provider `none`) — die Seite ist damit
eine Seite desselben Bestands, keine erfundene Zeile.

**Recherche (neu seit Liste Rev 50, keine Dublette; Datum = im Quelltext genannt)**

| Eintrag | Datum | Kern |
|---|---|---|
| Ed-Fi-Alliance-OSS, *ADR: Ignore unconsumed query parameters and report them* — https://github.com/Ed-Fi-Alliance-OSS/Data-Management-Service/blob/main/reference/adr-unknown-query-parameters-DMS-1589.md | 06.10.2026 („accepted") | Ignorieren ist erlaubt — aber die Namen müssen zurückgemeldet werden (`X-EdFi-Warning`); ein kaputter Wert bleibt 400 |
| Guidewire docs, *Handling a call with unknown elements* — https://docs.guidewire.com/cloud/is/202607/cloudapibf/cloudAPI/Basic-REST-operations/request-headers/c_handling-a-call-with-unknown-elements.html | 14.10.2026 („Published") | Vorgabe ist **reject**; `ignore`/`log` sind ausdrückliche Overrides |
| simonw/datasette #2994 — https://github.com/simonw/datasette/issues/2994 | 10.10.2026 | Ein Tippfehler im Parameter kostet 500 statt einer brauchbaren 400 |
| mrauhala/meteocore #954 — https://github.com/mrauhala/meteocore/issues/954 | 01.10.2026 | „A misspelt parameter … returns 200 with the default rendering, which a client cannot tell apart from success" |
| Pluggy docs, *Error Codes* — https://docs.pluggy.ai/en/reference/error-codes | im Text: „Unknown query parameters are rejected **from 2026-11-23**" | Vorher still ignoriert, jetzt `400 INVALID_PARAMETERS` mit dem Namen |
| dev.to/imapphelp, *Tool calls that looked correct and still failed* — https://dev.to/imapphelp/tool-calls-that-looked-correct-and-still-failed-schema-drift-i-should-have-caught-in-review-4ccn | 04.12.2026 | Server ignorierte das unbekannte Feld und lieferte ein ungefiltertes Ergebnis — „Empty-200 is a failure mode" |
| dev.to/jeff_pdc, *Validate HTTP requests and responses against OpenAPI* — https://dev.to/jeff_pdc/validate-http-requests-and-responses-against-openapi-at-runtime-middleware-proxies-and-fail-open-3h47 | 08.10.2026 | Fail-closed für maschinenlesbare Verträge; „silently dropping a field a client thought was saved is its own bug" |
| makeplane/plane #10220 — https://github.com/makeplane/plane/issues/10220 | 07.11.2026 | `?unknown=1` liefert dieselbe Liste; gewünscht ist 400 mit Erlaubnisliste |
| feedback-loop-ai/swarmail #197 — https://github.com/feedback-loop-ai/swarmail/issues/197 | 20.10.2026 | „one client's typo must never be every parallel session's data loss" — unbekannte Schlüssel je Route benennen |

Bewusst ausgelassen (kein Datum im Quelltext): repull.dev, *unknown_params* (Fehlercode-Seite ohne Veröffentlichungsdatum).

**Prüfungen.** Block A **476 OK** (336,1 s; 474 + 2 neue Tests), Block B **114 OK** (72,1 s) = **590**, kein Verlust
(474/114 → 476/114). Beide mit **gestopptem** Kernel; `data/` danach **unverändert `9419f401…`** (33 Dateien).
Der Endstart (PID 7985) schrieb **3 Dateien**: `audit.jsonl`, `background_state.json`, `decay_state.json` — kein
`isaac.db`, also keine neuen Läufe in diesem Moment (63/1133 bleibt). `sanity_check.py` → `Ergebnis: OK`;
`node --check` → OK (1 Scriptblock, 216 575 Zeichen). Baum (`30aa52ff…`, 822 Dateien) unverändert bis auf
`dashboard.html`, `monitor_server.py`, `tests_dashboard_render.py` (`monitor_evidence.py` blieb in diesem Takt unberührt).

Neu: `test_a_parameter_this_endpoint_does_not_read_is_refused_by_name` (beide Endpunkte über echtes HTTP: 400 mit
Namen und Erlaubnisliste, gültige Parameter weiter 200) und `test_the_error_card_names_an_unknown_parameter` (Karte).

**Einordnung nach `AGENTS.md` / Taxonomie:** Kategorie **C (Observability)** mit Anzeige in **D (UI)** — kein
Kernel-Fortschritt (A). Geändert: `monitor_server.py` (Prüfung + Ausnahme), `dashboard.html` (Karte),
`tests_dashboard_render.py`; Kernel, Executor, Memory, Governance nicht angefasst.

**Bewusst nicht geprüft:** Browser-Optik (Preview verlangt „Sign-in required") — geprüft sind Node-Harness und echte
HTTP-Antworten; kein Chat-Lauf; keine Signatur, kein zweiter Zeitanker; kein `belegt`/R1. Die vier alten `running`-Läufe
(`7c2624d4`, `cd421536`, `7bd3ebcd`, `f65e4920`) sind unangetastet.

**Weiter offen (Nutzerentscheidung):** Provider, R/W/X-Erteilung, Berichtssignatur mit zweitem Zeitanker,
Backup auf ein zweites Medium, Keyset/Rotation, EU-AI-Act-Fenster; `belegt 0` und R1 bleiben offen; Trace je Lauf und
Gate-Zustand „held" sind kernel-blockiert.

**Commit dieses Zyklus:** `0a7c2a4` — Code (`monitor_server.py`, `dashboard.html`), Tests
(`tests_dashboard_render.py`) und dieser Log-Abschnitt; Listenrevision **51** im Artifact (9 neue datierte Fundstellen,
1 verworfene ohne Datum). Der Hash-Nachtrag ist ein eigener, zweiter Commit.

### Zyklus 42 · 04.12.2026 · Ein Parameter, zweimal angegeben, wird abgelehnt

**Prüfung des Ist-Stands aus Zyklus 41 (zuerst, vor jeder Arbeit)**

| Prüfung | Befund |
|---|---|
| Commits | `0a7c2a4` und `eb66c98` im Verlauf, `HEAD = eb66c98` |
| Remote-Verweis | identisch mit `HEAD` (`eb66c98…`) |
| Kernel | lief (PID 7985), `GET /` und `/healthz` je **200** |
| `report` / `behauptung` | **63 / 1133**, `smoke 1070`, `widerspruch 27 / 20 / true`, `belegt 0`, letzte Gleichung `1133 = 1133`, `abgleich {geprueft 4, stimmig true}`, `snapshot **dd72ff98**…` in beiden Endpunkten, derselbe `ETag` |
| `If-None-Match` | **304** ohne Body auf beiden Endpunkten |
| Parameter-Prüfung aus Zyklus 41 | wirksam: `/report?cap=1` und `/behauptung?cap=1` → **400** mit `unbekannt`/`erlaubt` |
| **Abweichung zur Vorgabe** | `ohne_behauptung` ist **36**, nicht 33. Die Vorgabe nennt 33 — das ist der Wert bei **60 / 1130**; die drei Goal-Läufe des Endstarts aus Zyklus 41 haben keine Behauptung, also 33 + 3 = **36**. Kein Defekt, nachgerechnet (siehe unten) |

**Boot-Differenz 60 → 63 bzw. 1130 → 1133 an den Rohdaten vorgerechnet**

In `isaac.db` stehen die Läufe mit Zeitstempel; ich habe die Goal-Zeilen des Tages nach Minute gruppiert. Ergebnis:
pro Start **genau drei** Zeilen, gleiche Sekunde, provider `none`, Beschreibung `goal:<id>|…`:

| Start (Sekunde) | Zeilen | Ids | Wirkung |
|---|---|---|---|
| `2026-12-04 08:08:36` | 3 | `20c6d4a8`, `3be71e2e`, `5019fb20` | 57 → **60** Läufe, 1127 → **1130** Zeilen |
| `2026-12-04 08:12:40` | 3 | `1193c9e2`, `a006b832`, `fa6c3597` | 60 → **63** Läufe, 1130 → **1133** Zeilen |

Beide Male drei Zeilen in derselben Sekunde, `smoke 1070` unverändert, `widerspruch 27` unverändert — die Differenz ist
die dokumentierte Boot-Abweichung (drei echte Goal-Läufe je Start), kein Rauschen und kein Defekt. Der Tag hat 43
Goal-Zeilen in 15 Startminuten; jede Dreier-Gruppe ist ein Start.

**Kandidatenprüfung — in dieser Reihenfolge verworfen**

1. **Browser-Optik** — Preview verlangt „Sign-in required".
2. **Provider, R/W/X, Policy, Signatur + zweiter Zeitanker, Backup-Medium, Keyset/Rotation, EU-AI-Act** — Nutzerentscheidung.
3. **`belegt 0` / R1** — im echten Bestand nicht erreichbar.
4. **Die vier alten `running`-Läufe** — unangetastet.
5. **Trace je Lauf / „held" / `record_*`** — kernel-blockiert.
6. **OWASP-Export** — Spec nicht belegbar.
7. **`unknown`-Obergrenze** — 0 Einträge im echten Bestand.
8. **Snapshot/ETag (39), Grund im Fokus-Fehler (40), unbekannte Parameter (41)** — geschlossen.

**Gefunden und geschlossen: derselbe Parameter zweimal wird nicht still aufgelöst.**

Am laufenden Kernel gemessen: `GET /api/evidence/report?limit=1&limit=50` antwortete **200** mit **einer** Zeile — die
erste Angabe gewann, die zweite verschwand still. `?run=087b5aa2&run=gibtsnicht` antwortete ebenfalls **200**: eine
Anfrage, die zwei verschiedene Dinge nennt (eine existierende und eine nicht existierende Id), wurde still zugunsten
der Reihenfolge entschieden. HTTP definiert dazu nichts; also entscheidet der Endpunkt:

- `DoppelterParameter(ParameterFehler)` trägt `doppelt` (die Namen) und `erlaubt`; jeder Parameter wird höchstens
  einmal gelesen.
- Beide Handler prüfen **vor** dem Lesen (gemeinsame Basis `ParameterFehler` mit `details()`), Antwort **400** mit Satz
  und Feldern; ein Bericht entsteht unter einem abgelehnten Aufruf nicht.
- Prüfstand-Karte `#pruef-report-doppelt`: „Parameter mehrfach angegeben: `limit` — jeder Parameter wird höchstens
  einmal gelesen (limit, cursor, run). Welche Angabe gilt, entscheidet **nicht** die Reihenfolge im Query-String."

**Am laufenden Kernel gemessen (PID 9000, `GET /` und `/healthz` je 200)**

| Anfrage | Antwort |
|---|---|
| `/report?limit=1&limit=50` | **400** · `doppelt: ["limit"]` · `erlaubt: ["limit","cursor","run"]` |
| `/report?run=087b5aa2&run=gibtsnicht` | **400** · `doppelt: ["run"]` |
| `/behauptung?limit=1&limit=5` | **400** · `doppelt: ["limit"]` · `erlaubt: ["limit"]` |
| `/report?limit=1` (eine Angabe) | **200** · 1 Zeile — die Ablehnung trifft nur die Dopplung |
| `/report?cap=1` (Zyklus 41) | **400** · `unbekannt: ["cap"]` — unverändert wirksam |
| `report` / `behauptung` unverändert | 200 / 200 · **63 / 1133** · `snapshot dd72ff98…` · gleicher `ETag` · beide **304** |

**Unabhängige Nachrechnung (separater Prozess, `isaac.db` ro, eigenes SQL)**

| Größe | Eigene Zählung | Bericht |
|---|---|---|
| Zeilen | **1133** | 1133 |
| Smoke (provider-Token · `cp_` · drei Testbeschreibungen) | **1070** | 1070 |
| echte Läufe | **63** | 63 |
| `087b5aa2` in der DB | **ja** | — |
| `gibtsnicht` in der DB | **nein** | — |

Die letzte Zeile ist der Kern des Punktes: die abgelehnte Anfrage nannte **zwei verschiedene Dinge**, eines davon
existiert nicht — welche Angabe gilt, darf nicht die Reihenfolge entscheiden.

**Recherche (neu seit Liste Rev 51, keine Dublette; Datum = im Quelltext genannt)**

| Eintrag | Datum | Kern |
|---|---|---|
| safeguard.sh, *ASVS 5.0 V15.3.7: Defend Against HTTP Parameter Pollution* — https://safeguard.sh/resources/blog/asvs-5-v15-3-7-http-parameter-pollution-defense | 18.10.2026 | „reject requests that send the same parameter more than once when you expect one" |
| nhimg.org, *HTTP Parameter Pollution and Parser Differential Guide* — https://nhimg.org/parser-differential-vulnerabilities-guide | aktualisiert 27.10.2026 | „Reject ambiguity at the edge"; RFC 8259/9110 lassen den Fall offen |
| safeguard.sh, *CWE-231 Improper Handling of Extra Values* — https://safeguard.sh/resources/blog/cwe-231-improper-handling-of-extra-values | 18.10.2026 | „Reject requests with more than the allowed number instead of silently choosing one" |
| safeguard.sh, *CWE-235 Extra Parameters* — https://safeguard.sh/resources/blog/cwe-235-improper-handling-of-extra-parameters | 18.10.2026 | Erste, letzte oder alle? Der Unterschied zwischen Komponenten ist die Lücke |
| laplusda.com, *URLSearchParams Duplicate Keys* — https://laplusda.com/en/posts/urlsearchparams-duplicate-keys-object-fromentries | 08.10.2026 | `get()` nimmt die erste, `Object.fromEntries` die letzte Angabe — stiller Wechsel des Filters |
| hackerdna.com, *Server-Side Parameter Pollution* — https://hackerdna.com/daily-hack/the-tracker-that-forwarded-too-much | 26.10.2026 | „Reject repeated parameters in internal APIs instead of silently keeping the first or last one" |
| nohack.net, *Defending Against API Parameter Pollution* — https://nohack.net/defending-against-api-parameter-pollution-and-business-logic-flaws/ | 01.11.2026 | Gateway: doppelte Parameter mit 400 ablehnen, bevor Anwendungslogik sie sieht |
| raylabs.app, *Read Repeated Query Parameters with getAll* — https://raylabs.app/articles/read-repeated-query-parameters-urlsearchparams-getall | 21.11.2026 | Entscheidungstabelle: „Silently drops all previous duplicate keys" als Fehlerbild |
| safeguard.sh, *CWE-141 Parameter/Argument Delimiters* — https://safeguard.sh/resources/blog/cwe-141-parameter-argument-delimiters | 18.10.2026 | Parser unterscheiden sich, wer gewinnt; ein zusätzlicher Parameter kann einen gesetzten überschreiben |

Bewusst ausgelassen: der Freedium-Spiegel des Medium-Artikels *$9,800 for Sending the Same Parameter Twice* — nur als
Spiegel erreichbar, eine Original-URL mit eigenem Datum liegt nicht vor.

**Prüfungen.** Block A **478 OK** (352,6 s; 476 + 2 neue Tests), Block B **114 OK** (73,2 s) = **592**, kein Verlust
(476/114 → 478/114). Beide mit **gestopptem** Kernel; `data/` danach **unverändert `50feabc7…`** (33 Dateien).
Der Endstart (PID 11091) schrieb **7 Dateien**: `audit.jsonl`, `isaac.db` (+3 Goal-Läufe → **66 / 1136**),
`background_state.json`, `decay_state.json`, `goal_digest_state.json`, `owner_goals.json`, `task_tool_states.json`;
`snapshot dd72ff98… → 8dcda072…`, `ohne_behauptung 36 → 39`, beide Endpunkte weiter identisch. `sanity_check.py` →
`Ergebnis: OK`; `node --check` → OK (1 Scriptblock, 216 966 Zeichen). Baum (`0fc52ea1…`, 822 Dateien) unverändert bis
auf `dashboard.html`, `monitor_server.py`, `tests_dashboard_render.py`.

Neu: `test_a_parameter_given_twice_is_refused_instead_of_resolved` (beide Endpunkte über echtes HTTP: 400 mit den
doppelten Namen, eine Angabe weiter 200) und `test_the_error_card_names_a_parameter_given_twice` (Karte).

**Einordnung nach `AGENTS.md` / Taxonomie:** Kategorie **C (Observability)** mit Anzeige in **D (UI)** — kein
Kernel-Fortschritt (A). Geändert: `monitor_server.py`, `dashboard.html`, `tests_dashboard_render.py`; Kernel, Executor,
Memory, Governance nicht angefasst.

**Bewusst nicht geprüft:** Browser-Optik (Preview verlangt „Sign-in required"); kein Chat-Lauf; keine Signatur, kein
zweiter Zeitanker; kein `belegt`/R1. Die vier alten `running`-Läufe (`7c2624d4`, `cd421536`, `7bd3ebcd`, `f65e4920`)
sind unangetastet.

**Weiter offen (Nutzerentscheidung):** Provider, R/W/X-Erteilung, Berichtssignatur mit zweitem Zeitanker,
Backup auf ein zweites Medium, Keyset/Rotation, EU-AI-Act-Fenster; `belegt 0` und R1 bleiben offen; Trace je Lauf und
Gate-Zustand „held" sind kernel-blockiert.

**Commit dieses Zyklus:** `7ff5391` — Code (`monitor_server.py`, `dashboard.html`), Tests
(`tests_dashboard_render.py`) und dieser Log-Abschnitt; Listenrevision **52** im Artifact (9 neue datierte Fundstellen,
1 verworfener Spiegel ohne Original-URL). Der Hash-Nachtrag ist ein eigener, zweiter Commit.

### Zyklus 43 · 04.12.2026 · Ein verlangtes Format, das es nicht gibt, wird nicht still ersetzt

**Prüfung des Ist-Stands aus Zyklus 42 (zuerst, vor jeder Arbeit)**

| Prüfung | Befund |
|---|---|
| Commits | `7ff5391` und `3119080` im Verlauf, `HEAD = 3119080` |
| Remote-Verweis | identisch mit `HEAD` (`3119080…`) |
| Kernel | lief (PID 11091), `GET /` und `/healthz` je **200** |
| `report` / `behauptung` | **66 / 1136**, `smoke 1070`, `widerspruch 27 / 20 / true`, `belegt 0`, `ohne_behauptung 39`, `1136 = 1136`, `abgleich 4 / stimmig`, `snapshot **8dcda072**…` in beiden Endpunkten, derselbe `ETag` |
| `If-None-Match` | **304** ohne Body auf beiden Endpunkten |
| Prüfungen aus 41/42 | wirksam: `?cap=1` → **400** `unbekannt`, `?limit=1&limit=50` → **400** `doppelt` |
| Abweichung | **keine** — alle Vorgabezahlen stimmen Zeile für Zeile |

**Boot-Differenz an den Rohdaten vorgerechnet (drei Goal-Läufe je Start)**

| Start (Sekunde) | Zeilen | Wirkung |
|---|---|---|
| `2026-12-04 08:08:36` | 3 | 57 → **60** Läufe, 1127 → **1130** |
| `2026-12-04 08:12:40` | 3 | 60 → **63** Läufe, 1130 → **1133** |
| `2026-12-04 08:34:18` | 3 | 63 → **66** Läufe, 1133 → **1136** |

Jede Gruppe: gleiche Sekunde, provider `none`, Beschreibung `goal:<id>|…`, `smoke 1070` und `widerspruch 27` unverändert.
`66 / 1136` = 63 / 1133 + die drei Zeilen von `08:34:18`. Kein Defekt, nur der dokumentierte Boot-Effekt.

**Kandidatenprüfung — in dieser Reihenfolge verworfen**

1. **Browser-Optik** — „Sign-in required", ohne Browser kein Beleg.
2. **Provider, R/W/X, Policy, Signatur + zweiter Zeitanker, Backup-Medium, Keyset/Rotation, EU-AI-Act** — Nutzerentscheidung.
3. **`belegt 0` / R1** — im echten Bestand nicht erreichbar.
4. **Die vier alten `running`-Läufe** — unangetastet.
5. **Trace je Lauf / „held" / `record_*`** — kernel-blockiert.
6. **OWASP-Export** — Spec nicht belegbar.
7. **`unknown`-Obergrenze** — 0 Einträge im echten Bestand.
8. **Snapshot/ETag (39), Fokus-Grund (40), unbekannte Parameter (41), doppelte Parameter (42)** — geschlossen.

**Gefunden und geschlossen: ein nicht erfüllbares `Accept` wird nicht still ersetzt.**

Am laufenden Kernel gemessen: `GET /api/evidence/report` mit `Accept: application/xml` antwortete **200** mit
`application/json` — der Client hatte gesagt, was er lesen kann, und bekam etwas anderes, ohne es zu merken (dasselbe
mit `text/csv`). RFC 9110 §12.4.1 erlaubt das, verlangt aber eine Entscheidung; sie ist jetzt ausgesprochen:

- `NichtAkzeptabel(ValueError)` trägt `accept` (die Angabe) und `angeboten` (`application/json`); beides steht im
  **406**-Body. Eine Anfrage ohne `Accept` oder mit `*/*`/`application/*` bleibt 200.
- `q=0` wird respektiert: `Accept: application/xml, */*;q=0` → **406**, weil der Platzhalter ausdrücklich ausgeschlossen ist.
- Weil die Antwort jetzt von `Accept` abhängt, tragen 200 **und** 304 `Vary: Accept`.
- Prüfstand-Karte `#pruef-report-accept`: „Kein passendes Format für `Accept: …` — dieser Endpunkt liefert
  application/json. Ein anderes Format wird **nicht** still geliefert: 406 statt JSON an einen Client, der XML verlangt hat."

**Am laufenden Kernel gemessen (PID 12183, `GET /` und `/healthz` je 200)**

| Anfrage | Antwort |
|---|---|
| `Accept: application/xml` | **406** · `angeboten: ["application/json"]` · `Vary: Accept` |
| `Accept: text/csv` | **406** · dito |
| `Accept: application/xml, */*;q=0` | **406** — `q=0` schliesst den Platzhalter aus |
| `Accept: */*` bzw. `application/json` | **200** · 50 Zeilen · `Vary: Accept` |
| `/behauptung` mit `Accept: application/xml` | **406** · `angeboten: ["application/json"]` |
| `304` auf `If-None-Match` | **304** · `Vary: Accept` · `ETag W/"8dcda072…"` |
| `?cap=1` / `?limit=1&limit=50` | weiter **400** (Zyklus 41/42 unberührt) |

**Unabhängige Nachrechnung (separater Prozess, `isaac.db` ro, eigenes SQL)**

`1136` Zeilen · Smoke **1070** · echte Läufe **66** · `1136 − 66 = 1070`; Goal-Zeilen am 04.12. um `08:08:36`, `08:12:40`
und `08:34:18` je **3** — die Boot-Gruppen. Der Punkt selbst trägt keine Zahl aus der Datenbank; die Nachzählung belegt,
dass die 406-Antworten **keinen** Bericht enthalten (`zeilen` fehlt) und die verbleibende 200-Antwort weiter über den
ganzen Bestand rechnet (1136 / 66 / 1070, `smoke_regel` unverändert).

**Recherche (neu seit Liste Rev 52, keine Dublette; Datum = im Quelltext genannt)**

| Eintrag | Datum | Kern |
|---|---|---|
| restfulapi.net, *HTTP 406 Not Acceptable* — https://restfulapi.net/http-status-406-not-acceptable | 07.10.2026 | 406, wenn kein Format passt und der Server kein Default liefern will; `Accept: application/xml, */*;q=0` als Beispiel |
| OASIS, *OData Version 4.02. Part 1: Protocol (CS01)* — https://docs.oasis-open.org/odata/odata/v4.02/cs01/part1-protocol/odata-v4.02-cs01-part1-protocol.pdf | 20.10.2026 (Fusszeile) | „If the service does not support the requested format, it replies with a 406" |
| Microsoft Learn, *RESTful Web API Implementation Best Practices* — https://learn.microsoft.com/en-us/azure/architecture/best-practices/api-implementation | 20.10.2026 | „configure the API to return 406 rather than silently returning an unsupported format" |
| victorvalentineromo.com, *HTTP Accept Headers for Business Exports* — https://victorvalentineromo.com/articles/http-accept-content-negotiation-business-exports | 28.10.2026 | Ein 200 mit fremdem Format bleibt für den Empfänger ein Format-Bruch |
| howhttpworks.com, *Content Negotiation: Accept, Languages and Caches* — https://howhttpworks.com/guides/content-negotiation | 05.10.2026 | RFC lässt beides zu — die Entscheidung gehört als Richtlinie an den Endpunkt |
| prachub.com, *HTTP Content Negotiation: Quality Values, 406, and Cache Keys* — https://prachub.com/resources/http-content-negotiation-interview-quality-values-406-and-cache-keys | 17.10.2026 | strikte Report-API: 406 plus die unterstützten Formate; fehlendes `Accept` ist kein Fehlschlag |
| powerduck.com, *The 406 Not Acceptable* — https://www.powerduck.com/blog/debugging-406-not-acceptable-wrong-accept | 04.11.2026 | 406 (Accept) gegen 415 (Content-Type) — Spiegelbilder, verschiedene Richtungen |
| siteerror.com, *Understanding HTTP 406 Not Acceptable* — https://siteerror.com/blog/understanding-406-not-acceptable | 19.11.2026 | eine 406-Antwort, die die verfügbaren Typen nennt |
| devtoolshub.net, *Content Negotiation Explained* — https://devtoolshub.net/blog/content-negotiation-explained | 05.10.2026 | `Vary` setzen, wenn der Header die Auswahl beeinflusst |

Bewusst ausgelassen (kein Datum im Quelltext): honestkit.github.io, *406 Not Acceptable (tested)* — der Text nennt kein
Veröffentlichungsdatum, nur Client-Versionen.

**Prüfungen.** Block A **480 OK** (349,3 s; 478 + 2 neue Tests), Block B **114 OK** (72,8 s) = **594**, kein Verlust
(478/114 → 480/114). Beide mit **gestopptem** Kernel; `data/` danach **unverändert `78b2658b…`** (33 Dateien).
Der Endstart (PID 14205) schrieb **3 Dateien**: `audit.jsonl`, `background_state.json`, `decay_state.json` — kein
`isaac.db`, also keine neuen Läufe in diesem Moment (66/1136 bleibt). `sanity_check.py` → `Ergebnis: OK`;
`node --check` → OK (1 Scriptblock, 217 303 Zeichen). Baum (`6023cc37…`, 822 Dateien) unverändert bis auf
`dashboard.html`, `monitor_server.py`, `tests_dashboard_render.py`.

Neu: `test_an_accept_header_this_endpoint_cannot_satisfy_is_a_406` (beide Endpunkte über echtes HTTP, `q=0`, `Vary`)
und `test_the_error_card_names_the_missing_format` (Karte).

**Einordnung nach `AGENTS.md` / Taxonomie:** Kategorie **C (Observability)** mit Anzeige in **D (UI)** — kein
Kernel-Fortschritt (A). Geändert: `monitor_server.py`, `dashboard.html`, `tests_dashboard_render.py`.

**Bewusst nicht geprüft:** Browser-Optik (Preview verlangt „Sign-in required"); kein Chat-Lauf; keine Signatur, kein
zweiter Zeitanker; kein `belegt`/R1. Die vier alten `running`-Läufe (`7c2624d4`, `cd421536`, `7bd3ebcd`, `f65e4920`)
sind unangetastet.

**Weiter offen (Nutzerentscheidung):** Provider, R/W/X-Erteilung, Berichtssignatur mit zweitem Zeitanker,
Backup auf ein zweites Medium, Keyset/Rotation, EU-AI-Act-Fenster; `belegt 0` und R1 bleiben offen; Trace je Lauf und
Gate-Zustand „held" sind kernel-blockiert.

**Commit dieses Zyklus:** `06931cc` — Code (`monitor_server.py`, `dashboard.html`), Tests
(`tests_dashboard_render.py`) und dieser Log-Abschnitt; Listenrevision **53** im Artifact (9 neue datierte Fundstellen,
1 verworfene ohne Datum). Der Hash-Nachtrag ist ein eigener, zweiter Commit.

### Zyklus 44 · 04.12.2026 · Eine Zeit ohne Bezug ist keine Zeitangabe

**Prüfung des Ist-Stands aus Zyklus 43 (zuerst, vor jeder Arbeit)**

| Prüfung | Befund |
|---|---|
| Commits | `06931cc` und `c6b8ab5` im Verlauf, `HEAD = c6b8ab5` |
| Remote-Verweis | identisch mit `HEAD` (`c6b8ab54ec0…`) |
| Kernel | lief (PID 14205), `GET /` und `/healthz` je **200** |
| `report` / `behauptung` | **66 / 1136**, `smoke 1070`, `echt 66`, `widerspruch 27 / 20 / true`, `belegt 0`, `ohne_behauptung 39`, `1136 = 1136`, `snapshot 8dcda072…` in beiden Endpunkten, derselbe `ETag` |
| `If-None-Match` | **304** ohne Body, `Vary: Accept`; 200 ebenfalls `Vary: Accept` |
| `Accept` | `application/xml`, `text/csv`, `application/xml, */*;q=0` → **406** mit `angeboten ["application/json"]`; `*/*` und `application/json` → **200** |
| Prüfungen aus 41/42 | wirksam: `?cap=1` → **400** `unbekannt ["cap"]` + `erlaubt ["limit","cursor","run"]`, `?limit=1&limit=50` → **400** `doppelt` |
| Abweichung | **keine** — alle Vorgabezahlen stimmen Zeile für Zeile |

**Abweichung danach — vorgerechnet, kein Defekt**

Zwei Messungen später stand der Bestand auf **72 / 1142** (`ohne_behauptung 45`, `snapshot 2048ebfe…`). Die Differenz
sind zwei Gruppen à drei Zeilen, aus den Rohdaten:

| Gruppe (Sekunde in `task_results`) | Zeilen | Auslöser in `audit.jsonl` | Wirkung |
|---|---|---|---|
| `2026-12-04 08:49:18` (`13f621b9`, `42eeb845`, `877c272c`) | 3 | `Motivation tick` **08:49:08** — der laufende Kernel 14205, **kein** Neustart | 66 → 69 Läufe, 1136 → 1139 |
| `2026-12-04 08:50:04` (`98230a74`, `adc1bd35`, `d5874189`) | 3 | `Kernel startup` **08:50:04** (Kernel 15696) | 69 → **72**, 1139 → **1142** |
| `2026-12-04 09:07:00` (`494fdd25`, `b81b624e`, `fb03506f`) | 3 | `Kernel startup` **09:06:50** (Kernel 20014) | 72 → **75**, 1142 → **1145** |

Jede Gruppe: gleiche Sekunde, provider `none`, Beschreibung `goal:<id>|…`, Audit-Status `failed` (Relay:
`local: Local LLM nicht erreichbar` / `Ollama nicht erreichbar`), `smoke 1070` und `widerspruch 27` unverändert,
`ohne_behauptung` wächst mit (39 → 45 → 48). **Korrektur an der eigenen Erzählung:** die Gruppen aus Zyklus 41–43
standen zehn Sekunden nach einem `Motivation tick`; bei einem echten Neustart fällt dieser Tick mit dem
`Kernel startup` in dieselbe Sekunde. Die Zeilen sind also nicht „je Start", sondern „je Goal-Ausschüttung" —
`08:49:18` lief ohne Neustart. Für die Zählung bleibt es dasselbe: +3 Zeilen, +3 Läufe, keine Aussage über Gelingen.
Weil jeder Start selbst eine Ausschüttung auslöst, wächst der Bestand bei jedem Neustart um drei Zeilen; das ist die
ganze „Boot-Differenz", und sie ist an den Zeitpunkten oben nachrechenbar.

**Kandidatenprüfung — in dieser Reihenfolge verworfen**

1. **Browser-Optik** — Preview verlangt „Sign-in required", ohne Browser kein Beleg.
2. **Provider, R/W/X-Erteilung, Policy, Signatur + zweiter Zeitanker, Backup-Medium, Keyset/Rotation, EU-AI-Act** — Nutzerentscheidung.
3. **`belegt 0` / R1** — im echten Bestand nicht erreichbar (implicit-deny).
4. **Die vier alten `running`-Läufe** (`7c2624d4`, `cd421536`, `7bd3ebcd`, `f65e4920`) — unangetastet.
5. **Trace je Lauf / Gate-Zustand „held" / `record_*`** — kernel-blockiert.
6. **OWASP-Export** — Spec nicht belegbar; **`unknown`-Obergrenze** — 0 Einträge im echten Bestand.
7. **Snapshot/ETag (39), Fokus-Grund (40), unbekannte Parameter (41), doppelte Parameter (42), 406/`Vary` (43)** — geschlossen, nicht erneut bearbeitet.
8. **Zeitangaben ohne Bezug** — belegbar, ohne jede Nutzerentscheidung, ohne Browser, ohne feldfüllende Annahme: **genommen**.

**Gefunden und geschlossen: eine Zeitangabe, die ihren Ort nicht nennt, ist nicht vergleichbar.**

`generiert_um: "2026-12-04 08:47:33"` im Bericht, `gemessen_um` in der Behauptung, `bestand_von`/`bestand_bis` — alle
in derselben Form: Wanduhr ohne Zone. `audit.jsonl` schreibt daneben `2026-12-04T08:45:38` (mit `T`, ebenfalls ohne
Offset). Wer den Bericht neben ein Protokoll eines anderen Rechners legt, kann nicht entscheiden, welche Zeile zuerst
war — und genau das ist die Frage, für die es einen Belegbericht gibt. Dazu kommt: ein Bericht, der zwei Zeiten in
zwei Formen schreibt, lädt zum Vergleichen ein, das nicht trägt.

- `_zeit_bezug()` bildet **eine** Zeit und gibt sie in vier Formen: `lokal` (die alte, unveränderte Form),
  `iso` (ISO 8601 **mit Offset**), `zone` (`UTC`, `CET`, …), `offset` (`+0000`).
- Der Bericht trägt neu `generiert_um_iso`, `zeitzone`, `utc_offset` und die Regel im Klartext (`zeit_regel`):
  „`generiert_um` ist die lesbare Wanduhr, `generiert_um_iso` dieselbe Zeit mit Offset — nur die zweite ist zwischen
  Rechnern und Protokollen vergleichbar". `generiert_um` selbst bleibt **unverändert** (kein Bruch für Leser).
- Die Behauptung trägt dieselben vier Felder für `gemessen_um` (`gemessen_um_iso`, `zeitzone`, `utc_offset`, `zeit_regel`).
- Prüfstand-Karten: `#pruef-report-zeit` und `#pruef-behauptung-zeit` zeigen `2026-12-04T08:47:33+00:00 · Zone UTC ·
  Offset +0000` und sagen dazu: „‚2026-12-04 08:47:33' allein nennt keine Zone und ist mit einem anderen Rechner oder
  `audit.jsonl` nicht vergleichbar."

**Am laufenden Kernel gemessen (PID 20014, `GET /` und `/healthz` je 200, 09:07:14)**

| Anfrage | Antwort |
|---|---|
| `GET /api/evidence/report` | **200** · `generiert_um 2026-12-04 09:07:14` · `generiert_um_iso 2026-12-04T09:07:14+00:00` · `zeitzone UTC` · `utc_offset +0000` · `75 / 1145` · `1145 = 1145` |
| `GET /api/evidence/behauptung` | **200** · `gemessen_um 2026-12-04 09:07:14` · `gemessen_um_iso 2026-12-04T09:07:14+00:00` · `zeitzone UTC` · `utc_offset +0000` · **derselbe `ETag`**, dieselbe `snapshot 8db9d1e7…` |
| `If-None-Match` (Bericht) | **304** · `Vary: Accept` (200 ebenso) |
| `Accept: application/xml` / `text/csv` | **406** mit `angeboten ["application/json"]` (beide Endpunkte) |
| `?cap=1` / `?limit=1&limit=50` | **400** `unbekannt` / **400** `doppelt` — unberührt |
| Rechneruhr daneben | `date -u` → `2026-12-04T09:07:15+00:00`, Zone `UTC +0000` — der Offset ist der des Rechners, nicht geraten |

**Unabhängige Nachrechnung (separater Prozess, `isaac.db` ro, eigenes SQL, ohne Berichts-Code)**

| Größe | Eigene Zählung | Bericht |
|---|---|---|
| Zeilen | **1145** | 1145 |
| Smoke (provider-Token · drei Testbeschreibungen) | **1070** | 1070 |
| echte Läufe | **75** | 75 |
| vierte Gleichung | `1145 = 75 + 1070` | `1145 = 1145` |
| Goal-Gruppen ab 08:30 | `08:34:18`, `08:49:18`, `08:50:04`, `09:07:00` je **3**, provider `none`, Status `failed` | — |
| Offset der Antwort | `+0000`; `date -u` derselbe Tag, dieselbe Sekunde ±1 | `utc_offset +0000` |

Die Nachzählung bestätigt beides: die Zahlen des Berichts stammen aus diesen Zeilen, und der neue Offset ist der des
Rechners — nicht erfunden, nicht abgeleitet.

**Recherche (neu seit Liste Rev 53, keine Dublette; Datum = im Quelltext genannt)**

| Eintrag | Datum | Kern |
|---|---|---|
| safeguard.sh, *Log timestamps: UTC, RFC 3339 and clock sync for incident timelines* — https://safeguard.sh/resources/blog/log-timestamps-utc-and-clock-sync-for-incident-timelines | 18.10.2026 | „Local time with no zone, which becomes ambiguous twice a year"; Zeiten aus mehreren Quellen lassen sich sonst nicht ordnen |
| safeguard.sh, *Timestamps in logs: use UTC, RFC 3339 and synced clocks* — https://safeguard.sh/resources/blog/utc-timestamps-in-logs-rfc-3339-clock-sync | 18.10.2026 | „A line with an offset still names an exact instant"; ohne Offset bleibt der Ort offen |
| safeguard.sh, *ASVS 5.0 V16.2.2: Synchronize Clocks and Log in UTC* — https://safeguard.sh/resources/blog/asvs-5-v16-2-2-synchronized-utc-timestamps | 18.10.2026 | Sicherheitsereignisse in UTC **oder mit ausdrücklichem Offset** |
| safeguard.sh, *NIST 800-53 AU-8 Time Stamps* — https://safeguard.sh/resources/blog/nist-800-53-au-8-time-stamps | 18.10.2026 | AU-8: UTC, fester Offset **oder** Offset im Stempel selbst |
| safeguard.sh, *Which time zone should audit evidence use* — http://safeguard.sh/resources/blog/which-time-zone-should-audit-evidence-use | 19.10.2026 | Drei Ansichten desselben Ereignisses, drei Uhrzeiten — Zone auf dem Beleg festhalten |
| W3C, *Working with Time and Timezones* (DNOTE) — https://www.w3.org/TR/2026/DNOTE-timezone-20261120/ | 20.11.2026 | Zeitstempel normalisieren, damit Reihen vergleichbar und zusammenführbar sind |
| techemvee.eu, *HL7 v2 timestamps without a time zone* — https://techemvee.eu/en/hl7-v2-timestamps-time-zone-fhir | 05.10.2026 | „Ohne Offset ist es die Ortszeit des Absenders" — wer sie umdeutet, entscheidet still |
| PostgreSQL Docs, *8.5. Date/Time Types* — https://www.postgresql.org/docs/current/datatype-datetime.html | 19.11.2026 | `timestamp` gegen `timestamptz`: ohne Zone wird die Angabe **still ignoriert** |
| GitHub Docs, *Timezones and the REST API* — https://docs.github.com/en/rest/using-the-rest-api/timezones-and-the-rest-api | Stand 10.03.2026 (API-Version 2026-03-10) | Antwortzeiten „in UTC time, ISO 8601 format" — der Bezug steht in der Antwort, nicht im Kopf des Lesers |

Bewusst ausgelassen: `https://www.w3.org/TR/timezone/` — derselbe Text wie der W3C-Eintrag oben, nur ohne datierte
Fassung; aufgenommen ist allein die datierte DNOTE-URL. Kein weiterer Fund dieser Runde blieb ohne belegbares Datum.

**Prüfungen.** Block A **483 OK** (361,2 s; 480 + 3 neue Tests), Block B **114 OK** (72,9 s) = **597**, kein Verlust
(480/114 → 483/114). Beide mit **gestopptem** Kernel; `data/` davor und danach **unverändert `aa753f4d…`** (33 Dateien).
Ein erster A-Lauf war rot — nicht wegen des Codes: die Kommandozeile nannte `tests_isaac30day_evidence`, das Modul
heißt `tests_isaac_30day_evidence` (`ModuleNotFoundError`, 478 Tests liefen, 1 Lader-Fehler). Mit richtigem Namen
483 OK; der Fehlversuch bleibt hier stehen, weil er sonst als „war grün" durchginge.

Der Endstart (PID 20014, `Kernel startup 09:06:50`) schrieb **7 Dateien**: `audit.jsonl`, `isaac.db` (+3 Goal-Läufe →
**75 / 1145**), `background_state.json`, `decay_state.json`, `goal_digest_state.json`, `owner_goals.json`,
`task_tool_states.json`; `snapshot 8db9d1e7…`, `ohne_behauptung 48`, beide Endpunkte weiter identisch.
`sanity_check.py` → `Ergebnis: OK` (Warnung `.env fehlt` wie zuvor); `node --check` → OK (1 Scriptblock,
171 341 Zeichen).

Neu: `test_the_report_states_its_time_with_a_real_offset` (echtes HTTP auf den Bericht: ISO mit `tzinfo`, gleiche
Wanduhr wie `generiert_um`, Offset = `%z`, Instant innerhalb 120 s der Rechneruhr; dazu `behauptung()` für den zweiten
Endpunkt), `test_the_report_card_states_the_time_with_its_offset` und
`test_the_claimment_card_states_the_time_with_its_offset` (Karten).

**Einordnung nach `AGENTS.md` / Taxonomie:** Kategorie **C (Observability)** mit Anzeige in **D (UI)** — kein
Kernel-Fortschritt (A). Geändert: `monitor_evidence.py`, `dashboard.html`, `tests_dashboard_render.py`; Kernel,
Executor, Memory, Governance, `audit.jsonl`-Format nicht angefasst (die Protokollzeilen tragen weiter keinen Offset —
das ist ein eigener, nicht heute geschlossener Punkt).

**Bewusst nicht geprüft:** Browser-Optik (Preview verlangt „Sign-in required") — belegt sind nur die Karten im
Node-Harness und echte HTTP-Antworten; kein Chat-Lauf; keine Signatur, kein zweiter Zeitanker; kein `belegt`/R1.

**Weiter offen (Nutzerentscheidung):** Provider, R/W/X-Erteilung, Berichtssignatur mit zweitem Zeitanker,
Backup auf ein zweites Medium, Keyset/Rotation, EU-AI-Act-Fenster; `belegt 0` und R1 bleiben offen; Trace je Lauf und
Gate-Zustand „held" sind kernel-blockiert; der Offset in `audit.jsonl` selbst ist ein offener Punkt für einen
späteren Takt (Kernel-Schreibpfad, nicht Dashboard).

**Commit dieses Zyklus:** `0aab727` — Code (`monitor_evidence.py`, `dashboard.html`), Tests
(`tests_dashboard_render.py`) und dieser Log-Abschnitt; Listenrevision **54** im Artifact (9 neue datierte Fundstellen,
1 Dublette bewusst ausgelassen). Der Hash-Nachtrag ist ein eigener, zweiter Commit.

### Zyklus 45 · 04.12.2026 · Ein Befund, der genannt, aber nicht erreichbar war

**Prüfung des Ist-Stands aus Zyklus 44 (zuerst, vor jeder Arbeit)**

| Prüfung | Befund |
|---|---|
| Commits | `0aab727` und `d8151bc` im Verlauf, `HEAD = d8151bc` |
| Remote-Verweis | identisch mit `HEAD` (`d8151bc5190…`) |
| Kernel | lief (PID 20014), `GET /` und `/healthz` je **200** |
| `report` / `behauptung` | **75 / 1145**, `smoke 1070`, `echt 75`, `widerspruch 27 / 20 / true`, `belegt 0`, `ohne_behauptung 48`, `1145 = 1145`, `snapshot 8db9d1e7…` in beiden Endpunkten, derselbe `ETag` |
| Zeitbezug (44) | `2026-12-04T09:09:21+00:00` · `UTC` · `+0000` in **beiden** Endpunkten; `date -u` daneben `09:09:21+0000` |
| `If-None-Match` | **304** ohne Body, `Vary: Accept` (200 ebenso) |
| `Accept` | `application/xml`, `text/csv`, `application/xml, */*;q=0` → **406** mit `angeboten ["application/json"]`; `*/*` und `application/json` → **200** (beide Endpunkte) |
| Prüfungen aus 41/42 | wirksam: `?cap=1` → **400** `unbekannt ["cap"]` + `erlaubt`, `?limit=1&limit=50` → **400** `doppelt ["limit"]` |
| Abweichung | **keine** — alle Vorgabezahlen stimmen Zeile für Zeile |

**Randfälle einmal durchgemessen** (nichts musste repariert werden): `?limit=1000` und `?limit=0` → 400 mit dem
Bereich 1–500; `?cursor=abc` → 400 (kein Sprung auf Seite 1); `?run=gibtsnicht` → 400; `?run=` → 400;
`?limit=1&run=x` → 400; `POST`/`OPTIONS` → **405** mit `Allow: GET,HEAD`; `HEAD` → 200 mit `ETag` und `Vary: Accept`.

**Die Lauf-Differenz, vorgerechnet (je Goal-Ausschüttung, nicht je Start)**

| Zeitpunkt in `task_results` | Zeilen | Auslöser in `audit.jsonl` | Wirkung |
|---|---|---|---|
| `2026-12-04 09:28:07` + `09:28:08` | 2 + 1 | `Kernel startup` **09:27:56** (PID 25379) | 75 → **78** Läufe, 1145 → **1148** |

Zwischen 75 und 78 liegt genau **eine** Ausschüttung von drei Zeilen (gleiche Beschreibung `goal:<id>|…`,
provider `none`, Audit-Status `failed`, Relay: lokaler Provider nicht erreichbar); `smoke 1070`, `widerspruch 27`
und `belegt 0` unverändert, `ohne_behauptung 48 → 51`. **Ehrlich dazu:** der Start **09:11:53** (PID 21251) hat in
den 38 s bis zum Stopp **keine** Goal-Zeile erzeugt — gemessen `75 / 1145` um 09:12:17 und noch einmal mit
gestopptem Kern; nachgeholt hat es die Ausschüttung des Starts 09:27:56. Die Gruppenformel aus Zyklus 44 hält:
drei Zeilen je Ausschüttung, nicht je beliebigem Neustart.

**Kandidatenprüfung — in dieser Reihenfolge verworfen**

1. **Browser-Optik** — Preview verlangt „Sign-in required", ohne Browser kein Beleg.
2. **Provider, R/W/X-Erteilung, Policy, Signatur + zweiter Zeitanker, Backup-Medium, Keyset/Rotation, EU-AI-Act** — Nutzerentscheidung.
3. **`belegt 0` / R1** — im echten Bestand nicht erreichbar (implicit-deny).
4. **Die vier alten `running`-Läufe** (`7c2624d4`, `cd421536`, `7bd3ebcd`, `f65e4920`) — unangetastet.
5. **Trace je Lauf / Gate-Zustand „held" / `record_*`** — kernel-blockiert.
6. **Aufgeblähter `data/`-Bestand** (1 148 Zeilen) — Besitzerentscheidung (Aufräumen wäre Datenlöschung).
7. **Unversionierte Schreiber außerhalb `data/`** — nicht über bestehende HTTP-Endpunkte belegbar; der getrackte
   Baum sieht nur getrackte Pfade, ein „kein Schreiber" wäre eine Behauptung ohne Meßpunkt.
8. **Offset in `audit.jsonl`** (Zyklus 44 als offen notiert) — **fällt weg**: `audit.py` ist Kernel-Schreibpfad; ein
   Wechsel des Zeitformats mitten in einer append-only-Kette mischt Zeilen ohne und mit Offset in einer Datei, und
   die Wirkung wäre nur an **neuen** Zeilen zu sehen, ohne dass die alten nachziehbar sind. Belegbar wäre das nur
   über einen Eingriff am Protokoll selbst — genau das ist verboten. Bleibt offen für einen Takt mit
   Kernel-Freigabe.
9. **Ein Befund, der genannt, aber nicht erreichbar ist** — belegbar, ohne Nutzerentscheidung, ohne Browser, ohne
   Kernel-Eingriff: **genommen**.

**Gefunden und geschlossen: die 27 Widersprüche waren benannt, aber nicht abrufbar.**

Der Bericht sagt selbst: `widerspruch_anzahl 27`, `widerspruch_gezeigt 20`, `widerspruch_gekuerzt true` — und für die
übrigen verweist er auf „die Seiten des Berichts". Bei 75 Läufen und `limit`-Vorgabe 50 heißt das: blättern und
selbst filtern. Ein Befund, den ein Bericht ausdrücklich nennt, sollte abrufbar sein, ohne dass der Leser die Liste
nachbaut.

- **`?nur=widerspruch`** filtert **die Liste** (`zeilen`, `seite`, `naechster_cursor`) — seitenweise mit demselben
  Positionscursor. Zahlen, Gleichungen und die Snapshot-Id rechnen weiter über den **ganzen** Bestand, und der
  Bericht sagt das in `filter` (`anzahl`, `von`, `regel`, `bedeutung`) statt es zu überlassen.
- **Unbekannter Filterwert → 400** mit der Liste des Erlaubten („erlaubt: widerspruch … wird nicht still als
  ‚kein Filter' gedeutet"), leerer Wert → 400, `nur` zusammen mit `run` → 400 (keine der beiden Angaben gewinnt).
- `behauptung` bleibt unverändert: `?nur=…` dort ist ein unbekannter Parameter und wird mit **400** und der Liste
  des Erlaubten (`limit`) abgelehnt — kein zweiter, halber Filterpfad.
- Prüfstand-Karte `#pruef-report-filter`: „Filter `nur=widerspruch`: 27 von 78 Läufen — die Zahlen oben, die
  Gleichungen und die Snapshot-Id gelten für den ganzen Bestand; die Liste zeigt nur diese Zeilen" plus die Regel.

**Am laufenden Kernel gemessen (PID 25379, `GET /` und `/healthz` je 200, 09:28:37)**

| Anfrage | Antwort |
|---|---|
| `GET /report` | **200** · `78 / 1148` · `smoke 1070` · `widerspruch 27 / 20 / true` · `belegt 0` · `ohne_behauptung 51` · `1148 = 1148` · `snapshot 23d104e4…` |
| `GET /report?nur=widerspruch` | **200** · `filter.anzahl 27` von `78` · 27 Zeilen · alle `widerspruch: true` · `seite.von 27` · `hat_mehr false` · Gleichung weiter `1148 = 1148` · **dieselbe** `snapshot 23d104e4…` |
| `?nur=widerspruch&limit=5` + Cursor | **200** / **200** · Position 5, 5 Zeilen, `stimmig true`, keine Überschneidung mit Seite 1 |
| `?nur=quatsch` / `?nur=` / `?nur=widerspruch&run=…` | **400** mit „erlaubt: widerspruch" / „nur ist leer" / „run und nur schließen sich aus" |
| `/behauptung?nur=widerspruch` | **400** · `unbekannte Parameter: nur` + `erlaubt ["limit"]` |
| `If-None-Match` / `Accept` / Parameter (41–44) | **304** + `Vary: Accept` · **406** · **400** — unberührt |
| Zeitbezug | `2026-12-04T09:28:37+00:00` · `UTC` · `+0000`; `date -u` derselbe Augenblick |

**Unabhängige Nachrechnung (separater Prozess, `isaac.db` ro + `audit.jsonl`, ohne Berichts-Code)**

| Größe | Eigene Zählung | Bericht |
|---|---|---|
| Zeilen | **1148** | 1148 |
| Smoke (provider-Token · drei Testbeschreibungen) | **1070** | 1070 |
| echte Läufe | **78** | 78 |
| vierte Gleichung | `1148 = 78 + 1070` | `1148 = 1148` |
| **Widerspruch**: echter Lauf, dessen **letzter** Audit-`task`-Status **nicht terminal** ist | **27** | `widerspruch_anzahl 27` = `filter.anzahl 27` |
| Statusverteilung der 78 echten Läufe | `running 27` · `failed 51` | `ohne_behauptung 51` |

Die Nachzählung ist die des Filters selbst: sie nimmt die Regel „Ergebniszeile vorhanden, aber kein terminaler
Status" (`_TERMINAL` = done/failed/error/cancelled/aborted/timeout/rejected/skipped) über `audit.jsonl` und kommt auf
**dieselben 27**. Filterzahl und Berichtszahl sind damit nicht nur gleich, sondern aus denselben Rohzeilen
nachgerechnet.

**Recherche (neu seit Liste Rev 54, keine Dublette; Datum = im Quelltext genannt)**

| Eintrag | Datum | Kern |
|---|---|---|
| devtoolshub.net, *Filtering and Sorting API Responses* — https://devtoolshub.net/blog/filtering-and-sorting-api-responses | 05.10.2026 | „Silently ignoring an invalid parameter can be dangerous because the client may believe that filtering was applied" |
| devtoolshub.net, *Pagination in REST APIs* — https://devtoolshub.net/blog/pagination-in-rest-apis | 05.10.2026 | Der Cursor muß eine Position **im gefilterten** Ergebnis darstellen; Filter vor der Seite anwenden |
| dev.to (jeff_pdc), *Designing a search endpoint in OpenAPI* — https://dev.to/jeff_pdc/designing-a-search-endpoint-in-openapi-q-filters-sorting-sparse-fieldsets-and-pagination-57fk | 08.10.2026 | „reject unknown fields and operators with a clear 400 listing the allowed set" |
| asyaofficial.com, *API Pagination Consistency: Cursors and Snapshots* — https://www.asyaofficial.com/research/api-pagination-consistency | 16.10.2026 | Cursor trägt Sortierschlüssel, Richtung, **normalisierte Filter** und Snapshot-Grenze |
| matomo-org, *Issue #25588 — Filtered total sums whole folders* — https://github.com/matomo-org/matomo/issues/25588 | 25.10.2026 | Der Fehler, den dieser Zyklus vermeidet: die gefilterte Summe zählt ganze Ordner statt der Treffer |
| daily.dev (Auth By Example), *Your list endpoint filters the rows. Does the total count?* — https://daily.dev/posts/your-list-endpoint-filters-the-rows-does-the-total-count--xpbxxbdsy | 24.11.2026 | Seite und Summe aus **einer** gefilterten Abfrage, sonst driften sie auseinander |
| help.smartsuite.com, *Filtering records using conditions* — https://help.smartsuite.com/en/articles/4766221-filtering-records-using-conditions | 01.11.2026 | „A filter hides the records that do not match… the hidden records stay in the table"; sie zählen weiter in Count/Rollup |
| vincentschmalbach.com, *Keeping Filters and Sorting Consistent Across Pages* — https://www.vincentschmalbach.com/keeping-filters-and-sorting-consistent-across-pages/ | 03.12.2026 | Filter und Sortierung über alle Seiten als **eine** Abfrage behandeln; AIP-158 verlangt unveränderte Argumente beim Seitenwechsel |
| langflow-ai, *PR #15243 — unified audit feed* — https://github.com/langflow-ai/langflow/pull/15243 | 21.09.2026 | „unknown, empty, malformed or repeated-when-single → 400, and a cursor reused with other filters → 400" |

Bewusst ausgelassen (kein Datum im Quelltext): Formbricks Hub *Filtering & Sorting*, Awardspring Docs *Pagination*,
Kontier API Docs *Pagination, filtering & sorting*, TekStache Wiki *API Pagination, Filtering & Sorting*,
AxonFlow *Audit API*, Campfire *List audit log entries*, NINJIO *Filtering*, phas.io *Filtering* und
nestarc *Query API* — alle inhaltlich passend, aber ohne belegbares Veröffentlichungsdatum.

**Prüfungen.** Block A **487 OK** (367,5 s; 483 + 4 neue Tests), Block B **114 OK** (73,1 s) = **601**, kein Verlust
(483/114 → 487/114). Beide mit **gestopptem** Kernel; `data/` davor und danach **unverändert `1e232b00…`** (33 Dateien),
`--vergleich` Exit 0.

Ein erster A-Lauf war rot (**2 Fehlschläge**, beide echt und beide meine Schuld): die Tests aus Zyklus 41/42 nagelten
`erlaubt == ["limit","cursor","run"]` fest — mit dem neuen Parameter ist die richtige Antwort
`["limit","cursor","run","nur"]`. Die Erwartung ist nachgezogen, nicht die Prüfung entfernt; danach 487 OK.
`sanity_check.py` → `Ergebnis: OK`; `node --check` → OK (1 Scriptblock, 171 697 Zeichen).

Der Endstart (PID 25379, `Kernel startup 09:27:56`) schrieb **7 Dateien**: `audit.jsonl`, `isaac.db` (+3 Goal-Läufe →
**78 / 1148**), `background_state.json`, `decay_state.json`, `goal_digest_state.json`, `owner_goals.json`,
`task_tool_states.json`; `snapshot 8db9d1e7… → 23d104e4…`, `ohne_behauptung 51`, beide Endpunkte weiter identisch.

Neu: `TestBerichtFilter` (3 HTTP-Tests: Filter zeigt nur Widersprüche und läßt die Zahlen ganz; seitenweise mit
demselben Cursor; unbekannter/leerer Filter und `nur`+`run` → 400 mit dem Erlaubten) und
`test_the_report_card_names_the_filter_and_its_scope` (Karte).

**Einordnung nach `AGENTS.md` / Taxonomie:** Kategorie **C (Observability)** mit Anzeige in **D (UI)** — kein
Kernel-Fortschritt (A). Geändert: `monitor_evidence.py`, `monitor_server.py`, `dashboard.html`,
`tests_dashboard_render.py`; Kernel, Executor, Memory, Governance, `audit.py` nicht angefasst.

**Bewusst nicht geprüft:** Browser-Optik (Preview verlangt „Sign-in required") — belegt sind nur die Karte im
Node-Harness und echte HTTP-Antworten; kein Chat-Lauf; keine Signatur, kein zweiter Zeitanker; kein `belegt`/R1.

**Weiter offen (Nutzerentscheidung):** Provider, R/W/X-Erteilung, Berichtssignatur mit zweitem Zeitanker,
Backup auf ein zweites Medium, Keyset/Rotation, EU-AI-Act-Fenster; `belegt 0` und R1 bleiben offen; Trace je Lauf und
Gate-Zustand „held" sind kernel-blockiert; der Offset in `audit.jsonl` bleibt offen (Kernel-Schreibpfad, Begründung
oben); aufgeblähter `data/`-Bestand (1 148 Zeilen) ist Besitzerentscheidung.

**Commit dieses Zyklus:** `2db5589` — Code (`monitor_evidence.py`, `monitor_server.py`, `dashboard.html`), Tests
(`tests_dashboard_render.py`) und dieser Log-Abschnitt; Listenrevision **55** im Artifact (9 neue datierte
Fundstellen, 9 undatierte namentlich ausgelassen). Der Hash-Nachtrag ist ein eigener, zweiter Commit.

### Zyklus 46 · 04.12.2026 · Ein Cursor, der seinen Filter nicht kannte

**Prüfung des Ist-Stands aus Zyklus 45 (zuerst, vor jeder Arbeit)**

| Prüfung | Befund |
|---|---|
| Commits | `2db5589` (Code/Tests/Log) und `a73edc2` (Hash-Nachtrag) im Verlauf |
| Remote-Verweis | `a73edc26aaf55de7d246ac050b913265a787f3fc` — **HEAD = REMOTE** |
| Kernel | lief, PID 25379, `/` und `/healthz` je **200** |
| `report` | **78 / 1148**, `smoke 1070`, `echt 78`, `widerspruch 27 / 20 / true`, `belegt 0`, `ohne_behauptung 51`, `1148 = 1148`, `snapshot 23d104e4…`, `2026-12-04T09:30:32+00:00` + `+0000` |
| `behauptung` | **78 / 1148**, **derselbe `ETag`**, `gemessen_um_iso 2026-12-04T09:30:32+00:00`, `UTC`, `+0000` |
| Prüfstände (45) | 487 OK / 114 OK — vor dem Takt unverändert gültig |
| Abweichung | **keine** — alle Zahlen, `snapshot`, `ETag` und Zeitangaben stimmen Zeile für Zeile |

Eigenschaften aus 39–45 nachgemessen, alle unberührt: **304** ohne Body mit `Vary: Accept` (200 ebenso);
**406** für `application/xml`, `text/csv` und `application/xml, */*;q=0` (beide Endpunkte); **200** für `*/*` und
`application/json`; **400** für `?cap=1` (`unbekannt ["cap"]` + `erlaubt`) und `?limit=1&limit=50` (`doppelt`);
**400** für `?nur=quatsch`, `?nur=` und `?nur=widerspruch&run=…`; **400** für `?nur=…` auf `behauptung`;
Zeitangabe mit Zone/Offset in beiden Endpunkten, verträglich mit `date -u`.

**Ein echter Defekt, gefunden in der Prüfung der 45er-Eigenschaft — und deshalb vor allem anderen repariert**

Der Filter aus Zyklus 45 war korrekt, der **Cursor** dazu nicht. Er trug Position, Snapshot-Id — aber nicht den
Filter. Gemessen am laufenden Kernel vor jeder Änderung:

| Anfrage | Antwort vor der Reparatur | Bedeutung |
|---|---|---|
| `?nur=widerspruch&limit=5` → Cursor, dann `?limit=5&cursor=<der>` | **200**, `seite.von 78`, Zeilen der **ungefilterten** Liste | die gefilterte Wanderung endet still in einem anderen Bestand |
| `?limit=5` → Cursor, dann `?nur=widerspruch&limit=5&cursor=<der>` | **200**, `seite.von 27`, Zeilen ab einer Position der **vollen** Liste | umgekehrt dasselbe |

Beide Antworten waren formal gültig, `stimmig true` — und inhaltlich falsch: ein Client, der die 27 Widersprüche
seitenweise liest und dabei den Filter verliert (oder ihn nachträglich setzt), bekommt Zeilen, die er nie
angefordert hat, ohne Fehler. Das ist genau die Klasse Fehler, die die Karte in Zyklus 45 verspricht auszuschließen.

**Reparatur (Code, Tests, Karte):**

- `CURSOR_VERSION = 3`; der Token trägt zusätzlich `nur` (`null` für die ungefilterte Liste). Beim Lesen wird der
  Wert geprüft: unbekannter Filter im Token → 400 („cursor nennt einen unbekannten Filter … erlaubt: widerspruch
  oder kein Filter").
- Weicht der Filter des Cursors von dem der Anfrage ab → **400** mit beiden Seiten im Klartext:
  `cursor gehört zu einer anderen Liste: er stammt aus nur=widerspruch, angefragt ist ohne Filter — ein Cursor wird
  nicht auf eine andere Liste angewendet`. Kein stiller Listenwechsel, keine Umdeutung.
- `CURSOR_REGEL` nennt jetzt Position **und** Snapshot-Id **und** Filter; `filter.bedeutung` sagt, dass der Cursor
  zu dieser Liste gehört; die Prüfstand-Karte `#pruef-report-filter` schreibt „… und ihr Cursor gilt nur für diese
  Liste".
- Version 2 ist damit eine **unbekannte** Version und wird abgelehnt (400) — alte Cursor laufen nicht weiter, was
  ehrlicher ist, als sie ohne Filterbezug zu deuten.

**Am laufenden Kernel nach der Reparatur (PID 26905, 09:35)**

| Anfrage | Antwort |
|---|---|
| `?nur=widerspruch&limit=5` + Cursor | **200** · Position 5 von 27 · 5 Zeilen · `stimmig true` · `snapshot.gleich true` (`23d104e440…`) |
| Cursor gefiltert → **ohne** Filter | **400** · „er stammt aus nur=widerspruch, angefragt ist ohne Filter" |
| Cursor ungefiltert → **mit** Filter | **400** · „er stammt aus ohne Filter, angefragt ist nur=widerspruch" |
| Token-Inhalt | `{v: 3, rang: 1, erstellt: …, id: 9468fe11…, snapshot: 23d104e440…, nur: "widerspruch"}` bzw. `nur: null` |

**Unabhängige Nachrechnung des Filters (separater Prozess, rohe `isaac.db` + `audit.jsonl`, ohne Berichts-Code).**
Sechs Seiten à 5 über den gefilterten Bericht: Positionen `0, 5, 10, 15, 20, 25`, **27 Zeilen, 27 eindeutig**, und
die Menge der gelieferten Ids ist **exakt** die Menge der 27 Läufe, deren letzter Audit-`task`-Status nicht terminal
ist (`running 27`). Damit ist auch belegt, dass der Seitenwechsel nichts wiederholt und nichts ausläßt.

**Ein zweiter Verdacht, der sich nicht bestätigt hat (und deshalb so im Log steht).** Die eigene SQL-Sortierung
(Zeit absteigend, Id aufsteigend) sagte für Position 5 andere Ids voraus als die HTTP-Seite 2 — ein Fehler sah aus
wie „Seite 2 wiederholt Seite 1". Die vollständige Wanderung zeigt: die Reihenfolge des Berichts ist nicht rein
zeitlich, weil der **Rang des Urteils** vorgeht (Widerspruchszeilen stehen in verschiedenen Rängen). 6 Seiten,
27 eindeutige Zeilen, kein Fehler — die Abweichung war meine Vergleichsannahme, nicht der Bericht.

**Kandidatenprüfung für Zyklus 46 — was wegfiel und warum**

1. **Offset in `audit.jsonl`** (seit 44 offen) — liegt im Kernel-Schreibpfad (`audit.py`): ein Formatwechsel mitten
   in einer append-only-Kette mischt Zeilen mit und ohne Offset, und am laufenden Kernel wäre er nur durch einen
   Eingriff am Protokoll selbst zu belegen. **Fällt weg**, wie in Zyklus 45 begründet.
2. **Browser-Optik** — Preview verlangt „Sign-in required", ohne Browser kein Beleg.
3. **Provider, R/W/X, Policy, Signatur + zweiter Zeitanker, Backup-Medium, Keyset/Rotation, EU-AI-Act** — Nutzerentscheidung.
4. **`belegt 0`/R1**, die vier alten `running`-Läufe, Trace je Lauf, Gate „held", `record_*` — nicht erreichbar bzw. kernel-blockiert.
5. **Aufgeblähter `data/`-Bestand**, unversionierte Schreiber außerhalb `data/` — Besitzerentscheidung bzw. über die bestehenden Endpunkte nicht belegbar.
6. **Der Cursor-Bezug zur Liste** — über echtes HTTP belegbar, ohne Nutzerentscheidung, ohne Browser, ohne Kernel-Eingriff: **genommen**.

**Lauf-Differenz, vorgerechnet (je Goal-Ausschüttung, nicht je Start)**

| Zeitpunkt in `task_results` | Zeilen | Auslöser | Wirkung |
|---|---|---|---|
| `2026-12-04 09:53:38` | **3** (`04f84540`, `1399f362`, `c2da3e39`, provider `none`) | `Kernel startup` 09:53:38 (PID 31248) | 78 → **81** Läufe, 1148 → **1151** Zeilen |

`smoke 1070`, `widerspruch 27`, `belegt 0` unverändert; `ohne_behauptung 51 → 54` (die drei neuen Zeilen tragen
keine Behauptung); `snapshot 23d104e4… → 35d74054…`, beide Endpunkte weiter identisch mit demselben `ETag`.
Die Zwischenmessung 09:35 (vor diesem Start) ergab 78 / 1148 — die Zahl aus Zyklus 45, unverändert.

**Abschlussmessung (PID 31248, 09:54:17)**

| Größe | Wert |
|---|---|
| `report` / `behauptung` | **200** / **200** · **81 / 1151** · `smoke 1070` · `echt 81` · `widerspruch 27 / 20 / true` · `belegt 0` · `ohne_behauptung 54` · `1151 = 1151` |
| Snapshot / ETag | `35d74054f83f…` in **beiden** Endpunkten, derselbe `ETag` | 
| Filter | `27 von 81` · Seite 2 Position 5 · `snapshot.gleich true` · Seiten-Walk 27 eindeutig = SQL-Menge |
| Cursor-Wechsel | **400** / **400** (beide Richtungen) |
| 304 / 406 / 400 | **304** + `Vary: Accept` · **406** · **400** (unbekannt, doppelt, `nur=quatsch`) |
| Zeit | `2026-12-04T09:54:17+00:00` · `UTC` · `+0000`; `date -u` derselbe Augenblick |

Unabhängige Nachzählung zum Endstand: **1151** Zeilen, Smoke **1070**, echt **81**, `1151 = 81 + 1070`,
**27** Widersprüche, Statusverteilung `running 27` / `failed 54`.

**Recherche (neu seit Liste 55, keine Dublette zu Rev 39–55; Datum im Quelltext)**

| Eintrag | Datum | Kern |
|---|---|---|
| [apiforge.info — API Pagination Best Practices](https://apiforge.info/guides/api-pagination-best-practices) | 26.09.2026 („First published Sep 26, 2026"; aktualisiert 04.10.2026) | „Encode the sort values and the filters the page was built with … A cursor reused with a different status filter would return wrong rows, so reject it with 400"; „a cursor built for status=paid must not be accepted with status=open" |
| [WSO2 — API Pagination: Design Patterns](https://wso2.com/api-platform/learn/api-pagination-design-patterns) | 29.09.2026 (im Text) | Cursor = undurchsichtiger Zeiger auf eine Position im Ergebnis; `next_cursor: null` als einziges Ende-Signal |
| [Prismatic — How do I implement cursor-based pagination?](https://prismatic.io/blog/how-do-i-implement-cursor-based-pagination/) | 06.11.2026 (im Text: „Nov 06, 2026") | „Bind tokens to query parameters. Reject a cursor reused with different filters or sort order … canonicalized filter fingerprint" |
| [JsonMind — API Pagination Design](https://www.jsonmind.com/guides/api-pagination-design) | 17.11.2026 („Updated Nov 17, 2026") | Cursor braucht „a hash of the normalized filter and sort" und Signatur; „opaque signed tokens scoped to the filter and sort" |
| [Anethoth — API Pagination Tokens](https://anethoth.com/api-pagination-tokens) | 10.05.2026 (publishDate der Seite) | „The cursor should also encode any filter parameters that affect the iteration … Either the server rejects a cursor that doesn't match the new filter, or the cursor is interpreted as having locked in the original filter" |
| [QASkills.sh — Testing Cursor-Pagination API Boundaries](https://qaskills.sh/blog/testing-cursor-pagination-api-boundaries) | 13.07.2026 (publishDate der Seite) | Prüftabelle mit „Filter binding: cursor valid only for original filters — prevents traversal across a changed result set" |
| [Geek Workbench — Filtering, Sorting, Pagination](https://geekworkbench.com/blog/technical/api-filtering-sorting-pagination-and-field-selection) | 30.09.2026 (publishDate der Seite) | „Cursor reused with status=pending → 400 invalid_cursor. Restart pagination when a cursor-bound filter or order changes" |
| [kindatechnical — Collections at Scale](https://kindatechnical.com/api-design-development/filtering-sorting-pagination.html) | 18.11.2026 (publishDate der Seite) | Cursors URL-safe ohne Padding; „Slotbook also binds each cursor to the query that produced it … would silently start in the wrong place" |

Bewusst ausgelassen (kein Datum belegbar): [docs.motoswap.org — Cursor Pagination](https://docs.motoswap.org/dev/guides/cursor-pagination)
und [developer.billabex.com — Pagination & Filtering](https://developer.billabex.com/en/guides/pagination). Beide
beschreiben die Regel sogar wörtlich („scope string includes the endpoint path AND its query filters", „400 with
`LIST_CURSOR_INVALID`"), tragen aber kein Veröffentlichungs- oder Änderungsdatum — inhaltlich passend, ohne Datum
nicht eintragbar.

**Prüfungen.** Block A **489 OK** (367,0 s; 487 + 2 neue Tests), Block B **114 OK** (73,3 s) = **603**, kein Verlust
gegenüber 487/114. Beide mit **gestopptem** Kernel. `data/` davor und danach **unverändert
`ddf95cec61…`** (33 Dateien), `--vergleich` Exit 0. `sanity_check.py` → `Ergebnis: OK`; `node --check` → OK
(1 Scriptblock, 174 613 Zeichen).

Ein erster A-Lauf war rot (**1 Fehlschlag**, echt und meine Schuld): `test_a_cursor_of_the_old_version_is_refused`
hielt Version **2** für die aktuelle Version und erwartete dort die Snapshot-Meldung. Mit Version 3 ist Version 2
eine *unbekannte* Version — die Erwartung ist nachgezogen (v2 → „unbekannte Version", v3 ohne Snapshot-Id →
„Snapshot"), nicht die Prüfung entfernt; danach 489 OK.

Boot-Schreibvorgänge: der Start 09:53:38 schrieb **7 Dateien** — `audit.jsonl`, `isaac.db` (+3 Goal-Läufe →
81 / 1151), `background_state.json`, `decay_state.json`, `goal_digest_state.json`, `owner_goals.json`,
`task_tool_states.json`; der Zwischenstart 09:35 (PID 26905) hatte dieselben sieben berührt, `data/` blieb während
der Prüfblöcke unverändert.

Neu: `TestCursorGehoertZurListe` (2 Tests: ein Cursor wandert nur in seiner Liste — gleicher Filter 200, Wechsel in
beide Richtungen 400 mit beiden Listen im Klartext; und der Token trägt `v: 3`, `nur` und die 64-stellige
Snapshot-Id, die ungefilterte Liste `nur: null`) plus die nachgezogene Version-Erwartung.

**Einordnung nach `AGENTS.md` / Taxonomie:** Kategorie **C (Observability)** mit Anzeige in **D (UI)** — kein
Kernel-Fortschritt (A). Geändert: `monitor_evidence.py`, `dashboard.html`, `tests_dashboard_render.py`; Kernel,
Executor, Memory, Governance, `audit.py` nicht angefasst.

**Bewusst nicht geprüft:** Browser-Optik (Preview verlangt „Sign-in required") — belegt sind nur die Karte im
Node-Harness und echte HTTP-Antworten; kein Chat-Lauf; keine Signatur, kein zweiter Zeitanker; kein `belegt`/R1.
Cursor-Signatur (HMAC) ist **nicht** umgesetzt — der Token ist weiter nur base64url/JSON; die Fundstellen oben
nennen Signieren als Option, das wäre eine eigene Entscheidung (Schlüssel).

**Weiter offen (Nutzerentscheidung):** Provider, R/W/X-Erteilung, Berichtssignatur mit zweitem Zeitanker,
Backup auf ein zweites Medium, Keyset/Rotation, EU-AI-Act-Fenster; `belegt 0` und R1 bleiben offen; Trace je Lauf und
Gate-Zustand „held" sind kernel-blockiert; der Offset in `audit.jsonl` bleibt offen (Kernel-Schreibpfad); aufgeblähter
`data/`-Bestand (1 151 Zeilen) ist Besitzerentscheidung.

**Commit dieses Zyklus:** `aa7f17c` — Code (`monitor_evidence.py`, `dashboard.html`), Tests
(`tests_dashboard_render.py`) und dieser Log-Abschnitt; Listenrevision **56** im Artifact (8 neue datierte
Fundstellen, 2 undatierte namentlich ausgelassen). Der Hash-Nachtrag ist ein eigener, zweiter Commit.

### Zyklus 47 · 04.12.2026 · Eine Liste, die sagt, wie viel fehlt — und wo der Rest steht

**Prüfung des Ist-Stands aus Zyklus 46 (zuerst, vor jeder Arbeit)**

| Prüfung | Befund |
|---|---|
| Commits | `aa7f17c` (Code/Tests/Log) und `f056f26` (Hash-Nachtrag) im Verlauf |
| Remote-Verweis | `f056f264331b5f29fa8c57a04c7c7c83c0f2ffa8` — **HEAD = REMOTE** |
| Kernel | lief, PID 31248, `/` und `/healthz` je **200** |
| `report` | **81 / 1151**, `smoke 1070`, `echt 81`, `widerspruch 27 / 20 / true`, `belegt 0`, `ohne_behauptung 54`, `1151 = 1151`, `snapshot 35d74054…`, `2026-12-04T09:56:51+00:00` + `+0000` |
| `behauptung` | **81 / 1151**, **derselbe `ETag`**, `gemessen_um_iso` derselbe Augenblick, `UTC`, `+0000` |
| Prüfstände (46) | 489 OK / 114 OK — gültig |
| Abweichung | **keine** — Laufzahl, Zeilenzahl, `anzahl/gezeigt/gekuerzt`, `ohne_behauptung`, `widerspruch`, smoke/echt, `snapshot`/`ETag` und Zeitangaben stimmen Zeile für Zeile |

Nachgemessen und unberührt: **304** ohne Body + `Vary: Accept` (200 ebenso); **406** mit `angeboten ["application/json"]`
für `application/xml`, `text/csv`, `application/xml, */*;q=0`; **200** für `*/*` und `application/json`;
**400** für unbekannte (`cap`) und doppelte (`limit`) Parameter auf **beiden** Endpunkten; `?limit=0/-1/abc/10000/501`
→ 400 mit Bereich bzw. „muss eine Zahl sein"; `?limit=500` → 200; **400** für `nur=quatsch`, `nur=`, `nur`+`run`,
`behauptung?nur=`; Filter-Seite 2 Position 5 von 27, `stimmig true`, `snapshot.gleich true`; Cursor-Wechsel beide
Richtungen **400**. Kein Defekt zu reparieren — der Takt beginnt mit dem neuen Punkt.

**Kandidatenprüfung für Zyklus 47**

1. **Offset in `audit.jsonl`** (seit 44 offen) — Kernel-Schreibpfad: ein Formatwechsel mitten in einer append-only-Kette
   mischt Zeilen mit und ohne Offset und ist am laufenden Kernel nur durch Eingriff am Protokoll zu belegen. **Fällt weg.**
2. **Cursor-Signatur/HMAC** (seit 46 offen) — braucht einen Schlüssel; Schlüsselverwaltung ist eine Nutzerentscheidung
   (dieselbe wie Keyset/Rotation). **Fällt weg**, bis du sie triffst.
3. **Browser-Optik** — Preview verlangt „Sign-in required". **Fällt weg.**
4. **Provider, R/W/X, Policy, zweiter Zeitanker, Backup-Medium, Keyset/Rotation, EU-AI-Act** — Nutzerentscheidung.
5. **`belegt 0`/R1**, die vier alten `running`-Läufe, Trace je Lauf, Gate „held", `record_*` — nicht erreichbar bzw. kernel-blockiert.
6. **Aufgeblähter `data/`-Bestand** (1 154 Zeilen), **unversionierte Schreiber außerhalb `data/`** — Besitzerentscheidung
   bzw. über die bestehenden Endpunkte nicht belegbar.
7. **Die gekürzte Behauptungsliste** — `liste_gekuerzt` stand da, aber ohne Anzahl, ohne Regel und ohne Ort für den Rest:
   **genommen.**

**Gefunden und geschlossen: „gekürzt" ohne Zahl und ohne Weg zum Rest.**

`GET /api/evidence/behauptung` liefert per Vorgabe 50 Zeilen. Am Bestand gemessen: `laeufe 81`, `liste` 50 Zeilen,
`liste_gekuerzt true` — und sonst nichts. Wer nur diesen Endpunkt liest, sieht 50 von 81 und erfährt weder **wie viele
fehlen** noch **wo sie vollständig stehen**; die Kürzung ist angezeigt, aber nicht erklärt. Die Liste `widerspruch` hat
genau das seit Zyklus 45 (`widerspruch_liste_regel`, `widerspruch_liste_pruefungen`) — die Hauptliste nicht.

**Umgesetzt (Code, Tests, Karte):**

- `LISTE_REGEL` im Klartext: Grenze, `gekürzt = laeufe > obergrenze` (**nicht** `>=` — genau an der Grenze wird nichts
  verschwiegen), und der Satz, dass die übrigen Zeilen **nicht** in dieser Antwort stehen, sondern seitenweise im
  Bericht (`/api/evidence/report`, `cursor`).
- `_liste_zaehlwerk()` rechnet die Kürzung **in der Antwort** nach: `gezeigt = min(laeufe, Obergrenze)`,
  `gekuerzt = (laeufe > Obergrenze)`, `gezeigt + nicht gezeigte = laeufe`; `liste_stimmig` ist die Konjunktion.
- Neue Felder: `liste_gezeigt`, `liste_nicht_gezeigt`, `liste_stimmig`, `liste_pruefungen`, `liste_regel`,
  `liste_bedeutung`. `liste_gekuerzt` kommt jetzt aus derselben Rechnung statt aus einem zweiten Ausdruck.
- Karte `#pruef-behauptung-liste`: „Liste: 50 von 84 Läufen gezeigt, 34 fehlen hier — die Zahlen oben sind vollständig;
  die fehlenden Zeilen stehen seitenweise im Bericht … · nachgerechnet". Fällt der Karte die Zahl, sagt sie weiter den
  alten Satz („Liste auf N Einträge begrenzt") — kein `undefined` im Blatt.

**Am laufenden Kernel gemessen (PID 5097-Nachfolger 5071, 10:25:09)**

| Anfrage | Antwort |
|---|---|
| `GET /behauptung` | **200** · `laeufe 84` · `liste` 50 · **`liste_gezeigt 50`** · **`liste_nicht_gezeigt 34`** · `liste_gekuerzt true` · **`liste_stimmig true`** · Prüfungen `50 = 50`, `1 = 1`, `50 + 34 = 84` |
| `GET /report` | **200** · **84 / 1154** · `smoke 1070` · `echt 84` · `widerspruch 27 / 20 / true` · `belegt 0` · `ohne_behauptung 57` · `1154 = 1154` · `snapshot 22d0bcbc…` |
| `behauptung` vs. `report` | derselbe `ETag`, dieselbe Zahl, dieselbe `gemessen_um_iso` (`2026-12-04T10:25:09+00:00` · `UTC` · `+0000`) |
| 304 / 406 / 400 | **304** + `Vary: Accept` · **406** mit `angeboten ["application/json"]` · **400** (unbekannt, doppelt, `nur=quatsch`, `nur`+`run`) |
| Filter-Seite 2 / Cursor-Wechsel | Position 5 von 27, `stimmig true`, `snapshot.gleich true` / **400** |

**Unabhängige Nachrechnung (separater Prozess, rohe `isaac.db` + `audit.jsonl`, ohne Berichts-Code).**
**1154** Zeilen, Smoke **1070**, echt **84**, `1154 = 84 + 1070`; **27** Widersprüche (`running 27` / `failed 57`).
Die Kürzung selbst: `gezeigt 50 + fehlt 34 = 84` und `echt == laeufe` — die Zahl der fehlenden Zeilen ist also die
Differenz aus den Rohzeilen, nicht aus dem Bericht. Zusätzlich: die 50 Ids der Liste sind eine Teilmenge der 84
Rohzeilen, und der Seiten-Walk über den Bericht (`limit=50` + Cursor) deckt **alle** 84 ab — der genannte Ort für den
Rest trägt wirklich den Rest.

**Lauf-Differenz, vorgerechnet (je Goal-Ausschüttung, nicht je Start)**

| Zeitpunkt in `task_results` | Zeilen | Auslöser | Wirkung |
|---|---|---|---|
| `2026-12-04 10:24:29` | **3** | `Kernel startup` 10:24 (PID 5071) | 81 → **84** Läufe, 1151 → **1154** Zeilen, `ohne_behauptung 54 → 57` |

`smoke 1070`, `widerspruch 27`, `belegt 0` unverändert; `snapshot 35d74054… → 22d0bcbc…`. Ehrlich dazu: der Start
**09:58** (PID 32342, für die Messung des neuen Punkts) hat in den ~40 s bis zum Stopp **keine** Goal-Zeile erzeugt —
gemessen 81 / 1151 mit den neuen Feldern; nachgeholt hat es die Ausschüttung des Endstarts 10:24.

**Recherche (neu seit Liste 56, keine Dublette zu Rev 39–56; Datum im Quelltext)**

| Eintrag | Datum | Kern |
|---|---|---|
| [dev.to (minia2a) — A count that counts the slice is not a count](https://dev.to/minia2a/a-count-that-counts-the-slice-is-not-a-count-hd1) | 27.11.2026 (im Text) | „Any cap on an output array or string needs a field that says the cap was hit. Silence is a claim that the cap was not hit, and the server is the only party that knows." Disclosure-Form: Gesamtzahl, `returned`, `truncated`, `hasMore`; „a documented cap is a contract; an undocumented one is a bug with good manners" |
| [samuelfaj.com — Paginate MCP tool results without hiding incomplete data](https://www.samuelfaj.com/en/blog/paginate-mcp-tool-results-agent/) | 20.11.2026 (publishDate) | „The response must say whether more data exists instead of making the model infer it from the list length" |
| [mvphub.tech — AI Agent Tool Result Truncation and Pagination](https://mvphub.tech/blog/ai-agent-tool-result-truncation-pagination) | 19.11.2026 (publishDate) | Die Antwort soll sagen, ob paginiert, gefiltert, gekürzt oder teilweise nicht verfügbar — und was ein fehlendes Fortsetzungssignal bedeutet |
| [makeyouragent.ai — AI Agent Tool Pagination: Prevent Silent Data Loss](https://makeyouragent.ai/blog/ai-agent-tool-result-pagination) | 28.10.2026 (publishDate) | `matching_count` vs. `returned_count`, `has_more`, `truncated`, Vollständigkeits-Statement statt Schluss aus der Seitenlänge |
| [paperclip PR #14958 — make list truncation detectable](https://github.com/paperclipai/paperclip/pull/14958) | 02.10.2026 (publishDate) | Liste ohne `total`/`hasMore`, still geklemmtes `limit`; Fix: Seiten-Metadaten veröffentlichen, „so a caller can prove a sweep is complete instead of assuming it" |
| [mcpbackend.com — count is the rows on this page, not the total](https://mcpbackend.com/learn/api/response-count-not-total/) | 06.09.2026 (Seite: „Updated October 29, 2026") | `meta.count` = `data.length`, nie größer als `limit`; ohne Gesamtzahl ist „Showing 1-25 of N" nicht ableitbar |

Bewusst ausgelassen (kein Datum belegbar): [docs.levelfour.ai — Reading a result](https://docs.levelfour.ai/mcp/results)
(dort steht das `truncated`-Feld sogar erklärt), [yigitkonur/docs-mcp-advanced-best-practices — 04-prepend-truncation-guidance](https://github.com/yigitkonur/docs-mcp-advanced-best-practices/blob/main/tool-responses/04-prepend-truncation-guidance.md)
(„Showing {limit} of {total}"), [docs.proshort.ai — Responses and paging](https://docs.proshort.ai/docs/proshort-api-responses)
und [docs.api.parsel.app — Pagination](https://docs.api.parsel.app/docs/pagination) — inhaltlich passend, ohne Datum.

**Prüfungen.** Block A **492 OK** (384,6 s; 489 + 3 neue Tests), Block B **114 OK** (73,3 s) = **606**, kein Verlust
gegenüber 489/114. Beide mit **gestopptem** Kernel. `data/` davor und danach **unverändert `05101b5451…`** (33 Dateien),
`--vergleich` Exit 0. `sanity_check.py` → `Ergebnis: OK`; `node --check` → OK (1 Scriptblock, 174 988 Zeichen).

Zwei Läufe waren rot, beide echt und beide meine Schuld:
1. **Block A (1 Fehlschlag):** `test_the_claim_card_puts_the_doubtful_run_first` erwartete den Satz „Liste auf 50
   Einträge begrenzt", den die neue Karte ersetzt. Reparatur: die Karte fällt ohne die neuen Zahlen auf genau diesen
   Satz zurück (kein `undefined`), und der Test prüft beide Formen — die alte Zusicherung bleibt gültig, die neue Karte
   hat einen eigenen Test (`test_the_cut_claim_list_names_count_and_place`).
2. **Danach (1 Fehler):** der neue Karten-Test war versehentlich an die API-Testklasse gehängt (kein `_run`). Er ist in
   `TestPruefstandPanel` verschoben, wo der Render-Harness liegt; danach 492 OK. Keine Prüfung entfernt, keine
   Erwartung abgeschwächt.

Boot-Schreibvorgänge: der Endstart 10:24 schrieb **7 Dateien** — `audit.jsonl`, `isaac.db` (+3 Goal-Läufe →
84 / 1154), `background_state.json`, `decay_state.json`, `goal_digest_state.json`, `owner_goals.json`,
`task_tool_states.json`; der Zwischenstart 09:58 berührte dieselben sieben, `data/` blieb während der Prüfblöcke
unverändert.

Neu: `TestBehauptungListeIstGekuerztUndSagtEs` (2 Tests: gekürzte Liste nennt 2 von 3 mit `2 + 1 = 3`; genau an der
Grenze ist nichts gekürzt) und `test_the_cut_claim_list_names_count_and_place` (Karte) — dazu die Felder
`liste_gezeigt`, `liste_nicht_gezeigt`, `liste_stimmig`, `liste_pruefungen`, `liste_regel`, `liste_bedeutung`.

**Einordnung nach `AGENTS.md` / Taxonomie:** Kategorie **C (Observability)** mit Anzeige in **D (UI)** — kein
Kernel-Fortschritt (A). Geändert: `monitor_evidence.py`, `dashboard.html`, `tests_dashboard_render.py`; Kernel,
Executor, Memory, Governance, `audit.py` nicht angefasst.

**Bewusst nicht geprüft:** Browser-Optik (Preview verlangt „Sign-in required") — belegt sind nur der Render-Harness
und echte HTTP-Antworten; kein Chat-Lauf; keine Signatur, kein zweiter Zeitanker; kein `belegt`/R1; Cursor-Signatur
(HMAC) nicht umgesetzt.

**Weiter offen (Nutzerentscheidung):** Provider, R/W/X-Erteilung, Berichtssignatur mit zweitem Zeitanker, Backup auf
ein zweites Medium, Keyset/Rotation, EU-AI-Act-Fenster; `belegt 0` und R1 bleiben offen; Trace je Lauf und Gate-Zustand
„held" sind kernel-blockiert; Offset in `audit.jsonl` (Kernel-Schreibpfad) und Cursor-Signatur (Schlüssel) bleiben
offen; aufgeblähter `data/`-Bestand (1 154 Zeilen) ist Besitzerentscheidung.

**Commit dieses Zyklus:** `5ae75ac` — Code (`monitor_evidence.py`, `dashboard.html`), Tests
(`tests_dashboard_render.py`) und dieser Log-Abschnitt; Listenrevision **57** im Artifact (6 neue datierte
Fundstellen, 4 undatierte namentlich ausgelassen). Der Hash-Nachtrag ist ein eigener, zweiter Commit.

### Zyklus 48 · 04.12.2026 · Dieselbe Id, zwei Antworten — jetzt derselbe Satz

**Prüfung des Ist-Stands aus Zyklus 47 (zuerst, vor jeder Arbeit)**

| Prüfung | Befund |
|---|---|
| Commits | `5ae75ac` (Code/Tests/Log) und `fcce63c` (Hash-Nachtrag) im Verlauf |
| Remote-Verweis | `fcce63cca0449f3b6d77366fbc686f1777086541` — **HEAD = REMOTE** |
| Kernel | lief, PID 5071, `/` und `/healthz` je **200** |
| `report` | **84 / 1154**, `smoke 1070`, `echt 84`, `widerspruch 27 / 20 / true`, `belegt 0`, `ohne_behauptung 57`, Gleichungen `27 = 27 · 0 = 0 · 84 = 84 · 1154 = 1154`, `snapshot 22d0bcbc…`, `2026-12-04T10:26:57+00:00` + `+0000` |
| `behauptung` | **84 / 1154**, `liste_gezeigt 50` / `liste_nicht_gezeigt 34` / `liste_stimmig true`, **derselbe `ETag`**, derselbe Augenblick |
| Prüfstände (47) | 492 OK / 114 OK |
| Abweichung | **keine** — alle Zahlen, beide Listenwerte, `snapshot`, `ETag` und Zeitangaben stimmen |

Nachgemessen und unberührt: **304** ohne Body + `Vary: Accept` (auch 200); **406** mit `angeboten ["application/json"]`
für `application/xml`, `text/csv`, `application/xml, */*;q=0`; **200** für `*/*` und `application/json`; **400** für
unbekannte/doppelte Parameter und für `limit=0/-1/abc/10000/501`; Zeit mit Zone/Offset in beiden Endpunkten, deckungsgleich
mit `date -u`; Filter-Seite 2 Position 5 von 27 mit `stimmig true` und `snapshot.gleich true`; Cursor-Wechsel beide
Richtungen **400**, unbekannter Filter im Token **400**, `nur` leer/`nur`+`run` **400**.

**Kandidatenprüfung für Zyklus 48**

1. **Offset in `audit.jsonl`** — Kernel-Schreibpfad (`audit.py`): nur durch Eingriff am Protokoll belegbar. **Fällt weg.**
2. **Cursor-Signatur/HMAC** — braucht einen Schlüssel (Nutzerentscheidung wie Keyset/Rotation). **Fällt weg.**
3. **Browser-Optik** — Preview verlangt „Sign-in required". **Fällt weg.**
4. **Provider, R/W/X, Policy, zweiter Zeitanker, Backup-Medium, EU-AI-Act** — Nutzerentscheidung.
5. **`belegt 0`/R1**, die vier alten `running`-Läufe, Trace je Lauf, Gate „held", `record_*` — nicht erreichbar/kernel-blockiert.
6. **`data/`-Bestand (1 154 Zeilen)**, unversionierte Schreiber außerhalb `data/` — Besitzerentscheidung bzw. nicht über HTTP belegbar.
7. **Eine Zeile im Bericht sagt weniger als dieselbe Zeile in der Liste** — **genommen.**

**Gefunden und geschlossen: der Bericht nannte Urteil und Regel, aber nicht den Grund.**

Zyklus 47 schickt Leser für die gekürzten 34 Zeilen in den Bericht. Dort stand je Lauf: `urteil`, `regel`, Prüfzahlen,
`widerspruch` — **nicht** der Satz, warum das Urteil gilt (`satz`), und **nicht** der Provider. Die Behauptungsliste
hatte beides. Zwei Darstellungen desselben Laufs müssen denselben Lauf beschreiben, sonst ist „die übrigen stehen im
Bericht" nur halb wahr: man findet die Zeile, aber nicht ihre Begründung.

**Umgesetzt (Code, Tests, Karte):**

- `report.zeilen[]` trägt jetzt `satz` und `provider` — aus **derselben** Funktion (`urteil_fuer_lauf`), keine zweite
  Bewertung, kein abgeleiteter Text.
- `ZEILEN_REGEL` im Klartext (was eine Zeile verspricht; „dieselbe Id trägt hier dieselben Werte wie in der Liste"),
  `zeilen_felder` (die 15 Feldnamen, sortiert) und drei in der Antwort nachgerechnete Prüfungen:
  „jede Zeile mit Regel trägt den Satz" (`50 = 50`), „Seitenfenster = min(limit, von − position)" (`50 = 50`),
  „jede Zeile stammt aus der Liste dieser Abfrage" (`50 = 50`).
- Die vier Zahlen-Gleichungen bleiben **unverändert** (27/0/84/1154) — die Zeilenprüfungen sind ein eigener Block
  (`zeilen_pruefungen`, `zeilen_stimmig`), damit die bestehende Baseline nicht umgedeutet wird.
- Karte `#pruef-report-zeilen`: nennt die Zeilenfelder, den Satz als Pflichtteil, den Kreuzverweis auf die
  Behauptungsliste und die drei Formeln mit ✓.

**Am laufenden Kernel gemessen**

| Prüfung | Ergebnis |
|---|---|
| `GET /report` (10:29, PID 6240) | **200** · **84 / 1154** · `zeilen_stimmig true` · Prüfungen `50 = 50`, `50 = 50`, `50 = 50` · 15 Felder |
| Seiten-Walk (`limit=50` + Cursor) | **84 Zeilen**, jede Zeile mit Regel trägt einen nicht-leeren `satz` |
| Kreuzvergleich Bericht ↔ Liste | **50 gemeinsame Ids**, `urteil`/`regel`/`satz`/`provider`/`behauptung` **alle gleich** |
| Nach Endstart (10:38, PID 8362) | **84 / 1154** · `widerspruch 27 / 20 / true` · `belegt 0` · `ohne_behauptung 57` · `snapshot 22d0bcbc…` · beide Endpunkte derselbe `ETag`, dieselbe Zeit `2026-12-04T10:38:00+00:00` · `UTC` / `+0000` |
| 304 / 406 / 400 | **304** + `Vary` · **406** mit `angeboten ["application/json"]` · **400** ×6 (unbekannt, doppelt, `nur=quatsch`, `nur=`, `nur`+`run`) |
| Filter / Cursor | Seite 2 Position 5 von 27, `stimmig true`, `snapshot.gleich true` / Wechsel **400** |

**Unabhängige Nachrechnung (rohe `isaac.db` + `audit.jsonl`, ohne Berichts-Code).** **1154** Zeilen, Smoke **1070**,
echt **84**, `1154 = 84 + 1070`, **27** Widersprüche (`running 27` / `failed 57`). Die neue Zusicherung selbst: der
Bericht liefert im Seiten-Walk genau **84** Zeilen (= Zahl der echten Läufe aus SQL), jede Zeile mit Regel hat einen
Satz, und für die 50 Ids, die in beiden Antworten stehen, sind Urteil, Regel, Satz, Provider und Behauptung identisch —
die Gleichheit ist über die Rohzeilen-Zahl gedeckt, nicht behauptet.

**Lauf-Differenz.** **Keine.** Die Zählung steht seit dem Start 10:24 (Gruppe `10:24:29`, 3 Zeilen) bei 84 / 1154; der
Start 10:24 und der Endstart 10:37 haben je **keine** Goal-Zeile erzeugt (gemessen: `laeufe 84` vor den Prüfblöcken,
`84` danach, `snapshot 22d0bcbc…` unverändert). Goal-Gruppen im Bestand: `09:28:08` (1), `09:53:38` (3), `10:24:29` (3)
— je Ausschüttung drei Zeilen, nicht je Start.

**Recherche (neu seit Liste 57, keine Dublette zu Rev 39–57; Datum = publishDate/Angabe der Seite)**

| Eintrag | Datum | Kern |
|---|---|---|
| [dev.to (lukman-ss) — API Versioning with Separate Invoice Contracts](https://dev.to/lukman-ss/api-versioning-with-separate-invoice-contracts-42cg) | 30.09.2026 | „One domain model, two response models": getrennte Mapper je Vertrag, gleiche Repository-Quelle — Divergenz ist eine bewusste Entscheidung, nicht ein Nebeneffekt |
| [apicomparator.com — How to Compare Two API Responses](https://www.apicomparator.com/guides/compare-api-responses) | 03.09.2026 | Fünf Vergleichsebenen (Status, Header, Struktur, Werte, Typen); „Do equivalent requests return equivalent information?" |
| [nashtechglobal — Exploratory Data Consistency Testing](https://blog.nashtechglobal.com/exploratory-data-consistency-testing) | 26.11.2026 | „Do these two representations preserve the same business meaning?" — nicht Byte-Gleichheit, sondern Bedeutung |
| [Kattiell/parity-gate](https://github.com/Kattiell/parity-gate) | 12.09.2026 | Vertrag hält Typen/Requiredness/Statuscodes, „never values"; Shape-Drift getrennt von Wert-Drift |
| [mehdi.cz — Contract Tests That Detect Provider Drift](https://www.mehdi.cz/blog/contract-tests-that-detect-provider-drift-before-production) | 25.09.2026 | Vier Vertragsebenen: transport, structure, **behaviour**, **semantics** — ein Schema beweist keine Bedeutung |
| [restfulapi.net — Contract Testing REST APIs with Pact](https://restfulapi.net/contract-testing-rest-apis-with-pact) | 30.09.2026 | „Leave out every field the consumer ignores" — und was ein Vertrag festhält, wenn ein Feld dazukommt |
| [yashkapure.com — API Contracts Between Frontend and Backend](https://www.yashkapure.com/en/blog/api-contracts-between-frontend-and-backend) | 23.05.2026 | Geteilte Schemas als eine Quelle; Vertragstests prüfen die echte Antwort gegen das Schema |

Bewusst ausgelassen (kein Datum belegbar): [docs.pact.io — Consumer Tests (Go)](https://docs.pact.io/implementation_guides/go/docs/consumer),
[Data Contract CLI — HTTP API](https://cli.datacontract.com/testing/api) und
[arn0ld87/agora — api-contracts.md](https://github.com/arn0ld87/agora/blob/main/docs/api-contracts.md) (dort steht die
Regel „Pydantic-Vertrag + Serialisierung + Zod-Spiegel + Regressionstests in einem Slice" sogar im Klartext).

**Prüfungen.** Block A **495 OK** (382,8 s; 492 + 3 neue Tests), Block B **114 OK** (76,8 s) = **609**, kein Verlust
gegenüber 492/114. Beide mit **gestopptem** Kernel; `data/` davor und danach **unverändert `b930198be2…`** (33 Dateien),
`--vergleich` Exit 0. `sanity_check.py` → `Ergebnis: OK`; `node --check` → OK (175 517 Zeichen).

Ein Zwischenlauf war rot und ist im Log, weil er echt war: der neue Karten-Test behauptete, der Satz stehe **in der
Karte** — dort steht er nicht (die Karte nennt den Vertrag, die Zeile steht im Payload). Die Erwartung ist auf das
korrigiert, was die Karte wirklich zeigt (`<strong>Satz</strong>`, den Kreuzverweis und die Formel), nicht die Prüfung
entfernt. Außerdem brach die Shell zweimal ab (Verbindung), der B-Block wurde deshalb neu gestartet; das Ergebnis steht
mit eigener Log-Datei.

Boot-Schreibvorgänge: der Endstart 10:37 schrieb **3 Dateien** — `audit.jsonl`, `background_state.json`,
`decay_state.json`; `isaac.db` blieb unverändert, weil **keine** Goal-Zeile dazukam (84 vor und nach dem Start).

Neu: `TestBerichtszeileTraegtDasUrteilMitSatz` (2 Tests: jede Zeile mit Regel trägt einen Satz und die Feldliste
beschreibt die Zeile; dieselbe Id sagt in beiden Endpunkten dasselbe) und
`test_the_report_card_names_the_row_contract` (Karte) — dazu `satz`/`provider` je Zeile, `zeilen_felder`,
`zeilen_regel`, `zeilen_pruefungen`, `zeilen_stimmig`.

**Einordnung nach `AGENTS.md` / Taxonomie:** Kategorie **C (Observability)** mit Anzeige in **D (UI)** — kein
Kernel-Fortschritt (A). Geändert: `monitor_evidence.py`, `dashboard.html`, `tests_dashboard_render.py`; Kernel,
Executor, Memory, Governance, `audit.py` nicht angefasst.

**Bewusst nicht geprüft:** Browser-Optik (Preview verlangt „Sign-in required") — belegt sind Render-Harness und echte
HTTP-Antworten; kein Chat-Lauf; keine Signatur, kein zweiter Zeitanker; kein `belegt`/R1; Cursor-Signatur nicht umgesetzt.

**Weiter offen (Nutzerentscheidung):** Provider, R/W/X-Erteilung, Berichtssignatur mit zweitem Zeitanker, Backup auf
ein zweites Medium, Keyset/Rotation, EU-AI-Act-Fenster; `belegt 0`/R1; die vier alten `running`-Läufe; Trace je Lauf und
Gate „held" (kernel-blockiert); Offset in `audit.jsonl` (Kernel-Schreibpfad); Cursor-Signatur (Schlüssel);
`data/`-Bestand (1 154 Zeilen, Besitzerentscheidung).

**Commit dieses Zyklus:** `1363389` — Code (`monitor_evidence.py`, `dashboard.html`), Tests
(`tests_dashboard_render.py`) und dieser Log-Abschnitt; Listenrevision **58** im Artifact (7 neue datierte Fundstellen,
3 undatierte namentlich ausgelassen). Der Hash-Nachtrag ist ein eigener, zweiter Commit.

### Zyklus 49 · 04.12.2026 · Zwei Antworten, zwei Verträge — und beide sagen, welchen

**Prüfung des Ist-Stands aus Zyklus 48 (zuerst, vor jeder Arbeit)**

| Prüfung | Befund |
|---|---|
| Commits | `1363389` (Code/Tests/Log) und `32759e3` (Hash-Nachtrag) im Verlauf |
| Remote-Verweis | `32759e3ada6120735615a27dec86f836bb37024e` — **HEAD = REMOTE** |
| Kernel | lief, PID 8362, `/` und `/healthz` je **200** (10:40:07) |
| `behauptung` / `report` (10:40:07) | **87 / 1157** statt 84 / 1154 · `liste_gezeigt 50` / `liste_nicht_gezeigt 37` · `ohne_behauptung 60` · Gleichungen `27 = 27 · 0 = 0 · 87 = 87 · 1157 = 1157` · `snapshot c2525f5d…` |
| Zeilenvertrag (48) | 15 Felder je Zeile, `zeilen_stimmig true`, Prüfungen `50 = 50` ×3 — unverändert |
| Prüfstände (48) | 495 OK / 114 OK |

**Die Abweichung, vorgerechnet statt behauptet.** Die erste Messung wich ab (87 / 1157), die zweite nach dem Neustart
(10:43:12) erneut (90 / 1160). Rohdaten aus `task_results` (ro, ohne Berichts-Code): **sechs** neue Zeilen, alle
`provider = none`, alle mit `goal:`-Beschreibung, alle im letzten `audit.jsonl`-Status `failed` (terminal):

| Goal-Ausschüttung | Zeilen | Ids | audit-Status | Wirkung |
|---|---|---|---|---|
| `2026-12-04 10:39:58` (2) + `10:39:59` (1) — **eine** Ausschüttung, über eine Sekundengrenze verteilt | 3 | `64f0139f`, `74c3959c`, `8209c392` | `failed` ×3 | „Ersten Arbeitsplan" |
| `2026-12-04 10:42:47` | 3 | `1c50c43b`, `44947d6f`, `8c84cfa1` | `failed` ×3 | „Recovery nach Fail" |

Damit gilt Zeile für Zeile: `84 + 3 + 3 = 90` Läufe, `1154 + 6 = 1160` Zeilen, `smoke 1070` unverändert,
`1070 + 90 = 1160`, `ohne_behauptung 57 + 6 = 63`, `liste_nicht_gezeigt 34 + 6 = 40`, `belegt 0` unverändert.
**`widerspruch` bleibt bei 27**: die sechs Zeilen sind terminal (`failed`), also keine Zeile, die einen Abschluss
behauptet, den der Status nicht bestätigt — sie zählen als „ohne Behauptung", nicht als Widerspruch. `snapshot`
wechselt mit dem Bestand (`22d0bcbc…` → `c2525f5d…` → `08af5b6a…`), beide Endpunkte tragen ihn weiter gleich.
Die Zählung ist **je Goal-Ausschüttung** vorgerechnet, nicht je Start: drei Zeilen pro Ausschüttung.

Unberührt nachgemessen (10:43/10:53): **304** ohne Body + `Vary: Accept` (auch auf 200), **406** mit
`angeboten ["application/json"]` für `application/xml`, `text/csv` und `application/xml, */*;q=0`, **200** für `*/*` und
`application/json`, **400** ×9 (unbekannter Parameter, doppelter Parameter, `limit=0/501/abc`, `cap`, `nur=quatsch`,
`nur=`, `nur`+`run`), Zeit mit Zone/Offset in beiden Endpunkten (deckungsgleich mit `date -u`), Filter-Seite 2 Position
5 von 27 mit `stimmig true` + `snapshot.gleich true`, Filter-Walk **27 eindeutige Zeilen** über alle Seiten,
Cursor-Wechsel beide Richtungen **400**, Berichts-Walk **90 Zeilen** (deckt alle Läufe), jede Zeile mit Regel hat `satz`
und `provider`. **Kein Defekt gefunden** — die einzige Abweichung war Lauf-Drift aus zwei Goal-Ausschüttungen.

**Kandidatenprüfung für Zyklus 49**

1. **Offset in `audit.jsonl`** — liegt im Kernel-Schreibpfad; ohne Eingriff am Protokoll nicht ausspielbar. **Fällt weg.**
2. **Cursor-Signatur/HMAC** — braucht einen Schlüssel (Nutzerentscheidung). **Fällt weg.**
3. **`data/`-Bestand (1 160 Zeilen)**, unversionierte Schreiber außerhalb `data/` — Besitzerentscheidung / nicht über HTTP belegbar.
4. **`belegt 0`/R1**, die vier alten `running`-Läufe, Trace je Lauf, Gate „held", `record_*` — kernel-blockiert.
5. **Provider, R/W/X, Policy, zweiter Zeitanker, Backup-Medium, Keyset/Rotation, EU-AI-Act** — Nutzerentscheidung.
6. **Browser-Optik** — Preview verlangt „Sign-in required". **Fällt weg.**
7. **Eine Antwort mit 57 Feldern ohne Schema-Kennung neben einer, die ihr Schema nennt** — **genommen.**

**Gefunden und geschlossen: die Behauptungsliste antwortete ohne Schema und ohne Feldbestand.**

Der Bericht trägt seit Zyklus 39 `schema: "isaac-evidence-report/1"`, `version: 1` und eine Leseregel. `/behauptung`
antwortete mit **57** Feldern und **keiner** Kennung. Wer nur diese Antwort in der Hand hat, kann nicht sagen, welchen
Vertrag er hält, und nicht unterscheiden, ob ein unerwartetes Feld neu (also nach der Leseregel additiv erlaubt) oder ein
Tippfehler ist. Zwei Antworten auf demselben Bestand, die sich gegenseitig zitieren, müssen auch **sagen**, welcher
Vertrag sie sind — sonst ist die Gleichheit von Zyklus 47/48 nur für den Leser wahr, der beide Seiten kennt.

**Umgesetzt (Code, Tests, Karte):**

- `BEHAUPTUNG_SCHEMA = "isaac-evidence-behauptung/1"`, `BEHAUPTUNG_VERSION = 1` — bewusst ein **anderer** Name als der
  Bericht, weil es ein anderer Vertrag ist (andere Felder, andere Bedeutung); der Test hält das fest.
- `SCHEMA_REGEL` im Klartext: Leser prüfen `schema`/`version`, `schema_felder` nennt den Feldbestand **genau dieser
  Antwort**, Felder kommen nur hinzu (Version bleibt dann stehen), keines fällt weg.
- `_mit_schema()` setzt Schema-Kopf und Feldbestand vor **beide** Antworten und rechnet zwei Prüfungen in der Antwort
  selbst nach: „Feldbestand = Schlüssel dieser Antwort" und „jedes Pflichtfeld steht im Feldbestand".
- Karte `#pruef-schema-kopf`: nennt Schema, Version, Feldbestand und die Formeln (✓), plus den Verweis auf
  `isaac-evidence-behauptung/1`; ohne diese Felder rendert sie weiter ohne `undefined`.

**Am laufenden Kernel gemessen (10:53:42, PID 11915)**

| Prüfung | Ergebnis |
|---|---|
| `report` | **90 / 1160** · `smoke 1070` · `echt 90` · `widerspruch 27 / 20 / true` · `belegt 0` · `ohne_behauptung 63` · `27 = 27 · 0 = 0 · 90 = 90 · 1160 = 1160` · `snapshot 08af5b6a…` · `2026-12-04T10:53:42+00:00` + `+0000` |
| `behauptung` | **90 / 1160** · `liste 50 / 40` `stimmig true` · **derselbe `ETag`** · derselbe Augenblick · `UTC` / `+0000` |
| **Schema (neu)** | `isaac-evidence-report/1` · **48** Felder · `schema_stimmig true` · `48 = 48` · `6 = 6` |
| **Schema (neu)** | `isaac-evidence-behauptung/1` · **63** Felder · `schema_stimmig true` · `63 = 63` · `6 = 6` |
| Zeilenvertrag (48) | 50 Zeilen · 15 Felder · `zeilen_stimmig true` · `50 = 50` ×3 |
| 304 / 406 / 400 | **304** + `Vary: Accept` · **406** mit `angeboten ["application/json"]` · **400** ×9 |
| Filter / Cursor / Walk | Seite 2 Position 5/27 `stimmig` + `snapshot.gleich` · **27** eindeutige Zeilen · Wechsel **400** · Walk **90** Zeilen, alle mit `satz` |

**Unabhängige Nachrechnung (rohe `isaac.db` + `audit.jsonl`, ohne Berichts-Code).** **1160** Zeilen, Smoke **1070**,
echt **90**, `1160 = 90 + 1070`, Statusverteilung `running 27 / failed 63`; 27 Widersprüche = die 27 nicht-terminalen
Läufe, 63 = terminal ohne `done` (deckt `ohne_behauptung 63`). Die neue Zusicherung selbst ist über die Antwort prüfbar:
`len(schema_felder)` **48** bzw. **63** und `sorted(antwort.keys())` sind identisch (Test
`test_the_field_inventory_is_the_answers_own_keys`), beide Antworten tragen verschiedene Schemata und dieselbe
Snapshot-Id. Goal-Gruppen: `10:24:29` (3), `10:39:58/59` (3), `10:42:47` (3) — je Ausschüttung drei Zeilen.

**Recherche (neu seit Liste 58, keine Dublette zu Rev 39–58; Datum = im Text der Seite belegt)**

| Eintrag | Datum | Kern |
|---|---|---|
| [arkaitzmolinuevo.com — API Versioning and Backward Compatibility](https://arkaitzmolinuevo.com/posts/api-versioning-backward-compatibility) | 03.12.2026 | Die Version ist eine Kompatibilitätsgrenze, kein Release-Zähler; additive Änderungen brauchen **keine** neue Version (RFC 9110 §2.5); „additive describes your change, not your client's parser" |
| [kindatechnical.com — What Counts as a Breaking Change](https://kindatechnical.com/api-design-development/api-backward-compatibility.html) | 18.11.2026 | „Additive" ist kein Synonym für „safe": `extra="forbid"` und `FAIL_ON_UNKNOWN_PROPERTIES` lehnen die ganze Antwort ab, wenn ein Feld dazukommt |
| [tayjava.com — Design API contracts and versioning between services](https://tayjava.com/technologies/design-api-contracts-and-versioning-between-services) | 10.11.2026 | `additionalProperties: false` auf einer wachsenden Antwort heißt „es wird nie ein neues Feld geben" — die Abmachung ist: Client ignoriert Unbekanntes, Server entfernt kein Pflichtfeld |
| [schemavela.com — Backward Compatibility in APIs](https://schemavela.com/articles/backward-compatibility-in-apis) | 05.11.2026 | AIP-180: neue Felder dürfen in derselben Major-Version hinzukommen; „wenn deine Regel annimmt, dass Clients unbekannte Antwortfelder ignorieren, **publiziere diese Annahme**" |
| [zof.ai — An API change can be valid and still break its consumers](https://zof.ai/blog/api-consumer-compatibility) | 27.10.2026 | Gültigkeit beantwortet eine andere Frage als Kompatibilität; ein neuer Enum-Wert ist schemakonform und bricht den Consumer |
| [zenitya.com — Designing JSON schemas that survive change](https://zenitya.com/blog/post/designing-json-schemas-that-last) | 13.05.2026 | Schema als „append-only"; ein `schemaVersion`-Feld, „damit ein Consumer erkennen kann, welche Form er liest" |
| [katabench.com — API Backward Compatibility During a Rolling Deployment](https://katabench.com/blog/api-backward-compatibility) | 29.09.2026 | Vertrag von Implementierung trennen; „additive does not mean harmless"; die Koexistenz-Matrix aufschreiben |

Bewusst ausgelassen: [restfulapi.net — REST API Deprecation](https://restfulapi.net/breaking-changes-and-api-deprecation/)
(30.09.2026 — **Dublette**: dieselbe Domain und dasselbe Datum wie der Eintrag in Liste 58), außerdem
[realtyapi.io — Backward Compatibility](https://www.realtyapi.io/blog/backward-compatibility) und
[keplaris.com — API Versioning Best Practices](https://keplaris.com/blogs/saas-api-versioning): Datum nur in der
Suchmaschinen-Angabe gesehen, im Seitentext nicht geprüft — **nicht eingetragen**.

**Prüfungen.** Block A **498 OK** (386,0 s; 495 + 3 neue Tests), Block B **114 OK** (76,7 s) = **612**, kein Verlust
gegenüber 495/114. Beide mit gestopptem Kernel; `data/` davor und danach **unverändert `688e37b8…`** (34 Dateien).
`sanity_check.py` → `Ergebnis: OK`; `node --check` → OK (176 104 Zeichen). Kein roter Lauf in diesem Zyklus.

**Kernel-Schreibvorgänge (benannt).** Zwischen Zyklus 48 und 49 hat der Kernel selbst geschrieben: `goal_inquiries.json`
(**neu im Baum** — daher 34 statt 33 Dateien), `goal_digest_state.json`, `owner_goals.json`, `task_tool_states.json`,
`isaac.db` (die sechs Goal-Zeilen) und fortlaufend `audit.jsonl`. Der Endstart 10:53 schrieb **3 Dateien**
(`audit.jsonl`, `background_state.json`, `decay_state.json`) und **keine** Goal-Zeile (`laeufe 90` vor und nach dem
Start, `snapshot 08af5b6a…` unverändert).

Neu: `TestBeideAntwortenNennenIhrSchema` (2 Tests) und `test_the_schema_card_names_contract_and_inventory` (Karte) —
dazu `BEHAUPTUNG_SCHEMA`, `BEHAUPTUNG_VERSION`, `SCHEMA_KOPF`, `SCHEMA_REGEL`, `_mit_schema()`, `schema_felder`,
`schema_pruefungen`, `schema_stimmig` in beiden Endpunkten.

**Einordnung nach `AGENTS.md` / Taxonomie:** Kategorie **C (Observability)** mit Anzeige in **D (UI)** — kein
Kernel-Fortschritt (A). Geändert: `monitor_evidence.py`, `dashboard.html`, `tests_dashboard_render.py`; Kernel,
Executor, Memory, Governance, `audit.py` nicht angefasst.

**Bewusst nicht geprüft:** Browser-Optik (Preview verlangt „Sign-in required") — belegt sind Render-Harness und echte
HTTP-Antworten; kein Chat-Lauf; keine Signatur, kein zweiter Zeitanker; kein `belegt`/R1; Cursor-Signatur nicht umgesetzt.

**Weiter offen (Nutzerentscheidung):** Provider, R/W/X-Erteilung, Berichtssignatur mit zweitem Zeitanker, Backup auf
ein zweites Medium, Keyset/Rotation, EU-AI-Act-Fenster; `belegt 0`/R1; die vier alten `running`-Läufe; Trace je Lauf und
Gate „held" (kernel-blockiert); Offset in `audit.jsonl` (Kernel-Schreibpfad); Cursor-Signatur (Schlüssel);
`data/`-Bestand (1 160 Zeilen, Besitzerentscheidung).

**Commit dieses Zyklus:** `3518d9e` — Code (`monitor_evidence.py`, `dashboard.html`), Tests
(`tests_dashboard_render.py`) und dieser Log-Abschnitt; Listenrevision **59** im Artifact (7 neue datierte Fundstellen,
3 ausgelassene benannt). Der Hash-Nachtrag ist ein eigener, zweiter Commit.

### Zyklus 50 · 04.12.2026 · Die Widerspruchsliste nennt jetzt ihren Grund

**Prüfung des Ist-Stands aus Zyklus 49 (zuerst, vor jeder Arbeit)**

| Prüfung | Befund |
|---|---|
| Commits | `3518d9e` (Code/Tests/Log) und `80aebaa` (Hash-Nachtrag) im Verlauf |
| Remote-Verweis | `80aebaa30646d422dbd2724634299cc1db5eaf69` — **HEAD = REMOTE** |
| Kernel | lief, PID 11915, `/` und `/healthz` je **200** (10:56:09) |
| `report` / `behauptung` | **90 / 1160** · `smoke 1070` · `echt 90` · `widerspruch 27 / 20 / true` · `belegt 0` · `ohne_behauptung 63` · `27 = 27 · 0 = 0 · 90 = 90 · 1160 = 1160` · `snapshot 08af5b6a…` · beide Endpunkte derselbe `ETag`, derselbe Augenblick |
| Liste | **50 gezeigt / 40 nicht gezeigt / `stimmig true`** |
| Schema (49) | `isaac-evidence-report/1` **48** Felder `48 = 48` · `6 = 6` · `isaac-evidence-behauptung/1` **63** Felder `63 = 63` · `6 = 6` · beide `schema_stimmig true` |
| Zeilenvertrag (48) | 50 Zeilen × 15 Felder, `zeilen_stimmig true`, `50 = 50` ×3 |
| Abweichung | **keine** — jede Zahl der Abschlussmeldung von Zyklus 49 stimmt |

Nachgemessen und unberührt: **304** ohne Body + `Vary: Accept` (auch 200), **406** mit `angeboten ["application/json"]`
für `application/xml`, `text/csv`, `application/xml, */*;q=0`, **200** für `*/*` und `application/json`, **400** ×9
(unbekannt, doppelt, `limit=0/501/abc`, `cap`, `nur=quatsch`, `nur=`, `nur`+`run`), Zeit mit Zone/Offset in beiden
Endpunkten (deckungsgleich mit `date -u` 10:56:09), Filter-Seite 2 Position 5 von 27 mit `stimmig true` +
`snapshot.gleich true`, Filter-Walk **27 eindeutige Zeilen**, Cursor-Wechsel **400**, Berichts-Walk deckt alle Läufe,
jede Zeile mit Regel trägt `satz` + `provider`. **Kein Defekt** — der Ist-Stand war unverändert.

**Lauf-Differenz (je Goal-Ausschüttung, aus `isaac.db`+`audit.jsonl`, nicht je Start).** Zwischen der Messung 10:56 und
dem Neustart 10:58 kam **eine** Ausschüttung dazu: `2026-12-04 10:58:21` (1 Zeile) + `10:58:22` (2 Zeilen) =
**3 Zeilen**, `provider none`, Beschreibung `goal:…|Recovery nach Fail: …`, letzter audit-Status `failed` (terminal).

| Messung | Läufe | Zeilen | smoke | echt | ohne_behauptung | liste_nicht | widerspruch | snapshot |
|---|---|---|---|---|---|---|---|---|
| Zyklus 49 (10:56) | 90 | 1160 | 1070 | 90 | 63 | 40 | 27 | `08af5b6a…` |
| Zyklus 50 (11:07) | 93 | 1163 | 1070 | 93 | 66 | 43 | 27 | `4413ffe1…` |

`90 + 3 = 93`, `1160 + 3 = 1163`, `1070 + 93 = 1163`, `63 + 3 = 66`, `40 + 3 = 43`, `belegt 0` unverändert.
**`widerspruch` bleibt 27**: die drei neuen Zeilen sind terminal (`failed`) und behaupten keinen Abschluss — sie zählen
als „ohne Behauptung", nicht als Widerspruch (`running 27` / `failed 66` in der Rohzählung). Goal-Gruppen:
`10:42:47` (3), `10:53` (keine), `10:58:21/22` (3) — je Ausschüttung drei Zeilen.
Die Feldbestände wachsen mit dem Punkt: **48 → 52** und **63 → 67** Felder (+4 durch `widerspruch_felder`,
`widerspruch_zeilen_regel`, `widerspruch_zeilen_pruefungen`, `widerspruch_zeilen_stimmig`), beide `schema_stimmig true`.

**Kandidatenprüfung für Zyklus 50**

1. **Offset in `audit.jsonl`** — liegt im Kernel-Schreibpfad (`audit.py`); ohne Eingriff am Protokoll nicht ausspielbar. **Fällt weg.**
2. **Cursor-Signatur/HMAC** — braucht einen Schlüssel (Nutzerentscheidung wie Keyset/Rotation). **Fällt weg.**
3. **`data/`-Bestand (1 163 Zeilen)**, unversionierte Schreiber außerhalb `data/` — Besitzerentscheidung / nicht über HTTP belegbar.
4. **`belegt 0`/R1**, die vier alten `running`-Läufe, Trace je Lauf, Gate „held", `record_*` — kernel-blockiert.
5. **Provider, R/W/X, Policy, zweiter Zeitanker, Backup-Medium, Keyset/Rotation, EU-AI-Act** — Nutzerentscheidung.
6. **Browser-Optik** — Preview verlangt „Sign-in required". **Fällt weg.**
7. **Die Widerspruchsliste liefert 20 Ids ohne Grund, obwohl dieselbe Id in den Berichtsseiten einen Satz hat** — **genommen.**

**Gefunden und geschlossen: `widerspruch` nannte Id und Urteil, aber nicht den Satz.**

Der Bericht führt 27 Widersprüche und zeigt 20 (`widerspruch_gekuerzt`), die Behauptungsliste ebenso. Beide Zeilen
trugen nur `id`, `erstellt`, `audit_status`, `urteil`. Wer dort eine Id findet, muss in die Seiten wechseln, um zu
erfahren, **warum** sie ein Widerspruch ist — obwohl Zyklus 48 für jede Berichtszeile genau das zugesichert hat. Es war
die letzte Zeilenform, die ihre Behauptung ohne Grund auslieferte; der Bericht zeigt für die übrigen Zeilen auf sich
selbst, also muss die Liste, die er an erster Stelle nennt, dasselbe können.

**Umgesetzt (Code, Tests, Karte):**

- Jede Widerspruchszeile trägt jetzt neun Felder: `id`, `erstellt`, `audit_status`, `behauptung`,
  `behauptung_quelle`, `urteil`, `regel`, `satz`, `provider` — Ausschnitte **desselben** `urteil_fuer_lauf`, keine
  zweite Bewertung, kein abgeleiteter Text. Gilt in **beiden** Endpunkten.
- `WIDERSPRUCH_ZEILEN_REGEL` im Klartext („dieselbe Id trägt hier denselben Satz wie in jeder Seite des Berichts und in
  der Liste der Behauptungen"), `widerspruch_felder` (sortiert wie die anderen Bestände) und zwei in der Antwort
  nachgerechnete Prüfungen: „jede gezeigte Widerspruchszeile trägt Regel und Satz" (`20 = 20`) und „die gezeigten Ids
  sind eindeutig" (`20 = 20`) — dazu `widerspruch_zeilen_stimmig`.
- Karte `#pruef-widerspruch-zeilen` neben der Widerspruchskarte: nennt die neun Felder, den Kreuzverweis und die
  Formeln (✓); ohne diese Felder rendert sie weiter ohne `undefined`.

**Am laufenden Kernel gemessen (11:07:23, PID 15181)**

| Prüfung | Ergebnis |
|---|---|
| `report` | **93 / 1163** · `smoke 1070` · `echt 93` · `widerspruch 27 / 20 / true` · `belegt 0` · `ohne_behauptung 66` · `27 = 27 · 0 = 0 · 93 = 93 · 1163 = 1163` · `snapshot 4413ffe1…` · `2026-12-04T11:07:23+00:00` · `UTC` · `+0000` |
| `behauptung` | **93 / 1163** · Liste **50 / 43** `stimmig true` · **derselbe `ETag`**, derselbe Augenblick |
| **Widerspruchszeilen (neu)** | 20 Zeilen à **9 Felder** · `widerspruch_zeilen_stimmig true` · `20 = 20` · `20 = 20` — in **beiden** Antworten |
| Schema (49) | `isaac-evidence-report/1` **52** Felder `52 = 52` · `6 = 6` · `…behauptung/1` **67** Felder `67 = 67` · `6 = 6` · beide `schema_stimmig true` |
| Zeilenvertrag (48) | 50 Zeilen × 15 Felder, `50 = 50` ×3 |
| 304 / 406 / 400 | **304** + `Vary: Accept` · **406** ×3 · **200** ×2 · **400** ×9 |
| Filter / Cursor / Walk | Seite 2 Position 5/27 `stimmig` + `snapshot.gleich` · **27** eindeutige Zeilen · Wechsel **400** · Walk **93** Zeilen, alle mit `satz` |

**Unabhängige Nachrechnung (rohe `isaac.db` + `audit.jsonl`, ohne Berichts-Code).** **1163** Zeilen, Smoke **1070**,
echt **93**, `1163 = 93 + 1070`, Status `running 27 / failed 66`; 27 Widersprüche = die 27 nicht-terminalen Läufe,
66 = terminal ohne `done` (deckt `ohne_behauptung 66`). Die neue Zusicherung: die 20 gezeigten Widerspruchs-Ids stehen
**alle** im Seiten-Walk des Berichts, und für jede gilt `satz` und `provider` **identisch** in `widerspruch`, `zeilen`
und `behauptung.liste` (gemessen 20/20, `gleicher Satz True`). Damit ist die Gleichheit über drei Darstellungen
gedeckt, nicht behauptet.

**Recherche (neu seit Liste 59, keine Dublette zu Rev 39–59; Datum = Angabe der Seite)**

| Eintrag | Datum | Kern |
|---|---|---|
| [iamjenjohns.com — API design for mobile clients: pagination, versioning and error contracts](https://iamjenjohns.com/blog/api-design-for-mobile-clients-pagination-versioning-and-error-contracts) | 29.11.2026 | Keyset-Cursor statt Seitenzahl; „if the cursor ever needs to be tamper-proof (for example it encodes filters), sign it with an HMAC. Otherwise … return a typed `invalid_cursor` error" — genau die zwei Wege, die bei uns offen sind |
| [ones.com — Document and approve a shared error response contract](https://ones.com/blog/how-should-api-teams-document-and-approve-a-shared-error-response-contract-in-2026) | 04.11.2026 | Ein Fehlervertrag braucht mehr als ein Schema: Owner, Reviewer, Kompatibilität, Freigabe-Revision mit Datum |
| [apicoding.com — RFC 9457 Problem Details Gives API Errors One Shape](https://apicoding.com/rfc-9457-problem-details-gives-api-errors-one-shape-instead-of-fifty-ad-hoc-json-bodies) | 27.10.2026 | Der Statuscode sagt die Klasse, nicht das Problem; `type` ist die stabile Kennung, auf die Code verzweigt |
| [wso2.com — API Error Handling: Best Practices](https://wso2.com/api-platform/learn/api-error-handling) | 29.09.2026 | Ein Fehlerformat pro API statt zwei Parser; fünf Mitglieder, alle optional — Clients müssen mit Teilantworten umgehen |
| [apiforge.info — REST API Error Handling: Status Codes and Problem Details](https://apiforge.info/guides/rest-api-error-handling) | 26.09.2026 | Erst Status, dann `type`-URI für „welcher 422?"; `detail` ist für Menschen, `type` für Code |
| [prettyjson.org — RFC 9457: The Standard Way to Return Errors from JSON APIs](https://prettyjson.org/learn/rfc-9457-json-api-error-handling) | 28.06.2026 | Mitglieder mit falschem Typ werden **ignoriert**, nicht als Fehler behandelt; `type` fehlt ⇒ `about:blank` |
| [future-architect.github.io — RFC 7807 から RFC 9457 へ](https://future-architect.github.io/articles/20260611a) | 11.06.2026 | Was sich zwischen 7807 und 9457 ändert (type-URI-Guidance, mehrere Probleme in einer Antwort) |

Bewusst ausgelassen: [restfulapi.net — REST API Error Handling](https://restfulapi.net/rest-api-error-handling)
(30.09.2026 — **Dublette**: dieselbe Domain und dasselbe Datum wie der Eintrag in Liste 58),
[kindatechnical — Error Responses Clients Can Act On](https://kindatechnical.com/api-design-development/error-response-formats-rfc7807.html)
(18.11.2026 — **Dublette** zu Liste 59), [prettyjson.org — RFC 7807 vs 9457](https://prettyjson.org/learn/rfc-7807-vs-rfc-9457-api-error-handling)
(23.07.2026 — gleiche Domain wie ein Eintrag dieses Zyklus, daher nicht doppelt geführt).

**Prüfungen.** Block A **501 OK** (391,3 s; 498 + 3 neue Tests), Block B **114 OK** (72,5 s) = **615**, kein Verlust
gegenüber 498/114. Beide mit gestopptem Kernel; `data/` davor und danach **unverändert `6829db59…`** (34 Dateien).
`sanity_check.py` → `Ergebnis: OK`; `node --check` → OK (176 687 Zeichen).

Ein Zwischenlauf war rot, und zwar aus zwei eigenen Fehlern: der neue Test behauptete `regel == "R2"` für einen Lauf
**ohne** jeden Gate-Event (das Repo sagt dafür `R3`) und verglich `widerspruch_felder` mit einer alphabetisch sortierten
Schlüsselliste, während die Feldliste in logischer Reihenfolge stand. Korrigiert wurde beides an der Ursache: die
Assertion prüft jetzt, **dass** eine Regel und ein Satz da sind (welche Regel gilt, entscheidet das Repo), und die
Feldliste wird sortiert ausgeliefert wie `zeilen_felder` und `schema_felder`. Keine Prüfung abgeschwächt.

**Kernel-Schreibvorgänge (benannt).** Der Endstart 11:07 schrieb **3 Dateien** — `audit.jsonl`,
`background_state.json`, `decay_state.json` — und **keine** Goal-Zeile (`laeufe 93` vor und nach dem Start,
`snapshot 4413ffe1…` unverändert). Die drei Zeilen des Zyklus (10:58:21/22) hat der Kernel selbst über die
Goal-Ausschüttung „Recovery nach Fail" geschrieben; ich habe keine Zeile gesetzt.

Neu: `TestWiderspruchszeileNenntIhrenGrund` (2 Tests) und `test_the_widerspruch_card_names_the_row_fields` (Karte) —
dazu `WIDERSPRUCH_ZEILEN_FELDER`, `WIDERSPRUCH_ZEILEN_REGEL`, `_widerspruch_zeilen()` und die vier neuen Felder in
beiden Endpunkten.

**Einordnung nach `AGENTS.md` / Taxonomie:** Kategorie **C (Observability)** mit Anzeige in **D (UI)** — kein
Kernel-Fortschritt (A). Geändert: `monitor_evidence.py`, `dashboard.html`, `tests_dashboard_render.py`; Kernel,
Executor, Memory, Governance, `audit.py` nicht angefasst.

**Bewusst nicht geprüft:** Browser-Optik (Preview verlangt „Sign-in required") — belegt sind Render-Harness und echte
HTTP-Antworten; kein Chat-Lauf; keine Signatur, kein zweiter Zeitanker; kein `belegt`/R1; Cursor-Signatur nicht umgesetzt.

**Weiter offen (Nutzerentscheidung):** Provider, R/W/X-Erteilung, Berichtssignatur mit zweitem Zeitanker, Backup auf
ein zweites Medium, Keyset/Rotation, EU-AI-Act-Fenster; `belegt 0`/R1; die vier alten `running`-Läufe; Trace je Lauf und
Gate „held" (kernel-blockiert); Offset in `audit.jsonl` (Kernel-Schreibpfad); Cursor-Signatur (Schlüssel);
`data/`-Bestand (1 163 Zeilen, Besitzerentscheidung).

**Commit dieses Zyklus:** `329694a` — Code (`monitor_evidence.py`, `dashboard.html`), Tests
(`tests_dashboard_render.py`) und dieser Log-Abschnitt; Listenrevision **60** im Artifact (7 neue datierte Fundstellen,
3 ausgelassene benannt). Der Hash-Nachtrag ist ein eigener, zweiter Commit.

### Zyklus 51 · 04.12.2026 · Eine Reihenfolge für beide Antworten — und der Gleichstand fällt auf

**Prüfung des Ist-Stands aus Zyklus 50 (zuerst, vor jeder Arbeit)**

| Prüfung | Befund |
|---|---|
| Commits | `329694a` (Code/Tests/Log) und `82b52e8` (Hash-Nachtrag) im Verlauf |
| Remote-Verweis | `82b52e8da72009ecc7b3334feb98497df4463f05` — **HEAD = REMOTE** |
| Kernel | lief, PID 15181, `/` und `/healthz` je **200** (11:09:16) |
| `report` / `behauptung` | **93 / 1163** · `smoke 1070` · `echt 93` · `widerspruch 27 / 20 / true` · `belegt 0` · `ohne_behauptung 66` · `27 = 27 · 0 = 0 · 93 = 93 · 1163 = 1163` · `snapshot 4413ffe1…` · beide derselbe `ETag`, derselbe Augenblick |
| Liste | **50 / 43 / `stimmig true`** |
| Schema | 52 Felder `52 = 52` · `6 = 6` und 67 Felder `67 = 67` · `6 = 6`, beide `schema_stimmig true` |
| Widerspruchszeilen (50) | 20 Zeilen à 9 Felder, `20 = 20` · `20 = 20`, `widerspruch_zeilen_stimmig true` in beiden Antworten |
| Zeilenvertrag (48) | 50 × 15 Felder, `50 = 50` ×3 |
| Abweichung | **keine** — jede Zahl der Abschlussmeldung von Zyklus 50 stimmt |

**Der Defekt, den diese Prüfung gefunden hat (kein Boot-Rauschen, sondern eine Endpunkt-Divergenz).**

Der Bericht und die Behauptungsliste zeigen bei `limit=50` dieselben Läufe zeigen zu wollen — die Liste sagt seit
Zyklus 47 ausdrücklich „die übrigen stehen seitenweise im Bericht". Gemessen am lebenden Bestand:

| Vergleich (11:10) | Ergebnis |
|---|---|
| Berichtsseite 1, 50 Ids | `087b5aa2, 8ad93051, 22479fbc, 9213e809, 9468fe11, 7c2624d4, …` |
| `behauptung.liste`, 50 Ids | `087b5aa2, 8ad93051, 22479fbc, 9468fe11, 9213e809, 7c2624d4, …` |
| identische Reihenfolge | **False** · gleiche Menge **False** · **49 von 50** gemeinsam |

Ursache: beide sortierten nach Rang und Zeit, aber bei **identischem Rang und identischer Sekunde** löste nur der Bericht
den Gleichstand über die Id auf (`sort` in drei Durchläufen, Id als letzte Stufe); die Liste machte zwei Durchläufe und
behielt bei Gleichstand die Lesereihenfolge der Datenbank. Die betroffenen Zeilen tragen beide `erstellt =
…22:41:28`; an der 50er-Grenze fiel dadurch genau eine Zeile anders aus — zwei Antworten auf denselben Bestand zählten
nicht dieselben 50 auf. **Repariert vor allem Weiteren** (siehe unten), Befund im Log, keine Prüfung abgeschwächt.

**Kandidatenprüfung für Zyklus 51**

1. **Offset in `audit.jsonl`** — Kernel-Schreibpfad (`audit.py`); ohne Eingriff am Protokoll nicht ausspielbar. **Fällt weg.**
2. **Cursor-Signatur/HMAC**, **Berichtssignatur** — beide brauchen einen Schlüssel (Nutzerentscheidung wie Keyset/Rotation). **Fällt weg.**
3. **`data/`-Bestand (1 166 Zeilen)**, unversionierte Schreiber außerhalb `data/` — Besitzerentscheidung / nicht über HTTP belegbar.
4. **`belegt 0`/R1**, die vier alten `running`-Läufe, Trace je Lauf, Gate „held", `record_*` — kernel-blockiert.
5. **Provider, R/W/X, Policy, zweiter Zeitanker, Backup-Medium, EU-AI-Act** — Nutzerentscheidung.
6. **Browser-Optik** — Preview verlangt „Sign-in required". **Fällt weg.**
7. **Zwei Antworten sortieren denselben Bestand mit zwei Sortierschlüsseln** — **genommen** (als Reparatur des oben belegten Defekts, mit Vertrag und Nachrechnung).

**Umgesetzt (Code, Tests, Karte):**

- `_sortiere_urteile()` ist jetzt der **eine** Sortierschlüssel für beide Antworten: Rang aufsteigend → Zeit absteigend →
  Id aufsteigend, in drei stabilen Durchläufen. `REIHENFOLGE_SCHLUESSEL` und `REIHENFOLGE_REGEL` stehen im Klartext in
  beiden Antworten.
- `_reihenfolge_pruefungen()` rechnet zwei Dinge in der Antwort selbst nach: „Reihenfolge ist total (kein gleiches
  Rang·Zeit·Id-Tripel)" und „innerhalb desselben Rangs ist die Zeit absteigend" — dazu `reihenfolge_stimmig`.
- Karte `#pruef-reihenfolge`: nennt den Schlüssel, den Satz „tot, also zeigt die Seite bei gleicher Grenze dieselben
  Zeilen wie die Liste" und die Formeln (✓); ohne diese Felder rendert sie weiter ohne `undefined`.

**Am laufenden Kernel gemessen**

| Prüfung | Ergebnis |
|---|---|
| **Nach der Reparatur (11:11:47, PID 16155)** | **Seite = Liste: True** (50/50 identisch, vorher 49/50) · `reihenfolge` `93 = 93` · `90 = 90` in **beiden** Antworten · `reihenfolge_stimmig true` · Felder **56 / 71** |
| `report` (11:11) | 93 / 1163 · `smoke 1070` · `widerspruch 27 / 20 / true` · `belegt 0` · `ohne_behauptung 66` · vier Gleichungen aufgehend · `snapshot 4413ffe1…` · beide derselbe `ETag` |
| Widerspruchszeilen (50) | 20 × 9 Felder · `widerspruch_zeilen_stimmig true` · `20 = 20` · `20 = 20` |
| Zeilenvertrag (48) | 50 × 15 Felder · `50 = 50` ×3 |
| 304 / 406 / 400 | **304** + `Vary: Accept` (auch 200) · **406** ×3 mit `angeboten ["application/json"]` · **200** ×2 · **400** ×9 |
| Filter / Cursor / Walk | Seite 2 Position 5/27 `stimmig` + `snapshot.gleich` · **27** eindeutige Zeilen · Wechsel **400** · Walk deckt alle Läufe, jede Zeile mit `satz` |
| **Endstart (11:20:44, PID 18303)** | **96 / 1166** · `widerspruch 27 / 20 / true` · `belegt 0` · `snapshot 9a45a607…` · Felder **56 / 71**, beide `schema_stimmig true` · `reihenfolge` `96 = 96` · `93 = 93` · **Seite = Liste: True** · `20 = 20` · `20 = 20` |

**Lauf-Differenz (je Goal-Ausschüttung, aus `isaac.db`+`audit.jsonl`).** Der Ist-Stand um 11:09 war **exakt** 93 / 1163.
Danach **eine** Ausschüttung: `2026-12-04 11:20:28` mit **3 Zeilen** (`3886c3b1`, `6f944c1c`, `b2427181`),
`provider none`, Beschreibung `goal:…|Ersten Arbeitsplan für: …`, letzter audit-Status `failed` (terminal).

| Messung | Läufe | Zeilen | smoke | echt | ohne_behauptung | liste_nicht | widerspruch | snapshot |
|---|---|---|---|---|---|---|---|---|
| Zyklus 50 (11:09) | 93 | 1163 | 1070 | 93 | 66 | 43 | 27 | `4413ffe1…` |
| Zyklus 51 (11:20) | 96 | 1166 | 1070 | 96 | 69 | 46 | 27 | `9a45a607…` |

`93 + 3 = 96`, `1163 + 3 = 1166`, `1070 + 96 = 1166`, `66 + 3 = 69`, `43 + 3 = 46`, `belegt 0` unverändert.
`widerspruch` bleibt **27** (terminale `failed`-Zeilen behaupten keinen Abschluss; Rohzählung `running 27 / failed 69`).
Die Feldbestände wachsen mit dem Punkt: **52 → 56** und **67 → 71** (+4 durch `reihenfolge_schluessel`,
`reihenfolge_regel`, `reihenfolge_pruefungen`, `reihenfolge_stimmig`), beide `schema_stimmig true`.

**Unabhängige Nachrechnung (rohe `isaac.db` + `audit.jsonl`, ohne Berichts-Code).** **1166** Zeilen, Smoke **1070**,
echt **96**, `1166 = 96 + 1070`, Status `running 27 / failed 69`; 27 Widersprüche = die 27 nicht-terminalen Läufe.
Die neue Zusicherung selbst: die 50 Ids der Berichtsseite und der Behauptungsliste sind **identisch und in derselben
Reihenfolge** (live `True`), die drei neuen Zeilen stehen alle drei in der Liste der Nicht-Gezeigten
(`43 + 3 = 46`), und die Goal-Gruppe `11:20:28` hat drei Zeilen — je Ausschüttung drei, nicht je Start.

**Recherche (neu seit Liste 60, keine Dublette zu Rev 39–60; Datum = Angabe der Seite)**

| Eintrag | Datum | Kern |
|---|---|---|
| [blog.duy.dev — Pagination Needs a Consistency Contract](https://blog.duy.dev/pagination-consistency-contract) | 06.11.2026 | „A timestamp alone is rarely a complete ordering key"; Cursorfelder non-null, Richtung und Operator müssen übereinstimmen — sonst fällt es nur auf, wenn mehrere Zeilen eine Grenz-Sekunde teilen |
| [softwarepatternslexicon — Stable pagination for Python Services](https://softwarepatternslexicon.com/python-systems-design/queries-projections-and-capacity/stable-pagination) | 23.11.2026 | „Give the list a total order"; drei Aufträge mit demselben `created_at`, der Primärschlüssel macht die Position eindeutig |
| [softwarepatternslexicon — C# Pagination, Streaming and Projections](https://softwarepatternslexicon.com/c-sharp/querying-and-data-boundaries/pagination-streaming-and-projections) | 14.11.2026 | Ein anderer Ausführungsplan kann ändern, welche der gleichzeitigen Zeilen an der Seitengrenze steht; `ThenBy(Id)` behebt es — und ein Snapshot ist es trotzdem nicht |
| [oneuptime.com — Stable Multi-Field Sorts for Clusterpedia Pagination](https://oneuptime.com/blog/post/2026-11-20-stable-multi-field-sorts-clusterpedia-pagination/view) | 20.11.2026 | Explizite Sortier-Präzedenz plus Identitäts-Tiebreaker; der Tiebreaker muss innerhalb des tatsächlichen Ergebnisraums eindeutig sein |
| [asyaofficial.com — API Pagination Consistency: Cursors and Snapshots](https://www.asyaofficial.com/research/api-pagination-consistency) | 16.10.2026 | Cursor muss **beide** Werte tragen; nur der Zeitstempel lässt keine Fortsetzung innerhalb einer Gruppe gleicher Zeit zu |
| [stacktrick.com — SQL Keyset Pagination and Stable Ordering](http://stacktrick.com/notes/sql-keyset-pagination) | 02.10.2026 | Ohne eindeutige letzte Sortierspalte darf die Datenbank Gleichstände bei jeder Abfrage anders ordnen — auch Offset-Seiten überlappen dann |
| [qaskills.sh — Testing Offset Pagination for Duplicate Records](https://qaskills.sh/blog/testing-offset-pagination-duplicate-records) | 13.07.2026 | Duplikate entstehen deterministisch an der Grenze: die letzte Zeile von Seite 1 rutscht genau auf die Position, an der Seite 2 beginnt |

Bewusst ausgelassen: [oneuptime.com — Test Cursor Pagination for Missing, Duplicate and Reordered Records](https://oneuptime.com/blog/post/2026-08-24-test-cursor-pagination-record-integrity/view)
(24.08.2026 — **gleiche Domain** wie der Eintrag dieses Zyklus, nicht doppelt geführt), und die beiden
kindatechnical-Seiten zu Keyset-Pagination (19.11.2026 / 21.11.2026) — **Domain bereits zweimal in 39–60 belegt**.

**Prüfungen.** Block A **504 OK** (398,8 s; 501 + 3 neue Tests), Block B **114 OK** (73,7 s) = **618**, kein Verlust
gegenüber 501/114. Beide mit gestopptem Kernel; `data/` davor und danach **unverändert `cf05971b…`** (34 Dateien).
`sanity_check.py` → `Ergebnis: OK`; `node --check` → OK (177 241 Zeichen).

Ein Zwischenlauf war rot, wieder ein eigener Fehler: der neue Test erwartete für die Rang-Prüfung `1 = 1`
(„ein Paar"), im Fixture haben aber alle vier Zeilen denselben Rang, also drei Paare → `3 = 3`. Korrigiert wurde die
Erwartung an den Bestand (`rechts == 3`, `ok`), nicht die Prüfung.

**Kernel-Schreibvorgänge (benannt).** Der Endstart 11:20 schrieb **7 Dateien** (`audit.jsonl`,
`background_state.json`, `decay_state.json`, `goal_digest_state.json`, `isaac.db`, `owner_goals.json`,
`task_tool_states.json`) — darunter die drei Goal-Zeilen der Ausschüttung `11:20:28`, die der Kernel selbst erzeugt hat.
Ich habe keine Zeile gesetzt.

Neu: `TestBeideAntwortenSortierenGleich` (2 Tests) und `test_the_order_card_names_the_shared_sort_key` (Karte) — dazu
`_sortiere_urteile()`, `_reihenfolge_pruefungen()`, `REIHENFOLGE_SCHLUESSEL`, `REIHENFOLGE_REGEL` und die vier neuen
Felder in beiden Antworten.

**Einordnung nach `AGENTS.md` / Taxonomie:** Kategorie **C (Observability)** mit Anzeige in **D (UI)** — kein
Kernel-Fortschritt (A). Geändert: `monitor_evidence.py`, `dashboard.html`, `tests_dashboard_render.py`; Kernel,
Executor, Memory, Governance, `audit.py` nicht angefasst.

**Bewusst nicht geprüft:** Browser-Optik (Preview verlangt „Sign-in required") — belegt sind Render-Harness und echte
HTTP-Antworten; kein Chat-Lauf; keine Signatur, kein zweiter Zeitanker; kein `belegt`/R1; Cursor-Signatur nicht umgesetzt.

**Weiter offen (Nutzerentscheidung):** Provider, R/W/X-Erteilung, Berichtssignatur mit zweitem Zeitanker, Backup auf
ein zweites Medium, Keyset/Rotation, EU-AI-Act-Fenster; `belegt 0`/R1; die vier alten `running`-Läufe; Trace je Lauf und
Gate „held" (kernel-blockiert); Offset in `audit.jsonl` (Kernel-Schreibpfad); Cursor-Signatur (Schlüssel);
`data/`-Bestand (1 166 Zeilen, Besitzerentscheidung).

**Commit dieses Zyklus:** `e13efb3` — Code (`monitor_evidence.py`, `dashboard.html`), Tests
(`tests_dashboard_render.py`) und dieser Log-Abschnitt; Listenrevision **61** im Artifact (7 neue datierte Fundstellen,
2 ausgelassene benannt). Der Hash-Nachtrag ist ein eigener, zweiter Commit.

## Zyklus 52 · 04.12.2026 · Die Snapshot-Id nennt jetzt ihre Basis

**Ist-Stand 51 (11:22:35) exakt bestätigt — keine Abweichung.** `HEAD = REMOTE = 1842654`, Kernel PID 18303, `/` und `/healthz` 200; `report` 96 / 1166, smoke 1070, echt 96, `widerspruch 27 / 20 / true`, `belegt 0`, `ohne_behauptung 69`, Gleichungen `27 = 27 · 0 = 0 · 96 = 96 · 1166 = 1166`, `snapshot 9a45a607…` und derselbe ETag in beiden Antworten, Liste 50 gezeigt / 46 nicht gezeigt / `stimmig`, Felder 56 / 71 beidseitig `stimmig`, Zeilenvertrag 50 × 15, Widerspruchszeilen `20 = 20` zweifach, Reihenfolge `96 = 96` · `93 = 93` beidseitig `stimmig`, Seite = Liste 50/50.

### Offene Kandidaten, geprüft und verworfen (in dieser Reihenfolge)

1. **Offset in `audit.jsonl`** — der fehlende Offset liegt im Kernel-Schreibpfad (`audit.py`); er ist nur mit einem Eingriff am Protokoll belegbar, nicht über HTTP. **Verworfen**, wie im Auftrag vorgesehen.
2. **Cursor-Signatur (HMAC) · Berichtssignatur** — beide brauchen einen Schlüssel, also eine Nutzerentscheidung. **Verworfen.**
3. **`unknown`-Liste (0 Läufe) trägt kein `satz`/`provider`** — im Bestand ist die Liste leer; ein Fix wäre am laufenden Kernel nicht belegbar. **Verworfen.**
4. **`behauptung?run=<id>`** — die Liste lehnt unbekannte Parameter *absichtlich* mit 400 ab (Zyklus 41). Kein Defekt, sondern Vertrag. **Verworfen.**
5. **`If-None-Match` / `Vary` / 406 / Parametergrenzen auf beiden Endpunkten** — gemessen: beide 304 ohne Body mit `Vary: Accept`, beide 406 mit `angeboten ["application/json"]` (auch bei `application/xml, */*;q=0`), beide 200 für `*/*` und `application/json`; `behauptung` lehnt unbekannte, doppelte, leere und ungültige `limit` genauso ab wie der Bericht. **Kein Defekt gefunden.**
6. **`snapshot.basis` — geschlossen (der Punkt dieses Zyklus).** Die Antwort trug Id, Rezept und ETag, aber weder die Zahl der Läufe noch den Zeitraum, über den die Id gebildet wurde. Nachrechnen konnte sie nur, wer den vollständigen Bestand selbst las — also niemand, der die Antwort in der Hand hat.

### Was gebaut wurde

`snapshot.basis` (in **beiden** Antworten, `basis_stimmig` daneben) nennt Läufe, gelesene und rohe Zeilen, Obergrenze, ersten und letzten Zeitstempel und die Rezeptfelder; `SNAPSHOT_BASIS_REGEL` sagt im Klartext, dass sich die Id damit gegen `task_results` halten lässt (Zeilen, `min(ts)`, `max(ts)`). Zwei Prüfungen halten die Basis gegen die Zahlen derselben Antwort (`102 = 102`, `1172 = 1172` je Antwort). Karte `#pruef-snapshot-basis` zeigt Basis, Zeitraum, Feldzahl und beide Formeln.

### Echt gemessen (Endstart 11:38:42, PID 23505)

| Prüfung | Ergebnis |
|---|---|
| `report` | **102 / 1172** · smoke 1070 · echt 102 · `widerspruch 27 / 20 / true` · `belegt 0` · `ohne_behauptung 75` · `27 = 27 · 0 = 0 · 102 = 102 · 1172 = 1172` · `snapshot 67c8a3a8…` |
| `behauptung` | 102 / 1172 · **50 gezeigt / 52 nicht gezeigt** · `stimmig` · gleicher ETag |
| **`snapshot.basis` neu** | `102` Läufe, `1172` gelesen, `1172` roh, `2026-11-30 04:22:24 → 2026-12-04 11:38:25`, 7 Rezeptfelder, `basis_stimmig true`, `102 = 102` · `1172 = 1172` — **in beiden Antworten gleich** |
| Felder / Schema | 56 / 71, beide `schema_stimmig true` |
| Zeilenvertrag | 50 Zeilen × 15 Felder, `zeilen_stimmig true`; `run=<id>` liefert 1 Zeile × 15, `satz`/`provider`/`regel` identisch zur Listenzeile |
| Widerspruchszeilen | `20 = 20` · `20 = 20`, `widerspruch_zeilen_stimmig true` beidseitig |
| Reihenfolge | `102 = 102` · `99 = 99` beidseitig, `reihenfolge_stimmig true`, Seite = Liste **102 Ids in identischer Ordnung** |
| 304 / 406 / 200 | beide Endpunkte 304 ohne Body mit `Vary: Accept`; 406 mit `["application/json"]` für XML, CSV und `application/xml, */*;q=0`; 200 für `*/*` und `application/json` |
| Filter + Cursor | Seite 1 Position 0/27 (5 Zeilen, Cursor), Seite 2 Position 5, `snapshot.gleich true`, `seite.stimmig true`, keine Überschneidung, alle 27 eindeutig = `widerspruch_anzahl`; Cursor ohne Filter → 400 |
| 400 | unbekannt, `limit=0/501/abc`, `nur` leer, `nur` unbekannt, `nur`+`run`, `cap` — alle 400 mit Grund |
| Zeit | `generiert_um_iso 2026-12-04T11:38:58+00:00`, Zone `UTC`, Offset `+0000`, `date -u` 11:38:42/11:39 → verträglich; `behauptung` nennt dasselbe als `gemessen_um(_iso)` |

### Lauf-Differenz, je Ausschüttung vorgerechnet

Unabhängig aus `task_results` (eigene SQL, kein Berichtscode): `1172 = 102 echt + 1070 smoke`, echter Zeitraum `2026-11-30 04:22:24 → 2026-12-04 11:38:25` — **identisch mit `snapshot.basis`**. Seit dem Stand 96 / 1166 (Grenze `2026-12-04 11:20:44`) sind **6 Zeilen** dazugekommen, in **zwei** Goal-Ausschüttungen zu je 3: `11:35:38` (`7e7a67d7`, `9339d30f`, `dd8344de`) und `11:38:25` (`45e2c7a4`, `52cc9675`, `688d787d`), alle sechs mit audit `failed`. Damit `96+6 = 102`, `1166+6 = 1172`, `ohne_behauptung 69+6 = 75`, `liste_nicht_gezeigt 46+6 = 52`; `smoke 1070` und `widerspruch 27` unverändert. Neue Id `67c8a3a8…` statt `9a45a607…` — zwei Ausschüttungen ändern den Bestand, die Id benennt ihn.

### Recherche (neu seit Revision 61)

| Eintrag | Datum | Kern |
|---|---|---|
| [hesela.com — Object ETags: checksums and conditional writes are different](https://hesela.com/analyses/object-etags-checksums-conditional-writes) | 12.10.2026 | „Record the type as well as the algorithm“ — `FULL_OBJECT` und `COMPOSITE` decken Unterschiedliches ab; ein Digest ohne Reichweite ist keine Aussage |
| [zylos.ai — A 304 Is Not a Publication Date](https://zylos.ai/research/2026-10-18-http-revalidation-evidence) | 18.10.2026 | Schwacher Validator sagt Äquivalenz, nicht Byte-Gleichheit; „a digest can identify those inspected bytes; it cannot … prove the author's assertions true“ |
| [leviathansystems.co — An S3 ETag Is Not Always a File Checksum](https://www.leviathansystems.co/articles/ai-dataset-s3-etag-versus-checksum-integrity) | 20.10.2026 | Algorithmus, Reichweite und Kodierung feststellen, sonst vergleicht man Werte über verschiedene Rechnungen |
| [aiundetectable.com — Test HTTP Validators in AI-Written Servers](https://aiundetectable.com/posts/a-304-is-not-a-short-200-test-validators-ai-written-http-server) | 03.09.2026 | Ein starker Validator muss sich ändern, sobald sich im 200er etwas Beobachtbares ändert |
| [api-contract.com — ETag and If-None-Match Conditional Requests](https://api-contract.com/api-design-fundamentals-architecture/statelessness-caching-strategies/etag-and-if-none-match-conditional-requests) | 31.07.2026 | „hash the canonical representation“ — der Tag folgt der Darstellung, nicht dem Wunsch des Clients |
| [refontelearning.com — HTTP If-Match: Prevent Lost Updates With Atomic Checks](https://www.refontelearning.com/blog/http-if-match-atomic-lost-update-prevention) | 19.09.2026 | „An opaque validator derived from the same state as the response body“ — Zustand und Tag gehören zusammen |

Bewusst ausgelassen: oneuptime.com 24.08.2026 (schon in 39–61 als ausgelassen geführt), softwarepatternslexicon.com 23.11.2026 (Domain und Datum wie Liste 61), refontelearning.com 22.09.2026 (Domain bereits in diesem Zyklus), johnkavanagh.co.uk 26.02.2024 (zu alt für „ab heute“).

### Grenzen und offen

Prüfstand: Block A **507 OK** (501 + 3 neue + 3 bestehende Kartentests; ein erster Lauf war rot, weil ich `tests_isaac30day_evidence` statt `tests_isaac_30day_evidence` aufrief — Modulname korrigiert, keine Prüfung abgeschwächt), Block B **114 OK**, `sanity_check.py` OK, `node --check` OK (178 111 Zeichen). `data/`: 24 Kerndateien unberührt; geändert haben nur der Kernel — Goal-Ausschüttungen 11:35:28/11:38:25 (`isaac.db`, `owner_goals.json`, `decay_state.json`, `background_state.json`, `task_tool_states.json`, `goal_digest_state.json`), der Endstart (`isaac.db-wal/-shm`) und ein Hintergrund-Tick 11:40:25 (`audit.jsonl`, `instincts.json`) — kein Test schreibt dorthin. **Nicht geprüft:** Browser-Optik („Sign-in required“), kein Chat-Lauf. Offen bleiben `belegt 0`/R1, die vier alten `running`-Läufe, der Offset in `audit.jsonl`, `data/`-Bestand, Cursor-/Berichtssignatur und alle Nutzerentscheidungen (Provider, R/W/X, zweiter Zeitanker, Backup-Medium, Keyset, EU-AI-Act).

**Commit dieses Zyklus:** `bda22b3` — „Let a snapshot name the rows and the time range it was taken over“.

## Zyklus 53 · 04.12.2026 · Der Tag gehört der Darstellung, nicht nur dem Bestand

**Ist-Stand 52 (11:42:34) exakt bestätigt — keine Abweichung:** `HEAD = REMOTE = 0bd5ae2`, Kernel PID 23505, `/` und `/healthz` 200; `report` 102 / 1172, smoke 1070, echt 102, `widerspruch 27 / 20 / true`, `belegt 0`, `ohne_behauptung 75`, `27 = 27 · 0 = 0 · 102 = 102 · 1172 = 1172`, `snapshot 67c8a3a8…`, `basis` 102 / 1172 / 1172 roh · `2026-11-30 04:22:24 → 2026-12-04 11:38:25` · 7 Felder · `102 = 102` · `1172 = 1172`, Liste 50 / 52, Felder 56 / 71, Zeilenvertrag 50 × 15, Widerspruchszeilen `20 = 20` zweifach, Reihenfolge `102 = 102` · `99 = 99`, Seite = Liste 102/102.

### Der Befund: ein Tag für lauter verschiedene Antworten

Gemessen am laufenden Kernel, ohne jede Änderung:

| Abruf | Vorher |
|---|---|
| `GET /report` (50 Zeilen) | `200`, `ETag W/"67c8a3a8…"` |
| `GET /report?limit=5` (5 Zeilen) | `200`, **derselbe** Tag |
| `GET /report?limit=5&cursor=…` (Seite 2) | `200`, **derselbe** Tag |
| `GET /report?nur=widerspruch&limit=5` | `200`, **derselbe** Tag |
| `GET /report?limit=5` mit `If-None-Match: W/"67c8a3a8…"` | **`304` ohne Body** — obwohl die Antwort 5 Zeilen hätte, der Client aber 50 hält |
| `GET /behauptung?limit=5` | `200`, **derselbe** Tag wie der Bericht |

Das war seit Zyklus 33 als Grenze dokumentiert („der Tag gilt für den Bestand, nicht für die Seite") — und genau darin liegt der Fehler: ein `304` behauptet, die gespeicherte Darstellung sei die angefragte. Wer 50 Zeilen hat und 5 anfragt, bekam „unverändert" und behielt 50. Zwei Endpunkte mit verschiedener Form trugen denselben Tag.

### Geschlossen (der Punkt dieses Zyklus): der Tag benennt die ausgelieferte Darstellung

`snapshot.etag` ist jetzt `W/"<16 Hex>"` aus SHA-256 über **Endpunkt · Snapshot-Id · `limit` · Position · `nur` · `run`**. `snapshot.etag_bestand` bleibt `W/"<snapshot.id>"` und ist in beiden Antworten gleich; `etag_gehoert_zu` sagt, woraus der Tag gebaut wurde, `etag_regel` im Klartext, `etag_pruefungen` rechnet zweimal nach („derselbe Ausschnitt ergibt denselben Tag", „eine andere Seitengröße ergibt einen anderen"), `etag_stimmig` fasst sie zusammen. `monitor_server` setzt diesen Tag als `ETag` und antwortet **nur** noch auf genau diese Darstellung mit 304; Karte `#pruef-etag-darstellung`, Karte `#pruef-report-wiederholung` sagt es neu.

| Prüfung (echtes HTTP, 11:45:54) | Ergebnis |
|---|---|
| dieselbe Darstellung zweimal | **304**, kein Body, `Vary: Accept`, `no-store` |
| `If-None-Match` (Volltag) auf `?limit=5` | **200** mit 5 Zeilen — vorher 304 |
| `If-None-Match` (limit=5-Tag) auf `?limit=5` | **304** |
| Seite 2 | **200**, eigener Tag (≠ Seite 1) |
| `nur=widerspruch&limit=5` | **200**, eigener Tag (≠ Volltag) |
| `behauptung` mit Berichts-Tag | **200**; mit eigenem Tag **304** |
| Fokus `run=<id>` | **200**, eigener Tag; wiederholt **304** |
| Bericht / Liste | `W/"88f21a7a331f0920"` / `W/"6d40b62fd613b95e"`, Bestands-Tag in beiden `W/"67c8a3a8…"` |
| Prüfungen im Bericht | `88f21a7a331f0920 = 88f21a7a331f0920` · `False = False`, `etag_stimmig true` (auch in der Liste) |

**Unabhängig nachgerechnet** (eigener HTTP-Client + eigene SQL, kein Import von `monitor_evidence`/`monitor_server`; die Tag-Regel nur aus `etag_regel`/`etag_gehoert_zu` nachgebaut): eigener SHA-256 ergibt `W/"88f21a7a331f0920"` für den Bericht und `W/"6d40b62fd613b95e"` für die Liste — beide **gleich** dem Header und `snapshot.etag`; Bestands-Tag in beiden Antworten gleich und `= W/"<snapshot.id>"`; `1172 = 102 echt + 1070 smoke`, `db-ts max 2026-12-04 11:38:25` = `basis.bis` (der Unterschied zu `basis.von` gegen `db-ts min 03:53:37` sind die Smoke-Zeilen am Anfang, die nicht geurteilt werden).

### Endstand 12:04:50 und die Lauf-Differenz

Endstart 11:45:44 (PID 25741). Zwischen der Mechanik-Messung (11:45:54, **102 / 1172**) und dem Endstand (12:04:50, **105 / 1175**) kam **eine** Goal-Ausschüttung: `11:53:37`/`11:53:38` mit 3 Zeilen (`1862f741`, `8e84eda3`, `e0e88158`, „Recovery nach Fail: Ersten Arbeitsplan", audit `failed`). Damit `102+3 = 105`, `1172+3 = 1175`, `ohne_behauptung 75+3 = 78`, `liste_nicht_gezeigt 52+3 = 55`; `smoke 1070` und `widerspruch 27` unverändert; neue Id `51b19e44…`, Basis `105 / 1175 / 1175` · `bis 2026-12-04 11:53:38`, Reihenfolge `105 = 105` · `102 = 102`. Felder bleiben 56 / 71 (die neuen `etag_*`-Felder liegen **in** `snapshot`, nicht auf oberster Ebene).

### Recherche (neu seit Revision 62)

| Eintrag | Datum | Kern |
|---|---|---|
| [motitory.com — HTTP ETags and Conditional Requests](https://motitory.com/blog/http-etag-conditional-requests) | 13.10.2026 | Ein 304 muss dieselben Header tragen wie das 200 auf dieselbe Anfrage — der Validator gehört zur Anfrage, nicht zum Bestand |
| [prachub.com — Can a 304 refresh a cached body when the ETag has changed?](https://prachub.com/resources/can-a-304-response-refresh-a-cached-body-when-the-etag-has-changed) | 24.11.2026 | Ein 304 darf nur die gespeicherte Antwort auffrischen, die er identifiziert; „A → B nur durch Tag-Tausch" ist verboten |
| [voxgig.com — How to invalidate a cached list after a create call](https://www.voxgig.com/howto/invalidate-cached-list-after-create) | 20.11.2026 | Der Listen-Cache hängt an **jedem** Query-String, nicht am ungefilterten Schlüssel; „An ETag on the list is always correct" nur je Ausschnitt |
| [cloudflew.com — CDN Revalidation Returns 304 but Users Still Get Old Content](https://www.cloudflew.com/article/Network_en/958) | 13.11.2026 | Fehlerbild ausdrücklich: „different response bodies share the same strong ETag" |
| [victorvalentineromo.com — Use ETags Without Mistaking 304 for Missing Data](https://victorvalentineromo.com/articles/conditional-api-requests-etag-304) | 28.10.2026 | „Keep the validator beside the representation" — Tag und Kopie gehören zusammen, inklusive Query |
| [learn-api.com — ETag: If-None-Match, 304 and API Caching](https://learn-api.com/rest-api/etag) | 14.09.2026 | Ein anderer Query-String ist ein anderes Request-Target; Revalidierung gilt nur für dieselbe Darstellung |
| [webdevtoolsbase.com — HTTP ETag: Conditional Requests and Cache Validation](https://webdevtoolsbase.com/blog/eta-tag) | 27.09.2026 | „A tag only has meaning in the context of the selected resource representation" |

Bewusst ausgelassen: qaskills.sh 07.08.2026 (Domain schon 13.07.2026 in Liste 61), refontelearning.com 22.09.2026 (Domain in 39–62 vergeben), nordicfinancialnews.com (Seite ohne belegbares Datum), api-contract.com 31.07.2026 (schon Liste 62).

### Verworfen (mit Grund) — die übrigen offenen Kandidaten

Offset in `audit.jsonl`: Kernel-Schreibpfad (`audit.py`), nur mit Handeingriff belegbar. Cursor-/Berichtssignatur: braucht einen Schlüssel. Ein `unknown`-Status ohne live belegbaren Lauf: der Bestand führt 0 `unknown`-Läufe, ein Fix wäre nicht am echten Kernel zu zeigen. Die vier alten `running`-Läufe und der `data/`-Bestand: kernel-blockiert. `belegt 0`/R1: nicht erreichbar (implicit-deny). Nutzerentscheidungen (Provider, R/W/X, zweiter Zeitanker, Backup, Keyset, EU-AI-Act): bleiben offen.

### Grenzen

Block A **512 OK** (507 + 4 neue + 1 Kartentest), Block B **114 OK**, `sanity_check.py` OK, `node --check` OK (178 962 Zeichen). Ein erster Block-A-Lauf war rot: drei Tests hielten die **alte** Zusage fest (Header = Bestands-Id; 304 auch bei anderer Seitengröße; Karten-Text). Sie sind auf den neuen Vertrag gezogen — inklusive der Gegenprobe, dass der alte Bestands-Tag jetzt 200 bekommt; keine Prüfung wurde entfernt oder abgeschwächt. `data/`: 24 Kerndateien unberührt; geschrieben hat nur der Kernel (Ausschüttung 11:53:38, Hintergrund-Ticks 11:55:37 und 12:03:37). **Nicht geprüft:** Browser-Optik („Sign-in required"), kein Chat-Lauf.

**Commit dieses Zyklus:** `ba248fd` — „Give the evidence ETag the representation, not just the bestand“.

## Zyklus 54 · 04.12.2026 · Eine Zahl, die die Seite zählte, und ein Satz, der das Gegenteil sagte

**Ist-Stand 53 (16:21:55) exakt bestätigt:** `HEAD = REMOTE = dfa70a9`, Kernel PID 25741, `/` und `/healthz` 200; `report` 108 / 1178, smoke 1070, echt 108, `widerspruch 27 / 20 / true`, `belegt 0`, `ohne_behauptung 81`, `27 = 27 · 0 = 0 · 108 = 108 · 1178 = 1178`, `snapshot 4ac287e7…`, Basis `108 / 1178 / 1178` · `2026-11-30 04:22:24 → 2026-12-04 12:08:50` · `108 = 108` · `1178 = 1178`, `etag W/"882a5bc028ff340a"` (Bericht) / `W/"2ba83ffb55e9f79d"` (Liste), Bestands-Tag in beiden gleich, Felder 56 / 71, Liste 50 gezeigt / 58 nicht, Zeilenvertrag 50 × 15, Widerspruchszeilen `20 = 20` zweifach, Reihenfolge `108 = 108` · `105 = 105` beidseitig `stimmig`, Seite = Liste 50/50.

**Abweichung zur Vorzyklus-Zahl (105 / 1175) aus Rawdaten begründet:** zwischen dem Zyklus-53-Endstand (`bis 2026-12-04 11:53:38`) und dieser Messung (`bis 12:08:50`) kam **eine** Goal-Ausschüttung mit **3** Zeilen — `2f418b14`, `6560c335`, `b3cea61c`, alle `2026-12-04 12:08:50`, „Recovery nach Fail: Ersten Arbeitsplan", provider `none`. Damit `105 + 3 = 108`, `1175 + 3 = 1178`, `ohne_behauptung 78 + 3 = 81`, `liste_nicht_gezeigt 55 + 3 = 58`, Reihenfolge `102 + 3 = 105`; `smoke 1070` und `widerspruch 27` unverändert. Unabhängig nachgerechnet (eigene SQL, eigener `audit.jsonl`-Leser, kein Import von `monitor_evidence`): `1178 = 108 echt + 1070 smoke` (949 `benchmark-provider`, 38 `mock-provider`, 83 Testbeschreibung), Urteile `fraglich 5 · nicht_belegbar 22 · ohne_behauptung 81`, Status der echten Läufe `running 27 / failed 81`, Zeitraum `2026-11-30 04:22:24 → 2026-12-04 12:08:50` — deckungsgleich mit der Antwort.

### Reparatur zuerst: ein Satz, der dem eigenen Vertrag widersprach

`snapshot.wiederholung` sagte ausgeliefert: „`etag` = W/`<snapshot.id>` benennt den Bestand, nicht die Seite (er ändert sich nicht mit `limit` oder `cursor`)" — während `snapshot.etag` 16 Hex trug (`882a5bc028ff340a`) und `etag_regel` daneben das Gegenteil zusagte. Zwei Sätze in derselben Antwort, einer davon falsch; messbar war der Tag für `?limit=5` ein anderer (`bc70e0133dedd50f`). Das war ein Rest aus Zyklus 53, der dort nicht mitgezogen wurde. Der Satz nennt jetzt beide Tags und wer was bekommt (Darstellungs-Tag → 304 nur für genau diese Darstellung; Bestands-Tag → 200), Test `test_the_repeat_note_names_the_representation_tag` hält ihn gegen `etag`/`etag_id`.

### Der Punkt: `mit_regel` zählte die Seite, nicht den Bestand

Gemessen am laufenden Kernel vor der Änderung, echtes HTTP:

| Abruf | `bestand.laeufe` | `mit_behauptung` | `ohne_regel` | **`mit_regel`** |
|---|---|---|---|---|
| `?limit=1` | 108 | 27 | 0 | **1** |
| `?limit=5` | 108 | 27 | 0 | **5** |
| `?limit=50` | 108 | 27 | 0 | **50** |

Jede Nachbarzahl galt für den ganzen Bestand, diese eine für die ausgelieferte Seite — und daneben stand `seite.cursor_regel`: „die Zahlen des Berichts werden auf jeder Seite neu über den ganzen Bestand gerechnet". Die Sonde war die Arithmetik, die fehlte: `mit_regel + ohne_regel = 50 + 0 ≠ 108`. Ursache: die Seitenschleife band `mit_regel` neu an die Zeilen der Seite (Zyklus-48-Prüfung „jede Zeile mit Regel trägt den Satz") und überschrieb damit die Bestandszahl; `ohne_regel` blieb die des Bestands. Unabhängig aus Rawdaten: 108 echte Läufe, Status `running`/`failed` — alle in `bekannte_status`, also **108** geregelt, **0** ohne Regel.

Geschlossen: die Seitenliste heißt jetzt `zeilen_mit_regel`, `mit_regel` bleibt die Bestandszahl (108, nach der Ausschüttung 111). Neu daneben die Gleichung **„mit Regel + ohne Regel = Läufe"** (`108 = 108`, nach der Ausschüttung `111 = 111`), die genau diesen Fehler gemeldet hätte; `abgleich.geprueft` wächst dadurch von 4 auf 5. Die Berichtskarte zeigt jetzt auch „mit Regel · ohne Regel" (`dashboard.html`), damit die Zahl nicht nur im JSON steht.

| Prüfung (echtes HTTP, nach der Änderung) | Ergebnis |
|---|---|
| `?limit=1 / 5 / 50` | `mit_regel` **108 / 108 / 108** (vorher 1 / 5 / 50), `laeufe 108`, `ohne_regel 0` |
| Gleichungen | `27 = 27` · `0 = 0` · `108 = 108` · **`108 = 108`** (neu) · `1178 = 1178`, `abgleich_stimmig true`, `geprueft 5` |
| `wiederholung` | nennt Darstellungs- **und** Bestands-Tag; der alte Satz („er ändert sich nicht mit `limit`") ist nicht mehr enthalten |
| ETag-Matrix unverändert | gleiche Darstellung → **304** ohne Body; Volltag auf `?limit=5` → **200** (5 Zeilen); Bestands-Tag → **200**; `behauptung` mit Berichts-Tag **200**, mit eigenem Tag **304**; `Vary: Accept` beidseitig |
| Felder / Schema | 56 / 71 unverändert (die neue Gleichung liegt **in** `gleichungen`) |
| Zeilen, Liste, Widerspruch | 50 × 15, Liste 50 / 58 (später 61), `widerspruch 27 / 20 / true`, Reihenfolge beidseitig `108 = 108` · `105 = 105` |

Nach der Änderung neu gestartet (PID 1137, 16:29).

### Endstand 16:45:45 und die zweite Lauf-Differenz

**111 / 1181**, `bis 2026-12-04 16:34:16`, `snapshot 9880d4a2…`, Basis `111 / 1181 / 1181` · `04:22:24 → 16:34:16` · `111 = 111` · `1181 = 1181`, `etag W/"bb97d235b4a86739"` (Bericht) / `W/"bfe11207d75ed2ee"` (Liste), Bestands-Tag `W/"9880d4a2…"`, `mit_regel 111`, `ohne_regel 0`, Urteile `fraglich 5 · nicht_belegbar 22 · ohne_behauptung 84`, Liste 50 / 61, Reihenfolge `111 = 111` · `108 = 108` beidseitig, Felder 56 / 71. Die drei Zeilen kamen in **einer** Ausschüttung `16:34:16`: `201bca59`, `8082ea20`, `af2af91d`, „Recovery nach Fail: Ersten Arbeitsplan", provider `none`; damit `108 + 3 = 111`, `1178 + 3 = 1181`, `ohne_behauptung 81 + 3 = 84`, `liste_nicht 58 + 3 = 61`; `smoke 1070` und `widerspruch 27` unverändert.

### Recherche (neu seit Revision 63)

| Eintrag | Datum | Kern |
|---|---|---|
| [ss-global-group.com — An API Responded: Does It Cover the Data You Need?](https://ss-global-group.com/materials/api-data-completeness/) | 19.10.2026 | „A row count is not automatically the population size"; Tabellenzeile „Page distribution · 50 page rows → Returned page view; **not a property total**" — genau der Fehler dieses Zyklus |
| [mcpbackend.com — API Response Count vs Total Count](https://mcpbackend.com/learn/api/response-count-not-total/) | 29.10.2026 („Updated October 29, 2026") | „meta.count is the rows on this page, not the total"; „It is never larger than limit" — eine Zahl ohne Nenner ist keine Aussage über den Bestand |
| [developerlabs.actiknow.com — API Pagination Bugs](https://developerlabs.actiknow.com/data-engineering/api-pagination-bugs-prevent-missing-records/) | 18.11.2026 | „A source-provided total count is helpful, but not always authoritative … Use it as one control, not a universal guarantee" |
| [apisast.com — API Pagination Best Practices](https://apisast.com/blog/api-pagination-best-practices) | 19.09.2026 | „make the guarantee explicit"; „compare it with the live service in CI … exposes **drift** that a static scan cannot observe" — der Maßstab für den falschen `wiederholung`-Satz |

Bewusst ausgelassen: glossary.cloud 15.10.2026 (Datum nur im Metadatum, im Quelltext nicht sichtbar), devtoolshub.net 05.10.2026, digitalapplied.com 13.10.2026 und vincentschmalbach.com 14.11.2026 (Datum im Quelltext nicht verifiziert, daher nicht übernommen).

### Verworfen (mit Grund) — die übrigen offenen Kandidaten

Offset in `audit.jsonl`: Kernel-Schreibpfad (`audit.py`), nur mit Handeingriff belegbar. Cursor-/Berichtssignatur: braucht einen Schlüssel. Ein `unknown`-Status ohne live belegbaren Lauf (Bestand führt 0 `unknown`-Läufe). Die vier alten `running`-Läufe und der `data/`-Bestand: kernel-blockiert. `belegt 0`/R1: im echten Bestand nicht erreichbar (implicit-deny). Nutzerentscheidungen (Provider, R/W/X, zweiter Zeitanker, Backup-Medium, Keyset, EU-AI-Act-Fenster): bleiben offen.

### Grenzen

Block A **514 OK** (512 + 2 neue Tests), Block B **114 OK** (76,5 s), `sanity_check.py` OK, `node --check` OK (176 067 Zeichen, 1 Script-Block). Ein erster Block-A-Lauf war rot: `test_the_report_carries_schema_verdicts_and_an_unknown_queue` hielt die Zahl der Berichts-Gleichungen (4) fest — sie ist mit der neuen Gleichung 5, und der Test sagt jetzt, welche fünf; keine Prüfung wurde entfernt oder abgeschwächt. `data/`: die 24 Kerndateien blieben unberührt; geschrieben hat nur der Kernel — 16:26 `decay_state.json` (Neustart), 16:34 die Ausschüttung (`isaac.db`, `owner_goals.json`, `task_tool_states.json`, `goal_digest_state.json`), 16:36 `background_state.json`, 16:44 `audit.jsonl` und `instincts.json` (Hintergrund-Tick). **Nicht geprüft:** Browser-Optik („Sign-in required"), kein Chat-Lauf.

**Commit dieses Zyklus:** `a434a55` — „Count the ruled runs over the bestand, not over the page“

## Zyklus 55 · 06.12.2026 · Eine Zahl, die zählte, was sie nicht auslieferte

**Ist-Stand 54 nicht bestätigt — und aus Rawdaten erklärt:** erwartet waren 111 / 1181; gemessen wurden am laufenden Kernel (PID 1253, 19:59) **114 / 1184**, `bis 2026-12-04 16:49:28`, `snapshot 89209a38…`, `etag W/"b31cbf32f0aff676"`, `mit_regel 114`, `ohne_regel 0`, `mit_behauptung 27`, Urteile `fraglich 5 · nicht_belegbar 22 · ohne_behauptung 87`, `widerspruch 27 / 20 / true`, fünf Gleichungen `27 = 27 · 0 = 0 · 114 = 114 · 114 = 114 · 1184 = 1184`, `abgleich_stimmig true`, `geprueft 5`, Felder 56 / 71, Liste 50 gezeigt / 64 nicht (Behauptungsansicht), Reihenfolge `114 = 114` · `111 = 111` beidseitig `stimmig`.

**Differenz je Ausschüttung vorgerechnet:** zwischen dem Zyklus-54-Endstand (`bis 2026-12-04 16:34:16`, gemessen 16:45:45) und dieser Messung liegt **eine** Goal-Ausschüttung `2026-12-04 16:49:28` mit **3** Zeilen — `016a9f9e`, `5a41754c`, `babe3c27`, alle „Recovery nach Fail: Ersten Arbeitsplan", provider `none`. Damit `111 + 3 = 114`, `1181 + 3 = 1184`, `ohne_behauptung 84 + 3 = 87`, `liste_nicht_gezeigt 61 + 3 = 64`, Reihenfolge `111 + 3 = 114`; `smoke 1070` und `widerspruch 27` unverändert. Die Zahl 111 / 1181 war zum Zeitpunkt ihrer Messung richtig — der Kernel schrieb 15 Minuten nach ihr weiter (mtime `isaac.db` 16:49), nicht falsch.

Unabhängig nachgerechnet (eigene SQL auf `isaac.db`, eigener `audit.jsonl`-Leser, kein Import von `monitor_evidence`): `1184 = 114 echt + 1070 smoke` (949 `benchmark-provider`, 38 `mock-provider`, 83 Testbeschreibung), Urteile `fraglich 5 · nicht_belegbar 22 · ohne_behauptung 87`, Status der echten Läufe `None 27 / failed 87`, Zeitraum `2026-11-30 04:22:24 → 2026-12-04 16:49:28` — deckungsgleich mit der Antwort.

### Reparatur zuerst: ein Satz, der einen Weg verschwieg

`widerspruch_liste_regel` sagte ausgeliefert: „Vollständig aufzählbar sind sie über die Seiten des Berichts (`zeilen[].widerspruch: true`)" — und nannte damit das Blättern als einzigen Weg, obwohl seit Zyklus 45 `nur=widerspruch` genau diese Liste in **einer** Antwort liefert (am Kernel gemessen: 27 Zeilen, `hat_mehr false`). Der Satz nennt jetzt beide Wege und den Filter beim Namen. Dieselbe Textstelle trug den zweiten Fehler, der zum Punkt wurde.

### Der Punkt: `gezeigt` zählte die Liste, nicht die Antwort

`widerspruch_gezeigt` war die Länge der auf 20 gekürzten Liste `widerspruch` — seine eigene Regel versprach aber „wie viele davon in dieser Antwort stehen". Gemessen am laufenden Kernel vor der Änderung, echtes HTTP:

| Abruf | `widerspruch_anzahl` | **`gezeigt`** | `gekuerzt` | Widerspruchszeilen in derselben Antwort |
|---|---|---|---|---|
| `/report` | 27 | **20** | true | **27** (in `zeilen`, 50 Zeilen) |
| `/report?limit=10` | 27 | **20** | true | 10 (dazu 20 in der Liste) |
| `/report?nur=widerspruch` | 27 | **20** | true | **27** (nur diese) |
| `/behauptung` | 27 | **20** | true | **27** (in `liste`) |
| `/behauptung?limit=100` | 27 | **20** | true | **27** |

Vier von fünf Antworten behaupteten „7 fehlen" und lieferten in derselben Antwort alle 27 — eine davon (`nur=widerspruch`) existiert überhaupt nur, um sie auszuliefern. Die Berichtskarte schrieb den Fehler zusätzlich in Prosa: „die übrigen 7 stehen als `widerspruch: true` in den Seiten des Berichts" — ein Verweis auf Seiten, auf denen der Leser schon stand.

Geschlossen: `gezeigt` zählt jetzt, was **diese Antwort** ausliefert — Zeilen der Liste `widerspruch` plus Widersprüche in ihren Seitenzeilen, jede Id einmal. Drei neue Felder machen die Zusammensetzung sichtbar: `widerspruch_in_liste`, `widerspruch_in_seite`, `widerspruch_nicht_geliefert`. `gekuerzt` heißt jetzt „mindestens eine Id steht in keiner der beiden" — die Grenze der Liste ist kein Verschweigen mehr. Die beiden Listenprüfungen sind zwei unabhängige Ableitungen (Mengendifferenz und Arithmetik): „gezeigt + nicht geliefert = Widersprüche" und „gekuerzt = (anzahl > gezeigt)"; vor der Änderung hätte die erste `20 + 0 = 27` gemeldet.

| Prüfung (echtes HTTP, nach der Änderung) | Ergebnis |
|---|---|
| `/report` | `gezeigt` **27**, `in_liste 20`, `in_seite 27`, `nicht_geliefert 0`, `gekuerzt` **false** |
| `/report?nur=widerspruch` | `gezeigt` **27**, `in_seite 27`, `nicht_geliefert 0`, `gekuerzt` **false** |
| `/behauptung` | `gezeigt` **27**, `in_liste 20`, `in_seite 27`, `nicht_geliefert 0`, `gekuerzt` **false** |
| `/report?limit=10` und `?limit=5` (echte Kürzung) | `gezeigt` **20**, `in_seite 10 / 5`, `nicht_geliefert` **7**, `gekuerzt` **true** |
| Listenprüfungen | `27 + 0 = 27` ✓ · `0 = 0` ✓ (bei `limit=10`: `20 + 7 = 27` ✓ · `1 = 1` ✓) |
| Felder / Schema | **59 / 74** (vorher 56 / 71 — drei Felder je Antwort, `schema_stimmig true`) |
| Unverändert | fünf Gleichungen, `abgleich 5`, `snapshot 89209a38…` **gleich**, `mit_regel 114`, `ohne_regel 0`, Urteile 5 / 22 / 87, ETag-Matrix (304 nur für dieselbe Darstellung) |

Unabhängig gegengeprüft: die 27 Widersprüche aus Rawdaten (`behauptet` und kein Abschlussstatus) sind **exakt** die Vereinigung aus Liste und Seitenzeilen von `/report`, `/report?nur=widerspruch` und `/behauptung`; bei `?limit=10` sind 20 davon ausgeliefert und die fehlenden 7 sind genau die 7, die die Antwort als `nicht_geliefert` nennt. Die Snapshot-Id blieb gleich, weil die Änderung keine Zeile und kein Urteil anfasst — nur die Zählung.

### Recherche (neu seit Revision 64)

| Eintrag | Datum | Kern |
|---|---|---|
| [BetaNYC/New-York-City-Budget #49 — Truncated search results report a page total as if it were the full total](https://github.com/BetaNYC/New-York-City-Budget/issues/49) | 12.08.2026 („opened on Aug 12, 2026" im Text) | „A truncated response therefore reports a figure that reads like the total for the query, with nothing indicating the result set was cut"; und die Selbstkorrektur: ein falscher Nenner „would replace one false impression of completeness with another" — genau die Bewegung von „20 von 27" zu „27 von 27, 0 fehlen" |
| [bytedance/deer-flow #7829 — mark stalled pagination results as incomplete](https://github.com/bytedance/deer-flow/issues/7829) | 02.11.2026 („opened on Nov 2, 2026") | `truncated: false`, obwohl `has_more: true` — „Agents can therefore treat partial data as the complete dataset"; das Flag muss die Antwort beschreiben, nicht den Container |
| [hirose-paper-mfg.co.jp — total だけでは LIMIT の上限で切れたことに気づけない理由](https://www.hirose-paper-mfg.co.jp/blog/pagination-total-count-limit-plus-one/) | 01.10.2026 („公開日: 2026.10.01") | „上限で切れたときと本当に全部届いたときが、同じレスポンスになる" — gekürzt und vollständig sind byte-gleich, wenn die Zahl die falsche Quelle zählt (dort `total = items.length`) |
| [dev.to (ellieui) — Your API Returned 200 OK, But Your Dataset Is Still Incomplete](https://dev.to/ellieui/your-api-returned-200-ok-but-your-dataset-is-still-incomplete-5h2a) | 03.11.2026 („Posted on Nov 3") | „The check that catches it has to be independent of the thing being checked. Fetched count matching stored count passes cleanly when both numbers come from the same loop" — der Maßstab für die Nachrechnung aus `isaac.db`/`audit.jsonl` |

Bewusst ausgelassen: [dev.to (minia2a) — A count that counts the slice is not a count](https://dev.to/minia2a/a-count-that-counts-the-slice-is-not-a-count-hd1) 27.11.2026 — inhaltlich die nächste Fundstelle, aber **bereits in Revision 64 zitiert** (Dublette). Ferner nicht übernommen: ninjio-Doku (kein Datum im Text), zerodramasecurity (Datum nur im Metadatum), pedroquadro (kein Zyklusbezug zur Zählung der Antwort).

### Verworfen (mit Grund) — die übrigen offenen Kandidaten

Offset in `audit.jsonl`: Kernel-Schreibpfad (`audit.py`), nur mit Handeingriff belegbar. Cursor-/Berichtssignatur: braucht einen Schlüssel. Ein `unknown`-Status ohne live belegbaren Lauf (Bestand führt 0 `unknown`-Läufe). Die vier alten `running`-Läufe und der `data/`-Bestand: kernel-blockiert. `belegt 0`/R1: im echten Bestand nicht erreichbar (implicit-deny). Nutzerentscheidungen (Provider, R/W/X, zweiter Zeitanker, Backup-Medium, Keyset, EU-AI-Act-Fenster): bleiben offen.

### Grenzen

Block A **515 OK** (414 s; 514 + 1 neuer Test), Block B **114 OK** (73,5 s), `sanity_check.py` OK, `node --check` OK (176 169 Zeichen, 1 Script-Block). Nach dem Neuaufsetzen des Workspace fehlte die `.venv` und wurde aus `requirements.txt` neu gebaut; der Datenbestand war vollständig da (`isaac.db` Stand 04.12. 16:49). `data/`: geschrieben hat nur der Kernel — 20:08 `audit.jsonl` und `background_state.json` (Neustart/Tick), 20:09 `isaac.db-wal`/`-shm`; keine neue Ausschüttung, der Bestand blieb bei 114 / 1184. **Nicht geprüft:** Browser-Optik („Sign-in required"), kein Chat-Lauf.

**Commit dieses Zyklus:** `f6b19c2` — „Count the contradictions this answer delivers, not the list cap"
