"""Regression: failure_cause in procedure_memory (Speichern + Auswahl)."""
from __future__ import annotations
import tests_isolation  # noqa: F401 — ISAAC_DATA_DIR in ein prozess-eigenes Temp-Verzeichnis

import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import memory as memory_module
import procedure_memory as pm
from decision_trace import TracePhase
from executor import Task, TaskStatus, TaskType
from logic import QualityScore
from memory import Memory


class TestFailureCauseNormalization(unittest.TestCase):
    def test_task_fields_map_to_five_causes(self):
        cases = [
            (SimpleNamespace(fehler="Timeout nach 30s"), "timeout"),
            (SimpleNamespace(error="permission denied"), "permission"),
            (SimpleNamespace(blocked_by=["protect_user"]), "permission"),
            (SimpleNamespace(status_code=404), "not_found"),
            (SimpleNamespace(fehler="connection reset by peer"), "network"),
            (SimpleNamespace(fehler="irgendwas anderes"), "unknown"),
            (SimpleNamespace(), "unknown"),
        ]
        for task, expected in cases:
            with self.subTest(expected=expected, task=vars(task)):
                self.assertEqual(pm._failure_cause(task), expected)

    def test_status_code_and_trace_data_are_read(self):
        task = Task(
            id="trace_cause",
            typ=TaskType.CHAT,
            prompt="Test",
            beschreibung="Test",
        )
        task.decision_trace.add(
            TracePhase.EXECUTION,
            "execution_failed",
            {"error": "HTTP 403 forbidden", "status_code": 403, "blocked_by": []},
        )
        self.assertEqual(pm._failure_cause(task), "permission")

    def test_degraded_factor_reads_cause_and_falls_back_to_unknown(self):
        terms = ["wetter", "berlin"]
        base = {
            "keywords": list(terms),
            "intent_hint": "suche wetter berlin",
            "reliability": 0.8,
            "success_count": 2,
            "failure_count": 3,
            "degraded": True,
            "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        old_no_cause = pm.procedure_selection_factors(base, terms=terms)
        self.assertEqual(old_no_cause["failure_cause"], "unknown")
        self.assertAlmostEqual(
            old_no_cause["degraded_factor"], pm.FAILURE_CAUSE_WEIGHTS["unknown"]
        )

        factors = {}
        for cause in pm.FAILURE_CAUSE_WEIGHTS:
            proc = {**base, "metadata": {"last_failure_cause": cause}}
            factors[cause] = pm.procedure_selection_factors(proc, terms=terms)
            self.assertEqual(factors[cause]["failure_cause"], cause)
            self.assertAlmostEqual(
                factors[cause]["degraded_factor"], pm.FAILURE_CAUSE_WEIGHTS[cause]
            )
        # Die Ursache muss die Auswahl wirklich lesen: timeout wird stärker
        # bestraft als permission, und beide stärker als unknown (Altbestand).
        self.assertLess(factors["timeout"]["rank"], factors["permission"]["rank"])
        self.assertLess(factors["permission"]["rank"], factors["unknown"]["rank"])
        self.assertAlmostEqual(factors["unknown"]["rank"], old_no_cause["rank"], places=6)


class TestFailureCausePersistence(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "isaac.db"
        self.patch = patch.object(memory_module, "DB_PATH", self.db_path)
        self.patch.start()
        self.mem = Memory()
        self.mem_patch = patch("memory.get_memory", return_value=self.mem)
        self.mem_patch.start()

    def tearDown(self):
        self.mem_patch.stop()
        self.patch.stop()
        self.tmp.cleanup()

    def test_record_task_outcome_stores_last_failure_cause(self):
        task = Task(
            id="cause_task_1",
            typ=TaskType.SEARCH,
            prompt="Suche Wetter Berlin",
            beschreibung="Suche Wetter Berlin",
        )
        task.status = TaskStatus.FAILED
        task.score = QualityScore(total=2.0, length=0.2, coverage=0.2, specificity=0.2, coherence=0.2)
        task.fehler = "Timeout"
        task.used_tools.append({"name": "isaac.search_web"})
        result = pm.record_task_outcome(task)
        self.assertIsNotNone(result)
        self.assertEqual(result.get("last_failure_cause"), "timeout")
        stored = self.mem.get_procedure_by_signature(pm.build_signature(task))
        self.assertIsNotNone(stored)
        metadata = self.mem._normalize_procedure(stored)["metadata"]
        self.assertEqual(metadata.get("last_failure_cause"), "timeout")
        self.assertTrue(self.mem._normalize_procedure(stored)["degraded"])
        factors = pm.procedure_selection_factors(
            self.mem._normalize_procedure(stored), terms=["wetter", "berlin"]
        )
        self.assertEqual(factors["failure_cause"], "timeout")

    def test_record_owner_action_outcome_stores_last_failure_cause(self):
        result = pm.record_owner_action_outcome(
            kind="web_search",
            raw="suche wetter berlin",
            ok=False,
            failure_cause="permission denied",
        )
        self.assertEqual(result.get("last_failure_cause"), "permission")
        stored = self.mem.get_procedure_by_signature(result["signature"])
        self.assertIsNotNone(stored)
        normalized = self.mem._normalize_procedure(stored)
        self.assertEqual(normalized["metadata"].get("last_failure_cause"), "permission")
        self.assertTrue(normalized["degraded"])

    def test_record_owner_action_outcome_defaults_to_unknown_without_cause(self):
        result = pm.record_owner_action_outcome(
            kind="weather", raw="wetter berlin", ok=False
        )
        self.assertEqual(result.get("last_failure_cause"), "unknown")
        stored = self.mem.get_procedure_by_signature(result["signature"])
        metadata = self.mem._normalize_procedure(stored)["metadata"]
        self.assertEqual(metadata.get("last_failure_cause"), "unknown")


if __name__ == "__main__":
    unittest.main()
