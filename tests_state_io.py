from __future__ import annotations
import tests_isolation  # noqa: F401 — ISAAC_DATA_DIR zeigt auf ein prozess-eigenes Temp-Verzeichnis (Zyklus 17)

import json
import os

os.environ["ISAAC_PRIVILEGE_MODE"] = "user"

import tempfile
import unittest
from pathlib import Path

from state_io import atomic_write_json, load_json_or_recover
from task_tool_state import TaskToolStateStore


class StateIoTests(unittest.TestCase):
    def test_atomic_write_json_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "state.json"
            atomic_write_json(target, {"ok": True}, mode=0o600)
            self.assertEqual(json.loads(target.read_text(encoding="utf-8")), {"ok": True})
            mode = os.stat(target).st_mode & 0o777
            self.assertEqual(mode, 0o600)

    def test_load_json_or_recover_with_invalid_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "broken.json"
            target.write_text("{invalid-json", encoding="utf-8")
            value = load_json_or_recover(target, fallback_factory=list, context="test")
            self.assertEqual(value, [])

    def test_load_json_or_recover_with_invalid_utf8(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "broken.json"
            target.write_bytes(b"\xff\xfe\x00")
            value = load_json_or_recover(target, fallback_factory=dict, context="test")
            self.assertEqual(value, {})

    def test_task_tool_state_store_skips_invalid_entries(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "task_state.json"
            target.write_text(json.dumps([
                {"task_id": "ok-1", "status": "idle"},
                {"task_id": "", "status": "invalid"},
                {"task_id": "broken", "tool_history": ["bad"]},
                "not-a-dict"
            ]), encoding="utf-8")
            store = TaskToolStateStore(path=target)
            exported = store.export_for_tasks()
            self.assertIn("ok-1", exported)
            self.assertNotIn("", exported)


class EvalProvenanceTests(unittest.TestCase):
    """G1: Eval-Ergebnisse werden an Revision, Harness, Suite und Umgebung gebunden."""

    @staticmethod
    def _result() -> dict:
        return {
            "ok": True,
            "suites": [
                {"suite": "governance", "passed": 3, "total": 3},
                {"suite": "kernel_benchmark", "passed": 2, "total": 2},
            ],
            "passed": 5,
            "total": 5,
        }

    def test_build_and_verify_manifest(self):
        from evals.eval_provenance import (
            SCHEMA,
            build_provenance,
            harness_hash,
            verify_provenance,
        )

        manifest = build_provenance(self._result(), seed=7, deterministic=True)
        self.assertEqual(manifest["schema"], SCHEMA)
        self.assertEqual(manifest["seed"], 7)
        self.assertTrue(manifest["deterministic"])
        self.assertTrue(manifest["source_revision"])
        self.assertEqual(len(manifest["harness_hash"]), 64)
        self.assertEqual(len(manifest["result_hash"]), 64)
        self.assertEqual(manifest["harness_hash"], harness_hash())
        self.assertEqual(manifest["suites"][0]["suite"], "governance")
        verification = verify_provenance(manifest)
        self.assertTrue(verification["ok"], verification)

    def test_tamper_and_missing_fields_fail_verification(self):
        from evals.eval_provenance import build_provenance, verify_provenance

        manifest = build_provenance(self._result())
        tampered = json.loads(json.dumps(manifest))
        tampered["source_revision"] = "deadbeef"
        self.assertFalse(verify_provenance(tampered)["ok"])

        missing = json.loads(json.dumps(manifest))
        missing.pop("environment")
        self.assertFalse(verify_provenance(missing)["ok"])

    def test_result_hash_binds_suite_results(self):
        from evals.eval_provenance import build_provenance

        baseline = build_provenance(self._result(), deterministic=False)
        changed_result = self._result()
        changed_result["suites"][0]["passed"] = 2
        changed = build_provenance(changed_result, deterministic=False)
        self.assertFalse(baseline["deterministic"])
        self.assertNotEqual(baseline["result_hash"], changed["result_hash"])
        self.assertNotEqual(baseline["manifest_hash"], changed["manifest_hash"])

    def test_result_hash_ignores_runtime_values(self):
        """Derselbe Lauf mit anderer Laufzeit muss denselben result_hash ergeben."""
        from evals.eval_provenance import build_provenance, stable_result

        slow = {
            "ok": True,
            "timestamp": 1.0,
            "metrics": {"cost_latency": {"total_runtime_seconds": 1.5}},
            "cases": [{
                "task_id": "a",
                "detail": {"duration": 0.7, "commit_hash": "a4de4547a44911b9"},
            }],
        }
        fast = {
            "ok": True,
            "timestamp": 2.0,
            "metrics": {"cost_latency": {"total_runtime_seconds": 0.2}},
            "cases": [{
                "task_id": "a",
                "detail": {"duration": 0.1, "commit_hash": "e578347ed7435091"},
            }],
        }

        slow_hash = build_provenance(stable_result(slow), deterministic=False)["result_hash"]
        fast_hash = build_provenance(stable_result(fast), deterministic=False)["result_hash"]
        self.assertEqual(slow_hash, fast_hash)

        # Ohne Normalisierung hängt der Hash an den Laufzeiten — der Grund für stable_result.
        self.assertNotEqual(
            build_provenance(slow, deterministic=False)["result_hash"],
            build_provenance(fast, deterministic=False)["result_hash"],
        )


if __name__ == "__main__":
    unittest.main()
