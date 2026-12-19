"""Private offline timeline for checking extracted evidence before running a vision model."""
import argparse
import base64
import html
import json
import os
from pathlib import Path

from agents.engine import check_observations, load_frames
from core import ROOT


def nearest(segment, frames):
    """Prefer a frame within the phrase, then allow a short delay after speech."""
    start, end = segment["start"], segment["end"]
    nearby = [f for f in frames if start - 1 <= f["at"] <= end + 3]
    return min(nearby, key=lambda f: (max(start - f["at"], f["at"] - end, 0),
                                      abs(f["at"] - (start + end) / 2)), default=None)


def timeline(obs, frames):
    rows = []
    for s in obs["segments"]:
        frame = nearest(s, frames)
        rows.append({**s, "frame_time": frame["at"] if frame else None})
    return rows


def render(rows, frames, title):
    cards = []
    for row in rows:
        at = row["frame_time"]
        frame = next((f for f in frames if f["at"] == at), None)
        visual = '<aside>No nearby frame. Replay the clip to check.</aside>'
        if frame:
            src = base64.b64encode(frame["bytes"]).decode("ascii")
            visual = f'<figure><img alt="Video frame at {at} seconds" src="data:image/jpeg;base64,{src}"><figcaption>Frame at {at:.2f}s</figcaption></figure>'
        cards.append(f'<article><section><small>{row["start"]:.2f} – {row["end"]:.2f}s</small><p>{html.escape(row["text"])}</p></section>{visual}</article>')
    if not cards:
        cards.append("<p>No speech detected. No spoken steps can be verified.</p>")
    return """<!DOCTYPE html><html lang="en"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'">
    <title>Virasat | Evidence review</title><style>
    body{margin:auto;padding:4vw;max-width:930px;background:#fbf6ed;color:#302116;font:17px/1.5 system-ui}
    small,strong{color:#944326;font-weight:700}h1,p{font:clamp(22px,3vw,30px)/1.3 Georgia}h1{font-size:2.2em}
    article{display:grid;grid-template-columns:1.2fr 1fr;gap:24px;border-top:1px solid #d8c9b7;padding:24px 0}
    img{width:100%;border-radius:10px}figure{margin:0}figcaption,aside{color:#655347;font-size:15px}
    header{margin-bottom:2em}a{color:#20563f}@media(max-width:620px){article{grid-template-columns:1fr;gap:0}}
    </style><header><strong>VIRASAT &nbsp; / &nbsp; Evidence review</strong>
    <h1>""" + html.escape(title) + """</h1>Whisper Tiny transcript and nearby frames, matched by time only.
    Check the quantities and actions against the original recording. No vision model has reviewed these pairings.
    </header>""" + "".join(cards) + "</html>"


def brief_inputs(obs, folder):
    """Keep one late action from the excerpt for CPU-constrained testing."""
    from PIL import Image
    selected = [nearest(s, obs["frames"]) for s in obs["segments"]]
    candidates = [f for f in selected if f] or obs["frames"]
    if not candidates:
        raise ValueError("No frames to review")
    chosen = [candidates[-1]]
    dest = folder / "brief"
    dest.mkdir(exist_ok=True)
    for frame in chosen:
        with Image.open(folder / frame["path"]) as image:
            image.thumbnail((280, 180))
            image.save(dest / frame["path"])
    reduced = dict(obs, frames=chosen)
    (dest / "observations.json").write_text(json.dumps(reduced, indent=2), encoding="utf-8")
    return reduced, dest


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("clip", type=Path)
    parser.add_argument("--vision", action="store_true", help="Also require the local Strands/Ollama pipeline")
    parser.add_argument("--brief", action="store_true", help="Single-frame local vision test for short excerpts")
    args = parser.parse_args()
    if args.brief:
        args.vision = True
        os.environ.update(VIRASAT_BRIEF="1", VIRASAT_FRAME_SIZE="448",
                          VIRASAT_OLLAMA_NUM_CTX="4096", VIRASAT_OLLAMA_TIMEOUT="480")
    os.environ.update(HF_HUB_OFFLINE="1", VIRASAT_ALLOW_CLOUD="0",
                      VIRASAT_WHISPER_MODEL=str(ROOT / "media/models/faster-whisper-tiny"))
    from media.pipeline import extract
    from dataclasses import replace
    from media.pipeline import ExtractConfig
    from agents.ollama_local import settings
    clip = args.clip.resolve(strict=True)
    folder = ROOT / "private" / "reviews" / clip.stem
    folder.mkdir(parents=True, exist_ok=True)
    cfg = ExtractConfig.from_env()
    limit = min(cfg.selection.budget(), settings()["max_frames"])
    if limit < 1:
        parser.error("Select at least one frame to review.")
    obs = extract(clip, folder, config=replace(cfg, selection=replace(cfg.selection, max_frames=limit)))
    check_observations(obs)
    frames = load_frames(obs, folder, limit)
    rows = timeline(obs, frames)
    (folder / "observations.json").write_text(json.dumps(obs, ensure_ascii=False, indent=2), encoding="utf-8")
    page = render(rows, frames, clip.name)
    if clip.name == "pasta-75.webm":
        page = page.replace("</header>", """<br><a href="https://commons.wikimedia.org/wiki/File:Cooking_with_Laura_Homemade_Pasta.webm">Cooking with Laura Homemade Pasta</a>
        · Northampton Community Television · <a href="https://creativecommons.org/licenses/by/3.0/">CC BY 3.0</a>
        · First 75 seconds, transcribed and sampled.</header>""")
    (folder / "review.html").write_text(page, encoding="utf-8")
    print(folder, len(rows), "segments,", sum(r["frame_time"] is not None for r in rows), "paired", flush=True)
    if args.vision:
        if args.brief:
            obs, folder = brief_inputs(obs, folder)
        from agents.local_pipeline import build_recipe
        from core import validate
        try:
            recipe = validate(build_recipe(obs, folder), obs)
        except (RuntimeError, ValueError, ImportError) as exc:
            raise SystemExit(f"Timeline saved. No new recipe generated. {exc}") from None
        (folder / "recipe.json").write_text(json.dumps(recipe, ensure_ascii=False, indent=2), encoding="utf-8")
        print("Validated recipe steps:", len(recipe["steps"]))


if __name__ == "__main__":
    main()
