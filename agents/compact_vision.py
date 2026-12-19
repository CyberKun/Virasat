"""Short-lived, offline Qwen3-VL runner for the Windows Ollama bundle.

Only use locally verified, single-file Qwen3-VL weights. The regular adapter
remains available when the installation differs or startup fails.
"""
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import time


def installation(metadata):
    if (os.name != "nt" or not isinstance(metadata, dict)
            or os.getenv("VIRASAT_COMPACT_VISION", "1") != "1"
            or not os.getenv("LOCALAPPDATA")):
        return None
    details = metadata.get("details")
    if not isinstance(details, dict) or details.get("family") != "qwen3vl":
        return None
    if metadata.get("remote_host") or metadata.get("remote_model"):
        return None
    root = Path(os.environ["LOCALAPPDATA"]) / "Programs/Ollama"
    runner = root / "lib/ollama/llama-server.exe"
    blobs = Path(os.getenv("OLLAMA_MODELS") or Path.home() / ".ollama/models") / "blobs"
    source = re.search(r"^FROM (.+)$", metadata.get("modelfile", ""), re.M)
    if not source or not runner.is_file() or not runner.resolve().is_relative_to(root.resolve()):
        return None
    model = Path(source[1].strip()).resolve()
    if (model.parent != blobs.resolve() or not re.fullmatch("sha256-[0-9a-f]{64}", model.name)
            or not model.is_file()):
        return None
    return runner, model


class CompactVision:
    def __init__(self):
        self.process = self.client = None

    def start(self, runner, model, timeout, *, context=2048, startup_limit=24):
        import httpx
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        key, alias = secrets.token_hex(32), secrets.token_hex(16)
        env = {k: v for k, v in os.environ.items() if not k.startswith("LLAMA_")}
        env["LLAMA_API_KEY"] = key
        args = [str(runner), "--host", "127.0.0.1", "--port", str(port), "--alias", alias,
                "--model", str(model), "--mmproj", str(model), "--offline", "--no-webui",
                "--no-agent", "--no-jinja", "--chat-template", "chatml", "--no-warmup",
                "--image-min-tokens", "96", "--image-max-tokens", "192", "-t", "4",
                "-c", str(context), "-np", "1", "--load-mode", "none", "-b", "128", "-ub", "128"]
        self.process = subprocess.Popen(args, env=env, creationflags=subprocess.CREATE_NO_WINDOW,
                                        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                        stderr=subprocess.DEVNULL)
        self.client = httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False,
                                   follow_redirects=False, timeout=timeout,
                                   headers={"Authorization": "Bearer " + key})
        until = time.monotonic() + min(startup_limit, timeout / 2)
        while self.process.poll() is None and time.monotonic() < until:
            try:
                if self.client.get("/health", timeout=1).is_success:
                    # Verify this is our own process before sending any image.
                    data = self.client.get("/v1/models", timeout=2).json()
                    return data["data"][0]["id"] == alias
            except (httpx.ConnectError, httpx.TimeoutException):
                pass
            time.sleep(.15)
        return False

    def close(self):
        try:
            if self.process is not None and self.process.poll() is None:
                self.process.terminate()
                self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()
        finally:
            if self.client is not None:
                self.client.close()

    def predict(self, image, prompt, choices):
        import json
        content = [dict(type="image_url", image_url={"url": "data:image/jpeg;base64," + image}),
                   dict(type="text", text=prompt)]
        schema = dict(name="motion", schema=dict(type="string", enum=choices))
        request = dict(messages=[dict(role="user", content=content)], temperature=0, max_tokens=16,
                       response_format=dict(type="json_schema", json_schema=schema))
        result = self.client.post("/v1/chat/completions", json=request)
        result.raise_for_status()
        choice = result.json()["choices"][0]
        if choice["finish_reason"] != "stop":
            raise ValueError("Incomplete motion response")
        action = json.loads(choice["message"]["content"])
        if action not in choices:
            raise ValueError("Unexpected motion response")
        return action.capitalize()
