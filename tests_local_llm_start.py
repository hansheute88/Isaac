"""Startskript-Fehlerpfade für das lokale Modell (nicht-destruktiv).

Prüft scripts/start_local_llm.sh, ohne das reale venv, die installierten
Pakete, das GGUF oder den laufenden Kernel zu verändern:

- fehlendes Wheel/Paket  → klare deutsche FEHLER-Meldung, Exit 1
- fehlendes Modell       → klare deutsche FEHLER-Meldung, Exit 1

Kein Traceback, kein stiller Weiterlauf. Der Wheel-Pfad wird über
LOCAL_LLM_PYTHON mit einem Interpreter ohne llama_cpp ausgelöst.
"""
from __future__ import annotations
import tests_isolation  # noqa: F401 — ISAAC_DATA_DIR zeigt auf ein prozess-eigenes Temp-Verzeichnis (Zyklus 17)


import os
import pathlib
import shutil
import subprocess
import unittest

ROOT = pathlib.Path(__file__).resolve().parent
SCRIPT = ROOT / "scripts" / "start_local_llm.sh"


class LocalLLMStartScriptErrors(unittest.TestCase):
    def _run(self, env_extra: dict[str, str]) -> subprocess.CompletedProcess:
        env = dict(os.environ)
        env.pop("PYTHON", None)
        env.update(env_extra)
        return subprocess.run(
            ["bash", str(SCRIPT)],
            cwd=str(ROOT),
            env=env,
            capture_output=True,
            text=True,
            timeout=90,
        )

    def test_wheel_missing_is_clear_error(self):
        python = shutil.which("python3") or "/usr/bin/python3"
        if not pathlib.Path(python).exists():
            self.skipTest("kein System-Python für den Prüfpfad gefunden")
        probe = subprocess.run(
            [python, "-c", "import llama_cpp"], capture_output=True, timeout=30
        )
        if probe.returncode == 0:
            self.skipTest("Prüf-Python hat llama_cpp — Wheel-Pfad nicht auslösbar")
        result = self._run({"LOCAL_LLM_PYTHON": python})
        out = result.stdout + result.stderr
        self.assertEqual(result.returncode, 1, out)
        self.assertIn("FEHLER", out)
        self.assertIn("llama_cpp_python", out)
        self.assertIn("pip install", out)
        self.assertNotIn("Traceback", out)

    def test_model_missing_is_clear_error(self):
        result = self._run(
            {"LOCAL_LLM_MODEL_FILE": "/nonexistent/isaac-model.gguf"}
        )
        out = result.stdout + result.stderr
        self.assertEqual(result.returncode, 1, out)
        self.assertIn("FEHLER", out)
        self.assertIn("Modell fehlt", out)
        self.assertNotIn("Traceback", out)


if __name__ == "__main__":
    unittest.main()
