"""Diagnostic for the opt-in local Strands engines.

From the repository root:

    .\\local.ps1 -m agents.s11_strands_check --compact
        Live Strands Agent calls through the verified local Windows runner.

    .\\local.ps1 -m agents.s11_strands_check --offline
        Runs Full recipe and Cooking Rescue through the real Strands SDK
        classes with the Ollama transport and model metadata replaced by
        in-process fakes. Socket connections are refused for the whole run.
        Output is labelled MOCK. It proves routing, not a live integration.

    .\\local.ps1 -m agents.s11_strands_check
        Live smoke run against a locally installed qwen3-vl:2b on loopback.
        Processes the licensed 75-second clip (web/public/laura-pasta-75.webm)
        in Full recipe mode, then checks one extracted frame with Cooking
        Rescue. Heavy on CPU; run it alone.

All modes print one line per model call: role, execution path, status and
duration. A path is printed as served only after the SDK call returned.
Exit codes: 0 every call was served by the Strands engine, 1 a call failed or
the application fell back to speech notes, 2 the local runtime is unavailable
(live mode only; nothing was run).
"""
from __future__ import annotations

import argparse
import contextlib
import json
import logging
import os
import socket
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
CLIP = ROOT / "web" / "public" / "laura-pasta-75.webm"
LOCAL_ONLY = {"VIRASAT_ALLOW_CLOUD": "0", "AWS_EC2_METADATA_DISABLED": "true", "HF_HUB_OFFLINE": "1",
              "OLLAMA_NO_CLOUD": "1", "OTEL_SDK_DISABLED": "true", "VIRASAT_LOCAL_ENGINE": "strands"}
SMOKE_STEP = {"instruction": "Combine them.", "cue": "The mixture looks smooth and evenly combined."}


class TraceCollector(logging.Handler):
    """Collects the structured records emitted by agents.s11_strands."""

    def __init__(self):
        super().__init__(logging.INFO)
        self.records: list[dict] = []

    def emit(self, record):
        data = getattr(record, "s11", None)
        if isinstance(data, dict):
            self.records.append(dict(data))


@contextlib.contextmanager
def collecting():
    logger = logging.getLogger("agents.s11_strands")
    handler = TraceCollector()
    previous = logger.level
    logger.setLevel(logging.INFO)
    logger.addHandler(handler)
    try:
        yield handler
    finally:
        logger.removeHandler(handler)
        logger.setLevel(previous)


@contextlib.contextmanager
def no_network(attempts: list):
    """Refuse every socket connection. Attempts are recorded so callers can fail on them.

    The only exception is socket.socketpair, which asyncio's Windows event loop
    uses for its in-process wake-up pipe; it connects to a socket it just opened.
    """
    real_connect = socket.socket.connect

    def connect(self, address):
        caller = sys._getframe(1).f_code
        if caller.co_name in ("socketpair", "_fallback_socketpair") and caller.co_filename == socket.__file__:
            return real_connect(self, address)
        attempts.append(address)
        raise ConnectionRefusedError("network disabled by the offline harness")

    def refuse(address, *args, **kwargs):
        attempts.append(address)
        raise ConnectionRefusedError("network disabled by the offline harness")

    with patch.object(socket.socket, "connect", connect), \
            patch.object(socket.socket, "connect_ex", lambda self, address: refuse(address)), \
            patch.object(socket, "create_connection", refuse):
        yield


# --------------------------------------------------------------------------
# Mock model boundary (offline harness and unit tests)
# --------------------------------------------------------------------------

def default_replies():
    from .tests.helpers import COMPOSE, OBSERVE, VERIFY, WET
    return {"ObserveOutput": OBSERVE, "ComposeOutput": COMPOSE, "VerifyOutput": VERIFY, "_text": WET["text"]}


class MockOllama:
    """Stands in for ollama.AsyncClient inside the Strands OllamaModel. Records every request."""
    instances: list = []
    requests: list = []
    replies: dict = {}
    raw: dict = {}        # schema title -> literal reply text (for malformed output)
    delay = 0.0
    tool_calls = False    # answer structured requests through tool calls (Agent mode)

    def __init__(self, host=None, **kwargs):
        self.host, self.kwargs = host, kwargs
        MockOllama.instances.append(self)

    @classmethod
    def reset(cls, **overrides):
        cls.instances, cls.requests = [], []
        cls.replies, cls.raw, cls.delay, cls.tool_calls = default_replies(), {}, 0.0, False
        for key, value in overrides.items():
            setattr(cls, key, value)

    async def chat(self, **request):
        MockOllama.requests.append(request)
        if self.delay:
            import asyncio
            await asyncio.sleep(self.delay)
        if "format" in request:  # native structured output: one non-streamed reply
            title = request["format"]["title"]
            content = self.raw.get(title, json.dumps(self.replies.get(title, {})))
            return SimpleNamespace(message=SimpleNamespace(content=content))
        if request.get("tools"):
            name = request["tools"][0]["function"]["name"]
            call = SimpleNamespace(function=SimpleNamespace(name=name, arguments=self.replies[name]))
            return self._stream([("", [call])])
        return self._stream([(self.replies["_text"], None)])

    async def _stream(self, pieces):
        for i, (text, calls) in enumerate(pieces):
            yield SimpleNamespace(message=SimpleNamespace(content=text, thinking=None, tool_calls=calls),
                                  done_reason="stop" if i == len(pieces) - 1 else None,
                                  prompt_eval_count=10, eval_count=5, total_duration=1_000_000)


class MockShow:
    """Stands in for httpx.Client during ollama_local.preflight (POST /api/show)."""
    calls: list = []
    metadata = {"capabilities": ["completion", "vision"]}

    def __init__(self, **kwargs):
        self.kwargs = kwargs

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def post(self, url, json=None):
        MockShow.calls.append((url, json, self.kwargs))
        return SimpleNamespace(status_code=200, raise_for_status=lambda: None,
                               json=lambda: dict(MockShow.metadata))


@contextlib.contextmanager
def mocked_boundary(attempts: list):
    MockShow.calls = []
    with no_network(attempts), patch("strands.models.ollama.ollama.AsyncClient", MockOllama), \
            patch("httpx.Client", MockShow):
        yield


# --------------------------------------------------------------------------
# Reporting
# --------------------------------------------------------------------------

def _print_trace(records, label):
    for r in records:
        print(f"{label} engine={r['engine']} role={r['role']:8} path={r['path']:16} "
              f"status={r['status']:11} {r['elapsed']:.2f}s", flush=True)


def _served(records, roles):
    served = [r for r in records if r["engine"] in ("strands", "strands-compact")]
    return len(served) == len(records) and all(r["status"] == "ok" for r in served) and \
        {r["role"] for r in served} >= set(roles)


def run_offline() -> int:
    from . import local_pipeline
    from .tests.helpers import HALWA_STEP, observations, photo, write_frames

    print("MOCK transport: the Strands SDK runs, Ollama replies are in-process fakes. Not a live integration.")
    attempts: list = []
    MockOllama.reset()
    with patch.dict(os.environ, LOCAL_ONLY), mocked_boundary(attempts), collecting() as trace, \
            tempfile.TemporaryDirectory() as folder:
        obs = observations()
        write_frames(Path(folder), obs)
        recipe = local_pipeline.build_recipe(obs, Path(folder))
        check = local_pipeline.assess(HALWA_STEP, photo())
    _print_trace(trace.records, "MOCK")
    print(f"MOCK recipe steps={len(recipe['steps'])} rescue decision={check['decision']} "
          f"ollama requests={len(MockOllama.requests)} socket attempts={len(attempts)}")
    ok = _served(trace.records, ("observe", "compose", "verify", "rescue")) and not attempts
    print("MOCK routing check passed." if ok else "MOCK routing check failed.")
    return 0 if ok else 1


def run_live(photo_path: str | None, *, compact=False) -> int:
    os.environ.update(LOCAL_ONLY)  # this process only
    if compact:
        os.environ["VIRASAT_LOCAL_ENGINE"] = "strands-compact"
    whisper = ROOT / "media" / "models" / "faster-whisper-tiny"
    if not os.environ.get("VIRASAT_WHISPER_MODEL") and whisper.is_dir():
        os.environ["VIRASAT_WHISPER_MODEL"] = str(whisper)
    import core
    from . import ollama_local, s11_strands

    try:
        s11_strands.require_sdk()
        cfg = ollama_local.settings()
        ollama_local.preflight(dict(cfg, timeout=min(10, cfg["timeout"])))
    except (RuntimeError, ValueError) as exc:
        print(f"SKIP live smoke: {exc}")
        return 2
    if not CLIP.is_file():
        print("SKIP live smoke: web/public/laura-pasta-75.webm is missing; run node web/prepare-clip.mjs")
        return 2
    from importlib.metadata import version
    print(f"Strands Agents SDK {version('strands-agents')} | Ollama {cfg['model_id']} at {cfg['host']} | "
          f"mode {cfg['mode']} | engine {os.environ['VIRASAT_LOCAL_ENGINE']} | local only", flush=True)
    with collecting() as trace, tempfile.TemporaryDirectory() as workdir:
        started = time.monotonic()
        recipe = core.analyze(CLIP, Path(workdir), mode="full")
        recipe_time = time.monotonic() - started
        full = list(trace.records)
        fallback = recipe.get("draft")
        full_ok = not fallback and _served(full, ("observe", "compose", "verify"))
        summary = "served by the model" if full_ok else f"incomplete run ({fallback or 'missing role'})"
        print(f"Full recipe: {len(recipe['steps'])} steps | {recipe_time:.2f} s | {summary}", flush=True)
        if photo_path:
            image = Path(photo_path).read_bytes()
        else:
            frames = sorted(Path(workdir).rglob("*.jpg"))
            if not frames:
                print("No extracted frame found; pass --photo")
                _print_trace(full, "LIVE")
                return 1
            image = frames[0].read_bytes()
    started = time.monotonic()
    with collecting() as trace:
        try:
            result = core.check(SMOKE_STEP, image)
            decision = result["decision"]
        except (RuntimeError, ValueError) as exc:
            decision = f"failed ({type(exc).__name__})"
    print(f"Cooking Rescue: decision {decision} | {time.monotonic() - started:.2f} s", flush=True)
    _print_trace(full + trace.records, "LIVE")
    ok = full_ok and not decision.startswith("failed") and _served(trace.records, ("rescue",))
    print("Every model call above was served by the Strands engine." if ok else
          "At least one call was not served by the Strands engine; see the lines above.")
    return 0 if ok else 1


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--offline", action="store_true", help="mocked transport; no model or network")
    mode.add_argument("--compact", action="store_true", help="live Strands Agent on the verified Windows runner")
    parser.add_argument("--photo", help="JPEG for the live rescue check (default: a frame from the clip)")
    args = parser.parse_args(argv)
    return run_offline() if args.offline else run_live(args.photo, compact=args.compact)


if __name__ == "__main__":
    sys.exit(main())
