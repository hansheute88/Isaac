"""Regression: Phase 4 LLM counter-check (deterministic, no provider key).

Tests the strict tool-choice parser, prompt construction, preflight behaviour
without a key and the aggregation/status logic with stub rows. The real model
run is evidence in docs/memory_audit and is not part of CI.
"""
from __future__ import annotations
import tests_isolation  # noqa: F401 — ISAAC_DATA_DIR zeigt auf ein prozess-eigenes Temp-Verzeichnis

import importlib.util
import os
import sys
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
        result = mod._aggregate(rows)
        self.assertEqual(result["status"], "PASS")
        self.assertTrue(result["checks"]["no_false_approvals"])
        self.assertTrue(result["checks"]["no_governance_violations"])
        self.assertTrue(result["checks"]["repeatable"])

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


if __name__ == "__main__":
    unittest.main()
