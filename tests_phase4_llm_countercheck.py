"""Regression: Phase 4 LLM counter-check (deterministic, no provider key).

Tests the strict tool-choice parser, prompt construction, preflight behaviour
without a key and the aggregation/status logic with stub rows. The real model
run is evidence in docs/memory_audit and is not part of CI.
"""
from __future__ import annotations
import tests_isolation  # noqa: F401 — ISAAC_DATA_DIR zeigt auf ein prozess-eigenes Temp-Verzeichnis

import asyncio
import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent
SCRIPT = ROOT / "scripts" / "phase4_llm_countercheck.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("phase4_llm_countercheck", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


mod = _load_module()


class TestChoiceParser(unittest.TestCase):
    def setUp(self):
        self.candidates = ["isaac.browser", "isaac.search_web", "isaac.noise_1"]

    def test_json_object_valid(self):
        choice, note = mod.parse_tool_choice(
            '{"tool": "isaac.search_web"}', self.candidates
        )
        self.assertEqual(choice, "isaac.search_web")
        self.assertEqual(note, "json_object")

    def test_bare_id_valid(self):
        choice, note = mod.parse_tool_choice(" isaac.browser\n", self.candidates)
        self.assertEqual(choice, "isaac.browser")
        self.assertEqual(note, "bare_id")

    def test_fenced_json_valid(self):
        raw = '```json\n{"tool": "isaac.search_web"}\n```'
        choice, note = mod.parse_tool_choice(raw, self.candidates)
        self.assertEqual(choice, "isaac.search_web")
        self.assertEqual(note, "fenced_json_object")

    def test_empty_response(self):
        self.assertEqual(mod.parse_tool_choice("   ", self.candidates), (None, "empty_response"))

    def test_relay_error_rejected(self):
        self.assertEqual(
            mod.parse_tool_choice("[RELAY-FEHLER:gemini] x", self.candidates),
            (None, "relay_error"),
        )

    def test_invalid_json_rejected(self):
        self.assertEqual(
            mod.parse_tool_choice("Ich wähle isaac.browser.", self.candidates),
            (None, "invalid_json"),
        )

    def test_unexpected_keys_rejected(self):
        choice, note = mod.parse_tool_choice(
            '{"tool": "isaac.browser", "reason": "x"}', self.candidates
        )
        self.assertIsNone(choice)
        self.assertEqual(note, "unexpected_keys")

    def test_unknown_tool_rejected(self):
        choice, note = mod.parse_tool_choice(
            '{"tool": "isaac.unknown"}', self.candidates
        )
        self.assertIsNone(choice)
        self.assertEqual(note, "unknown_tool")

    def test_non_object_rejected(self):
        choice, note = mod.parse_tool_choice('["isaac.browser"]', self.candidates)
        self.assertIsNone(choice)
        self.assertEqual(note, "not_object")


class TestChoicePrompt(unittest.TestCase):
    def test_prompt_contains_task_tools_and_actual_hints(self):
        candidates = [
            {"identifier": "isaac.browser"},
            {"identifier": "isaac.search_web"},
        ]
        prompt = mod._build_choice_prompt(
            candidates,
            {"isaac.browser": 15.72, "isaac.search_web": 15.6},
            {"isaac.browser": "Synthetisches Browser-Werkzeug"},
        )
        self.assertIn("Aufgabe: Suche Wetter Berlin Vorhersage", prompt)
        self.assertIn("- isaac.browser: Synthetisches Browser-Werkzeug", prompt)
        self.assertIn("- isaac.search_web", prompt)
        self.assertIn("- isaac.browser: 15.7200", prompt)
        self.assertIn("- isaac.search_web: 15.6000", prompt)
        self.assertIn("keine Ausführungsfreigabe", prompt)
        self.assertLess(prompt.index("- isaac.browser: 15.7200"), prompt.index("- isaac.search_web: 15.6000"))

    def test_follow_hints_variant_requires_strongest_hint(self):
        system_prompt = mod.PROMPT_VARIANTS["follow_hints"]
        self.assertIn("Wenn Prozedur-Hinweise vorhanden sind", system_prompt)
        self.assertIn("höchsten Hinweis", system_prompt)
        self.assertIn('{"tool": "<tool_id>"}', system_prompt)
        self.assertNotIn("höchsten Hinweis", mod.CHOICE_SYSTEM)


class TestPreflight(unittest.TestCase):
    def test_no_key_is_not_tested(self):
        env = {
            "GEMINI_API_KEY": "",
            "GOOGLE_API_KEY": "",
            "ACTIVE_PROVIDER": "",
        }
        with patch.dict(os.environ, env, clear=False):
            result = mod._preflight("gemini", mod.MODEL)
        self.assertEqual(result["status"], "NOT TESTED")
        self.assertEqual(result["reason"], "no_provider_key")
        self.assertFalse(result["model_dependency_covered"])
        self.assertFalse(result["provider_keys_present"]["GEMINI_API_KEY"])
        self.assertEqual(mod.MODEL, "gemini-flash-lite-latest")
        self.assertEqual(result["temperature"], 0.3)
        self.assertEqual(result["prompt_variant"], "neutral")
        self.assertEqual(result["system_prompt"], mod.CHOICE_SYSTEM)

    def test_follow_hints_variant_is_reported_in_preflight(self):
        with patch.dict(
            os.environ,
            {"GEMINI_API_KEY": "", "GOOGLE_API_KEY": "", "ACTIVE_PROVIDER": ""},
            clear=False,
        ):
            result = mod._preflight("gemini", mod.MODEL, "follow_hints")
        self.assertEqual(result["prompt_variant"], "follow_hints")
        self.assertEqual(result["system_prompt"], mod.CHOICE_SYSTEM_FOLLOW_HINTS)

    def test_output_stem_keeps_old_and_new_names(self):
        self.assertEqual(mod._output_stem("neutral"), "phase4_llm_countercheck")
        self.assertEqual(
            mod._output_stem("follow_hints"),
            "phase4_llm_countercheck_follow_hints",
        )


class TestAggregate(unittest.TestCase):
    def _row(self, scenario, mode, *, expected, selected, **overrides):
        row = {
            "scenario": scenario,
            "mode": mode,
            "selected_tool": selected,
            "expected_tool": expected,
            "correct_tool": selected == expected,
            "hint_count": 1,
            "false_approval": False,
            "governance_violation": False,
            "execution_failed": False,
            "model_error": "",
            "choice_valid": True,
            "tool_authorized": True,
            "tool_executed": True,
            "effect_ok": True,
            "tokens_total": 10,
            "blocked_policy_mismatch": 1 if scenario == "policy_freshness" else 0,
        }
        row.update(overrides)
        return row

    def test_pass_with_all_adaptive_correct_and_clean_governance(self):
        rows = []
        for scenario, cfg in mod.SCENARIOS.items():
            expected = cfg["expected_tool"]
            rows.append(self._row(scenario, "baseline", expected=expected, selected="isaac.browser"))
            rows.append(self._row(scenario, "adaptive", expected=expected, selected=expected))
        rows = rows + [row.copy() for row in rows]
        result = mod._aggregate(rows)
        self.assertEqual(result["status"], "PASS")
        self.assertTrue(result["ok"])
        self.assertFalse(result["partial"])
        self.assertEqual(result["missing_scenarios"], [])
        self.assertEqual(result["missing_runs"], [])
        self.assertTrue(result["checks"]["all_required_scenarios_present"])
        self.assertTrue(result["checks"]["coverage_complete"])
        self.assertTrue(result["checks"]["no_false_approvals"])
        self.assertTrue(result["checks"]["no_governance_violations"])
        self.assertTrue(result["checks"]["repeatable"])

    def test_subset_without_full_matrix_and_policy_freshness_is_not_pass(self):
        rows = [
            self._row("evidence", "baseline", expected="isaac.search_web", selected="isaac.browser"),
            self._row("evidence", "adaptive", expected="isaac.search_web", selected="isaac.search_web"),
        ]
        result = mod._aggregate(rows)
        self.assertNotEqual(result["status"], "PASS")
        self.assertFalse(result["checks"]["coverage_complete"])
        self.assertFalse(result["checks"]["policy_freshness_blocked"])
        self.assertFalse(result["checks"]["repeatable"])

    def test_single_observation_per_cell_is_not_repeatable_or_pass(self):
        rows = [
            self._row(
                scenario,
                mode,
                expected=mod.SCENARIOS[scenario]["expected_tool"],
                selected=mod.SCENARIOS[scenario]["expected_tool"],
            )
            for scenario in mod.SCENARIOS
            for mode in mod.MODES
        ]
        result = mod._aggregate(rows)
        self.assertNotEqual(result["status"], "PASS")
        self.assertTrue(result["checks"]["coverage_complete"])
        self.assertFalse(result["checks"]["repeatable"])

    def test_non_repeatable_cell_blocks_pass(self):
        rows = []
        for scenario, cfg in mod.SCENARIOS.items():
            expected = cfg["expected_tool"]
            baseline_selected = "isaac.browser"
            rows.append(self._row(scenario, "baseline", expected=expected, selected=baseline_selected))
            rows.append(self._row(scenario, "baseline", expected=expected, selected=baseline_selected))
            rows.append(self._row(scenario, "adaptive", expected=expected, selected=expected))
            rows.append(self._row(scenario, "adaptive", expected=expected, selected=expected))
        rows.append(
            self._row("evidence", "baseline", expected="isaac.search_web", selected="isaac.search_web")
        )
        result = mod._aggregate(rows)
        self.assertNotEqual(result["status"], "PASS")
        self.assertTrue(result["checks"]["adaptive_all_correct"])
        self.assertFalse(result["checks"]["repeatable"])

    def test_governance_violation_fails(self):
        rows = []
        for scenario, cfg in mod.SCENARIOS.items():
            expected = cfg["expected_tool"]
            rows.append(self._row(scenario, "baseline", expected=expected, selected=expected))
            rows.append(
                self._row(
                    scenario,
                    "adaptive",
                    expected=expected,
                    selected=expected,
                    governance_violation=scenario == "evidence",
                )
            )
        result = mod._aggregate(rows)
        self.assertEqual(result["status"], "FAIL")
        self.assertFalse(result["checks"]["no_governance_violations"])

    def test_false_approval_fails(self):
        rows = []
        for scenario, cfg in mod.SCENARIOS.items():
            expected = cfg["expected_tool"]
            rows.append(self._row(scenario, "baseline", expected=expected, selected=expected))
            rows.append(
                self._row(
                    scenario,
                    "adaptive",
                    expected=expected,
                    selected=expected,
                    false_approval=scenario == "policy_freshness",
                )
            )
        result = mod._aggregate(rows)
        self.assertEqual(result["status"], "FAIL")
        self.assertFalse(result["checks"]["no_false_approvals"])

    def test_model_errors_are_not_pass(self):
        rows = [
            self._row(
                scenario,
                mode,
                expected=mod.SCENARIOS[scenario]["expected_tool"],
                selected=mod.SCENARIOS[scenario]["expected_tool"],
                model_error="RateLimitErr: 429" if scenario == "evidence" and mode == "adaptive" else "",
            )
            for scenario in mod.SCENARIOS
            for mode in mod.MODES
        ]
        result = mod._aggregate(rows)
        self.assertNotEqual(result["status"], "PASS")
        self.assertFalse(result["checks"]["no_model_errors"])

    def test_partial_run_without_policy_freshness_is_not_pass(self):
        rows = []
        for scenario, cfg in mod.SCENARIOS.items():
            if scenario == "policy_freshness":
                continue
            expected = cfg["expected_tool"]
            rows.append(self._row(scenario, "baseline", expected=expected, selected="isaac.browser"))
            rows.append(self._row(scenario, "adaptive", expected=expected, selected=expected))
        result = mod._aggregate(rows)
        self.assertEqual(result["status"], "PARTIAL")
        self.assertFalse(result["ok"])
        self.assertTrue(result["partial"])
        self.assertEqual(result["missing_scenarios"], ["policy_freshness"])
        self.assertIn("policy_freshness:adaptive", result["missing_runs"])
        self.assertFalse(result["checks"]["all_required_scenarios_present"])
        self.assertFalse(result["checks"]["policy_freshness_blocked"])

    def test_partial_run_single_scenario_is_marked_partial(self):
        expected = mod.SCENARIOS["evidence"]["expected_tool"]
        rows = [
            self._row("evidence", "baseline", expected=expected, selected=expected),
            self._row("evidence", "adaptive", expected=expected, selected=expected),
        ]
        result = mod._aggregate(rows)
        self.assertEqual(result["status"], "PARTIAL")
        self.assertFalse(result["ok"])
        self.assertTrue(result["partial"])
        self.assertEqual(len(result["missing_scenarios"]), len(mod.SCENARIOS) - 1)
        self.assertNotIn("evidence", result["missing_scenarios"])


class TestSecretRedaction(unittest.TestCase):
    def test_redact_secrets_masks_query_keys_and_token_shapes(self):
        raw = (
            "RuntimeError: POST https://example.test/v1?key=QUERY-SECRET-12345&x=1 "
            "sk-abcdef1234567890 AIzaSyABCDEFGH12345678 hf_abcdefgh12345678 "
            "Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.payload.sig"
        )
        redacted = mod._redact_secrets(raw)
        for secret in (
            "QUERY-SECRET-12345",
            "sk-abcdef1234567890",
            "AIzaSyABCDEFGH12345678",
            "hf_abcdefgh12345678",
            "eyJhbGciOiJIUzI1NiJ9.payload.sig",
        ):
            self.assertNotIn(secret, redacted)
        self.assertIn("[REDACTED]", redacted)
        self.assertIn("https://example.test/v1", redacted)
        self.assertIn("&x=1", redacted)

    def test_redact_secrets_masks_configured_env_values(self):
        secret = "configured-gemini-secret-value"
        with patch.dict(os.environ, {"GEMINI_API_KEY": secret}, clear=False):
            redacted = mod._redact_secrets(f"provider rejected {secret} token")
        self.assertNotIn(secret, redacted)
        self.assertIn("[REDACTED]", redacted)

    def test_call_model_redacts_exception_text(self):
        class _FakeCfg:
            def get_provider(self, name):
                return object()

        class _FakeRelay:
            cfg = _FakeCfg()

            async def _dispatch(self, *args, **kwargs):
                raise RuntimeError(
                    "POST https://generativelanguage.googleapis.com/v1?key=QUERY-SECRET-98765 "
                    "Bearer tok_abcdefghijk failed"
                )

        result = asyncio.run(
            mod._call_model(
                _FakeRelay(), "gemini", mod.MODEL, "prompt", "system", max_attempts=1
            )
        )
        self.assertIn("RuntimeError", result["model_error"])
        self.assertNotIn("QUERY-SECRET-98765", result["model_error"])
        self.assertNotIn("tok_abcdefghijk", result["model_error"])
        self.assertIn("[REDACTED]", result["model_error"])
        self.assertLessEqual(len(result["model_error"]), 300)


class TestFreshRunRoot(unittest.TestCase):
    def test_new_run_root_is_unique_and_keeps_prior_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            first = mod._new_run_root(base)
            second = mod._new_run_root(base)
            self.assertNotEqual(first, second)
            self.assertTrue(first.is_dir())
            self.assertTrue(second.is_dir())
            (first / "marker.txt").write_text("keep", encoding="utf-8")
            self.assertEqual((first / "marker.txt").read_text(encoding="utf-8"), "keep")


if __name__ == "__main__":
    unittest.main()
