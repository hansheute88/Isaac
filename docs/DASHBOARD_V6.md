# Isaac Dashboard v6 — Cognitive Cockpit

**Owner-Override:** Explizites Redesign trotz AGENTS „kein UI-Expand“.

> **Stand 2026-11-30 (Zyklus 1):** Das UI wurde auf echte Telemetrie umgestellt
> (Pipeline-Spine, Trace-Waterfall, Topologie, Command Palette, Frische-Indikator).
> Details, Befunde und offene Punkte: [`DASHBOARD_EVOLUTION_LOG.md`](DASHBOARD_EVOLUTION_LOG.md).
> Die Theme-Tabelle unten war bereits vor diesem Zyklus veraltet und ist korrigiert.

## USP

- **NOW Stream** — Kernel-Pipeline live (classify → … → memory)
- **Rot / Blau / Grün** — Control / Memory / Execution
- **Focus | Cockpit** — Chat-first vs. volle Monitore
- **Causal Timeline** — DecisionTrace pro Task
- **Capability Map** — Tools nach Kategorie
- **Ops** — Remote smoke / anti-sleep Status

## Scroll

Shell `100dvh`, Stage + Chat + Nav: `min-height:0` + `overflow-y:auto`.

## Backend

- `monitor_now.py` — `build_now_snapshot()` fail-open
- `_build_state()` additiv: `now`, `goals`, `missions`, `remote_smoke`

## Dateien

| Pfad | Rolle |
|------|--------|
| `dashboard.html` | Single-file UI (FileResponse) |
| `dashboard.v5.backup.html` | Pre-v6 Backup (lokal, nicht deployed Pflicht) |
| `monitor_now.py` | NOW assembler |

## Nutzung

Lokal: Dashboard-Port (default 8766) oder unified Free `/`.  
Toggle Focus/Cockpit speichert in `localStorage`.

### Farbschemas (Header)

| Auswahl | Theme | Charakter |
|--------|--------|-----------|
| Studio Dark | `studio-dark` (Default) | Cyan/Ops, Hairline-Raster |
| Tactile Amber | `tactile-amber` | Kupfer/warm dark |
| Cyber Emerald | `cyber-emerald` | Grün, ruhiger Kontrast |

Gespeichert: `localStorage isaac.theme` (Schlüssel `isaac.dash.theme` ist historisch).

### Tastatur

| Taste | Wirkung |
|-------|---------|
| `Strg`/`Cmd` + `K` | Command Palette (10 Ansichten, 9 Aktionen) |
| `Esc` | Palette schließen |
| `Enter` / `Space` | Task-Karte auf-/zuklappen |
| `Enter` in Chat | senden (`Shift+Enter` = Umbruch) |

### Hintergrund-Automation (Ops-Panel)

Zeigt BackgroundLoop-Zyklen, Goal-/Mission-/Smoke-Ticks und Flag-Hinweise:

```bash
ISAAC_REMOTE_SMOKE=1      # Free keep-alive vom immer-an Host
ISAAC_AUTO_PIPELINE=1     # Ops→Cognee periodisch
ISAAC_GOAL_AUTONOMY=1     # default an — braucht Ziele im Chat
```
