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
2. **Provenienz prüfen:** Quelle, Konfidenz und Zeitstempel vergleichen.
   Ohne Quelle bleibt ein Eintrag Beobachtung, kein Fakt.
3. **Ablösen statt löschen:** neuer Wert mit höherer Konfidenz und Quelle,
   alter Wert wird Historie (temporal priority), nicht überschrieben.
4. **Nutzung messen:** `python3 -m memory_usage --days 7` zeigt Retrievals,
   leere Treffer, Blockverteilung und Extern-Anteil. Hohe `empty_rate` heißt
   Query-/Indexproblem, nicht „Gedächtnis leer".
5. **Prozeduren pflegen:** degradierte Prozeduren (`degraded=true`) zuerst
   prüfen; erst danach neue Prozedur anlegen.

## Guardrails
- Kein zweiter Retrieval-Pfad neben `build_retrieval_context()`.
- Keine Rohgespräche als Fakten speichern.
- Keine Schema-Migration ohne explizite Owner-Freigabe.

## Verifikation
- Vor/nach: `memory_usage.snapshot()` und ein Retrieval-Testfall.
- Widerspruch ist danach als Historie sichtbar, nicht verschwunden.
