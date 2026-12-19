"""Measure one real upload in a fresh process. Do not save footage or transcripts."""
import argparse
from contextlib import ExitStack
from functools import wraps
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

import core
from agents import draft
from media import measurements, pipeline


def python_peak_mib():
    """Windows peak process working set, excluding separate inference processes."""
    if os.name != "nt":
        return None
    import ctypes
    # Two DWORD fields followed by eight SIZE_Ts in PROCESS_MEMORY_COUNTERS.
    class Counters(ctypes.Structure):
        _fields_ = [("size", ctypes.c_uint32), ("faults", ctypes.c_uint32),
                    ("peak", ctypes.c_size_t), ("remaining", ctypes.c_size_t * 7)]
    info = Counters()
    info.size = ctypes.sizeof(info)
    if ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(-1), ctypes.byref(info), info.size):
        return round(info.peak / 2**20, 1)
    return None


def benchmark(video, mode="detailed", hindi=True):
    stats = dict(mode=mode, hindi=hindi, phases={}, vision=[])

    def measure(module, name):
        fn = getattr(module, name)

        @wraps(fn)
        def timed(*args, **kwargs):
            start = perf_counter()
            row = {}
            try:
                result = fn(*args, **kwargs)
                if name == "extract":
                    stats.update(segments=len(result["segments"]), frames=len(result["frames"]))
                return result
            except Exception as exc:
                row["error"] = type(exc).__name__
                raise
            finally:
                row["seconds"] = round(perf_counter() - start, 2)
                if name == "_observe":
                    row["at"] = args[2]["at"]
                    stats["vision"].append(row)
                else:
                    stats["phases"][name.lstrip("_")] = row
        return patch.object(module, name, timed)

    with TemporaryDirectory() as tmp, ExitStack() as stack:
        for name in ("_decode", "_transcribe", "extract"):
            stack.enter_context(measure(pipeline, name))
        stack.enter_context(measure(measurements, "scan"))
        stack.enter_context(measure(measurements, "scan_large"))
        stack.enter_context(measure(draft, "_observe"))
        start = perf_counter()
        recipe = core.analyze(Path(video), Path(tmp), mode=mode, hindi=hindi)
        stats["total_seconds"] = round(perf_counter() - start, 2)
        stats["python_peak_mib"] = python_peak_mib()
        steps = recipe["steps"]
        stats.update(draft=recipe["draft"], steps=len(steps),
                     measurements=len(recipe.get("measurements", [])),
                     captions=sum(len(s.get("captions", [])) for s in steps),
                     questions=sum("question" in s for s in steps),
                     matches=sum(e["source"] == "visual" for s in steps for e in s["evidence"]))
    return stats


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    parser.add_argument("--mode", choices=("speech", "quick", "detailed"), default="detailed")
    parser.add_argument("--auto", action="store_true", help="Use standard language detection")
    args = parser.parse_args()
    print(json.dumps(benchmark(args.video, args.mode, not args.auto), indent=2))
