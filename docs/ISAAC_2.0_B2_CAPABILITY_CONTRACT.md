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

- Explicit policy grants are deterministic.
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
policies (implicit deny), invalid entries are skipped, and every load emits an audit event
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

## Safety invariant

An R/W/X execute grant cannot authorize an operation rejected by `privilege.py`, `security_policy.py`, `constitution.py`, or another authoritative gate.

## B2 exit criteria

B2 is complete only when deterministic decisions, blocking behavior, audit/trace evidence, compatibility tests, and the dedicated CI test are all green on the final branch head.
