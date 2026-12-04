"""Isaac – Declarative Skill Registry (SKILL.md).

Skills are *procedural knowledge* written as files, in the open
`SKILL.md` convention (frontmatter + body): how to do a recurring task
well, which sources/tools help, and where the guardrails are.

Architecture boundary
---------------------
Skills are **context, not authority**:

  - a skill never grants tool permission; `strategy` + `tool_policy` stay
    authoritative (`tool_runtime` still checks `allow_tools`)
  - a skill never executes code; it is text the kernel may put into the
    prompt (metadata first) or the owner may read in full
  - a skill never writes memory; learning stays in the existing bounded
    paths

Loading is read-only and fail-soft. Broken skills are skipped and reported
by `validation_errors()`, never crash the kernel.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

SKILLS_DIR = Path(
    os.getenv("ISAAC_SKILLS_DIR")
    or (Path(__file__).resolve().parent / "skills")
)

_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,63}$")
_MAX_DESCRIPTION = 500
_MAX_BODY_CHARS = 20_000
_MAX_CONTEXT_CHARS = 900
_DEFAULT_INTENTS = ("chat", "search", "research", "code", "file", "plan")
_ENV_FLAG = "ISAAC_SKILLS"


def skills_enabled() -> bool:
    raw = os.getenv(_ENV_FLAG)
    if raw is None:
        return True
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Skill:
    name: str
    description: str
    body: str
    version: str = "1"
    intents: tuple[str, ...] = ()
    triggers: tuple[str, ...] = ()
    tools: tuple[str, ...] = ()
    memory_types: tuple[str, ...] = ()
    path: str = ""

    def public(self) -> dict[str, Any]:
        """Metadata only — progressive disclosure keeps prompts small."""
        return {
            "name": self.name,
            "description": self.description,
            "version": self.version,
            "intents": list(self.intents),
            "triggers": list(self.triggers),
            "tools": list(self.tools),
            "memory_types": list(self.memory_types),
            "path": self.path,
        }

    def full(self) -> dict[str, Any]:
        data = self.public()
        data["body"] = self.body
        return data

    def terms(self) -> set[str]:
        parts = [self.name, self.description]
        parts.extend(self.triggers)
        return {
            t
            for t in re.findall(r"[a-zäöüß0-9][a-zäöüß0-9_-]{2,}", " ".join(parts).lower())
        }


@dataclass
class SkillValidationError:
    path: str
    error: str

    def as_dict(self) -> dict[str, str]:
        return {"path": self.path, "error": self.error}


def _parse_scalar(raw: str) -> Any:
    value = raw.strip()
    if value.startswith("[") and value.endswith("]"):
        inner = value[1:-1].strip()
        if not inner:
            return []
        return [item.strip().strip("'\"") for item in inner.split(",") if item.strip()]
    return value.strip("'\"")


def parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    """Parse a SKILL.md document into (metadata, body).

    Supports the small YAML subset skills actually need: `key: value`,
    inline lists (`[a, b]`) and block lists (`key:` followed by `- item`).
    No third-party YAML dependency.
    """
    normalized = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    if not normalized.startswith("---"):
        return {}, normalized.strip()
    lines = normalized.split("\n")
    meta: dict[str, Any] = {}
    current_list_key = ""
    end_index = -1
    for index, line in enumerate(lines[1:], start=1):
        if line.strip() == "---":
            end_index = index
            break
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        stripped = line.strip()
        if stripped.startswith("- ") and current_list_key:
            meta.setdefault(current_list_key, [])
            if isinstance(meta[current_list_key], list):
                meta[current_list_key].append(stripped[2:].strip().strip("'\""))
            continue
        if ":" not in stripped:
            continue
        key, raw_value = stripped.split(":", 1)
        key = key.strip().lower()
        raw_value = raw_value.strip()
        if not raw_value:
            current_list_key = key
            meta[key] = []
            continue
        current_list_key = ""
        meta[key] = _parse_scalar(raw_value)
    if end_index < 0:
        return {}, normalized.strip()
    body = "\n".join(lines[end_index + 1 :]).strip()
    return meta, body


def _as_tuple(value: Any) -> tuple[str, ...]:
    if isinstance(value, list):
        return tuple(str(v).strip() for v in value if str(v).strip())
    if isinstance(value, str) and value.strip():
        return tuple(part.strip() for part in value.split(",") if part.strip())
    return ()


def parse_skill(text: str, *, source: str = "") -> tuple[Skill | None, str]:
    meta, body = parse_frontmatter(text)
    name = str(meta.get("name") or "").strip().lower()
    description = str(meta.get("description") or "").strip()
    if not name:
        return None, "frontmatter fehlt: name"
    if not _NAME_RE.match(name):
        return None, f"ungültiger Skill-Name: {name}"
    if not description:
        return None, "frontmatter fehlt: description"
    if len(description) > _MAX_DESCRIPTION:
        return None, f"description zu lang (>{_MAX_DESCRIPTION} Zeichen)"
    if not body:
        return None, "Skill-Body ist leer"
    if len(body) > _MAX_BODY_CHARS:
        return None, f"Skill-Body zu lang (>{_MAX_BODY_CHARS} Zeichen)"
    intents = tuple(i for i in _as_tuple(meta.get("intents")) if i in _DEFAULT_INTENTS)
    return (
        Skill(
            name=name,
            description=description,
            body=body,
            version=str(meta.get("version") or "1"),
            intents=intents,
            triggers=_as_tuple(meta.get("triggers")),
            tools=_as_tuple(meta.get("tools")),
            memory_types=_as_tuple(meta.get("memory")),
            path=source,
        ),
        "",
    )


class SkillRegistry:
    """Read-only registry over `skills/*/SKILL.md`."""

    def __init__(self, root: Path | None = None):
        self.root = Path(root or SKILLS_DIR)
        self._skills: dict[str, Skill] = {}
        self._errors: list[SkillValidationError] = []
        self._loaded = False

    def load(self, *, force: bool = False) -> "SkillRegistry":
        if self._loaded and not force:
            return self
        self._skills = {}
        self._errors = []
        self._loaded = True
        if not self.root.is_dir():
            return self
        for path in sorted(self.root.glob("*/SKILL.md")):
            try:
                text = path.read_text(encoding="utf-8")
            except OSError as exc:
                self._errors.append(SkillValidationError(str(path), f"read failed: {exc}"))
                continue
            skill, error = parse_skill(text, source=str(path.relative_to(self.root)))
            if skill is None:
                self._errors.append(SkillValidationError(str(path), error))
                continue
            if path.parent.name != skill.name:
                self._errors.append(
                    SkillValidationError(
                        str(path),
                        f"Verzeichnis '{path.parent.name}' != name '{skill.name}'",
                    )
                )
                continue
            if skill.name in self._skills:
                self._errors.append(
                    SkillValidationError(str(path), f"doppelter Skill-Name: {skill.name}")
                )
                continue
            self._skills[skill.name] = skill
        return self

    def list_skills(self) -> list[dict[str, Any]]:
        self.load()
        return [self._skills[name].public() for name in sorted(self._skills)]

    def names(self) -> list[str]:
        self.load()
        return sorted(self._skills)

    def get(self, name: str) -> Skill | None:
        self.load()
        return self._skills.get((name or "").strip().lower())

    def validation_errors(self) -> list[dict[str, str]]:
        self.load()
        return [err.as_dict() for err in self._errors]

    def select(
        self,
        query: str,
        *,
        intent: str = "",
        limit: int = 2,
        min_score: float = 1.0,
    ) -> list[Skill]:
        """Keyword/intent match over skill metadata. Deterministic."""
        self.load()
        terms = {
            t
            for t in re.findall(r"[a-zäöüß0-9][a-zäöüß0-9_-]{2,}", (query or "").lower())
        }
        intent_l = (intent or "").strip().lower()
        scored: list[tuple[float, str, Skill]] = []
        for skill in self._skills.values():
            overlap = len(terms & skill.terms())
            named = skill.name in (query or "").lower()
            # Intent alone must not select every skill; require a term match.
            if overlap == 0 and not named:
                continue
            score = float(overlap)
            if intent_l and intent_l in skill.intents:
                score += 1.5
            if named:
                score += 2.0
            if score >= min_score:
                scored.append((score, skill.name, skill))
        scored.sort(key=lambda item: (-item[0], item[1]))
        return [skill for _, _, skill in scored[: max(1, int(limit))]]

    def context_block(
        self,
        query: str,
        *,
        intent: str = "",
        limit: int = 2,
        max_chars: int = _MAX_CONTEXT_CHARS,
    ) -> str:
        """Compact prompt section: name, description, triggers, tools.

        Bodies stay out of the prompt on purpose — they are read on demand
        (MCP `isaac.skills` or `skills/<name>/SKILL.md`).
        """
        if not skills_enabled():
            return ""
        selected = self.select(query, intent=intent, limit=limit)
        if not selected:
            return ""
        lines: list[str] = ["[available_skills]"]
        for skill in selected:
            lines.append(f"  - {skill.name}: {skill.description}")
            if skill.triggers:
                lines.append(f"    triggers: {', '.join(skill.triggers[:6])}")
            if skill.tools:
                lines.append(f"    tools: {', '.join(skill.tools[:6])}")
            lines.append(f"    read: {skill.path}")
        block = "\n".join(lines)
        limit = max(120, int(max_chars))
        if len(block) > limit:
            # Cut at a line boundary so the prompt never ends mid-sentence.
            block = block[:limit].rsplit("\n", 1)[0]
        return block.strip()


_registry: SkillRegistry | None = None


def get_skill_registry(root: Path | None = None) -> SkillRegistry:
    global _registry
    if root is not None:
        return SkillRegistry(root).load()
    if _registry is None:
        _registry = SkillRegistry().load()
    return _registry


def reset_skill_registry() -> None:
    global _registry
    _registry = None


def build_skill_context(query: str, *, intent: str = "", limit: int = 2) -> str:
    """Fail-soft helper for the retrieval path."""
    try:
        return get_skill_registry().context_block(query, intent=intent, limit=limit)
    except Exception:
        return ""
