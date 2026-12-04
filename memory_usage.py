"""Isaac – Memory Usage Accounting (BLAU, read-only observer).

Answers the owner question "wird das Gedächtnis überhaupt genutzt?" without
touching memory internals or adding a second retrieval path.

What is recorded per retrieval:
  - counts per block type (facts, directives, procedures, goals, history …)
  - whether external memory contributed, how many skill hints were offered
  - intent / interaction class, hashed query (never the raw text), sizes

What is deliberately NOT recorded:
  - raw user input, fact values, directive texts, conversation content

Storage: append-only JSONL (`data/memory_usage.jsonl`), rotated once at 1 MiB
to `.1`. `ISAAC_MEMORY_USAGE=0` disables writes. Every public function is
fail-soft: accounting must never break a turn.
"""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from typing import Any

from config import DATA_DIR

_LOG_NAME = "memory_usage.jsonl"
_MAX_BYTES = 1_000_000
_FLAG = "ISAAC_MEMORY_USAGE"
_LOCK = threading.Lock()

_BLOCK_FIELDS = (
    "active_directives",
    "relevant_facts",
    "conversation_history",
    "relevant_task_results",
    "preferences_context",
    "project_context",
    "behavioral_risks",
    "relevant_reflections",
    "open_questions",
    "relevant_procedures",
    "active_goals",
)


def usage_enabled() -> bool:
    raw = os.getenv(_FLAG)
    if raw is None:
        return True
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def usage_path() -> Path:
    override = (os.getenv("ISAAC_MEMORY_USAGE_PATH") or "").strip()
    if override:
        return Path(override)
    return Path(DATA_DIR) / _LOG_NAME


def _as_dict(context: Any) -> dict[str, Any]:
    if isinstance(context, dict):
        return context
    as_dict = getattr(context, "as_dict", None)
    if callable(as_dict):
        try:
            return dict(as_dict())
        except Exception:
            return {}
    return {}


def _query_hash(text: str) -> str:
    if not text:
        return ""
    import hashlib

    return hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest()[:12]


def summarize_context(context: Any) -> dict[str, Any]:
    """Count retrieval blocks without storing their content."""
    data = _as_dict(context)
    counts = {
        name: len(data.get(name) or [])
        for name in _BLOCK_FIELDS
        if isinstance(data.get(name), (list, tuple))
    }
    semantic = str(data.get("semantic_context") or "")
    return {
        "counts": counts,
        "block_total": sum(counts.values()),
        "semantic_chars": len(semantic),
        "external_memory": bool("[external_memory]" in semantic),
        "skill_hints": len(
            [
                line
                for line in str(data.get("skill_context") or "").splitlines()
                if line.strip().startswith("- ")
            ]
        ),
        "modulator_keys": len(data.get("modulator_state") or {}),
    }


def record_retrieval(
    context: Any,
    *,
    user_input: str = "",
    intent: str = "",
    interaction_class: str = "",
    source: str = "kernel",
) -> dict[str, Any] | None:
    """Append one retrieval event. Returns the event or None (disabled/error)."""
    if not usage_enabled():
        return None
    try:
        summary = summarize_context(context)
        event = {
            "ts": round(time.time(), 3),
            "source": (source or "kernel")[:40],
            "intent": (intent or "")[:32],
            "interaction_class": (interaction_class or "")[:40],
            "query_hash": _query_hash(user_input),
            "query_chars": len(user_input or ""),
            "counts": summary["counts"],
            "block_total": summary["block_total"],
            "semantic_chars": summary["semantic_chars"],
            "external_memory": summary["external_memory"],
            "skill_hints": summary["skill_hints"],
            "empty": summary["block_total"] == 0 and summary["semantic_chars"] == 0,
        }
        _append(event)
        return event
    except Exception:
        return None


def _append(event: dict[str, Any]) -> None:
    path = usage_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with _LOCK:
        try:
            if path.exists() and path.stat().st_size >= _MAX_BYTES:
                rotated = path.with_suffix(path.suffix + ".1")
                os.replace(path, rotated)
        except OSError:
            pass
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(event, ensure_ascii=False) + "\n")


def read_events(*, days: int = 7, path: Path | None = None) -> list[dict[str, Any]]:
    target = Path(path) if path else usage_path()
    if not target.exists():
        return []
    cutoff = time.time() - max(1, int(days)) * 86400
    events: list[dict[str, Any]] = []
    try:
        with target.open("r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if float(event.get("ts") or 0) >= cutoff:
                    events.append(event)
    except OSError:
        return []
    return events


def snapshot(*, days: int = 7, path: Path | None = None) -> dict[str, Any]:
    """Aggregate usage for the last `days`. Empty-safe."""
    events = read_events(days=days, path=path)
    total = len(events)
    block_sums: dict[str, int] = {}
    by_intent: dict[str, int] = {}
    external = 0
    empty = 0
    with_skills = 0
    total_blocks = 0
    for event in events:
        total_blocks += int(event.get("block_total") or 0)
        if event.get("empty"):
            empty += 1
        if event.get("external_memory"):
            external += 1
        if int(event.get("skill_hints") or 0) > 0:
            with_skills += 1
        intent = str(event.get("intent") or "unspecified")
        by_intent[intent] = by_intent.get(intent, 0) + 1
        for key, value in (event.get("counts") or {}).items():
            block_sums[key] = block_sums.get(key, 0) + int(value or 0)
    target = Path(path) if path else usage_path()
    return {
        "window_days": max(1, int(days)),
        "file": str(target),
        "file_exists": target.exists(),
        "file_bytes": target.stat().st_size if target.exists() else 0,
        "retrievals": total,
        "empty_retrievals": empty,
        "empty_rate": round(empty / total, 4) if total else 0.0,
        "external_memory_retrievals": external,
        "skill_hint_retrievals": with_skills,
        "avg_blocks": round(total_blocks / total, 2) if total else 0.0,
        "block_totals": dict(sorted(block_sums.items())),
        "by_intent": dict(sorted(by_intent.items())),
        "last_ts": events[-1].get("ts") if events else None,
    }


def _main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Isaac memory usage report")
    parser.add_argument("--days", type=int, default=7)
    parser.add_argument("--path", default="")
    args = parser.parse_args(argv)
    report = snapshot(days=args.days, path=Path(args.path) if args.path else None)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
