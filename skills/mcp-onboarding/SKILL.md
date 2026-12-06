---
name: mcp-onboarding
description: Einen neuen MCP-Client oder ein neues MCP-Tool kontrolliert anbinden: Exposure-Policy, Privilege-Map, Allowlist, Contract-Test.
version: 1
intents: [code, plan]
triggers: [mcp, jsonrpc, resource, prompt, allowlist, exposure, client, server]
tools: []
memory: [procedures]
---

# MCP Onboarding

## Wann
Ein MCP-Client soll Isaac nutzen oder Isaac soll ein neues MCP-Tool/eine
Resource exponieren.

## Ablauf
1. **Richtung klären:** eingehend (Isaac als Server) oder ausgehend
   (`mcp_client`). Beides ist Infrastruktur, keine Governance.
2. **Tool anmelden:** Handler in `mcp_registry.py`, Eintrag in
   `MCP_TOOL_PRIVILEGES`, bei Außenwirkung in
   `MCP_CONSTITUTION_GATED_TOOLS`, Scope in `isaac_mcp.TOOL_POLICIES`.
3. **Least Privilege:** lesende Tools `read_memory`/`read_audit`; schreibende
   Tools nur mit `ISAAC_MCP_ALLOW_WRITE=1` und Owner-Freigabe.
4. **Remote-Grenze:** ohne `ISAAC_MCP_API_KEY` nur Loopback; Remote-Caller
   bleiben `TASK`, Owner-Override wird verworfen.
5. **Contract-Test:** `ISAAC_DISABLE_VECTOR_MEMORY=1 python3 -m evals.mcp_eval`
   und Inventar (Tools/Resources/Prompts) aktualisieren.

## Guardrails
- Kein MCP-Subagent, kein Multi-Agent-Handoff, kein SDK als Kernel-Ersatz.
- Keine Tool-Freigabe aus normalem Chat.
- Keine Secrets in `mcp_config.json`, Logs oder Prompts.

## Verifikation
- `mcp_eval` grün, unbekanntes Tool/Resource wird abgelehnt, Privilege-Map
  vollständig.
