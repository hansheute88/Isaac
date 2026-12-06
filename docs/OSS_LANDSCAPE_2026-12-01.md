# Open-Source-Sichtung für Isaac — 2026-12-01

**Auftrag:** Infrastruktur in **Provider, Skills, Tools, MCP, Gedächtnis/Gedächtnisnutzung**
erweitern, externe Open-Source-Projekte in ähnlicher Richtung sichten, neue
Papers/Debatten/Foren laufend beobachten (30 min).

**Kategorie (SYSTEM_TAXONOMY):** **B** (Infrastruktur) + **E** (Belege/Tests).
Kein Fortschritt der kognitiven Kernel-Fähigkeit (A) wird behauptet — Skills,
Provider-Hinweise und Kataloge bleiben **Kontext**, keine zweite Autorität.

**Methode:** GitHub- und Spezifikationssuche (Memory-Layer, MCP-Memory-Server,
Agent-Skills-Format, Provider-Routing, MCP-Tool-Design), gelesen wurden README,
Spezifikation und Tool-Listen der Projekte. Keine Übernahme von Code; jede Zeile
endet in einer Entscheidung **übernehmen / beobachten / ablehnen**.

---

## 1. Gedächtnis und Gedächtnisnutzung

| Projekt | Kernmuster | Entscheidung | Isaac-Anker |
|---------|-----------|--------------|-------------|
| [Mem0](https://github.com/mem0ai/mem0) | Memory-Layer als Service, Add/Search/Get | **beobachten** (Adapter existiert, default OFF) | `external_memory/`, `ISAAC_MEM0_ENABLED` |
| [Letta](https://github.com/letta-ai/letta) | Memory-Blocks + Companion-Runtime | **ablehnen als Runtime**, Blocks sind umgesetzt | `memory.py` Blocks, `letta:` Prefix |
| [Cognee](https://github.com/topoteretes/cognee) | Graph-Memory (`remember`/`recall`) | **beobachten** (Adapter existiert) | `external_memory/` |
| [Hindsight](https://github.com/vectorize-io/hindsight) | `reflect`-Tool: aus Ergebnissen lernen, nicht nur speichern | **beobachten** | Kandidat: Reflection-Zähler in `memory_usage` |
| [Memstem](https://github.com/Memstem/memstem) | Markdown-kanonisch + SQLite-Index, Pull-Ingestion, BM25+Cosine+RRF | **Muster übernehmen** (Hybrid-Suche), **kein** Service | `memory.py` Retrieval |
| [Memorix](https://github.com/AVIDS2/memorix) | Projekt-Memory via MCP, „bounded workset" | **beobachten** | `memory_usage.snapshot()` zeigt Workset-Größe |
| [localmem-mcp](https://github.com/OpenAgentHQ/localmem-mcp) | Drei Tools (store/search/recall) + `memory_stats`, lokal | **bestätigt** unsere MCP-Reduktion | `isaac.query_memory`, `isaac://memory/usage` |
| [MLPal Memory](https://github.com/mlpal-ai/mlpal-memory) | bi-temporal (valid time + system time), Provenienz, `as_of`-Reads | **übernommen (klein)**: `valid_from`/`valid_until`/`expired` | `facts.validity`, `set_fact(valid_until=…)` |
| [Memro](https://github.com/memrohq/memro) | typisierte Memories (semantic/episodic/procedural/profile) + `resolve_conflict()` | **übernommen (klein)**: Konflikt-Markierung statt Überschreiben | `fact_conflicts`, `resolve_fact_conflict()` |
| [Memory Engine](https://github.com/timescale/memory-engine) | Baum-Pfade + BM25/Cosine/RRF über Postgres | **ablehnen** (Postgres-Stack) | — |
| [mcp-memory-rs](https://github.com/DioNanos/mcp-memory-rs) | jede Schreiboperation versioniert + Backup | **übernommen (klein)**: append-only Konflikt-/Versionshistorie | `fact_conflicts` |
| [agent-memory](https://github.com/kumard3/agent-memory) | „Master context": kurzes Briefing pro Projekt + Session-Handoffs | **beobachten** | `goal_digest`, `build_retrieval_context` |

**Kernbefund:** Der Markt baut gerade zwei Dinge, die Isaac schon hat — typisierte
Memory-Blöcke und einen read-only-MCP-Zugriff — und zwei, die Isaac fehlen:
**Provenienz/Zeitgültigkeit** und **Konflikt-Markierung statt Überschreiben**.
Beides bleibt ein kleiner Folgeschritt in `memory.py`, kein neuer Stack.

---

## 2. Skills (deklaratives Format)

| Quelle | Regel | Isaac-Status |
|--------|-------|--------------|
| [Agent Skills Specification](https://agentskills.io/specification) | `SKILL.md` = YAML-Frontmatter + Markdown; `name` (≤64, `a-z0-9-`, == Verzeichnis), `description` (≤1024), optional `license`, `compatibility`, `metadata`, `allowed-tools` | `skills.py` erfüllt Name/Description/Verzeichnis-Regel; `version`, `intents`, `triggers`, `tools`, `memory` sind Isaac-Erweiterungen |
| [MCP Skills Extension](https://skills.extensions.modelcontextprotocol.io/) | Skills über MCP listen/lesen, Format der Spec | `resource://skills` + `isaac.skills` decken das ab |
| [Agent Plugins 1.0](https://agent-plugins.org/specification) | Skill + MCP-Server als portables Paket | **ablehnen** (kein Paket-Installer, kein Fremd-Runtime) |

**Bewusste Abweichung:** `allowed-tools` übernehmen wir **nicht**. Ein Skill darf
keine Tool-Freigabe transportieren — `strategy.allow_tools` + `tool_policy`
bleiben die einzige Autorität. Die Spec ist hier permissiv („experimental"),
Isaac bleibt strikter.

**Kleiner offener Punkt:** `license` und `compatibility` als optionale
Frontmatter-Felder wären spec-konform und für geteilte Skills nützlich.

---

## 3. Provider und Routing

| Quelle | Muster | Entscheidung |
|--------|--------|--------------|
| [LiteLLM Router](https://docs.litellm.ai/docs/routing) | Weighted Failover **innerhalb** einer Modellgruppe, erst dann Cross-Group | **beobachten**: `relay.py` fällt bereits über Provider-Liste zurück |
| [LiteLLM Reliability](https://docs.litellm.ai/docs/proxy/reliability) | `context_window_fallbacks` — Kontextfenster-Fehler anders behandeln als Rate-Limit | **Kandidat**: Fehlerklasse im Fallback unterscheiden, statt pauschal zu wechseln |
| [LiteLLM Budgets](https://docs.litellm.ai/docs/proxy/users) | Budgets pro Agent/Session, Reservation vor dem Call | **beobachten**: ohne Kostenzähler nicht sinnvoll |

**Nicht übernommen:** LiteLLM als Proxy/Runtime. `relay.py` bleibt der einzige
LLM-Pfad; der Katalog (`provider_catalog.py`) liefert nur Hinweise.

---

## 4. Tools und MCP

| Quelle | Muster | Entscheidung |
|--------|--------|--------------|
| [MCP Tool Design (AWS)](https://aws.amazon.com/blogs/machine-learning/mcp-tool-design-practical-approaches-and-tradeoffs/) | ≤ ~8 Parameter, Enums für endliche Werte, ungenutzte Felder streichen, Lazy-Discovery-Tool statt immer geladener Masse | **beobachten**: `tool_catalog` + Bundles sind schon gestuft |
| [Tool-Budget nach Workflow-Phase](https://dev.to/alexshev/your-mcp-server-doesnt-need-50-tools-design-a-tool-budget-before-it-eats-your-context-1jfn) | Observe 3–5 Tools, Prepare mehr; Budget pro Phase statt pro Server | **Muster übernehmen**: `research_watch_pack` ist genau so geschnitten |
| [Mercury Agent](https://github.com/ms1963/mercury_agent) | 80+ Tools, Skills, Decision-Engine in einem Harness | **ablehnen** (zweiter Kernel) |

**Befund:** Isaacs 15 MCP-Tools / 10 Resources liegen im empfohlenen Rahmen;
die Gefahr ist nicht die Zahl, sondern **Überlappung der Verben**. Bundles
(`tool_catalog.bundle_catalog_ids`) bleiben das Mittel der Wahl.

---

## 5. Was im Code umgesetzt wurde (zweiter Pass, 2026-12-01)

Kein neuer Stack, keine neue Abhängigkeit — nur Spalten, Migrationen und
Klassifizierung im bestehenden Layer. Tests: `tests_memory_provenance_and_fallback.py`.

| Fähigkeit | Umsetzung | Sichtbar in |
|-----------|-----------|-------------|
| Provenienz | `facts.provenance` (JSON: `source`/`agent`/`tool`/`session`); Altbestände bekommen `origin=legacy` + `valid_from=ts` per Migration in `init_db` | `get_fact_record()`, `search_facts()`, Prompt-Block `[relevant_facts]` (`quelle=…`, `tool=…`, `session=…`) |
| Zeitgültigkeit | `facts.valid_from` / `valid_until`; `validity.expired` + `stale` im Lese-API; abgelaufene Treffer bleiben sichtbar, werden aber markiert (`[ABGELAUFEN]`) und ans Ende sortiert; `get_fact(key, include_stale=False)` blendet sie aus | Retrieval + `format_retrieval_context` |
| Widerspruch | `set_fact` mit abweichendem Wert schreibt append-only nach `fact_conflicts` (alter + neuer Wert, beide Zeitstempel, beide Provenienzen, `status=open`); nichts wird verschmolzen; Owner-Quelle löst auf; `resolve_fact_conflict(key, keep='old'|'new')` entscheidet bewusst | `conflict.older`/`conflict.newer` in Lese-API, `list_fact_conflicts()`, `[KONFLIKT: …]` im Prompt |
| Vektor-Unabhängigkeit | Alles kommt aus SQLite; `ISAAC_DISABLE_VECTOR_MEMORY=1` ist der getestete Zustand | Tests laufen mit deaktiviertem Vektor-Backend |
| Provider-Fallback | `classify_provider_error()` trennt `context_window` / `rate_limit` / `offline` / `other`; Kontextfehler kürzen den Prompt (`shrink_prompt_for_context`) und wiederholen **ohne** Backoff ohne den Provider zu bestrafen, Rate-Limit/Quota backofft (5 s · Versuch) und wechselt danach den Provider | `relay.py`, Audit `context_shrink:*` vs. `backoff:*` |

## 6. Was in diesem Schritt umgesetzt wurde

1. **Fünfte Watch-Quelle: Lobsters** (`scripts/research_watch.py`).
   Kostenlos, kein Key; Lobsters hat **keine** JSON-Suche (`search.json` → 404),
   also wird `newest.json` einmal pro Lauf geholt und lokal nach
   Themenbegriffen gefiltert. Diskussions-URL ist der kanonische Link, der
   Artikel bleibt in `meta.article_url`. Abgedeckt durch drei Tests in
   `tests_infrastructure_expansion.py`.
   Warum: Der Auftrag nennt **Debatten/Foren**; HN allein ist eine Blase,
   Lobsters liefert technische Gegenrede ohne API-Key und ohne Rate-Limit-Risiko.
2. **30-Minuten-Kadenz** als detached Loop (`--loop --interval 1800`), weil
   dieser Host weder `cron` noch `systemd` hat; der Installer nennt seit
   `afb6ced` genau diesen Fallback, statt roh zu scheitern.

## 7. Offene Folgeschritte (nicht in diesem Schritt)

| Schritt | Aufwand | Warum später |
|---------|---------|--------------|
| `source_url` pro Fakt (Beleglink statt nur Quelle) | sehr klein | Provenienz-Schema ist da, Feld wäre additiv |
| `as_of`-Abfrage („was glaubten wir am …“) | klein | braucht Zeitreise über `fact_conflicts` |
| `license`/`compatibility` in Skill-Frontmatter | sehr klein | erst sinnvoll, wenn Skills geteilt werden |
| Kontextfenster-Fehler im Provider-Fallback unterscheiden | klein | braucht Fehlerklassen aus `relay.py` |
| Hybrid-Retrieval (BM25 + Cosine + RRF) | groß | würde den einen Retrieval-Pfad umbauen |

---

## 8. Quellen

- Agent Skills: <https://agentskills.io/specification> · MCP Skills: <https://skills.extensions.modelcontextprotocol.io/> · Agent Plugins: <https://agent-plugins.org/specification>
- Memory-Projekte: <https://github.com/mem0ai/mem0> · <https://github.com/topoteretes/cognee> · <https://github.com/letta-ai/letta> · <https://github.com/vectorize-io/hindsight> · <https://github.com/Memstem/memstem> · <https://github.com/mlpal-ai/mlpal-memory> · <https://github.com/memrohq/memro> · <https://github.com/DioNanos/mcp-memory-rs> · <https://github.com/kumard3/agent-memory>
- Routing/Tools: <https://docs.litellm.ai/docs/routing> · <https://docs.litellm.ai/docs/proxy/reliability> · <https://aws.amazon.com/blogs/machine-learning/mcp-tool-design-practical-approaches-and-tradeoffs/> · <https://dev.to/alexshev/your-mcp-server-doesnt-need-50-tools-design-a-tool-budget-before-it-eats-your-context-1jfn>

Diese Sichtung ist eine Momentaufnahme (2026-12-01). Der Watch-Runner liefert
die Fortsetzung alle 30 Minuten; Übernahme passiert nur über die kleinen
Muster oben, nie durch Installation eines Frameworks.
