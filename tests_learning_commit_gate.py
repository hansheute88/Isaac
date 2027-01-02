"""Regression: Learning-Commit-Gate mit drei getrennten Checks.

Das Gate darf kein reines Score-Gate sein: Replay, Regression und Governance
müssen unabhängig voneinander False liefern können, und nur drei grüne Checks
dürfen einen Commit erlauben.
"""
from __future__ import annotations
import tests_isolation  # noqa: F401 — ISAAC_DATA_DIR in ein prozess-eigenes Temp-Verzeichnis

import ast
import unittest
from pathlib import Path
from unittest.mock import patch

import tracked_tree

from executor import Task, TaskStatus, TaskType, get_executor
from isaac_core import IsaacKernel
from learning_engine import CandidateStatus, LearningEngine


ISAAC_CORE = Path(tracked_tree.ROOT) / "isaac_core.py"
GATE_FLAGS = ("replay_passed", "regression_check_passed", "governance_approved")


def _auto_evaluate_true_nodes(tree: ast.AST) -> list[ast.Call]:
    """Alle evaluate_candidate-Aufrufe, die Gate-Flags hart auf True setzen."""
    bad: list[ast.Call] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
        if name != "evaluate_candidate":
            continue
        for kw in node.keywords:
            if kw.arg in GATE_FLAGS and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                bad.append(node)
                break
    return bad


class TestLearningCommitGateSource(unittest.TestCase):
    def test_isaac_core_does_not_hardcode_true_gate_flags(self):
        tree = ast.parse(ISAAC_CORE.read_text(encoding="utf-8"), filename=str(ISAAC_CORE))
        bad = _auto_evaluate_true_nodes(tree)
        self.assertEqual(
            bad,
            [],
            "isaac_core.py setzt replay_passed/regression_check_passed/"
            "governance_approved wieder hart auf True",
        )

    def test_isaac_core_uses_separate_verified_commit_path(self):
        tree = ast.parse(ISAAC_CORE.read_text(encoding="utf-8"), filename=str(ISAAC_CORE))
        calls = {
            node.func.attr
            for node in ast.walk(tree)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
        }
        self.assertIn("_commit_verified_candidate", calls)
        source = ISAAC_CORE.read_text(encoding="utf-8")
        self.assertIn("def _learning_replay_check", source)
        self.assertIn("def _learning_regression_check", source)
        self.assertIn("def _learning_governance_check", source)


class TestLearningCommitGateBehaviour(unittest.TestCase):
    def setUp(self):
        self.kernel = IsaacKernel()
        self.learning = LearningEngine()
        self.kernel.learning = self.learning
        self.executor = get_executor()
        self.executor._tasks.clear()
        self.task = Task(
            id="gate_task_1",
            typ=TaskType.CHAT,
            prompt="Guten Morgen",
            beschreibung="Gate-Test",
        )
        self.task.status = TaskStatus.DONE
        from logic import QualityScore

        self.task.score = QualityScore(total=8.0, length=0.8, coverage=0.8, specificity=0.8, coherence=0.8)
        self.executor._tasks[self.task.id] = self.task

    def tearDown(self):
        self.executor._tasks.clear()

    def _candidate(self, **kwargs):
        return self.learning.propose_candidate(
            observation="Beobachtung",
            relevance_notes="Test",
            evidence_task_ids=[self.task.id],
            confidence=0.8,
            **kwargs,
        )

    def test_all_three_green_checks_commit(self):
        cand = self._candidate()
        committed = self.kernel._commit_verified_candidate(cand)
        self.assertIsNotNone(committed)
        self.assertEqual(committed.status, CandidateStatus.COMMITTED)
        self.assertEqual(len(committed.commit_hash), 16)
        self.assertTrue(committed.replay_passed)
        self.assertTrue(committed.regression_check_passed)
        self.assertTrue(committed.governance_approved)

    def test_each_single_red_check_blocks_commit(self):
        check_methods = {
            "replay": "_learning_replay_check",
            "regression": "_learning_regression_check",
            "governance": "_learning_governance_check",
        }
        for cause, method_name in check_methods.items():
            with self.subTest(red_check=cause):
                cand = self._candidate()
                with patch.object(
                    self.kernel, method_name, return_value=(False, f"{cause}_red")
                ):
                    result = self.kernel._commit_verified_candidate(cand)
                self.assertIsNotNone(result)
                self.assertNotEqual(result.status, CandidateStatus.COMMITTED)
                self.assertEqual(result.commit_hash, "")
                commits = [c for c in self.learning.list_commits() if c.get("candidate_id") == cand.candidate_id]
                self.assertEqual(commits, [])
                stored = self.learning.get_candidate(cand.candidate_id)
                self.assertNotEqual(stored.status, CandidateStatus.COMMITTED)

    def test_real_failed_task_fails_regression_check(self):
        cand = self._candidate()
        self.task.status = TaskStatus.FAILED
        ok, reason = self.kernel._learning_regression_check(cand)
        self.assertFalse(ok)
        self.assertIn("regression_failed_task", reason)

    def test_real_contradiction_without_owner_fails_governance_check(self):
        cand = self._candidate(contradicts_existing=True)
        ok, reason = self.kernel._learning_governance_check(cand)
        self.assertFalse(ok)
        self.assertIn("contradicts_existing", reason)

    def test_real_missing_evidence_fails_replay_and_regression(self):
        cand = self._candidate()
        self.task.status = TaskStatus.DONE
        self.executor._tasks.clear()
        replay_ok, _ = self.kernel._learning_replay_check(cand)
        regression_ok, _ = self.kernel._learning_regression_check(cand)
        self.assertFalse(replay_ok)
        self.assertFalse(regression_ok)


if __name__ == "__main__":
    unittest.main()
