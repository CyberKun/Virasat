"""Time three independent local vision calls. No transcripts or accuracy claims."""
from io import BytesIO
from pathlib import Path
from time import monotonic

import av
from agents.ollama_local import LocalModels, settings
from agents.strands_provider import StrandsProvider


def images():
    targets = iter((22.53, 56.03, 68.50))
    target = next(targets)
    with av.open(str(Path(__file__).parent / "web/public/laura-pasta-75.webm")) as video:
        for frame in video.decode(video=0):
            if frame.time < target:
                continue
            image = frame.to_image()
            image.thumbnail((280, 180))
            buf = BytesIO()
            image.save(buf, "JPEG")
            yield frame.time, buf.getvalue()
            target = next(targets, None)
            if target is None:
                return
    raise RuntimeError("Bundled video ended early")


if __name__ == "__main__":
    cfg = dict(settings(), num_ctx=4096, timeout=90)
    observer = StrandsProvider(LocalModels(cfg), mode="native", brief=True, deadline=90)
    frames = list(images())
    start = monotonic()
    for at, data in frames:
        before = monotonic()
        try:
            result = observer("observe", "", [{"image": {"format": "jpeg", "source": {"bytes": data}}}])
            outcome = result["frames"][0]["quality"]
        except (RuntimeError, ValueError) as error:
            outcome = type(error).__name__
        end = monotonic()
        print(f"{at:.2f}s | {outcome} | {end-before:.2f}s | cumulative {end-start:.2f}s", flush=True)
