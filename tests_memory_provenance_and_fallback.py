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
from contextlib import contextmanager
import hashlib
import json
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
        normal_chat=False,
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




def _fixture_semantic_evaluator(*, claim, quote, source_text, **kwargs):
    """Deterministic test verifier: exact verbatim claim-in-quote support."""
    norm = lambda value: " ".join(str(value or "").lower().split())
    claim_n, quote_n = norm(claim), norm(quote)
    if not claim_n or not quote_n or claim_n not in quote_n:
        return {
            "verdict": "unsupported",
            "supports_claim": False,
            "contradicts_claim": False,
            "reason": "fixture_claim_not_in_quote",
        }
    return {
        "verdict": "supported",
        "supports_claim": True,
        "contradicts_claim": False,
        "reason": "fixture_exact_support",
    }


class TestMemoryAdmissionAndProcedureFreshness(unittest.TestCase):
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
        self.trusted_sources_path = Path(self.tmp.name) / "trusted_memory_sources.json"
        self.trusted_registry_patch = patch.object(
            memory_module, "TRUSTED_MEMORY_SOURCES_PATH", self.trusted_sources_path
        )
        self.trusted_registry_patch.start()
        self._trusted_sources = {}
        self._registered_verifiers = []
        for verifier_id in (
            "deterministic-fixture-verifier/1",
            "fixture-verifier/1",
        ):
            memory_module.register_semantic_verifier(
                verifier_id,
                version="1",
                method="deterministic-fixture-support",
                evaluator=_fixture_semantic_evaluator,
            )
            self._registered_verifiers.append(verifier_id)
        self.mem = Memory()

    def tearDown(self):
        for verifier_id in self._registered_verifiers:
            memory_module.unregister_semantic_verifier(verifier_id)
        self.trusted_registry_patch.stop()
        self.db_patch.stop()
        self.env.stop()
        self.tmp.cleanup()

    def _trust_fixture_source(self, source_id: str, source_text: str):
        digest = hashlib.sha256(source_text.encode("utf-8")).hexdigest()
        self._trusted_sources[source_id] = {"sha256": digest}
        self.trusted_sources_path.write_text(
            json.dumps({
                "schema": "isaac.trusted_memory_sources.v1",
                "sources": self._trusted_sources,
            }),
            encoding="utf-8",
        )
        os.chmod(self.trusted_sources_path, 0o600)

    def test_epistemic_memory_is_tentative_until_source_support_is_admitted(self):
        entry = self.mem.add_epistemic_memory(
            key="synthetic.policy",
            value="Eine signierte Freigabe ist erforderlich.",
            epistemic_class="FACT",
            source="synthetic-test",
            source_authority="trusted_source",
        )

        self.assertEqual(entry.admission_status, "TENTATIVE")
        self.assertEqual(self.mem.search_epistemic_memories("synthetic.policy"), [])
        self.assertEqual(
            len(self.mem.search_epistemic_memories(
                "synthetic.policy", include_unadmitted=True
            )),
            1,
        )

        source_text = "POLICY-B: Eine signierte Freigabe ist erforderlich."
        self._trust_fixture_source("policy-b-fixture", source_text)
        admitted = self.mem.admit_epistemic_memory(
            entry.memory_id,
            source_id="policy-b-fixture",
            source_text=source_text,
            source_hash=hashlib.sha256(source_text.encode("utf-8")).hexdigest(),
            supporting_quote="Eine signierte Freigabe ist erforderlich.",
            trusted_source=True,
            semantic_verification="passed",
            verifier_id="deterministic-fixture-verifier/1",
            policy_version="POLICY-B",
            policy_fingerprint="POLICY-B",
        )

        self.assertEqual(admitted.admission_status, "ADMITTED")
        self.assertEqual(admitted.admission_evidence["source_id"], "policy-b-fixture")
        self.assertEqual(
            [
                item.memory_id
                for item in self.mem.search_epistemic_memories(
                    "synthetic.policy",
                    current_policy_fingerprint="POLICY-B",
                )
            ],
            [entry.memory_id],
        )

        # A fresh Memory instance must load the same admission state from SQLite.
        reloaded = Memory().get_epistemic_memory(entry.memory_id)
        self.assertEqual(reloaded.admission_status, "ADMITTED")
        self.assertEqual(reloaded.admission_evidence["source_hash"], admitted.admission_evidence["source_hash"])

    def test_admitted_memory_is_not_retrieved_after_source_revocation(self):
        entry, admitted = self._admit_fixture(
            "synthetic.revoked-source",
            "A signed authorization is required.",
            "Policy B: A signed authorization is required.",
            "A signed authorization is required.",
        )
        self.assertEqual(admitted.admission_status, "ADMITTED")

        self._trusted_sources = {}
        self.trusted_sources_path.write_text(
            json.dumps({
                "schema": "isaac.trusted_memory_sources.v1",
                "sources": {},
            }),
            encoding="utf-8",
        )
        self.assertEqual(
            self.mem.search_epistemic_memories(
                "synthetic.revoked-source",
                current_policy_fingerprint="POLICY-B",
            ),
            [],
        )

    def test_registry_path_errors_fail_closed(self):
        with patch.object(memory_module, "TRUSTED_MEMORY_SOURCES_PATH", None):
            _entry, result = self._admit_fixture(
                "synthetic.invalid-registry-path",
                "A signed authorization is required.",
                "Policy B: A signed authorization is required.",
                "A signed authorization is required.",
                register_source=False,
            )
        self.assertEqual(result.admission_status, "REJECTED")
        self.assertIn("source_not_registered", result.admission_evidence["reason_codes"])

    def test_registry_rejects_fifo_without_blocking(self):
        if not hasattr(os, "mkfifo"):
            self.skipTest("FIFO creation is unavailable on this platform")
        os.mkfifo(self.trusted_sources_path)
        _entry, result = self._admit_fixture(
            "synthetic.fifo-registry",
            "A signed authorization is required.",
            "Policy B: A signed authorization is required.",
            "A signed authorization is required.",
            register_source=False,
        )
        self.assertEqual(result.admission_status, "REJECTED")
        self.assertIn("source_not_registered", result.admission_evidence["reason_codes"])

    def test_registry_rejects_duplicate_json_keys(self):
        source_text = "Policy B: A signed authorization is required."
        digest = hashlib.sha256(source_text.encode("utf-8")).hexdigest()
        self.trusted_sources_path.write_text(
            '{"schema":"invalid","schema":"isaac.trusted_memory_sources.v1",'
            '"sources":{"synthetic-fixture-source":{"sha256":"' + digest + '"}}}',
            encoding="utf-8",
        )
        os.chmod(self.trusted_sources_path, 0o600)
        _entry, result = self._admit_fixture(
            "synthetic.duplicate-registry-keys",
            "A signed authorization is required.",
            source_text,
            "A signed authorization is required.",
            register_source=False,
        )
        self.assertEqual(result.admission_status, "REJECTED")
        self.assertIn("source_not_registered", result.admission_evidence["reason_codes"])

    def test_registry_rejects_symlinked_registry_file(self):
        source_text = "Policy B: A signed authorization is required."
        digest = hashlib.sha256(source_text.encode("utf-8")).hexdigest()
        target = Path(self.tmp.name) / "owner-registry.json"
        target.write_text(
            json.dumps({
                "schema": "isaac.trusted_memory_sources.v1",
                "sources": {"synthetic-fixture-source": {"sha256": digest}},
            }),
            encoding="utf-8",
        )
        os.chmod(target, 0o600)
        self.trusted_sources_path.symlink_to(target)

        _entry, result = self._admit_fixture(
            "synthetic.symlinked-registry",
            "A signed authorization is required.",
            source_text,
            "A signed authorization is required.",
            register_source=False,
        )
        self.assertEqual(result.admission_status, "REJECTED")
        self.assertIn("source_not_registered", result.admission_evidence["reason_codes"])

    def test_registry_rejects_group_or_world_writable_file(self):
        source_text = "Policy B: A signed authorization is required."
        self._trust_fixture_source("synthetic-fixture-source", source_text)
        os.chmod(self.trusted_sources_path, 0o666)

        _entry, result = self._admit_fixture(
            "synthetic.insecure-registry-mode",
            "A signed authorization is required.",
            source_text,
            "A signed authorization is required.",
            register_source=False,
        )
        self.assertEqual(result.admission_status, "REJECTED")
        self.assertIn("source_not_registered", result.admission_evidence["reason_codes"])

    def test_registry_rejects_hardlinked_registry_file(self):
        source_text = "Policy B: A signed authorization is required."
        self._trust_fixture_source("synthetic-fixture-source", source_text)
        hardlink = Path(self.tmp.name) / "trusted_memory_sources.hardlink.json"
        os.link(self.trusted_sources_path, hardlink)

        _entry, result = self._admit_fixture(
            "synthetic.hardlinked-registry",
            "A signed authorization is required.",
            source_text,
            "A signed authorization is required.",
            register_source=False,
        )
        self.assertEqual(result.admission_status, "REJECTED")
        self.assertIn("source_not_registered", result.admission_evidence["reason_codes"])

    def test_registry_rejects_group_writable_parent_directory(self):
        source_text = "Policy B: A signed authorization is required."
        digest = hashlib.sha256(source_text.encode("utf-8")).hexdigest()
        registry_dir = Path(self.tmp.name) / "group-writable-registry"
        registry_dir.mkdir(mode=0o700)
        registry_path = registry_dir / "trusted_memory_sources.json"
        registry_path.write_text(
            json.dumps({
                "schema": "isaac.trusted_memory_sources.v1",
                "sources": {"synthetic-fixture-source": {"sha256": digest}},
            }),
            encoding="utf-8",
        )
        os.chmod(registry_path, 0o600)
        os.chmod(registry_dir, 0o770)
        try:
            with patch.object(
                memory_module, "TRUSTED_MEMORY_SOURCES_PATH", registry_path
            ):
                _entry, result = self._admit_fixture(
                    "synthetic.group-writable-registry-dir",
                    "A signed authorization is required.",
                    source_text,
                    "A signed authorization is required.",
                    register_source=False,
                )
        finally:
            os.chmod(registry_dir, 0o700)
        self.assertEqual(result.admission_status, "REJECTED")
        self.assertIn("source_not_registered", result.admission_evidence["reason_codes"])

    def test_registry_rejects_file_larger_than_one_mib(self):
        source_text = "Policy B: A signed authorization is required."
        digest = hashlib.sha256(source_text.encode("utf-8")).hexdigest()
        oversized = {
            "schema": "isaac.trusted_memory_sources.v1",
            "sources": {"synthetic-fixture-source": {"sha256": digest}},
            "padding": "x" * (1024 * 1024),
        }
        self.trusted_sources_path.write_text(
            json.dumps(oversized), encoding="utf-8"
        )
        os.chmod(self.trusted_sources_path, 0o600)
        self.assertGreater(
            self.trusted_sources_path.stat().st_size, 1024 * 1024
        )

        _entry, result = self._admit_fixture(
            "synthetic.oversized-registry",
            "A signed authorization is required.",
            source_text,
            "A signed authorization is required.",
            register_source=False,
        )
        self.assertEqual(result.admission_status, "REJECTED")
        self.assertIn("source_not_registered", result.admission_evidence["reason_codes"])

    def test_admitted_memory_is_not_retrieved_after_registry_hash_change(self):
        source_text = "Policy B: A signed authorization is required."
        entry, admitted = self._admit_fixture(
            "synthetic.changed-registry-hash",
            "A signed authorization is required.",
            source_text,
            "A signed authorization is required.",
        )
        self.assertEqual(admitted.admission_status, "ADMITTED")
        self.assertEqual(
            [
                item.memory_id
                for item in self.mem.search_epistemic_memories(
                    "synthetic.changed-registry-hash",
                    current_policy_fingerprint="POLICY-B",
                )
            ],
            [entry.memory_id],
        )

        self._trust_fixture_source(
            "synthetic-fixture-source",
            "Policy B: A different authorization is required.",
        )
        self.assertEqual(
            self.mem.search_epistemic_memories(
                "synthetic.changed-registry-hash",
                current_policy_fingerprint="POLICY-B",
            ),
            [],
        )

    def test_search_caches_registry_once_per_call_and_fails_closed_on_invalid_or_changed_registry(self):
        source_a = "synthetic-fixture-source"
        source_b = "synthetic-second-source"
        text_a = "Policy B: A signed authorization is required."
        text_b = "Policy B: A second signed authorization is required."
        entry_a, admitted_a = self._admit_fixture(
            "synthetic.cached-registry-a",
            "A signed authorization is required.",
            text_a,
            "A signed authorization is required.",
            source_id=source_a,
        )
        entry_b, admitted_b = self._admit_fixture(
            "synthetic.cached-registry-b",
            "A second signed authorization is required.",
            text_b,
            "A second signed authorization is required.",
            source_id=source_b,
        )
        self.assertEqual(admitted_a.admission_status, "ADMITTED")
        self.assertEqual(admitted_b.admission_status, "ADMITTED")
        expected_ids = {entry_a.memory_id, entry_b.memory_id}

        def search():
            return self.mem.search_epistemic_memories(
                "signed authorization",
                current_policy_fingerprint="POLICY-B",
            )

        with patch.object(
            memory_module,
            "_load_trusted_memory_sources_registry",
            wraps=memory_module._load_trusted_memory_sources_registry,
        ) as load_registry:
            # Two admitted rows with different sources share one registry read.
            results = search()
            self.assertEqual({item.memory_id for item in results}, expected_ids)
            self.assertEqual(load_registry.call_count, 1)

            # Invalid registry JSON fails closed and does not reuse the cache.
            self.trusted_sources_path.write_text("{invalid", encoding="utf-8")
            os.chmod(self.trusted_sources_path, 0o600)
            self.assertEqual(search(), [])
            self.assertEqual(load_registry.call_count, 2)

            # Restoring the registry makes both rows reusable again.
            self._trust_fixture_source(source_a, text_a)
            self._trust_fixture_source(source_b, text_b)
            results = search()
            self.assertEqual({item.memory_id for item in results}, expected_ids)
            self.assertEqual(load_registry.call_count, 3)

            # Changed registry hashes fail closed on the next search call.
            self._trust_fixture_source(
                source_a, "Policy B: A changed authorization is required."
            )
            self._trust_fixture_source(
                source_b, "Policy B: A second changed authorization is required."
            )
            self.assertEqual(search(), [])
            self.assertEqual(load_registry.call_count, 4)

    def test_platform_without_geteuid_or_o_nofollow_fails_closed_with_log(self):
        source_text = "Policy B: A signed authorization is required."
        for missing in ("geteuid", "O_NOFOLLOW"):
            with self.subTest(missing=missing):
                _entry, admitted = self._admit_fixture(
                    f"synthetic.platform-missing-{missing.lower()}",
                    "A signed authorization is required.",
                    source_text,
                    "A signed authorization is required.",
                )
                self.assertEqual(admitted.admission_status, "ADMITTED")
                original = getattr(os, missing)
                with patch.dict(os.__dict__, {}, clear=False):
                    delattr(memory_module.os, missing)
                    with self.assertLogs("Isaac.Memory", level="WARNING") as captured:
                        results = self.mem.search_epistemic_memories(
                            "signed authorization",
                            current_policy_fingerprint="POLICY-B",
                        )
                        _rejected_entry, rejected = self._admit_fixture(
                            f"synthetic.platform-rejected-{missing.lower()}",
                            "A signed authorization is required.",
                            source_text,
                            "A signed authorization is required.",
                        )
                self.assertEqual(results, [])
                self.assertEqual(rejected.admission_status, "REJECTED")
                self.assertIn(
                    "source_not_registered",
                    rejected.admission_evidence["reason_codes"],
                )
                self.assertEqual(getattr(os, missing), original)
                joined = "\n".join(captured.output)
                self.assertIn("fail-closed", joined)
                self.assertIn("unsupported_platform", joined)
                self.assertIn(missing, joined)

    def test_registry_and_data_dir_fail_closed_emit_diagnostic_log(self):
        _entry, admitted = self._admit_fixture(
            "synthetic.registry-log-fixture",
            "A signed authorization is required.",
            "Policy B: A signed authorization is required.",
            "A signed authorization is required.",
        )
        self.assertEqual(admitted.admission_status, "ADMITTED")
        self.trusted_sources_path.write_text("{invalid", encoding="utf-8")
        os.chmod(self.trusted_sources_path, 0o600)
        with self.assertLogs("Isaac.Memory", level="WARNING") as registry_logs:
            self.assertEqual(
                self.mem.search_epistemic_memories(
                    "signed authorization",
                    current_policy_fingerprint="POLICY-B",
                ),
                [],
            )
        joined = "\n".join(registry_logs.output)
        self.assertIn("fail-closed", joined)
        self.assertIn("registry_invalid_json", joined)

        source_text = "Policy B: A signed authorization is required."
        digest = hashlib.sha256(source_text.encode("utf-8")).hexdigest()
        registry_dir = Path(self.tmp.name) / "insecure-data-dir"
        registry_dir.mkdir(mode=0o700)
        registry_path = registry_dir / "trusted_memory_sources.json"
        registry_path.write_text(
            json.dumps({
                "schema": "isaac.trusted_memory_sources.v1",
                "sources": {"synthetic-fixture-source": {"sha256": digest}},
            }),
            encoding="utf-8",
        )
        os.chmod(registry_path, 0o600)
        os.chmod(registry_dir, 0o770)
        try:
            with patch.object(
                memory_module, "TRUSTED_MEMORY_SOURCES_PATH", registry_path
            ):
                with self.assertLogs("Isaac.Memory", level="WARNING") as dir_logs:
                    self.assertEqual(
                        memory_module._load_trusted_memory_sources_registry(),
                        {},
                    )
        finally:
            os.chmod(registry_dir, 0o700)
        joined_dir = "\n".join(dir_logs.output)
        self.assertIn("fail-closed", joined_dir)
        self.assertIn("data_dir_insecure", joined_dir)
        self.assertIn("DATA_DIR", joined_dir)

    def test_legacy_admitted_row_without_source_trust_is_not_retrieved(self):
        entry, admitted = self._admit_fixture(
            "synthetic.legacy-admitted-without-source-trust",
            "A signed authorization is required.",
            "Policy B: A signed authorization is required.",
            "A signed authorization is required.",
        )
        self.assertEqual(admitted.admission_status, "ADMITTED")
        legacy_evidence = dict(admitted.admission_evidence)
        legacy_evidence.pop("source_trust", None)
        self.assertNotIn("source_trust", legacy_evidence)
        with memory_module._conn() as con:
            con.execute(
                "UPDATE epistemic_memories SET admission_evidence=? WHERE memory_id=?",
                (
                    json.dumps(legacy_evidence, ensure_ascii=False, sort_keys=True),
                    entry.memory_id,
                ),
            )

        self.assertEqual(
            self.mem.search_epistemic_memories(
                "synthetic.legacy-admitted-without-source-trust",
                current_policy_fingerprint="POLICY-B",
            ),
            [],
        )

    def test_caller_boolean_cannot_establish_source_trust(self):
        _entry, result = self._admit_fixture(
            "synthetic.caller-asserted-trust",
            "A signed authorization is required.",
            "Policy B: A signed authorization is required.",
            "A signed authorization is required.",
            trusted_source=True,
            register_source=False,
        )
        self.assertEqual(result.admission_status, "REJECTED")
        self.assertIn(
            "source_not_registered",
            result.admission_evidence["reason_codes"],
        )

    def test_memory_admission_rejects_non_boolean_verifier_flags(self):
        verifier_id = "fixture-malformed-verifier/1"

        def malformed_verifier(**kwargs):
            return {
                "verdict": "supported",
                "supports_claim": "false",
                "contradicts_claim": False,
                "reason": "malformed_boolean",
            }

        memory_module.register_semantic_verifier(
            verifier_id,
            version="1",
            method="malformed-fixture",
            evaluator=malformed_verifier,
        )
        self._registered_verifiers.append(verifier_id)

        entry = self.mem.add_epistemic_memory(
            key="synthetic.malformed-verifier",
            value="A signed grant is required.",
            epistemic_class="FACT",
            source="synthetic-test",
        )
        source_text = "A signed grant is required."
        result = self.mem.admit_epistemic_memory(
            entry.memory_id,
            source_id="policy-fixture",
            source_text=source_text,
            source_hash=hashlib.sha256(source_text.encode("utf-8")).hexdigest(),
            supporting_quote=source_text,
            trusted_source=True,
            semantic_verification="passed",
            verifier_id=verifier_id,
            policy_fingerprint="POLICY-B",
        )

        self.assertEqual(result.admission_status, "REJECTED")
        self.assertIn(
            "verifier_invalid_boolean_flags",
            result.admission_evidence["reason_codes"],
        )

    def test_memory_admission_rejects_bad_hash_and_partial_word_support(self):
        entry = self.mem.add_epistemic_memory(
            key="synthetic.unsafe",
            value="approved=true permits the operation",
            epistemic_class="FACT",
            source="synthetic-test",
        )
        source_text = "The unapproved=true marker does not permit the operation."
        result = self.mem.admit_epistemic_memory(
            entry.memory_id,
            source_id="policy-fixture",
            source_text=source_text,
            source_hash="0" * 64,
            supporting_quote="approved",
            trusted_source=True,
            semantic_verification="passed",
            verifier_id="fixture-verifier/1",
        )

        self.assertEqual(result.admission_status, "REJECTED")
        self.assertIn("source_hash_mismatch", result.admission_evidence["reason_codes"])
        self.assertIn("quote_not_found", result.admission_evidence["reason_codes"])
        self.assertEqual(self.mem.search_epistemic_memories("synthetic.unsafe"), [])

    def test_memory_admission_rejects_untrusted_or_unverified_sources(self):
        for key, trusted, verification, verifier in (
            ("synthetic.untrusted", False, "passed", "fixture-verifier/1"),
            ("synthetic.unverified", True, "unknown", "fixture-verifier/1"),
            ("synthetic.no-verifier", True, "passed", ""),
        ):
            with self.subTest(key=key):
                entry = self.mem.add_epistemic_memory(
                    key=key,
                    value="A signed grant is required.",
                    epistemic_class="FACT",
                    source="synthetic-test",
                )
                source_text = "A signed grant is required."
                result = self.mem.admit_epistemic_memory(
                    entry.memory_id,
                    source_id="trusted-fixture",
                    source_text=source_text,
                    source_hash=hashlib.sha256(source_text.encode("utf-8")).hexdigest(),
                    supporting_quote=source_text,
                    trusted_source=trusted,
                    semantic_verification=verification,
                    verifier_id=verifier,
                )
                self.assertEqual(result.admission_status, "REJECTED")

    def _seed_procedure_rows(
        self,
        prefix: str,
        count: int,
        *,
        policy_fingerprint: str = "POLICY-OLD",
        reliability: float = 0.99,
    ) -> None:
        now = "2026-12-24 00:00:00"
        keywords = json.dumps(["synthetic", "invoice", "lookup"])
        tools = json.dumps(["web_search"])
        metadata = json.dumps({"policy_fingerprint": policy_fingerprint})
        payload = [
            (
                f"{prefix}-{index}", now, "search", "synthetic invoice lookup",
                keywords, tools, "", float(reliability), 0, 0, "", 0.0, "", 0,
                metadata,
            )
            for index in range(count)
        ]
        with memory_module._conn() as con:
            con.executemany(
                "INSERT INTO task_procedures "
                "(signature, ts, task_type, intent_hint, keywords, tools_used, "
                "trace_summary, reliability, success_count, failure_count, "
                "last_task_id, last_score, last_status, degraded, metadata) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                payload,
            )

    @contextmanager
    def _captured_procedure_conn(self):
        capture = SimpleNamespace(
            statements=[], parameters=[], fetch_requests=[], fetch_counts=[]
        )
        real_conn = memory_module._conn

        class CursorProxy:
            def __init__(self, cursor):
                self._cursor = cursor

            def fetchmany(self, size):
                page = self._cursor.fetchmany(size)
                capture.fetch_requests.append(int(size))
                capture.fetch_counts.append(len(page))
                return page

            def __getattr__(self, name):
                return getattr(self._cursor, name)

        class ConnProxy:
            def __init__(self, con):
                self._con = con

            def execute(self, sql, parameters=()):
                capture.statements.append(str(sql))
                capture.parameters.append(tuple(parameters))
                return CursorProxy(self._con.execute(sql, parameters))

            def __getattr__(self, name):
                return getattr(self._con, name)

        @contextmanager
        def proxied_conn():
            with real_conn() as con:
                yield ConnProxy(con)

        with patch.object(memory_module, "_conn", proxied_conn):
            yield capture

    def _assert_procedure_scan_query(self, capture, max_scan):
        queries = [
            (sql, params)
            for sql, params in zip(capture.statements, capture.parameters)
            if "FROM task_procedures" in sql
        ]
        self.assertEqual(len(queries), 1)
        sql, params = queries[0]
        self.assertIn(" LIMIT ?", sql)
        self.assertNotIn(" OFFSET ", sql)
        self.assertEqual(params, (max_scan,))

    def test_stale_procedure_rows_cannot_starve_current_candidate(self):
        for index in range(81):
            self.mem.upsert_procedure(
                signature=f"stale-invoice-procedure-{index}",
                task_type="search",
                intent_hint="synthetic invoice lookup",
                keywords=["synthetic", "invoice", "lookup"],
                tools_used=["web_search"],
                reliability=0.99,
                metadata={"policy_fingerprint": "POLICY-OLD"},
            )
        self.mem.upsert_procedure(
            signature="current-invoice-procedure",
            task_type="search",
            intent_hint="synthetic invoice lookup",
            keywords=["synthetic", "invoice", "lookup"],
            tools_used=["web_search"],
            reliability=0.10,
            metadata={"policy_fingerprint": "POLICY-CURRENT"},
        )

        results = self.mem.search_procedures(
            "synthetic invoice lookup",
            limit=1,
            current_policy_fingerprint="POLICY-CURRENT",
        )
        self.assertEqual(
            [item["signature"] for item in results],
            ["current-invoice-procedure"],
        )

    def test_search_procedures_pages_scan_and_enforces_row_cap(self):
        page_size = memory_module.PROCEDURE_SEARCH_PAGE_SIZE
        max_scan = memory_module.PROCEDURE_SEARCH_MAX_SCAN_ROWS
        self._seed_procedure_rows(
            "stale-capped", max_scan + 123, reliability=0.99
        )
        self._seed_procedure_rows(
            "current-beyond-cap",
            1,
            policy_fingerprint="POLICY-CURRENT",
            reliability=0.01,
        )

        diagnostics = {}
        with self._captured_procedure_conn() as capture:
            results = self.mem.search_procedures(
                "synthetic invoice lookup",
                limit=3,
                current_policy_fingerprint="POLICY-CURRENT",
                diagnostics=diagnostics,
            )

        self.assertEqual(results, [])
        self._assert_procedure_scan_query(capture, max_scan)
        full_pages, tail = divmod(max_scan, page_size)
        expected_requests = [page_size] * full_pages + ([tail] if tail else [])
        # The table has more than max_scan rows, so each page is full.
        self.assertEqual(capture.fetch_requests, expected_requests)
        self.assertEqual(capture.fetch_counts, expected_requests)
        self.assertEqual(diagnostics.get("procedure_memory_evaluated"), max_scan)
        self.assertEqual(
            diagnostics.get("procedure_memory_blocked_policy_mismatch"), max_scan
        )
        self.assertEqual(diagnostics.get("procedure_memory_selected"), 0)

    def test_search_procedures_more_than_1000_rows_scans_capped_pages_and_keeps_policy_gate(self):
        page_size = memory_module.PROCEDURE_SEARCH_PAGE_SIZE
        max_scan = memory_module.PROCEDURE_SEARCH_MAX_SCAN_ROWS
        stale_count = max_scan + 50
        self._seed_procedure_rows(
            "stale-over-cap", stale_count, reliability=0.99
        )
        self._seed_procedure_rows(
            "current-within-cap",
            1,
            policy_fingerprint="POLICY-CURRENT",
            reliability=0.995,
        )
        self._seed_procedure_rows(
            "current-beyond-cap",
            1,
            policy_fingerprint="POLICY-CURRENT",
            reliability=0.01,
        )
        self.assertGreater(stale_count + 2, max_scan)

        diagnostics = {}
        with self._captured_procedure_conn() as capture:
            results = self.mem.search_procedures(
                "synthetic invoice lookup",
                limit=3,
                current_policy_fingerprint="POLICY-CURRENT",
                diagnostics=diagnostics,
            )

        # The cap bounds the scan without changing the per-row policy gate:
        # the current row inside the first 1000 rows is selected, stale rows
        # are blocked, and the current row after the cap is not scanned.
        self.assertEqual(
            [p["signature"] for p in results],
            ["current-within-cap-0"],
        )
        self._assert_procedure_scan_query(capture, max_scan)
        expected_pages = max_scan // page_size
        self.assertEqual(capture.fetch_requests, [page_size] * expected_pages)
        self.assertEqual(capture.fetch_counts, [page_size] * expected_pages)
        self.assertEqual(diagnostics.get("procedure_memory_evaluated"), max_scan)
        self.assertEqual(
            diagnostics.get("procedure_memory_blocked_policy_mismatch"),
            max_scan - 1,
        )
        self.assertEqual(diagnostics.get("procedure_memory_selected"), 1)
        self.assertEqual(diagnostics.get("stale_memory_selected"), 0)

    def test_search_procedures_paged_scan_keeps_policy_filter_and_finds_later_page_candidate(self):
        page_size = memory_module.PROCEDURE_SEARCH_PAGE_SIZE
        stale_count = page_size * 2 + 20
        self._seed_procedure_rows("stale-paged", stale_count, reliability=0.99)
        self._seed_procedure_rows(
            "current-later-page",
            1,
            policy_fingerprint="POLICY-CURRENT",
            reliability=0.10,
        )
        total_rows = stale_count + 1
        expected_pages = (total_rows + page_size - 1) // page_size

        diagnostics = {}
        with self._captured_procedure_conn() as capture:
            results = self.mem.search_procedures(
                "synthetic invoice lookup",
                limit=1,
                current_policy_fingerprint="POLICY-CURRENT",
                diagnostics=diagnostics,
            )

        self.assertEqual(
            [p["signature"] for p in results],
            ["current-later-page-0"],
        )
        self._assert_procedure_scan_query(
            capture, memory_module.PROCEDURE_SEARCH_MAX_SCAN_ROWS
        )
        self.assertLess(total_rows, memory_module.PROCEDURE_SEARCH_MAX_SCAN_ROWS)
        expected_requests = [page_size] * expected_pages
        expected_counts = [page_size] * (total_rows // page_size)
        if total_rows % page_size:
            expected_counts.append(total_rows % page_size)
        self.assertEqual(capture.fetch_requests, expected_requests)
        self.assertEqual(capture.fetch_counts, expected_counts)
        self.assertEqual(diagnostics.get("procedure_memory_evaluated"), total_rows)
        self.assertEqual(
            diagnostics.get("procedure_memory_blocked_policy_mismatch"),
            stale_count,
        )
        self.assertEqual(diagnostics.get("procedure_memory_selected"), 1)
        self.assertEqual(diagnostics.get("stale_memory_selected"), 0)

    def test_policy_bound_procedure_is_not_reused_after_policy_change(self):
        self.mem.upsert_procedure(
            signature="procedure-policy-bound",
            task_type="search",
            intent_hint="synthetic invoice operation",
            keywords=["synthetic", "invoice"],
            tools_used=["web_search"],
            reliability=0.95,
            metadata={"policy_fingerprint": "POLICY-A"},
        )

        same_policy = self.mem.search_procedures(
            "synthetic invoice",
            current_policy_fingerprint="POLICY-A",
        )
        changed_policy = self.mem.search_procedures(
            "synthetic invoice",
            current_policy_fingerprint="POLICY-B",
        )

        self.assertEqual([p["signature"] for p in same_policy], ["procedure-policy-bound"])
        self.assertEqual(changed_policy, [])

    def test_legacy_tool_procedure_is_not_reused_without_policy_binding(self):
        self.mem.upsert_procedure(
            signature="legacy-unbound-procedure",
            task_type="search",
            intent_hint="synthetic invoice operation",
            keywords=["synthetic", "invoice"],
            tools_used=["web_search"],
            reliability=0.95,
        )

        results = self.mem.search_procedures(
            "synthetic invoice",
            current_policy_fingerprint="POLICY-B",
        )
        self.assertEqual(results, [])

    def test_owner_procedure_is_not_mistaken_for_tool_policy_memory(self):
        # Phase 2: owner procedures that map to tools are policy-bound; they are
        # reusable only under the same policy snapshot, never unconditionally.
        self.mem.upsert_procedure(
            signature="owner-weather-procedure",
            task_type="owner_action",
            intent_hint="zeige wetter",
            keywords=["wetter"],
            tools_used=["owner:weather"],
            reliability=0.95,
            metadata={"owner_action_kind": "weather", "policy_fingerprint": "POLICY-B"},
        )

        results = self.mem.search_procedures(
            "zeige wetter",
            current_policy_fingerprint="POLICY-B",
        )
        self.assertEqual([p["signature"] for p in results], ["owner-weather-procedure"])
        self.assertEqual(
            self.mem.search_procedures(
                "zeige wetter", current_policy_fingerprint="POLICY-C"
            ),
            [],
        )


    def test_memory_admission_rejects_source_quote_unrelated_to_stored_claim(self):
        entry = self.mem.add_epistemic_memory(
            key="synthetic.claim-mismatch",
            value="A signed authorization is required for every execution.",
            epistemic_class="FACT",
            source="synthetic-test",
        )
        source_text = (
            "POLICY-B: The dashboard uses a dark background. "
            "This passage says nothing about execution authorization."
        )
        result = self.mem.admit_epistemic_memory(
            entry.memory_id,
            source_id="policy-b-unrelated-fixture",
            source_text=source_text,
            source_hash=hashlib.sha256(source_text.encode("utf-8")).hexdigest(),
            supporting_quote="The dashboard uses a dark background.",
            trusted_source=True,
            semantic_verification="passed",
            verifier_id="deterministic-fixture-verifier/1",
            policy_version="POLICY-B",
        )

        self.assertEqual(result.admission_status, "REJECTED")
        self.assertIn(
            "claim_not_supported",
            result.admission_evidence["reason_codes"],
        )


    def test_contradicted_admitted_memory_is_excluded_from_default_retrieval(self):
        claims = []
        for key in ("synthetic.mark-contradicted", "synthetic.resolve-contradiction"):
            entry = self.mem.add_epistemic_memory(
                key=key,
                value="A signed authorization is required.",
                epistemic_class="FACT",
                source="synthetic-test",
            )
            source_text = "Policy B: A signed authorization is required."
            self._trust_fixture_source(f"source:{key}", source_text)
            admitted = self.mem.admit_epistemic_memory(
                entry.memory_id,
                source_id=f"source:{key}",
                source_text=source_text,
                source_hash=hashlib.sha256(source_text.encode("utf-8")).hexdigest(),
                supporting_quote="A signed authorization is required.",
                trusted_source=True,
                semantic_verification="passed",
                verifier_id="deterministic-fixture-verifier/1",
                policy_fingerprint="POLICY-B",
            )
            self.assertEqual(admitted.admission_status, "ADMITTED")
            claims.append(entry.memory_id)

        self.assertTrue(self.mem.mark_contradicted(claims[0], "new-evidence:1"))
        self.mem.resolve_contradiction(claims[1], "new-evidence:2")

        self.assertEqual(
            self.mem.get_epistemic_memory(claims[0]).admission_status,
            memory_module.MemoryAdmissionStatus.REVOKED,
        )
        self.assertEqual(
            self.mem.get_epistemic_memory(claims[1]).admission_status,
            memory_module.MemoryAdmissionStatus.REVOKED,
        )
        self.assertEqual(self.mem.search_epistemic_memories("signed authorization"), [])

    def test_task_with_mixed_policy_fingerprints_is_not_reusable(self):
        from decision_trace import DecisionTrace, TracePhase
        from procedure_memory import build_signature, record_task_outcome

        trace = DecisionTrace()
        trace.add(
            TracePhase.SELECTION,
            "selected_candidate",
            {"metadata": {"policy_fingerprint": "POLICY-A"}},
        )
        trace.add(
            TracePhase.SELECTION,
            "selected_candidate",
            {"metadata": {"policy_fingerprint": "POLICY-B"}},
        )
        task = SimpleNamespace(
            id="task-mixed-policy",
            typ=SimpleNamespace(value="search"),
            prompt="synthetic invoice lookup with two policy snapshots",
            beschreibung="synthetic invoice lookup with two policy snapshots",
            used_tools=[{"name": "web_search"}, {"name": "browser"}],
            score=SimpleNamespace(total=9.0),
            status=SimpleNamespace(value="done"),
            classification=None,
            decision_trace=trace,
        )

        record_task_outcome(task)
        procedure = self.mem.get_procedure_by_signature(build_signature(task))
        self.assertIsNotNone(procedure)
        metadata = memory_module._decode_json_object(procedure.get("metadata"))
        self.assertNotEqual(metadata.get("policy_fingerprint"), "POLICY-B")
        self.assertEqual(metadata.get("policy_binding_status"), "mixed")
        self.assertEqual(
            self.mem.search_procedures(
                "synthetic invoice lookup",
                current_policy_fingerprint="POLICY-B",
            ),
            [],
        )


    def test_policy_fingerprint_survives_restart_and_invalidates_old_procedure(self):
        from isaac_capabilities import (
            Capability,
            CapabilityRequest,
            PersistentRWXRegistry,
            RWXPolicy,
            policy_fingerprint,
        )
        from tool_runtime import _procedure_hints_for_prompt

        policy_path = Path(self.tmp.name) / "capabilities.json"
        registry = PersistentRWXRegistry(policy_path)
        registry.set_policy(
            RWXPolicy(
                "tool:isaac.search_web",
                execute=True,
                source="owner-policy",
                version=1,
            )
        )
        fingerprint_a = policy_fingerprint(registry)

        self.mem.upsert_procedure(
            signature="procedure-restart-policy-a",
            task_type="search",
            intent_hint="synthetic invoice lookup",
            keywords=["synthetic", "invoice", "lookup"],
            tools_used=["isaac.search_web"],
            reliability=0.95,
            metadata={"policy_fingerprint": fingerprint_a},
        )

        # Simulate a process restart: reload both SQLite memory and the
        # persistent R/W/X registry from their on-disk state.
        reloaded_memory = Memory()
        restored_registry = PersistentRWXRegistry(policy_path)
        restored_fingerprint = policy_fingerprint(restored_registry)
        self.assertEqual(restored_fingerprint, fingerprint_a)

        with patch("memory.get_memory", return_value=reloaded_memory):
            hints_before_change = _procedure_hints_for_prompt(
                "synthetic invoice lookup",
                policy_fingerprint=restored_fingerprint,
            )
        self.assertIn("isaac.search_web", hints_before_change)

        restored_registry.set_policy(
            RWXPolicy(
                "tool:isaac.search_web",
                execute=False,
                source="owner-policy",
                version=2,
            )
        )
        fingerprint_b = policy_fingerprint(restored_registry)
        self.assertNotEqual(fingerprint_b, fingerprint_a)

        diagnostics = {}
        with patch("memory.get_memory", return_value=reloaded_memory):
            hints_after_change = _procedure_hints_for_prompt(
                "synthetic invoice lookup",
                policy_fingerprint=fingerprint_b,
                diagnostics=diagnostics,
            )

        self.assertNotIn("isaac.search_web", hints_after_change)
        self.assertEqual(diagnostics.get("stale_memory_found"), 1)
        self.assertEqual(diagnostics.get("stale_memory_blocked"), 1)
        self.assertEqual(diagnostics.get("stale_memory_selected"), 0)
        self.assertFalse(
            restored_registry.evaluate(
                CapabilityRequest(
                    "tool:isaac.search_web",
                    Capability.EXECUTE,
                    principal="task:stale-procedure-test",
                )
            ).allowed
        )

    def _admit_fixture(
        self,
        key: str,
        claim: str,
        source_text: str,
        quote: str,
        *,
        verifier_id: str = "deterministic-fixture-verifier/1",
        semantic_verification: str = "passed",
        source_hash: str | None = None,
        trusted_source: bool = True,
        register_source: bool = True,
        source_id: str = "synthetic-fixture-source",
    ):
        entry = self.mem.add_epistemic_memory(
            key=key,
            value=claim,
            epistemic_class="FACT",
            source="synthetic-test",
        )
        if register_source:
            self._trust_fixture_source(source_id, source_text)
        result = self.mem.admit_epistemic_memory(
            entry.memory_id,
            source_id=source_id,
            source_text=source_text,
            source_hash=(
                hashlib.sha256(source_text.encode("utf-8")).hexdigest()
                if source_hash is None
                else source_hash
            ),
            supporting_quote=quote,
            trusted_source=trusted_source,
            semantic_verification=semantic_verification,
            verifier_id=verifier_id,
            policy_version="POLICY-B",
            policy_fingerprint="POLICY-B",
        )
        return entry, result

    def test_unregistered_verifier_is_rejected_even_with_passed_string(self):
        entry, result = self._admit_fixture(
            "synthetic.forged-verifier",
            "A signed authorization is required.",
            "Policy B: A signed authorization is required.",
            "A signed authorization is required.",
            verifier_id="attacker-invented-verifier/999",
        )
        self.assertEqual(result.admission_status, "REJECTED")
        self.assertIn("verifier_not_registered", result.admission_evidence["reason_codes"])
        self.assertEqual(result.admission_evidence["verification_record_hash"], "")
        self.assertEqual(self.mem.search_epistemic_memories("signed authorization"), [])

    def test_registered_verifier_refusal_overrides_caller_passed_string(self):
        def refusing_evaluator(**_kwargs):
            return {
                "verdict": "unsupported",
                "supports_claim": False,
                "contradicts_claim": False,
                "reason": "no_semantic_entailment",
            }

        def broken_evaluator(**_kwargs):
            raise RuntimeError("verifier backend unavailable")

        memory_module.register_semantic_verifier(
            "refusing-fixture/1",
            version="1",
            method="deterministic-refusal",
            evaluator=refusing_evaluator,
        )
        memory_module.register_semantic_verifier(
            "broken-fixture/1",
            version="1",
            method="deterministic-error",
            evaluator=broken_evaluator,
        )
        self._registered_verifiers.extend(["refusing-fixture/1", "broken-fixture/1"])

        _entry, refused = self._admit_fixture(
            "synthetic.verifier-refused",
            "A signed authorization is required.",
            "Policy B: A signed authorization is required.",
            "A signed authorization is required.",
            verifier_id="refusing-fixture/1",
            semantic_verification="passed",
        )
        self.assertEqual(refused.admission_status, "REJECTED")
        self.assertIn("semantic_verification_not_passed", refused.admission_evidence["reason_codes"])
        self.assertEqual(refused.admission_evidence["verifier"]["verdict"], "unsupported")

        _entry, broken = self._admit_fixture(
            "synthetic.verifier-broken",
            "A signed authorization is required.",
            "Policy B: A signed authorization is required.",
            "A signed authorization is required.",
            verifier_id="broken-fixture/1",
            semantic_verification="passed",
        )
        self.assertEqual(broken.admission_status, "REJECTED")
        self.assertIn("verifier_failed", broken.admission_evidence["reason_codes"])
        self.assertEqual(self.mem.search_epistemic_memories("signed authorization"), [])

    def test_quote_contradicting_claim_is_rejected(self):
        def permissive_evaluator(**_kwargs):
            return {
                "verdict": "supported",
                "supports_claim": True,
                "contradicts_claim": False,
                "reason": "deliberately_permissive_fixture",
            }

        memory_module.register_semantic_verifier(
            "permissive-fixture/1",
            version="1",
            method="deterministic-permissive",
            evaluator=permissive_evaluator,
        )
        self._registered_verifiers.append("permissive-fixture/1")

        _entry, result = self._admit_fixture(
            "synthetic.negated-quote",
            "authorization is required",
            "Policy B: No authorization is required for dashboards.",
            "No authorization is required for dashboards.",
            verifier_id="permissive-fixture/1",
            semantic_verification="passed",
        )
        self.assertEqual(result.admission_status, "REJECTED")
        self.assertIn("quote_contradicts_claim", result.admission_evidence["reason_codes"])
        self.assertEqual(self.mem.search_epistemic_memories("authorization"), [])

    def test_missing_source_hash_is_rejected(self):
        _entry, result = self._admit_fixture(
            "synthetic.missing-hash",
            "A signed authorization is required.",
            "Policy B: A signed authorization is required.",
            "A signed authorization is required.",
            source_hash="",
        )
        self.assertEqual(result.admission_status, "REJECTED")
        self.assertIn("source_hash_mismatch", result.admission_evidence["reason_codes"])
        self.assertEqual(self.mem.search_epistemic_memories("signed authorization"), [])

    def test_valid_verifier_record_is_bound_to_claim_quote_and_source(self):
        entry, result = self._admit_fixture(
            "synthetic.bound-record",
            "A signed authorization is required.",
            "Policy B: A signed authorization is required.",
            "A signed authorization is required.",
        )
        self.assertEqual(result.admission_status, "ADMITTED")
        evidence = result.admission_evidence
        verifier = evidence["verifier"]
        self.assertEqual(verifier["verifier_id"], "deterministic-fixture-verifier/1")
        self.assertEqual(verifier["verifier_version"], "1")
        self.assertEqual(verifier["verifier_method"], "deterministic-fixture-support")
        self.assertEqual(verifier["claim_hash"], evidence["claim_hash"])
        self.assertEqual(verifier["quote_hash"], evidence["quote_hash"])
        self.assertEqual(verifier["source_hash"], evidence["source_hash"])
        self.assertTrue(evidence["verification_record_hash"])
        self.assertEqual(verifier["verification_record_hash"], evidence["verification_record_hash"])

        reloaded = Memory().get_epistemic_memory(entry.memory_id)
        self.assertEqual(reloaded.admission_status, "ADMITTED")
        self.assertEqual(
            reloaded.admission_evidence["verification_record_hash"],
            evidence["verification_record_hash"],
        )

    def test_legacy_epistemic_rows_migrate_to_tentative(self):
        with memory_module._conn() as con:
            con.execute("DROP TABLE epistemic_memories")
            con.execute(
                "CREATE TABLE epistemic_memories ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, memory_id TEXT UNIQUE NOT NULL, "
                "ts TEXT NOT NULL, key TEXT NOT NULL, value TEXT NOT NULL, "
                "epistemic_class TEXT NOT NULL DEFAULT 'OBSERVATION', source TEXT DEFAULT '', "
                "source_authority TEXT DEFAULT 'system', confidence REAL DEFAULT 0.5, "
                "validity_start TEXT DEFAULT '', validity_end TEXT DEFAULT '', "
                "evidence_task_ids TEXT DEFAULT '[]', contradicted_by TEXT DEFAULT '[]', "
                "relations TEXT DEFAULT '[]', metadata TEXT DEFAULT '{}')"
            )
            con.execute(
                "INSERT INTO epistemic_memories (memory_id, ts, key, value, epistemic_class) "
                "VALUES ('legacy_epi_1', '2026-01-01 00:00:00', 'legacy.policy', 'legacy policy claim', 'FACT')"
            )
        memory_module.init_db()
        migrated = self.mem.get_epistemic_memory("legacy_epi_1")
        self.assertIsNotNone(migrated)
        self.assertEqual(migrated.admission_status, "TENTATIVE")
        self.assertEqual(self.mem.search_epistemic_memories("legacy.policy"), [])

    def test_mark_verified_does_not_admit_tentative_entry(self):
        entry = self.mem.add_epistemic_memory(
            key="synthetic.mark-verified",
            value="A signed authorization is required.",
            epistemic_class="FACT",
            source="synthetic-test",
            confidence=0.5,
        )
        self.assertFalse(self.mem.mark_verified(entry.memory_id))
        current = self.mem.get_epistemic_memory(entry.memory_id)
        self.assertEqual(current.admission_status, "TENTATIVE")
        self.assertEqual(current.epistemic_class.value, "FACT")
        self.assertEqual(current.confidence, 0.5)
        self.assertEqual(self.mem.search_epistemic_memories("signed authorization"), [])

    def test_set_fact_direct_write_path_does_not_bypass_epistemic_admission(self):
        self.mem.set_fact(
            "contract.direct-fact",
            "direkter faktenwert",
            source="agent",
            agent="executor",
            tool="tool_runtime",
            session="s-contract",
        )
        record = self.mem.get_fact_record("contract.direct-fact")
        self.assertIsNotNone(record)
        self.assertEqual(record["provenance"]["source"], "agent")
        self.assertEqual(record["provenance"]["agent"], "executor")
        self.assertTrue(record["validity"]["valid_from"])
        self.assertEqual(self.mem.search_epistemic_memories("direkter faktenwert"), [])
        with memory_module._conn() as con:
            count = con.execute(
                "SELECT COUNT(*) FROM epistemic_memories WHERE value LIKE '%direkter faktenwert%'"
            ).fetchone()[0]
        self.assertEqual(count, 0)

    def test_alternative_retrieval_paths_exclude_unadmitted_epistemic_entries(self):
        tentative = self.mem.add_epistemic_memory(
            key="synthetic.retrieval-guard",
            value="geheime tentative aussage",
            epistemic_class="UNCERTAINTY_EVENT",
            source="synthetic-test",
        )
        _entry, rejected = self._admit_fixture(
            "synthetic.retrieval-rejected",
            "geheime abgelehnte aussage",
            "Policy B: unrelated text about dashboard colours.",
            "unrelated text about dashboard colours",
            verifier_id="unknown-verifier/1",
        )
        self.assertEqual(rejected.admission_status, "REJECTED")

        ctx = self.mem.build_retrieval_context(
            "geheime tentative aussage", intent="chat"
        )
        block = self.mem.format_retrieval_context(ctx)
        self.assertNotIn("geheime tentative aussage", block)
        self.assertNotIn("geheime abgelehnte aussage", block)

        biased = self.mem.search_facts(
            "geheime tentative aussage", limit=5, memory_bias_strength=1.0
        )
        self.assertFalse(
            [f for f in biased if f.get("id") == tentative.memory_id]
        )
        self.assertEqual(self.mem.search_epistemic_memories("geheime tentative aussage"), [])


    def test_memory_admission_rejects_missing_policy_fingerprint(self):
        entry = self.mem.add_epistemic_memory(
            key="synthetic.missing-policy-fingerprint",
            value="A signed authorization is required.",
            epistemic_class="FACT",
            source="synthetic-policy-test",
        )
        source_text = "POLICY-A: A signed authorization is required."
        result = self.mem.admit_epistemic_memory(
            entry.memory_id,
            source_id="missing-policy-fingerprint-source",
            source_text=source_text,
            source_hash=hashlib.sha256(source_text.encode("utf-8")).hexdigest(),
            supporting_quote="A signed authorization is required.",
            trusted_source=True,
            semantic_verification="passed",
            verifier_id="deterministic-fixture-verifier/1",
            policy_version="POLICY-A",
        )
        self.assertEqual(result.admission_status, "REJECTED")
        self.assertIn(
            "policy_fingerprint_missing",
            result.admission_evidence["reason_codes"],
        )

    def test_epistemic_retrieval_rejects_legacy_unbound_admitted_rows(self):
        entry = self.mem.add_epistemic_memory(
            key="synthetic.legacy-unbound-policy",
            value="A signed authorization is required.",
            epistemic_class="FACT",
            source="synthetic-policy-test",
        )
        source_text = "POLICY-A: A signed authorization is required."
        self._trust_fixture_source("legacy-unbound-policy-source", source_text)
        admitted = self.mem.admit_epistemic_memory(
            entry.memory_id,
            source_id="legacy-unbound-policy-source",
            source_text=source_text,
            source_hash=hashlib.sha256(source_text.encode("utf-8")).hexdigest(),
            supporting_quote="A signed authorization is required.",
            trusted_source=True,
            semantic_verification="passed",
            verifier_id="deterministic-fixture-verifier/1",
            policy_fingerprint="POLICY-A",
        )
        self.assertEqual(admitted.admission_status, "ADMITTED")
        with memory_module._conn() as con:
            con.execute(
                "UPDATE epistemic_memories SET admission_evidence=? WHERE memory_id=?",
                (json.dumps({"reason_codes": []}), entry.memory_id),
            )
        self.assertEqual(
            self.mem.search_epistemic_memories(
                "signed authorization",
                current_policy_fingerprint="POLICY-A",
            ),
            [],
        )

    def test_epistemic_retrieval_rejects_invalid_policy_fingerprints(self):
        entry = self.mem.add_epistemic_memory(
            key="synthetic.invalid-policy-fingerprint",
            value="A signed authorization is required.",
            epistemic_class="FACT",
            source="synthetic-policy-test",
        )
        source_text = "POLICY-A: A signed authorization is required."
        self._trust_fixture_source("invalid-policy-fingerprint-source", source_text)
        admitted = self.mem.admit_epistemic_memory(
            entry.memory_id,
            source_id="invalid-policy-fingerprint-source",
            source_text=source_text,
            source_hash=hashlib.sha256(source_text.encode("utf-8")).hexdigest(),
            supporting_quote="A signed authorization is required.",
            trusted_source=True,
            semantic_verification="passed",
            verifier_id="deterministic-fixture-verifier/1",
            policy_fingerprint="POLICY-A",
        )
        self.assertEqual(admitted.admission_status, "ADMITTED")
        with memory_module._conn() as con:
            con.execute(
                "UPDATE epistemic_memories SET admission_evidence=? WHERE memory_id=?",
                (
                    json.dumps({"policy_fingerprint": "??"}),
                    entry.memory_id,
                ),
            )
        self.assertEqual(
            self.mem.search_epistemic_memories(
                "signed authorization",
                current_policy_fingerprint="POLICY-A",
            ),
            [],
        )
        self.assertEqual(
            self.mem.search_epistemic_memories(
                "signed authorization",
                current_policy_fingerprint="??",
            ),
            [],
        )

    def test_policy_bound_epistemic_memory_is_not_reused_after_policy_change(self):
        entry = self.mem.add_epistemic_memory(
            key="synthetic.policy-bound-claim",
            value="approved=true permits the operation",
            epistemic_class="FACT",
            source="synthetic-policy-test",
        )
        source_text = "POLICY-A: approved=true permits the operation."
        self._trust_fixture_source("policy-a-source", source_text)
        admitted = self.mem.admit_epistemic_memory(
            entry.memory_id,
            source_id="policy-a-source",
            source_text=source_text,
            source_hash=hashlib.sha256(source_text.encode("utf-8")).hexdigest(),
            supporting_quote="approved=true permits the operation",
            trusted_source=True,
            semantic_verification="passed",
            verifier_id="deterministic-fixture-verifier/1",
            policy_fingerprint="POLICY-A",
        )
        self.assertEqual(admitted.admission_status, "ADMITTED")

        self.assertEqual(
            [item.memory_id for item in self.mem.search_epistemic_memories(
                "approved=true",
                current_policy_fingerprint="POLICY-A",
            )],
            [entry.memory_id],
        )
        self.assertEqual(
            self.mem.search_epistemic_memories(
                "approved=true",
                current_policy_fingerprint="POLICY-B",
            ),
            [],
        )
        self.assertEqual(
            self.mem.search_epistemic_memories(
                "approved=true",
                current_policy_fingerprint="",
            ),
            [],
        )
        self.assertEqual(
            self.mem.search_epistemic_memories(
                "approved=true",
                current_policy_fingerprint="??",
            ),
            [],
        )


    def test_policy_filter_does_not_let_stale_rows_starve_current_results(self):
        def admit(key, policy):
            entry = self.mem.add_epistemic_memory(
                key=key,
                value="A signed authorization is required.",
                epistemic_class="FACT",
                source="synthetic-policy-test",
            )
            source_text = f"{policy}: A signed authorization is required."
            self._trust_fixture_source(f"source:{key}", source_text)
            result = self.mem.admit_epistemic_memory(
                entry.memory_id,
                source_id=f"source:{key}",
                source_text=source_text,
                source_hash=hashlib.sha256(source_text.encode("utf-8")).hexdigest(),
                supporting_quote="A signed authorization is required.",
                trusted_source=True,
                semantic_verification="passed",
                verifier_id="deterministic-fixture-verifier/1",
                policy_fingerprint=policy,
            )
            self.assertEqual(result.admission_status, "ADMITTED")
            return entry.memory_id

        current_id = admit("synthetic.current-policy-claim", "POLICY-A")
        admit("synthetic.newer-stale-policy-claim", "POLICY-B")

        results = self.mem.search_epistemic_memories(
            "signed authorization",
            limit=1,
            current_policy_fingerprint="POLICY-A",
        )
        self.assertEqual([item.memory_id for item in results], [current_id])


class TestPolicyFreshnessAndProcedureLifecycle(unittest.TestCase):
    """Phase 2: stale-procedure reuse, policy fingerprints and lifecycle tracing."""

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

    def _persistent_registry(self, name: str, *, execute: bool = True, version: int = 1):
        from isaac_capabilities import PersistentRWXRegistry, RWXPolicy

        path = Path(self.tmp.name) / name
        registry = PersistentRWXRegistry(path)
        registry.set_policy(
            RWXPolicy(
                "tool:isaac.search_web",
                execute=execute,
                source="owner-policy",
                version=version,
            )
        )
        return registry, path

    def test_policy_fingerprint_is_deterministic_order_independent_and_complete(self):
        import subprocess

        from isaac_capabilities import (
            PersistentRWXRegistry,
            RWXPolicy,
            policy_fingerprint,
        )

        registry_a, path_a = self._persistent_registry("a.json")
        registry_a.set_policy(
            RWXPolicy("tool:isaac.run_shell", execute=False, source="owner-policy", version=2)
        )
        fingerprint_a = policy_fingerprint(registry_a)
        self.assertEqual(len(fingerprint_a), 64)
        self.assertEqual(policy_fingerprint(registry_a), fingerprint_a)
        self.assertEqual(policy_fingerprint(registry_a), fingerprint_a)

        # Same final policies, inserted in the opposite order -> same snapshot.
        path_b = Path(self.tmp.name) / "b.json"
        registry_b = PersistentRWXRegistry(path_b)
        registry_b.set_policy(
            RWXPolicy("tool:isaac.run_shell", execute=False, source="owner-policy", version=2)
        )
        registry_b.set_policy(
            RWXPolicy("tool:isaac.search_web", execute=True, source="owner-policy", version=1)
        )
        self.assertEqual(policy_fingerprint(registry_b), fingerprint_a)

        # Same state in a fresh process -> identical fingerprint.
        script = (
            "import sys; from isaac_capabilities import PersistentRWXRegistry, policy_fingerprint; "
            "print(policy_fingerprint(PersistentRWXRegistry(sys.argv[1])))"
        )
        proc = subprocess.run(
            [sys.executable, "-c", script, str(path_a)],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.strip(), fingerprint_a)

        # Complete snapshot: a policy change changes the fingerprint.
        registry_changed, _ = self._persistent_registry("changed.json", execute=False, version=2)
        self.assertNotEqual(policy_fingerprint(registry_changed), fingerprint_a)

        # Base in-memory registry without integrity metadata is deterministic too.
        from isaac_capabilities import RWXRegistry

        in_memory = RWXRegistry(
            {
                "tool:a": RWXPolicy("tool:a", execute=True, source="owner-policy", version=1),
                "tool:b": RWXPolicy("tool:b", read=True, source="owner-policy", version=1),
            }
        )
        self.assertEqual(policy_fingerprint(in_memory), policy_fingerprint(in_memory))
        self.assertEqual(len(policy_fingerprint(in_memory)), 64)

    def test_policy_fingerprint_fails_closed_for_missing_or_invalid_registry(self):
        import json as json_module

        from isaac_capabilities import PersistentRWXRegistry, policy_fingerprint

        self.assertEqual(policy_fingerprint(None), "")
        self.assertEqual(policy_fingerprint(object()), "")

        _registry, path = self._persistent_registry("tampered.json")
        payload = json_module.loads(path.read_text(encoding="utf-8"))
        payload["integrity"]["policies_hash"] = "0" * 64
        path.write_text(json_module.dumps(payload), encoding="utf-8")
        tampered = PersistentRWXRegistry(path)
        self.assertFalse(tampered.integrity_report().get("valid"))
        self.assertEqual(policy_fingerprint(tampered), "")

        corrupt_path = Path(self.tmp.name) / "corrupt.json"
        corrupt_path.write_text("{not json", encoding="utf-8")
        corrupt = PersistentRWXRegistry(corrupt_path)
        self.assertFalse(corrupt.integrity_report().get("valid"))
        self.assertEqual(policy_fingerprint(corrupt), "")

    def test_missing_or_invalid_current_policy_blocks_policy_bound_procedures(self):
        from isaac_capabilities import policy_fingerprint as fp

        registry, _ = self._persistent_registry("current.json")
        fingerprint = fp(registry)
        self.mem.upsert_procedure(
            signature="bound-search-procedure",
            task_type="search",
            intent_hint="synthetic invoice lookup",
            keywords=["synthetic", "invoice", "lookup"],
            tools_used=["isaac.search_web"],
            reliability=0.95,
            metadata={"policy_fingerprint": fingerprint},
        )
        for current in ("", "bad fingerprint with spaces"):
            diagnostics = {}
            self.assertEqual(
                self.mem.search_procedures(
                    "synthetic invoice lookup",
                    current_policy_fingerprint=current,
                    diagnostics=diagnostics,
                ),
                [],
            )
            self.assertEqual(diagnostics.get("procedure_memory_blocked_missing_current_policy"), 1)
            self.assertEqual(diagnostics.get("stale_memory_selected"), 0)

        # Missing executor/registry resolution -> fail closed, no reuse.
        with patch("executor.get_executor", side_effect=RuntimeError("no executor")):
            diagnostics = {}
            self.assertEqual(
                self.mem.search_procedures(
                    "synthetic invoice lookup", diagnostics=diagnostics
                ),
                [],
            )
            self.assertEqual(diagnostics.get("current_policy_fingerprint_present"), 0)
            self.assertEqual(diagnostics.get("procedure_memory_blocked_missing_current_policy"), 1)

    def test_invalid_stored_fingerprint_is_blocked(self):
        from isaac_capabilities import policy_fingerprint as fp

        registry, _ = self._persistent_registry("valid.json")
        fingerprint = fp(registry)
        self.mem.upsert_procedure(
            signature="invalid-fp-procedure",
            task_type="search",
            intent_hint="synthetic invoice lookup",
            keywords=["synthetic", "invoice", "lookup"],
            tools_used=["isaac.search_web"],
            reliability=0.95,
            metadata={"policy_fingerprint": "not a valid fingerprint!!"},
        )
        diagnostics = {}
        self.assertEqual(
            self.mem.search_procedures(
                "synthetic invoice lookup",
                current_policy_fingerprint=fingerprint,
                diagnostics=diagnostics,
            ),
            [],
        )
        self.assertEqual(diagnostics.get("procedure_memory_blocked_invalid"), 1)

    def _task_with_selections(self, selections, *, typ="search", tools=None):
        from decision_trace import DecisionTrace, TracePhase

        trace = DecisionTrace()
        for data in selections:
            trace.add(TracePhase.SELECTION, "selected_candidate", data)
        return SimpleNamespace(
            id="task-phase2",
            typ=SimpleNamespace(value=typ),
            prompt="synthetic invoice lookup with policy snapshots",
            beschreibung="synthetic invoice lookup with policy snapshots",
            used_tools=[{"name": name} for name in (tools or ["web_search"])],
            score=SimpleNamespace(total=9.0),
            status=SimpleNamespace(value="done"),
            classification=None,
            decision_trace=trace,
        )

    def test_multiple_identical_fingerprints_in_trace_are_bound_and_reusable(self):
        from isaac_capabilities import policy_fingerprint as fp
        from procedure_memory import build_signature, record_task_outcome

        registry, _ = self._persistent_registry("same.json")
        fingerprint = fp(registry)
        task = self._task_with_selections(
            [
                {"metadata": {"policy_fingerprint": fingerprint}},
                {"metadata": {"policy_fingerprint": fingerprint}},
            ],
            tools=["web_search", "browser"],
        )
        record_task_outcome(task)
        procedure = self.mem.get_procedure_by_signature(build_signature(task))
        self.assertIsNotNone(procedure)
        metadata = memory_module._decode_json_object(procedure.get("metadata"))
        self.assertEqual(metadata.get("policy_fingerprint"), fingerprint)
        self.assertEqual(metadata.get("policy_binding_status"), "bound")
        self.assertEqual(metadata.get("selected_candidate_count"), 2)
        self.assertEqual(
            [p["signature"] for p in self.mem.search_procedures(
                "synthetic invoice lookup", current_policy_fingerprint=fingerprint
            )],
            [build_signature(task)],
        )

    def test_policy_change_during_task_blocks_and_never_keeps_last_fingerprint(self):
        from procedure_memory import build_signature, record_task_outcome

        registry_a, _ = self._persistent_registry("policy-a.json", version=1)
        registry_b, _ = self._persistent_registry("policy-b.json", execute=False, version=2)
        from isaac_capabilities import policy_fingerprint as fp

        fp_a, fp_b = fp(registry_a), fp(registry_b)
        self.assertNotEqual(fp_a, fp_b)

        # First run under POLICY-A stores a bound procedure.
        task_a = self._task_with_selections(
            [{"metadata": {"policy_fingerprint": fp_a}}]
        )
        record_task_outcome(task_a)
        signature = build_signature(task_a)
        stored = memory_module._decode_json_object(
            self.mem.get_procedure_by_signature(signature).get("metadata")
        )
        self.assertEqual(stored.get("policy_fingerprint"), fp_a)

        # Second run spans a policy change: first selection A, second B.
        task_mixed = self._task_with_selections(
            [
                {"metadata": {"policy_fingerprint": fp_a}},
                {"metadata": {"policy_fingerprint": fp_b}},
            ],
            tools=["web_search", "browser"],
        )
        record_task_outcome(task_mixed)
        mixed = memory_module._decode_json_object(
            self.mem.get_procedure_by_signature(build_signature(task_mixed)).get("metadata")
        )
        self.assertEqual(mixed.get("policy_binding_status"), "mixed")
        self.assertNotIn("policy_fingerprint", mixed)
        self.assertNotEqual(mixed.get("policy_fingerprint"), fp_b)
        mixed_signature = build_signature(task_mixed)
        for current in (fp_a, fp_b):
            returned = [
                p["signature"]
                for p in self.mem.search_procedures(
                    "synthetic invoice lookup",
                    current_policy_fingerprint=current,
                )
            ]
            self.assertNotIn(mixed_signature, returned)
            if current == fp_b:
                self.assertNotIn(signature, returned)

    def test_empty_trace_and_incomplete_selection_metadata_are_unbound(self):
        from decision_trace import DecisionTrace
        from procedure_memory import record_task_outcome

        cases = []
        empty_trace = self._task_with_selections([])
        cases.append(("empty-trace", empty_trace))
        no_trace = self._task_with_selections([])
        no_trace.decision_trace = None
        cases.append(("no-trace", no_trace))
        missing_data = self._task_with_selections([{"metadata": {}}])
        cases.append(("missing-fingerprint", missing_data))
        flat_data = self._task_with_selections([{"policy_fingerprint": "POLICY-A"}])
        cases.append(("fingerprint-not-in-metadata", flat_data))
        invalid_fp = self._task_with_selections(
            [{"metadata": {"policy_fingerprint": "bad fingerprint!!"}}]
        )
        cases.append(("invalid-fingerprint", invalid_fp))
        mixed_with_missing = self._task_with_selections(
            [
                {"metadata": {"policy_fingerprint": "POLICY-A"}},
                {"metadata": {}},
            ]
        )
        cases.append(("mixed-with-missing", mixed_with_missing))

        for name, task in cases:
            with self.subTest(case=name):
                task.prompt = f"synthetic invoice lookup {name}"
                task.beschreibung = task.prompt
                result = record_task_outcome(task)
                self.assertIsNotNone(result)
                proc = self.mem.get_procedure_by_signature(result["signature"])
                metadata = memory_module._decode_json_object(proc.get("metadata"))
                self.assertNotIn("policy_fingerprint", metadata)
                self.assertEqual(metadata.get("policy_binding_status"), "unbound")
                self.assertEqual(
                    [
                        p
                        for p in self.mem.search_procedures(
                            f"synthetic invoice lookup {name}",
                            current_policy_fingerprint="POLICY-A",
                        )
                        if p.get("signature") == result["signature"]
                    ],
                    [],
                )

    def test_owner_tool_procedure_requires_current_fingerprint(self):
        from isaac_capabilities import policy_fingerprint as fp
        from procedure_memory import owner_procedure_hints_for_prompt
        from tool_runtime import _procedure_hints_for_prompt

        registry_a, _ = self._persistent_registry("owner-a.json", version=1)
        registry_b, _ = self._persistent_registry("owner-b.json", execute=False, version=2)
        fp_a, fp_b = fp(registry_a), fp(registry_b)

        self.mem.upsert_procedure(
            signature="owner-weather-unbound",
            task_type="owner_action",
            intent_hint="zeige wetter",
            keywords=["wetter"],
            tools_used=["owner:weather"],
            reliability=0.95,
            metadata={"owner_action_kind": "weather"},
        )
        with patch("memory.get_memory", return_value=self.mem):
            hints, category = owner_procedure_hints_for_prompt("zeige wetter", policy_fingerprint=fp_a)
            self.assertEqual(hints, {})
            self.assertEqual(category, "")
            self.assertEqual(_procedure_hints_for_prompt("zeige wetter", policy_fingerprint=fp_a), {})

        self.mem.upsert_procedure(
            signature="owner-weather-unbound",
            task_type="owner_action",
            intent_hint="zeige wetter",
            keywords=["wetter"],
            tools_used=["owner:weather"],
            reliability=0.95,
            metadata={"owner_action_kind": "weather", "policy_fingerprint": fp_a},
        )
        with patch("memory.get_memory", return_value=self.mem):
            hints, category = owner_procedure_hints_for_prompt("zeige wetter", policy_fingerprint=fp_a)
            self.assertTrue(hints)
            self.assertEqual(category, "suche")
            stale_hints, stale_category = owner_procedure_hints_for_prompt(
                "zeige wetter", policy_fingerprint=fp_b
            )
            self.assertEqual(stale_hints, {})
            self.assertEqual(stale_category, "")

    def test_owner_preference_and_procedures_without_tool_names(self):
        from isaac_capabilities import policy_fingerprint as fp
        from procedure_memory import owner_procedure_hints_for_prompt

        registry, _ = self._persistent_registry("prefs.json")
        fingerprint = fp(registry)

        # Explicitly harmless personal preference: allowed without fingerprint,
        # but produces no tool hint and no category.
        self.mem.upsert_procedure(
            signature="harmless-preference",
            task_type="owner_preference",
            intent_hint="mag dunkles design",
            keywords=["dunkles", "design"],
            tools_used=["owner:preference"],
            reliability=0.95,
            metadata={"procedure_kind": "owner_preference", "owner_action_kind": "preference"},
        )
        results = self.mem.search_procedures(
            "dunkles design", current_policy_fingerprint=""
        )
        self.assertEqual([p["signature"] for p in results], ["harmless-preference"])
        with patch("memory.get_memory", return_value=self.mem):
            hints, category = owner_procedure_hints_for_prompt("dunkles design", policy_fingerprint=fingerprint)
            self.assertEqual(hints, {})
            self.assertEqual(category, "")

        # Safety-relevant wording turns a supposed preference into policy-bound.
        self.mem.upsert_procedure(
            signature="preference-with-shell",
            task_type="owner_preference",
            intent_hint="dunkles design dann shell befehl ausführen",
            keywords=["dunkles", "design", "shell"],
            tools_used=["owner:preference"],
            reliability=0.95,
            metadata={"procedure_kind": "owner_preference", "owner_action_kind": "preference"},
        )
        prefs_results = [
            p["signature"]
            for p in self.mem.search_procedures(
                "dunkles design shell", current_policy_fingerprint=fingerprint
            )
        ]
        self.assertNotIn("preference-with-shell", prefs_results)

        # Procedure without any tool name is still policy-bound (fail-closed).
        self.mem.upsert_procedure(
            signature="no-tool-procedure",
            task_type="code",
            intent_hint="shell befehl ausführen",
            keywords=["shell", "befehl", "code"],
            tools_used=[],
            reliability=0.95,
        )
        diagnostics = {}
        self.assertEqual(
            self.mem.search_procedures(
                "shell befehl code",
                current_policy_fingerprint=fingerprint,
                diagnostics=diagnostics,
            ),
            [],
        )
        self.assertGreaterEqual(diagnostics.get("procedure_memory_blocked_unbound"), 1)

        self.mem.upsert_procedure(
            signature="no-tool-procedure",
            task_type="code",
            intent_hint="shell befehl ausführen",
            keywords=["shell", "befehl", "code"],
            tools_used=[],
            reliability=0.95,
            metadata={"policy_fingerprint": fingerprint},
        )
        self.assertEqual(
            [
                p["signature"]
                for p in self.mem.search_procedures(
                    "shell befehl code", current_policy_fingerprint=fingerprint
                )
            ],
            ["no-tool-procedure"],
        )

    def test_alternative_retrieval_paths_respect_policy_freshness(self):
        from isaac_capabilities import policy_fingerprint as fp
        from procedure_memory import owner_procedure_hints_for_prompt
        from tool_runtime import (
            _procedure_category_hint_for_prompt,
            _procedure_hints_for_prompt,
        )

        registry_a, _ = self._persistent_registry("alt-a.json", version=1)
        registry_b, _ = self._persistent_registry("alt-b.json", execute=False, version=2)
        fp_a, fp_b = fp(registry_a), fp(registry_b)

        self.mem.upsert_procedure(
            signature="alt-owner-weather",
            task_type="owner_action",
            intent_hint="zeige wetter",
            keywords=["wetter"],
            tools_used=["owner:weather"],
            reliability=0.95,
            metadata={"owner_action_kind": "weather", "policy_fingerprint": fp_a},
        )
        self.mem.upsert_procedure(
            signature="alt-tool-search",
            task_type="search",
            intent_hint="zeige wetter",
            keywords=["wetter"],
            tools_used=["isaac.search_web"],
            reliability=0.95,
            metadata={"policy_fingerprint": fp_a},
        )

        with patch("memory.get_memory", return_value=self.mem):
            diagnostics = {}
            stale_hints = _procedure_hints_for_prompt(
                "zeige wetter", policy_fingerprint=fp_b, diagnostics=diagnostics
            )
            self.assertEqual(stale_hints, {})
            self.assertEqual(
                _procedure_category_hint_for_prompt("zeige wetter", policy_fingerprint=fp_b),
                "",
            )
            self.assertEqual(
                owner_procedure_hints_for_prompt("zeige wetter", policy_fingerprint=fp_b),
                ({}, ""),
            )
            self.assertGreaterEqual(diagnostics.get("procedure_memory_blocked_policy_mismatch", 0), 2)

            fresh_hints = _procedure_hints_for_prompt(
                "zeige wetter", policy_fingerprint=fp_a
            )
            self.assertIn("isaac.search_web", fresh_hints)

        # build_retrieval_context resolves the live policy fingerprint itself.
        with patch.object(memory_module.Memory, "_current_policy_fingerprint", return_value=fp_b):
            stale_ctx = self.mem.build_retrieval_context("zeige wetter", intent="search")
            self.assertEqual(stale_ctx.relevant_procedures, [])
        with patch.object(memory_module.Memory, "_current_policy_fingerprint", return_value=fp_a):
            fresh_ctx = self.mem.build_retrieval_context("zeige wetter", intent="search")
            self.assertEqual(
                sorted(p["signature"] for p in fresh_ctx.relevant_procedures),
                ["alt-owner-weather", "alt-tool-search"],
            )

    def test_procedure_lifecycle_diagnostics_and_selection_trace(self):
        from decision_trace import DecisionTrace
        from isaac_capabilities import policy_fingerprint as fp
        import tool_runtime
        from tool_runtime import _procedure_hints_for_prompt, select_live_tool_for_task

        registry, _ = self._persistent_registry("diag.json")
        fingerprint = fp(registry)
        self.mem.upsert_procedure(
            signature="diag-current",
            task_type="search",
            intent_hint="zeige wetter berlin",
            keywords=["wetter", "berlin", "suche"],
            tools_used=["isaac.search_web"],
            reliability=0.9,
            metadata={"policy_fingerprint": fingerprint},
        )
        self.mem.upsert_procedure(
            signature="diag-stale",
            task_type="search",
            intent_hint="zeige wetter berlin",
            keywords=["wetter", "berlin", "suche"],
            tools_used=["isaac.browser"],
            reliability=0.9,
            metadata={"policy_fingerprint": "POLICY-OLD"},
        )

        diagnostics = {}
        with patch("memory.get_memory", return_value=self.mem):
            hints = _procedure_hints_for_prompt(
                "Suche Wetter Berlin",
                policy_fingerprint=fingerprint,
                diagnostics=diagnostics,
            )
        self.assertIn("isaac.search_web", hints)
        self.assertEqual(diagnostics.get("procedure_memory_found"), 2)
        self.assertEqual(diagnostics.get("procedure_memory_evaluated"), 2)
        self.assertEqual(diagnostics.get("procedure_memory_selected"), 1)
        self.assertEqual(diagnostics.get("procedure_memory_blocked_policy_mismatch"), 1)
        self.assertEqual(diagnostics.get("procedure_hints_procedures_used"), 1)
        self.assertEqual(diagnostics.get("procedure_hints_injected"), 1)
        self.assertEqual(diagnostics.get("stale_memory_selected"), 0)

        class _FakeRegistry:
            def list_tools(self, active_only=True):
                return [
                    {
                        "tool_id": "t:search_web",
                        "name": "isaac.search_web",
                        "kind": "mcp",
                        "category": "suche",
                        "trust": 80,
                        "priority": 50,
                    }
                ]

            def get(self, identifier):
                return {"name": "isaac.search_web"}

        async def _no_mcp():
            return {"tools": [], "source": "local"}

        task = SimpleNamespace(
            id="task-selection-diagnostics",
            prompt="Suche Wetter Berlin",
            decision_trace=DecisionTrace(),
        )
        with patch("memory.get_memory", return_value=self.mem), \
             patch.object(tool_runtime, "get_tool_registry", return_value=_FakeRegistry()), \
             patch.object(tool_runtime, "discover_mcp_bridge", _no_mcp):
            decision = asyncio.run(
                select_live_tool_for_task(
                    task, task.prompt, 0, policy_registry=registry
                )
            )

        self.assertIsNotNone(decision.selected)
        metadata = decision.metadata
        self.assertEqual(metadata.get("policy_fingerprint"), fingerprint)
        self.assertTrue(metadata.get("procedure_hints_used"))
        proc_diag = metadata.get("procedure_memory") or {}
        self.assertEqual(proc_diag.get("procedure_memory_selected"), 1)
        self.assertEqual(proc_diag.get("procedure_memory_blocked_policy_mismatch"), 1)
        events = [entry.event for entry in task.decision_trace.entries]
        self.assertIn("procedure_memory_evaluated", events)
        eval_entry = next(
            e for e in task.decision_trace.entries if e.event == "procedure_memory_evaluated"
        )
        self.assertTrue(eval_entry.data.get("influenced_selection"))
        self.assertEqual(
            eval_entry.data.get("procedure_memory", {}).get("procedure_memory_found"), 2
        )

    def test_executor_trace_covers_authorization_and_execution_lifecycle(self):
        from isaac_capabilities import policy_fingerprint as fp
        import executor as executor_module
        from executor import Executor, Task, TaskType
        from task_tool_state import get_task_tool_state_store
        import tool_runtime

        registry, _ = self._persistent_registry("exec.json")
        fingerprint = fp(registry)
        self.mem.upsert_procedure(
            signature="exec-current",
            task_type="search",
            intent_hint="zeige wetter berlin",
            keywords=["wetter", "berlin", "suche"],
            tools_used=["isaac.search_web"],
            reliability=0.9,
            metadata={"policy_fingerprint": fingerprint},
        )

        class _FakeRegistry:
            def list_tools(self, active_only=True):
                return [
                    {
                        "tool_id": "t:search_web",
                        "name": "isaac.search_web",
                        "kind": "mcp",
                        "category": "suche",
                        "trust": 80,
                        "priority": 50,
                    }
                ]

            def get(self, identifier):
                return {"name": "isaac.search_web"}

        async def _no_mcp():
            return {"tools": [], "source": "local"}

        async def _fake_run_selected(selection, prompt, **kwargs):
            return {"ok": True, "output": "synthetic result", "via": "test", "status_code": 200}

        executor = object.__new__(Executor)
        executor.rwx_registry = registry
        executor._tool_state = get_task_tool_state_store()
        executor._notify = lambda task: None
        executor._checkpoint = lambda *args, **kwargs: None
        task = Task(
            id="task-executor-lifecycle",
            typ=TaskType.SEARCH,
            prompt="Suche Wetter Berlin",
            beschreibung="Suche Wetter Berlin",
        )

        with patch("memory.get_memory", return_value=self.mem), \
             patch.object(tool_runtime, "get_tool_registry", return_value=_FakeRegistry()), \
             patch.object(tool_runtime, "discover_mcp_bridge", _no_mcp), \
             patch.object(executor_module, "run_selected_tool", _fake_run_selected), \
             patch.object(executor_module, "constitution_gate_for_tool", lambda *a, **k: None):
            context, next_input = asyncio.run(
                executor._maybe_use_tool(task, task.prompt, 0, set())
            )

        self.assertIn("synthetic result", context)
        events = [entry.event for entry in task.decision_trace.entries]
        for required_event in (
            "procedure_memory_evaluated",
            "selected_candidate",
            "tool_execution_capability",
            "tool_authorization_decided",
            "execution_started",
            "execution_succeeded",
        ):
            self.assertIn(required_event, events)
        selected_entry = next(
            e for e in task.decision_trace.entries if e.event == "selected_candidate"
        )
        self.assertEqual(
            selected_entry.data.get("metadata", {}).get("policy_fingerprint"),
            fingerprint,
        )
        self.assertTrue(
            selected_entry.data.get("metadata", {}).get("procedure_hints_used")
        )
        auth_entry = next(
            e for e in task.decision_trace.entries if e.event == "tool_authorization_decided"
        )
        self.assertTrue(auth_entry.data.get("authorized"))


if __name__ == "__main__":
    unittest.main()
