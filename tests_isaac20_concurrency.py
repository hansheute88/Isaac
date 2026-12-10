"""Real cross-process tests for concurrency-safe governance state.

Each writer is a separate Python process. Registry and ledger workers load the
state before a shared start signal, so a missing lock/revision would make the
last writer overwrite earlier ones. Audit workers append concurrently and must
produce unique, monotone revision offsets without interleaved JSON lines.
"""
from __future__ import annotations

import tests_isolation  # noqa: F401 — ISAAC_DATA_DIR zeigt auf ein prozess-eigenes Temp-Verzeichnis

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from isaac_capabilities import PersistentRWXRegistry

ROOT = Path(__file__).resolve().parent
WORKERS = 10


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


def _run_code(state_root: Path, code: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-c", code, str(state_root), *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=120,
        env=_env(state_root),
    )


REGISTRY_WORKER = """
import sys, time
from pathlib import Path
from isaac_capabilities import PersistentRWXRegistry, RWXPolicy

root = Path(sys.argv[1])
index = int(sys.argv[2])
ready = Path(sys.argv[3])
start = Path(sys.argv[4])
registry = PersistentRWXRegistry(root / "data" / "capabilities.json")
ready.write_text(str(index), encoding="utf-8")
while not start.exists():
    time.sleep(0.01)
registry.set_policy(RWXPolicy(
    resource=f"filesystem:/parallel-{index}",
    read=True,
    source="parallel",
))
"""

LEDGER_WORKER = """
import sys, time
from pathlib import Path
from isaac_guardrails import QuarantineLedger

root = Path(sys.argv[1])
index = int(sys.argv[2])
ready = Path(sys.argv[3])
start = Path(sys.argv[4])
ledger = QuarantineLedger(root / "data" / "quarantine.json")
ready.write_text(str(index), encoding="utf-8")
while not start.exists():
    time.sleep(0.01)
ledger.quarantine(f"parallel-{index}", approved_by="concurrency-test")
"""

AUDIT_WORKER = """
import sys, time
from pathlib import Path
from audit import AuditLog

root = Path(sys.argv[1])
index = int(sys.argv[2])
ready = Path(sys.argv[3])
start = Path(sys.argv[4])
ready.write_text(str(index), encoding="utf-8")
while not start.exists():
    time.sleep(0.01)
for number in range(8):
    AuditLog.action(
        "concurrency",
        "append",
        f"worker={index} number={number}",
        task_id=f"parallel-{index}",
    )
"""

REGISTRY_CONFLICT = """
import json, sys
from pathlib import Path
from isaac_capabilities import PersistentRWXRegistry, RWXPolicy
from governance_integrity import RevisionConflict

path = Path(sys.argv[1]) / "data" / "capabilities.json"
first = PersistentRWXRegistry(path)
stale = PersistentRWXRegistry(path)
first.set_policy(RWXPolicy("filesystem:/first", read=True, source="conflict"))
try:
    stale.save()
except RevisionConflict:
    pass
else:
    raise SystemExit("stale registry save did not raise RevisionConflict")
stale.set_policy(RWXPolicy("filesystem:/second", read=True, source="conflict"))
final = PersistentRWXRegistry(path)
print(json.dumps({
    "resources": [policy.resource for policy in final.policies()],
    "revision": final.integrity_report()["revision"],
}))
"""

LEDGER_CONFLICT = """
import json, sys
from pathlib import Path
from isaac_guardrails import QuarantineLedger
from governance_integrity import RevisionConflict

path = Path(sys.argv[1]) / "data" / "quarantine.json"
first = QuarantineLedger(path)
stale = QuarantineLedger(path)
first.quarantine("first-provider", approved_by="conflict")
try:
    stale.save()
except RevisionConflict:
    pass
else:
    raise SystemExit("stale ledger save did not raise RevisionConflict")
stale.quarantine("second-provider", approved_by="conflict")
final = QuarantineLedger(path)
print(json.dumps({
    "providers": [record["provider"] for record in final.entries()],
    "revision": final.integrity_report()["revision"],
}))
"""


class GovernanceConcurrencyTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        init = _run(self.root, "init")
        self.assertEqual(init.returncode, 0, init.stderr or init.stdout)

    def _start_workers(self, code: str, count: int) -> None:
        ready_dir = self.root / "ready"
        ready_dir.mkdir()
        start = self.root / "start"
        processes: list[tuple[subprocess.Popen, Path]] = []
        for index in range(count):
            ready = ready_dir / str(index)
            process = subprocess.Popen(
                [sys.executable, "-c", code, str(self.root), str(index), str(ready), str(start)],
                cwd=ROOT,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                env=_env(self.root),
            )
            processes.append((process, ready))

        deadline = time.monotonic() + 20
        while any(not ready.exists() for _, ready in processes):
            if time.monotonic() >= deadline:
                for process, _ in processes:
                    process.kill()
                details = [process.communicate()[1][-1000:] for process, _ in processes]
                self.fail(f"workers did not become ready: {details}")
            time.sleep(0.01)

        start.write_text("go", encoding="utf-8")
        for process, _ in processes:
            try:
                _, stderr = process.communicate(timeout=60)
            except subprocess.TimeoutExpired:
                process.kill()
                _, stderr = process.communicate()
                self.fail(f"worker timed out: {stderr}")
            self.assertEqual(process.returncode, 0, stderr)

    def test_parallel_registry_writers_do_not_lose_updates(self):
        registry_path = self.root / "data" / "capabilities.json"
        reader = PersistentRWXRegistry(registry_path)

        self._start_workers(REGISTRY_WORKER, WORKERS)

        final = PersistentRWXRegistry(registry_path)
        resources = {policy.resource for policy in final.policies()}
        expected = {f"filesystem:/parallel-{index}" for index in range(WORKERS)}
        self.assertEqual(resources, expected)
        self.assertEqual(final.integrity_report()["revision"], WORKERS + 1)
        # A reader loaded before the writers must not keep serving its stale view.
        for index in range(WORKERS):
            self.assertTrue(
                reader.get_policy(f"filesystem:/parallel-{index}").read
            )

    def test_parallel_ledger_writers_preserve_every_append(self):
        ledger_path = self.root / "data" / "quarantine.json"
        from isaac_guardrails import QuarantineLedger

        reader = QuarantineLedger(ledger_path)
        self._start_workers(LEDGER_WORKER, WORKERS)

        payload = json.loads(ledger_path.read_text(encoding="utf-8"))
        self.assertEqual(payload["revision"], WORKERS + 1)
        self.assertEqual(payload["integrity"]["revision"], WORKERS + 1)
        self.assertEqual(len(payload["records"]), WORKERS)
        self.assertEqual([record["sequence"] for record in payload["records"]], list(range(WORKERS)))
        self.assertEqual(
            {record["provider"] for record in payload["records"]},
            {f"parallel-{index}" for index in range(WORKERS)},
        )
        self.assertTrue(reader.status(f"parallel-{WORKERS - 1}")["quarantined"])
        audit_lines = [
            json.loads(line)
            for line in (self.root / "data" / "audit.jsonl").read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        self.assertEqual(len(audit_lines), WORKERS)

    def test_parallel_audit_writes_have_unique_monotone_revisions(self):
        self._start_workers(AUDIT_WORKER, WORKERS)
        lines = [
            json.loads(line)
            for line in (self.root / "data" / "audit.jsonl").read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        self.assertEqual(len(lines), WORKERS * 8)
        revisions = [entry["audit_revision"] for entry in lines]
        self.assertEqual(len(set(revisions)), len(revisions))
        self.assertEqual(revisions, sorted(revisions))
        for entry in lines:
            self.assertEqual(entry["typ"], "action")
            self.assertTrue(entry["task_id"].startswith("parallel-"))

    def test_stale_registry_save_raises_revision_conflict(self):
        proc = _run_code(self.root, REGISTRY_CONFLICT)
        self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
        payload = json.loads(proc.stdout)
        self.assertEqual(set(payload["resources"]), {"filesystem:/first", "filesystem:/second"})
        self.assertEqual(payload["revision"], 3)

    def test_stale_ledger_save_raises_revision_conflict(self):
        proc = _run_code(self.root, LEDGER_CONFLICT)
        self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["providers"], ["first-provider", "second-provider"])
        self.assertEqual(payload["revision"], 3)


if __name__ == "__main__":
    unittest.main()
