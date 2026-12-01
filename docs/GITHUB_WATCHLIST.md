# GitHub Watchlist für Isaac (bounded)

Kuratierte Auswahl aus OpenLM/GitHub-Scan (2026). Isaac importiert **keine**
Agent-Frameworks wholesale — nur Muster in bestehende Module.

Siehe auch: `docs/OPEN_SOURCE_PATTERNS.md`, `docs/LOCAL_LLM.md`, `docs/OPEN_INTERPRETER.md`.

## Tier A — Nutzen (Infra / schon da / härten)

| Projekt | Rolle | Isaac-Status |
|---------|-------|--------------|
| [vLLM](https://github.com/vllm-project/vllm) | Lokales GPU-Serving | Ops: `ACTIVE_PROVIDER=local` |
| [SGLang](https://github.com/sgl-project/sglang) | Alternative zu vLLM | Ops: ein Backend reicht |
| [Mem0](https://github.com/mem0ai/mem0) | Memory-Layer | Adapter vorhanden (default OFF) |
| [Cognee](https://github.com/topoteretes/cognee) | Graph-Memory | Adapter vorhanden |
| [Letta](https://github.com/letta-ai/letta) | Companion + Memory-Ideen | `letta:` Companion |
| [Graphiti](https://github.com/getzep/graphiti) | Temporal facts | **Muster umgesetzt**: `goal_latest` > `goal_progress`, demote on update |
| [Hermes Agent](https://github.com/NousResearch/hermes-agent) | Tool-Schema / computer-use | `hermes_compat` + eigene Module |
| [browser-use](https://github.com/browser-use/browser-use) | Browser-Robustheit | **Muster in `browser.py`**: `_safe_goto`, page-alive, action-retry (kein Package) |
| [Agent_Memory_Techniques](https://github.com/NirDiamant/Agent_Memory_Techniques) | Lern-Notebooks | lesen, nicht installieren |
| [DSPy](https://github.com/stanfordnlp/dspy) | Declarative Prompt Optimization | **Muster nativ**: Eval-driven Prompt-Refinement in `learning_engine` & `runtime_settings.json` |

### Scan 2026-11-30 (Memory-/Skill-Infrastruktur)

| Projekt | Rolle | Isaac-Status |
|---------|-------|--------------|
| [OpenViking](https://github.com/volcengine/OpenViking) | Kontext-Dateisystem für Memory + Skills | Muster notiert (scoped retrieval) |
| [ECC](https://github.com/affaan-m/ECC) | Agent-Harness: Skills/Instincts/Memory/Security | nur Ideen, kein Harness |
| [memorix](https://github.com/AVIDS2/memorix) | Cross-Agent-Memory via MCP | Muster: bounded Workset |
| [MLPal Memory](https://github.com/mlpal-ai/mlpal-memory) | bi-temporale, belegte Fakten | Follow-up `as_of` |
| [agent-memory-lab/agent-memory](https://github.com/agent-memory-lab/agent-memory) | evidenzbasierte Fakten, zero-dep Kern | bestätigt Provenienz-Richtung |
| [AgentMemory](https://github.com/AndrewMoryakov/AgentMemory) | Operation-Registry → CLI/HTTP/MCP | Muster notiert |
| [mcp-engram-memory](https://github.com/wyckit/mcp-engram-memory) | Tool-Profile, lokale kognitive Memory | Muster: Tool-Profile |
| [MemoryOS](https://github.com/BAI-LAB/MemoryOS) | hierarchische Memory-Verwaltung | **nicht übernehmen** (zweiter Stack) |
| [mnemos](https://github.com/ncz-os/mnemos) · [MemMachine](https://github.com/MemMachine/MemMachine) | Memory-OS/Runtime | **nicht übernehmen** (Runtime-Ersatz) |
| [ai-memory](https://github.com/akitaonrails/ai-memory) | git-backierte Markdown-Wiki | **nicht übernehmen** |

### Scan 2026-12-01 (Memory-Provenienz, Skills-Spec, Tool-Budget)

Details und Entscheidungen: `docs/OSS_LANDSCAPE_2026-12-01.md`.

| Projekt / Quelle | Rolle | Isaac-Status |
|------------------|-------|--------------|
| [Hindsight](https://github.com/vectorize-io/hindsight) | Memory mit `reflect` | beobachten |
| [Memstem](https://github.com/Memstem/memstem) | Markdown-kanonisch, Hybrid-RRF | Muster notiert |
| [Memro](https://github.com/memrohq/memro) | typisierte Memories, Konflikt-Auflösung | Muster notiert |
| [MLPal Memory](https://github.com/mlpal-ai/mlpal-memory) | bi-temporal + Provenienz | beobachten |
| [Agent Skills Spec](https://agentskills.io/specification) | SKILL.md-Frontmatter | `skills.py` konform (ohne `allowed-tools`) |
| [MCP Skills Extension](https://skills.extensions.modelcontextprotocol.io/) | Skills über MCP | `resource://skills` vorhanden |
| [LiteLLM Reliability](https://docs.litellm.ai/docs/proxy/reliability) | `context_window_fallbacks` | Kandidat für `relay.py` |
| [MCP Tool Design (AWS)](https://aws.amazon.com/blogs/machine-learning/mcp-tool-design-practical-approaches-and-tradeoffs/) | ≤8 Parameter, Lazy-Discovery | Bundles bleiben das Mittel |

Details und Papers: `docs/INFRASTRUCTURE_2026-11-30.md`.
Deklarative Skills: `docs/SKILLS.md`. 30-min-Kadenz: `docs/RESEARCH_WATCH.md`.

## Tier B — Goal-Autonomie (Muster — S0–S4 umgesetzt)

| Projekt | Übernommenes Muster |
|---------|---------------------|
| [goal-driven](https://github.com/lidangzzz/goal-driven) | Stop-Kriterien, Subgoal-Gates, Verification |
| [autogoals](https://github.com/ozankasikci/autogoals) | Goal-as-contract, kein freier Loop |

Umsetzung: `goal_store` / `motivation` / `goal_inquiry` / `goal_digest` — kein Import der Repos.

## Tier C — Companion only (expliziter Prefix)

| Projekt | Isaac |
|---------|--------|
| Open Interpreter (Codex harness) | `oi:` / `interpreter:` |
| Cline / OpenCode / Goose | **nicht** einbauen (redundant zu OI) |
| [Aider](https://github.com/Aider-AI/aider) | **Muster nativ** (`repo_map`, `code_edit`, `git_ops`) — kein Package |

## Tier D — Beobachten, nicht installieren

| Projekt | Warum nur lesen |
|---------|-----------------|
| [OpenClaw](https://github.com/openclaw/openclaw) | Zweiter Kernel — **nicht** installieren |
| NEOTH / Aivyx | Consent-tools / audit Ideen |

### OpenClaw — übernommene *Ideen* (kein Runtime)

1. **Session-Flush / Digest:** gebündelte Owner-Updates statt Event-Spam → `goal_digest.py`
2. **Channel-Gates:** riskante Aktionen brauchen Policy → Constitution + Privilege (bereits)
3. **Memory-Compaction:** „current“ vs Archiv → `goal_latest` vs demoted `goal_progress`

### Hermes — übernommene *Ideen* (kein Runtime)

1. **Tool-Schema mit Permissions** → `hermes_compat` + `tool_policy`
2. **Computer-use getrennt vom Chat** → `computer_use` + Strategy `allow_tools`
3. **Multi-layer memory labels** → typed facts/directives/procedures, keine Runtime-Übernahme

## Tier E — Anti-Liste

CrewAI, AutoGPT, LangGraph wholesale, Ray, DeepSpeed, Megatron, verl,
Mem0/Zep Cloud als Default, Companion-Theater, MCP-Subagent-Expansion,
OpenClaw/Hermes/Cline als Orchestrator.

**Drive-Patch-Pakete / Parallel-Roadmaps** (IsaacNew-main Folder, Juli 2026):  
`task_state_machine.py`, `trace_otel.py` (eigene Trace-Typen), Isaac-Lab-Mocks,
Vector-Pipeline-Doppelpfade, `MASTER_UNIFIED_ROADMAP_*` v1–v4 als aktive Phase —  
**nicht importieren.** Begründung: `docs/DRIVE_PATCH_REVIEW_2026-07-24.md`.

## Tier R — Research only (nicht auf main ohne Owner-Freigabe)

| Thema | Quellen | Isaac-Haltung |
|-------|---------|----------------|
| SNN / snnTorch / SpikingJelly / BrainCog | Drive *Gehirnähnliche Architektur* PDFs | Isolierter Branch + Flag; kein Default-Dependency |
| WBE / Dendritic planners | Research Brief | Sandbox-Notiz, kein Produktionspfad |
| Neuromorphic Event Loop (Lava/Rockpool) | Master Brain Roadmap | Nicht Executor-Replace |

Kanonische Einordnung: `docs/MASTER_ROADMAP_ISAAC_v5_2026-07-24.md` Track **R**.

## Status

Goal-Autonomie S0–S4 **DONE** (2026-07-18): Store, Motivation, Inquiry/Research, Digest, Temporal Facts — siehe `06_goal_autonomy_checklist.txt`.  
Master-Roadmap v5 + Eval-Harness **96/96** (2026-07-24).  
Browser-use wholesale: **deferred** bis konkreter Defekt.
