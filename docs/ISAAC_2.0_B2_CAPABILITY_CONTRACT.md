# Isaac 2.0 — B2 Capability Contract

**Status:** normative implementation contract

## Purpose

R/W/X is an additive capability contract. It describes what a task may request for a resource. It does not replace privilege, security policy, confirmation, or constitution gates.

## Canonical request

```json
{
  "resource": "filesystem:/workspace",
  "capability": "write",
  "reason": "task-declared capability"
}
```

Canonical values are `read`, `write`, and `execute`.

## Decision semantics

- Explicit policy grants are deterministic. Only the boolean `True` grants a capability,
  both in memory (including SDK policies) and after loading JSON state. Truthy strings,
  numbers and containers are denied; decisions always contain a boolean `allowed`.
- Missing policy means implicit deny.
- Decisions carry resource, capability, principal, reason, task ID, policy source, and policy version.
- Every evaluated request is emitted through `AuditLog.capability`.
- A denied declared capability blocks the task before execution.
- Existing legacy gates remain authoritative.
- R/W/X never escalates privilege or owner authorization.

## Compatibility

Tasks without `required_capabilities` preserve the existing execution path.

### Policy persistence (A1)

Explicit policies are stored in `data/rwx_policies.json` (`RWXRegistry.set_policy` writes,
`build_persistent_registry` loads at executor construction). The loader is fail-safe and never
widens rights: only an explicit JSON `true` counts as a grant, missing or corrupt files yield no
policies (implicit deny), invalid entries are skipped,
resource keys retain their exact identity across reloads, non-finite policy versions use the
existing version-1 fallback, and every load emits an audit event
(`Capability` / `rwx_policies_loaded`). Without the file the registry behaves exactly as before.

## Kernel integration (live path)

The kernel declares no capability groups such as `tools` or `companions` — only canonical
`capability:resource` entries are valid. For undeclared tool capabilities the executor emits
a decision at the real tool boundary and audits it. Default (`mode="advisory"`,
`declared=False`): it never blocks, and tool eligibility remains with `tool_policy`.
Opt-out: `ISAAC_RWX_ADVISORY=0`.

Enforcement (`mode="enforced"`) applies to explicitly declared capabilities in all cases, in both
canonical forms (`{"resource": "tool:x", "capability": "execute"}` and the string
`"capability:resource"`): it requires a registered policy, and without one the canonical implicit
deny blocks the tool. A string declaration is normalized to the same resource/capability pair
before the `declared` filter, so it cannot slip into the advisory path.

### Opt-in enforcement for undeclared tools

`ISAAC_RWX_ENFORCE=1` extends enforcement to undeclared tool capabilities: the selected
`tool:<identifier>` is evaluated before execution, and the implicit deny blocks the call unless
an explicit `execute` policy for that resource is registered through
`executor.set_capability_policy` (or `isaac_sdk.py`). The flag is off by default so existing
installs keep the advisory path. It is an additional gate only: `tool_policy`, `privilege.py`,
`security_policy.py` and `constitution.py` stay authoritative, and `ISAAC_RWX_ADVISORY=0` only
disables the advisory mode, not enforcement.

### Live-Beleg (außerhalb der Unit-Tests)

`scripts/rwx_enforcement_live_check.py` fährt den echten Tool-Loop
(`Executor._maybe_use_tool` → `select_live_tool_for_task` → `_check_tool_execution_capability` →
`run_selected_tool`) mit einem echten Registry-Kandidaten (`live_http_probe`, `kind=api`) gegen
einen lokalen HTTP-Server. Der Lauf setzt `ISAAC_RWX_ENFORCE=1` und legt `ISAAC_DATA_DIR` sowie
`ISAAC_30DAY_EVIDENCE_DIR` in ein temporäres Verzeichnis; `data/` und Defaults bleiben unberührt.
Exit-Code 0 nur, wenn alle Erwartungen halten.

Messung (`.venv/bin/python scripts/rwx_enforcement_live_check.py`, Exit-Code 0, 13/13 Checks):

| Szenario | execute-Grant | `tool_policy` | Auswahl | R/W/X-Entscheidung | HTTP-Treffer | Runtime-Evidenz |
|---|---|---|---|---|---|---|
| A | keiner | default | `live_http_probe` | `allowed=false`, `policy_source=implicit-deny`, `mode=enforced` | 0 | `allowed=false`, `invoked=false` |
| B | `execute=true` | default | `live_http_probe` | `allowed=true`, `policy_source=live-check`, `mode=enforced` | 1 | `allowed=true`, `invoked=true`, `ok=true` |
| C | `execute=true` (aus `rwx_policies.json` geladen) | `allow_tools=False` | keine (Eligibility blockiert) | kein Trace-Eintrag | 0 | keine |

Die Decision-Trace-Spur zeigt die Reihenfolge: A endet mit
`governance:tool_execution_capability` gefolgt von `execution:execution_failed`, B mit
derselben Governance-Entscheidung gefolgt von `execution:execution_succeeded`. In C endet die
Spur nach `eligibility:evaluated`; die R/W/X-Prüfung wird nicht mehr erreicht. Der Grant ist
dort nachweislich vorhanden (die von Disk geladene Policy liefert `allowed=True`), aber
`tool_policy` behält Vorrang — ein R/W/X-Grant weitet keinen `tool_policy`-Deny aus.

Grenzen des Belegs: ein Prozess, ein lokaler Kandidat, kein Provider-/LLM-Pfad (der Loop wird
direkt aufgerufen), kein Ersatz für den CI-Test in `tests_isaac20_capabilities.py`. Gemessen am
30.11.2026 auf dem Branch `fix/kernel-rwx-contract-and-guardrail-recovery`.

## Safety invariant

An R/W/X execute grant cannot authorize an operation rejected by `privilege.py`, `security_policy.py`, `constitution.py`, or another authoritative gate.

## B2 exit criteria

B2 is complete only when deterministic decisions, blocking behavior, audit/trace evidence, compatibility tests, and the dedicated CI test are all green on the final branch head.
