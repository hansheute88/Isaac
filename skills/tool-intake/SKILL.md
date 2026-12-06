---
name: tool-intake
description: Ein neues externes Tool bewerten, in den Katalog aufnehmen und mit Trust-/Policy-Gates registrieren.
version: 1
intents: [code, research]
triggers: [tool, katalog, catalog, api, registrieren, trust, rate limit, intake]
tools: []
memory: [procedures]
---

# Tool Intake

## Wann
Eine neue API/Quelle soll als Isaac-Tool nutzbar werden.

## Ablauf
1. **Eignung prüfen:** offizielle, dokumentierte, stabile JSON-Schnittstelle?
   Kein Login-Zwang, keine ToS-Verletzung, Rate-Limits bekannt?
2. **Katalogeintrag:** `tool_catalog.LOCAL_TOOL_CATALOG` mit `catalog_id`,
   `kind`, `category`, `query_param`, `priority`, `trust`, `metadata.docs_url`.
   Für Platzhalter-URLs `metadata.query_format` (z. B. `all:{query}`) nutzen.
3. **Bundle:** in ein passendes `TOOL_BUNDLES`-Paket aufnehmen, damit
   `ensure_catalog_tools_registered()` es idempotent registriert.
4. **Policy:** Tool bleibt `register_only`; Ausführung nur über Strategy +
   `tool_policy` + Constitution-Gate.
5. **Test:** Katalog-ID im Bundle auflösbar, URL-Bau korrekt (Query kodiert),
   fehlende Antwort fail-soft.

## Guardrails
- Kein Tool mit Schreib-/Löschwirkung ohne Owner-Freigabe.
- Keine Keys im Katalog; Secrets nur über `secrets_store`.
- Trust-Wert konservativ starten (≤ 60), Erfolge heben ihn langsam.

## Verifikation
- `tool_registry.list_tools()` enthält das Tool genau einmal.
- Ein echter Aufruf liefert JSON oder einen klaren Fehler, keinen Traceback.
