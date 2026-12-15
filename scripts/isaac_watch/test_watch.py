import json
import unittest
from pathlib import Path
from watch import classify, inspect


class Tests(unittest.TestCase):
    def test_findings(self):
        cases = [
            ('WS online Alle Provider fehlgeschlagen','P1'),
            ('WS online','review'),
            ('[active_directives]','P0'),
            ('[conversation_history]','P0'),
            ('Timeout: 60 Min.', 'unknown'),
            ('Timeout','P1'),
            ('Sudo 987654','P0'),
            ('sudo close','unknown'),
            ('provision_blocked','review'),
            ('','unknown'),
            ('ask:local t=59.9s','unknown'),
            ('ask:local t=60s','P1'),
            ('"acceptable":true [active_directives]','P0'),
            ('done','unknown'),
            ('WS ONLINE Timeout: 60 Min.', 'review')]
        for text, expected in cases:
            with self.subTest(text=text):
                self.assertEqual(classify(text)['priority'], expected)

    def test_history(self):
        r = classify('[conversation_history]\nisaac: Timeout\nisaac: Timeout')
        self.assertEqual(r['history_timeouts'], 2)
        self.assertNotIn('timeout_unattributed', r['signals'])

    def test_privacy(self):
        s = json.dumps(classify('sudo 987654 https://example.invalid secret_payload'))
        for value in ('987654', 'example.invalid', 'secret_payload'):
            self.assertNotIn(value, s)

    def test_missing(self):
        self.assertEqual(inspect(Path('missing.png'))['priority'], 'error')
