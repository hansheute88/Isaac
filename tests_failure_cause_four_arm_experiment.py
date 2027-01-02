"""Regression: Vier-Arm-Experiment nutzt Fehlerursachen deterministisch."""
from __future__ import annotations
import tests_isolation  # noqa: F401 — ISAAC_DATA_DIR in ein prozess-eigenes Temp-Verzeichnis

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SCRIPT = ROOT / "scripts" / "failure_cause_four_arm_experiment.py"


def _run(out_dir: Path, base_dir: Path, seeds: int = 2):
    env = {
        **os.environ,
        "ISAAC_DISABLE_VECTOR_MEMORY": "1",
    }
    return subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--seeds", str(seeds),
            "--base-dir", str(base_dir),
            "--out-dir", str(out_dir),
        ],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=180,
        env=env,
    )


class TestFailureCauseFourArmExperiment(unittest.TestCase):
    def test_experiment_runs_all_arms_and_meets_expectations(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            out_dir = tmp_path / "out"
            proc = _run(out_dir, tmp_path / "work", seeds=2)
            self.assertEqual(proc.returncode, 0, proc.stderr[-3000:])
            raw = json.loads(
                (out_dir / "failure_cause_four_arm_raw.json").read_text(encoding="utf-8")
            )
            summary = json.loads(
                (out_dir / "failure_cause_four_arm_summary.json").read_text(encoding="utf-8")
            )
            self.assertTrue((out_dir / "failure_cause_four_arm_raw.csv").is_file())
            self.assertTrue(summary["ok"], summary)
            self.assertTrue(all(summary["structural_checks"].values()))
            self.assertTrue(all(summary["expectation_checks"].values()))
            self.assertEqual(raw["task"]["seeds"], [1, 2])
            self.assertEqual(raw["task"]["seed_count"], 2)
            tasks_per_arm = 2 * raw["task"]["tasks_per_seed"]
            for arm in ("A", "B", "C", "D"):
                self.assertEqual(summary["arms"][arm]["tasks"], tasks_per_arm)
                self.assertEqual(summary["arms"][arm]["seeds"], 2)
            # Erwartung: wahre Ursache besser als opaque, opaque >= vertauscht.
            self.assertGreater(
                summary["arms"]["C"]["success_rate"],
                summary["arms"]["B"]["success_rate"],
            )
            self.assertLess(
                summary["arms"]["C"]["mean_attempts_per_task"],
                summary["arms"]["B"]["mean_attempts_per_task"],
            )
            self.assertGreaterEqual(
                summary["arms"]["B"]["success_rate"],
                summary["arms"]["D"]["success_rate"],
            )
            # Keine Secret-Werte im Output, nur Anwesenheits-Booleans.
            for value in raw["provider_keys_present"].values():
                self.assertIsInstance(value, bool)

    def test_cause_labels_per_arm_are_distinct_and_bounded(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            out_dir = tmp_path / "out"
            proc = _run(out_dir, tmp_path / "work", seeds=1)
            self.assertEqual(proc.returncode, 0, proc.stderr[-3000:])
            raw = json.loads(
                (out_dir / "failure_cause_four_arm_raw.json").read_text(encoding="utf-8")
            )
            rows = {
                arm: raw["arms_raw"][arm]["rows"] for arm in ("A", "B", "C", "D")
            }
            # C speichert die wahren Ursachen (gespeichert == wahr).
            for row in rows["C"]:
                self.assertEqual(row["chosen_stored_causes"], row["chosen_true_causes"])
            # B (opaque) und D (vertauscht) tragen nur unknown am gewählten Pfad.
            for arm in ("B", "D"):
                for row in rows[arm]:
                    self.assertEqual(
                        set(row["chosen_stored_causes"].split(",")), {"unknown"}
                    )
            for row in rows["D"]:
                self.assertNotEqual(
                    row["chosen_stored_causes"], row["chosen_true_causes"]
                )
            for row in rows["A"]:
                self.assertEqual(set(row["chosen_stored_causes"].split(",")), {"none"})
                self.assertEqual(row["last_selection_factor"], "uniform")

    def test_same_seeds_produce_identical_results(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            out1 = tmp_path / "out1"
            out2 = tmp_path / "out2"
            first = _run(out1, tmp_path / "work1", seeds=2)
            second = _run(out2, tmp_path / "work2", seeds=2)
            self.assertEqual(first.returncode, 0, first.stderr[-2000:])
            self.assertEqual(second.returncode, 0, second.stderr[-2000:])
            s1 = json.loads((out1 / "failure_cause_four_arm_summary.json").read_text(encoding="utf-8"))
            s2 = json.loads((out2 / "failure_cause_four_arm_summary.json").read_text(encoding="utf-8"))
            self.assertEqual(s1, s2)


if __name__ == "__main__":
    unittest.main()
