# MotherDuck MCP (ausgehende Datenquelle)

Stand: 2026-12-31 · Kategorie **B (Infrastruktur)** / **E (Tests)** — keine Kernel-Fähigkeit.

Isaac kann den offiziellen MotherDuck-MCP-Server als **externe Datenquelle**
nutzen. Das ist eine ausgehende Anbindung (Isaac ist MCP-Client von MotherDuck),
nicht Isaacs eigener eingehender MCP-Server (`/api/mcp`, siehe
[MCP_CAPABILITY.md](MCP_CAPABILITY.md) und [ISAAC_MCP.md](ISAAC_MCP.md)).

## Transport

| Punkt | Wert |
|--------|------|
| Endpunkt | `https://api.motherduck.com/mcp` (überschreibbar mit `ISAAC_MOTHERDUCK_MCP_URL`) |
| Protokoll | Streamable HTTP, JSON-RPC 2.0, stateless (kein `Mcp-Session-Id`), `protocolVersion` `2025-06-18` |
| Auth | Header `Authorization: Bearer <ISAAC_MOTHERDUCK_TOKEN>` |
| Accept | `application/json, text/event-stream` |
| Antworten | JSON oder SSE (`data: {...}`) |
| Modul | `motherduck_mcp.py` (stdlib `urllib`, getrennt von `mcp_client.py`) |

## Aktivierung

Nur Umgebungsvariablen / lokale `.env` — **Token niemals committen, loggen oder
in Prompts ausgeben**.

```bash
ISAAC_MOTHERDUCK_TOKEN=...                 # Pflicht; ohne Token bleibt die Anbindung deaktiviert
# ISAAC_MOTHERDUCK_MCP_URL=https://api.motherduck.com/mcp
# ISAAC_MOTHERDUCK_ALLOWED_TOOLS=query,list_databases,list_tables   # optional, verengt die Allowlist
# ISAAC_MCP_ALLOW_WRITE=1                  # global: ALLE schreibenden Isaac-MCP-Tools
#                                          # (u. a. isaac.motherduck_execute, isaac.goal_update,
#                                          # isaac.start_task, isaac.notification_send)
# ISAAC_MCP_ALLOWED_TOOLS=isaac.query_memory,isaac.motherduck_query  # grenzt die eingehende MCP-Oberfläche ein
# ISAAC_MOTHERDUCK_TIMEOUT_S=20
# ISAAC_MOTHERDUCK_MAX_ROWS=100
# ISAAC_MOTHERDUCK_MAX_CHARS=8000
# ISAAC_MOTHERDUCK_MAX_RESPONSE_BYTES=2000000
```

`ISAAC_MCP_ALLOW_WRITE=1` ist **kein MotherDuck-spezifischer Schalter**. In
`IsaacMCPService.authorize_request` gibt er jedes MCP-Tool mit `scope=write`
frei, also auch `isaac.start_task`, `isaac.goal_update`,
`isaac.run_browser_action` und `isaac.notification_send`. Zum Eingrenzen zuerst
`ISAAC_MCP_ALLOWED_TOOLS` setzen; die MotherDuck-Allowlist
(`ISAAC_MOTHERDUCK_ALLOWED_TOOLS`) gilt nur für ausgehende MotherDuck-Aufrufe.
Authentifizierung, Allowlist und Privilege-Gate bleiben zusätzlich aktiv.

Ohne `ISAAC_MOTHERDUCK_TOKEN` antworten die Tools mit einem Result-Contract-Fehler
(`ok: false`, „MotherDuck MCP deaktiviert“) und Isaac verhält sich wie zuvor.

## Isaac-Tools

Registriert in `mcp_registry.MCPRegistry` (`_register_defaults`), Privilege in
`MCP_TOOL_PRIVILEGES`, Exposure-Scope in `isaac_mcp.TOOL_POLICIES`.

| Isaac-Tool | MotherDuck-Tool | Privilege | Scope | Hinweis |
|------------|-----------------|-----------|-------|---------|
| `isaac.motherduck_query` | `query` | `read_memory` | read | Nur einzelne lesende SELECT-Anweisung; Zeilenlimit wird ergänzt |
| `isaac.motherduck_list_databases` | `list_databases` | `read_memory` | read | optional `keywords`, `limit` |
| `isaac.motherduck_list_tables` | `list_tables` | `read_memory` | read | `database` Pflicht; optional `schema`, `keywords`, `limit` |
| `isaac.motherduck_execute` | Schreibtools | `write_memory` | write | Nur mit `ISAAC_MCP_ALLOW_WRITE=1` + Privilege-Gate |

### Allowlists im Client

- **Lesend** (Standard): `query`, `list_databases`, `list_tables`, `list_columns`,
  `list_views`, `list_macros`, `search_catalog`, `list_shares`, `list_guides`,
  `get_guide`, `get_query_guide`, `get_connection_info`, `ask_docs_question`.
- **Schreibend** (nur mit `ISAAC_MCP_ALLOW_WRITE=1`): `query_rw`, `save_dive`,
  `update_dive`, `delete_dive`, `create_flight`, `update_flight`, `delete_flight`,
  `run_flight`, `create_guide`, `update_guide`, `delete_guide`, `grant_access`,
  `revoke_access`, `get_short_lived_token`.
- Alles andere wird abgelehnt.
- `ISAAC_MOTHERDUCK_ALLOWED_TOOLS` verengt die Allowlist zusätzlich (kommagetrennt).

`query` wird lokal geprüft: nur eine einzelne SELECT-artige Anweisung (`SELECT`,
`WITH`, `SHOW`, `DESCRIBE`, `EXPLAIN`, …), keine schreibenden Schlüsselwörter,
kein zweites Statement. Strings, gequotete Identifier, Dollar-Strings und
Kommentare werden vor der Prüfung maskiert; lesende Funktionen wie `replace()`
sind erlaubt. Ein äußeres `LIMIT` wird ergänzt oder auf `max_rows` gekürzt; ein
kleineres vorhandenes `LIMIT` bleibt erhalten. `DESCRIBE`, `DESC`, `SHOW` und
`SUMMARIZE` mit Tabellennamen erhalten kein `LIMIT` (`DESCRIBE SELECT …` schon).

## Governance

1. Aufruf kommt über `MCPRegistry.invoke_tool` → Privilege-Gate (`MCP_TOOL_PRIVILEGES`).
2. Externe Aufrufer über Isaacs eigenes MCP laufen in `isaac_mcp` weiterhin auf
   `TASK`; `owner_override` wird verworfen. `isaac.motherduck_execute` ist
   `scope=write` und braucht `ISAAC_MCP_ALLOW_WRITE=1` — doppelt gesichert im
   Client (`MotherDuckMCPClient.check_tool_policy`). Das Flag gilt global für
   alle schreibenden Isaac-MCP-Tools; `ISAAC_MCP_ALLOWED_TOOLS` begrenzt die
   eingehende Oberfläche.
3. Antworten sind Result-Contract-konform (`ok`, `output`, `error`, `metadata`).
   Leere, falsch zugeordnete oder unvollständige JSON-RPC-/Tool-Antworten
   werden als `motherduck_response_error:…` abgelehnt.
4. Jeder Aufruf wird in `AuditLog` als `MotherDuck / tool_call` protokolliert
   (nur Toolname, Datenbankname, `ok` — keine SQL-Inhalte, kein Token). Das gilt
   auch für frühe Ablehnungen, z. B. fehlenden Token oder fehlende Datenbank.
5. Ausgabe und Transport sind begrenzt (`ISAAC_MOTHERDUCK_MAX_ROWS`,
   `ISAAC_MOTHERDUCK_MAX_CHARS`, `ISAAC_MOTHERDUCK_MAX_RESPONSE_BYTES`),
   Timeout ist gesetzt. Redirects werden nicht verfolgt und als HTTP-Fehler
   gemeldet. Fehler werden bereinigt: das Token wird vor dem Kürzen aus
   Fehlermeldungen entfernt (`redact_secret`). Mehrere Textblöcke werden
   zusammengeführt; Kürzungen setzen `truncated`.

## Tests

```bash
ISAAC_DISABLE_VECTOR_MEMORY=1 python3 -m unittest tests/test_motherduck_mcp.py
```

Alle Tests nutzen gemocktes HTTP (`MotherDuckMCPClient(opener=…)`), kein
echtes Netz. Abgedeckt: `initialize`, `tools/list`, `tools/call` mit JSON- und
SSE-Antwort, Schreib-Tool ohne Freigabe, fehlender Token, Token nicht in
Fehlermeldungen/Logs, Read-only-Guard, Redirects, Antwort-Byte-Limit,
Zeilen-/Textlimit, Truncation-Flags, Textblöcke, Result Contract, Audit und
Registry-/Policy-Einträge.

## Live-Check (lokal, optional)

Mit gesetztem `ISAAC_MOTHERDUCK_TOKEN` in der lokalen `.env`:

```bash
python3 - <<'PY'
from motherduck_mcp import motherduck_list_databases

result = motherduck_list_databases(limit=5)
if result.get("ok"):
    print(result["output"])
else:
    print("error:", result.get("error"))
PY
```

Das Token kommt aus `.env` bzw. der Umgebung. Keinen Tokenwert im Aufruf
überschreiben; ein Inline-Wert hat Vorrang vor `.env`.
