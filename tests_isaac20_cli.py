"""End-to-end tests for the Isaac 2.0 Track G CLI.

Each test launches the CLI as a real subprocess against a temporary state
directory. Registry, audit and quarantine state are real files; no CLI logic is
mocked. The entry-point test executes both ``python -m isaac_cli`` and the
declared ``isaac`` console-script target.
"""
from __future__ import annotations

import tests_isolation  # noqa: F401 — ISAAC_DATA_DIR zeigt auf ein prozess-eigenes Temp-Verzeichnis

import json
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from importlib.metadata import EntryPoint
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def _run(state_root: Path, *args: str) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["ISAAC_STATE_DIR"] = str(state_root)
    env["ISAAC_DISABLE_VECTOR_MEMORY"] = "1"
    return subprocess.run(
        [sys.executable, "-m", "isaac_cli", "--state-dir", str(state_root), *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=120,
        env=env,
    )


def _seed_task(state_root: Path) -> dict:
    code = """
import json
from audit import AuditLog

first = AuditLog.capability({
    "allowed": True,
    "resource": "filesystem:/workspace",
    "capability": "write",
    "principal": "isaac",
    "reason": "seed",
    "policy_source": "seed",
    "policy_version": 1,
    "task_id": "task-1",
})
second = AuditLog.action(
    "Executor", "tool_failed", "task=task-1", erfolg=False,
    task_id="task-1", data={"caused_by_event_id": first["event_id"]},
)
print(json.dumps({"first": first["event_id"], "second": second["event_id"]}))
"""
    env = dict(os.environ)
    env["ISAAC_STATE_DIR"] = str(state_root)
    env["ISAAC_DISABLE_VECTOR_MEMORY"] = "1"
    proc = subprocess.run(
        [sys.executable, "-c", code],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
        env=env,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr or proc.stdout)
    return json.loads(proc.stdout)


class IsaacCliTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def cli(self, *args: str, expect: int = 0) -> dict:
        proc = _run(self.root, *args)
        self.assertEqual(proc.returncode, expect, proc.stderr or proc.stdout)
        return json.loads(proc.stdout)

    def test_init_creates_persistent_state(self):
        payload = self.cli("init")
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["policy_count"], 0)
        self.assertTrue((self.root / "data" / "capabilities.json").exists())
        self.assertTrue((self.root / "data" / "quarantine.json").exists())

    def test_capabilities_persist_and_audit_decisions(self):
        self.cli("init")
        created = self.cli(
            "capabilities", "--allow", "--resource", "filesystem:/workspace",
            "--read", "--write", "--approve",
        )
        self.assertTrue(created["policy"]["write"])
        self.assertFalse(created["policy"]["execute"])

        listed = self.cli("capabilities")
        self.assertEqual(len(listed["policies"]), 1)
        self.assertEqual(listed["policies"][0]["resource"], "filesystem:/workspace")

        allowed = self.cli(
            "capabilities", "--check", "--resource", "filesystem:/workspace",
            "--capability", "write", "--task-id", "task-cli",
        )
        self.assertTrue(allowed["decision"]["allowed"])
        self.assertTrue(allowed["decision"]["audit_event_id"])
        denied = self.cli(
            "capabilities", "--check", "--resource", "filesystem:/workspace",
            "--capability", "execute", "--task-id", "task-cli",
        )
        self.assertFalse(denied["decision"]["allowed"])

        decisions = self.cli("capabilities", "--task-id", "task-cli")
        self.assertEqual(len(decisions["decisions"]), 2)

    def test_policy_change_requires_approval(self):
        proc = _run(
            self.root, "capabilities", "--allow", "--resource", "filesystem:/x", "--read"
        )
        self.assertEqual(proc.returncode, 3)
        payload = json.loads(proc.stdout)
        self.assertFalse(payload["ok"])
        self.assertFalse((self.root / "data" / "capabilities.json").exists())

    def _seed_task(self) -> dict:
        return _seed_task(self.root)

    def test_trace_and_root_cause_are_task_bound(self):
        ids = self._seed_task()

        trace = self.cli("trace", "task-1")
        self.assertTrue(trace["found"])
        self.assertEqual(trace["event_count"], 2)
        event_ids = [event["event_id"] for event in trace["trace"]["events"]]
        self.assertIn(ids["first"], event_ids)
        self.assertIn(ids["second"], event_ids)

        report = self.cli("root-cause", "task-1")
        self.assertEqual(report["target_event_id"], ids["second"])
        self.assertGreaterEqual(report["report"]["candidate_count"], 1)
        top = report["report"]["candidates"][0]
        self.assertEqual(top["event_id"], ids["first"])
        self.assertEqual(top["confidence"], "explicit")

        proc = _run(self.root, "root-cause", "task-does-not-exist")
        self.assertEqual(proc.returncode, 2)
        self.assertFalse(json.loads(proc.stdout)["ok"])

    def test_quarantine_is_guarded_and_reversible(self):
        self.cli("init")

        proc = _run(self.root, "quarantine", "groq")
        self.assertEqual(proc.returncode, 3)

        proc = _run(self.root, "quarantine", "groq", "--approve")
        self.assertEqual(proc.returncode, 4)
        ledger = json.loads((self.root / "data" / "quarantine.json").read_text(encoding="utf-8"))
        self.assertEqual(ledger["records"], [])

        self.cli(
            "capabilities", "--allow", "--resource", "provider:groq",
            "--write", "--approve",
        )
        active = self.cli("quarantine", "groq", "--approve", "--reason", "test")
        self.assertEqual(active["state"], "quarantined")
        self.assertTrue(active["status"]["quarantined"])

        released = self.cli(
            "quarantine", "groq", "--release", "--approve", "--reason", "recovered"
        )
        self.assertEqual(released["state"], "released")
        self.assertFalse(released["status"]["quarantined"])

        ledger = json.loads((self.root / "data" / "quarantine.json").read_text(encoding="utf-8"))
        self.assertEqual([record["state"] for record in ledger["records"]], ["quarantined", "released"])
        for record in ledger["records"]:
            self.assertTrue(record["audit_event_id"])

        audit = self.cli("audit", "--limit", "100")
        quarantine_actions = [
            record for record in audit["records"]
            if str(record.get("aktion") or "").startswith("provider_quarantine")
        ]
        self.assertGreaterEqual(len(quarantine_actions), 2)

    def test_executor_loads_persisted_policy(self):
        self.cli(
            "capabilities", "--allow", "--resource", "tool:cli-guarded",
            "--execute", "--approve",
        )
        code = """
import json
from executor import Executor

executor = Executor()
policy = executor.rwx_registry.get_policy("tool:cli-guarded")
print(json.dumps(policy.as_dict()))
"""
        env = dict(os.environ)
        env["ISAAC_STATE_DIR"] = str(self.root)
        env["ISAAC_DISABLE_VECTOR_MEMORY"] = "1"
        proc = subprocess.run(
            [sys.executable, "-c", code],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=120,
            env=env,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        policy = json.loads(proc.stdout)
        self.assertEqual(policy["resource"], "tool:cli-guarded")
        self.assertTrue(policy["execute"])
        self.assertEqual(policy["source"], "cli")

    def test_malformed_registry_fails_closed(self):
        data = self.root / "data"
        data.mkdir(parents=True)
        (data / "capabilities.json").write_text("{not valid json", encoding="utf-8")
        code = """
import json
from executor import Executor

policy = Executor().rwx_registry.get_policy("tool:anything")
print(json.dumps(policy.as_dict()))
"""
        env = dict(os.environ)
        env["ISAAC_STATE_DIR"] = str(self.root)
        env["ISAAC_DISABLE_VECTOR_MEMORY"] = "1"
        proc = subprocess.run(
            [sys.executable, "-c", code],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=120,
            env=env,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        policy = json.loads(proc.stdout)
        self.assertFalse(policy["read"])
        self.assertFalse(policy["write"])
        self.assertFalse(policy["execute"])
        self.assertEqual(policy["source"], "implicit-deny")

    def test_run_returns_envelope_without_execution(self):
        payload = self.cli("run", "--task", "demo", "--task-id", "t1")
        self.assertTrue(payload["ok"])
        self.assertFalse(payload["executed"])
        self.assertEqual(payload["task_id"], "t1")

    def test_benchmark_and_report_are_offline(self):
        benchmark = self.cli("benchmark", "--suite", "e1")
        self.assertTrue(benchmark["ok"])
        self.assertTrue(benchmark["reports"]["e1"]["passed"])

        report = self.cli("report", "--out", str(self.root / "report.json"))
        self.assertTrue(report["verified"])
        self.assertTrue((self.root / "report.json").exists())


def _json_shape(value):
    """Return a type/shape skeleton so payloads from two state dirs compare equal."""
    if isinstance(value, dict):
        return {key: _json_shape(item) for key, item in value.items()}
    if isinstance(value, list):
        return ["list", _json_shape(value[0]) if value else None]
    return type(value).__name__


_BASE_CONTRACT_KEYS = {"schema": str, "schema_version": int}

_CONTRACT_CASES = [
    {
        "name": "init",
        "setup": (),
        "args": ("init",),
        "exit": 0,
        "schema": "isaac.cli.init.v1",
        "keys": {
            **_BASE_CONTRACT_KEYS,
            "ok": bool,
            "state_dir": str,
            "data_dir": str,
            "registry": str,
            "quarantine": str,
            "policy_count": int,
        },
    },
    {
        "name": "run",
        "setup": (),
        "args": ("run", "--task", "demo", "--task-id", "contract-1"),
        "exit": 0,
        "schema": "isaac.cli.run.v1",
        "keys": {
            **_BASE_CONTRACT_KEYS,
            "ok": bool,
            "task_id": str,
            "executed": bool,
            "output": dict,
            "note": str,
        },
    },
    {
        "name": "audit",
        "setup": (),
        "args": ("audit",),
        "exit": 0,
        "schema": "isaac.cli.audit.v1",
        "keys": {
            **_BASE_CONTRACT_KEYS,
            "ok": bool,
            "state_dir": str,
            "task_id": str,
            "count": int,
            "records": list,
        },
    },
    {
        "name": "trace_empty",
        "setup": (),
        "args": ("trace", "contract-missing"),
        "exit": 0,
        "schema": "isaac.cli.trace.v1",
        "keys": {
            **_BASE_CONTRACT_KEYS,
            "ok": bool,
            "task_id": str,
            "found": bool,
            "event_count": int,
            "trace": dict,
        },
    },
    {
        "name": "root_cause_success",
        "setup": (("seed-task",),),
        "args": ("root-cause", "task-1"),
        "exit": 0,
        "schema": "isaac.cli.root_cause.v1",
        "keys": {
            **_BASE_CONTRACT_KEYS,
            "ok": bool,
            "task_id": str,
            "target_event_id": str,
            "report": dict,
        },
    },
    {
        "name": "root_cause_missing",
        "setup": (),
        "args": ("root-cause", "contract-missing"),
        "exit": 2,
        "schema": "isaac.cli.error.v1",
        "keys": {
            **_BASE_CONTRACT_KEYS,
            "ok": bool,
            "error": str,
            "exit_code": int,
        },
    },
    {
        "name": "capabilities_list",
        "setup": (("init",),),
        "args": ("capabilities",),
        "exit": 0,
        "schema": "isaac.cli.capabilities.v1",
        "keys": {
            **_BASE_CONTRACT_KEYS,
            "ok": bool,
            "registry": str,
            "policies": list,
            "decisions": list,
        },
    },
    {
        "name": "capabilities_check",
        "setup": (("init",),),
        "args": (
            "capabilities", "--check", "--resource", "filesystem:/workspace",
            "--capability", "read",
        ),
        "exit": 0,
        "schema": "isaac.cli.capability_check.v1",
        "keys": {
            **_BASE_CONTRACT_KEYS,
            "ok": bool,
            "registry": str,
            "decision": dict,
        },
    },
    {
        "name": "capabilities_allow",
        "setup": (("init",),),
        "args": (
            "capabilities", "--allow", "--resource", "filesystem:/workspace",
            "--read", "--approve",
        ),
        "exit": 0,
        "schema": "isaac.cli.capabilities.v1",
        "keys": {
            **_BASE_CONTRACT_KEYS,
            "ok": bool,
            "registry": str,
            "policy": dict,
            "audit_event_id": str,
        },
    },
    {
        "name": "capabilities_verify",
        "setup": (("init",),),
        "args": ("capabilities", "--verify"),
        "exit": 0,
        "schema": "isaac.cli.integrity.v1",
        "keys": {
            **_BASE_CONTRACT_KEYS,
            "ok": bool,
            "artifact": str,
            "path": str,
            "provider": str,
            "integrity": dict,
        },
    },
    {
        "name": "quarantine_refused",
        "setup": (),
        "args": ("quarantine", "groq"),
        "exit": 3,
        "schema": "isaac.cli.error.v1",
        "keys": {
            **_BASE_CONTRACT_KEYS,
            "ok": bool,
            "error": str,
            "exit_code": int,
        },
    },
    {
        "name": "quarantine_policy_denied",
        "setup": (),
        "args": ("quarantine", "groq", "--approve"),
        "exit": 4,
        "schema": "isaac.cli.error.v1",
        "keys": {
            **_BASE_CONTRACT_KEYS,
            "ok": bool,
            "error": str,
            "exit_code": int,
        },
    },
    {
        "name": "quarantine_active",
        "setup": (
            ("init",),
            (
                "capabilities", "--allow", "--resource", "provider:groq",
                "--write", "--approve",
            ),
        ),
        "args": ("quarantine", "groq", "--approve"),
        "exit": 0,
        "schema": "isaac.cli.quarantine.v1",
        "keys": {
            **_BASE_CONTRACT_KEYS,
            "ok": bool,
            "provider": str,
            "state": str,
            "record": dict,
            "status": dict,
            "policy_audit_event_id": str,
        },
    },
    {
        "name": "quarantine_verify",
        "setup": (("init",),),
        "args": ("quarantine", "groq", "--verify"),
        "exit": 0,
        "schema": "isaac.cli.integrity.v1",
        "keys": {
            **_BASE_CONTRACT_KEYS,
            "ok": bool,
            "artifact": str,
            "path": str,
            "provider": str,
            "integrity": dict,
        },
    },
    {
        "name": "benchmark",
        "setup": (),
        "args": ("benchmark", "--suite", "e1"),
        "exit": 0,
        "schema": "isaac.cli.benchmark.v1",
        "keys": {
            **_BASE_CONTRACT_KEYS,
            "ok": bool,
            "suite": str,
            "reports": dict,
        },
    },
    {
        "name": "report",
        "setup": (),
        "args": ("report",),
        "exit": 0,
        "schema": "isaac.cli.report.v1",
        "keys": {
            **_BASE_CONTRACT_KEYS,
            "ok": bool,
            "verified": bool,
            "state_dir": str,
            "capability_records": int,
            "package": dict,
        },
    },
    {
        "name": "report_out",
        "setup": (),
        "args": ("report",),
        "out": "file",
        "exit": 0,
        "schema": "isaac.cli.report.v1",
        "keys": {
            **_BASE_CONTRACT_KEYS,
            "ok": bool,
            "verified": bool,
            "state_dir": str,
            "capability_records": int,
            "package": dict,
            "out": str,
        },
    },
    {
        "name": "error_state",
        "setup": (),
        "args": ("report",),
        "out": "dir",
        "exit": 5,
        "schema": "isaac.cli.error.v1",
        "keys": {
            **_BASE_CONTRACT_KEYS,
            "ok": bool,
            "error": str,
            "exit_code": int,
        },
    },
]


class CliJsonContractTests(unittest.TestCase):
    """Pin the versioned top-level JSON contract of every command path."""

    def test_declared_contract(self):
        for case in _CONTRACT_CASES:
            with self.subTest(case=case["name"]):
                with tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    for step in case["setup"]:
                        if step == ("seed-task",):
                            _seed_task(root)
                            continue
                        proc = _run(root, *step)
                        self.assertEqual(
                            proc.returncode, 0,
                            f"setup {step}: {proc.stderr or proc.stdout}",
                        )

                    args = case["args"]
                    if case.get("out") == "file":
                        args = (*args, "--out", str(root / "report.json"))
                    elif case.get("out") == "dir":
                        args = (*args, "--out", str(root))
                    proc = _run(root, *args)
                    self.assertEqual(
                        proc.returncode, case["exit"],
                        f"{case['name']}: {proc.stderr or proc.stdout}",
                    )
                    payload = json.loads(proc.stdout)
                    self.assertEqual(
                        set(payload), set(case["keys"]),
                        f"{case['name']}: keys {sorted(payload)}",
                    )
                    for key, expected_type in case["keys"].items():
                        self.assertIs(
                            type(payload[key]), expected_type,
                            f"{case['name']}.{key}: "
                            f"{type(payload[key]).__name__} != {expected_type.__name__}",
                        )
                    self.assertEqual(payload["schema"], case["schema"])
                    self.assertEqual(payload["schema_version"], 1)


class ConsoleScriptEntryPointTests(unittest.TestCase):
    """Prove the pyproject ``isaac`` console script resolves and executes offline.

    A real ``pip install`` is not required: the test resolves the declared
    target from pyproject, loads it through ``importlib.metadata.EntryPoint``
    (the same loader pip's wrapper relies on) and writes a console-script shim
    named ``isaac`` with the same import/exit body. The shim is then executed
    through an isolated PATH with the checkout on PYTHONPATH, and its JSON +
    exit codes are compared with ``python -m isaac_cli``.
    """

    def _declared_target(self) -> str:
        config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        return config["project"]["scripts"]["isaac"]

    def _write_shim(self, root: Path, target: str) -> Path:
        module_name, func_name = target.split(":", 1)
        bin_dir = root / "bin"
        bin_dir.mkdir()
        shim = bin_dir / "isaac"
        shim.write_text(
            f"#!{sys.executable}\n"
            f"from {module_name} import {func_name}\n"
            f"raise SystemExit({func_name}())\n",
            encoding="utf-8",
        )
        shim.chmod(0o755)
        return shim

    def test_declared_console_script_executes_like_module_entry(self):
        target = self._declared_target()
        entry = EntryPoint(
            name="isaac", value=target, group="console_scripts"
        ).load()
        self.assertTrue(callable(entry))

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shim = self._write_shim(root, target)
            module_state = root / "module-state"
            script_state = root / "script-state"
            env = dict(os.environ)
            env["ISAAC_DISABLE_VECTOR_MEMORY"] = "1"
            env["PYTHONPATH"] = str(ROOT) + (
                os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else ""
            )
            env["PATH"] = str(shim.parent) + os.pathsep + env.get("PATH", "")
            self.assertEqual(
                Path(shutil.which("isaac", path=env["PATH"])).resolve(),
                shim.resolve(),
            )

            commands = [
                (("init",), 0),
                (("run", "--task", "demo", "--task-id", "entry-1"), 0),
                (("capabilities",), 0),
                (("quarantine", "groq"), 3),
                (("root-cause", "missing-task"), 2),
            ]
            for args, expected in commands:
                module_proc = subprocess.run(
                    [
                        sys.executable, "-m", "isaac_cli",
                        "--state-dir", str(module_state), *args,
                    ],
                    cwd=ROOT,
                    capture_output=True,
                    text=True,
                    timeout=120,
                    env=env,
                )
                script_proc = subprocess.run(
                    ["isaac", "--state-dir", str(script_state), *args],
                    cwd=root,
                    capture_output=True,
                    text=True,
                    timeout=120,
                    env=env,
                )
                self.assertEqual(
                    module_proc.returncode, expected,
                    f"module {args}: {module_proc.stderr or module_proc.stdout}",
                )
                self.assertEqual(
                    script_proc.returncode, expected,
                    f"script {args}: {script_proc.stderr or script_proc.stdout}",
                )
                module_payload = json.loads(module_proc.stdout)
                script_payload = json.loads(script_proc.stdout)
                self.assertEqual(_json_shape(module_payload), _json_shape(script_payload))
                self.assertEqual(module_payload["schema"], script_payload["schema"])
                self.assertEqual(
                    module_payload["schema_version"], script_payload["schema_version"]
                )


if __name__ == "__main__":
    unittest.main()
