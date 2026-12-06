---
name: research-watch
description: Alle 30 Minuten neue Papers, Foren-Threads und Open-Source-Projekte zu Isaac-nahen Themen finden, deduplizieren und als Digest ablegen.
version: 1
intents: [research, search]
triggers: [recherche, research, paper, arxiv, publikation, forum, hackernews, lobsters, openalex, digest, watch]
tools: [catalog_public_arxiv_search, catalog_public_openalex_search, catalog_public_semantic_scholar_search, catalog_public_hackernews_search, catalog_public_lobsters_search, catalog_public_github_repo_search]
memory: [facts, procedures]
---

# Research Watch

## Wann
Wenn der Owner neue Forschung, Debatten oder „must-have Code" zu Agenten-
Gedächtnis, Tool-Nutzung, MCP, Providern oder lokalen KI-Systemen will.
Der Runner ist `scripts/research_watch.py`; Isaac selbst startet **keine**
ungebundene Background-Schleife.

## Ablauf
1. `python3 scripts/research_watch.py --once` ausführen (oder `--loop` für
   1800 s). Ausgabe: `research_digests/digest-YYYY-MM-DD.md`
   (CI: Branch `research-watch`, alle 30 Minuten).
2. Nur Einträge übernehmen, die im Digest als **neu** markiert sind; die
   Dedupe-IDs stehen als `<!-- id:… -->` in den bestehenden Digests.
3. Jede Quelle einzeln behandeln. Fällt eine Quelle aus (429/Timeout), im
   Digest als `source_error` vermerken und weitermachen — nie stillschweigend
   „keine Ergebnisse" behaupten.
4. Ergebnisse nach Isaac-Relevanz filtern: Gedächtnis-Typen, Retrieval,
   Tool-Policy, MCP-Sicherheit, Provider-Failover, Evaluation.
5. Übernahme nur als **kleines Muster** in bestehende Module. Keine
   Framework-Imports, kein zweiter Orchestrator.

## Guardrails
- Keine Rohdaten aus Quellen als Fakten speichern. Erst prüfen, dann als
  Fakt mit Quelle und Konfidenz ablegen (`memory.add_fact`).
- Keine automatischen Commits oder PRs aus dem Watch-Lauf.
- Zitationen immer mit URL; Titel allein sind keine Evidenz.

## Verifikation
- Digest existiert und enthält Zeitstempel + Quellenzähler.
- Zweiter Lauf am selben Tag erzeugt keine doppelten Einträge.
