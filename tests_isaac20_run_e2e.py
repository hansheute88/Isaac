"""Real offline execution through the CLI `run --execute` path.

The command goes through the existing Executor with a real `TaskType.FILE`
task. It reads a marker from the isolated workspace, so no provider, relay or
network is involved. The default envelope path remains unchanged.
"""
from __future__ import annotations

import tests_isolation  # noqa: F401 — ISAAC_DATA_DIR zeigt auf ein prozess-eigenes Temp-Verzeichnis

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def _env(state_root: Path) -> dict[str, str]:
    env = dict(os.environ)
    env["ISAAC_STATE_DIR"] = str(state_root)
    env["ISAAC_DISABLE_VECTOR_MEMORY"] = "1"
    return env


def _run(state_root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "isaac_cli", "--state-dir", str(state_root), *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=120,
        env=_env(state_root),
    )


class RunExecutionTests(unittest.TestCase):
    def test_run_execute_reads_real_workspace_file_and_is_traceable(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp)
            init = _run(state, "init")
            self.assertEqual(init.returncode, 0, init.stderr or init.stdout)

            marker = state / "workspace" / "rank7-marker.txt"
            marker.parent.mkdir(parents=True, exist_ok=True)
            marker.write_text("rank7-offline-marker\n", encoding="utf-8")

            proc = _run(
                state,
                "run", "--execute",
                "--task", "datei: read rank7-marker.txt",
                "--task-id", "rank7-file",
            )
            self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
            payload = json.loads(proc.stdout)
            self.assertEqual(payload["schema"], "isaac.cli.run.v1")
            self.assertEqual(payload["schema_version"], 1)
            self.assertTrue(payload["ok"])
            self.assertTrue(payload["executed"])
            self.assertEqual(payload["task_id"], "rank7-file")
            self.assertEqual(payload["output"]["status"], "done")
            self.assertIn("rank7-offline-marker", payload["output"]["answer"])

            trace_proc = _run(state, "trace", "rank7-file")
            self.assertEqual(trace_proc.returncode, 0, trace_proc.stderr or trace_proc.stdout)
            trace = json.loads(trace_proc.stdout)
            self.assertTrue(trace["found"])
            self.assertGreaterEqual(trace["event_count"], 2)
            self.assertEqual(
                {event["task_id"] for event in trace["trace"]["events"]},
                {"rank7-file"},
            )

    def test_run_execute_refuses_non_file_task_without_provider_attempt(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp)
            init = _run(state, "init")
            self.assertEqual(init.returncode, 0, init.stderr or init.stdout)

            proc = _run(state, "run", "--execute", "--task", "demo")
            self.assertEqual(proc.returncode, 2, proc.stderr or proc.stdout)
            payload = json.loads(proc.stdout)
            self.assertEqual(payload["schema"], "isaac.cli.error.v1")
            self.assertEqual(payload["schema_version"], 1)
            self.assertFalse(payload["ok"])
            self.assertIn("local file tasks only", payload["error"])

    def test_import_error_inside_executor_is_not_an_installed_wheel_rejection(self):
        """A broken checkout import must stay a real checkout error.

        The temporary ``executor.py`` shadows the real module and raises an
        ImportError while the executor module is loading. That is not the
        installed-wheel case (module absent); the CLI must expose the error
        and must not emit the "full runtime" rejection with exit 2.
        """
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            state = base / "state"
            state.mkdir()
            broken = base / "broken"
            broken.mkdir()
            (broken / "executor.py").write_text(
                'raise ImportError("simulated executor import failure")\n',
                encoding="utf-8",
            )
            env = _env(state)
            env["PYTHONPATH"] = os.pathsep.join([str(broken), str(ROOT)])

            proc = subprocess.run(
                [
                    sys.executable, "-m", "isaac_cli", "--state-dir", str(state),
                    "run", "--execute", "--task", "datei: read missing.txt",
                ],
                cwd=broken,
                capture_output=True,
                text=True,
                timeout=120,
                env=env,
            )

            self.assertEqual(proc.returncode, 5, proc.stderr or proc.stdout)
            self.assertNotIn("Traceback", proc.stderr)
            payload = json.loads(proc.stdout)
            self.assertEqual(payload["schema"], "isaac.cli.error.v1")
            self.assertEqual(payload["schema_version"], 1)
            self.assertFalse(payload["ok"])
            self.assertEqual(payload["exit_code"], 5)
            self.assertIn("ImportError: simulated executor import failure", payload["error"])
            self.assertNotIn("full Isaac runtime", payload["error"])
            self.assertNotIn("SDK-envelope path", payload["error"])


if __name__ == "__main__":
    unittest.main()
