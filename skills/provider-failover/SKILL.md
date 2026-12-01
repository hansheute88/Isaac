---
name: provider-failover
description: Provider-Ausfall oder Rate-Limit diagnostizieren, Fallback-Reihenfolge prüfen und den kleinsten sicheren Wechsel durchführen.
version: 1
intents: [plan, chat]
triggers: [provider, relay, fallback, rate limit, 429, timeout, groq, gemini, ollama, openrouter]
tools: []
memory: [facts, procedures]
---

# Provider Failover

## Wann
Relay liefert `[RELAY-FEHLER:…]`, leere Antworten, 429 oder hohe Latenz.

## Ablauf
1. **Status lesen:** `get_config().available_providers` und
   `get_relay().status()` (Circuit Breaker, Cooldown, letzter Fehler).
2. **Ursache trennen:** `relay.classify_provider_error(msg)` liefert die Klasse,
   und der Relay reagiert bewusst unterschiedlich:
   - `context_window` („context_length_exceeded“, „maximum context length“, …):
     Prompt wird per `shrink_prompt_for_context()` gekürzt und **ohne Backoff**
     erneut versucht; kein Provider-Cooldown, denn der Provider ist gesund.
   - `rate_limit` (429, Quota, `RESOURCE_EXHAUSTED`): Backoff (5 s · Versuch,
     max. 20 s) und danach Provider-Wechsel über `ask_with_fallback`.
   - `offline` (Connection refused, „nicht erreichbar“): sofortiger Fehlschlag
     plus Cooldown, kein 3×-Retry.
   - `other`: Backoff-Retry wie bisher.
   Zusätzlich prüfen: Key fehlt / Provider deaktiviert / Loopback auf Free-PaaS
   / Modellname ungültig. `provider_catalog.get_provider_capability(pid)`
   nennt `key_env` und Docs.
3. **Passenden Ersatz wählen:** `provider_catalog.recommend_providers(skills=[…],
   available=…, free_only=…)` als Hinweis; Strategy entscheidet.
4. **Kleinster Eingriff:** `ACTIVE_PROVIDER` oder Dashboard-Provider ändern,
   `get_relay().refresh_provider_config()`; keine Code-Änderung nötig.
5. **Bestätigen:** eine echte Chat-Anfrage + `relay.status()`.

## Guardrails
- Keine Keys in Logs, Commits, Chat oder Tool-Argumente.
- `free_only_providers` nicht abschalten, um einen Paid-Provider zu erzwingen.
- Kein zweiter Router; `strategy.allow_provider_switch` bleibt autoritativ.

## Verifikation
- Antwort kommt vom erwarteten Provider, Health-Zähler steigt, keine
  Wiederholungsfehler im Audit.
- Audit zeigt die Reaktion: `context_shrink:<provider>` (kein Sleep) vs.
  `backoff:<provider> class=rate_limit`.
- Tests: `tests_memory_provenance_and_fallback.py`
  (`TestProviderErrorClassification`, `TestProviderFallbackReactions`).
