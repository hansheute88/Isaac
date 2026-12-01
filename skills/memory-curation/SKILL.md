---
name: memory-curation
description: Fakten, Direktiven und Prozeduren prüfen, veraltete Einträge ablösen und Gedächtnisnutzung messbar halten, ohne die Retrieval-Pipeline zu duplizieren.
version: 1
intents: [chat, research, plan]
triggers: [gedächtnis, memory, fakt, fakt, veraltet, widerspruch, konsolidieren, vergessen, retrieval]
tools: []
memory: [facts, directives, procedures]
---

# Memory Curation

## Wann
Wenn Erinnerungen widersprüchlich wirken, Fakten veraltet sind oder der Owner
fragt, ob Isaac sein Gedächtnis überhaupt nutzt.

## Ablauf
1. **Lesen, nicht raten:** `memory.search_facts(query)`,
   `memory.get_fact_record(key)`, `memory.list_procedures()`.
2. **Provenienz prüfen:** jeder Fakt liefert `provenance`
   (`source`/`agent`/`tool`/`session`, bei Altbeständen `origin=legacy`),
   `validity` (`valid_from`, `valid_until`, `expired`) und `stale`.
   Ohne Quelle bleibt ein Eintrag Beobachtung, kein Fakt.
3. **Zeitgültigkeit beachten:** `stale=true` heißt abgelaufen — der Wert steht
   im Retrieval-Kontext als `[ABGELAUFEN]` und wird ans Ende sortiert, gilt
   also nie stillschweigend als aktuell. `get_fact(key, include_stale=False)`
   blendet ihn ganz aus.
4. **Widerspruch markieren, nicht überschreiben:** `set_fact(...)` legt bei
   abweichendem Wert einen Eintrag in `fact_conflicts` an (alter + neuer Wert
   mit Zeitstempel, `status=open`); Lese-APIs zeigen `conflict.older` /
   `conflict.newer`. `list_fact_conflicts(key)` listet die Historie,
   `resolve_fact_conflict(key, keep="old"|"new")` entscheidet bewusst.
   Eine Owner-Quelle (`source="owner"`) löst offene Konflikte auf.
   Schreiben: `set_fact(key, value, source=…, agent=…, tool=…, session=…,
   valid_until=…)`.
5. **Nutzung messen:** `python3 -m memory_usage --days 7` zeigt Retrievals,
   leere Treffer, Blockverteilung und Extern-Anteil. Hohe `empty_rate` heißt
   Query-/Indexproblem, nicht „Gedächtnis leer".
6. **Prozeduren pflegen:** degradierte Prozeduren (`degraded=true`) zuerst
   prüfen; erst danach neue Prozedur anlegen.

## Guardrails
- Kein zweiter Retrieval-Pfad neben `build_retrieval_context()`.
- Keine Rohgespräche als Fakten speichern.
- Keine Schema-Migration ohne explizite Owner-Freigabe (die Spalten für
  Provenienz/Zeitgültigkeit sind additive Migrationen in `init_db`).

## Verifikation
- Vor/nach: `memory_usage.snapshot()` und ein Retrieval-Testfall.
- Widerspruch ist danach als Historie sichtbar (`list_fact_conflicts`),
  nicht verschwunden.
- `ISAAC_DISABLE_VECTOR_MEMORY=1` ändert daran nichts: Provenienz,
  Zeitgültigkeit und Konflikte kommen aus SQLite, nicht aus Vektoren.
- Tests: `tests_memory_provenance_and_fallback.py`.
