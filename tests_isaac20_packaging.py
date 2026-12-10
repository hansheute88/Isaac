"""Installable-package contract for the Isaac CLI.

Builds a wheel offline from a temporary source copy, installs it into a
temporary prefix, and runs the generated ``isaac`` console script from outside
the checkout with only the installed site-packages on ``PYTHONPATH``.
"""
from __future__ import annotations

import tests_isolation  # noqa: F401 — ISAAC_DATA_DIR zeigt auf ein prozess-eigenes Temp-Verzeichnis

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent


class InstallableCliTests(unittest.TestCase):
    def test_built_wheel_installs_and_runs_outside_checkout(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            source = base / "source"
            wheel_dir = base / "wheel"
            prefix = base / "prefix"
            outside = base / "outside"
            state = base / "state"
            source.mkdir()
            wheel_dir.mkdir()
            prefix.mkdir()
            outside.mkdir()

            shutil.copy2(ROOT / "pyproject.toml", source / "pyproject.toml")
            for module in ROOT.glob("*.py"):
                shutil.copy2(module, source / module.name)
            shutil.copytree(
                ROOT / "benchmarks",
                source / "benchmarks",
                ignore=shutil.ignore_patterns("__pycache__"),
            )

            build = subprocess.run(
                [
                    sys.executable, "-m", "pip", "wheel",
                    "--no-deps", "--no-build-isolation",
                    "--wheel-dir", str(wheel_dir), str(source),
                ],
                capture_output=True,
                text=True,
                timeout=300,
            )
            self.assertEqual(build.returncode, 0, build.stderr or build.stdout)
            wheels = list(wheel_dir.glob("*.whl"))
            self.assertEqual(len(wheels), 1, wheels)
            wheel = wheels[0]

            with zipfile.ZipFile(wheel) as archive:
                names = set(archive.namelist())
            for required in (
                "isaac_cli.py",
                "config.py",
                "audit.py",
                "isaac_capabilities.py",
                "isaac_guardrails.py",
                "governance_integrity.py",
                "isaac_sdk.py",
                "isaac_causal.py",
                "isaac_causal_query.py",
                "benchmarks/isaac20_governance.py",
            ):
                self.assertIn(required, names)

            install = subprocess.run(
                [
                    sys.executable, "-m", "pip", "install",
                    "--no-deps", "--no-build-isolation",
                    "--prefix", str(prefix), str(wheel),
                ],
                capture_output=True,
                text=True,
                timeout=300,
            )
            self.assertEqual(install.returncode, 0, install.stderr or install.stdout)
            script = prefix / "bin" / "isaac"
            self.assertTrue(script.exists(), sorted(prefix.rglob("*")))
            site_packages = next(prefix.glob("lib/python*/site-packages"))

            env = dict(os.environ)
            env.pop("ISAAC_STATE_DIR", None)
            env["PYTHONPATH"] = str(site_packages)
            env["ISAAC_DISABLE_VECTOR_MEMORY"] = "1"
            env["PATH"] = str(prefix / "bin") + os.pathsep + env.get("PATH", "")

            init = subprocess.run(
                [str(script), "--state-dir", str(state), "init"],
                cwd=outside,
                capture_output=True,
                text=True,
                timeout=120,
                env=env,
            )
            self.assertEqual(init.returncode, 0, init.stderr or init.stdout)
            payload = json.loads(init.stdout)
            self.assertEqual(payload["schema"], "isaac.cli.init.v1")
            self.assertEqual(payload["schema_version"], 1)
            self.assertTrue((state / "data" / "capabilities.json").exists())

            verify = subprocess.run(
                [str(script), "--state-dir", str(state), "capabilities", "--verify"],
                cwd=outside,
                capture_output=True,
                text=True,
                timeout=120,
                env=env,
            )
            self.assertEqual(verify.returncode, 0, verify.stderr or verify.stdout)
            verified = json.loads(verify.stdout)
            self.assertTrue(verified["ok"])
            self.assertTrue(verified["integrity"]["valid"])

            envelope = subprocess.run(
                [str(script), "--state-dir", str(state), "run", "--task", "demo"],
                cwd=outside,
                capture_output=True,
                text=True,
                timeout=120,
                env=env,
            )
            self.assertEqual(envelope.returncode, 0, envelope.stderr or envelope.stdout)
            envelope_payload = json.loads(envelope.stdout)
            self.assertEqual(envelope_payload["schema"], "isaac.cli.run.v1")
            self.assertFalse(envelope_payload["executed"])

            execute = subprocess.run(
                [
                    str(script), "--state-dir", str(state), "run", "--execute",
                    "--task", "datei: read missing-marker.txt",
                ],
                cwd=outside,
                capture_output=True,
                text=True,
                timeout=120,
                env=env,
            )
            self.assertEqual(execute.returncode, 2, execute.stderr or execute.stdout)
            self.assertNotIn("Traceback", execute.stderr)
            rejected = json.loads(execute.stdout)
            self.assertEqual(rejected["schema"], "isaac.cli.error.v1")
            self.assertEqual(rejected["schema_version"], 1)
            self.assertFalse(rejected["ok"])
            self.assertEqual(rejected["exit_code"], 2)
            self.assertIn("full Isaac runtime", rejected["error"])
            self.assertIn("executor", rejected["error"])


if __name__ == "__main__":
    unittest.main()
