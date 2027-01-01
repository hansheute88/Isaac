import io
import json
from pathlib import Path
import runpy
import unittest
from contextlib import redirect_stdout
from unittest.mock import MagicMock, Mock, patch
from urllib.error import URLError


class EndOfRun(BaseException):
    pass


class ObserveTests(unittest.TestCase):
    def test_startup_retries_quickly_then_keeps_periodic_interval(self):
        events = []
        output = io.StringIO()
        health = iter([URLError("not listening"), TimeoutError(), 200,
                       URLError("unavailable again"), 200])

        def probe(url, *, timeout):
            self.assertEqual((url, timeout), ("http://127.0.0.1:8766/healthz", 4))
            events.append("health")
            result = next(health)
            if isinstance(result, Exception):
                raise result
            response = Mock(status=result)
            return MagicMock(__enter__=Mock(return_value=response))

        def capture(*args, **kwargs):
            events.append("capture")
            return Mock(pid=42, wait=Mock(return_value=0))

        def sleep(seconds):
            events.append(seconds)
            if len(events) >= 12 or (seconds == 300 and "capture" not in events):
                raise EndOfRun

        with patch.dict("os.environ", {"PORT": "8766"}), \
                patch("urllib.request.build_opener", return_value=Mock(open=probe)), \
                patch("subprocess.Popen", side_effect=capture), \
                patch("os.killpg"), patch("watch.inspect", return_value={"priority": "ok"}), \
                patch("time.sleep", side_effect=sleep), redirect_stdout(output):
            with self.assertRaises(EndOfRun):
                runpy.run_path(str(Path(__file__).with_name("observe.py")), run_name="__main__")

        self.assertEqual(events, ["health", 2, "health", 2, "health", "capture", 300,
                                  "health", 300, "health", "capture", 300])
        self.assertEqual([json.loads(line)["watchdog"] for line in output.getvalue().splitlines()],
                         [{"priority": "ok"}, {"priority": "error", "reason": "URLError"},
                          {"priority": "ok"}])

    def test_configured_interval_is_used_for_captures(self):
        events = []
        output = io.StringIO()

        def probe(url, *, timeout):
            return MagicMock(__enter__=Mock(return_value=Mock(status=200)))

        def capture(*args, **kwargs):
            return Mock(pid=42, wait=Mock(return_value=0))

        def sleep(seconds):
            events.append(seconds)
            raise EndOfRun

        with patch.dict("os.environ", {"PORT": "8766", "ISAAC_WATCH_INTERVAL_S": "3600"}), \
                patch("urllib.request.build_opener", return_value=Mock(open=probe)), \
                patch("subprocess.Popen", side_effect=capture), \
                patch("os.killpg"), patch("watch.inspect", return_value={"priority": "ok"}), \
                patch("time.sleep", side_effect=sleep), redirect_stdout(output):
            with self.assertRaises(EndOfRun):
                runpy.run_path(str(Path(__file__).with_name("observe.py")), run_name="__main__")

        self.assertEqual(events, [3600])

    def test_interval_is_clamped_and_invalid_values_fall_back(self):
        namespace = runpy.run_path(str(Path(__file__).with_name("observe.py")))
        interval_seconds = namespace["interval_seconds"]
        with patch.dict("os.environ", {"ISAAC_WATCH_INTERVAL_S": "1"}):
            self.assertEqual(interval_seconds(), 30)
        with patch.dict("os.environ", {"ISAAC_WATCH_INTERVAL_S": "999999"}):
            self.assertEqual(interval_seconds(), 86400)
        with patch.dict("os.environ", {"ISAAC_WATCH_INTERVAL_S": "not-a-number"}):
            self.assertEqual(interval_seconds(), 300)
