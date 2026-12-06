# Isaac Infrastruktur-Ausbau + Research-Sichtung — 2026-11-30

**Auftrag:** Infrastruktur erweitern in **Provider, Skills, Tools, MCP,
Gedächtnis/Gedächtnisnutzung**; externe Open-Source-Projekte in ähnlicher
Richtung sichten; ab heute laufend Papers/Debatten/Foren beobachten (30 min).

**Kategorie (SYSTEM_TAXONOMY):** überwiegend **B** (Infrastruktur) und
**C** (Observability); **kein** Fortschritt der kognitiven Kernel-Fähigkeit
(A) wird hier behauptet. Die Kernel-Pipeline
`classify → retrieve → strategy → task → execute → evaluate → memory`
bleibt unverändert; Skills und Provider-Hinweise sind **Kontext**, keine
zweite Autorität.

---

## 1. Ergebnis in Zahlen

| Bereich | Vorher | Nachher | Ort |
|---------|--------|---------|-----|
| Provider | 12 | **16** (+cerebras, deepseek, xai, nvidia) | `config.py` |
| Provider-Capabilities | — | **16** Einträge + Empfehlungsfunktion | `provider_catalog.py` (neu) |
| Skills | Modell-Routing-Profile (`ki_skills`) + Metadaten-Stub | **6 deklarative SKILL.md** + Registry + Prompt-Block | `skills.py` (neu), `skills/` |
| Tool-Katalog | 22 | **27** (+arXiv, OpenAlex, Semantic Scholar, HN, Lobsters) | `tool_catalog.py` |
| Tool-Bundles | 6 | **7** (`research_watch_pack`) | `tool_catalog.py` |
| MCP-Tools | 14 | **15** (`isaac.skills`) | `mcp_registry.py` |
| MCP-Resources | 7 | **10** (skills, providers, memory/usage) | `mcp_registry.py` |
| Gedächtnisnutzung | nicht messbar | JSONL-Zähler + Snapshot + MCP-Resource | `memory_usage.py` (neu) |
| 30-min-Recherche | — | Runner + Cron-Workflow + Digests | `scripts/research_watch.py`, `.github/workflows/research-watch.yml` |

---

## 2. Provider

### Was gebaut wurde

- **Vier neue OpenAI-kompatible Provider** in `_provider_defaults_from_env()`:
  `cerebras`, `deepseek`, `xai`, `nvidia`. Alle Key-gated (ohne Key
  `available=False`), Modell/URL per Env überschreibbar.
- **`provider_catalog.py`**: read-only Capability-Katalog für alle 16 Provider
  (Typ, lokal/free, `key_env`, Docs-URL, Stärken in denselben Kategorien wie
  `ki_skills`). Funktionen:
  - `get_provider_capability(pid)` · `list_provider_capabilities()`
  - `recommend_providers(skills=[…], available=…, free_only=…)` — reiner Hinweis
  - `catalog_snapshot(configured)` — Config + Katalog zusammengeführt
  - `missing_catalog_entries()` — Drift-Guard (Test erzwingt Vollständigkeit)
- **Free-Set** erweitert (`cerebras`, `nvidia`), damit `free_only_providers`
  korrekt filtert.

### Architekturgrenze

Der Katalog **routet nicht**. `relay.py` führt aus, `strategy` entscheidet,
`config.py` besitzt die Provider-Definitionen. Es entsteht keine zweite
Provider-Autorität.

### Nicht gemacht

Kein automatisches Key-Onboarding, keine Modell-Auto-Discovery, kein
Provider-SDK. Modellnamen bleiben Env-Sache (ändern sich häufig).

---

## 3. Skills

### Was gebaut wurde

- **`skills.py`**: Registry über `skills/*/SKILL.md` (offenes Format:
  Frontmatter + Body). Eigener YAML-Teilparser (kein PyYAML).
  - `list_skills()` / `get(name)` / `select(query, intent)` / `context_block()`
  - `validation_errors()` — defekte Skills werden übersprungen, nie Crash
  - Namensregel, Größenlimits, Verzeichnis==Name, Duplikat-Erkennung
- **Sechs Seed-Skills**: `research-watch`, `memory-curation`,
  `provider-failover`, `mcp-onboarding`, `tool-intake`, `skill-authoring`.
- **Prompt-Seam:** `RetrievalContext.skill_context` + `build_skill_context()`;
  `format_retrieval_context()` hängt `[available_skills]` an — **max. 2 Skills,
  ≤ 900 Zeichen, nur Metadaten**. Bodies werden auf Anfrage gelesen.

### Warum progressiv

Ein Index im Prompt kostet ~100 Token; ein Body 1–3k. Deshalb: Metadaten immer,
Body nur bei Bedarf (`isaac.skills` oder Datei). Kein Skill kann Tool-Rechte
erzeugen — `strategy.allow_tools` + `tool_policy` bleiben autoritativ.

### Nicht gemacht

Kein Skill-Executor, kein automatisches Lernen neuer Skills, keine
Skill-Ausführung aus Chat. `ISAAC_SKILLS=0` schaltet den Block ab.

---

## 4. Tools

### Was gebaut wurde

- **5 Research-Feeds** im Katalog: `public_arxiv_search`,
  `public_openalex_search`, `public_semantic_scholar_search`,
  `public_hackernews_search`, `public_lobsters_search` — alle offizielle,
  dokumentierte JSON/Atom-Endpunkte, `register_only`, Trust 60–68.
- **`research_watch_pack`**: arXiv, OpenAlex, Semantic Scholar, HN, Lobsters,
  Crossref, PubMed, GitHub — ein Bundle für den 30-min-Lauf.
- **`tool_runtime._build_tool_url`**: neues optionales
  `metadata.query_format` (z. B. `all:{query}` für arXiv). Rückwärtskompatibel;
  ohne Format bleibt der bisherige Query-Bau.

### Grenzen

Semantic Scholar ist ohne Key fast immer 429 → opt-in. Lobsters-Schema ist
nicht versioniert; Fehler werden pro Quelle isoliert und im Digest gemeldet.

---

## 5. MCP

### Was gebaut wurde (read-only Observability, kein Subagent)

| Neu | Typ | Privilege | Zweck |
|-----|-----|-----------|-------|
| `isaac.skills` | Tool | `read_memory` | Skill-Liste oder ein Skill vollständig |
| `resource://skills` | Resource | `read_memory` | Metadaten + Validierungsfehler |
| `isaac://providers` | Resource | `read_memory` | Config + Capability-Katalog (ohne Keys) |
| `isaac://memory/usage` | Resource | `read_memory` | Nutzungszähler, keine Inhalte, kein Host-Pfad |

Zusätzlich: `isaac_mcp.TOOL_POLICIES["isaac.skills"] = read` (Exposure-Policy),
`MCP_TOOL_PRIVILEGES`/`MCP_RESOURCE_PRIVILEGES` erweitert,
`evals/mcp_eval.py` Inventar aktualisiert.

### Unverändert

Remote-Caller bleiben `TASK`, Owner-Override wird verworfen, ohne
`ISAAC_MCP_API_KEY` nur Loopback, Writes nur mit `ISAAC_MCP_ALLOW_WRITE=1`.
Kein MCP-Subagent, kein Multi-Agent-Handoff, kein SDK als Kernel-Ersatz.

---

## 6. Gedächtnis / Gedächtnisnutzung

### Was gebaut wurde

`memory_usage.py` beantwortet „wird das Gedächtnis genutzt?" ohne
Memory-Interna anzufassen:

- **pro Retrieval**: Zähler je Blocktyp, `block_total`, `semantic_chars`,
  `external_memory`-Anteil, `skill_hints`, `intent`, `interaction_class`,
  **Query-Hash (SHA-256, 12 Zeichen)** — nie der Rohtext
- **Speicher**: append-only `data/memory_usage.jsonl`, Rotation bei 1 MiB
- **`snapshot(days)`**: Retrievals, `empty_rate`, Ø Blöcke, Block-Summen,
  Verteilung nach Intent, letzter Zeitstempel
- **Hook**: genau ein Aufruf am Ende von `build_retrieval_context()`, fail-soft
- **Zugriff**: `python3 -m memory_usage --days 7` und MCP-Resource
- **Abschaltbar**: `ISAAC_MEMORY_USAGE=0`

### Architekturgrenze

Kein zweiter Retrieval-Pfad, keine Schema-Migration, kein Schreiben in
`facts`/`directives`. Reine Beobachtung (BLAU-adjacent, Kategorie C).

---

## 7. 30-Minuten-Recherche

- **Runner** `scripts/research_watch.py` (stdlib, keine LLM-Kosten):
  arXiv (Atom), OpenAlex, Hacker News (Algolia), GitHub Search, optional
  Semantic Scholar (`S2_API_KEY`). Pro Quelle/ Thema isolierte Fehler.
- **Dedupe** über `<!-- id:source:id -->`-Marker in den Digests — kein
  separater State, funktioniert auf frischem CI-Checkout.
- **Workflow** `research-watch.yml`: Cron `*/30 * * * *`, schreibt auf Branch
  `research-watch`, nie auf `main`, committet nur bei Änderungen.
- **Erster echter Lauf (2026-11-30, 03:51 UTC):** 25 neue Einträge,
  6 Quellenfehler (Semantic Scholar 429), 28,3 s. Nach OpenAlex-Fix:
  17 neue OpenAlex-Einträge, 0 Fehler, 17,2 s. Zweiter Lauf meldete keine
  Duplikate erneut.
- **Grenze:** Der Agent kann sich nicht selbst alle 30 Minuten wecken; die
  Kadenz liefert der GitHub-Cron. Ohne aktivierten Workflow läuft nichts
  automatisch. Details: `docs/RESEARCH_WATCH.md`.

---

## 8. Open-Source-Landschaft (Sichtung, keine Tiefenprüfung)

Bewertung entlang `docs/OPEN_SOURCE_PATTERNS.md`: klein, testbar, keine
Framework-Übernahme, keine zweite Autorität.

| Projekt | Idee | Entscheidung |
|---------|------|--------------|
| [OpenViking](https://github.com/volcengine/OpenViking) | Kontext als Dateisystem (`viking://`) für Memory + Skills, scoped Suche | **Muster notiert** (scoped retrieval); kein Import |
| [ECC](https://github.com/affaan-m/ECC) | Agent-Harness mit Skills/Instincts/Memory/Security | **nur Ideen**; Harness ersetzt Isaacs Kernel nicht |
| [memorix](https://github.com/AVIDS2/memorix) | Cross-Agent-Memory via MCP, Workset + Receipts | **Muster:** bounded Workset; keine Übernahme |
| [MLPal Memory](https://github.com/mlpal-ai/mlpal-memory) | bi-temporale, belegte Fakten; `as_of`-Reads, Supersession | **Follow-up:** `as_of` für `epistemic_memories` |
| [agent-memory-lab/agent-memory](https://github.com/agent-memory-lab/agent-memory) | evidenzbasierte Fakten, zero-dependency Kern, MemoryBundle | **bestätigt** Isaacs Provenienz-Richtung; Follow-up Repair |
| [AgentMemory](https://github.com/AndrewMoryakov/AgentMemory) | 14 Operationen einmal definiert → CLI/HTTP/MCP | **Muster:** Operation-Registry; Katalog/Registry teils doppelt |
| [mcp-engram-memory](https://github.com/wyckit/mcp-engram-memory) | Tool-Profile (minimal/standard), lokale kognitive Memory | **Muster:** Tool-Profile für MCP-Oberfläche |
| [MemoryOS](https://github.com/BAI-LAB/MemoryOS) | hierarchische Speicherverwaltung (EMNLP 2025) | **nicht übernehmen** (zweiter Memory-Stack) |
| [mnemos](https://github.com/ncz-os/mnemos) / [MemMachine](https://github.com/MemMachine/MemMachine) | Memory-OS/Runtime mit MCP | **nicht übernehmen** (Runtime-Ersatz) |
| [ai-memory](https://github.com/akitaonrails/ai-memory) | git-backierte Markdown-Wiki als Source of Truth | **nicht übernehmen**; Digest-Idee bereits abgedeckt |
| Bereits integriert | Letta, Mem0, Cognee, Graphiti-Muster, Aider-Muster | unverändert (Adapter default OFF) |

---

## 9. Wissenschaftliche Sichtung (Papers/Preprints)

| Arbeit | Kernergebnis | Isaac-Entscheidung |
|--------|--------------|--------------------|
| [MemoryAgentBench](https://arxiv.org/abs/2507.05257) | Vier Memory-Kompetenzen: Retrieval, Test-Time-Learning, Long-Range, selektives Vergessen | **Follow-up:** Eval-Suite, die diese vier trennt |
| [LongMemEval-V2](https://arxiv.org/abs/2605.12493) | Umgebungs-Erfahrung statt nur Nutzerhistorie | beobachten; Isaac hat Ziel-/Prozedur-Memory |
| [Memory in the Age of AI Agents](https://arxiv.org/abs/2512.13564) | Taxonomie: token/parametrisch/latent; faktisch/experientiell/working | **bestätigt** Isaacs typisierte Blöcke; keine Architekturänderung |
| [Can LLM Agents Organize Their Own Memory?](https://arxiv.org/abs/2611.11929) | Selbstorganisation schlägt flache Baselines, aber Writer/Reader-Symbiose nötig | **defer** (kein autonomes Memory-Rewrite) |
| [ERSkill](https://arxiv.org/abs/2608.12720) | Retrieval-Verhalten als erlernbare Skills, Router wählt Strategie | **Follow-up:** Retrieval-Skill-Router erst nach Eval |
| [MIRIX-2.0](https://arxiv.org/abs/2611.12068) | sechs typisierte Memory-Agenten, stark auf LoCoMo/LongMemEval | **nicht übernehmen** (Multi-Agent-Memory) |
| [MEMTIER](https://www.mdpi.com/1999-4893/19/7/607) | zweistufige epi-/semantische Schicht; Engpass ist, welche Evidenz den Reader erreicht | **bestätigt** Fokus auf Retrieval-Auswahl, nicht Speichermenge |
| [Mem2ActBench](https://aclanthology.org/2026.acl-long.370) | Memory muss Tool-Auswahl und -Parameter grounden, nicht nur Fakten liefern | **Follow-up:** Memory→Tool-Grounding-Eval |
| [EvoMemBench](https://arxiv.org/abs/2605.18421) | Memory über In-Episode/Cross-Episode und Wissen/Ausführung | beobachten |
| [Safe Resemblance, Silent Propagation](https://arxiv.org/abs/2611.21520) | Textähnlichkeits-Guardrails erkennen weitergereichte Injection nicht zuverlässig | **bestätigt** Isaacs Boundary-Gates (Privilege/Constitution) statt Textfilter |
| [MAP: Remapping Runtime Intent in DB-backed MCP](https://arxiv.org/abs/2611.35948) | DB kann Credential prüfen, aber nicht Rollenkonformität der Operation | **bestätigt** MCP-Exposure-Policy + `TASK`-Klemmung |
| [TIMA](https://arxiv.org/abs/2611.35707) | Test-Time-Internisierung von Erfahrung in latentes Memory | **Research only**, kein Produktionspfad |
| [Memory Descendant Repair](https://arxiv.org/abs/2611.35443) | Korrigierte Quellen lassen abgeleitete Schlüsse stale zurück | **Follow-up:** Lineage/Stale-Marking |
| [StockASkill](https://arxiv.org/abs/2611.09528) | lokaler „AgentSkill" als paketierte Prozedur | **bestätigt** SKILL.md-Richtung (lokal, deklarativ) |

**Haltung:** Eine Sichtung ist keine Validierung. Übernommen wurde nur, was als
kleines Muster in bestehende Module passt und testbar ist. Alles andere ist
notiert, nicht gebaut.

---

## 10. Follow-ups (bounded, priorisiert)

1. **`as_of`-Reads** für `epistemic_memories` (bi-temporal, MLPal/Graphiti):
   „Was glaubten wir am Datum X?" — nutzt vorhandene `validity_start/end`.
2. **Stale-Descendant-Marking**: korrigierter Fakt markiert abgeleitete
   Resultate als `stale` (arXiv 2611.35443), ohne Auto-Rewrite.
3. **Memory-Kompetenz-Eval** in `evals/`: vier Achsen aus MemoryAgentBench,
   plus Memory→Tool-Grounding (Mem2ActBench).
4. **Retrieval-Skill-Router** (ERSkill) erst nach Eval-Grundlage; Skills
   bleiben deklarativ, Router nur bei messbarem Gewinn.
5. **Tool-Profile für MCP** (minimal/standard) nach Engram-Muster — weniger
   Oberfläche für Remote-Caller.
6. **Scoped Retrieval** (OpenViking): Suche auf Projekt-/Memory-Subtree
   begrenzen, statt flachem Top-k.
7. **Operation-Registry-Konsolidierung**: Katalog-Tool und MCP-Tool teilen
   Definition statt Duplikat.

---

## 11. Validierung (tatsächlich gelaufen)

```bash
python3 -m py_compile config.py memory.py tool_catalog.py tool_runtime.py \
  mcp_registry.py isaac_mcp.py provider_catalog.py skills.py memory_usage.py \
  scripts/research_watch.py tests_infrastructure_expansion.py sanity_check.py   # 0
ISAAC_DISABLE_VECTOR_MEMORY=1 .venv/bin/python -m unittest tests_infrastructure_expansion
  # Ran 27 tests — OK
ISAAC_DISABLE_VECTOR_MEMORY=1 .venv/bin/python -m evals.mcp_eval
  # passed 33 of 33
ISAAC_DISABLE_VECTOR_MEMORY=1 .venv/bin/python -m unittest \
  tests_phase_a_stabilization tests_state_io tests_provider_configuration
  # Ran 267 tests — OK
ISAAC_DISABLE_VECTOR_MEMORY=1 .venv/bin/python sanity_check.py   # Ergebnis: OK
```

Live-Runner: 25 Einträge / 6 Fehler (erster Lauf), danach 17 OpenAlex-Einträge /
0 Fehler; zweiter Lauf ohne Duplikate. Finaler lokaler Lauf (04:05 UTC):
46 neue Einträge, 0 Quellenfehler, Digest + `state.json` geschrieben.

Pipeline-Beweis (Scratch-Repo, echtes Bare-Remote, keine echten Pushes):

```bash
bash scripts/verify_research_watch.sh
# RESEARCH-WATCH SELFTEST: PASSED (29 checks)
```

Belegt: 1 Commit ahead-of-main nur auf `research-watch` (Digest + State, main
SHA unverändert); zweiter Lauf = 0 Commits, sauberer Tree, unveränderter
Digest; gemischter Feed = nur neue Marker; fehlendes Remote/Token = weicher
Fehler (Exit 0, „NOT published" / „PR skipped"). Details: `docs/RESEARCH_WATCH.md`.

**Nicht geprüft:** kein echter LLM-Call gegen die vier neuen Provider (keine
Keys vorhanden), kein Dashboard-Rendering, kein Workflow-Lauf auf GitHub
(Cron muss im Repo aktiv sein).

---

## 12. Nicht angefasst

Kernel-Pipeline und Routing, `executor.py`, Constitution/Privilege, Audit,
Dashboard/UI, Persistenz-Schema, `vector_memory`, external-memory-Adapter,
Companion-Pfade, `main`-Branch. Keine Framework-Imports, keine neuen
Abhängigkeiten (nur stdlib + bereits vorhandene Pakete).
