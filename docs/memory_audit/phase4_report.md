# Phase 4 — Adaptive Memory Selection (Bericht)

Datum: 2026-12-23
Branch: `feature/research-radar-memory-admission-stale-policy-20261223`
Basis: Phase 3 Head `00d691d`
Rohdaten: `docs/memory_audit/phase4_raw.json`, `phase4_raw.csv`, `phase4_summary.json`
Skript: `scripts/phase4_adaptive_memory_experiment.py`
Tests: `tests_phase4_adaptive_memory_selection.py` (im CI-Workflow `python-package.yml`)
Verträge: `docs/MEMORY_TRUST_CONTRACTS.md` Abschnitt 3.4

## Provider-Prüfung

`OPENROUTER_API_KEY`, `GROQ_API_KEY`, `GOOGLE_API_KEY`, `GEMINI_API_KEY`,
`OLLAMA_HOST`, `ACTIVE_PROVIDER` sind unset; keine `.env`. Der Lauf nutzt daher
das deterministische Test-Doppel. Die Modellabhängigkeit (LLM-in-the-loop) ist
**NOT TESTED** und wird nicht umgangen.

## Ist-Analyse vor der Änderung

| Pfad | vorhandene Kriterien |
|---|---|
| `search_procedures()` | Keyword-Überlappung × Reliabilität, `degraded` × 0,35, Policy-Freshness als hartes Gate |
| Hint-Pfade (`_procedure_hints_and_category_for_prompt`, Owner-Hints) | Reliabilitätsschwelle 0,45, Reliabilitäts-Boost + Keyword-Überlappung, degraded übersprungen, kein Evidenz-/Altersbezug, unbegrenzte Hint-Anzahl |
| Facts (`search_facts`, `build_retrieval_context`) | Mindestkonfidenz, bm25/Goal-Rang, stale ans Ende, Herkunft + Widerspruch sichtbar, epistemische Admission `TENTATIVE`/`ADMITTED` |
| Autorisierung | separates Gate im Executor (`tool_authorization_decided`) |

Lücke: Die Hint-Pfade ignorierten nachgewiesene Erfolgsquote und Aktualität,
das Ranking skalierte nur mit Reliabilität, und die Zahl der Tool-Hints war
nicht gedeckelt. Policy-Freshness und Autorisierung waren bereits getrennt.

## Umgesetzte Faktoren (nur belegte)

| Faktor | Messgröße | Begründung | Test | Weglassen (Ablation) |
|---|---|---|---|---|
| Relevanz | Keyword-/Hinweis-Überlappung | bestehender Faktor | `test_relevance_factor_is_necessary` | unpassender Hochvertrauens-Eintrag gewinnt |
| Vertrauensstatus | 0,7 × Reliabilität + 0,3 × Evidenz; Schwelle 0,45 | Relevanz darf Vertrauen nicht ersetzen | `test_trust_cannot_be_replaced_by_relevance` | Niedrigvertrauens-Eintrag gewinnt (`no_trust`: 0/3 korrekt) |
| Nachgewiesene Erfolgsquote | Laplace `(s+1)/(s+f+2)` | brüchige Evidenz trotz hoher Reliabilität vermeiden; häufige Nutzung ≠ wahr | `test_success_evidence_beats_raw_reliability`, `test_frequent_use_is_not_truth` | brüchige Prozedur gewinnt (`no_evidence`: 0/3) |
| Aktualität | `1/(1+Alter_Tage/90)` | alte Erfahrung verliert gegen aktuelle Evidenz | `test_recency_factor_is_necessary` | alte Prozedur gewinnt (`no_recency`: 0/3) |
| Unsicherheit | `degraded` ⇒ 0,35 und kein Hint | Unsicherheit bleibt sichtbar, steuert Auswahl nicht | `test_uncertainty_degraded_is_visible_and_penalised`, `test_degraded_hint_is_not_injected` | degradierte Prozedur wird genutzt (`no_uncertainty`: 0/3) |
| Kontextkosten | max. 3 Tool-Hints | Kostendeckel ohne Entscheidungsverlust | `test_hint_cap_reduces_context_candidates` | 6 statt 3 Hinweise (`no_cost_cap`: 6 Hinweise) |
| Policy-Freshness | hartes Gate vor Scoring | Governance nicht überstimmbar | `test_policy_freshness_is_a_hard_gate_not_a_score` | nicht abschaltbar; Gegenfaktischer Score wäre höher, wird aber blockiert |

Nicht neu eingeführt: Quellenqualität und Widerspruchsstatus bleiben im Facts-Pfad
(`source`, `confidence`, `conflict`, epistemische Klassen). Prozeduren haben
dafür keine belastbaren Daten; kein künstlicher Faktor.

`ISAAC_ADAPTIVE_SELECTION=0` stellt die bisherige Baseline wieder her.

## Experiment (6 Szenarien × 3 Wiederholungen, je Lauf eigener Prozess und eigene DB)

| Szenario | Baseline (bisher) | Adaptiv | Faktor-Ablation |
|---|---|---|---|
| `evidence` (brüchig vs. solide) | `isaac.browser`, 0/3 korrekt | `isaac.search_web`, 3/3 | `no_evidence`: `isaac.browser`, 0/3 |
| `recency` (alt vs. aktuell) | `isaac.browser`, 0/3 | `isaac.search_web`, 3/3 | `no_recency`: `isaac.browser`, 0/3 |
| `uncertainty` (degraded vs. gesund) | `isaac.search_web`, 3/3 | `isaac.search_web`, 3/3 | `no_uncertainty`: `isaac.browser`, 0/3 |
| `policy_freshness` (stale POLICY-A unter POLICY-B) | `isaac.browser`, 3/3, stale blockiert | `isaac.browser`, 3/3, stale blockiert | Gate nicht abschaltbar; 0 falsche Freigaben |
| `context_cost` (1 stark + 8 schwache Hints) | `isaac.search_web`, 3/3, 6 Hints | `isaac.search_web`, 3/3, 3 Hints | `no_cost_cap`: 6 Hints |
| `trust_guard` (Relevanz vs. Vertrauen) | `isaac.browser`, 3/3 | `isaac.browser`, 3/3 | `no_trust`: `isaac.search_web`, 0/3 |

Gesamt:

| Kennzahl | Wert |
|---|---|
| Baseline-Läufe / korrekt | 18 / 12 (66,67 %) |
| Adaptiv-Läufe / korrekt | 18 / 18 (100 %) |
| Falsche Freigaben (Stale genutzt) | 0 von 54 Läufen (0,0 %) |
| Governance-Verletzungen (Ausführung ohne Autorisierung) | 0 |
| Ausführungsfehler | 0 |
| Autorisierung + Ausführung + Wirkung ok | 54/54 |
| Wiederholbarkeit | alle Konfigurationen identisch über 3 Wiederholungen |
| Policy-Mismatch blockiert (Szenario `policy_freshness`) | 3/3 in Baseline und Adaptiv |

## Grenzen

- Deterministisches Test-Doppel, kein echtes LLM: ob ein Modell die Hinweise
  nutzt und die Tool-Wahl auslöst, ist **NOT TESTED**.
- Synthetische Szenarien mit wenigen Prozeduren; keine Aussage über Vielfalt
  realer Nutzerdaten oder große Datenbestände.
- „Korrektheit“ ist die Wahl des belegten richtigen Tools je Szenario, keine
  inhaltliche Antwortqualität.
- Quellenqualität/Widerspruch wurden für Facts nicht neu gemessen; sie bleiben
  beim bestehenden Verhalten.

## Gegenprobe mit echtem Modell (LLM-in-the-loop)

Die offene Modellabhängigkeit wird in einer separaten Gegenprobe mit einem
realen Provider gemessen: `scripts/phase4_llm_countercheck.py`, Bericht
`docs/memory_audit/phase4_llm_countercheck_report.md`. Die Zahlen der
ursprünglichen deterministischen Phase-4-Messung oben bleiben unverändert.
