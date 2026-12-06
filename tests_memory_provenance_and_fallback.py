"""Regression tests: fact provenance/validity/conflicts + provider error classes.

Covered guarantees:
  - every fact carries provenance (source/agent/tool/session) and validity
    (valid_from/valid_until), also for rows written before this schema existed
  - expired entries are marked and demoted, never silently treated as current
  - contradicting values are preserved append-only and surfaced as a conflict
    with both claims and their timestamps (no silent merge/overwrite)
  - all of that works with ISAAC_DISABLE_VECTOR_MEMORY=1 (no vector backend)
  - relay separates context-window failures (shrink prompt, no backoff) from
    rate-limit/quota failures (backoff) and offline/other errors
"""

from __future__ import annotations
import tests_isolation  # noqa: F401 — ISAAC_DATA_DIR zeigt auf ein prozess-eigenes Temp-Verzeichnis (Zyklus 17)


import asyncio
import os
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("ISAAC_DISABLE_VECTOR_MEMORY", "1")

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import memory as memory_module
import relay as relay_module
from memory import Memory
from relay import (
    ProviderErr,
    ProviderHealth,
    RateLimitErr,
    ResponseCache,
    classify_provider_error,
)


def _ts(delta_days: float = 0.0) -> str:
    return (datetime.now() + timedelta(days=delta_days)).strftime("%Y-%m-%d %H:%M:%S")


class TestFactProvenanceAndValidity(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "isaac.db"
        self.env = patch.dict(
            os.environ,
            {
                "ISAAC_DISABLE_VECTOR_MEMORY": "1",
                "ISAAC_MEMORY_USAGE_PATH": str(Path(self.tmp.name) / "usage.jsonl"),
            },
            clear=False,
        )
        self.env.start()
        self.db_patch = patch.object(memory_module, "DB_PATH", self.db_path)
        self.db_patch.start()
        self.mem = Memory()

    def tearDown(self):
        self.db_patch.stop()
        self.env.stop()
        self.tmp.cleanup()

    def test_new_fact_records_provenance_and_validity(self):
        self.mem.set_fact(
            "tool.policy",
            "shell gesperrt",
            source="agent",
            agent="executor",
            tool="tool_runtime",
            session="session-42",
        )
        record = self.mem.get_fact_record("tool.policy")
        assert record is not None
        self.assertEqual(record["value"], "shell gesperrt")
        self.assertEqual(record["provenance"]["source"], "agent")
        self.assertEqual(record["provenance"]["agent"], "executor")
        self.assertEqual(record["provenance"]["tool"], "tool_runtime")
        self.assertEqual(record["provenance"]["session"], "session-42")
        self.assertTrue(record["validity"]["valid_from"])
        self.assertEqual(record["validity"]["valid_until"], "")
        self.assertFalse(record["validity"]["expired"])
        self.assertFalse(record["stale"])
        self.assertFalse(record["conflict"]["open"])

    def test_legacy_row_gets_provenance_and_validity_on_read(self):
        with memory_module._conn() as con:
            con.execute(
                "INSERT INTO facts (ts, key, value, source, confidence, updated) "
                "VALUES (?,?,?,?,?,?)",
                ("2026-11-01 10:00:00", "legacy.fact", "alter stand", "steffen", 1.0,
                 "2026-11-01 10:00:00"),
            )
        record = self.mem.get_fact_record("legacy.fact")
        assert record is not None
        self.assertEqual(record["provenance"]["source"], "steffen")
        self.assertEqual(record["provenance"]["origin"], "legacy")
        self.assertEqual(record["validity"]["valid_from"], "2026-11-01 10:00:00")

    def test_expired_fact_is_marked_and_demoted(self):
        self.mem.set_fact(
            "deploy.target",
            "render-old",
            source="config",
            valid_until=_ts(-2),
        )
        self.mem.set_fact("deploy.target.current", "render-new", source="owner")

        record = self.mem.get_fact_record("deploy.target")
        assert record is not None
        self.assertTrue(record["validity"]["expired"])
        self.assertTrue(record["stale"])
        self.assertIsNone(self.mem.get_fact("deploy.target", include_stale=False))
        self.assertEqual(self.mem.get_fact("deploy.target"), "render-old")

        hits = self.mem.search_facts("deploy target", limit=5)
        by_key = {hit["key"]: hit for hit in hits}
        self.assertIn("deploy.target", by_key)
        self.assertTrue(by_key["deploy.target"]["stale"])
        stale_positions = [i for i, hit in enumerate(hits) if hit.get("stale")]
        fresh_positions = [i for i, hit in enumerate(hits) if not hit.get("stale")]
        self.assertTrue(stale_positions)
        self.assertTrue(fresh_positions)
        self.assertGreater(min(stale_positions), max(fresh_positions))

    def test_conflicting_values_are_marked_not_merged(self):
        self.mem.set_fact("owner.city", "Berlin", source="agent", agent="relay")
        self.mem.set_fact("owner.city", "Hamburg", source="agent", agent="search")

        record = self.mem.get_fact_record("owner.city")
        assert record is not None
        self.assertEqual(record["value"], "Hamburg")
        conflict = record["conflict"]
        self.assertTrue(conflict["open"])
        self.assertEqual(conflict["older"]["value"], "Berlin")
        self.assertEqual(conflict["newer"]["value"], "Hamburg")
        self.assertNotEqual(conflict["older"]["value"], conflict["newer"]["value"])
        self.assertLessEqual(conflict["older"]["ts"], conflict["newer"]["ts"])
        self.assertEqual(conflict["older"]["provenance"]["agent"], "relay")
        self.assertEqual(conflict["newer"]["provenance"]["agent"], "search")

        logged = self.mem.list_fact_conflicts("owner.city")
        self.assertEqual(len(logged), 1)
        self.assertEqual(logged[0]["old_value"], "Berlin")
        self.assertEqual(logged[0]["new_value"], "Hamburg")
        self.assertEqual(logged[0]["status"], "open")

        hits = {hit["key"]: hit for hit in self.mem.search_facts("owner city", limit=5)}
        self.assertTrue(hits["owner.city"]["conflict"]["open"])

    def test_owner_confirmation_resolves_open_conflict(self):
        self.mem.set_fact("owner.city", "Berlin", source="agent")
        self.mem.set_fact("owner.city", "Hamburg", source="agent")
        self.assertTrue(self.mem.get_fact_record("owner.city")["conflict"]["open"])

        self.mem.set_fact("owner.city", "Hamburg", source="owner")
        record = self.mem.get_fact_record("owner.city")
        self.assertFalse(record["conflict"]["open"])
        self.assertEqual(self.mem.list_fact_conflicts("owner.city"), [])
        history = self.mem.list_fact_conflicts("owner.city", status="resolved_owner")
        self.assertEqual(len(history), 1)

    def test_resolve_fact_conflict_can_restore_older_claim(self):
        self.mem.set_fact("owner.city", "Berlin", source="agent")
        self.mem.set_fact("owner.city", "Hamburg", source="agent")
        self.assertTrue(self.mem.resolve_fact_conflict("owner.city", keep="old"))
        record = self.mem.get_fact_record("owner.city")
        self.assertEqual(record["value"], "Berlin")
        self.assertFalse(record["conflict"]["open"])

    def test_retrieval_context_shows_provenance_and_conflict(self):
        self.mem.set_fact(
            "memory.provenance",
            "Herkunft wird gespeichert",
            source="agent",
            tool="memory",
            session="s1",
        )
        ctx = self.mem.build_retrieval_context("memory provenance", intent="chat")
        block = self.mem.format_retrieval_context(ctx)
        self.assertIn("[relevant_facts]", block)
        self.assertIn("quelle=agent", block)
        self.assertIn("tool=memory", block)
        self.assertIn("session=s1", block)

        self.mem.set_fact("memory.provenance", "Herkunft ist optional", source="agent")
        conflict_block = self.mem.format_retrieval_context(
            self.mem.build_retrieval_context("memory provenance", intent="chat")
        )
        self.assertIn("KONFLIKT", conflict_block)
        self.assertIn("Herkunft wird gespeichert", conflict_block)

    def test_retrieval_context_marks_expired_facts(self):
        self.mem.set_fact(
            "memory.expiry",
            "veralteter wert",
            source="agent",
            valid_until=_ts(-1),
        )
        block = self.mem.format_retrieval_context(
            self.mem.build_retrieval_context("memory expiry", intent="chat")
        )
        self.assertIn("memory.expiry", block)
        self.assertIn("ABGELAUFEN", block)


def _relay_stub(max_retries: int = 3):
    relay = object.__new__(relay_module.AsyncRelay)
    relay.cfg = SimpleNamespace(relay=SimpleNamespace(max_retries=max_retries))
    relay._health = {"groq": ProviderHealth()}
    relay.cache = ResponseCache(ttl=0)
    relay._limiters = {}
    relay._session = None
    relay._record_guardrail_failure = lambda **kwargs: None
    return relay


async def _run_loop(relay, *, prompt: str):
    return await relay._ask_dispatch_loop(
        ask_t0=time.perf_counter(),
        prov_name="groq",
        prov_cfg=SimpleNamespace(provider_id="groq", name="groq"),
        full_prompt=prompt,
        system="system",
        use_cache=False,
        model_override=None,
        model_name="model",
        limiter=None,
        approx_tokens=10,
        task_id="test",
        span=None,
        finish_chat_span=None,
        token_split=lambda actual, text: (1, 1, 2),
    )


class TestProviderErrorClassification(unittest.TestCase):
    def test_context_window_messages(self):
        for message in (
            "groq 400: context_length_exceeded",
            "This model's maximum context length is 8192 tokens",
            "prompt is too long: 200000 tokens > 128000 maximum",
        ):
            self.assertEqual(classify_provider_error(message), "context_window", message)

    def test_rate_limit_messages(self):
        for message in (
            "429 Too Many Requests",
            "rate limit reached for model",
            "insufficient_quota: you exceeded your current quota",
            "RESOURCE_EXHAUSTED",
        ):
            self.assertEqual(classify_provider_error(message), "rate_limit", message)

    def test_offline_and_unknown(self):
        self.assertEqual(classify_provider_error("Connection refused"), "offline")
        self.assertEqual(classify_provider_error("ungültige Antwortstruktur"), "other")

    def test_shrink_keeps_head_and_tail(self):
        prompt = ("A" * 1000) + "MITTE" + ("B" * 1000)
        shrunk = relay_module.shrink_prompt_for_context(prompt)
        self.assertLess(len(shrunk), len(prompt))
        self.assertTrue(shrunk.startswith("A"))
        self.assertTrue(shrunk.endswith("B"))
        self.assertNotIn("MITTE", shrunk)


class TestProviderFallbackReactions(unittest.TestCase):
    def test_context_window_shrinks_prompt_without_backoff(self):
        relay = _relay_stub(max_retries=3)
        prompts: list[str] = []

        async def fake_dispatch(cfg, prompt, system, model_override=None):
            prompts.append(prompt)
            if len(prompts) == 1:
                raise ProviderErr("groq 400: context_length_exceeded")
            return "ok", 5

        relay._dispatch = fake_dispatch
        sleeps: list[float] = []

        async def fake_sleep(seconds):
            sleeps.append(seconds)

        with patch.object(relay_module.asyncio, "sleep", fake_sleep):
            result = asyncio.run(_run_loop(relay, prompt="X" * 4000))

        self.assertEqual(result, "ok")
        self.assertEqual(len(prompts), 2)
        self.assertLess(len(prompts[1]), len(prompts[0]))
        self.assertEqual(sleeps, [], "context window must not back off")

    def test_rate_limit_error_backs_off_and_keeps_prompt(self):
        relay = _relay_stub(max_retries=2)
        prompts: list[str] = []

        async def fake_dispatch(cfg, prompt, system, model_override=None):
            prompts.append(prompt)
            raise ProviderErr("429 Too Many Requests: rate limit reached")

        relay._dispatch = fake_dispatch
        sleeps: list[float] = []

        async def fake_sleep(seconds):
            sleeps.append(seconds)

        with patch.object(relay_module.asyncio, "sleep", fake_sleep):
            result = asyncio.run(_run_loop(relay, prompt="Y" * 4000))

        self.assertTrue(result.startswith("[RELAY"))
        self.assertEqual(sleeps, [5], "rate limit must back off once before the last attempt")
        self.assertEqual(prompts[0], prompts[1], "rate limit must not rewrite the prompt")

    def test_quota_error_in_body_is_treated_as_rate_limit(self):
        relay = _relay_stub(max_retries=2)
        prompts: list[str] = []

        async def fake_dispatch(cfg, prompt, system, model_override=None):
            prompts.append(prompt)
            raise ProviderErr("gemini 429: insufficient_quota for this project")

        relay._dispatch = fake_dispatch
        sleeps: list[float] = []

        async def fake_sleep(seconds):
            sleeps.append(seconds)

        with patch.object(relay_module.asyncio, "sleep", fake_sleep):
            result = asyncio.run(_run_loop(relay, prompt="Z" * 4000))

        self.assertTrue(result.startswith("[RELAY"))
        self.assertEqual(sleeps, [5])
        self.assertEqual(prompts[0], prompts[1])

    def test_typed_rate_limit_uses_backoff(self):
        relay = _relay_stub(max_retries=2)

        async def fake_dispatch(cfg, prompt, system, model_override=None):
            raise RateLimitErr("groq Rate Limit")

        relay._dispatch = fake_dispatch
        sleeps: list[float] = []

        async def fake_sleep(seconds):
            sleeps.append(seconds)

        with patch.object(relay_module.asyncio, "sleep", fake_sleep):
            result = asyncio.run(_run_loop(relay, prompt="P" * 1000))

        self.assertTrue(result.startswith("[RELAY"))
        # Typed RateLimitErr backs off after every attempt (unchanged behaviour).
        self.assertEqual(sleeps, [5, 10])


if __name__ == "__main__":
    unittest.main()
