"""Local screenshot inspection. Only fixed labels leave the classifier."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import time


def classify(text):
    s = text.casefold()
    labels = set()
    patterns = {
        'sudo_visible': r'\bsudo[ \t]+[0-9]{3,}\b',
        'privilege_message': r'volle autorit',
        'context_marker': r'active[_ ]directives|conversation[_ ]history',
        'relay_failure': r'alle\s+provider\s+fehlgeschlagen',
        'ws_online': r'ws\s+online|ws:\s*verbunden|websocket verbunden',
        'provider_unknown': r'ohne provider',
        'metrics_missing': r'keine provider.messwerte',
        'blocked': r'provision.blocked',
        'trace': r'trace.replay',
        'learning_label': r'(?m)^\s*learning\s*$',
        'quality_accepted': r'acceptable[" ]*:\s*true',
        'done_event': r'status"\s*:\s*"done"',
    }
    for key, pattern in patterns.items():
        if re.search(pattern, s):
            labels.add(key)
    history = re.search(r'conversation[_ ]history', s)
    count = len(re.findall(r'isaac:\s*timeout\b', s[history.end():])) if history else 0
    if count >= 2:
        labels.add('repeated_history_timeouts')
    if re.search(r'(?m)^\s*(?:\[relay\]\s*)?timeout\s*$', s) and not history:
        labels.add('timeout_unattributed')
    if 'ask:local' in s and any(float(x.replace(',', '.')) >= 60 for x in
                                re.findall(r'\bt=(\d{1,5}(?:[.,]\d+)?)s\b', s)):
        labels.add('slow_call_candidate')
    if {'quality_accepted', 'context_marker'} <= labels:
        labels.add('check_task_correlation')
    if {'learning_label', 'relay_failure'} <= labels:
        labels.add('learning_unverified')
    priority = ('P0' if labels & {'sudo_visible', 'context_marker'} else
                'P1' if labels & {'relay_failure', 'timeout_unattributed',
                                  'repeated_history_timeouts', 'slow_call_candidate'} else
                'review' if labels else 'unknown')
    return dict(priority=priority, signals=sorted(labels), history_timeouts=count)


def inspect(path):
    try:
        if path.stat().st_size > 25000000:
            raise ValueError
        data = path.read_bytes()
        if not data.startswith((b'\x89PNG\r\n\x1a\n', b'\xff\xd8\xff')) and not (
                data.startswith(b'RIFF') and data[8:12] == b'WEBP'):
            raise ValueError
        result = subprocess.run(['tesseract', 'stdin', 'stdout', '-l', 'eng', '--psm', '11'],
                                input=data, capture_output=True, timeout=45, check=True,
                                env=dict(os.environ, OMP_THREAD_LIMIT='1'))
        return classify(result.stdout.decode('utf8', 'replace'))
    except (OSError, ValueError, subprocess.SubprocessError):
        return dict(priority='error', signals=['input_or_ocr_error'])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('paths', nargs='+', type=Path)
    parser.add_argument('--interval', type=int, default=0)
    args = parser.parse_args()
    if args.interval and args.interval < 10:
        parser.error('interval >= 10')
    while True:
        reports = [inspect(p) for p in args.paths]
        print(json.dumps(reports), flush=True)
        if not args.interval:
            return max({'error': 3, 'P0': 2, 'P1': 1, 'unknown': 3, 'review': 0}
                       [r['priority']] for r in reports)
        time.sleep(args.interval)


if __name__ == '__main__':
    raise SystemExit(main())
