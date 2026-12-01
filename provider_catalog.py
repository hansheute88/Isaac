"""Isaac – Provider Capability Catalog (read-only).

Describes *what* each configured LLM provider is good for, independent of
whether a key is present. It adds no routing authority: `relay.py` still
executes, `config.py` still owns provider definitions and policy.

Purpose:
  - one place to see provider capabilities, key env names and docs
  - stable hints for owner decisions ("which provider for research?")
  - machine-readable surface for MCP (`isaac://providers`)

Stale-data rule: capabilities are hints, not contracts. Model names, free
tiers and limits change; the authoritative values live in `config.py`
(env-overridable) and in the provider documentation.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Iterable

# Skill categories mirror `ki_skills.SKILL_KATEGORIEN` so provider hints and
# the existing model skill profiles speak the same language.
_CATEGORIES = (
    "faktenwissen",
    "reasoning",
    "code",
    "kreativ",
    "mathematik",
    "sprachen",
    "recherche",
    "analyse",
    "dialog",
    "planung",
    "sicherheit",
    "ethik",
)

PROVIDER_CAPABILITIES: dict[str, dict[str, Any]] = {
    "ollama": {
        "provider_type": "ollama",
        "local": True,
        "free_tier": True,
        "key_env": "",
        "docs_url": "https://docs.ollama.com/api",
        "strengths": ["dialog", "code", "sicherheit", "ethik"],
        "notes": "Lokal, kein Key, volle Datenkontrolle; Modellqualität hängt vom gezogenen Modell ab.",
    },
    "local": {
        "provider_type": "openai_compat",
        "local": True,
        "free_tier": True,
        "key_env": "LOCAL_LLM_API_KEY",
        "docs_url": "docs/LOCAL_LLM.md",
        "strengths": ["code", "analyse", "sicherheit"],
        "notes": "LM Studio / vLLM / SGLang / llama.cpp / LocalAI über OpenAI-Chat-Completions.",
    },
    "openrouter": {
        "provider_type": "openai_compat",
        "local": False,
        "free_tier": True,
        "key_env": "OPENROUTER_API_KEY",
        "docs_url": "https://openrouter.ai/docs",
        "strengths": ["reasoning", "code", "kreativ", "recherche"],
        "notes": "Multi-Modell-Gateway; Free-Modelle sind rate-limitiert und wechseln.",
    },
    "groq": {
        "provider_type": "openai_compat",
        "local": False,
        "free_tier": True,
        "key_env": "GROQ_API_KEY",
        "docs_url": "https://console.groq.com/docs",
        "strengths": ["dialog", "code", "reasoning"],
        "notes": "Sehr niedrige Latenz; kleines Token-Budget im Free-Tier.",
    },
    "openai": {
        "provider_type": "openai_compat",
        "local": False,
        "free_tier": False,
        "key_env": "OPENAI_API_KEY",
        "docs_url": "https://platform.openai.com/docs",
        "strengths": ["reasoning", "code", "mathematik", "analyse", "planung"],
        "notes": "Paid; stabile Tool- und JSON-Unterstützung.",
    },
    "mistral": {
        "provider_type": "openai_compat",
        "local": False,
        "free_tier": True,
        "key_env": "MISTRAL_API_KEY",
        "docs_url": "https://docs.mistral.ai/",
        "strengths": ["sprachen", "code", "reasoning"],
        "notes": "Europäischer Anbieter; Free-Tier mit Quota.",
    },
    "together": {
        "provider_type": "openai_compat",
        "local": False,
        "free_tier": False,
        "key_env": "TOGETHER_API_KEY",
        "docs_url": "https://docs.together.ai/",
        "strengths": ["code", "reasoning", "kreativ"],
        "notes": "Open-Model-Hosting; Preise pro Token.",
    },
    "perplexity": {
        "provider_type": "openai_compat",
        "local": False,
        "free_tier": False,
        "key_env": "PERPLEXITY_API_KEY",
        "docs_url": "https://docs.perplexity.ai/",
        "strengths": ["recherche", "faktenwissen", "analyse"],
        "notes": "Online-Modelle mit Web-Suche; Zitate prüfen, nicht blind übernehmen.",
    },
    "anthropic": {
        "provider_type": "anthropic",
        "local": False,
        "free_tier": False,
        "key_env": "ANTHROPIC_API_KEY",
        "docs_url": "https://docs.anthropic.com/",
        "strengths": ["reasoning", "ethik", "dialog", "analyse", "code"],
        "notes": "Paid; stark bei langen Kontexten und vorsichtigem Abwägen.",
    },
    "gemini": {
        "provider_type": "gemini",
        "local": False,
        "free_tier": True,
        "key_env": "GOOGLE_API_KEY",
        "docs_url": "https://ai.google.dev/gemini-api/docs",
        "strengths": ["recherche", "faktenwissen", "mathematik", "analyse"],
        "notes": "AI-Studio-Free-Quota; Modellnamen ändern sich häufig (GEMINI_MODEL).",
    },
    "cohere": {
        "provider_type": "cohere",
        "local": False,
        "free_tier": True,
        "key_env": "COHERE_API_KEY",
        "docs_url": "https://docs.cohere.com/",
        "strengths": ["analyse", "faktenwissen", "recherche"],
        "notes": "Stark bei RAG-/Klassifikations-nahen Aufgaben.",
    },
    "huggingface": {
        "provider_type": "huggingface",
        "local": False,
        "free_tier": True,
        "key_env": "HF_API_KEY",
        "docs_url": "https://huggingface.co/docs/api-inference/",
        "strengths": ["faktenwissen", "sprachen"],
        "notes": "Inference-Endpunkte; Modellverfügbarkeit und Limits variieren stark.",
    },
    "cerebras": {
        "provider_type": "openai_compat",
        "local": False,
        "free_tier": True,
        "key_env": "CEREBRAS_API_KEY",
        "docs_url": "https://inference-docs.cerebras.ai/",
        "strengths": ["dialog", "code", "reasoning"],
        "notes": "Sehr schnelle Inference; Free-Tier mit Tageslimit.",
    },
    "deepseek": {
        "provider_type": "openai_compat",
        "local": False,
        "free_tier": False,
        "key_env": "DEEPSEEK_API_KEY",
        "docs_url": "https://api-docs.deepseek.com/",
        "strengths": ["reasoning", "code", "mathematik"],
        "notes": "Günstige Paid-API; Datenresidenz vor Nutzung prüfen.",
    },
    "xai": {
        "provider_type": "openai_compat",
        "local": False,
        "free_tier": False,
        "key_env": "XAI_API_KEY",
        "docs_url": "https://docs.x.ai/",
        "strengths": ["recherche", "reasoning", "dialog"],
        "notes": "Grok-Modelle; Paid, Modellname über XAI_MODEL setzen.",
    },
    "nvidia": {
        "provider_type": "openai_compat",
        "local": False,
        "free_tier": True,
        "key_env": "NVIDIA_API_KEY",
        "docs_url": "https://docs.api.nvidia.com/",
        "strengths": ["code", "reasoning", "analyse"],
        "notes": "NVIDIA NIM / build.nvidia.com; Free-Credits, OpenAI-kompatibel.",
    },
}


def list_provider_capabilities() -> list[dict[str, Any]]:
    """All catalog entries, sorted by provider id (deep copies)."""
    return [
        {"provider_id": pid, **deepcopy(PROVIDER_CAPABILITIES[pid])}
        for pid in sorted(PROVIDER_CAPABILITIES)
    ]


def get_provider_capability(provider_id: str) -> dict[str, Any] | None:
    pid = (provider_id or "").strip().lower()
    entry = PROVIDER_CAPABILITIES.get(pid)
    if entry is None:
        return None
    return {"provider_id": pid, **deepcopy(entry)}


def known_provider_ids() -> list[str]:
    return sorted(PROVIDER_CAPABILITIES)


def missing_catalog_entries(provider_ids: Iterable[str]) -> list[str]:
    """Configured providers without catalog metadata (drift guard)."""
    return sorted(
        {
            str(pid).strip().lower()
            for pid in provider_ids
            if str(pid).strip() and str(pid).strip().lower() not in PROVIDER_CAPABILITIES
        }
    )


def recommend_providers(
    *,
    skills: Iterable[str] = (),
    available: Iterable[str] | None = None,
    free_only: bool = False,
    limit: int = 3,
) -> list[dict[str, Any]]:
    """Rank providers by declared strength overlap for given skill categories.

    Read-only hint. It never selects a runtime provider — `strategy`/`relay`
    keep that authority.
    """
    wanted = [s for s in (str(x).strip().lower() for x in skills) if s in _CATEGORIES]
    available_set = (
        {str(a).strip().lower() for a in available} if available is not None else None
    )
    rows: list[tuple[float, str, dict[str, Any]]] = []
    for pid, entry in PROVIDER_CAPABILITIES.items():
        if available_set is not None and pid not in available_set:
            continue
        if free_only and not entry.get("free_tier"):
            continue
        strengths = set(entry.get("strengths") or [])
        score = float(len(strengths & set(wanted))) if wanted else 0.0
        if wanted and score == 0.0:
            continue
        rows.append(
            (
                score,
                pid,
                {
                    "provider_id": pid,
                    "score": score,
                    "matched": sorted(strengths & set(wanted)),
                    "free_tier": bool(entry.get("free_tier")),
                    "local": bool(entry.get("local")),
                    "key_env": entry.get("key_env", ""),
                    "docs_url": entry.get("docs_url", ""),
                },
            )
        )
    # Score first, then free tier, then stable provider id.
    rows.sort(key=lambda item: (-item[0], not item[2].get("free_tier"), item[1]))
    return [row for _, _, row in rows[: max(1, int(limit))]]


def catalog_snapshot(configured: Iterable[dict[str, Any]] = ()) -> dict[str, Any]:
    """Combine configured providers (config view) with catalog metadata."""
    configured_rows = list(configured or [])
    by_id = {str(row.get("provider_id") or "").lower(): row for row in configured_rows}
    providers = []
    for pid in sorted(set(by_id) | set(PROVIDER_CAPABILITIES)):
        meta = get_provider_capability(pid) or {}
        cfg = by_id.get(pid) or {}
        providers.append(
            {
                "provider_id": pid,
                "configured": pid in by_id,
                "enabled": bool(cfg.get("enabled", False)),
                "available": bool(cfg.get("available", False)),
                "model": cfg.get("model", ""),
                "provider_type": cfg.get("provider_type") or meta.get("provider_type", ""),
                "key_env": meta.get("key_env", ""),
                "free_tier": bool(meta.get("free_tier", False)),
                "local": bool(meta.get("local", False)),
                "strengths": list(meta.get("strengths") or []),
                "docs_url": meta.get("docs_url", ""),
            }
        )
    return {
        "providers": providers,
        "configured_count": len(by_id),
        "catalog_count": len(PROVIDER_CAPABILITIES),
        "unknown_configured": missing_catalog_entries(by_id),
    }
