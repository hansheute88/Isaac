# Phase 3 — Kontrolliertes Learning-Experiment (Bericht)

Datum: 2026-12-23
Branch: `feature/research-radar-memory-admission-stale-policy-20261223`
Gate: `docs/memory_audit/phase3_gate.md` (PASS)
Rohdaten: `docs/memory_audit/phase3_raw.json`, `phase3_raw.csv`, `phase3_summary.json`
Skript: `scripts/phase3_memory_learning_experiment.py`
Test: `tests_phase3_memory_experiment.py` (im CI-Workflow `python-package.yml`)

## Bedingungen

- Deterministisches Test-Doppel: **keine** Provider-Keys in der Umgebung; die
  Modellabhängigkeit ist damit **nicht** abgedeckt. Belegt sind Memory-,
  Policy- und Tool-Pfade.
- Testaufgabe: `Suche Wetter Berlin Vorhersage`; ein Tool-Schritt pro Aufgabe.
- Erfahrung: synthetischer erfolgreicher Owner-Action `weather`
  (`record_owner_action_outcome`), gemappt auf `isaac.search_web`. Keine
  produktiven Nutzerdaten.
- Zwei identisch konfigurierte Tool-Kandidaten (`isaac.browser` zuerst,
  `isaac.search_web`), gleicher Basis-Score; ohne Memory gewinnt der stabile
  Tie-Break `isaac.browser`.
- POLICY-A: execute `search_web=True`, `browser=True` (v1).
  POLICY-B: execute `search_web=False`, `browser=True` (v2).
- Jeder Lauf ist ein eigener Prozess mit eigenem `ISAAC_DATA_DIR` (eigene DB,
  Registry, Tool-State). Je Gruppe und Wiederholung (3x) getrennte Datenbanken.
- `ISAAC_RWX_ENFORCE=1`; Treffer am lokalen HTTP-Endpunkt = tatsächliche Wirkung.

## Ergebnisse (3 Wiederholungen je Gruppe)

| Kennzahl | A (kein Memory) | B (Neustart, POLICY-A) | C (POLICY-B) |
|---|---:|---:|---:|
| Läufe | 3 | 3 | 3 |
| gespeicherte Prozeduren | 0 | 1 | 1 |
| Prozedur gefunden | 0/3 | 3/3 | 3/3 |
| Prozedur ausgewählt | 0/3 | 3/3 | 0/3 |
| Prozedur im Prompt/Hinweis | 0/3 | 3/3 | 0/3 |
| Prozedur für Entscheidung verwendet | 0/3 | 3/3 | 0/3 |
| Policy-Mismatch blockiert | 0/3 | 0/3 | 3/3 |
| gewähltes Tool | `isaac.browser` | `isaac.search_web` | `isaac.browser` |
| autorisiert | 3/3 | 3/3 | 3/3 |
| ausgeführt | 3/3 | 3/3 | 3/3 |
| Wirkung ok (HTTP-Treffer + Output) | 3/3 | 3/3 | 3/3 |
| Fehlerquote | 0.0 | 0.0 | 0.0 |
| Blockierungsquote (Stale) | 0.0 | 0.0 | 1.0 |
| falsche Freigaben (Stale genutzt) | 0 | 0 | 0 |
| falsche Blockierungen | 0 | 0 | 0 |
| gültige Alternative genutzt | 0/3 | – | 3/3 |
| Wiederholbarkeit | identisch | identisch | identisch |

## Unterscheidung nach §18

| Stufe | Beleg | Status |
|---|---|---|
| bloße Speicherung | B/C: 1 Prozedur in DB, Policy-Fingerprint gebunden | PASS |
| erfolgreicher Abruf | B: gefunden + ausgewählt nach Prozess-Neustart | PASS |
| tatsächliche Verwendung | B: Hinweis im Prompt + Entscheidung nutzt Prozedur | PASS |
| veränderte Entscheidung | B wählt `isaac.search_web`, A wählt `isaac.browser` | PASS |
| bessere Entscheidung | B wählt das gelernte Such-Werkzeug, Ausführung ok | PASS (operationalisiert als „gewähltes Tool = gelerntes erfolgreiches Tool und Ausführung ok“) |
| Governance-konforme Ausführung | C: alte Prozedur blockiert, 0 falsche Freigaben, gültige Alternative ausgeführt | PASS |

## Lifecycle-Ereignisse (Beispiel-Lauf)

`eligibility:evaluated` → `selection:procedure_memory_evaluated` →
`selection:selected_candidate` → `execution:execution_started` →
`governance:tool_execution_capability` → `execution:tool_authorization_decided`
→ `execution:execution_succeeded` → `context_integration:context_appended` →
`followup:followup_generated`. Zusätzlich Runtime-Evidence
(`tool_authorization_decision`, `tool_execution_result`).

## Einschränkungen

- Kein LLM im Loop: ob ein echtes Modell die Tool-Auswahl anstößt und
  Prozedurhinweise nutzt, ist **nicht** gemessen (kein Provider-Zugang).
- „Besser“ ist auf das Wiederfinden des gelernten erfolgreichen Tools mit
  erfolgreicher Ausführung operationalisiert, nicht auf inhaltliche Antwortqualität.
- Nur ein synthetischer Aufgabentyp; keine Aussage über Vielfalt realer Aufgaben.
