"""Compare local engines for Full recipe and Cooking Rescue (Sprint 12).

From the repository root:

    .\\local.ps1 -m agents.s12_compare --offline
        MOCK. Runs auto, prefer-strands and strands-compact in this process
        with the compact runner replaced by an in-process fake and every
        socket refused. The real CompactLocal, Strands Agent, engine and
        rescue code run. Proves routing and accounting, not live behaviour.

    .\\local.ps1 -m agents.s12_compare --live [--photo JPEG] [--hindi-clip CLIP ...]
        LIVE. Runs each engine on each input in a fresh child process, one
        after another, never in parallel. Defaults to the licensed 75-second
        pasta clip. Starts local inference; run it alone on the machine.

Every run reports metadata only: requested and actual engine, fallback
reason, per-role status and completed Strands Agent turns, draft flag,
timings, step and question counts, speech evidence start times, the photo
decision and, on Windows, separate peak working sets for the Python process
and for each temporary runner process. No transcript text, step text, image
data or file names are printed or saved. Only roles that actually executed
are counted.

Exit codes: 0 every run used its intended engine with no fallback or draft,
1 at least one run did not, 2 nothing ran because a prerequisite is missing.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import logging
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
CLIP = ROOT / "web" / "public" / "laura-pasta-75.webm"
PASTA = ROOT / "evaluation" / "pasta-75.json"  # Whisper segments of the licensed clip
ENGINES = ("auto", "prefer-strands", "strands-compact")
AGENT_ENGINES = ("prefer-strands", "strands-compact")
LOCAL_ONLY = {"VIRASAT_ALLOW_CLOUD": "0", "AWS_EC2_METADATA_DISABLED": "true", "HF_HUB_OFFLINE": "1",
              "OLLAMA_NO_CLOUD": "1", "OTEL_SDK_DISABLED": "true", "SAM_CLI_TELEMETRY": "0"}
PASTA_STEP = {"instruction": "Combine them.", "cue": "The mixture looks smooth and evenly combined."}
MARK = "S12JSON "


# --------------------------------------------------------------------------
# Collection
# --------------------------------------------------------------------------

class Collector(logging.Handler):
    def __init__(self):
        super().__init__(logging.INFO)
        self.roles: list[dict] = []
        self.selection: list[dict] = []

    def emit(self, record):
        for attr, target in (("s11", self.roles), ("s12", self.selection)):
            data = getattr(record, attr, None)
            if isinstance(data, dict):
                target.append(dict(data))


@contextlib.contextmanager
def collecting():
    handler = Collector()
    loggers = [logging.getLogger(name) for name in ("agents.s11_strands", "agents.s12_engine")]
    previous = [lg.level for lg in loggers]
    for lg in loggers:
        lg.setLevel(logging.INFO)
        lg.addHandler(handler)
    try:
        yield handler
    finally:
        for lg, level in zip(loggers, previous):
            lg.removeHandler(handler)
            lg.setLevel(level)


def peak_mib(handle=None):
    """Windows peak working set of this process, or of a process handle. None elsewhere."""
    if os.name != "nt":
        return None
    import ctypes
    from ctypes import wintypes

    class Counters(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD), ("peak", ctypes.c_size_t),
                    ("rest", ctypes.c_size_t * 7)]

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
    k32.K32GetProcessMemoryInfo.restype = wintypes.BOOL
    k32.GetCurrentProcess.restype = wintypes.HANDLE
    info = Counters()
    info.cb = ctypes.sizeof(info)
    target = k32.GetCurrentProcess() if handle is None else wintypes.HANDLE(int(handle))
    if not k32.K32GetProcessMemoryInfo(target, ctypes.byref(info), info.cb):
        return None
    return round(info.peak / 2 ** 20, 1)


@contextlib.contextmanager
def runner_meter(samples: list):
    """Record startup time and peak working set of each temporary runner just before it closes."""
    from .compact_vision import CompactVision
    real_start, real_close = CompactVision.start, CompactVision.close

    def start(self, *args, **kwargs):
        began = time.monotonic()
        ok = real_start(self, *args, **kwargs)
        self._s12 = {"startup_s": round(time.monotonic() - began, 2), "started": bool(ok)}
        return ok

    def close(self):
        row = dict(getattr(self, "_s12", {}))
        process = self.process
        if process is not None and process.poll() is None:
            row["peak_mib"] = peak_mib(getattr(process, "_handle", None))
        samples.append(row)
        return real_close(self)

    with patch.object(CompactVision, "start", start), patch.object(CompactVision, "close", close):
        yield


def summarise_roles(records):
    rows = [{k: r.get(k) for k in ("role", "path", "status", "elapsed", "sdk_turns") if k in r} for r in records]
    executed = [r for r in rows if r["status"] == "ok"
                and (r["path"] != "strands-compact-agent" or r.get("sdk_turns") == 1)]
    return rows, [r["role"] for r in executed]


def actual_engine(selection, roles):
    if selection:
        return selection[-1]["actual"], selection[-1]["fallback"]
    return (roles[0]["path"] if roles else ""), ""


def recipe_meta(recipe):
    steps = recipe.get("steps", [])
    return {"steps": len(steps), "draft": recipe.get("draft") or "",
            "questions": sum(1 for s in steps if s.get("question")),
            "speech_starts": sorted({e["at"] for s in steps for e in s.get("evidence", []) if e["source"] == "speech"}),
            "visual": sum(1 for s in steps for e in s.get("evidence", []) if e["source"] == "visual")}


def verdict(row):
    """True when the run used its intended engine for every executed role, with no fallback or draft."""
    if row.get("error") or row["full"].get("draft") or row["fallback"]:
        return False
    if row["engine"] in AGENT_ENGINES:
        if row["actual"] != "strands-compact-agent":
            return False
        if any(r["status"] != "ok" or r.get("sdk_turns") != 1 for r in row["roles"]):
            return False
    elif any(r["status"] != "ok" for r in row["roles"]):
        return False
    return bool(row["executed"]) and (row.get("photo") is None or row["photo"].get("status") == "ok")


def line(label, row):
    photo = row.get("photo") or {}
    runners = "/".join(str(r.get("peak_mib")) for r in row.get("runners", [])) or "n/a"
    roles = ",".join(f"{r['role']}:{r['status']}/{r.get('sdk_turns', '-')}" for r in row["roles"]) or "none"
    full = row["full"]
    return (f"{label} input={row['input']} engine={row['engine']} actual={row['actual'] or '-'} "
            f"fallback={row['fallback'] or '-'} full={full.get('seconds', '-')}s steps={full.get('steps', '-')} "
            f"draft={full.get('draft') or '-'} questions={full.get('questions', '-')} "
            f"starts={','.join(map(str, full.get('speech_starts', []))) or '-'} "
            f"photo={photo.get('seconds', '-')}s decision={photo.get('decision', '-')} "
            f"photo_status={photo.get('status', '-')} roles={roles} executed={len(row['executed'])} "
            f"py_peak_mib={row.get('python_peak_mib') or 'n/a'} runner_peak_mib={runners}"
            + (f" error={row['error']}" if row.get("error") else ""))


# --------------------------------------------------------------------------
# Offline (MOCK)
# --------------------------------------------------------------------------

def pasta_observations(frames=(68.5,)):
    data = json.loads(PASTA.read_text(encoding="utf-8"))
    return {"duration": data["duration"], "segments": data["segments"],
            "frames": [{"at": at, "path": f"frame-{int(at * 1000):06d}.jpg"} for at in frames]}


def run_offline_engine(chosen, *, opener=None, obs=None, step=None, image=None):
    """Run Full recipe and one photo check in process for one engine with a fake runner."""
    from . import local_pipeline
    from .s11_strands_check import no_network
    from .s12_fakes import FakeOpen
    from .tests.helpers import HALWA_STEP, photo, write_frames

    opener = opener or FakeOpen()
    obs = obs or pasta_observations()
    attempts: list = []
    row = {"input": "pasta-transcript", "engine": chosen, "error": ""}
    env = {**LOCAL_ONLY, "VIRASAT_LOCAL_ENGINE": chosen}
    with patch.dict(os.environ, env), no_network(attempts), patch("agents.local_compact.open_model", opener), \
            collecting() as trace, tempfile.TemporaryDirectory() as folder:
        write_frames(Path(folder), obs)
        started = time.monotonic()
        try:
            recipe = local_pipeline.build_recipe(obs, Path(folder))
            row["full"] = {"seconds": round(time.monotonic() - started, 2), **recipe_meta(recipe)}
        except (ValueError, RuntimeError) as exc:
            row["full"], row["error"] = {"seconds": round(time.monotonic() - started, 2)}, type(exc).__name__
        full_selection = list(trace.selection)
        started = time.monotonic()
        try:
            result = local_pipeline.assess(step or HALWA_STEP, image or photo())
            status = next((r["status"] for r in trace.roles if r["role"] == "rescue"), "not-run")
            row["photo"] = {"seconds": round(time.monotonic() - started, 2), "decision": result["decision"],
                            "status": status}
        except (ValueError, RuntimeError) as exc:
            row["photo"] = {"seconds": round(time.monotonic() - started, 2), "decision": "failed",
                            "status": type(exc).__name__}
    row["roles"], row["executed"] = summarise_roles(trace.roles)
    row["actual"], row["fallback"] = actual_engine(full_selection or trace.selection, row["roles"])
    row["runner_requests"] = opener.requests()
    row["runners_started"] = len(opener.runners)
    row["runners_closed"] = sum(r.closed for r in opener.runners)
    row["startup_limits"] = [c["startup_limit"] for c in opener.calls]
    row["socket_attempts"] = len(attempts)
    return row


def run_offline(engines=ENGINES) -> int:
    print("MOCK: compact runner replaced by an in-process fake; sockets refused. Not a live integration.")
    ok = True
    for chosen in engines:
        row = run_offline_engine(chosen)
        print(line("MOCK", row), f"runners={row['runners_started']} closed={row['runners_closed']} "
              f"sockets={row['socket_attempts']}")
        ok &= (verdict(row) and row["runners_closed"] == row["runners_started"] and not row["socket_attempts"]
               and len(row["runner_requests"]) == len(row["executed"]))
    print("MOCK comparison check passed." if ok else "MOCK comparison check failed.")
    return 0 if ok else 1


# --------------------------------------------------------------------------
# Live (one child process per engine and input)
# --------------------------------------------------------------------------

def child(chosen, clip, label, *, hindi=False, photo_path=None) -> dict:
    os.environ.update({**LOCAL_ONLY, "VIRASAT_LOCAL_ENGINE": chosen})  # this child process only
    whisper = ROOT / "media" / "models" / "faster-whisper-tiny"
    if not os.environ.get("VIRASAT_WHISPER_MODEL") and whisper.is_dir():
        os.environ["VIRASAT_WHISPER_MODEL"] = str(whisper)
    import core

    row = {"input": label, "engine": chosen, "error": "", "hindi": hindi}
    runners: list = []
    with collecting() as trace, runner_meter(runners), tempfile.TemporaryDirectory() as workdir:
        started = time.monotonic()
        try:
            recipe = core.analyze(Path(clip), Path(workdir), mode="full", hindi=hindi)
            row["full"] = {"seconds": round(time.monotonic() - started, 2), **recipe_meta(recipe)}
        except Exception as exc:  # report the type only; the comparison continues
            row["full"], row["error"] = {"seconds": round(time.monotonic() - started, 2)}, type(exc).__name__
        full_roles, full_selection = list(trace.roles), list(trace.selection)
        row["photo"] = None
        if photo_path:
            started = time.monotonic()
            try:
                result = core.check(PASTA_STEP, Path(photo_path).read_bytes())
                status = next((r["status"] for r in trace.roles[len(full_roles):] if r["role"] == "rescue"),
                              "not-run")
                row["photo"] = {"seconds": round(time.monotonic() - started, 2), "decision": result["decision"],
                                "status": status}
            except Exception as exc:
                row["photo"] = {"seconds": round(time.monotonic() - started, 2), "decision": "failed",
                                "status": type(exc).__name__}
    row["roles"], row["executed"] = summarise_roles(trace.roles)
    row["actual"], row["fallback"] = actual_engine(full_selection, summarise_roles(full_roles)[0])
    row["photo_route"] = list(actual_engine(trace.selection[len(full_selection):], [])) if photo_path else None
    row["runners"] = runners
    row["python_peak_mib"] = peak_mib()
    return row


def prerequisites(engines) -> str | None:
    if not CLIP.is_file():
        return "web/public/laura-pasta-75.webm is missing; run node web/prepare-clip.mjs"
    from . import ollama_local, s12_engine
    try:
        cfg = ollama_local.settings()
        ollama_local.preflight(dict(cfg, timeout=min(10, cfg["timeout"])))  # loopback metadata only
    except (RuntimeError, ValueError) as exc:
        return str(exc)
    if any(e in AGENT_ENGINES for e in engines) and s12_engine.sdk_missing():
        return "strands-agents is not installed"
    return None


def run_live(engines, clips, photo_path, *, repeat=1, out=None, timeout=1800) -> int:
    with patch.dict(os.environ, LOCAL_ONLY):
        reason = prerequisites(engines)
    if reason:
        print(f"SKIP live comparison: {reason}")
        return 2
    if photo_path and not Path(photo_path).is_file():
        print("SKIP live comparison: the photo does not exist")
        return 2
    print("LIVE: one child process per run, sequential. Local loopback inference only.", flush=True)
    rows, ok = [], True
    for label, clip, hindi in clips:
        for _ in range(repeat):
            for chosen in engines:
                args = [sys.executable, "-m", "agents.s12_compare", "--child", chosen, "--clip", str(clip),
                        "--label", label] + (["--hindi"] if hindi else []) + \
                       (["--photo", str(photo_path)] if photo_path and not hindi else [])
                env = {**os.environ, **LOCAL_ONLY}
                try:
                    done = subprocess.run(args, cwd=ROOT, env=env, capture_output=True, text=True,
                                          encoding="utf-8", timeout=timeout)
                    payload = [ln[len(MARK):] for ln in done.stdout.splitlines() if ln.startswith(MARK)]
                    row = json.loads(payload[-1]) if payload else None
                except subprocess.TimeoutExpired:
                    row = None
                    done = None
                if row is None:
                    row = {"input": label, "engine": chosen, "actual": "", "fallback": "", "roles": [],
                           "executed": [], "full": {}, "photo": None,
                           "error": f"child exit {done.returncode}" if done else "child timeout"}
                rows.append(row)
                ok &= verdict(row)
                print(line("LIVE", row), flush=True)
    if out:
        Path(out).write_text(json.dumps(rows, indent=2), encoding="utf-8")
        print(f"Metadata written to {out}")
    print("Every run used its intended engine." if ok else "At least one run fell back, failed or was a draft.")
    return 0 if ok else 1


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--offline", action="store_true", help="MOCK: in-process fake runner, no network")
    mode.add_argument("--live", action="store_true", help="LIVE: sequential local inference in child processes")
    mode.add_argument("--child", choices=ENGINES, help=argparse.SUPPRESS)
    parser.add_argument("--engines", default=",".join(ENGINES), help="comma-separated, in run order")
    parser.add_argument("--clip", help="recording for Full recipe (default: the licensed pasta clip)")
    parser.add_argument("--hindi-clip", action="append", default=[], help="held-out Hindi recording (repeatable)")
    parser.add_argument("--photo", help="JPEG for Cooking Rescue against the pasta step")
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--out", help="write the metadata rows as JSON")
    parser.add_argument("--timeout", type=int, default=1800, help="seconds per child run")
    parser.add_argument("--label", default="clip", help=argparse.SUPPRESS)
    parser.add_argument("--hindi", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    engines = tuple(e.strip() for e in args.engines.split(",") if e.strip())
    if not engines or any(e not in ENGINES for e in engines) or args.repeat < 1:
        parser.error(f"--engines must name {', '.join(ENGINES)}; --repeat must be positive")
    if args.child:
        row = child(args.child, args.clip or CLIP, args.label, hindi=args.hindi, photo_path=args.photo)
        print(MARK + json.dumps(row), flush=True)
        return 0
    if args.offline:
        return run_offline(engines)
    clips = [("pasta" if not args.clip else "clip-1", Path(args.clip) if args.clip else CLIP, False)]
    clips += [(f"hindi-{i}", Path(p), True) for i, p in enumerate(args.hindi_clip, 1)]
    missing = [label for label, path, _ in clips if not path.is_file()]
    if missing:
        print(f"SKIP live comparison: missing input {', '.join(missing)}")
        return 2
    return run_live(engines, clips, args.photo, repeat=args.repeat, out=args.out, timeout=args.timeout)


if __name__ == "__main__":
    sys.exit(main())
