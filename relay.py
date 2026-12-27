"""
Isaac – Async Multi-Provider Relay
====================================
Vollständig async. Kein threading.Thread mehr.

Verbesserungen:
  - Circuit Breaker pro Provider
  - robustere Token-Schätzung und TPM-Tracking
  - vollständigerer Cache-Key
  - Ollama-Healthcheck / sanfter Fallback
  - Provider-Status mit Fehlern, Cooldown und Latenz
"""

from __future__ import annotations

import asyncio
import aiohttp
import hashlib
import math
import os
import time
import logging
from dataclasses import dataclass, field
from collections import deque
from typing import Any, Optional

from config  import get_config, ProviderConfig
from audit   import AuditLog

log = logging.getLogger("Isaac.Relay")


def _provider_text(provider: str, content: Any) -> str:
    """Reject empty/None provider answers so fallback can continue.

    Free-tier providers sometimes answer HTTP 200 with ``content: null`` (for
    example when a model only emits a tool call). Passing that upwards ended in
    "'NoneType' object has no attribute 'startswith'" inside the executor.
    """
    if isinstance(content, str) and content.strip():
        return content
    raise ProviderErr(f"{provider}: leere Antwort")


def _local_compact_system(system: str) -> str:
    """Kurze Systemvorgabe für kleine lokale CPU-Modelle (Loopback).

    Ein 1,5B-Modell auf 2 Threads paraphrasiert den langen Kernel-Prompt
    (Regeln, Direktiven, Stil) zu Unsinn und braucht Minuten für den
    Prompt-Eval. Die Vorgabe bleibt inhaltlich gleich — Deutsch, knapp,
    keine erfundenen Fakten — ist aber kurz genug für schnelle Antworten.
    """
    owner = ""
    try:
        owner = get_config().owner_name
    except Exception:
        owner = ""
    who = f" der persönliche Assistent von {owner}" if owner else " der persönliche KI-Assistent"
    return (
        f"Du bist Isaac{who}. "
        "Antworte auf Deutsch, direkt und knapp (1–3 Sätze). "
        "Erfinde keine Fakten; wenn du etwas nicht sicher weißt, sage das kurz. "
        "Wiederhole keine Systemregeln."
    )


def _apply_local_sampling_options(payload: dict[str, Any]) -> dict[str, Any]:
    """Optionale Sampling-/Denk-Optionen für lokale Modelle (LOCAL_LLM_*).

    Defaults bleiben unverändert (temperature 0.3, Standard-Stopps, kein
    presence_penalty). Modelle mit eigenen Empfehlungen (z. B. Loyal 6GB:
    temperature 1.0, presence_penalty 1.5, Thinking aus) werden per Env gesetzt.
    """
    for env_name, key, low, high in (
        ("LOCAL_LLM_TEMPERATURE", "temperature", 0.0, 2.0),
        ("LOCAL_LLM_PRESENCE_PENALTY", "presence_penalty", -2.0, 2.0),
    ):
        raw = (os.getenv(env_name) or "").strip()
        if not raw:
            continue
        try:
            value = float(raw)
        except ValueError:
            value = float("nan")
        if not math.isfinite(value):
            log.warning("%s ungültig (%r) — Default bleibt", env_name, raw)
            continue
        payload[key] = max(low, min(high, value))
    disable_thinking = (os.getenv("LOCAL_LLM_DISABLE_THINKING") or "").strip().lower()
    if disable_thinking in {"1", "true", "yes", "on"}:
        # Qwen3/Loyal: Thinking ist sonst standardmäßig an und frisst max_tokens.
        payload["chat_template_kwargs"] = {"enable_thinking": False}
    if (os.getenv("LOCAL_LLM_STOP") or "").strip().lower() == "none":
        payload.pop("stop", None)
    else:
        payload["stop"] = ["\n\n", "\nUser:", "\n\nUser:", "<|im_end|>"]
    return payload


class RateLimiter:
    def __init__(self, rpm: int, tpm: int):
        self.rpm = max(1, rpm)
        self.tpm = max(1, tpm)
        self._req_times: deque[float] = deque()
        self._tok_log: deque[tuple[float, int]] = deque()
        self._lock_obj: Optional[asyncio.Lock] = None

    @property
    def _lock(self) -> asyncio.Lock:
        if self._lock_obj is None:
            self._lock_obj = asyncio.Lock()
        return self._lock_obj

    @staticmethod
    def estimate_tokens(text: str) -> int:
        if not text:
            return 1
        return max(1, len(text) // 4)

    async def acquire(self, tokens: int = 100):
        tokens = max(1, tokens)
        async with self._lock:
            now = time.monotonic()
            window = now - 60.0

            while self._req_times and self._req_times[0] < window:
                self._req_times.popleft()
            while self._tok_log and self._tok_log[0][0] < window:
                self._tok_log.popleft()

            req_count = len(self._req_times)
            token_count = sum(t for _, t in self._tok_log)

            if req_count >= self.rpm:
                wait = max(0.0, 60.5 - (now - self._req_times[0]))
                if wait > 0:
                    await asyncio.sleep(wait)

            if token_count + tokens > self.tpm * 0.9 and self._tok_log:
                wait = max(0.0, 60.5 - (now - self._tok_log[0][0]))
                if wait > 0:
                    await asyncio.sleep(wait)

            ts = time.monotonic()
            self._req_times.append(ts)
            self._tok_log.append((ts, tokens))

    def record_actual(self, estimated: int, actual: int):
        actual = max(1, actual)
        extra = max(0, actual - max(1, estimated))
        if extra:
            self._tok_log.append((time.monotonic(), extra))

    def status(self) -> str:
        now = time.monotonic()
        window = now - 60.0
        req = sum(1 for t in self._req_times if t > window)
        tok = sum(t for ts, t in self._tok_log if ts > window)
        return f"RPM:{req}/{self.rpm} TPM:{tok}/{self.tpm}"


class ResponseCache:
    def __init__(self, ttl: int = 30):
        self.ttl = ttl
        self._c: dict[str, tuple[float, str]] = {}

    def _key(self, prompt: str, system: str, provider: str) -> str:
        payload = f"{provider}\n{system}\n{prompt}".encode("utf-8", errors="replace")
        return hashlib.sha256(payload).hexdigest()

    def get(self, prompt: str, system: str, provider: str) -> Optional[str]:
        k = self._key(prompt, system, provider)
        entry = self._c.get(k)
        if entry and time.time() - entry[0] < self.ttl:
            return entry[1]
        return None

    def set(self, prompt: str, system: str, provider: str, antwort: str):
        self._c[self._key(prompt, system, provider)] = (time.time(), antwort)
        now = time.time()
        self._c = {k: v for k, v in self._c.items() if now - v[0] < self.ttl * 2}


@dataclass
class ProviderHealth:
    consecutive_failures: int = 0
    blacklisted_until: float = 0.0
    last_error: str = ""
    last_success_latency: float = 0.0
    success_count: int = 0
    failure_count: int = 0
    last_ok_ts: float = 0.0

    def available_now(self) -> bool:
        return time.monotonic() >= self.blacklisted_until


CONTEXT_WINDOW_MARKERS = (
    "context length",
    "context_length",
    "context window",
    "context_window",
    "maximum context",
    "too many tokens",
    "prompt is too long",
    "input is too long",
    "request is too large",
    "request too large",
    "token limit exceeded",
    "exceeds the maximum",
    "max_tokens_per_request",
)

RATE_LIMIT_MARKERS = (
    "rate limit",
    "ratelimit",
    "rate_limit",
    "too many requests",
    "resource_exhausted",
    "resource exhausted",
    "insufficient_quota",
    "quota exceeded",
    "quota_exceeded",
    "tokens per minute",
    "requests per minute",
    "429",
)

OFFLINE_MARKERS = (
    "nicht erreichbar",
    "connection refused",
    "connect error",
    "connect call failed",
    "name or service not known",
    "nodename nor servname",
    "network is unreachable",
    "offline",
)


def classify_provider_error(message: str) -> str:
    """Split provider failures into reaction classes.

    `context_window` must not be retried unchanged: the prompt has to shrink
    or a bigger model has to take over. `rate_limit`/`quota` wants backoff and
    possibly another provider. `offline` fails fast. Everything else is
    `other` (retry with backoff).
    """
    text = (message or "").lower()
    if any(marker in text for marker in CONTEXT_WINDOW_MARKERS):
        return "context_window"
    if any(marker in text for marker in RATE_LIMIT_MARKERS):
        return "rate_limit"
    if any(marker in text for marker in OFFLINE_MARKERS):
        return "offline"
    return "other"


def shrink_prompt_for_context(prompt: str, *, keep_ratio: float = 0.6) -> str:
    """Keep head and tail, drop the middle. Used only after a context error."""
    text = prompt or ""
    if len(text) <= 400:
        return text
    target = int(len(text) * min(0.9, max(0.1, keep_ratio)))
    head = int(target * 0.6)
    tail = max(0, target - head)
    marker = "\n[...wegen Kontextfenster gekürzt...]\n"
    if tail <= 0:
        return text[:head]
    return f"{text[:head]}{marker}{text[-tail:]}"


class AsyncRelay:
    def __init__(self):
        self.cfg = get_config()
        self.cache = ResponseCache(ttl=self.cfg.relay.cache_ttl)
        self._limiters: dict[str, RateLimiter] = {}
        self._health: dict[str, ProviderHealth] = {}
        self._session: Optional[aiohttp.ClientSession] = None
        self._setup_limiters()
        log.info(
            "Relay online │ Primär: %s │ Verfügbar: %s",
            self.cfg.relay.primary_provider,
            ", ".join(self.cfg.available_providers),
        )

    def _setup_limiters(self):
        for name, p in self.cfg.providers.items():
            self._limiters[name] = RateLimiter(p.rpm, p.tpm)
            self._health.setdefault(name, ProviderHealth())

    def refresh_provider_config(self):
        self.cfg = get_config()
        for name, p in self.cfg.providers.items():
            lim = self._limiters.get(name)
            if lim is None or lim.rpm != p.rpm or lim.tpm != p.tpm:
                self._limiters[name] = RateLimiter(p.rpm, p.tpm)
            self._health.setdefault(name, ProviderHealth())
        for stale in [k for k in self._limiters.keys() if k not in self.cfg.providers]:
            self._limiters.pop(stale, None)
            self._health.pop(stale, None)

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            timeout = aiohttp.ClientTimeout(total=max(30, self.cfg.relay.max_retries * 30))
            self._session = aiohttp.ClientSession(timeout=timeout)
        return self._session

    async def close(self):
        if self._session and not self._session.closed:
            await self._session.close()

    def _is_runtime_available(self, prov_cfg: ProviderConfig) -> bool:
        # available deckt ollama + local/loopback openai_compat (ohne Key) ab
        return bool(prov_cfg.available)

    def _mark_success(self, name: str, latency: float):
        h = self._health[name]
        h.consecutive_failures = 0
        h.last_error = ""
        h.last_success_latency = latency
        h.success_count += 1
        h.last_ok_ts = time.time()

    def _mark_failure(self, name: str, message: str):
        h = self._health[name]
        h.consecutive_failures += 1
        h.failure_count += 1
        h.last_error = message[:250]
        cooldown = min(180, 10 * h.consecutive_failures)
        if h.consecutive_failures >= 3:
            h.blacklisted_until = time.monotonic() + cooldown

    async def ask(self, prompt: str,
                  system: str = "Du bist Isaac, ein autonomes KI-System.",
                  provider: Optional[str] = None,
                  context: str = "",
                  use_cache: bool = True,
                  tokens: int = 0,
                  task_id: str = "",
                  model_override: Optional[str] = None,
                  *, normal_chat: bool = False) -> str:
        ask_t0 = time.perf_counter()
        prov_name = provider or self.cfg.relay.primary_provider
        if not self.cfg.is_provider_allowed(prov_name):
            return f"[RELAY-FEHLER:{prov_name}] Provider durch Runtime-Policy blockiert"
        prov_cfg = self.cfg.get_provider(prov_name)
        if not prov_cfg:
            return f"[RELAY] Unbekannter Provider: {prov_name}"
        if not self._is_runtime_available(prov_cfg):
            return f"[RELAY-FEHLER:{prov_name}] Provider nicht konfiguriert oder deaktiviert"

        max_c = self.cfg.relay.max_context_chars
        if context and len(context) > max_c:
            half = max_c // 2
            context = f"{context[:half]}\n[...komprimiert...]\n{context[-half:]}"
        full_prompt = f"{context}\n\n{prompt}".strip() if context else prompt

        if use_cache:
            cache_provider = f"{prov_name}:{model_override}" if model_override else prov_name
            if normal_chat and prov_name == "openrouter":
                cache_provider += ":normal-chat"
            cached = self.cache.get(full_prompt, system, cache_provider)
            if cached:
                return cached

        limiter = self._limiters.get(prov_name)
        approx_tokens = tokens or RateLimiter.estimate_tokens(system + "\n" + full_prompt)
        if limiter:
            await limiter.acquire(approx_tokens)

        model_name = model_override or prov_cfg.model or prov_name
        try:
            from isaac_sentry import finish_chat_span, gen_ai_chat_span
        except Exception:
            gen_ai_chat_span = None  # type: ignore[assignment]
            finish_chat_span = None  # type: ignore[assignment]

        span_cm = (
            gen_ai_chat_span(
                model=model_name,
                provider=prov_name,
                system=system,
                prompt=full_prompt,
                agent_name="Isaac",
            )
            if gen_ai_chat_span
            else None
        )

        def _token_split(actual: int, result_text: str) -> tuple[int, int, int]:
            """Split total tokens into input/output for cost-safe reporting."""
            total = max(0, int(actual or 0))
            inp = max(1, int(approx_tokens or 0))
            if total <= 0:
                out = max(1, RateLimiter.estimate_tokens(result_text or ""))
                return inp, out, inp + out
            if total > inp:
                return inp, total - inp, total
            # Provider returned only completion or an under-count — keep totals consistent
            out = max(1, RateLimiter.estimate_tokens(result_text or ""))
            return max(1, total), out, total + out

        if span_cm is not None:
            with span_cm as span:
                return await self._ask_dispatch_loop(
                    ask_t0=ask_t0,
                    prov_name=prov_name,
                    prov_cfg=prov_cfg,
                    full_prompt=full_prompt,
                    system=system,
                    use_cache=use_cache,
                    model_override=model_override,
                    model_name=model_name,
                    normal_chat=normal_chat,
                    limiter=limiter,
                    approx_tokens=approx_tokens,
                    task_id=task_id,
                    span=span,
                    finish_chat_span=finish_chat_span,
                    token_split=_token_split,
                )

        return await self._ask_dispatch_loop(
            ask_t0=ask_t0,
            prov_name=prov_name,
            prov_cfg=prov_cfg,
            full_prompt=full_prompt,
            system=system,
            use_cache=use_cache,
            model_override=model_override,
            model_name=model_name,
            normal_chat=normal_chat,
            limiter=limiter,
            approx_tokens=approx_tokens,
            task_id=task_id,
            span=None,
            finish_chat_span=None,
            token_split=_token_split,
        )

    async def _ask_dispatch_loop(
        self,
        *,
        ask_t0: float,
        prov_name: str,
        prov_cfg: ProviderConfig,
        full_prompt: str,
        system: str,
        use_cache: bool,
        model_override: Optional[str],
        model_name: str,
        normal_chat: bool,
        limiter: Optional[RateLimiter],
        approx_tokens: int,
        task_id: str,
        span,
        finish_chat_span,
        token_split,
    ) -> str:
        cache_provider = f"{prov_name}:{model_override}" if model_override else prov_name
        if normal_chat and prov_name == "openrouter":
            cache_provider += ":normal-chat"
        for versuch in range(1, self.cfg.relay.max_retries + 1):
            # full_prompt shrinks in place after a context-window error.

            try:
                t0 = time.monotonic()
                result, actual_tokens = await self._dispatch(
                    prov_cfg, full_prompt, system, model_override=model_override,
                    **({"normal_chat": True} if normal_chat and prov_name == "openrouter" else {}),
                )
                dauer = round(time.monotonic() - t0, 2)
                total_ms = round((time.perf_counter() - ask_t0) * 1000, 2)
                self._mark_success(prov_name, dauer)
                if limiter:
                    limiter.record_actual(approx_tokens, actual_tokens)
                AuditLog.action("Relay", f"ask:{prov_name}", f"task={task_id} t={dauer}s", erfolg=True)
                log.info(
                    "Latency(relay) | provider=%s model=%s dispatch=%ss total=%sms retry=%s",
                    prov_name,
                    model_name,
                    dauer,
                    total_ms,
                    versuch,
                )
                if finish_chat_span and span is not None:
                    inp, out, total = token_split(actual_tokens, result)
                    finish_chat_span(
                        span,
                        result_text=result if isinstance(result, str) else str(result),
                        input_tokens=inp,
                        output_tokens=out,
                        total_tokens=total,
                        model=model_name,
                        success=True,
                    )
                if use_cache:
                    self.cache.set(full_prompt, system, cache_provider, result)
                return result
            except RateLimitErr as e:
                self._mark_failure(prov_name, "Rate Limit")
                self._record_guardrail_failure(provider=prov_name, error="Rate Limit", task_id=task_id)
                AuditLog.action(
                    "Relay",
                    f"backoff:{prov_name}",
                    f"class=rate_limit attempt={versuch} reason={str(e)[:80]}",
                    erfolg=False,
                )
                await asyncio.sleep(min(20, 5 * versuch))
            except ProviderErr as e:
                msg = str(e)
                msg_l = msg.lower()
                classification = classify_provider_error(msg)
                # Context window: shrink the prompt and retry immediately.
                # Retrying an unchanged oversized prompt can only fail again,
                # so no backoff and no provider blacklisting here.
                if classification == "context_window" and versuch < self.cfg.relay.max_retries:
                    shrunk = shrink_prompt_for_context(full_prompt)
                    if len(shrunk) < len(full_prompt):
                        before_chars = len(full_prompt)
                        full_prompt = shrunk
                        AuditLog.action(
                            "Relay",
                            f"context_shrink:{prov_name}",
                            f"attempt={versuch} chars={before_chars}->{len(shrunk)} no_backoff",
                            erfolg=False,
                        )
                        log.warning(
                            "[Relay] Kontextfenster überschritten (%s): Prompt %s → %s Zeichen, neuer Versuch ohne Backoff",
                            prov_name,
                            before_chars,
                            len(shrunk),
                        )
                        continue
                self._mark_failure(prov_name, msg)
                self._record_guardrail_failure(provider=prov_name, error=msg, task_id=task_id)
                # Quota/429 delivered as a normal provider error: back off like a
                # rate limit instead of retrying instantly or going offline.
                if classification == "rate_limit":
                    AuditLog.action(
                        "Relay",
                        f"backoff:{prov_name}",
                        f"class=rate_limit attempt={versuch} reason={msg[:80]}",
                        erfolg=False,
                    )
                    if versuch < self.cfg.relay.max_retries:
                        await asyncio.sleep(min(20, 5 * versuch))
                        continue
                # Offline / connection errors: fail fast (no 3× ollama spam)
                offline = classification == "offline"
                # Expected offline backends (esp. Ollama) must not hit Sentry via
                # LoggingIntegration(event_level=ERROR) on AuditLog.error.
                expected_offline = offline and (
                    prov_name == "ollama" or "ollama" in msg_l
                )
                if expected_offline:
                    log.warning("[Relay] %s provider=%s (expected offline, no Sentry)", msg[:120], prov_name)
                    AuditLog.action(
                        "Relay",
                        f"offline:{prov_name}",
                        msg[:160],
                        erfolg=False,
                    )
                else:
                    AuditLog.error("Relay", msg, f"provider={prov_name}")
                if offline or versuch == self.cfg.relay.max_retries:
                    # Longer cooldown so ask_with_fallback skips this backend
                    if offline:
                        h = self._health.get(prov_name)
                        if h is not None:
                            h.blacklisted_until = time.monotonic() + min(
                                180, 30 * max(1, h.consecutive_failures)
                            )
                    if finish_chat_span and span is not None:
                        finish_chat_span(
                            span,
                            result_text=msg,
                            model=model_name,
                            success=False,
                        )
                    return f"[RELAY-FEHLER:{prov_name}] {msg}"
                await asyncio.sleep(min(10, 2 * versuch))

        err = f"[RELAY] Alle {self.cfg.relay.max_retries} Versuche fehlgeschlagen"
        if finish_chat_span and span is not None:
            finish_chat_span(span, result_text=err, model=model_name, success=False)
        return err

    def _record_guardrail_failure(self, *, provider: str, error: str,
                                  task_id: str = "", safety_critical: bool = False) -> None:
        """Route runtime failure evidence into the additive guardrail layer."""
        try:
            from isaac_guardrails import get_guardrail_controller
            entry = AuditLog.error("Relay", error[:250], f"provider={provider}")
            failed_event_id = entry.get("event_id", "") if isinstance(entry, dict) else ""
            get_guardrail_controller().intervene_provider(
                provider=provider, failed_event_id=failed_event_id,
                error=error, safety_critical=safety_critical, task_id=task_id,
            )
        except Exception as exc:
            log.debug("Guardrail failure recording skipped: %s", exc)

    def timeout_for(self, preferred: str = "") -> float:
        """Wartezeit für einen Fallback-Lauf (Provider-Timeout + Reserve).

        Lokale CPU-Backends (Ollama / llama.cpp) brauchen deutlich länger als
        Cloud-APIs. Ein fixer 8-s-Deckel brach sie ab und meldete am Ende
        trotzdem "Alle Provider fehlgeschlagen".
        """
        for name in ((preferred or "").strip(), self.cfg.relay.primary_provider):
            cfg = self.cfg.get_provider(name) if name else None
            if cfg and cfg.timeout:
                return float(cfg.timeout) + 15.0
        return 60.0

    async def ask_with_fallback(self, prompt: str, system: str = "",
                                preferred: Optional[str] = None,
                                task_id: str = "",
                                model_override: Optional[str] = None,
                                *, normal_chat: bool = False) -> tuple[str, str]:
        reihe: list[str] = []
        # Ignore non-provider hints like "auto"
        pref = (preferred or "").strip().lower()
        if pref and pref not in {"auto", "none", "default"} and self.cfg.get_provider(pref):
            reihe.append(pref)
        primary = self.cfg.relay.primary_provider
        if primary and primary not in reihe:
            reihe.append(primary)

        # Cloud providers with keys before loopback-local (avoids free-PaaS ollama lag)
        try:
            from free_cloud import recommended_free_providers
            cloud_first = list(recommended_free_providers())
        except Exception:
            cloud_first = ["groq", "gemini", "openrouter"]
        for p in cloud_first:
            if p not in reihe:
                reihe.append(p)
        for p in self.cfg.available_providers:
            if p not in reihe:
                reihe.append(p)

        usable: list[str] = []
        for name in reihe:
            cfg = self.cfg.get_provider(name)
            if not cfg or not self._is_runtime_available(cfg):
                continue
            if not self.cfg.is_provider_allowed(name):
                continue
            health = self._health.get(name) or self._health.setdefault(name, ProviderHealth())
            if not health.available_now():
                continue
            usable.append(name)

        if not usable:
            usable = [
                n for n in reihe
                if self.cfg.get_provider(n)
                and self.cfg.is_provider_allowed(n)
                and self._is_runtime_available(self.cfg.get_provider(n))
            ]

        if not usable:
            # Kein konfigurierter Provider: die Rettung ist ein Key, kein Retry.
            # Ohne diesen Hinweis blieb nur "Alle Provider fehlgeschlagen" ohne
            # Ursache — obwohl /healthz die fehlenden Keys längst ausweist.
            log.warning("Relay: kein Provider nutzbar (kein API-Key konfiguriert)")
            AuditLog.action("Relay", "no_provider", "kein nutzbarer Provider konfiguriert", erfolg=False)
            return (
                "[RELAY] Alle Provider fehlgeschlagen. Kein Provider konfiguriert — "
                "GROQ_API_KEY, GEMINI_API_KEY oder OPENROUTER_API_KEY setzen "
                "(Projekt-Secret bzw. Render-Env), danach Isaac neu starten.",
                "none",
            )

        for pname in usable:
            result = await self.ask(
                prompt, system, provider=pname, task_id=task_id, model_override=model_override,
                **({"normal_chat": True} if normal_chat and pname == "openrouter" else {}),
            )
            # ask() may return "[RELAY-FEHLER:...]" OR "[RELAY] Alle N Versuche..."
            # Both must continue fallback — otherwise cloud free-tier never reaches groq/gemini.
            if not isinstance(result, str) or not result.strip():
                log.warning("Fallback: %s lieferte keine Antwort → weiter", pname)
                continue
            if result.startswith("[RELAY"):
                log.warning("Fallback: %s fehlgeschlagen → weiter (%s)", pname, result[:120])
                continue
            return result, pname

        return "[RELAY] Alle Provider fehlgeschlagen.", "none"

    async def _dispatch(self, cfg: ProviderConfig, prompt: str, system: str, model_override: Optional[str] = None, *, normal_chat: bool = False) -> tuple[str, int]:
        provider_id = (cfg.provider_id or cfg.name or "").lower()
        provider_type = (cfg.provider_type or "").lower()
        by_id = {
            "openrouter": self._openrouter,
            "ollama": self._ollama,
            "anthropic": self._anthropic,
            "gemini": self._gemini,
            "cohere": self._cohere,
            "huggingface": self._huggingface,
        }
        by_type = {
            "openai_compat": self._openai_compat,
            "openai-compatible": self._openai_compat,
            "openrouter": self._openrouter,
            "ollama": self._ollama,
            "local_ollama": self._ollama,
            "anthropic": self._anthropic,
            "gemini": self._gemini,
            "cohere": self._cohere,
            "huggingface": self._huggingface,
        }
        fn = by_id.get(provider_id) or by_type.get(provider_type)
        if not fn:
            raise ProviderErr(f"Kein Handler: {cfg.provider_id}")
        content, usage = await fn(
            cfg, prompt, system, model_override=model_override,
            **({"normal_chat": True} if normal_chat and provider_id == "openrouter" else {}),
        )
        # Empty answers must become ProviderErr (fallback) — never None (crash).
        content = _provider_text(cfg.provider_id or cfg.name or provider_id, content)
        if not isinstance(usage, int) or usage <= 0:
            usage = RateLimiter.estimate_tokens(content)
        return content, usage

    async def _openai_compat(self, cfg: ProviderConfig, prompt: str, system: str, model_override: Optional[str] = None) -> tuple[str, int]:
        from config import allows_missing_api_key

        if not cfg.api_key and not allows_missing_api_key(cfg):
            raise ProviderErr(f"{cfg.provider_id}: API-Key fehlt")
        session = await self._get_session()
        # Lokale CPU-Backends (Ollama/llama.cpp/LM Studio) generieren ~25 tok/s.
        # 1.2k Tokens sprengen jedes Provider-Timeout — Isaac antwortete dann
        # nur noch "Timeout" statt einer echten Antwort.
        max_tokens = 1200
        if allows_missing_api_key(cfg):
            try:
                max_tokens = max(64, int(os.getenv("LOCAL_LLM_MAX_TOKENS", "320")))
            except ValueError:
                max_tokens = 320
            try:
                from config import is_loopback_provider
                if is_loopback_provider(cfg):
                    system = _local_compact_system(system)
            except Exception as exc:
                log.debug("Lokaler System-Prompt unverändert: %s", exc)
        payload = {
            "model": model_override or cfg.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            "max_tokens": max_tokens,
            "temperature": 0.3,
        }
        if allows_missing_api_key(cfg):
            # Lokale CPU-Modelle generieren ~1 Token/s und hören von selbst
            # nicht auf: 200 Tokens = 200 s → Isaac lief ins Zeitlimit.
            # Standard-Stopps am Absatzende halten Antworten kurz (1–3 Sätze);
            # Sampling/Thinking für starke lokale Modelle über LOCAL_LLM_*.
            _apply_local_sampling_options(payload)
        headers = {"Content-Type": "application/json"}
        if (cfg.api_key or "").strip():
            headers["Authorization"] = f"Bearer {cfg.api_key.strip()}"
        for k, v in (cfg.extra_headers or {}).items():
            if k and isinstance(k, str):
                headers[k] = str(v)
        try:
            async with session.post(
                cfg.base_url,
                headers=headers,
                json=payload,
                timeout=aiohttp.ClientTimeout(total=cfg.timeout),
            ) as r:
                if r.status == 429:
                    raise RateLimitErr(f"{cfg.provider_id} Rate Limit")
                if r.status != 200:
                    txt = await r.text()
                    raise ProviderErr(f"{cfg.provider_id} {r.status}: {txt[:160]}")
                data = await r.json()
                try:
                    content = data["choices"][0]["message"]["content"]
                except Exception:
                    raise ProviderErr(f"{cfg.provider_id}: ungültige Antwortstruktur")
                usage = ((data.get("usage") or {}).get("total_tokens") or RateLimiter.estimate_tokens(content))
                return content, usage
        except aiohttp.ClientConnectorError:
            if allows_missing_api_key(cfg):
                raise ProviderErr(
                    f"{cfg.provider_id}: Local LLM nicht erreichbar ({cfg.base_url}). "
                    "Starte LM Studio / vLLM / SGLang / llama.cpp server."
                )
            raise ProviderErr(f"{cfg.provider_id}: Endpoint nicht erreichbar")
        except asyncio.TimeoutError:
            raise ProviderErr(f"{cfg.provider_id}: Timeout")

    async def _openrouter(self, cfg: ProviderConfig, prompt: str, system: str, model_override: Optional[str] = None, *, normal_chat: bool = False) -> tuple[str, int]:
        if not cfg.api_key:
            raise ProviderErr("OpenRouter: API-Key fehlt")
        session = await self._get_session()
        payload = {
            "model": model_override or cfg.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            "max_tokens": 1200,
            "temperature": 0.3,
        }
        if normal_chat and payload["model"] == "meta/muse-ember-1.1:free":
            payload["reasoning"] = {"effort": "low"}
        headers = {
            "Authorization": f"Bearer {cfg.api_key}",
            "Content-Type": "application/json",
        }
        from os import getenv
        referer = getenv("OPENROUTER_HTTP_REFERER", "")
        title = getenv("OPENROUTER_APP_TITLE", "Isaac")
        if referer:
            headers["HTTP-Referer"] = referer
        if title:
            headers["X-Title"] = title
        for k, v in (cfg.extra_headers or {}).items():
            if k and isinstance(k, str):
                headers[k] = str(v)
        async with session.post(
            cfg.base_url,
            headers=headers,
            json=payload,
            timeout=aiohttp.ClientTimeout(total=cfg.timeout),
        ) as r:
            if r.status == 429:
                raise RateLimitErr("OpenRouter Rate Limit")
            if r.status != 200:
                txt = await r.text()
                raise ProviderErr(f"OpenRouter {r.status}: {txt[:160]}")
            data = await r.json()
            try:
                content = data["choices"][0]["message"]["content"]
            except Exception:
                raise ProviderErr("OpenRouter: ungültige Antwortstruktur")
            usage_info = data.get("usage") or {}
            if not isinstance(content, str) or not content.strip():
                finish = data["choices"][0].get("finish_reason")
                safe_finish = finish if isinstance(finish, str) and finish in {
                    "stop", "length", "tool_calls", "content_filter", "error"
                } else "unknown"
                details = usage_info.get("completion_tokens_details") or {}
                completion = usage_info.get("completion_tokens")
                reasoning = details.get("reasoning_tokens") if isinstance(details, dict) else None
                log.warning(
                    "OpenRouter empty completion | finish_reason=%s completion_tokens=%s reasoning_tokens=%s",
                    safe_finish, completion if type(completion) is int else None,
                    reasoning if type(reasoning) is int else None,
                )
            usage = usage_info.get("total_tokens") or RateLimiter.estimate_tokens(content)
            return content, usage

    async def _anthropic(self, cfg: ProviderConfig, prompt: str, system: str, model_override: Optional[str] = None) -> tuple[str, int]:
        if not cfg.api_key:
            raise ProviderErr("Anthropic: API-Key fehlt")
        session = await self._get_session()
        async with session.post(
            cfg.base_url,
            headers={"x-api-key": cfg.api_key, "anthropic-version": "2023-06-01", "Content-Type": "application/json"},
            json={"model": model_override or cfg.model, "max_tokens": 1200, "system": system, "messages": [{"role": "user", "content": prompt}]},
            timeout=aiohttp.ClientTimeout(total=cfg.timeout),
        ) as r:
            if r.status == 429:
                raise RateLimitErr("Anthropic Rate Limit")
            if r.status != 200:
                txt = await r.text()
                raise ProviderErr(f"Anthropic {r.status}: {txt[:120]}")
            data = await r.json()
            try:
                content = data["content"][0]["text"]
            except Exception:
                raise ProviderErr("Anthropic: ungültige Antwortstruktur")
            usage = ((data.get("usage") or {}).get("input_tokens", 0) + (data.get("usage") or {}).get("output_tokens", 0) or RateLimiter.estimate_tokens(content))
            return content, usage

    async def _gemini(self, cfg: ProviderConfig, prompt: str, system: str, model_override: Optional[str] = None) -> tuple[str, int]:
        if not cfg.api_key:
            raise ProviderErr("Gemini: API-Key fehlt")
        model = (model_override or cfg.model or "").strip()
        if model.startswith("models/"):
            model = model[len("models/"):]
        base = (cfg.base_url or "https://generativelanguage.googleapis.com/v1beta/models").rstrip("/")
        url = f"{base}/{model}:generateContent?key={cfg.api_key}"
        # AI Studio / Generative Language API: systemInstruction + role-aware contents
        payload: dict = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            # Thinking-Modelle (Gemini 3.x) verbrauchen Output-Tokens intern — Budget nicht zu knapp
            "generationConfig": {"maxOutputTokens": 2048, "temperature": 0.3},
        }
        if system and system.strip():
            payload["systemInstruction"] = {"parts": [{"text": system.strip()}]}
        session = await self._get_session()
        async with session.post(
            url,
            json=payload,
            timeout=aiohttp.ClientTimeout(total=cfg.timeout),
        ) as r:
            if r.status == 429:
                raise RateLimitErr("Gemini Rate Limit")
            if r.status != 200:
                txt = await r.text()
                raise ProviderErr(f"Gemini {r.status}: {txt[:120]}")
            data = await r.json()
            try:
                parts = data["candidates"][0]["content"]["parts"]
                # Gemini-3 kann thought-Parts liefern; nur sichtbaren Text nehmen
                texts = []
                for p in parts:
                    if not isinstance(p, dict):
                        continue
                    if p.get("thought") is True:
                        continue
                    t = p.get("text")
                    if t:
                        texts.append(t)
                content = "".join(texts).strip()
                if not content:
                    # Fallback: alle Textteile inkl. thought
                    content = "".join(
                        (p.get("text") or "") for p in parts if isinstance(p, dict)
                    ).strip()
                if not content:
                    raise ValueError("empty parts")
            except Exception:
                raise ProviderErr("Gemini: ungültige Antwortstruktur")
            usage = (((data.get("usageMetadata") or {}).get("totalTokenCount")) or RateLimiter.estimate_tokens(content))
            return content, usage
    async def _cohere(self, cfg: ProviderConfig, prompt: str, system: str, model_override: Optional[str] = None) -> tuple[str, int]:
        if not cfg.api_key:
            raise ProviderErr("Cohere: API-Key fehlt")
        session = await self._get_session()
        async with session.post(
            cfg.base_url,
            headers={"Authorization": f"Bearer {cfg.api_key}", "Content-Type": "application/json"},
            json={"model": model_override or cfg.model, "preamble": system, "messages": [{"role": "user", "content": prompt}], "max_tokens": 1200, "temperature": 0.3},
            timeout=aiohttp.ClientTimeout(total=cfg.timeout),
        ) as r:
            if r.status == 429:
                raise RateLimitErr("Cohere Rate Limit")
            if r.status != 200:
                txt = await r.text()
                raise ProviderErr(f"Cohere {r.status}: {txt[:120]}")
            data = await r.json()
            try:
                content = data["message"]["content"][0]["text"]
            except (KeyError, IndexError, TypeError):
                content = data.get("text", "[Cohere: leere Antwort]")
            usage = ((((data.get("usage") or {}).get("tokens") or {}).get("output_tokens")) or RateLimiter.estimate_tokens(content))
            return content, usage

    async def _ollama(self, cfg: ProviderConfig, prompt: str, system: str, model_override: Optional[str] = None) -> tuple[str, int]:
        session = await self._get_session()
        use_model = model_override or cfg.model
        try:
            tags_url = cfg.base_url.rsplit("/api/chat", 1)[0] + "/api/tags"
            async with session.get(tags_url, timeout=aiohttp.ClientTimeout(total=10)) as tag_resp:
                if tag_resp.status == 200:
                    tag_data = await tag_resp.json()
                    available = {m.get("name", "") for m in tag_data.get("models", [])}
                    if available and use_model not in available and f"{use_model}:latest" not in available:
                        raise ProviderErr(f"Ollama-Modell '{use_model}' nicht installiert")
            async with session.post(
                cfg.base_url,
                json={"model": use_model, "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}], "stream": False, "options": {"temperature": 0.25, "num_predict": 320}},
                timeout=aiohttp.ClientTimeout(total=max(60, cfg.timeout)),
            ) as r:
                txt = await r.text()
                if r.status != 200:
                    raise ProviderErr(f"Ollama {r.status}: {txt[:200]}")
                import json as _json
                data = _json.loads(txt)
                msg = ((data.get("message") or {}).get("content") or "").strip()
                if not msg:
                    raise ProviderErr("Ollama lieferte leere Antwort")
                usage = (data.get("prompt_eval_count", 0) + data.get("eval_count", 0) or RateLimiter.estimate_tokens(msg))
                return msg, usage
        except aiohttp.ClientConnectorError:
            raise ProviderErr("Ollama nicht erreichbar. Starte mit: ollama serve")
        except asyncio.TimeoutError:
            raise ProviderErr("Ollama Timeout")

    async def _huggingface(self, cfg: ProviderConfig, prompt: str, system: str, model_override: Optional[str] = None) -> tuple[str, int]:
        if not cfg.api_key:
            raise ProviderErr("HuggingFace: API-Key fehlt")
        url = f"{cfg.base_url}/{model_override or cfg.model}"
        full = f"{system}\n\nUser: {prompt}\nAssistant:"
        session = await self._get_session()
        async with session.post(
            url,
            headers={"Authorization": f"Bearer {cfg.api_key}"},
            json={"inputs": full, "parameters": {"max_new_tokens": 800, "temperature": 0.3, "return_full_text": False}},
            timeout=aiohttp.ClientTimeout(total=cfg.timeout),
        ) as r:
            if r.status == 429:
                raise RateLimitErr("HuggingFace Rate Limit")
            if r.status == 503:
                raise ProviderErr("HuggingFace: Modell lädt")
            if r.status != 200:
                txt = await r.text()
                raise ProviderErr(f"HuggingFace {r.status}: {txt[:120]}")
            data = await r.json()
            if isinstance(data, list):
                content = data[0].get("generated_text", "")
            else:
                content = str(data)[:500]
            return content, RateLimiter.estimate_tokens(content)

    def provider_status(self) -> list[dict]:
        status = []
        for name, pcfg in self.cfg.providers.items():
            lim = self._limiters.get(name)
            health = self._health.get(name, ProviderHealth())
            status.append({
                "name": name,
                "provider_id": name,
                "display_name": pcfg.display_name,
                "provider_type": pcfg.provider_type,
                "available": self._is_runtime_available(pcfg),
                "allowed": self.cfg.is_provider_allowed(name),
                "model": pcfg.model,
                "rate": lim.status() if lim else "-",
                "primary": name == self.cfg.relay.primary_provider,
                "is_default": bool(pcfg.is_default),
                "enabled": pcfg.enabled,
                "has_api_key": bool(pcfg.api_key),
                "last_error": health.last_error,
                "cooldown": max(0, int(health.blacklisted_until - time.monotonic())),
                "latency": round(health.last_success_latency, 2),
                "success_count": health.success_count,
                "failure_count": health.failure_count,
                "base_url": pcfg.base_url,
                "timeout": pcfg.timeout,
            })
        return status


RELAY_FAILURE_MARKER = "Keine Modellantwort möglich"


def relay_failure_user_message(antwort: str,
                               provider_status: Optional[list[dict]] = None) -> str:
    """Ersetzt eine rohe Relay-Fehlermeldung durch eine ehrliche, handlungsfähige Antwort.

    Die Steuerlogik bleibt unverändert: Executor, Audit und Benchmark sehen weiterhin den
    ``[RELAY…]``-String. Ersetzt wird nur der Text, den der Owner im Chat liest — damit eine
    fehlende Provider-Konfiguration nicht wie eine inhaltliche Isaac-Antwort aussieht.
    """
    text = antwort if isinstance(antwort, str) else str(antwort or "")
    if not text.strip().startswith("[RELAY"):
        return antwort

    rows = [r for r in (provider_status or []) if isinstance(r, dict)]
    usable = [r for r in rows if r.get("available") and r.get("allowed")]
    keyed = [r for r in rows if r.get("has_api_key")]
    # Nur die empfohlenen Free-Provider nennen — nicht jede leere Standard-Config.
    empfehlung = {"groq": 0, "gemini": 1, "openrouter": 2}
    keyless = sorted(
        [
            str(r.get("name") or r.get("provider_id") or "?")
            for r in rows
            if not r.get("has_api_key")
            and (r.get("name") or r.get("provider_id")) in empfehlung
        ],
        key=lambda name: empfehlung.get(name, 99),
    )

    if not keyed and not usable:
        grund = (
            "mir fehlt ein Sprachmodell: für keinen Provider ist ein API-Key hinterlegt"
            + (f" — auch nicht für {', '.join(keyless)}." if keyless else ".")
            + " Ein lokales Modell (Ollama) ist hier nicht erreichbar."
        )
    elif not usable:
        grund = (
            "die Provider sind konfiguriert, aber keiner ist nutzbar "
            "(deaktiviert, blockiert oder Key ungültig)."
        )
    else:
        grund = "alle nutzbaren Provider sind gerade ausgefallen."

    zeilen = [
        f"{RELAY_FAILURE_MARKER} — {grund}",
        "",
        "Ich erfinde die Antwort nicht: Das hier ist eine Zustandsmeldung, keine inhaltliche "
        "Antwort. Der Task bleibt deshalb als fehlgeschlagen markiert.",
        "",
        "So bekommst du echte Antworten (ein Key genügt):",
        "1. Kostenlosen Key anlegen: Groq → https://console.groq.com/keys · "
        "Gemini → https://aistudio.google.com/apikey · "
        "OpenRouter → https://openrouter.ai/keys",
        "2. Key hinterlegen: im Dashboard unter „06 Provider“ (Provider `groq` + API Key) oder "
        "als Umgebungsvariable `GROQ_API_KEY` (alternativ `GOOGLE_API_KEY`, "
        "`OPENROUTER_API_KEY`) im Hosting — danach Isaac neu starten.",
        "3. Prüfen: `GET /healthz` zeigt dann `has_groq_key: true`; ein Test-Chat sollte frei "
        "formulierte Fragen beantworten.",
        "",
        "Ohne Modell funktionieren weiter: Begrüßung/Smalltalk, Dashboard-Status, Tasks, Audit, "
        "Checkpoints und Tool-Pfade wie `Suche: …`. Es fehlen freie Formulierungen, "
        "Zusammenfassungen und die Qualitätsbewertung.",
    ]

    fehler = []
    for row in (keyed or rows):
        name = row.get("name") or row.get("provider_id") or "?"
        err = str(row.get("last_error") or "").strip()
        cooldown = int(row.get("cooldown") or 0)
        if err or cooldown:
            eintrag = f"{name}: {err[:140] or 'Cooldown'}"
            if cooldown:
                eintrag += f" (Cooldown {cooldown}s)"
            fehler.append(eintrag)
    if fehler:
        zeilen += ["", "Letzte Provider-Fehler: " + " · ".join(fehler[:3])]

    detail = text.strip()
    if "]" in detail:
        detail = detail.split("]", 1)[1].strip()
    if detail and "Alle Provider fehlgeschlagen" not in detail:
        zeilen += ["", f"Technisch: {detail[:240]}"]

    return "\n".join(zeilen)


class RateLimitErr(Exception):
    pass


class ProviderErr(Exception):
    pass


_relay: Optional[AsyncRelay] = None


def get_relay() -> AsyncRelay:
    global _relay
    if _relay is None:
        _relay = AsyncRelay()
    return _relay
