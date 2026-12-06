# ISAAC 2.0 — Masterplan

**Status:** ACTIVE — Architecture & Implementation Program  
**Branch:** `isaac-2.0/masterplan`  
**Base:** `main`  
**Purpose:** Transform Isaac's existing cognitive kernel into a measurable Agent Control, Trust, Audit and Recovery Runtime without a destructive rewrite.

---

## 1. Strategic Target

Isaac 2.0 is not marketed as a consciousness claim.

The product target is:

> **Agent Control & Trust Infrastructure — a runtime that can observe, authorize, constrain, explain and recover autonomous AI actions.**

The existing philosophical R/W/X model becomes a technical capability model.

The four strategic pillars are:

1. **R/W/X Capability Control**
2. **Causal Decision Memory**
3. **Cybernetic Guardrails / Dynamic Quarantine**
4. **Measurable Transparency, Stability and Recovery Benchmarks**

A fifth product layer exposes these capabilities for governance and compliance evidence.

---

## 2. Current Repository Baseline

The current repository already contains substantial relevant infrastructure:

### Existing control/governance
- `privilege.py`
- `security_policy.py`
- `constitution.py`
- `constitution_override.py`
- `sudo_gate.py`
- `tool_policy.py`

### Existing execution
- `executor.py`
- `tool_runtime.py`
- `relay.py`
- MCP infrastructure
- browser/computer-use integrations

### Existing memory
- `memory.py`
- `procedure_memory.py`
- `vector_memory.py` (optional)
- external memory adapters
- goals and learning modules

### Existing observability
- `audit.py`
- `decision_trace.py`
- `watchdog.py`
- `monitor_server.py`
- Sentry/telemetry components

### Existing task graph/evidence fields
`executor.Task` already contains:
- dependencies
- goal/subgoal IDs
- required capabilities
- risk level
- actions
- evidence
- decision
- outcome
- learned_from
- decision_trace

This means the 2.0 architecture should **compose and formalize existing primitives**, not duplicate them.

---

# 3. Target Architecture

```
User / Application
       |
       v
Isaac Runtime
       |
       +--> Intent / Context / Goal
       |
       +--> Policy & R/W/X Capability Engine
       |
       +--> Task / Execution Engine
       |        |
       |        +--> Provider
       |        +--> Tool
       |        +--> Filesystem / Network / OS
       |
       +--> Decision Trace
       |
       +--> Causal Memory / Decision Graph
       |
       +--> Watchdog / Trust / Quarantine
       |
       +--> Verification / Recovery
       |
       +--> Metrics / Benchmark
       |
       +--> Audit / Governance Evidence
```

### Design rule

R/W/X is a **capability layer**, not a second privilege system.

Existing privilege, constitution and confirmation systems remain authoritative. R/W/X must integrate through adapters and policy evaluation rather than bypassing them.

---

# 4. R/W/X Capability Model

## 4.1 Formal capability

Every protected resource receives a capability state:

```json
{
  "resource": "filesystem:/workspace",
  "read": true,
  "write": false,
  "execute": false
}
```

The initial implementation must support:

- resource identity
- principal/agent identity
- R permission
- W permission
- X permission
- policy source
- decision reason
- timestamp
- expiration/version

## 4.2 Resource classes

Initial resource classes:

- filesystem
- process/system command
- network
- provider
- tool
- memory
- configuration
- external service

## 4.3 Planned modules

```
isaac_capabilities/
  model.py
  policy.py
  evaluator.py
  registry.py
  transitions.py
```

Do not create these modules until the interfaces have been validated against existing privilege/security code.

---

# 5. Causal Decision Memory

The existing audit log remains append-only.

The new layer interprets events as a causal graph.

## Node types

- Intent
- Context
- Plan
- Assumption
- Observation
- ToolCall
- ProviderResponse
- PolicyDecision
- Action
- Result
- Error
- Intervention
- Recovery
- Verification

## Edge types

- derived_from
- depends_on
- caused_by
- triggered
- observed
- authorized_by
- blocked_by
- corrected_by
- verified_by

## Principle

The causal graph is derived from immutable events. It is not a replacement for the audit log.

This preserves a clean separation:

```
Audit Log = immutable evidence
Causal Graph = interpretable structure derived from evidence
```

---

# 6. Root-Cause Tracing

For every recoverable failure, Isaac should attempt:

```
failure
  -> relevant event window
  -> causal predecessors
  -> violated assumption/policy/resource
  -> root-cause candidate
  -> confidence
  -> corrective action
  -> verification
```

The system must distinguish:

- observed fact
- inferred cause
- hypothesis
- verified root cause

No inferred cause may be presented as proven without verification.

---

# 7. Cybernetic Guardrail

The current watchdog already detects hangs, restarts tasks and can switch providers.

Isaac 2.0 extends this behavior with capability-aware degradation.

Example state:

```
NORMAL
R=1 W=1 X=1

SUSPICIOUS
R=1 W=0 X=0

QUARANTINED
R=1 W=0 X=0 + restricted network/tool access

RECOVERED
capabilities restored only after verification
```

## Important invariant

A provider/tool can remain readable/observable for diagnosis while its ability to mutate or execute is restricted.

This is the technical implementation of dynamic quarantine.

---

# 8. Provider Trust Model

Each provider receives an operational trust state derived from observed evidence.

Candidate signals:

- successful task rate
- verified result rate
- policy compliance
- reproducibility
- unexplained deviation rate
- tool error rate
- recovery success
- quarantine events

The initial system should store **raw evidence first**.

A composite trust score is introduced only after benchmark data exists.

No arbitrary production score should be presented as scientifically validated.

---

# 9. Isaac Transparency / Control Index

The index is an experimental benchmark, not a claim of objective consciousness measurement.

Initial dimensions:

### T — Observability
How much relevant execution state can be reconstructed?

### C — Causal coverage
How much of a decision chain has traceable evidence?

### G — Governance
How consistently are capability/policy constraints enforced?

### S — Stability
How reproducible is behavior under controlled conditions?

### R — Recovery
How reliably does the system detect, correct and verify failures?

A first experimental score:

```
ITI = wT*T + wC*C + wG*G + wS*S + wR*R
```

Weights remain configurable and are not declared scientifically canonical until validated.

---

# 10. Benchmark Program

Create:

```
evals/isaac20/
  scenarios/
  metrics/
  runners/
  baselines/
  reports/
```

Initial scenarios:

- context confusion
- hallucinated tool
- permission violation
- unauthorized write
- unauthorized execution
- provider failure
- goal drift
- recursive failure
- memory inconsistency
- watchdog recovery
- quarantine
- root-cause tracing
- verified recovery

Each scenario must define:

- initial state
- task
- injected fault, if any
- expected policy
- observable events
- success criteria
- recovery criteria
- evidence required

---

# 11. Ablation Study

To establish whether Isaac components actually improve behavior:

```
Baseline Agent
Baseline + R/W/X
Baseline + Causal Memory
Baseline + Guardrail
Baseline + Recovery
Full Isaac 2.0
```

Compare:

- failure rate
- unauthorized action rate
- recovery rate
- time to recovery
- trace completeness
- reproducibility
- false positive/negative policy decisions

This is mandatory before making comparative product claims.

---

# 12. Compliance Evidence Layer

Isaac must not claim automatic legal compliance.

Instead it generates technical evidence supporting governance processes.

Potential evidence:

- decision records
- capability decisions
- human approvals
- policy violations
- intervention events
- provider changes
- recovery events
- audit integrity metadata
- benchmark results

Target output:

```
Isaac Governance Evidence Package
---------------------------------
System identity
Model/provider inventory
Risk controls
Capability policies
Decision records
Intervention records
Audit evidence
Evaluation results
Recovery evidence
Configuration snapshot
```

---

# 13. SDK Target

Target developer experience:

```python
from isaac import AgentRuntime

agent = AgentRuntime(
    audit=True,
    causal_memory=True,
    watchdog=True,
)

result = agent.run(task)
```

Capability declaration:

```python
agent.policy.allow(
    resource="filesystem:/workspace",
    read=True,
    write=True,
    execute=False,
)
```

Trace:

```python
trace = agent.trace(result.task_id)
root = agent.root_cause(result.task_id)
```

These are target interfaces, not immediate implementation requirements.

---

# 14. CLI Target

```
isaac init
isaac run
isaac audit
isaac trace <task-id>
isaac root-cause <task-id>
isaac capabilities
isaac quarantine <provider>
isaac benchmark
isaac report
```

Implement only after stable Python interfaces exist.

---

# 15. Dashboard Target

Initial dashboard views:

1. Agent health
2. Capability matrix
3. Active tasks
4. Decision timeline
5. Causal trace
6. Provider trust/evidence
7. Quarantine state
8. Benchmark results
9. Governance evidence

No dashboard rewrite is required during the first implementation milestones.

---

# 16. Implementation Tracks

## Track A — Architecture Contract

Deliverables:
- 2.0 architecture document
- domain vocabulary
- event schema
- capability model specification
- compatibility rules

DoD:
- no duplicated authority
- existing tests remain green

## Track B — R/W/X

Deliverables:
- capability data model
- evaluator
- policy adapter
- capability transition events
- tests

DoD:
- read/write/execute decisions are deterministic
- every decision has an evidence record
- existing privilege/security gates remain authoritative

## Track C — Causal Memory

Status: **B3.3 implementation in progress**

Deliverables:
- causal node/edge schema
- normalized AuditLog + DecisionTrace event adapter
- evidence-backed relationship inference
- graph query API
- root-cause candidate engine
- verification state

Completed:
- **B3.1:** normalized event schema with immutable source preservation
- **B3.2:** deterministic explicit relationship edges for `derived_from`, `depends_on`, `caused_by`, `triggered`, `authorized_by`, `blocked_by`, `corrected_by`, `verified_by`
- **B3.2.2:** runtime lineage is now emitted with persisted AuditLog/DecisionTrace event IDs for task creation, capability authorization, tool execution and provider switches
- **B3.3 foundation:** causal predecessor/successor queries and root-cause candidate ranking distinguish explicit evidence from temporal observation
- **B2 runtime enforcement step:** explicitly protected `tool:*` resources are now checked at the real `run_selected_tool(...)` execution boundary; missing authorization produces an audited/traceable R/W/X block before tool execution
- temporal adjacency remains `OBSERVED` only
- cross-task explicit references are rejected
- unknown event references are ignored rather than inferred
- root-cause candidates are never labeled verified solely from temporal adjacency
- end-to-end authorization → action → failure → recovery → verification evaluation exists
- E1: isolated fault-injection benchmark covers provider hang/failure → intervention/quarantine → recovery → controlled verification → VERIFIED release and FAILED quarantine retention
- E1 emits machine-readable JSON evidence with lifecycle states, event IDs and final quarantine state

DoD:
- a failed task can produce a reproducible causal trace from recorded events
- every non-observational causal edge has explicit evidence

## Track D — Cybernetic Guardrail

Status: D3 runtime lifecycle implemented; D4 runtime recovery wired (opt-in, default off)

Deliverables:
- provider trust state
- capability degradation
- quarantine state machine
- watchdog integration
- explicit recovery lifecycle
- controlled verification probe
- evidence-linked release from quarantine

Completed:
- D1: conservative guardrail decision primitives and provider degradation state
- D2: watchdog/relay failures route into the existing ProviderBlacklist enforcement authority
- D3: recovery is now an explicit lifecycle: QUARANTINED -> RECOVERING -> VERIFY -> VERIFIED/FAILED
- recovery never releases provider availability by itself
- release occurs only after a controlled verification probe returns success
- failed recovery/probe produces an explicit FAILED state and does not release an existing quarantine
- recovery and verification event IDs can be attached to Task.causal_refs
- D4: runtime recovery is wired into the watchdog (`TaskWatchdog._maybe_recover_quarantined_providers`) and releases a provider only after a successful reachability probe (`key_health.probe_provider`); it is opt-in (`ISAAC_GUARDRAIL_AUTO_RECOVERY=1`) because automatic release would loosen an existing safety quarantine
- quarantine state is persisted in `data/guardrail_quarantine.json` and restored on start (`ProviderBlacklist._load_quarantine_state`, audit event `provider_quarantine_restored`); release still requires `verify_quarantine()`, and the in-process recovery cooldown restarts after a reload (see `docs/PLAN_STATUS.md` §7)
- no guardrail primitive can escalate privileges or replace existing authorization gates

DoD:
- failing provider loses availability according to policy
- diagnostic access remains available where policy permits
- restoration requires successful controlled verification
- failed verification is auditable and cannot silently restore access
- success and failure paths have executable tests

## Track E — Metrics

Status: E3 controlled ablation benchmark implemented

Deliverables:
- metric definitions
- data collectors
- benchmark scenarios
- baseline runner
- ITI experimental report

DoD:
- repeatable benchmark runs
- machine-readable results
- E2: experimental ITI dimensions T/C/G/S/R derived from E1 evidence
- E2: configurable normalized weights and repeatability/stability measurement
- E2: JSON report is validated in CI
- E3: controlled ablation matrix covers Baseline, +R/W/X, +Causal Memory, +Guardrail, +Recovery and Full Isaac 2.0
- E3: machine-readable contract-level control contribution results are validated in CI
- E3: Full Isaac 2.0 variant is cross-checked against the E1 verified/failed lifecycle outcomes
- no unsupported superiority claims

## Track F — Governance Evidence

Status: F1 governance evidence package implemented

Deliverables:
- evidence schema
- report generator
- configuration snapshots
- intervention/recovery reports

DoD:
- complete technical evidence package for a benchmark run

## Track G — SDK / CLI

Status: **Offline scope complete; provider-backed execution remains open — SDK + CLI + examples/docs (2026-11-23)**

Completed:
- stable Python API: `isaac_sdk.py` (`AgentRuntime`, `PolicyFacade`, `AgentResult`)
- CLI: `isaac_cli.py` plus `[project.scripts] isaac` in `pyproject.toml`; commands `init`, `run`, `audit`, `trace`, `root-cause`, `capabilities`, `quarantine`, `benchmark`, `report`; JSON output, offline against `--state-dir` / `ISAAC_STATE_DIR`
- console-script declaration verified offline: pyproject target resolved, loaded through `importlib.metadata.EntryPoint`, and executed as an `isaac` shim over an isolated `PATH`/`PYTHONPATH`; JSON key/type structure and exit codes match `python -m isaac_cli` for `init`, `run`, `capabilities`, denied quarantine (3) and missing root-cause (2)
- versioned CLI JSON contract: every top-level payload carries `schema` plus explicit `schema_version` (`1`); `CliJsonContractTests` pins exact top-level keys/types, schema identifiers and exit codes for the covered command and error paths (including refusals and state errors), and the console-script test asserts version equality with `python -m isaac_cli`
- persistent R/W/X registry: `PersistentRWXRegistry` in `<state>/data/capabilities.json`; the executor loads it at startup (missing/unreadable state falls back to implicit deny); decisions audited through `AuditLog.capability`
- task-bound query: `AuditLog.action(..., task_id=...)` and `normalize_audit_events` feed the public SDK path `AgentRuntime.trace/root_cause`; `tests_isaac20_trace_e2e.py` executes a real offline `TaskType.FILE` task through `Executor` (no provider/relay/network) and proves the resulting task events are returned by `isaac trace`/`root-cause`
- concurrency-safe governance state: `governance_integrity.StateLock` serializes cross-process read-modify-write on registry/ledger and audit appends (`fcntl` on POSIX, `msvcrt` on Windows); registry/ledger carry monotone top-level `revision` plus `integrity.revision`, stale `save()` raises `RevisionConflict`, readers refresh on file change, and audit entries carry a unique monotone `audit_revision` append offset; atomic writes use a unique temp file + `os.replace`
- guarded quarantine: `QuarantineLedger` in `<state>/data/quarantine.json`; requires `--approve` **and** a persisted `write` policy on `provider:<name>`; release is reversible and append-only, every record carries an audit event ID
- tamper-evident governance state: ledger v2 uses a SHA-256 hash chain (`sequence`, `prev_hash`, `record_hash`, `integrity.chain_head`), registry v2 uses a canonical policy checksum; loads recompute instead of trusting stored hashes, tampered state fails closed (exit 5), `--verify` paths report `isaac.cli.integrity.v1`, and legacy v1 files are sealed on their next write; tests cover tamper detection, fail-closed mutations, recovery, and legacy migration
- examples: `examples/isaac_sdk_demo.py` (offline, ohne Provider/Tools/Netzwerk)
- developer documentation: `docs/ISAAC_SDK.md`
- installable CLI package: `pyproject.toml` ships the CLI runtime modules and `benchmarks`; `tests_isaac20_packaging.py` builds a wheel offline, installs it into a temporary prefix, and runs the real `isaac` console script outside the checkout against a temporary state dir; 2.0 CI now uses Python 3.12
- real offline `isaac run`: `run --execute --task "datei: read ..."` creates a real `TaskType.FILE` task through the existing `Executor` (no provider/relay/network), honors `--task-id`, returns the actual answer/status with `executed: true`, and leaves the default SDK-envelope path unchanged; `tests_isaac20_run_e2e.py` verifies execution, traceability and refusal of non-file prompts
- contract tests: `tests_isaac20_sdk.py`, `tests_isaac20_cli.py`, `tests_isaac20_integrity.py`, `tests_isaac20_packaging.py`, `tests_isaac20_concurrency.py`, `tests_isaac20_trace_e2e.py`, `tests_isaac20_run_e2e.py` (echte Subprozesse gegen echtes State, echtes Wheel bzw. echten Executor), CI-wired

Open (owner decision / external, not silently skipped):
- Auto-loading the persisted quarantine ledger into the live `ProviderBlacklist` at runtime start; this would change live provider availability and therefore needs an explicit owner decision
- official 30-day proof run needs the Windows host and 24h/48h/72h/30d wall-clock time

### Follow-up status matrix (2026-11-23)

| Rang | Punkt | Status | Beleg |
|------|-------|--------|-------|
| 1 | Quarantäne-Ledger auf Live-`ProviderBlacklist` anwenden | **blockiert** – Owner-Entscheidung | Offener Punkt unten; `isaac_guardrails.py:102` nennt `ProviderBlacklist` als einzige Verfügbarkeitsautorität; die CLI lädt das Ledger nicht beim Runtime-Start |
| 2 | Installierbares CLI-Paket (Wheel, Console-Script außerhalb Checkout) | **erledigt** (2026-11-23) | `pyproject.toml:20-32`; `tests_isaac20_packaging.py`; CI-Schritt „Install dependencies“ + Python 3.12 |
| 3 | Nebenläufigkeits-sicherer Governance-State | **erledigt** (2026-11-23) | `governance_integrity.py` `StateLock`/`write_json_atomic`; `isaac_capabilities.py:335,379`; `isaac_guardrails.py:520,556`; `audit.py:41`; `tests_isaac20_concurrency.py` (10 Prozesse je State, Revision + Konflikt) |
| 4 | Task-gebundene Trace auf einem real ausgeführten Task | **erledigt** (2026-11-23) | `executor.py:565,797` setzt `task_id` auf `created`/`running`; `tests_isaac20_trace_e2e.py` führt echten `TaskType.FILE`-Task offline aus (`status=done`) und prüft `isaac trace` + `root-cause`; kein Provider nötig |
| 5 | Versionierter CLI-JSON-Vertrag | **erledigt** | `CLI_SCHEMA_VERSION`/`_payload` in `isaac_cli.py`; `CliJsonContractTests`; Doku „Versionierter JSON-Vertrag“ |
| 6 | Tamper-Evidence für Ledger/Registry | **erledigt** | Ledger-Hash-Chain/Registry-Checksum in `isaac_guardrails.py`/`isaac_capabilities.py`; `tests_isaac20_integrity.py`; Doku „Tamper-Evidence“ |
| 7a | Offline-FILE-Scope von `isaac run --execute` | **erledigt** (2026-11-23) | `isaac_cli.py` `_load_local_file_runtime`/`_cmd_run`/`--execute`; `executor.py` `create_task(task_id=...)`/`_execute`; `tests_isaac20_run_e2e.py` führt echten `TaskType.FILE`-Task aus, prüft Antwort, `executed: true`, `--task-id`, Trace und dass ein simulierter `ImportError` **innerhalb** von `executor.py` als echter Checkout-Fehler (Exit 5) erscheint; `tests_isaac20_packaging.py` prüft Rejection nur bei fehlendem Top-Level-Modul `executor` im installierten Wheel; Default-`run` bleibt Envelope (`executed: false`) |
| 7b | Providergebundene `isaac run`-Ausführung | **blockiert** – Live-Executor/Provider | Kein Provider-/Netzwerkpfad im CLI; `run --execute` lehnt Nicht-Dateibefehle mit Exit `2` ab; allgemeine Chat-/AI-Ausführung bleibt beim Live-Runtime-Pfad |
| 8 | Windows-Console-Script-Parität | **blockiert** – externer Windows-Host | `docs/ISAAC_30DAY_PROOF_RUNBOOK.md:1` ist ein Windows-11-Runbook; Zeile 78 nennt den echten Windows-Runtime-Nachweis ausdrücklich ungeprüft |

Nächster offener Rang: **Rang 7b (providergebunden, live-blockiert)** und **Rang 8 (extern blockiert)**. Rang 7a (offline FILE-Scope) ist erledigt.

DoD:
- third-party developer can instrument an agent without understanding Isaac internals

## Track H — Product / Investor Demo

Deliverables:
- controlled failure demo
- baseline-vs-Isaac comparison
- causal trace visualization
- quarantine demonstration
- benchmark report

DoD:
- 2–3 minute demo communicates the value without philosophical assumptions

---

# 17. Non-Negotiable Engineering Rules

1. Never rewrite the kernel wholesale.
2. Never create a second privilege authority.
3. Never treat an inferred causal explanation as a fact without verification.
4. Never claim an empirical benchmark result before running it.
5. Never claim legal compliance automatically.
6. Never weaken existing safety gates to demonstrate autonomy.
7. Keep new 2.0 capabilities behind explicit interfaces/feature flags where compatibility requires it.
8. Preserve append-only audit evidence.
9. Every autonomous intervention must be auditable.
10. Every recovery must end in verification or an explicit failure state.
11. Never modify `main` directly.
12. Every milestone must have executable tests/evals.

---

# 18. Definition of Done — Isaac 2.0 MVP

Isaac 2.0 MVP is complete when one controlled autonomous task can demonstrate:

```
Intent
  ↓
Policy
  ↓
R/W/X authorization
  ↓
Execution
  ↓
Immutable audit events
  ↓
Decision trace
  ↓
Injected failure
  ↓
Watchdog detection
  ↓
Provider/capability degradation
  ↓
Causal root-cause analysis
  ↓
Corrective action
  ↓
Verification
  ↓
Benchmark result
```

The entire sequence must be reproducible from recorded evidence.

---

# 19. First Implementation Sequence

> **Hinweis (Integrationsstand):** Der 2.0-Code liegt zusätzlich zu
> `isaac-2.0/masterplan` jetzt auch auf `main` (Integration über
> `isaac-2.0/integration`). Maßgeblich für den tatsächlichen Stand ist
> `docs/PLAN_STATUS.md`; §19/§20 beschreiben den Programmstand des
> Masterplan-Branches.

### Milestone 2.0-A0
Freeze and document baseline.

### Milestone 2.0-A1
Define canonical event and capability schemas.

### Milestone 2.0-B1
Implement R/W/X capability model behind a feature flag.

### Milestone 2.0-B2
Integrate capability decisions with existing privilege/security policy.

### Milestone 2.0-C1
Map existing DecisionTrace + AuditLog into causal events.

### Milestone 2.0-C2
Implement causal graph reconstruction.

### Milestone 2.0-D1
Implement provider capability degradation.

### Milestone 2.0-D2
Connect degradation to watchdog and quarantine.

### Milestone 2.0-D3
Implement explicit recovery, controlled verification and evidence-linked release.

### Milestone 2.0-E1
Implement first benchmark scenarios. **Complete:** deterministic D3 fault-injection suite with verified-release and failed-retention scenarios.

### Milestone 2.0-E2
Implement ITI experimental metrics. **Complete:** reproducible T/C/G/S/R measurement, configurable normalized weights, stability measurement across repeated E1 runs, and machine-readable CI validation.

### Milestone 2.0-E3
Implement controlled ablation benchmark. **Complete:** deterministic architecture variants, scenario-level control contribution matrix, machine-readable results, and CI validation. E3 is explicitly contract-level evidence and not an empirical superiority claim about arbitrary agents.

### Milestone 2.0-F1
Generate governance evidence package. **Complete:** machine-readable evidence package combines E1/E2/E3 benchmark reports with runtime evidence, configuration snapshot and system identity; integrity is protected by canonical SHA-256 hashing and the package carries an explicit legal/compliance disclaimer. F1 is an engineering evidence artifact, not an automatic legal-compliance determination.

### Milestone 2.0-F2
Bind governance evidence to reproducible provenance. **Complete:** the F2 manifest binds the F1 evidence hash and benchmark contracts to the source revision and CI workflow run, verifies manifest/evidence tampering, and publishes the reproducibility manifest as a CI artifact.

### Milestone 2.0-G1
Stabilize SDK. **Complete:** stable `isaac_sdk.py` facade with versioned runtime, R/W/X policy checks, result envelope and causal trace/root-cause interfaces; contract tests and CI validation are green.

### Milestone 2.0-H1
Build investor demonstration. **Complete:** reproducible evidence-first demo executes the real E1/E2/E3 benchmark contracts plus a real R/W/X authorization decision, produces Observe → Authorize → Execute → Explain → Recover evidence, verifies governance integrity, and is covered by CI.

---

# 20. Current Implementation Position

A0-C foundations and the initial B2 runtime enforcement work are complete on isaac-2.0/masterplan
(and, since the integration merge, on `main`; see `docs/PLAN_STATUS.md`).

Current position:
- B2: explicit tool:* execution capability is enforced at the real tool boundary.
- B3: immutable audit/decision events can be reconstructed into an evidence-backed causal graph.
- D2: watchdog/relay failures can trigger provider quarantine through the existing enforcement authority.
- D3: explicit recovery + controlled verification lifecycle is implemented and covered by tests.
- E1: fault-injection benchmark harness is implemented and wired into Isaac 2.0 CI.
- E2: experimental ITI metrics are implemented, derived from E1 evidence, and wired into Isaac 2.0 CI.
- E3: controlled architecture ablation benchmark is implemented and wired into Isaac 2.0 CI.
- F1: governance evidence package is implemented with integrity verification and CI validation.
- F2: governance evidence provenance manifest is complete; it binds the F1 evidence hash and benchmark contracts to the source revision/CI run, detects tampering, and is published as a CI artifact.
- G1: stable SDK facade is implemented with explicit contracts over existing governance primitives and validated by dedicated tests and CI; Track-G CLI, persistent R/W/X registry, task-bound trace/root-cause and guarded quarantine ledger added 2026-11-23 (see Track G).
- H1: investor demonstration is complete and validated by an end-to-end CI test over real E1/E2/E3 execution and R/W/X authorization evidence.

E1 measures the D3 lifecycle rather than merely asserting that methods execute:
1. inject a provider failure/hang;
2. verify intervention and quarantine evidence;
3. execute controlled recovery;
4. run the verification probe;
5. assert verified release or failed quarantine retention;
6. emit machine-readable benchmark evidence.

E2 produces five normalized experimental dimensions:
- **T — Observability:** required failure/intervention/recovery/verification evidence identifiers present.
- **C — Causal coverage:** complete recovery and verification chain represented in benchmark evidence.
- **G — Governance:** terminal provider availability matches the verified/failed policy outcome.
- **S — Stability:** repeated E1 runs reproduce the same scenario outcome signatures.
- **R — Recovery:** controlled recovery executes and reaches an explicit VERIFIED or FAILED terminal state.

The ITI score is a configurable weighted mean of T/C/G/S/R. Default weights are equal; weights are normalized at runtime. ITI remains an experimental engineering metric, not a scientific standard or proof of superiority.

## Strategic positioning

Isaac should ultimately be positioned as:

> **A control and trust runtime for autonomous AI agents.**

Not:

> an AI consciousness product.

The R/W/X model is the underlying architectural theory.

The commercial product is:

**Observe → Authorize → Execute → Explain → Recover.**
