"""Local mismatch probe. Print timings and format diagnostics only."""
import json
import time
from pathlib import Path

from agents import ollama_local, rescue


def mismatch_detected(parsed):
    """Require an explicit rejection, not just an empty or unusable response."""
    return not parsed["_conflicts"] and (
        parsed.get("view") == "unrelated" or parsed.get("food") == "no"
        or parsed.get("match") == "no"
    )


def main():
    from PIL import Image
    import av
    import io

    root = Path(__file__).resolve().parent
    with av.open(str(root / "web/public/laura-pasta-75.webm")) as video:
        video.seek(68_000_000)
        frame = next(f for f in video.decode(video=0) if f.time >= 68.5)
        image = Image.fromarray(frame.to_ndarray(format="rgb24"))
        buffer = io.BytesIO()
        image.save(buffer, "JPEG")
        report = {"frame_seconds": round(frame.time, 3), "expected": "uncertain",
                  "explicit_rejection": False}
    step = next(s for s in json.loads((root / "contracts/demo.json").read_text(
        encoding="utf8"))["steps"] if s["id"] == "s2")
    cfg = ollama_local.settings()
    provider = ollama_local.provider(cfg, deadline=cfg["rescue_deadline"])

    def trace(*args):
        response = provider(*args)
        text = response.get("text") or ""
        truncated = bool(response.get("truncated"))
        parsed = rescue.parse_answer(text, truncated)
        report.update(characters=len(text), truncated=truncated,
                      explicit_rejection=not truncated and mismatch_detected(parsed),
                      missing=parsed["_missing"], conflicts=parsed["_conflicts"])
        return response

    start = time.monotonic()
    try:
        report["decision"] = rescue.rescue_with(step, buffer.getvalue(), trace)["decision"]
    except RuntimeError as exc:
        report.update(decision=None, error=type(exc.__cause__ or exc).__name__)
    report["seconds"] = round(time.monotonic() - start, 2)
    print(json.dumps(report, indent=2))
    if report["decision"] is None:
        return 3
    if report["decision"] != report["expected"]:
        return 1
    return 0 if report["explicit_rejection"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
