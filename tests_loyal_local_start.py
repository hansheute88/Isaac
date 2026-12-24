"""Startskript-Fehlerpfade für Loyal 6GB (nicht-destruktiv).

Prüft scripts/start_loyal_local.sh, ohne Modell, llama.cpp, venv oder Kernel
zu verändern:

- Syntax (bash -n)
- fehlendes cmake            → klare deutsche FEHLER-Meldung, Exit 1
- fehlendes Modell           → klare deutsche FEHLER-Meldung + Download-Hinweis, Exit 1
- unvollständige GGUF-Datei  → klare deutsche FEHLER-Meldung, Exit 1
- falscher GGUF-SHA-256       → klare deutsche FEHLER-Meldung, Exit 1
- optionaler SHA-256-Toggle   → LOYAL_VERIFY_SHA256=0 überspringt den Hash;
  ungültige Werte oder kaputte Hash-Ausgaben brechen klar ab
- schmutziger llama.cpp-Checkout → Ablehnung ohne Änderungsverlust, Exit 1
- laufender Loyal-Server     → Exit 0 ohne Download/Build, auch ohne SHA-256-Werkzeug
"""
from __future__ import annotations

import tests_isolation  # noqa: F401 — ISAAC_DATA_DIR zeigt auf ein prozess-eigenes Temp-Verzeichnis (Zyklus 17)

import http.server
import json
import os
import pathlib
import shutil
import socket
import subprocess
import tempfile
import threading
import unittest

ROOT = pathlib.Path(__file__).resolve().parent
SCRIPT = ROOT / "scripts" / "start_loyal_local.sh"
TRUE_BIN = shutil.which("true") or "/bin/true"
LOYAL_SHA256 = "fd6c4ab8bad7bd626b70c14fe139818b2501c54ced96130672afc01aed8ec079"
LOYAL_PATCH_SHA256 = "ca5c760cb0879a83279f9d0675892b1b8b9e0f7b62a736bb960a87f8784c39b6"


def _fake_sha256_bin(tmp_path: pathlib.Path, digest: str) -> str:
    bin_dir = tmp_path / "fake-bin"
    bin_dir.mkdir()
    tool = bin_dir / "sha256sum"
    tool.write_text(
        "#!/bin/sh\n"
        "case \"$1\" in\n"
        f"  *.patch) echo '{LOYAL_PATCH_SHA256}  $1' ;;\n"
        f"  *) echo '{digest}  $1' ;;\n"
        "esac\n",
        encoding="utf-8",
    )
    tool.chmod(0o755)
    return f"{bin_dir}:{os.environ.get('PATH', '')}"


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _full_size_gguf(tmp_path: pathlib.Path) -> pathlib.Path:
    gguf = tmp_path / "loyal-6gb.gguf"
    with open(gguf, "wb") as handle:
        handle.truncate(6163839520)
    return gguf


class _ModelsHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802 — http.server-API
        body = json.dumps({"data": [{"id": "loyal"}]}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class LoyalLocalStartScript(unittest.TestCase):
    def _run(self, env_extra: dict[str, str]) -> subprocess.CompletedProcess:
        env = {
            key: value
            for key, value in os.environ.items()
            if not key.startswith("LOYAL_")
        }
        env.update(env_extra)
        return subprocess.run(
            ["bash", str(SCRIPT)],
            cwd=str(ROOT),
            env=env,
            capture_output=True,
            text=True,
            timeout=90,
        )

    def test_script_syntax(self):
        result = subprocess.run(
            ["bash", "-n", str(SCRIPT)], capture_output=True, text=True, timeout=30
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_missing_cmake_is_clear_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(
                {
                    "LOYAL_MODEL_DIR": tmp,
                    "LOYAL_LLAMA_DIR": str(pathlib.Path(tmp) / "llama.cpp"),
                    "LOYAL_LLAMA_SERVER": str(pathlib.Path(tmp) / "missing-llama-server"),
                    "LOYAL_PORT": str(_free_port()),
                    "LOYAL_GIT": TRUE_BIN,
                    "LOYAL_CMAKE": str(pathlib.Path(tmp) / "missing-cmake"),
                    "LOYAL_CXX": TRUE_BIN,
                }
            )
        out = result.stdout + result.stderr
        self.assertEqual(result.returncode, 1, out)
        self.assertIn("FEHLER", out)
        self.assertIn("cmake fehlt", out)
        self.assertNotIn("Traceback", out)

    def test_missing_model_without_download_is_clear_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(
                {
                    "LOYAL_MODEL_DIR": tmp,
                    "LOYAL_LLAMA_SERVER": TRUE_BIN,
                    "LOYAL_PORT": str(_free_port()),
                    "LOYAL_DOWNLOAD": "0",
                }
            )
        out = result.stdout + result.stderr
        self.assertEqual(result.returncode, 1, out)
        self.assertIn("FEHLER", out)
        self.assertIn("Modell fehlt", out)
        self.assertIn("curl -L --fail", out)
        self.assertNotIn("Traceback", out)

    def test_incomplete_model_is_clear_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            gguf = pathlib.Path(tmp) / "loyal-6gb.gguf"
            gguf.write_bytes(b"0" * 10)
            result = self._run(
                {
                    "LOYAL_MODEL_DIR": tmp,
                    "LOYAL_GGUF": str(gguf),
                    "LOYAL_LLAMA_SERVER": TRUE_BIN,
                    "LOYAL_PORT": str(_free_port()),
                    "LOYAL_DOWNLOAD": "0",
                    "LOYAL_VERIFY_SHA256": "0",
                }
            )
        out = result.stdout + result.stderr
        self.assertEqual(result.returncode, 1, out)
        self.assertIn("FEHLER", out)
        self.assertIn("unvollständig", out)
        self.assertIn("6163839520", out)

    def test_wrong_model_sha256_is_clear_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = pathlib.Path(tmp)
            gguf = _full_size_gguf(tmp_path)
            result = self._run(
                {
                    "LOYAL_MODEL_DIR": tmp,
                    "LOYAL_GGUF": str(gguf),
                    "LOYAL_LLAMA_SERVER": TRUE_BIN,
                    "LOYAL_PORT": str(_free_port()),
                    "LOYAL_DOWNLOAD": "0",
                    "PATH": _fake_sha256_bin(tmp_path, "0" * 64),
                }
            )
        out = result.stdout + result.stderr
        self.assertEqual(result.returncode, 1, out)
        self.assertIn("FEHLER", out)
        self.assertIn("SHA-256", out)
        self.assertIn(LOYAL_SHA256, out)
        self.assertNotIn("Traceback", out)

    def test_optional_sha256_check_can_be_skipped_explicitly(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = pathlib.Path(tmp)
            gguf = _full_size_gguf(tmp_path)
            marker = tmp_path / "sha-called"
            fake_bin = tmp_path / "fake-sha-bin"
            fake_bin.mkdir()
            tool = fake_bin / "sha256sum"
            tool.write_text(
                f"#!/bin/sh\ntouch '{marker}'\nexit 9\n", encoding="utf-8"
            )
            tool.chmod(0o755)
            result = self._run(
                {
                    "LOYAL_MODEL_DIR": tmp,
                    "LOYAL_GGUF": str(gguf),
                    "LOYAL_LLAMA_DIR": str(tmp_path / "llama.cpp"),
                    "LOYAL_LLAMA_SERVER": str(tmp_path / "missing-llama-server"),
                    "LOYAL_PORT": str(_free_port()),
                    "LOYAL_DOWNLOAD": "0",
                    "LOYAL_GIT": TRUE_BIN,
                    "LOYAL_CMAKE": TRUE_BIN,
                    "LOYAL_CXX": TRUE_BIN,
                    "LOYAL_VERIFY_SHA256": "0",
                    "PATH": f"{fake_bin}:{os.environ.get('PATH', '')}",
                }
            )
        out = result.stdout + result.stderr
        self.assertEqual(result.returncode, 1, out)
        self.assertIn("SHA-256-Prüfung übersprungen", out)
        self.assertIn("Runtime-Dateien fehlen", out)
        self.assertNotIn("SHA-256-Prüfung fehlgeschlagen", out)
        self.assertNotIn("Traceback", out)
        self.assertFalse(marker.exists(), "Hash-Werkzeug darf bei Toggle 0 nicht laufen")

    def test_invalid_sha256_toggle_is_clear_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(
                {
                    "LOYAL_MODEL_DIR": tmp,
                    "LOYAL_PORT": str(_free_port()),
                    "LOYAL_DOWNLOAD": "0",
                    "LOYAL_VERIFY_SHA256": "yes",
                }
            )
        out = result.stdout + result.stderr
        self.assertEqual(result.returncode, 1, out)
        self.assertIn("FEHLER", out)
        self.assertIn("LOYAL_VERIFY_SHA256 muss 0 oder 1 sein", out)
        self.assertNotIn("Traceback", out)

    def test_corrupt_sha256_output_is_clear_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = pathlib.Path(tmp)
            gguf = _full_size_gguf(tmp_path)
            result = self._run(
                {
                    "LOYAL_MODEL_DIR": tmp,
                    "LOYAL_GGUF": str(gguf),
                    "LOYAL_LLAMA_SERVER": TRUE_BIN,
                    "LOYAL_PORT": str(_free_port()),
                    "LOYAL_DOWNLOAD": "0",
                    "PATH": _fake_sha256_bin(tmp_path, "kein-gueltiger-hash"),
                }
            )
        out = result.stdout + result.stderr
        self.assertEqual(result.returncode, 1, out)
        self.assertIn("FEHLER", out)
        self.assertIn("lieferte ungültigen Wert", out)
        self.assertNotIn("Traceback", out)

    def test_dirty_llama_checkout_is_rejected_without_changes(self):
        git_bin = shutil.which("git")
        if not git_bin:
            self.skipTest("git fehlt")
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = pathlib.Path(tmp)
            gguf = _full_size_gguf(tmp_path)
            runtime = tmp_path / "runtime"
            runtime.mkdir()
            (runtime / "llama-cpp-base-commit.txt").write_text(
                "1f1e6cb26a478c772d8d1c1d456f62ecd1a3be6c\n", encoding="utf-8"
            )
            (runtime / "llama-cpp-explicit-post.patch").write_text("", encoding="utf-8")
            llama_dir = tmp_path / "llama.cpp"
            llama_dir.mkdir()
            subprocess.run([git_bin, "-C", str(llama_dir), "init", "-q"], check=True)
            local_file = llama_dir / "local-edit.txt"
            local_file.write_text("original\n", encoding="utf-8")
            subprocess.run(
                [git_bin, "-C", str(llama_dir), "add", "local-edit.txt"], check=True
            )
            subprocess.run(
                [
                    git_bin,
                    "-C",
                    str(llama_dir),
                    "-c",
                    "user.name=Loyal Test",
                    "-c",
                    "user.email=loyal@example.invalid",
                    "commit",
                    "-q",
                    "-m",
                    "init",
                ],
                check=True,
            )
            local_file.write_text("bleibt erhalten\n", encoding="utf-8")
            result = self._run(
                {
                    "LOYAL_MODEL_DIR": tmp,
                    "LOYAL_GGUF": str(gguf),
                    "LOYAL_LLAMA_DIR": str(llama_dir),
                    "LOYAL_LLAMA_SERVER": str(llama_dir / "build" / "bin" / "llama-server"),
                    "LOYAL_PORT": str(_free_port()),
                    "LOYAL_DOWNLOAD": "0",
                    "LOYAL_GIT": git_bin,
                    "LOYAL_CMAKE": TRUE_BIN,
                    "LOYAL_CXX": TRUE_BIN,
                    "PATH": _fake_sha256_bin(tmp_path, LOYAL_SHA256),
                }
            )
            out = result.stdout + result.stderr
            self.assertEqual(result.returncode, 1, out)
            self.assertIn("FEHLER", out)
            self.assertIn("lokale Änderungen", out)
            self.assertNotIn("Traceback", out)
            self.assertEqual(local_file.read_text(encoding="utf-8"), "bleibt erhalten\n")
            self.assertFalse((llama_dir / ".loyal-patched").exists())

    def test_clean_checkout_never_uses_force(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = pathlib.Path(tmp)
            gguf = _full_size_gguf(tmp_path)
            runtime = tmp_path / "runtime"
            runtime.mkdir()
            (runtime / "llama-cpp-base-commit.txt").write_text(
                "1f1e6cb26a478c772d8d1c1d456f62ecd1a3be6c\n", encoding="utf-8"
            )
            (runtime / "llama-cpp-explicit-post.patch").write_text("", encoding="utf-8")
            llama_dir = tmp_path / "llama.cpp"
            (llama_dir / ".git").mkdir(parents=True)
            git_log = tmp_path / "git.log"
            fake_git = tmp_path / "fake-git"
            fake_git.write_text(
                "#!/bin/sh\n"
                f"printf '%s\\n' \"$*\" >> \"{git_log}\"\n"
                "exit 0\n",
                encoding="utf-8",
            )
            fake_git.chmod(0o755)
            result = self._run(
                {
                    "LOYAL_MODEL_DIR": tmp,
                    "LOYAL_GGUF": str(gguf),
                    "LOYAL_LLAMA_DIR": str(llama_dir),
                    "LOYAL_LLAMA_SERVER": str(llama_dir / "build" / "bin" / "llama-server"),
                    "LOYAL_PORT": str(_free_port()),
                    "LOYAL_DOWNLOAD": "0",
                    "LOYAL_GIT": str(fake_git),
                    "LOYAL_CMAKE": TRUE_BIN,
                    "LOYAL_CXX": TRUE_BIN,
                    "PATH": _fake_sha256_bin(tmp_path, LOYAL_SHA256),
                }
            )
            out = result.stdout + result.stderr
            self.assertEqual(result.returncode, 1, out)
            self.assertIn("llama-server nach Build nicht gefunden", out)
            git_calls = git_log.read_text(encoding="utf-8").splitlines()
            checkout_calls = [line for line in git_calls if "checkout" in line]
            self.assertTrue(checkout_calls, git_calls)
            for call in checkout_calls:
                self.assertNotIn("--force", call)
            self.assertTrue(any("FETCH_HEAD" in call for call in checkout_calls), git_calls)

    def test_managed_stock_binary_rebuilds_on_gpu_mode_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = pathlib.Path(tmp)
            gguf = _full_size_gguf(tmp_path)
            runtime = tmp_path / "runtime"
            runtime.mkdir()
            (runtime / "llama-cpp-base-commit.txt").write_text(
                "1f1e6cb26a478c772d8d1c1d456f62ecd1a3be6c\n", encoding="utf-8"
            )
            (runtime / "llama-cpp-explicit-post.patch").write_text(
                "patch\n", encoding="utf-8"
            )
            llama_dir = tmp_path / "llama.cpp"
            (llama_dir / ".git").mkdir(parents=True)
            server_path = llama_dir / "build" / "bin" / "llama-server"
            server_path.parent.mkdir(parents=True)
            server_path.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            server_path.chmod(0o755)
            (llama_dir / ".loyal-patched").touch()
            (llama_dir / ".loyal-build-mode").write_text("0\n", encoding="utf-8")
            git_log = tmp_path / "git.log"
            cmake_log = tmp_path / "cmake.log"
            fake_git = tmp_path / "fake-git"
            fake_git.write_text(
                "#!/bin/sh\n"
                f"printf '%s\\n' \"$*\" >> \"{git_log}\"\n"
                "exit 0\n",
                encoding="utf-8",
            )
            fake_git.chmod(0o755)
            fake_cmake = tmp_path / "fake-cmake"
            fake_cmake.write_text(
                "#!/bin/sh\n"
                f"printf '%s\\n' \"$*\" >> \"{cmake_log}\"\n"
                "exit 0\n",
                encoding="utf-8",
            )
            fake_cmake.chmod(0o755)
            result = self._run(
                {
                    "LOYAL_MODEL_DIR": tmp,
                    "LOYAL_GGUF": str(gguf),
                    "LOYAL_LLAMA_DIR": str(llama_dir),
                    "LOYAL_GPU": "1",
                    "LOYAL_WAIT": "2",
                    "LOYAL_PORT": str(_free_port()),
                    "LOYAL_DOWNLOAD": "0",
                    "LOYAL_GIT": str(fake_git),
                    "LOYAL_CMAKE": str(fake_cmake),
                    "LOYAL_CXX": TRUE_BIN,
                    "PATH": _fake_sha256_bin(tmp_path, LOYAL_SHA256),
                }
            )
            cmake_calls = cmake_log.read_text(encoding="utf-8").splitlines()
            mode = (llama_dir / ".loyal-build-mode").read_text(encoding="utf-8").strip()
        out = result.stdout + result.stderr
        self.assertEqual(result.returncode, 1, out)
        self.assertTrue(
            any("-DGGML_CUDA=ON" in call for call in cmake_calls), cmake_calls
        )
        self.assertTrue(
            any(f"-DCMAKE_CXX_COMPILER={TRUE_BIN}" in call for call in cmake_calls),
            cmake_calls,
        )
        self.assertEqual(mode, "1")

    def test_running_loyal_server_exits_zero(self):
        port = _free_port()
        server = http.server.HTTPServer(("127.0.0.1", port), _ModelsHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                result = self._run(
                    {
                        "LOYAL_MODEL_DIR": tmp,
                        "LOYAL_PORT": str(port),
                        "LOYAL_DOWNLOAD": "0",
                    }
                )
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)
        out = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, out)
        self.assertIn("läuft bereits", out)

    def test_running_loyal_server_exits_zero_without_sha256_tool(self):
        port = _free_port()
        server = http.server.HTTPServer(("127.0.0.1", port), _ModelsHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                tmp_path = pathlib.Path(tmp)
                bin_dir = tmp_path / "no-sha-bin"
                bin_dir.mkdir()
                for name in ("bash", "curl", "grep", "dirname"):
                    source = shutil.which(name)
                    if not source:
                        self.skipTest(f"{name} fehlt")
                    (bin_dir / name).symlink_to(source)
                for tool in ("sha256sum", "shasum", "openssl"):
                    self.assertIsNone(shutil.which(tool, path=str(bin_dir)))
                result = self._run(
                    {
                        "LOYAL_MODEL_DIR": tmp,
                        "LOYAL_PORT": str(port),
                        "LOYAL_DOWNLOAD": "0",
                        "PATH": str(bin_dir),
                    }
                )
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)
        out = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, out)
        self.assertIn("läuft bereits", out)
        self.assertNotIn("SHA-256-Werkzeug fehlt", out)


if __name__ == "__main__":
    unittest.main()
