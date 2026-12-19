"""Local resource benchmark on a generated clip (no recorded media, no model).

    media\\.venv\\Scripts\\python.exe -m media.bench [seconds] [width] [height]

The first run generates media/.tmp/bench-<s>-<w>x<h>.mp4 (H.264 30 fps +
AAC tone) and exits; the next run times extract() with a stub transcriber so only decoding and frame
selection are measured. Reports wall time and peak working set (Windows) or
max RSS (Unix).
"""
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

from media.pipeline import extract
from media.tests import synth


def peak_mb():
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                        ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                        ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]
        c = Counters()
        c.cb = ctypes.sizeof(c)
        k32 = ctypes.WinDLL("kernel32")
        k32.GetCurrentProcess.restype = wintypes.HANDLE
        k32.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters),
                                                wintypes.DWORD]
        if not k32.K32GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(c), c.cb):
            raise OSError("GetProcessMemoryInfo failed")
        return c.PeakWorkingSetSize / 2 ** 20
    import resource
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024


def main():
    seconds, w, h = (int(a) for a in (sys.argv[1:] + ["300", "1280", "720"][len(sys.argv) - 1:]))
    out = Path(__file__).resolve().parent / ".tmp"
    out.mkdir(exist_ok=True)
    clip = out / f"bench-{seconds}-{w}x{h}.mp4"
    if not clip.exists():
        print("generating", clip.name, flush=True)
        base = synth.texture(w, h, seed=7).astype(np.int16)
        side = h // 5

        def frame(i, t):
            # Slow warm drift (like milk reducing) plus a short action every 25 s
            # at a different place each time.
            img = base + np.array([t / seconds * 60, -t / seconds * 20, -t / seconds * 50],
                                  np.int16)
            k, phase = divmod(t - 5, 25)
            if t >= 5 and phase < 2:
                row = int((k * 37) % (h - side))
                x = int(phase / 2 * (w - side))
                img[row:row + side, x:x + side] = (30, 30, 200)
            return np.clip(img, 0, 255).astype(np.uint8)
        synth.write_video(clip, frame, seconds, fps=30, size=(w, h), audio="tone", codec="libx264")
        print("generated; run again to measure in a fresh process")
        return
    segs = [{"start": float(k), "end": k + 3.0, "text": f"segment {k}"} for k in range(0, seconds - 3, 12)]
    before = peak_mb()
    with tempfile.TemporaryDirectory() as tmp:
        t0 = time.perf_counter()
        obs = extract(clip, Path(tmp), transcriber=lambda audio: segs)
        dt = time.perf_counter() - t0
    print(f"clip {seconds}s {w}x{h}@30: extract {dt:.1f}s, {len(obs['frames'])} frames, "
          f"peak working set {peak_mb():.0f} MB (before extract {before:.0f} MB)")
    print("frame times:", [f["at"] for f in obs["frames"]])


if __name__ == "__main__":
    np.seterr(all="ignore")
    main()
