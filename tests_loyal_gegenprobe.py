"""Tests für die Loyal-6GB-Gegenprobe gegen einen lokalen Mock-Endpoint.

Prüft Aufruf der sechs Fragen, Erfassung von Antwort/Latenz/finish_reason,
Sampling-Env und die Abbruchkriterien (HTTP-Fehler, leere Antwort, Timeouts,
unvollständiger finish_reason).
"""
from __future__ import annotations

import tests_isolation  # noqa: F401 — ISAAC_DATA_DIR zeigt auf ein prozess-eigenes Temp-Verzeichnis

import http.server
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import time
import unittest

ROOT = pathlib.Path(__file__).resolve().parent
SCRIPT = ROOT / "scripts" / "loyal_gegenprobe.py"


def _start_mock(responder):
    requests: list[dict] = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802 — http.server-API
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length)
            payload = json.loads(raw.decode("utf-8"))
            requests.append(
                {
                    "path": self.path,
                    "headers": {k.lower(): v for k, v in self.headers.items()},
                    "payload": payload,
                }
            )
            status, body, delay = responder(len(requests), payload)
            if delay:
                time.sleep(delay)
            if isinstance(body, (dict, list)):
                encoded = json.dumps(body, ensure_ascii=False).encode("utf-8")
            elif isinstance(body, bytes):
                encoded = body
            else:
                encoded = str(body).encode("utf-8")
            try:
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(encoded)))
                self.end_headers()
                self.wfile.write(encoded)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def log_message(self, *_args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread, requests


class LoyalGegenprobeTests(unittest.TestCase):
    def _run(self, port: int, *args: str, env_extra: dict[str, str] | None = None):
        env = dict(os.environ)
        for key in list(env):
            if key.startswith("LOCAL_LLM_"):
                env.pop(key)
        env.update(env_extra or {})
        cmd = [
            sys.executable,
            str(SCRIPT),
            "--base-url",
            f"http://127.0.0.1:{port}/v1/chat/completions",
            "--model",
            "loyal",
            "--timeout",
            "5",
            "--max-tokens",
            "512",
            *args,
        ]
        return subprocess.run(
            cmd,
            cwd=str(ROOT),
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )

    def _stop(self, server, thread):
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)

    def test_script_is_executable_and_has_help(self):
        mode = SCRIPT.stat().st_mode
        self.assertTrue(mode & 0o111, "Skript sollte ausführbar sein (chmod +x)")
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--help"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Gegenprobe", result.stdout)

    def test_six_questions_collect_answers_latency_finish_reason(self):
        def responder(index, _payload):
            return (
                200,
                {
                    "choices": [
                        {
                            "message": {"content": f"Antwort {index}"},
                            "finish_reason": "stop",
                        }
                    ]
                },
                0,
            )

        server, thread, requests = _start_mock(responder)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                out_path = pathlib.Path(tmp) / "report.json"
                result = self._run(
                    server.server_address[1], "--json", "--out", str(out_path)
                )
                saved = json.loads(out_path.read_text(encoding="utf-8"))
        finally:
            self._stop(server, thread)

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report, saved)
        self.assertTrue(report["ok"])
        self.assertFalse(report["aborted"])
        self.assertEqual(len(report["results"]), 6)
        self.assertEqual(
            [item["id"] for item in report["results"]],
            ["T1", "T2", "T3", "T4", "T5", "T6"],
        )
        for index, item in enumerate(report["results"], start=1):
            self.assertEqual(item["status"], "PASS")
            self.assertEqual(item["answer"], f"Antwort {index}")
            self.assertEqual(item["finish_reason"], "stop")
            self.assertGreaterEqual(item["latency_s"], 0.0)
        self.assertEqual(len(requests), 6)
        for request in requests:
            self.assertEqual(request["path"], "/v1/chat/completions")
            payload = request["payload"]
            self.assertEqual(payload["model"], "loyal")
            self.assertEqual(payload["max_tokens"], 512)
            self.assertRegex(payload["messages"][0]["content"], "Isaac")
            self.assertEqual(payload["temperature"], 1.0)
            self.assertEqual(payload["presence_penalty"], 1.5)
            self.assertEqual(
                payload["chat_template_kwargs"], {"enable_thinking": False}
            )
            self.assertIn("\n\n", payload["stop"])

    def test_sampling_env_and_api_key_are_sent(self):
        def responder(_index, _payload):
            return (
                200,
                {"choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}]},
                0,
            )

        server, thread, requests = _start_mock(responder)
        try:
            result = self._run(
                server.server_address[1],
                env_extra={
                    "LOCAL_LLM_TEMPERATURE": "0.3",
                    "LOCAL_LLM_PRESENCE_PENALTY": "0",
                    "LOCAL_LLM_DISABLE_THINKING": "0",
                    "LOCAL_LLM_STOP": "none",
                    "LOCAL_LLM_API_KEY": "test-key",
                },
            )
        finally:
            self._stop(server, thread)

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("[PASS] T1 Erklären", result.stdout)
        self.assertIn("GESAMT: PASS", result.stdout)
        payload = requests[0]["payload"]
        self.assertEqual(payload["temperature"], 0.3)
        self.assertEqual(payload["presence_penalty"], 0.0)
        self.assertNotIn("chat_template_kwargs", payload)
        self.assertNotIn("stop", payload)
        self.assertEqual(requests[0]["headers"].get("authorization"), "Bearer test-key")

    def test_non_finite_sampling_values_fall_back(self):
        def responder(_index, _payload):
            return (
                200,
                {"choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}]},
                0,
            )

        server, thread, requests = _start_mock(responder)
        try:
            result = self._run(
                server.server_address[1],
                env_extra={
                    "LOCAL_LLM_TEMPERATURE": "nan",
                    "LOCAL_LLM_PRESENCE_PENALTY": "inf",
                },
            )
        finally:
            self._stop(server, thread)

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        payload = requests[0]["payload"]
        self.assertEqual(payload["temperature"], 1.0)
        self.assertEqual(payload["presence_penalty"], 1.5)

    def test_finish_reason_length_marks_run_failed(self):
        def responder(index, _payload):
            reason = "length" if index == 3 else "stop"
            return (
                200,
                {
                    "choices": [
                        {
                            "message": {"content": f"Antwort {index}"},
                            "finish_reason": reason,
                        }
                    ]
                },
                0,
            )

        server, thread, requests = _start_mock(responder)
        try:
            result = self._run(server.server_address[1], "--json")
        finally:
            self._stop(server, thread)

        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        report = json.loads(result.stdout)
        self.assertFalse(report["ok"])
        self.assertFalse(report["aborted"])
        self.assertEqual(len(requests), 6)
        self.assertEqual(report["results"][2]["id"], "T3")
        self.assertEqual(report["results"][2]["status"], "FAIL")
        self.assertEqual(report["results"][2]["finish_reason"], "length")
        self.assertIn("finish_reason=length", report["results"][2]["reason"])
        self.assertEqual(report["summary"]["failed"], 1)

    def test_empty_answer_aborts_after_more_than_ten_percent(self):
        def responder(_index, _payload):
            return (
                200,
                {"choices": [{"message": {"content": "   "}, "finish_reason": "stop"}]},
                0,
            )

        server, thread, requests = _start_mock(responder)
        try:
            result = self._run(server.server_address[1], "--json")
        finally:
            self._stop(server, thread)

        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        report = json.loads(result.stdout)
        self.assertFalse(report["ok"])
        self.assertTrue(report["aborted"])
        self.assertIn("10 %", report["abort_reason"])
        self.assertEqual(len(requests), 1)
        self.assertEqual(len(report["results"]), 1)
        self.assertEqual(report["results"][0]["status"], "FAIL")
        self.assertIn("Leere Antwort", report["results"][0]["reason"])
        self.assertEqual(report["summary"]["invalid"], 1)

    def test_two_timeouts_abort_run(self):
        def responder(_index, _payload):
            return (
                200,
                {"choices": [{"message": {"content": "zu spät"}, "finish_reason": "stop"}]},
                0.8,
            )

        server, thread, requests = _start_mock(responder)
        try:
            result = self._run(server.server_address[1], "--json", "--timeout", "0.2")
        finally:
            self._stop(server, thread)

        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        report = json.loads(result.stdout)
        self.assertFalse(report["ok"])
        self.assertTrue(report["aborted"])
        self.assertIn("Timeouts/Abstürze", report["abort_reason"])
        self.assertEqual(len(requests), 2)
        self.assertEqual(len(report["results"]), 2)
        self.assertEqual(report["summary"]["timeouts"], 2)
        for item in report["results"]:
            self.assertEqual(item["status"], "FAIL")
            self.assertIsNone(item["finish_reason"])
            self.assertIn("Timeout", item["reason"])

    def test_http_error_is_hard_abort(self):
        def responder(_index, _payload):
            return 500, {"error": "kaputt"}, 0

        server, thread, requests = _start_mock(responder)
        try:
            result = self._run(server.server_address[1], "--json")
        finally:
            self._stop(server, thread)

        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        report = json.loads(result.stdout)
        self.assertFalse(report["ok"])
        self.assertTrue(report["aborted"])
        self.assertIn("HTTP 500", report["abort_reason"])
        self.assertEqual(len(requests), 1)
        self.assertEqual(report["results"][0]["failure_kind"], "http")


if __name__ == "__main__":
    unittest.main()
