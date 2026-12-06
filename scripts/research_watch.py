#!/usr/bin/env python3
"""Isaac – Research Watch (30-minute cadence, stdlib only).

Fetches new arXiv preprints, OpenAlex/Semantic Scholar papers, Hacker News
threads and GitHub repositories for Isaac-relevant topics, deduplicates them
against existing digests, and appends a small Markdown digest.

Design constraints:
  - zero dependencies, zero LLM calls (no cost per run)
  - no writes outside `--out` (default `research_digests/`)
  - per-source failure isolation: one broken API never hides the others
  - dedupe state lives in the digests themselves (`<!-- id:... -->` markers),
    so a fresh checkout does not re-report old items

Usage:
    python3 scripts/research_watch.py --once
    python3 scripts/research_watch.py --loop --interval 1800
    python3 scripts/research_watch.py --once --dry-run --sources arxiv,openalex

Exit codes: 0 = at least one source succeeded, 1 = all sources failed.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Iterable
from xml.etree import ElementTree

USER_AGENT = "IsaacResearchWatch/1.0 (+https://github.com/hansheute88/isaac)"
DEFAULT_OUT = Path("research_digests")
DEFAULT_TIMEOUT = 20.0
DEFAULT_DELAY = 1.0
MAX_SUMMARY_CHARS = 320
ATOM_NS = {"a": "http://www.w3.org/2005/Atom"}

DEFAULT_TOPICS: tuple[str, ...] = (
    "agent memory",
    "model context protocol",
    "LLM tool calling",
    "agent evaluation",
    "local LLM inference",
    "AI agent safety",
)

# semantic_scholar is opt-in: unauthenticated requests share a tiny pool and
# return 429 almost always. Enable with `--sources ...,semantic_scholar` and
# S2_API_KEY set.
DEFAULT_SOURCES: tuple[str, ...] = (
    "arxiv",
    "openalex",
    "hackernews",
    "lobsters",
    "github",
)


@dataclass
class Item:
    source: str
    item_id: str
    title: str
    url: str
    published: str = ""
    summary: str = ""
    meta: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "id": self.item_id,
            "title": self.title,
            "url": self.url,
            "published": self.published,
            "summary": self.summary,
            "meta": self.meta,
        }


class SourceError(RuntimeError):
    def __init__(self, source: str, message: str):
        super().__init__(message)
        self.source = source
        self.message = message


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _http_get(url: str, *, timeout: float = DEFAULT_TIMEOUT) -> str:
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/json, application/atom+xml, text/xml;q=0.9, */*;q=0.5",
    }
    token = (os.getenv("GITHUB_TOKEN") or os.getenv("GH_TOKEN") or "").strip()
    if token and "api.github.com" in url:
        headers["Authorization"] = f"Bearer {token}"
    s2_key = (os.getenv("S2_API_KEY") or "").strip()
    if s2_key and "semanticscholar.org" in url:
        headers["x-api-key"] = s2_key
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        raw = response.read()
    return raw.decode("utf-8", errors="replace")


def _clean(text: str, limit: int = MAX_SUMMARY_CHARS) -> str:
    return " ".join((text or "").split())[:limit]


def _parse_date(value: str) -> datetime | None:
    raw = (value or "").strip()
    if not raw:
        return None
    for candidate in (raw, raw[:19], raw[:10]):
        for fmt in (
            "%Y-%m-%dT%H:%M:%SZ",
            "%Y-%m-%dT%H:%M:%S%z",
            "%Y-%m-%dT%H:%M:%S",
            "%Y-%m-%d",
        ):
            try:
                parsed = datetime.strptime(candidate, fmt)
            except ValueError:
                continue
            return parsed.replace(tzinfo=parsed.tzinfo or timezone.utc)
    return None


def _recent(value: str, days: int) -> bool:
    parsed = _parse_date(value)
    if parsed is None:
        return True
    now = _now()
    if parsed > now + timedelta(days=2):
        # Future-dated records are metadata noise (journal issue dates etc.).
        return False
    return parsed >= now - timedelta(days=max(1, int(days)))


def parse_arxiv_feed(text: str, *, days: int = 30) -> list[Item]:
    """Parse an arXiv Atom response into Items (no network)."""
    root = ElementTree.fromstring(text)
    items: list[Item] = []
    for entry in root.findall("a:entry", ATOM_NS):
        raw_id = (entry.findtext("a:id", default="", namespaces=ATOM_NS) or "").strip()
        title = _clean(entry.findtext("a:title", default="", namespaces=ATOM_NS), 300)
        published = (entry.findtext("a:published", default="", namespaces=ATOM_NS) or "").strip()
        if not raw_id or not title:
            continue
        if not _recent(published, days):
            continue
        item_id = raw_id.rsplit("/abs/", 1)[-1]
        url = raw_id if raw_id.startswith("http") else f"https://arxiv.org/abs/{item_id}"
        summary = _clean(entry.findtext("a:summary", default="", namespaces=ATOM_NS))
        items.append(
            Item(
                source="arxiv",
                item_id=item_id,
                title=title,
                url=url,
                published=published[:10],
                summary=summary,
            )
        )
    return items


def fetch_arxiv(query: str, *, limit: int, days: int, timeout: float) -> list[Item]:
    params = {
        "search_query": f'all:"{query}"',
        "start": "0",
        "max_results": str(max(1, limit)),
        "sortBy": "submittedDate",
        "sortOrder": "descending",
    }
    url = "https://export.arxiv.org/api/query?" + urllib.parse.urlencode(params)
    try:
        return parse_arxiv_feed(_http_get(url, timeout=timeout), days=days)
    except (urllib.error.URLError, TimeoutError, ElementTree.ParseError, OSError) as exc:
        raise SourceError("arxiv", f"{type(exc).__name__}: {exc}") from exc


def _abstract_from_inverted_index(index: Any) -> str:
    """OpenAlex ships abstracts as {word: [positions]}; rebuild plain text."""
    if not isinstance(index, dict):
        return ""
    positioned: list[tuple[int, str]] = []
    for word, positions in index.items():
        if not isinstance(positions, list):
            continue
        for pos in positions:
            try:
                positioned.append((int(pos), str(word)))
            except (TypeError, ValueError):
                continue
    positioned.sort(key=lambda pair: pair[0])
    return _clean(" ".join(word for _, word in positioned))


def parse_openalex(payload: dict[str, Any], *, days: int = 30) -> list[Item]:
    items: list[Item] = []
    for row in payload.get("results") or []:
        title = _clean(row.get("display_name") or row.get("title") or "", 300)
        if not title:
            continue
        published = str(row.get("publication_date") or row.get("publication_year") or "")
        if published and not _recent(published, days):
            continue
        location = row.get("primary_location") or {}
        url = (
            row.get("doi")
            or (location.get("landing_page_url") if isinstance(location, dict) else "")
            or row.get("id")
            or ""
        )
        if isinstance(url, str) and url and not url.startswith("http"):
            url = f"https://doi.org/{url}" if not url.startswith("10.") else f"https://doi.org/{url}"
        item_id = str(row.get("id") or url or title)[-64:]
        items.append(
            Item(
                source="openalex",
                item_id=item_id,
                title=title,
                url=str(url),
                published=published[:10],
                summary=_abstract_from_inverted_index(row.get("abstract_inverted_index")),
                meta={"cited_by": int(row.get("cited_by_count") or 0)},
            )
        )
    return items


def fetch_openalex(query: str, *, limit: int, days: int, timeout: float) -> list[Item]:
    # Relevance sort surfaces old classics; the watch needs the recent window.
    since = (_now() - timedelta(days=max(1, int(days)))).date().isoformat()
    # `search` matches full text and surfaces off-topic records; the
    # title/abstract filter keeps the feed relevant.
    params = {
        "per_page": str(max(1, limit)),
        "filter": f"from_publication_date:{since},title_and_abstract.search:{query}",
        "sort": "publication_date:desc",
    }
    url = "https://api.openalex.org/works?" + urllib.parse.urlencode(params)
    try:
        payload = json.loads(_http_get(url, timeout=timeout))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
        raise SourceError("openalex", f"{type(exc).__name__}: {exc}") from exc
    return parse_openalex(payload, days=days)


def parse_semantic_scholar(payload: dict[str, Any], *, days: int = 30) -> list[Item]:
    items: list[Item] = []
    for row in payload.get("data") or []:
        title = _clean(row.get("title") or "", 300)
        if not title:
            continue
        year = str(row.get("year") or "")
        if year.isdigit() and int(year) < _now().year - 2:
            continue
        external = row.get("externalIds") or {}
        item_id = str(
            row.get("paperId")
            or (external.get("DOI") if isinstance(external, dict) else "")
            or title
        )[-64:]
        items.append(
            Item(
                source="semantic_scholar",
                item_id=item_id,
                title=title,
                url=str(row.get("url") or ""),
                published=year,
                summary=_clean(row.get("abstract") or ""),
                meta={"citations": int(row.get("citationCount") or 0)},
            )
        )
    return items


def fetch_semantic_scholar(query: str, *, limit: int, days: int, timeout: float) -> list[Item]:
    params = {
        "query": query,
        "limit": str(max(1, limit)),
        "fields": "title,abstract,year,url,citationCount,externalIds",
    }
    url = "https://api.semanticscholar.org/graph/v1/paper/search?" + urllib.parse.urlencode(params)
    try:
        payload = json.loads(_http_get(url, timeout=timeout))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
        raise SourceError("semantic_scholar", f"{type(exc).__name__}: {exc}") from exc
    return parse_semantic_scholar(payload, days=days)


def parse_hackernews(payload: dict[str, Any], *, days: int = 30) -> list[Item]:
    items: list[Item] = []
    for hit in payload.get("hits") or []:
        title = _clean(hit.get("title") or hit.get("story_title") or "", 300)
        if not title:
            continue
        created = str(hit.get("created_at") or "")
        if not _recent(created, days):
            continue
        object_id = str(hit.get("objectID") or hit.get("story_id") or title)
        url = (
            hit.get("url")
            or hit.get("story_url")
            or f"https://news.ycombinator.com/item?id={object_id}"
        )
        items.append(
            Item(
                source="hackernews",
                item_id=object_id,
                title=title,
                url=str(url),
                published=created[:10],
                meta={
                    "points": int(hit.get("points") or 0),
                    "comments": int(hit.get("num_comments") or 0),
                    "hn_url": f"https://news.ycombinator.com/item?id={object_id}",
                },
            )
        )
    return items


def fetch_hackernews(query: str, *, limit: int, days: int, timeout: float) -> list[Item]:
    params = {
        "query": query,
        "tags": "story",
        "hitsPerPage": str(max(1, limit)),
    }
    url = "https://hn.algolia.com/api/v1/search?" + urllib.parse.urlencode(params)
    try:
        payload = json.loads(_http_get(url, timeout=timeout))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
        raise SourceError("hackernews", f"{type(exc).__name__}: {exc}") from exc
    return parse_hackernews(payload, days=days)


def parse_github(payload: dict[str, Any], *, days: int = 30) -> list[Item]:
    items: list[Item] = []
    for row in payload.get("items") or []:
        name = str(row.get("full_name") or row.get("name") or "").strip()
        if not name:
            continue
        pushed = str(row.get("pushed_at") or row.get("updated_at") or "")
        if pushed and not _recent(pushed, days):
            continue
        items.append(
            Item(
                source="github",
                item_id=name.lower(),
                title=_clean(f"{name} — {row.get('description') or ''}", 300),
                url=str(row.get("html_url") or f"https://github.com/{name}"),
                published=pushed[:10],
                meta={"stars": int(row.get("stargazers_count") or 0)},
            )
        )
    return items


def fetch_github(query: str, *, limit: int, days: int, timeout: float) -> list[Item]:
    params = {
        "q": f"{query} in:name,description pushed:>={(_now() - timedelta(days=days)).date().isoformat()}",
        "sort": "stars",
        "order": "desc",
        "per_page": str(max(1, limit)),
    }
    url = "https://api.github.com/search/repositories?" + urllib.parse.urlencode(params)
    try:
        payload = json.loads(_http_get(url, timeout=timeout))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
        raise SourceError("github", f"{type(exc).__name__}: {exc}") from exc
    return parse_github(payload, days=days)


def parse_lobsters(payload: Any, *, days: int = 30) -> list[Item]:
    """Lobsters search returns a bare list of stories.

    The discussion page is the canonical URL (that is where the debate is);
    the linked article stays in `meta`.
    """
    items: list[Item] = []
    rows = payload if isinstance(payload, list) else (payload or {}).get("stories") or []
    for row in rows:
        if not isinstance(row, dict):
            continue
        title = _clean(row.get("title") or "", 300)
        if not title:
            continue
        created = str(row.get("created_at") or "")
        if created and not _recent(created, days):
            continue
        short_id = str(row.get("short_id") or "").strip()
        if not short_id:
            short_id = str(row.get("short_id_url") or "").rstrip("/").rsplit("/", 1)[-1]
        discussion = str(row.get("comments_url") or "").strip()
        if not discussion and short_id:
            discussion = f"https://lobste.rs/s/{short_id}"
        tags = row.get("tags") if isinstance(row.get("tags"), list) else []
        items.append(
            Item(
                source="lobsters",
                item_id=short_id or str(row.get("url") or title)[-64:],
                title=title,
                url=discussion or str(row.get("url") or ""),
                published=created[:10],
                meta={
                    "score": int(row.get("score") or 0),
                    "comments": int(row.get("comment_count") or 0),
                    "tags": [str(tag) for tag in tags[:6]],
                    "article_url": str(row.get("url") or ""),
                },
            )
        )
    return items


# Lobsters has no JSON search endpoint (search.json is 404, the HTML page is
# the only search). `newest.json` is open, keyless and cheap, so the feed is
# fetched once per run and filtered locally by topic terms.
_LOBSTERS_CACHE: dict[str, Any] = {"ts": 0.0, "rows": []}
_LOBSTERS_TTL = 300.0


def _lobsters_feed(*, timeout: float) -> list[dict[str, Any]]:
    now = time.time()
    cached = _LOBSTERS_CACHE.get("rows") or []
    if cached and now - float(_LOBSTERS_CACHE.get("ts") or 0.0) < _LOBSTERS_TTL:
        return cached
    try:
        payload = json.loads(_http_get("https://lobste.rs/newest.json", timeout=timeout))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
        raise SourceError("lobsters", f"{type(exc).__name__}: {exc}") from exc
    rows = [row for row in payload if isinstance(row, dict)] if isinstance(payload, list) else []
    _LOBSTERS_CACHE.update({"ts": now, "rows": rows})
    return rows


def fetch_lobsters(query: str, *, limit: int, days: int, timeout: float) -> list[Item]:
    rows = _lobsters_feed(timeout=timeout)
    terms = [t for t in re.split(r"[^a-z0-9]+", (query or "").lower()) if len(t) >= 3]
    matched: list[dict[str, Any]] = []
    for row in rows:
        haystack = " ".join(
            [
                str(row.get("title") or ""),
                str(row.get("description_plain") or ""),
                " ".join(str(tag) for tag in (row.get("tags") or [])),
            ]
        ).lower()
        if terms and not any(term in haystack for term in terms):
            continue
        matched.append(row)
    return parse_lobsters(matched, days=days)[: max(1, limit)]


FETCHERS: dict[str, Callable[..., list[Item]]] = {
    "arxiv": fetch_arxiv,
    "openalex": fetch_openalex,
    "semantic_scholar": fetch_semantic_scholar,
    "hackernews": fetch_hackernews,
    "lobsters": fetch_lobsters,
    "github": fetch_github,
}


def seen_marker(item: Item) -> str:
    return f"<!-- id:{item.source}:{item.item_id} -->"


def load_seen(out_dir: Path) -> set[str]:
    """Dedupe state = ids already written into any digest."""
    seen: set[str] = set()
    if not out_dir.is_dir():
        return seen
    pattern = re.compile(r"<!-- id:([^>]+?)\s*-->")
    for path in sorted(out_dir.glob("digest-*.md")):
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        for match in pattern.finditer(text):
            seen.add(match.group(1).strip())
    return seen


def dedupe(items: Iterable[Item], seen: set[str]) -> list[Item]:
    fresh: list[Item] = []
    for item in items:
        key = f"{item.source}:{item.item_id}"
        if key in seen:
            continue
        seen.add(key)
        fresh.append(item)
    return fresh


def collect(
    topics: Iterable[str],
    sources: Iterable[str],
    *,
    limit: int,
    days: int,
    timeout: float,
    delay: float,
    log: Callable[[str], None] | None = None,
) -> tuple[list[Item], list[dict[str, str]], dict[str, int]]:
    """Fetch all sources for all topics; isolate failures per source/topic."""
    emit = log or (lambda _msg: None)
    items: list[Item] = []
    errors: list[dict[str, str]] = []
    counts: dict[str, int] = {}
    requested = [s for s in sources if s in FETCHERS]
    for query in topics:
        for source in requested:
            try:
                rows = FETCHERS[source](query, limit=limit, days=days, timeout=timeout)
            except SourceError as exc:
                errors.append({"source": exc.source, "topic": query, "error": exc.message})
                emit(f"[warn] {exc.source} '{query}': {exc.message}")
            except Exception as exc:  # defensive: never kill the run
                errors.append(
                    {"source": source, "topic": query, "error": f"{type(exc).__name__}: {exc}"}
                )
                emit(f"[warn] {source} '{query}': {type(exc).__name__}")
            else:
                items.extend(rows)
                counts[source] = counts.get(source, 0) + len(rows)
            if delay > 0:
                time.sleep(delay)
    return items, errors, counts


def _digest_path(out_dir: Path, when: datetime) -> Path:
    return out_dir / f"digest-{when.date().isoformat()}.md"


def write_digest(
    out_dir: Path,
    new_items: list[Item],
    errors: list[dict[str, str]],
    counts: dict[str, int],
    topics: list[str],
    *,
    when: datetime | None = None,
) -> Path | None:
    """Append a run section. Returns the path, or None when there is nothing to report."""
    if not new_items and not errors:
        return None
    moment = when or _now()
    out_dir.mkdir(parents=True, exist_ok=True)
    path = _digest_path(out_dir, moment)
    lines: list[str] = []
    if not path.exists():
        lines.extend(
            [
                f"# Isaac Research Watch — {moment.date().isoformat()}",
                "",
                "Maschinell erzeugt von `scripts/research_watch.py`; Dedupe über",
                "`<!-- id:… -->`-Marker. Keine Bewertung, keine Faktenübernahme.",
                "",
            ]
        )
    lines.append(f"## Run {moment.strftime('%H:%M')} UTC")
    lines.append("")
    lines.append(f"- Quellen: {', '.join(f'{k}={v}' for k, v in sorted(counts.items())) or 'keine'}")
    lines.append(f"- Themen: {', '.join(topics)}")
    lines.append(f"- Neu: {len(new_items)}")
    lines.append("")
    grouped: dict[str, list[Item]] = {}
    for item in new_items:
        grouped.setdefault(item.source, []).append(item)
    for source in sorted(grouped):
        lines.append(f"### {source}")
        for item in grouped[source]:
            details = []
            if item.meta.get("stars"):
                details.append(f"★{item.meta['stars']}")
            if item.meta.get("points"):
                details.append(f"{item.meta['points']} points")
            if item.meta.get("citations"):
                details.append(f"{item.meta['citations']} citations")
            suffix = f" — {' · '.join(details)}" if details else ""
            lines.append(f"- [{item.title}]({item.url}) — {item.published or 'n/a'}{suffix}")
            if item.summary:
                lines.append(f"  {item.summary}")
            lines.append(f"  {seen_marker(item)}")
        lines.append("")
    if errors:
        lines.append("### source_errors")
        for err in errors:
            lines.append(f"- `{err['source']}` · {err['topic']}: {err['error'][:200]}")
        lines.append("")
    with path.open("a", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path


def write_latest(out_dir: Path, new_items: list[Item], errors: list[dict[str, str]]) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "latest.json"
    payload = {
        "generated_at": _now().isoformat(),
        "count": len(new_items),
        "items": [item.as_dict() for item in new_items],
        "source_errors": errors,
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def write_state(
    out_dir: Path,
    new_items: list[Item],
    errors: list[dict[str, str]],
    counts: dict[str, int],
    topics: Iterable[str],
    *,
    when: datetime | None = None,
) -> Path:
    """Explicit run state (observability only; dedupe uses digest markers).

    Written only when a run actually produced a digest, so an empty run leaves
    the working tree clean and cannot create a phantom commit.
    """
    moment = when or _now()
    path = out_dir / "state.json"
    payload = {
        "version": 1,
        "updated_at": moment.isoformat(),
        "last_run": {
            "new_items": len(new_items),
            "sources": dict(sorted(counts.items())),
            "topics": list(topics),
            "source_errors": len(errors),
        },
        "digests": sorted(p.name for p in out_dir.glob("digest-*.md")),
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_fixture_items(path: str) -> list[Item]:
    """Load deterministic items for tests/offline runs.

    Accepted shapes: a list of items, `{"items": [...]}`, or
    `{"arxiv": [...], "hackernews": [...]}`.
    """
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    rows: list[dict[str, Any]] = []
    if isinstance(data, list):
        rows = [row for row in data if isinstance(row, dict)]
    elif isinstance(data, dict):
        if isinstance(data.get("items"), list):
            rows = [row for row in data["items"] if isinstance(row, dict)]
        else:
            for source, entries in data.items():
                if not isinstance(entries, list):
                    continue
                for entry in entries:
                    if isinstance(entry, dict):
                        rows.append({**entry, "source": entry.get("source") or source})
    items: list[Item] = []
    for row in rows:
        source = str(row.get("source") or "fixture").strip()
        item_id = str(row.get("id") or row.get("item_id") or "").strip()
        title = _clean(str(row.get("title") or ""), 300)
        if not item_id or not title:
            continue
        items.append(
            Item(
                source=source,
                item_id=item_id,
                title=title,
                url=str(row.get("url") or ""),
                published=str(row.get("published") or ""),
                summary=_clean(str(row.get("summary") or "")),
                meta=dict(row.get("meta") or {}),
            )
        )
    return items


def load_topics(path: str, fallback: Iterable[str] = DEFAULT_TOPICS) -> list[str]:
    if not path:
        return list(fallback)
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"[warn] topics file ignored: {exc}", file=sys.stderr)
        return list(fallback)
    if isinstance(data, dict):
        data = data.get("topics") or []
    topics = [str(item).strip() for item in data if str(item).strip()]
    return topics or list(fallback)


def run_once(args: argparse.Namespace) -> int:
    out_dir = Path(args.out)
    topics = load_topics(args.topics_file)
    sources = [s.strip() for s in (args.sources or "").split(",") if s.strip()]
    unknown = [s for s in sources if s not in FETCHERS]
    if unknown:
        print(f"[warn] unknown sources ignored: {', '.join(unknown)}", file=sys.stderr)
        sources = [s for s in sources if s in FETCHERS]
    if not sources:
        print("[error] no valid sources", file=sys.stderr)
        return 1
    started = time.time()
    if args.fixtures:
        fixture_items = load_fixture_items(args.fixtures)
        items = []
        counts: dict[str, int] = {}
        errors: list[dict[str, str]] = []
        for source in sources:
            rows = [i for i in fixture_items if i.source == source][: max(1, args.max_per_source)]
            items.extend(rows)
            counts[source] = len(rows)
        items = dedupe(items, set())
    else:
        items, errors, counts = collect(
            topics,
            sources,
            limit=args.max_per_source,
            days=args.days,
            timeout=args.timeout,
            delay=args.delay,
            log=lambda msg: print(msg, file=sys.stderr),
        )
    seen = load_seen(out_dir)
    fresh = dedupe(items, seen)
    if args.dry_run:
        print(json.dumps([item.as_dict() for item in fresh], ensure_ascii=False, indent=2))
        print(
            f"[dry-run] fetched={len(items)} new={len(fresh)} errors={len(errors)} "
            f"in {time.time() - started:.1f}s",
            file=sys.stderr,
        )
        return 0 if counts or not errors else 1
    path = write_digest(out_dir, fresh, errors, counts, topics)
    # Only refresh latest.json when the digest changed; otherwise every empty
    # 30-minute run would dirty the branch and trigger a commit.
    if path is not None:
        write_latest(out_dir, fresh, errors)
        write_state(out_dir, fresh, errors, counts, topics)
    if path is None:
        print(
            f"[ok] no new items and no source errors ({len(counts)} sources, "
            f"{time.time() - started:.1f}s)",
            file=sys.stderr,
        )
    else:
        print(
            f"[ok] {len(fresh)} new items → {path} ({len(errors)} source errors, "
            f"{time.time() - started:.1f}s)",
            file=sys.stderr,
        )
    succeeded = len(counts) > 0 or not errors
    return 0 if succeeded else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Isaac research watch")
    parser.add_argument("--once", action="store_true", help="single run (default)")
    parser.add_argument("--loop", action="store_true", help="repeat every --interval seconds")
    parser.add_argument("--interval", type=int, default=1800, help="loop interval seconds")
    parser.add_argument("--out", default=os.getenv("ISAAC_RESEARCH_WATCH_DIR") or str(DEFAULT_OUT))
    parser.add_argument("--topics-file", default=os.getenv("ISAAC_RESEARCH_TOPICS_FILE", ""))
    parser.add_argument("--sources", default=",".join(DEFAULT_SOURCES))
    parser.add_argument("--max-per-source", type=int, default=4)
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT)
    parser.add_argument("--delay", type=float, default=DEFAULT_DELAY)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--fixtures",
        default=os.getenv("ISAAC_RESEARCH_FIXTURES", ""),
        help="JSON fixture file for deterministic/offline runs (tests, CI proof)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if not args.loop:
        return run_once(args)
    interval = max(60, int(args.interval))
    try:
        while True:
            code = run_once(args)
            print(f"[loop] exit={code}; sleeping {interval}s", file=sys.stderr)
            time.sleep(interval)
    except KeyboardInterrupt:
        print("[loop] stopped", file=sys.stderr)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
