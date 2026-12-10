"""Behavioural tests for tamper-evident governance state.

The CLI runs as a real subprocess against temporary state. Tests mutate the
persisted ledger/registry, assert that verification fails, that mutations fail
closed, and that restoring the original bytes recovers the state.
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


def _json_file(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


class GovernanceIntegrityTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def _ok(self, *args: str) -> dict:
        proc = _run(self.root, *args)
        self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
        return json.loads(proc.stdout)

    def _error(self, expected_exit: int, *args: str) -> dict:
        proc = _run(self.root, *args)
        self.assertEqual(proc.returncode, expected_exit, proc.stderr or proc.stdout)
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["schema"], "isaac.cli.error.v1")
        self.assertEqual(payload["schema_version"], 1)
        self.assertEqual(payload["exit_code"], expected_exit)
        return payload

    def _active_quarantine(self) -> Path:
        self._ok("init")
        self._ok(
            "capabilities", "--allow", "--resource", "provider:groq",
            "--write", "--approve",
        )
        payload = self._ok("quarantine", "groq", "--approve")
        self.assertEqual(payload["state"], "quarantined")
        return self.root / "data" / "quarantine.json"

    def test_quarantine_chain_detects_tampering_and_fails_closed(self):
        ledger_path = self._active_quarantine()
        original = ledger_path.read_text(encoding="utf-8")
        ledger = json.loads(original)

        self.assertEqual(ledger["schema"], "isaac.quarantine_ledger.v2")
        self.assertEqual(ledger["integrity"]["algorithm"], "sha256")
        self.assertEqual(ledger["integrity"]["record_count"], 1)
        record = ledger["records"][0]
        self.assertEqual(record["sequence"], 0)
        self.assertEqual(record["prev_hash"], "GENESIS")
        self.assertEqual(len(record["record_hash"]), 64)
        self.assertEqual(ledger["integrity"]["chain_head"], record["record_hash"])

        verified = self._ok("quarantine", "groq", "--verify")
        self.assertTrue(verified["ok"])
        self.assertTrue(verified["integrity"]["valid"])
        self.assertTrue(verified["integrity"]["verified"])
        self.assertEqual(verified["integrity"]["status"], "verified")

        ledger["records"][0]["reason"] = "tampered"
        _write_json(ledger_path, ledger)

        proc = _run(self.root, "quarantine", "groq", "--verify")
        self.assertEqual(proc.returncode, 5, proc.stderr or proc.stdout)
        verified = json.loads(proc.stdout)
        self.assertEqual(verified["schema"], "isaac.cli.integrity.v1")
        self.assertEqual(verified["schema_version"], 1)
        self.assertFalse(verified["ok"])
        self.assertFalse(verified["integrity"]["valid"])
        self.assertEqual(verified["integrity"]["reason"], "record_hash_mismatch")
        self.assertEqual(verified["integrity"]["at_sequence"], 0)

        self._error(5, "quarantine", "groq", "--release", "--approve")
        still_tampered = _json_file(ledger_path)
        self.assertEqual(still_tampered["records"][0]["reason"], "tampered")

        ledger_path.write_text(original, encoding="utf-8")
        released = self._ok("quarantine", "groq", "--release", "--approve")
        self.assertEqual(released["state"], "released")

        sealed = _json_file(ledger_path)
        self.assertEqual([item["state"] for item in sealed["records"]], ["quarantined", "released"])
        self.assertEqual(sealed["records"][1]["sequence"], 1)
        self.assertEqual(
            sealed["records"][1]["prev_hash"],
            sealed["records"][0]["record_hash"],
        )
        verified = self._ok("quarantine", "groq", "--verify")
        self.assertTrue(verified["ok"])
        self.assertTrue(verified["integrity"]["valid"])
        self.assertEqual(verified["integrity"]["records"], 2)

    def test_registry_checksum_detects_tampering_and_denies_checks(self):
        self._ok("init")
        self._ok(
            "capabilities", "--allow", "--resource", "filesystem:/workspace",
            "--read", "--approve",
        )
        registry_path = self.root / "data" / "capabilities.json"
        original = registry_path.read_text(encoding="utf-8")
        registry = json.loads(original)

        self.assertEqual(registry["schema"], "isaac.rwx_registry.v2")
        self.assertEqual(registry["integrity"]["algorithm"], "sha256")
        self.assertEqual(registry["integrity"]["policy_count"], 1)
        self.assertEqual(len(registry["integrity"]["policies_hash"]), 64)

        verified = self._ok("capabilities", "--verify")
        self.assertTrue(verified["ok"])
        self.assertTrue(verified["integrity"]["valid"])
        self.assertTrue(verified["integrity"]["verified"])

        registry["policies"][0]["read"] = False
        _write_json(registry_path, registry)

        proc = _run(self.root, "capabilities", "--verify")
        self.assertEqual(proc.returncode, 5, proc.stderr or proc.stdout)
        verified = json.loads(proc.stdout)
        self.assertEqual(verified["schema"], "isaac.cli.integrity.v1")
        self.assertEqual(verified["schema_version"], 1)
        self.assertFalse(verified["ok"])
        self.assertFalse(verified["integrity"]["valid"])
        self.assertEqual(verified["integrity"]["reason"], "policies_hash_mismatch")

        self._error(
            5, "capabilities", "--check", "--resource", "filesystem:/workspace",
            "--capability", "read",
        )
        self.assertEqual(self._ok("capabilities")["policies"], [])

        registry_path.write_text(original, encoding="utf-8")
        allowed = self._ok(
            "capabilities", "--check", "--resource", "filesystem:/workspace",
            "--capability", "read",
        )
        self.assertTrue(allowed["decision"]["allowed"])
        verified = self._ok("capabilities", "--verify")
        self.assertTrue(verified["ok"])
        self.assertTrue(verified["integrity"]["valid"])

    def test_legacy_ledger_is_verified_as_unsealed_then_migrates(self):
        ledger_path = self._active_quarantine()
        legacy = _json_file(ledger_path)
        legacy["schema"] = "isaac.quarantine_ledger.v1"
        legacy.pop("integrity", None)
        for record in legacy["records"]:
            record.pop("sequence", None)
            record.pop("prev_hash", None)
            record.pop("record_hash", None)
        _write_json(ledger_path, legacy)

        verified = self._ok("quarantine", "groq", "--verify")
        self.assertTrue(verified["ok"])
        self.assertTrue(verified["integrity"]["valid"])
        self.assertFalse(verified["integrity"]["verified"])
        self.assertEqual(verified["integrity"]["status"], "legacy-unverified")

        self._ok("quarantine", "groq", "--release", "--approve")
        migrated = _json_file(ledger_path)
        self.assertEqual(migrated["schema"], "isaac.quarantine_ledger.v2")
        self.assertEqual([item["sequence"] for item in migrated["records"]], [0, 1])
        for item in migrated["records"]:
            self.assertEqual(len(item["record_hash"]), 64)
        verified = self._ok("quarantine", "groq", "--verify")
        self.assertTrue(verified["ok"])
        self.assertTrue(verified["integrity"]["verified"])

    def test_legacy_registry_is_unsealed_then_migrates(self):
        self._ok("init")
        self._ok(
            "capabilities", "--allow", "--resource", "filesystem:/workspace",
            "--read", "--approve",
        )
        registry_path = self.root / "data" / "capabilities.json"
        legacy = _json_file(registry_path)
        legacy["schema"] = "isaac.rwx_registry.v1"
        legacy.pop("integrity", None)
        _write_json(registry_path, legacy)

        verified = self._ok("capabilities", "--verify")
        self.assertTrue(verified["ok"])
        self.assertFalse(verified["integrity"]["verified"])
        self.assertEqual(verified["integrity"]["status"], "legacy-unverified")

        self._ok(
            "capabilities", "--allow", "--resource", "filesystem:/tmp",
            "--read", "--approve",
        )
        migrated = _json_file(registry_path)
        self.assertEqual(migrated["schema"], "isaac.rwx_registry.v2")
        self.assertIn("integrity", migrated)
        verified = self._ok("capabilities", "--verify")
        self.assertTrue(verified["ok"])
        self.assertTrue(verified["integrity"]["verified"])


if __name__ == "__main__":
    unittest.main()
