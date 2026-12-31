"""Small, dependency-free Firecrawl v2 client for Isaac's research tooling.

The API key is read from FIRECRAWL_API_KEY and is never included in errors or
logs. This module is infrastructure only; it does not grant tool permissions
or write to Isaac's memory.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any, Callable, Iterable


API_BASE_URL = "https://api.firecrawl.dev/v2"


class FirecrawlError(RuntimeError):
    """Base error for configuration, transport, and API failures."""


class FirecrawlClient:
    def __init__(
        self,
        api_key: str | None = None,
        *,
        timeout: float = 30.0,
        opener: Callable[..., Any] | None = None,
    ) -> None:
        key = api_key if api_key is not None else os.getenv("FIRECRAWL_API_KEY", "")
        self._api_key = str(key or "").strip()
        if not self._api_key:
            raise FirecrawlError("FIRECRAWL_API_KEY is not configured")
        self.timeout = max(1.0, float(timeout))
        self._opener = opener or urllib.request.urlopen

    def _post(self, endpoint: str, payload: dict[str, Any]) -> dict[str, Any]:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(
            f"{API_BASE_URL}/{endpoint.lstrip('/')}",
            data=body,
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": "IsaacResearchIntelligence/1.0",
            },
            method="POST",
        )
        try:
            with self._opener(request, timeout=self.timeout) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            # Never include request headers or the API key in surfaced errors.
            detail = ""
            try:
                parsed = json.loads(exc.read().decode("utf-8", errors="replace"))
                if isinstance(parsed, dict):
                    detail = str(parsed.get("error") or parsed.get("message") or "")[:240]
            except Exception:
                pass
            suffix = f": {detail}" if detail else ""
            raise FirecrawlError(f"Firecrawl HTTP {exc.code}{suffix}") from None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise FirecrawlError(f"Firecrawl transport failure: {type(exc).__name__}") from None

        try:
            result = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise FirecrawlError("Firecrawl returned invalid JSON") from None
        if not isinstance(result, dict):
            raise FirecrawlError("Firecrawl returned an unexpected response shape")
        if result.get("success") is False or result.get("error"):
            code = str(result.get("code") or "api_error")[:80]
            detail = str(result.get("error") or "request failed")[:240]
            raise FirecrawlError(f"Firecrawl {code}: {detail}")
        return result

    def search(
        self,
        query: str,
        *,
        limit: int = 10,
        sources: Iterable[str] = ("web",),
        categories: Iterable[str] = (),
        lane: str = "instant",
        tool_detail: str = "compact",
        date_range: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        query = str(query or "").strip()
        if not query:
            raise ValueError("query must not be empty")
        if not 1 <= int(limit) <= 100:
            raise ValueError("limit must be between 1 and 100")
        source_rows = [{"type": str(item).strip()} for item in sources if str(item).strip()]
        if not source_rows:
            raise ValueError("at least one search source is required")
        payload: dict[str, Any] = {
            "query": query,
            "limit": int(limit),
            "sources": source_rows,
            "lane": lane,
            "highlights": True,
        }
        category_rows = [str(item).strip() for item in categories if str(item).strip()]
        if category_rows:
            payload["categories"] = category_rows
        if date_range:
            payload["date"] = dict(date_range)
        if any(row["type"] == "alexandria" for row in source_rows):
            payload["toolDetail"] = tool_detail
        return self._post("search", payload)

    def scrape(
        self,
        url: str,
        *,
        formats: Iterable[str] = ("markdown",),
        max_age: int = 0,
    ) -> dict[str, Any]:
        target = str(url or "").strip()
        if not target.startswith(("https://", "http://")):
            raise ValueError("url must be an absolute HTTP(S) URL")
        payload = {"url": target, "formats": list(formats), "maxAge": max(0, int(max_age))}
        return self._post("scrape", payload)

    def run_alexandria(
        self,
        provider: str,
        capability: str,
        options: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        provider_name = str(provider or "").strip()
        capability_name = str(capability or "").strip()
        if not provider_name or not capability_name:
            raise ValueError("provider and capability are required")
        # Firecrawl v2's Alexandria request is intentionally isolated: its
        # schema rejects url, formats, and ordinary scrape options alongside it.
        return self._post(
            "scrape",
            {
                "alexandria": {
                    "provider": provider_name,
                    "capability": capability_name,
                    "options": dict(options or {}),
                }
            },
        )
