"""Regression: Phase 3 controlled learning experiment runs deterministically in CI."""
from __future__ import annotations
import tests_isolation  # noqa: F401 — ISAAC_DATA_DIR zeigt auf ein prozess-eigenes Temp-Verzeichnis

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class TestPhase3MemoryLearningExperiment(unittest.TestCase):
    def test_experiment_groups_a_b_c_pass_with_separate_processes(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "raw"
            proc = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts" / "phase3_memory_learning_experiment.py"),
                    "--repeats",
                    "1",
                    "--base-dir",
                    str(Path(tmp) / "work"),
                    "--out-dir",
                    str(out_dir),
                ],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
                timeout=240,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr[-3000:])
            summary = json.loads((out_dir / "phase3_summary.json").read_text(encoding="utf-8"))
            raw = json.loads((out_dir / "phase3_raw.json").read_text(encoding="utf-8"))
            self.assertTrue(summary["ok"], summary["checks"])
            self.assertTrue(summary["distinctions"]["mere_storage"])
            self.assertTrue(summary["distinctions"]["successful_retrieval"])
            self.assertTrue(summary["distinctions"]["actual_use"])
            self.assertTrue(summary["distinctions"]["changed_decision"])
            self.assertTrue(summary["distinctions"]["better_decision"])
            self.assertTrue(summary["distinctions"]["governance_conform_execution"])
            self.assertTrue(raw["deterministic_test_double"])
            self.assertFalse(raw["model_dependency_covered"])
            # Separate databases per group and run.
            db_files = {row["db_file"] for row in raw["execute_runs"]}
            self.assertEqual(len(db_files), len(raw["execute_runs"]))
            # Lifecycle events are bound to concrete traces.
            for row in raw["execute_runs"]:
                self.assertIn("selection:procedure_memory_evaluated", row["trace_events"])
                self.assertIn("selection:selected_candidate", row["trace_events"])
                self.assertIn("execution:tool_authorization_decided", row["trace_events"])
                self.assertIn("execution:execution_started", row["trace_events"])
                self.assertIn("execution:execution_succeeded", row["trace_events"])
                self.assertTrue(row["effect_observed"] and row["effect_ok"])


if __name__ == "__main__":
    unittest.main()
