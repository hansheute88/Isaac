"""End-to-end proof that a really executed offline task is traceable by task id.

The task is a real TaskType.FILE execution by the production Executor. It uses
the local file-access path only, so no provider, relay or network is involved.
The resulting audit events are then queried through the CLI trace path.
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


REAL_FILE_TASK = """
import asyncio, json
from executor import Executor, TaskType

async def main():
    executor = Executor()
    task = executor.create_task(
        typ=TaskType.FILE,
        prompt="datei: list .",
        beschreibung="real offline file task for trace",
    )
    await executor._execute(task)
    print(json.dumps({"task_id": task.id, "status": task.status.value}))

asyncio.run(main())
"""


class RealTaskTraceTests(unittest.TestCase):
    def test_really_executed_file_task_has_task_bound_trace(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp)
            init = _run(state, "init")
            self.assertEqual(init.returncode, 0, init.stderr or init.stdout)

            execution = subprocess.run(
                [sys.executable, "-c", REAL_FILE_TASK],
                cwd=ROOT,
                capture_output=True,
                text=True,
                timeout=120,
                env=_env(state),
            )
            self.assertEqual(execution.returncode, 0, execution.stderr or execution.stdout)
            result = json.loads(execution.stdout)
            self.assertEqual(result["status"], "done")
            task_id = result["task_id"]
            self.assertTrue(task_id)

            trace_proc = _run(state, "trace", task_id)
            self.assertEqual(trace_proc.returncode, 0, trace_proc.stderr or trace_proc.stdout)
            payload = json.loads(trace_proc.stdout)
            self.assertTrue(payload["found"])
            self.assertGreaterEqual(payload["event_count"], 2)
            events = payload["trace"]["events"]
            self.assertTrue(events)
            self.assertEqual({event["task_id"] for event in events}, {task_id})
            self.assertIn("task", {event["event"] for event in events})

            root_proc = _run(state, "root-cause", task_id)
            self.assertEqual(root_proc.returncode, 0, root_proc.stderr or root_proc.stdout)
            root = json.loads(root_proc.stdout)
            self.assertEqual(root["task_id"], task_id)
            self.assertTrue(root["target_event_id"])


if __name__ == "__main__":
    unittest.main()
