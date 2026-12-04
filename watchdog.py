"""
Isaac – Watchdog + Adaptives Provider-Blacklisting
=====================================================
Zwei Aufgaben:

1. WATCHDOG
   Überwacht alle laufenden Tasks.
   Erkennt hängende Tasks (kein Progress-Update in N Sekunden).
   Bricht sie ab und plant sie neu.

2. PROVIDER-BLACKLIST
   Trackt Fehlerquoten pro Provider.
   Blacklistet Provider temporär bei zu vielen Fehlern.
   Erholt sich automatisch nach Cooldown-Zeit.
   Bevorzugt zuverlässige Provider in der Fallback-Kette.
"""
from __future__ import annotations

import asyncio
import os
import threading
import uuid
import time
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from config import DATA_DIR, get_config, allows_missing_api_key
from audit  import AuditLog
from state_io import atomic_write_json, load_json_or_recover

log = logging.getLogger("Isaac.Watchdog")

# Eine Safety-Quarantäne darf nicht allein durch einen Prozess-Neustart verschwinden.
# Sie wird deshalb unter data/ persistiert und beim Start wiederhergestellt.
# Freigabe bleibt ausschließlich Sache von verify_quarantine().
QUARANTINE_STATE_PATH = DATA_DIR / "guardrail_quarantine.json"
QUARANTINE_STATE_VERSION = 1


def _env_flag(name: str, default: str = "0") -> bool:
    return str(os.getenv(name, default) or default).strip().lower() in {"1", "true", "yes", "on"}


def _runtime_provider_config(provider: str):
    """Exact provider entry from the active runtime config (no prefix guessing)."""
    try:
        providers = getattr(get_config(), "providers", {}) or {}
    except Exception:
        return None
    raw = (provider or "").strip()
    if not raw:
        return None
    if raw in providers:
        return providers[raw]
    base = raw.split(":", 1)[0].strip().lower()
    for name, cfg in providers.items():
        if str(name).strip().lower() == base:
            return cfg
    return None


def _provider_probe_request(cfg) -> Optional[tuple[str, dict[str, str]]]:
    """Build endpoint + auth from the provider's own configuration."""
    base = (getattr(cfg, "base_url", "") or "").strip().rstrip("/")
    if not base:
        return None
    ptype = (getattr(cfg, "provider_type", "") or "").strip().lower()
    api_key = (getattr(cfg, "api_key", "") or "").strip()
    if ptype in {"ollama", "local_ollama"}:
        return base + "/api/tags", {}
    if not api_key:
        if ptype in {"openai_compat", "openai-compatible"} and allows_missing_api_key(cfg):
            return base + "/models", {}
        return None
    if ptype == "anthropic":
        return base + "/v1/models", {
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
        }
    if ptype == "gemini":
        return base + "/v1beta/models", {"x-goog-api-key": api_key}
    return base + "/models", {"Authorization": f"Bearer {api_key}"}


def _default_probe_resolver(provider: str):
    """Synchronous reachability probe for one provider (no LLM call, no credits).

    Probes the provider's own configured endpoint and credential. If the runtime
    configuration cannot be resolved, returns None so the quarantine stays
    intact instead of being released on unrelated evidence.
    """
    cfg = _runtime_provider_config(provider)
    if cfg is None:
        return None
    request = _provider_probe_request(cfg)
    if request is None:
        return None
    url, headers = request

    def _probe():
        from key_health import probe_url

        return probe_url(url, headers, timeout=5.0).get("status") == "ok"

    return _probe


# ── Provider-Statistik ────────────────────────────────────────────────────────
@dataclass
class ProviderStats:
    name:           str
    erfolge:        int   = 0
    fehler:         int   = 0
    timeouts:       int   = 0
    letzter_fehler: float = 0.0    # time.monotonic()
    blacklisted:    bool  = False
    blacklist_bis:  float = 0.0    # time.monotonic()
    avg_latenz:     float = 0.0    # Sekunden
    _latenz_n:      int   = 0
    guardrail_quarantined: bool = False
    guardrail_reason: str = ""
    guardrail_event_id: str = ""
    guardrail_generation: str = ""
    guardrail_quarantined_at: float = 0.0    # time.monotonic() für Recovery-Cooldown
    guardrail_quarantined_since: str = ""   # Wall-Clock für Telemetrie

    @property
    def fehlerquote(self) -> float:
        total = self.erfolge + self.fehler
        return self.fehler / total if total > 0 else 0.0

    @property
    def verfuegbar(self) -> bool:
        if self.guardrail_quarantined:
            return False
        if not self.blacklisted:
            return True
        # Blacklist abgelaufen?
        if time.monotonic() > self.blacklist_bis:
            self.blacklisted = False
            log.info(f"Provider {self.name}: Blacklist abgelaufen → wiederhergestellt")
            return True
        return False

    def update_latenz(self, sek: float):
        self._latenz_n += 1
        # Exponentieller gleitender Durchschnitt
        alpha = 2 / (self._latenz_n + 1)
        self.avg_latenz = alpha * sek + (1 - alpha) * self.avg_latenz

    def score(self) -> float:
        """
        Ranking-Score für Fallback-Reihenfolge.
        Höher = bevorzugter.
        Berücksichtigt: Fehlerquote, Latenz, Verfügbarkeit.
        """
        if not self.verfuegbar:
            return -1.0
        basis = 10.0
        basis -= self.fehlerquote * 5.0
        basis -= min(3.0, self.avg_latenz * 0.3)
        basis += min(2.0, self.erfolge * 0.01)
        return max(0.0, basis)

    def to_dict(self) -> dict:
        return {
            "name":        self.name,
            "erfolge":     self.erfolge,
            "fehler":      self.fehler,
            "timeouts":    self.timeouts,
            "fehlerquote": round(self.fehlerquote, 3),
            "blacklisted": self.blacklisted,
            "avg_latenz":  round(self.avg_latenz, 2),
            "score":       round(self.score(), 2),
            "verfuegbar":  self.verfuegbar,
            "guardrail_quarantined": self.guardrail_quarantined,
            "guardrail_reason": self.guardrail_reason,
            "guardrail_quarantined_since": self.guardrail_quarantined_since,
        }


# ── Provider-Blacklist ────────────────────────────────────────────────────────
class ProviderBlacklist:
    """
    Adaptives Blacklisting.
    Lernt welche Provider zuverlässig sind.
    """

    # Schwellwerte
    MAX_FEHLERQUOTE  = 0.5    # Ab 50% Fehler → Blacklist
    MIN_ANFRAGEN     = 5      # Mindest-Anfragen bevor Blacklist greift
    BLACKLIST_BASIS  = 60.0   # Sekunden initiale Sperrzeit
    BLACKLIST_MAX    = 3600.0 # Maximal 1 Stunde
    FEHLER_COOLDOWN  = 300.0  # 5 Min ohne Fehler → Rate sinkt

    def __init__(self, *, quarantine_path=None):
        # quarantine_path ist nur für Tests/isolierte Instanzen gedacht.
        self._stats: dict[str, ProviderStats] = {}
        self._quarantine_path = Path(quarantine_path) if quarantine_path else QUARANTINE_STATE_PATH
        self._state_lock = threading.RLock()
        self._init_providers()
        self._load_quarantine_state()

    def _state_guard(self) -> "threading.RLock":
        """Lock for field updates + persistence; also works for object.__new__ fixtures."""
        lock = getattr(self, "_state_lock", None)
        if lock is None:
            lock = threading.RLock()
            self._state_lock = lock
        return lock

    def _init_providers(self):
        for name in get_config().providers:
            self._stats[name] = ProviderStats(name=name)

    def record_success(self, provider: str, latenz: float):
        s = self._get(provider)
        s.erfolge += 1
        s.update_latenz(latenz)
        # Fehlerquote bessert sich → Blacklist früher aufheben
        if s.blacklisted and s.fehlerquote < 0.3:
            s.blacklisted   = False
            s.blacklist_bis = 0.0
            log.info(f"Provider {provider}: Früh-Rehabilitation (Fehlerquote ok)")

    def record_failure(self, provider: str, is_timeout: bool = False):
        s = self._get(provider)
        s.fehler += 1
        s.letzter_fehler = time.monotonic()
        if is_timeout:
            s.timeouts += 1

        total = s.erfolge + s.fehler
        if (total >= self.MIN_ANFRAGEN and
                s.fehlerquote >= self.MAX_FEHLERQUOTE and
                not s.blacklisted):
            # Exponentiell steigende Sperrzeit
            stufe = min(s.fehler // self.MIN_ANFRAGEN, 6)
            dauer = min(self.BLACKLIST_BASIS * (2 ** stufe),
                        self.BLACKLIST_MAX)
            s.blacklisted   = True
            s.blacklist_bis = time.monotonic() + dauer
            log.warning(
                f"Provider {provider} blacklisted für "
                f"{int(dauer)}s (Fehlerquote: {s.fehlerquote:.1%})"
            )
            AuditLog.action(
                "Watchdog", f"blacklist:{provider}",
                f"quote={s.fehlerquote:.1%} dauer={int(dauer)}s"
            )

    def quarantine(self, provider: str, *, reason: str = "", source_event_id: str = ""):
        """Safety quarantine using the existing ProviderBlacklist authority."""
        with self._state_guard():
            s = self._get(provider)
            s.guardrail_quarantined = True
            s.guardrail_reason = (reason or "guardrail_quarantine")[:250]
            s.guardrail_event_id = source_event_id or ""
            s.guardrail_generation = uuid.uuid4().hex
            s.guardrail_quarantined_at = time.monotonic()
            s.guardrail_quarantined_since = time.strftime("%Y-%m-%dT%H:%M:%S")
            s.blacklisted = True
            s.blacklist_bis = max(s.blacklist_bis, time.monotonic() + self.BLACKLIST_MAX)
            self._save_quarantine_state()
            AuditLog.action("Watchdog", "provider_quarantine", provider, erfolg=False)

    def quarantine_generation(self, provider: str) -> str:
        """Snapshot the current quarantine identity before a recovery probe."""
        with self._state_guard():
            s = self._get(provider)
            return s.guardrail_generation if s.guardrail_quarantined else ""

    def verify_quarantine(self, provider: str, *, expected_generation: Optional[str] = None) -> bool:
        """Release only the quarantine that was checked by the recovery probe.

        The optional argument preserves the existing explicit/manual release API.
        Recovery always supplies a snapshot; the comparison and release are atomic.
        """
        with self._state_guard():
            s = self._get(provider)
            current_generation = s.guardrail_generation if s.guardrail_quarantined else ""
            if expected_generation is not None and current_generation != expected_generation:
                AuditLog.action(
                    "Watchdog", "provider_quarantine_release_rejected", provider, erfolg=False
                )
                return False
            s.guardrail_quarantined = False
            s.guardrail_reason = ""
            s.guardrail_event_id = ""
            s.guardrail_generation = ""
            s.guardrail_quarantined_at = 0.0
            s.guardrail_quarantined_since = ""
            s.blacklisted = False
            s.blacklist_bis = 0.0
            self._save_quarantine_state()
            AuditLog.action("Watchdog", "provider_quarantine_released", provider, erfolg=True)
            return True

    # ── Quarantäne-Persistenz (überlebt Neustart) ─────────────────────────────
    def _state_path(self) -> Path:
        return getattr(self, "_quarantine_path", None) or QUARANTINE_STATE_PATH

    def _save_quarantine_state(self) -> None:
        """Persist the active safety quarantines (fail-safe, explicit warning on error)."""
        # Snapshot und Write unter demselben Lock: ein paralleles quarantine()
        # darf nicht von einem älteren Snapshot überschrieben werden.
        with self._state_guard():
            providers = {
                name: {
                    "reason": s.guardrail_reason,
                    "event_id": s.guardrail_event_id,
                    "generation": s.guardrail_generation,
                    "quarantined_since": s.guardrail_quarantined_since,
                }
                for name, s in self._stats.items()
                if s.guardrail_quarantined
            }
            payload = {
                "version": QUARANTINE_STATE_VERSION,
                "updated": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "providers": providers,
            }
            try:
                atomic_write_json(self._state_path(), payload)
            except OSError as exc:
                # Die Quarantäne bleibt im Prozess in Kraft; der Persistenz-Fehler wird
                # nicht verschluckt, sondern als expliziter Warnzustand gemeldet.
                log.warning(
                    "Guardrail-Quarantäne konnte nicht gespeichert werden (%s): %s",
                    self._state_path(), exc,
                )

    def _load_quarantine_state(self) -> None:
        """Restore safety quarantines from disk. Never drops a quarantine on error."""
        payload = load_json_or_recover(
            self._state_path(),
            fallback_factory=dict,
            context="Guardrail-Quarantäne",
        )
        if not isinstance(payload, dict):
            log.warning("Guardrail-Quarantäne ignoriert: unerwartetes Format")
            return
        providers = payload.get("providers")
        if not isinstance(providers, dict):
            return
        restored: list[str] = []
        for name, entry in providers.items():
            if not isinstance(name, str) or not name.strip() or not isinstance(entry, dict):
                continue
            s = self._get(name.strip())
            s.guardrail_quarantined = True
            s.guardrail_reason = str(entry.get("reason") or "guardrail_quarantine")[:250]
            s.guardrail_event_id = str(entry.get("event_id") or "")[:120]
            generation = entry.get("generation")
            s.guardrail_generation = (
                generation if isinstance(generation, str) and generation else uuid.uuid4().hex
            )
            s.guardrail_quarantined_since = str(entry.get("quarantined_since") or "")[:40]
            # time.monotonic() ist prozesslokal: der gespeicherte Wert wäre nach dem
            # Neustart bedeutungslos und könnte dauerhaft sperren. Als frisch setzen,
            # damit der Recovery-Cooldown erneut greift statt nie zu enden.
            s.guardrail_quarantined_at = time.monotonic()
            s.blacklisted = True
            s.blacklist_bis = time.monotonic() + self.BLACKLIST_MAX
            restored.append(s.name)
        if restored:
            log.warning(
                "Guardrail-Quarantäne nach Neustart wiederhergestellt: %s",
                ", ".join(restored),
            )
            for provider in restored:
                AuditLog.action(
                    "Watchdog", "provider_quarantine_restored", provider, erfolg=False
                )

    def is_quarantined(self, provider: str) -> bool:
        return self._get(provider).guardrail_quarantined

    def quarantined_providers(self) -> list[str]:
        """Provider unter Guardrail-Quarantäne (für explizite Recovery-Prüfungen)."""
        return [name for name, stats in self._stats.items() if stats.guardrail_quarantined]

    def ranked_providers(self, preferred: Optional[str] = None) -> list[str]:
        """
        Gibt Provider in optimierter Reihenfolge zurück.
        Preferred kommt zuerst (wenn verfügbar).
        Danach nach Score sortiert.
        """
        verfuegbar = [
            s for s in self._stats.values()
            if s.verfuegbar
        ]
        sorted_provs = sorted(verfuegbar, key=lambda s: s.score(), reverse=True)
        names = [s.name for s in sorted_provs]

        if preferred and preferred in names:
            names.remove(preferred)
            names.insert(0, preferred)

        return names

    def is_available(self, provider: str) -> bool:
        return self._get(provider).verfuegbar

    def _get(self, name: str) -> ProviderStats:
        if name not in self._stats:
            self._stats[name] = ProviderStats(name=name)
        return self._stats[name]

    def all_stats(self) -> list[dict]:
        return [s.to_dict() for s in self._stats.values()]

    def best_available(self) -> Optional[str]:
        ranked = self.ranked_providers()
        return ranked[0] if ranked else None


# ── Task-Watchdog ─────────────────────────────────────────────────────────────
class TaskWatchdog:
    """
    Überwacht laufende Tasks.
    Erkennt hängende Tasks und bricht sie ab.
    Plant kritische Tasks automatisch neu.
    """

    HANG_TIMEOUT    = 300.0   # Sekunden ohne Progress → Task hängt (Ollama auf Mobile braucht länger)
    CHECK_INTERVAL  = 15.0    # Wie oft prüfen
    MAX_RESTARTS    = 2       # Maximale Neustart-Versuche
    GUARDRAIL_RECOVERY_COOLDOWN = 300.0  # Sekunden zwischen Recovery-Versuchen

    def __init__(self):
        self._executor    = None   # Wird später gesetzt (circular import vermeiden)
        self._restarts:   dict[str, int] = {}   # task_id → Anzahl Neustarts
        self._last_progress: dict[str, float] = {}  # task_id → time.monotonic()
        self._guardrail_recoveries: dict[str, float] = {}
        self._running     = False
        self._task:       Optional[asyncio.Task] = None
        log.info("Watchdog initialisiert")

    def set_executor(self, executor):
        self._executor = executor

    async def start(self):
        self._running = True
        self._task    = asyncio.create_task(self._loop())
        log.info(f"Watchdog gestartet (Check alle {self.CHECK_INTERVAL}s)")

    async def stop(self):
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def _loop(self):
        while self._running:
            try:
                await asyncio.sleep(self.CHECK_INTERVAL)
                await self._check()
            except asyncio.CancelledError:
                break
            except Exception as e:
                log.error(f"Watchdog-Fehler: {e}")

    async def _check(self):
        if not self._executor:
            return

        now = time.monotonic()
        running = self._executor.running_tasks()

        for task_dict in running:
            task_id = task_dict.get("id")
            if not task_id:
                continue

            progress = task_dict.get("progress", 0.0)
            status   = task_dict.get("status", "")

            # Progress tracken
            last = self._last_progress.get(task_id)
            current_progress = progress

            if last is None:
                self._last_progress[task_id] = now
                continue

            # Progress hat sich nicht verändert?
            task_obj = self._executor.get_task(task_id)
            if not task_obj:
                continue

            letzte_aktivitaet = self._last_progress.get(task_id, now)
            if current_progress != getattr(task_obj, '_last_watchdog_progress', -1):
                task_obj._last_watchdog_progress = current_progress
                self._last_progress[task_id]     = now
                continue

            # Kein Progress seit HANG_TIMEOUT?
            inaktiv = now - letzte_aktivitaet
            if inaktiv > self.HANG_TIMEOUT:
                await self._handle_hang(task_obj, inaktiv)

        await self._maybe_recover_quarantined_providers()

    async def _maybe_recover_quarantined_providers(
        self, *, blacklist=None, controller=None, probe_resolver=None,
    ) -> dict[str, str]:
        """D4: Quarantäne ist kein Endzustand — Recovery endet in VERIFIED oder FAILED.

        Standardmäßig deaktiviert: eine automatische Freigabe würde eine bestehende
        Safety-Quarantäne lockern. Aktivierung über ISAAC_GUARDRAIL_AUTO_RECOVERY=1.
        Die Probe prüft Key-/Endpoint-Erreichbarkeit, nicht die Modell-Qualität.
        """
        if not _env_flag("ISAAC_GUARDRAIL_AUTO_RECOVERY", "0"):
            return {}
        from isaac_guardrails import get_guardrail_controller

        blacklist = blacklist or get_blacklist()
        controller = controller or get_guardrail_controller()
        resolve = probe_resolver or _default_probe_resolver
        now = time.monotonic()
        outcomes: dict[str, str] = {}

        for provider in blacklist.quarantined_providers():
            stats = blacklist._get(provider)
            quarantined_at = float(getattr(stats, "guardrail_quarantined_at", 0.0) or 0.0)
            last_attempt = self._guardrail_recoveries.get(provider, 0.0)
            if quarantined_at and now - quarantined_at < self.GUARDRAIL_RECOVERY_COOLDOWN:
                continue
            if last_attempt and now - last_attempt < self.GUARDRAIL_RECOVERY_COOLDOWN:
                continue
            probe = resolve(provider)
            if probe is None:
                log.debug("Guardrail-Recovery: keine Probe für %s", provider)
                continue
            self._guardrail_recoveries[provider] = now
            try:
                decision = await asyncio.to_thread(
                    controller.recover_and_verify_provider,
                    provider=provider,
                    source_event_id=getattr(stats, "guardrail_event_id", "") or "",
                    reason="watchdog_auto_recovery",
                    recovery_action=lambda: None,
                    verification_probe=probe,
                    task_id="watchdog",
                )
            except Exception as exc:
                log.warning("Guardrail-Recovery %s fehlgeschlagen: %s", provider, exc)
                outcomes[provider] = "failed"
                continue
            outcomes[provider] = decision.state.value
            log.info("Guardrail-Recovery %s → %s", provider, decision.state.value)
        return outcomes

    async def _handle_hang(self, task, inaktiv: float):
        from executor import TaskStatus
        from memory import get_memory
        from task_checkpoint import is_resumable_state, normalize_state

        task_id  = task.id
        restarts = self._restarts.get(task_id, 0)

        log.warning(
            f"Task {task_id} hängt seit {int(inaktiv)}s "
            f"(Restarts: {restarts}/{self.MAX_RESTARTS})"
        )
        hang_entry = AuditLog.action(
            "Watchdog", "hang_detected", task_id,
            erfolg=False
        )
        # D2: reuse the existing provider blacklist as the enforcement authority.
        # Only high/critical-risk tasks trigger a safety quarantine; ordinary hangs
        # keep the established checkpoint/resume and provider-fallback behavior.
        try:
            from isaac_guardrails import get_guardrail_controller
            risk = str(getattr(task, "risk_level", "low") or "low").lower()
            safety_critical = risk in {"high", "critical"}
            provider = str(getattr(task, "provider", "") or getattr(task, "provider_used", "") or "").strip()
            if provider:
                source_event_id = hang_entry.get("event_id", "") if isinstance(hang_entry, dict) else ""
                decision = get_guardrail_controller().intervene_provider(
                    provider=provider,
                    failed_event_id=source_event_id,
                    error=f"Watchdog: Task hängt seit {int(inaktiv)}s",
                    safety_critical=safety_critical,
                    task_id=task_id,
                )
                trace = getattr(task, "decision_trace", None)
                if trace is not None:
                    from decision_trace import TracePhase
                    trace_entry = trace.add(
                        TracePhase.GOVERNANCE,
                        "guardrail_intervention",
                        {
                            **decision.as_dict(),
                            "watchdog_event_id": source_event_id,
                            "provider": provider,
                            "risk_level": risk,
                        },
                    )
                    task.causal_refs["guardrail_trace_event_id"] = trace_entry.event_id
                    if source_event_id:
                        task.causal_refs["guardrail_source_event_id"] = source_event_id
                if safety_critical:
                    task.log(f"Guardrail: Provider {provider} quarantänisiert (Risiko={risk})")
        except Exception as exc:
            log.debug("Watchdog guardrail integration skipped: %s", exc)

        cp = get_memory().get_latest_checkpoint(task_id)
        cp_state = normalize_state((cp or {}).get("state_name", ""))
        if cp and is_resumable_state(cp_state) and self._executor:
            self._restarts[task_id] = restarts + 1
            if task_id in self._executor._running:
                task.watchdog_resume_pending = True
                task.status = TaskStatus.CANCELLED
                task.fehler = f"Watchdog: hängt seit {int(inaktiv)}s"
                task.log(
                    f"Watchdog: hängende Ausführung abbrechen, "
                    f"Resume von Checkpoint ({cp_state}) folgt"
                )
                self._last_progress[task_id] = time.monotonic()
                log.info(f"Task {task_id} Abbruch für Checkpoint-Resume angefordert")
                AuditLog.action("Watchdog", "task_abort_for_resume", task_id)
                return
            task.status = TaskStatus.RESUMABLE
            task.fehler = f"Watchdog: hängt seit {int(inaktiv)}s"
            task.log(f"Watchdog: Resume von Checkpoint ({cp_state})")
            self._last_progress[task_id] = time.monotonic()
            if self._executor.resume_task(task_id):
                log.info(f"Task {task_id} aus Checkpoint fortgesetzt")
                AuditLog.action("Watchdog", "task_resumed_from_checkpoint", task_id)
                return

        if restarts < self.MAX_RESTARTS:
            # Task neustarten
            task.status   = TaskStatus.QUEUED
            task.progress = 0.0
            task.log(f"Watchdog: Neustart nach {int(inaktiv)}s Inaktivität")
            self._restarts[task_id] = restarts + 1
            self._last_progress[task_id] = time.monotonic()

            # Provider wechseln beim Neustart
            from relay import get_relay
            ranked = get_blacklist().ranked_providers(task.provider)
            if ranked and ranked[0] != task.provider:
                task.provider = ranked[0]
                task.log(f"Watchdog: Provider → {task.provider}")

            await self._executor.submit(task)
            log.info(f"Task {task_id} neugestartet")
            AuditLog.action("Watchdog", "task_restarted", task_id)
        else:
            # Aufgeben
            task.status = TaskStatus.FAILED
            task.fehler = f"Watchdog: Max Restarts ({self.MAX_RESTARTS}) erreicht"
            task.log(task.fehler)
            log.error(f"Task {task_id} aufgegeben nach {self.MAX_RESTARTS} Neustarts")
            AuditLog.error("Watchdog", "task_abandoned", task_id)

    def record_progress(self, task_id: str):
        """Wird vom Executor aufgerufen wenn ein Task Fortschritt macht."""
        self._last_progress[task_id] = time.monotonic()

    def stats(self) -> dict:
        return {
            "running":  self._running,
            "restarts": sum(self._restarts.values()),
            "hung_tasks": len([
                t for t, ts in self._last_progress.items()
                if time.monotonic() - ts > self.HANG_TIMEOUT
            ]),
        }


# ── Singletons ─────────────────────────────────────────────────────────────────
_blacklist: Optional[ProviderBlacklist] = None
_watchdog:  Optional[TaskWatchdog]      = None

def get_blacklist() -> ProviderBlacklist:
    global _blacklist
    if _blacklist is None:
        _blacklist = ProviderBlacklist()
    return _blacklist

def get_watchdog() -> TaskWatchdog:
    global _watchdog
    if _watchdog is None:
        _watchdog = TaskWatchdog()
    return _watchdog
