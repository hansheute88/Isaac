---
name: skill-authoring
description: Einen neuen SKILL.md für Isaac schreiben: Frontmatter, Auswahl-Trigger, Guardrails, Verifikation — ohne neue Ausführungsrechte.
version: 1
intents: [code, plan]
triggers: [skill, skills, skript, prozedur, anleitung, frontmatter, authoring]
tools: []
memory: [procedures]
---

# Skill Authoring

## Wann
Ein wiederkehrender Ablauf soll als Skill festgehalten werden.

## Ablauf
1. **Verzeichnis:** `skills/<name>/SKILL.md`; `<name>` = `^[a-z0-9][a-z0-9-]{1,63}$`
   und identisch mit dem Verzeichnisnamen.
2. **Frontmatter:** `name`, `description` (≤ 500 Zeichen), `version`,
   `intents` (chat/search/research/code/file/plan), `triggers`, optional
   `tools` (Registry-IDs) und `memory` (facts/directives/procedures).
3. **Body:** Wann · Ablauf (nummeriert) · Guardrails · Verifikation.
   Konkret, kurz, mit echten Modul-/Dateipfaden.
4. **Laden prüfen:** `python3 -c "import skills; print(skills.get_skill_registry().list_skills())"`
   und `validation_errors()` muss leer sein.
5. **Auswahl prüfen:** `get_skill_registry().select("<typische Anfrage>")`
   liefert den Skill; eine unpassende Anfrage liefert ihn nicht.

## Guardrails
- Skills sind Kontext, keine Rechte: keine Tool-Freigabe, keine Ausführung.
- Keine Secrets, keine personenbezogenen Rohdaten im Body.
- Kein Duplikat eines bestehenden Skills — erst erweitern, dann neu anlegen.

## Verifikation
- Kein Validierungsfehler, deterministische Auswahl, Prompt-Block ≤ 900 Zeichen.
