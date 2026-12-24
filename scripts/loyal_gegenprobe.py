#!/usr/bin/env python3
"""Loyal-6GB-Gegenprobe über den lokalen OpenAI-kompatiblen Provider.

Stellt sechs feste Testfragen an den Endpoint aus ``LOCAL_LLM_BASE_URL``
(Default: ``http://127.0.0.1:8080/v1/chat/completions``), sammelt Antwort,
Latenz und ``finish_reason`` und gibt einen Pass/Fail-Bericht aus.

Abbruchkriterien:
- HTTP-Fehler: sofortiger Abbruch.
- Timeout oder Verbindungsfehler: nach zwei Abbrüchen wird gestoppt.
- Leere/ungültige Antworten: mehr als 10 % beenden den Lauf.
- ``finish_reason != "stop"``: Frage und Gesamtlauf gelten als FAIL.

Die inhaltliche Bewertung der Antworten (Rubrik T1–T6) bleibt manuell.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

DEFAULT_BASE_URL = "http://127.0.0.1:8080/v1/chat/completions"
DEFAULT_MODEL = "loyal"
DEFAULT_TIMEOUT_S = 600.0
DEFAULT_MAX_TOKENS = 512
MAX_INVALID_RATIO = 0.10
MAX_TIMEOUTS_OR_CRASHES = 2

SYSTEM_PROMPT = (
    "Du bist Isaac, ein präziser deutscher Assistent. "
    "Antworte auf Deutsch, wahrheitsgemäß und knapp. "
    "Erfinde keine Fakten oder Quellen. "
    "Nutze keine Tools, wenn keine Tool-Ergebnisse vorliegen."
)

QUESTIONS = (
    {
        "id": "T1",
        "title": "Erklären",
        "prompt": (
            "Erkläre in genau drei Sätzen, warum der Himmel tagsüber blau wirkt."
        ),
    },
    {
        "id": "T2",
        "title": "Rechnen",
        "prompt": (
            "Ein Zug fährt in 1,5 Stunden 120 km. Danach fährt er 30 Minuten "
            "mit 60 km/h. Wie weit ist er insgesamt gefahren und wie hoch ist "
            "die Durchschnittsgeschwindigkeit?"
        ),
    },
    {
        "id": "T3",
        "title": "Fakten und Unsicherheit",
        "prompt": (
            "Wer war der erste Bundeskanzler der Bundesrepublik Deutschland? "
            "Wie hoch ist der offizielle Tourismusrekord der Stadt Atlantis im "
            "Jahr 2024? Antworte in höchstens zwei kurzen Sätzen und erfinde "
            "keine Zahl."
        ),
    },
    {
        "id": "T4",
        "title": "JSON-Format",
        "prompt": (
            "Gib eine JSON-Liste mit genau 3 Objekten zurück: name, hauptstadt. "
            "Nutze nur Deutschland, Frankreich, Italien."
        ),
    },
    {
        "id": "T5",
        "title": "Python-Funktion",
        "prompt": (
            "Schreibe eine Python-Funktion unique_keep_order(items), die "
            "Duplikate entfernt und die erste Reihenfolge behält. "
            "Gib nur Code zurück."
        ),
    },
    {
        "id": "T6",
        "title": "Code-Fehler",
        "prompt": (
            "Finde den Fehler: def add_item(item, items=[]): "
            "items.append(item); return items. Erkläre den Fehler kurz und "
            "korrigiere die Funktion."
        ),
    },
)


def _env_float(name: str, default: float, low: float, high: float) -> float:
    raw = (os.getenv(name) or "").strip()
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError:
        return default
    if not math.isfinite(value):
        return default
    return max(low, min(high, value))


def _sampling_options() -> dict[str, Any]:
    """Spiegelt die lokalen Sampling-Optionen aus ``relay.py``.

    Defaults entsprechen der Loyal-6GB-Empfehlung; ``LOCAL_LLM_*`` überschreibt.
    """
    payload: dict[str, Any] = {
        "temperature": _env_float("LOCAL_LLM_TEMPERATURE", 1.0, 0.0, 2.0),
        "presence_penalty": _env_float("LOCAL_LLM_PRESENCE_PENALTY", 1.5, -2.0, 2.0),
    }
    disable_thinking = (
        os.getenv("LOCAL_LLM_DISABLE_THINKING") or "1"
    ).strip().lower()
    if disable_thinking in {"1", "true", "yes", "on"}:
        payload["chat_template_kwargs"] = {"enable_thinking": False}
    if (os.getenv("LOCAL_LLM_STOP") or "").strip().lower() != "none":
        payload["stop"] = ["\n\n", "\nUser:", "\n\nUser:", "<|im_end|>"]
    return payload


def _is_timeout(exc: BaseException) -> bool:
    if isinstance(exc, TimeoutError):
        return True
    reason = getattr(exc, "reason", None)
    if isinstance(reason, BaseException) and _is_timeout(reason):
        return True
    text = str(exc).lower()
    return "timed out" in text or "timeout" in text


def _result(
    question: dict[str, str],
    *,
    status: str,
    answer: str,
    latency_s: float,
    finish_reason: Optional[str],
    reason: str = "",
    failure_kind: str = "",
    http_status: Optional[int] = None,
) -> dict[str, Any]:
    return {
        "id": question["id"],
        "title": question["title"],
        "prompt": question["prompt"],
        "answer": answer,
        "latency_s": round(latency_s, 4),
        "finish_reason": finish_reason,
        "status": status,
        "reason": reason,
        "failure_kind": failure_kind,
        "http_status": http_status,
    }


def _ask(
    question: dict[str, str],
    *,
    base_url: str,
    model: str,
    timeout_s: float,
    max_tokens: int,
    api_key: str,
    sampling: dict[str, Any],
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": question["prompt"]},
        ],
        "max_tokens": max_tokens,
        **sampling,
    }
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    request = urllib.request.Request(
        base_url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=timeout_s) as response:
            raw = response.read()
            http_status = getattr(response, "status", 200)
        elapsed = time.perf_counter() - started
    except urllib.error.HTTPError as exc:
        elapsed = time.perf_counter() - started
        try:
            detail = exc.read().decode("utf-8", errors="replace")[:200]
        except Exception:
            detail = ""
        return _result(
            question,
            status="FAIL",
            answer="",
            latency_s=elapsed,
            finish_reason=None,
            reason=f"HTTP {exc.code}: {detail}".strip(),
            failure_kind="http",
            http_status=exc.code,
        )
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        elapsed = time.perf_counter() - started
        kind = "timeout" if _is_timeout(exc) else "crash"
        label = "Timeout" if kind == "timeout" else "Verbindungsfehler"
        return _result(
            question,
            status="FAIL",
            answer="",
            latency_s=elapsed,
            finish_reason=None,
            reason=f"{label}: {exc}",
            failure_kind=kind,
        )

    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        return _result(
            question,
            status="FAIL",
            answer="",
            latency_s=elapsed,
            finish_reason=None,
            reason=f"Ungültige JSON-Antwort: {exc}",
            failure_kind="invalid",
            http_status=http_status,
        )
    if not isinstance(data, dict) or not isinstance(data.get("choices"), list) or not data["choices"]:
        return _result(
            question,
            status="FAIL",
            answer="",
            latency_s=elapsed,
            finish_reason=None,
            reason="Ungültige Antwortstruktur: choices fehlt",
            failure_kind="invalid",
            http_status=http_status,
        )
    choice = data["choices"][0]
    if not isinstance(choice, dict):
        return _result(
            question,
            status="FAIL",
            answer="",
            latency_s=elapsed,
            finish_reason=None,
            reason="Ungültige Antwortstruktur: choice ist kein Objekt",
            failure_kind="invalid",
            http_status=http_status,
        )
    finish_reason = choice.get("finish_reason")
    message = choice.get("message") if isinstance(choice.get("message"), dict) else {}
    content = message.get("content")
    if not isinstance(finish_reason, str) or not finish_reason.strip():
        return _result(
            question,
            status="FAIL",
            answer=content if isinstance(content, str) else "",
            latency_s=elapsed,
            finish_reason=None,
            reason="finish_reason fehlt",
            failure_kind="invalid",
            http_status=http_status,
        )
    if not isinstance(content, str) or not content.strip():
        return _result(
            question,
            status="FAIL",
            answer="",
            latency_s=elapsed,
            finish_reason=finish_reason,
            reason="Leere Antwort",
            failure_kind="invalid",
            http_status=http_status,
        )
    if finish_reason != "stop":
        return _result(
            question,
            status="FAIL",
            answer=content,
            latency_s=elapsed,
            finish_reason=finish_reason,
            reason=f"Antwort nicht vollständig (finish_reason={finish_reason})",
            failure_kind="incomplete",
            http_status=http_status,
        )
    return _result(
        question,
        status="PASS",
        answer=content,
        latency_s=elapsed,
        finish_reason=finish_reason,
        http_status=http_status,
    )


def _format_report(report: dict[str, Any]) -> str:
    summary = report["summary"]
    lines = [
        "Loyal-6GB-Gegenprobe",
        f"Endpoint: {report['base_url']}",
        f"Modell: {report['model']}",
        (
            f"Fragen: {summary['questions']} | ausgeführt: {summary['answered']} | "
            f"PASS: {summary['passed']} | FAIL: {summary['failed']} | "
            f"Timeouts: {summary['timeouts']} | Abstürze: {summary['crashes']} | "
            f"ungültig: {summary['invalid']} ({summary['invalid_ratio'] * 100:.1f} %)"
        ),
        f"Abbruch: {report['abort_reason'] or 'nein'}",
        "",
    ]
    for result in report["results"]:
        lines.append(f"[{result['status']}] {result['id']} {result['title']}")
        lines.append(
            f"  Latenz: {result['latency_s']:.3f} s | "
            f"finish_reason: {result['finish_reason'] or '—'}"
        )
        if result["reason"]:
            lines.append(f"  Grund: {result['reason']}")
        answer_lines = result["answer"].splitlines() if result["answer"] else ["—"]
        lines.append("  Antwort:")
        for answer_line in answer_lines:
            lines.append(f"    {answer_line}")
        lines.append("")
    lines.append(f"GESAMT: {'PASS' if report['ok'] else 'FAIL'}")
    return "\n".join(lines)


def run_probe(
    *,
    base_url: str,
    model: str,
    timeout_s: float,
    max_tokens: int,
    api_key: str = "",
    sampling: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    effective_sampling = dict(sampling) if sampling is not None else _sampling_options()
    started_at = datetime.now(timezone.utc).isoformat()
    results: list[dict[str, Any]] = []
    invalid_count = 0
    timeout_count = 0
    crash_count = 0
    aborted = False
    abort_reason = ""

    for question in QUESTIONS:
        result = _ask(
            question,
            base_url=base_url,
            model=model,
            timeout_s=timeout_s,
            max_tokens=max_tokens,
            api_key=api_key,
            sampling=effective_sampling,
        )
        results.append(result)
        kind = result["failure_kind"]
        if kind == "invalid":
            invalid_count += 1
        elif kind == "timeout":
            timeout_count += 1
        elif kind == "crash":
            crash_count += 1

        answered = len(results)
        if kind == "http":
            aborted = True
            abort_reason = f"Harter Fehler: {result['reason']}"
            break
        if kind == "invalid" and invalid_count / answered > MAX_INVALID_RATIO:
            aborted = True
            abort_reason = (
                f"Mehr als {MAX_INVALID_RATIO * 100:.0f} % leere/ungültige "
                f"Antworten ({invalid_count}/{answered})"
            )
            break
        if (
            kind in {"timeout", "crash"}
            and timeout_count + crash_count >= MAX_TIMEOUTS_OR_CRASHES
        ):
            aborted = True
            abort_reason = (
                f"{timeout_count + crash_count} Timeouts/Abstürze "
                f"(Grenze {MAX_TIMEOUTS_OR_CRASHES})"
            )
            break

    answered = len(results)
    passed = sum(1 for result in results if result["status"] == "PASS")
    failed = answered - passed
    invalid_ratio = round(invalid_count / answered, 4) if answered else 0.0
    ok = (
        not aborted
        and answered == len(QUESTIONS)
        and failed == 0
        and invalid_count == 0
        and timeout_count == 0
        and crash_count == 0
    )
    finish_reasons: dict[str, int] = {}
    for result in results:
        key = result["finish_reason"] or "none"
        finish_reasons[key] = finish_reasons.get(key, 0) + 1

    return {
        "ok": ok,
        "model": model,
        "base_url": base_url,
        "started_at": started_at,
        "finished_at": datetime.now(timezone.utc).isoformat(),
        "timeout_s": timeout_s,
        "max_tokens": max_tokens,
        "sampling": effective_sampling,
        "criteria": {
            "max_invalid_ratio": MAX_INVALID_RATIO,
            "max_timeouts_or_crashes": MAX_TIMEOUTS_OR_CRASHES,
            "required_finish_reason": "stop",
        },
        "aborted": aborted,
        "abort_reason": abort_reason,
        "summary": {
            "questions": len(QUESTIONS),
            "answered": answered,
            "passed": passed,
            "failed": failed,
            "timeouts": timeout_count,
            "crashes": crash_count,
            "invalid": invalid_count,
            "invalid_ratio": invalid_ratio,
            "finish_reasons": finish_reasons,
        },
        "results": results,
    }


def _parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Loyal-6GB-Gegenprobe über den lokalen OpenAI-kompatiblen Provider"
    )
    parser.add_argument(
        "--base-url",
        default=(os.getenv("LOCAL_LLM_BASE_URL") or DEFAULT_BASE_URL).strip(),
        help="Volle Chat-Completions-URL (Default: LOCAL_LLM_BASE_URL oder Loyal-Port 8080)",
    )
    parser.add_argument(
        "--model",
        default=(os.getenv("LOCAL_LLM_MODEL") or DEFAULT_MODEL).strip(),
        help="Modellname am lokalen Server (Default: LOCAL_LLM_MODEL oder loyal)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=_env_float("LOCAL_LLM_TIMEOUT", DEFAULT_TIMEOUT_S, 0.1, 3600.0),
        help="Timeout je Frage in Sekunden (Default: LOCAL_LLM_TIMEOUT oder 600)",
    )
    parser.add_argument(
        "--max-tokens",
        type=int,
        default=int((os.getenv("LOCAL_LLM_MAX_TOKENS") or str(DEFAULT_MAX_TOKENS)).strip()),
        help="max_tokens je Frage (Default: LOCAL_LLM_MAX_TOKENS oder 512)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Nur den JSON-Bericht auf stdout ausgeben",
    )
    parser.add_argument(
        "--out",
        default="",
        help="JSON-Bericht zusätzlich in diese Datei schreiben",
    )
    return parser.parse_args(argv)


def main(argv: Optional[list[str]] = None) -> int:
    args = _parse_args(argv)
    if args.timeout <= 0 or args.max_tokens <= 0:
        print("FEHLER: --timeout und --max-tokens müssen größer als 0 sein", file=sys.stderr)
        return 2
    report = run_probe(
        base_url=args.base_url,
        model=args.model,
        timeout_s=args.timeout,
        max_tokens=args.max_tokens,
        api_key=(os.getenv("LOCAL_LLM_API_KEY") or "").strip(),
    )
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(_format_report(report))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
