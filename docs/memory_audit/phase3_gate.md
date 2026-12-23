# Phase 3 Gate-Bericht — Kontrolliertes Learning-Experiment

Datum: 2026-12-23
Branch: `feature/research-radar-memory-admission-stale-policy-20261223`
Basis: `main` = `28dfc49` (unverändert)
PR: #88 (open, **Draft**, kein Merge)

## 1. Gate-Bedingung (Master-Prompt §13)

Phase 3 darf nur beginnen, wenn Phase 1 und Phase 2 bestanden und dokumentiert
sind und kein offenes P0- oder P1-Sicherheitsproblem das Experiment sperrt.

## 2. Nachweis Phase 1 — Memory Admission (IST/NACHGEWIESEN)

| Punkt | Beleg |
|---|---|
| Abschluss-Commit | `b15e4cb` (enthält `00f0ec8`, `c838c36` und gemergte Policy-Retrieval-Fixes) |
| Regressionstests | `tests_memory_provenance_and_fallback`: 37 Tests grün vor Phase 2 |
| CI | Python package `51217625304` / `51217619399` success; Isaac 2.0 Validation `51217625302` success; MCP CI `51217625477` success; Windows Installer `51217625320` success |
| Abnahme | Phase 1 durch Hans abgenommen |

Kern garantien: Neue epistemische Einträge starten `TENTATIVE`; Admission
verlangt registrierten Semantik-Verifier mit Hash-Bindung an Claim/Quote/Quelle,
fail-closed bei unbekanntem/ablehnendem/abstürzendem Verifier; Widerspruch
revoked; nicht-admittierte/revoked Einträge werden in allen Retrieval-Pfaden
ausgeschlossen; Trust-Verträge dokumentiert (`docs/MEMORY_TRUST_CONTRACTS.md`).

## 3. Nachweis Phase 2 — Stale-Procedure-Reuse und Policy-Freshness (IST/NACHGEWIESEN)

| Punkt | Beleg |
|---|---|
| Abschluss-Commit | `9c9b6e3` |
| Regressionstests | `tests_memory_provenance_and_fallback`: 49 Tests grün; zusätzlich 337 + 64 Tests in den übrigen Kernmodulen, Eval-Harness 234/234 |
| CI | Python package `51222196679` / `51222187763` success (Matrix 3.9/3.10/3.11); Isaac 2.0 Validation `51222196697` / `51222187782` success; MCP CI `51222196700` / `51222187955` success; Windows Installer `51222196625` success |
| Abnahme | Phase 2 durch Hans abgenommen |

Kern garantien: `policy_fingerprint()` fail-closed (leer bei fehlender/ungültiger
Registry); `search_procedures()` verlangt für alle policy-gebundenen Prozeduren
(inkl. Owner-Tool-Prozeduren und Prozeduren ohne Tool-Namen) einen gültigen
aktuellen Fingerprint gleich dem gespeicherten; nur explizit markierte harmlose
Präferenzen passieren ohne Fingerprint und erzeugen keine Tool-Hinweise; gemischte
oder unvollständige Traces bleiben `mixed`/`unbound`; Lifecycle-Diagnostik bildet
gefunden/bewertet/ausgewählt/blockiert/Hinweis/Autorisierung/Ausführung ab.

## 4. Sicherheitsstatus vor Phase 3

- **P0 (offen):** keine bekannt.
- **P1 (offen):** keine bekannt.
- **Risiken (dokumentiert, nicht P0/P1):**
  - RISIKO R1: `trusted_source` bei Admission ist eine Aufrufer-Erklärung; Schutz hängt am Verifier-Registry.
  - RISIKO R2: Kein produktiver Semantik-Verifier registriert; Admission ist fail-closed.
  - RISIKO R3: Harmlose-Präferenz-Klassifikation nutzt explizite Markierung + Wort-Screen (fail-closed).
  - RISIKO R4: `Executor._rwx_registry()` erzeugt bei fehlender Registry eine leere Registry; `policy_fingerprint(None)` und fehlende Executor-Auflösung sind fail-closed.

## 5. Experiment-Eignung und Einschränkungen

- Das Experiment nutzt ausschließlich synthetische Fixtures in temporären
  Datenverzeichnissen (`ISAAC_DATA_DIR` pro Gruppe und Lauf). Keine produktiven
  Nutzerdaten, keine Secrets in Logs oder Rohdaten.
- Provider-Prüfung in der Umgebung: `OPENROUTER_API_KEY`, `GROQ_API_KEY`,
  `GOOGLE_API_KEY`, `GEMINI_API_KEY`, `OLLAMA_HOST`, `ACTIVE_PROVIDER` sind nicht
  gesetzt; keine `.env` vorhanden. Das Experiment läuft daher mit einem
  deterministischen Test-Doppel. Damit ist die Modellabhängigkeit (echte
  LLM-Entscheidung) **nicht** abgedeckt; belegt werden die deterministischen
  Governance-, Memory- und Tool-Pfade.
- Governance wird im Experiment mit `ISAAC_RWX_ENFORCE=1` durchgesetzt; die
  Policy-Fingerprints werden aus echten `PersistentRWXRegistry`-Dateien berechnet.

## 6. Gate-Entscheidung

**PASS — Phase 3 darf beginnen.** Phase 1 und Phase 2 sind bestanden und belegt;
kein offenes P0/P1-Sicherheitsproblem sperrt das Experiment.
