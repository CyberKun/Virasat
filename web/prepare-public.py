"""Prepare the public playback copy of the credited CC BY 3.0 excerpt."""
from pathlib import Path
from fractions import Fraction
import av

root = Path(__file__).resolve().parent
output = root / "dist-pages"
target = output / "laura-pasta.mp4"
with av.open(str(root / "public/laura-pasta-75.webm")) as src, av.open(
        str(target), "w", options={"movflags": "+faststart"}) as dest:
    video = dest.add_stream("libx264", rate=Fraction(15000, 1001))
    video.cctx.width, video.cctx.height, video.cctx.pix_fmt = 704, 396, "yuv420p"
    video.cctx.bit_rate = 245000
    video.cctx.options = {"preset": "fast", "threads": "3", "g": "30"}
    audio = dest.add_stream("aac", rate=48000)
    audio.cctx.layout, audio.cctx.bit_rate = "mono", 56000
    previous = -1
    for frame in src.decode():
        if isinstance(frame, av.VideoFrame):
            tick = round(frame.time * 15000 / 1001)
            if tick <= previous:
                continue
            previous = tick
            frame = frame.reformat(width=704, height=396, format="yuv420p")
            frame.pts, frame.time_base = tick, Fraction(1001, 15000)
            stream = video
        else:
            stream = audio
        dest.mux(stream.encode(frame))
    for stream in (video, audio):
        dest.mux(stream.encode())
print(target.stat().st_size)
(output / ".nojekyll").touch()
(output / "favicon.svg").write_bytes((root / "public/favicon.svg").read_bytes())
packages = ["@fontsource-variable/fraunces", "@fontsource-variable/source-sans-3",
            "react", "react-dom", "scheduler"]
credits = [
    (root.parent / "LICENSE").read_text(encoding="utf8"),
    "Cooking with Laura Homemade Pasta — Northampton Community Television\n"
    "https://commons.wikimedia.org/wiki/File:Cooking_with_Laura_Homemade_Pasta.webm\n"
    "CC BY 3.0 https://creativecommons.org/licenses/by/3.0/\n"
    "Trimmed to 75 seconds, transcribed and transcoded to MP4.",
]
credits.extend(name + "\n" + (root / "node_modules" / name / "LICENSE").read_text(encoding="utf8")
               for name in packages)
(output / "licenses.txt").write_text("\n\n".join(credits), encoding="utf8")
