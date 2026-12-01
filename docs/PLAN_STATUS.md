# Isaac — Plan-Status (Single Source of Truth)

Stand: nach der Integration von `isaac-2.0/masterplan` in `main`
(Branch `isaac-2.0/integration` → PR → `main`).

Diese Matrix ersetzt keine der Plandokumente, sondern sagt für jeden Planpunkt, **wo der
Code liegt und womit er belegt ist**. Grundsatz (AGENTS.md): kein „done" ohne Datei/Test/Artefakt.

Legende: ✅ umgesetzt & getestet · ⏸ bewusst zurückgestellt · ⏳ Owner-Aufgabe (Konto/Hardware)
· 🚫 per AGENTS.md ausgeschlossen.

## 1. Isaac 2.0 Masterplan (Tracks A–H)

| Track | Status | Evidenz |
|---|---|---|
| A — Architecture Contract | ✅ | `docs/ISAAC_2.0_MASTERPLAN.md`, `docs/ISAAC_2.0_A0_BASELINE.md`, `docs/ISAAC_2.0_B2_CAPABILITY_CONTRACT.md`, `docs/ISAAC_2.0_B3_CAUSAL_EVENT_SCHEMA.md` |
| B — R/W/X Capability | ✅ Contract · 🔶 Live-Pfad beratend · Enforcement opt-in | `isaac_capabilities.py`; Enforcement am Tool-Boundary in `tool_runtime.py`; beratende Evidenz im Live-Pfad (`executor._check_tool_execution_capability`, opt-out `ISAAC_RWX_ADVISORY=0`); Durchsetzung nicht deklarierter Tools opt-in `ISAAC_RWX_ENFORCE=1`; Regression `tests_phase_a_stabilization.TestRwxCapabilityContract`; `tests_isaac20_capabilities.py`, `tests_isaac20_e2e.py` |
| C — Causal Memory | ✅ | `isaac_causal.py`, `isaac_causal_query.py`; lineage via `audit.py`/`decision_trace.py`; `tests_isaac20_causal.py`, `tests_isaac20_causal_query.py`, `tests_isaac20_runtime_lineage.py` |
| D — Cybernetic Guardrail | ✅ | `isaac_guardrails.py`, `watchdog.py`, `relay.py`; Quarantäne/Recovery-Lifecycle, Quarantäne persistent (`data/guardrail_quarantine.json`); Runtime-Recovery `TaskWatchdog._maybe_recover_quarantined_providers` (opt-in `ISAAC_GUARDRAIL_AUTO_RECOVERY=1`, Probe über `key_health`); `tests_isaac20_guardrails.py` |
| E — Metrics & Benchmarks | ✅ | `benchmarks/isaac20_fault_injection.py` (E1), `benchmarks/isaac20_metrics.py` (E2), `benchmarks/isaac20_ablation.py` (E3); `tests_isaac20_e1/e2/e3.py`; CI-Job `isaac20` |
| F — Governance Evidence | ✅ | `benchmarks/isaac20_governance.py` (F1), `benchmarks/isaac20_governance_f2.py` (F2); `tests_isaac20_f1.py`, `tests_isaac20_f2.py` |
| G — SDK / CLI | ✅ SDK / ⏸ CLI | `isaac_sdk.py`, `tests_isaac20_sdk.py`; CLI (§14) bewusst zurückgestellt — nur dokumentiert |
| H — Investor Demo | ✅ | `benchmarks/isaac20_investor_demo.py`, `tests_isaac20_investor_demo.py` |
| §15 Dashboard-Views | ⏸ | Zurückgestellt (AGENTS.md: keine Dashboard-/UI-Expansion ohne Owner-Ticket) |

## 2. Isaac 30-Day Autonomy Contract

| Baustein | Status | Evidenz |
|---|---|---|
| Decision-Cycle-Evidenz | ✅ | `isaac_autonomy_cycle.py`, `isaac_autonomy_reconstruction.py`, `isaac_autonomy_verification.py`; `tests_isaac_autonomy_*.py` |
| Learning-Causality | ✅ | `isaac_learning_causality.py`; `tests_isaac_learning_causality.py` |
| Bounded Interests | ✅ | `isaac_interest_derivation.py`; `tests_isaac_interest_derivation.py` |
| Runtime-Audit-Hooks | ✅ | `isaac_runtime_audit.py`, `isaac_governance_gate.py`; `tests_isaac_runtime_audit.py`, `tests_isaac_governance_gate.py` |
| Evidence-Ledger | ✅ | `isaac_30day_evidence.py`, `scripts/verify_isaac_30day_evidence.py`; `tests_isaac_30day_evidence.py` |
| Supervisor/Launcher | ✅ | `scripts/start_isaac_30day_proof.ps1` (Runbook: `docs/ISAAC_30DAY_PROOF_RUNBOOK.md`) |
| Offizieller 30-Tage-Lauf | ⏳ | 30 Tage Windows-11-Hardware, Gated 24h/48h/72h; nicht Teil dieses Plans |

## 3. Master Roadmap v5

| Punkt | Status | Evidenz |
|---|---|---|
| C1 Observable DecisionTrace | ✅ | `decision_trace.py` (portable export, EXECUTION-Metadaten) |
| C2 MCP-Härtung | ✅ | `mcp_server.py`, `mcp_registry.py`, `evals/mcp_eval.py`, `docs/MCP_CAPABILITY.md` |
| C3 Checkpoint/Resume | ✅ | `task_checkpoint.py`, `evals/replay_eval.py` |
| C4 Self-Model/Learning bounded | ✅ | `self_model_hooks.py`, `learning_policy.py`, `evals/identity_eval.py`, `evals/learning_eval.py` |
| C5 CI grün | ⏳ | GitHub-Billing/CI-Runs liegen beim Owner |
| G1 Goal-Autonomie Live-Ops | ✅ | Env-Tabelle in `docs/OWNER_COMMANDS.md` (Goal-Autonomie) |
| G2 Owner-Autonomie-Status | ✅ | `owner_autonomy.autonomy_status()`, `isaac status`, `tests_phase_a_stabilization` |
| M1 Memory-Adapter fail-soft | ✅ | `external_memory/*`, `vector_memory.py`, `tests_external_memory.py` |
| M2 Decay-Metriken | ⏸ | optional laut Roadmap; kein Code, `forgetting_decay.py` bleibt unverändert |
| R Research Brain (SNN/WBE) | 🚫 | geparkt, nur mit Owner-Freigabe |

## 4. Ops-Roadmap 2026-07-26

| Item | Status | Evidenz |
|---|---|---|
| T0.2 ISAAC-9 Ollama-Dämpfung | ✅ | `isaac_sentry._before_send`, `relay.py`; `tests_sentry_ai_monitoring.py` |
| T0.1 / T0.3 Sentry-Items | ⏳ | braucht Sentry-Zugang (Owner) |
| T1 Follow-up-Continuity | ✅ | `isaac_core._is_short_followup`, `_strip_mission_noise_from_context`, Strategy-Note; `test_followup_und_continuity_no_credential_fishing` |
| T2 Browser-E2E | 🔶 | `tests_browser_live_playwright.py` lokal; keine Credentials in CI |
| T3.a Remote-Smoke-Runs | ⏳ | read-only manuell |
| T3.b `ISAAC_WS_URL` | ✅ | `remote_smoke.configured_ws_url()`, `tests_isaac_remote.py`; `docs/ISAAC_REMOTE.md`, `docs/OWNER_COMMANDS.md` |
| T4 Dashboard | 🚫 | nur blockierende Bugs / Owner-Ticket |
| T5 glinka / T6 Secrets | ⏳ | Owner |

## 5. Prove the Kernel (5 Säulen)

| Säule | Status | Evidenz |
|---|---|---|
| 1 E2E-Benchmark (100 Tasks) | ✅ | `evals/kernel_benchmark.py` (Harness bindet `BenchmarkRelay` explizit an Kernel und Executor; `ok` schlägt bei Pipeline-Fehlermarkern oder unbenutztem Stub fehl), `evals/tasks_100_e2e.json`, `evals/eval_runner.py` |
| 2 TaskGraph-Modell | ✅ | `executor.Task` (dependencies/goal/evidence/decision_trace), `evals/replay_eval.py` |
| 3 Learning-Commit-Pipeline | ✅ | `learning_engine.py`, `learning_policy.py`, `evals/learning_eval.py` |
| 4 Epistemisches Memory | ✅ | `memory.py` (`EpistemicClass`, `add_epistemic_memory`), `tests_prove_the_kernel.py` |
| 5 Autonomie-/Governance-Metriken | ✅ | `evals/kernel_metrics.py`, `tests_prove_the_kernel.py` |

## 6. Nicht Teil dieses Plans

- Masterplan §14 (CLI) und §15 (Dashboard-Views) — nur dokumentiert.
- Offizieller 30-Tage-Proof-Lauf, Sentry-Item-Auflösung, CI-Billing-Entsperrung (Owner).
- `web/`-Monorepo (next-forge) — unberührt.

## 7. Offene Punkte (bewusst nicht in diesem Schritt)

- **Der 100-Task-Benchmark belegt die Pipeline, nicht die Provider-Anbindung.** Er läuft gegen
  den deterministischen Stub `BenchmarkRelay` (`evals/kernel_benchmark.py`) und damit ohne echte
  LLM-Antwort. Belegt sind Routing, Retrieval-Aufruf, Strategy und Governance-Pfad aus dem
  Kernel-Lauf (`handle_message()`). TaskGraph, DecisionTrace-Redaktion und Learning-Commit
  werden dagegen als **Komponenten-Prüfungen** auf separat konstruierten Objekten geprüft; sie
  belegen nicht, dass der Kernel-Pfad dieselben Artefakte erzeugt. Nicht belegt sind
  Antwortqualität und Live-Provider-Fallback. Ein Lauf gegen echte Provider ist offen
  (Owner: API-Keys).
- **Frühere `ok=True`-Meldung war maskiert:** `ok` prüfte nur „Antwort nicht leer". Ein Text wie
  `[RELAY] Alle Provider fehlgeschlagen` galt damit als Erfolg. Seit PR #59 wertet der Benchmark
  die Fehlermarker in `PIPELINE_ERROR_MARKERS` als Fehlschlag und meldet Harness-Fehler separat.

- **Quarantäne-Persistenz:** Aktive Safety-Quarantänen liegen in `data/guardrail_quarantine.json`
  und werden beim Start von `ProviderBlacklist._load_quarantine_state()` wiederhergestellt
  (Audit: `provider_quarantine_restored`); freigegeben wird weiterhin nur über
  `verify_quarantine()`. Der prozesslokale `time.monotonic()`-Zeitstempel wird beim Laden neu
  gesetzt, damit der Recovery-Cooldown nach dem Neustart erneut greift statt dauerhaft zu sperren.
  Nicht persistiert sind Blacklist-Zähler (Fehlerquote/Latenz); ein defekter oder nicht schreibbarer
  State-File lässt die Quarantäne im Prozess bestehen und wird als Warnung geloggt.
- **Automatische Recovery ist opt-in** (`ISAAC_GUARDRAIL_AUTO_RECOVERY=1`), weil sie eine
  bestehende Safety-Quarantäne lockern würde. Die Probe prüft die **aktive** Provider-
  Konfiguration (`base_url` + `api_key` aus `config.get_config().providers` über
  `key_health.probe_url`), nicht die Modell-Qualität. Ist die Konfiguration nicht eindeutig
  auflösbar, bleibt die Quarantäne bestehen. Quarantäne-Feldänderungen und Persistenz laufen
  unter einem Lock. Jede Quarantäne besitzt eine persistierte Generation; die Recovery
  merkt sie sich vor der Probe. Die Freigabe vergleicht unter demselben Lock diese
  Generation. Eine während der Probe erneuerte Quarantäne bleibt bestehen, auch wenn
  beide Fehler dieselbe oder keine Event-ID haben; das Recovery-Ergebnis ist dann
  `FAILED` mit `quarantine_changed_during_verification`.
- **Recovery-Verifikation verlangt einen booleschen Wert:** Nur `True` erlaubt die
  Freigabe. Strings wie `"false"`, Zahlen und ungeprüfte Ergebnisobjekte führen zu
  `FAILED` mit `invalid_verification_result`; Audit und Quarantäne verwenden dieselbe
  Entscheidung. Dies prüft das Ergebnisformat, nicht die Qualität oder Vollständigkeit
  der zugrunde liegenden Probe.
- **R/W/X-Policies sind persistiert (A1).** Explizite Grants liegen in `data/rwx_policies.json`
  und werden beim Executor-Start geladen (Audit: `rwx_policies_loaded`). Nur JSON-`true` zählt
  als Erteilung; fehlende oder defekte Dateien bedeuten implicit deny und weiten nichts aus.
- **Ein `evals.eval_runner`-Lauf schreibt in das echte `data/`** (Memory, Learning, Self-Model,
  Audit). In derselben Arbeitskopie kann die Kern-Testsuite danach abweichend laufen; beobachtet:
  `tests_phase_a_stabilization.TestRwxCapabilityContract` fand nach 100 Benchmark-Tasks
  `strategy.allow_tools=False` für `Suche: Wetter Berlin` und damit kein
  `capability_declaration_skipped`. CI ist nicht betroffen (Unittests laufen **vor** dem Eval).
  Für lokale Läufe gibt es jetzt `ISAAC_DATA_DIR` (z. B.
  `ISAAC_DATA_DIR=$(mktemp -d) python -m evals.eval_runner`), das `config.DATA_DIR` auf ein
  temporäres Verzeichnis umleitet.
- **R/W/X-Durchsetzung im Live-Pfad** ist zweistufig: deklarierte Tool-Capabilities
  (dict-Form) werden immer geprüft und brauchen eine registrierte Policy
  (`executor.set_capability_policy` / `isaac_sdk.py`). Nicht deklarierte Tools bleiben
  standardmäßig beratend; `ISAAC_RWX_ENFORCE=1` erzwingt dort den kanonischen Implicit-Deny
  am Tool-Boundary (Policy nötig, sonst Block). Auch dann gilt: R/W/X ist eine zusätzliche
  Schranke, `tool_policy` und die übrigen Autoritäten bleiben unverändert.

### Recovery-Proben

Die Erreichbarkeitsprobe folgt keinen HTTP-Weiterleitungen. Damit gelangen die
Provider-Zugangsdaten nicht an ein Redirect-Ziel; ein 3xx-Ergebnis ist kein
Erreichbarkeitsnachweis für die Freigabe. Lokale OpenAI-kompatible Provider können
gemäß `config.allows_missing_api_key` ohne Auth-Header geprüft werden. Externe
Provider mit erforderlichem, fehlendem Schlüssel bleiben gesperrt.

### Zielabschluss und Lernnachweise

Der Goal-Pfad verlangt erfolgreichen Taskstatus, Score-Schwelle und einen zulässigen
Arbeitsmodus. Plan-/Inquiry-Antworten und Kriterien-Schlüsselwörter schließen keine Arbeit ab.
Der Parent wird nur automatisch erledigt, wenn alle Subgoals erledigt sind; pausierte oder
fehlgeschlagene Schritte müssen ausdrücklich aufgelöst werden. Unbekannte/inaktive Ziele
und fremde Subgoal-IDs werden vor Memory-/Inquiry-Schreibzugriffen abgewiesen.

Die formale Lernprüfung verwirft nicht prüfbare oder teilweise fehlende Task-Referenzen.
Wenn eine DecisionTrace verlangt wird, muss sie typisiert und nicht leer sein.
Fehlversuche dürfen als Lernevidenz dienen; die Referenzprüfung ersetzt weder Replay-
und Regressionstests noch den Nachweis einer messbar besseren Folgeentscheidung.
Der Goal-Score ist weiterhin kein unabhängiger Nachweis realer Erfolgskriterien.

Regressionen: `tests_goal_completion` und `tests_prove_the_kernel`; beide werden zusätzlich
zur bestehenden Kernsuite durch den Python-Workflow ausgeführt.

## 8. Wie das geprüft wird

```bash
python3 -m py_compile isaac_core.py isaac_capabilities.py isaac_causal.py \
  isaac_causal_query.py isaac_guardrails.py isaac_sdk.py isaac_runtime_audit.py \
  isaac_30day_evidence.py executor.py audit.py watchdog.py relay.py
ISAAC_DISABLE_VECTOR_MEMORY=1 python3 sanity_check.py
ISAAC_DISABLE_VECTOR_MEMORY=1 python3 -m unittest \
  tests_phase_a_stabilization tests_state_io tests_provider_configuration \
  tests_isaac20_capabilities tests_isaac20_causal tests_isaac20_guardrails \
  tests_isaac20_e1 tests_isaac20_e2 tests_isaac20_e3 tests_isaac20_f1 \
  tests_isaac20_f2 tests_isaac20_sdk tests_isaac20_investor_demo \
  tests_isaac_30day_evidence tests_isaac_runtime_audit tests_isaac_remote
ISAAC_DISABLE_VECTOR_MEMORY=1 python3 -m evals.eval_runner
python3 -m benchmarks.isaac20_fault_injection
python3 -m benchmarks.isaac20_governance
```

CI: `.github/workflows/python-package.yml` (validate 3.9/3.10/3.11),
`.github/workflows/isaac20-validation.yml` (2.0-Tests + E1/E2/E3/F1/F2),
`mcp_ci`, `windows-installer`.
