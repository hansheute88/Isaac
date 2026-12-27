from __future__ import annotations
import tests_isolation  # noqa: F401 — ISAAC_DATA_DIR zeigt auf ein prozess-eigenes Temp-Verzeichnis (Zyklus 17)

import json
import os

os.environ["ISAAC_PRIVILEGE_MODE"] = "user"

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import config as config_module


class TestRuntimeThemePreference(unittest.TestCase):
    """Zyklus 5: serverseitige Theme-Präferenz — additiv, validiert, persistiert."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "runtime_settings.json"
        self.old_runtime_path = config_module.RUNTIME_SETTINGS_PATH
        config_module.RUNTIME_SETTINGS_PATH = self.path

    def tearDown(self):
        config_module.RUNTIME_SETTINGS_PATH = self.old_runtime_path
        self.tmp.cleanup()

    def _config_without_init(self):
        cfg = config_module.IsaacConfig.__new__(config_module.IsaacConfig)
        cfg.filesystem_full_access = False
        cfg.filesystem_access_tier = "workspace"
        cfg.browser_automation = False
        cfg.browser_external_sites = False
        cfg.auto_provision_providers = False
        cfg.auto_provision_all_providers = False
        cfg.computer_use_enabled = False
        cfg.computer_use_live = False
        cfg.free_only_providers = False
        cfg.multi_tool_mode = False
        cfg.style_mode = "professional"
        return cfg

    def test_ui_theme_roundtrip_is_persisted(self):
        cfg = self._config_without_init()
        self.assertEqual(cfg.runtime_settings()["ui_theme"], "studio-dark")
        result = cfg.update_runtime_settings({"ui_theme": "studio-light"})
        self.assertIn("ui_theme", result["changed"])
        self.assertEqual(result["settings"]["ui_theme"], "studio-light")
        saved = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(saved["settings"]["ui_theme"], "studio-light")

    def test_unknown_theme_is_rejected(self):
        cfg = self._config_without_init()
        cfg.update_runtime_settings({"ui_theme": "neon-pink"})
        self.assertEqual(cfg.runtime_settings()["ui_theme"], "studio-dark")

    def test_theme_update_keeps_existing_settings_working(self):
        cfg = self._config_without_init()
        cfg.update_runtime_settings({"ui_theme": "tactile-amber", "browser_automation": True})
        settings = cfg.runtime_settings()
        self.assertEqual(settings["ui_theme"], "tactile-amber")
        self.assertTrue(settings["browser_automation"])


class TestProviderConfiguration(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.tmp.name)
        self.old_provider_path = config_module.PROVIDER_SETTINGS_PATH
        self.old_runtime_path = config_module.RUNTIME_SETTINGS_PATH
        config_module.PROVIDER_SETTINGS_PATH = self.tmp_path / "provider_settings.json"
        config_module.RUNTIME_SETTINGS_PATH = self.tmp_path / "runtime_settings.json"

    def tearDown(self):
        config_module.PROVIDER_SETTINGS_PATH = self.old_provider_path
        config_module.RUNTIME_SETTINGS_PATH = self.old_runtime_path
        self.tmp.cleanup()

    def test_default_provider_is_ollama_qwen25_15b(self):
        with patch.dict("os.environ", {}, clear=True):
            defaults = config_module._provider_defaults_from_env()
        self.assertIn("ollama", defaults)
        self.assertEqual(defaults["ollama"].model, "qwen2.5:1.5b")
        self.assertEqual(defaults["ollama"].provider_type, "ollama")

    def test_gemini_defaults_ai_studio_model_and_key_fallback(self):
        env = {
            "GEMINI_API_KEY": "test-gemini-key",
            "GOOGLE_API_KEY": "",
        }
        with patch.dict("os.environ", env, clear=False):
            os.environ.pop("GEMINI_MODEL", None)
            defaults = config_module._provider_defaults_from_env()
        gemini = defaults["gemini"]
        self.assertEqual(gemini.provider_type, "gemini")
        self.assertEqual(gemini.model, "gemini-flash-lite-latest")
        self.assertEqual(gemini.api_key, "test-gemini-key")
        self.assertIn("generativelanguage.googleapis.com", gemini.base_url)

    def test_local_openai_compat_provider_default_no_api_key(self):
        with patch.dict("os.environ", {}, clear=True):
            defaults = config_module._provider_defaults_from_env()
        self.assertIn("local", defaults)
        local = defaults["local"]
        self.assertEqual(local.provider_type, "openai_compat")
        self.assertIn("127.0.0.1", local.base_url)
        self.assertIn("/v1/chat/completions", local.base_url)
        self.assertEqual(local.api_key, "")
        self.assertTrue(local.available)
        self.assertTrue(config_module.allows_missing_api_key(local))

        cloud = config_module.ProviderConfig(
            provider_id="openai",
            display_name="OpenAI",
            provider_type="openai_compat",
            api_key="",
            base_url="https://api.openai.com/v1/chat/completions",
            model="gpt-4o-mini",
            rpm=60,
            tpm=60_000,
            enabled=True,
        )
        self.assertFalse(cloud.available)
        self.assertFalse(config_module.allows_missing_api_key(cloud))

    def test_local_llm_env_overrides(self):
        env = {
            "LOCAL_LLM_BASE_URL": "http://localhost:8080/v1/chat/completions",
            "LOCAL_LLM_MODEL": "my-gguf",
            "LOCAL_LLM_API_KEY": "sk-local",
            "LOCAL_LLM_ENABLED": "1",
        }
        with patch.dict("os.environ", env, clear=False):
            defaults = config_module._provider_defaults_from_env()
        local = defaults["local"]
        self.assertEqual(local.base_url, "http://localhost:8080/v1/chat/completions")
        self.assertEqual(local.model, "my-gguf")
        self.assertEqual(local.api_key, "sk-local")
        self.assertTrue(local.available)

    def test_local_llm_vllm_and_sglang_shaped_urls(self):
        """Documented vLLM (~8000) / SGLang (~30000) recipes: full completions path, no key."""
        cases = (
            (
                "http://127.0.0.1:8000/v1/chat/completions",
                "my-vllm-model",
            ),
            (
                "http://127.0.0.1:30000/v1/chat/completions",
                "my-sglang-model",
            ),
        )
        for base_url, model in cases:
            with self.subTest(base_url=base_url):
                env = {
                    "LOCAL_LLM_BASE_URL": base_url,
                    "LOCAL_LLM_MODEL": model,
                    "LOCAL_LLM_API_KEY": "",
                    "LOCAL_LLM_ENABLED": "1",
                }
                with patch.dict("os.environ", env, clear=False):
                    defaults = config_module._provider_defaults_from_env()
                local = defaults["local"]
                self.assertEqual(local.provider_type, "openai_compat")
                self.assertEqual(local.base_url, base_url)
                self.assertTrue(local.base_url.endswith("/v1/chat/completions"))
                self.assertEqual(local.model, model)
                self.assertEqual(local.api_key, "")
                self.assertTrue(local.available)
                self.assertTrue(config_module.allows_missing_api_key(local))
                self.assertTrue(config_module.is_loopback_provider(local))

    def test_upsert_default_keeps_single_default(self):
        cfg = config_module.IsaacConfig()
        provider = cfg.upsert_provider(
            {
                "provider_id": "custom-openai",
                "display_name": "Custom OpenAI",
                "provider_type": "openai_compat",
                "base_url": "https://example.invalid/v1/chat/completions",
                "model": "gpt-test",
                "enabled": True,
                "is_default": True,
                "timeout": 30,
                "rpm": 10,
                "tpm": 20000,
            }
        )
        self.assertEqual(provider["provider_id"], "custom-openai")
        defaults = [p.provider_id for p in cfg.providers.values() if p.is_default]
        self.assertEqual(defaults, ["custom-openai"])
        self.assertEqual(cfg.relay.primary_provider, "custom-openai")

    def test_active_provider_env_sets_primary_provider(self):
        with patch.dict("os.environ", {"ACTIVE_PROVIDER": "groq", "GROQ_API_KEY": "test-groq"}, clear=False):
            cfg = config_module.IsaacConfig()
        self.assertEqual(cfg.relay.primary_provider, "groq")
        self.assertTrue(cfg.providers["groq"].is_default)

    def test_gemini_is_free_provider(self):
        cfg = config_module.IsaacConfig()
        # free_providers filters by available; ensure set membership via free_only allowlist path
        cfg.free_only_providers = True
        cfg.providers["gemini"].api_key = "g-test"
        self.assertIn("gemini", cfg.free_providers)
        self.assertTrue(cfg.is_provider_allowed("gemini"))

    def test_provider_settings_file_created_on_upsert(self):
        cfg = config_module.IsaacConfig()
        cfg.upsert_provider(
            {
                "provider_id": "persist-test",
                "display_name": "Persist Test",
                "provider_type": "ollama",
                "base_url": "http://127.0.0.1:11434/api/chat",
                "model": "qwen2.5:1.5b",
                "enabled": True,
                "is_default": False,
            }
        )
        self.assertTrue(config_module.PROVIDER_SETTINGS_PATH.exists())
        payload = json.loads(config_module.PROVIDER_SETTINGS_PATH.read_text(encoding="utf-8"))
        self.assertIn("providers", payload)
        self.assertTrue(any(p.get("provider_id") == "persist-test" for p in payload["providers"]))

    def test_provider_persistence_roundtrip(self):
        cfg = config_module.IsaacConfig()
        cfg.upsert_provider(
            {
                "provider_id": "backup-ollama",
                "display_name": "Backup Ollama",
                "provider_type": "ollama",
                "base_url": "http://127.0.0.1:11434/api/chat",
                "model": "qwen2.5:1.5b",
                "enabled": True,
                "is_default": False,
                "timeout": 120,
                "rpm": 500,
                "tpm": 300000,
            }
        )

        reloaded = config_module.IsaacConfig()
        self.assertIn("backup-ollama", reloaded.providers)
        self.assertEqual(reloaded.providers["backup-ollama"].provider_type, "ollama")
        self.assertEqual(reloaded.providers["backup-ollama"].model, "qwen2.5:1.5b")


class TestRelayFailureUserMessage(unittest.TestCase):
    """Ohne Provider-Key ehrlich antworten statt roher '[RELAY]'-Meldung im Chat."""

    def _status(self, *, key: bool, last_error: str = "", cooldown: int = 0):
        return [
            {
                "name": "groq",
                "available": key,
                "allowed": True,
                "has_api_key": key,
                "last_error": last_error,
                "cooldown": cooldown,
            },
            {
                "name": "gemini",
                "available": False,
                "allowed": True,
                "has_api_key": False,
                "last_error": "",
                "cooldown": 0,
            },
        ]

    def test_missing_key_answer_is_actionable_and_not_raw(self):
        from relay import relay_failure_user_message

        msg = relay_failure_user_message(
            "[RELAY] Alle Provider fehlgeschlagen.", self._status(key=False)
        )
        self.assertNotIn("[RELAY", msg)
        self.assertIn("Keine Modellantwort möglich", msg)
        self.assertIn("GROQ_API_KEY", msg)
        self.assertIn("06 Provider", msg)
        self.assertIn("/healthz", msg)
        self.assertIn("groq", msg)
        self.assertLess(len(msg), 2000)

    def test_failing_providers_surface_last_error(self):
        from relay import relay_failure_user_message

        msg = relay_failure_user_message(
            "[RELAY-FEHLER:groq] Rate Limit",
            self._status(key=True, last_error="429 Rate Limit", cooldown=42),
        )
        self.assertNotIn("[RELAY", msg)
        self.assertIn("ausgefallen", msg)
        self.assertIn("429 Rate Limit", msg)
        self.assertIn("Cooldown 42s", msg)

    def test_normal_answers_pass_through_unchanged(self):
        from relay import relay_failure_user_message

        text = "Hallo. Ich bin da."
        self.assertEqual(relay_failure_user_message(text, self._status(key=False)), text)

    def test_relay_failure_is_still_counted_as_failure(self):
        """Kein falsches Grün: die menschliche Fassung bleibt für Smoke/Eval ein Fehlschlag."""
        from evals.kernel_benchmark import _pipeline_error_marker
        from relay import relay_failure_user_message

        import remote_smoke

        msg = relay_failure_user_message(
            "[RELAY] Alle Provider fehlgeschlagen.", self._status(key=False)
        )
        self.assertTrue(_pipeline_error_marker(msg))
        ok, reason = remote_smoke.classify_expectation("C", msg)
        self.assertFalse(ok)
        self.assertEqual(reason, "all providers failed")

    def test_kernel_owner_answer_is_humanized(self):
        from types import SimpleNamespace

        from isaac_core import IsaacKernel

        kernel = IsaacKernel.__new__(IsaacKernel)
        kernel.relay = SimpleNamespace(provider_status=lambda: self._status(key=False))
        msg = kernel._owner_facing_answer("[RELAY] Alle Provider fehlgeschlagen.")
        self.assertNotIn("[RELAY", msg)
        self.assertIn("Keine Modellantwort möglich", msg)


class TestEmptyProviderAnswer(unittest.TestCase):
    """Live-Crash: leerer Provider-Content lief als None bis in den Executor."""

    def test_empty_content_becomes_provider_error(self):
        from relay import ProviderErr, _provider_text

        for content in (None, "", "   ", 0):
            with self.assertRaises(ProviderErr):
                _provider_text("openrouter", content)
        self.assertEqual(_provider_text("groq", " Antwort "), " Antwort ")

    def test_dispatch_normalizes_empty_provider_answer(self):
        import asyncio

        import relay as relay_module

        cfg = config_module.ProviderConfig(
            provider_id="testcloud",
            display_name="Testcloud",
            provider_type="openai_compat",
            api_key="test",
            base_url="https://example.invalid/v1/chat/completions",
            model="free-model",
            rpm=1,
            tpm=1,
        )
        bridge = relay_module.AsyncRelay()

        async def empty(_cfg, _prompt, _system, model_override=None):
            return None, 0

        async def answer(_cfg, _prompt, _system, model_override=None):
            return "Hallo", 0

        bridge._openai_compat = empty
        with self.assertRaises(relay_module.ProviderErr):
            asyncio.run(bridge._dispatch(cfg, "hi", "system"))

        bridge._openai_compat = answer
        text, usage = asyncio.run(bridge._dispatch(cfg, "hi", "system"))
        self.assertEqual(text, "Hallo")
        self.assertGreaterEqual(usage, 1)


class TestLocalSamplingOptions(unittest.TestCase):
    """LOCAL_LLM_* für starke lokale Modelle (z. B. Loyal 6GB) — Defaults bleiben."""

    _KEYS = (
        "LOCAL_LLM_TEMPERATURE",
        "LOCAL_LLM_PRESENCE_PENALTY",
        "LOCAL_LLM_DISABLE_THINKING",
        "LOCAL_LLM_STOP",
    )

    def _apply(self, env: dict[str, str]) -> dict:
        from relay import _apply_local_sampling_options

        payload = {"model": "loyal", "temperature": 0.3}
        with patch.dict("os.environ", env, clear=False):
            for key in self._KEYS:
                if key not in env:
                    os.environ.pop(key, None)
            return _apply_local_sampling_options(payload)

    def test_defaults_unchanged(self):
        payload = self._apply({})
        self.assertEqual(payload["temperature"], 0.3)
        self.assertNotIn("presence_penalty", payload)
        self.assertNotIn("chat_template_kwargs", payload)
        self.assertEqual(payload["stop"], ["\n\n", "\nUser:", "\n\nUser:", "<|im_end|>"])

    def test_loyal_recommended_values(self):
        payload = self._apply(
            {
                "LOCAL_LLM_TEMPERATURE": "1.0",
                "LOCAL_LLM_PRESENCE_PENALTY": "1.5",
                "LOCAL_LLM_DISABLE_THINKING": "1",
            }
        )
        self.assertEqual(payload["temperature"], 1.0)
        self.assertEqual(payload["presence_penalty"], 1.5)
        self.assertEqual(payload["chat_template_kwargs"], {"enable_thinking": False})

    def test_invalid_values_fall_back(self):
        payload = self._apply(
            {"LOCAL_LLM_TEMPERATURE": "heiß", "LOCAL_LLM_PRESENCE_PENALTY": "x"}
        )
        self.assertEqual(payload["temperature"], 0.3)
        self.assertNotIn("presence_penalty", payload)

    def test_non_finite_values_fall_back(self):
        payload = self._apply(
            {"LOCAL_LLM_TEMPERATURE": "nan", "LOCAL_LLM_PRESENCE_PENALTY": "inf"}
        )
        self.assertEqual(payload["temperature"], 0.3)
        self.assertNotIn("presence_penalty", payload)

    def test_finite_values_are_clamped(self):
        payload = self._apply(
            {"LOCAL_LLM_TEMPERATURE": "9", "LOCAL_LLM_PRESENCE_PENALTY": "-9"}
        )
        self.assertEqual(payload["temperature"], 2.0)
        self.assertEqual(payload["presence_penalty"], -2.0)

    def test_stop_none_disables_default_stop(self):
        payload = self._apply({"LOCAL_LLM_STOP": "none"})
        self.assertNotIn("stop", payload)

    def test_openai_compat_sends_sampling_options_in_request(self):
        """Der echte Relay-Request muss die lokalen Optionen im JSON tragen."""
        import asyncio
        import http.server
        import threading

        received: list[dict] = []

        class _Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                received.append(json.loads(self.rfile.read(length).decode("utf-8")))
                body = json.dumps(
                    {
                        "choices": [{"message": {"role": "assistant", "content": "Hallo"}}],
                        "usage": {"total_tokens": 7},
                    }
                ).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 2.0)
        self.addCleanup(server.shutdown)
        port = server.server_address[1]

        import relay as relay_module

        cfg = config_module.ProviderConfig(
            provider_id="local",
            display_name="Lokal",
            provider_type="openai_compat",
            api_key="",
            base_url=f"http://127.0.0.1:{port}/v1/chat/completions",
            model="loyal",
            rpm=60,
            tpm=60_000,
            timeout=5,
        )
        bridge = relay_module.AsyncRelay()
        env = {
            "LOCAL_LLM_TEMPERATURE": "1.0",
            "LOCAL_LLM_PRESENCE_PENALTY": "1.5",
            "LOCAL_LLM_DISABLE_THINKING": "1",
        }

        async def call():
            try:
                return await bridge._openai_compat(cfg, "Hallo", "System")
            finally:
                await bridge.close()

        with patch.dict("os.environ", env, clear=False):
            for key in self._KEYS:
                if key not in env:
                    os.environ.pop(key, None)
            content, _ = asyncio.run(call())

        self.assertEqual(content, "Hallo")
        self.assertEqual(len(received), 1)
        sent = received[0]
        self.assertEqual(sent["temperature"], 1.0)
        self.assertEqual(sent["presence_penalty"], 1.5)
        self.assertEqual(sent["chat_template_kwargs"], {"enable_thinking": False})
        self.assertEqual(sent["stop"], ["\n\n", "\nUser:", "\n\nUser:", "<|im_end|>"])


if __name__ == "__main__":
    unittest.main()
