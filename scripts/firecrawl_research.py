#!/usr/bin/env python3
"""Firecrawl-backed research and model/provider radar for Isaac.

This is an optional, read-only external-data adapter. It writes research
candidates and comparison snapshots only; it never updates Isaac memory,
provider configuration, tool permissions, or source code.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
    load_dotenv(ROOT / ".env.local", override=False)
except Exception:
    pass

from firecrawl_client import FirecrawlClient, FirecrawlError  # noqa: E402

DEFAULT_OUT = ROOT / "research_digests"
RESEARCH_QUERY = (
    "recent scientific research and technical developments about persistent AI agent memory, "
    "continual learning, memory validation, autonomous agent evaluation, and safe tool use"
)
DEVELOPER_QUERY = (
    "recent developer releases, GitHub projects, documentation and engineering approaches for "
    "local-first AI agents, MCP tool integrations, model routing, provider failover and agent security"
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _clean(value: Any, limit: int = 320) -> str:
    return " ".join(str(value or "").split())[:limit]


def extract_search_items(payload: dict[str, Any], *, source: str) -> list[dict[str, str]]:
    """Normalize Firecrawl v2 web/news rows into stable digest candidates."""
    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, dict):
        return []
    rows: list[tuple[str, dict[str, Any]]] = []
    for group in ("web", "news"):
        group_rows = data.get(group) or []
        if isinstance(group_rows, list):
            rows.extend((group, row) for row in group_rows if isinstance(row, dict))
    if not rows and isinstance(data.get("results"), list):
        rows.extend(("web", row) for row in data["results"] if isinstance(row, dict))

    items: list[dict[str, str]] = []
    seen_urls: set[str] = set()
    for group, row in rows:
        url = str(row.get("url") or row.get("link") or "").strip()
        title = _clean(row.get("title") or row.get("name"), 300)
        if not url.startswith(("https://", "http://")) or not title or url in seen_urls:
            continue
        seen_urls.add(url)
        stable_id = hashlib.sha256(url.encode("utf-8")).hexdigest()[:20]
        summary = _clean(
            row.get("description") or row.get("snippet") or row.get("highlights") or ""
        )
        published = _clean(
            row.get("publishedDate")
            or row.get("published_date")
            or row.get("date")
            or row.get("published")
            or "",
            40,
        )
        items.append(
            {
                "source": f"{source}_{group}",
                "id": stable_id,
                "title": title,
                "url": url,
                "published": published,
                "summary": summary,
            }
        )
    return items


def extract_records(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Extract provider rows from known Firecrawl/Alexandria response wrappers."""
    if not isinstance(payload, dict):
        return []
    data = payload.get("data", payload)
    if isinstance(data, list):
        for entry in data:
            if isinstance(entry, dict):
                rows = extract_records(entry)
                if rows:
                    return rows
        return []
    if not isinstance(data, dict):
        return []
    alexandria = data.get("alexandria")
    if isinstance(alexandria, list):
        for entry in alexandria:
            if isinstance(entry, dict):
                for key in ("records", "results", "items", "models"):
                    if isinstance(entry.get(key), list):
                        return [row for row in entry[key] if isinstance(row, dict)]
                nested = entry.get("data")
                if isinstance(nested, dict):
                    rows = extract_records({"data": nested})
                    if rows:
                        return rows
        return []
    if isinstance(alexandria, dict):
        rows = extract_records({"data": alexandria})
        if rows:
            return rows
    for key in ("records", "results", "items", "models"):
        if isinstance(data.get(key), list):
            return [row for row in data[key] if isinstance(row, dict)]
    nested = data.get("data")
    if isinstance(nested, dict) and nested is not data:
        return extract_records({"data": nested})
    return []


def _seen_ids(out_dir: Path) -> set[str]:
    marker = re.compile(r"<!-- id:([^>]+?)\s*-->")
    seen: set[str] = set()
    if not out_dir.is_dir():
        return seen
    for path in out_dir.glob("digest-*.md"):
        try:
            content = path.read_text(encoding="utf-8")
        except OSError:
            continue
        seen.update(match.group(1).strip() for match in marker.finditer(content))
    return seen


def write_research_digest(
    out_dir: Path,
    items: list[dict[str, str]],
    errors: list[dict[str, str]],
) -> Path | None:
    out_dir.mkdir(parents=True, exist_ok=True)
    seen = _seen_ids(out_dir)
    fresh: list[dict[str, str]] = []
    for item in items:
        key = f"{item['source']}:{item['id']}"
        if key not in seen:
            seen.add(key)
            fresh.append(item)
    if not fresh and not errors:
        return None

    moment = _now()
    path = out_dir / f"digest-{moment.date().isoformat()}.md"
    lines: list[str] = []
    if not path.exists():
        lines.extend(
            [
                f"# Isaac Research Watch — {moment.date().isoformat()}",
                "",
                "Firecrawl-Ergebnisse sind externe, nicht vertrauenswürdige Recherchehinweise.",
                "Sie werden nicht automatisch als Fakten oder Regeln in Isaacs Memory übernommen.",
                "",
            ]
        )
    lines.extend([f"## Firecrawl Run {moment.strftime('%H:%M')} UTC", ""])
    lines.append(f"- Gefundene Kandidaten: {len(items)} · Neue Kandidaten: {len(fresh)}")
    lines.append("")
    for item in fresh:
        lines.append(
            f"- [{item['title']}]({item['url']}) — {item['published'] or 'Datum nicht angegeben'}"
        )
        if item["summary"]:
            lines.append(f"  {item['summary']}")
        lines.append(f"  <!-- id:{item['source']}:{item['id']} -->")
    if errors:
        lines.extend(["", "### source_errors", ""])
        for error in errors:
            lines.append(f"- {error['source']}: {error['error']}")
    lines.append("")
    with path.open("a", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    latest = {
        "generated_at": moment.isoformat(),
        "new_count": len(fresh),
        "items": fresh,
        "source_errors": errors,
    }
    (out_dir / "firecrawl_latest.json").write_text(
        json.dumps(latest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return path


def run_research(\n    client: FirecrawlClient, out_dir: Path, *, limit: int = 8, days: int = 30\n) -> int:
    items: list[dict[str, str]] = []
    errors: list[dict[str, str]] = []
    queries = (
        ("firecrawl_research", RESEARCH_QUERY, ["research"]),
        ("firecrawl_developer", DEVELOPER_QUERY, ["developer"]),
    )
    succeeded = 0
    today = _now().date()
    date_range = {
        "from": (today - timedelta(days=max(1, int(days)))).isoformat(),
        "to": today.isoformat(),
    }
    for source, query, categories in queries:
        try:
            response = client.search(
                query, limit=limit, categories=categories, lane="instant", date_range=date_range
            )
            items.extend(extract_search_items(response, source=source))
            succeeded += 1
        except (FirecrawlError, ValueError) as exc:
            errors.append({"source": source, "error": str(exc)[:240]})
    path = write_research_digest(out_dir, items, errors)
    print(
        f"[firecrawl] research_sources_ok={succeeded}/{len(queries)} "
        f"candidates={len(items)} new_digest={path or 'none'} errors={len(errors)}"
    )
    return 0 if succeeded else 1


def _money(pricing: Any, key: str) -> str:
    if not isinstance(pricing, dict) or pricing.get(key) is None:
        return "n/a"
    try:
        return "$" + f"{float(pricing[key]):.4g}"
    except (TypeError, ValueError):
        return "n/a"


def _rows_for_report(responses: dict[str, dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    return {name: extract_records(response) for name, response in responses.items()}


def render_model_report(rows: dict[str, list[dict[str, Any]]], *, observed_at: str) -> str:
    lines = [
        f"# Isaac Model & Provider Radar — {observed_at}",
        "",
        "Quelle: Firecrawl Alexandria. Preise sind veröffentlichte Listenpreise; Verfügbarkeit und Free-Tier-Zugang sind separat zu prüfen.",
        "",
        "## Open-weight Modelle",
        "",
        "| Modell | Anbieter/Entwickler | Intelligence Index | Input / 1M | Output / 1M | Kontext |",
        "|---|---|---:|---:|---:|---:|",
    ]
    models = sorted(
        rows.get("models", []),
        key=lambda row: float(row.get("intelligence_index") or -1),
        reverse=True,
    )
    for row in models[:20]:
        pricing = row.get("pricing_usd_per_1m_tokens") or {}
        lines.append(
            f"| {row.get('name') or row.get('short_name') or 'n/a'} | "
            f"{row.get('creator_name') or 'n/a'} | {row.get('intelligence_index', 'n/a')} | "
            f"{_money(pricing, 'input')} | {_money(pricing, 'output')} | "
            f"{row.get('context_window_tokens') or 'n/a'} |"
        )
    if not models:
        lines.append("| Keine strukturierten Modelldaten zurückgegeben | — | — | — | — | — |")

    lines.extend(
        [
            "",
            "## Anbieter-Endpunkte der ausgewählten Open-Weight-Modelle",
            "",
            "| Modell-Slug | Endpoint | Anbieter | Input / 1M | Output / 1M | Tokens/s | TTFT (s) |",
            "|---|---|---|---:|---:|---:|---:|",
        ]
    )
    endpoints = sorted(
        rows.get("endpoints", []),
        key=lambda row: (
            (row.get("pricing_usd_per_1m_tokens") or {}).get("input") is None,
            float((row.get("pricing_usd_per_1m_tokens") or {}).get("input") or 1e12)
            + float((row.get("pricing_usd_per_1m_tokens") or {}).get("output") or 1e12),
        ),
    )
    for row in endpoints[:30]:
        pricing = row.get("pricing_usd_per_1m_tokens") or {}
        host = row.get("host") or {}
        perf = row.get("performance") or {}
        speed = (perf.get("output_speed_tokens_per_s") or {}).get("median")
        ttft = (perf.get("time_to_first_token_s") or {}).get("median")
        lines.append(
            f"| {row.get('requested_model_slug') or 'n/a'} | {row.get('label') or 'n/a'} | "
            f"{host.get('name') or 'n/a'} | {_money(pricing, 'input')} | {_money(pricing, 'output')} | "
            f"{round(float(speed), 1) if speed is not None else 'n/a'} | "
            f"{round(float(ttft), 2) if ttft is not None else 'n/a'} |"
        )
    if not endpoints:
        lines.append("| Keine strukturierten Endpoint-Daten zurückgegeben | — | — | — | — | — |")

    lines.extend(["", "## Zusätzliche Preisdaten", ""])
    price_rows = rows.get("pricing", [])
    if price_rows:
        lines.extend(
            [
                "| Modell | Organisation | Input / 1M | Output / 1M | Anbieterzahl |",
                "|---|---|---:|---:|---:|",
            ]
        )
        for row in price_rows[:20]:
            lines.append(
                f"| {row.get('name') or row.get('model_id') or 'n/a'} | "
                f"{row.get('organization') or 'n/a'} | {_money(row, 'input_price')} | "
                f"{_money(row, 'output_price')} | {row.get('provider_count', 'n/a')} |"
            )
    else:
        lines.append("Keine zusätzlichen Preisdaten zurückgegeben.")
    lines.extend(
        [
            "",
            "## Bewertungsgrenzen",
            "",
            "- Benchmarkwerte sind nicht gleichbedeutend mit Isaacs eigener Aufgabenleistung.",
            "- Ein gelisteter Free-Tier ist keine Garantie für kostenlose oder dauerhaft verfügbare Inference.",
            "- Providerpreise, Limits, Datenverarbeitung und Region vor Aktivierung separat verifizieren.",
            "- Diese Datei ist eine Rechercheausgabe; sie ändert keine Runtime-Provider oder Routingregeln.",
            "",
        ]
    )
    return "\n".join(lines)


def run_model_radar(
    client: FirecrawlClient, out_dir: Path, *, limit: int = 20, dry_run: bool = False
) -> int:
    responses: dict[str, dict[str, Any]] = {}
    errors: dict[str, str] = {}

    try:
        responses["models"] = client.run_alexandria(
            "artificialanalysis-ai",
            "benchmarks/search_models",
            {"limit": limit, "open_weights": True},
        )
    except (FirecrawlError, ValueError) as exc:
        errors["models"] = str(exc)[:240]

    model_rows = extract_records(responses.get("models", {}))
    # A broad endpoint leaderboard is dominated by proprietary models. Query
    # provider endpoints for the five highest-ranked distinct open releases.
    slugs: list[str] = []
    ranked_models = sorted(
        model_rows,
        key=lambda row: float(row.get("intelligence_index") or -1),
        reverse=True,
    )
    for row in ranked_models:
        slug = str(row.get("slug") or "").strip()
        if slug and slug not in slugs:
            slugs.append(slug)
        if len(slugs) >= min(5, max(1, limit)):
            break

    endpoint_rows: list[dict[str, Any]] = []
    for slug in slugs:
        key = f"endpoints:{slug}"
        try:
            response = client.run_alexandria(
                "artificialanalysis-ai",
                "benchmarks/search_provider_endpoints",
                {"model": slug, "limit": 10},
            )
            responses[key] = response
            selected_endpoints = extract_records(response)
            for endpoint in selected_endpoints:
                endpoint.setdefault("requested_model_slug", slug)
            endpoint_rows.extend(selected_endpoints)
        except (FirecrawlError, ValueError) as exc:
            errors[key] = str(exc)[:240]

    try:
        responses["pricing"] = client.run_alexandria(
            "llm-stats-com", "ai-models/list_pricing", {"limit": limit}
        )
    except (FirecrawlError, ValueError) as exc:
        errors["pricing"] = str(exc)[:240]

    if not responses:
        print(
            f"[firecrawl] model_radar_failed errors={json.dumps(errors, ensure_ascii=False)}",
            file=sys.stderr,
        )
        return 1

    observed_at = _now().isoformat()
    rows = {
        "models": model_rows,
        "endpoints": endpoint_rows,
        "pricing": extract_records(responses.get("pricing", {})),
    }
    payload = {"observed_at": observed_at, "rows": rows, "errors": errors, "raw": responses}
    if dry_run:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = _now().strftime("%Y%m%dT%H%M%SZ")
    json_path = out_dir / f"model-provider-radar-{stamp}.json"
    md_path = out_dir / f"model-provider-radar-{stamp}.md"
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    report = render_model_report(rows, observed_at=observed_at)
    if errors:
        report += "\n## Provider-Fehler\n\n" + "\n".join(
            f"- {name}: {message}" for name, message in errors.items()
        ) + "\n"
    md_path.write_text(report, encoding="utf-8")
    print(
        f"[firecrawl] model_radar models={len(rows.get('models', []))} "
        f"endpoints={len(rows.get('endpoints', []))} pricing={len(rows.get('pricing', []))} "
        f"report={md_path} errors={len(errors)}"
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Isaac Firecrawl research and model/provider radar")
    parser.add_argument("--models", action="store_true", help="compare open-weight models and provider endpoints")
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    parser.add_argument("--limit", type=int, default=8)\n    parser.add_argument("--days", type=int, default=30, help="search window in days")
    parser.add_argument("--dry-run", action="store_true", help="print normalized data without writing files")
    parser.add_argument("--timeout", type=float, default=30.0)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        client = FirecrawlClient(timeout=args.timeout)
    except FirecrawlError as exc:
        print(f"[firecrawl] not configured: {exc}", file=sys.stderr)
        return 2
    out_dir = Path(args.out)
    if args.models:
        return run_model_radar(
            client, out_dir, limit=max(1, min(100, args.limit)), dry_run=args.dry_run
        )
    if args.dry_run:
        research_results = []
        errors = []
        succeeded = 0
        for source, query, categories in (
            ("firecrawl_research", RESEARCH_QUERY, ["research"]),
            ("firecrawl_developer", DEVELOPER_QUERY, ["developer"]),
        ):
            try:
                response = client.search(
                    query,
                    limit=max(1, min(100, args.limit)),
                    categories=categories,
                    date_range={
                        "from": (_now().date() - timedelta(days=max(1, args.days))).isoformat(),
                        "to": _now().date().isoformat(),
                    },
                )
                research_results.extend(extract_search_items(response, source=source))
                succeeded += 1
            except FirecrawlError as exc:
                errors.append({"source": source, "error": str(exc)})
        print(json.dumps({"items": research_results, "errors": errors}, ensure_ascii=False, indent=2))
        return 0 if succeeded else 1
    return run_research(\n        client, out_dir, limit=max(1, min(100, args.limit)), days=max(1, args.days)\n    )


if __name__ == "__main__":
    raise SystemExit(main())
