# Firecrawl Research Intelligence

**Status:** implementation on feature branch; requires the owner's Firecrawl API key before live execution.

## Purpose

Firecrawl is an external research and data-acquisition adapter for Isaac. It augments the existing keyless Research Watch collectors; it does not replace arXiv, OpenAlex, Hacker News, Lobsters, or GitHub. It provides two read-only paths:

1. **Research radar:** Firecrawl Search retrieves research and developer-index results. The script normalizes titles, URLs, dates, and snippets into the existing research_digests/digest-YYYY-MM-DD.md format and deduplicates by stable URL-derived IDs.
2. **Model/provider radar:** Firecrawl Alexandria retrieves open-weight model benchmark records, provider-specific endpoints for the top five distinct model releases, and a separate pricing catalogue. It writes dated Markdown and JSON snapshots under research_digests/.

## Architecture boundary

- firecrawl_client.py is a small stdlib HTTP adapter for Firecrawl API v2 (/search, /scrape).
- scripts/firecrawl_research.py is an explicit CLI entry point for research collection and model/provider comparison.
- .github/workflows/firecrawl-research.yml schedules research collection every six hours and allows manual model-radar runs.
- Research output is untrusted external evidence. Nothing is automatically admitted to memory.py, used to change provider configuration, or converted into executable tools.
- This is category **B (infrastructure)** with category **C (observability/output)**. It is not a new category-A kernel capability.

## Credentials

Isaac needs its own Firecrawl API key. The Firecrawl OAuth connection used by ChatGPT is not shared with Isaac and is not copied into the repository.

- Local: set FIRECRAWL_API_KEY in the process environment or in the ignored .env / .env.local file loaded by the script.
- GitHub Actions: add a repository Actions secret named FIRECRAWL_API_KEY.
- Never commit the key, put it in mcp_config.json, or include it in logs/issues.
- If the GitHub secret is absent, the scheduled workflow skips Firecrawl rather than failing or falling back to another credential.

## Commands

    # Research and developer radar (two Firecrawl search requests)
    python3 scripts/firecrawl_research.py --days 30 --out research_digests

    # Compare open-weight models and provider endpoints (manual; Alexandria calls)
    python3 scripts/firecrawl_research.py --models --limit 20 --out research_digests

    # Inspect normalized search results without writing digest files
    python3 scripts/firecrawl_research.py --dry-run --out research_digests

The scheduled workflow runs research mode every six hours. Model/provider comparison is manual via GitHub Actions → **Firecrawl Research Intelligence** → Run workflow → mode=models; this avoids silently scheduling a larger set of billed Alexandria calls.

## Evidence and cost controls

- Research mode makes two search requests per run: one research category and one developer category. Both use a 30-day date window by default; the CLI can override it with --days.
- Model mode runs one open-weight model search, up to five provider-endpoint lookups (one per selected model release), and one additional pricing lookup. The live provider price and credit usage determine actual cost.
- Firecrawl's API response, provider errors, and result links are retained in the output snapshot. No result is represented as independently validated.
- Dedupe prevents the same URL/source pair from being appended repeatedly to daily digests.
- The API key is injected only through the process environment and sent as a Bearer token over HTTPS.
- The client uses Firecrawl API v2 directly and adds no new Python dependency.

## Activation checklist

1. Add the FIRECRAWL_API_KEY repository secret.
2. Merge the feature branch into main so GitHub can activate the scheduled workflow.
3. Run the workflow manually in research mode and inspect the resulting research-watch branch digest.
4. Run models mode and inspect the model/provider Markdown and JSON snapshots.
5. Only after source quality and credit use are reviewed should any research candidate be considered for Isaac's typed memory admission workflow.

## Explicit non-goals

- No automatic memory writes or belief admission.
- No automatic provider switching or changes to config.py / provider_catalog.py.
- No autonomous code edits, commits, PRs, or execution based on scraped content.
- No reuse of ChatGPT's OAuth session or credentials.
