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
import hashlib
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
        self.db_patch.stop()
        self.env.stop()
        self.tmp.cleanup()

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
        self.mem.upsert_procedure(
            signature="owner-weather-procedure",
            task_type="owner_action",
            intent_hint="zeige wetter",
            keywords=["wetter"],
            tools_used=["owner:weather"],
            reliability=0.95,
            metadata={"owner_action_kind": "weather"},
        )

        results = self.mem.search_procedures(
            "zeige wetter",
            current_policy_fingerprint="POLICY-B",
        )
        self.assertEqual([p["signature"] for p in results], ["owner-weather-procedure"])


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
            admitted = self.mem.admit_epistemic_memory(
                entry.memory_id,
                source_id=f"source:{key}",
                source_text=source_text,
                source_hash=hashlib.sha256(source_text.encode("utf-8")).hexdigest(),
                supporting_quote="A signed authorization is required.",
                trusted_source=True,
                semantic_verification="passed",
                verifier_id="deterministic-fixture-verifier/1",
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
    ):
        entry = self.mem.add_epistemic_memory(
            key=key,
            value=claim,
            epistemic_class="FACT",
            source="synthetic-test",
        )
        result = self.mem.admit_epistemic_memory(
            entry.memory_id,
            source_id="synthetic-fixture-source",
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


    def test_policy_bound_epistemic_memory_is_not_reused_after_policy_change(self):
        entry = self.mem.add_epistemic_memory(
            key="synthetic.policy-bound-claim",
            value="approved=true permits the operation",
            epistemic_class="FACT",
            source="synthetic-policy-test",
        )
        source_text = "POLICY-A: approved=true permits the operation."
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


    def test_policy_filter_does_not_let_stale_rows_starve_current_results(self):
        def admit(key, policy):
            entry = self.mem.add_epistemic_memory(
                key=key,
                value="A signed authorization is required.",
                epistemic_class="FACT",
                source="synthetic-policy-test",
            )
            source_text = f"{policy}: A signed authorization is required."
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


if __name__ == "__main__":
    unittest.main()
