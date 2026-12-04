from __future__ import annotations
import tests_isolation  # noqa: F401 — ISAAC_DATA_DIR zeigt auf ein prozess-eigenes Temp-Verzeichnis (Zyklus 17)


import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import config as config_module
import memory_usage
import provider_catalog
import skills
import tool_catalog
import tool_runtime
import research_watch


class TestDeclarativeSkills(unittest.TestCase):
    def setUp(self):
        skills.reset_skill_registry()

    def tearDown(self):
        skills.reset_skill_registry()

    def test_seed_skills_load_without_validation_errors(self):
        registry = skills.get_skill_registry(ROOT / "skills")
        self.assertEqual(registry.validation_errors(), [])
        names = registry.names()
        for expected in (
            "research-watch",
            "memory-curation",
            "provider-failover",
            "mcp-onboarding",
            "tool-intake",
            "skill-authoring",
        ):
            self.assertIn(expected, names)

    def test_frontmatter_supports_inline_and_block_lists(self):
        text = (
            "---\n"
            "name: demo-skill\n"
            "description: Demo\n"
            "intents: [research, code]\n"
            "triggers:\n"
            "  - alpha\n"
            "  - beta\n"
            "---\n"
            "Body text\n"
        )
        skill, error = skills.parse_skill(text)
        self.assertEqual(error, "")
        assert skill is not None
        self.assertEqual(skill.intents, ("research", "code"))
        self.assertEqual(skill.triggers, ("alpha", "beta"))
        self.assertEqual(skill.body, "Body text")

    def test_invalid_name_and_missing_description_are_rejected(self):
        bad_name, err = skills.parse_skill(
            "---\nname: Bad Name\ndescription: x\n---\nbody\n"
        )
        self.assertIsNone(bad_name)
        self.assertIn("ungültiger Skill-Name", err)
        no_desc, err = skills.parse_skill("---\nname: ok-name\n---\nbody\n")
        self.assertIsNone(no_desc)
        self.assertIn("description", err)

    def test_body_larger_than_limit_is_rejected(self):
        oversized, err = skills.parse_skill(
            "---\nname: big-skill\ndescription: x\n---\n" + ("a" * 20_001)
        )
        self.assertIsNone(oversized)
        self.assertIn("zu lang", err)

    def test_selection_matches_research_and_stays_small(self):
        registry = skills.get_skill_registry(ROOT / "skills")
        selected = [s.name for s in registry.select("neue arxiv papers", intent="research")]
        self.assertIn("research-watch", selected)
        self.assertLessEqual(len(selected), 2)
        unrelated = registry.select("wie backe ich brot", intent="chat")
        self.assertNotIn("research-watch", [s.name for s in unrelated])

    def test_context_block_is_metadata_only(self):
        registry = skills.get_skill_registry(ROOT / "skills")
        block = registry.context_block("arxiv research papers", intent="research")
        self.assertIn("[available_skills]", block)
        self.assertIn("research-watch", block)
        self.assertNotIn("## Ablauf", block)  # body stays on demand
        self.assertLessEqual(len(block), 900)

    def test_disable_flag_blanks_context(self):
        registry = skills.get_skill_registry(ROOT / "skills")
        with patch.dict(os.environ, {"ISAAC_SKILLS": "0"}, clear=False):
            self.assertEqual(registry.context_block("arxiv research", intent="research"), "")


class TestProviderCatalog(unittest.TestCase):
    def test_every_default_provider_has_catalog_metadata(self):
        with patch.dict(os.environ, {}, clear=True):
            defaults = config_module._provider_defaults_from_env()
        missing = provider_catalog.missing_catalog_entries(defaults.keys())
        self.assertEqual(missing, [])
        for provider_id in defaults:
            entry = provider_catalog.get_provider_capability(provider_id)
            self.assertIsNotNone(entry, provider_id)
            self.assertEqual(
                entry["provider_type"],
                defaults[provider_id].provider_type,
                provider_id,
            )

    def test_new_providers_are_key_gated_and_openai_compatible(self):
        with patch.dict(os.environ, {}, clear=True):
            defaults = config_module._provider_defaults_from_env()
        for provider_id in ("cerebras", "deepseek", "xai", "nvidia"):
            self.assertIn(provider_id, defaults)
            provider = defaults[provider_id]
            self.assertEqual(provider.provider_type, "openai_compat")
            self.assertEqual(provider.api_key, "")
            self.assertFalse(provider.available)

    def test_recommendation_prefers_research_strength(self):
        ranked = provider_catalog.recommend_providers(skills=["recherche"], free_only=False, limit=3)
        self.assertTrue(ranked)
        self.assertEqual(len(ranked), 3)
        self.assertIn("recherche", ranked[0]["matched"])
        self.assertNotIn(
            "ollama",
            {row["provider_id"] for row in ranked},
            "providers without research strength must not be recommended",
        )


class TestResearchToolCatalog(unittest.TestCase):
    def test_research_watch_bundle_ids_exist(self):
        ids = tool_catalog.bundle_catalog_ids("research_watch_pack")
        self.assertIn("public_arxiv_search", ids)
        for catalog_id in ids:
            self.assertIsNotNone(tool_catalog.get_catalog_item(catalog_id), catalog_id)

    def test_arxiv_query_format_is_encoded(self):
        payload = tool_catalog.registry_payload_from_catalog("public_arxiv_search")
        url = tool_runtime._build_tool_url(payload, "agent memory")
        self.assertIn("search_query=all%3Aagent+memory", url)
        self.assertIn("export.arxiv.org", url)

    def test_arxiv_catalog_entry_is_registerable(self):
        payload = tool_catalog.registry_payload_from_catalog("public_arxiv_search")
        self.assertEqual(payload["kind"], "search")
        self.assertEqual(payload["metadata"]["query_format"], "all:{query}")
        self.assertEqual(payload["query_param"], "search_query")


class TestMemoryUsage(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "usage.jsonl"
        self.env = patch.dict(
            os.environ,
            {"ISAAC_MEMORY_USAGE_PATH": str(self.path), "ISAAC_MEMORY_USAGE": "1"},
            clear=False,
        )
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def _context(self):
        return {
            "relevant_facts": [{"key": "a", "value": "secret-value"}],
            "active_directives": [],
            "relevant_procedures": [{"task_type": "chat"}],
            "semantic_context": "[external_memory]\n  - hint",
            "skill_context": "[available_skills]\n  - research-watch: x",
            "modulator_state": {"uncertainty": 0.2},
        }

    def test_record_persists_counts_but_not_content(self):
        event = memory_usage.record_retrieval(
            self._context(),
            user_input="mein privater satz",
            intent="research",
        )
        assert event is not None
        raw = self.path.read_text(encoding="utf-8")
        self.assertNotIn("mein privater satz", raw)
        self.assertNotIn("secret-value", raw)
        self.assertTrue(event["external_memory"])
        self.assertEqual(event["counts"]["relevant_facts"], 1)
        self.assertEqual(event["skill_hints"], 1)

    def test_snapshot_aggregates_and_flags_empty(self):
        memory_usage.record_retrieval(self._context(), intent="research")
        memory_usage.record_retrieval({}, intent="chat")
        report = memory_usage.snapshot(days=7)
        self.assertEqual(report["retrievals"], 2)
        self.assertEqual(report["empty_retrievals"], 1)
        self.assertEqual(report["by_intent"]["research"], 1)
        self.assertEqual(report["block_totals"]["relevant_facts"], 1)

    def test_flag_disables_writes(self):
        with patch.dict(os.environ, {"ISAAC_MEMORY_USAGE": "0"}, clear=False):
            self.assertIsNone(memory_usage.record_retrieval(self._context()))
        self.assertFalse(self.path.exists())


class TestMcpSurface(unittest.TestCase):
    def test_privilege_maps_match_registered_surface(self):
        from mcp_registry import (
            MCP_RESOURCE_PRIVILEGES,
            MCP_TOOL_PRIVILEGES,
            get_mcp_registry,
        )

        caps = get_mcp_registry().capabilities()
        self.assertEqual(set(caps["tools"]), set(MCP_TOOL_PRIVILEGES))
        self.assertEqual(set(caps["resources"]), set(MCP_RESOURCE_PRIVILEGES))

    def test_skills_providers_and_usage_resources_read(self):
        from mcp_registry import get_mcp_registry

        registry = get_mcp_registry()
        skills_read = registry.read_resource("resource://skills", limit=5)
        self.assertTrue(skills_read["ok"])
        self.assertGreaterEqual(skills_read["resource"]["count"], 6)
        self.assertEqual(skills_read["resource"]["errors"], [])

        providers_read = registry.read_resource("isaac://providers")
        self.assertTrue(providers_read["ok"])
        ids = {row["provider_id"] for row in providers_read["resource"]["providers"]}
        self.assertIn("cerebras", ids)

        usage_read = registry.read_resource("isaac://memory/usage")
        self.assertTrue(usage_read["ok"])
        self.assertIn("retrievals", usage_read["resource"])
        self.assertNotIn("file", usage_read["resource"])

    def test_skills_tool_lists_and_reads_one(self):
        from mcp_registry import get_mcp_registry

        registry = get_mcp_registry()
        listed = registry.invoke_tool("isaac.skills", {})
        self.assertTrue(listed["ok"])
        one = registry.invoke_tool("isaac.skills", {"name": "research-watch"})
        self.assertTrue(one["ok"])
        self.assertIn("## Ablauf", one["output"]["skills"][0]["body"])
        missing = registry.invoke_tool("isaac.skills", {"name": "does-not-exist"})
        self.assertFalse(missing["ok"])


class TestResearchWatch(unittest.TestCase):
    def setUp(self):
        clock = patch.object(
            research_watch, "_now",
            return_value=datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc),
        )
        clock.start()
        self.addCleanup(clock.stop)

    ATOM = """<?xml version="1.0" encoding="UTF-8"?>
    <feed xmlns="http://www.w3.org/2005/Atom">
      <entry>
        <id>http://arxiv.org/abs/2601.00001v1</id>
        <title>Agent   Memory
          Revisited</title>
        <published>2026-11-29T10:00:00Z</published>
        <summary> A new approach to episodic memory. </summary>
      </entry>
      <entry>
        <id>http://arxiv.org/abs/2001.00002v1</id>
        <title>Old Paper</title>
        <published>2020-01-01T10:00:00Z</published>
        <summary> stale </summary>
      </entry>
    </feed>"""

    def test_parse_arxiv_filters_old_and_normalizes(self):
        items = research_watch.parse_arxiv_feed(self.ATOM, days=30)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].item_id, "2601.00001v1")
        self.assertEqual(items[0].title, "Agent Memory Revisited")
        self.assertTrue(items[0].url.startswith("http://arxiv.org/abs/"))

    def test_future_dated_records_are_rejected(self):
        payload = {
            "results": [
                {
                    "id": "https://openalex.org/W-future",
                    "display_name": "Journal issue dated far ahead",
                    "publication_date": "2099-01-01",
                },
                {
                    "id": "https://openalex.org/W-ok",
                    "display_name": "Recent and relevant",
                    "publication_date": "2026-11-20",
                },
            ]
        }
        items = research_watch.parse_openalex(payload, days=365)
        self.assertEqual(len(items), 1)
        self.assertTrue(items[0].item_id.endswith("W-ok"))

    def test_lobsters_is_a_default_source(self):
        self.assertIn("lobsters", research_watch.DEFAULT_SOURCES)
        self.assertIn("lobsters", research_watch.FETCHERS)

    def test_parse_lobsters_uses_discussion_url_and_filters_old(self):
        payload = [
            {
                "short_id": "abc123",
                "title": "Agent memory in practice",
                "url": "https://example.org/post",
                "comments_url": "https://lobste.rs/s/abc123",
                "created_at": "2026-11-29T10:00:00Z",
                "score": 12,
                "comment_count": 7,
                "tags": ["ai", "memory"],
            },
            {
                "short_id": "stale",
                "title": "Old thread",
                "created_at": "2020-01-01T00:00:00Z",
            },
        ]
        items = research_watch.parse_lobsters(payload, days=30)
        self.assertEqual(len(items), 1)
        item = items[0]
        self.assertEqual(item.source, "lobsters")
        self.assertEqual(item.item_id, "abc123")
        self.assertEqual(item.url, "https://lobste.rs/s/abc123")
        self.assertEqual(item.meta["comments"], 7)
        self.assertEqual(item.meta["article_url"], "https://example.org/post")

    def test_fetch_lobsters_filters_the_newest_feed_locally(self):
        rows = [
            {
                "short_id": "a1",
                "title": "Notes on agent memory",
                "created_at": "2026-11-30T08:00:00.000-06:00",
                "tags": ["ai"],
            },
            {
                "short_id": "b2",
                "title": "Roc version 0.1.0",
                "created_at": "2026-11-30T06:52:37.778-06:00",
                "tags": ["release"],
            },
        ]
        with patch.object(research_watch, "_lobsters_feed", return_value=rows):
            items = research_watch.fetch_lobsters("agent memory", limit=4, days=30, timeout=1.0)
        self.assertEqual([item.item_id for item in items], ["a1"])
        self.assertEqual(items[0].url, "https://lobste.rs/s/a1")

    def test_parse_lobsters_builds_discussion_url_from_short_id(self):
        items = research_watch.parse_lobsters(
            [{"short_id": "xyz789", "title": "MCP debate", "created_at": "2026-11-30T08:00:00Z"}],
            days=30,
        )
        self.assertEqual(items[0].url, "https://lobste.rs/s/xyz789")
        self.assertEqual(items[0].published, "2026-11-30")

    def test_openalex_inverted_abstract_and_dedupe(self):
        payload = {
            "results": [
                {
                    "id": "https://openalex.org/W1",
                    "display_name": "Tool Policies",
                    "publication_date": "2026-11-20",
                    "cited_by_count": 7,
                    "abstract_inverted_index": {"Tool": [0], "policies": [1]},
                }
            ]
        }
        items = research_watch.parse_openalex(payload, days=60)
        self.assertEqual(items[0].summary, "Tool policies")
        seen = set()
        fresh = research_watch.dedupe(items + items, seen)
        self.assertEqual(len(fresh), 1)

    def test_digest_roundtrip_and_seen_markers(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            item = research_watch.Item(
                source="arxiv",
                item_id="2601.00001v1",
                title="Agent Memory",
                url="https://arxiv.org/abs/2601.00001v1",
                published="2026-11-29",
            )
            path = research_watch.write_digest(
                out,
                [item],
                [],
                {"arxiv": 1},
                ["agent memory"],
                when=datetime(2026, 11, 30, 3, 0, tzinfo=timezone.utc),
            )
            assert path is not None
            self.assertTrue(path.exists())
            research_watch.write_latest(out, [item], [])
            seen = research_watch.load_seen(out)
            self.assertIn("arxiv:2601.00001v1", seen)
            self.assertEqual(research_watch.dedupe([item], seen), [])
            latest = json.loads((out / "latest.json").read_text(encoding="utf-8"))
            self.assertEqual(latest["count"], 1)

    def test_empty_run_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(research_watch.write_digest(Path(tmp), [], [], {}, ["x"]))

    def test_fixture_run_writes_digest_state_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out = root / "research_digests"
            fixtures = root / "fixtures.json"
            fixtures.write_text(
                json.dumps(
                    [
                        {"source": "arxiv", "id": "A-1", "title": "A", "url": "https://e/a"},
                        {"source": "arxiv", "id": "B-1", "title": "B", "url": "https://e/b"},
                    ]
                ),
                encoding="utf-8",
            )
            argv = [
                "--once",
                "--fixtures",
                str(fixtures),
                "--sources",
                "arxiv",
                "--out",
                str(out),
                "--max-per-source",
                "10",
            ]
            self.assertEqual(research_watch.main(argv), 0)
            digest = next(out.glob("digest-*.md"))
            first_text = digest.read_text(encoding="utf-8")
            self.assertIn("id:arxiv:A-1", first_text)
            state = json.loads((out / "state.json").read_text(encoding="utf-8"))
            self.assertEqual(state["last_run"]["new_items"], 2)
            self.assertEqual(state["digests"], [digest.name])

            # Same feed, immediately again: nothing new, nothing rewritten.
            self.assertEqual(research_watch.main(argv), 0)
            self.assertEqual(digest.read_text(encoding="utf-8"), first_text)
            self.assertEqual(len(list(out.glob("digest-*.md"))), 1)

    def test_mixed_feed_reports_only_new_items(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out = root / "research_digests"
            old = [
                {"source": "arxiv", "id": "A-1", "title": "A", "url": "https://e/a"},
                {"source": "arxiv", "id": "B-1", "title": "B", "url": "https://e/b"},
            ]
            fresh = old + [
                {"source": "arxiv", "id": "C-2", "title": "C", "url": "https://e/c"}
            ]
            first = root / "first.json"
            first.write_text(json.dumps(old), encoding="utf-8")
            second = root / "second.json"
            second.write_text(json.dumps(fresh), encoding="utf-8")
            base = ["--once", "--sources", "arxiv", "--out", str(out), "--max-per-source", "10"]
            self.assertEqual(research_watch.main(base + ["--fixtures", str(first)]), 0)
            self.assertEqual(research_watch.main(base + ["--fixtures", str(second)]), 0)
            text = "".join(p.read_text(encoding="utf-8") for p in out.glob("digest-*.md"))
            self.assertEqual(text.count("id:arxiv:A-1"), 1)
            self.assertIn("id:arxiv:C-2", text)
            state = json.loads((out / "state.json").read_text(encoding="utf-8"))
            self.assertEqual(state["last_run"]["new_items"], 1)

    def test_source_errors_are_reported_in_digest(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = research_watch.write_digest(
                Path(tmp),
                [],
                [{"source": "arxiv", "topic": "x", "error": "429"}],
                {},
                ["x"],
                when=datetime(2026, 11, 30, 4, 0, tzinfo=timezone.utc),
            )
            assert path is not None
            self.assertIn("source_errors", path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
