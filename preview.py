"""Start both development servers together on Windows loopback."""
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser
from contextlib import ExitStack

ROOT = Path(__file__).resolve().parent
URL = "http://127.0.0.1:5173"


def main():
    os.chdir(ROOT)
    subprocess.run(["node", "web/prepare-clip.mjs"], check=True)
    os.environ.update(VIRASAT_ALLOW_CLOUD="0", HF_HUB_OFFLINE="1", OLLAMA_NO_CLOUD="1")
    for port in (8765, 5173):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", port))
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with ExitStack() as stack:
        env = os.environ.copy()
        wheel = ROOT / "private/runtime/socksio-1.0.0-py3-none-any.whl"
        if wheel.exists() and hashlib.sha256(wheel.read_bytes()).hexdigest() == (
            "95dc1f15f9b34e8d7b16f06d74b8ccf48f609af32ab33c608d08761c5dcbb1f3"
        ):
            env["PYTHONPATH"] = str(wheel)
        api = subprocess.Popen([sys.executable, "server.py"], env=env)
        stack.callback(stop, api)
        web = subprocess.Popen(["node", "node_modules/vite/bin/vite.js", "--host",
                                "127.0.0.1", "--port", "5173", "--strictPort"], cwd="web")
        stack.callback(stop, web)
        for _ in range(40):
            if api.poll() is not None or web.poll() is not None:
                raise RuntimeError("A server exited during startup.")
            try:
                with client.open(URL + "/api/demo", timeout=2) as res:
                    print("Demo ready:", json.load(res)["title"], flush=True)
                break
            except (OSError, ValueError):
                time.sleep(.4)
        else:
            raise RuntimeError("The demo API did not start.")
        print(f"Open {URL} and keep this window open. Press Ctrl+C to stop.", flush=True)
        if "--check" in sys.argv:
            for path in ("/", "/demo", "/recording", "/upload", "/api/health"):
                with client.open(URL + path, timeout=5) as res:
                    print(path, res.status)
            return
        webbrowser.open(URL)
        while api.poll() is None and web.poll() is None:
            time.sleep(1)


def stop(proc):
    if proc.poll() is None:
        proc.terminate()
        proc.wait(timeout=5)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
