# Isaac Skills (deklarativ)

**Stand:** 2026-11-30 · Modul: `skills.py` · Verzeichnis: `skills/`

Skills sind **prozedurales Wissen als Datei**, im offenen `SKILL.md`-Format
(Frontmatter + Body). Sie sagen, *wie* ein wiederkehrender Ablauf gut
gemacht wird — nicht, *was* Isaac darf.

## Architekturgrenze

| Frage | Antwort |
|-------|---------|
| Gibt ein Skill Tool-Rechte? | **Nein.** `strategy.allow_tools` + `tool_policy` bleiben autoritativ. |
| Führt ein Skill Code aus? | **Nein.** Es ist Text. |
| Schreibt ein Skill Gedächtnis? | **Nein.** Lernen bleibt in den bestehenden bounded Pfaden. |
| Wo landet ein Skill im Prompt? | Nur als Metadaten-Block `[available_skills]` (≤ 900 Zeichen). |
| Wie liest man den Body? | Auf Anfrage: `isaac.skills` (MCP) oder `skills/<name>/SKILL.md`. |

Das ist **progressive disclosure**: billiger Index im Kontext, teurer Body nur
bei Bedarf. Es entsteht kein zweiter Router und kein zweiter Executor.

## Format

```markdown
---
name: research-watch          # ^[a-z0-9][a-z0-9-]{1,63}$, == Verzeichnisname
description: Ein Satz, wann der Skill hilft (≤ 500 Zeichen)
version: 1
intents: [research, search]   # chat|search|research|code|file|plan
triggers: [arxiv, paper, forum]
tools: [catalog_public_arxiv_search]   # Hinweis, keine Freigabe
memory: [facts, procedures]            # welche Memory-Typen relevant sind
---

# Titel
## Wann · ## Ablauf · ## Guardrails · ## Verifikation
```

Unterstützt wird bewusst nur eine YAML-Teilmenge: `key: value`, Inline-Listen
(`[a, b]`) und Block-Listen (`- item`). Keine PyYAML-Abhängigkeit.

## Auswahl

`SkillRegistry.select(query, intent=…)` bewertet:

- Begriffstreffer gegen `name`, `description`, `triggers` (+1 je Treffer)
- Intent-Treffer (+1.5), aber **nur** wenn mindestens ein Begriff passt
- expliziter Skill-Name in der Anfrage (+2)

Deterministisch sortiert, maximal 2 Skills im Prompt. Kein Treffer → kein Block.

## API

```python
from skills import get_skill_registry

reg = get_skill_registry()
reg.list_skills()                 # Metadaten
reg.get("research-watch").full()  # inkl. Body
reg.select("neue arxiv papers", intent="research")
reg.context_block("arxiv papers", intent="research")
reg.validation_errors()           # defekte Skills, fail-soft
```

**Env:** `ISAAC_SKILLS=0` deaktiviert den Prompt-Block;
`ISAAC_SKILLS_DIR=/pfad` nutzt ein anderes Verzeichnis.

**MCP:** Resource `resource://skills` (Liste oder `name`), Tool `isaac.skills`
(Privilege `read_memory`, Scope `read`).

## Seed-Skills

| Skill | Zweck |
|-------|-------|
| `research-watch` | 30-Minuten-Recherche, Dedupe, Digest |
| `memory-curation` | Fakten prüfen/ablösen, Nutzung messen |
| `provider-failover` | Ausfall diagnostizieren, kleinster Wechsel |
| `mcp-onboarding` | MCP-Tool/Client governed anbinden |
| `tool-intake` | Neue API in Katalog + Registry aufnehmen |
| `skill-authoring` | Neuen Skill korrekt schreiben |

## Do-NOT

- Skills als versteckte Tool-Freigabe oder Auto-Execute-Pfad
- Secrets, Rohgespräche oder personenbezogene Daten im Body
- Skill-Duplikate statt Erweiterung des bestehenden Skills
- Laden aus nicht-vertrauenswürdigen Verzeichnissen ohne Owner-Freigabe
