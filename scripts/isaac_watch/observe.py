"""Periodic loopback-only dashboard capture and local OCR for isaac-free."""
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import time
from urllib.request import build_opener, ProxyHandler

from watch import inspect


def sample(port):
    origin = f"http://127.0.0.1:{port}"
    with build_opener(ProxyHandler({})).open(origin + "/healthz", timeout=4) as response:
        if response.status != 200:
            raise OSError("health")
    with tempfile.TemporaryDirectory() as work:
        image = Path(work) / "dashboard.png"
        process = subprocess.Popen([
            "chromium", "--headless", "--no-sandbox", "--disable-gpu",
            "--disable-dev-shm-usage", "--disable-background-networking",
            "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND",
            "--renderer-process-limit=1", "--window-size=1440,1000",
            "--virtual-time-budget=3000", "--user-data-dir=" + work + "/profile",
            "--screenshot=" + str(image), origin + "/",
        ], env={"PATH": os.defpath, "HOME": work, "TMPDIR": work},
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        try:
            if process.wait(timeout=45):
                raise OSError("chromium")
        finally:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait()
        return inspect(image)


if __name__ == "__main__":
    while True:
        try:
            result = sample(int(os.getenv("PORT", "7860")))
        except Exception as error:
            result = {"priority": "error", "reason": type(error).__name__}
        print(json.dumps({"watchdog": result, "time": int(time.time())}), flush=True)
        time.sleep(300)
